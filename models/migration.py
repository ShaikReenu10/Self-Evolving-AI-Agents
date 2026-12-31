import sqlite3
from pathlib import Path
from sqlalchemy import text

NEW_COLUMNS = [
    ('strategy', 'strategy_id', 'VARCHAR(80)'),
    ('strategy', 'prompt_template', "TEXT DEFAULT ''"),
    ('strategy', 'average_cost', 'FLOAT DEFAULT 0.0'),
    ('strategy', 'average_churn', 'FLOAT DEFAULT 0.0'),

    ('code_chunk', 'symbol_type', "VARCHAR(80) DEFAULT 'function'"),
    ('code_chunk', 'language', "VARCHAR(40) DEFAULT ''"),
    ('code_chunk', 'symbols_json', "TEXT DEFAULT '[]'"),
    ('code_chunk', 'embedding_json', "TEXT DEFAULT '[]'"),

    ('bug_report', 'bug_type', "VARCHAR(120) DEFAULT ''"),
    ('bug_report', 'error_message', "TEXT DEFAULT ''"),

    ('debugging_episode', 'repository_id', 'INTEGER'),
    ('debugging_episode', 'bug_type', "VARCHAR(120) DEFAULT ''"),
    ('debugging_episode', 'error_message', "TEXT DEFAULT ''"),
    ('debugging_episode', 'stack_trace', "TEXT DEFAULT ''"),
    ('debugging_episode', 'fault_location', "VARCHAR(500) DEFAULT ''"),
    ('debugging_episode', 'llm_backend', "VARCHAR(80) DEFAULT 'groq'"),
    ('debugging_episode', 'llm_model', "VARCHAR(120) DEFAULT ''"),
    ('debugging_episode', 'tests_passed', 'INTEGER DEFAULT 0'),
    ('debugging_episode', 'tests_failed', 'INTEGER DEFAULT 0'),
    ('debugging_episode', 'iterations', 'INTEGER DEFAULT 1'),
    ('debugging_episode', 'files_changed', 'INTEGER DEFAULT 0'),
    ('debugging_episode', 'lines_added', 'INTEGER DEFAULT 0'),
    ('debugging_episode', 'lines_removed', 'INTEGER DEFAULT 0'),
    ('debugging_episode', 'editing_churn', 'FLOAT DEFAULT 0.0'),
    ('debugging_episode', 'execution_cost', 'FLOAT DEFAULT 0.0'),
    ('debugging_episode', 'success', 'BOOLEAN DEFAULT 0'),
    ('debugging_episode', 'timestamp', 'DATETIME'),

    ('debugging_episode', 'patch_applied', 'BOOLEAN DEFAULT 0'),
    ('debugging_episode', 'patch_success', 'BOOLEAN DEFAULT 0'),
    ('debugging_episode', 'is_clean_scan', 'BOOLEAN DEFAULT 0'),
    ('fault_localization', 'reason', "TEXT DEFAULT ''"),
    ('retrieved_context', 'class_name', "VARCHAR(160) DEFAULT ''"),
    ('reward', 'editing_churn', 'FLOAT DEFAULT 0.0'),
    ('reward', 'clean_scan_zero', 'BOOLEAN DEFAULT 0'),
]

def auto_migrate(db_instance):
    """
    Safely inspects existing SQLite tables and adds any missing columns.
    Ensures complete backward compatibility with pre-existing SQLite databases.
    """
    try:
        engine = db_instance.engine if hasattr(db_instance, 'engine') else db_instance
        with engine.connect() as conn:
            for table, col, col_def in NEW_COLUMNS:
                try:
                    result = conn.execute(text(f"PRAGMA table_info({table})"))
                    existing_cols = [row[1] for row in result.fetchall()]
                    if existing_cols and col not in existing_cols:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}"))
                        conn.commit()
                except Exception:
                    pass
    except Exception:
        pass
