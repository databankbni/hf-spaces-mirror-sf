from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from app.config import DATA_DIR, settings
from app.services.catalog import catalog_service
from app.services.conversation_service import conversation_service
from app.services.llm_client import llm_client
from app.services.rag import rag_service
from app.services.symptom_router import symptom_router
from app.services.tools import TOOL_DEFINITIONS, execute_tool

PROMPT_FILE = Path(__file__).resolve().parent.parent / "prompts" / "system_prompt.txt"
DISCLAIMERS_FILE = DATA_DIR / "disclaimers.json"
TEMPLATES_FILE = DATA_DIR / "chat_templates.json"

_INVISIBLE_CHARS = re.compile(r"[\u200b-\u200d\ufeff\u00ad\ufeff]")


class ChatService:
    def __init__(self) -> None:
        self.system_prompt = self._load_system_prompt()
        self._templates: dict[str, str] = {}
        self._disclaimers: dict[str, str] = {}
        self._load_templates()
        self._load_disclaimers()

    def _load_disclaimers(self) -> None:
        if DISCLAIMERS_FILE.exists():
            self._disclaimers = json.loads(DISCLAIMERS_FILE.read_text(encoding="utf-8"))

    def _load_templates(self) -> None:
        if TEMPLATES_FILE.exists():
            self._templates = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))

    def _load_system_prompt(self) -> str:
        base = PROMPT_FILE.read_text(encoding="utf-8") if PROMPT_FILE.exists() else ""
        if DISCLAIMERS_FILE.exists():
            disclaimers = json.loads(DISCLAIMERS_FILE.read_text(encoding="utf-8"))
            disclaimer_text = "\n".join(f"- {v}" for v in disclaimers.values())
            base += f"\n\n## Legal disclaimers\n{disclaimer_text}\n"
        return base

    @staticmethod
    def _sanitize_assistant_message(msg: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            clean["tool_calls"] = msg["tool_calls"]
        return clean

    @staticmethod
    def _normalize_reply(text: str | None) -> str:
        if not text:
            return ""
        return _INVISIBLE_CHARS.sub("", text).strip()

    @staticmethod
    def _format_template(template: str, **kwargs: str) -> str:
        result = template
        for key, value in kwargs.items():
            result = result.replace(f"{{{key}}}", value or "")
        return result

    def _default_eligibility_url(self) -> str:
        return f"{settings.base_url}/eligibility"

    def _resolve_eligibility_url(self, routing: dict[str, Any], recommendations: list[dict]) -> str:
        primary = routing.get("primary")
        if primary and primary.get("eligibility_url"):
            return primary["eligibility_url"]
        if recommendations and recommendations[0].get("eligibility_url"):
            return recommendations[0]["eligibility_url"]
        return self._default_eligibility_url()

    def _item_line(self, item: dict[str, Any], template_key: str) -> str:
        template = self._templates.get(template_key, "")
        if not template:
            return ""
        return self._format_template(
            template,
            name=item.get("name", ""),
            price_from=item.get("price_from", ""),
            description=item.get("description", item.get("tagline", "")),
        )

    def _build_direct_answer(self, intent: dict[str, Any]) -> str:
        intent_id = intent.get("id", "")
        template_key = intent.get("template_key", "")
        template = self._templates.get(template_key, "")
        if not template:
            return ""

        if intent_id == "catalog_overview":
            programs = catalog_service.list_programs(limit=12)
            program_list = "\n".join(
                f"- **{p.get('name', '')}** ({p.get('price_from', 'N/A')})"
                for p in programs
            )
            return self._format_template(template, program_list=program_list)

        if intent_id == "peptide_list":
            program_id = intent.get("catalog_program_id", "peptides")
            item = catalog_service.get_by_id(program_id)
            treatments = catalog_service.get_program_treatments(program_id)
            treatments_str = ", ".join(treatments) if treatments else "physician-selected peptides"
            return self._format_template(
                template,
                program_name=item.get("name", "Peptides") if item else "Peptides",
                price_from=item.get("price_from", "") if item else "",
                treatments=treatments_str,
            )

        if intent_id == "cheapest_price":
            cheapest = catalog_service.get_cheapest_programs(limit=3)
            items = "\n".join(
                f"- **{p.get('name', '')}** starting at {p.get('price_from', 'N/A')}"
                for p in cheapest
            )
            return self._format_template(template, items=items)

        return template

    def _build_priority_clarify_fallback(
        self, history: list[dict[str, str]], message: str
    ) -> str:
        priority = conversation_service.detect_priority(history, message)
        stage = conversation_service.get_stage(history, message)
        if not priority or stage.get("id") != "clarify":
            return ""

        parts: list[str] = []
        empathy = priority.get("empathy_ack", "")
        if empathy:
            parts.append(empathy)
        question = priority.get("clarifying_question", "")
        options = priority.get("clarifying_options", [])
        if question:
            parts.append(question)
        if options:
            opts = " | ".join(options)
            parts.append(f"Options: {opts}")
        return " ".join(parts)

    def _synthesize_reply(self, routing: dict[str, Any], recommendations: list[dict]) -> str:
        parts: list[str] = []
        intro_key = "recommendations_intro" if recommendations else "offline_intro"
        intro = self._templates.get(intro_key, "")
        if intro:
            parts.append(intro)

        if routing.get("not_offered"):
            not_offered_line = self._templates.get("not_offered_line", "")
            if not_offered_line:
                parts.append(
                    self._format_template(not_offered_line, not_offered=routing["not_offered"])
                )

        primary = routing.get("primary")
        items_to_describe: list[tuple[dict[str, Any], str]] = []

        if recommendations:
            for item in recommendations[:4]:
                if item.get("type") == "bundle":
                    items_to_describe.append((item, "bundle_line"))
                elif primary and item.get("id") == primary.get("id"):
                    items_to_describe.append((item, "primary_line"))
                else:
                    items_to_describe.append((item, "secondary_line"))
        else:
            if primary:
                items_to_describe.append((primary, "primary_line"))
            for sec in routing.get("secondary", [])[:2]:
                items_to_describe.append((sec, "secondary_line"))
            bundle = routing.get("bundle")
            if bundle:
                items_to_describe.append((bundle, "bundle_line"))

        for item, template_key in items_to_describe:
            line = self._item_line(item, template_key)
            if line:
                parts.append(line)

        eligibility_url = self._resolve_eligibility_url(routing, recommendations)
        footer = self._templates.get("eligibility_footer", "")
        if footer:
            parts.append(self._format_template(footer, eligibility_url=eligibility_url))

        eligibility_disclaimer = self._disclaimers.get("eligibility", "")
        if eligibility_disclaimer:
            parts.append(eligibility_disclaimer)

        return " ".join(parts)

    def _build_lab_context_message(self, lab_context: str | None) -> str | None:
        if not lab_context or not lab_context.strip():
            return None
        disclaimer = self._disclaimers.get(
            "lab_report",
            "Lab report content is for informational purposes only and is not a medical diagnosis.",
        )
        return f"## Lab report context (this request only)\n{lab_context.strip()}\n\n{disclaimer}"

    def _build_messages(
        self,
        message: str,
        history: list[dict[str, str]],
        context: str,
        stage_context: str,
        lab_context: str | None = None,
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "system", "content": context},
            {"role": "system", "content": stage_context},
        ]
        lab_message = self._build_lab_context_message(lab_context)
        if lab_message:
            messages.append({"role": "system", "content": lab_message})

        for h in history[-settings.max_history :]:
            role = h.get("role", "user")
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": h.get("content", "")})

        messages.append({"role": "user", "content": message})
        return messages

    def _resolve_routing(
        self,
        message: str,
        history: list[dict[str, str]],
        use_current_message_only: bool = False,
    ) -> dict[str, Any]:
        if use_current_message_only:
            return symptom_router.match(message)

        priority = conversation_service.detect_priority(history, message)
        if priority:
            playbook_routing = conversation_service.get_priority_routing(priority)
            symptom_routing = symptom_router.match(message)
            if not playbook_routing.get("primary"):
                return symptom_routing
            merged = {**symptom_routing, **playbook_routing}
            if symptom_routing.get("not_offered"):
                merged["not_offered"] = symptom_routing["not_offered"]
            return merged
        return symptom_router.match(message)

    def _build_context(
        self,
        message: str,
        routing: dict[str, Any],
        include_catalog: bool,
        query_intent: dict[str, Any] | None = None,
    ) -> str:
        if not include_catalog:
            return "## Pre-fetched context\nCatalog and knowledge excerpts withheld until recommendation stage."

        parts = ["## Pre-fetched context for this message"]

        if query_intent:
            intent_id = query_intent.get("id", "")
            if intent_id == "catalog_overview":
                parts.append(
                    f"All programs: {json.dumps(catalog_service.list_programs(limit=15))}"
                )
            elif intent_id == "peptide_list":
                program_id = query_intent.get("catalog_program_id", "peptides")
                item = catalog_service.get_by_id(program_id)
                treatments = catalog_service.get_program_treatments(program_id)
                if item:
                    parts.append(f"Peptides program: {json.dumps(catalog_service.to_summary(item))}")
                parts.append(f"Peptide compounds: {json.dumps(treatments)}")
            elif intent_id == "cheapest_price":
                parts.append(
                    f"Cheapest programs: {json.dumps(catalog_service.get_cheapest_programs(limit=5))}"
                )

        rag_chunks = rag_service.retrieve(message, top_k=3)
        catalog_hits = catalog_service.search(message, limit=3)

        if routing.get("primary"):
            parts.append(f"Primary match: {json.dumps(routing['primary'])}")
        if routing.get("secondary"):
            parts.append(f"Secondary matches: {json.dumps(routing['secondary'])}")
        if routing.get("bundle"):
            parts.append(f"Suggested bundle: {json.dumps(routing['bundle'])}")
        if routing.get("not_offered"):
            parts.append(f"NOT OFFERED: {routing['not_offered']}")

        not_offered = catalog_service.get_not_offered(message)
        if not_offered:
            parts.append(f"Product not in catalog: {json.dumps(not_offered)}")

        if catalog_hits:
            parts.append(f"Catalog search hits: {json.dumps([catalog_service.to_summary(c) for c in catalog_hits])}")

        if rag_chunks:
            parts.append("Knowledge base excerpts:")
            for i, chunk in enumerate(rag_chunks, 1):
                parts.append(f"--- Chunk {i} ---\n{chunk[:800]}")

        return "\n".join(parts)

    def _extract_recommendations(
        self,
        routing: dict,
        tool_results: list[dict],
        priority: dict | None,
        use_current_message_routing: bool = False,
    ) -> list[dict]:
        recs: list[dict] = []
        seen: set[str] = set()

        def add(item: dict | None) -> None:
            if item and item.get("id") and item["id"] not in seen:
                seen.add(item["id"])
                recs.append(item)

        if priority and not use_current_message_routing:
            playbook_routing = conversation_service.get_priority_routing(priority)
            add(playbook_routing.get("primary"))
            for s in playbook_routing.get("secondary", []):
                add(s)
            add(playbook_routing.get("bundle"))

        add(routing.get("primary"))
        for s in routing.get("secondary", []):
            add(s)
        add(routing.get("bundle"))

        for result in tool_results:
            if result.get("type") == "search_catalog":
                for item in result.get("data", []):
                    add(item)

        return recs[:4]

    def _resolve_fallback_reply(
        self,
        history: list[dict[str, str]],
        message: str,
        query_intent: dict[str, Any] | None,
        direct_answer: bool,
        can_recommend: bool,
        routing: dict[str, Any],
        recommendations: list[dict],
    ) -> str:
        if query_intent and query_intent.get("template_key") and not direct_answer:
            template = self._templates.get(query_intent["template_key"], "")
            if template:
                return template

        if direct_answer and query_intent:
            return self._build_direct_answer(query_intent)

        if can_recommend:
            return self._synthesize_reply(routing, recommendations)

        clarify = self._build_priority_clarify_fallback(history, message)
        if clarify:
            return clarify

        fallback_key = conversation_service.get_stage_fallback_key(history, message)
        return self._templates.get(fallback_key, "") or self._templates.get(
            "discovery_offline_follow_up", ""
        )

    def _offline_reply(
        self,
        message: str,
        routing: dict[str, Any],
        history: list[dict[str, str]],
    ) -> dict[str, Any]:
        permissions = conversation_service.get_effective_permissions(history, message)
        can_recommend = permissions["can_recommend"]
        direct_answer = permissions.get("direct_answer", False)
        query_intent = permissions.get("query_intent")
        use_current_routing = permissions.get("use_current_message_routing", False)
        priority = conversation_service.detect_priority(history, message)
        recommendations: list[dict] = []

        if can_recommend:
            recommendations = self._extract_recommendations(
                routing, [], priority, use_current_message_routing=use_current_routing
            )

        reply = self._resolve_fallback_reply(
            history,
            message,
            query_intent,
            direct_answer,
            can_recommend,
            routing,
            recommendations[:4],
        )

        if not reply:
            reply = self._templates.get("empty_reply_fallback", "")

        return {
            "reply": reply,
            "recommendations": recommendations[:4] if can_recommend else [],
            "cta_url": self._resolve_eligibility_url(routing, recommendations) if can_recommend else None,
            "conversation_stage": permissions.get("stage_id"),
            "can_recommend": can_recommend,
        }

    async def chat(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
        lab_context: str | None = None,
    ) -> dict[str, Any]:
        history = history or []
        self.system_prompt = self._load_system_prompt()
        self._load_templates()
        self._load_disclaimers()
        catalog_service._load()
        symptom_router._load()
        conversation_service._load()

        permissions = conversation_service.get_effective_permissions(history, message)
        can_recommend = permissions["can_recommend"]
        allow_tools = permissions["allow_tools"]
        allow_catalog = permissions["allow_catalog_context"]
        max_tokens = permissions["max_tokens"]
        query_intent = permissions.get("query_intent")
        direct_answer = permissions.get("direct_answer", False)
        use_current_routing = permissions.get("use_current_message_routing", False)

        routing = self._resolve_routing(
            message, history, use_current_message_only=use_current_routing
        )
        priority = conversation_service.detect_priority(history, message)

        if not llm_client.is_available:
            return self._offline_reply(message, routing, history)

        context = self._build_context(message, routing, allow_catalog, query_intent)
        stage_context = conversation_service.build_stage_context(history, message, self._templates)

        messages = self._build_messages(message, history, context, stage_context, lab_context)

        tool_results: list[dict] = []
        reply = ""
        tools = TOOL_DEFINITIONS if allow_tools else None

        for _ in range(settings.max_tool_rounds):
            response = await llm_client.chat_completion(messages, tools=tools, max_tokens=max_tokens)
            choice = response["choices"][0]
            msg = choice["message"]

            if msg.get("tool_calls"):
                messages.append(self._sanitize_assistant_message(msg))
                for tc in msg["tool_calls"]:
                    fn = tc["function"]
                    name = fn["name"]
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    result_str = execute_tool(name, args)
                    if name == "search_catalog":
                        tool_results.append({"type": name, "data": json.loads(result_str)})
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": result_str,
                    })
                continue

            reply = self._normalize_reply(msg.get("content"))
            break

        if not reply:
            final_response = await llm_client.chat_completion(messages, max_tokens=max_tokens)
            final_msg = final_response["choices"][0]["message"]
            reply = self._normalize_reply(final_msg.get("content"))

        recommendations = (
            self._extract_recommendations(
                routing, tool_results, priority, use_current_message_routing=use_current_routing
            )
            if can_recommend
            else []
        )

        if not reply:
            reply = self._resolve_fallback_reply(
                history,
                message,
                query_intent,
                direct_answer,
                can_recommend,
                routing,
                recommendations,
            )

        if not reply:
            reply = self._templates.get("empty_reply_fallback", "")

        cta_url = self._resolve_eligibility_url(routing, recommendations) if can_recommend else None

        return {
            "reply": reply,
            "recommendations": recommendations,
            "cta_url": cta_url,
            "conversation_stage": permissions.get("stage_id"),
            "can_recommend": can_recommend,
        }

    @staticmethod
    def _stream_chunks(text: str, size: int = 16) -> list[str]:
        if not text:
            return []
        chunks: list[str] = []
        for i in range(0, len(text), size):
            chunks.append(text[i : i + size])
        return chunks

    def _build_stream_done_payload(
        self,
        reply: str,
        recommendations: list[dict],
        cta_url: str | None,
        can_recommend: bool,
        stage_id: str | None,
    ) -> dict[str, Any]:
        return {
            "done": True,
            "reply": reply,
            "recommendations": recommendations if can_recommend else [],
            "cta_url": cta_url if can_recommend else None,
            "can_recommend": can_recommend,
            "conversation_stage": stage_id,
        }

    async def chat_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
        lab_context: str | None = None,
    ) -> AsyncIterator[str]:
        history = history or []
        self.system_prompt = self._load_system_prompt()
        self._load_templates()
        self._load_disclaimers()
        catalog_service._load()
        symptom_router._load()
        conversation_service._load()

        permissions = conversation_service.get_effective_permissions(history, message)
        can_recommend = permissions["can_recommend"]
        allow_tools = permissions["allow_tools"]
        allow_catalog = permissions["allow_catalog_context"]
        max_tokens = permissions["max_tokens"]
        query_intent = permissions.get("query_intent")
        direct_answer = permissions.get("direct_answer", False)
        use_current_routing = permissions.get("use_current_message_routing", False)
        stage_id = permissions.get("stage_id")

        routing = self._resolve_routing(
            message, history, use_current_message_only=use_current_routing
        )
        priority = conversation_service.detect_priority(history, message)

        if not llm_client.is_available:
            result = self._offline_reply(message, routing, history)
            for chunk in self._stream_chunks(result["reply"]):
                yield f"data: {json.dumps({'token': chunk})}\n\n"
            yield f"data: {json.dumps(self._build_stream_done_payload(result['reply'], result['recommendations'], result.get('cta_url'), result['can_recommend'], result.get('conversation_stage')))}\n\n"
            return

        context = self._build_context(message, routing, allow_catalog, query_intent)
        stage_context = conversation_service.build_stage_context(history, message, self._templates)

        messages = self._build_messages(message, history, context, stage_context, lab_context)

        tool_results: list[dict] = []
        reply = ""
        tools = TOOL_DEFINITIONS if allow_tools else None

        if not allow_tools:
            async for token in llm_client.chat_completion_stream(messages, max_tokens=max_tokens):
                reply += token
                yield f"data: {json.dumps({'token': token})}\n\n"
        else:
            for _ in range(settings.max_tool_rounds):
                response = await llm_client.chat_completion(
                    messages, tools=tools, max_tokens=max_tokens
                )
                choice = response["choices"][0]
                msg = choice["message"]

                if msg.get("tool_calls"):
                    messages.append(self._sanitize_assistant_message(msg))
                    for tc in msg["tool_calls"]:
                        fn = tc["function"]
                        name = fn["name"]
                        try:
                            args = json.loads(fn.get("arguments") or "{}")
                        except json.JSONDecodeError:
                            args = {}
                        result_str = execute_tool(name, args)
                        if name == "search_catalog":
                            tool_results.append({"type": name, "data": json.loads(result_str)})
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": result_str,
                        })
                    continue

                reply = self._normalize_reply(msg.get("content"))
                break

            if not reply:
                async for token in llm_client.chat_completion_stream(
                    messages, max_tokens=max_tokens
                ):
                    reply += token
                    yield f"data: {json.dumps({'token': token})}\n\n"
            else:
                for chunk in self._stream_chunks(reply):
                    yield f"data: {json.dumps({'token': chunk})}\n\n"

        recommendations = (
            self._extract_recommendations(
                routing, tool_results, priority, use_current_message_routing=use_current_routing
            )
            if can_recommend
            else []
        )

        if not reply:
            reply = self._resolve_fallback_reply(
                history,
                message,
                query_intent,
                direct_answer,
                can_recommend,
                routing,
                recommendations,
            )
            for chunk in self._stream_chunks(reply):
                yield f"data: {json.dumps({'token': chunk})}\n\n"

        if not reply:
            reply = self._templates.get("empty_reply_fallback", "")

        cta_url = self._resolve_eligibility_url(routing, recommendations) if can_recommend else None
        yield f"data: {json.dumps(self._build_stream_done_payload(reply, recommendations, cta_url, can_recommend, stage_id))}\n\n"


chat_service = ChatService()
