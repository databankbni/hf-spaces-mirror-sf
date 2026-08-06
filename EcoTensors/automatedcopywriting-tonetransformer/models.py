from pydantic import BaseModel, Field, model_validator
from typing import List, Optional, Any

PLATFORM_LIMITS = {
    "instagram": 2200,
    "linkedin": 3000,
    "email": 5000,
    "twitter": 280,
    "x": 280
}

class MarketingCopy(BaseModel):
    platform: str = Field(description="The target platform (e.g. linkedin, instagram, email, twitter)")
    headline: str = Field(description="Platform-appropriate hook, headline, or email subject line")
    body_content: str = Field(description="The primary marketing copy text")
    call_to_action: str = Field(description="Call to action directing the user what to do next")
    hashtags: List[str] = Field(default_factory=list, description="Relevant hashtags (empty for email, max 2 for twitter)")
    character_count: int = Field(description="The exact character length of the body_content")

    @model_validator(mode="before")
    @classmethod
    def sanitize_and_truncate(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Safe platform extraction
            platform_raw = data.get("platform", "")
            if platform_raw:
                platform_lower = str(platform_raw).lower().strip()
                data["platform"] = platform_lower
                
                # Check platform limits
                limit = PLATFORM_LIMITS.get(platform_lower)
                body = data.get("body_content")
                if limit and body:
                    body_str = str(body)
                    if len(body_str) > limit:
                        # Automatically truncate with trailing ellipsis to fit platform limits
                        truncated_body = body_str[:limit - 3] + "..."
                        data["body_content"] = truncated_body
                
                # Enforce exact character count sync
                if "body_content" in data:
                    data["character_count"] = len(data["body_content"])
                    
        return data

    @model_validator(mode="after")
    def validate_platform_and_length(self) -> 'MarketingCopy':
        platform_lower = self.platform.lower()
        actual_len = len(self.body_content)
        self.character_count = actual_len

        # Self-healing cleanups for invalid hashtags (resiliency for small local models)
        if platform_lower == "email" and len(self.hashtags) > 0:
            self.hashtags = []
            
        if (platform_lower == "twitter" or platform_lower == "x") and len(self.hashtags) > 2:
            self.hashtags = self.hashtags[:2]
            
        return self

class TransformedMessage(BaseModel):
    original_message: str = Field(description="The original message input")
    target_tone: str = Field(description="The targeted tone (e.g. professional, casual, empathetic)")
    transformed_message: str = Field(description="The rewritten message in the new tone")
    explanation: str = Field(description="A brief explanation of how the message was rewritten and why it works")
