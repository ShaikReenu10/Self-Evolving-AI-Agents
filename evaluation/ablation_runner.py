from typing import Dict, Any, List, Optional
import copy

class AblationConfig:
    """
    Configuration flags for running controlled ablation studies.
    """
    def __init__(self, name: str = 'FULL_SYSTEM',
                 memory_enabled: bool = True,
                 dense_retrieval: bool = True,
                 sparse_retrieval: bool = True,
                 adaptive_prompt: bool = True,
                 execution_feedback: bool = True,
                 strategy_transfer: bool = True,
                 minimal_edit: bool = True,
                 llm_backend: str = 'mock'):
        self.name = name
        self.memory_enabled = memory_enabled
        self.dense_retrieval = dense_retrieval
        self.sparse_retrieval = sparse_retrieval
        self.adaptive_prompt = adaptive_prompt
        self.execution_feedback = execution_feedback
        self.strategy_transfer = strategy_transfer
        self.minimal_edit = minimal_edit
        self.llm_backend = llm_backend

    def to_dict(self) -> Dict[str, Any]:
        return {
            'ablation_name': self.name,
            'memory_enabled': self.memory_enabled,
            'dense_retrieval': self.dense_retrieval,
            'sparse_retrieval': self.sparse_retrieval,
            'adaptive_prompt': self.adaptive_prompt,
            'execution_feedback': self.execution_feedback,
            'strategy_transfer': self.strategy_transfer,
            'minimal_edit': self.minimal_edit,
            'llm_backend': self.llm_backend
        }

ABLATION_PRESETS = {
    'BASELINE': AblationConfig(
        name='BASELINE',
        memory_enabled=False,
        dense_retrieval=True,
        sparse_retrieval=False,
        adaptive_prompt=False,
        execution_feedback=False,
        strategy_transfer=False,
        minimal_edit=False
    ),
    'ABLATION_1_NO_MEMORY': AblationConfig(
        name='ABLATION_1_NO_MEMORY',
        memory_enabled=False,
        strategy_transfer=False
    ),
    'ABLATION_2_NO_SPARSE': AblationConfig(
        name='ABLATION_2_NO_SPARSE',
        sparse_retrieval=False
    ),
    'ABLATION_3_NO_DENSE': AblationConfig(
        name='ABLATION_3_NO_DENSE',
        dense_retrieval=False
    ),
    'ABLATION_4_FIXED_PROMPT': AblationConfig(
        name='ABLATION_4_FIXED_PROMPT',
        adaptive_prompt=False
    ),
    'ABLATION_5_NO_EXEC_FEEDBACK': AblationConfig(
        name='ABLATION_5_NO_EXEC_FEEDBACK',
        execution_feedback=False
    ),
    'ABLATION_6_NO_STRATEGY_TRANSFER': AblationConfig(
        name='ABLATION_6_NO_STRATEGY_TRANSFER',
        strategy_transfer=False
    ),
    'ABLATION_7_NO_MINIMAL_EDIT': AblationConfig(
        name='ABLATION_7_NO_MINIMAL_EDIT',
        minimal_edit=False
    ),
    'ABLATION_8_DIFFERENT_BACKBONE': AblationConfig(
        name='ABLATION_8_DIFFERENT_BACKBONE',
        llm_backend='mock'
    ),
    'FULL_SYSTEM': AblationConfig(
        name='FULL_SYSTEM'
    )
}

class AblationRunner:
    """
    Executes benchmark suites across configured ablation modes and generates
    comparative ablation reports.
    """
    def __init__(self, presets: Optional[Dict[str, AblationConfig]] = None):
        self.presets = presets or ABLATION_PRESETS

    def run_ablation_study(self, cases: List[Dict[str, Any]], runner_factory) -> Dict[str, Any]:
        report = {}
        for name, config in self.presets.items():
            runner = runner_factory(config)
            scores = []
            for case in cases:
                res = runner(case)
                scores.append(res)

            success_rate = sum(1 for s in scores if s.get('status') == 'passed' or s.get('success')) / max(1, len(scores))
            avg_churn = sum(s.get('editing_churn', 0.0) for s in scores) / max(1, len(scores))
            avg_reward = sum(s.get('reward', 0.0) for s in scores) / max(1, len(scores))

            report[name] = {
                'config': config.to_dict(),
                'cases_evaluated': len(cases),
                'success_rate': round(success_rate, 4),
                'average_editing_churn': round(avg_churn, 3),
                'average_reward': round(avg_reward, 3)
            }
        return report
