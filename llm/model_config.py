import os
from typing import Optional
from config.loader import get_models_config
from .base_executor import LLMExecutor
from .groq_adapter import GroqAdapter
from .openai_adapter import OpenAIAdapter
from .local_adapter import LocalLLMAdapter
from .mock_adapter import MockLLMAdapter

def get_llm_executor(backend: Optional[str] = None, model_name: Optional[str] = None, **kwargs) -> LLMExecutor:
    """
    Factory function providing multi-backbone LLM compatibility.
    Supports switching between Groq, OpenAI, Local LLMs, and Mock backends
    without altering any downstream debugging or agent logic.
    """
    cfg = get_models_config()
    chosen_backend = (
        backend or
        os.getenv('LLM_BACKEND') or
        cfg.get('default_backend', 'groq')
    ).lower().strip()

    models_section = cfg.get('models', {})
    backend_cfg = models_section.get(chosen_backend, {})

    chosen_model = (
        model_name or
        os.getenv('MODEL_NAME') or
        backend_cfg.get('model_name')
    )

    if chosen_backend == 'groq':
        api_key = kwargs.get('api_key') or os.getenv('GROQ_API_KEY', '')
        model = chosen_model or 'openai/gpt-oss-120b'
        return GroqAdapter(api_key=api_key, model_name=model)

    elif chosen_backend in ('openai', 'chatgpt'):
        api_key = kwargs.get('api_key') or os.getenv('OPENAI_API_KEY', '')
        api_base = kwargs.get('api_base') or backend_cfg.get('api_base', 'https://api.openai.com/v1')
        model = chosen_model or 'gpt-4o-mini'
        return OpenAIAdapter(api_key=api_key, model_name=model, api_base=api_base)

    elif chosen_backend in ('local', 'ollama', 'lmstudio'):
        api_base = kwargs.get('api_base') or backend_cfg.get('api_base', 'http://localhost:11434/v1')
        model = chosen_model or 'qwen2.5-coder-7b'
        return LocalLLMAdapter(api_base=api_base, model_name=model)

    elif chosen_backend == 'mock':
        model = chosen_model or 'mock-debug-llm'
        return MockLLMAdapter(model_name=model, fixed_patch=kwargs.get('fixed_patch', ''))

    # Default fallback
    return GroqAdapter(api_key=os.getenv('GROQ_API_KEY', ''), model_name=chosen_model or 'openai/gpt-oss-120b')
