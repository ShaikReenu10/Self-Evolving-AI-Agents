import json
import logging
import time
from pathlib import Path
from typing import Dict, Any, List, Optional

from retrieval.hybrid_retriever import HybridRetriever
from retrieval.symbol_extractor import extract_symbols_from_query
from memory.memory_manager import MemoryManager
from agents.strategy_selector import PromptStrategySelector
from agents.fault_localizer import FaultLocalizer
from prompts.strategy_prompts import build_dynamic_debugging_prompt
from llm.model_config import get_llm_executor
from execution.patch_executor import SafePatchExecutor
from execution.test_runner import run_test, detect_test_command
from execution.execution_tracker import ExecutionTracker
from models.database_models import db, Strategy, DebuggingEpisode, RetrievedContext, TestExecution, Reward, FaultLocalization, AgentAction

logger = logging.getLogger('debugging_agent')

class DebuggingAgent:
    """
    Execution-grounded, repository-aware, adaptive debugging agent with persistent
    learning and cross-episode strategy transfer.
    Implements the complete 19-step debugging episode pipeline.
    """
    def __init__(self, memory_manager: Optional[MemoryManager] = None,
                 llm_backend: Optional[str] = None,
                 llm_model: Optional[str] = None,
                 max_iterations: int = 3,
                 timeout: int = 30):
        self.memory = memory_manager or MemoryManager()
        self.strategy_selector = PromptStrategySelector()
        self.fault_localizer = FaultLocalizer()
        self.hybrid_retriever = HybridRetriever()
        self.llm = get_llm_executor(backend=llm_backend, model_name=llm_model)
        self.max_iterations = max_iterations
        self.timeout = timeout
        self.llm_backend_name = llm_backend or getattr(self.llm, 'provider', 'groq')
        self.llm_model_name = llm_model or getattr(self.llm, 'model_name', '')

    def run_episode(self, bug_report: Dict[str, Any], repository_path: str,
                    code_chunks: List[Dict[str, Any]], repository_id: Optional[int] = None,
                    test_command: Optional[str] = None, language: str = '',
                    episode_db_id: Optional[int] = None) -> Dict[str, Any]:
        """
        Executes Steps 1 to 19 of the debugging pipeline.
        """
        start_time = time.perf_counter()
        tracker = ExecutionTracker()
        patch_executor = SafePatchExecutor(workspace_root=repository_path, tracker=tracker)

        # STEP 1: Receive bug report
        title = bug_report.get('title', 'Unknown Bug')
        description = bug_report.get('description', '')
        stack_trace = bug_report.get('stack_trace', '')
        failing_test = bug_report.get('failing_test', '')
        bug_type = bug_report.get('bug_type', '')

        # STEP 2: Parse error message & stack trace
        if not bug_type:
            # Infer bug type from title, description, or stack trace
            for term in ('NullPointerException', 'ZeroDivisionError', 'AssertionError', 'KeyError', 'IndexError', 'TypeError', 'ValueError', 'AttributeError'):
                if term.lower() in f"{title} {description} {stack_trace}".lower():
                    bug_type = term
                    break
            if not bug_type:
                bug_type = 'GeneralDefect'

        query_text = f"{title} {description} {stack_trace} {failing_test}".strip()
        print(f"\n[EPISODE START]\nBug: {title} ({bug_type})\nRepository: {repository_path}")

        # STEP 3: Hybrid repository retrieval (dense + sparse)
        retrieved_contexts = self.hybrid_retriever.retrieve(chunks=code_chunks, query=query_text)
        print(f"[RETRIEVAL]\nDense results: {self.hybrid_retriever.top_k_dense}\nSparse results: {self.hybrid_retriever.top_k_sparse}\nHybrid results: {len(retrieved_contexts)}")

        # STEP 4: Extract exact code symbols
        exact_symbols = extract_symbols_from_query(query_text)

        # STEP 5: Retrieve relevant previous debugging experiences
        all_symbol_tokens = exact_symbols.get('all_symbols', [])
        previous_experiences = self.memory.retrieve_relevant_experiences(
            bug_type=bug_type,
            query=query_text,
            symbols=all_symbol_tokens,
            top_k=3
        )
        print(f"[MEMORY]\nRelevant experiences: {len(previous_experiences)}")
        cross_experience_text = self.memory.get_cross_episode_context(bug_type, query_text, all_symbol_tokens)

        # STEP 6: Generate candidate debugging strategies
        available_strategies = self.memory.strategy_store.get_all_strategies()
        if not available_strategies:
            self.memory.strategy_store.seed_strategies()
            available_strategies = self.memory.strategy_store.get_all_strategies()

        # Database Episode initialization
        bug_report_id = bug_report.get('id') or bug_report.get('bug_id', 1)
        if episode_db_id:
            episode_obj = db.session.get(DebuggingEpisode, episode_db_id)
        else:
            episode_obj = self.memory.save_debug_episode(
                bug_report_id=bug_report_id,
                repository_id=repository_id,
                bug_type=bug_type,
                error_message=title,
                stack_trace=stack_trace,
                llm_backend=self.llm_backend_name,
                llm_model=self.llm_model_name
            )

        # Save retrieved contexts to DB if not already present
        if episode_obj and hasattr(episode_obj, 'id'):
            for item in retrieved_contexts:
                db.session.add(RetrievedContext(
                    episode_id=episode_obj.id,
                    file_path=item.get('file_path', ''),
                    function_name=item.get('function_name', ''),
                    class_name=item.get('class_name', ''),
                    start_line=item.get('start_line', 1),
                    end_line=item.get('end_line', 1),
                    bm25_score=item.get('bm25_score', 0.0),
                    dense_score=item.get('dense_score', 0.0),
                    hybrid_score=item.get('hybrid_score', 0.0),
                    content=item.get('content', '')
                ))
            db.session.commit()

        # State tracking for multi-iteration loop
        current_iteration = 0
        tests_passed = False
        final_test_result = {'status': 'not_run', 'passed_count': 0, 'failed_count': 0}
        final_analysis = {}
        final_reward_data = {}
        chosen_strategy = None
        execution_history = []
        applied_patch = ""

        # Test command resolution
        cmd = test_command or detect_test_command(repository_path, language)

        # STEP 18: Loop until tests pass or max iterations reached
        while current_iteration < self.max_iterations and not tests_passed:
            current_iteration += 1
            tracker.increment_iteration()
            print(f"\n--- Iteration {current_iteration} / {self.max_iterations} ---")

            # STEP 7: Adaptive strategy selector chooses the most appropriate strategy
            chosen_strategy = self.strategy_selector.select(
                strategies=available_strategies,
                bug_report=bug_report,
                has_previous_experience=bool(previous_experiences)
            )
            strat_id = getattr(chosen_strategy, 'strategy_id', getattr(chosen_strategy, 'name', 'STRATEGY_1'))
            print(f"[STRATEGY]\nSelected: {strat_id} ({getattr(chosen_strategy, 'name', '')})")

            # STEP 8: Construct dynamic prompt
            dynamic_prompt = build_dynamic_debugging_prompt(
                bug=bug_report,
                context=retrieved_contexts,
                strategy_id=strat_id,
                symbols=exact_symbols,
                cross_experience=cross_experience_text,
                execution_history=execution_history
            )

            # STEP 9: Send prompt to frozen LLM
            print(f"[LLM]\nBackend: {self.llm_backend_name}\nModel: {self.llm_model_name}")
            analysis = self.llm.analyze_code(
                bug=bug_report,
                context=retrieved_contexts,
                strategy_prompt=dynamic_prompt,
                cross_experience=cross_experience_text
            )
            final_analysis = analysis

            # STEP 10: Generate candidate patch
            patch_proposal = analysis.get('patch_proposal', '')
            fault_loc = analysis.get('fault_localization') or {}
            target_file = fault_loc.get('file') or (retrieved_contexts[0].get('file_path') if retrieved_contexts else '')

            patch_applied = False
            if patch_proposal:
                # STEP 11: Apply patch safely (with syntax checking & rollback protection)
                patch_applied, patch_msg = patch_executor.apply_patch_string(patch_proposal, default_target_file=target_file)
                if patch_applied:
                    applied_patch = patch_proposal
                    print(f"[PATCH]\n{patch_msg}")
                else:
                    print(f"[PATCH]\nPatch could not be safely applied: {patch_msg}")

            # STEP 12: Run tests
            test_run = run_test(cmd, repository_path, timeout=self.timeout, language=language)
            final_test_result = test_run
            tracker.add_execution_time(test_run.get('duration', 0.0))
            print(f"[EXECUTION]\nStatus: {test_run.get('status')}\nTests passed: {test_run.get('passed_count')}\nTests failed: {test_run.get('failed_count')}")

            # Record iteration history
            execution_history.append({
                'iteration': current_iteration,
                'status': test_run.get('status'),
                'passed': test_run.get('passed_count', 0),
                'failed': test_run.get('failed_count', 0),
                'error_summary': test_run.get('stderr') or test_run.get('stdout') or ''
            })

            if test_run.get('status') == 'passed':
                tests_passed = True
                patch_executor.commit_patch()
            else:
                # Revert unverified changes before next attempt
                patch_executor.rollback()

            # STEP 14: Calculate reward
            conf = float(fault_loc.get('confidence', 0.0) or (retrieved_contexts[0].get('hybrid_score', 0.0) if retrieved_contexts else 0.0))
            churn_summary = tracker.get_summary()

            reward_data = self.strategy_selector.learner.evaluate_action(
                test_result=test_run,
                fault_confidence=conf,
                files_changed=churn_summary['files_changed'],
                lines_changed=churn_summary['lines_added'] + churn_summary['lines_removed'],
                execution_time=tracker.execution_time,
                action_count=len(analysis.get('recommended_actions', [])),
                failed_patches=churn_summary['failed_patches'],
                reverted_patches=churn_summary['reverted_patches']
            )
            final_reward_data = reward_data
            print(f"[REWARD]\nReward: {reward_data['total_reward']}\nEditing Churn: {reward_data['editing_churn']}")

            # STEP 15: Update strategy statistics
            if chosen_strategy:
                self.strategy_selector.update(
                    strategy_store=self.memory.strategy_store,
                    strategy=chosen_strategy,
                    reward=reward_data['total_reward'],
                    cost=reward_data['action_cost'],
                    churn=reward_data['editing_churn'],
                    success=tests_passed
                )

        # Multi-signal Fault Localization Ranking
        ranked_faults = self.fault_localizer.localize(
            candidate_chunks=retrieved_contexts,
            bug_report=bug_report,
            historical_experiences=previous_experiences,
            test_output=final_test_result.get('stdout', '') + final_test_result.get('stderr', '')
        )

        top_fault = ranked_faults[0] if ranked_faults else {}
        fault_file = top_fault.get('file_path', '')
        fault_function = top_fault.get('function_name', '')
        fault_line = int(top_fault.get('line_number', 1) or 1)
        fault_confidence = float(top_fault.get('final_score', 0.0))

        # STEP 16: Store successful/failed experience in persistent memory
        solution_summary = final_analysis.get('final_summary') or final_analysis.get('analysis', '')[:300]
        self.memory.record_experience(
            bug_type=bug_type,
            error_pattern=title,
            symbols=exact_symbols.get('all_symbols', [])[:10],
            strategy_id=chosen_strategy.id if chosen_strategy else None,
            solution_summary=solution_summary,
            successful=tests_passed,
            reward=final_reward_data.get('total_reward', 0.0),
            episode_id=episode_obj.id if episode_obj else None
        )
        print("[MEMORY UPDATE]\nExperience stored: YES")

        churn_summary = tracker.get_summary()
        status_str = 'success' if tests_passed else 'needs_review'

        # Persist episode details and relations
        if episode_obj and hasattr(episode_obj, 'id'):
            self.memory.complete_debug_episode(
                episode_id=episode_obj.id,
                status=status_str,
                reward_val=final_reward_data.get('total_reward', 0.0),
                fault_file=fault_file,
                fault_function=fault_function,
                fault_line=fault_line,
                fault_confidence=fault_confidence,
                patch_proposal=applied_patch or final_analysis.get('patch_proposal', ''),
                analysis=final_analysis.get('analysis', ''),
                actions=final_analysis.get('recommended_actions', []),
                tests_passed=final_test_result.get('passed_count', 0),
                tests_failed=final_test_result.get('failed_count', 0),
                iterations=current_iteration,
                files_changed=churn_summary['files_changed'],
                lines_added=churn_summary['lines_added'],
                lines_removed=churn_summary['lines_removed'],
                editing_churn=churn_summary['editing_churn'],
                execution_cost=final_reward_data.get('action_cost', 0.0),
                success=tests_passed
            )

            # Persist test execution and reward records
            db.session.add(TestExecution(
                episode_id=episode_obj.id,
                command=cmd,
                status=final_test_result.get('status', 'failed'),
                exit_code=final_test_result.get('exit_code'),
                stdout=final_test_result.get('stdout', '')[:20000],
                stderr=final_test_result.get('stderr', '')[:20000],
                duration=final_test_result.get('duration', 0.0),
                passed_count=final_test_result.get('passed_count', 0),
                failed_count=final_test_result.get('failed_count', 0)
            ))

            db.session.add(Reward(
                episode_id=episode_obj.id,
                total_reward=final_reward_data.get('total_reward', 0.0),
                test_reward=final_reward_data.get('test_reward', 0.0),
                localization_reward=final_reward_data.get('localization_reward', 0.0),
                action_cost=final_reward_data.get('action_cost', 0.0),
                failure_penalty=final_reward_data.get('failure_penalty', 0.0),
                editing_penalty=final_reward_data.get('editing_penalty', 0.0)
            ))

            for rank_item in ranked_faults[:5]:
                db.session.add(FaultLocalization(
                    episode_id=episode_obj.id,
                    file_path=rank_item.get('file_path', ''),
                    function_name=rank_item.get('function_name', ''),
                    line_number=rank_item.get('line_number', 1),
                    retrieval_score=rank_item.get('retrieval_score', 0.0),
                    llm_confidence=rank_item.get('final_score', 0.0),
                    test_evidence=rank_item.get('test_evidence', 0.0),
                    final_score=rank_item.get('final_score', 0.0),
                    rank=rank_item.get('rank', 1),
                    reason=rank_item.get('reason', '')
                ))

            for action in final_analysis.get('recommended_actions', []):
                db.session.add(AgentAction(
                    episode_id=episode_obj.id,
                    action='RECOMMENDATION',
                    payload=str(action),
                    allowed=False,
                    rejection_reason='Execution-grounded action logged for review.'
                ))
            db.session.commit()

        # STEP 19: Return comprehensive structured result
        total_duration = round(time.perf_counter() - start_time, 3)
        return {
            'episode_id': episode_obj.id if episode_obj else None,
            'status': status_str,
            'success': tests_passed,
            'bug_type': bug_type,
            'final_patch': applied_patch or final_analysis.get('patch_proposal', ''),
            'fault_location': {
                'file': fault_file,
                'function': fault_function,
                'line': fault_line,
                'confidence': fault_confidence
            },
            'ranked_faults': ranked_faults,
            'strategy_used': {
                'strategy_id': getattr(chosen_strategy, 'strategy_id', 'STRATEGY_1') if chosen_strategy else 'STRATEGY_1',
                'name': getattr(chosen_strategy, 'name', '') if chosen_strategy else '',
                'average_reward': getattr(chosen_strategy, 'average_reward', 0.0) if chosen_strategy else 0.0
            },
            'tests_executed': cmd,
            'test_results': final_test_result,
            'reward': final_reward_data,
            'editing_churn': churn_summary['editing_churn'],
            'files_changed': churn_summary['files_changed'],
            'lines_added': churn_summary['lines_added'],
            'lines_removed': churn_summary['lines_removed'],
            'execution_cost': final_reward_data.get('action_cost', 0.0),
            'relevant_historical_experience': previous_experiences,
            'iterations': current_iteration,
            'duration_seconds': total_duration,
            'analysis': final_analysis
        }
