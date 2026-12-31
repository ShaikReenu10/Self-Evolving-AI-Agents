import os
from pathlib import Path
import yaml

CONFIG_DIR = Path(__file__).resolve().parent

def load_yaml(filename: str, default: dict = None) -> dict:
    filepath = CONFIG_DIR / filename
    if not filepath.exists():
        return default or {}
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
            return data if isinstance(data, dict) else (default or {})
    except Exception:
        return default or {}

def get_retrieval_config() -> dict:
    cfg = load_yaml('retrieval.yaml', {
        'dense_weight': 0.6,
        'sparse_weight': 0.4,
        'top_k_dense': 10,
        'top_k_sparse': 10,
        'final_top_k': 8,
        'min_symbol_score': 0.1,
        'symbol_boost': 0.25
    })
    # Environment variable overrides
    if 'RETRIEVAL_ALPHA' in os.environ:
        try:
            cfg['dense_weight'] = float(os.environ['RETRIEVAL_ALPHA'])
            cfg['sparse_weight'] = 1.0 - cfg['dense_weight']
        except ValueError:
            pass
    return cfg

def get_reward_config() -> dict:
    return load_yaml('reward.yaml', {
        'reward': {
            'successful_test': 10.0,
            'partial_test': 3.0,
            'failed_test': -3.0,
            'edit_cost': 0.1,
            'execution_cost': 0.01,
            'unnecessary_edit': -1.0,
            'localization_weight': 5.0
        },
        'churn_weights': {
            'lines_added': 1.0,
            'lines_removed': 1.0,
            'files_changed': 2.0,
            'failed_patch': 3.0,
            'reverted_patch': 5.0
        }
    })

def get_models_config() -> dict:
    return load_yaml('models.yaml', {
        'default_backend': 'groq',
        'offline_fallback': False,
        'models': {
            'groq': {'provider': 'groq', 'model_name': 'openai/gpt-oss-120b', 'temperature': 0.1, 'max_tokens': 2048},
            'mock': {'provider': 'mock', 'model_name': 'mock-debug-llm'}
        }
    })

def get_strategies_config() -> list:
    data = load_yaml('strategies.yaml', {'strategies': []})
    return data.get('strategies', [])

def get_memory_config() -> dict:
    return load_yaml('memory.yaml', {
        'memory_enabled': True,
        'cross_episode_transfer': True,
        'max_experiences_retrieved': 3,
        'relevance_threshold': 0.25,
        'db_path': 'database/app.db'
    })

def get_fault_localization_config() -> dict:
    return load_yaml('fault_localization.yaml', {
        'weights': {
            'w1_stack_trace': 0.30,
            'w2_retrieval': 0.25,
            'w3_symbol_match': 0.20,
            'w4_test_failure': 0.15,
            'w5_historical': 0.10
        },
        'ranks_to_evaluate': [1, 3, 5, 10],
        'target_reference_top1_acc': 0.476
    })
