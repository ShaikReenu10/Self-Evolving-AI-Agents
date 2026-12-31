import math
import random
from typing import List, Dict, Any, Optional

class BanditPolicySelector:
    """
    Lightweight Learning Component: Contextual Multi-Armed Bandit with UCB1 exploration.
    Main LLM remains frozen. Learns the optimal prompt strategy selection policy
    over time based on actual test execution rewards.
    """
    def __init__(self, exploration_constant: float = 1.414, epsilon: float = 0.10):
        self.c = exploration_constant
        self.epsilon = epsilon

    def compute_context_alignment(self, strategy_id: str, bug_context: Dict[str, Any],
                                  has_previous_experience: bool = False) -> float:
        """
        Lightweight contextual feature boost for bandit scoring.
        """
        boost = 0.0
        bug_type = (bug_context.get('bug_type') or '').lower()
        title = (bug_context.get('title') or '').lower()
        desc = (bug_context.get('description') or '').lower()
        stack = (bug_context.get('stack_trace') or '').strip()

        combined = f"{bug_type} {title} {desc}"

        # 1. Stack trace guide boost
        if strategy_id == 'STRATEGY_6' and len(stack) > 30:
            boost += 0.40

        # 2. Previous experience guided boost
        if strategy_id == 'STRATEGY_7' and has_previous_experience:
            boost += 0.50

        # 3. Test-driven boost
        if strategy_id == 'STRATEGY_3' and any(kw in combined for kw in ('test', 'assert', 'expect', 'regression')):
            boost += 0.35

        # 4. Error-first boost
        if strategy_id == 'STRATEGY_1' and any(kw in combined for kw in ('nullpointer', 'zerodivision', 'error', 'exception', 'overflow')):
            boost += 0.35

        # 5. Minimal edit boost
        if strategy_id == 'STRATEGY_5' and any(kw in combined for kw in ('minimal', 'churn', 'small', 'typo', 'off-by-one')):
            boost += 0.40

        # 6. Fault localization first
        if strategy_id == 'STRATEGY_2' and any(kw in combined for kw in ('where', 'localize', 'suspect', 'locate')):
            boost += 0.30

        return boost

    def select_strategy(self, strategies: List[Any], bug_context: Optional[Dict[str, Any]] = None,
                        has_previous_experience: bool = False) -> Any:
        """
        Selects a strategy using Upper Confidence Bound (UCB1) with contextual adjustment.
        """
        if not strategies:
            return None

        # Epsilon-greedy random exploration check
        if random.random() < self.epsilon:
            return random.choice(strategies)

        bug_ctx = bug_context or {}
        total_pulls = sum((getattr(s, 'selection_count', 0) or 0) for s in strategies)

        # 1. First ensure all arms have been pulled at least once (cold-start exploration)
        unvisited = [s for s in strategies if (getattr(s, 'selection_count', 0) or 0) == 0]
        if unvisited:
            # Pick arm with highest contextual alignment among unvisited
            return max(unvisited, key=lambda s: self.compute_context_alignment(
                getattr(s, 'strategy_id', s.name), bug_ctx, has_previous_experience
            ))

        # 2. UCB1 Scoring: UCB = mu_i + c * sqrt(ln(N) / n_i) + context_boost
        best_strategy = None
        best_score = -float('inf')

        for s in strategies:
            strat_id = getattr(s, 'strategy_id', getattr(s, 'name', 'STRATEGY_1'))
            n_i = max(1, getattr(s, 'selection_count', 1) or 1)
            mu_i = float(getattr(s, 'average_reward', 0.0) or 0.0)

            # Standard UCB exploration term
            exploration = self.c * math.sqrt(math.log(max(1, total_pulls)) / n_i)

            # Context alignment boost
            context_boost = self.compute_context_alignment(strat_id, bug_ctx, has_previous_experience)

            # Penalize high historical churn
            churn_penalty = 0.02 * float(getattr(s, 'average_churn', 0.0) or 0.0)

            score = mu_i + exploration + context_boost - churn_penalty

            if score > best_score:
                best_score = score
                best_strategy = s

        return best_strategy or strategies[0]
