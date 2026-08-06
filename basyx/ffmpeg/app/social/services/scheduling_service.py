from datetime import timezone

from app.social.repositories.posts import PostRepository
from app.social.schemas.scheduling import SocialScheduleCreate, SocialScheduleView
from app.social.services.media_asset_service import SocialMediaAssetService


class SchedulingService:
    def __init__(self, posts: PostRepository, media_assets: SocialMediaAssetService) -> None:
        self.posts = posts
        self.media_assets = media_assets

    async def schedule(self, workspace_id: str, post_id: str, payload: SocialScheduleCreate) -> SocialScheduleView:
        post, _ = await self.posts.get(workspace_id, post_id)
        await self.media_assets.assert_owned_and_readable(workspace_id, post.media_asset_id)
        schedule = await self.posts.upsert_schedule(
            workspace_id,
            post_id,
            scheduled_at=payload.scheduled_at.astimezone(timezone.utc),
            timezone_name=payload.timezone,
        )
        return SocialScheduleView.model_validate(schedule)
