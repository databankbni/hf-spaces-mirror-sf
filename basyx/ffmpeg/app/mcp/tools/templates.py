from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app.mcp.registry import MCPRegistry, MediaInput


def register_template_tools(server: FastMCP[Any], registry: MCPRegistry) -> None:
    """Register YAML template discovery and execution tools."""

    @server.tool(description="List all dynamically loaded media template versions.")
    async def list_templates(category: str | None = None) -> dict[str, Any]:
        """Return template metadata, parameters, and examples."""

        async def action() -> dict[str, Any]:
            templates = registry.container.template_registry.list_templates(category)
            return {"templates": templates, "count": len(templates)}

        return await registry.run_metadata_tool("list_templates", action)

    @server.tool(description="Return complete details for id, id@version, or id@latest.")
    async def template_details(template: str) -> dict[str, Any]:
        """Return one template's metadata and operation pipeline."""

        async def action() -> dict[str, Any]:
            return {"template": registry.container.template_registry.template_details(template)}

        return await registry.run_metadata_tool("template_details", action)

    @server.tool(description="Execute a versioned YAML template using the shared media resolver.")
    async def run_template(
        template: str,
        input: MediaInput | None = None,
        inputs: list[MediaInput] | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run a template with exactly one input object or an input list."""
        return await registry.run_template(template, input, inputs, parameters)

    @server.tool(description="List media template categories discovered from YAML.")
    async def template_categories() -> dict[str, Any]:
        """Return dynamic template category names."""

        async def action() -> dict[str, Any]:
            return {"categories": registry.container.template_registry.categories()}

        return await registry.run_metadata_tool("template_categories", action)
