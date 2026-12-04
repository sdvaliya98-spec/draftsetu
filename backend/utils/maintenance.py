import os
import shutil
import time
import logging
from datetime import datetime
from typing import Iterable, List, Optional
from backend.core.config import settings

logger = logging.getLogger("backend.maintenance")

_TEMP_BACKUP_MARKERS = (".tmp", ".partial", ".part", "-wal", "-shm", "-journal", ".lock")


def is_valid_backup_file(file_path: str) -> bool:
    """
    Returns True only for non-empty, regular SQLite `.db` backup files.
    Excludes directories, unrelated extensions, temp/partial files, SQLite sidecars,
    and 0-byte incomplete files.
    """
    try:
        if not file_path or not os.path.isfile(file_path):
            return False
        name = os.path.basename(file_path)
        lower_name = name.lower()
        if name.startswith(".") or name.startswith("~"):
            return False
        if not lower_name.endswith(".db"):
            return False
        if any(marker in lower_name for marker in _TEMP_BACKUP_MARKERS):
            return False
        st = os.stat(file_path)
        return st.st_size > 0
    except OSError:
        return False


def rotate_backups(
    backup_dir: str,
    keep_count: int = 10,
    protected_paths: Optional[Iterable[str]] = None,
) -> List[str]:
    """
    Retains the newest `keep_count` valid `.db` backups ordered by actual modification
    timestamp (`st_mtime_ns`), ignoring directories, unrelated files, and incomplete/temp files.
    Any file in `protected_paths` (such as the backup just created) is never deleted.
    Returns the list of removed file paths.
    """
    if not backup_dir or not os.path.isdir(backup_dir):
        return []

    protected_abs = {os.path.abspath(p) for p in (protected_paths or []) if p}
    candidates = []

    try:
        with os.scandir(backup_dir) as it:
            for entry in it:
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    if not is_valid_backup_file(entry.path):
                        continue
                    st = entry.stat(follow_symlinks=False)
                    if st.st_size <= 0:
                        continue
                    abs_path = os.path.abspath(entry.path)
                    is_protected = 1 if abs_path in protected_abs else 0
                    candidates.append((st.st_mtime_ns, is_protected, entry.name, abs_path, entry.path))
                except (FileNotFoundError, OSError):
                    continue
    except (FileNotFoundError, OSError) as scan_err:
        logger.warning(f"⚠️ Backup directory scan warning for {backup_dir}: {scan_err}")
        return []

    if keep_count < 0:
        keep_count = 0

    # Newest mtime first; deterministic tie-breaking puts newly created protected backup first, then filename
    candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)

    keep_abs = set(protected_abs)
    remaining_slots = max(0, keep_count - sum(1 for item in candidates if item[3] in protected_abs))
    for item in candidates:
        if item[3] in keep_abs:
            continue
        if remaining_slots <= 0:
            break
        keep_abs.add(item[3])
        remaining_slots -= 1

    removed: List[str] = []
    for _, _, _, abs_path, orig_path in candidates:
        if abs_path in keep_abs:
            continue
        try:
            os.remove(orig_path)
            removed.append(orig_path)
            logger.info(f"🗑️ Removed old backup: {orig_path}")
        except FileNotFoundError:
            continue
        except OSError as rm_err:
            logger.warning(f"⚠️ Failed to remove old backup {orig_path}: {rm_err}")

    return removed


def backup_database(keep_count: int = 10):
    """Creates an atomic timestamped backup of the SQLite database and rotates older backups."""
    if "sqlite" not in settings.DATABASE_URL:
        logger.warning("⚠️ Database backup skipped: Backup tool only supports SQLite database files.")
        return None

    db_path = settings.DATABASE_URL.split("///")[-1]
    if not os.path.exists(db_path):
        return None

    backup_dir = os.path.join(settings.BASE_DIR, "backups")
    os.makedirs(backup_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"document_system_{timestamp}.db")
    if os.path.exists(backup_path):
        ms = int(time.time() * 1000) % 100000
        backup_path = os.path.join(backup_dir, f"document_system_{timestamp}_{os.getpid()}_{ms:05d}.db")

    tmp_path = os.path.join(backup_dir, f".{os.path.basename(backup_path)}.{os.getpid()}.partial")

    try:
        # Checkpoint WAL to flush all transactions into main .db file before copying
        try:
            from backend import database
            database.checkpoint_sqlite_wal()
        except Exception as cp_err:
            logger.warning(f"WAL checkpoint before backup warning: {cp_err}")

        shutil.copy2(db_path, tmp_path)
        os.replace(tmp_path, backup_path)
        logger.info(f"✅ Database backup created: {backup_path}")

        rotate_backups(backup_dir, keep_count=keep_count, protected_paths=[backup_path])
        return backup_path
    except Exception as e:
        logger.error(f"❌ Backup failed: {e}")
        return None
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

def cleanup_old_outputs(days=7):
    """Deletes generated documents older than X days."""
    now = time.time()
    cutoff = now - (days * 86400)
    
    count = 0
    if os.path.exists(settings.OUTPUT_DIR):
        for f in os.listdir(settings.OUTPUT_DIR):
            file_path = os.path.join(settings.OUTPUT_DIR, f)
            if os.path.isfile(file_path) and os.path.getmtime(file_path) < cutoff:
                try:
                    os.remove(file_path)
                    count += 1
                except Exception as e:
                    logger.error(f"Error deleting {f}: {e}")
    
    if count > 0:
        logger.info(f"🧹 Cleaned up {count} old output documents.")

def check_storage_integrity():
    """Checks if template files exist for all database records."""
    # This would require a DB session, usually called from startup_event
    pass

def sanitize_filename(filename: str) -> str:
    """Sanitizes a filename to prevent path traversal and weird characters."""
    import re
    # Keep only alphanumeric, dots, and underscores
    name = os.path.basename(filename)
    name = re.sub(r'[^a-zA-Z0-9._-]', '_', name)
    return name

def cleanup_temp_previews(all_files: bool = False):
    """Deletes temporary preview files. If all_files is True, deletes all. Otherwise deletes files older than 1 hour (3600 seconds)."""
    import time
    count = 0
    now = time.time()
    cutoff = now - 3600 # 1 hour
    
    previews_dir = getattr(settings, "TEMP_PREVIEWS_DIR", None)
    if not previews_dir or not os.path.exists(previews_dir):
        return
        
    for f in os.listdir(previews_dir):
        file_path = os.path.join(previews_dir, f)
        if os.path.isfile(file_path):
            should_delete = all_files or os.path.getmtime(file_path) < cutoff
            if should_delete:
                try:
                    os.remove(file_path)
                    count += 1
                except Exception as e:
                    logger.error(f"Error deleting temporary preview file {f}: {e}")
                    
    if count > 0:
        logger.info(f"🧹 Temporary preview cleanup: deleted {count} files (all_files={all_files}).")

