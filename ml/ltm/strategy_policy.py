import random
class LTMStrategyPolicy:
    def __init__(self, strategies): self.strategies = strategies
    def select_strategy(self):
        if not self.strategies: return None
        weights = [max(0.05, 1 + (s.average_reward or 0)) for s in self.strategies]
        return random.choices(self.strategies, weights=weights, k=1)[0]
    def update_policy(self, strategy, reward):
        strategy.selection_count += 1
        if reward > 0: strategy.success_count += 1
        else: strategy.failure_count += 1
        old = strategy.average_reward or 0.0
        strategy.average_reward = old + (reward - old) / strategy.selection_count
