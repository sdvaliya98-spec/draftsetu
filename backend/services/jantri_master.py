import csv
import io
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend import models


def _now():
    return datetime.now(timezone.utc)


def _norm(val: Optional[str]) -> str:
    return (val or "").strip()


# ---------------------------------------------------------------------------
# 1. DISTRICT MASTER
# ---------------------------------------------------------------------------

def _apply_deleted_filter(q, model_cls, deleted_filter: str = "ACTIVE_ONLY"):
    df = (deleted_filter or "ACTIVE_ONLY").upper()
    if df == "DELETED_ONLY":
        return q.filter(model_cls.is_deleted == True)
    if df == "ALL":
        return q
    return q.filter(model_cls.is_deleted == False)


def list_districts_master(db: Session, search: Optional[str] = None, include_inactive: bool = True, deleted_filter: str = "ACTIVE_ONLY") -> List[Dict[str, Any]]:
    q = _apply_deleted_filter(db.query(models.JantriDistrict), models.JantriDistrict, deleted_filter)
    if not include_inactive:
        q = q.filter(models.JantriDistrict.is_active == True)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            (models.JantriDistrict.name_gu.ilike(pat)) |
            (models.JantriDistrict.name_en.ilike(pat)) |
            (models.JantriDistrict.code.ilike(pat))
        )
    districts = q.order_by(models.JantriDistrict.name_en, models.JantriDistrict.id).all()

    tal_counts = dict(
        db.query(models.JantriTaluka.district_id, func.count(models.JantriTaluka.id))
        .group_by(models.JantriTaluka.district_id).all()
    )
    vil_counts = dict(
        db.query(models.JantriTaluka.district_id, func.count(models.JantriVillage.id))
        .join(models.JantriVillage, models.JantriVillage.taluka_id == models.JantriTaluka.id)
        .group_by(models.JantriTaluka.district_id).all()
    )
    map_counts = dict(
        db.query(models.JantriVillageMapping.district_id, func.count(models.JantriVillageMapping.id))
        .group_by(models.JantriVillageMapping.district_id).all()
    )

    return [
        {
            "id": d.id,
            "name_gu": d.name_gu,
            "name_en": d.name_en or "",
            "code": d.code or "",
            "is_active": bool(d.is_active if d.is_active is not None else True),
            "is_deleted": bool(getattr(d, "is_deleted", False)),
            "deleted_at": d.deleted_at.isoformat() if getattr(d, "deleted_at", None) else None,
            "deleted_by": getattr(d, "deleted_by", None) or "",
            "taluka_count": tal_counts.get(d.id, 0),
            "village_count": vil_counts.get(d.id, 0),
            "mapping_count": map_counts.get(d.id, 0),
        }
        for d in districts
    ]


def create_district_master(db: Session, name_gu: str, name_en: str, code: str, admin_user: str, admin_user_id: Optional[int] = None) -> Dict[str, Any]:
    ngu, nen, cd = _norm(name_gu), _norm(name_en), _norm(code).upper()
    if not ngu or not nen or not cd:
        raise ValueError("Gujarati name, English name, and District code are required.")

    dup = db.query(models.JantriDistrict).filter(
        (func.upper(models.JantriDistrict.code) == cd) |
        (func.lower(models.JantriDistrict.name_gu) == ngu.lower()) |
        (func.lower(models.JantriDistrict.name_en) == nen.lower())
    ).first()
    if dup:
        raise ValueError(f"Duplicate district code or name detected (matches #{dup.id}: {dup.name_en} / {dup.code}).")

    d = models.JantriDistrict(name_gu=ngu, name_en=nen, code=cd, is_active=True, updated_at=_now())
    db.add(d)
    db.flush()

    db.add(models.JantriAuditLog(
        entity_type="DISTRICT",
        entity_id=d.id,
        action="MASTER_DISTRICT_CREATE",
        performed_by=admin_user,
        performed_by_id=admin_user_id,
        performed_by_role="admin",
        details=f"Created district {nen} ({ngu}) [{cd}]",
        new_state=json.dumps({"id": d.id, "name_gu": ngu, "name_en": nen, "code": cd, "is_active": True}, ensure_ascii=False),
    ))
    db.commit()
    db.refresh(d)
    return {"id": d.id, "name_gu": d.name_gu, "name_en": d.name_en, "code": d.code, "is_active": d.is_active}


def update_district_master(
    db: Session, district_id: int, name_gu: Optional[str], name_en: Optional[str],
    code: Optional[str], is_active: Optional[bool], admin_user: str, admin_user_id: Optional[int] = None
) -> Dict[str, Any]:
    d = db.query(models.JantriDistrict).filter_by(id=district_id).first()
    if not d:
        raise ValueError("District not found.")

    prev = {"id": d.id, "name_gu": d.name_gu, "name_en": d.name_en, "code": d.code, "is_active": bool(d.is_active)}
    ngu = _norm(name_gu) if name_gu is not None else d.name_gu
    nen = _norm(name_en) if name_en is not None else (d.name_en or "")
    cd = _norm(code).upper() if code is not None else (d.code or "")

    if cd:
        dup = db.query(models.JantriDistrict).filter(
            models.JantriDistrict.id != district_id,
            (func.upper(models.JantriDistrict.code) == cd) |
            (func.lower(models.JantriDistrict.name_gu) == ngu.lower()) |
            (func.lower(models.JantriDistrict.name_en) == nen.lower())
        ).first()
        if dup:
            raise ValueError(f"Duplicate district code or name detected (matches #{dup.id}: {dup.name_en}).")

    d.name_gu = ngu
    d.name_en = nen
    d.code = cd or None
    if is_active is not None:
        d.is_active = bool(is_active)
    d.updated_at = _now()

    new_st = {"id": d.id, "name_gu": d.name_gu, "name_en": d.name_en, "code": d.code, "is_active": bool(d.is_active)}
    db.add(models.JantriAuditLog(
        entity_type="DISTRICT",
        entity_id=d.id,
        action="MASTER_DISTRICT_UPDATE",
        performed_by=admin_user,
        performed_by_id=admin_user_id,
        performed_by_role="admin",
        details=f"Updated district #{d.id} ({d.name_en})",
        previous_state=json.dumps(prev, ensure_ascii=False),
        new_state=json.dumps(new_st, ensure_ascii=False),
    ))
    db.commit()
    return new_st


# ---------------------------------------------------------------------------
# 2. TALUKA MASTER
# ---------------------------------------------------------------------------

def _find_matching_taluka_in_district(
    db: Session,
    district_id: int,
    *candidate_names: Optional[str],
    exclude_id: Optional[int] = None,
) -> Optional[models.JantriTaluka]:
    """Finds an existing non-deleted Taluka in district_id matching name_gu, name_en, or aliases."""
    targets = {re.sub(r"\s+", " ", (n or "").strip()).lower() for n in candidate_names if n and n.strip()}
    if not targets:
        return None
    q = db.query(models.JantriTaluka).filter(
        models.JantriTaluka.district_id == district_id,
        models.JantriTaluka.is_deleted == False,
    )
    if exclude_id is not None:
        q = q.filter(models.JantriTaluka.id != exclude_id)
    for tal in q.all():
        tokens = set()
        if tal.name_gu:
            tokens.add(re.sub(r"\s+", " ", tal.name_gu.strip()).lower())
        if tal.name_en:
            tokens.add(re.sub(r"\s+", " ", tal.name_en.strip()).lower())
        for al in (tal.aliases or "").split(","):
            if al.strip():
                tokens.add(re.sub(r"\s+", " ", al.strip()).lower())
        if targets & tokens:
            return tal
    return None


def _append_taluka_alias_if_missing(tal: models.JantriTaluka, raw_name: Optional[str]) -> bool:
    clean = _norm(raw_name)
    if not clean:
        return False
    clean_low = re.sub(r"\s+", " ", clean).lower()
    existing_tokens = {
        re.sub(r"\s+", " ", x.strip()).lower()
        for x in [tal.name_gu or "", tal.name_en or "", *(tal.aliases or "").split(",")]
        if x and x.strip()
    }
    if clean_low in existing_tokens:
        return False
    existing_list = [a.strip() for a in (tal.aliases or "").split(",") if a.strip()]
    tal.aliases = ", ".join(existing_list + [clean])
    tal.updated_at = _now()
    return True


def list_talukas_master(
    db: Session,
    district_id: Optional[int] = None,
    search: Optional[str] = None,
    include_inactive: bool = True,
    deleted_filter: str = "ACTIVE_ONLY",
    include_pdf_extracted: bool = False,
    source_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    q = _apply_deleted_filter(
        db.query(models.JantriTaluka, models.JantriDistrict).join(
            models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
        ),
        models.JantriTaluka,
        deleted_filter,
    )
    if district_id:
        q = q.filter(models.JantriTaluka.district_id == district_id)
    if not include_inactive:
        q = q.filter(models.JantriTaluka.is_active == True)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            (models.JantriTaluka.name_gu.ilike(pat)) |
            (models.JantriTaluka.name_en.ilike(pat)) |
            (models.JantriTaluka.aliases.ilike(pat))
        )
    rows = q.order_by(models.JantriDistrict.name_en, models.JantriTaluka.name_en, models.JantriTaluka.id).all()

    vil_counts = dict(
        db.query(models.JantriVillage.taluka_id, func.count(models.JantriVillage.id))
        .filter(models.JantriVillage.is_deleted == False)
        .group_by(models.JantriVillage.taluka_id).all()
    )
    map_counts = dict(
        db.query(models.JantriVillageMapping.taluka_id, func.count(models.JantriVillageMapping.id))
        .group_by(models.JantriVillageMapping.taluka_id).all()
    )
    manually_created_ids = {
        row[0]
        for row in db.query(models.JantriAuditLog.entity_id)
        .filter(
            models.JantriAuditLog.entity_type == "TALUKA",
            models.JantriAuditLog.action == "MASTER_TALUKA_CREATE",
            models.JantriAuditLog.entity_id.isnot(None),
        )
        .all()
    }

    master_items: List[Dict[str, Any]] = []
    for t, d in rows:
        src_type = "MANUALLY_ADDED" if t.id in manually_created_ids else "EXISTING_MASTER"
        src_label = "Manually Added" if src_type == "MANUALLY_ADDED" else "Existing Master"
        item = {
            "id": t.id,
            "row_key": f"master-{t.id}",
            "record_type": "MASTER",
            "source_type": src_type,
            "source_label": src_label,
            "mapping_status": "MASTER",
            "district_id": t.district_id,
            "district_name_gu": d.name_gu,
            "district_name_en": d.name_en or "",
            "raw_district_name": d.name_gu,
            "name_gu": t.name_gu,
            "name_en": t.name_en or "",
            "raw_taluka_name": None,
            "aliases": t.aliases or "",
            "is_active": bool(t.is_active if t.is_active is not None else True),
            "is_deleted": bool(getattr(t, "is_deleted", False)),
            "deleted_at": t.deleted_at.isoformat() if getattr(t, "deleted_at", None) else None,
            "deleted_by": getattr(t, "deleted_by", None) or "",
            "village_count": vil_counts.get(t.id, 0),
            "mapping_count": map_counts.get(t.id, 0),
            "unmapped_count": 0,
            "staging_id": None,
            "document_id": None,
            "document_title": None,
            "matched_master_id": t.id,
            "matched_master_name": f"{t.name_gu} ({t.name_en or t.name_gu})",
        }
        master_items.append(item)

    if not include_pdf_extracted:
        return master_items

    src_flt = (source_filter or "ALL").upper()
    if src_flt in ("MANUALLY_ADDED", "EXISTING_MASTER"):
        return [m for m in master_items if m["source_type"] == src_flt]

    combined: List[Dict[str, Any]] = [] if src_flt in ("PDF_EXTRACTED", "PENDING_MAPPING") else list(master_items)
    if deleted_filter == "DELETED_ONLY":
        return combined

    # Category A: PDF-Detected Taluka Records (never auto-assigned; raw names always preserved)
    dist_lookup = {d.id: d for d in db.query(models.JantriDistrict).all()}
    tal_lookup = {t.id: t for t in db.query(models.JantriTaluka).all()}
    search_low = search.strip().lower() if search and search.strip() else None

    st_rows = (
        db.query(models.JantriMasterStaging, models.JantriDocument)
        .join(models.JantriDocument, models.JantriMasterStaging.document_id == models.JantriDocument.id)
        .filter(
            models.JantriMasterStaging.entity_type == "TALUKA",
            models.JantriMasterStaging.status != "REJECTED",
        )
        .order_by(models.JantriMasterStaging.id.desc())
        .all()
    )

    seen_doc_raw_pairs = set()
    pdf_entries: List[Tuple[int, str, Optional[models.JantriMasterStaging], models.JantriDocument]] = []
    for st, doc in st_rows:
        key = (st.document_id, (st.raw_name_gu or "").strip())
        if key[1] and key not in seen_doc_raw_pairs:
            seen_doc_raw_pairs.add(key)
            pdf_entries.append((st.document_id, st.raw_name_gu.strip(), st, doc))

    # Also include any PDF raw talukas present directly in JantriVillageMapping without a staging row
    all_docs = {d.id: d for d in db.query(models.JantriDocument).all()}
    raw_map_pairs = (
        db.query(models.JantriVillageMapping.document_id, models.JantriVillageMapping.raw_taluka_name)
        .filter(
            models.JantriVillageMapping.raw_taluka_name.isnot(None),
            models.JantriVillageMapping.raw_taluka_name != "",
            models.JantriVillageMapping.raw_taluka_name != "અજ્ઞાત",
        )
        .distinct()
        .all()
    )
    for m_doc_id, m_raw_t in raw_map_pairs:
        clean_rt = (m_raw_t or "").strip()
        if not clean_rt or (m_doc_id, clean_rt) in seen_doc_raw_pairs:
            continue
        doc_obj = all_docs.get(m_doc_id)
        if not doc_obj:
            continue
        seen_doc_raw_pairs.add((m_doc_id, clean_rt))
        pdf_entries.append((m_doc_id, clean_rt, None, doc_obj))

    for p_doc_id, raw_t_name, st_obj, doc_obj in pdf_entries:
        doc_maps = (
            db.query(models.JantriVillageMapping)
            .filter(
                models.JantriVillageMapping.document_id == p_doc_id,
                models.JantriVillageMapping.raw_taluka_name == raw_t_name,
            )
            .all()
        )
        sample_map = doc_maps[0] if doc_maps else None
        eff_dist_id = (
            (st_obj.suggested_parent_id if st_obj and st_obj.suggested_parent_id else None)
            or (sample_map.district_id if sample_map and sample_map.district_id else None)
            or doc_obj.district_id
        )
        if district_id and eff_dist_id != district_id:
            continue

        dist_obj = dist_lookup.get(eff_dist_id) if eff_dist_id else None
        raw_d_name = (sample_map.raw_district_name if sample_map and sample_map.raw_district_name else None) or (dist_obj.name_gu if dist_obj else "અજ્ઞાત")

        distinct_villages = {
            (f"vid:{m.village_id}" if m.village_id else f"raw:{(m.raw_village_name or '').strip().lower()}")
            for m in doc_maps
            if m.village_id or (m.raw_village_name and m.raw_village_name != "અજ્ઞાત (Unidentified Page)")
        }
        map_cnt = len(doc_maps)
        unmapped_cnt = sum(1 for m in doc_maps if m.taluka_id is None)

        matched_mid = st_obj.matched_master_id if st_obj else None
        if matched_mid is None and doc_maps and unmapped_cnt == 0:
            t_ids = {m.taluka_id for m in doc_maps if m.taluka_id is not None}
            if len(t_ids) == 1:
                matched_mid = next(iter(t_ids))

        matched_tal = tal_lookup.get(matched_mid) if matched_mid else None
        if matched_tal and not getattr(matched_tal, "is_deleted", False):
            m_status = "MAPPED"
            matched_label = f"{matched_tal.name_gu} ({matched_tal.name_en or matched_tal.name_gu})"
        else:
            m_status = "PENDING_MAPPING"
            matched_mid = None
            matched_label = ""

        if src_flt == "PENDING_MAPPING" and m_status != "PENDING_MAPPING":
            continue

        raw_en = (st_obj.raw_name_en if st_obj and st_obj.raw_name_en else None) or raw_t_name
        if search_low:
            haystack = " ".join([
                raw_t_name,
                raw_en,
                matched_label,
                dist_obj.name_gu if dist_obj else "",
                (dist_obj.name_en or "") if dist_obj else "",
                raw_d_name or "",
            ]).lower()
            if search_low not in haystack:
                continue

        combined.append({
            "id": -(st_obj.id if st_obj else (p_doc_id * 100000 + abs(hash(raw_t_name)) % 99999)),
            "row_key": f"pdf-{p_doc_id}-{st_obj.id if st_obj else raw_t_name}",
            "record_type": "PDF_EXTRACTED",
            "source_type": "PDF_EXTRACTED",
            "source_label": "PDF Extracted",
            "mapping_status": m_status,
            "district_id": eff_dist_id,
            "district_name_gu": dist_obj.name_gu if dist_obj else raw_d_name,
            "district_name_en": (dist_obj.name_en or dist_obj.name_gu) if dist_obj else raw_d_name,
            "raw_district_name": raw_d_name,
            "name_gu": raw_t_name,
            "name_en": raw_en,
            "raw_taluka_name": raw_t_name,
            "aliases": "",
            "is_active": True,
            "is_deleted": False,
            "deleted_at": None,
            "deleted_by": "",
            "village_count": len(distinct_villages),
            "mapping_count": map_cnt,
            "unmapped_count": unmapped_cnt,
            "staging_id": st_obj.id if st_obj else None,
            "document_id": p_doc_id,
            "document_title": doc_obj.title or doc_obj.file_name,
            "matched_master_id": matched_mid,
            "matched_master_name": matched_label,
        })

    return combined


def create_taluka_master(
    db: Session, district_id: int, name_gu: str, name_en: str, aliases: Optional[str], admin_user: str, admin_user_id: Optional[int] = None
) -> Dict[str, Any]:
    dist = db.query(models.JantriDistrict).filter_by(id=district_id).first()
    if not dist:
        raise ValueError("Parent district not found.")
    ngu, nen = _norm(name_gu), _norm(name_en)
    if not ngu:
        raise ValueError("Gujarati Taluka name is required.")

    alias_tokens = [a.strip() for a in (_norm(aliases) or "").split(",") if a.strip()]
    dup = _find_matching_taluka_in_district(db, district_id, ngu, nen, *alias_tokens)
    if dup:
        raise ValueError(
            f"Taluka '{ngu}' matches existing Master Taluka '{dup.name_gu} ({dup.name_en})' in district {dist.name_en} (ID #{dup.id})."
        )

    t = models.JantriTaluka(
        district_id=district_id, name_gu=ngu, name_en=nen or ngu,
        aliases=_norm(aliases) or None, is_active=True, updated_at=_now()
    )
    db.add(t)
    db.flush()
    db.add(models.JantriAuditLog(
        entity_type="TALUKA", entity_id=t.id, action="MASTER_TALUKA_CREATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Created taluka {t.name_en} ({t.name_gu}) under {dist.name_en}",
        new_state=json.dumps({"id": t.id, "district_id": district_id, "name_gu": ngu, "name_en": t.name_en}, ensure_ascii=False),
    ))
    db.commit()
    return {
        "id": t.id,
        "district_id": t.district_id,
        "name_gu": t.name_gu,
        "name_en": t.name_en,
        "aliases": t.aliases or "",
        "is_active": True,
        "source_type": "MANUALLY_ADDED",
        "source_label": "Manually Added",
    }


def update_taluka_master(
    db: Session, taluka_id: int, district_id: Optional[int], name_gu: Optional[str],
    name_en: Optional[str], aliases: Optional[str], is_active: Optional[bool], admin_user: str, admin_user_id: Optional[int] = None
) -> Dict[str, Any]:
    t = db.query(models.JantriTaluka).filter_by(id=taluka_id).first()
    if not t:
        raise ValueError("Taluka not found.")
    prev = {"id": t.id, "district_id": t.district_id, "name_gu": t.name_gu, "name_en": t.name_en, "aliases": t.aliases, "is_active": bool(t.is_active)}

    target_dist = district_id if district_id is not None else t.district_id
    ngu = _norm(name_gu) if name_gu is not None else t.name_gu
    nen = _norm(name_en) if name_en is not None else (t.name_en or ngu)

    dup = db.query(models.JantriTaluka).filter(
        models.JantriTaluka.id != taluka_id,
        models.JantriTaluka.district_id == target_dist,
        func.lower(models.JantriTaluka.name_gu) == ngu.lower()
    ).first()
    if dup:
        raise ValueError(f"Another taluka '{ngu}' already exists in target district (ID #{dup.id}).")

    t.district_id = target_dist
    t.name_gu = ngu
    t.name_en = nen
    if aliases is not None:
        t.aliases = _norm(aliases) or None
    if is_active is not None:
        t.is_active = bool(is_active)
    t.updated_at = _now()

    new_st = {"id": t.id, "district_id": t.district_id, "name_gu": t.name_gu, "name_en": t.name_en, "aliases": t.aliases, "is_active": bool(t.is_active)}
    db.add(models.JantriAuditLog(
        entity_type="TALUKA", entity_id=t.id, action="MASTER_TALUKA_UPDATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Updated taluka #{t.id} ({t.name_en})",
        previous_state=json.dumps(prev, ensure_ascii=False),
        new_state=json.dumps(new_st, ensure_ascii=False),
    ))
    db.commit()
    return new_st


def map_pdf_taluka_to_master(
    db: Session,
    admin_user: str,
    admin_user_id: Optional[int] = None,
    staging_id: Optional[int] = None,
    document_id: Optional[int] = None,
    raw_taluka_name: Optional[str] = None,
    target_taluka_id: Optional[int] = None,
    create_new_master: bool = False,
    district_id: Optional[int] = None,
    name_gu: Optional[str] = None,
    name_en: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Explicitly maps a PDF-extracted raw Taluka to a canonical JantriTaluka master record.
    - Preserves raw PDF names, page ranges, approval_status, and is_published strictly unchanged.
    - Prevents duplicate JantriTaluka creation by reusing matching master/alias records in target district.
    """
    st_obj = None
    if staging_id is not None:
        st_obj = db.query(models.JantriMasterStaging).filter_by(id=staging_id, entity_type="TALUKA").first()
        if not st_obj:
            raise ValueError("PDF Taluka staging record not found.")

    eff_doc_id = document_id or (st_obj.document_id if st_obj else None)
    eff_raw_name = (raw_taluka_name or (st_obj.raw_name_gu if st_obj else "") or "").strip()
    if not eff_raw_name:
        raise ValueError("raw_taluka_name is required.")

    if eff_doc_id and not st_obj:
        st_obj = (
            db.query(models.JantriMasterStaging)
            .filter_by(document_id=eff_doc_id, entity_type="TALUKA", raw_name_gu=eff_raw_name)
            .first()
        )

    doc_obj = db.query(models.JantriDocument).filter_by(id=eff_doc_id).first() if eff_doc_id else None
    created_new = False

    if target_taluka_id is not None:
        target_tal = db.query(models.JantriTaluka).filter_by(id=target_taluka_id, is_deleted=False).first()
        if not target_tal:
            raise ValueError("Target Master Taluka not found or has been deleted.")
    elif create_new_master:
        eff_dist_id = district_id or (st_obj.suggested_parent_id if st_obj else None) or (doc_obj.district_id if doc_obj else None)
        if not eff_dist_id:
            raise ValueError("Parent district_id is required to create or link a Master Taluka.")
        dist_obj = db.query(models.JantriDistrict).filter_by(id=eff_dist_id, is_deleted=False).first()
        if not dist_obj:
            raise ValueError("Parent district not found or deleted.")
        ngu = _norm(name_gu) or eff_raw_name
        nen = _norm(name_en) or (st_obj.raw_name_en if st_obj and st_obj.raw_name_en else ngu)
        existing_tal = _find_matching_taluka_in_district(db, eff_dist_id, ngu, nen, eff_raw_name)
        if existing_tal:
            target_tal = existing_tal
        else:
            target_tal = models.JantriTaluka(
                district_id=eff_dist_id,
                name_gu=ngu,
                name_en=nen,
                aliases=eff_raw_name if eff_raw_name.lower() not in {ngu.lower(), nen.lower()} else None,
                is_active=True,
                is_deleted=False,
                updated_at=_now(),
            )
            db.add(target_tal)
            db.flush()
            created_new = True
    else:
        raise ValueError("Please select a target Master Taluka or enable create_new_master.")

    # Find matching unmapped JantriVillageMapping rows (preserve approval_status, is_published & raw_* intact)
    map_q = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.raw_taluka_name == eff_raw_name,
    )
    if eff_doc_id:
        map_q = map_q.filter(models.JantriVillageMapping.document_id == eff_doc_id)

    all_matching_maps = map_q.all()
    unmapped_rows = [m for m in all_matching_maps if m.taluka_id is None]

    for m in unmapped_rows:
        if m.district_id is not None and m.district_id != target_tal.district_id:
            raise ValueError(
                f"District mismatch on mapping #{m.id}: mapping district_id={m.district_id} "
                f"conflicts with target Taluka district_id={target_tal.district_id}."
            )

    prev_ids = [m.id for m in unmapped_rows]
    for m in unmapped_rows:
        m.taluka_id = target_tal.id
        if m.district_id is None:
            m.district_id = target_tal.district_id
        m.updated_at = _now()

    _append_taluka_alias_if_missing(target_tal, eff_raw_name)

    if st_obj:
        same_exact = eff_raw_name.strip().lower() in {
            (target_tal.name_gu or "").strip().lower(),
            (target_tal.name_en or "").strip().lower(),
        }
        st_obj.matched_master_id = target_tal.id
        st_obj.suggested_parent_id = target_tal.district_id
        st_obj.status = "APPROVED"
        st_obj.match_type = "EXACT" if same_exact else "ALIAS"
        st_obj.reviewed_by = admin_user
        st_obj.reviewed_at = _now()

    db.add(models.JantriAuditLog(
        document_id=eff_doc_id,
        entity_type="TALUKA",
        entity_id=target_tal.id,
        action="MASTER_TALUKA_MAP_PDF",
        performed_by=admin_user,
        performed_by_id=admin_user_id,
        performed_by_role="admin",
        details=(
            f"Mapped PDF raw taluka '{eff_raw_name}' -> Master Taluka #{target_tal.id} "
            f"({target_tal.name_gu} / {target_tal.name_en}); linked {len(unmapped_rows)} unmapped rows"
        ),
        previous_state=json.dumps({"raw_taluka_name": eff_raw_name, "unmapped_mapping_ids": prev_ids}, ensure_ascii=False),
        new_state=json.dumps({
            "target_taluka_id": target_tal.id,
            "target_district_id": target_tal.district_id,
            "created_new_master": created_new,
            "updated_mappings_count": len(unmapped_rows),
        }, ensure_ascii=False),
    ))
    db.commit()
    return {
        "success": True,
        "raw_taluka_name": eff_raw_name,
        "target_taluka_id": target_tal.id,
        "target_taluka_name_gu": target_tal.name_gu,
        "target_taluka_name_en": target_tal.name_en,
        "target_district_id": target_tal.district_id,
        "created_new_master": created_new,
        "updated_mappings_count": len(unmapped_rows),
        "total_matching_mappings": len(all_matching_maps),
    }


# ---------------------------------------------------------------------------
# 3. AREA / LOCALITY / TP SCHEME MASTER
# ---------------------------------------------------------------------------

def list_areas_master(
    db: Session, district_id: Optional[int] = None, taluka_id: Optional[int] = None,
    area_type: Optional[str] = None, search: Optional[str] = None, include_inactive: bool = True,
    limit: int = 300, page: Optional[int] = None, page_size: int = 100, deleted_filter: str = "ACTIVE_ONLY"
):
    q = _apply_deleted_filter(
        db.query(models.JantriVillage, models.JantriTaluka, models.JantriDistrict).join(
            models.JantriTaluka, models.JantriVillage.taluka_id == models.JantriTaluka.id
        ).join(
            models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
        ),
        models.JantriVillage,
        deleted_filter,
    )
    if district_id:
        q = q.filter(models.JantriTaluka.district_id == district_id)
    if taluka_id:
        q = q.filter(models.JantriVillage.taluka_id == taluka_id)
    if area_type and area_type != "ALL":
        q = q.filter(models.JantriVillage.area_type == area_type)
    if not include_inactive:
        q = q.filter(models.JantriVillage.is_active == True)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            (models.JantriVillage.name_gu.ilike(pat)) |
            (models.JantriVillage.name_en.ilike(pat)) |
            (models.JantriVillage.tp_scheme.ilike(pat)) |
            (models.JantriVillage.local_body.ilike(pat)) |
            (models.JantriVillage.aliases.ilike(pat))
        )

    ordered_q = q.order_by(models.JantriVillage.name_en, models.JantriVillage.id)
    total = ordered_q.count() if page is not None else None
    if page is not None:
        offset = (page - 1) * page_size
        rows = ordered_q.offset(offset).limit(page_size).all()
    else:
        rows = ordered_q.limit(limit).all()

    map_counts = dict(
        db.query(models.JantriVillageMapping.village_id, func.count(models.JantriVillageMapping.id))
        .filter(models.JantriVillageMapping.village_id != None)
        .group_by(models.JantriVillageMapping.village_id).all()
    )

    items = [
        {
            "id": v.id,
            "taluka_id": v.taluka_id,
            "taluka_name_gu": t.name_gu,
            "taluka_name_en": t.name_en or "",
            "district_id": d.id,
            "district_name_gu": d.name_gu,
            "district_name_en": d.name_en or "",
            "name_gu": v.name_gu,
            "name_en": v.name_en or "",
            "area_type": v.area_type or "RURAL",
            "local_body": v.local_body or "",
            "tp_scheme": v.tp_scheme or "",
            "aliases": v.aliases or "",
            "available_categories": v.available_categories or "",
            "is_active": bool(v.is_active if v.is_active is not None else True),
            "is_deleted": bool(getattr(v, "is_deleted", False)),
            "deleted_at": v.deleted_at.isoformat() if getattr(v, "deleted_at", None) else None,
            "deleted_by": getattr(v, "deleted_by", None) or "",
            "mapping_count": map_counts.get(v.id, 0),
        }
        for v, t, d in rows
    ]
    if page is not None:
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (total + page_size - 1) // page_size),
        }
    return items


def create_area_master(
    db: Session, taluka_id: int, name_gu: str, name_en: Optional[str],
    area_type: str, local_body: Optional[str], tp_scheme: Optional[str],
    aliases: Optional[str], admin_user: str, available_categories: Optional[str] = None,
    admin_user_id: Optional[int] = None
) -> Dict[str, Any]:
    tal = db.query(models.JantriTaluka).filter_by(id=taluka_id).first()
    if not tal:
        raise ValueError("Parent taluka not found.")
    ngu = _norm(name_gu)
    nen = _norm(name_en) or ngu
    if not ngu:
        raise ValueError("Area Gujarati name is required.")

    dup = db.query(models.JantriVillage).filter(
        models.JantriVillage.taluka_id == taluka_id,
        func.lower(models.JantriVillage.name_gu) == ngu.lower()
    ).first()
    if dup:
        raise ValueError(f"Area '{ngu}' already exists in taluka #{taluka_id} (ID #{dup.id}).")

    v = models.JantriVillage(
        taluka_id=taluka_id, name_gu=ngu, name_en=nen,
        area_type=area_type or "RURAL", local_body=_norm(local_body) or None,
        tp_scheme=_norm(tp_scheme) or None, aliases=_norm(aliases) or None,
        available_categories=_norm(available_categories) or None,
        is_active=True, updated_at=_now()
    )
    db.add(v)
    db.flush()
    db.add(models.JantriAuditLog(
        entity_type="AREA", entity_id=v.id, action="MASTER_AREA_CREATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Created area {nen} ({ngu}) under taluka #{taluka_id}",
        new_state=json.dumps({"id": v.id, "taluka_id": taluka_id, "name_gu": ngu, "area_type": v.area_type, "available_categories": v.available_categories}, ensure_ascii=False),
    ))
    db.commit()
    return {"id": v.id, "taluka_id": v.taluka_id, "name_gu": v.name_gu, "name_en": v.name_en, "area_type": v.area_type, "available_categories": v.available_categories or "", "is_active": True}


def update_area_master(
    db: Session, area_id: int, taluka_id: Optional[int], name_gu: Optional[str],
    name_en: Optional[str], area_type: Optional[str], local_body: Optional[str],
    tp_scheme: Optional[str], aliases: Optional[str], is_active: Optional[bool], admin_user: str,
    available_categories: Optional[str] = None, admin_user_id: Optional[int] = None
) -> Dict[str, Any]:
    v = db.query(models.JantriVillage).filter_by(id=area_id).first()
    if not v:
        raise ValueError("Area record not found.")
    prev = {
        "id": v.id, "taluka_id": v.taluka_id, "name_gu": v.name_gu, "name_en": v.name_en,
        "area_type": v.area_type, "local_body": v.local_body, "tp_scheme": v.tp_scheme,
        "aliases": v.aliases, "available_categories": v.available_categories, "is_active": bool(v.is_active)
    }

    target_tal = taluka_id if taluka_id is not None else v.taluka_id
    ngu = _norm(name_gu) if name_gu is not None else v.name_gu
    nen = _norm(name_en) if name_en is not None else (v.name_en or ngu)

    dup = db.query(models.JantriVillage).filter(
        models.JantriVillage.id != area_id,
        models.JantriVillage.taluka_id == target_tal,
        func.lower(models.JantriVillage.name_gu) == ngu.lower()
    ).first()
    if dup:
        raise ValueError(f"Another area '{ngu}' already exists in target taluka (ID #{dup.id}).")

    v.taluka_id = target_tal
    v.name_gu = ngu
    v.name_en = nen
    if area_type is not None:
        v.area_type = area_type
    if local_body is not None:
        v.local_body = _norm(local_body) or None
    if tp_scheme is not None:
        v.tp_scheme = _norm(tp_scheme) or None
    if aliases is not None:
        v.aliases = _norm(aliases) or None
    if available_categories is not None:
        v.available_categories = _norm(available_categories) or None
    if is_active is not None:
        v.is_active = bool(is_active)
    v.updated_at = _now()

    new_st = {
        "id": v.id, "taluka_id": v.taluka_id, "name_gu": v.name_gu, "name_en": v.name_en,
        "area_type": v.area_type, "local_body": v.local_body, "tp_scheme": v.tp_scheme,
        "aliases": v.aliases, "available_categories": v.available_categories, "is_active": bool(v.is_active)
    }
    db.add(models.JantriAuditLog(
        entity_type="AREA", entity_id=v.id, action="MASTER_AREA_UPDATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Updated area #{v.id} ({v.name_en})",
        previous_state=json.dumps(prev, ensure_ascii=False),
        new_state=json.dumps(new_st, ensure_ascii=False),
    ))
    db.commit()
    return new_st


# ---------------------------------------------------------------------------
# 4. BULK REMAPPING & TRANSACTIONAL ROLLBACK
# ---------------------------------------------------------------------------

def _resolve_or_create_target_village(db: Session, src_village: Optional[models.JantriVillage], raw_village_name: str, target_taluka_id: int) -> int:
    """Finds matching village in target_taluka_id by Gujarati/English name, or creates one safely without duplicates."""
    cand_gu = src_village.name_gu if src_village else raw_village_name
    cand_en = (src_village.name_en if src_village else raw_village_name) or cand_gu

    existing = db.query(models.JantriVillage).filter(
        models.JantriVillage.taluka_id == target_taluka_id,
        (func.lower(models.JantriVillage.name_gu) == cand_gu.lower()) |
        (func.lower(models.JantriVillage.name_en) == cand_en.lower())
    ).first()
    if existing:
        return existing.id

    nv = models.JantriVillage(
        taluka_id=target_taluka_id,
        name_gu=cand_gu,
        name_en=cand_en,
        area_type=src_village.area_type if src_village else "RURAL",
        local_body=src_village.local_body if src_village else None,
        tp_scheme=src_village.tp_scheme if src_village else None,
        is_active=True,
        updated_at=_now()
    )
    db.add(nv)
    db.flush()
    return nv.id


def _query_bulk_remap_rows(
    db: Session,
    source_district_id: Optional[int],
    source_taluka_id: Optional[int],
    source_raw_district_name: Optional[str] = None,
    source_raw_taluka_name: Optional[str] = None,
    document_id: Optional[int] = None,
    unresolved_only: bool = False,
):
    """Builds the ordered query for bulk remapping master or unresolved PDF-first rows."""
    q = db.query(models.JantriVillageMapping)
    if source_district_id is not None:
        q = q.filter(models.JantriVillageMapping.district_id == source_district_id)
    elif unresolved_only and source_taluka_id is None and not _norm(source_raw_district_name):
        q = q.filter(models.JantriVillageMapping.district_id == None)

    if source_taluka_id is not None:
        q = q.filter(models.JantriVillageMapping.taluka_id == source_taluka_id)
    elif unresolved_only:
        q = q.filter(models.JantriVillageMapping.taluka_id == None)

    if _norm(source_raw_district_name):
        q = q.filter(func.lower(func.trim(models.JantriVillageMapping.raw_district_name)) == _norm(source_raw_district_name).lower())
    if _norm(source_raw_taluka_name):
        q = q.filter(func.lower(func.trim(models.JantriVillageMapping.raw_taluka_name)) == _norm(source_raw_taluka_name).lower())
    if document_id is not None:
        q = q.filter(models.JantriVillageMapping.document_id == document_id)

    return q.order_by(models.JantriVillageMapping.document_id, models.JantriVillageMapping.pdf_start_page)


def preview_bulk_remap(
    db: Session,
    source_district_id: Optional[int],
    source_taluka_id: Optional[int],
    target_district_id: int,
    target_taluka_id: Optional[int] = None,
    new_taluka_name_gu: Optional[str] = None,
    new_taluka_name_en: Optional[str] = None,
    exclude_mapping_ids: Optional[List[int]] = None,
    source_raw_district_name: Optional[str] = None,
    source_raw_taluka_name: Optional[str] = None,
    document_id: Optional[int] = None,
    unresolved_only: bool = False,
) -> Dict[str, Any]:
    src_dist = None
    src_tal = None
    if source_district_id is not None:
        src_dist = db.query(models.JantriDistrict).filter_by(id=source_district_id).first()
        if not src_dist:
            raise ValueError("Invalid source District selection.")
    if source_taluka_id is not None:
        tal_q = db.query(models.JantriTaluka).filter_by(id=source_taluka_id)
        if source_district_id is not None:
            tal_q = tal_q.filter_by(district_id=source_district_id)
        src_tal = tal_q.first()
        if not src_tal:
            raise ValueError("Invalid source Taluka selection.")

    has_raw_filter = bool(_norm(source_raw_district_name) or _norm(source_raw_taluka_name) or document_id is not None or unresolved_only)
    if source_taluka_id is None and not has_raw_filter:
        raise ValueError("Specify source Taluka ID or raw PDF source criteria (district/taluka/document).")

    tgt_dist = db.query(models.JantriDistrict).filter_by(id=target_district_id).first()
    if not tgt_dist:
        raise ValueError("Invalid target District selection.")

    tgt_tal = None
    if target_taluka_id:
        tgt_tal = db.query(models.JantriTaluka).filter_by(id=target_taluka_id, district_id=target_district_id).first()
        if not tgt_tal:
            raise ValueError("Target taluka does not belong to target district.")
    elif not _norm(new_taluka_name_gu):
        raise ValueError("Select an existing target Taluka or provide a new Taluka name.")

    exclude_set = set(exclude_mapping_ids or [])
    rows = _query_bulk_remap_rows(
        db,
        source_district_id=source_district_id,
        source_taluka_id=source_taluka_id,
        source_raw_district_name=source_raw_district_name,
        source_raw_taluka_name=source_raw_taluka_name,
        document_id=document_id,
        unresolved_only=unresolved_only,
    ).all()

    docs_summary: Dict[int, Dict[str, Any]] = {}
    items = []
    conflicts = []

    for m in rows:
        doc = m.document
        cat = m.category
        is_excl = m.id in exclude_set
        if not is_excl:
            d_entry = docs_summary.setdefault(m.document_id, {
                "document_id": m.document_id,
                "file_name": doc.file_name if doc else "",
                "area_type": m.area_type or "RURAL",
                "category_code": cat.code if cat else "",
                "count": 0,
            })
            d_entry["count"] += 1

        # Check potential conflict in target taluka for same document + page/village
        if tgt_tal and m.village_id:
            v_obj = m.village
            cand_gu = v_obj.name_gu if v_obj else m.raw_village_name
            dup_in_tgt = db.query(models.JantriVillageMapping).filter(
                models.JantriVillageMapping.document_id == m.document_id,
                models.JantriVillageMapping.taluka_id == tgt_tal.id,
                func.lower(models.JantriVillageMapping.raw_village_name) == cand_gu.lower(),
                models.JantriVillageMapping.id != m.id
            ).first()
            if dup_in_tgt:
                conflicts.append({"mapping_id": m.id, "conflicting_mapping_id": dup_in_tgt.id, "village": cand_gu})

        items.append({
            "mapping_id": m.id,
            "document_id": m.document_id,
            "file_name": doc.file_name if doc else "",
            "area_type": m.area_type or "RURAL",
            "category_code": cat.code if cat else "",
            "raw_district_name": m.raw_district_name,
            "raw_taluka_name": m.raw_taluka_name,
            "raw_village_name": m.raw_village_name,
            "tp_scheme": m.tp_scheme,
            "pdf_start_page": m.pdf_start_page,
            "pdf_end_page": m.pdf_end_page,
            "is_published": bool(m.is_published),
            "approval_status": m.approval_status,
            "excluded": is_excl,
        })

    return {
        "source": {
            "district_id": src_dist.id if src_dist else source_district_id,
            "district_name": (src_dist.name_en or src_dist.name_gu) if src_dist else (_norm(source_raw_district_name) or "Unresolved"),
            "taluka_id": src_tal.id if src_tal else source_taluka_id,
            "taluka_name": (src_tal.name_en or src_tal.name_gu) if src_tal else (_norm(source_raw_taluka_name) or "Unresolved"),
        },
        "target": {
            "district_id": tgt_dist.id,
            "district_name": tgt_dist.name_en,
            "taluka_id": tgt_tal.id if tgt_tal else None,
            "taluka_name": (tgt_tal.name_en or tgt_tal.name_gu) if tgt_tal else _norm(new_taluka_name_en or new_taluka_name_gu),
            "will_create_taluka": tgt_tal is None,
        },
        "total_matched": len(rows),
        "total_excluded": sum(1 for x in items if x["excluded"]),
        "total_to_remap": sum(1 for x in items if not x["excluded"]),
        "documents_affected": list(docs_summary.values()),
        "conflicts": conflicts,
        "items": items,
    }


def execute_bulk_remap(
    db: Session,
    source_district_id: Optional[int],
    source_taluka_id: Optional[int],
    target_district_id: int,
    target_taluka_id: Optional[int],
    new_taluka_name_gu: Optional[str],
    new_taluka_name_en: Optional[str],
    exclude_mapping_ids: Optional[List[int]],
    admin_user: str,
    source_raw_district_name: Optional[str] = None,
    source_raw_taluka_name: Optional[str] = None,
    document_id: Optional[int] = None,
    unresolved_only: bool = False,
) -> Dict[str, Any]:
    preview = preview_bulk_remap(
        db, source_district_id, source_taluka_id, target_district_id,
        target_taluka_id, new_taluka_name_gu, new_taluka_name_en, exclude_mapping_ids,
        source_raw_district_name=source_raw_district_name,
        source_raw_taluka_name=source_raw_taluka_name,
        document_id=document_id,
        unresolved_only=unresolved_only,
    )
    if preview["total_to_remap"] == 0:
        raise ValueError("No eligible mappings to remap after exclusions.")

    batch_id = f"REMAP_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6].upper()}"
    exclude_set = set(exclude_mapping_ids or [])

    try:
        tgt_tal_id = preview["target"]["taluka_id"]
        if not tgt_tal_id:
            created = create_taluka_master(db, target_district_id, new_taluka_name_gu, new_taluka_name_en, None, admin_user)
            tgt_tal_id = created["id"]

        mappings = _query_bulk_remap_rows(
            db,
            source_district_id=source_district_id,
            source_taluka_id=source_taluka_id,
            source_raw_district_name=source_raw_district_name,
            source_raw_taluka_name=source_raw_taluka_name,
            document_id=document_id,
            unresolved_only=unresolved_only,
        ).all()

        remapped_count = 0
        for m in mappings:
            if m.id in exclude_set:
                continue

            prev_state = {
                "district_id": m.district_id,
                "taluka_id": m.taluka_id,
                "village_id": m.village_id,
                "admin_status": m.admin_status or "ACTIVE",
            }
            new_village_id = m.village_id
            if m.village_id:
                new_village_id = _resolve_or_create_target_village(db, m.village, m.raw_village_name, tgt_tal_id)

            # Update ONLY current administrative classification; NEVER overwrite raw_* or page ranges or publish flags!
            m.district_id = target_district_id
            m.taluka_id = tgt_tal_id
            m.village_id = new_village_id
            m.admin_status = "REMAPPED"
            m.updated_at = _now()

            new_state = {
                "district_id": target_district_id,
                "taluka_id": tgt_tal_id,
                "village_id": new_village_id,
                "admin_status": "REMAPPED",
            }
            db.add(models.JantriAuditLog(
                mapping_id=m.id,
                document_id=m.document_id,
                batch_id=batch_id,
                entity_type="MAPPING",
                entity_id=m.id,
                action="BULK_REMAP",
                performed_by=admin_user,
                details=f"Bulk remapped from {preview['source']['district_name']}/{preview['source']['taluka_name']} to District #{target_district_id}/Taluka #{tgt_tal_id}. Original PDF metadata preserved.",
                previous_state=json.dumps(prev_state),
                new_state=json.dumps(new_state),
            ))
            remapped_count += 1

        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "status": "success",
        "batch_id": batch_id,
        "remapped_count": remapped_count,
        "excluded_count": len(exclude_set),
        "target_district_id": target_district_id,
        "target_taluka_id": tgt_tal_id,
    }


def list_remap_batches(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(
        models.JantriAuditLog.batch_id,
        models.JantriAuditLog.performed_by,
        func.min(models.JantriAuditLog.created_at),
        func.count(models.JantriAuditLog.id),
    ).filter(
        models.JantriAuditLog.batch_id != None,
        models.JantriAuditLog.action == "BULK_REMAP"
    ).group_by(
        models.JantriAuditLog.batch_id, models.JantriAuditLog.performed_by
    ).order_by(func.min(models.JantriAuditLog.created_at).desc()).all()

    rolled_back_batches = {
        r[0] for r in db.query(models.JantriAuditLog.batch_id).filter(
            models.JantriAuditLog.action == "BULK_REMAP_ROLLBACK"
        ).distinct().all()
    }

    return [
        {
            "batch_id": b_id,
            "performed_by": user,
            "created_at": dt.isoformat() if dt else None,
            "affected_count": cnt,
            "is_rolled_back": b_id in rolled_back_batches,
        }
        for b_id, user, dt, cnt in rows
    ]


def rollback_remap_batch(db: Session, batch_id: str, admin_user: str) -> Dict[str, Any]:
    already = db.query(models.JantriAuditLog).filter_by(batch_id=batch_id, action="BULK_REMAP_ROLLBACK").first()
    if already:
        raise ValueError(f"Batch {batch_id} has already been rolled back.")

    logs = db.query(models.JantriAuditLog).filter_by(batch_id=batch_id, action="BULK_REMAP").all()
    if not logs:
        raise ValueError(f"No bulk remap records found for batch {batch_id}.")

    restored_count = 0
    try:
        for log in logs:
            if not log.mapping_id or not log.previous_state:
                continue
            prev = json.loads(log.previous_state)
            m = db.query(models.JantriVillageMapping).filter_by(id=log.mapping_id).first()
            if not m:
                continue
            cur_state = {
                "district_id": m.district_id,
                "taluka_id": m.taluka_id,
                "village_id": m.village_id,
                "admin_status": m.admin_status,
                "detection_confidence": m.detection_confidence,
            }
            m.district_id = prev["district_id"]
            m.taluka_id = prev["taluka_id"]
            m.village_id = prev["village_id"]
            m.admin_status = prev.get("admin_status", "ACTIVE")
            if prev.get("detection_confidence"):
                m.detection_confidence = prev["detection_confidence"]
            m.updated_at = _now()

            db.add(models.JantriAuditLog(
                mapping_id=m.id,
                document_id=m.document_id,
                batch_id=batch_id,
                entity_type="MAPPING",
                entity_id=m.id,
                action="BULK_REMAP_ROLLBACK",
                performed_by=admin_user,
                details=f"Rolled back batch {batch_id}",
                previous_state=json.dumps(cur_state),
                new_state=log.previous_state,
            ))
            restored_count += 1
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"status": "success", "batch_id": batch_id, "restored_count": restored_count}


# ---------------------------------------------------------------------------
# 5. CSV IMPORT & EXPORT (ID / CODE MATCHING)
# ---------------------------------------------------------------------------

CSV_HEADERS = [
    "district_id", "district_code", "district_name_gu", "district_name_en", "district_active",
    "taluka_id", "taluka_name_gu", "taluka_name_en", "taluka_aliases", "taluka_active"
]


def export_masters_csv(db: Session, district_id: Optional[int] = None) -> str:
    q = db.query(models.JantriTaluka, models.JantriDistrict).join(
        models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
    ).filter(models.JantriTaluka.is_deleted == False, models.JantriDistrict.is_deleted == False)
    if district_id:
        q = q.filter(models.JantriDistrict.id == district_id)
    rows = q.order_by(models.JantriDistrict.id, models.JantriTaluka.id).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADERS)
    for t, d in rows:
        writer.writerow([
            d.id, d.code or "", d.name_gu, d.name_en or "", int(bool(d.is_active)),
            t.id, t.name_gu, t.name_en or "", t.aliases or "", int(bool(t.is_active))
        ])
    return "\ufeff" + buf.getvalue()


def get_import_template_csv() -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADERS)
    writer.writerow(["29", "GJ-33", "બોટાદ", "Botad", "1", "231", "બરવાળા", "Barwala", "BARWALA", "1"])
    return "\ufeff" + buf.getvalue()


def preview_csv_import(db: Session, csv_text: str) -> Dict[str, Any]:
    clean_text = csv_text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(clean_text))
    valid_changes = []
    invalid_rows = []
    seen_taluka_ids = set()
    duplicates = []

    for idx, row in enumerate(reader, start=2):
        try:
            d_id = int(row["district_id"]) if _norm(row.get("district_id")) else None
            t_id = int(row["taluka_id"]) if _norm(row.get("taluka_id")) else None
        except ValueError:
            invalid_rows.append({"line": idx, "reason": "Non-integer district_id or taluka_id", "row": row})
            continue

        d_code = _norm(row.get("district_code")).upper()
        d = db.query(models.JantriDistrict).filter_by(id=d_id).first() if d_id else (
            db.query(models.JantriDistrict).filter(func.upper(models.JantriDistrict.code) == d_code).first() if d_code else None
        )
        if not d:
            invalid_rows.append({"line": idx, "reason": "Matching district_id or district_code not found", "row": row})
            continue

        if t_id:
            if t_id in seen_taluka_ids:
                duplicates.append({"line": idx, "taluka_id": t_id, "reason": "Duplicate taluka_id in CSV"})
                continue
            seen_taluka_ids.add(t_id)
            t = db.query(models.JantriTaluka).filter_by(id=t_id).first()
            if not t:
                invalid_rows.append({"line": idx, "reason": f"taluka_id {t_id} not found", "row": row})
                continue
            valid_changes.append({
                "line": idx,
                "action": "UPDATE_TALUKA",
                "taluka_id": t.id,
                "old_district_id": t.district_id,
                "new_district_id": d.id,
                "taluka_name_gu": _norm(row.get("taluka_name_gu")) or t.name_gu,
                "taluka_name_en": _norm(row.get("taluka_name_en")) or t.name_en,
                "taluka_aliases": _norm(row.get("taluka_aliases")),
                "taluka_active": _norm(row.get("taluka_active")) != "0",
            })
        else:
            ngu = _norm(row.get("taluka_name_gu"))
            if not ngu:
                invalid_rows.append({"line": idx, "reason": "taluka_name_gu required for new taluka", "row": row})
                continue
            valid_changes.append({
                "line": idx,
                "action": "CREATE_TALUKA",
                "taluka_id": None,
                "new_district_id": d.id,
                "taluka_name_gu": ngu,
                "taluka_name_en": _norm(row.get("taluka_name_en")) or ngu,
                "taluka_aliases": _norm(row.get("taluka_aliases")),
                "taluka_active": _norm(row.get("taluka_active")) != "0",
            })

    return {
        "valid_count": len(valid_changes),
        "duplicate_count": len(duplicates),
        "invalid_count": len(invalid_rows),
        "valid_changes": valid_changes,
        "duplicates": duplicates,
        "invalid_rows": invalid_rows,
    }


def apply_csv_import(db: Session, csv_text: str, admin_user: str) -> Dict[str, Any]:
    preview = preview_csv_import(db, csv_text)
    if preview["invalid_count"] > 0 or preview["duplicate_count"] > 0:
        raise ValueError(f"CSV validation failed ({preview['invalid_count']} invalid, {preview['duplicate_count']} duplicates).")

    batch_id = f"CSV_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6].upper()}"
    updated, created = 0, 0
    try:
        for ch in preview["valid_changes"]:
            if ch["action"] == "UPDATE_TALUKA":
                update_taluka_master(
                    db, ch["taluka_id"], ch["new_district_id"], ch["taluka_name_gu"],
                    ch["taluka_name_en"], ch["taluka_aliases"], ch["taluka_active"], admin_user
                )
                updated += 1
            else:
                create_taluka_master(
                    db, ch["new_district_id"], ch["taluka_name_gu"],
                    ch["taluka_name_en"], ch["taluka_aliases"], admin_user
                )
                created += 1
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"status": "success", "batch_id": batch_id, "updated": updated, "created": created}


# ---------------------------------------------------------------------------
# 6. DISTRICT-WISE JANTRI AVAILABILITY MANAGEMENT
# ---------------------------------------------------------------------------

AVAILABILITY_CATEGORY_META = {
    "RURAL_AGRI": {"area_type": "RURAL", "category_id": 1, "label_gu": "ગ્રામ્ય ખેતી", "label_en": "Rural Agriculture"},
    "RURAL_NA": {"area_type": "RURAL", "category_id": 2, "label_gu": "ગ્રામ્ય બિનખેતી", "label_en": "Rural Non-Agriculture"},
    "NAGARPALIKA_COMBINED": {"area_type": "NAGARPALIKA", "category_id": 3, "label_gu": "નગરપાલિકા સંયુક્ત", "label_en": "Nagarpalika Combined"},
    "NAGARPALIKA_NA": {"area_type": "NAGARPALIKA", "category_id": 2, "label_gu": "નગરપાલિકા બિનખેતી", "label_en": "Nagarpalika Non-Agriculture"},
    "CORPORATION_URBAN": {"area_type": "CORPORATION", "category_id": 4, "label_gu": "મહાનગરપાલિકા / સત્તામંડળ", "label_en": "Corporation / Authority"},
}


def resolve_availability_key(area_type: str, category_code: Optional[str]) -> Optional[str]:
    at = (area_type or "RURAL").upper()
    cc = (category_code or "").upper()
    if at == "RURAL":
        return "RURAL_NA" if cc == "NON_AGRICULTURE" else "RURAL_AGRI"
    if at == "NAGARPALIKA":
        return "NAGARPALIKA_NA" if cc == "NON_AGRICULTURE" else "NAGARPALIKA_COMBINED"
    if at == "CORPORATION":
        return "CORPORATION_URBAN"
    return None


def get_district_availability_matrix(db: Session, search: Optional[str] = None, category_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    dq = db.query(models.JantriDistrict)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        dq = dq.filter(
            (models.JantriDistrict.name_gu.ilike(pat)) |
            (models.JantriDistrict.name_en.ilike(pat)) |
            (models.JantriDistrict.code.ilike(pat))
        )
    districts = dq.order_by(models.JantriDistrict.name_en, models.JantriDistrict.id).all()

    avail_rows = db.query(models.JantriDistrictAvailability).all()
    avail_map = {(a.district_id, a.category_key): a for a in avail_rows}

    docs = db.query(models.JantriDocument).all()
    doc_map: Dict[tuple, models.JantriDocument] = {}
    for doc in docs:
        key = resolve_availability_key(doc.area_type or "RURAL", doc.category.code if doc.category else None)
        if doc.district_id and key:
            doc_map[(doc.district_id, key)] = doc

    # Aggregate mapping stats per (district_id, availability_key) using category code normalization
    m_stats = db.query(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
        func.count(models.JantriVillageMapping.id),
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).group_by(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
    ).all()
    m_counts: Dict[tuple, int] = {}
    for d_id, row_at, cat_code, cnt in m_stats:
        k = resolve_availability_key(row_at or "RURAL", cat_code)
        if d_id and k:
            m_counts[(d_id, k)] = m_counts.get((d_id, k), 0) + cnt

    a_stats = db.query(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
        func.count(models.JantriVillageMapping.id),
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).filter(models.JantriVillageMapping.approval_status == "Approved").group_by(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
    ).all()
    a_counts: Dict[tuple, int] = {}
    for d_id, row_at, cat_code, cnt in a_stats:
        k = resolve_availability_key(row_at or "RURAL", cat_code)
        if d_id and k:
            a_counts[(d_id, k)] = a_counts.get((d_id, k), 0) + cnt

    p_stats = db.query(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
        func.count(models.JantriVillageMapping.id),
    ).join(
        models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
    ).outerjoin(
        models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
    ).filter(
        models.JantriVillageMapping.is_published == True,
        models.JantriVillageMapping.approval_status == "Approved",
        models.JantriDocument.scan_status == "COMPLETED",
    ).group_by(
        models.JantriVillageMapping.district_id,
        models.JantriVillageMapping.area_type,
        models.JantriCategory.code,
    ).all()
    p_counts: Dict[tuple, int] = {}
    for d_id, row_at, cat_code, cnt in p_stats:
        k = resolve_availability_key(row_at or "RURAL", cat_code)
        if d_id and k:
            p_counts[(d_id, k)] = p_counts.get((d_id, k), 0) + cnt

    result = []
    for d in districts:
        cats_obj = {}
        total_docs = 0
        total_published = 0
        av_np_na = avail_map.get((d.id, "NAGARPALIKA_NA"))
        np_na_enabled = bool(av_np_na.is_enabled) if av_np_na else False
        np_combined_pub = p_counts.get((d.id, "NAGARPALIKA_COMBINED"), 0)
        np_na_pub = p_counts.get((d.id, "NAGARPALIKA_NA"), 0)

        for key, meta in AVAILABILITY_CATEGORY_META.items():
            av = avail_map.get((d.id, key))
            doc = doc_map.get((d.id, key))
            mc = m_counts.get((d.id, key), 0)
            ac = a_counts.get((d.id, key), 0)
            pc = p_counts.get((d.id, key), 0)
            if doc:
                total_docs += 1
            total_published += pc

            effective_enabled = bool(av.is_enabled) if av else False
            if key == "NAGARPALIKA_COMBINED" and not effective_enabled and np_na_enabled and np_combined_pub > 0 and np_na_pub == 0:
                effective_enabled = True

            cats_obj[key] = {
                "category_key": key,
                "label_gu": meta["label_gu"],
                "label_en": meta["label_en"],
                "is_enabled": effective_enabled,
                "pdf_uploaded": bool(doc),
                "document_id": doc.id if doc else None,
                "file_name": doc.file_name if doc else None,
                "scan_status": doc.scan_status if doc else "NOT_UPLOADED",
                "mapping_count": mc,
                "approved_count": ac,
                "published_count": pc,
                "last_updated": (av.updated_at.isoformat() if av and av.updated_at else None) or (doc.updated_at.isoformat() if doc and doc.updated_at else None),
            }

        if category_filter and category_filter in AVAILABILITY_CATEGORY_META:
            cf = cats_obj[category_filter]
            if not cf["is_enabled"] and not cf["pdf_uploaded"]:
                continue

        result.append({
            "district_id": d.id,
            "code": d.code or "",
            "name_gu": d.name_gu,
            "name_en": d.name_en or "",
            "is_active": bool(d.is_active if d.is_active is not None else True),
            "uploaded_documents": total_docs,
            "published_mappings": total_published,
            "categories": cats_obj,
        })
    return result


def set_district_availability(db: Session, district_id: int, category_key: str, is_enabled: bool, admin_user: str) -> Dict[str, Any]:
    if category_key not in AVAILABILITY_CATEGORY_META:
        raise ValueError(f"Invalid category_key: {category_key}")
    dist = db.query(models.JantriDistrict).filter_by(id=district_id).first()
    if not dist:
        raise ValueError("District not found.")

    av = db.query(models.JantriDistrictAvailability).filter_by(district_id=district_id, category_key=category_key).first()
    prev_val = bool(av.is_enabled) if av else False
    if not av:
        av = models.JantriDistrictAvailability(
            district_id=district_id, category_key=category_key, is_enabled=bool(is_enabled),
            updated_by=admin_user, updated_at=_now()
        )
        db.add(av)
    else:
        av.is_enabled = bool(is_enabled)
        av.updated_by = admin_user
        av.updated_at = _now()

    db.add(models.JantriAuditLog(
        entity_type="DISTRICT_AVAILABILITY",
        entity_id=district_id,
        action="AVAILABILITY_TOGGLE",
        performed_by=admin_user,
        details=f"Set {dist.name_en} [{category_key}] enabled={bool(is_enabled)}",
        previous_state=json.dumps({"district_id": district_id, "category_key": category_key, "is_enabled": prev_val}),
        new_state=json.dumps({"district_id": district_id, "category_key": category_key, "is_enabled": bool(is_enabled)}),
    ))
    db.commit()
    return {"district_id": district_id, "category_key": category_key, "is_enabled": bool(is_enabled)}


def is_category_enabled_for_district(db: Session, district_id: int, area_type: str, category_code: Optional[str]) -> bool:
    key = resolve_availability_key(area_type, category_code)
    if not key:
        return True
    av = db.query(models.JantriDistrictAvailability).filter_by(district_id=district_id, category_key=key).first()
    if av and av.is_enabled:
        return True

    # Compatibility guard: if Nagarpalika was enabled under NAGARPALIKA_NA (e.g. doc category_id=2)
    # while published approved mappings exist under COMBINED (with 0 published NAGARPALIKA_NA mappings),
    # treat NAGARPALIKA_COMBINED as enabled without altering any DB rows.
    if key == "NAGARPALIKA_COMBINED":
        av_na = db.query(models.JantriDistrictAvailability).filter_by(
            district_id=district_id, category_key="NAGARPALIKA_NA"
        ).first()
        if av_na and av_na.is_enabled:
            has_published_combined = db.query(models.JantriVillageMapping.id).join(
                models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
            ).outerjoin(
                models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
            ).filter(
                models.JantriVillageMapping.district_id == district_id,
                models.JantriVillageMapping.area_type == "NAGARPALIKA",
                models.JantriVillageMapping.is_published == True,
                models.JantriVillageMapping.approval_status == "Approved",
                models.JantriDocument.scan_status == "COMPLETED",
                (models.JantriCategory.code == "COMBINED") | (models.JantriVillageMapping.category_id == 3) | (models.JantriVillageMapping.category_id == None),
            ).first() is not None
            has_published_na = db.query(models.JantriVillageMapping.id).join(
                models.JantriDocument, models.JantriVillageMapping.document_id == models.JantriDocument.id
            ).join(
                models.JantriCategory, models.JantriVillageMapping.category_id == models.JantriCategory.id
            ).filter(
                models.JantriVillageMapping.district_id == district_id,
                models.JantriVillageMapping.area_type == "NAGARPALIKA",
                models.JantriVillageMapping.is_published == True,
                models.JantriVillageMapping.approval_status == "Approved",
                models.JantriDocument.scan_status == "COMPLETED",
                models.JantriCategory.code == "NON_AGRICULTURE",
            ).first() is not None
            if has_published_combined and not has_published_na:
                return True

    return False


# ---------------------------------------------------------------------------
# 6. PDF-FIRST MASTER EXTRACTION STAGING & APPROVAL
# ---------------------------------------------------------------------------

def _resolve_matched_master_name(db: Session, entity_type: str, master_id: Optional[int]) -> str:
    if not master_id:
        return ""
    if entity_type == "TALUKA":
        obj = db.query(models.JantriTaluka).filter_by(id=master_id).first()
        return f"{obj.name_gu} ({obj.name_en})" if obj else ""
    if entity_type == "VILLAGE":
        obj = db.query(models.JantriVillage).filter_by(id=master_id).first()
        return f"{obj.name_gu} ({obj.name_en})" if obj else ""
    if entity_type == "LOCAL_BODY":
        obj = db.query(models.JantriLocalBody).filter_by(id=master_id).first()
        return f"{obj.name_gu} ({obj.name_en})" if obj else ""
    if entity_type == "TP_SCHEME":
        obj = db.query(models.JantriTPScheme).filter_by(id=master_id).first()
        return f"{obj.name_gu} ({obj.name_en})" if obj else ""
    return ""


def list_staging_candidates(
    db: Session,
    document_id: Optional[int] = None,
    entity_type: Optional[str] = None,
    status: Optional[str] = None,
    match_type: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    q = db.query(models.JantriMasterStaging, models.JantriDocument).join(
        models.JantriDocument, models.JantriMasterStaging.document_id == models.JantriDocument.id
    )
    if document_id:
        q = q.filter(models.JantriMasterStaging.document_id == document_id)
    if entity_type and entity_type != "ALL":
        q = q.filter(models.JantriMasterStaging.entity_type == entity_type)
    if status and status != "ALL":
        q = q.filter(models.JantriMasterStaging.status == status)
    if match_type and match_type != "ALL":
        q = q.filter(models.JantriMasterStaging.match_type == match_type)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            (models.JantriMasterStaging.raw_name_gu.ilike(pat)) |
            (models.JantriMasterStaging.raw_name_en.ilike(pat))
        )

    rows = q.order_by(models.JantriMasterStaging.id.desc()).limit(limit).all()
    results = []
    for st, doc in rows:
        dist = db.query(models.JantriDistrict).filter_by(id=doc.district_id).first() if doc.district_id else None
        # Enrich page range / raw headers from matching mapping if present
        m_q = db.query(models.JantriVillageMapping).filter_by(document_id=doc.id)
        if st.entity_type == "VILLAGE":
            m_q = m_q.filter(models.JantriVillageMapping.raw_village_name == st.raw_name_gu)
        elif st.entity_type == "TP_SCHEME":
            m_q = m_q.filter(models.JantriVillageMapping.tp_scheme == st.raw_name_gu)
        elif st.entity_type == "TALUKA":
            m_q = m_q.filter(models.JantriVillageMapping.raw_taluka_name == st.raw_name_gu)
        sample_map = m_q.first()

        results.append({
            "id": st.id,
            "document_id": st.document_id,
            "pdf_filename": doc.file_name,
            "scan_job_id": st.scan_job_id,
            "entity_type": st.entity_type,
            "raw_name_gu": st.raw_name_gu,
            "raw_name_en": st.raw_name_en or st.raw_name_gu,
            "suggested_parent_id": st.suggested_parent_id,
            "matched_master_id": st.matched_master_id,
            "matched_master_name": _resolve_matched_master_name(db, st.entity_type, st.matched_master_id),
            "match_type": st.match_type,
            "status": st.status,
            "original_district": (sample_map.raw_district_name if sample_map else None) or (dist.name_gu if dist else ""),
            "original_taluka": (sample_map.raw_taluka_name if sample_map else None) or "",
            "local_body": (sample_map.local_body if sample_map else None) or (doc.local_body or ""),
            "tp_scheme": (sample_map.tp_scheme if sample_map else None) or (st.raw_name_gu if st.entity_type == "TP_SCHEME" else ""),
            "page_start": sample_map.pdf_start_page if sample_map else None,
            "page_end": sample_map.pdf_end_page if sample_map else None,
            "confidence_score": sample_map.detection_confidence if sample_map else "MEDIUM",
            "reviewed_by": st.reviewed_by,
            "reviewed_at": st.reviewed_at.isoformat() if st.reviewed_at else None,
        })
    return results


def update_staging_candidate(
    db: Session,
    staging_id: int,
    raw_name_gu: Optional[str],
    raw_name_en: Optional[str],
    suggested_parent_id: Optional[int],
    matched_master_id: Optional[int],
    admin_user: str,
) -> Dict[str, Any]:
    st = db.query(models.JantriMasterStaging).filter_by(id=staging_id).first()
    if not st:
        raise ValueError("Staging candidate not found.")
    if raw_name_gu is not None and _norm(raw_name_gu):
        st.raw_name_gu = _norm(raw_name_gu)
    if raw_name_en is not None and _norm(raw_name_en):
        st.raw_name_en = _norm(raw_name_en)
    if suggested_parent_id is not None:
        st.suggested_parent_id = suggested_parent_id
    if matched_master_id is not None:
        st.matched_master_id = matched_master_id
        st.match_type = "ALIAS"
    db.add(models.JantriAuditLog(
        document_id=st.document_id,
        entity_type="STAGING",
        entity_id=st.id,
        action="MASTER_STAGING_EDIT",
        performed_by=admin_user,
        details=f"Edited staging #{st.id} ({st.entity_type}: {st.raw_name_gu})",
    ))
    db.commit()
    return {"id": st.id, "raw_name_gu": st.raw_name_gu, "raw_name_en": st.raw_name_en, "matched_master_id": st.matched_master_id}


def approve_staging_candidate(
    db: Session,
    staging_id: int,
    admin_user: str,
    name_gu: Optional[str] = None,
    name_en: Optional[str] = None,
    parent_id: Optional[int] = None,
    matched_master_id: Optional[int] = None,
) -> Dict[str, Any]:
    st = db.query(models.JantriMasterStaging).filter_by(id=staging_id).first()
    if not st:
        raise ValueError("Staging candidate not found.")

    ngu = _norm(name_gu) or st.raw_name_gu
    nen = _norm(name_en) or st.raw_name_en or ngu
    eff_parent = parent_id if parent_id is not None else st.suggested_parent_id
    eff_match = matched_master_id if matched_master_id is not None else st.matched_master_id
    doc = db.query(models.JantriDocument).filter_by(id=st.document_id).first()
    created_new = False

    if st.entity_type == "DISTRICT":
        if eff_match:
            dist_obj = db.query(models.JantriDistrict).filter_by(id=eff_match, is_deleted=False).first()
            if not dist_obj:
                raise ValueError("Matched district not found.")
        else:
            dist_obj = db.query(models.JantriDistrict).filter(
                models.JantriDistrict.is_deleted == False,
                (func.lower(models.JantriDistrict.name_gu) == ngu.lower()) |
                (func.lower(models.JantriDistrict.name_en) == nen.lower())
            ).first()
            if not dist_obj:
                dist_obj = models.JantriDistrict(
                    name_gu=ngu, name_en=nen, is_active=True, is_deleted=False, updated_at=_now()
                )
                db.add(dist_obj)
                db.flush()
                created_new = True
            eff_match = dist_obj.id

        # Link unresolved district mappings in this document without touching raw_* or publish flags
        db.query(models.JantriVillageMapping).filter(
            models.JantriVillageMapping.document_id == st.document_id,
            models.JantriVillageMapping.raw_district_name == st.raw_name_gu,
            models.JantriVillageMapping.district_id == None,
        ).update({"district_id": eff_match, "updated_at": _now()}, synchronize_session=False)

    elif st.entity_type == "TALUKA":
        if eff_match:
            tal = db.query(models.JantriTaluka).filter_by(id=eff_match, is_deleted=False).first()
            if not tal:
                raise ValueError("Matched taluka not found.")
            _append_taluka_alias_if_missing(tal, ngu)
        else:
            dist_id = eff_parent or (doc.district_id if doc else None)
            if not dist_id:
                raise ValueError("Parent district_id is required to approve a new Taluka.")
            tal = _find_matching_taluka_in_district(db, dist_id, ngu, nen)
            if tal:
                _append_taluka_alias_if_missing(tal, ngu)
            else:
                tal = models.JantriTaluka(district_id=dist_id, name_gu=ngu, name_en=nen, is_active=True, is_deleted=False, updated_at=_now())
                db.add(tal)
                db.flush()
                created_new = True
            eff_match = tal.id

    elif st.entity_type == "VILLAGE":
        if eff_match:
            vil = db.query(models.JantriVillage).filter_by(id=eff_match, is_deleted=False).first()
            if not vil:
                raise ValueError("Matched village not found.")
            if ngu.lower() != (vil.name_gu or "").lower():
                existing_al = [a.strip() for a in (vil.aliases or "").split(",") if a.strip()]
                if ngu not in existing_al:
                    vil.aliases = ", ".join(existing_al + [ngu])
        else:
            tal_id = eff_parent
            if not tal_id:
                raise ValueError("Parent taluka_id is required to approve a new Village/Area.")
            vil = db.query(models.JantriVillage).filter_by(taluka_id=tal_id, name_gu=ngu, is_deleted=False).first()
            if not vil:
                vil = models.JantriVillage(
                    taluka_id=tal_id,
                    name_gu=ngu,
                    name_en=nen,
                    area_type=doc.area_type if doc else "RURAL",
                    local_body=doc.local_body if doc else None,
                    is_active=True,
                    is_deleted=False,
                    updated_at=_now(),
                )
                db.add(vil)
                db.flush()
                created_new = True
            eff_match = vil.id

        # Link unlinked mappings in this document without overwriting raw_* metadata or auto-publishing
        db.query(models.JantriVillageMapping).filter(
            models.JantriVillageMapping.document_id == st.document_id,
            models.JantriVillageMapping.raw_village_name == st.raw_name_gu,
            models.JantriVillageMapping.village_id == None,
        ).update({"village_id": eff_match, "updated_at": _now()}, synchronize_session=False)

    elif st.entity_type == "LOCAL_BODY":
        if not eff_match:
            dist_id = eff_parent or (doc.district_id if doc else None)
            if not dist_id:
                raise ValueError("Parent district_id is required for Local Body.")
            btype = "CORPORATION" if (doc and doc.area_type == "CORPORATION") else "NAGARPALIKA"
            lb = db.query(models.JantriLocalBody).filter_by(district_id=dist_id, name_gu=ngu, body_type=btype, is_deleted=False).first()
            if not lb:
                lb = models.JantriLocalBody(district_id=dist_id, name_gu=ngu, name_en=nen, body_type=btype, is_active=True, is_deleted=False, updated_at=_now())
                db.add(lb)
                db.flush()
                created_new = True
            eff_match = lb.id

    elif st.entity_type == "TP_SCHEME":
        if not eff_match:
            dist_id = doc.district_id if doc else eff_parent
            if not dist_id:
                raise ValueError("Parent district_id is required for TP Scheme.")
            tp = db.query(models.JantriTPScheme).filter_by(district_id=dist_id, name_gu=ngu, is_deleted=False).first()
            if not tp:
                tp = models.JantriTPScheme(
                    district_id=dist_id,
                    taluka_id=eff_parent if eff_parent != dist_id else None,
                    name_gu=ngu,
                    name_en=nen,
                    is_active=True,
                    is_deleted=False,
                    updated_at=_now(),
                )
                db.add(tp)
                db.flush()
                created_new = True
            eff_match = tp.id

    st.matched_master_id = eff_match
    st.status = "APPROVED"
    st.reviewed_by = admin_user
    st.reviewed_at = _now()

    db.add(models.JantriAuditLog(
        document_id=st.document_id,
        entity_type="STAGING",
        entity_id=st.id,
        action="MASTER_STAGING_APPROVE",
        performed_by=admin_user,
        details=f"Approved staging #{st.id} ({st.entity_type}: {ngu}) -> master #{eff_match} (created_new={created_new})",
        new_state=json.dumps({"staging_id": st.id, "entity_type": st.entity_type, "master_id": eff_match, "created_new": created_new}, ensure_ascii=False),
    ))
    db.commit()
    return {"id": st.id, "status": st.status, "matched_master_id": eff_match, "created_new": created_new}


def reject_staging_candidate(db: Session, staging_id: int, admin_user: str) -> Dict[str, Any]:
    st = db.query(models.JantriMasterStaging).filter_by(id=staging_id).first()
    if not st:
        raise ValueError("Staging candidate not found.")
    st.status = "REJECTED"
    st.reviewed_by = admin_user
    st.reviewed_at = _now()
    db.add(models.JantriAuditLog(
        document_id=st.document_id,
        entity_type="STAGING",
        entity_id=st.id,
        action="MASTER_STAGING_REJECT",
        performed_by=admin_user,
        details=f"Rejected staging #{st.id} ({st.entity_type}: {st.raw_name_gu})",
    ))
    db.commit()
    return {"id": st.id, "status": st.status}


def mark_staging_manual_review(db: Session, staging_id: int, admin_user: str) -> Dict[str, Any]:
    st = db.query(models.JantriMasterStaging).filter_by(id=staging_id).first()
    if not st:
        raise ValueError("Staging candidate not found.")
    st.status = "MANUAL_REVIEW"
    st.reviewed_by = admin_user
    st.reviewed_at = _now()
    db.add(models.JantriAuditLog(
        document_id=st.document_id,
        entity_type="STAGING",
        entity_id=st.id,
        action="MASTER_STAGING_MANUAL_REVIEW",
        performed_by=admin_user,
        details=f"Marked staging #{st.id} ({st.entity_type}: {st.raw_name_gu}) for manual review",
    ))
    db.commit()
    return {"id": st.id, "status": st.status}


# ---------------------------------------------------------------------------
# 7. LOCAL BODY (NAGARPALIKA / CORPORATION / AUTHORITY) & TP SCHEME MASTER CRUD
# ---------------------------------------------------------------------------

def list_local_bodies_master(
    db: Session,
    district_id: Optional[int] = None,
    body_type: Optional[str] = None,
    search: Optional[str] = None,
    include_inactive: bool = True,
    deleted_filter: str = "ACTIVE_ONLY",
) -> List[Dict[str, Any]]:
    q = _apply_deleted_filter(
        db.query(models.JantriLocalBody, models.JantriDistrict).join(
            models.JantriDistrict, models.JantriLocalBody.district_id == models.JantriDistrict.id
        ),
        models.JantriLocalBody,
        deleted_filter,
    )
    if district_id:
        q = q.filter(models.JantriLocalBody.district_id == district_id)
    if body_type and body_type != "ALL":
        q = q.filter(models.JantriLocalBody.body_type == body_type)
    if not include_inactive:
        q = q.filter(models.JantriLocalBody.is_active == True)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            (models.JantriLocalBody.name_gu.ilike(pat)) |
            (models.JantriLocalBody.name_en.ilike(pat)) |
            (models.JantriLocalBody.aliases.ilike(pat))
        )
    rows = q.order_by(models.JantriDistrict.name_en, models.JantriLocalBody.name_en, models.JantriLocalBody.id).all()
    return [
        {
            "id": lb.id,
            "district_id": lb.district_id,
            "district_name_gu": d.name_gu,
            "district_name_en": d.name_en or "",
            "name_gu": lb.name_gu,
            "name_en": lb.name_en or "",
            "body_type": lb.body_type,
            "aliases": lb.aliases or "",
            "is_active": bool(lb.is_active if lb.is_active is not None else True),
            "is_deleted": bool(getattr(lb, "is_deleted", False)),
            "deleted_at": lb.deleted_at.isoformat() if getattr(lb, "deleted_at", None) else None,
            "deleted_by": getattr(lb, "deleted_by", None) or "",
        }
        for lb, d in rows
    ]


def create_local_body_master(
    db: Session,
    district_id: int,
    name_gu: str,
    name_en: Optional[str],
    body_type: str,
    aliases: Optional[str],
    admin_user: str,
    admin_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    dist = db.query(models.JantriDistrict).filter_by(id=district_id, is_deleted=False).first()
    if not dist:
        raise ValueError("Parent district not found.")
    ngu = _norm(name_gu)
    nen = _norm(name_en) or ngu
    btype = (body_type or "NAGARPALIKA").strip().upper()
    if btype not in ("NAGARPALIKA", "CORPORATION", "AUTHORITY"):
        raise ValueError("Invalid body_type. Must be NAGARPALIKA, CORPORATION, or AUTHORITY.")
    if not ngu:
        raise ValueError("Local Body Gujarati name is required.")

    dup = db.query(models.JantriLocalBody).filter(
        models.JantriLocalBody.district_id == district_id,
        models.JantriLocalBody.body_type == btype,
        models.JantriLocalBody.is_deleted == False,
        (func.lower(models.JantriLocalBody.name_gu) == ngu.lower()) | (func.lower(models.JantriLocalBody.name_en) == nen.lower()),
    ).first()
    if dup:
        raise ValueError(f"Local Body '{ngu}' already exists under {dist.name_en} (ID #{dup.id}).")

    lb = models.JantriLocalBody(
        district_id=district_id, name_gu=ngu, name_en=nen, body_type=btype,
        aliases=_norm(aliases) or None, is_active=True, is_deleted=False, updated_at=_now()
    )
    db.add(lb)
    db.flush()
    db.add(models.JantriAuditLog(
        entity_type="LOCAL_BODY", entity_id=lb.id, action="MASTER_LOCAL_BODY_CREATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Created local body {nen} ({ngu}, {btype}) under {dist.name_en}",
        new_state=json.dumps({"id": lb.id, "district_id": district_id, "name_gu": ngu, "name_en": nen, "body_type": btype}, ensure_ascii=False),
    ))
    db.commit()
    return {"id": lb.id, "district_id": lb.district_id, "name_gu": lb.name_gu, "name_en": lb.name_en, "body_type": lb.body_type, "aliases": lb.aliases or "", "is_active": True}


def update_local_body_master(
    db: Session,
    lb_id: int,
    district_id: Optional[int],
    name_gu: Optional[str],
    name_en: Optional[str],
    body_type: Optional[str],
    aliases: Optional[str],
    is_active: Optional[bool],
    admin_user: str,
    admin_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    lb = db.query(models.JantriLocalBody).filter_by(id=lb_id, is_deleted=False).first()
    if not lb:
        raise ValueError("Local Body not found.")
    prev = {"id": lb.id, "district_id": lb.district_id, "name_gu": lb.name_gu, "name_en": lb.name_en, "body_type": lb.body_type, "aliases": lb.aliases, "is_active": bool(lb.is_active)}

    target_dist = district_id if district_id is not None else lb.district_id
    if not db.query(models.JantriDistrict).filter_by(id=target_dist, is_deleted=False).first():
        raise ValueError("Target parent district not found.")
    ngu = _norm(name_gu) if name_gu is not None else lb.name_gu
    nen = _norm(name_en) if name_en is not None else (lb.name_en or ngu)
    btype = (body_type or lb.body_type).strip().upper()
    if btype not in ("NAGARPALIKA", "CORPORATION", "AUTHORITY"):
        raise ValueError("Invalid body_type.")

    dup = db.query(models.JantriLocalBody).filter(
        models.JantriLocalBody.id != lb_id,
        models.JantriLocalBody.district_id == target_dist,
        models.JantriLocalBody.body_type == btype,
        models.JantriLocalBody.is_deleted == False,
        func.lower(models.JantriLocalBody.name_gu) == ngu.lower(),
    ).first()
    if dup:
        raise ValueError(f"Another Local Body '{ngu}' already exists under target district (ID #{dup.id}).")

    lb.district_id = target_dist
    lb.name_gu = ngu
    lb.name_en = nen
    lb.body_type = btype
    if aliases is not None:
        lb.aliases = _norm(aliases) or None
    if is_active is not None:
        lb.is_active = bool(is_active)
    lb.updated_at = _now()

    new_st = {"id": lb.id, "district_id": lb.district_id, "name_gu": lb.name_gu, "name_en": lb.name_en, "body_type": lb.body_type, "aliases": lb.aliases, "is_active": bool(lb.is_active)}
    db.add(models.JantriAuditLog(
        entity_type="LOCAL_BODY", entity_id=lb.id, action="MASTER_LOCAL_BODY_UPDATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Updated local body #{lb.id} ({lb.name_en})",
        previous_state=json.dumps(prev, ensure_ascii=False),
        new_state=json.dumps(new_st, ensure_ascii=False),
    ))
    db.commit()
    return new_st


def list_tp_schemes_master(
    db: Session,
    district_id: Optional[int] = None,
    taluka_id: Optional[int] = None,
    local_body_id: Optional[int] = None,
    search: Optional[str] = None,
    include_inactive: bool = True,
    deleted_filter: str = "ACTIVE_ONLY",
) -> List[Dict[str, Any]]:
    q = _apply_deleted_filter(
        db.query(models.JantriTPScheme, models.JantriDistrict).join(
            models.JantriDistrict, models.JantriTPScheme.district_id == models.JantriDistrict.id
        ),
        models.JantriTPScheme,
        deleted_filter,
    )
    if district_id:
        q = q.filter(models.JantriTPScheme.district_id == district_id)
    if taluka_id:
        q = q.filter(models.JantriTPScheme.taluka_id == taluka_id)
    if local_body_id:
        q = q.filter(models.JantriTPScheme.local_body_id == local_body_id)
    if not include_inactive:
        q = q.filter(models.JantriTPScheme.is_active == True)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            (models.JantriTPScheme.name_gu.ilike(pat)) |
            (models.JantriTPScheme.name_en.ilike(pat)) |
            (models.JantriTPScheme.scheme_number.ilike(pat)) |
            (models.JantriTPScheme.aliases.ilike(pat))
        )
    rows = q.order_by(models.JantriDistrict.name_en, models.JantriTPScheme.name_en, models.JantriTPScheme.id).all()
    tal_map = {t.id: t.name_gu for t in db.query(models.JantriTaluka).all()}
    lb_map = {l.id: l.name_gu for l in db.query(models.JantriLocalBody).all()}
    return [
        {
            "id": tp.id,
            "district_id": tp.district_id,
            "district_name_gu": d.name_gu,
            "district_name_en": d.name_en or "",
            "taluka_id": tp.taluka_id,
            "taluka_name_gu": tal_map.get(tp.taluka_id, ""),
            "local_body_id": tp.local_body_id,
            "local_body_name_gu": lb_map.get(tp.local_body_id, ""),
            "scheme_number": tp.scheme_number or "",
            "name_gu": tp.name_gu,
            "name_en": tp.name_en or "",
            "aliases": tp.aliases or "",
            "is_active": bool(tp.is_active if tp.is_active is not None else True),
            "is_deleted": bool(getattr(tp, "is_deleted", False)),
            "deleted_at": tp.deleted_at.isoformat() if getattr(tp, "deleted_at", None) else None,
            "deleted_by": getattr(tp, "deleted_by", None) or "",
        }
        for tp, d in rows
    ]


def create_tp_scheme_master(
    db: Session,
    district_id: int,
    taluka_id: Optional[int],
    local_body_id: Optional[int],
    scheme_number: Optional[str],
    name_gu: str,
    name_en: Optional[str],
    aliases: Optional[str],
    admin_user: str,
    admin_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    dist = db.query(models.JantriDistrict).filter_by(id=district_id, is_deleted=False).first()
    if not dist:
        raise ValueError("Parent district not found.")
    if taluka_id:
        tal = db.query(models.JantriTaluka).filter_by(id=taluka_id, district_id=district_id, is_deleted=False).first()
        if not tal:
            raise ValueError("Parent taluka not found in selected district.")
    if local_body_id:
        lb = db.query(models.JantriLocalBody).filter_by(id=local_body_id, district_id=district_id, is_deleted=False).first()
        if not lb:
            raise ValueError("Parent local body not found in selected district.")

    ngu = _norm(name_gu)
    nen = _norm(name_en) or ngu
    if not ngu:
        raise ValueError("TP Scheme Gujarati name is required.")

    dup = db.query(models.JantriTPScheme).filter(
        models.JantriTPScheme.district_id == district_id,
        models.JantriTPScheme.is_deleted == False,
        func.lower(models.JantriTPScheme.name_gu) == ngu.lower(),
    ).first()
    if dup:
        raise ValueError(f"TP Scheme '{ngu}' already exists under {dist.name_en} (ID #{dup.id}).")

    tp = models.JantriTPScheme(
        district_id=district_id,
        taluka_id=taluka_id or None,
        local_body_id=local_body_id or None,
        scheme_number=_norm(scheme_number) or None,
        name_gu=ngu,
        name_en=nen,
        aliases=_norm(aliases) or None,
        is_active=True,
        is_deleted=False,
        updated_at=_now(),
    )
    db.add(tp)
    db.flush()
    db.add(models.JantriAuditLog(
        entity_type="TP_SCHEME", entity_id=tp.id, action="MASTER_TP_SCHEME_CREATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Created TP Scheme {nen} ({ngu}) under {dist.name_en}",
        new_state=json.dumps({"id": tp.id, "district_id": district_id, "name_gu": ngu, "scheme_number": tp.scheme_number}, ensure_ascii=False),
    ))
    db.commit()
    return {"id": tp.id, "district_id": tp.district_id, "taluka_id": tp.taluka_id, "local_body_id": tp.local_body_id, "scheme_number": tp.scheme_number or "", "name_gu": tp.name_gu, "name_en": tp.name_en, "aliases": tp.aliases or "", "is_active": True}


def update_tp_scheme_master(
    db: Session,
    tp_id: int,
    district_id: Optional[int],
    taluka_id: Optional[int],
    local_body_id: Optional[int],
    scheme_number: Optional[str],
    name_gu: Optional[str],
    name_en: Optional[str],
    aliases: Optional[str],
    is_active: Optional[bool],
    admin_user: str,
    admin_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    tp = db.query(models.JantriTPScheme).filter_by(id=tp_id, is_deleted=False).first()
    if not tp:
        raise ValueError("TP Scheme not found.")
    prev = {"id": tp.id, "district_id": tp.district_id, "taluka_id": tp.taluka_id, "local_body_id": tp.local_body_id, "scheme_number": tp.scheme_number, "name_gu": tp.name_gu, "name_en": tp.name_en, "aliases": tp.aliases, "is_active": bool(tp.is_active)}

    target_dist = district_id if district_id is not None else tp.district_id
    if not db.query(models.JantriDistrict).filter_by(id=target_dist, is_deleted=False).first():
        raise ValueError("Target parent district not found.")
    if taluka_id:
        if not db.query(models.JantriTaluka).filter_by(id=taluka_id, district_id=target_dist, is_deleted=False).first():
            raise ValueError("Target parent taluka not found in target district.")
    if local_body_id:
        if not db.query(models.JantriLocalBody).filter_by(id=local_body_id, district_id=target_dist, is_deleted=False).first():
            raise ValueError("Target parent local body not found in target district.")

    ngu = _norm(name_gu) if name_gu is not None else tp.name_gu
    nen = _norm(name_en) if name_en is not None else (tp.name_en or ngu)
    dup = db.query(models.JantriTPScheme).filter(
        models.JantriTPScheme.id != tp_id,
        models.JantriTPScheme.district_id == target_dist,
        models.JantriTPScheme.is_deleted == False,
        func.lower(models.JantriTPScheme.name_gu) == ngu.lower(),
    ).first()
    if dup:
        raise ValueError(f"Another TP Scheme '{ngu}' already exists under target district (ID #{dup.id}).")

    tp.district_id = target_dist
    if taluka_id is not None:
        tp.taluka_id = taluka_id or None
    if local_body_id is not None:
        tp.local_body_id = local_body_id or None
    if scheme_number is not None:
        tp.scheme_number = _norm(scheme_number) or None
    tp.name_gu = ngu
    tp.name_en = nen
    if aliases is not None:
        tp.aliases = _norm(aliases) or None
    if is_active is not None:
        tp.is_active = bool(is_active)
    tp.updated_at = _now()

    new_st = {"id": tp.id, "district_id": tp.district_id, "taluka_id": tp.taluka_id, "local_body_id": tp.local_body_id, "scheme_number": tp.scheme_number, "name_gu": tp.name_gu, "name_en": tp.name_en, "aliases": tp.aliases, "is_active": bool(tp.is_active)}
    db.add(models.JantriAuditLog(
        entity_type="TP_SCHEME", entity_id=tp.id, action="MASTER_TP_SCHEME_UPDATE",
        performed_by=admin_user, performed_by_id=admin_user_id, performed_by_role="admin",
        details=f"Updated TP Scheme #{tp.id} ({tp.name_en})",
        previous_state=json.dumps(prev, ensure_ascii=False),
        new_state=json.dumps(new_st, ensure_ascii=False),
    ))
    db.commit()
    return new_st


# ---------------------------------------------------------------------------
# 8. SOFT DELETE, DEPENDENCY PREVIEW, RESTORE & DUPLICATE DETECTION
# ---------------------------------------------------------------------------

def _resolve_entity_model(entity_type: str):
    et = (entity_type or "").strip().upper()
    mapping = {
        "DISTRICT": ("DISTRICT", models.JantriDistrict),
        "TALUKA": ("TALUKA", models.JantriTaluka),
        "VILLAGE": ("VILLAGE", models.JantriVillage),
        "AREA": ("VILLAGE", models.JantriVillage),
        "LOCAL_BODY": ("LOCAL_BODY", models.JantriLocalBody),
        "TP_SCHEME": ("TP_SCHEME", models.JantriTPScheme),
    }
    if et not in mapping:
        raise ValueError(f"Unsupported entity_type '{entity_type}'.")
    return mapping[et]


def _norm_key(val: Optional[str]) -> str:
    return re.sub(r"[\s_\-]+", " ", (val or "").strip()).lower()


def _split_aliases(val: Optional[str]) -> List[str]:
    if not val:
        return []
    return [_norm_key(t) for t in re.split(r"[,;|]+", val) if _norm_key(t)]


def get_master_dependencies(db: Session, entity_type: str, entity_id: int) -> Dict[str, Any]:
    norm_type, model_cls = _resolve_entity_model(entity_type)
    obj = db.query(model_cls).filter_by(id=entity_id).first()
    if not obj:
        raise ValueError(f"{norm_type} #{entity_id} not found.")

    deps = {
        "entity_type": norm_type,
        "entity_id": entity_id,
        "name_gu": obj.name_gu,
        "name_en": getattr(obj, "name_en", "") or "",
        "is_deleted": bool(getattr(obj, "is_deleted", False)),
        "child_talukas": {"count": 0, "sample_ids": []},
        "child_villages": {"count": 0, "sample_ids": []},
        "local_bodies": {"count": 0, "sample_ids": []},
        "tp_schemes": {"count": 0, "sample_ids": []},
        "documents": {"count": 0, "sample_ids": []},
        "mappings": {"count": 0, "sample_ids": []},
        "published_mappings": {"count": 0, "sample_ids": []},
        "availability_rows": {"count": 0, "sample_ids": []},
        "blocking_reasons": [],
        "can_soft_delete": True,
    }

    def _pack(rows):
        ids = [r[0] for r in rows]
        return {"count": len(ids), "sample_ids": ids[:25]}

    if norm_type == "DISTRICT":
        t_rows = db.query(models.JantriTaluka.id).filter_by(district_id=entity_id, is_deleted=False).all()
        v_rows = db.query(models.JantriVillage.id).join(models.JantriTaluka, models.JantriVillage.taluka_id == models.JantriTaluka.id).filter(
            models.JantriTaluka.district_id == entity_id, models.JantriVillage.is_deleted == False
        ).all()
        lb_rows = db.query(models.JantriLocalBody.id).filter_by(district_id=entity_id, is_deleted=False).all()
        tp_rows = db.query(models.JantriTPScheme.id).filter_by(district_id=entity_id, is_deleted=False).all()
        doc_rows = db.query(models.JantriDocument.id).filter_by(district_id=entity_id).all()
        map_rows = db.query(models.JantriVillageMapping.id).filter_by(district_id=entity_id).all()
        pub_rows = db.query(models.JantriVillageMapping.id).filter_by(district_id=entity_id, is_published=True).all()
        av_rows = db.query(models.JantriDistrictAvailability.id).filter_by(district_id=entity_id, is_enabled=True).all()
        deps["child_talukas"] = _pack(t_rows)
        deps["child_villages"] = _pack(v_rows)
        deps["local_bodies"] = _pack(lb_rows)
        deps["tp_schemes"] = _pack(tp_rows)
        deps["documents"] = _pack(doc_rows)
        deps["mappings"] = _pack(map_rows)
        deps["published_mappings"] = _pack(pub_rows)
        deps["availability_rows"] = _pack(av_rows)

    elif norm_type == "TALUKA":
        v_rows = db.query(models.JantriVillage.id).filter_by(taluka_id=entity_id, is_deleted=False).all()
        tp_rows = db.query(models.JantriTPScheme.id).filter_by(taluka_id=entity_id, is_deleted=False).all()
        map_rows = db.query(models.JantriVillageMapping.id).filter_by(taluka_id=entity_id).all()
        pub_rows = db.query(models.JantriVillageMapping.id).filter_by(taluka_id=entity_id, is_published=True).all()
        deps["child_villages"] = _pack(v_rows)
        deps["tp_schemes"] = _pack(tp_rows)
        deps["mappings"] = _pack(map_rows)
        deps["published_mappings"] = _pack(pub_rows)

    elif norm_type == "VILLAGE":
        map_rows = db.query(models.JantriVillageMapping.id).filter_by(village_id=entity_id).all()
        pub_rows = db.query(models.JantriVillageMapping.id).filter_by(village_id=entity_id, is_published=True).all()
        deps["mappings"] = _pack(map_rows)
        deps["published_mappings"] = _pack(pub_rows)

    elif norm_type == "LOCAL_BODY":
        tp_rows = db.query(models.JantriTPScheme.id).filter_by(local_body_id=entity_id, is_deleted=False).all()
        deps["tp_schemes"] = _pack(tp_rows)

    # Evaluate blocking dependencies (never allow unsafe soft-delete when active children, docs, or mappings exist)
    reasons = []
    if deps["child_talukas"]["count"] > 0:
        reasons.append(f"{deps['child_talukas']['count']} active child Talukas must be removed/reassigned first.")
    if deps["child_villages"]["count"] > 0:
        reasons.append(f"{deps['child_villages']['count']} active child Villages/Areas must be removed/reassigned first.")
    if deps["local_bodies"]["count"] > 0:
        reasons.append(f"{deps['local_bodies']['count']} active Local Bodies must be removed first.")
    if deps["tp_schemes"]["count"] > 0:
        reasons.append(f"{deps['tp_schemes']['count']} active TP Schemes must be removed first.")
    if deps["documents"]["count"] > 0:
        reasons.append(f"{deps['documents']['count']} Jantri PDF documents reference this record.")
    if deps["published_mappings"]["count"] > 0:
        reasons.append(f"{deps['published_mappings']['count']} LIVE PUBLISHED mappings depend on this record.")
    if deps["mappings"]["count"] > 0:
        reasons.append(f"{deps['mappings']['count']} Jantri mappings reference this record.")

    deps["blocking_reasons"] = reasons
    deps["can_soft_delete"] = len(reasons) == 0
    return deps


def soft_delete_master(
    db: Session,
    entity_type: str,
    entity_id: int,
    reason: str,
    admin_user: str,
    admin_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    norm_type, model_cls = _resolve_entity_model(entity_type)
    obj = db.query(model_cls).filter_by(id=entity_id).first()
    if not obj:
        raise ValueError(f"{norm_type} #{entity_id} not found.")
    if getattr(obj, "is_deleted", False):
        raise ValueError(f"{norm_type} #{entity_id} is already soft-deleted.")

    deps = get_master_dependencies(db, norm_type, entity_id)
    if not deps["can_soft_delete"]:
        raise ValueError(f"Cannot soft-delete {norm_type} #{entity_id}: {'; '.join(deps['blocking_reasons'])}")

    clean_reason = _norm(reason) or "Admin soft delete"
    prev = {
        "id": obj.id,
        "name_gu": obj.name_gu,
        "is_active": bool(obj.is_active),
        "is_deleted": False,
    }
    now = _now()
    obj.is_deleted = True
    obj.is_active = False
    obj.deleted_at = now
    obj.deleted_by = admin_user
    if hasattr(obj, "updated_at"):
        obj.updated_at = now

    new_st = {
        "id": obj.id,
        "name_gu": obj.name_gu,
        "is_active": False,
        "is_deleted": True,
        "deleted_by": admin_user,
        "reason": clean_reason,
    }
    db.add(models.JantriAuditLog(
        entity_type=norm_type,
        entity_id=obj.id,
        action="MASTER_SOFT_DELETE",
        performed_by=admin_user,
        performed_by_id=admin_user_id,
        performed_by_role="admin",
        details=f"Soft-deleted {norm_type} #{obj.id} ({obj.name_gu}). Reason: {clean_reason}",
        previous_state=json.dumps(prev, ensure_ascii=False),
        new_state=json.dumps(new_st, ensure_ascii=False),
    ))
    db.commit()
    return new_st


def preview_restore_master(db: Session, entity_type: str, entity_id: int) -> Dict[str, Any]:
    norm_type, model_cls = _resolve_entity_model(entity_type)
    obj = db.query(model_cls).filter_by(id=entity_id).first()
    if not obj:
        raise ValueError(f"{norm_type} #{entity_id} not found.")
    if not getattr(obj, "is_deleted", False):
        raise ValueError(f"{norm_type} #{entity_id} is not deleted.")

    blocking = []
    remaining_deleted_children = {"talukas": 0, "villages": 0, "tp_schemes": 0}

    # Validate parent existence & active/non-deleted status + duplicate conflicts
    if norm_type == "DISTRICT":
        dup = db.query(models.JantriDistrict).filter(
            models.JantriDistrict.id != entity_id,
            models.JantriDistrict.is_deleted == False,
            func.lower(models.JantriDistrict.name_gu) == (obj.name_gu or "").lower(),
        ).first()
        if dup:
            blocking.append(f"Duplicate active District '{obj.name_gu}' already exists (ID #{dup.id}).")
        remaining_deleted_children["talukas"] = db.query(models.JantriTaluka).filter_by(district_id=entity_id, is_deleted=True).count()
        remaining_deleted_children["tp_schemes"] = db.query(models.JantriTPScheme).filter_by(district_id=entity_id, is_deleted=True).count()

    elif norm_type == "TALUKA":
        dist = db.query(models.JantriDistrict).filter_by(id=obj.district_id).first()
        if not dist or dist.is_deleted or not dist.is_active:
            blocking.append(f"Parent District #{obj.district_id} is deleted or inactive; restore/activate parent first.")
        dup = db.query(models.JantriTaluka).filter(
            models.JantriTaluka.id != entity_id,
            models.JantriTaluka.district_id == obj.district_id,
            models.JantriTaluka.is_deleted == False,
            func.lower(models.JantriTaluka.name_gu) == (obj.name_gu or "").lower(),
        ).first()
        if dup:
            blocking.append(f"Duplicate active Taluka '{obj.name_gu}' already exists under District #{obj.district_id} (ID #{dup.id}).")
        remaining_deleted_children["villages"] = db.query(models.JantriVillage).filter_by(taluka_id=entity_id, is_deleted=True).count()

    elif norm_type == "VILLAGE":
        tal = db.query(models.JantriTaluka).filter_by(id=obj.taluka_id).first()
        dist = db.query(models.JantriDistrict).filter_by(id=tal.district_id).first() if tal else None
        if not tal or tal.is_deleted or not tal.is_active:
            blocking.append(f"Parent Taluka #{obj.taluka_id} is deleted or inactive; restore/activate parent first.")
        if not dist or dist.is_deleted or not dist.is_active:
            blocking.append("Parent District is deleted or inactive.")
        dup = db.query(models.JantriVillage).filter(
            models.JantriVillage.id != entity_id,
            models.JantriVillage.taluka_id == obj.taluka_id,
            models.JantriVillage.is_deleted == False,
            func.lower(models.JantriVillage.name_gu) == (obj.name_gu or "").lower(),
        ).first()
        if dup:
            blocking.append(f"Duplicate active Village/Area '{obj.name_gu}' already exists under Taluka #{obj.taluka_id} (ID #{dup.id}).")

    elif norm_type == "LOCAL_BODY":
        dist = db.query(models.JantriDistrict).filter_by(id=obj.district_id).first()
        if not dist or dist.is_deleted or not dist.is_active:
            blocking.append(f"Parent District #{obj.district_id} is deleted or inactive.")
        dup = db.query(models.JantriLocalBody).filter(
            models.JantriLocalBody.id != entity_id,
            models.JantriLocalBody.district_id == obj.district_id,
            models.JantriLocalBody.body_type == obj.body_type,
            models.JantriLocalBody.is_deleted == False,
            func.lower(models.JantriLocalBody.name_gu) == (obj.name_gu or "").lower(),
        ).first()
        if dup:
            blocking.append(f"Duplicate active Local Body '{obj.name_gu}' already exists (ID #{dup.id}).")

    elif norm_type == "TP_SCHEME":
        dist = db.query(models.JantriDistrict).filter_by(id=obj.district_id).first()
        if not dist or dist.is_deleted or not dist.is_active:
            blocking.append(f"Parent District #{obj.district_id} is deleted or inactive.")
        if obj.taluka_id:
            tal = db.query(models.JantriTaluka).filter_by(id=obj.taluka_id).first()
            if not tal or tal.is_deleted or not tal.is_active:
                blocking.append(f"Parent Taluka #{obj.taluka_id} is deleted or inactive.")

    return {
        "entity_type": norm_type,
        "entity_id": entity_id,
        "name_gu": obj.name_gu,
        "name_en": getattr(obj, "name_en", "") or "",
        "can_restore": len(blocking) == 0,
        "blocking_reasons": blocking,
        "remaining_deleted_children": remaining_deleted_children,
    }


def restore_master(
    db: Session,
    entity_type: str,
    entity_id: int,
    reason: str,
    admin_user: str,
    admin_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    prev_check = preview_restore_master(db, entity_type, entity_id)
    if not prev_check["can_restore"]:
        raise ValueError(f"Cannot restore {prev_check['entity_type']} #{entity_id}: {'; '.join(prev_check['blocking_reasons'])}")

    norm_type, model_cls = _resolve_entity_model(entity_type)
    obj = db.query(model_cls).filter_by(id=entity_id).first()
    clean_reason = _norm(reason) or "Admin restore"
    prev = {
        "id": obj.id,
        "name_gu": obj.name_gu,
        "is_active": bool(obj.is_active),
        "is_deleted": True,
        "deleted_by": obj.deleted_by,
    }
    obj.is_deleted = False
    obj.is_active = True
    obj.deleted_at = None
    obj.deleted_by = None
    if hasattr(obj, "updated_at"):
        obj.updated_at = _now()

    new_st = {
        "id": obj.id,
        "name_gu": obj.name_gu,
        "is_active": True,
        "is_deleted": False,
        "reason": clean_reason,
    }
    db.add(models.JantriAuditLog(
        entity_type=norm_type,
        entity_id=obj.id,
        action="MASTER_RESTORE",
        performed_by=admin_user,
        performed_by_id=admin_user_id,
        performed_by_role="admin",
        details=f"Restored {norm_type} #{obj.id} ({obj.name_gu}). Reason: {clean_reason}",
        previous_state=json.dumps(prev, ensure_ascii=False),
        new_state=json.dumps(new_st, ensure_ascii=False),
    ))
    db.commit()
    return new_st


def _find_duplicates_in_bucket(records: List[Dict[str, Any]], entity_type: str, parent_label: str) -> List[Dict[str, Any]]:
    """Detects GU, EN, and alias duplicates strictly within a single parent bucket."""
    hits = []
    n = len(records)
    for i in range(n):
        a = records[i]
        a_gu = _norm_key(a["name_gu"])
        a_en = _norm_key(a["name_en"])
        a_al = set(_split_aliases(a["aliases"]))
        a_tokens = ({a_gu, a_en} | a_al) - {""}
        for j in range(i + 1, n):
            b = records[j]
            b_gu = _norm_key(b["name_gu"])
            b_en = _norm_key(b["name_en"])
            b_al = set(_split_aliases(b["aliases"]))
            b_tokens = ({b_gu, b_en} | b_al) - {""}

            reasons = []
            confidence = "MEDIUM"
            if a_gu and b_gu and a_gu == b_gu:
                reasons.append("Exact normalized Gujarati name match")
                confidence = "HIGH"
            if a_en and b_en and a_en == b_en:
                reasons.append("Exact normalized English name match")
                confidence = "HIGH"
            overlap = a_tokens & b_tokens
            if overlap and not reasons:
                reasons.append(f"Alias / cross-name match ({', '.join(sorted(overlap))})")
                confidence = "MEDIUM"

            if reasons:
                hits.append({
                    "entity_type": entity_type,
                    "parent_label": parent_label,
                    "confidence": confidence,
                    "reason": "; ".join(reasons),
                    "record_a": a,
                    "record_b": b,
                })
    return hits


def detect_master_duplicates(
    db: Session,
    entity_type: str = "ALL",
    district_id: Optional[int] = None,
    taluka_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    et = (entity_type or "ALL").upper()
    results: List[Dict[str, Any]] = []

    if et in ("ALL", "DISTRICT"):
        d_rows = [
            {"id": d.id, "name_gu": d.name_gu, "name_en": d.name_en or "", "aliases": d.code or ""}
            for d in db.query(models.JantriDistrict).filter_by(is_deleted=False).all()
        ]
        results.extend(_find_duplicates_in_bucket(d_rows, "DISTRICT", "Gujarat State"))

    if et in ("ALL", "TALUKA"):
        tq = db.query(models.JantriTaluka, models.JantriDistrict).join(
            models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
        ).filter(models.JantriTaluka.is_deleted == False, models.JantriDistrict.is_deleted == False)
        if district_id:
            tq = tq.filter(models.JantriTaluka.district_id == district_id)
        buckets: Dict[str, List[Dict[str, Any]]] = {}
        for t, d in tq.all():
            plabel = f"District #{d.id}: {d.name_gu} ({d.name_en})"
            buckets.setdefault(plabel, []).append({"id": t.id, "name_gu": t.name_gu, "name_en": t.name_en or "", "aliases": t.aliases or ""})
        for plabel, recs in buckets.items():
            results.extend(_find_duplicates_in_bucket(recs, "TALUKA", plabel))

    if et in ("ALL", "VILLAGE", "AREA"):
        vq = db.query(models.JantriVillage, models.JantriTaluka, models.JantriDistrict).join(
            models.JantriTaluka, models.JantriVillage.taluka_id == models.JantriTaluka.id
        ).join(
            models.JantriDistrict, models.JantriTaluka.district_id == models.JantriDistrict.id
        ).filter(models.JantriVillage.is_deleted == False, models.JantriTaluka.is_deleted == False)
        if district_id:
            vq = vq.filter(models.JantriTaluka.district_id == district_id)
        if taluka_id:
            vq = vq.filter(models.JantriVillage.taluka_id == taluka_id)
        vbuckets: Dict[str, List[Dict[str, Any]]] = {}
        for v, t, d in vq.all():
            plabel = f"{d.name_en} -> Taluka #{t.id}: {t.name_gu} ({t.name_en})"
            vbuckets.setdefault(plabel, []).append({"id": v.id, "name_gu": v.name_gu, "name_en": v.name_en or "", "aliases": v.aliases or ""})
        for plabel, recs in vbuckets.items():
            results.extend(_find_duplicates_in_bucket(recs, "VILLAGE", plabel))

    if et in ("ALL", "LOCAL_BODY"):
        lq = db.query(models.JantriLocalBody, models.JantriDistrict).join(
            models.JantriDistrict, models.JantriLocalBody.district_id == models.JantriDistrict.id
        ).filter(models.JantriLocalBody.is_deleted == False)
        if district_id:
            lq = lq.filter(models.JantriLocalBody.district_id == district_id)
        lbuckets: Dict[str, List[Dict[str, Any]]] = {}
        for lb, d in lq.all():
            plabel = f"District #{d.id}: {d.name_en} [{lb.body_type}]"
            lbuckets.setdefault(plabel, []).append({"id": lb.id, "name_gu": lb.name_gu, "name_en": lb.name_en or "", "aliases": lb.aliases or ""})
        for plabel, recs in lbuckets.items():
            results.extend(_find_duplicates_in_bucket(recs, "LOCAL_BODY", plabel))

    if et in ("ALL", "TP_SCHEME"):
        tpq = db.query(models.JantriTPScheme, models.JantriDistrict).join(
            models.JantriDistrict, models.JantriTPScheme.district_id == models.JantriDistrict.id
        ).filter(models.JantriTPScheme.is_deleted == False)
        if district_id:
            tpq = tpq.filter(models.JantriTPScheme.district_id == district_id)
        tpbuckets: Dict[str, List[Dict[str, Any]]] = {}
        for tp, d in tpq.all():
            plabel = f"District #{d.id}: {d.name_en}"
            tpbuckets.setdefault(plabel, []).append({"id": tp.id, "name_gu": tp.name_gu, "name_en": tp.name_en or "", "aliases": tp.aliases or ""})
        for plabel, recs in tpbuckets.items():
            results.extend(_find_duplicates_in_bucket(recs, "TP_SCHEME", plabel))

    return results


# ---------------------------------------------------------------------------
# 9. PHASE 3C-1: READ-ONLY MERGE / MOVE PREVIEW ENGINE
# ---------------------------------------------------------------------------

def _norm_name(val: Optional[str]) -> str:
    if not val:
        return ""
    return " ".join(val.strip().lower().split())


def _alias_set(name_gu: Optional[str], name_en: Optional[str], aliases: Optional[str]) -> set:
    out = set()
    for v in (name_gu, name_en):
        n = _norm_name(v)
        if n:
            out.add(n)
    if aliases:
        for part in aliases.replace(";", ",").split(","):
            n = _norm_name(part)
            if n:
                out.add(n)
    return out


def _summarize_mappings(db: Session, mappings: List[models.JantriVillageMapping]) -> Dict[str, Any]:
    cat_map = {c.id: c.code for c in db.query(models.JantriCategory).all()}
    doc_map = {d.id: d for d in db.query(models.JantriDocument).all()}

    published = 0
    unpublished = 0
    agri = 0
    na = 0
    np = 0
    corp = 0
    approval_statuses: Dict[str, int] = {}
    doc_buckets: Dict[int, Dict[str, Any]] = {}

    for m in mappings:
        if m.is_published:
            published += 1
        else:
            unpublished += 1
        at = (m.area_type or "RURAL").upper()
        cc = (cat_map.get(m.category_id) or "").upper()
        if at == "NAGARPALIKA":
            np += 1
        elif at == "CORPORATION":
            corp += 1
        elif cc == "AGRICULTURE":
            agri += 1
        elif cc == "NON_AGRICULTURE":
            na += 1

        st = m.approval_status or "Unknown"
        approval_statuses[st] = approval_statuses.get(st, 0) + 1

        d = doc_map.get(m.document_id)
        if m.document_id not in doc_buckets:
            doc_buckets[m.document_id] = {
                "document_id": m.document_id,
                "file_name": d.file_name if d else f"Doc #{m.document_id}",
                "area_type": d.area_type if d else at,
                "scan_status": d.scan_status if d else "UNKNOWN",
                "mapping_count": 0,
                "published_count": 0,
                "page_ranges": [],
            }
        b = doc_buckets[m.document_id]
        b["mapping_count"] += 1
        if m.is_published:
            b["published_count"] += 1
        b["page_ranges"].append({
            "mapping_id": m.id,
            "village_id": m.village_id,
            "village_name": m.raw_village_name or "",
            "area_type": at,
            "category_code": cc,
            "is_published": bool(m.is_published),
            "approval_status": st,
            "pdf_start_page": m.pdf_start_page,
            "pdf_end_page": m.pdf_end_page,
        })

    return {
        "total": len(mappings),
        "published": published,
        "unpublished": unpublished,
        "agriculture": agri,
        "non_agriculture": na,
        "nagarpalika": np,
        "corporation": corp,
        "approval_statuses": approval_statuses,
        "documents": list(doc_buckets.values()),
    }


def _load_master_record(db: Session, entity_type: str, entity_id: int) -> Dict[str, Any]:
    et = (entity_type or "").strip().upper()
    if et == "AREA":
        et = "VILLAGE"

    if et == "DISTRICT":
        obj = db.query(models.JantriDistrict).filter_by(id=entity_id).first()
        if not obj:
            raise ValueError(f"District #{entity_id} not found.")
        return {
            "id": obj.id, "entity_type": "DISTRICT", "name_gu": obj.name_gu, "name_en": obj.name_en or "",
            "aliases": obj.code or "", "is_active": bool(obj.is_active), "is_deleted": bool(obj.is_deleted),
            "district_id": obj.id, "district_name": f"{obj.name_gu} ({obj.name_en or ''})",
            "taluka_id": None, "taluka_name": None,
        }
    if et == "TALUKA":
        obj = db.query(models.JantriTaluka).filter_by(id=entity_id).first()
        if not obj:
            raise ValueError(f"Taluka #{entity_id} not found.")
        d = db.query(models.JantriDistrict).filter_by(id=obj.district_id).first()
        return {
            "id": obj.id, "entity_type": "TALUKA", "name_gu": obj.name_gu, "name_en": obj.name_en or "",
            "aliases": obj.aliases or "", "is_active": bool(obj.is_active), "is_deleted": bool(obj.is_deleted),
            "district_id": obj.district_id, "district_name": f"{d.name_gu} ({d.name_en or ''})" if d else f"#{obj.district_id}",
            "taluka_id": obj.id, "taluka_name": f"{obj.name_gu} ({obj.name_en or ''})",
        }
    if et == "VILLAGE":
        obj = db.query(models.JantriVillage).filter_by(id=entity_id).first()
        if not obj:
            raise ValueError(f"Village #{entity_id} not found.")
        t = db.query(models.JantriTaluka).filter_by(id=obj.taluka_id).first()
        d = db.query(models.JantriDistrict).filter_by(id=t.district_id).first() if t else None
        return {
            "id": obj.id, "entity_type": "VILLAGE", "name_gu": obj.name_gu, "name_en": obj.name_en or "",
            "aliases": obj.aliases or "", "is_active": bool(obj.is_active), "is_deleted": bool(obj.is_deleted),
            "district_id": d.id if d else None, "district_name": f"{d.name_gu} ({d.name_en or ''})" if d else "",
            "taluka_id": obj.taluka_id, "taluka_name": f"{t.name_gu} ({t.name_en or ''})" if t else f"#{obj.taluka_id}",
        }
    if et == "LOCAL_BODY":
        obj = db.query(models.JantriLocalBody).filter_by(id=entity_id).first()
        if not obj:
            raise ValueError(f"Local Body #{entity_id} not found.")
        d = db.query(models.JantriDistrict).filter_by(id=obj.district_id).first()
        return {
            "id": obj.id, "entity_type": "LOCAL_BODY", "name_gu": obj.name_gu, "name_en": obj.name_en or "",
            "aliases": obj.aliases or "", "body_type": obj.body_type, "is_active": bool(obj.is_active), "is_deleted": bool(obj.is_deleted),
            "district_id": obj.district_id, "district_name": f"{d.name_gu} ({d.name_en or ''})" if d else f"#{obj.district_id}",
            "taluka_id": None, "taluka_name": None,
        }
    if et == "TP_SCHEME":
        obj = db.query(models.JantriTPScheme).filter_by(id=entity_id).first()
        if not obj:
            raise ValueError(f"TP Scheme #{entity_id} not found.")
        d = db.query(models.JantriDistrict).filter_by(id=obj.district_id).first()
        return {
            "id": obj.id, "entity_type": "TP_SCHEME", "name_gu": obj.name_gu, "name_en": obj.name_en or "",
            "aliases": obj.aliases or "", "scheme_number": obj.scheme_number, "is_active": bool(obj.is_active), "is_deleted": bool(obj.is_deleted),
            "district_id": obj.district_id, "district_name": f"{d.name_gu} ({d.name_en or ''})" if d else f"#{obj.district_id}",
            "taluka_id": obj.taluka_id, "taluka_name": None,
        }
    raise ValueError(f"Unsupported entity_type for preview: {entity_type}")


def _mappings_for_master(db: Session, et: str, rec: Dict[str, Any]) -> List[models.JantriVillageMapping]:
    if et == "DISTRICT":
        return db.query(models.JantriVillageMapping).filter_by(district_id=rec["id"]).all()
    if et == "TALUKA":
        return db.query(models.JantriVillageMapping).filter_by(taluka_id=rec["id"]).all()
    if et == "VILLAGE":
        return db.query(models.JantriVillageMapping).filter_by(village_id=rec["id"]).all()
    if et == "LOCAL_BODY":
        names = [v for v in (rec["name_en"], rec["name_gu"]) if v]
        if not names:
            return []
        return db.query(models.JantriVillageMapping).filter(
            models.JantriVillageMapping.district_id == rec["district_id"],
            models.JantriVillageMapping.local_body.in_(names),
        ).all()
    if et == "TP_SCHEME":
        names = [v for v in (rec["name_en"], rec["name_gu"], rec.get("scheme_number")) if v]
        if not names:
            return []
        return db.query(models.JantriVillageMapping).filter(
            models.JantriVillageMapping.district_id == rec["district_id"],
            models.JantriVillageMapping.tp_scheme.in_(names),
        ).all()
    return []


def _detect_page_range_conflicts(src_maps: List[models.JantriVillageMapping], tgt_maps: List[models.JantriVillageMapping]) -> List[Dict[str, Any]]:
    conflicts = []
    for sm in src_maps:
        for tm in tgt_maps:
            if sm.document_id != tm.document_id or sm.category_id != tm.category_id:
                continue
            s1, e1 = sm.pdf_start_page or 0, sm.pdf_end_page or 0
            s2, e2 = tm.pdf_start_page or 0, tm.pdf_end_page or 0
            if s1 <= e2 and s2 <= e1:
                conflicts.append({
                    "document_id": sm.document_id,
                    "category_id": sm.category_id,
                    "source_mapping_id": sm.id,
                    "target_mapping_id": tm.id,
                    "source_range": f"{s1}-{e1}",
                    "target_range": f"{s2}-{e2}",
                    "message": f"Doc #{sm.document_id} page range overlap: Source #{sm.id} ({s1}-{e1}) vs Target #{tm.id} ({s2}-{e2})",
                })
    return conflicts


def preview_merge_masters(db: Session, entity_type: str, source_id: int, target_id: int) -> Dict[str, Any]:
    """Strictly read-only Merge impact preview across master entities."""
    et = (entity_type or "").strip().upper()
    if et == "AREA":
        et = "VILLAGE"
    if source_id == target_id:
        raise ValueError("Source and Target cannot be the same record.")

    src = _load_master_record(db, et, source_id)
    tgt = _load_master_record(db, et, target_id)

    blocking_reasons: List[str] = []
    warnings: List[str] = []
    conflicts: List[Dict[str, Any]] = []

    if src["is_deleted"]:
        blocking_reasons.append(f"Source {et} #{source_id} is soft-deleted.")
    if tgt["is_deleted"]:
        blocking_reasons.append(f"Target {et} #{target_id} is soft-deleted.")

    is_cross_district = False
    if et in ("TALUKA", "VILLAGE", "LOCAL_BODY", "TP_SCHEME"):
        if src["district_id"] != tgt["district_id"]:
            is_cross_district = True
            blocking_reasons.append(
                f"Cross-district merge blocked: Source belongs to District #{src['district_id']} ({src['district_name']}) "
                f"while Target belongs to District #{tgt['district_id']} ({tgt['district_name']})."
            )

    src_maps = _mappings_for_master(db, et, src)
    tgt_maps = _mappings_for_master(db, et, tgt)
    src_summary = _summarize_mappings(db, src_maps)
    tgt_summary = _summarize_mappings(db, tgt_maps)

    page_range_conflicts = _detect_page_range_conflicts(src_maps, tgt_maps)
    for prc in page_range_conflicts:
        conflicts.append({"type": "PAGE_RANGE_OVERLAP", **prc})
        warnings.append(prc["message"])

    if src_summary["published"] > 0:
        warnings.append(f"Source has {src_summary['published']} published mapping(s) that would change ownership.")
    if tgt_summary["published"] > 0:
        warnings.append(f"Target has {tgt_summary['published']} published mapping(s).")

    # Children / Duplicate comparison
    children_comparison: Dict[str, Any] = {}
    if et == "TALUKA":
        src_vils = db.query(models.JantriVillage).filter_by(taluka_id=source_id, is_deleted=False).order_by(models.JantriVillage.name_en).all()
        tgt_vils = db.query(models.JantriVillage).filter_by(taluka_id=target_id, is_deleted=False).order_by(models.JantriVillage.name_en).all()
        tgt_indexed = [(v, _alias_set(v.name_gu, v.name_en, v.aliases)) for v in tgt_vils]

        duplicates = []
        unique_src = []
        matched_tgt_ids = set()
        for sv in src_vils:
            s_keys = _alias_set(sv.name_gu, sv.name_en, sv.aliases)
            match_tv = None
            overlap = []
            for tv, t_keys in tgt_indexed:
                inter = sorted(s_keys & t_keys)
                if inter:
                    match_tv = tv
                    overlap = inter
                    break
            if match_tv:
                matched_tgt_ids.add(match_tv.id)
                duplicates.append({
                    "source_id": sv.id, "source_name_gu": sv.name_gu, "source_name_en": sv.name_en,
                    "target_id": match_tv.id, "target_name_gu": match_tv.name_gu, "target_name_en": match_tv.name_en,
                    "matched_on": overlap,
                })
            else:
                unique_src.append({"id": sv.id, "name_gu": sv.name_gu, "name_en": sv.name_en, "aliases": sv.aliases or ""})

        unique_tgt = [
            {"id": tv.id, "name_gu": tv.name_gu, "name_en": tv.name_en, "aliases": tv.aliases or ""}
            for tv in tgt_vils if tv.id not in matched_tgt_ids
        ]
        if duplicates:
            warnings.append(f"{len(duplicates)} duplicate village name(s)/alias(es) detected between Source and Target.")
        children_comparison = {
            "child_type": "VILLAGE",
            "source_count": len(src_vils),
            "target_count": len(tgt_vils),
            "duplicate_count": len(duplicates),
            "duplicates": duplicates,
            "unique_source": unique_src,
            "unique_target": unique_tgt,
            "source_children": [{"id": v.id, "name_gu": v.name_gu, "name_en": v.name_en, "aliases": v.aliases or ""} for v in src_vils],
            "target_children": [{"id": v.id, "name_gu": v.name_gu, "name_en": v.name_en, "aliases": v.aliases or ""} for v in tgt_vils],
        }
    elif et == "DISTRICT":
        src_tals = db.query(models.JantriTaluka).filter_by(district_id=source_id, is_deleted=False).all()
        tgt_tals = db.query(models.JantriTaluka).filter_by(district_id=target_id, is_deleted=False).all()
        tgt_indexed = [(t, _alias_set(t.name_gu, t.name_en, t.aliases)) for t in tgt_tals]
        duplicates, unique_src, matched_tgt_ids = [], [], set()
        for st in src_tals:
            s_keys = _alias_set(st.name_gu, st.name_en, st.aliases)
            match_tt = next((tt for tt, tk in tgt_indexed if s_keys & tk), None)
            if match_tt:
                matched_tgt_ids.add(match_tt.id)
                duplicates.append({
                    "source_id": st.id, "source_name_gu": st.name_gu, "source_name_en": st.name_en,
                    "target_id": match_tt.id, "target_name_gu": match_tt.name_gu, "target_name_en": match_tt.name_en,
                })
            else:
                unique_src.append({"id": st.id, "name_gu": st.name_gu, "name_en": st.name_en})
        unique_tgt = [{"id": tt.id, "name_gu": tt.name_gu, "name_en": tt.name_en} for tt in tgt_tals if tt.id not in matched_tgt_ids]
        children_comparison = {
            "child_type": "TALUKA",
            "source_count": len(src_tals),
            "target_count": len(tgt_tals),
            "duplicate_count": len(duplicates),
            "duplicates": duplicates,
            "unique_source": unique_src,
            "unique_target": unique_tgt,
        }

    # Audit logs for source & target
    audits = db.query(models.JantriAuditLog).filter(
        models.JantriAuditLog.entity_type == et,
        models.JantriAuditLog.entity_id.in_([source_id, target_id]),
    ).order_by(models.JantriAuditLog.id.desc()).limit(25).all()

    return {
        "mode": "MERGE_PREVIEW",
        "read_only": True,
        "entity_type": et,
        "source": src,
        "target": tgt,
        "is_cross_district": is_cross_district,
        "is_blocked": len(blocking_reasons) > 0,
        "blocking_reasons": blocking_reasons,
        "warnings": warnings,
        "conflicts": conflicts,
        "page_range_conflicts": page_range_conflicts,
        "children_comparison": children_comparison,
        "mapping_impact": {
            "source": src_summary,
            "target": tgt_summary,
            "combined_total": src_summary["total"] + tgt_summary["total"],
            "combined_published": src_summary["published"] + tgt_summary["published"],
        },
        "audit_logs": [
            {
                "id": a.id, "entity_id": a.entity_id, "action": a.action,
                "performed_by": a.performed_by, "details": a.details,
                "timestamp": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audits
        ],
    }


def preview_move_master(db: Session, entity_type: str, source_id: int, target_parent_id: int) -> Dict[str, Any]:
    """Strictly read-only Move impact preview (moving a master record to a new parent)."""
    et = (entity_type or "").strip().upper()
    if et == "AREA":
        et = "VILLAGE"

    src = _load_master_record(db, et, source_id)
    blocking_reasons: List[str] = []
    warnings: List[str] = []
    conflicts: List[Dict[str, Any]] = []

    if src["is_deleted"]:
        blocking_reasons.append(f"Source {et} #{source_id} is soft-deleted.")

    if et in ("TALUKA", "LOCAL_BODY", "TP_SCHEME"):
        parent_type = "DISTRICT"
        target_parent = _load_master_record(db, "DISTRICT", target_parent_id)
        current_parent_id = src["district_id"]
        current_parent = _load_master_record(db, "DISTRICT", current_parent_id) if current_parent_id else None
        is_cross_district = bool(current_parent_id != target_parent_id)
    elif et == "VILLAGE":
        parent_type = "TALUKA"
        target_parent = _load_master_record(db, "TALUKA", target_parent_id)
        current_parent_id = src["taluka_id"]
        current_parent = _load_master_record(db, "TALUKA", current_parent_id) if current_parent_id else None
        is_cross_district = bool(src["district_id"] != target_parent["district_id"])
    else:
        raise ValueError(f"Move preview is not supported for entity_type={entity_type}")

    if target_parent["is_deleted"]:
        blocking_reasons.append(f"Target parent {parent_type} #{target_parent_id} is soft-deleted.")
    if current_parent_id == target_parent_id:
        blocking_reasons.append(f"Source {et} #{source_id} is already under {parent_type} #{target_parent_id}.")

    # Check duplicate names under target parent
    s_keys = _alias_set(src["name_gu"], src["name_en"], src.get("aliases"))
    siblings = []
    if et == "TALUKA":
        siblings = db.query(models.JantriTaluka).filter_by(district_id=target_parent_id, is_deleted=False).all()
    elif et == "VILLAGE":
        siblings = db.query(models.JantriVillage).filter_by(taluka_id=target_parent_id, is_deleted=False).all()
    elif et == "LOCAL_BODY":
        siblings = db.query(models.JantriLocalBody).filter_by(district_id=target_parent_id, is_deleted=False).all()
    elif et == "TP_SCHEME":
        siblings = db.query(models.JantriTPScheme).filter_by(district_id=target_parent_id, is_deleted=False).all()

    duplicates_in_target = []
    for sib in siblings:
        if sib.id == source_id:
            continue
        inter = sorted(s_keys & _alias_set(sib.name_gu, sib.name_en, getattr(sib, "aliases", "")))
        if inter:
            duplicates_in_target.append({
                "id": sib.id, "name_gu": sib.name_gu, "name_en": sib.name_en, "matched_on": inter
            })
            conflicts.append({
                "type": "DUPLICATE_IN_TARGET_PARENT",
                "message": f"Duplicate name/alias under target parent: #{sib.id} {sib.name_gu} ({sib.name_en})",
            })

    if duplicates_in_target:
        warnings.append(f"Found {len(duplicates_in_target)} duplicate sibling(s) under target {parent_type} #{target_parent_id}.")

    src_maps = _mappings_for_master(db, et, src)
    mapping_summary = _summarize_mappings(db, src_maps)
    if mapping_summary["published"] > 0:
        warnings.append(f"{mapping_summary['published']} published mapping(s) would be affected by moving this record.")
    if is_cross_district:
        warnings.append("Cross-district move: historical PDF documents and district_id on mappings would be impacted.")

    child_villages_count = 0
    if et == "TALUKA":
        child_villages_count = db.query(models.JantriVillage).filter_by(taluka_id=source_id, is_deleted=False).count()

    return {
        "mode": "MOVE_PREVIEW",
        "read_only": True,
        "entity_type": et,
        "parent_type": parent_type,
        "source": src,
        "current_parent": current_parent,
        "target_parent": target_parent,
        "is_cross_district": is_cross_district,
        "is_blocked": len(blocking_reasons) > 0,
        "blocking_reasons": blocking_reasons,
        "warnings": warnings,
        "conflicts": conflicts,
        "duplicates_in_target_parent": duplicates_in_target,
        "child_villages_count": child_villages_count,
        "mapping_impact": mapping_summary,
    }
