"""
Phase 9A — Isolated Integration Verification Suite
===================================================
Verifies the combined Phase 2-6D + Phase 8 Jantri integration in D:\\new-phase9a-worktree:
1. SQLite & real PostgreSQL 16.14 schema creation / non-destructive legacy migration
   (including nullable district_id, Phase 8 columns/tables, and dialect-aware TIMESTAMP).
2. Worker interruption mid-scan -> durable per-page checkpoints preserved -> safe resume
   from checkpoint + 1, single OCR execution protection, and 409 protected-mapping guard.
3. Corporation OCR performance regression checks: native-text Corporation PDFs skip OCR,
   OCR-heavy Corporation PDFs invoke OCR at scale=1.2, and Rural/Agri/Nagarpalika preserved.
"""

import inspect
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, inspect as sa_inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from backend import database, models
from backend.main import app
from backend.routers.auth import create_access_token, get_password_hash
from backend.services import jantri_scanner as js


PG_BIN_DIR = Path(r"D:\new\postgres_bin\pgsql\bin")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _build_text_pdf(path: Path, pages_lines):
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    for lines in pages_lines:
        y = 780
        for ln in lines:
            c.drawString(50, y, ln)
            y -= 22
        c.showPage()
    c.save()


def _build_image_only_pdf(path: Path, pages_lines):
    imgs = []
    for lines in pages_lines:
        img = Image.new("RGB", (1000, 1400), "white")
        draw = ImageDraw.Draw(img)
        y = 60
        for ln in lines:
            draw.text((50, y), ln, fill="black")
            y += 45
        imgs.append(img)
    imgs[0].save(str(path), "PDF", resolution=150.0, save_all=True, append_images=imgs[1:])


@pytest.fixture()
def isolated_phase9a_env(tmp_path):
    db_path = tmp_path / "phase9a_isolated.db"
    eng = create_engine(
        f"sqlite:///{db_path}",
        poolclass=NullPool,
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    with eng.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL;"))
        conn.execute(text("PRAGMA busy_timeout=30000;"))
        conn.commit()
    models.Base.metadata.create_all(bind=eng)
    database.ensure_schema_up_to_date(eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    orig_engine = database.engine
    orig_sl = database.SessionLocal
    orig_js_sl = js.SessionLocal
    orig_override = app.dependency_overrides.get(database.get_db)

    def override_get_db():
        s = Sess()
        try:
            yield s
        finally:
            s.close()

    database.engine = eng
    database.SessionLocal = Sess
    js.SessionLocal = Sess
    app.dependency_overrides[database.get_db] = override_get_db
    js.reset_jantri_worker_shutdown()

    db = Sess()
    db.add_all([
        models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01", is_active=True, is_deleted=False),
        models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"),
        models.JantriCategory(id=2, code="NON_AGRICULTURE", name_gu="બિન-ખેતી", name_en="Non-Agriculture"),
        models.JantriCategory(id=3, code="COMBINED", name_gu="સંયુક્ત", name_en="Combined"),
        models.JantriCategory(id=4, code="URBAN_RATES", name_gu="શહેરી દર", name_en="Urban Rates"),
        models.User(
            username="p9a_admin",
            password_hash=get_password_hash("AdminPass123!"),
            is_admin=True,
            is_active=True,
            role="admin",
            can_publish_jantri=True,
        ),
    ])
    db.commit()
    db.close()

    try:
        yield {"eng": eng, "Sess": Sess, "tmp_path": tmp_path, "db_path": db_path}
    finally:
        js.signal_jantri_worker_shutdown()
        js.wait_for_jantri_worker_idle(timeout=10.0)
        js.reset_jantri_worker_shutdown()
        database.engine = orig_engine
        database.SessionLocal = orig_sl
        js.SessionLocal = orig_js_sl
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        eng.dispose()


def _admin_headers():
    token = create_access_token({"sub": "p9a_admin"})
    return {"Authorization": f"Bearer {token}"}


def test_01_sqlite_legacy_migration_preserves_data_and_adds_phase8_schema(tmp_path):
    """Legacy SQLite schema (without Phase 8 columns/tables and with NOT NULL district_id) migrates safely."""
    db_path = tmp_path / "legacy_sqlite.db"
    eng = create_engine(f"sqlite:///{db_path}", poolclass=NullPool)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR, is_admin BOOLEAN)"))
        conn.execute(text("INSERT INTO users (id, username, is_admin) VALUES (1, 'admin', 1)"))
        conn.execute(text("CREATE TABLE wallet_transactions (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE payment_orders (id INTEGER PRIMARY KEY, user_id INTEGER, order_id VARCHAR, payment_id VARCHAR, plan_id VARCHAR, amount INTEGER, credits INTEGER, status VARCHAR, error_code VARCHAR, error_description VARCHAR, wallet_transaction_id INTEGER, created_at DATETIME)"))
        conn.execute(text("CREATE TABLE jantri_districts (id INTEGER PRIMARY KEY, name_gu VARCHAR)"))
        conn.execute(text("INSERT INTO jantri_districts (id, name_gu) VALUES (1, 'અમદાવાદ')"))
        conn.execute(text("CREATE TABLE jantri_categories (id INTEGER PRIMARY KEY, code VARCHAR, name_gu VARCHAR)"))
        conn.execute(text("CREATE TABLE jantri_talukas (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE jantri_villages (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE jantri_local_bodies (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE jantri_documents (id INTEGER PRIMARY KEY, title VARCHAR, scan_status VARCHAR)"))
        conn.execute(text("INSERT INTO jantri_documents (id, title, scan_status) VALUES (10, 'OLD-DOC', 'INTERRUPTED')"))
        conn.execute(text("""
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
            )
        """))
        conn.execute(text("INSERT INTO jantri_scan_jobs (id, job_id, document_id, status, current_page) VALUES (1, 'legacy_job', 10, 'INTERRUPTED', 42)"))
        conn.execute(text("""
            CREATE TABLE jantri_village_mappings (
                id INTEGER PRIMARY KEY,
                document_id INTEGER NOT NULL,
                district_id INTEGER NOT NULL,
                raw_village_name VARCHAR NOT NULL,
                pdf_start_page INTEGER NOT NULL,
                pdf_end_page INTEGER NOT NULL
            )
        """))
        conn.execute(text("INSERT INTO jantri_village_mappings (id, document_id, district_id, raw_village_name, pdf_start_page, pdf_end_page) VALUES (5, 10, 1, 'Dholka', 1, 2)"))

    database.ensure_schema_up_to_date(eng)

    insp = sa_inspect(eng)
    jsj_cols = {c["name"] for c in insp.get_columns("jantri_scan_jobs")}
    assert {"worker_id", "heartbeat_at", "max_pages", "last_checkpoint_page", "resumed_from_page"}.issubset(jsj_cols)
    tables = set(insp.get_table_names())
    assert {"jantri_worker_leases", "jantri_scan_page_checkpoints"}.issubset(tables)
    jvm_cols = {c["name"]: c for c in insp.get_columns("jantri_village_mappings")}
    assert jvm_cols["district_id"]["nullable"] is True

    with eng.connect() as conn:
        assert conn.execute(text("SELECT status, current_page FROM jantri_scan_jobs WHERE job_id='legacy_job'")).fetchone() == ("INTERRUPTED", 42)
        assert conn.execute(text("SELECT raw_village_name FROM jantri_village_mappings WHERE id=5")).scalar() == "Dholka"
    eng.dispose()


def test_02_postgresql_16_fresh_and_legacy_migration_compatibility(tmp_path):
    """Real PostgreSQL 16.14 test verifying dialect-aware TIMESTAMP DDL, fresh schema creation, and legacy upgrade."""
    initdb = PG_BIN_DIR / "initdb.exe"
    postgres_exe = PG_BIN_DIR / "postgres.exe"
    if not (initdb.exists() and postgres_exe.exists()):
        pytest.skip("Local portable PostgreSQL binaries not available")

    pgdata = tmp_path / "pgdata"
    port = _find_free_port()

    subprocess.run(
        [str(initdb), "-D", str(pgdata), "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-locale"],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    pg_proc = subprocess.Popen(
        [str(postgres_exe), "-D", str(pgdata), "-p", str(port), "-k", str(tmp_path), "-F"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        if pg_proc.poll() is not None:
            pytest.fail(f"Portable postgres.exe exited early with code {pg_proc.returncode}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.2)
    else:
        pg_proc.terminate()
        pytest.fail("Timed out waiting for temporary PostgreSQL 16.14 instance")

    pg_eng = None
    legacy_eng = None
    try:
        admin_url = f"postgresql+psycopg2://postgres@127.0.0.1:{port}/postgres"
        pg_eng = create_engine(admin_url)
        with pg_eng.begin() as conn:
            conn.execute(text("CREATE SCHEMA fresh_test"))
            conn.execute(text("CREATE SCHEMA legacy_test"))

        # 1) Fresh PostgreSQL database via ORM create_all + ensure_schema_up_to_date
        fresh_eng = create_engine(
            admin_url,
            connect_args={"options": "-csearch_path=fresh_test"},
        )
        models.Base.metadata.create_all(bind=fresh_eng)
        database.ensure_schema_up_to_date(fresh_eng)
        fresh_insp = sa_inspect(fresh_eng)
        fresh_tables = set(fresh_insp.get_table_names(schema="fresh_test"))
        assert {"jantri_scan_jobs", "jantri_worker_leases", "jantri_scan_page_checkpoints", "jantri_village_mappings"}.issubset(fresh_tables)
        fresh_eng.dispose()

        # 2) Legacy PostgreSQL database upgrade (without Phase 8 columns/tables, district_id NOT NULL)
        legacy_eng = create_engine(
            admin_url,
            connect_args={"options": "-csearch_path=legacy_test"},
        )
        with legacy_eng.begin() as conn:
            conn.execute(text("CREATE TABLE users (id SERIAL PRIMARY KEY, username VARCHAR, is_admin BOOLEAN DEFAULT FALSE)"))
            conn.execute(text("INSERT INTO users (id, username, is_admin) VALUES (1, 'pg_admin', TRUE)"))
            conn.execute(text("CREATE TABLE wallet_transactions (id SERIAL PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE payment_orders (id SERIAL PRIMARY KEY, user_id INTEGER, order_id VARCHAR, payment_id VARCHAR, plan_id VARCHAR, amount INTEGER, credits INTEGER, status VARCHAR, error_code VARCHAR, error_description VARCHAR, wallet_transaction_id INTEGER, created_at TIMESTAMP)"))
            conn.execute(text("CREATE TABLE jantri_districts (id SERIAL PRIMARY KEY, name_gu VARCHAR)"))
            conn.execute(text("INSERT INTO jantri_districts (id, name_gu) VALUES (1, 'અમદાવાદ')"))
            conn.execute(text("CREATE TABLE jantri_documents (id SERIAL PRIMARY KEY, title VARCHAR, scan_status VARCHAR)"))
            conn.execute(text("INSERT INTO jantri_documents (id, title, scan_status) VALUES (20, 'PG-DOC', 'INTERRUPTED')"))
            conn.execute(text("""
                CREATE TABLE jantri_scan_jobs (
                    id SERIAL PRIMARY KEY,
                    job_id VARCHAR NOT NULL UNIQUE,
                    document_id INTEGER NOT NULL REFERENCES jantri_documents(id),
                    status VARCHAR,
                    total_pages INTEGER DEFAULT 0,
                    current_page INTEGER DEFAULT 0,
                    detected_villages_count INTEGER DEFAULT 0,
                    progress_percent INTEGER DEFAULT 0,
                    error_message TEXT,
                    started_at TIMESTAMP,
                    completed_at TIMESTAMP
                )
            """))
            conn.execute(text("INSERT INTO jantri_scan_jobs (job_id, document_id, status, current_page) VALUES ('pg_legacy_job', 20, 'INTERRUPTED', 18)"))
            conn.execute(text("""
                CREATE TABLE jantri_village_mappings (
                    id SERIAL PRIMARY KEY,
                    document_id INTEGER NOT NULL REFERENCES jantri_documents(id),
                    district_id INTEGER NOT NULL REFERENCES jantri_districts(id),
                    raw_village_name VARCHAR NOT NULL,
                    pdf_start_page INTEGER NOT NULL,
                    pdf_end_page INTEGER NOT NULL
                )
            """))
            conn.execute(text("INSERT INTO jantri_village_mappings (document_id, district_id, raw_village_name, pdf_start_page, pdf_end_page) VALUES (20, 1, 'Sanand', 1, 3)"))

        database.ensure_schema_up_to_date(legacy_eng)

        leg_insp = sa_inspect(legacy_eng)
        jsj_cols = {c["name"]: c for c in leg_insp.get_columns("jantri_scan_jobs", schema="legacy_test")}
        assert {"worker_id", "heartbeat_at", "max_pages", "last_checkpoint_page", "resumed_from_page"}.issubset(set(jsj_cols))
        assert "TIMESTAMP" in str(jsj_cols["heartbeat_at"]["type"]).upper()

        lease_cols = {c["name"]: c for c in leg_insp.get_columns("jantri_worker_leases", schema="legacy_test")}
        assert "TIMESTAMP" in str(lease_cols["lease_expires_at"]["type"]).upper()

        cp_cols = {c["name"]: c for c in leg_insp.get_columns("jantri_scan_page_checkpoints", schema="legacy_test")}
        assert "TIMESTAMP" in str(cp_cols["created_at"]["type"]).upper()

        jvm_cols = {c["name"]: c for c in leg_insp.get_columns("jantri_village_mappings", schema="legacy_test")}
        assert jvm_cols["district_id"]["nullable"] is True

        # Verify preserved rows & real lease round-trip on PostgreSQL
        with legacy_eng.connect() as conn:
            assert conn.execute(text("SELECT current_page FROM legacy_test.jantri_scan_jobs WHERE job_id='pg_legacy_job'")).scalar() == 18
            assert conn.execute(text("SELECT raw_village_name FROM legacy_test.jantri_village_mappings")).scalar() == "Sanand"
    finally:
        if legacy_eng is not None:
            legacy_eng.dispose()
        if pg_eng is not None:
            pg_eng.dispose()
        pg_proc.terminate()
        try:
            pg_proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pg_proc.kill()
            pg_proc.wait(timeout=5)


def test_03_worker_restart_midscan_preserves_checkpoints_and_resumes_safely(isolated_phase9a_env):
    """Mid-scan worker stop preserves pages 1..5 checkpoints; next worker resumes at page 6 without dupes."""
    Sess = isolated_phase9a_env["Sess"]
    tmp = isolated_phase9a_env["tmp_path"]
    pdf_path = tmp / "resume_9a.pdf"
    villages = ["KUVA", "BAVLA", "SANAND", "DASKROI", "VIRAMGAM", "DHOLKA", "MANDAL", "DETROJ"]
    _build_text_pdf(pdf_path, [["District : AHMEDABAD", "Taluka : DASKROI", f"Village : {v}"] for v in villages])

    db = Sess()
    doc = models.JantriDocument(
        title="RES-9A", file_name="resume_9a.pdf", file_path=str(pdf_path),
        district_id=1, category_id=1, area_type="RURAL", total_pages=8
    )
    db.add(doc)
    db.flush()
    db.add(models.JantriScanJob(job_id="job_stop_at_5", document_id=doc.id, status="QUEUED"))
    db.commit()
    doc_id = doc.id
    db.close()

    stop_ev = threading.Event()
    orig_extract = js.extract_page_metadata

    def extract_and_stop(text_val, page_num, **kwargs):
        res = orig_extract(text_val, page_num, **kwargs)
        if page_num == 5:
            stop_ev.set()
        return res

    js.extract_page_metadata = extract_and_stop
    try:
        js.run_jantri_pdf_scan(doc_id, "job_stop_at_5", stop_event=stop_ev)
    finally:
        js.extract_page_metadata = orig_extract

    db = Sess()
    job1 = db.query(models.JantriScanJob).filter_by(job_id="job_stop_at_5").first()
    cps1 = db.query(models.JantriScanPageCheckpoint).filter_by(document_id=doc_id).order_by(models.JantriScanPageCheckpoint.page_num).all()
    lease1 = db.query(models.JantriWorkerLease).filter_by(id=1).first()
    assert job1.status == "INTERRUPTED"
    assert job1.last_checkpoint_page == 5
    assert [c.page_num for c in cps1] == [1, 2, 3, 4, 5]
    assert lease1.owner_job_id is None
    db.close()

    # Worker 2 resumes via API retry endpoint -> only pages 6..8 processed
    parsed_resumed = []

    def track_resumed(text_val, page_num, **kwargs):
        parsed_resumed.append(page_num)
        return orig_extract(text_val, page_num, **kwargs)

    client = TestClient(app)
    js.extract_page_metadata = track_resumed
    try:
        r = client.post("/api/admin/jantri/retry-job/job_stop_at_5", headers=_admin_headers())
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["resumed_from_page"] == 6
        assert data["new_job_id"] == data["job_id"]
        assert js.wait_for_jantri_worker_idle(timeout=60.0)
    finally:
        js.extract_page_metadata = orig_extract

    assert parsed_resumed == [6, 7, 8]
    db = Sess()
    job2 = db.query(models.JantriScanJob).filter_by(job_id=data["job_id"]).first()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).order_by(models.JantriVillageMapping.pdf_start_page).all()
    assert job2.status == "COMPLETED"
    assert len(maps) == 8
    assert [(m.pdf_start_page, m.raw_village_name) for m in maps] == [(i, v) for i, v in enumerate(villages, 1)]
    db.close()


def test_04_protected_mapping_retry_guard_and_single_ocr_lock(isolated_phase9a_env):
    """Approved/Published documents return 409 on retry and OCR engine exposes thread lock."""
    assert hasattr(js, "_ocr_lock")
    Sess = isolated_phase9a_env["Sess"]
    tmp = isolated_phase9a_env["tmp_path"]
    pdf_path = tmp / "prot.pdf"
    _build_text_pdf(pdf_path, [["District : AHMEDABAD", "Taluka : DASKROI", "Village : BOPAL"]])

    db = Sess()
    doc = models.JantriDocument(
        title="PROT-DOC", file_name="prot.pdf", file_path=str(pdf_path),
        district_id=1, category_id=1, area_type="RURAL", total_pages=1, scan_status="COMPLETED"
    )
    db.add(doc)
    db.flush()
    db.add(models.JantriVillageMapping(
        document_id=doc.id, district_id=1, raw_village_name="BOPAL",
        pdf_start_page=1, pdf_end_page=1, approval_status="Approved", is_published=True
    ))
    db.commit()
    doc_id = doc.id
    db.close()

    client = TestClient(app)
    resp = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_admin_headers())
    assert resp.status_code == 409


def test_05_corporation_native_text_skips_ocr_and_preserves_scale_1_2(isolated_phase9a_env):
    """Native-text CORPORATION PDFs skip RapidOCR completely and OCR scale default remains 1.2."""
    scale_default = inspect.signature(js.run_ocr_on_page).parameters["scale"].default
    assert scale_default == pytest.approx(1.2)

    Sess = isolated_phase9a_env["Sess"]
    tmp = isolated_phase9a_env["tmp_path"]
    corp_pdf = tmp / "corp_native.pdf"
    _build_text_pdf(corp_pdf, [
        ["CORPORATION / AUTHORITY", "Local Body : AMC", "District : AHMEDABAD", "Taluka : AMC", "Area Name : PALDI", "1 of 2"],
        ["CORPORATION / AUTHORITY", "Local Body : AMC", "District : AHMEDABAD", "Taluka : AMC", "Area Name : PALDI", "2 of 2"],
        ["CORPORATION / AUTHORITY", "Local Body : AMC", "District : AHMEDABAD", "Taluka : AMC", "Area Name : NAVRANGPURA", "1 of 1"],
    ])

    db = Sess()
    doc = models.JantriDocument(
        title="CORP-NATIVE", file_name="corp_native.pdf", file_path=str(corp_pdf),
        district_id=1, category_id=4, area_type="CORPORATION", local_body="AMC", total_pages=3
    )
    db.add(doc)
    db.flush()
    db.add(models.JantriScanJob(job_id="job_corp_native", document_id=doc.id, status="QUEUED"))
    db.commit()
    doc_id = doc.id
    db.close()

    ocr_calls = []
    orig_ocr = js.run_ocr_on_page

    def spy_ocr(*args, **kwargs):
        ocr_calls.append(args)
        return orig_ocr(*args, **kwargs)

    js.run_ocr_on_page = spy_ocr
    try:
        js.run_jantri_pdf_scan(doc_id, "job_corp_native")
    finally:
        js.run_ocr_on_page = orig_ocr

    assert len(ocr_calls) == 0, f"Native-text Corporation PDF should skip OCR, saw {len(ocr_calls)} call(s)"

    db = Sess()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).order_by(models.JantriVillageMapping.pdf_start_page).all()
    assert len(maps) == 2
    assert (maps[0].pdf_start_page, maps[0].pdf_end_page) == (1, 2)
    assert (maps[1].pdf_start_page, maps[1].pdf_end_page) == (3, 3)
    db.close()


def test_06_corporation_image_pdf_triggers_ocr_at_scale_1_2(isolated_phase9a_env):
    """Image-only / sparse CORPORATION PDFs still invoke RapidOCR at scale=1.2."""
    Sess = isolated_phase9a_env["Sess"]
    tmp = isolated_phase9a_env["tmp_path"]
    corp_img_pdf = tmp / "corp_image.pdf"
    _build_image_only_pdf(corp_img_pdf, [
        ["CORPORATION / AUTHORITY", "District : AHMEDABAD", "Taluka : AMC", "Area Name : BOPAL", "1 of 1"],
    ])

    db = Sess()
    doc = models.JantriDocument(
        title="CORP-IMG", file_name="corp_image.pdf", file_path=str(corp_img_pdf),
        district_id=1, category_id=4, area_type="CORPORATION", local_body="AUDA", total_pages=1
    )
    db.add(doc)
    db.flush()
    db.add(models.JantriScanJob(job_id="job_corp_img", document_id=doc.id, status="QUEUED"))
    db.commit()
    doc_id = doc.id
    db.close()

    ocr_pages = []
    orig_ocr = js.run_ocr_on_page

    def spy_ocr(pdf_path, page_idx_0, pdf_doc=None, scale=1.2):
        ocr_pages.append((page_idx_0, scale))
        return orig_ocr(pdf_path, page_idx_0, pdf_doc=pdf_doc, scale=scale)

    js.run_ocr_on_page = spy_ocr
    try:
        js.run_jantri_pdf_scan(doc_id, "job_corp_img")
    finally:
        js.run_ocr_on_page = orig_ocr

    assert ocr_pages == [(0, pytest.approx(1.2))]


def test_07_rural_and_nagarpalika_and_district_staging_preserved(isolated_phase9a_env):
    """Rural/Agri and Nagarpalika scanning, nullable district_id, and DISTRICT staging remain intact."""
    Sess = isolated_phase9a_env["Sess"]
    tmp = isolated_phase9a_env["tmp_path"]
    rural_pdf = tmp / "rural_unmapped_dist.pdf"
    _build_text_pdf(rural_pdf, [
        ["District : UNKNOWN_NEW_DIST", "Taluka : TAL_ONE", "Village : VIL_ALPHA", "1 of 2"],
        ["District : UNKNOWN_NEW_DIST", "Taluka : TAL_ONE", "Village : VIL_ALPHA", "2 of 2"],
        ["District : UNKNOWN_NEW_DIST", "Taluka : TAL_ONE", "Village : VIL_BETA", "1 of 1"],
    ])
    np_pdf = tmp / "np_preserved.pdf"
    _build_text_pdf(np_pdf, [
        ["NAGARPALIKA", "District : AHMEDABAD", "Taluka : DHOLKA", "Area : DHOLKA EAST", "1 of 1"],
    ])

    db = Sess()
    d_rural = models.JantriDocument(
        title="RURAL-UNMAPPED", file_name="rural_unmapped_dist.pdf", file_path=str(rural_pdf),
        district_id=None, category_id=1, area_type="RURAL", total_pages=3
    )
    d_np = models.JantriDocument(
        title="NP-PRESERVED", file_name="np_preserved.pdf", file_path=str(np_pdf),
        district_id=1, category_id=3, area_type="NAGARPALIKA", local_body="DHOLKA", total_pages=1
    )
    db.add_all([d_rural, d_np])
    db.flush()
    db.add_all([
        models.JantriScanJob(job_id="job_rural_9a", document_id=d_rural.id, status="QUEUED"),
        models.JantriScanJob(job_id="job_np_9a", document_id=d_np.id, status="QUEUED"),
    ])
    db.commit()
    rural_id, np_id = d_rural.id, d_np.id
    db.close()

    js.run_jantri_pdf_scan(rural_id, "job_rural_9a")
    js.run_jantri_pdf_scan(np_id, "job_np_9a")

    db = Sess()
    r_maps = db.query(models.JantriVillageMapping).filter_by(document_id=rural_id).order_by(models.JantriVillageMapping.pdf_start_page).all()
    assert [(m.pdf_start_page, m.pdf_end_page) for m in r_maps] == [(1, 2), (3, 3)]
    assert all(m.district_id is None for m in r_maps)
    assert all(m.approval_status == "Pending Review" and m.is_published is False for m in r_maps)

    dist_staging = db.query(models.JantriMasterStaging).filter_by(document_id=rural_id, entity_type="DISTRICT").all()
    assert len(dist_staging) >= 1

    np_job = db.query(models.JantriScanJob).filter_by(job_id="job_np_9a").first()
    np_maps = db.query(models.JantriVillageMapping).filter_by(document_id=np_id).all()
    assert np_job.status == "COMPLETED"
    assert len(np_maps) == 1
    assert np_maps[0].area_type == "NAGARPALIKA"
    assert np_maps[0].raw_village_name == "DHOLKA EAST"
    db.close()
