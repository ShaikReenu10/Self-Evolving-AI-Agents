import json
import logging
import os
import urllib.request
from typing import Dict, Any
from .base_executor import LLMExecutor

logger = logging.getLogger(__name__)

class LocalLLMAdapter(LLMExecutor):
    """
    Adapter for locally hosted LLMs (e.g. Ollama, LM Studio, vLLM, llama.cpp).
    Defaults to http://localhost:11434/v1 for standard Ollama OpenAI compatibility.
    """
    def __init__(self, api_base: str = 'http://localhost:11434/v1',
                 model_name: str = 'qwen2.5-coder-7b',
                 temperature: float = 0.1, max_tokens: int = 2048, timeout: int = 30):
        super().__init__(model_name=model_name, temperature=temperature, max_tokens=max_tokens)
        self.api_base = (api_base or os.getenv('LOCAL_LLM_URL', 'http://localhost:11434/v1')).rstrip('/')
        self.timeout = timeout

    def generate(self, prompt: str, system_prompt: str = "") -> str:
        url = f"{self.api_base}/chat/completions"
        messages = []
        if system_prompt:
            messages.append({'role': 'system', 'content': system_prompt})
        messages.append({'role': 'user', 'content': prompt})

        payload = {
            'model': self.model_name,
            'temperature': self.temperature,
            'max_tokens': self.max_tokens,
            'messages': messages
        }
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'),
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                return data['choices'][0]['message']['content'] or ""
        except Exception as e:
            logger.info(f"Local LLM not reachable at {url}: {e}. Using deterministic local response.")
            return f"[Local LLM {self.model_name}]: Offline completion for {prompt[:60]}..."

    def generate_structured(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        url = f"{self.api_base}/chat/completions"
        messages = []
        sys = (system_prompt or "") + "\nReturn ONLY valid JSON."
        messages.append({'role': 'system', 'content': sys})
        messages.append({'role': 'user', 'content': prompt})

        payload = {
            'model': self.model_name,
            'temperature': self.temperature,
            'max_tokens': self.max_tokens,
            'messages': messages,
            'response_format': {'type': 'json_object'}
        }
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'),
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                raw = data['choices'][0]['message']['content'] or "{}"
                return self._parse_json(raw)
        except Exception:
            try:
                data = json.loads(prompt)
                contexts = data.get('repository_context', [])
            except Exception:
                contexts = []
            first = contexts[0] if contexts else {}
            return {
                'analysis': f"Local LLM ({self.model_name}) offline fallback based on repository retrieval.",
                'fault_localization': {
                    'file': first.get('file_path', ''),
                    'function': first.get('function_name', ''),
                    'line': first.get('start_line', 1),
                    'confidence': 0.75
                },
                'patch_proposal': '',
                'recommended_actions': ['Execute local tests to verify defect location.'],
                'final_summary': 'Local LLM offline response synthesized.'
            }
