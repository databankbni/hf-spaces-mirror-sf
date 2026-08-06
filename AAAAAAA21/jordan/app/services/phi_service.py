"""HIPAA PHI/PII detection and anonymization using Microsoft Presidio."""

from __future__ import annotations

import asyncio
import logging
import re
import threading
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.services.phi_whitelist import catalog_whitelist

logger = logging.getLogger(__name__)

_WHITELIST_SPAN_ENTITY_TYPES = frozenset({
    "LOCATION",
    "ADDRESS",
    "STREET_NAME",
    "PERSON",
    "DATE_TIME",
    "DOB",
})

PLACEHOLDER_BY_LABEL: dict[str, str] = {
    "PERSON": "<PERSON>",
    "EMAIL": "<EMAIL>",
    "PHONE": "<PHONE>",
    "ADDRESS": "<ADDRESS>",
    "DOB": "<DOB>",
    "DATE": "<DATE>",
    "MRN": "<MRN>",
    "PATIENT_ID": "<PATIENT_ID>",
    "INSURANCE_ID": "<INSURANCE_ID>",
    "SSN": "<SSN>",
    "PASSPORT": "<PASSPORT>",
    "DRIVER_LICENSE": "<DRIVER_LICENSE>",
    "CREDIT_CARD": "<CREDIT_CARD>",
    "BANK_ACCOUNT": "<BANK_ACCOUNT>",
    "IP_ADDRESS": "<IP_ADDRESS>",
    "URL": "<URL>",
}

PRESIDIO_TO_LABEL: dict[str, str] = {
    "PERSON": "PERSON",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "LOCATION": "ADDRESS",
    "ADDRESS": "ADDRESS",
    "STREET_NAME": "ADDRESS",
    "DATE_TIME": "DATE",
    "US_SSN": "SSN",
    "CREDIT_CARD": "CREDIT_CARD",
    "US_BANK_NUMBER": "BANK_ACCOUNT",
    "IP_ADDRESS": "IP_ADDRESS",
    "US_DRIVER_LICENSE": "DRIVER_LICENSE",
    "US_PASSPORT": "PASSPORT",
    "URL": "URL",
    "MRN": "MRN",
    "PATIENT_ID": "PATIENT_ID",
    "INSURANCE_ID": "INSURANCE_ID",
    "DOB": "DOB",
}

DOB_CONTEXT = re.compile(
    r"(?i)\b(?:dob|d\.o\.b\.|date of birth|born on|birth\s*date)\b"
)

ANALYZER_ENTITIES = list(PRESIDIO_TO_LABEL.keys())


@dataclass
class DetectedEntity:
    type: str
    original: str
    placeholder: str


@dataclass
class PhiResult:
    contains_phi: bool
    anonymized_text: str
    detected_entities: list[DetectedEntity] = field(default_factory=list)

    @property
    def entity_type_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for entity in self.detected_entities:
            counts[entity.type] = counts.get(entity.type, 0) + 1
        return counts


@dataclass
class PreparedChatInputs:
    message: str
    history: list[dict[str, str]]
    lab_context: str | None
    contains_phi: bool
    entity_type_counts: dict[str, int]


class PhiService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._analyzer = None
        self._anonymizer = None
        self._init_attempted = False
        self._available = False

    @property
    def enabled(self) -> bool:
        return settings.phi_anonymization_enabled

    @property
    def is_available(self) -> bool:
        if not self.enabled:
            return False
        self._ensure_engine()
        return self._available

    def _ensure_engine(self) -> None:
        if self._init_attempted:
            return
        with self._lock:
            if self._init_attempted:
                return
            self._init_attempted = True
            try:
                self._build_engine()
                self._available = True
                logger.info("Presidio PHI engine initialized (model=%s)", settings.phi_spacy_model)
            except Exception as exc:
                self._available = False
                logger.warning(
                    "Presidio PHI engine unavailable; passing text through unchanged: %s",
                    exc,
                )

    def _build_engine(self) -> None:
        from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from presidio_anonymizer import AnonymizerEngine

        nlp_config = {
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": settings.phi_spacy_model}],
        }
        nlp_engine = NlpEngineProvider(nlp_configuration=nlp_config).create_engine()
        analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])

        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity="MRN",
                patterns=[
                    Pattern(
                        "mrn_labeled",
                        r"\b(?:MRN|Medical Record(?:\s+Number)?)\s*[:#]?\s*[A-Z0-9-]{4,20}\b",
                        0.85,
                    ),
                ],
            )
        )
        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity="PATIENT_ID",
                patterns=[
                    Pattern(
                        "patient_id_labeled",
                        r"\b(?:Patient\s*ID|Patient\s*#)\s*[:#]?\s*[A-Z0-9-]{4,20}\b",
                        0.85,
                    ),
                ],
            )
        )
        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity="INSURANCE_ID",
                patterns=[
                    Pattern(
                        "insurance_id_labeled",
                        r"\b(?:Member\s*ID|Insurance\s*ID|Policy\s*#)\s*[:#]?\s*[A-Z0-9-]{4,20}\b",
                        0.85,
                    ),
                ],
            )
        )

        self._analyzer = analyzer
        self._anonymizer = AnonymizerEngine()

    def _label_for_entity(self, text: str, entity_type: str, start: int) -> str:
        if entity_type == "DATE_TIME":
            window = text[max(0, start - 40): start]
            if DOB_CONTEXT.search(window):
                return "DOB"
            return "DATE"
        return PRESIDIO_TO_LABEL.get(entity_type, entity_type)

    @staticmethod
    def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
        if not spans:
            return []
        merged: list[tuple[int, int]] = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        return merged

    def _find_catalog_whitelist_spans(self, text: str) -> list[tuple[int, int]]:
        spans: list[tuple[int, int]] = []
        for term in catalog_whitelist.get_terms():
            for match in re.finditer(re.escape(term), text, flags=re.IGNORECASE):
                spans.append((match.start(), match.end()))
        return self._merge_spans(spans)

    @staticmethod
    def _overlaps_span(start: int, end: int, protected_spans: list[tuple[int, int]]) -> bool:
        return any(start < span_end and end > span_start for span_start, span_end in protected_spans)

    def anonymize_text(self, text: str) -> PhiResult:
        if not text:
            return PhiResult(contains_phi=False, anonymized_text=text)

        if not self.enabled:
            return PhiResult(contains_phi=False, anonymized_text=text)

        self._ensure_engine()
        if not self._available or self._analyzer is None or self._anonymizer is None:
            return PhiResult(contains_phi=False, anonymized_text=text)

        try:
            from presidio_anonymizer.entities import OperatorConfig

            whitelist_spans = self._find_catalog_whitelist_spans(text)

            results = self._analyzer.analyze(
                text=text,
                language="en",
                entities=ANALYZER_ENTITIES,
            )
            if not results:
                return PhiResult(contains_phi=False, anonymized_text=text)

            operators: dict[str, Any] = {}
            detected: list[DetectedEntity] = []
            adjusted_results = []

            for result in results:
                if (
                    whitelist_spans
                    and result.entity_type in _WHITELIST_SPAN_ENTITY_TYPES
                    and self._overlaps_span(result.start, result.end, whitelist_spans)
                ):
                    continue

                label = self._label_for_entity(text, result.entity_type, result.start)
                entity_type = result.entity_type
                if entity_type == "DATE_TIME" and label == "DOB":
                    entity_type = "DOB"

                from presidio_analyzer import RecognizerResult

                adjusted_results.append(
                    RecognizerResult(
                        entity_type=entity_type,
                        start=result.start,
                        end=result.end,
                        score=result.score,
                    )
                )
                placeholder = PLACEHOLDER_BY_LABEL.get(label, f"<{label}>")
                operators[entity_type] = OperatorConfig("replace", {"new_value": placeholder})
                detected.append(
                    DetectedEntity(
                        type=label,
                        original=text[result.start : result.end],
                        placeholder=placeholder,
                    )
                )

            if not adjusted_results:
                return PhiResult(contains_phi=False, anonymized_text=text)

            anonymized = self._anonymizer.anonymize(
                text=text,
                analyzer_results=adjusted_results,
                operators=operators,
            )

            return PhiResult(
                contains_phi=True,
                anonymized_text=anonymized.text,
                detected_entities=detected,
            )
        except Exception as exc:
            logger.warning("PHI anonymization failed; using original text: %s", exc)
            return PhiResult(contains_phi=False, anonymized_text=text)

    async def anonymize_text_async(self, text: str) -> PhiResult:
        return await asyncio.to_thread(self.anonymize_text, text)

    async def prepare_chat_inputs(
        self,
        message: str,
        history: list[dict[str, str]],
        lab_context: str | None,
    ) -> PreparedChatInputs:
        if not self.enabled:
            return PreparedChatInputs(
                message=message,
                history=history,
                lab_context=lab_context,
                contains_phi=False,
                entity_type_counts={},
            )

        texts_to_scan: list[tuple[str, str, int | None]] = [("message", message, None)]
        for idx, item in enumerate(history):
            if item.get("role") == "user" and item.get("content"):
                texts_to_scan.append(("history", item["content"], idx))
        if lab_context:
            texts_to_scan.append(("lab_context", lab_context, None))

        results = await asyncio.gather(
            *[self.anonymize_text_async(entry[1]) for entry in texts_to_scan]
        )

        new_message = message
        new_history = [dict(h) for h in history]
        new_lab_context = lab_context
        contains_phi = False
        merged_counts: dict[str, int] = {}

        for (kind, _raw, idx), result in zip(texts_to_scan, results):
            if result.contains_phi:
                contains_phi = True
            for entity_type, count in result.entity_type_counts.items():
                merged_counts[entity_type] = merged_counts.get(entity_type, 0) + count

            if kind == "message":
                new_message = result.anonymized_text
            elif kind == "history" and idx is not None:
                new_history[idx]["content"] = result.anonymized_text
            elif kind == "lab_context":
                new_lab_context = result.anonymized_text

        return PreparedChatInputs(
            message=new_message,
            history=new_history,
            lab_context=new_lab_context,
            contains_phi=contains_phi,
            entity_type_counts=merged_counts,
        )


phi_service = PhiService()
