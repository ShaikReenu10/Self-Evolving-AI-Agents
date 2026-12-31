import random
class PromptController:
    def select(self, prompts):
        if not prompts: return None
        if random.random() < 0.15: return random.choice(prompts)
        return max(prompts, key=lambda item: (item.average_reward or 0.0) + 1 / max(1, item.selection_count))
    def update(self, prompt, reward):
        prompt.selection_count += 1
        if reward > 0: prompt.success_count += 1
        old = prompt.average_reward or 0.0
        prompt.average_reward = old + (reward - old) / prompt.selection_count
