from app.social.repositories.jobs import JobRepository
from app.social.schemas.jobs import SocialJobView


class JobService:
    def __init__(self, repository: JobRepository) -> None:
        self.repository = repository

    async def list(self, workspace_id: str, *, offset: int = 0, limit: int = 100) -> list[SocialJobView]:
        return [SocialJobView.from_record(record) for record in await self.repository.list(workspace_id, offset=offset, limit=limit)]

    async def get(self, workspace_id: str, job_id: str) -> SocialJobView:
        return SocialJobView.from_record(await self.repository.get(workspace_id, job_id))
