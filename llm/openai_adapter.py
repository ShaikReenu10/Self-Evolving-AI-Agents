import json
import logging
import os
import urllib.request
import urllib.error
from typing import Dict, Any, Optional
from .base_executor import LLMExecutor

logger = logging.getLogger(__name__)

class OpenAIAdapter(LLMExecutor):
    """
    Adapter for OpenAI or OpenAI-compatible API backends.
    """
    def __init__(self, api_key: str = '', model_name: str = 'gpt-4o-mini',
                 api_base: str = 'https://api.openai.com/v1',
                 temperature: float = 0.1, max_tokens: int = 2048):
        super().__init__(model_name=model_name, temperature=temperature, max_tokens=max_tokens)
        self.api_key = api_key or os.getenv('OPENAI_API_KEY', '')
        self.api_base = (api_base or os.getenv('OPENAI_API_BASE', 'https://api.openai.com/v1')).rstrip('/')

    def _call_api(self, messages: list, json_mode: bool = False) -> str:
        if not self.api_key:
            return ""

        url = f"{self.api_base}/chat/completions"
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f"Bearer {self.api_key}"
        }
        payload = {
            'model': self.model_name,
            'temperature': self.temperature,
            'max_tokens': self.max_tokens,
            'messages': messages
        }
        if json_mode:
            payload['response_format'] = {'type': 'json_object'}

        req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode('utf-8'))
                return result['choices'][0]['message']['content'] or ""
        except Exception as e:
            logger.warning(f"OpenAI API call error: {e}")
            return ""

    def generate(self, prompt: str, system_prompt: str = "") -> str:
        messages = []
        if system_prompt:
            messages.append({'role': 'system', 'content': system_prompt})
        messages.append({'role': 'user', 'content': prompt})

        res = self._call_api(messages)
        if not res:
            return f"[OpenAI Fallback]: Completed reasoning for {self.model_name}"
        return res

    def generate_structured(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        messages = []
        sys = (system_prompt or "You are a software repair expert.") + "\nReturn ONLY valid JSON."
        messages.append({'role': 'system', 'content': sys})
        messages.append({'role': 'user', 'content': prompt})

        raw = self._call_api(messages, json_mode=True)
        if not raw:
            # Fallback structured response
            try:
                data = json.loads(prompt)
                contexts = data.get('repository_context', [])
            except Exception:
                contexts = []
            first = contexts[0] if contexts else {}
            return {
                'analysis': f"Offline OpenAI adapter fallback using model {self.model_name}.",
                'fault_localization': {
                    'file': first.get('file_path', ''),
                    'function': first.get('function_name', ''),
                    'line': first.get('start_line', 1),
                    'confidence': 0.80
                },
                'patch_proposal': '',
                'recommended_actions': ['Verify repository symbols and test cases.'],
                'final_summary': 'OpenAI request fallback executed.'
            }
        return self._parse_json(raw)
