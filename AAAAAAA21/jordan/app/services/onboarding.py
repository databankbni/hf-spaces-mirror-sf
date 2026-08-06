from __future__ import annotations

from app.services.conversation_service import conversation_service


class OnboardingService:
    def get_config(self) -> dict:
        return conversation_service.get_onboarding_config()

    def min_user_messages(self) -> int:
        config = self.get_config()
        return config.get("min_user_messages_before_recommendations", 4)

    def discovery_instruction(self) -> str:
        return ""

    def count_user_messages(self, history: list[dict[str, str]], current_message: str) -> int:
        return conversation_service.count_user_messages(history, current_message)

    def can_recommend(self, history: list[dict[str, str]], current_message: str) -> bool:
        return conversation_service.can_recommend(history, current_message)


onboarding_service = OnboardingService()
