import json
from datetime import datetime
from typing import Dict, Any, Optional, List
from models.database_models import db, DebuggingEpisode, RetrievedContext, TestExecution, Reward, FaultLocalization, AgentAction

class EpisodeStore:
    """
    Manages persistence and retrieval of structured debugging episodes.
    """
    def __init__(self, db_session=None):
        self.session = db_session or db.session

    def save_episode(self, bug_report_id: int, strategy_id: Optional[int] = None,
                     prompt_id: Optional[int] = None, repository_id: Optional[int] = None,
                     bug_type: str = '', error_message: str = '', stack_trace: str = '',
                     llm_backend: str = 'groq', llm_model: str = '') -> DebuggingEpisode:
        episode = DebuggingEpisode(
            bug_report_id=bug_report_id,
            strategy_id=strategy_id,
            prompt_id=prompt_id,
            repository_id=repository_id,
            bug_type=bug_type,
            error_message=error_message,
            stack_trace=stack_trace,
            llm_backend=llm_backend,
            llm_model=llm_model,
            status='running'
        )
        self.session.add(episode)
        self.session.flush()
        return episode

    def complete_episode(self, episode_id: int, status: str, reward_val: float,
                         fault_file: str, fault_function: str, fault_line: int,
                         fault_confidence: float, patch_proposal: str, analysis: str,
                         actions: list, tests_passed: int = 0, tests_failed: int = 0,
                         iterations: int = 1, files_changed: int = 0, lines_added: int = 0,
                         lines_removed: int = 0, editing_churn: float = 0.0,
                         execution_cost: float = 0.0, success: bool = False) -> DebuggingEpisode:
        episode = self.session.get(DebuggingEpisode, episode_id)
        if not episode:
            raise ValueError(f"Episode {episode_id} not found.")

        episode.status = status
        episode.reward = reward_val
        episode.fault_file = fault_file
        episode.fault_function = fault_function
        episode.fault_line = fault_line
        episode.fault_confidence = fault_confidence
        episode.fault_location = f"{fault_file}:{fault_function}:{fault_line}" if fault_file else ''
        episode.patch_proposal = patch_proposal
        episode.analysis = analysis
        episode.actions = json.dumps(actions) if isinstance(actions, list) else str(actions)
        episode.tests_passed = tests_passed
        episode.tests_failed = tests_failed
        episode.iterations = iterations
        episode.files_changed = files_changed
        episode.lines_added = lines_added
        episode.lines_removed = lines_removed
        episode.editing_churn = editing_churn
        episode.execution_cost = execution_cost
        episode.success = success
        episode.completed_at = datetime.utcnow()

        self.session.commit()
        return episode

    def get_episode(self, episode_id: int) -> Optional[DebuggingEpisode]:
        return self.session.get(DebuggingEpisode, episode_id)

    def list_recent_episodes(self, limit: int = 20) -> List[DebuggingEpisode]:
        return DebuggingEpisode.query.order_by(DebuggingEpisode.created_at.desc()).limit(limit).all()
