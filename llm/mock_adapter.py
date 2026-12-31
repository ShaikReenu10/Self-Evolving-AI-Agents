import json
from typing import Dict, Any, List, Optional
from .base_executor import LLMExecutor

class MockLLMAdapter(LLMExecutor):
    """
    Deterministic Mock LLM Adapter for testing, ablations, and offline benchmarks.
    Produces repeatable structured debugging predictions based on the input context.
    """
    def __init__(self, model_name: str = 'mock-debug-llm', fixed_patch: str = ''):
        super().__init__(model_name=model_name, temperature=0.0, max_tokens=1024)
        self.fixed_patch = fixed_patch
        self.calls = []

    def generate(self, prompt: str, system_prompt: str = "") -> str:
        self.calls.append({'type': 'generate', 'prompt': prompt})
        return f"[MockLLM]: Prediction generated successfully for input length {len(prompt)}."

    def generate_structured(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        self.calls.append({'type': 'generate_structured', 'prompt': prompt, 'system': system_prompt})
        try:
            data = json.loads(prompt)
            contexts = data.get('repository_context', [])
            bug = data.get('bug_report', {})
        except Exception:
            contexts = []
            bug = {}

        first = contexts[0] if contexts else {}
        file_path = first.get('file_path', 'sample.py')
        func_name = first.get('function_name', 'target_func')
        start_line = first.get('start_line', 1)

        patch = self.fixed_patch
        if not patch:
            patch = f"# Fix in {file_path} at line {start_line}\n# Corrected operator/condition."

        return {
            'analysis': f"Deterministic mock reasoning: detected mismatch in {file_path} -> {func_name}.",
            'hypotheses': [{
                'file': file_path,
                'function': func_name,
                'line': start_line,
                'reason': 'Highest ranking repository chunk directly matched bug description and stack trace.'
            }],
            'fault_localization': {
                'file': file_path,
                'function': func_name,
                'line': start_line,
                'confidence': 0.88,
                'reason': 'Primary suspect based on dense and sparse ranking alignment.'
            },
            'ranked_faults': [
                {
                    'file': c.get('file_path', file_path),
                    'function': c.get('function_name', func_name),
                    'line': c.get('start_line', 1),
                    'score': round(c.get('hybrid_score', 0.8), 3),
                    'reason': f"Suspicious symbol in {c.get('file_path')}"
                } for c in contexts[:4]
            ],
            'patch_proposal': patch,
            'minimal_edit_notes': 'Targeted one line correction to minimize churn.',
            'recommended_actions': [
                f'Apply patch to {file_path}',
                'Execute test suite'
            ],
            'final_summary': 'Mock analysis and candidate patch synthesized.'
        }
