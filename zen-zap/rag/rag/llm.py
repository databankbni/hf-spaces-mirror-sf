from __future__ import annotations

import os
from abc import ABC, abstractmethod

from dotenv import load_dotenv
from google import genai

from rag.config import LLM_MODEL
from rag.models import GenerationRequest

load_dotenv()


class LLMProvider(ABC):
    """
    Base interface for every LLM provider.
    """

    model = None
    client = None

    @abstractmethod
    def generate(
        self,
        request: GenerationRequest,
    ) -> str:
        """
        Generate a response from the LLM.
        """
        raise NotImplementedError


class GeminiProvider(LLMProvider):
    """
    Gemini implementation of the LLM interface.
    """

    def __init__(
        self,
        model_name: str = "gemini-2.5-flash",
    ):
        api_key = os.getenv("GOOGLE_API_KEY")

        if api_key is None:
            raise ValueError("GOOGLE_API_KEY not found in environment.")

        self.client = genai.Client(api_key=api_key)
        self.model = LLM_MODEL

    def generate(self, request: GenerationRequest) -> str:

        response = self.client.models.generate_content(
            model=self.model,
            contents=[
                request.system_prompt,
                request.user_prompt,
            ],
        )

        if response.text:
            return response.text
        else:
            return "Unreponsive: No response from model."
