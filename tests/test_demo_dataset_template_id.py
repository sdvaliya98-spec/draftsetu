import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.routers.demo_datasets import _is_safe_dataset_id
from backend import database, models
import os
import io
import zipfile
import xml.etree.ElementTree as ET

client = TestClient(app)


def test_path_traversal_rejection():
    """Verify that path traversal attempts to demo-datasets remain blocked."""
    resp = client.get("/api/demo-datasets/..%2Fbackend%2Fcore%2Fconfig")
    assert resp.status_code == 400
    assert "Invalid dataset identifier" in resp.json()["detail"] or "traversal" in resp.json()["detail"].lower()

    # Direct function test
    valid, reason = _is_safe_dataset_id("../etc/passwd")
    assert not valid
    assert "path separator" in reason.lower() or "traversal" in reason.lower()


def test_english_template_gpa_demo_loading():
    """
    Verify template-ID-based demo dataset loading for:
    tpl_dc0461a5 (General Power of Attorney - Section 33)
    """
    resp = client.get("/api/demo-datasets/tpl_dc0461a5_demo")
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    data = resp.json()

    # Verify single variables
    assert "SUB_DISTRICT" in data and data["SUB_DISTRICT"]
    assert "ATTORNEY_NAME" in data and data["ATTORNEY_NAME"]
    assert "DISTRICT" in data and data["DISTRICT"]

    # Verify repeaters exist as arrays of objects
    assert "PRINCIPALS" in data
    assert isinstance(data["PRINCIPALS"], list) and len(data["PRINCIPALS"]) >= 1
    principal_0 = data["PRINCIPALS"][0]
    assert isinstance(principal_0, dict)
    assert "name" in principal_0 and principal_0["name"]
    assert "relation" in principal_0 and principal_0["relation"]
    assert "age" in principal_0 and principal_0["age"]
    assert "home_address" in principal_0 and principal_0["home_address"]

    assert "PROPERTIES" in data
    assert isinstance(data["PROPERTIES"], list) and len(data["PROPERTIES"]) >= 1
    property_0 = data["PROPERTIES"][0]
    assert isinstance(property_0, dict)
    assert "village_taluka" in property_0 and property_0["village_taluka"]
    assert "khata_no" in property_0 and property_0["khata_no"]
    assert "survey_no" in property_0 and property_0["survey_no"]
    assert "area" in property_0 and property_0["area"]


def test_english_template_na_conveyance_demo_loading():
    """
    Verify template-ID-based demo dataset loading for:
    tpl_50200079 (Conveyance / Sale of a Non-Agricultural (NA) Plot of Land)
    """
    resp = client.get("/api/demo-datasets/tpl_50200079_demo")
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    data = resp.json()
    assert isinstance(data, dict)
    assert len(data.keys()) > 0


def test_gujarati_static_demo_datasets_still_load():
    """Verify that existing curated Gujarati static datasets continue to load."""
    # Paper Notice
    resp_pn = client.get("/api/demo-datasets/પેપર_નોટીસ_demo")
    assert resp_pn.status_code == 200
    pn_data = resp_pn.json()
    assert "અશોકભાઈ આર. પટેલ" in pn_data.get("ADVOCATE_NAME", "")

    # Sale Deed
    resp_sd = client.get("/api/demo-datasets/sale_deed_demo")
    assert resp_sd.status_code == 200
    sd_data = resp_sd.json()
    assert len(sd_data.keys()) > 0


def test_gpa_preview_rendering_with_demo_data_has_no_missing_placeholders():
    """
    Verify that rendering GPA with its demo dataset produces NO VAR_MISSING placeholders in preview mode.
    """
    resp_demo = client.get("/api/demo-datasets/tpl_dc0461a5_demo")
    assert resp_demo.status_code == 200
    demo_data = resp_demo.json()

    resp_gen = client.post(
        "/api/documents/generate?format=docx&preview=true",
        json={
            "template_id": "tpl_dc0461a5",
            "data": demo_data,
            "format": "docx",
            "preview": True,
        },
    )
    assert resp_gen.status_code == 200
    docx_bytes = resp_gen.content

    # Inspect XML for VAR_MISSING
    z = zipfile.ZipFile(io.BytesIO(docx_bytes))
    xml_content = z.read("word/document.xml").decode("utf-8")
    root = ET.fromstring(xml_content)
    texts = [elem.text for elem in root.iter() if elem.text]
    full_text = "".join(texts)

    assert "VAR_MISSING" not in full_text
    assert "VAR_START:PRINCIPALS.0.name" in full_text
    assert "VAR_START:PROPERTIES.0.village_taluka" in full_text
