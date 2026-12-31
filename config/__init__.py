import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env', override=True)

class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-only-change-me')
    _db_url = os.getenv('DATABASE_URL')
    if _db_url and _db_url.startswith('sqlite:///') and not Path(_db_url[10:]).is_absolute():
        SQLALCHEMY_DATABASE_URI = f'sqlite:///{(BASE_DIR / _db_url[10:]).resolve().as_posix()}'
    elif _db_url:
        SQLALCHEMY_DATABASE_URI = _db_url
    else:
        SQLALCHEMY_DATABASE_URI = f'sqlite:///{(BASE_DIR / "database" / "app.db").resolve().as_posix()}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024
    GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
    GROQ_MODEL = os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b')
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
    OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
    LLM_BACKEND = os.getenv('LLM_BACKEND', 'groq')
    DEMO_MODE = os.getenv('DEMO_MODE', 'true').lower() == 'true'
    TEST_TIMEOUT = int(os.getenv('TEST_TIMEOUT', '30'))
    RETRIEVAL_ALPHA = float(os.getenv('RETRIEVAL_ALPHA', '0.55'))
    ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
    ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'change-me')
    ALLOW_PATCH_APPLY = os.getenv('ALLOW_PATCH_APPLY', 'true').lower() == 'true'
    UPLOAD_ROOT = BASE_DIR / 'repositories'
    BASE_DIR = BASE_DIR

from .loader import (
    get_retrieval_config,
    get_reward_config,
    get_models_config,
    get_strategies_config,
    get_memory_config,
    get_fault_localization_config,
    load_yaml
)

__all__ = [
    'Config',
    'BASE_DIR',
    'get_retrieval_config',
    'get_reward_config',
    'get_models_config',
    'get_strategies_config',
    'get_memory_config',
    'get_fault_localization_config',
    'load_yaml'
]
