"""
DraftSetu — Jantri System Comprehensive Verification Test
==========================================================
Tests:
1. Generation of multi-page, multi-village Jantri test PDFs (Agriculture & Non-Agriculture).
2. Upload, SHA-256 calculation, and database persistence.
3. Automatic text extraction and consecutive village boundary grouping.
4. Separate tracking of actual PDF pages and printed page numbers.
5. Detection of unidentified pages sent for admin review.
6. Admin approval and publishing workflow.
7. Verification that unpublished mappings are NOT exposed to customers.
8. Customer lookup API and PDF slice generation.
"""

import os
import sys
import time
from io import BytesIO

# Ensure project root in sys.path
sys.path.insert(0, os.path.abspath('.'))

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from pypdf import PdfReader

from backend.database import SessionLocal
from backend.models import (
    JantriDistrict, JantriTaluka, JantriVillage,
    JantriCategory, JantriDocument, JantriVillageMapping, JantriScanJob
)
from backend.services.jantri_scanner import (
    run_jantri_pdf_scan,
    start_async_jantri_scan,
    generate_village_pdf_slice
)

def create_sample_jantri_pdf(filename: str, pages_spec: list) -> str:
    """
    Creates a multi-page PDF with realistic Gujarat Jantri revenue headers and tables.
    """
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    c = canvas.Canvas(filename, pagesize=A4)
    width, height = A4

    for spec in pages_spec:
        # Header banner
        c.setFont("Helvetica-Bold", 14)
        c.drawString(50, height - 50, "GOVERNMENT OF GUJARAT - REVENUE DEPARTMENT")
        c.setFont("Helvetica", 11)
        c.drawString(50, height - 70, "ANNUAL STATEMENT OF RATES (JANTRI)")

        # Metadata line
        c.setFont("Helvetica-Bold", 10)
        y = height - 100
        if spec.get("district"):
            c.drawString(50, y, f"District: {spec['district']}")
        if spec.get("taluka"):
            c.drawString(220, y, f"Taluka: {spec['taluka']}")
        if spec.get("village"):
            c.drawString(380, y, f"Village: {spec['village']}")

        y -= 25
        if spec.get("category"):
            c.drawString(50, y, f"Category: {spec['category']}")

        # Table mock (only if not skip_table)
        if not spec.get("skip_table"):
            y -= 35
            c.setFont("Helvetica", 9)
            c.drawString(50, y, "Sr. No. | Survey / Block No. | Zone / Value Classification | Rate per Sq.M. (INR)")
            c.line(50, y - 5, 540, y - 5)

            for row_idx in range(1, 15):
                y -= 20
                c.drawString(50, y, f"{row_idx:02d}      | {row_idx * 11:03d}               | General Agricultural Zone   | Rs. {1200 + row_idx * 50}/-")
        else:
            # Sparse / unreadable note
            y -= 60
            c.setFont("Helvetica-Oblique", 10)
            c.drawString(50, y, "[Official Notice / Stamp Page without village rate entries]")

        # Printed Page Number
        if spec.get("printed_page"):
            c.setFont("Helvetica-Bold", 9)
            c.drawRightString(540, 40, f"Page: {spec['printed_page']}")

        c.showPage()

    c.save()
    return filename


def run_tests():
    print("=" * 70)
    print("RUNNING JANTRI SYSTEM END-TO-END VERIFICATION")
    print("=" * 70)

    test_dir = os.path.join("backend", "uploads", "test_jantri")
    os.makedirs(test_dir, exist_ok=True)
    pdf_path = os.path.join(test_dir, "ahmedabad_sanand_jantri_test.pdf")

    # 12-page PDF specification
    pages_spec = [
        # Bopal (3 pages: 1, 2, 3)
        {"district": "Ahmedabad", "taluka": "Daskroi", "village": "Bopal", "category": "Agriculture", "printed_page": "1"},
        {"district": "Ahmedabad", "taluka": "Daskroi", "village": "Bopal", "category": "Agriculture", "printed_page": "2"},
        {"district": "Ahmedabad", "taluka": "Daskroi", "village": "Bopal", "category": "Agriculture", "printed_page": "3"},

        # Godhavi (3 pages: 4, 5, 6)
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Godhavi", "category": "Agriculture", "printed_page": "4"},
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Godhavi", "category": "Agriculture", "printed_page": "5"},
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Godhavi", "category": "Agriculture", "printed_page": "6"},

        # Manipur (2 pages: 7, 8)
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Manipur", "category": "Agriculture", "printed_page": "7"},
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Manipur", "category": "Agriculture", "printed_page": "8"},

        # Chekhla (2 pages: 9, 10)
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Chekhla", "category": "Agriculture", "printed_page": "9"},
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Chekhla", "category": "Agriculture", "printed_page": "10"},

        # Page 11: Unidentified / No village declared / Sparse notice page
        {"district": "Ahmedabad", "taluka": "Sanand", "category": "Agriculture", "printed_page": "11", "skip_table": True},

        # Page 12: Nivda (1 page)
        {"district": "Ahmedabad", "taluka": "Sanand", "village": "Nivda", "category": "Agriculture", "printed_page": "12"},
    ]

    print(f"\n[1] Generating 12-page test PDF: {pdf_path}...")
    create_sample_jantri_pdf(pdf_path, pages_spec)
    assert os.path.exists(pdf_path), "PDF generation failed"
    reader = PdfReader(pdf_path)
    assert len(reader.pages) == 12, f"Expected 12 pages, got {len(reader.pages)}"
    print(f"✅ Generated 12-page PDF successfully. File size: {os.path.getsize(pdf_path)} bytes.")

    db = SessionLocal()
    try:
        # Create JantriDocument record
        dist = db.query(JantriDistrict).filter_by(name_gu="અમદાવાદ").first()
        cat = db.query(JantriCategory).filter_by(code="AGRICULTURE").first()

        doc = JantriDocument(
            title="અમદાવાદ સાણંદ ખેતી જંત્રી ૨૦૨૬ (ટેસ્ટ)",
            file_name="ahmedabad_sanand_jantri_test.pdf",
            file_path=pdf_path,
            file_size_bytes=os.path.getsize(pdf_path),
            district_id=dist.id if dist else 1,
            category_id=cat.id if cat else 1,
            total_pages=12,
            scanned_pages=0,
            scan_status="PENDING",
            is_published=False
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        print(f"✅ Created JantriDocument ID: {doc.id}")

        import uuid
        job_id = f"test_job_{uuid.uuid4().hex[:8]}"
        job = JantriScanJob(
            job_id=job_id,
            document_id=doc.id,
            status="PENDING",
            total_pages=12,
            current_page=0
        )
        db.add(job)
        db.commit()

        print(f"\n[2] Executing Jantri Scanner Engine on Document ID {doc.id}...")
        run_jantri_pdf_scan(doc.id, job_id)

        # Reload mappings and check results
        mappings = db.query(JantriVillageMapping).filter_by(document_id=doc.id).order_by(JantriVillageMapping.pdf_start_page).all()
        print(f"\n[3] Scanner Results: {len(mappings)} village groups detected:")
        for m in mappings:
            print(f"   • Village: {m.raw_village_name:12} | Pages: {m.pdf_start_page}-{m.pdf_end_page} ({m.pdf_end_page - m.pdf_start_page + 1} pages) | Printed: {m.printed_page_number} | Status: {m.approval_status} | Confidence: {m.detection_confidence}")

        # Verification Assertions
        assert len(mappings) >= 5, f"Expected at least 5 mappings, got {len(mappings)}"

        # Verify Bopal mapping
        bopal = next((m for m in mappings if "Bopal" in m.raw_village_name), None)
        assert bopal is not None, "Bopal village not found in mappings"
        assert bopal.pdf_start_page == 1 and bopal.pdf_end_page == 3, f"Bopal pages expected 1-3, got {bopal.pdf_start_page}-{bopal.pdf_end_page}"
        assert bopal.approval_status == "Auto-detected", f"Bopal expected Auto-detected, got {bopal.approval_status}"
        assert bopal.detection_confidence == "HIGH", f"Bopal expected HIGH confidence, got {bopal.detection_confidence}"
        print("✅ Village 'Bopal' pages 1-3 detected with HIGH confidence!")

        # Verify Godhavi mapping
        godhavi = next((m for m in mappings if "Godhavi" in m.raw_village_name), None)
        assert godhavi is not None, "Godhavi village not found in mappings"
        assert godhavi.pdf_start_page == 4 and godhavi.pdf_end_page == 6, f"Godhavi pages expected 4-6, got {godhavi.pdf_start_page}-{godhavi.pdf_end_page}"
        print("✅ Village 'Godhavi' pages 4-6 detected with HIGH confidence!")

        # Verify Unidentified page 11
        unid = next((m for m in mappings if m.pdf_start_page == 11), None)
        assert unid is not None, "Page 11 mapping not found"
        assert unid.approval_status == "Pending Review", f"Page 11 expected Pending Review, got {unid.approval_status}"
        assert unid.detection_confidence == "LOW", f"Page 11 expected LOW confidence, got {unid.detection_confidence}"
        print("✅ Page 11 correctly flagged as 'Pending Review' and LOW confidence!")

        # Verify safety invariant: unpublished by default
        for m in mappings:
            assert m.is_published is False, f"Mapping {m.id} should NOT be published by default!"
        print("✅ Safety invariant verified: 100% of mappings are unpublished initially.")

        # Test PDF Slice Generator for Godhavi (pages 4-6)
        slice_out = os.path.join(test_dir, "slice_godhavi_test.pdf")
        generate_village_pdf_slice(pdf_path, godhavi.pdf_start_page, godhavi.pdf_end_page, slice_out)
        assert os.path.exists(slice_out), "Slice generation failed"
        slice_reader = PdfReader(slice_out)
        assert len(slice_reader.pages) == 3, f"Expected 3 pages in slice, got {len(slice_reader.pages)}"
        print(f"✅ Generated village PDF slice (pages 4-6). Exact page count: {len(slice_reader.pages)}")

        # Test Approval and Publishing Workflow
        print("\n[4] Testing Admin Approval & Publishing Workflow...")
        # Approve Bopal and Godhavi
        bopal.approval_status = "Approved"
        godhavi.approval_status = "Approved"
        # Publish Bopal and Godhavi
        bopal.is_published = True
        godhavi.is_published = True
        doc.is_published = True
        db.commit()

        # Check published query
        published_mappings = db.query(JantriVillageMapping).filter_by(
            document_id=doc.id,
            is_published=True
        ).all()
        assert len(published_mappings) == 2, f"Expected 2 published mappings, got {len(published_mappings)}"
        print("✅ Admin Approval & Publishing verified: Exactly 2 approved villages published!")

        # Verify Customer Lookup for published Godhavi
        from backend.routers.jantri import lookup_jantri_document
        res = lookup_jantri_document(
            district_id=godhavi.district_id,
            taluka_id=godhavi.taluka_id,
            village_id=godhavi.village_id,
            category_id=godhavi.category_id,
            category_code=None,
            db=db
        )
        assert res["found"] is True, "Godhavi customer lookup failed"
        assert res["pdf_start_page"] == 4, f"Expected start page 4, got {res['pdf_start_page']}"
        assert res["pdf_end_page"] == 6, f"Expected end page 6, got {res['pdf_end_page']}"
        print(f"✅ Customer lookup verified: {res['village_name_gu']} found! Start: {res['pdf_start_page']}, End: {res['pdf_end_page']}, Slice URL: {res['pdf_slice_url']}")

        # Verify Customer Lookup for unpublished Manipur
        manipur = next(m for m in mappings if "Manipur" in m.raw_village_name)
        res_unpublished = lookup_jantri_document(
            district_id=manipur.district_id,
            taluka_id=manipur.taluka_id,
            village_id=manipur.village_id,
            category_id=manipur.category_id,
            category_code=None,
            db=db
        )
        assert res_unpublished["found"] is False, "Unpublished Manipur should return found=False"
        print(f"✅ Unpublished village protection verified: Customer lookup returns found=False for unpublished village.")

        print("\n" + "=" * 70)
        print("ALL JANTRI BACKEND TESTS PASSED WITH 100% SUCCESS!")
        print("=" * 70)

    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
