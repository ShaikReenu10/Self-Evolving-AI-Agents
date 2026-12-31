import threading
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config.loader import get_strategies_config
from models.database_models import db, Strategy, PromptConfiguration
from models.migration import auto_migrate

_engines = {}
_session_factories = {}
_lock = threading.Lock()


def _workspace_tables():
    """All ORM tables except the central authentication `user` table."""
    return [
        table
        for name, table in db.metadata.tables.items()
        if name != 'user'
    ]


def get_user_db_path(user_id: int, base_dir: Path | None = None, user_db_dir: Path | None = None) -> Path:
    uid = int(user_id)
    if uid <= 0:
        raise ValueError(f'Invalid user_id: {user_id}')
    if user_db_dir is not None:
        folder = Path(user_db_dir)
    elif base_dir is not None:
        folder = Path(base_dir) / 'database' / 'users'
    else:
        folder = Path(__file__).resolve().parent.parent / 'database' / 'users'
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f'user_{uid}.db'


def _seed_workspace_defaults(session, strategies, prompts):
    """Seeds independent LTM strategies and SECE prompts starting from zero for this user."""
    changed = False
    cfg_strats = get_strategies_config()
    for item in cfg_strats:
        sid = item.get('strategy_id')
        name = item.get('name')
        existing = session.query(Strategy).filter(
            (Strategy.strategy_id == sid) | (Strategy.name == name)
        ).first()
        if not existing:
            session.add(Strategy(
                strategy_id=sid,
                name=name,
                description=item.get('description', ''),
                prompt_template=item.get('prompt_template', ''),
            ))
            changed = True
        else:
            if not existing.strategy_id:
                existing.strategy_id = sid
                changed = True
            if not existing.prompt_template:
                existing.prompt_template = item.get('prompt_template', '')
                changed = True

    for name, description in strategies:
        if not session.query(Strategy).filter_by(name=name).first():
            session.add(Strategy(name=name, description=description))
            changed = True

    for name, description, template in prompts:
        if not session.query(PromptConfiguration).filter_by(name=name).first():
            session.add(PromptConfiguration(name=name, description=description, template=template))
            changed = True

    if changed:
        session.commit()


def ensure_user_db(user_id: int, strategies, prompts, base_dir: Path | None = None, user_db_dir: Path | None = None):
    """Returns a SQLAlchemy sessionmaker bound to this user's isolated SQLite database file."""
    db_path = get_user_db_path(user_id, base_dir=base_dir, user_db_dir=user_db_dir)
    key = str(db_path.resolve())

    with _lock:
        factory = _session_factories.get(key)
        if factory is not None and db_path.exists():
            return factory

        # If a previously cached file was deleted externally, dispose old engine cleanly.
        old_engine = _engines.pop(key, None)
        if old_engine is not None:
            old_engine.dispose()

        engine = create_engine(
            f'sqlite:///{db_path.resolve().as_posix()}',
            connect_args={'check_same_thread': False},
            future=True,
        )
        db.metadata.create_all(bind=engine, tables=_workspace_tables())
        auto_migrate(engine)
        factory = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)

        with factory() as init_session:
            _seed_workspace_defaults(init_session, strategies, prompts)

        _engines[key] = engine
        _session_factories[key] = factory
        return factory


def open_user_session(user_id: int, strategies, prompts, base_dir: Path | None = None, user_db_dir: Path | None = None):
    """Opens a new SQLAlchemy Session bound to the user's dedicated SQLite database."""
    factory = ensure_user_db(
        user_id,
        strategies=strategies,
        prompts=prompts,
        base_dir=base_dir,
        user_db_dir=user_db_dir,
    )
    return factory()


def dispose_all_user_engines():
    """Disposes cached per-user SQLAlchemy engines (useful in tests/shutdown)."""
    with _lock:
        for engine in _engines.values():
            engine.dispose()
        _engines.clear()
        _session_factories.clear()
