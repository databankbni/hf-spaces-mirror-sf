from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from app.mcp.registry import MCPRegistry
from app.security.context import auth_context
from app.social.schemas.posts import SocialPostCreate
from app.social.schemas.assets import SocialMediaAssetRegister
from app.social.schemas.scheduling import SocialScheduleCreate


def register_social_tools(server: FastMCP[Any], registry: MCPRegistry) -> None:
    """Register thin MCP transports over the shared SocialService facade."""

    def identity() -> str:
        context = auth_context.get()
        if context is None:  # _execute normally rejects this first.
            return ""
        return context.api_key_id

    @server.tool(
        name="social.list_providers",
        description="List registered social providers and their explicit capabilities.",
    )
    async def social_list_providers() -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            items = registry.container.social.accounts.list_providers()
            return {"providers": [item.model_dump(mode="json") for item in items]}

        return await registry.run_metadata_tool(
            "social.list_providers", action, required_scope="social:accounts:read"
        )

    @server.tool(
        name="social.get_capabilities",
        description="Get capabilities and implementation status for one provider.",
    )
    async def social_get_capabilities(provider: str) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            item = registry.container.social.accounts.get_provider(provider)
            return {"provider": item.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.get_capabilities", action, required_scope="social:accounts:read"
        )

    @server.tool(
        name="social.list_media_assets",
        description="List workspace-owned MediaRouter outputs registered for social publishing.",
    )
    async def social_list_media_assets(offset: int = 0, limit: int = 100) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            items = await social.media_assets.list(identity(), offset=offset, limit=limit)
            return {"assets": [item.model_dump(mode="json") for item in items]}

        return await registry.run_metadata_tool(
            "social.list_media_assets", action, required_scope="assets:read"
        )

    @server.tool(
        name="social.register_media_asset",
        description="Register an existing MediaRouter output UUID and filename for tenant-scoped social publishing.",
    )
    async def social_register_media_asset(request_id: str, filename: str) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            item = await social.media_assets.register(
                identity(),
                SocialMediaAssetRegister(request_id=request_id, filename=filename),
            )
            return {"asset": item.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.register_media_asset", action, required_scope="assets:write"
        )

    @server.tool(name="social.list_accounts", description="List workspace social accounts and connection states.")
    async def social_list_accounts(offset: int = 0, limit: int = 100) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            items = await social.accounts.list(identity(), offset=offset, limit=limit)
            return {"accounts": [item.model_dump(mode="json") for item in items]}

        return await registry.run_metadata_tool(
            "social.list_accounts", action, required_scope="social:accounts:read"
        )

    @server.tool(name="social.get_account", description="Get a tenant-owned social account.")
    async def social_get_account(account_id: str) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            item = await social.accounts.get(identity(), account_id)
            return {"account": item.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.get_account", action, required_scope="social:accounts:read"
        )

    @server.tool(name="social.create_post", description="Create a typed multi-target social post.")
    async def social_create_post(
        payload: dict[str, Any], idempotency_key: str | None = None
    ) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            user_id = identity()
            item = await social.publishing.create(
                workspace_id=user_id,
                user_id=user_id,
                payload=SocialPostCreate.model_validate(payload),
                idempotency_key=idempotency_key,
            )
            await social.audit.record(
                workspace_id=user_id,
                api_key_id=user_id,
                event_type="SOCIAL_POST_CREATED",
                social_post_id=item.id,
            )
            return {"post": item.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.create_post", action, required_scope="social:posts:write"
        )

    @server.tool(name="social.publish_post", description="Queue an idempotent social post publication.")
    async def social_publish_post(post_id: str, idempotency_key: str) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            jobs = await social.publishing.queue(
                identity(), post_id, idempotency_key=idempotency_key
            )
            return {"jobs": [job.model_dump(mode="json") for job in jobs]}

        return await registry.run_metadata_tool(
            "social.publish_post", action, required_scope="social:posts:publish"
        )

    @server.tool(name="social.schedule_post", description="Schedule a social post using an aware timestamp and IANA timezone.")
    async def social_schedule_post(
        post_id: str, scheduled_at: str, timezone: str
    ) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            schedule = await social.scheduling.schedule(
                identity(),
                post_id,
                SocialScheduleCreate(
                    scheduled_at=scheduled_at,  # type: ignore[arg-type]
                    timezone=timezone,
                ),
            )
            return {"schedule": schedule.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.schedule_post", action, required_scope="social:schedules:write"
        )

    @server.tool(name="social.cancel_post", description="Cancel a scheduled or active social post.")
    async def social_cancel_post(post_id: str) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            item = await social.publishing.cancel(identity(), post_id)
            return {"post": item.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.cancel_post", action, required_scope="social:posts:write"
        )

    @server.tool(name="social.get_post", description="Get a multi-target social post and target states.")
    async def social_get_post(post_id: str) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            item = await social.publishing.get(identity(), post_id)
            return {"post": item.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.get_post", action, required_scope="social:posts:read"
        )

    @server.tool(name="social.get_job", description="Get a durable social publishing job.")
    async def social_get_job(job_id: str) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            item = await social.jobs.get(identity(), job_id)
            return {"job": item.model_dump(mode="json")}

        return await registry.run_metadata_tool(
            "social.get_job", action, required_scope="social:posts:read"
        )

    @server.tool(name="social.get_analytics", description="Get normalized metrics for an account or post.")
    async def social_get_analytics(
        resource: Literal["account", "post"], resource_id: str
    ) -> dict[str, Any]:
        async def action() -> dict[str, Any]:
            social = registry.container.social
            social.ensure_ready()
            if resource == "account":
                return await social.analytics.account(identity(), resource_id)
            return await social.analytics.post(identity(), resource_id)

        return await registry.run_metadata_tool(
            "social.get_analytics", action, required_scope="social:analytics:read"
        )
