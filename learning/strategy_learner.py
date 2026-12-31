from typing import List, Dict, Any, Optional
from .policy_selector import BanditPolicySelector
from .reward_model import RewardModel

class StrategyLearner:
    """
    Coordinates lightweight online learning across debugging episodes.
    - Selects prompt strategies via contextual multi-armed bandit.
    - Evaluates execution feedback using reward model.
    - Updates strategy statistics in long-term memory.
    - Dynamically adapts dense vs sparse retrieval alpha/beta.
    """
    def __init__(self, exploration_constant: float = 1.414):
        self.selector = BanditPolicySelector(exploration_constant=exploration_constant)
        self.reward_model = RewardModel()

    def select_strategy(self, strategies: List[Any], bug_context: Optional[Dict[str, Any]] = None,
                        has_previous_experience: bool = False) -> Any:
        return self.selector.select_strategy(
            strategies=strategies,
            bug_context=bug_context,
            has_previous_experience=has_previous_experience
        )

    def evaluate_action(self, test_result: Dict[str, Any], fault_confidence: float = 0.0,
                        files_changed: int = 0, lines_changed: int = 0,
                        execution_time: float = 0.0, action_count: int = 0,
                        failed_patches: int = 0, reverted_patches: int = 0) -> Dict[str, Any]:
        return self.reward_model.calculate_reward(
            test_result=test_result,
            fault_confidence=fault_confidence,
            files_changed=files_changed,
            lines_changed=lines_changed,
            execution_time=execution_time,
            action_count=action_count,
            failed_patches=failed_patches,
            reverted_patches=reverted_patches
        )

    def update_strategy_policy(self, strategy_store, strategy: Any, reward: float,
                               cost: float = 0.0, churn: float = 0.0, success: bool = None):
        strategy_store.update_strategy_score(
            strategy=strategy,
            reward=reward,
            cost=cost,
            churn=churn,
            success=success
        )
