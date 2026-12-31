import logging
import os
from typing import Dict, Any
from .base_executor import LLMExecutor

logger = logging.getLogger(__name__)


class GroqAdapter(LLMExecutor):
    """
    Live adapter for Groq LLM API (no offline fallback).
    """
    def __init__(self, api_key: str = '', model_name: str = 'openai/gpt-oss-120b',
                 temperature: float = 0.1, max_tokens: int = 2048):
        super().__init__(model_name=model_name, temperature=temperature, max_tokens=max_tokens)
        self.api_key = (api_key or os.getenv('GROQ_API_KEY', '')).strip()
        if not self.api_key:
            raise RuntimeError("GROQ_API_KEY is not configured. Set a valid key in .env to connect to Groq AI.")
        from groq import Groq
        self.client = Groq(api_key=self.api_key)

    def generate(self, prompt: str, system_prompt: str = "") -> str:
        try:
            messages = []
            if system_prompt:
                messages.append({'role': 'system', 'content': system_prompt})
            messages.append({'role': 'user', 'content': prompt})

            resp = self.client.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                messages=messages
            )
            return resp.choices[0].message.content or ""
        except Exception as exc:
            logger.error(f"Groq API call failed: {exc}")
            raise RuntimeError(f"Groq AI request failed: {exc}") from exc

    def generate_structured(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        try:
            messages = []
            sys_content = (system_prompt or "You are a code debugging assistant.") + "\nReturn ONLY valid JSON."
            messages.append({'role': 'system', 'content': sys_content})
            messages.append({'role': 'user', 'content': prompt})

            resp = self.client.chat.completions.create(
                model=self.model_name,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                response_format={'type': 'json_object'},
                messages=messages
            )
            raw = resp.choices[0].message.content or "{}"
            return self._parse_json(raw)
        except Exception as exc:
            logger.error(f"Groq structured generation failed: {exc}")
            raise RuntimeError(f"Groq AI structured request failed: {exc}") from exc
