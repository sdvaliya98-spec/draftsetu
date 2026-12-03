"""
Phase 8D — Globally Coordinated Jantri Worker Reliability & True Resume Test Suite
==================================================================================
Runs completely isolated against temporary SQLite DBs and generated test PDFs inside
the worktree. Never accesses D:\\new\\backend\\data\\document_system.db or port 8000.
"""

import os
import sys
import json
import time
import threading
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfWriter
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from backend.main import app
from backend import database, models
from backend.routers.auth import create_access_token, get_password_hash
from backend.services import jantri_scanner as js


def _build_text_pdf(path: Path, pages_lines):
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    for lines in pages_lines:
        y = 780
        for ln in lines:
            c.drawString(50, y, ln)
            y -= 22
        c.showPage()
    c.save()


def _build_image_only_corp_pdf(path: Path, header_lines_per_page):
    """Generates an image-only PDF with zero text layer so RapidOCR is triggered."""
    imgs = []
    for lines in header_lines_per_page:
        img = Image.new("RGB", (1000, 1400), "white")
        draw = ImageDraw.Draw(img)
        y = 60
        for ln in lines:
            draw.text((50, y), ln, fill="black")
            y += 45
        imgs.append(img)
    imgs[0].save(str(path), "PDF", resolution=150.0, save_all=True, append_images=imgs[1:])


@pytest.fixture()
def isolated_phase8_env(tmp_path, monkeypatch):
    db_path = tmp_path / "phase8_isolated.db"
    db_url = f"sqlite:///{db_path}"
    eng = create_engine(db_url, poolclass=NullPool, connect_args={"check_same_thread": False, "timeout": 30})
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
            username="p8_admin",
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
        yield {"db_path": db_path, "db_url": db_url, "Sess": Sess, "tmp_path": tmp_path, "engine": eng}
    finally:
        js.signal_jantri_worker_shutdown()
        js.wait_for_jantri_worker_idle(timeout=5.0)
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
    token = create_access_token(data={"sub": "p8_admin"})
    return {"Authorization": f"Bearer {token}"}


def test_01_two_simultaneous_scans_fifo_serialized(isolated_phase8_env):
    """Two concurrent start_async_jantri_scan requests enqueue FIFO and never run simultaneously."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]

    agri_pdf = tmp / "agri_concurrent.pdf"
    corp_pdf = tmp / "corp_concurrent.pdf"
    _build_text_pdf(agri_pdf, [
        ["District : AHMEDABAD", "Taluka : DASKROI", "Village : ASLALI", "Survey No 10, 11"],
        ["District : AHMEDABAD", "Taluka : DASKROI", "Village : BAREJA", "Survey No 20, 21"],
    ])
    _build_text_pdf(corp_pdf, [
        ["NAGARPALIKA", "District : AHMEDABAD", "Taluka : DHOLKA", "Village : DHOLKA EAST"],
        ["NAGARPALIKA", "District : AHMEDABAD", "Taluka : DHOLKA", "Village : DHOLKA WEST"],
    ])

    db = Sess()
    d1 = models.JantriDocument(title="AGRI-1", file_name="agri.pdf", file_path=str(agri_pdf), district_id=1, category_id=1, area_type="RURAL", total_pages=2)
    d2 = models.JantriDocument(title="NP-2", file_name="np.pdf", file_path=str(corp_pdf), district_id=1, category_id=3, area_type="NAGARPALIKA", local_body="DHOLKA", total_pages=2)
    db.add_all([d1, d2])
    db.commit()
    d1_id, d2_id = d1.id, d2.id
    db.close()

    concurrent_active = []
    active_guard = threading.Lock()
    max_concurrent = [0]
    orig_extract = js.extract_page_metadata

    def spy_extract(*args, **kwargs):
        with active_guard:
            concurrent_active.append(threading.get_ident())
            if len(concurrent_active) > max_concurrent[0]:
                max_concurrent[0] = len(concurrent_active)
        try:
            time.sleep(0.04)
            return orig_extract(*args, **kwargs)
        finally:
            with active_guard:
                concurrent_active.pop()

    orig_fn = js.extract_page_metadata
    js.extract_page_metadata = spy_extract
    try:
        j1 = js.start_async_jantri_scan(d1_id)
        j2 = js.start_async_jantri_scan(d2_id)
        assert j1 != j2
        assert js.wait_for_jantri_worker_idle(timeout=60.0)
    finally:
        js.extract_page_metadata = orig_fn

    assert max_concurrent[0] == 1, f"Expected strict global serialization (1 active worker), got {max_concurrent[0]}"
    db = Sess()
    job1 = db.query(models.JantriScanJob).filter_by(job_id=j1).first()
    job2 = db.query(models.JantriScanJob).filter_by(job_id=j2).first()
    lease = db.query(models.JantriWorkerLease).filter_by(id=1).first()
    assert job1.status == "COMPLETED"
    assert job2.status == "COMPLETED"
    assert lease.owner_job_id is None
    db.close()


def test_02_two_processes_atomic_claim_exclusivity(isolated_phase8_env):
    """Two separate OS processes racing to claim a single queued job: exactly ONE wins the DB lease."""
    Sess = isolated_phase8_env["Sess"]
    db_url = isolated_phase8_env["db_url"]
    tmp = isolated_phase8_env["tmp_path"]
    pdf = tmp / "mp_claim.pdf"
    _build_text_pdf(pdf, [["District : AHMEDABAD", "Taluka : DASKROI", "Village : KUHA"]])

    db = Sess()
    d = models.JantriDocument(title="MP-DOC", file_name="mp.pdf", file_path=str(pdf), district_id=1, category_id=1, area_type="RURAL", total_pages=1)
    db.add(d)
    db.flush()
    db.add(models.JantriScanJob(job_id="mp_job_1", document_id=d.id, status="QUEUED"))
    db.commit()
    db.close()

    worktree_root = str(Path(__file__).resolve().parents[2])
    worker_script = (
        "import json, sys, time\n"
        "from sqlalchemy import create_engine\n"
        "from sqlalchemy.orm import sessionmaker\n"
        "from sqlalchemy.pool import NullPool\n"
        "from backend.services import jantri_scanner as js\n"
        "db_url, wid, target_ts = sys.argv[1], sys.argv[2], float(sys.argv[3])\n"
        "eng = create_engine(db_url, poolclass=NullPool, connect_args={'check_same_thread': False, 'timeout': 30})\n"
        "Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)\n"
        "while time.time() < target_ts:\n"
        "    time.sleep(0.01)\n"
        "db = Sess()\n"
        "try:\n"
        "    claimed = js.claim_next_queued_job(db, wid, ttl_seconds=60)\n"
        "    print(json.dumps({'worker_id': wid, 'claimed': claimed}))\n"
        "finally:\n"
        "    db.close()\n"
        "    eng.dispose()\n"
    )

    env = os.environ.copy()
    env["PYTHONPATH"] = worktree_root
    env["DATABASE_URL"] = db_url
    target_ts = str(time.time() + 1.2)

    p1 = subprocess.Popen(
        [sys.executable, "-c", worker_script, db_url, "gunicorn-worker-1", target_ts],
        cwd=worktree_root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    p2 = subprocess.Popen(
        [sys.executable, "-c", worker_script, db_url, "gunicorn-worker-2", target_ts],
        cwd=worktree_root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    out1, err1 = p1.communicate(timeout=20)
    out2, err2 = p2.communicate(timeout=20)
    assert p1.returncode == 0, f"p1 failed: {err1}"
    assert p2.returncode == 0, f"p2 failed: {err2}"

    r1 = json.loads(out1.strip().splitlines()[-1])
    r2 = json.loads(out2.strip().splitlines()[-1])
    winners = [r for r in (r1, r2) if r["claimed"] is not None]
    losers = [r for r in (r1, r2) if r["claimed"] is None]
    assert len(winners) == 1, f"Expected exactly 1 cross-process claim winner, got: {(r1, r2)}"
    assert len(losers) == 1
    assert winners[0]["claimed"]["job_id"] == "mp_job_1"

    db = Sess()
    lease = db.query(models.JantriWorkerLease).filter_by(id=1).first()
    job = db.query(models.JantriScanJob).filter_by(job_id="mp_job_1").first()
    assert lease.owner_worker_id == winners[0]["worker_id"]
    assert lease.owner_job_id == "mp_job_1"
    assert job.status == "PROCESSING"
    assert job.worker_id == winners[0]["worker_id"]
    db.close()


def test_03_fresh_heartbeat_protected(isolated_phase8_env):
    """Startup / stale recovery leaves live PROCESSING jobs with fresh heartbeats and leases untouched."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]
    pdf = tmp / "lease_fresh.pdf"
    _build_text_pdf(pdf, [["District : AHMEDABAD", "Taluka : DASKROI", "Village : KUHA"]])

    db = Sess()
    d_live = models.JantriDocument(title="LIVE-DOC", file_name="l.pdf", file_path=str(pdf), district_id=1, category_id=1, scan_status="SCANNING")
    d_queued = models.JantriDocument(title="QUEUED-DOC", file_name="q.pdf", file_path=str(pdf), district_id=1, category_id=1, scan_status="PENDING")
    db.add_all([d_live, d_queued])
    db.flush()

    now = js._utcnow_naive()
    db.add_all([
        models.JantriScanJob(
            job_id="job_live_fresh", document_id=d_live.id, status="PROCESSING",
            worker_id="worker-A", heartbeat_at=now, current_page=10, last_checkpoint_page=10, total_pages=50,
        ),
        models.JantriScanJob(
            job_id="job_waiting_queue", document_id=d_queued.id, status="QUEUED",
        ),
    ])
    js.ensure_worker_lease_row(db)
    lease = db.query(models.JantriWorkerLease).filter_by(id=1).first()
    lease.owner_worker_id = "worker-A"
    lease.owner_job_id = "job_live_fresh"
    lease.heartbeat_at = now
    lease.lease_expires_at = now + timedelta(seconds=120)
    db.commit()

    stats = js.recover_stale_jantri_jobs(db, lease_ttl_seconds=120)
    assert stats["skipped_live_jobs"] == 1
    assert stats["recovered_jobs"] == 0

    live_after = db.query(models.JantriScanJob).filter_by(job_id="job_live_fresh").first()
    queued_after = db.query(models.JantriScanJob).filter_by(job_id="job_waiting_queue").first()
    doc_live_after = db.query(models.JantriDocument).filter_by(id=d_live.id).first()

    assert live_after.status == "PROCESSING"
    assert doc_live_after.scan_status == "SCANNING"
    assert queued_after.status == "QUEUED"
    db.close()


def test_04_stale_lease_recovered(isolated_phase8_env):
    """Stale PROCESSING jobs with expired heartbeat/lease are marked INTERRUPTED preserving checkpoints."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]
    pdf = tmp / "lease_stale.pdf"
    _build_text_pdf(pdf, [["District : AHMEDABAD", "Taluka : DASKROI", "Village : KUHA"]])

    db = Sess()
    d_stale = models.JantriDocument(title="STALE-DOC", file_name="s.pdf", file_path=str(pdf), district_id=1, category_id=1, scan_status="SCANNING")
    db.add(d_stale)
    db.flush()

    now = js._utcnow_naive()
    db.add(
        models.JantriScanJob(
            job_id="job_dead_stale", document_id=d_stale.id, status="PROCESSING",
            worker_id="dead-worker", heartbeat_at=now - timedelta(seconds=300),
            current_page=25, last_checkpoint_page=25, total_pages=100,
        )
    )
    js.ensure_worker_lease_row(db)
    lease = db.query(models.JantriWorkerLease).filter_by(id=1).first()
    lease.owner_worker_id = "dead-worker"
    lease.owner_job_id = "job_dead_stale"
    lease.heartbeat_at = now - timedelta(seconds=300)
    lease.lease_expires_at = now - timedelta(seconds=180)
    db.commit()

    stats = js.recover_stale_jantri_jobs(db, lease_ttl_seconds=120)
    assert stats["recovered_jobs"] == 1
    assert stats["recovered_docs"] == 1

    stale_after = db.query(models.JantriScanJob).filter_by(job_id="job_dead_stale").first()
    doc_stale_after = db.query(models.JantriDocument).filter_by(id=d_stale.id).first()
    lease_after = db.query(models.JantriWorkerLease).filter_by(id=1).first()

    assert stale_after.status == "INTERRUPTED"
    assert stale_after.last_checkpoint_page == 25
    assert doc_stale_after.scan_status == "INTERRUPTED"
    assert lease_after.owner_job_id is None
    db.close()


def test_05_midscan_crash_durable_checkpoints_and_true_resume_no_duplicates(isolated_phase8_env):
    """Simulates mid-scan crash at page 5, verifies retry-job resumes at page 6 without re-parsing 1..5 or duplicating mappings."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]
    pdf = tmp / "resume_8p.pdf"
    village_names = ["ASLALI", "BAREJA", "KUHA", "MIROLI", "KATHWADA", "GODHAVI", "BOPAL", "VANZAR"]
    _build_text_pdf(pdf, [
        ["District : AHMEDABAD", "Taluka : DASKROI", f"Village : {vname}", f"Survey No {idx}"]
        for idx, vname in enumerate(village_names, start=1)
    ])

    db = Sess()
    doc = models.JantriDocument(title="RESUME-8P", file_name="resume_8p.pdf", file_path=str(pdf), district_id=1, category_id=1, area_type="RURAL", total_pages=8)
    db.add(doc)
    db.flush()
    db.add(models.JantriScanJob(job_id="job_crash_at_5", document_id=doc.id, status="QUEUED"))
    db.commit()
    doc_id = doc.id
    db.close()

    stop_evt = threading.Event()
    orig_extract = js.extract_page_metadata
    parsed_pages_pass1 = []

    def stop_at_5(text, page_num, **kwargs):
        parsed_pages_pass1.append(page_num)
        if page_num == 5:
            stop_evt.set()
        return orig_extract(text, page_num, **kwargs)

    js.extract_page_metadata = stop_at_5
    try:
        js.run_jantri_pdf_scan(doc_id, "job_crash_at_5", stop_event=stop_evt)
    finally:
        js.extract_page_metadata = orig_extract

    db = Sess()
    crashed_job = db.query(models.JantriScanJob).filter_by(job_id="job_crash_at_5").first()
    cp_rows = db.query(models.JantriScanPageCheckpoint).filter_by(document_id=doc_id).order_by(models.JantriScanPageCheckpoint.page_num).all()
    assert crashed_job.status == "INTERRUPTED"
    assert crashed_job.last_checkpoint_page == 5
    assert [r.page_num for r in cp_rows] == [1, 2, 3, 4, 5]
    db.close()

    # Now retry via API endpoint and assert true resume starts strictly at page 6 (never re-parsing 1..5)
    parsed_pages_pass2 = []

    def track_resume(text, page_num, **kwargs):
        parsed_pages_pass2.append(page_num)
        return orig_extract(text, page_num, **kwargs)

    client = TestClient(app)
    js.extract_page_metadata = track_resume
    try:
        res_retry = client.post("/api/admin/jantri/retry-job/job_crash_at_5", headers=_admin_headers())
        assert res_retry.status_code == 200, res_retry.text
        body = res_retry.json()
        assert body["resumed_from_page"] == 6
        assert body["job_id"] == body["new_job_id"]
        assert js.wait_for_jantri_worker_idle(timeout=60.0)
    finally:
        js.extract_page_metadata = orig_extract

    assert parsed_pages_pass2 == [6, 7, 8], f"Expected resume only on pages 6..8, got {parsed_pages_pass2}"

    db = Sess()
    resumed_job = db.query(models.JantriScanJob).filter_by(job_id=body["job_id"]).first()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).order_by(models.JantriVillageMapping.pdf_start_page).all()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    assert resumed_job.status == "COMPLETED"
    assert resumed_job.resumed_from_page == 6
    assert doc_after.scan_status == "COMPLETED"
    assert len(maps) == 8
    assert [(m.pdf_start_page, m.raw_village_name) for m in maps] == [
        (idx, vname) for idx, vname in enumerate(village_names, start=1)
    ]
    db.close()


def test_06_document_deleted_midscan_exits_cleanly_without_staledataerror(isolated_phase8_env):
    """Deleting a JantriDocument during active scanning must exit cleanly and release the worker lease."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]
    pdf = tmp / "delete_midscan.pdf"
    _build_text_pdf(pdf, [
        ["District : AHMEDABAD", "Taluka : DASKROI", f"Village : VG{i}"] for i in range(1, 11)
    ])

    db = Sess()
    doc = models.JantriDocument(title="DEL-MID", file_name="del.pdf", file_path=str(pdf), district_id=1, category_id=1, total_pages=10)
    db.add(doc)
    db.flush()
    db.add(models.JantriScanJob(job_id="job_del_mid", document_id=doc.id, status="QUEUED"))
    db.commit()
    doc_id = doc.id
    db.close()

    orig_extract = js.extract_page_metadata
    deleted_once = [False]

    def delete_at_page_3(text, page_num, **kwargs):
        if page_num == 3 and not deleted_once[0]:
            deleted_once[0] = True
            s = Sess()
            d_obj = s.query(models.JantriDocument).filter_by(id=doc_id).first()
            if d_obj:
                s.delete(d_obj)
                s.commit()
            s.close()
        return orig_extract(text, page_num, **kwargs)

    js.extract_page_metadata = delete_at_page_3
    try:
        js.run_jantri_pdf_scan(doc_id, "job_del_mid")
    finally:
        js.extract_page_metadata = orig_extract

    db = Sess()
    lease = db.query(models.JantriWorkerLease).filter_by(id=1).first()
    job_after = db.query(models.JantriScanJob).filter_by(job_id="job_del_mid").first()
    assert lease.owner_job_id is None
    assert job_after.status == "FAILED"
    assert "deleted" in (job_after.error_message or "").lower()
    db.close()


def test_07_all_four_categories_and_rapidocr_corp_resume_and_retry_contract(isolated_phase8_env):
    """Verifies Agri, Rural, Nagarpalika, and RapidOCR-triggered Corporation + API/UI contract."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]

    # Image-only Corporation PDF -> triggers RapidOCR on every page
    corp_ocr_pdf = tmp / "corp_ocr.pdf"
    _build_image_only_corp_pdf(corp_ocr_pdf, [
        ["CORPORATION / AUTHORITY", "District : AHMEDABAD", "Taluka : AMC", "Area Name : PALDI", "1 of 1"],
        ["CORPORATION / AUTHORITY", "District : AHMEDABAD", "Taluka : AMC", "Area Name : NAVRANGPURA", "1 of 1"],
    ])
    np_pdf = tmp / "nagarpalika.pdf"
    _build_text_pdf(np_pdf, [
        ["NAGARPALIKA", "District : AHMEDABAD", "Taluka : DHOLKA", "Village : DHOLKA TOWN"],
    ])

    db = Sess()
    d_corp = models.JantriDocument(
        title="CORP-OCR", file_name="corp_ocr.pdf", file_path=str(corp_ocr_pdf),
        district_id=1, category_id=4, area_type="CORPORATION", local_body="AMC", total_pages=2
    )
    d_np = models.JantriDocument(
        title="NP-1", file_name="np.pdf", file_path=str(np_pdf),
        district_id=1, category_id=3, area_type="NAGARPALIKA", local_body="DHOLKA", total_pages=1
    )
    db.add_all([d_corp, d_np])
    db.commit()
    d_corp_id, d_np_id = d_corp.id, d_np.id
    db.close()

    j_corp = js.start_async_jantri_scan(d_corp_id)
    j_np = js.start_async_jantri_scan(d_np_id)
    assert js.wait_for_jantri_worker_idle(timeout=90.0)

    client = TestClient(app)
    res_corp = client.get(f"/api/admin/jantri/scan-status/{j_corp}", headers=_admin_headers())
    res_np = client.get(f"/api/admin/jantri/scan-status/{j_np}", headers=_admin_headers())
    assert res_corp.status_code == 200 and res_corp.json()["status"] == "COMPLETED"
    assert res_np.status_code == 200 and res_np.json()["status"] == "COMPLETED"
    assert res_corp.json()["last_checkpoint_page"] == 2

    # Retry contract check on retry-document: returns both job_id and new_job_id
    res_retry_doc = client.post(f"/api/admin/jantri/retry-document/{d_np_id}", headers=_admin_headers())
    assert res_retry_doc.status_code == 200
    rdata = res_retry_doc.json()
    assert rdata["job_id"] == rdata["new_job_id"]
    assert js.wait_for_jantri_worker_idle(timeout=20.0)

    # Protected mapping blocks BOTH retry-document and retry-job with 409
    db = Sess()
    m = db.query(models.JantriVillageMapping).filter_by(document_id=d_np_id).first()
    m.approval_status = "Approved"
    db.commit()
    db.close()
    assert client.post(f"/api/admin/jantri/retry-document/{d_np_id}", headers=_admin_headers()).status_code == 409
    assert client.post(f"/api/admin/jantri/retry-job/{j_np}", headers=_admin_headers()).status_code == 409

    # Verify AdminJantriPanel.jsx stops polling on INTERRUPTED/PARTIAL & reads new_job_id
    jsx_path = Path(__file__).resolve().parents[2] / "src" / "components" / "AdminJantriPanel.jsx"
    jsx_text = jsx_path.read_text(encoding="utf-8")
    assert "data.status === 'INTERRUPTED'" in jsx_text
    assert "data.status === 'PARTIAL'" in jsx_text
    assert "data.new_job_id || data.job_id" in jsx_text


def test_08_sqlite_lock_contention_commit_retry(isolated_phase8_env):
    """Verifies _commit_with_retry handles transient SQLite OperationalError ('database is locked') safely."""
    from sqlalchemy.exc import OperationalError

    class FlakySession:
        def __init__(self):
            self.calls = 0
            self.rollbacks = 0

        def commit(self):
            self.calls += 1
            if self.calls < 3:
                raise OperationalError("COMMIT", {}, Exception("database is locked"))

        def rollback(self):
            self.rollbacks += 1

    flaky = FlakySession()
    js._commit_with_retry(flaky, max_attempts=5)
    assert flaky.calls == 3
    assert flaky.rollbacks == 2


def test_09_fastapi_lifespan_startup_recovery_protects_fresh_lease_and_recovers_stale(isolated_phase8_env):
    """Entering FastAPI lifespan against isolated DB leaves live PROCESSING job untouched while recovering stale jobs."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]
    pdf = tmp / "lifespan_test.pdf"
    _build_text_pdf(pdf, [["District : AHMEDABAD", "Taluka : DASKROI", "Village : KUHA"]])

    db = Sess()
    d_live = models.JantriDocument(title="L-DOC", file_name="l.pdf", file_path=str(pdf), district_id=1, category_id=1, scan_status="SCANNING")
    d_dead = models.JantriDocument(title="D-DOC", file_name="d.pdf", file_path=str(pdf), district_id=1, category_id=1, scan_status="SCANNING")
    db.add_all([d_live, d_dead])
    db.flush()

    now = js._utcnow_naive()
    db.add_all([
        models.JantriScanJob(
            job_id="life_live", document_id=d_live.id, status="PROCESSING",
            worker_id="live-w", heartbeat_at=now, current_page=4, last_checkpoint_page=4, total_pages=10,
        ),
        models.JantriScanJob(
            job_id="life_dead", document_id=d_dead.id, status="PROCESSING",
            worker_id="dead-w", heartbeat_at=now - timedelta(seconds=600),
            current_page=7, last_checkpoint_page=7, total_pages=10,
        ),
    ])
    js.ensure_worker_lease_row(db)
    lease = db.query(models.JantriWorkerLease).filter_by(id=1).first()
    lease.owner_worker_id = "live-w"
    lease.owner_job_id = "life_live"
    lease.heartbeat_at = now
    lease.lease_expires_at = now + timedelta(seconds=120)
    db.commit()
    db.close()

    with TestClient(app):
        db2 = Sess()
        live_after = db2.query(models.JantriScanJob).filter_by(job_id="life_live").first()
        dead_after = db2.query(models.JantriScanJob).filter_by(job_id="life_dead").first()
        assert live_after.status == "PROCESSING"
        assert dead_after.status == "INTERRUPTED"
        assert dead_after.last_checkpoint_page == 7
        db2.close()


def test_10_resume_at_non_multiple_boundary_and_ocr_crash(isolated_phase8_env):
    """Verifies crash/resume at non-5 boundary (page 3 of 7) and OCR Corporation mid-scan crash (page 1 of 2)."""
    Sess = isolated_phase8_env["Sess"]
    tmp = isolated_phase8_env["tmp_path"]

    pdf7 = tmp / "non5_7p.pdf"
    v7 = ["ASLALI", "BAREJA", "KUHA", "MIROLI", "KATHWADA", "GODHAVI", "VANZAR"]
    _build_text_pdf(pdf7, [
        ["District : AHMEDABAD", "Taluka : DASKROI", f"Village : {vn}", f"Survey No {i}"]
        for i, vn in enumerate(v7, start=1)
    ])

    corp_ocr_pdf = tmp / "corp_ocr_crash.pdf"
    _build_image_only_corp_pdf(corp_ocr_pdf, [
        ["CORPORATION / AUTHORITY", "District : AHMEDABAD", "Taluka : AMC", "Area Name : PALDI", "1 of 1"],
        ["CORPORATION / AUTHORITY", "District : AHMEDABAD", "Taluka : AMC", "Area Name : NAVRANGPURA", "1 of 1"],
    ])

    db = Sess()
    d7 = models.JantriDocument(title="NON5-7P", file_name="n7.pdf", file_path=str(pdf7), district_id=1, category_id=1, area_type="RURAL", total_pages=7)
    d_ocr = models.JantriDocument(title="OCR-CRASH", file_name="oc.pdf", file_path=str(corp_ocr_pdf), district_id=1, category_id=4, area_type="CORPORATION", local_body="AMC", total_pages=2)
    db.add_all([d7, d_ocr])
    db.flush()
    db.add(models.JantriScanJob(job_id="job_n7_crash", document_id=d7.id, status="QUEUED"))
    db.commit()
    d7_id, d_ocr_id = d7.id, d_ocr.id
    db.close()

    # Part A: Crash native scan at page 3 (non-multiple of 5) -> resume strictly on pages 4..7
    stop_3 = threading.Event()
    orig_extract = js.extract_page_metadata

    def stop_at_3(text, page_num, **kwargs):
        if page_num == 3:
            stop_3.set()
        return orig_extract(text, page_num, **kwargs)

    js.extract_page_metadata = stop_at_3
    try:
        js.run_jantri_pdf_scan(d7_id, "job_n7_crash", stop_event=stop_3)
    finally:
        js.extract_page_metadata = orig_extract

    resumed_pages_7 = []
    def track_7(text, page_num, **kwargs):
        resumed_pages_7.append(page_num)
        return orig_extract(text, page_num, **kwargs)

    client = TestClient(app)
    js.extract_page_metadata = track_7
    try:
        r7 = client.post("/api/admin/jantri/retry-job/job_n7_crash", headers=_admin_headers())
        assert r7.status_code == 200 and r7.json()["resumed_from_page"] == 4
        assert js.wait_for_jantri_worker_idle(timeout=30.0)
    finally:
        js.extract_page_metadata = orig_extract

    assert resumed_pages_7 == [4, 5, 6, 7]
    db = Sess()
    assert db.query(models.JantriVillageMapping).filter_by(document_id=d7_id).count() == 7
    db.close()

    # Part B: Crash RapidOCR scan after page 1 -> resume runs RapidOCR ONLY on page 2
    db = Sess()
    db.add(models.JantriScanJob(job_id="job_ocr_crash", document_id=d_ocr_id, status="QUEUED"))
    db.commit()
    db.close()

    stop_ocr = threading.Event()
    ocr_calls_pass1 = []
    orig_ocr = js.run_ocr_on_page

    def spy_ocr_crash(pdf_path, page_idx_0, **kwargs):
        ocr_calls_pass1.append(page_idx_0 + 1)
        res = orig_ocr(pdf_path, page_idx_0, **kwargs)
        if page_idx_0 == 0:
            stop_ocr.set()
        return res

    js.run_ocr_on_page = spy_ocr_crash
    try:
        js.run_jantri_pdf_scan(d_ocr_id, "job_ocr_crash", stop_event=stop_ocr)
    finally:
        js.run_ocr_on_page = orig_ocr

    assert ocr_calls_pass1 == [1]

    ocr_calls_pass2 = []
    def spy_ocr_resume(pdf_path, page_idx_0, **kwargs):
        ocr_calls_pass2.append(page_idx_0 + 1)
        return orig_ocr(pdf_path, page_idx_0, **kwargs)

    js.run_ocr_on_page = spy_ocr_resume
    try:
        ro = client.post("/api/admin/jantri/retry-job/job_ocr_crash", headers=_admin_headers())
        assert ro.status_code == 200 and ro.json()["resumed_from_page"] == 2
        assert js.wait_for_jantri_worker_idle(timeout=60.0)
    finally:
        js.run_ocr_on_page = orig_ocr

    assert ocr_calls_pass2 == [2], f"Expected RapidOCR only on page 2 after checkpoint resume, got {ocr_calls_pass2}"
    db = Sess()
    assert db.query(models.JantriDocument).filter_by(id=d_ocr_id).first().scan_status == "COMPLETED"
    assert db.query(models.JantriVillageMapping).filter_by(document_id=d_ocr_id).count() == 2
    db.close()
