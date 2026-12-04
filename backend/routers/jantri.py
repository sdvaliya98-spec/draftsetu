"""
DraftSetu — Jantri Router (Customer & Admin APIs)
==================================================
Provides high-performance endpoints for:
1. Customer Jantri Lookup & PDF Viewing (Help Center integration).
2. Admin Jantri Management (Upload, Async Scanning, Validation, Review, Approval, Publishing).
"""

import os
import io
import json
import hashlib
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from pypdf import PdfReader

from fastapi import (
    APIRouter, Depends, HTTPException, Query, UploadFile, File, Form, status, Request
)
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, and_, distinct

from backend import models, database
from backend.routers.auth import get_admin_user
from backend.services.auth_service import get_jantri_publisher_user
from backend.services.jantri_scanner import (
    start_async_jantri_scan,
    generate_village_pdf_slice,
    resolve_or_create_village,
    get_resumable_start_page,
    clear_document_scan_checkpoints,
)

logger = logging.getLogger("backend.jantri")

router = APIRouter(prefix="/jantri", tags=["jantri"])
admin_router = APIRouter(prefix="/admin/jantri", tags=["admin-jantri"])

# Directory constants
STORAGE_DIR = os.path.join("backend", "uploads", "jantri_storage")
SLICES_DIR = os.path.join("backend", "uploads", "jantri_slices")
MAX_UPLOAD_SIZE_BYTES = 500 * 1024 * 1024  # 500 MB maximum upload limit
os.makedirs(STORAGE_DIR, exist_ok=True)
os.makedirs(SLICES_DIR, exist_ok=True)


def check_is_admin_request(request: Request, token: Optional[str] = None, db: Session = None) -> bool:
    """Helper to verify if an incoming HTTP request is authenticated as an active admin."""
    auth_token = token
    if not auth_token:
        auth_header = request.headers.get("Authorization") or request.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            auth_token = auth_header.split(" ")[1]
    if not auth_token:
        auth_token = request.cookies.get("access_token")
    if not auth_token or not db:
        return False
    try:
        from backend.services.auth_service import SECRET_KEY, ALGORITHM
        import jwt
        payload = jwt.decode(auth_token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if not username:
            return False
        user = db.query(models.User).filter_by(username=username).first()
        return bool(user and user.is_admin and user.is_active)
    except Exception as e:
        logger.warning(f"check_is_admin_request check failed: {e}")
        return False


def record_jantri_audit_log(
    db: Session,
    mapping_id: Optional[int],
    document_id: Optional[int],
    action: str,
    performed_by: str,
    details: Optional[str] = None,
    performed_by_id: Optional[int] = None,
    performed_by_role: Optional[str] = None,
    previous_state: Optional[str] = None,
    new_state: Optional[str] = None,
):
    """Utility to record an immutable audit log entry for any review, edit, approval, or publication action."""
    try:
        audit = models.JantriAuditLog(
            mapping_id=mapping_id,
            document_id=document_id,
            action=action,
            performed_by=performed_by,
            performed_by_id=performed_by_id,
            performed_by_role=performed_by_role,
            details=details,
            previous_state=previous_state,
            new_state=new_state,
            created_at=datetime.now(timezone.utc)
        )
        db.add(audit)

        # Also mirror into system ActivityLog for unified tracking
        try:
            activity = models.ActivityLog(
                username=performed_by,
                action=f"JANTRI_{action}",
                entity_type="JANTRI_MAPPING",
                entity_id=str(mapping_id) if mapping_id else str(document_id),
                timestamp=datetime.now(timezone.utc),
                template_name=details[:250] if details else action
            )
            db.add(activity)
        except Exception:
            pass
    except Exception as ex:
        logger.warning(f"Failed to record Jantri audit log: {ex}")


# ─────────────────────────────────────────────────────────────────────────────
# 1. CUSTOMER PUBLIC APIS (Help Center -> Jantri)
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/area-types")
def get_jantri_area_types(
    district_id: Optional[int] = Query(None),
    db: Session = Depends(database.get_db)
):
    """
    Returns available Jantri Area Types (Rural, Nagarpalika, Corporation/Authority)
    with indicators on whether live published documents exist.
    """
    query = db.query(
        models.JantriVillageMapping.area_type,
        func.count(models.JantriVillageMapping.id)
    ).filter(models.JantriVillageMapping.is_published == True)

    if district_id:
        query = query.filter(models.JantriVillageMapping.district_id == district_id)

    counts = dict(query.group_by(models.JantriVillageMapping.area_type).all())

    return [
        {
            "code": "RURAL",
            "name_gu": "ગ્રામ્ય (Rural)",
            "name_en": "Rural Area",
            "has_published_data": counts.get("RURAL", 0) > 0,
            "published_count": counts.get("RURAL", 0)
        },
        {
            "code": "NAGARPALIKA",
            "name_gu": "નગરપાલિકા (Nagarpalika)",
            "name_en": "Nagarpalika / Municipality",
            "has_published_data": counts.get("NAGARPALIKA", 0) > 0,
            "published_count": counts.get("NAGARPALIKA", 0)
        },
        {
            "code": "CORPORATION",
            "name_gu": "મહાનગરપાલિકા / સત્તામંડળ (Corporation / Authority)",
            "name_en": "Municipal Corporation / Authority",
            "has_published_data": counts.get("CORPORATION", 0) > 0,
            "published_count": counts.get("CORPORATION", 0)
        }
    ]


@router.get("/local-bodies")
def get_jantri_local_bodies(
    district_id: int = Query(...),
    area_type: Optional[str] = Query(None),
    published_only: bool = Query(False),
    db: Session = Depends(database.get_db)
):
    """
    Returns distinct Local Bodies / Authorities (e.g. AMC, AUDA, Barwala Nagarpalika) for a given district.
    When published_only=True, enforces district availability flags and excludes soft-deleted/inactive masters.
    """
    from backend.services import jantri_master

    dist = db.query(models.JantriDistrict).filter(
        models.JantriDistrict.id == district_id,
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False,
    ).first()
    if not dist:
        return []

    query = db.query(
        models.JantriVillageMapping.local_body,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
        models.JantriVillageMapping.village_id,
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).outerjoin(
        models.JantriVillage, models.JantriVillageMapping.village_id == models.JantriVillage.id
    ).filter(
        models.JantriVillageMapping.district_id == district_id,
        models.JantriVillageMapping.local_body != None,
        models.JantriVillageMapping.local_body != "",
    )

    if area_type and area_type != "ALL":
        query = query.filter(models.JantriVillageMapping.area_type == area_type)
    if published_only:
        query = query.filter(
            models.JantriVillageMapping.is_published == True,
            or_(
                models.JantriVillageMapping.village_id == None,
                and_(
                    models.JantriVillage.is_active == True,
                    models.JantriVillage.is_deleted == False,
                ),
            ),
        )

    counts: Dict[str, int] = {}
    for lb_name, row_at, cat_code, _vil_id in query.all():
        if not lb_name:
            continue
        if published_only and not jantri_master.is_category_enabled_for_district(
            db, district_id, row_at or "RURAL", cat_code
        ):
            continue
        counts[lb_name] = counts.get(lb_name, 0) + 1

    return [
        {"local_body": name, "count": counts[name]}
        for name in sorted(counts.keys())
    ]


def _usable_published_mappings_for_district(db: Session, district_id: int):
    """Return published mappings for a district whose linked masters (if any) are active and not soft-deleted."""
    rows = db.query(
        models.JantriVillageMapping,
        models.JantriCategory.code,
    ).join(
        models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).outerjoin(
        models.JantriTaluka, models.JantriVillageMapping.taluka_id == models.JantriTaluka.id
    ).outerjoin(
        models.JantriVillage, models.JantriVillageMapping.village_id == models.JantriVillage.id
    ).filter(
        models.JantriVillageMapping.district_id == district_id,
        models.JantriVillageMapping.is_published == True,
        or_(
            models.JantriVillageMapping.taluka_id == None,
            and_(
                models.JantriTaluka.is_active == True,
                models.JantriTaluka.is_deleted == False,
            ),
        ),
        or_(
            models.JantriVillageMapping.village_id == None,
            and_(
                models.JantriVillage.is_active == True,
                models.JantriVillage.is_deleted == False,
            ),
        ),
    ).all()
    return rows


@router.get("/district-availability")
def get_district_availability_summary(
    district_id: int = Query(...),
    db: Session = Depends(database.get_db),
):
    """
    Dynamically returns customer-visible Jantri availability for a District across:
    - Rural (Agriculture, Non-Agriculture)
    - Nagarpalika (with exact local body names)
    - Corporation / Authority (with exact local body names)
    """
    from backend.services import jantri_master

    dist = db.query(models.JantriDistrict).filter(
        models.JantriDistrict.id == district_id,
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False,
    ).first()
    if not dist:
        raise HTTPException(status_code=404, detail="District not found or inactive.")

    rows = _usable_published_mappings_for_district(db, district_id)

    rural_agri_count = 0
    rural_na_count = 0
    np_count = 0
    corp_count = 0
    np_bodies: Dict[str, int] = {}
    corp_bodies: Dict[str, int] = {}

    for m, cat_code in rows:
        at = (m.area_type or "RURAL").upper()
        cc = (cat_code or "").upper()
        if not jantri_master.is_category_enabled_for_district(db, district_id, at, cc or None):
            continue
        if at == "RURAL":
            if cc == "AGRICULTURE":
                rural_agri_count += 1
            elif cc == "NON_AGRICULTURE":
                rural_na_count += 1
        elif at == "NAGARPALIKA":
            np_count += 1
            if m.local_body:
                np_bodies[m.local_body] = np_bodies.get(m.local_body, 0) + 1
        elif at == "CORPORATION":
            corp_count += 1
            if m.local_body:
                corp_bodies[m.local_body] = corp_bodies.get(m.local_body, 0) + 1

    agri_enabled = jantri_master.is_category_enabled_for_district(db, district_id, "RURAL", "AGRICULTURE")
    na_enabled = jantri_master.is_category_enabled_for_district(db, district_id, "RURAL", "NON_AGRICULTURE")
    np_combined_enabled = jantri_master.is_category_enabled_for_district(db, district_id, "NAGARPALIKA", "COMBINED")
    np_na_enabled = jantri_master.is_category_enabled_for_district(db, district_id, "NAGARPALIKA", "NON_AGRICULTURE")
    np_enabled = bool(np_combined_enabled or (np_na_enabled and np_count > 0))
    corp_enabled = jantri_master.is_category_enabled_for_district(db, district_id, "CORPORATION", "URBAN_RATES")

    agri_avail = bool(agri_enabled and rural_agri_count > 0)
    na_avail = bool(na_enabled and rural_na_count > 0)
    np_avail = bool(np_enabled and np_count > 0 and len(np_bodies) > 0)
    corp_avail = bool(corp_enabled and corp_count > 0 and len(corp_bodies) > 0)

    return {
        "district_id": dist.id,
        "name_gu": dist.name_gu,
        "name_en": dist.name_en or dist.name_gu,
        "rural": {
            "is_available": bool(agri_avail or na_avail),
            "agriculture": {
                "is_enabled": agri_enabled,
                "published_count": rural_agri_count,
                "is_available": agri_avail,
            },
            "non_agriculture": {
                "is_enabled": na_enabled,
                "published_count": rural_na_count,
                "is_available": na_avail,
            },
        },
        "nagarpalika": {
            "is_enabled": np_enabled,
            "published_count": np_count if np_avail else 0,
            "is_available": np_avail,
            "local_bodies": [
                {"local_body": name, "count": np_bodies[name]}
                for name in sorted(np_bodies.keys())
            ] if np_avail else [],
        },
        "corporation": {
            "is_enabled": corp_enabled,
            "published_count": corp_count if corp_avail else 0,
            "is_available": corp_avail,
            "local_bodies": [
                {"local_body": name, "count": corp_bodies[name]}
                for name in sorted(corp_bodies.keys())
            ] if corp_avail else [],
        },
    }


@router.get("/local-body-areas")
def get_local_body_areas(
    district_id: int = Query(...),
    area_type: str = Query(...),
    local_body: Optional[str] = Query(None),
    db: Session = Depends(database.get_db),
):
    """
    Returns published Area / Ward / TP Scheme entries for a District + Local Body
    (used by Nagarpalika and Corporation/Authority flows without requiring Taluka).
    """
    from backend.services import jantri_master

    dist = db.query(models.JantriDistrict).filter(
        models.JantriDistrict.id == district_id,
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False,
    ).first()
    if not dist:
        return []

    q = db.query(
        models.JantriVillageMapping,
        models.JantriVillage,
        models.JantriCategory.code,
    ).join(
        models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
    ).outerjoin(
        models.JantriVillage, models.JantriVillageMapping.village_id == models.JantriVillage.id
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).filter(
        models.JantriVillageMapping.district_id == district_id,
        models.JantriVillageMapping.area_type == area_type,
        models.JantriVillageMapping.is_published == True,
        or_(
            models.JantriVillageMapping.village_id == None,
            and_(
                models.JantriVillage.is_active == True,
                models.JantriVillage.is_deleted == False,
            ),
        ),
    )

    if local_body:
        q = q.filter(models.JantriVillageMapping.local_body == local_body)

    res = []
    for m, vil, cat_code in q.all():
        if not jantri_master.is_category_enabled_for_district(db, district_id, area_type, cat_code):
            continue
        base_gu = vil.name_gu if vil else (m.raw_village_name or "")
        base_en = (vil.name_en or vil.name_gu) if vil else (m.raw_village_name or "")
        label_gu = f"{base_gu} ({m.tp_scheme})" if m.tp_scheme else base_gu
        label_en = f"{base_en} ({m.tp_scheme})" if m.tp_scheme else base_en
        res.append({
            "id": vil.id if vil else -m.id,
            "mapping_id": m.id,
            "district_id": m.district_id,
            "local_body": m.local_body,
            "name_gu": label_gu,
            "name_en": label_en,
            "tp_scheme": m.tp_scheme,
            "category_code": cat_code,
            "has_published_data": True,
        })

    res.sort(key=lambda item: (item["name_en"] or item["name_gu"] or "", item["mapping_id"]))
    return res


@router.get("/districts")
def get_jantri_districts(
    area_type: Optional[str] = Query(None),
    category_code: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None),
    all_districts: Optional[bool] = Query(None, alias="all"),
    published_only: Optional[bool] = Query(None),
    db: Session = Depends(database.get_db)
):
    """
    Returns Gujarat districts with published Jantri availability.
    By default (and whenever published_only=True or all!=true), returns ONLY distinct active
    districts having at least one approved, published, category-enabled mapping on a COMPLETED
    document matching area_type and (when specified) category_code / category_id.
    Only explicit ?all=true (without published_only=true) returns all master districts for admin metadata.
    """
    from backend.services import jantri_master

    show_all = bool(all_districts is True and published_only is not True)
    only_published = not show_all

    pub_filters = [
        models.JantriVillageMapping.is_published == True,
        models.JantriVillageMapping.approval_status == "Approved",
        models.JantriDocument.scan_status == "COMPLETED",
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False,
        or_(
            models.JantriVillageMapping.taluka_id == None,
            and_(
                models.JantriTaluka.is_active == True,
                models.JantriTaluka.is_deleted == False,
                models.JantriTaluka.district_id == models.JantriVillageMapping.district_id,
            ),
        ),
        or_(
            models.JantriVillageMapping.village_id == None,
            and_(
                models.JantriVillage.is_active == True,
                models.JantriVillage.is_deleted == False,
            ),
        ),
    ]
    if area_type and area_type.upper() != "ALL":
        pub_filters.append(models.JantriVillageMapping.area_type == area_type.upper())
    if category_code and category_code.strip().upper() != "ALL":
        pub_filters.append(func.upper(models.JantriCategory.code) == category_code.strip().upper())
    if category_id is not None:
        pub_filters.append(models.JantriVillageMapping.category_id == category_id)

    rows = db.query(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
        func.count(models.JantriVillageMapping.id),
    ).join(
        models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
    ).join(
        models.JantriDistrict, models.JantriVillageMapping.district_id == models.JantriDistrict.id
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).outerjoin(
        models.JantriTaluka, models.JantriVillageMapping.taluka_id == models.JantriTaluka.id
    ).outerjoin(
        models.JantriVillage, models.JantriVillageMapping.village_id == models.JantriVillage.id
    ).filter(*pub_filters).group_by(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
    ).all()

    published_counts: Dict[int, int] = {}
    for d_id, row_at, cat_code, cnt in rows:
        if not d_id:
            continue
        if not jantri_master.is_category_enabled_for_district(db, d_id, row_at or "RURAL", cat_code):
            continue
        published_counts[d_id] = published_counts.get(d_id, 0) + cnt

    query = db.query(models.JantriDistrict).filter(
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False
    ).distinct().order_by(models.JantriDistrict.name_gu, models.JantriDistrict.id)

    if only_published:
        published_ids = [did for did, cnt in published_counts.items() if cnt > 0]
        if not published_ids:
            return []
        query = query.filter(models.JantriDistrict.id.in_(published_ids))

    districts = query.all()
    seen_ids = set()
    result = []
    for d in districts:
        if d.id in seen_ids:
            continue
        seen_ids.add(d.id)
        cnt = published_counts.get(d.id, 0)
        if only_published and cnt <= 0:
            continue
        result.append({
            "id": d.id,
            "name_gu": d.name_gu,
            "name_en": d.name_en or d.name_gu,
            "code": d.code,
            "has_published_data": cnt > 0,
            "published_villages_count": cnt,
        })
    return result


@router.get("/talukas")
def get_jantri_talukas(
    district_id: int = Query(...),
    area_type: Optional[str] = Query(None),
    category_code: Optional[str] = Query(None),
    all_talukas: bool = Query(True, alias="all"),
    published_only: bool = Query(False),
    db: Session = Depends(database.get_db)
):
    """
    Returns talukas belonging strictly to district_id with published document indicators.
    Also returns distinct raw PDF talukas for published mappings without master taluka_id.
    """
    from backend.services import jantri_master
    import re

    filter_args = [
        models.JantriVillageMapping.district_id == district_id,
        models.JantriVillageMapping.is_published == True,
        models.JantriVillageMapping.approval_status == "Approved",
        models.JantriDocument.scan_status == "COMPLETED",
    ]
    if area_type and area_type != "ALL":
        filter_args.append(models.JantriVillageMapping.area_type == area_type)
    if category_code and category_code.strip().upper() != "ALL":
        filter_args.append(func.upper(models.JantriCategory.code) == category_code.strip().upper())

    rows = db.query(
        models.JantriVillageMapping.taluka_id,
        models.JantriVillageMapping.raw_taluka_name,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
        func.count(models.JantriVillageMapping.id),
    ).join(
        models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).filter(*filter_args).group_by(
        models.JantriVillageMapping.taluka_id,
        models.JantriVillageMapping.raw_taluka_name,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
    ).all()

    published_counts: Dict[int, int] = {}
    raw_talukas: Dict[str, dict] = {}

    for t_id, raw_tal, row_at, cat_code, cnt in rows:
        if not jantri_master.is_category_enabled_for_district(db, district_id, row_at or "RURAL", cat_code):
            continue
        if t_id:
            published_counts[t_id] = published_counts.get(t_id, 0) + cnt
        elif raw_tal and raw_tal.strip():
            raw_clean = raw_tal.strip()
            norm_key = re.sub(r'\s+', ' ', raw_clean).upper()
            if norm_key not in raw_talukas:
                raw_talukas[norm_key] = {
                    "id": f"raw:{raw_clean}",
                    "district_id": district_id,
                    "name_gu": raw_clean,
                    "name_en": raw_clean,
                    "has_published_data": True,
                    "published_villages_count": 0,
                }
            raw_talukas[norm_key]["published_villages_count"] += cnt

    query = db.query(models.JantriTaluka).join(
        models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
    ).filter(
        models.JantriTaluka.district_id == district_id,
        models.JantriTaluka.is_active == True,
        models.JantriTaluka.is_deleted == False,
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False,
    )
    if published_only or not all_talukas:
        query = query.filter(models.JantriTaluka.id.in_(list(published_counts.keys())))

    talukas = query.order_by(models.JantriTaluka.name_gu).all()

    res = [
        {
            "id": t.id,
            "district_id": t.district_id,
            "name_gu": t.name_gu,
            "name_en": t.name_en or t.name_gu,
            "has_published_data": bool(t.id in published_counts and published_counts[t.id] > 0),
            "published_villages_count": published_counts.get(t.id, 0)
        }
        for t in talukas
    ]

    for raw_item in raw_talukas.values():
        res.append(raw_item)

    return res


@router.get("/villages")
def get_jantri_villages(
    taluka_id: str = Query(...),
    district_id: Optional[int] = Query(None),
    area_type: Optional[str] = Query(None),
    category_code: Optional[str] = Query(None),
    all_villages: bool = Query(False, alias="all"),
    db: Session = Depends(database.get_db)
):
    """
    Returns villages for a specific taluka (validating district_id -> taluka_id if district_id is given).
    Supports numeric master taluka_id or 'raw:<raw_taluka_name>' for PDF-first discovery.
    If all_villages=False, returns only villages with published Jantri documents.
    Also includes unlinked published mappings (such as Corporation TP Schemes or Localities).
    """
    from backend.services import jantri_master
    import re

    is_raw_taluka = str(taluka_id).startswith("raw:")

    if is_raw_taluka:
        raw_taluka_name = str(taluka_id)[4:].strip()
        filter_args = [
            models.JantriVillageMapping.is_published == True,
            models.JantriVillageMapping.approval_status == "Approved",
            models.JantriDocument.scan_status == "COMPLETED",
            func.upper(func.trim(models.JantriVillageMapping.raw_taluka_name)) == raw_taluka_name.upper(),
        ]
        if district_id is not None:
            filter_args.append(models.JantriVillageMapping.district_id == district_id)
        if area_type and area_type != "ALL":
            filter_args.append(models.JantriVillageMapping.area_type == area_type)
        if category_code and category_code.strip().upper() != "ALL":
            filter_args.append(func.upper(models.JantriCategory.code) == category_code.strip().upper())

        rows = db.query(
            models.JantriVillageMapping,
            models.JantriCategory.code,
        ).join(
            models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
        ).outerjoin(
            models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
        ).filter(*filter_args).all()

        raw_villages: Dict[str, dict] = {}
        for m, cat_code in rows:
            if district_id and not jantri_master.is_category_enabled_for_district(
                db, district_id, m.area_type or "RURAL", cat_code
            ):
                continue

            raw_vil = (m.raw_village_name or "").strip()
            if not raw_vil:
                continue

            norm_vil_key = re.sub(r'\s+', ' ', raw_vil).upper()
            if norm_vil_key not in raw_villages:
                raw_villages[norm_vil_key] = {
                    "id": f"raw:{raw_vil}",
                    "taluka_id": taluka_id,
                    "name_gu": raw_vil,
                    "name_en": raw_vil,
                    "has_published_data": True,
                }

        res = list(raw_villages.values())
        res.sort(key=lambda item: item["name_gu"] or "")
        return res

    # Numeric master taluka ID path
    numeric_taluka_id = int(taluka_id)
    if district_id is not None:
        tal_ok = db.query(models.JantriTaluka).filter(
            models.JantriTaluka.id == numeric_taluka_id,
            models.JantriTaluka.district_id == district_id,
            models.JantriTaluka.is_active == True,
            models.JantriTaluka.is_deleted == False,
        ).first()
        if not tal_ok:
            return []

    filter_args = [
        models.JantriVillageMapping.taluka_id == numeric_taluka_id,
        models.JantriVillageMapping.is_published == True
    ]
    if district_id is not None:
        filter_args.append(models.JantriVillageMapping.district_id == district_id)
    if area_type and area_type != "ALL":
        filter_args.append(models.JantriVillageMapping.area_type == area_type)

    vil_q = db.query(distinct(models.JantriVillageMapping.village_id)).join(
        models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).filter(
        *filter_args,
        models.JantriVillageMapping.approval_status == "Approved",
        models.JantriDocument.scan_status == "COMPLETED",
    )
    if category_code and category_code.strip().upper() != "ALL":
        vil_q = vil_q.filter(func.upper(models.JantriCategory.code) == category_code.strip().upper())

    published_vil_ids = [
        v[0] for v in vil_q.all() if v[0]
    ]

    query = db.query(models.JantriVillage).join(
        models.JantriTaluka, models.JantriVillage.taluka_id == models.JantriTaluka.id
    ).join(
        models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
    ).filter(
        models.JantriVillage.taluka_id == numeric_taluka_id,
        models.JantriVillage.is_active == True,
        models.JantriVillage.is_deleted == False,
        models.JantriTaluka.is_active == True,
        models.JantriTaluka.is_deleted == False,
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False,
    )

    if not all_villages:
        if not published_vil_ids:
            villages = []
        else:
            villages = query.filter(models.JantriVillage.id.in_(published_vil_ids)).order_by(models.JantriVillage.name_gu).all()
    else:
        villages = query.order_by(models.JantriVillage.name_gu).all()

    res = [
        {
            "id": v.id,
            "taluka_id": v.taluka_id,
            "name_gu": v.name_gu,
            "name_en": v.name_en or v.name_gu,
            "has_published_data": bool(v.id in published_vil_ids)
        }
        for v in villages
    ]

    # Include any published mappings that have no foreign village_id (e.g. TP Schemes), only if parent taluka & district are active and not deleted
    parent_ok = db.query(models.JantriTaluka).join(
        models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
    ).filter(
        models.JantriTaluka.id == numeric_taluka_id,
        models.JantriTaluka.is_active == True,
        models.JantriTaluka.is_deleted == False,
        models.JantriDistrict.is_active == True,
        models.JantriDistrict.is_deleted == False,
    ).first()

    unlinked_filters = [
        models.JantriVillageMapping.taluka_id == numeric_taluka_id,
        models.JantriVillageMapping.village_id == None,
        models.JantriVillageMapping.is_published == True
    ]
    if area_type and area_type != "ALL":
        unlinked_filters.append(models.JantriVillageMapping.area_type == area_type)

    unlinked_mappings = db.query(models.JantriVillageMapping).filter(*unlinked_filters).all() if parent_ok else []
    for um in unlinked_mappings:
        label = um.raw_village_name
        if um.tp_scheme:
            label = f"{label} ({um.tp_scheme})"
        res.append({
            "id": -um.id,
            "mapping_id": um.id,
            "taluka_id": um.taluka_id,
            "name_gu": label,
            "name_en": label,
            "tp_scheme": um.tp_scheme,
            "has_published_data": True
        })

    return res


@router.get("/categories")
def get_jantri_categories(
    district_id: Optional[int] = Query(None),
    taluka_id: Optional[str] = Query(None),
    village_id: Optional[str] = Query(None),
    area_type: Optional[str] = Query(None),
    db: Session = Depends(database.get_db)
):
    """
    Returns available Jantri Categories filtered by area_type and actual published availability.
    Only categories that are enabled for the district and have published mappings are marked is_available=True.
    """
    from backend.services import jantri_master
    categories = db.query(models.JantriCategory).all()
    res = []
    for cat in categories:
        # Filter categories relevant to area_type when specified
        if area_type == "RURAL" and cat.code not in ("AGRICULTURE", "NON_AGRICULTURE"):
            continue
        if area_type == "NAGARPALIKA" and cat.code not in ("COMBINED", "NON_AGRICULTURE"):
            continue
        if area_type == "CORPORATION" and cat.code != "URBAN_RATES":
            continue

        is_enabled = True
        if district_id and area_type:
            is_enabled = jantri_master.is_category_enabled_for_district(db, district_id, area_type, cat.code)

        pub_filters = [
            models.JantriVillageMapping.category_id == cat.id,
            models.JantriVillageMapping.is_published == True
        ]
        if area_type and area_type != "ALL":
            pub_filters.append(models.JantriVillageMapping.area_type == area_type)
        if district_id:
            pub_filters.append(models.JantriVillageMapping.district_id == district_id)
        if taluka_id:
            if isinstance(taluka_id, str) and taluka_id.startswith("raw:"):
                raw_t = taluka_id[4:].strip()
                pub_filters.append(func.upper(func.trim(models.JantriVillageMapping.raw_taluka_name)) == raw_t.upper())
            else:
                try:
                    pub_filters.append(models.JantriVillageMapping.taluka_id == int(taluka_id))
                except ValueError:
                    pub_filters.append(func.upper(func.trim(models.JantriVillageMapping.raw_taluka_name)) == str(taluka_id).strip().upper())
        if village_id:
            if isinstance(village_id, str) and village_id.startswith("raw:"):
                raw_v = village_id[4:].strip()
                pub_filters.append(func.upper(func.trim(models.JantriVillageMapping.raw_village_name)) == raw_v.upper())
            else:
                try:
                    vil_int = int(village_id)
                    if vil_int < 0:
                        pub_filters.append(models.JantriVillageMapping.id == abs(vil_int))
                    else:
                        pub_filters.append(models.JantriVillageMapping.village_id == vil_int)
                except ValueError:
                    pub_filters.append(func.upper(func.trim(models.JantriVillageMapping.raw_village_name)) == str(village_id).strip().upper())

        pub_count = db.query(models.JantriVillageMapping).filter(*pub_filters).count()
        has_published = bool(is_enabled and pub_count > 0)

        # For NAGARPALIKA, hide NAGARPALIKA_NA unless explicitly enabled and published
        if area_type == "NAGARPALIKA" and cat.code == "NON_AGRICULTURE" and not has_published:
            continue

        res.append({
            "id": cat.id,
            "code": cat.code,
            "name_gu": cat.name_gu,
            "name_en": cat.name_en,
            "description": cat.description,
            "is_enabled": is_enabled,
            "published_count": pub_count,
            "is_available": has_published if (district_id or village_id) else True
        })
    return res


@router.get("/lookup")
def lookup_jantri_document(
    district_id: Optional[int] = Query(None),
    taluka_id: Optional[str] = Query(None),
    village_id: Optional[str] = Query(None),
    mapping_id: Optional[int] = Query(None),
    area_type: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None),
    category_code: Optional[str] = Query(None),
    db: Session = Depends(database.get_db)
):
    """
    Customer lookup for a specific Village / Area / Mapping and Jantri Category.
    Returns page mapping and streaming slice URL.
    """
    if mapping_id:
        m_filters = [
            models.JantriVillageMapping.id == mapping_id,
            models.JantriVillageMapping.is_published == True
        ]
        if area_type and area_type != "ALL":
            m_filters.append(models.JantriVillageMapping.area_type == area_type)
        mapping = db.query(models.JantriVillageMapping).filter(*m_filters).first()
        if not mapping:
            return {
                "found": False,
                "message": "પસંદ કરેલ જંત્રી દસ્તાવેજ ઉપલબ્ધ નથી અથવા અપ્રકાશિત છે.",
                "message_en": "Specified Jantri document is not available or unpublished."
            }
        cat_obj = mapping.category
    else:
        if not district_id or not taluka_id:
            raise HTTPException(status_code=400, detail="district_id and taluka_id are required.")

        # Enforce strict category resolution per Area Type
        cat_query = db.query(models.JantriCategory)
        effective_cat_code = category_code.upper() if category_code else None
        if area_type == "NAGARPALIKA":
            effective_cat_code = "COMBINED"
        elif area_type == "CORPORATION":
            effective_cat_code = "URBAN_RATES"

        if category_id and area_type not in ("NAGARPALIKA", "CORPORATION"):
            cat_obj = cat_query.filter_by(id=category_id).first()
        elif effective_cat_code:
            cat_obj = cat_query.filter_by(code=effective_cat_code).first()
        else:
            cat_obj = cat_query.filter_by(code="AGRICULTURE").first()

        filter_args = [
            models.JantriVillageMapping.district_id == district_id,
            models.JantriVillageMapping.is_published == True
        ]
        if taluka_id is not None:
            if isinstance(taluka_id, str) and taluka_id.startswith("raw:"):
                raw_t = taluka_id[4:].strip()
                filter_args.append(func.upper(func.trim(models.JantriVillageMapping.raw_taluka_name)) == raw_t.upper())
            else:
                try:
                    tal_int = int(taluka_id)
                    filter_args.append(models.JantriVillageMapping.taluka_id == tal_int)
                except ValueError:
                    filter_args.append(func.upper(func.trim(models.JantriVillageMapping.raw_taluka_name)) == str(taluka_id).strip().upper())

        if village_id is not None:
            if isinstance(village_id, str) and village_id.startswith("raw:"):
                raw_v = village_id[4:].strip()
                filter_args.append(func.upper(func.trim(models.JantriVillageMapping.raw_village_name)) == raw_v.upper())
            else:
                try:
                    vil_int = int(village_id)
                    if vil_int < 0:
                        # Synthetic ID for unlinked mapping: id = -mapping_id
                        filter_args.append(models.JantriVillageMapping.id == abs(vil_int))
                    else:
                        filter_args.append(models.JantriVillageMapping.village_id == vil_int)
                except ValueError:
                    filter_args.append(func.upper(func.trim(models.JantriVillageMapping.raw_village_name)) == str(village_id).strip().upper())

        if area_type and area_type != "ALL":
            filter_args.append(models.JantriVillageMapping.area_type == area_type)

        if cat_obj:
            mapping = db.query(models.JantriVillageMapping).filter(
                *filter_args,
                models.JantriVillageMapping.category_id == cat_obj.id
            ).first()
            # For NAGARPALIKA or CORPORATION, if a mapping is strictly in that area_type, allow matching even if category_id differs
            if not mapping and area_type in ("NAGARPALIKA", "CORPORATION"):
                mapping = db.query(models.JantriVillageMapping).filter(*filter_args).first()
        else:
            mapping = db.query(models.JantriVillageMapping).filter(*filter_args).first()

    if not mapping:
        # Check if mapping exists but is unpublished
        unpub_filter = [models.JantriVillageMapping.district_id == district_id]
        if area_type and area_type != "ALL":
            unpub_filter.append(models.JantriVillageMapping.area_type == area_type)
        if village_id is not None:
            if isinstance(village_id, str) and village_id.startswith("raw:"):
                raw_v = village_id[4:].strip()
                unpub_filter.append(func.upper(func.trim(models.JantriVillageMapping.raw_village_name)) == raw_v.upper())
            else:
                try:
                    vil_int = int(village_id)
                    if vil_int > 0:
                        unpub_filter.append(models.JantriVillageMapping.village_id == vil_int)
                except ValueError:
                    unpub_filter.append(func.upper(func.trim(models.JantriVillageMapping.raw_village_name)) == str(village_id).strip().upper())

        unpublished_mapping = db.query(models.JantriVillageMapping).filter(*unpub_filter).first()

        return {
            "found": False,
            "message": "પસંદ કરેલ ગામ માટે જંત્રી પીડીએફ હાલ ઉપલબ્ધ નથી અથવા વહીવટી મંજૂરી પ્રક્રિયામાં છે.",
            "message_en": "Jantri PDF is not yet available or is pending publication for this village.",
            "is_pending_review": bool(unpublished_mapping)
        }

    doc = mapping.document
    village = mapping.village
    taluka = mapping.taluka
    district = mapping.district
    cat_obj = mapping.category

    # Validate District -> Taluka -> Village hierarchy & active/non-deleted/processed status
    if not doc or doc.scan_status != "COMPLETED" or mapping.approval_status != "Approved":
        return {
            "found": False,
            "message": "પસંદ કરેલ જંત્રી દસ્તાવેજ હાલ ઉપલબ્ધ નથી.",
            "message_en": "Jantri document is not yet processed or approved.",
            "is_pending_review": True
        }
    if not district or not district.is_active or district.is_deleted:
        return {"found": False, "message": "પસંદ કરેલ જિલ્લો ઉપલબ્ધ નથી."}
    if taluka and (not taluka.is_active or taluka.is_deleted or taluka.district_id != district.id):
        return {"found": False, "message": "પસંદ કરેલ જિલ્લો અને તાલુકાનો સંબંધ માન્ય નથી."}
    if village and (not village.is_active or village.is_deleted or (taluka and village.taluka_id != taluka.id)):
        return {"found": False, "message": "પસંદ કરેલ તાલુકો અને ગામનો સંબંધ માન્ય નથી."}
    if district_id and district.id != district_id:
        return {"found": False, "message": "પસંદ કરેલ જિલ્લો મેચ થતો નથી."}
    if taluka_id and taluka and not str(taluka_id).startswith("raw:"):
        try:
            if taluka.id != int(taluka_id):
                return {"found": False, "message": "પસંદ કરેલ તાલુકો મેચ થતો નથી."}
        except ValueError:
            pass

    # Enforce District Availability flag on customer lookup
    from backend.services import jantri_master
    if district and not jantri_master.is_category_enabled_for_district(
        db, district.id, mapping.area_type or "RURAL", cat_obj.code if cat_obj else None
    ):
        return {
            "found": False,
            "message": "પસંદ કરેલ જિલ્લા/વિસ્તાર માટે આ જંત્રી કેટેગરી હાલ ઉપલબ્ધ નથી.",
            "message_en": "This Jantri category is currently disabled or unavailable for this district.",
            "is_pending_review": False
        }

    return {
        "found": True,
        "mapping_id": mapping.id,
        "document_id": doc.id,
        "file_name": doc.file_name,
        "document_title": doc.title,
        "document_total_pages": doc.total_pages,
        "district_id": district.id if district else None,
        "district_name_gu": district.name_gu if district else "",
        "district_name_en": district.name_en if district else "",
        "taluka_id": taluka.id if taluka else None,
        "taluka_name_gu": taluka.name_gu if taluka else mapping.raw_taluka_name,
        "taluka_name_en": taluka.name_en if taluka else mapping.raw_taluka_name,
        "village_id": village.id if village else None,
        "village_name_gu": village.name_gu if village else mapping.raw_village_name,
        "village_name_en": village.name_en if village else mapping.raw_village_name,
        "area_type": mapping.area_type or "RURAL",
        "local_body": mapping.local_body,
        "tp_scheme": mapping.tp_scheme,
        "fp_number": mapping.fp_number,
        "survey_numbers": mapping.survey_numbers,
        "rate_details": mapping.rate_details,
        "category_flags": mapping.category_flags,
        "category_id": cat_obj.id if cat_obj else None,
        "category_code": cat_obj.code if cat_obj else "",
        "category_name_gu": cat_obj.name_gu if cat_obj else "",
        "category_name_en": cat_obj.name_en if cat_obj else "",
        "pdf_start_page": mapping.pdf_start_page,
        "pdf_end_page": mapping.pdf_end_page,
        "total_village_pages": (mapping.pdf_end_page - mapping.pdf_start_page) + 1,
        "printed_page_number": mapping.printed_page_number,
        "pdf_slice_url": f"/api/jantri/pdf/slice/{mapping.id}",
        "full_pdf_url": f"/api/jantri/pdf/document/{doc.id}"
    }


@router.get("/pdf/slice/{mapping_id}")
def get_jantri_pdf_slice(
    mapping_id: int,
    request: Request,
    token: Optional[str] = Query(None),
    db: Session = Depends(database.get_db)
):
    """
    Streams the exact pages of the Jantri PDF belonging to the specified village mapping.
    Caches the extracted slice on disk so repeated requests are instantaneous.
    Unpublished mappings are strictly restricted to authenticated Admins.
    """
    mapping = db.query(models.JantriVillageMapping).filter_by(id=mapping_id).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Jantri mapping not found.")

    doc = mapping.document

    # Validate caller authorization and publication status BEFORE checking filesystem paths
    is_admin = check_is_admin_request(request, token, db)
    if not is_admin:
        if not mapping.is_published:
            raise HTTPException(
                status_code=403,
                detail="આ જંત્રી મેપિંગ હજુ સુધી પ્રસિદ્ધ થયેલ નથી. માત્ર એડમિન એક્સેસ માન્ય છે."
            )
        if mapping.approval_status != "Approved":
            raise HTTPException(
                status_code=403,
                detail="આ જંત્રી મેપિંગ મંજૂર થયેલ નથી."
            )
        if not doc or doc.scan_status != "COMPLETED":
            raise HTTPException(
                status_code=403,
                detail="દસ્તાવેજ પ્રક્રિયા પૂર્ણ થયેલ નથી."
            )
        # Check district category availability
        from backend.services import jantri_master
        cat_code = mapping.category.code if mapping.category else None
        if mapping.district_id and not jantri_master.is_category_enabled_for_district(
            db, mapping.district_id, mapping.area_type or "RURAL", cat_code
        ):
            raise HTTPException(
                status_code=403,
                detail="પસંદ કરેલ જિલ્લા/વિસ્તાર માટે આ જંત્રી કેટેગરી હાલ ઉપલબ્ધ નથી."
            )
        # For raw/unmapped rural mappings: raw_taluka_name and raw_village_name must be non-empty strings
        area_type = (mapping.area_type or "RURAL").upper()
        if area_type == "RURAL":
            is_raw_unmapped = (mapping.taluka_id is None or mapping.village_id is None)
            if is_raw_unmapped:
                if not mapping.raw_taluka_name or not mapping.raw_taluka_name.strip():
                    raise HTTPException(status_code=400, detail="Rural mapping missing taluka name.")
                if not mapping.raw_village_name or not mapping.raw_village_name.strip():
                    raise HTTPException(status_code=400, detail="Rural mapping missing village name.")

    if not doc or not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="Original Jantri PDF document file not found on server.")

    # Page slice bounds validation
    total_pages = doc.total_pages or 0
    start_page = mapping.pdf_start_page
    end_page = mapping.pdf_end_page
    if start_page is None or end_page is None or start_page < 1 or end_page < start_page:
        raise HTTPException(status_code=400, detail="Invalid page range for mapping.")
    if total_pages > 0 and end_page > total_pages:
        raise HTTPException(status_code=400, detail="Page range exceeds document total pages.")

    # Slice cache path: backend/uploads/jantri_slices/slice_{mapping_id}_{start}_{end}.pdf
    slice_filename = f"slice_{mapping.id}_{mapping.pdf_start_page}_{mapping.pdf_end_page}.pdf"
    slice_path = os.path.join(SLICES_DIR, slice_filename)

    if not os.path.exists(slice_path):
        try:
            generate_village_pdf_slice(
                doc.file_path,
                mapping.pdf_start_page,
                mapping.pdf_end_page,
                slice_path
            )
        except Exception as e:
            logger.error(f"Error slicing PDF for mapping {mapping_id}: {e}")
            raise HTTPException(status_code=500, detail="Failed to slice village pages from document.")

    import urllib.parse
    safe_ascii_name = f"Jantri_Mapping_{mapping.id}_{mapping.pdf_start_page}_{mapping.pdf_end_page}.pdf"
    vil_name = mapping.raw_village_name or (mapping.village.name_gu if mapping.village else "")
    tal_name = mapping.raw_taluka_name or (mapping.taluka.name_gu if mapping.taluka else "")
    utf8_slug = f"Jantri_{vil_name}_{tal_name}".strip("_")
    encoded_utf8_name = urllib.parse.quote(f"{utf8_slug}.pdf") if utf8_slug else safe_ascii_name
    disposition_header = f"inline; filename=\"{safe_ascii_name}\"; filename*=UTF-8''{encoded_utf8_name}"

    return FileResponse(
        slice_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": disposition_header
        }
    )


@router.get("/pdf/document/{document_id}")
def get_jantri_full_pdf(
    document_id: int,
    request: Request,
    token: Optional[str] = Query(None),
    db: Session = Depends(database.get_db)
):
    """
    Streams the complete uploaded Jantri PDF document.
    Unpublished documents are strictly restricted to authenticated Admins.
    """
    doc = db.query(models.JantriDocument).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Jantri document not found.")

    if not doc.is_published:
        if not check_is_admin_request(request, token, db):
            raise HTTPException(
                status_code=403,
                detail="આ જંત્રી દસ્તાવેજ હજુ સુધી પ્રસિદ્ધ થયેલ નથી. માત્ર એડમિન એક્સેસ માન્ય છે."
            )

    if not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="Jantri document file not found on server.")

    import urllib.parse
    safe_ascii_doc_name = f"Jantri_Doc_{doc.id}.pdf"
    encoded_utf8_doc_name = urllib.parse.quote(doc.file_name or safe_ascii_doc_name)
    disposition_doc_header = f"inline; filename=\"{safe_ascii_doc_name}\"; filename*=UTF-8''{encoded_utf8_doc_name}"

    return FileResponse(
        doc.file_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": disposition_doc_header
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
# 2. ADMIN APIS (Upload, Auto-Scan, Validation, Review, Publish)
# ─────────────────────────────────────────────────────────────────────────────

@admin_router.post("/upload")
async def admin_upload_jantri_pdf(
    file: UploadFile = File(...),
    district_id: Optional[int] = Form(None),
    area_type: str = Form("RURAL"),
    local_body: Optional[str] = Form(None),
    source_ref: Optional[str] = Form(None),
    category_id: Optional[int] = Form(None),
    title: Optional[str] = Form(None),
    auto_scan: bool = Form(True),
    force_duplicate: bool = Form(False),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Upload a Jantri PDF (supports Rural, Nagarpalika, and Municipal Corporation / Authority documents).
    Computes hash, checks for duplicate upload, stores securely in backend/uploads/jantri_storage/,
    and optionally starts automatic scanning in background.
    """
    clean_base_filename = os.path.basename(file.filename)
    if not clean_base_filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    file_bytes = await file.read()
    file_size = len(file_bytes)
    if file_size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if file_size > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail=f"File exceeds maximum upload size of {MAX_UPLOAD_SIZE_BYTES // (1024*1024)} MB.")

    file_hash = hashlib.sha256(file_bytes).hexdigest()

    # Check for accidental duplicate upload
    existing_doc = db.query(models.JantriDocument).filter_by(file_hash=file_hash).first()
    if existing_doc and not force_duplicate:
        raise HTTPException(
            status_code=409,
            detail=f"આ પીડીએફ ફાઇલ પહેલેથી જ અપલોડ થયેલ છે (દસ્તાવેજ #{existing_doc.id}: '{existing_doc.title}'). ડુપ્લિકેટ અપલોડ અટકાવવામાં આવેલ છે."
        )

    # Save to disk with sanitized filename
    sanitized_name = clean_base_filename.replace(" ", "_")
    safe_filename = f"{int(datetime.now().timestamp())}_{sanitized_name}"
    saved_path = os.path.join(STORAGE_DIR, safe_filename)

    with open(saved_path, "wb") as f:
        f.write(file_bytes)

    # Determine total pages
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        total_pages = len(reader.pages)
    except Exception as e:
        logger.warning(f"Could not read PDF page count on upload: {e}")
        total_pages = 0

    doc_title = title.strip() if title else file.filename.rsplit(".", 1)[0]

    # Resolve default category based on area_type if not explicitly set
    cat_id = category_id
    if not cat_id:
        if area_type == "CORPORATION":
            cat_id = 4  # URBAN_RATES
        elif area_type == "NAGARPALIKA":
            cat_id = 3  # COMBINED
        else:
            cat_id = 1  # AGRICULTURE

    # Create document record
    doc = models.JantriDocument(
        title=doc_title,
        file_name=file.filename,
        file_path=saved_path,
        file_size_bytes=file_size,
        file_hash=file_hash,
        district_id=district_id,
        category_id=cat_id,
        area_type=area_type,
        local_body=local_body.strip() if local_body else None,
        source_ref=source_ref.strip() if source_ref else None,
        total_pages=total_pages,
        scanned_pages=0,
        scan_status="PENDING",
        is_published=False,
        version=1
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    job_id = None
    if auto_scan:
        job_id = start_async_jantri_scan(doc.id)

    return {
        "success": True,
        "message": "Jantri PDF uploaded successfully.",
        "document_id": doc.id,
        "title": doc.title,
        "area_type": doc.area_type,
        "local_body": doc.local_body,
        "total_pages": total_pages,
        "file_size_mb": round(file_size / (1024 * 1024), 2),
        "file_hash": doc.file_hash,
        "job_id": job_id,
        "scan_status": doc.scan_status
    }


@admin_router.post("/scan/{document_id}")
def admin_start_scan(
    document_id: int,
    max_pages: Optional[int] = Query(None),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Triggers asynchronous background scanning on an uploaded Jantri document.
    """
    doc = db.query(models.JantriDocument).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    job_id = start_async_jantri_scan(document_id, max_pages=max_pages)
    return {
        "success": True,
        "message": "Scan job initiated in background.",
        "document_id": document_id,
        "job_id": job_id
    }


@admin_router.get("/scan-status/{job_id}")
def admin_get_scan_status(
    job_id: str,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Polling endpoint for real-time scan job progress.
    """
    job = db.query(models.JantriScanJob).filter_by(job_id=job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Scan job not found.")

    return {
        "job_id": job.job_id,
        "document_id": job.document_id,
        "status": job.status,
        "current_page": job.current_page,
        "last_checkpoint_page": getattr(job, "last_checkpoint_page", 0) or 0,
        "resumed_from_page": getattr(job, "resumed_from_page", 0) or 0,
        "total_pages": job.total_pages,
        "progress_percent": job.progress_percent,
        "detected_villages_count": job.detected_villages_count,
        "worker_id": getattr(job, "worker_id", None),
        "heartbeat_at": getattr(job, "heartbeat_at", None),
        "error_message": job.error_message,
        "started_at": job.started_at,
        "completed_at": job.completed_at
    }


@admin_router.get("/documents")
def admin_list_documents(
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Lists all uploaded Jantri documents with file size, page count, SHA-256 hash, and processing status.
    """
    docs = db.query(models.JantriDocument).order_by(models.JantriDocument.id.desc()).all()
    res = []
    for d in docs:
        mappings_count = len(d.mappings)
        approved_count = sum(1 for m in d.mappings if m.approval_status == "Approved")
        pending_count = sum(1 for m in d.mappings if m.approval_status in ("Auto-detected", "Pending Review"))

        # Fetch latest scan job
        latest_job = db.query(models.JantriScanJob).filter_by(document_id=d.id).order_by(models.JantriScanJob.id.desc()).first()

        res.append({
            "id": d.id,
            "title": d.title,
            "file_name": d.file_name,
            "file_size_bytes": d.file_size_bytes,
            "file_size_mb": round((d.file_size_bytes or 0) / (1024 * 1024), 2),
            "file_hash": d.file_hash,
            "district_id": d.district_id,
            "district_name_gu": d.district.name_gu if d.district else "અજ્ઞાત",
            "category_id": d.category_id,
            "category_name_gu": d.category.name_gu if d.category else "ખેતીની જમીન",
            "category_code": d.category.code if d.category else "AGRICULTURE",
            "area_type": d.area_type or "RURAL",
            "local_body": d.local_body,
            "source_ref": d.source_ref,
            "total_pages": d.total_pages,
            "scanned_pages": d.scanned_pages,
            "scan_status": d.scan_status,
            "is_published": d.is_published,
            "mappings_count": mappings_count,
            "approved_count": approved_count,
            "pending_count": pending_count,
            "latest_job_id": latest_job.job_id if latest_job else None,
            "latest_job_status": latest_job.status if latest_job else d.scan_status,
            "latest_job_progress": latest_job.progress_percent if latest_job else 0,
            "last_checkpoint_page": (getattr(latest_job, "last_checkpoint_page", 0) or 0) if latest_job else 0,
            "error_message": latest_job.error_message if latest_job else None,
            "created_at": d.created_at
        })
    return res


_CONSONANTS_MAP = {
    'ક': 'K', 'ખ': 'KH', 'ગ': 'G', 'ઘ': 'GH',
    'ચ': 'CH', 'છ': 'CHH', 'જ': 'J', 'ઝ': 'Z',
    'ટ': 'T', 'ઠ': 'TH', 'ડ': 'D', 'ઢ': 'DH', 'ણ': 'N',
    'ત': 'T', 'થ': 'TH', 'દ': 'D', 'ધ': 'DH', 'ન': 'N',
    'પ': 'P', 'ફ': 'PH', 'બ': 'B', 'ભ': 'BH', 'મ': 'M',
    'ય': 'Y', 'ર': 'R', 'લ': 'L', 'ળ': 'L', 'વ': 'V',
    'શ': 'SH', 'ષ': 'SH', 'સ': 'S', 'હ': 'H'
}
_VOWELS_MAP = {
    'અ': 'A', 'આ': 'A', 'ઇ': 'I', 'ઈ': 'I', 'ઉ': 'U', 'ઊ': 'U',
    'એ': 'E', 'ઐ': 'AI', 'ઓ': 'O', 'ઔ': 'AU'
}
_MATRAS_MAP = {
    'ા': 'A', 'િ': 'I', 'ી': 'I', 'ુ': 'U', 'ૂ': 'U',
    'ે': 'E', 'ૈ': 'AI', 'ો': 'O', 'ૌ': 'AU', 'ં': 'AN', 'ઃ': 'H'
}

def get_search_variants(term: str) -> List[str]:
    """Generates bilingual transliterated variants for Gujarati and English search terms."""
    term = term.strip()
    variants = [term]
    if not any('\u0A80' <= c <= '\u0AFF' for c in term):
        return variants

    # Direct phonetic replacement
    v1 = ''.join(_VOWELS_MAP.get(c, _MATRAS_MAP.get(c, _CONSONANTS_MAP.get(c, c))) for c in term if c != '્')
    variants.append(v1)

    # Indic consonant syllabic expansion with implicit 'A'
    chars = list(term)
    out2 = []
    for i, c in enumerate(chars):
        next_c = chars[i+1] if i + 1 < len(chars) else None
        if c in _CONSONANTS_MAP:
            base = _CONSONANTS_MAP[c]
            if next_c in _MATRAS_MAP or next_c == '્':
                out2.append(base)
            else:
                out2.append(base + 'A')
        elif c in _VOWELS_MAP:
            out2.append(_VOWELS_MAP[c])
        elif c in _MATRAS_MAP:
            out2.append(_MATRAS_MAP[c])
        elif c == '્':
            pass
        else:
            out2.append(c)
    v2 = ''.join(out2)
    variants.append(v2)
    if term[-1] in _CONSONANTS_MAP and v2.endswith('A'):
        variants.append(v2[:-1])

    res = []
    for v in variants:
        v_clean = v.strip().upper()
        if v_clean and v_clean not in res:
            res.append(v_clean)
    return res


def _build_review_query(
    db: Session,
    document_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    district_id: Optional[int] = None,
    taluka_id: Optional[int] = None,
    village_id: Optional[int] = None,
    category_id: Optional[int] = None,
    area_type: Optional[str] = None,
    local_body: Optional[str] = None,
    tp_scheme: Optional[str] = None,
    raw_district: Optional[str] = None,
    raw_taluka: Optional[str] = None,
    raw_village: Optional[str] = None,
    confidence_filter: Optional[str] = None,
    search: Optional[str] = None,
):
    query = db.query(models.JantriVillageMapping)

    if document_id:
        query = query.filter(models.JantriVillageMapping.document_id == document_id)
    if district_id == -1:
        query = query.filter(models.JantriVillageMapping.district_id == None)
    elif district_id:
        query = query.filter(models.JantriVillageMapping.district_id == district_id)
    if taluka_id == -1:
        query = query.filter(models.JantriVillageMapping.taluka_id == None)
    elif taluka_id:
        query = query.filter(models.JantriVillageMapping.taluka_id == taluka_id)
    if village_id:
        query = query.filter(models.JantriVillageMapping.village_id == village_id)
    if category_id:
        query = query.filter(models.JantriVillageMapping.category_id == category_id)
    if area_type and area_type != "ALL":
        query = query.filter(models.JantriVillageMapping.area_type == area_type)
    if local_body and local_body != "ALL":
        query = query.filter(models.JantriVillageMapping.local_body.ilike(f"%{local_body}%"))
    if tp_scheme:
        query = query.filter(models.JantriVillageMapping.tp_scheme.ilike(f"%{tp_scheme}%"))
    if raw_district and raw_district.strip():
        query = query.filter(models.JantriVillageMapping.raw_district_name.ilike(f"%{raw_district.strip()}%"))
    if raw_taluka and raw_taluka.strip():
        query = query.filter(models.JantriVillageMapping.raw_taluka_name.ilike(f"%{raw_taluka.strip()}%"))
    if raw_village and raw_village.strip():
        query = query.filter(models.JantriVillageMapping.raw_village_name.ilike(f"%{raw_village.strip()}%"))
    if confidence_filter and confidence_filter != "ALL":
        query = query.filter(models.JantriVillageMapping.detection_confidence == confidence_filter)

    if status_filter and status_filter != "ALL":
        if status_filter == "PUBLISHED":
            query = query.filter(models.JantriVillageMapping.is_published == True)
        elif status_filter == "UNPUBLISHED":
            query = query.filter(models.JantriVillageMapping.is_published == False)
        elif status_filter in ("Pending Review", "PENDING_REVIEW", "PENDING"):
            query = query.filter(models.JantriVillageMapping.approval_status.in_(["Auto-detected", "Pending Review"]))
        else:
            query = query.filter(models.JantriVillageMapping.approval_status == status_filter)

    if search and search.strip():
        search_clean = search.strip()
        variants = get_search_variants(search_clean)
        conditions = []
        if search_clean.isdigit():
            p_num = int(search_clean)
            conditions.append(
                and_(
                    models.JantriVillageMapping.pdf_start_page <= p_num,
                    models.JantriVillageMapping.pdf_end_page >= p_num,
                )
            )
        for v in variants:
            s_like = f"%{v}%"
            conditions.extend([
                models.JantriVillageMapping.raw_village_name.ilike(s_like),
                models.JantriVillageMapping.raw_taluka_name.ilike(s_like),
                models.JantriVillageMapping.raw_district_name.ilike(s_like),
                models.JantriVillageMapping.tp_scheme.ilike(s_like),
                models.JantriVillageMapping.local_body.ilike(s_like),
                models.JantriVillage.name_gu.ilike(s_like),
                models.JantriVillage.name_en.ilike(s_like),
                models.JantriTaluka.name_gu.ilike(s_like),
                models.JantriTaluka.name_en.ilike(s_like),
                models.JantriDistrict.name_gu.ilike(s_like),
                models.JantriDistrict.name_en.ilike(s_like)
            ])
        query = query.outerjoin(models.JantriVillage, models.JantriVillageMapping.village_id == models.JantriVillage.id)
        query = query.outerjoin(models.JantriTaluka, models.JantriVillageMapping.taluka_id == models.JantriTaluka.id)
        query = query.outerjoin(models.JantriDistrict, models.JantriVillageMapping.district_id == models.JantriDistrict.id)
        query = query.filter(or_(*conditions))

    return query


def _safe_excel_cell(val: Any) -> Any:
    """Prevent Excel formula injection on string values while preserving numbers/None."""
    if val is None or isinstance(val, (int, float, bool)):
        return val
    s = str(val)
    if s.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + s
    return s


@admin_router.get("/review")
def admin_review_mappings(
    document_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    district_id: Optional[int] = Query(None),
    taluka_id: Optional[int] = Query(None),
    village_id: Optional[int] = Query(None),
    category_id: Optional[int] = Query(None),
    area_type: Optional[str] = Query(None),
    local_body: Optional[str] = Query(None),
    tp_scheme: Optional[str] = Query(None),
    raw_district: Optional[str] = Query(None),
    raw_taluka: Optional[str] = Query(None),
    raw_village: Optional[str] = Query(None),
    confidence_filter: Optional[str] = Query(None, alias="confidence"),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Paginated review list of detected village mappings with validation details and summary stats.
    Supports filtering by District, Taluka, Village, Category, Area Type, Local Body, TP Scheme,
    raw PDF District/Taluka/Village, Confidence, Status, and bilingual/page-number search.
    """
    query = _build_review_query(
        db,
        document_id=document_id,
        status_filter=status_filter,
        district_id=district_id,
        taluka_id=taluka_id,
        village_id=village_id,
        category_id=category_id,
        area_type=area_type,
        local_body=local_body,
        tp_scheme=tp_scheme,
        raw_district=raw_district,
        raw_taluka=raw_taluka,
        raw_village=raw_village,
        confidence_filter=confidence_filter,
        search=search,
    )

    total_count = query.count()
    mappings = query.order_by(
        models.JantriVillageMapping.document_id.desc(),
        models.JantriVillageMapping.pdf_start_page.asc(),
        models.JantriVillageMapping.id.asc()
    ).offset((page - 1) * page_size).limit(page_size).all()

    # Scope-based summary counts (e.g. for the filtered document or district)
    summary_base = db.query(models.JantriVillageMapping)
    if document_id:
        summary_base = summary_base.filter(models.JantriVillageMapping.document_id == document_id)
    if district_id == -1:
        summary_base = summary_base.filter(models.JantriVillageMapping.district_id == None)
    elif district_id:
        summary_base = summary_base.filter(models.JantriVillageMapping.district_id == district_id)
    if taluka_id == -1:
        summary_base = summary_base.filter(models.JantriVillageMapping.taluka_id == None)
    elif taluka_id:
        summary_base = summary_base.filter(models.JantriVillageMapping.taluka_id == taluka_id)
    if category_id:
        summary_base = summary_base.filter(models.JantriVillageMapping.category_id == category_id)
    if area_type and area_type != "ALL":
        summary_base = summary_base.filter(models.JantriVillageMapping.area_type == area_type)
    if local_body and local_body != "ALL":
        summary_base = summary_base.filter(models.JantriVillageMapping.local_body.ilike(f"%{local_body}%"))
    if tp_scheme:
        summary_base = summary_base.filter(models.JantriVillageMapping.tp_scheme.ilike(f"%{tp_scheme}%"))
    if raw_district and raw_district.strip():
        summary_base = summary_base.filter(models.JantriVillageMapping.raw_district_name.ilike(f"%{raw_district.strip()}%"))
    if raw_taluka and raw_taluka.strip():
        summary_base = summary_base.filter(models.JantriVillageMapping.raw_taluka_name.ilike(f"%{raw_taluka.strip()}%"))
    if raw_village and raw_village.strip():
        summary_base = summary_base.filter(models.JantriVillageMapping.raw_village_name.ilike(f"%{raw_village.strip()}%"))

    total_reviewed = summary_base.filter(models.JantriVillageMapping.approval_status.in_(["Approved", "Rejected"])).count()
    total_pending = summary_base.filter(models.JantriVillageMapping.approval_status.in_(["Auto-detected", "Pending Review"])).count()
    total_approved = summary_base.filter(models.JantriVillageMapping.approval_status == "Approved").count()
    total_published = summary_base.filter(models.JantriVillageMapping.is_published == True).count()
    total_rejected = summary_base.filter(models.JantriVillageMapping.approval_status == "Rejected").count()

    items = []
    for m in mappings:
        method = "Native Text"
        if m.notes:
            if "RapidOCR" in m.notes or "OCR" in m.notes or "સ્કેન" in m.notes:
                method = "RapidOCR"

        items.append({
            "id": m.id,
            "document_id": m.document_id,
            "document_title": m.document.title if m.document else "",
            "area_type": m.area_type or "RURAL",
            "area_sub_type": getattr(m, "area_sub_type", None) or "VILLAGE",
            "local_body_id": getattr(m, "local_body_id", None),
            "local_body": m.local_body,
            "tp_scheme": m.tp_scheme,
            "ward_name": m.ward_name,
            "fp_number": m.fp_number,
            "survey_numbers": m.survey_numbers,
            "rate_details": m.rate_details,
            "category_flags": m.category_flags,
            "district_id": m.district_id,
            "district_name_gu": m.district.name_gu if m.district else m.raw_district_name,
            "raw_district_name": m.raw_district_name,
            "taluka_id": m.taluka_id,
            "taluka_name_gu": m.taluka.name_gu if m.taluka else m.raw_taluka_name,
            "raw_taluka_name": m.raw_taluka_name,
            "village_id": m.village_id,
            "village_name_gu": m.village.name_gu if m.village else m.raw_village_name,
            "raw_village_name": m.raw_village_name,
            "category_id": m.category_id,
            "category_name_gu": m.category.name_gu if m.category else "",
            "category_code": m.category.code if m.category else "",
            "pdf_start_page": m.pdf_start_page,
            "pdf_end_page": m.pdf_end_page,
            "page_count": (m.pdf_end_page - m.pdf_start_page) + 1,
            "printed_page_number": m.printed_page_number,
            "detection_confidence": m.detection_confidence,
            "detection_method": method,
            "approval_status": m.approval_status,
            "is_published": m.is_published,
            "reviewed_by": m.reviewed_by,
            "reviewed_at": m.reviewed_at,
            "published_by": m.published_by,
            "published_at": m.published_at,
            "notes": m.notes,
            "preview_url": f"/api/jantri/pdf/slice/{m.id}",
            "created_at": m.created_at,
            "updated_at": m.updated_at
        })

    return {
        "items": items,
        "total": total_count,
        "page": page,
        "page_size": page_size,
        "total_pages": (total_count + page_size - 1) // page_size if total_count > 0 else 1,
        "summary": {
            "total_reviewed": total_reviewed,
            "total_pending": total_pending,
            "total_approved": total_approved,
            "total_published": total_published,
            "total_rejected": total_rejected
        }
    }


@admin_router.get("/review/export")
def admin_export_review_mappings(
    document_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    district_id: Optional[int] = Query(None),
    taluka_id: Optional[int] = Query(None),
    village_id: Optional[int] = Query(None),
    category_id: Optional[int] = Query(None),
    area_type: Optional[str] = Query(None),
    local_body: Optional[str] = Query(None),
    tp_scheme: Optional[str] = Query(None),
    raw_district: Optional[str] = Query(None),
    raw_taluka: Optional[str] = Query(None),
    raw_village: Optional[str] = Query(None),
    confidence_filter: Optional[str] = Query(None, alias="confidence"),
    search: Optional[str] = Query(None),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    """
    Admin-only Excel (.xlsx) export of ALL mappings matching the current Review Dashboard filters.
    Uses batched DB iteration, prevents formula injection, and produces 'All Mappings' + 'Summary' sheets.
    """
    import re
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    query = _build_review_query(
        db,
        document_id=document_id,
        status_filter=status_filter,
        district_id=district_id,
        taluka_id=taluka_id,
        village_id=village_id,
        category_id=category_id,
        area_type=area_type,
        local_body=local_body,
        tp_scheme=tp_scheme,
        raw_district=raw_district,
        raw_taluka=raw_taluka,
        raw_village=raw_village,
        confidence_filter=confidence_filter,
        search=search,
    ).order_by(
        models.JantriVillageMapping.document_id.desc(),
        models.JantriVillageMapping.pdf_start_page.asc(),
        models.JantriVillageMapping.id.asc(),
    )

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "All Mappings"

    headers = [
        "Mapping ID", "Document ID", "PDF Filename", "District Name", "Taluka Name",
        "Village / Locality / TP Scheme", "Area Type", "Local Body", "Area Subtype",
        "Tika Number", "Zone / Ward Identifier", "Physical PDF Start Page",
        "Physical PDF End Page", "Printed Page Number", "Confidence", "Detection Method",
        "Approval Status", "Publication Status", "Reviewed By", "Reviewed Date", "Created Date",
    ]
    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.freeze_panes = "A2"

    # Summary counters
    total_rows = 0
    by_approval: Dict[str, int] = {}
    by_pub: Dict[str, int] = {"Published": 0, "Draft": 0}
    by_doc: Dict[str, int] = {}
    by_area_type: Dict[str, int] = {}

    batch_size = 500
    offset = 0
    while True:
        batch = query.offset(offset).limit(batch_size).all()
        if not batch:
            break
        for m in batch:
            total_rows += 1
            doc_fn = m.document.file_name if m.document else ""
            dist_name = m.district.name_gu if m.district else (m.raw_district_name or "")
            tal_name = m.taluka.name_gu if m.taluka else (m.raw_taluka_name or "")
            vil_name = m.village.name_gu if m.village else (m.raw_village_name or "")
            if m.tp_scheme and m.tp_scheme not in vil_name:
                vil_display = f"{vil_name} ({m.tp_scheme})" if vil_name else m.tp_scheme
            else:
                vil_display = vil_name

            at = m.area_type or "RURAL"
            ast = getattr(m, "area_sub_type", None) or "VILLAGE"
            ward = m.ward_name or ""
            tika_no = ""
            if ward and "TIKA" in ward.upper():
                tm = re.search(r"TIKA\s*[:\-]?\s*([0-9]+(?:/[0-9]+)?)", ward, re.IGNORECASE)
                if tm:
                    tika_no = tm.group(1)
            elif vil_display and "Tika No." in vil_display:
                tm = re.search(r"Tika No\.\s*([0-9]+)", vil_display, re.IGNORECASE)
                if tm:
                    tika_no = tm.group(1)

            method = "Native Text"
            if m.notes and ("RapidOCR" in m.notes or "OCR" in m.notes or "સ્કેન" in m.notes):
                method = "RapidOCR"

            app_status = m.approval_status or ""
            pub_status = "Published" if m.is_published else "Draft"

            by_approval[app_status or "(Blank)"] = by_approval.get(app_status or "(Blank)", 0) + 1
            by_pub[pub_status] += 1
            doc_key = f"Doc #{m.document_id} - {doc_fn}"
            by_doc[doc_key] = by_doc.get(doc_key, 0) + 1
            by_area_type[at] = by_area_type.get(at, 0) + 1

            ws.append([
                m.id,
                m.document_id,
                _safe_excel_cell(doc_fn),
                _safe_excel_cell(dist_name),
                _safe_excel_cell(tal_name),
                _safe_excel_cell(vil_display),
                _safe_excel_cell(at),
                _safe_excel_cell(m.local_body or ""),
                _safe_excel_cell(ast),
                _safe_excel_cell(tika_no),
                _safe_excel_cell(ward),
                m.pdf_start_page,
                m.pdf_end_page,
                _safe_excel_cell(m.printed_page_number or ""),
                _safe_excel_cell(m.detection_confidence or ""),
                _safe_excel_cell(method),
                _safe_excel_cell(app_status),
                pub_status,
                _safe_excel_cell(m.reviewed_by or ""),
                m.reviewed_at.isoformat() if m.reviewed_at else "",
                m.created_at.isoformat() if m.created_at else "",
            ])
        offset += batch_size

    ws.auto_filter.ref = f"A1:U{max(1, total_rows + 1)}"
    col_widths = [12, 12, 26, 20, 20, 32, 15, 24, 16, 14, 22, 14, 14, 20, 13, 14, 16, 16, 15, 22, 22]
    for idx, w in enumerate(col_widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w

    # Summary worksheet
    ws_sum = wb.create_sheet(title="Summary")
    ws_sum.append(["DraftSetu Jantri — Validation & Review Export Summary"])
    ws_sum["A1"].font = Font(bold=True, size=13)
    ws_sum.append(["Exported At (UTC)", datetime.now(timezone.utc).isoformat()])
    ws_sum.append(["Exported By", admin.username])
    ws_sum.append(["Total Records Exported", total_rows])
    ws_sum.append([])

    ws_sum.append(["Applied Filters", "Value"])
    for cell in ws_sum[ws_sum.max_row]:
        cell.font = Font(bold=True)
    filters_list = [
        ("Document ID", document_id or "ALL"),
        ("District ID", district_id or "ALL"),
        ("Taluka ID", taluka_id or "ALL"),
        ("Category ID", category_id or "ALL"),
        ("Area Type", area_type or "ALL"),
        ("Local Body", local_body or "ALL"),
        ("TP Scheme", tp_scheme or "ALL"),
        ("Confidence", confidence_filter or "ALL"),
        ("Approval / Pub Status", status_filter or "ALL"),
        ("Search", search or ""),
    ]
    for fk, fv in filters_list:
        ws_sum.append([fk, _safe_excel_cell(fv)])

    def _add_breakdown(title: str, data_dict: Dict[str, int]):
        ws_sum.append([])
        ws_sum.append([title, "Count"])
        for cell in ws_sum[ws_sum.max_row]:
            cell.font = Font(bold=True)
        for k, v in sorted(data_dict.items()):
            ws_sum.append([_safe_excel_cell(k), v])

    _add_breakdown("By Approval Status", by_approval)
    _add_breakdown("By Publication Status", by_pub)
    _add_breakdown("By Area Type", by_area_type)
    _add_breakdown("By Document", by_doc)
    ws_sum.column_dimensions["A"].width = 40
    ws_sum.column_dimensions["B"].width = 28

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    ts_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="jantri_review_export_{ts_str}.xlsx"',
            "X-Export-Count": str(total_rows),
        },
    )


class UpdateMappingSchema(BaseModel):
    district_id: Optional[int] = None
    taluka_id: Optional[int] = None
    local_body_id: Optional[int] = None
    area_sub_type: Optional[str] = None
    raw_village_name: Optional[str] = None
    pdf_start_page: Optional[int] = None
    pdf_end_page: Optional[int] = None
    printed_page_number: Optional[str] = None
    approval_status: Optional[str] = None
    notes: Optional[str] = None
    area_type: Optional[str] = None
    local_body: Optional[str] = None
    tp_scheme: Optional[str] = None
    ward_name: Optional[str] = None
    fp_number: Optional[str] = None
    survey_numbers: Optional[str] = None
    rate_details: Optional[str] = None
    category_id: Optional[int] = None


@admin_router.put("/mapping/{mapping_id}")
def admin_update_mapping(
    mapping_id: int,
    payload: UpdateMappingSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Edit district, taluka, village name, page ranges, area type, local body, TP scheme, or approval status for a mapping.
    """
    mapping = db.query(models.JantriVillageMapping).filter_by(id=mapping_id).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found.")

    if payload.district_id is not None:
        district = db.query(models.JantriDistrict).filter_by(id=payload.district_id, is_deleted=False).first()
        if not district:
            raise HTTPException(status_code=400, detail="Invalid district_id.")
        mapping.district_id = payload.district_id
        # Keep raw_district_name (original PDF text) intact per audit preservation rules

    if payload.taluka_id is not None:
        taluka = db.query(models.JantriTaluka).filter_by(id=payload.taluka_id, is_deleted=False).first()
        if not taluka:
            raise HTTPException(status_code=400, detail="Invalid taluka_id.")
        mapping.taluka_id = payload.taluka_id
        # Keep raw_taluka_name / raw_district_name (original PDF text) intact
        if mapping.district_id != taluka.district_id:
            mapping.district_id = taluka.district_id

    if payload.raw_village_name is not None and payload.raw_village_name.strip():
        clean_v = payload.raw_village_name.strip()
        mapping.raw_village_name = clean_v
        tal_obj = mapping.taluka
        if tal_obj:
            village_obj = resolve_or_create_village(db, tal_obj, clean_v)
            mapping.village_id = village_obj.id

    if payload.pdf_start_page is not None:
        mapping.pdf_start_page = payload.pdf_start_page
    if payload.pdf_end_page is not None:
        mapping.pdf_end_page = payload.pdf_end_page
    if payload.printed_page_number is not None:
        mapping.printed_page_number = payload.printed_page_number
    if payload.approval_status is not None:
        mapping.approval_status = payload.approval_status
    if payload.notes is not None:
        mapping.notes = payload.notes
    if payload.area_type is not None:
        mapping.area_type = payload.area_type
    if payload.area_sub_type is not None:
        mapping.area_sub_type = payload.area_sub_type
    if payload.local_body_id is not None:
        lb = db.query(models.JantriLocalBody).filter_by(id=payload.local_body_id, is_deleted=False).first()
        if not lb:
            raise HTTPException(status_code=400, detail="Invalid local_body_id.")
        mapping.local_body_id = lb.id
        mapping.local_body = lb.name_en or lb.name_gu
    if payload.local_body is not None:
        mapping.local_body = payload.local_body
    if payload.tp_scheme is not None:
        mapping.tp_scheme = payload.tp_scheme
    if payload.ward_name is not None:
        mapping.ward_name = payload.ward_name
    if payload.fp_number is not None:
        mapping.fp_number = payload.fp_number
    if payload.survey_numbers is not None:
        mapping.survey_numbers = payload.survey_numbers
    if payload.rate_details is not None:
        mapping.rate_details = payload.rate_details
    if payload.category_id is not None:
        mapping.category_id = payload.category_id

    now = datetime.now(timezone.utc)
    mapping.reviewed_by = admin.username
    mapping.reviewed_at = now
    mapping.updated_at = now
    record_jantri_audit_log(
        db, mapping.id, mapping.document_id, "UPDATED_METADATA", admin.username,
        f"સુધારો: વિસ્તાર='{mapping.area_type}', ગામ/વિસ્તાર='{mapping.raw_village_name}', TP='{mapping.tp_scheme or ''}', પાના={mapping.pdf_start_page}-{mapping.pdf_end_page}, સ્થિતિ='{mapping.approval_status}'"
    )
    db.commit()

    return {"success": True, "message": "Mapping updated successfully.", "id": mapping.id}


class ManualAssignMasterSchema(BaseModel):
    district_id: Optional[int] = None
    taluka_id: Optional[int] = None
    village_id: Optional[int] = None
    notes: Optional[str] = None


class ManualUndoSchema(BaseModel):
    expected_audit_id: Optional[int] = None


@admin_router.post("/mapping/{mapping_id}/assign-master")
def admin_manual_assign_master(
    mapping_id: int,
    payload: ManualAssignMasterSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    """
    Admin: Manually assign Master District, Taluka, and/or Village to a mapping.
    Supports cross-district administrative remapping when district_id is explicitly provided,
    preserves exact PDF-extracted raw_* names, does NOT auto-approve or publish,
    and records full previous/new state in JantriAuditLog.
    """
    if payload.district_id is None and payload.taluka_id is None and payload.village_id is None:
        raise HTTPException(
            status_code=400,
            detail="At least one explicit district_id, taluka_id, or village_id must be provided."
        )

    mapping = db.query(models.JantriVillageMapping).filter_by(id=mapping_id).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found.")

    was_published = bool(mapping.is_published)

    target_district_id = payload.district_id if payload.district_id is not None else mapping.district_id
    if payload.district_id is not None:
        dist_obj = db.query(models.JantriDistrict).filter_by(id=payload.district_id).first()
        if not dist_obj:
            raise HTTPException(status_code=404, detail="Master District not found.")
        if dist_obj.is_deleted or not dist_obj.is_active:
            raise HTTPException(status_code=400, detail="Selected Master District is inactive or deleted.")

    # Clear mismatched taluka_id if district changed without explicitly choosing a taluka in the new district
    target_taluka_id = payload.taluka_id if payload.taluka_id is not None else (
        None if (payload.district_id is not None and payload.district_id != mapping.district_id) else mapping.taluka_id
    )

    if payload.taluka_id is not None:
        tal_obj = db.query(models.JantriTaluka).filter_by(id=payload.taluka_id).first()
        if not tal_obj:
            raise HTTPException(status_code=404, detail="Master Taluka not found.")
        if tal_obj.is_deleted or not tal_obj.is_active:
            raise HTTPException(status_code=400, detail="Selected Master Taluka is inactive or deleted.")
        if target_district_id and tal_obj.district_id != target_district_id:
            raise HTTPException(
                status_code=400,
                detail="Selected Master Taluka belongs to a different District."
            )
        if target_district_id is None:
            # Resolve previously unassigned PDF district when admin selects the taluka
            target_district_id = tal_obj.district_id

    if payload.village_id is not None:
        vil_obj = db.query(models.JantriVillage).filter_by(id=payload.village_id).first()
        if not vil_obj:
            raise HTTPException(status_code=404, detail="Master Village not found.")
        if vil_obj.is_deleted or not vil_obj.is_active:
            raise HTTPException(status_code=400, detail="Selected Master Village is inactive or deleted.")
        if target_taluka_id is None:
            raise HTTPException(
                status_code=400,
                detail="A Master Taluka must be assigned before assigning a Master Village."
            )
        if vil_obj.taluka_id != target_taluka_id:
            raise HTTPException(
                status_code=400,
                detail="Selected Master Village belongs to a different Taluka."
            )

    # Clear mismatched village_id if taluka changed without specifying a new village_id
    next_village_id = payload.village_id if payload.village_id is not None else (
        None if (target_taluka_id != mapping.taluka_id) else mapping.village_id
    )
    next_notes = payload.notes if payload.notes is not None else mapping.notes

    # Safe idempotent handling for repeated identical requests
    if (
        target_district_id == mapping.district_id
        and target_taluka_id == mapping.taluka_id
        and next_village_id == mapping.village_id
        and next_notes == mapping.notes
    ):
        return {
            "success": True,
            "no_change": True,
            "mapping_id": mapping.id,
            "district_id": mapping.district_id,
            "taluka_id": mapping.taluka_id,
            "village_id": mapping.village_id,
            "approval_status": mapping.approval_status,
            "is_published": bool(mapping.is_published),
        }

    prev_state = {
        "district_id": mapping.district_id,
        "taluka_id": mapping.taluka_id,
        "village_id": mapping.village_id,
        "notes": mapping.notes,
        "approval_status": mapping.approval_status,
        "is_published": bool(mapping.is_published),
        "detection_confidence": mapping.detection_confidence,
    }

    now = datetime.now(timezone.utc)
    mapping.district_id = target_district_id
    mapping.taluka_id = target_taluka_id
    mapping.village_id = next_village_id
    if payload.notes is not None:
        mapping.notes = payload.notes
    if next_village_id is not None and mapping.detection_confidence == "LOW":
        mapping.detection_confidence = "HIGH"
    mapping.is_published = was_published
    mapping.reviewed_by = admin.username
    mapping.reviewed_at = now
    mapping.updated_at = now

    new_state = {
        "district_id": mapping.district_id,
        "taluka_id": mapping.taluka_id,
        "village_id": mapping.village_id,
        "notes": mapping.notes,
        "approval_status": mapping.approval_status,
        "is_published": bool(mapping.is_published),
        "detection_confidence": mapping.detection_confidence,
    }

    record_jantri_audit_log(
        db,
        mapping.id,
        mapping.document_id,
        "MANUAL_ASSIGN_MASTER",
        admin.username,
        details=f"Manual master assignment: district_id={mapping.district_id}, taluka_id={mapping.taluka_id}, village_id={mapping.village_id}",
        performed_by_id=admin.id,
        performed_by_role=getattr(admin, "role", None),
        previous_state=json.dumps(prev_state),
        new_state=json.dumps(new_state),
    )
    db.commit()

    return {
        "success": True,
        "no_change": False,
        "mapping_id": mapping.id,
        "district_id": mapping.district_id,
        "taluka_id": mapping.taluka_id,
        "village_id": mapping.village_id,
        "raw_district_name": mapping.raw_district_name,
        "raw_taluka_name": mapping.raw_taluka_name,
        "raw_village_name": mapping.raw_village_name,
        "approval_status": mapping.approval_status,
        "is_published": bool(mapping.is_published),
        "reviewed_by": mapping.reviewed_by,
        "reviewed_at": mapping.reviewed_at.isoformat() if mapping.reviewed_at else None,
    }


@admin_router.post("/mapping/{mapping_id}/undo")
def admin_undo_manual_assign(
    mapping_id: int,
    payload: Optional[ManualUndoSchema] = None,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    """
    Admin: Undo the latest manual master assignment on a mapping, restoring the
    previous master assignment and recording an UNDO audit event.
    """
    mapping = db.query(models.JantriVillageMapping).filter_by(id=mapping_id).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found.")

    was_published = bool(mapping.is_published)

    latest_log = (
        db.query(models.JantriAuditLog)
        .filter(
            models.JantriAuditLog.mapping_id == mapping.id,
            models.JantriAuditLog.action.in_(["MANUAL_ASSIGN_MASTER", "UNDO"]),
        )
        .order_by(models.JantriAuditLog.id.desc())
        .first()
    )
    if not latest_log or latest_log.action != "MANUAL_ASSIGN_MASTER" or not latest_log.previous_state:
        raise HTTPException(
            status_code=409,
            detail="No undoable manual master assignment found for this mapping."
        )

    if payload and payload.expected_audit_id is not None and latest_log.id != payload.expected_audit_id:
        raise HTTPException(
            status_code=409,
            detail="Stale undo request: mapping was modified by a newer action."
        )

    prev_state = json.loads(latest_log.previous_state)
    if latest_log.new_state:
        recorded_new = json.loads(latest_log.new_state)
        dist_mismatch = ("district_id" in recorded_new and mapping.district_id != recorded_new.get("district_id"))
        if (
            dist_mismatch
            or mapping.taluka_id != recorded_new.get("taluka_id")
            or mapping.village_id != recorded_new.get("village_id")
        ):
            raise HTTPException(
                status_code=409,
                detail="Stale undo request: mapping state changed outside latest manual assignment."
            )

    prev_dist_id = prev_state["district_id"] if "district_id" in prev_state else mapping.district_id
    prev_tal_id = prev_state.get("taluka_id")
    prev_vil_id = prev_state.get("village_id")
    if prev_dist_id is not None:
        d_obj = db.query(models.JantriDistrict).filter_by(id=prev_dist_id).first()
        if not d_obj or d_obj.is_deleted or not d_obj.is_active:
            raise HTTPException(status_code=409, detail="Cannot undo: previous Master District is inactive or deleted.")
    if prev_tal_id is not None:
        t_obj = db.query(models.JantriTaluka).filter_by(id=prev_tal_id).first()
        if not t_obj or t_obj.is_deleted or not t_obj.is_active:
            raise HTTPException(status_code=409, detail="Cannot undo: previous Master Taluka is inactive or deleted.")
    if prev_vil_id is not None:
        v_obj = db.query(models.JantriVillage).filter_by(id=prev_vil_id).first()
        if not v_obj or v_obj.is_deleted or not v_obj.is_active:
            raise HTTPException(status_code=409, detail="Cannot undo: previous Master Village is inactive or deleted.")

    curr_state = {
        "district_id": mapping.district_id,
        "taluka_id": mapping.taluka_id,
        "village_id": mapping.village_id,
        "notes": mapping.notes,
        "approval_status": mapping.approval_status,
        "is_published": bool(mapping.is_published),
        "detection_confidence": mapping.detection_confidence,
    }

    now = datetime.now(timezone.utc)
    mapping.district_id = prev_dist_id
    mapping.taluka_id = prev_tal_id
    mapping.village_id = prev_vil_id
    mapping.notes = prev_state.get("notes")
    if prev_state.get("detection_confidence"):
        mapping.detection_confidence = prev_state["detection_confidence"]
    mapping.is_published = was_published
    mapping.reviewed_by = admin.username
    mapping.reviewed_at = now
    mapping.updated_at = now

    record_jantri_audit_log(
        db,
        mapping.id,
        mapping.document_id,
        "UNDO",
        admin.username,
        details=f"Undid manual assignment audit_id={latest_log.id}; restored district_id={prev_dist_id}, taluka_id={prev_tal_id}, village_id={prev_vil_id}",
        performed_by_id=admin.id,
        performed_by_role=getattr(admin, "role", None),
        previous_state=json.dumps(curr_state),
        new_state=json.dumps(prev_state),
    )
    db.commit()

    return {
        "success": True,
        "mapping_id": mapping.id,
        "district_id": mapping.district_id,
        "taluka_id": mapping.taluka_id,
        "village_id": mapping.village_id,
        "raw_district_name": mapping.raw_district_name,
        "raw_taluka_name": mapping.raw_taluka_name,
        "raw_village_name": mapping.raw_village_name,
        "approval_status": mapping.approval_status,
        "is_published": bool(mapping.is_published),
        "undone_audit_id": latest_log.id,
    }


class RangeCorrectionSchema(BaseModel):
    document_id: int
    start_page: int
    end_page: int
    raw_village_name: str
    taluka_id: Optional[int] = None
    district_id: Optional[int] = None
    local_body_id: Optional[int] = None
    area_sub_type: Optional[str] = None
    ward_name: Optional[str] = None
    approval_status: Optional[str] = "Approved"
    notes: Optional[str] = None
    area_type: Optional[str] = None
    local_body: Optional[str] = None
    tp_scheme: Optional[str] = None
    preview_only: bool = False


@admin_router.post("/correct-range")
def admin_correct_range(
    payload: RangeCorrectionSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Correct village mapping strictly for a designated page range [start_page, end_page].
    With preview_only=True: returns affected existing mappings without applying edits.
    With preview_only=False: safely splits, trims, or replaces mappings strictly in that range without affecting unrelated pages.
    """
    doc = db.query(models.JantriDocument).filter_by(id=payload.document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    if payload.start_page < 1 or payload.end_page < payload.start_page:
        raise HTTPException(status_code=400, detail="Invalid page range: start_page must be >= 1 and <= end_page.")

    if doc.total_pages > 0 and payload.end_page > doc.total_pages:
        raise HTTPException(status_code=400, detail=f"end_page {payload.end_page} exceeds document total pages ({doc.total_pages}).")

    clean_village = payload.raw_village_name.strip()
    if not clean_village:
        raise HTTPException(status_code=400, detail="raw_village_name cannot be empty.")

    eff_area_type = (payload.area_type or doc.area_type or "RURAL").upper()
    taluka = None
    if payload.taluka_id is not None:
        taluka = db.query(models.JantriTaluka).filter_by(id=payload.taluka_id).first()
        if not taluka:
            raise HTTPException(status_code=400, detail="Invalid taluka_id.")
    elif eff_area_type == "RURAL":
        raise HTTPException(status_code=400, detail="taluka_id is required for RURAL mappings.")

    lb_obj = None
    if payload.local_body_id is not None:
        lb_obj = db.query(models.JantriLocalBody).filter_by(id=payload.local_body_id, is_deleted=False).first()
        if not lb_obj:
            raise HTTPException(status_code=400, detail="Invalid local_body_id.")

    district_id = payload.district_id or (taluka.district_id if taluka else None) or (lb_obj.district_id if lb_obj else None) or doc.district_id
    district = db.query(models.JantriDistrict).filter_by(id=district_id).first()
    if lb_obj and lb_obj.district_id != district_id:
        raise HTTPException(status_code=400, detail="Local Body does not belong to selected District.")
    if eff_area_type != "RURAL" and not (lb_obj or (payload.local_body and payload.local_body.strip()) or doc.local_body):
        raise HTTPException(status_code=400, detail="Local Body is required for Nagarpalika/Corporation mappings.")

    # Find overlapping mappings for this document
    overlapping = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.document_id == payload.document_id,
        models.JantriVillageMapping.pdf_start_page <= payload.end_page,
        models.JantriVillageMapping.pdf_end_page >= payload.start_page
    ).order_by(models.JantriVillageMapping.pdf_start_page.asc()).all()

    affected_summary = []
    for m in overlapping:
        affected_summary.append({
            "id": m.id,
            "raw_village_name": m.raw_village_name,
            "taluka_name": m.raw_taluka_name,
            "start_page": m.pdf_start_page,
            "end_page": m.pdf_end_page,
            "approval_status": m.approval_status
        })

    if payload.preview_only:
        return {
            "preview_only": True,
            "target_range": {"start_page": payload.start_page, "end_page": payload.end_page},
            "new_village_name": clean_village,
            "taluka_name": taluka.name_gu if taluka else (lb_obj.name_gu if lb_obj else (payload.local_body or "")),
            "district_name": district.name_gu if district else (taluka.district.name_gu if taluka and taluka.district else ""),
            "affected_mappings_count": len(overlapping),
            "affected_mappings": affected_summary,
            "message": f"પાના {payload.start_page} થી {payload.end_page} સુધી {len(overlapping)} મેપિંગ(્સ) પ્રભાવિત થશે."
        }

    # Resolve or create village entity only when Taluka is present (RURAL)
    village_obj = resolve_or_create_village(db, taluka, clean_village) if (taluka and eff_area_type == "RURAL") else None

    # Preserve raw source PDF metadata & table details from overlapping mappings when replacing/combining
    preserved_raw_dist = next((m.raw_district_name for m in overlapping if m.raw_district_name), None)
    preserved_raw_tal = next((m.raw_taluka_name for m in overlapping if m.raw_taluka_name), None)
    preserved_fp = ", ".join(dict.fromkeys(tok.strip() for m in overlapping if m.fp_number for tok in m.fp_number.split(",") if tok.strip())) or None
    preserved_survey = ", ".join(dict.fromkeys(tok.strip() for m in overlapping if m.survey_numbers for tok in m.survey_numbers.split(",") if tok.strip())) or None
    preserved_rates = next((m.rate_details for m in overlapping if m.rate_details), None)
    preserved_cat_flags = next((m.category_flags for m in overlapping if m.category_flags), None)

    now = datetime.now(timezone.utc)
    # Process and adjust overlapping mappings
    # strictly bounded within [start_page, end_page]
    remnants_to_add = []
    for m in overlapping:
        m_start = m.pdf_start_page
        m_end = m.pdf_end_page

        if m_start >= payload.start_page and m_end <= payload.end_page:
            # Completely enclosed in replacement range
            record_jantri_audit_log(
                db, m.id, m.document_id, "REPLACED_BY_RANGE_EDIT", admin.username,
                f"Mapping {m.id} for {m.raw_village_name} (Pages {m_start}-{m_end}) replaced by manual range edit {payload.start_page}-{payload.end_page}."
            )
            db.delete(m)
        elif m_start < payload.start_page and m_end > payload.end_page:
            # Encloses replacement range completely
            m.pdf_end_page = payload.start_page - 1
            m.reviewed_by = admin.username
            m.reviewed_at = now
            m.updated_at = now
            remnant = models.JantriVillageMapping(
                document_id=m.document_id,
                district_id=m.district_id,
                taluka_id=m.taluka_id,
                village_id=m.village_id,
                raw_village_name=m.raw_village_name,
                raw_taluka_name=m.raw_taluka_name,
                raw_district_name=m.raw_district_name,
                area_type=m.area_type,
                local_body=m.local_body,
                tp_scheme=m.tp_scheme,
                ward_name=m.ward_name,
                fp_number=m.fp_number,
                survey_numbers=m.survey_numbers,
                rate_details=m.rate_details,
                category_flags=m.category_flags,
                category_id=m.category_id,
                pdf_start_page=payload.end_page + 1,
                pdf_end_page=m_end,
                printed_page_number=m.printed_page_number,
                detection_confidence=m.detection_confidence,
                approval_status=m.approval_status,
                is_published=False,
                reviewed_by=admin.username,
                reviewed_at=now,
                notes=m.notes
            )
            remnants_to_add.append(remnant)
        elif m_start < payload.start_page and m_end <= payload.end_page:
            m.pdf_end_page = payload.start_page - 1
            m.reviewed_by = admin.username
            m.reviewed_at = now
            m.updated_at = now
        elif m_start >= payload.start_page and m_end > payload.end_page:
            m.pdf_start_page = payload.end_page + 1
            m.reviewed_by = admin.username
            m.reviewed_at = now
            m.updated_at = now

    for rem in remnants_to_add:
        db.add(rem)

    correction_note = f"[એડમિન રેન્જ સુધારો: પાના {payload.start_page} થી {payload.end_page}]"
    if payload.notes:
        correction_note += f" - {payload.notes}"

    new_mapping = models.JantriVillageMapping(
        document_id=doc.id,
        district_id=district_id,
        taluka_id=taluka.id if taluka else None,
        village_id=village_obj.id if village_obj else None,
        local_body_id=lb_obj.id if lb_obj else None,
        area_type=eff_area_type,
        area_sub_type=payload.area_sub_type or ("TP_SCHEME" if eff_area_type == "CORPORATION" else ("LOCALITY" if eff_area_type == "NAGARPALIKA" else "VILLAGE")),
        local_body=(lb_obj.name_en or lb_obj.name_gu) if lb_obj else (payload.local_body or doc.local_body),
        tp_scheme=payload.tp_scheme,
        ward_name=payload.ward_name,
        fp_number=preserved_fp,
        survey_numbers=preserved_survey,
        rate_details=preserved_rates,
        category_flags=preserved_cat_flags,
        raw_village_name=clean_village,
        raw_taluka_name=preserved_raw_tal or (taluka.name_gu if taluka else None),
        raw_district_name=preserved_raw_dist or (district.name_gu if district else (taluka.district.name_gu if taluka and taluka.district else "")),
        category_id=doc.category_id or (3 if eff_area_type == "NAGARPALIKA" else (4 if eff_area_type == "CORPORATION" else 1)),
        pdf_start_page=payload.start_page,
        pdf_end_page=payload.end_page,
        printed_page_number=f"{payload.start_page}-{payload.end_page}" if payload.start_page != payload.end_page else str(payload.start_page),
        detection_confidence="HIGH",
        approval_status=payload.approval_status or "Approved",
        is_published=False,
        reviewed_by=admin.username,
        reviewed_at=now,
        notes=correction_note
    )
    db.add(new_mapping)
    db.commit()
    db.refresh(new_mapping)

    record_jantri_audit_log(
        db, new_mapping.id, doc.id, "EDITED_RANGE", admin.username,
        f"મેન્યુઅલ રેન્જ સુધારો: પાના {payload.start_page}-{payload.end_page} ગામ '{clean_village}' તરીકે સાચવવામાં આવ્યું."
    )
    db.commit()

    return {
        "success": True,
        "message": f"પાના {payload.start_page} થી {payload.end_page} માટે ગામ '{clean_village}' સફળતાપૂર્વક સાચવેલ છે.",
        "mapping_id": new_mapping.id,
        "affected_mappings_count": len(overlapping)
    }


class BulkActionSchema(BaseModel):
    mapping_ids: Optional[List[int]] = None
    document_id: Optional[int] = None
    all_autodetected: Optional[bool] = False


@admin_router.post("/approve")
def admin_approve_mappings(
    payload: BulkActionSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Approves detected mappings with audit logging.
    Never automatically publishes mappings. Reports approved, already-approved, and failed IDs.
    """
    requested_ids: List[int] = []
    query = db.query(models.JantriVillageMapping)
    if payload.mapping_ids is not None:
        if len(payload.mapping_ids) == 0:
            raise HTTPException(status_code=400, detail="mapping_ids cannot be empty.")
        requested_ids = list(dict.fromkeys(payload.mapping_ids))
        query = query.filter(models.JantriVillageMapping.id.in_(requested_ids))
    elif payload.document_id and payload.all_autodetected:
        query = query.filter(
            models.JantriVillageMapping.document_id == payload.document_id,
            models.JantriVillageMapping.approval_status == "Auto-detected"
        )
    else:
        raise HTTPException(status_code=400, detail="Specify mapping_ids or document_id with all_autodetected=true.")

    mappings = query.all()
    found_map = {m.id: m for m in mappings}
    now = datetime.now(timezone.utc)
    approved_ids: List[int] = []
    already_approved_ids: List[int] = []
    failed_ids: List[int] = []

    if requested_ids:
        for mid in requested_ids:
            if mid not in found_map:
                failed_ids.append(mid)

    for m in mappings:
        if m.approval_status == "Approved":
            already_approved_ids.append(m.id)
            continue
        prev_status = m.approval_status
        m.approval_status = "Approved"
        m.reviewed_by = admin.username
        m.reviewed_at = now
        m.updated_at = now
        record_jantri_audit_log(
            db, m.id, m.document_id, "APPROVED", admin.username,
            f"ગામ {m.raw_village_name} (પાના {m.pdf_start_page}-{m.pdf_end_page}) મંજૂર (Approved) કરવામાં આવ્યું.",
            performed_by_id=admin.id,
            performed_by_role=getattr(admin, "role", None),
            previous_state=json.dumps({"approval_status": prev_status, "is_published": bool(m.is_published)}),
            new_state=json.dumps({"approval_status": "Approved", "is_published": bool(m.is_published)}),
        )
        approved_ids.append(m.id)

    db.commit()
    return {
        "success": len(approved_ids) > 0 or (len(already_approved_ids) > 0 and len(failed_ids) == 0),
        "approved_count": len(approved_ids),
        "approved_ids": approved_ids,
        "already_approved_ids": already_approved_ids,
        "failed_ids": failed_ids,
    }


@admin_router.post("/mapping/{mapping_id}/revert-approval")
def admin_revert_mapping_approval(
    mapping_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    """Admin: Safely revert an unpublished Approved mapping back to Pending Review with full audit trail."""
    mapping = db.query(models.JantriVillageMapping).filter_by(id=mapping_id).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found.")
    if mapping.is_published:
        raise HTTPException(status_code=400, detail="પ્રકાશિત મેપિંગને પહેલા અપ્રકાશિત (Unpublish) કરો પછી જ મંજૂરી પૂર્વવત કરી શકાય.")
    if mapping.approval_status != "Approved":
        raise HTTPException(status_code=409, detail=f"મેપિંગ હાલમાં 'Approved' નથી (હાલની સ્થિતિ: {mapping.approval_status}).")

    now = datetime.now(timezone.utc)
    prev_state = {"approval_status": mapping.approval_status, "is_published": False}
    mapping.approval_status = "Pending Review"
    mapping.reviewed_by = admin.username
    mapping.reviewed_at = now
    mapping.updated_at = now
    new_state = {"approval_status": "Pending Review", "is_published": False}
    record_jantri_audit_log(
        db,
        mapping.id,
        mapping.document_id,
        "UNDO_APPROVAL",
        admin.username,
        details=f"ગામ {mapping.raw_village_name} (પાના {mapping.pdf_start_page}-{mapping.pdf_end_page}) ની મંજૂરી પૂર્વવત કરી Pending Review કરવામાં આવ્યું.",
        performed_by_id=admin.id,
        performed_by_role=getattr(admin, "role", None),
        previous_state=json.dumps(prev_state),
        new_state=json.dumps(new_state),
    )
    db.commit()
    return {
        "success": True,
        "mapping_id": mapping.id,
        "approval_status": mapping.approval_status,
        "is_published": bool(mapping.is_published),
    }


@admin_router.post("/reject")
def admin_reject_mappings(
    payload: BulkActionSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Rejects mappings with audit logging and immediate unpublishing.
    """
    if not payload.mapping_ids:
        raise HTTPException(status_code=400, detail="mapping_ids list required.")

    mappings = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.id.in_(payload.mapping_ids)
    ).all()

    now = datetime.now(timezone.utc)
    count = 0
    for m in mappings:
        m.approval_status = "Rejected"
        m.is_published = False
        m.reviewed_by = admin.username
        m.reviewed_at = now
        m.updated_at = now
        record_jantri_audit_log(
            db, m.id, m.document_id, "REJECTED", admin.username,
            f"ગામ {m.raw_village_name} (પાના {m.pdf_start_page}-{m.pdf_end_page}) અસ્વીકાર (Rejected) કરવામાં આવ્યું."
        )
        count += 1

    db.commit()
    return {"success": True, "rejected_count": count}


@admin_router.post("/publish-preview")
def admin_publish_preview(
    payload: BulkActionSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Previews explicitly selected mappings before publishing.
    Categorizes them into eligible (Approved, HIGH/MEDIUM confidence) and ineligible (LOW confidence, Pending Review, Rejected).
    """
    if not payload.mapping_ids:
        raise HTTPException(status_code=400, detail="mapping_ids list required.")

    mappings = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.id.in_(payload.mapping_ids)
    ).all()

    eligible = []
    ineligible = []

    for m in mappings:
        item = {
            "id": m.id,
            "raw_village_name": m.raw_village_name,
            "village_name_gu": m.village.name_gu if m.village else m.raw_village_name,
            "taluka_name_gu": m.taluka.name_gu if m.taluka else m.raw_taluka_name,
            "district_name_gu": m.district.name_gu if m.district else m.raw_district_name,
            "category_name_gu": m.category.name_gu if m.category else "",
            "pdf_start_page": m.pdf_start_page,
            "pdf_end_page": m.pdf_end_page,
            "confidence": m.detection_confidence,
            "approval_status": m.approval_status,
            "is_published": m.is_published
        }

        reasons = []
        if m.approval_status != "Approved":
            reasons.append(f"હાલ સ્થિતિ '{m.approval_status}' છે (માત્ર 'Approved' જ પ્રકાશિત થઈ શકે).")
        if m.detection_confidence == "LOW":
            reasons.append("LOW confidence મેપિંગ સીધું પ્રકાશિત થઈ શકતું નથી.")
        if m.approval_status == "Rejected":
            reasons.append("અસ્વીકાર કરેલ (Rejected) મેપિંગ પ્રકાશિત થઈ શકતું નથી.")

        if reasons:
            item["reason"] = " • ".join(reasons)
            ineligible.append(item)
        else:
            eligible.append(item)

    return {
        "eligible": eligible,
        "ineligible": ineligible,
        "eligible_count": len(eligible),
        "ineligible_count": len(ineligible),
        "can_publish": len(eligible) > 0 and len(ineligible) == 0
    }


@admin_router.post("/publish")
def admin_publish_mappings(
    payload: BulkActionSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_jantri_publisher_user)
):
    """
    Admin: Publishes explicitly selected approved mappings so they become visible to customers in Help Center.
    Guarantees:
    - Server-side role & explicit can_publish_jantri permission check via get_jantri_publisher_user.
    - Never includes LOW-confidence or rejected mappings automatically.
    - Requires explicit mapping_ids.
    - Maintains immutable audit logs (publisher ID, username, role, action, timestamp) for all published items.
    """
    if not payload.mapping_ids:
        raise HTTPException(
            status_code=400,
            detail="સુરક્ષા માટે ચોક્કસ ગામ મેપિંગ્સ (mapping_ids) પસંદ કરવા ફરજિયાત છે. સામૂહિક અપ્રમાણિત પ્રકાશન માન્ય નથી."
        )

    mappings = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.id.in_(payload.mapping_ids)
    ).all()

    if not mappings:
        raise HTTPException(status_code=404, detail="પસંદ કરેલ કોઈ મેપિંગ મળ્યું નથી.")

    # Strict validation check across all requested mappings
    ineligible = []
    for m in mappings:
        if m.approval_status != "Approved":
            ineligible.append(f"{m.raw_village_name}: Approved નથી (Status: {m.approval_status})")
        elif m.detection_confidence == "LOW":
            ineligible.append(f"{m.raw_village_name}: LOW confidence ધરાવે છે")
        elif m.approval_status == "Rejected":
            ineligible.append(f"{m.raw_village_name}: Rejected છે")

    if ineligible:
        raise HTTPException(
            status_code=400,
            detail=f"પ્રકાશન અમાન્ય છે: {', '.join(ineligible)}"
        )

    now = datetime.now(timezone.utc)
    count = 0
    doc_ids = set()

    for m in mappings:
        m.is_published = True
        m.published_by = admin.username
        m.published_at = now
        m.updated_at = now
        doc_ids.add(m.document_id)
        record_jantri_audit_log(
            db, m.id, m.document_id, "PUBLISHED", admin.username,
            f"ગામ {m.raw_village_name} (પાના {m.pdf_start_page}-{m.pdf_end_page}) સત્તાવાર રીતે હેલ્પ સેન્ટરમાં પ્રકાશિત કરવામાં આવ્યું.",
            performed_by_id=admin.id,
            performed_by_role=getattr(admin, "role", "admin"),
        )
        count += 1

    for d_id in doc_ids:
        db.query(models.JantriDocument).filter_by(id=d_id).update(
            {"is_published": True, "updated_at": now}
        )

    db.commit()
    return {"success": True, "published_count": count}


@admin_router.post("/unpublish")
def admin_unpublish_mappings(
    payload: BulkActionSchema,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Unpublishes mappings back to draft state, removing customer visibility.
    """
    if not payload.mapping_ids:
        raise HTTPException(status_code=400, detail="mapping_ids list required.")

    mappings = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.id.in_(payload.mapping_ids)
    ).all()

    now = datetime.now(timezone.utc)
    count = 0
    for m in mappings:
        m.is_published = False
        m.published_by = None
        m.published_at = None
        m.updated_at = now
        record_jantri_audit_log(
            db, m.id, m.document_id, "UNPUBLISHED", admin.username,
            f"ગામ {m.raw_village_name} (પાના {m.pdf_start_page}-{m.pdf_end_page}) જાહેર જનતા માટે અપ્રકાશિત (Unpublished) કરવામાં આવ્યું."
        )
        count += 1

    db.commit()
    return {"success": True, "unpublished_count": count}


@admin_router.get("/mapping/{mapping_id}/audit-trail")
def admin_get_mapping_audit_trail(
    mapping_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Fetch complete audit history for a specific village mapping.
    """
    mapping = db.query(models.JantriVillageMapping).filter_by(id=mapping_id).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found.")

    logs = db.query(models.JantriAuditLog).filter_by(mapping_id=mapping_id).order_by(
        models.JantriAuditLog.created_at.desc()
    ).all()

    return {
        "mapping_id": mapping.id,
        "raw_village_name": mapping.raw_village_name,
        "village_name_gu": mapping.village.name_gu if mapping.village else mapping.raw_village_name,
        "taluka_name_gu": mapping.taluka.name_gu if mapping.taluka else mapping.raw_taluka_name,
        "district_name_gu": mapping.district.name_gu if mapping.district else mapping.raw_district_name,
        "pdf_start_page": mapping.pdf_start_page,
        "pdf_end_page": mapping.pdf_end_page,
        "confidence": mapping.detection_confidence,
        "current_status": mapping.approval_status,
        "is_published": mapping.is_published,
        "reviewed_by": mapping.reviewed_by,
        "reviewed_at": mapping.reviewed_at,
        "published_by": mapping.published_by,
        "published_at": mapping.published_at,
        "audit_logs": [
            {
                "id": log.id,
                "action": log.action,
                "performed_by": log.performed_by,
                "details": log.details,
                "created_at": log.created_at
            }
            for log in logs
        ]
    }


@admin_router.get("/stats")
def admin_get_jantri_stats(
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: System dashboard statistics for Jantri management.
    """
    total_docs = db.query(models.JantriDocument).count()
    total_pages = db.query(func.sum(models.JantriDocument.total_pages)).scalar() or 0
    scanned_pages = db.query(func.sum(models.JantriDocument.scanned_pages)).scalar() or 0

    detected_villages = db.query(distinct(models.JantriVillageMapping.village_id)).filter(
        models.JantriVillageMapping.village_id != None
    ).count()

    approved_mappings = db.query(models.JantriVillageMapping).filter_by(approval_status="Approved").count()
    pending_review = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.approval_status.in_(["Auto-detected", "Pending Review"])
    ).count()
    rejected_mappings = db.query(models.JantriVillageMapping).filter_by(approval_status="Rejected").count()
    published_villages = db.query(distinct(models.JantriVillageMapping.village_id)).filter(
        models.JantriVillageMapping.is_published == True
    ).count()

    return {
        "total_documents": total_docs,
        "total_pages": int(total_pages),
        "scanned_pages": int(scanned_pages),
        "detected_villages": detected_villages,
        "approved_mappings": approved_mappings,
        "pending_review": pending_review,
        "rejected_mappings": rejected_mappings,
        "published_villages": published_villages
    }


@admin_router.delete("/document/{document_id}")
def admin_delete_document(
    document_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Delete document and its associated village mappings and slices.
    """
    doc = db.query(models.JantriDocument).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    # Remove file on disk if exists
    try:
        if os.path.exists(doc.file_path):
            os.remove(doc.file_path)
    except Exception as e:
        logger.warning(f"Could not delete physical PDF file {doc.file_path}: {e}")

    db.delete(doc)
    db.commit()
    return {"success": True, "message": "Document and associated mappings deleted."}


@admin_router.get("/coverage")
def admin_get_coverage_dashboard(
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Statewide 33-district coverage dashboard showing:
    - Agriculture PDF availability
    - Non-Agriculture PDF availability
    - Total pages scanned
    - Villages detected
    - Villages approved
    - Villages published
    """
    districts = db.query(models.JantriDistrict).order_by(models.JantriDistrict.id.asc()).all()

    # Pre-fetch document counts per district and category
    doc_rows = db.query(
        models.JantriDocument.district_id,
        models.JantriDocument.category_id,
        func.count(models.JantriDocument.id),
        func.sum(models.JantriDocument.scanned_pages)
    ).group_by(models.JantriDocument.district_id, models.JantriDocument.category_id).all()

    doc_stats = {}
    for dist_id, cat_id, doc_count, scanned_pgs in doc_rows:
        if dist_id is None:
            continue
        if dist_id not in doc_stats:
            doc_stats[dist_id] = {"agri_docs": 0, "non_agri_docs": 0, "total_scanned_pages": 0}
        if cat_id == 1:
            doc_stats[dist_id]["agri_docs"] += doc_count
        elif cat_id == 2:
            doc_stats[dist_id]["non_agri_docs"] += doc_count
        doc_stats[dist_id]["total_scanned_pages"] += (scanned_pgs or 0)

    # Village mappings stats per district
    detected_rows = db.query(
        models.JantriVillageMapping.district_id,
        func.count(distinct(models.JantriVillageMapping.village_id))
    ).filter(models.JantriVillageMapping.village_id != None).group_by(models.JantriVillageMapping.district_id).all()
    detected_dict = {r[0]: r[1] for r in detected_rows}

    approved_rows = db.query(
        models.JantriVillageMapping.district_id,
        func.count(distinct(models.JantriVillageMapping.village_id))
    ).filter(
        models.JantriVillageMapping.village_id != None,
        models.JantriVillageMapping.approval_status == "Approved"
    ).group_by(models.JantriVillageMapping.district_id).all()
    approved_dict = {r[0]: r[1] for r in approved_rows}

    published_rows = db.query(
        models.JantriVillageMapping.district_id,
        func.count(distinct(models.JantriVillageMapping.village_id))
    ).filter(
        models.JantriVillageMapping.village_id != None,
        models.JantriVillageMapping.is_published == True
    ).group_by(models.JantriVillageMapping.district_id).all()
    published_dict = {r[0]: r[1] for r in published_rows}

    # Published category coverage per district
    published_cat_rows = db.query(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.category_id,
        func.count(models.JantriVillageMapping.id)
    ).filter(models.JantriVillageMapping.is_published == True).group_by(
        models.JantriVillageMapping.district_id, models.JantriVillageMapping.category_id
    ).all()
    published_cats = {}
    for dist_id, cat_id, cnt in published_cat_rows:
        if dist_id is None:
            continue
        if dist_id not in published_cats:
            published_cats[dist_id] = set()
        if cnt > 0:
            published_cats[dist_id].add(cat_id)

    district_rows = []
    state_agri_count = 0
    state_non_agri_count = 0
    state_published_count = 0

    for d in districts:
        d_id = d.id
        d_doc = doc_stats.get(d_id, {"agri_docs": 0, "non_agri_docs": 0, "total_scanned_pages": 0})
        agri_docs = d_doc["agri_docs"]
        non_agri_docs = d_doc["non_agri_docs"]
        total_scanned = d_doc["total_scanned_pages"]

        pub_cats = published_cats.get(d_id, set())
        has_agri_pub = 1 in pub_cats
        has_non_agri_pub = 2 in pub_cats

        villages_det = detected_dict.get(d_id, 0)
        villages_appr = approved_dict.get(d_id, 0)
        villages_pub = published_dict.get(d_id, 0)

        if has_agri_pub and has_non_agri_pub:
            status_code = "FULLY_PUBLISHED"
            status_text = "સંપૂર્ણ પ્રસિદ્ધ (All Published)"
        elif villages_pub > 0:
            status_code = "PARTIALLY_PUBLISHED"
            status_text = "અંશતઃ પ્રસિદ્ધ (Partially Published)"
        elif (agri_docs + non_agri_docs) > 0:
            status_code = "IN_PROGRESS"
            status_text = "પ્રક્રિયામાં (In Review / Scanning)"
        else:
            status_code = "NOT_UPLOADED"
            status_text = "બાકી (Not Uploaded)"

        if agri_docs > 0 or has_agri_pub:
            state_agri_count += 1
        if non_agri_docs > 0 or has_non_agri_pub:
            state_non_agri_count += 1
        if villages_pub > 0:
            state_published_count += 1

        district_rows.append({
            "district_id": d_id,
            "name_gu": d.name_gu,
            "name_en": d.name_en or d.name_gu,
            "code": d.code,
            "talukas_count": len(d.talukas) if d.talukas else 0,
            "agriculture_docs_count": agri_docs,
            "agriculture_available": has_agri_pub or agri_docs > 0,
            "agriculture_published": has_agri_pub,
            "non_agriculture_docs_count": non_agri_docs,
            "non_agriculture_available": has_non_agri_pub or non_agri_docs > 0,
            "non_agriculture_published": has_non_agri_pub,
            "total_documents": agri_docs + non_agri_docs,
            "total_pages_scanned": total_scanned,
            "villages_detected": villages_det,
            "villages_approved": villages_appr,
            "villages_published": villages_pub,
            "status_code": status_code,
            "status_text": status_text
        })

    summary = {
        "total_districts": len(districts),
        "districts_with_agriculture": state_agri_count,
        "districts_with_non_agriculture": state_non_agri_count,
        "districts_with_published_data": state_published_count,
        "total_documents": sum(r["total_documents"] for r in district_rows),
        "total_pages_scanned": sum(r["total_pages_scanned"] for r in district_rows),
        "total_villages_detected": sum(r["villages_detected"] for r in district_rows),
        "total_villages_approved": sum(r["villages_approved"] for r in district_rows),
        "total_villages_published": sum(r["villages_published"] for r in district_rows)
    }

    return {
        "summary": summary,
        "districts": district_rows
    }


def _ensure_no_protected_mappings(db: Session, doc: models.JantriDocument) -> None:
    """Raises HTTP 409 if any existing mapping on doc has approvals, publications, reviews, or audit edits."""
    existing_mappings = (
        db.query(models.JantriVillageMapping)
        .filter(models.JantriVillageMapping.document_id == doc.id)
        .all()
    )
    audit_mapping_ids = {
        row[0]
        for row in db.query(models.JantriAuditLog.mapping_id)
        .filter(
            models.JantriAuditLog.document_id == doc.id,
            models.JantriAuditLog.mapping_id.isnot(None),
        )
        .all()
    }
    protected_ids = []
    for m in existing_mappings:
        has_manual_note = bool(m.notes and m.notes.strip() and not m.notes.strip().startswith("[પદ્ધતિ:"))
        is_protected = (
            bool(m.is_published)
            or m.approval_status in ("Approved", "Rejected")
            or m.reviewed_by is not None
            or m.reviewed_at is not None
            or has_manual_note
            or m.id in audit_mapping_ids
        )
        if is_protected:
            protected_ids.append(m.id)

    if protected_ids:
        id_preview = ", ".join(str(mid) for mid in protected_ids[:20])
        if len(protected_ids) > 20:
            id_preview += f", ... (+{len(protected_ids) - 20} more)"
        raise HTTPException(
            status_code=409,
            detail=(
                f"Document #{doc.id} contains {len(protected_ids)} protected mapping(s) with "
                f"approvals, publications, manual notes, or manual edits (IDs: [{id_preview}]) "
                "and cannot be retried until a separately reviewed safe-rescan procedure is available."
            ),
        )


@admin_router.post("/retry-job/{job_id}")
def admin_retry_job(
    job_id: str,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Retry or resume an interrupted or failed scan job from its last persisted checkpoint.
    """
    job = db.query(models.JantriScanJob).filter_by(job_id=job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Scan job not found.")

    doc = db.query(models.JantriDocument).filter_by(id=job.document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Associated document not found.")

    _ensure_no_protected_mappings(db, doc)
    clear_cp = (doc.scan_status == "COMPLETED")
    if clear_cp:
        clear_document_scan_checkpoints(db, doc.id)
    resume_page = 1 if clear_cp else get_resumable_start_page(db, doc.id)
    new_job_id = (
        start_async_jantri_scan(doc.id, max_pages=job.max_pages)
        if job.max_pages is not None
        else start_async_jantri_scan(doc.id)
    )
    return {
        "success": True,
        "message": f"Scan job re-initiated for document #{doc.id}.",
        "document_id": doc.id,
        "old_job_id": job_id,
        "job_id": new_job_id,
        "new_job_id": new_job_id,
        "resumed_from_page": resume_page,
    }


@admin_router.post("/retry-document/{document_id}")
def admin_retry_document(
    document_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user)
):
    """
    Admin: Re-triggers or resumes scan on a specific document from its last persisted checkpoint.
    """
    doc = db.query(models.JantriDocument).filter_by(id=document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    _ensure_no_protected_mappings(db, doc)
    clear_cp = (doc.scan_status == "COMPLETED")
    if clear_cp:
        clear_document_scan_checkpoints(db, doc.id)
    resume_page = 1 if clear_cp else get_resumable_start_page(db, doc.id)
    new_job_id = start_async_jantri_scan(doc.id)
    return {
        "success": True,
        "message": f"Scan re-initiated for document #{doc.id} ({doc.title}).",
        "document_id": doc.id,
        "job_id": new_job_id,
        "new_job_id": new_job_id,
        "resumed_from_page": resume_page,
    }


# ---------------------------------------------------------------------------
# PHASE 2-8: ADMINISTRATIVE MASTER MANAGEMENT, BULK REMAPPING & CSV
# ---------------------------------------------------------------------------

from backend.services import jantri_master
from fastapi.responses import PlainTextResponse


class DistrictMasterPayload(BaseModel):
    name_gu: str
    name_en: str
    code: str
    is_active: Optional[bool] = True


class TalukaMasterPayload(BaseModel):
    district_id: int
    name_gu: str
    name_en: Optional[str] = None
    aliases: Optional[str] = None
    is_active: Optional[bool] = True


class AreaMasterPayload(BaseModel):
    taluka_id: int
    name_gu: str
    name_en: Optional[str] = None
    area_type: str = "RURAL"
    local_body: Optional[str] = None
    tp_scheme: Optional[str] = None
    aliases: Optional[str] = None
    available_categories: Optional[str] = None
    is_active: Optional[bool] = True


class BulkRemapPayload(BaseModel):
    source_district_id: Optional[int] = None
    source_taluka_id: Optional[int] = None
    target_district_id: int
    target_taluka_id: Optional[int] = None
    new_taluka_name_gu: Optional[str] = None
    new_taluka_name_en: Optional[str] = None
    exclude_mapping_ids: Optional[List[int]] = None
    source_raw_district_name: Optional[str] = None
    source_raw_taluka_name: Optional[str] = None
    document_id: Optional[int] = None
    unresolved_only: bool = False


class BulkReassignIdsPayload(BaseModel):
    mapping_ids: List[int]
    target_district_id: int
    target_taluka_id: Optional[int] = None
    target_village_id: Optional[int] = None


class CsvPayload(BaseModel):
    csv_text: str


@admin_router.get("/masters/districts")
def admin_list_districts_master(
    search: Optional[str] = Query(None),
    include_inactive: bool = Query(True),
    deleted_filter: str = Query("ACTIVE_ONLY"),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.list_districts_master(db, search=search, include_inactive=include_inactive, deleted_filter=deleted_filter)


@admin_router.post("/masters/districts")
def admin_create_district_master(
    payload: DistrictMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.create_district_master(
            db, payload.name_gu, payload.name_en, payload.code, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/masters/districts/{district_id}")
def admin_update_district_master(
    district_id: int,
    payload: DistrictMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.update_district_master(
            db, district_id, payload.name_gu, payload.name_en, payload.code, payload.is_active, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.get("/masters/talukas")
def admin_list_talukas_master(
    district_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    include_inactive: bool = Query(True),
    deleted_filter: str = Query("ACTIVE_ONLY"),
    include_pdf_extracted: bool = Query(False),
    source_filter: Optional[str] = Query(None),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.list_talukas_master(
        db,
        district_id=district_id,
        search=search,
        include_inactive=include_inactive,
        deleted_filter=deleted_filter,
        include_pdf_extracted=include_pdf_extracted,
        source_filter=source_filter,
    )


class PdfTalukaMapPayload(BaseModel):
    staging_id: Optional[int] = None
    document_id: Optional[int] = None
    raw_taluka_name: str
    target_taluka_id: Optional[int] = None
    create_new_master: bool = False
    district_id: Optional[int] = None
    name_gu: Optional[str] = None
    name_en: Optional[str] = None


@admin_router.post("/masters/talukas/map-pdf")
def admin_map_pdf_taluka_to_master(
    payload: PdfTalukaMapPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.map_pdf_taluka_to_master(
            db,
            admin_user=admin.username,
            admin_user_id=admin.id,
            staging_id=payload.staging_id,
            document_id=payload.document_id,
            raw_taluka_name=payload.raw_taluka_name,
            target_taluka_id=payload.target_taluka_id,
            create_new_master=payload.create_new_master,
            district_id=payload.district_id,
            name_gu=payload.name_gu,
            name_en=payload.name_en,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("/masters/talukas")
def admin_create_taluka_master(
    payload: TalukaMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.create_taluka_master(
            db, payload.district_id, payload.name_gu, payload.name_en or payload.name_gu, payload.aliases, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/masters/talukas/{taluka_id}")
def admin_update_taluka_master(
    taluka_id: int,
    payload: TalukaMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.update_taluka_master(
            db, taluka_id, payload.district_id, payload.name_gu, payload.name_en, payload.aliases, payload.is_active, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.get("/masters/areas")
def admin_list_areas_master(
    district_id: Optional[int] = Query(None),
    taluka_id: Optional[int] = Query(None),
    area_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    include_inactive: bool = Query(True),
    deleted_filter: str = Query("ACTIVE_ONLY"),
    page: Optional[int] = Query(None, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.list_areas_master(
        db, district_id=district_id, taluka_id=taluka_id, area_type=area_type,
        search=search, include_inactive=include_inactive, page=page, page_size=page_size, deleted_filter=deleted_filter
    )


@admin_router.post("/masters/areas")
def admin_create_area_master(
    payload: AreaMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.create_area_master(
            db, payload.taluka_id, payload.name_gu, payload.name_en, payload.area_type,
            payload.local_body, payload.tp_scheme, payload.aliases, admin.username,
            available_categories=payload.available_categories, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/masters/areas/{area_id}")
def admin_update_area_master(
    area_id: int,
    payload: AreaMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.update_area_master(
            db, area_id, payload.taluka_id, payload.name_gu, payload.name_en, payload.area_type,
            payload.local_body, payload.tp_scheme, payload.aliases, payload.is_active, admin.username,
            available_categories=payload.available_categories, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("/bulk-remap/preview")
def admin_bulk_remap_preview(
    payload: BulkRemapPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.preview_bulk_remap(
            db, payload.source_district_id, payload.source_taluka_id, payload.target_district_id,
            payload.target_taluka_id, payload.new_taluka_name_gu, payload.new_taluka_name_en,
            payload.exclude_mapping_ids,
            source_raw_district_name=payload.source_raw_district_name,
            source_raw_taluka_name=payload.source_raw_taluka_name,
            document_id=payload.document_id,
            unresolved_only=payload.unresolved_only,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("/bulk-remap/execute")
def admin_bulk_remap_execute(
    payload: BulkRemapPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.execute_bulk_remap(
            db, payload.source_district_id, payload.source_taluka_id, payload.target_district_id,
            payload.target_taluka_id, payload.new_taluka_name_gu, payload.new_taluka_name_en,
            payload.exclude_mapping_ids, admin.username,
            source_raw_district_name=payload.source_raw_district_name,
            source_raw_taluka_name=payload.source_raw_taluka_name,
            document_id=payload.document_id,
            unresolved_only=payload.unresolved_only,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.get("/bulk-remap/batches")
def admin_bulk_remap_batches(
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.list_remap_batches(db)


@admin_router.post("/bulk-remap/rollback/{batch_id}")
def admin_bulk_remap_rollback(
    batch_id: str,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.rollback_remap_batch(db, batch_id, admin.username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.get("/masters/export-csv")
def admin_export_masters_csv(
    district_id: Optional[int] = Query(None),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    csv_data = jantri_master.export_masters_csv(db, district_id=district_id)
    return PlainTextResponse(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=jantri_masters_export.csv"},
    )


@admin_router.get("/masters/import-template")
def admin_import_template_csv(admin: models.User = Depends(get_admin_user)):
    return PlainTextResponse(
        content=jantri_master.get_import_template_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=jantri_masters_template.csv"},
    )


@admin_router.post("/masters/import-preview")
def admin_preview_masters_csv(
    payload: CsvPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.preview_csv_import(db, payload.csv_text)


@admin_router.post("/masters/import-apply")
def admin_apply_masters_csv(
    payload: CsvPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.apply_csv_import(db, payload.csv_text, admin.username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("/review/bulk-reassign")
def admin_review_bulk_reassign(
    payload: BulkReassignIdsPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    if not payload.mapping_ids:
        raise HTTPException(status_code=400, detail="No mapping_ids provided.")
    tgt_dist = db.query(models.JantriDistrict).filter_by(
        id=payload.target_district_id, is_deleted=False
    ).first()
    if not tgt_dist:
        raise HTTPException(status_code=400, detail="Invalid target district_id.")

    tgt_tal = None
    if payload.target_taluka_id is not None:
        tgt_tal = db.query(models.JantriTaluka).filter_by(
            id=payload.target_taluka_id, district_id=payload.target_district_id, is_deleted=False
        ).first()
        if not tgt_tal:
            raise HTTPException(status_code=400, detail="Target taluka does not belong to target district.")

    tgt_vil = None
    if payload.target_village_id is not None:
        if not tgt_tal:
            raise HTTPException(status_code=400, detail="target_taluka_id is required when target_village_id is specified.")
        tgt_vil = db.query(models.JantriVillage).filter_by(
            id=payload.target_village_id, taluka_id=tgt_tal.id, is_deleted=False, is_active=True
        ).first()
        if not tgt_vil:
            raise HTTPException(status_code=400, detail="Target village does not belong to target taluka or is inactive.")

    import uuid
    batch_id = f"SEL_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6].upper()}"
    updated = 0
    for mid in payload.mapping_ids:
        m = db.query(models.JantriVillageMapping).filter_by(id=mid).first()
        if not m:
            continue
        prev = {"district_id": m.district_id, "taluka_id": m.taluka_id, "village_id": m.village_id, "admin_status": m.admin_status}
        if tgt_vil:
            new_tal_id = tgt_tal.id
            new_vid = tgt_vil.id
        elif tgt_tal:
            new_tal_id = tgt_tal.id
            new_vid = jantri_master._resolve_or_create_target_village(db, m.village, m.raw_village_name, tgt_tal.id) if m.village_id else None
        else:
            new_tal_id = m.taluka_id if (m.taluka and m.taluka.district_id == payload.target_district_id) else None
            new_vid = m.village_id if new_tal_id else None
        # Update ONLY current administrative classification; NEVER alter raw_* or is_published
        m.district_id = payload.target_district_id
        m.taluka_id = new_tal_id
        m.village_id = new_vid
        m.admin_status = "REMAPPED"
        if tgt_vil and m.detection_confidence == "LOW":
            prev["detection_confidence"] = "LOW"
            m.detection_confidence = "HIGH"
        db.add(models.JantriAuditLog(
            mapping_id=m.id, document_id=m.document_id, batch_id=batch_id,
            entity_type="MAPPING", entity_id=m.id, action="BULK_REMAP",
            performed_by=admin.username,
            performed_by_id=admin.id,
            performed_by_role=getattr(admin, "role", None),
            details=f"Review bulk reassign to District #{payload.target_district_id}" + (f"/Taluka #{tgt_tal.id}" if tgt_tal else "") + (f"/Village #{tgt_vil.id}" if tgt_vil else ""),
            previous_state=json.dumps(prev),
            new_state=json.dumps({"district_id": m.district_id, "taluka_id": m.taluka_id, "village_id": m.village_id, "admin_status": m.admin_status}),
        ))
        updated += 1
    db.commit()
    return {"status": "success", "batch_id": batch_id, "updated_count": updated}


class AvailabilityTogglePayload(BaseModel):
    category_key: str
    is_enabled: bool


@admin_router.get("/availability-matrix")
def admin_get_availability_matrix(
    search: Optional[str] = Query(None),
    category_filter: Optional[str] = Query(None),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.get_district_availability_matrix(db, search=search, category_filter=category_filter)


@admin_router.put("/availability/{district_id}")
def admin_toggle_district_availability(
    district_id: int,
    payload: AvailabilityTogglePayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.set_district_availability(db, district_id, payload.category_key, payload.is_enabled, admin.username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class StagingUpdatePayload(BaseModel):
    raw_name_gu: Optional[str] = None
    raw_name_en: Optional[str] = None
    suggested_parent_id: Optional[int] = None
    matched_master_id: Optional[int] = None


class StagingApprovePayload(BaseModel):
    name_gu: Optional[str] = None
    name_en: Optional[str] = None
    parent_id: Optional[int] = None
    matched_master_id: Optional[int] = None


@admin_router.get("/staging")
def admin_list_staging_candidates(
    document_id: Optional[int] = Query(None),
    entity_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    match_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.list_staging_candidates(
        db, document_id=document_id, entity_type=entity_type, status=status, match_type=match_type, search=search
    )


@admin_router.put("/staging/{staging_id}")
def admin_update_staging_candidate(
    staging_id: int,
    payload: StagingUpdatePayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.update_staging_candidate(
            db, staging_id, payload.raw_name_gu, payload.raw_name_en,
            payload.suggested_parent_id, payload.matched_master_id, admin.username
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("/staging/{staging_id}/approve")
def admin_approve_staging_candidate(
    staging_id: int,
    payload: Optional[StagingApprovePayload] = None,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        p = payload or StagingApprovePayload()
        return jantri_master.approve_staging_candidate(
            db, staging_id, admin.username, name_gu=p.name_gu, name_en=p.name_en,
            parent_id=p.parent_id, matched_master_id=p.matched_master_id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("/staging/{staging_id}/reject")
def admin_reject_staging_candidate(
    staging_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.reject_staging_candidate(db, staging_id, admin.username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("/staging/{staging_id}/manual-review")
def admin_manual_review_staging_candidate(
    staging_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.mark_staging_manual_review(db, staging_id, admin.username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class LocalBodyMasterPayload(BaseModel):
    district_id: int
    name_gu: str
    name_en: Optional[str] = None
    body_type: str = "NAGARPALIKA"
    aliases: Optional[str] = None
    is_active: Optional[bool] = True


class TPSchemeMasterPayload(BaseModel):
    district_id: int
    taluka_id: Optional[int] = None
    local_body_id: Optional[int] = None
    scheme_number: Optional[str] = None
    name_gu: str
    name_en: Optional[str] = None
    aliases: Optional[str] = None
    is_active: Optional[bool] = True


@admin_router.get("/masters/local-bodies")
def admin_list_local_bodies_master(
    district_id: Optional[int] = Query(None),
    body_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    include_inactive: bool = Query(True),
    deleted_filter: str = Query("ACTIVE_ONLY"),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.list_local_bodies_master(
        db, district_id=district_id, body_type=body_type, search=search, include_inactive=include_inactive, deleted_filter=deleted_filter
    )


@admin_router.post("/masters/local-bodies")
def admin_create_local_body_master(
    payload: LocalBodyMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.create_local_body_master(
            db, payload.district_id, payload.name_gu, payload.name_en,
            payload.body_type, payload.aliases, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/masters/local-bodies/{lb_id}")
def admin_update_local_body_master(
    lb_id: int,
    payload: LocalBodyMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.update_local_body_master(
            db, lb_id, payload.district_id, payload.name_gu, payload.name_en,
            payload.body_type, payload.aliases, payload.is_active, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.get("/masters/tp-schemes")
def admin_list_tp_schemes_master(
    district_id: Optional[int] = Query(None),
    taluka_id: Optional[int] = Query(None),
    local_body_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    include_inactive: bool = Query(True),
    deleted_filter: str = Query("ACTIVE_ONLY"),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.list_tp_schemes_master(
        db, district_id=district_id, taluka_id=taluka_id, local_body_id=local_body_id,
        search=search, include_inactive=include_inactive, deleted_filter=deleted_filter
    )


@admin_router.post("/masters/tp-schemes")
def admin_create_tp_scheme_master(
    payload: TPSchemeMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.create_tp_scheme_master(
            db, payload.district_id, payload.taluka_id, payload.local_body_id,
            payload.scheme_number, payload.name_gu, payload.name_en, payload.aliases, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/masters/tp-schemes/{tp_id}")
def admin_update_tp_scheme_master(
    tp_id: int,
    payload: TPSchemeMasterPayload,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.update_tp_scheme_master(
            db, tp_id, payload.district_id, payload.taluka_id, payload.local_body_id,
            payload.scheme_number, payload.name_gu, payload.name_en, payload.aliases,
            payload.is_active, admin.username, admin_user_id=admin.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class ReasonPayload(BaseModel):
    reason: Optional[str] = None


@admin_router.get("/masters/duplicates")
def admin_detect_master_duplicates(
    entity_type: str = Query("ALL"),
    district_id: Optional[int] = Query(None),
    taluka_id: Optional[int] = Query(None),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    return jantri_master.detect_master_duplicates(
        db, entity_type=entity_type, district_id=district_id, taluka_id=taluka_id
    )


@admin_router.get("/masters/{entity_type}/{entity_id}/dependencies")
def admin_get_master_dependencies(
    entity_type: str,
    entity_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.get_master_dependencies(db, entity_type, entity_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@admin_router.post("/masters/{entity_type}/{entity_id}/soft-delete")
def admin_soft_delete_master(
    entity_type: str,
    entity_id: int,
    payload: Optional[ReasonPayload] = None,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        reason = payload.reason if payload and payload.reason else "Admin soft delete"
        return jantri_master.soft_delete_master(db, entity_type, entity_id, reason, admin.username, admin_user_id=admin.id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@admin_router.get("/masters/{entity_type}/{entity_id}/restore-preview")
def admin_preview_restore_master(
    entity_type: str,
    entity_id: int,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        return jantri_master.preview_restore_master(db, entity_type, entity_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@admin_router.post("/masters/{entity_type}/{entity_id}/restore")
def admin_restore_master(
    entity_type: str,
    entity_id: int,
    payload: Optional[ReasonPayload] = None,
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    try:
        reason = payload.reason if payload and payload.reason else "Admin restore"
        return jantri_master.restore_master(db, entity_type, entity_id, reason, admin.username, admin_user_id=admin.id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@admin_router.get("/masters/merge-preview")
def admin_preview_merge_masters(
    entity_type: str = Query(...),
    source_id: int = Query(...),
    target_id: int = Query(...),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    """Phase 3C-1: Strictly read-only Merge Impact Preview."""
    try:
        return jantri_master.preview_merge_masters(db, entity_type, source_id, target_id)
    except ValueError as e:
        msg = str(e)
        code = 404 if "not found" in msg.lower() else 400
        raise HTTPException(status_code=code, detail=msg)


@admin_router.get("/masters/move-preview")
def admin_preview_move_master(
    entity_type: str = Query(...),
    source_id: int = Query(...),
    target_parent_id: int = Query(...),
    db: Session = Depends(database.get_db),
    admin: models.User = Depends(get_admin_user),
):
    """Phase 3C-1: Strictly read-only Move Impact Preview."""
    try:
        return jantri_master.preview_move_master(db, entity_type, source_id, target_parent_id)
    except ValueError as e:
        msg = str(e)
        code = 404 if "not found" in msg.lower() else 400
        raise HTTPException(status_code=code, detail=msg)
