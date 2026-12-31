import abc
import json
import logging
import re
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

class LLMExecutor(abc.ABC):
    """
    Abstract Base Class for Multi-Backbone LLM Compatibility.
    The debugging pipeline remains unchanged regardless of the underlying LLM.
    """
    def __init__(self, model_name: str = '', temperature: float = 0.1, max_tokens: int = 2048):
        self.model_name = model_name
        self.temperature = temperature
        self.max_tokens = max_tokens

    @abc.abstractmethod
    def generate(self, prompt: str, system_prompt: str = "") -> str:
        """Generate raw text completion."""
        pass

    @abc.abstractmethod
    def generate_structured(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        """Generate structured JSON response."""
        pass

    def explain(self, code: str, error: str) -> str:
        prompt = f"Explain why the following code produces this error:\n\nCode:\n{code}\n\nError:\n{error}\n\nProvide a concise explanation."
        return self.generate(prompt)

    def analyze_code(self, bug: Dict[str, Any], context: List[Dict[str, Any]],
                     strategy_prompt: str, cross_experience: str = "") -> Dict[str, Any]:
        """
        Unified debugging analysis method across all backbones.
        """
        system = (
            "You are an expert automated program repair and debugging agent.\n"
            f"{strategy_prompt}\n"
            "Return only valid JSON matching this exact structure:\n"
            "{\n"
            '  "analysis": "Root cause explanation",\n'
            '  "hypotheses": [{"file": "...", "function": "...", "line": 1, "reason": "..."}],\n'
            '  "fault_localization": {"file": "...", "function": "...", "line": 1, "confidence": 0.85, "reason": "..."},\n'
            '  "ranked_faults": [\n'
            '     {"file": "...", "function": "...", "line": 1, "score": 0.85, "reason": "..."}\n'
            "  ],\n"
            '  "patch_proposal": "Exact code replacement or unified diff",\n'
            '  "minimal_edit_notes": "Rationale for minimal lines changed",\n'
            '  "recommended_actions": ["Action 1", "Action 2"],\n'
            '  "final_summary": "Summary of repair"\n'
            "}"
        )

        user_payload = {
            'bug_report': bug,
            'repository_context': context,
        }
        if cross_experience:
            user_payload['historical_debugging_experience'] = cross_experience

        user = json.dumps(user_payload, ensure_ascii=True)[:28000]
        return self.generate_structured(user, system_prompt=system)

    def _parse_json(self, raw: str) -> Dict[str, Any]:
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            match = re.search(r'\{.*\}', raw, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
        return {
            'analysis': raw[:5000],
            'hypotheses': [],
            'recommended_actions': [],
            'tests_to_run': [],
            'fault_localization': {},
            'ranked_faults': [],
            'patch_proposal': '',
            'final_summary': 'Response could not be parsed as JSON.'
        }
