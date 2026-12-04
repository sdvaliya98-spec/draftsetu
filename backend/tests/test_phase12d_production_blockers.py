"""
Phase 12D — Production Blocker Remediation Test Suite (LOCAL ONLY)
==================================================================
Covers:
1. Cross-process SQLite migration locking, single rebuild across concurrent workers,
   40,011-row + index preservation, lock timeout, and transactional rollback safety.
2. OCR dependency pinning (`pypdfium2`, `rapidocr-onnxruntime`, `onnxruntime`),
   Dockerfile system deps/Gunicorn config, page rendering, image-only OCR fallback,
   native-text OCR skip, and Corporation scale=1.2 verification.
3. Backup rotation by actual modification time (`pre_*` vs timestamped names,
   >10 backups, newly created backup retention, ignoring directories/unrelated/
   incomplete files, deterministic equal-timestamp ordering, and FS error safety).
"""

import os
import sys
import time
import shutil
import sqlite3
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from sqlalchemy import create_engine, inspect as sa_inspect, text
from sqlalchemy.pool import NullPool

from backend import database, models, gunicorn_conf
from backend.core.config import settings
from backend.services import jantri_scanner as js
from backend.utils import maintenance


REPO_ROOT = Path(__file__).resolve().parents[2]


def _seed_legacy_40011_sqlite(db_path: Path, row_count: int = 40011) -> None:
    """Creates a legacy SQLite schema with NOT NULL district_id, indexes, and row_count rows."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR, is_admin BOOLEAN DEFAULT 0);
            INSERT INTO users (id, username, is_admin) VALUES (1, 'admin', 1);
            CREATE TABLE wallet_transactions (id INTEGER PRIMARY KEY);
            CREATE TABLE payment_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                order_id VARCHAR NOT NULL UNIQUE,
                payment_id VARCHAR UNIQUE,
                plan_id VARCHAR NOT NULL,
                amount INTEGER NOT NULL,
                credits INTEGER NOT NULL,
                status VARCHAR NOT NULL,
                error_code VARCHAR,
                error_description VARCHAR,
                wallet_transaction_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE jantri_districts (id INTEGER PRIMARY KEY, name_gu VARCHAR, name_en VARCHAR, code VARCHAR);
            INSERT INTO jantri_districts (id, name_gu, name_en, code) VALUES (1, 'અમદાવાદ', 'Ahmedabad', 'GJ-01');
            CREATE TABLE jantri_categories (id INTEGER PRIMARY KEY, code VARCHAR, name_gu VARCHAR, name_en VARCHAR);
            INSERT INTO jantri_categories (id, code, name_gu, name_en) VALUES (1, 'AGRICULTURE', 'ખેતી', 'Agriculture');
            CREATE TABLE jantri_documents (id INTEGER PRIMARY KEY, title VARCHAR, scan_status VARCHAR);
            INSERT INTO jantri_documents (id, title, scan_status) VALUES (1, 'LEGACY-40K-DOC', 'COMPLETED');
            CREATE TABLE jantri_scan_jobs (
                id INTEGER PRIMARY KEY,
                job_id VARCHAR NOT NULL UNIQUE,
                document_id INTEGER NOT NULL,
                status VARCHAR,
                total_pages INTEGER DEFAULT 0,
                current_page INTEGER DEFAULT 0,
                detected_villages_count INTEGER DEFAULT 0,
                progress_percent INTEGER DEFAULT 0,
                error_message TEXT,
                started_at DATETIME,
                completed_at DATETIME
            );
            CREATE TABLE jantri_village_mappings (
                id INTEGER PRIMARY KEY,
                document_id INTEGER NOT NULL,
                district_id INTEGER NOT NULL,
                raw_village_name VARCHAR NOT NULL,
                pdf_start_page INTEGER NOT NULL,
                pdf_end_page INTEGER NOT NULL,
                approval_status VARCHAR DEFAULT 'Pending Review',
                is_published BOOLEAN DEFAULT 0
            );
            CREATE INDEX ix_jvm_doc_id ON jantri_village_mappings(document_id);
            CREATE INDEX ix_jvm_pub ON jantri_village_mappings(is_published);
            """
        )
        rows = [
            (
                i,
                1,
                1,
                f"Village_{i}",
                ((i - 1) % 500) + 1,
                ((i - 1) % 500) + 1,
                "Approved" if i <= 100 else "Pending Review",
                1 if i <= 50 else 0,
            )
            for i in range(1, row_count + 1)
        ]
        conn.executemany(
            "INSERT INTO jantri_village_mappings "
            "(id, document_id, district_id, raw_village_name, pdf_start_page, pdf_end_page, approval_status, is_published) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
    finally:
        conn.close()


def test_01_concurrent_multiprocess_workers_rebuild_sqlite_table_once(tmp_path):
    """Simulates 4 concurrent Gunicorn workers racing at startup on a 40,011-row legacy SQLite DB."""
    db_path = tmp_path / "concurrent_40k.db"
    _seed_legacy_40011_sqlite(db_path, row_count=40011)

    worker_script = (
        "import os, sys, time, logging\n"
        "from sqlalchemy import create_engine\n"
        "from sqlalchemy.pool import NullPool\n"
        "from backend import database\n"
        "db_url = sys.argv[1]\n"
        "barrier_dir = sys.argv[2]\n"
        "worker_idx = sys.argv[3]\n"
        "rebuilds = []\n"
        "orig_info = database.logger.info\n"
        "def capture_info(msg, *args, **kwargs):\n"
        "    if 'Migrated jantri_village_mappings.district_id to nullable' in str(msg):\n"
        "        rebuilds.append(str(msg))\n"
        "    return orig_info(msg, *args, **kwargs)\n"
        "database.logger.info = capture_info\n"
        "eng = create_engine(db_url, poolclass=NullPool, connect_args={'check_same_thread': False, 'timeout': 30})\n"
        "open(os.path.join(barrier_dir, f'ready_{worker_idx}'), 'w').close()\n"
        "while len([f for f in os.listdir(barrier_dir) if f.startswith('ready_')]) < 4:\n"
        "    time.sleep(0.02)\n"
        "database.initialize_database_schema(eng, timeout_seconds=60.0)\n"
        "database.ensure_schema_up_to_date(eng, timeout_seconds=60.0)\n"
        "eng.dispose()\n"
        "print(f'REBUILD_COUNT={len(rebuilds)}')\n"
    )

    barrier_dir = tmp_path / "barrier"
    barrier_dir.mkdir()
    db_url = f"sqlite:///{str(db_path).replace(os.sep, '/')}"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["DATABASE_URL"] = db_url

    procs = [
        subprocess.Popen(
            [sys.executable, "-c", worker_script, db_url, str(barrier_dir), str(idx)],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for idx in range(4)
    ]

    rebuild_counts = []
    for idx, p in enumerate(procs):
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0, f"Worker {idx} failed (rc={p.returncode}):\nSTDOUT:\n{out}\nSTDERR:\n{err}"
        line = [ln for ln in out.splitlines() if ln.startswith("REBUILD_COUNT=")]
        assert line, f"Missing REBUILD_COUNT from worker {idx}: {out}"
        rebuild_counts.append(int(line[0].split("=", 1)[1]))

    # Exactly ONE process performed the table rebuild; the other 3 saw nullable=True after acquiring the lock
    assert sum(rebuild_counts) == 1, f"Expected exactly 1 rebuild across 4 workers, got {rebuild_counts}"
    assert sorted(rebuild_counts) == [0, 0, 0, 1]

    eng = create_engine(db_url, poolclass=NullPool)
    insp = sa_inspect(eng)
    cols = {c["name"]: c for c in insp.get_columns("jantri_village_mappings")}
    assert cols["district_id"]["nullable"] is True
    idx_names = {ix["name"] for ix in insp.get_indexes("jantri_village_mappings")}
    assert {"ix_jvm_doc_id", "ix_jvm_pub"}.issubset(idx_names)

    with eng.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM jantri_village_mappings")).scalar()
        pub_cnt = conn.execute(text("SELECT COUNT(*) FROM jantri_village_mappings WHERE is_published = 1")).scalar()
        app_cnt = conn.execute(text("SELECT COUNT(*) FROM jantri_village_mappings WHERE approval_status = 'Approved'")).scalar()
        assert total == 40011
        assert pub_cnt == 50
        assert app_cnt == 100
    eng.dispose()


def test_02_lock_timeout_and_rebuild_failure_rollback_safe(tmp_path):
    """Lock timeout raises TimeoutError safely; failed rebuild rolls back preserving all rows and indexes."""
    db_path = tmp_path / "timeout_rollback.db"
    _seed_legacy_40011_sqlite(db_path, row_count=25)
    db_url = f"sqlite:///{str(db_path).replace(os.sep, '/')}"

    holder_script = (
        "import sys, time\n"
        "from sqlalchemy import create_engine\n"
        "from sqlalchemy.pool import NullPool\n"
        "from backend import database\n"
        "eng = create_engine(sys.argv[1], poolclass=NullPool)\n"
        "with database._schema_migration_lock(eng, timeout_seconds=10.0):\n"
        "    print('LOCK_HELD', flush=True)\n"
        "    time.sleep(2.5)\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    holder = subprocess.Popen(
        [sys.executable, "-c", holder_script, db_url],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready_line = ""
        for _ in range(20):
            line = holder.stdout.readline()
            if not line:
                break
            if line.strip() == "LOCK_HELD":
                ready_line = "LOCK_HELD"
                break
        assert ready_line == "LOCK_HELD", f"Holder stderr: {holder.stderr.read()}"
        eng = create_engine(db_url, poolclass=NullPool)
        with pytest.raises(TimeoutError):
            database.ensure_schema_up_to_date(eng, timeout_seconds=0.35)
        eng.dispose()
    finally:
        holder.wait(timeout=10)

    # Verify table remained untouched and rollback happens if rebuild raises mid-transaction
    eng = create_engine(db_url, poolclass=NullPool)
    with patch("backend.database.re.sub", side_effect=[
        "CREATE TABLE jantri_village_mappings (id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL, district_id INTEGER, raw_village_name VARCHAR NOT NULL, pdf_start_page INTEGER NOT NULL, pdf_end_page INTEGER NOT NULL, approval_status VARCHAR DEFAULT 'Pending Review', is_published BOOLEAN DEFAULT 0)",
        "CREATE TABLE jantri_village_mappings__nullable_tmp (bad syntax triggers rollback",
    ]):
        with pytest.raises(Exception):
            database.ensure_schema_up_to_date(eng, timeout_seconds=10.0)

    with eng.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM jantri_village_mappings")).scalar() == 25
    insp = sa_inspect(eng)
    idx_names = {ix["name"] for ix in insp.get_indexes("jantri_village_mappings")}
    assert {"ix_jvm_doc_id", "ix_jvm_pub"}.issubset(idx_names)
    eng.dispose()


def test_03_gunicorn_on_starting_runs_once_and_sets_skip_flag(tmp_path, monkeypatch):
    """Gunicorn master on_starting executes schema initialization once, sets DRAFTSETU_SCHEMA_READY, and aborts on errors."""
    db_path = tmp_path / "gunicorn_master.db"
    eng = create_engine(f"sqlite:///{str(db_path).replace(os.sep, '/')}", poolclass=NullPool)
    monkeypatch.setattr(database, "engine", eng)
    monkeypatch.delenv("DRAFTSETU_SCHEMA_READY", raising=False)

    gunicorn_conf.on_starting(None)
    assert os.environ.get("DRAFTSETU_SCHEMA_READY") == "1"

    insp = sa_inspect(eng)
    assert {"jantri_village_mappings", "jantri_worker_leases", "jantri_scan_page_checkpoints"}.issubset(
        set(insp.get_table_names())
    )
    # Repeated run stays idempotent
    database.ensure_schema_up_to_date(eng)

    # Error inside schema initialization clears skip flag and aborts startup
    with patch("backend.database.initialize_database_schema", side_effect=ImportError("simulated import failure")):
        with pytest.raises(ImportError, match="simulated import failure"):
            gunicorn_conf.on_starting(None)
    assert "DRAFTSETU_SCHEMA_READY" not in os.environ
    eng.dispose()


def test_03b_gunicorn_container_pythonpath_worker_skip_and_models_registration(tmp_path):
    """
    Simulates Docker ENV PYTHONPATH=/app/backend (without repo root on sys.path):
    - Loading gunicorn_conf inserts repo root while preserving backend dir
    - on_starting() registers backend.models and initializes schema exactly once
    - Importing backend.main:app in worker inherits DRAFTSETU_SCHEMA_READY=1 and skips duplicate init
    - Calling initialize_database_schema() directly without pre-importing backend.models also registers all tables
    """
    db_path = tmp_path / "container_repro.db"
    db_path_direct = tmp_path / "direct_init_no_models_preimport.db"
    db_url = f"sqlite:///{str(db_path).replace(os.sep, '/')}"
    db_url_direct = f"sqlite:///{str(db_path_direct).replace(os.sep, '/')}"
    repo_str = str(REPO_ROOT)
    backend_str = str(REPO_ROOT / "backend")

    container_script = f"""
import os, sys
from sqlalchemy import inspect as sa_inspect
sys.path = [p for p in sys.path if os.path.abspath(p) != os.path.abspath({repo_str!r})]
if {backend_str!r} not in sys.path:
    sys.path.insert(0, {backend_str!r})
assert os.path.abspath({repo_str!r}) not in [os.path.abspath(p) for p in sys.path]

import gunicorn_conf
norm_paths = [os.path.abspath(p) for p in sys.path]
assert os.path.abspath({repo_str!r}) in norm_paths
assert os.path.abspath({backend_str!r}) in norm_paths

from backend import database
calls = []
orig = database.initialize_database_schema
def spy(*a, **kw):
    calls.append(1)
    return orig(*a, **kw)
database.initialize_database_schema = spy

gunicorn_conf.on_starting(None)
assert len(calls) == 1
assert os.environ.get("DRAFTSETU_SCHEMA_READY") == "1"

# Verify models were registered before create_all
tbls = set(sa_inspect(database.engine).get_table_names())
assert {{"users", "payment_orders", "jantri_village_mappings", "jantri_worker_leases"}}.issubset(tbls)

# Worker import inherits DRAFTSETU_SCHEMA_READY=1 and skips duplicate schema init
from backend.main import app
assert app is not None
assert len(calls) == 1
print("CONTAINER_REPRO_OK")
"""

    env = os.environ.copy()
    env["PYTHONPATH"] = backend_str
    env["DATABASE_URL"] = db_url
    env.pop("DRAFTSETU_SCHEMA_READY", None)

    proc = subprocess.run(
        [sys.executable, "-I", "-c", "import os, sys; sys.path.insert(0, os.environ['PYTHONPATH']); exec(sys.stdin.read())"],
        input=container_script,
        cwd=str(tmp_path),  # Non-repo CWD to confirm no reliance on CWD == repo root
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "CONTAINER_REPRO_OK" in proc.stdout

    # Direct initialize_database_schema without pre-importing backend.models
    direct_script = f"""
from sqlalchemy import create_engine, inspect as sa_inspect
from sqlalchemy.pool import NullPool
from backend import database
eng = create_engine({db_url_direct!r}, poolclass=NullPool)
database.initialize_database_schema(eng, timeout_seconds=10.0)
tbls = set(sa_inspect(eng).get_table_names())
assert {{"users", "payment_orders", "jantri_village_mappings"}}.issubset(tbls)
eng.dispose()
print("DIRECT_MODELS_OK")
"""
    env2 = os.environ.copy()
    env2["PYTHONPATH"] = repo_str
    env2["DATABASE_URL"] = db_url_direct
    proc2 = subprocess.run(
        [sys.executable, "-c", direct_script],
        cwd=repo_str,
        env=env2,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc2.returncode == 0, f"STDOUT:\n{proc2.stdout}\nSTDERR:\n{proc2.stderr}"
    assert "DIRECT_MODELS_OK" in proc2.stdout


def test_04_ocr_requirements_pinned_and_imports_clean():
    """requirements.txt pins OCR packages, Dockerfile includes runtime libs + Gunicorn config, and imports work."""
    req_text = (REPO_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    assert "pypdfium2==" in req_text
    assert "rapidocr-onnxruntime==" in req_text
    assert "onnxruntime==" in req_text

    dockerfile_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "libgl1" in dockerfile_text
    assert "libglib2.0-0" in dockerfile_text
    assert "libgomp1" in dockerfile_text
    assert "import pypdfium2, rapidocr_onnxruntime, onnxruntime" in dockerfile_text
    assert "/app/backend/gunicorn_conf.py" in dockerfile_text

    import pypdfium2
    import rapidocr_onnxruntime
    import onnxruntime

    assert pypdfium2 is not None
    assert rapidocr_onnxruntime is not None
    assert onnxruntime is not None


def test_05_ocr_page_rendering_image_fallback_native_skip_and_corp_scale_1_2(tmp_path):
    """Verifies real PDFium rendering + RapidOCR on image-only PDF plus Corporation scale=1.2 & native skip."""
    # Create image-only raster PDF (no text operators)
    img = Image.new("RGB", (1200, 400), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=42) if hasattr(ImageFont, "load_default") else ImageFont.load_default()
    try:
        draw.text((60, 80), "District: Ahmedabad\nTaluka: City\nVillage: SHREEDHARA CORP", fill="black", font=font)
    except TypeError:
        draw.text((60, 80), "District: Ahmedabad\nTaluka: City\nVillage: SHREEDHARA CORP", fill="black")

    img_pdf = tmp_path / "image_only_corp.pdf"
    c = canvas.Canvas(str(img_pdf), pagesize=(1200, 400))
    c.drawImage(ImageReader(img), 0, 0, width=1200, height=400)
    c.showPage()
    c.save()

    text_out, ok = js.run_ocr_on_page(str(img_pdf), 0, scale=1.2)
    assert isinstance(text_out, str)
    # RapidOCR should extract multiple characters from the rendered raster page
    assert ok is True and len(text_out.strip()) > 20

    # Verify Corporation native-text skips OCR while image-only triggers OCR at scale=1.2
    native_pdf = tmp_path / "corp_native.pdf"
    nc = canvas.Canvas(str(native_pdf))
    nc.drawString(50, 760, "District: Ahmedabad")
    nc.drawString(50, 740, "Corporation: Ahmedabad Municipal Corporation")
    nc.drawString(50, 720, "Ward / Village: Navrangpura")
    nc.drawString(50, 690, "Zone | Residential | Open Plot | Rate Rs. 45000 per Sq.Mt. Survey 101 Final ASR")
    nc.showPage()
    nc.save()

    db_path = tmp_path / "ocr_corp_check.db"
    eng = create_engine(f"sqlite:///{str(db_path).replace(os.sep, '/')}", poolclass=NullPool)
    models.Base.metadata.create_all(bind=eng)
    database.ensure_schema_up_to_date(eng)
    from sqlalchemy.orm import sessionmaker
    Sess = sessionmaker(bind=eng)
    with Sess() as db:
        db.add(models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01"))
        db.add(models.JantriCategory(id=3, code="COMBINED", name_gu="સંયુક્ત", name_en="Combined"))
        doc1 = models.JantriDocument(
            title="CORP-NATIVE", file_name="corp_native.pdf", file_path=str(native_pdf),
            district_id=1, category_id=3, area_type="CORPORATION", local_body="AMC", total_pages=1, scan_status="PENDING"
        )
        doc2 = models.JantriDocument(
            title="CORP-IMAGE", file_name="image_only_corp.pdf", file_path=str(img_pdf),
            district_id=1, category_id=3, area_type="CORPORATION", local_body="AMC", total_pages=1, scan_status="PENDING"
        )
        db.add_all([doc1, doc2])
        db.flush()
        db.add_all([
            models.JantriScanJob(job_id="ocr-native-job", document_id=doc1.id, status="QUEUED", total_pages=1),
            models.JantriScanJob(job_id="ocr-img-job", document_id=doc2.id, status="QUEUED", total_pages=1),
        ])
        db.commit()
        d1_id, d2_id = doc1.id, doc2.id

    orig_sess = js.SessionLocal
    js.SessionLocal = Sess
    observed_scales = []
    orig_run_ocr = js.run_ocr_on_page

    def spy_ocr(pdf_path, page_idx_0, pdf_doc=None, scale=1.2):
        observed_scales.append((os.path.basename(pdf_path), scale))
        return orig_run_ocr(pdf_path, page_idx_0, pdf_doc=pdf_doc, scale=scale)

    try:
        with patch.object(js, "run_ocr_on_page", side_effect=spy_ocr):
            js.run_jantri_pdf_scan(d1_id, "ocr-native-job")
            assert [s for name, s in observed_scales if name == "corp_native.pdf"] == []
            js.run_jantri_pdf_scan(d2_id, "ocr-img-job")
            assert [s for name, s in observed_scales if name == "image_only_corp.pdf"] == [1.2]
    finally:
        js.SessionLocal = orig_sess
        eng.dispose()


def test_06_backup_rotation_sorts_by_mtime_preserves_newest_10_and_never_deletes_pre_vs_new(tmp_path, monkeypatch):
    """Covers timestamped names, pre_* names, >10 backups, and newly created backup retention."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    temp_db = data_dir / "temp_system.db"
    conn = sqlite3.connect(str(temp_db))
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()

    # Create 12 older backups including pre_* names (alphabetically AFTER 'document_system_')
    base_ns = int(time.time() * 1_000_000_000) - 100_000_000_000
    pre_oldest = backup_dir / "pre_phase12_initial.db"
    pre_second_oldest = backup_dir / "pre_upgrade_20261101.db"
    pre_oldest.write_bytes(b"SQLite format 3\x00old1")
    pre_second_oldest.write_bytes(b"SQLite format 3\x00old2")
    os.utime(pre_oldest, ns=(base_ns, base_ns))
    os.utime(pre_second_oldest, ns=(base_ns + 1_000_000_000, base_ns + 1_000_000_000))

    existing_ts = []
    for i in range(10):
        f = backup_dir / f"document_system_20261201_0000{i:02d}.db"
        f.write_bytes(b"SQLite format 3\x00ts" + bytes([i]))
        ts = base_ns + (i + 2) * 1_000_000_000
        os.utime(f, ns=(ts, ts))
        existing_ts.append(f)

    monkeypatch.setattr(settings, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{str(temp_db).replace(os.sep, '/')}")

    created = maintenance.backup_database(keep_count=10)
    assert created is not None and os.path.exists(created)

    remaining_dbs = sorted(p.name for p in backup_dir.iterdir() if p.suffix == ".db")
    assert len(remaining_dbs) == 10
    assert Path(created).name in remaining_dbs
    # Both oldest pre_* backups plus oldest timestamped backup were pruned (not the newly created backup)
    assert pre_oldest.name not in remaining_dbs
    assert pre_second_oldest.name not in remaining_dbs
    assert existing_ts[0].name not in remaining_dbs
    for newest_old in existing_ts[1:]:
        assert newest_old.name in remaining_dbs


def test_07_backup_rotation_ignores_dirs_unrelated_incomplete_and_deterministic_ties(tmp_path):
    """Ignores directories/unrelated/0-byte/tmp files, keeps newest 10 on equal timestamps, and survives OS errors."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()

    # Ignored artifacts that must neither be treated as valid backups nor deleted
    dir_db = backup_dir / "nested_folder.db"
    dir_db.mkdir()
    notes_txt = backup_dir / "readme.txt"
    notes_txt.write_text("keep me", encoding="utf-8")
    tmp_partial = backup_dir / "document_system_20261203.db.partial"
    tmp_partial.write_bytes(b"incomplete")
    zero_db = backup_dir / "incomplete_zero.db"
    zero_db.write_bytes(b"")
    wal_file = backup_dir / "document_system_20261203.db-wal"
    wal_file.write_bytes(b"wal")

    # Equal-timestamp backups (alphabetically mixed pre_* and zzz_* and document_system_*)
    tie_ns = int(time.time() * 1_000_000_000) - 5_000_000_000
    names = [
        "document_system_20261203_01.db",
        "document_system_20261203_02.db",
        "pre_alpha.db",
        "pre_beta.db",
        "zzz_archive_01.db",
        "aaa_archive_01.db",
        "document_system_20261203_03.db",
        "document_system_20261203_04.db",
        "document_system_20261203_05.db",
        "document_system_20261203_06.db",
        "document_system_20261203_07.db",
        "document_system_20261203_08.db",
    ]
    for name in names:
        p = backup_dir / name
        p.write_bytes(b"SQLite format 3\x00data")
        os.utime(p, ns=(tie_ns, tie_ns))

    just_created = backup_dir / "aaa_archive_01.db"  # Alphabetically smallest, must STILL survive via protected_paths
    removed = maintenance.rotate_backups(str(backup_dir), keep_count=10, protected_paths=[str(just_created)])
    assert len(removed) == 2
    assert just_created.exists()

    # Non-backup / incomplete entries completely untouched
    assert dir_db.is_dir()
    assert notes_txt.exists()
    assert tmp_partial.exists()
    assert zero_db.exists()
    assert wal_file.exists()

    # Deterministic check: repeat rotation with protected file leaves exact same 10 files
    removed_second = maintenance.rotate_backups(str(backup_dir), keep_count=10, protected_paths=[str(just_created)])
    assert removed_second == []
    valid_left = [p.name for p in backup_dir.iterdir() if maintenance.is_valid_backup_file(str(p))]
    assert len(valid_left) == 10
    assert just_created.name in valid_left

    # Filesystem error safety: simulate PermissionError / FileNotFoundError during os.remove
    extra = backup_dir / "old_extra.db"
    extra.write_bytes(b"SQLite format 3\x00old")
    old_ns = tie_ns - 10_000_000_000
    os.utime(extra, ns=(old_ns, old_ns))
    with patch("backend.utils.maintenance.os.remove", side_effect=FileNotFoundError("vanished")):
        res = maintenance.rotate_backups(str(backup_dir), keep_count=10, protected_paths=[str(just_created)])
        assert res == []
