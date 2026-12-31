from learning.reward_model import RewardModel

_reward_model = RewardModel()

def calculate_reward(test_result, fault_confidence=0.0, action_count=0,
                     files_changed=0, lines_changed=0, execution_time=0.0,
                     failed_patches=0, reverted_patches=0,
                     patch_attempted=False, patch_success=False):
    """
    Calculates execution-grounded reward using the configured RewardModel,
    accounting for test status, localization confidence, action costs,
    and patch success/failure penalties.
    """
    res = _reward_model.calculate_reward(
        test_result=test_result,
        fault_confidence=fault_confidence,
        files_changed=files_changed,
        lines_changed=lines_changed,
        execution_time=execution_time,
        action_count=action_count,
        failed_patches=failed_patches,
        reverted_patches=reverted_patches
    )

    if patch_attempted and not patch_success:
        res['editing_penalty'] = round(res.get('editing_penalty', 0.0) + 0.15, 3)
        res['total_reward'] = round(res.get('total_reward', 0.0) - 0.15, 3)

    return res
