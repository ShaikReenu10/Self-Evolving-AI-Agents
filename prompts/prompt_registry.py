from typing import Dict, Any, List, Optional
from config.loader import get_strategies_config
from .debugging_prompts import STRATEGY_TEMPLATES

class PromptRegistry:
    """
    Registry for adaptive debugging prompt configurations.
    """
    def __init__(self):
        self.strategies = dict(STRATEGY_TEMPLATES)
        # Load any additional overrides or custom strategies from config
        custom_strategies = get_strategies_config()
        for item in custom_strategies:
            strat_id = item.get('strategy_id')
            if strat_id:
                if strat_id not in self.strategies:
                    self.strategies[strat_id] = {
                        'name': item.get('name', strat_id),
                        'description': item.get('description', ''),
                        'template': item.get('prompt_template', ''),
                        'minimal_edit_constraint': item.get('minimal_edit_constraint', True)
                    }
                else:
                    if item.get('prompt_template'):
                        self.strategies[strat_id]['template'] = item['prompt_template']

    def get_strategy(self, strategy_id: str) -> Optional[Dict[str, Any]]:
        return self.strategies.get(strategy_id)

    def list_all_strategies(self) -> List[Dict[str, Any]]:
        return [{'strategy_id': k, **v} for k, v in self.strategies.items()]

    def get_template(self, strategy_id: str) -> str:
        strat = self.get_strategy(strategy_id)
        if strat:
            return strat.get('template', '')
        return "You are an automated software repair engineer. Fix the defect."
