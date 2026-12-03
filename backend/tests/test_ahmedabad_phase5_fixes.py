"""
Phase 5 — Targeted Regression Tests for Ahmedabad Corporation Parser & Grouping Fixes
====================================================================================
All tests run completely isolated (in-memory or temp SQLite DB). Never touches local/prod DB.
"""

import os
import shutil
import tempfile
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import models
import backend.services.jantri_scanner as js


def _corp_page(
    village_line: str,
    taluka_line: str = "dg:AMC",
    printed: str = "1 of 1",
    district_line: str = "fal: AHMEDABAD",
    extra_lines=None,
) -> str:
    parts = [
        "CORPORATION/AUTHORITY",
        "ASR - 2011 Final",
        district_line,
        taluka_line,
        printed,
        village_line,
    ]
    if extra_lines:
        parts.extend(extra_lines)
    return "\n".join(parts)


def test_01_anchored_colon_prevents_midline_village_truncation():
    cases = [
        ("dR MP : DARIAPUR - 1 - WALL CITY AREA", "dg:AMC", "DARIAPUR - 1 - WALL CITY AREA", "AMC", None),
        ("dR MP : DARIAPUR - 2 - WALL CITY AREA", "g线 :AMC", "DARIAPUR - 2 - WALL CITY AREA", "AMC", None),
        ("R MP : JAMALPUR - 1,3 - WALL CITY AREA", "g:AMC", "JAMALPUR - 1,3 - WALL CITY AREA", "AMC", None),
        ("aR MP : JAMALPUR - 2 - WALL CITY AREA", "gAMC", "JAMALPUR - 2 - WALL CITY AREA", "AMC", None),
        ("R M : KALUPUR -1 - WALL CITY AREA", "dg:AMC", "KALUPUR -1 - WALL CITY AREA", "AMC", None),
        ("R MP : SHAHPUR - 2,3 - WALL CITY AREA", "gAMC", "SHAHPUR - 2,3 - WALL CITY AREA", "AMC", None),
        ("aR MP : RAIKHAD - WALL CITY AREA", "g:AMC", "RAIKHAD - WALL CITY AREA", "AMC", None),
        ("aR H : VANZAR- DASKROI", ":AMC", "VANZAR", "DASKROI", None),
        (":VASTRAL-DASKROI", "ds:AMC", "VASTRAL", "DASKROI", None),
        (":VASTRAL -DASKROI", "线:AMC", "VASTRAL", "DASKROI", None),
        ("d:", ":AMC", "SARKHEJ-OKAF-MAKARBA-VEJALPUR-AMBLI DRAFT", "AMC", "SUBMITED T.P.S -204"),
        ("R MP : VEJALPUR- DRAFT SUBMITTED T.P.S. NO-25", "dg:AMC", "VEJALPUR", "AMC", "DRAFT SUBMITTED T.P.S. NO-25"),
        ("aR MP :VEJALPUR -MAKARBA-BODAKDEV -DRAFT SUBMITTED", "dg:AMC", "VEJALPUR -MAKARBA-BODAKDEV -DRAFT SUBMITTED", "AMC", "T.P.S. NO.-51"),
        ("[R H : CHILODA-NARODA-DRAFT SUBMITTED T.P.S NO - 99", "d线:AMC", "CHILODA-NARODA", "AMC", "DRAFT SUBMITTED T.P.S NO - 99"),
        ("[4tt?  : MAKARBA - UNDER PROCESS T.P.S. NO.-84/A", "gs:AMC", "MAKARBA", "AMC", "UNDER PROCESS T.P.S. NO.-84/A"),
        ("：", "g :AMC", "OGANJ-CHHARODI-KHODIYA", "AMC", "DRAFT SUBMITTED T.P.S -"),
        ("RR -I : MEHMADPUR -DASKROI", "dgs :AUDA - REVENUE", "MEHMADPUR", "DASKROI", None),
        ("dL:KALI-CITY", "g:AMC", "KALI-CITY", "AMC", None),
        ("[t  :THALTEJ -DASKROI", "g线 :AMC", "THALTEJ", "DASKROI", None),
        ("dI:LAPKAMAN-", ":AUDA-REVENUE", "LAPKAMAN-", "AUDA", None),
        ("dR I : T.P.S. NO- 109 MUTHIYA - BILASIYA - HANSPURA - DRAFT", "鼠AUDA -TP", "T.P.S. NO- 109 MUTHIYA - BILASIYA - HANSPURA - DRAFT", "AUDA", None),
    ]

    for vline, tline, exp_v, exp_t, exp_tp in cases:
        extra = []
        dline = "fal: AHMEDABAD"
        if vline in ("d:",):
            extra = ["SARKHEJ-OKAF-MAKARBA-VEJALPUR-AMBLI DRAFT", "MARKARBA", "(eua xla zi.al.)", "SUBMITED T.P.S -204"]
        elif vline == "：" and "OGANJ" in exp_v:
            extra = ["OGANJ-CHHARODI-KHODIYA DRAFT SUBMITTED T.P.S -"]
        elif vline == "RR -I : MEHMADPUR -DASKROI":
            dline = "li:：AHMEDABAD"
        elif exp_tp == "T.P.S. NO.-51":
            extra = ["(oq xla ai.a0.)", "T.P.S. NO.-51"]
        text = _corp_page(vline, tline, district_line=dline, extra_lines=extra)
        meta = js.extract_page_metadata(text, 1, "RapidOCR", "CORPORATION")
        assert meta["raw_district"] == "AHMEDABAD"
        assert meta["raw_village"] == exp_v, f"For {vline!r} got village={meta['raw_village']!r}, expected {exp_v!r}"
        assert meta["raw_taluka"] == exp_t, f"For {vline!r} / {tline!r} got taluka={meta['raw_taluka']!r}, expected {exp_t!r}"
        if exp_tp is not None:
            assert meta["tp_scheme"] == exp_tp, f"For {vline!r} got tp={meta['tp_scheme']!r}, expected {exp_tp!r}"


def test_02_local_body_ocr_variants_and_no_village_inference():
    # Verified full-line variants (with & without colon)
    for lb_line, exp_lb in [
        ("gAMC", "AMC"),
        ("g AMC", "AMC"),
        ("AMC", "AMC"),
        ("dg:AMC", "AMC"),
        ("鼠AUDA -TP", "AUDA"),
        ("AUDA -REVENUE", "AUDA"),
        ("dgs :AUDA - REVENUE", "AUDA"),
    ]:
        text = _corp_page("dR IP : NAVRANGPURA - CITY", taluka_line=lb_line)
        meta = js.extract_page_metadata(text, 1, "RapidOCR", "CORPORATION")
        assert meta["local_body"] == exp_lb
        assert meta["raw_taluka"] == exp_lb

    # Unresolved taluka stays None (never inferred from village name like "DASKROI ROAD")
    text_no_tal = _corp_page("dR IP : DASKROI ROAD", taluka_line="---", printed="1 of 1")
    meta_no_tal = js.extract_page_metadata(text_no_tal, 1, "RapidOCR", "CORPORATION")
    assert meta_no_tal["raw_village"] == "DASKROI ROAD"
    assert meta_no_tal["raw_taluka"] is None
    assert meta_no_tal["local_body"] is None


def test_03_final_header_detection_preserves_noise_and_recovers_valid_areas():
    assert js.is_noise("ASR - 2011 Final") is True
    assert js.is_noise("Final") is True
    assert js.is_valid_village_candidate("ASR - 2011 Final") is False
    assert js.is_valid_village_candidate("FINAL") is False

    for hdr in [
        "dR IP : GHODASAR NORTH -1 - FINAL",
        "MR P :NIKOL RAKHIAL - 1 - FINAL",
        "R : ODHAV -1 -FINAL",
        "[AadIR MP : NARODA - 2- FINAL T.P.S NO - 40",
        "dR IP :KHOKHARA-MAH-GOHDASAR NO -1 - FINAL",
    ]:
        meta = js.extract_page_metadata(_corp_page(hdr, taluka_line="dg:AMC"), 1, "RapidOCR", "CORPORATION")
        assert meta["raw_village"] is not None, f"Header dropped as noise: {hdr}"


def test_04_cross_section_1_of_N_separation_and_whitespace_key_grouping(monkeypatch):
    # Simulate pages: 1-3 AMBAWADI, 23-24 BADRABAD, 100-103 GHANTLODIA TPS 28 vs 18, 667-668 KATHWADA,
    # and Wall City hyphen variance
    fake_pages = [
        _corp_page("AaIR P : AMBAWADI- FINAL T.P.S NO - 21", printed="1 of 1"),
        _corp_page("aR P : AMBAWADI- FINAL T.P.S NO - 21", printed="1 of 2"),
        _corp_page("dR IP : AMBAWADI- FINAL T.P.S NO - 21", printed="2 of 2"),
        _corp_page("R: BADRABAD -DASKROI", printed="1 of 1"),
        _corp_page("dR P : BADRABAD -DASKROI", printed="1 of 1"),
        _corp_page("：", printed="1 of 2", extra_lines=["GHANTLODIA - CHANDLODIA - SOLA -DRAFT SUBMITTED", "GHATLODIA", "(oa xla zi.al.)", "T.P.S. NO.- 28"]),
        _corp_page("aR H:GHANTLODIA- CHANDLODIA -SOLA -DRAFT SUBMITTED", printed="2 of 2", extra_lines=["SOLA", "(oa xla zi.al.)", "T.P.S. NO.- 28"]),
        _corp_page("aR H:GHANTLODIA- CHANDLODIA -SOLA -DRAFT SUBMITTED", printed="1 of 2", extra_lines=["(oa xla zi.a0.)", "T.P.S. NO-18"]),
        _corp_page(":", printed="2 of 2", extra_lines=["GHANTLODIA - CHANDLODIA -SOLA-DRAFT SUBMITTED", "(oa xla zi.a0.)", "T.P.S. NO.-18"]),
        _corp_page("MRP :KATHWADA -DASKROI", taluka_line="AUDA-REVENUE", printed="1 of 6"),
        _corp_page("[4RtR:KATHWADA-DASKROI", taluka_line=":AUDA -REVENUE", printed="1 of 5"),
        _corp_page("dR IP : DARIAPUR -1-WALL CITY AREA", taluka_line="g:AMC", printed="1 of 2"),
        _corp_page("dR P :DARIAPUR -1 - WALL CITY AREA", taluka_line="dg :AMC", printed="2 of 2"),
        _corp_page("dR IP : GHODASAR NORTH -1 - FINAL", taluka_line="gAMC", printed="1 of 1"),
    ]

    tmp_dir = tempfile.mkdtemp(prefix="phase5_reg_")
    db_path = os.path.join(tmp_dir, "phase5.db")
    pdf_path = os.path.join(tmp_dir, "ahm_synthetic.pdf")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    c = canvas.Canvas(pdf_path)
    for i in range(len(fake_pages)):
        c.drawString(72, 720, f"Dummy raster page {i + 1}")
        c.showPage()
    c.save()

    orig_sl = js.SessionLocal
    js.SessionLocal = Sess
    monkeypatch.setattr(js, "run_ocr_on_page", lambda path, idx, **kw: (fake_pages[idx], True))

    try:
        db = Sess()
        doc = models.JantriDocument(
            title="AHM-SYNTHETIC",
            file_name="ahm_synthetic.pdf",
            file_path=pdf_path,
            district_id=None,
            category_id=4,
            area_type="CORPORATION",
            total_pages=len(fake_pages),
            scan_status="PENDING",
        )
        db.add(doc)
        db.flush()
        job = models.JantriScanJob(job_id="phase5-test-job", document_id=doc.id, status="QUEUED", total_pages=len(fake_pages))
        db.add(job)
        db.commit()
        doc_id = doc.id
        db.close()

        js.run_jantri_pdf_scan(doc_id, "phase5-test-job")

        db = Sess()
        maps = (
            db.query(models.JantriVillageMapping)
            .filter_by(document_id=doc_id)
            .order_by(models.JantriVillageMapping.pdf_start_page)
            .all()
        )
        ranges = [(m.pdf_start_page, m.pdf_end_page, m.raw_village_name, m.raw_taluka_name, m.tp_scheme) for m in maps]
        assert ranges == [
            (1, 1, "AMBAWADI", "AMC", "FINAL T.P.S NO - 21"),
            (2, 3, "AMBAWADI", "AMC", "FINAL T.P.S NO - 21"),
            (4, 4, "BADRABAD", "DASKROI", None),
            (5, 5, "BADRABAD", "DASKROI", None),
            (6, 7, "GHANTLODIA - CHANDLODIA - SOLA -DRAFT SUBMITTED", "AMC", "T.P.S. NO.- 28"),
            (8, 9, "GHANTLODIA- CHANDLODIA -SOLA -DRAFT SUBMITTED", "AMC", "T.P.S. NO-18"),
            (10, 10, "KATHWADA", "DASKROI", None),
            (11, 11, "KATHWADA", "DASKROI", None),
            (12, 13, "DARIAPUR -1-WALL CITY AREA", "AMC", None),
            (14, 14, "GHODASAR NORTH -1 - FINAL", "AMC", None),
        ]
        # Mandatory mapping & publishing safety
        assert all(m.district_id is None and m.taluka_id is None and m.village_id is None and m.local_body_id is None for m in maps)
        assert all(m.approval_status == "Pending Review" and m.is_published is False for m in maps)
        db.close()
    finally:
        js.SessionLocal = orig_sl
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)
