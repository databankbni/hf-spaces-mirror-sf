from __future__ import annotations

import json
from typing import Any

from app.config import DATA_DIR
from app.services.catalog import catalog_service
from app.services.symptom_router import symptom_router

PLAYBOOK_FILE = DATA_DIR / "conversation_playbook.json"
ONBOARDING_FILE = DATA_DIR / "onboarding.json"


class ConversationService:
    def __init__(self) -> None:
        self._playbook: dict[str, Any] = {}
        self._onboarding: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        if PLAYBOOK_FILE.exists():
            self._playbook = json.loads(PLAYBOOK_FILE.read_text(encoding="utf-8"))
        if ONBOARDING_FILE.exists():
            self._onboarding = json.loads(ONBOARDING_FILE.read_text(encoding="utf-8"))

    def count_user_messages(self, history: list[dict[str, str]], current_message: str) -> int:
        count = sum(1 for h in history if h.get("role") == "user")
        if current_message.strip():
            count += 1
        return count

    def get_stages(self) -> list[dict[str, Any]]:
        self._load()
        return self._playbook.get("stages", [])

    def get_stage(self, history: list[dict[str, str]], current_message: str) -> dict[str, Any]:
        self._load()
        stages = sorted(
            self._playbook.get("stages", []),
            key=lambda s: s.get("min_user_messages", 0),
            reverse=True,
        )
        user_count = self.count_user_messages(history, current_message)
        for stage in stages:
            if user_count >= stage.get("min_user_messages", 1):
                return stage
        return stages[-1] if stages else {
            "id": "clarify",
            "allow_recommendations": False,
            "allow_tools": False,
            "allow_catalog_context": False,
            "instruction": "",
        }

    def can_recommend(self, history: list[dict[str, str]], current_message: str) -> bool:
        return bool(self.get_effective_permissions(history, current_message).get("can_recommend"))

    def allow_tools(self, history: list[dict[str, str]], current_message: str) -> bool:
        return bool(self.get_effective_permissions(history, current_message).get("allow_tools"))

    def allow_catalog_context(self, history: list[dict[str, str]], current_message: str) -> bool:
        return bool(self.get_effective_permissions(history, current_message).get("allow_catalog_context"))

    def detect_query_intent(self, current_message: str) -> dict[str, Any] | None:
        self._load()
        text = symptom_router._normalize_query(current_message)
        intents = self._playbook.get("query_intents", [])
        best: dict[str, Any] | None = None
        best_len = 0
        for intent in intents:
            for match_msg in intent.get("match_messages", []):
                needle = match_msg.lower()
                if self._message_matches_intent(text, needle) and len(needle) > best_len:
                    best = intent
                    best_len = len(needle)
        return best

    @staticmethod
    def _message_matches_intent(text: str, needle: str) -> bool:
        if not needle:
            return False
        if text == needle:
            return True
        if text.startswith(needle + " ") or text.endswith(" " + needle):
            return True
        return f" {needle} " in f" {text} "

    def get_effective_permissions(
        self, history: list[dict[str, str]], current_message: str
    ) -> dict[str, Any]:
        self._load()
        stage = self.get_stage(history, current_message)
        intent = self.detect_query_intent(current_message)
        if intent and intent.get("response_mode") == "direct_catalog":
            return {
                "can_recommend": bool(intent.get("allow_recommendations", False)),
                "allow_tools": bool(intent.get("allow_tools", True)),
                "allow_catalog_context": bool(intent.get("allow_catalog_context", True)),
                "max_tokens": int(intent.get("max_tokens", 350)),
                "query_intent": intent,
                "use_current_message_routing": True,
                "direct_answer": True,
                "stage_id": "direct_answer",
            }
        try:
            stage_max_tokens = max(80, int(stage.get("max_tokens", 450)))
        except (TypeError, ValueError):
            stage_max_tokens = 450
        return {
            "can_recommend": bool(stage.get("allow_recommendations", False)),
            "allow_tools": bool(stage.get("allow_tools", False)),
            "allow_catalog_context": bool(stage.get("allow_catalog_context", False)),
            "max_tokens": stage_max_tokens,
            "query_intent": intent,
            "use_current_message_routing": False,
            "direct_answer": False,
            "stage_id": stage.get("id"),
        }

    def get_max_tokens(self, history: list[dict[str, str]], current_message: str) -> int:
        return int(self.get_effective_permissions(history, current_message).get("max_tokens", 450))

    def detect_priority(
        self, history: list[dict[str, str]], current_message: str
    ) -> dict[str, Any] | None:
        self._load()
        priorities = self._playbook.get("priorities", [])
        onboarding_priorities = self._onboarding.get("priorities", [])

        user_texts: list[str] = [
            symptom_router._normalize_query(h.get("content", ""))
            for h in history
            if h.get("role") == "user"
        ]
        user_texts.append(symptom_router._normalize_query(current_message))

        for text in user_texts:
            for priority in priorities:
                for match_msg in priority.get("match_messages", []):
                    if match_msg.lower() in text:
                        return priority
            for ob in onboarding_priorities:
                msg = ob.get("message", "").lower()
                if msg and msg in text:
                    for priority in priorities:
                        if any(
                            m.lower() in msg or msg in m.lower()
                            for m in priority.get("match_messages", [])
                        ):
                            return priority

        return None

    def get_priority_routing(self, priority: dict[str, Any] | None) -> dict[str, Any]:
        if not priority:
            return {"primary": None, "secondary": [], "bundle": None}

        primary_id = priority.get("primary_program_id")
        secondary_ids = priority.get("secondary_program_ids", [])
        bundle_id = priority.get("bundle_id")

        primary = catalog_service.get_by_id(primary_id) if primary_id else None
        secondary = [
            catalog_service.get_by_id(sid)
            for sid in secondary_ids
            if catalog_service.get_by_id(sid)
        ]
        bundle = catalog_service.get_by_id(bundle_id) if bundle_id else None

        return {
            "primary": catalog_service.to_summary(primary) if primary else None,
            "secondary": [catalog_service.to_summary(s) for s in secondary if s],
            "bundle": catalog_service.to_summary(bundle) if bundle else None,
            "priority_id": priority.get("id"),
        }

    def _match_objections(self, message: str, priority: dict[str, Any] | None) -> list[str]:
        if not priority:
            return []
        text = message.lower()
        guidance: list[str] = []
        for handler in priority.get("objection_handlers", []):
            for trigger in handler.get("triggers", []):
                if trigger.lower() in text:
                    g = handler.get("response_guidance", "")
                    if g and g not in guidance:
                        guidance.append(g)
        return guidance

    def _match_not_offered(self, message: str, priority: dict[str, Any] | None) -> str | None:
        text = message.lower()
        if priority:
            for alias in priority.get("not_offered_aliases", []):
                if alias.lower() in text:
                    redirect_id = priority.get("redirect_program_id")
                    item = catalog_service.get_by_id(redirect_id) if redirect_id else None
                    if item:
                        return (
                            f"Product '{alias}' is not offered on ARYVV. "
                            f"Suggest **{item.get('name')}** as the closest physician-supervised alternative."
                        )
        not_offered = catalog_service.get_not_offered(message)
        if not_offered:
            return f"NOT OFFERED: {not_offered.get('name')} — {not_offered.get('note', '')}"
        return None

    def _length_constraints(self, stage: dict[str, Any]) -> list[str]:
        lines: list[str] = ["## Length constraints (strict)"]
        max_sentences = stage.get("max_sentences")
        max_words = stage.get("max_words")
        if max_sentences:
            lines.append(f"- Use at most {max_sentences} sentences total.")
        if max_words:
            lines.append(f"- Use at most {max_words} words total.")
        lines.append("- End with exactly ONE question.")
        lines.append("- Do NOT copy example phrases verbatim from this prompt.")
        return lines

    def _off_menu_context(self, templates: dict[str, str]) -> list[str]:
        off_menu = self._playbook.get("off_menu", {})
        parts: list[str] = ["\n## Off-menu goal (no standard priority matched)"]
        instruction = off_menu.get("instruction", "")
        if instruction:
            parts.append(instruction)
        labels = [
            p.get("label", "")
            for p in self._onboarding.get("priorities", [])
            if p.get("label")
        ]
        if labels:
            parts.append("Standard priorities to reference if helpful: " + " | ".join(labels))
        key = off_menu.get("redirect_template_key", "")
        if key and key in templates:
            parts.append(f"Example clarify tone (do not copy verbatim): {templates[key]}")
        return parts

    def build_stage_context(
        self,
        history: list[dict[str, str]],
        current_message: str,
        templates: dict[str, str],
    ) -> str:
        self._load()
        permissions = self.get_effective_permissions(history, current_message)
        stage = self.get_stage(history, current_message)
        priority = self.detect_priority(history, current_message)
        intent = permissions.get("query_intent")
        user_count = self.count_user_messages(history, current_message)

        stage_id = permissions.get("stage_id") or stage.get("id", "unknown")
        parts = [
            "## Conversation phase",
            f"Stage: {str(stage_id).upper()}",
            f"User messages (including current): {user_count}",
            f"Allow program recommendations: {permissions.get('can_recommend', False)}",
        ]

        if intent:
            mode = intent.get("response_mode", "")
            if mode == "direct_catalog":
                parts.append("\n## Direct question mode")
                instruction = intent.get("instruction", "")
                if instruction:
                    parts.append(instruction)
                parts.append(
                    "Answer the user's specific question first using catalog data. "
                    "Do not push unrelated programs from earlier in the conversation."
                )
            else:
                parts.append("\n## Intent-specific reply")
                instruction = intent.get("instruction", "")
                if instruction:
                    parts.append(instruction)
                parts.extend(self._length_constraints(stage))
        else:
            instruction = stage.get("instruction", "")
            if instruction:
                parts.append(instruction)
            parts.extend(self._length_constraints(stage))

        if priority:
            parts.append(f"\n## User priority track: {priority.get('id', '')}")
            empathy = priority.get("empathy_ack", "")
            if empathy and stage.get("id") == "clarify":
                parts.append(f"Empathy tone (paraphrase, do not copy verbatim): {empathy}")
            if stage.get("id") == "clarify":
                parts.append(f"Clarifying question theme: {priority.get('clarifying_question', '')}")
                options = priority.get("clarifying_options", [])
                if options:
                    parts.append("Offer these options: " + " | ".join(options))
            if stage.get("id") == "explore":
                for key, prompt in priority.get("blocker_prompts", {}).items():
                    if key.replace("_", " ") in current_message.lower() or key in current_message.lower():
                        parts.append(f"Blocker angle: {prompt}")
            cta = priority.get("cta", {})
            if stage.get("id") == "recommend" and cta:
                parts.append(
                    f"CTA options: {cta.get('program_page_label', '')} OR {cta.get('eligibility_label', '')}"
                )
        else:
            if intent and intent.get("response_mode") == "greeting":
                parts.append("\n## Greeting only — do not assume a health goal")
            else:
                parts.extend(self._off_menu_context(templates))

        objections = self._match_objections(current_message, priority)
        if objections:
            parts.append("\n## Objection handling guidance")
            for g in objections:
                parts.append(f"- {g}")

        not_offered = self._match_not_offered(current_message, priority)
        if not_offered:
            parts.append(f"\n## Not-offered redirect\n{not_offered}")

        return "\n".join(parts)

    def get_onboarding_config(self) -> dict[str, Any]:
        self._load()
        persona = self._playbook.get("persona", {})
        priorities_raw = self._onboarding.get("priorities") or []

        recommend_stage = next(
            (s for s in self._playbook.get("stages", []) if s.get("allow_recommendations")),
            {},
        )
        min_msgs = recommend_stage.get("min_user_messages", 4)

        intro = persona.get("intro", self._onboarding.get("greeting", ""))
        priority_question = self._onboarding.get("priority_question", "")
        greeting = intro
        if priority_question and priority_question.lower() not in intro.lower():
            greeting = f"{intro}\n\n{priority_question}"

        return {
            "greeting": greeting,
            "persona_title": persona.get("title", ""),
            "priorities": priorities_raw,
            "min_user_messages_before_recommendations": min_msgs,
            "reprompt_priorities_after_free_text": self._onboarding.get(
                "reprompt_priorities_after_free_text", True
            ),
        }

    def get_stage_fallback_key(self, history: list[dict[str, str]], current_message: str) -> str:
        intent = self.detect_query_intent(current_message)
        if intent and intent.get("template_key"):
            return intent["template_key"]
        stage = self.get_stage(history, current_message)
        if not self.detect_priority(history, current_message):
            off_menu = self._playbook.get("off_menu", {})
            if intent and intent.get("response_mode") == "greeting":
                key = off_menu.get("greeting_template_key")
                if key:
                    return key
            key = off_menu.get("redirect_template_key")
            if key:
                return key
        return stage.get("fallback_template_key", "discovery_offline_follow_up")


conversation_service = ConversationService()
