import logging
import os
import sys

logger = logging.getLogger("backend.gunicorn")

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_BACKEND_DIR)


def _ensure_import_paths() -> tuple[str, str]:
    """
    Ensures the repository root (e.g. /app in Docker) is present on sys.path before any
    `backend.*` imports occur, while keeping the backend directory available for any
    legacy relative-to-backend imports.
    """
    if _BACKEND_DIR not in sys.path:
        sys.path.append(_BACKEND_DIR)
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    elif sys.path.index(_REPO_ROOT) > (sys.path.index(_BACKEND_DIR) if _BACKEND_DIR in sys.path else len(sys.path)):
        sys.path.remove(_REPO_ROOT)
        sys.path.insert(0, _REPO_ROOT)
    return _REPO_ROOT, _BACKEND_DIR


_ensure_import_paths()


def on_starting(server):
    """
    Runs database schema creation and migrations once in the Gunicorn master
    process before worker processes fork, then disposes pooled connections so
    workers never inherit shared file descriptors across fork().
    Workers remain additionally protected by database._schema_migration_lock.
    """
    _ensure_import_paths()
    try:
        import backend.models  # noqa: F401 - register ORM models before create_all
        from backend import database

        logger.info("Running single-shot schema initialization in Gunicorn master process...")
        database.initialize_database_schema(database.engine)
        database.engine.dispose()
        os.environ["DRAFTSETU_SCHEMA_READY"] = "1"
    except Exception:
        os.environ.pop("DRAFTSETU_SCHEMA_READY", None)
        logger.exception("Gunicorn master schema initialization failed; aborting startup.")
        raise
