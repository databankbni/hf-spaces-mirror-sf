from __future__ import annotations

import json
from typing import Any

from app.services.catalog import catalog_service
from app.services.rag import rag_service
from app.services.symptom_router import symptom_router

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_catalog",
            "description": "Search ARYVV catalog for programs, bundles, IV/IM products, test kits, and bookings by keyword.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query e.g. weight loss, NAD+, peptides"},
                    "limit": {"type": "integer", "description": "Max results", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_program",
            "description": "Get full details of a catalog item by its ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {"type": "string", "description": "Catalog item ID e.g. weight-optimization"},
                },
                "required": ["item_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recommendations",
            "description": "Match user message to recommended programs using symptom/goal routing rules.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "User message describing goals or symptoms"},
                },
                "required": ["message"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": "Search ARYVV knowledge base for FAQs, program details, and product availability notes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Knowledge search query"},
                    "top_k": {"type": "integer", "default": 4},
                },
                "required": ["query"],
            },
        },
    },
]


def execute_tool(name: str, arguments: dict[str, Any]) -> str:
    if name == "search_catalog":
        results = catalog_service.search(arguments.get("query", ""), limit=arguments.get("limit", 5))
        return json.dumps([catalog_service.to_summary(r) for r in results])

    if name == "get_program":
        item = catalog_service.get_by_id(arguments.get("item_id", ""))
        if not item:
            not_offered = catalog_service.get_not_offered(arguments.get("item_id", ""))
            if not_offered:
                return json.dumps({"found": False, "not_offered": not_offered})
            return json.dumps({"found": False, "message": "Item not found in catalog"})
        return json.dumps({"found": True, "item": catalog_service.to_summary(item)})

    if name == "get_recommendations":
        msg = arguments.get("message", "")
        routing = symptom_router.match(msg)
        not_offered = catalog_service.get_not_offered(msg)
        if not_offered and not routing.get("primary"):
            routing["not_offered"] = not_offered["name"]
            routing["not_offered_note"] = not_offered["note"]
        return json.dumps(routing)

    if name == "search_knowledge":
        chunks = rag_service.retrieve(arguments.get("query", ""), top_k=arguments.get("top_k", 4))
        return json.dumps({"chunks": chunks})

    return json.dumps({"error": f"Unknown tool: {name}"})
