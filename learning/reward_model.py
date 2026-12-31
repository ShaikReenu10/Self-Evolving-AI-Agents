import math
from typing import Dict, Any
from config.loader import get_reward_config

class RewardModel:
    """
    Execution-Grounded Reward Model.
    Calculates scalar reward and penalty breakdowns from concrete test execution,
    patch efficiency (editing churn), and localization confidence.
    """
    def __init__(self):
        cfg = get_reward_config()
        self.r_cfg = cfg.get('reward', {})
        self.churn_cfg = cfg.get('churn_weights', {})

        self.r_success = float(self.r_cfg.get('successful_test', 10.0))
        self.r_partial = float(self.r_cfg.get('partial_test', 3.0))
        self.r_failed = float(self.r_cfg.get('failed_test', -3.0))
        self.edit_cost_weight = float(self.r_cfg.get('edit_cost', 0.1))
        self.exec_cost_weight = float(self.r_cfg.get('execution_cost', 0.01))
        self.unnecessary_edit_penalty = float(self.r_cfg.get('unnecessary_edit', -1.0))
        self.loc_weight = float(self.r_cfg.get('localization_weight', 5.0))

    def calculate_editing_churn(self, files_changed: int = 0, lines_added: int = 0,
                                lines_removed: int = 0, failed_patches: int = 0,
                                reverted_patches: int = 0) -> float:
        """
        Editing Churn = weighted sum of patch churn operations.
        Encourages minimal, targeted repairs and penalizes unnecessary modification.
        """
        w_add = float(self.churn_cfg.get('lines_added', 1.0))
        w_rem = float(self.churn_cfg.get('lines_removed', 1.0))
        w_files = float(self.churn_cfg.get('files_changed', 2.0))
        w_fail = float(self.churn_cfg.get('failed_patch', 3.0))
        w_revert = float(self.churn_cfg.get('reverted_patch', 5.0))

        churn = (
            w_add * lines_added +
            w_rem * lines_removed +
            w_files * max(0, files_changed - 1) +
            w_fail * failed_patches +
            w_revert * reverted_patches
        )
        return round(float(churn), 3)

    def calculate_reward(self, test_result: Dict[str, Any], fault_confidence: float = 0.0,
                         files_changed: int = 0, lines_changed: int = 0,
                         execution_time: float = 0.0, action_count: int = 0,
                         failed_patches: int = 0, reverted_patches: int = 0) -> Dict[str, Any]:
        """
        Calculates execution-grounded reward from test status, fault confidence,
        execution time, and editing churn.
        """
        status = test_result.get('status', 'failed')
        passed_count = int(test_result.get('passed_count', 0) or 0)
        failed_count = int(test_result.get('failed_count', 0) or 0)

        # 1. Test outcome reward
        if status == 'passed':
            test_reward = self.r_success
        elif passed_count > 0 and failed_count > 0:
            test_reward = self.r_partial
        else:
            test_reward = self.r_failed

        # 2. Fault localization reward
        loc_reward = round(self.loc_weight * float(fault_confidence), 3)

        # 3. Edit churn and unnecessary edit penalties
        churn = self.calculate_editing_churn(
            files_changed=files_changed,
            lines_added=lines_changed // 2,
            lines_removed=lines_changed - (lines_changed // 2),
            failed_patches=failed_patches,
            reverted_patches=reverted_patches
        )
        edit_cost = round(self.edit_cost_weight * churn, 3)
        if files_changed > 1:
            edit_cost += abs(self.unnecessary_edit_penalty) * (files_changed - 1)

        # 4. Execution duration and action cost
        duration = float(test_result.get('duration', execution_time) or 0.0)
        exec_cost = round(self.exec_cost_weight * duration + 0.05 * action_count, 3)

        # 5. Failure penalty
        failure_penalty = 0.0 if status == 'passed' else 2.0

        total_reward = round(test_reward + loc_reward - edit_cost - exec_cost - failure_penalty, 3)

        return {
            'total_reward': total_reward,
            'test_reward': test_reward,
            'localization_reward': loc_reward,
            'action_cost': exec_cost,
            'failure_penalty': failure_penalty,
            'editing_penalty': edit_cost,
            'editing_churn': churn
        }
