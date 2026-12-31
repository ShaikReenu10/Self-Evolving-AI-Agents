from typing import List, Dict, Any, Tuple
from config.loader import get_fault_localization_config

class FaultLocalizationEvaluator:
    """
    Evaluator for measuring fault localization accuracy.
    Measures Top-1, Top-3, Top-5, Top-10 and Mean Reciprocal Rank (MRR).

    IMPORTANT RESEARCH INTEGRITY NOTE:
    Reference/target reported baseline: Top-1 fault localization = 47.6% (reported on Defects4J).
    This value is a target benchmark reference, not an assumed achieved result.
    """
    TARGET_REFERENCE_TOP1 = 0.476

    def __init__(self, ranks=(1, 3, 5, 10)):
        self.ranks = ranks
        self.total_evaluated = 0
        self.hits = {k: 0 for k in self.ranks}
        self.reciprocal_ranks = []

    def evaluate_case(self, ranked_predictions: List[Dict[str, Any]],
                      ground_truth_file: str,
                      ground_truth_function: str = '') -> Dict[str, Any]:
        """
        Evaluates one bug report against ranked fault localization predictions.
        """
        self.total_evaluated += 1
        gt_file = ground_truth_file.lower()
        gt_func = ground_truth_function.lower()

        found_rank = None
        for i, pred in enumerate(ranked_predictions, 1):
            p_file = (pred.get('file_path') or '').lower()
            p_func = (pred.get('function_name') or '').lower()

            file_match = (gt_file in p_file or p_file in gt_file) if gt_file else True
            func_match = (gt_func == p_func) if gt_func and p_func != 'module' else True

            if file_match and func_match:
                found_rank = i
                break

        if found_rank:
            self.reciprocal_ranks.append(1.0 / found_rank)
            for k in self.ranks:
                if found_rank <= k:
                    self.hits[k] += 1
        else:
            self.reciprocal_ranks.append(0.0)

        return {
            'found_rank': found_rank,
            'top_1_hit': bool(found_rank and found_rank <= 1),
            'top_3_hit': bool(found_rank and found_rank <= 3),
            'top_5_hit': bool(found_rank and found_rank <= 5),
            'top_10_hit': bool(found_rank and found_rank <= 10)
        }

    def get_metrics(self) -> Dict[str, Any]:
        n = max(1, self.total_evaluated)
        top_k_acc = {f"top_{k}_acc": round(self.hits[k] / n, 4) for k in self.ranks}
        mrr = round(sum(self.reciprocal_ranks) / n, 4) if self.reciprocal_ranks else 0.0

        return {
            'total_cases_evaluated': self.total_evaluated,
            'top_1_accuracy': top_k_acc.get('top_1_acc', 0.0),
            'top_3_accuracy': top_k_acc.get('top_3_acc', 0.0),
            'top_5_accuracy': top_k_acc.get('top_5_acc', 0.0),
            'top_10_accuracy': top_k_acc.get('top_10_acc', 0.0),
            'mean_reciprocal_rank': mrr,
            'target_reference_top1': self.TARGET_REFERENCE_TOP1,
            'reference_target_note': "47.6% is the reference reported result from literature to be evaluated against."
        }
