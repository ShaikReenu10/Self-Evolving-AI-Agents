import json
import re
from typing import List, Dict, Any, Optional
from models.database_models import db, DebugExperience, Strategy
from config.loader import get_memory_config

class ExperienceRetriever:
    """
    Retrieves and ranks historical debugging experiences for cross-episode transfer.
    """
    def __init__(self, db_session=None):
        self.session = db_session or db.session
        cfg = get_memory_config()
        self.max_k = cfg.get('max_experiences_retrieved', 3)
        self.relevance_threshold = cfg.get('relevance_threshold', 0.25)
        weights = cfg.get('similarity_weights', {})
        self.w_bug_type = weights.get('bug_type_match', 0.40)
        self.w_symbols = weights.get('symbol_overlap', 0.35)
        self.w_pattern = weights.get('error_pattern_sim', 0.25)
        self.success_boost = cfg.get('success_boost', 0.20)

    def save_experience(self, bug_type: str, error_pattern: str, symbols: List[str],
                        strategy_id: Optional[int], solution_summary: str,
                        successful: bool, reward: float, episode_id: Optional[int] = None) -> DebugExperience:
        exp = DebugExperience(
            episode_id=episode_id,
            bug_type=bug_type or 'GeneralDefect',
            error_pattern=error_pattern or '',
            symbols=json.dumps(symbols or []),
            strategy_id=strategy_id,
            solution_summary=solution_summary or '',
            successful=successful,
            reward=reward
        )
        self.session.add(exp)
        self.session.commit()
        return exp

    def retrieve_relevant_experiences(self, bug_type: str, query: str,
                                      symbols: List[str], top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        k = top_k or self.max_k
        all_experiences = DebugExperience.query.all()
        if not all_experiences:
            return []

        query_tokens = set(re.findall(r'[a-zA-Z_][a-zA-Z0-9_]*', query.lower()))
        target_symbols = set(s.lower() for s in symbols)
        target_bug_type = (bug_type or '').strip().lower()

        scored = []
        for exp in all_experiences:
            # 1. Bug type similarity
            exp_bug = (exp.bug_type or '').lower()
            bug_type_score = 1.0 if target_bug_type and target_bug_type == exp_bug else (
                0.5 if (target_bug_type in exp_bug or exp_bug in target_bug_type) and target_bug_type else 0.0
            )

            # 2. Symbol overlap
            exp_symbols = set(s.lower() for s in exp.get_symbols())
            if target_symbols and exp_symbols:
                sym_overlap = len(target_symbols.intersection(exp_symbols)) / max(1, len(target_symbols.union(exp_symbols)))
            else:
                sym_overlap = 0.0

            # 3. Error pattern similarity
            exp_tokens = set(re.findall(r'[a-zA-Z_][a-zA-Z0-9_]*', (exp.error_pattern or '').lower()))
            if query_tokens and exp_tokens:
                pattern_sim = len(query_tokens.intersection(exp_tokens)) / max(1, len(query_tokens.union(exp_tokens)))
            else:
                pattern_sim = 0.0

            relevance = (
                self.w_bug_type * bug_type_score +
                self.w_symbols * sym_overlap +
                self.w_pattern * pattern_sim
            )

            if exp.successful:
                relevance += self.success_boost

            if relevance >= self.relevance_threshold:
                strat_name = exp.strategy.name if exp.strategy else 'General'
                scored.append({
                    'experience_id': exp.id,
                    'bug_type': exp.bug_type,
                    'strategy_name': strat_name,
                    'solution_summary': exp.solution_summary,
                    'symbols': exp.get_symbols(),
                    'successful': exp.successful,
                    'reward': exp.reward,
                    'relevance_score': round(relevance, 4)
                })

        scored.sort(key=lambda x: x['relevance_score'], reverse=True)
        return scored[:k]

    def format_cross_episode_context(self, experiences: List[Dict[str, Any]]) -> str:
        """
        Formats retrieved experiences as structured context clearly distinguishing
        historical experience from current repository facts.
        """
        if not experiences:
            return ""

        lines = [
            "============================================================",
            "PREVIOUS DEBUGGING EXPERIENCE (HISTORICAL GUIDANCE ONLY):",
            "Note: Use these past experiences as strategy inspiration.",
            "Do NOT blindly copy old patches or assume identical variable names.",
            "============================================================"
        ]

        for i, exp in enumerate(experiences, start=1):
            lines.append(f"\n[Case #{i}]")
            lines.append(f"Bug Type: {exp.get('bug_type', 'Unknown')}")
            lines.append(f"Successful Strategy: {exp.get('strategy_name', 'Default')}")
            lines.append(f"Relevant Symbols: {', '.join(exp.get('symbols', [])[:6])}")
            lines.append(f"Resolution Approach: {exp.get('solution_summary', 'Applied minimal targeted fix.')}")
            lines.append(f"Historical Reward: {exp.get('reward', 0.0)}")

        lines.append("\n============================================================\n")
        return '\n'.join(lines)
