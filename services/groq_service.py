import json
import os
import re
import logging

logger = logging.getLogger(__name__)

try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False


DEFAULT_GROQ_MODEL = 'openai/gpt-oss-120b'

PATCH_PROMPT = """You are a precise automated program repair assistant.
Given the bug report, the retrieved code context, and the fault localization result,
produce a minimal unified diff patch that fixes the bug without changing unrelated behavior.
If the repository context and tests indicate that the code is completely clean and bug-free,
or if no fault can be identified, set "no_bug_found" to true, set fault_localization "confidence" to 0.0, and set "patch" to null.

Return ONLY valid JSON with this schema:
{
  "no_bug_found": false,
  "analysis": "short explanation of root cause or verification of clean repository",
  "fault_localization": {"file": "...", "function": "...", "line": 0, "confidence": 0.0},
  "recommended_actions": ["..."],
  "patch": {
    "file": "relative/path/to/file.py",
    "original": "the exact original code block to replace",
    "replacement": "the fixed code block",
    "explanation": "why this fixes the bug"
  }
}
If no patch can be produced or the repository is clean, set "patch" to null.
"""


class GroqService:
    """
    Live Groq AI LLM service with structured patch generation.
    No offline fallback — raises RuntimeError if Groq is unavailable or returns an error.
    """
    def __init__(self, api_key: str = '', model: str = DEFAULT_GROQ_MODEL):
        self.api_key = (api_key or os.getenv('GROQ_API_KEY', '')).strip()
        self.model = (model or os.getenv('GROQ_MODEL', DEFAULT_GROQ_MODEL)).strip()
        self.client = None
        if not GROQ_AVAILABLE:
            raise RuntimeError("The 'groq' Python package is not installed. Run: pip install groq")
        if not self.api_key:
            raise RuntimeError("GROQ_API_KEY is not configured in .env. Add a valid Groq API key to connect to Groq AI.")
        self.client = Groq(api_key=self.api_key)

    def analyze(self, bug, contexts, strategy_text="", prompt=None):
        prompt_template = getattr(prompt, 'template', '') if prompt else ''
        if hasattr(strategy_text, 'description'):
            strategy_text = strategy_text.description
        strategy_text = str(strategy_text or '')

        try:
            return self._call_llm(bug, contexts, strategy_text, prompt_template)
        except RuntimeError:
            raise
        except Exception as exc:
            logger.error(f"Groq API call failed (model={self.model}): {exc}")
            raise RuntimeError(f"Groq AI request failed (model={self.model}): {exc}") from exc

    def _call_llm(self, bug, contexts, strategy_text, prompt_template):
        context_block = '\n\n'.join(
            f"### {c.get('file_path', '')} :: {c.get('function_name', '')} (lines {c.get('start_line', 0)}-{c.get('end_line', 0)})\n{c.get('content', '')}"
            for c in contexts[:6]
        )
        user_msg = f"""Bug title: {bug.get('title', '')}
Description: {bug.get('description', '')}
Stack trace: {bug.get('stack_trace', '')}
Failing test: {bug.get('failing_test', '')}

Strategy guidance: {strategy_text}
Prompt template: {prompt_template}

Retrieved repository context:
{context_block}
"""
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {'role': 'system', 'content': PATCH_PROMPT},
                {'role': 'user', 'content': user_msg}
            ],
            temperature=0.2,
            response_format={'type': 'json_object'}
        )
        content = resp.choices[0].message.content or "{}"
        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            result = self._extract_json(content)
            if result is None:
                raise RuntimeError("Groq AI returned malformed JSON response.")

        if 'patch_proposal' not in result:
            patch = result.get('patch')
            if patch and isinstance(patch, dict) and patch.get('replacement'):
                result['patch_proposal'] = f"# Patch for {patch.get('file')}\n{patch.get('replacement')}"
            else:
                result['patch_proposal'] = ""
        return result

    @staticmethod
    def _extract_json(text):
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
