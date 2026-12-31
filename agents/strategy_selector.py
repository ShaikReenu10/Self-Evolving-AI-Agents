from typing import List, Dict, Any, Optional
from learning.strategy_learner import StrategyLearner

class PromptStrategySelector:
    """
    Prompt Strategy Selector agent.
    Dynamically picks from the 7 debugging prompt strategies using
    execution-grounded bandit learning and bug context alignment.
    """
    def __init__(self, learner: Optional[StrategyLearner] = None):
        self.learner = learner or StrategyLearner()

    def select(self, strategies: List[Any], bug_report: Optional[Dict[str, Any]] = None,
               has_previous_experience: bool = False) -> Any:
        return self.learner.select_strategy(
            strategies=strategies,
            bug_context=bug_report,
            has_previous_experience=has_previous_experience
        )

    def update(self, strategy_store, strategy: Any, reward: float, cost: float = 0.0,
               churn: float = 0.0, success: bool = None):
        self.learner.update_strategy_policy(
            strategy_store=strategy_store,
            strategy=strategy,
            reward=reward,
            cost=cost,
            churn=churn,
            success=success
        )
