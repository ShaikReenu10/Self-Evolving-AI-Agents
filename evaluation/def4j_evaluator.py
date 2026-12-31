import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from .fault_localization import FaultLocalizationEvaluator
from .edit_churn import EditChurnEvaluator

class Defects4JEvaluator:
    """
    Evaluation harness capable of running and benchmark-testing fault localization
    and program repair against Defects4J style benchmarks.
    """
    def __init__(self):
        self.fl_evaluator = FaultLocalizationEvaluator()
        self.churn_evaluator = EditChurnEvaluator()
        self.benchmark_records = []

    def evaluate_benchmark(self, benchmark_cases: List[Dict[str, Any]],
                           agent_runner) -> Dict[str, Any]:
        """
        Runs agent on each benchmark case and calculates true experimental metrics.
        Never fabricates results.
        """
        results = []
        for case in benchmark_cases:
            bug_report = case.get('bug_report', {})
            ground_truth = case.get('ground_truth', {})

            # Execute debugging agent pipeline on benchmark case
            run_result = agent_runner(bug_report)

            # Evaluate fault localization
            ranked_locs = run_result.get('ranked_faults', [])
            fl_eval = self.fl_evaluator.evaluate_case(
                ranked_predictions=ranked_locs,
                ground_truth_file=ground_truth.get('file', ''),
                ground_truth_function=ground_truth.get('function', '')
            )

            # Record edit churn
            self.churn_evaluator.record_episode(
                episode_id=run_result.get('episode_id', len(results) + 1),
                files_changed=run_result.get('files_changed', 1),
                lines_added=run_result.get('lines_added', 0),
                lines_removed=run_result.get('lines_removed', 0),
                patch_operations=run_result.get('patch_operations', 1),
                failed_patches=run_result.get('failed_patches', 0),
                reverted_patches=run_result.get('reverted_patches', 0),
                iterations=run_result.get('iterations', 1),
                editing_churn=run_result.get('editing_churn', 0.0),
                baseline_churn=case.get('baseline_churn', 10.0)
            )

            results.append({
                'case_id': case.get('id', bug_report.get('title')),
                'fault_localization': fl_eval,
                'run_summary': run_result
            })

        fl_metrics = self.fl_evaluator.get_metrics()
        churn_metrics = self.churn_evaluator.get_metrics()

        return {
            'cases_evaluated': len(results),
            'fault_localization_metrics': fl_metrics,
            'editing_churn_metrics': churn_metrics,
            'detailed_results': results
        }
