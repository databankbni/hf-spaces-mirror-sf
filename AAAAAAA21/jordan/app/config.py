from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND_ROOT / ".env"), env_file_encoding="utf-8")

    openai_api_key: str = ""
    openai_model: str = "gpt-5.4-mini"
    cors_origins: str = "http://127.0.0.1:8765,http://localhost:8765"
    base_url: str = "https://aryvv-staging.web.app"
    max_tool_rounds: int = 3
    max_history: int = 10
    max_upload_bytes: int = 10 * 1024 * 1024
    phi_anonymization_enabled: bool = True
    phi_spacy_model: str = "en_core_web_sm"
    phi_warmup_on_start: bool = False
    firebase_enabled: bool = True
    firebase_project_id: str = "lyvvn-7f065"
    firebase_service_account_path: str = ""
    firebase_service_account_json: str = ""
    firebase_orders_collection: str = "orders"
    firebase_conversations_collection: str = "aiConversations"
    conversation_logging_enabled: bool = True
    # Live human support: toggle, soft-score threshold, and optional fixed handoff reply.
    human_handoff_enabled: bool = True
    human_handoff_soft_threshold: int = 3
    human_handoff_message: str = ""
    firebase_id_token: str = ""
    firebase_api_key: str = ""
    firebase_email: str = ""
    firebase_password: str = ""
    firebase_refresh_token: str = ""
    firebase_credentials_env_path: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_openai_api_key(self) -> str:
        key = self.openai_api_key.strip()
        if not key or key.startswith("your_"):
            return ""
        return key


settings = Settings()

