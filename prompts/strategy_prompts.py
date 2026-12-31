from typing import Dict, Any, List, Optional
from .prompt_registry import PromptRegistry

registry = PromptRegistry()

def build_dynamic_debugging_prompt(bug: Dict[str, Any], context: List[Dict[str, Any]],
                                  strategy_id: str = 'STRATEGY_1',
                                  symbols: Optional[Dict[str, Any]] = None,
                                  cross_experience: str = '',
                                  execution_history: Optional[List[Dict[str, Any]]] = None) -> str:
    """
    Constructs a rich dynamic prompt for the frozen LLM.
    Integrates:
    - Current bug report & stack trace
    - Retrieved repository context
    - Exact code symbols (classes, functions, methods, imports)
    - Cross-episode historical debugging experiences
    - Selected prompt strategy instructions
    - Minimal edit constraints & churn avoidance guidelines
    - Execution history from previous iterations (if iterating)
    """
    strat_info = registry.get_strategy(strategy_id) or registry.get_strategy('STRATEGY_1')
    strat_name = strat_info.get('name', 'General Debugging')
    strat_template = strat_info.get('template', '')
    minimal_edit = strat_info.get('minimal_edit_constraint', True)

    parts = [
        f"=== SELECTED DEBUGGING STRATEGY: {strategy_id} ({strat_name}) ===",
        strat_template,
        ""
    ]

    if minimal_edit:
        parts.append(
            "=== MINIMAL EDIT CONSTRAINT ===\n"
            "- CRITICAL REQUIREMENT: Minimize editing churn.\n"
            "- Touch only the lines strictly required to fix the defect.\n"
            "- Prefer 1-3 line modifications, null checks, condition fixes, or boundary adjustments.\n"
            "- Avoid refactoring or changing unreferenced code.\n"
        )

    if cross_experience:
        parts.append(cross_experience)

    if symbols:
        sym_lines = ["=== RELEVANT CODE SYMBOLS ==="]
        if symbols.get('classes'):
            sym_lines.append(f"Classes: {', '.join(symbols['classes'])}")
        if symbols.get('functions'):
            sym_lines.append(f"Functions/Methods: {', '.join(symbols['functions'])}")
        if symbols.get('files'):
            sym_lines.append(f"Files: {', '.join(symbols['files'])}")
        parts.append('\n'.join(sym_lines) + '\n')

    if execution_history:
        hist_lines = ["=== PREVIOUS ITERATION FEEDBACK IN THIS EPISODE ==="]
        for it in execution_history[-3:]:
            hist_lines.append(
                f"- Iteration {it.get('iteration', 1)}: Tests status: {it.get('status')}. "
                f"Passed: {it.get('passed', 0)}, Failed: {it.get('failed', 0)}. "
                f"Error: {it.get('error_summary', '')[:120]}"
            )
        parts.append('\n'.join(hist_lines) + '\n')

    return '\n'.join(parts)
