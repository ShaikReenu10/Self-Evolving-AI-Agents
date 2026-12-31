from typing import List, Dict, Any, Optional
from models.database_models import db, DebuggingEpisode, DebugExperience, Strategy
from .episode_store import EpisodeStore
from .strategy_store import StrategyStore
from .experience_retriever import ExperienceRetriever
from config.loader import get_memory_config

class MemoryManager:
    """
    Unified Persistent Debugging Memory System.
    Maintains:
    - EpisodeStore (historical debugging episodes)
    - StrategyStore (adaptive strategy metrics & empirical learning)
    - ExperienceRetriever (cross-episode strategy transfer)
    """
    def __init__(self, db_session=None):
        self.session = db_session or db.session
        self.episode_store = EpisodeStore(self.session)
        self.strategy_store = StrategyStore(self.session)
        self.experience_retriever = ExperienceRetriever(self.session)
        self.config = get_memory_config()

    def is_enabled(self) -> bool:
        return bool(self.config.get('memory_enabled', True))

    def save_debug_episode(self, bug_report_id: int, strategy_id: Optional[int] = None,
                           prompt_id: Optional[int] = None, repository_id: Optional[int] = None,
                           bug_type: str = '', error_message: str = '', stack_trace: str = '',
                           llm_backend: str = 'groq', llm_model: str = '') -> DebuggingEpisode:
        return self.episode_store.save_episode(
            bug_report_id=bug_report_id,
            strategy_id=strategy_id,
            prompt_id=prompt_id,
            repository_id=repository_id,
            bug_type=bug_type,
            error_message=error_message,
            stack_trace=stack_trace,
            llm_backend=llm_backend,
            llm_model=llm_model
        )

    def complete_debug_episode(self, episode_id: int, status: str, reward_val: float,
                               fault_file: str, fault_function: str, fault_line: int,
                               fault_confidence: float, patch_proposal: str, analysis: str,
                               actions: list, tests_passed: int = 0, tests_failed: int = 0,
                               iterations: int = 1, files_changed: int = 0, lines_added: int = 0,
                               lines_removed: int = 0, editing_churn: float = 0.0,
                               execution_cost: float = 0.0, success: bool = False) -> DebuggingEpisode:
        return self.episode_store.complete_episode(
            episode_id=episode_id,
            status=status,
            reward_val=reward_val,
            fault_file=fault_file,
            fault_function=fault_function,
            fault_line=fault_line,
            fault_confidence=fault_confidence,
            patch_proposal=patch_proposal,
            analysis=analysis,
            actions=actions,
            tests_passed=tests_passed,
            tests_failed=tests_failed,
            iterations=iterations,
            files_changed=files_changed,
            lines_added=lines_added,
            lines_removed=lines_removed,
            editing_churn=editing_churn,
            execution_cost=execution_cost,
            success=success
        )

    def retrieve_relevant_experiences(self, bug_type: str, query: str,
                                      symbols: List[str], top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        if not self.is_enabled() or not self.config.get('cross_episode_transfer', True):
            return []
        return self.experience_retriever.retrieve_relevant_experiences(
            bug_type=bug_type,
            query=query,
            symbols=symbols,
            top_k=top_k
        )

    def save_successful_strategy(self, strategy: Strategy, reward: float,
                                 cost: float = 0.0, churn: float = 0.0):
        self.strategy_store.update_strategy_score(strategy, reward, cost=cost, churn=churn, success=True)

    def save_failed_strategy(self, strategy: Strategy, reward: float,
                             cost: float = 0.0, churn: float = 0.0):
        self.strategy_store.update_strategy_score(strategy, reward, cost=cost, churn=churn, success=False)

    def update_strategy_score(self, strategy: Strategy, reward: float,
                              cost: float = 0.0, churn: float = 0.0, success: Optional[bool] = None):
        self.strategy_store.update_strategy_score(strategy, reward, cost=cost, churn=churn, success=success)

    def get_cross_episode_context(self, bug_type: str, query: str, symbols: List[str]) -> str:
        if not self.is_enabled() or not self.config.get('cross_episode_transfer', True):
            return ""
        experiences = self.retrieve_relevant_experiences(bug_type, query, symbols)
        return self.experience_retriever.format_cross_episode_context(experiences)

    def record_experience(self, bug_type: str, error_pattern: str, symbols: List[str],
                          strategy_id: Optional[int], solution_summary: str,
                          successful: bool, reward: float, episode_id: Optional[int] = None) -> Optional[DebugExperience]:
        if not self.is_enabled():
            return None
        return self.experience_retriever.save_experience(
            bug_type=bug_type,
            error_pattern=error_pattern,
            symbols=symbols,
            strategy_id=strategy_id,
            solution_summary=solution_summary,
            successful=successful,
            reward=reward,
            episode_id=episode_id
        )
