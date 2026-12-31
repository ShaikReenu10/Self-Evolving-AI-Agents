from typing import List, Dict, Any, Optional

class EditChurnEvaluator:
    """
    Evaluator for tracking and analyzing editing churn and edit efficiency.

    IMPORTANT RESEARCH INTEGRITY NOTE:
    Reference target comparison: 31% reduction in editing churn.
    This value is a target benchmark reference, not an assumed achieved result.
    """
    TARGET_REFERENCE_REDUCTION = 0.31

    def __init__(self):
        self.episodes = []

    def record_episode(self, episode_id: int, files_changed: int,
                       lines_added: int, lines_removed: int,
                       patch_operations: int, failed_patches: int,
                       reverted_patches: int, iterations: int,
                       editing_churn: float, baseline_churn: Optional[float] = None):
        self.episodes.append({
            'episode_id': episode_id,
            'files_changed': files_changed,
            'lines_added': lines_added,
            'lines_removed': lines_removed,
            'patch_operations': patch_operations,
            'failed_patches': failed_patches,
            'reverted_patches': reverted_patches,
            'iterations': iterations,
            'editing_churn': editing_churn,
            'baseline_churn': baseline_churn
        })

    def get_metrics(self) -> Dict[str, Any]:
        if not self.episodes:
            return {
                'total_episodes': 0,
                'average_editing_churn': 0.0,
                'average_files_changed': 0.0,
                'average_lines_changed': 0.0,
                'measured_churn_reduction': 0.0,
                'target_reference_reduction': self.TARGET_REFERENCE_REDUCTION
            }

        n = len(self.episodes)
        avg_churn = sum(e['editing_churn'] for e in self.episodes) / n
        avg_files = sum(e['files_changed'] for e in self.episodes) / n
        avg_lines = sum((e['lines_added'] + e['lines_removed']) for e in self.episodes) / n

        # If baseline comparisons exist
        baseline_comps = [e for e in self.episodes if e.get('baseline_churn')]
        if baseline_comps:
            base_avg = sum(e['baseline_churn'] for e in baseline_comps) / len(baseline_comps)
            actual_avg = sum(e['editing_churn'] for e in baseline_comps) / len(baseline_comps)
            reduction = (base_avg - actual_avg) / base_avg if base_avg > 0 else 0.0
        else:
            reduction = 0.0

        return {
            'total_episodes': n,
            'average_editing_churn': round(avg_churn, 3),
            'average_files_changed': round(avg_files, 2),
            'average_lines_changed': round(avg_lines, 2),
            'measured_churn_reduction': round(reduction, 4),
            'target_reference_reduction': self.TARGET_REFERENCE_REDUCTION,
            'reference_target_note': "31% is the target reported reduction in editing churn from literature to be evaluated against."
        }
