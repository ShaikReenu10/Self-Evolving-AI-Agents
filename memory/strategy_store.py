from datetime import datetime
from typing import List, Optional, Dict, Any
from models.database_models import db, Strategy
from config.loader import get_strategies_config

class StrategyStore:
    """
    Manages long-term strategy statistics and empirical learning updates.
    """
    def __init__(self, db_session=None):
        self.session = db_session or db.session

    def seed_strategies(self):
        """
        Seeds default strategies from config/strategies.yaml if not present.
        """
        cfg_strategies = get_strategies_config()
        for item in cfg_strategies:
            strat_id = item.get('strategy_id')
            name = item.get('name')
            existing = Strategy.query.filter((Strategy.strategy_id == strat_id) | (Strategy.name == name)).first()
            if not existing:
                strat = Strategy(
                    strategy_id=strat_id,
                    name=name,
                    description=item.get('description', ''),
                    prompt_template=item.get('prompt_template', '')
                )
                self.session.add(strat)
            else:
                if not existing.strategy_id:
                    existing.strategy_id = strat_id
                if not existing.prompt_template:
                    existing.prompt_template = item.get('prompt_template', '')
        self.session.commit()

    def get_all_strategies(self) -> List[Strategy]:
        return Strategy.query.order_by(Strategy.id).all()

    def get_strategy_by_id(self, strategy_id) -> Optional[Strategy]:
        if isinstance(strategy_id, int):
            return self.session.get(Strategy, strategy_id)
        return Strategy.query.filter((Strategy.strategy_id == str(strategy_id)) | (Strategy.name == str(strategy_id))).first()

    def update_strategy_score(self, strategy: Strategy, reward: float, cost: float = 0.0, churn: float = 0.0, success: bool = None):
        """
        Online moving average updates for strategy statistics.
        """
        strategy.selection_count = (strategy.selection_count or 0) + 1
        is_success = (reward > 0) if success is None else bool(success)

        if is_success:
            strategy.success_count = (strategy.success_count or 0) + 1
        else:
            strategy.failure_count = (strategy.failure_count or 0) + 1

        n = strategy.selection_count
        # Incremental mean updates
        old_r = strategy.average_reward or 0.0
        strategy.average_reward = round(old_r + (reward - old_r) / n, 4)

        old_cost = strategy.average_cost or 0.0
        strategy.average_cost = round(old_cost + (cost - old_cost) / n, 4)

        old_churn = strategy.average_churn or 0.0
        strategy.average_churn = round(old_churn + (churn - old_churn) / n, 4)

        strategy.updated_at = datetime.utcnow()
        self.session.commit()
