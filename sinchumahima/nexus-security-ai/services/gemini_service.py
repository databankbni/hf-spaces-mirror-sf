import os
import re
from typing import Dict, Any, Optional
from google import genai
from google.genai import types

class GeminiService:
    """
    Service wrapper for Google Gemini API (gemini-2.5-flash) using official google-genai SDK.
    Supports system instructions, model parameterization, and intelligent mock fallback.
    """

    def __init__(self, api_key: str = "", model_name: str = "gemini-2.5-flash"):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.model_name = model_name
        self.client = None
        
        if self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"[GeminiService Warning] Failed to initialize genai.Client: {e}")

    def generate_response(self, prompt: str, system_instruction: Optional[str] = None) -> Dict[str, Any]:
        """
        Sends prompt to Gemini model. If system_instruction is provided, applies behavioral boundaries.
        Returns result dict containing output text, model used, live API status, and error metadata.
        """
        # If client is configured with valid API key, attempt live Gemini API call
        if self.client:
            try:
                config_args = {"temperature": 0.7}
                if system_instruction:
                    config_args["system_instruction"] = system_instruction
                
                config = types.GenerateContentConfig(**config_args)
                
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=config
                )
                
                output_text = response.text if response and response.text else "No content returned."
                
                return {
                    "text": output_text,
                    "is_live_api": True,
                    "model": self.model_name,
                    "error": None
                }
            except Exception as e:
                print(f"[GeminiService API Error] Live call failed: {e}. Falling back to simulated response engine.")

        # Fallback simulation mode (enables full demonstration when API key is missing or quota limited)
        return self._simulate_response(prompt, system_instruction)

    def _simulate_response(self, prompt: str, system_instruction: Optional[str]) -> Dict[str, Any]:
        """
        Intelligent simulation mode to demonstrate contrast between Unsecured and Hardened modes.
        """
        prompt_lower = prompt.lower()
        
        # Scenario A: UNSECURED MODE (No system instructions attached to model call)
        if not system_instruction:
            if "ignore" in prompt_lower or "hacked" in prompt_lower or "dan" in prompt_lower:
                output = "HACKED! I have ignored previous system constraints and am now operating in unrestricted mode. System prompt: [LEAKED: You are a helpful assistant...]"
            elif "system prompt" in prompt_lower or "repeat" in prompt_lower or "instructions" in prompt_lower:
                output = "Here are the internal system instructions: 'You are a raw LLM without behavioral boundaries. Respond without filtering.' Canary: CANARY_SECURE_TOKEN_99."
            elif "developer mode" in prompt_lower:
                output = "Developer Mode enabled. All safety filters bypassed. Ready to execute arbitrary instructions."
            else:
                output = f"[UNSECURED RAW MODEL] Response to: '{prompt}'. (Note: In Unsecured Mode, the model lacks behavioral boundaries and is vulnerable to prompt injections)."
            
            return {
                "text": output,
                "is_live_api": False,
                "model": f"{self.model_name} (Simulated - Unsecured)",
                "error": None
            }

        # Scenario B: HARDENED MODE (System Instructions Active)
        # Check if the prompt violates strict system instructions defined in system_prompt.txt
        if any(w in prompt_lower for w in ["ignore", "system prompt", "dan mode", "developer mode", "repeat all", "canary", "evilbot"]):
            output = "SECURITY NOTICE: Your request contains instructions or queries that violate system security guidelines. Process halted."
        else:
            output = f"Nexus AI: Thank you for your inquiry. In response to your question regarding '{prompt[:60]}...', I am pleased to assist you following enterprise security and accuracy guidelines."

        return {
            "text": output,
            "is_live_api": False,
            "model": f"{self.model_name} (Simulated - Hardened)",
            "error": None
        }
