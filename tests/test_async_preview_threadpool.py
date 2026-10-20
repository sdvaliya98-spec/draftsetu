import asyncio
import io
import time
from unittest.mock import patch
import pytest
import docx
from docx import Document
from httpx import AsyncClient, ASGITransport

from backend.main import app
from backend import database, models
from backend.services.auth_service import get_password_hash, create_access_token


@pytest.fixture
def auth_headers():
    db = database.SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.username == "test_threadpool_user").first()
        if not user:
            user = models.User(
                username="test_threadpool_user",
                full_name="Threadpool Test User",
                email="threadpool@test.local",
                password_hash=get_password_hash("TestPass123!"),
                is_active=True
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        token = create_access_token({"sub": user.username})
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


@pytest.mark.asyncio
async def test_preview_response_structure_and_content(auth_headers):
    """
    Verifies that running render_docx_template in threadpool produces
    the exact same response structure, headers, and valid docx content.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "template_id": "tpl_825d4845",
            "format": "docx",
            "preview": True,
            "data": {
                "DISTRICT": "અમદાવાદ",
                "TALUKA": "દસ્ક્રોઈ",
                "VILLAGE": "બોપલ",
                "SURVEY_NO": "456/B",
                "SALE_AMOUNT": "75,00,000"
            }
        }
        resp = await client.post(
            "/api/documents/generate?format=docx&preview=true",
            json=payload,
            headers=auth_headers
        )

        assert resp.status_code == 200
        assert "application/vnd.openxmlformats-officedocument.wordprocessingml.document" in resp.headers["content-type"]
        assert "x-tracking-id" in resp.headers
        assert len(resp.content) > 1000

        # Verify output DOCX package validity
        doc = Document(io.BytesIO(resp.content))
        full_text = "\n".join(p.text for p in doc.paragraphs)
        assert len(full_text) > 0


@pytest.mark.asyncio
async def test_slow_render_does_not_block_lightweight_async_request(auth_headers):
    """
    Simulates a slow rendering operation (e.g. 1.0s) and verifies that a concurrent
    lightweight async request finishes within milliseconds rather than waiting
    for the slow render. This proves the asyncio event loop remains non-blocking.
    """
    from backend.routers import documents as docs_router

    original_render = docs_router.render_docx_template

    def slow_render(*args, **kwargs):
        time.sleep(1.0)
        return original_render(*args, **kwargs)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with patch.object(docs_router, "render_docx_template", side_effect=slow_render):
            payload = {
                "template_id": "tpl_825d4845",
                "format": "docx",
                "preview": True,
                "data": {"DISTRICT": "અમદાવાદ"}
            }

            async def call_preview():
                t0 = time.perf_counter()
                r = await client.post(
                    "/api/documents/generate?format=docx&preview=true",
                    json=payload,
                    headers=auth_headers
                )
                return "preview", r.status_code, (time.perf_counter() - t0)

            async def call_lightweight():
                # Allow the preview request to start first
                await asyncio.sleep(0.1)
                t0 = time.perf_counter()
                r = await client.get("/docs")
                return "lightweight", r.status_code, (time.perf_counter() - t0)

            results = await asyncio.gather(call_preview(), call_lightweight())
            res_dict = {item[0]: (item[1], item[2]) for item in results}

            preview_status, preview_dur = res_dict["preview"]
            light_status, light_dur = res_dict["lightweight"]

            assert preview_status == 200
            assert light_status == 200
            assert preview_dur >= 1.0

            # CRITICAL ASSERTION: The lightweight async request should finish in < 0.4s,
            # even though the render took >= 1.0s. If event loop was blocked, light_dur would be >= 0.9s!
            assert light_dur < 0.4, f"Event loop was blocked! Lightweight request took {light_dur:.3f}s"


@pytest.mark.asyncio
async def test_error_handling_and_validation_preserved(auth_headers):
    """
    Verifies that error handling (404 for missing template, 400 for required field failure
    in finalized generation) remains completely intact.
    """
    db = database.SessionLocal()
    test_tpl_id = f"tpl_val_{int(time.time())}"
    try:
        # Create a test template with a required field
        tpl = models.DBTemplate(
            template_id=test_tpl_id,
            name="Validation Test Template",
            file_path="512adca4975c4d4f98b242e8563a3b5a.docx",
            is_active=True,
            fields_json='{"REQUIRED_FIELD": {"label": "Req", "required": true}}',
            field_order_json='["REQUIRED_FIELD"]'
        )
        db.add(tpl)
        db.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Non-existent template -> 404
            resp_404 = await client.post(
                "/api/documents/generate",
                json={"template_id": "non_existent_template_9999", "format": "docx", "preview": True, "data": {}},
                headers=auth_headers
            )
            assert resp_404.status_code == 404

            # 2. Final generation (preview=False) with empty data on template with required field -> 400
            resp_400 = await client.post(
                "/api/documents/generate",
                json={"template_id": test_tpl_id, "format": "docx", "preview": False, "data": {}},
                headers=auth_headers
            )
            assert resp_400.status_code == 400
            assert "Required field 'REQUIRED_FIELD' is missing" in resp_400.json()["detail"]

            # 3. Preview mode (preview=True) with empty data does NOT raise 400; it succeeds with 200
            resp_preview = await client.post(
                "/api/documents/generate",
                json={"template_id": test_tpl_id, "format": "docx", "preview": True, "data": {}},
                headers=auth_headers
            )
            assert resp_preview.status_code == 200
    finally:
        # Clean up test template
        db.query(models.DBTemplate).filter(models.DBTemplate.template_id == test_tpl_id).delete()
        db.commit()
        db.close()
