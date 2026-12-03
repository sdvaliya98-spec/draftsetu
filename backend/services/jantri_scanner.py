"""
DraftSetu — Jantri PDF Scanner and Normalization Engine
=======================================================
Provides automated, asynchronous scanning for large multi-page Jantri PDFs.
Features:
- Page-by-page streaming text extraction using pypdf.
- OCR fallback for scanned/image pages.
- Multi-lingual (Gujarati / English) regex extraction for District, Taluka, Village, and printed page numbers.
- Consecutive page grouping with boundary detection.
- Validation checks: page gaps, duplicate ranges, OCR confidence, unidentified pages.
- Village-specific PDF slice generator for fast web viewing.
"""

import os
import re
import io
import json
import time
import uuid
import socket
import logging
import threading
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone, timedelta

from pypdf import PdfReader, PdfWriter
from sqlalchemy import update, and_, or_
from sqlalchemy.exc import IntegrityError, OperationalError

# OCR Fallback imports
_ocr_engine = None
_ocr_lock = threading.Lock()
_dispatcher_lock = threading.Lock()
_dispatcher_thread: Optional[threading.Thread] = None
_shutdown_event = threading.Event()
DEFAULT_LEASE_TTL_SECONDS = int(os.getenv("JANTRI_WORKER_LEASE_TTL_SECONDS", "120"))


def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        with _ocr_lock:
            if _ocr_engine is None:
                try:
                    from rapidocr_onnxruntime import RapidOCR
                    _ocr_engine = RapidOCR(use_cls=False)
                    logging.getLogger("backend.jantri_scanner").info("✅ Embedded RapidOCR engine initialized (use_cls=False).")
                except Exception as e:
                    logging.getLogger("backend.jantri_scanner").warning(f"RapidOCR unavailable: {e}")
    return _ocr_engine


def run_ocr_on_page(pdf_path: str, page_idx_0: int, pdf_doc=None, scale: float = 1.2) -> Tuple[str, bool]:
    """
    Renders a PDF page to PIL image using pypdfium2 and applies embedded RapidOCR
    serialized via _ocr_lock for thread-safe ONNX runtime access.
    Accepts an optional open pypdfium2.PdfDocument handle to avoid reopening large PDFs per page.
    Returns (extracted_text, is_ocr_successful).
    """
    owns_doc = False
    pdf = pdf_doc
    try:
        import pypdfium2 as pdfium
        if pdf is None:
            pdf = pdfium.PdfDocument(pdf_path)
            owns_doc = True
        if page_idx_0 < 0 or page_idx_0 >= len(pdf):
            return "", False
        page = pdf[page_idx_0]
        bitmap = page.render(scale=scale)
        pil_img = bitmap.to_pil()

        engine = get_ocr_engine()
        if engine:
            with _ocr_lock:
                result, _ = engine(pil_img, use_cls=False)
            if result:
                lines = [line[1] for line in result if line and len(line) > 1 and line[1].strip()]
                text = "\n".join(lines).strip()
                return text, len(text) > 20
    except Exception as err:
        logging.getLogger("backend.jantri_scanner").warning(f"[OCR] Error scanning page {page_idx_0 + 1}: {err}")
    finally:
        if owns_doc and pdf is not None:
            try:
                pdf.close()
            except Exception:
                pass
    return "", False


from backend import database
from backend.database import SessionLocal
_initial_session_local = SessionLocal


def _open_session():
    if SessionLocal is not _initial_session_local:
        return SessionLocal()
    return database.SessionLocal()


from backend.models import (
    JantriDistrict, JantriTaluka, JantriVillage,
    JantriCategory, JantriDocument, JantriVillageMapping, JantriScanJob,
    JantriWorkerLease, JantriScanPageCheckpoint,
)

logger = logging.getLogger("backend.jantri_scanner")

# Gujarati numeral to ASCII digit map
GUJARATI_DIGIT_MAP = {
    '૦': '0', '૧': '1', '૨': '2', '૩': '3', '૪': '4',
    '૫': '5', '૬': '6', '૭': '7', '૮': '8', '૯': '9'
}

ASCII_TO_GUJARATI_DIGIT_MAP = {v: k for k, v in GUJARATI_DIGIT_MAP.items()}

def gujarati_to_ascii_digits(text: str) -> str:
    """Converts Gujarati numerals to standard ASCII digits."""
    if not text:
        return text
    return "".join(GUJARATI_DIGIT_MAP.get(ch, ch) for ch in text)

def ascii_to_gujarati_digits(text: str) -> str:
    """Converts standard ASCII digits to Gujarati numerals."""
    if not text:
        return text
    return "".join(ASCII_TO_GUJARATI_DIGIT_MAP.get(ch, ch) for ch in text)

def clean_field_text(val: Optional[str]) -> Optional[str]:
    """Trims whitespace and punctuation artifacts from parsed field values."""
    if not val:
        return None
    val = val.strip(" :-;,./\t\r\n|[](){}")
    # Remove unwanted internal extra spaces
    val = re.sub(r"\s+", " ", val)
    return val if val else None

# Legacy font dictionary mappings
LEGACY_DISTRICT_MARKERS = [
    r"HL<,F\s*P", r"HL<,F", r"જિલ્લાનું\s*નામ", r"જિલ્લો", r"District(?:\s*Name)?"
]

LEGACY_TALUKA_MARKERS = [
    r"TF,]SFP", r"TF,]SF", r"તાલુકાનું\s*નામ", r"તાલુકો", r"Taluka(?:\s*Name)?", r"Sub[- ]*District"
]

LEGACY_VILLAGE_MARKERS = [
    r"UFDG]\s*GFDP", r"UFDG]", r"UFD", r"ગામનું\s*નામ", r"ગામ\s*નામ", r"ગામ", r"Village(?:\s*Name)?"
]

NOISE_WORDS = {
    "rs.per", "rs.", "sq.mts", "acre", "per", "b[tl", "hdlg", "lagl%fit", "l%fit", "algb[tl",
    ";\"j[", "g\\az", "bzfaf", "blgh", "ttjmjf/l", "ufdt/", "zc[^ff\\s", "jfl6hi", "vf{wmlus",
    "superintendent", "stamps", "gandhinagar", "gujarat", "asr", "2011 final", "final statement", "statement",
    "rates", "jantri", "government", "revenue", "department", "other", "survey", "numbers",
    "calculation", "base", "rate", "ખેતી", "બિનખેતી", "જમીન", "સર્વે", "નંબર", "પાના", "પાનું"
}

def clean_val(v: Optional[str]) -> Optional[str]:
    """Cleans punctuation artifacts and extra whitespace from extracted string."""
    if not v:
        return None
    v = re.sub(r"[;:\-,\./\\|\[\]\(\)\{\}\*]+", " ", v)
    v = re.sub(r"\s+", " ", v).strip()
    return v if v else None


def preserve_pdf_text(v: Optional[str]) -> Optional[str]:
    """Preserves exact PDF-printed text (hyphens, parentheses, slashes, dots, commas), collapsing only whitespace."""
    if not v:
        return None
    v = re.sub(r"\s+", " ", v).strip(" \t\r\n:;")
    return v if v else None

def is_noise(line: str) -> bool:
    """Returns True if the line consists mostly of boilerplate noise tokens."""
    l = line.lower()
    if re.match(r"^\s*final\s*$", l):
        return True
    for n in NOISE_WORDS:
        if n in l:
            return True
    return False

# Noise tokens that should not be accepted as village names
VILLAGE_NOISE_TOKENS = [
    "નમૂનો", "નમૂના", "નંબર", "પાના", "પાનું", "દર", "વાર્ષિક", "મૂલ્યાંકન",
    "ખેતી", "બિનખેતી", "ગામ", "ગામનું", "નામ", "જિલ્લો", "તાલુકો", "વિસ્તાર",
    "કોડ", "સર્વે", "બ્લોક", "ક્રમ", "રકમ", "રૂપિયા", "ચો.મી.", "હેક્ટર",
    "village", "form", "rate", "district", "taluka", "page", "sr",
    "corporation", "authority", "nagarpalika", "tps", "final", "asr", "statement"
]

GUJARAT_MAJOR_DISTRICTS = [
    "AHMEDABAD", "AMRELI", "ANAND", "ARVALLI", "BANASKANTHA", "BHARUCH",
    "BHAVNAGAR", "BOTAD", "CHHOTAUDEPUR", "DAHOD", "DANGS", "DEVBHUMI DWARKA",
    "GANDHINAGAR", "GIR SOMNATH", "JAMNAGAR", "JUNAGADH", "KACHCHH", "KHEDA",
    "MAHESANA", "MAHISAGAR", "MORBI", "NARMADA", "NAVSARI", "PANCHMAHALS",
    "PATAN", "PORBANDAR", "RAJKOT", "SABARKANTHA", "SURAT", "SURENDRANAGAR",
    "TAPI", "VADODARA", "VALSAD"
]

def is_valid_village_candidate(candidate: str) -> bool:
    """Checks whether a candidate string looks like a legitimate village name."""
    if not candidate or len(candidate) < 2 or len(candidate) > 60:
        return False
    lower = candidate.lower()
    words = [w.strip() for w in re.split(r"[\s\-_]+", lower) if w.strip()]
    meaningful_words = [w for w in words if w not in VILLAGE_NOISE_TOKENS and not w.isdigit()]
    return len(meaningful_words) > 0

def is_garbled_or_sparse(text: str) -> bool:
    """Detects whether text layer is missing, sparse, or garbled by unmapped font glyphs."""
    if not text or len(re.sub(r"\s+", "", text)) < 15:
        return True
    if len(re.findall(r"/g\d+", text)) >= 5:
        return True
    if text.count("#") > 15 and len(re.findall(r"[a-zA-Z\u0A80-\u0AFF]", text)) < 15:
        return True
    return False

def _normalize_tp_key(tp: Optional[str]) -> str:
    """Normalizes OCR spacing/punctuation noise in TP scheme names for grouping comparisons."""
    return re.sub(r"[\s\.\-]+", "", (tp or "").upper())


def _normalize_village_group_key(village: Optional[str]) -> str:
    """Normalizes OCR whitespace/hyphen variance in village names strictly for grouping comparisons."""
    return re.sub(r"[\s\-–]+", "", (village or "").strip().upper())


def _merge_csv_tokens(existing: Optional[str], incoming: Optional[str], limit: int = 60) -> Optional[str]:
    """Merges comma-separated survey/FP tokens without duplicates, preserving order."""
    seen = set()
    merged: List[str] = []
    for chunk in (existing or "", incoming or ""):
        for tok in chunk.split(","):
            t = tok.strip()
            if t and t not in seen:
                seen.add(t)
                merged.append(t)
                if len(merged) >= limit:
                    return ", ".join(merged)
    return ", ".join(merged) if merged else None


def _extract_corporation_tables(lines: List[str], data: Dict[str, Any]) -> None:
    """Extracts Survey/Block/C.S. numbers, FP numbers, Ward/TP hints, and Rates from Corporation pages."""
    import json

    surveys: List[str] = []
    fps: List[str] = []
    seen_s = set()
    seen_fp = set()
    rate_row_numbers: Optional[List[int]] = None
    pending_kind: Optional[str] = None  # "FP" | "SURVEY" | None

    def _add_tokens(target_list: List[str], seen_set: set, tokens: List[str], cap: int = 40):
        for tok in tokens:
            t = tok.strip()
            if t and t not in seen_set and len(target_list) < cap:
                seen_set.add(t)
                target_list.append(t)

    for l in lines[3:]:
        ls = l.strip()
        if not ls:
            continue
        lu = ls.upper()

        # Ward / Zone hint
        if not data.get("ward_name"):
            wm = re.search(r"\b(?:WARD|ZONE|વોર્ડ)\s*(?:NO\.?)?\s*[:\-]?\s*([A-Za-z0-9\-/]{1,20})", ls, re.IGNORECASE)
            if wm and not re.search(r"BOUNDARY|VALUE", wm.group(1), re.IGNORECASE):
                data["ward_name"] = wm.group(1).strip()

        # Single-line Shreedhara Corporation table row: "<ZONE_CODE> <rate1> <rate2> [rate3..7]"
        row_m = re.match(r"^([A-Za-z0-9/\-]{2,25})\s+((?:\d{2,6}\s+){1,6}\d{2,6})$", ls)
        if row_m and ("/" in row_m.group(1) or "-" in row_m.group(1)):
            zone_code = row_m.group(1).strip()
            nums = [int(n) for n in row_m.group(2).split()]
            if not data.get("ward_name") and re.match(r"^W-\d+", zone_code, re.IGNORECASE):
                data["ward_name"] = zone_code.split("/")[0]
            if not data.get("tp_scheme"):
                tp_in_zone = re.search(r"(TP\d+)", zone_code, re.IGNORECASE)
                if tp_in_zone:
                    data["tp_scheme"] = tp_in_zone.group(1).upper()
            if rate_row_numbers is None and len(nums) >= 2:
                rate_row_numbers = nums
            pending_kind = "SURVEY"
            continue

        # Value-zone code on its own line (OCR Ahmedabad layout: "21/1", "21/1/A", "1/212/3/A")
        if re.match(r"^(\d+/\d+(?:/[A-Za-z0-9]+)*)$", ls):
            _add_tokens(surveys, seen_s, [ls])
            pending_kind = None
            continue

        # Explicit FP. No / F.P. No marker
        if re.search(r"\bF\.?\s*P\.?\s*No\b", ls, re.IGNORECASE):
            pending_kind = "FP"
            same_line_fp = re.findall(r"\b\d+(?:/[A-Za-z0-9]+)?\b", re.sub(r"\bF\.?\s*P\.?\s*No\.?", "", ls, flags=re.IGNORECASE))
            _add_tokens(fps, seen_fp, same_line_fp)
            continue

        # Explicit Survey No / C.S.NO. / Block. No marker
        if re.search(r"\b(?:Survey\s*No|C\.?\s*S\.?\s*NO|Block\.?\s*No)\b", ls, re.IGNORECASE):
            pending_kind = "SURVEY"
            same_line_sv = re.findall(r"\b\d+(?:/[A-Za-z0-9]+)?\b", re.sub(r"\b(?:Survey\s*No|C\.?\s*S\.?\s*NO|Block\.?\s*No)\.?", "", ls, flags=re.IGNORECASE))
            _add_tokens(surveys, seen_s, same_line_sv)
            continue

        # Continuation list of plot / survey numbers
        if pending_kind and re.search(r"\b\d+\b", ls):
            clean_plot_line = re.sub(r"and\s+all\s+other\s+plots.*$", "", ls, flags=re.IGNORECASE)
            clean_plot_line = re.sub(r"included\s+in\s+the\s+z[o0]ne.*$", "", clean_plot_line, flags=re.IGNORECASE)
            plot_toks = re.findall(r"\b\d+(?:/[A-Za-z0-9]+)?\b", clean_plot_line)
            if plot_toks:
                if pending_kind == "FP":
                    _add_tokens(fps, seen_fp, plot_toks)
                else:
                    _add_tokens(surveys, seen_s, plot_toks)
            if "BOUNDARY" in lu or "Z0NE BOUNDARY" in lu:
                pending_kind = None

    if surveys:
        data["survey_numbers"] = ", ".join(surveys[:40])
    if fps:
        data["fp_number"] = ", ".join(fps[:40])

    # Fallback multi-line OCR rate extraction if no single-line Shreedhara rate row matched
    if rate_row_numbers is None:
        ocr_nums = [int(l.strip()) for l in lines[6:40] if re.match(r"^\d{3,6}$", l.strip())]
        if len(ocr_nums) >= 4:
            rate_row_numbers = ocr_nums

    if rate_row_numbers:
        if len(rate_row_numbers) >= 4:
            rates = {
                "residential": rate_row_numbers[0],
                "office": rate_row_numbers[1],
                "commercial": rate_row_numbers[2],
                "industrial": rate_row_numbers[3],
            }
            if len(rate_row_numbers) >= 5:
                rates["open_plot"] = rate_row_numbers[4]
            data["category_flags"] = "RESIDENTIAL,OFFICE,COMMERCIAL,INDUSTRIAL"
        else:
            rates = {
                "agri_irrigated": rate_row_numbers[0],
                "agri_non_irrigated": rate_row_numbers[1],
            }
            data["category_flags"] = "AGRICULTURE"
        data["rate_details"] = json.dumps(rates)


def _clean_header_district(fragment: str) -> Optional[str]:
    """Strips trailing PDF page indicators from a district header fragment while preserving exact text."""
    if not fragment:
        return None
    stripped = re.sub(r"(?:[\s,]+(?:\bPAGE\b.*|\d+\s+OF\s+\d+.*))$", "", fragment, flags=re.IGNORECASE)
    cand = preserve_pdf_text(stripped)
    if cand and not is_noise(cand) and cand.upper() not in ("HL", "TF", "HL<,M", "TF,]SF"):
        return cand
    return None


def extract_page_metadata(
    page_text: str,
    page_idx: int = 1,
    detection_method: str = "Native Text",
    default_area_type: str = "RURAL",
    doc_local_body: Optional[str] = None
) -> Dict[str, Any]:
    """
    Universal Gujarat Garvi Jantri Metadata Extractor.
    Supports 4 Area Types:
    1. Rural - Agriculture
    2. Rural - Non-Agriculture
    3. Nagarpalika (Combined Agriculture & Non-Agriculture)
    4. Municipal Corporation / Authority (Urban Corporation / Urban Development Authority)
    """
    import json
    data = {
        "area_type": default_area_type or "RURAL",
        "raw_district": None,
        "raw_taluka": None,
        "local_body": doc_local_body,
        "raw_village": None,
        "tp_scheme": None,
        "ward_name": None,
        "fp_number": None,
        "survey_numbers": None,
        "rate_details": None,
        "category_flags": None,
        "printed_page": None,
        "detected_category_hint": None,
        "detection_method": detection_method,
        "is_scanned_or_sparse": False
    }

    if is_garbled_or_sparse(page_text):
        data["is_scanned_or_sparse"] = True
        return data

    lines = [l.strip() for l in page_text.split("\n") if l.strip()]

    # 1. Printed Page Number extraction
    for l in lines[:15]:
        pm = re.search(r"(\d+\s+of\s+\d+)", l, re.IGNORECASE)
        if pm:
            data["printed_page"] = pm.group(1).strip()
            break
        m = re.search(r"(?:Page|પાના\s*નં(?:બર|\.)?|પાનું)\s*[:\-]?\s*([0-9૦-૯]+)(?:\s+of\s+[0-9]+)?", l, re.IGNORECASE)
        if m:
            data["printed_page"] = gujarati_to_ascii_digits(m.group(1))
            break

    # 2. Area Type Classifier
    is_corp = False
    is_np = False
    for l in lines[:10]:
        l_upper = l.upper()
        if (
            "CORPORATION/AUTHORITY" in l_upper or
            "CORPORATION / AUTHORITY" in l_upper or
            "મહાનગરપાલિકા" in l or
            "સત્તામંડળ" in l or
            "AUTHORITY" in l_upper or
            "CORPORATION" in l_upper
        ):
            is_corp = True
            break
        elif "NAGARPALIKA" in l_upper or "નગરપાલિકા" in l or "MUNICIPALITY" in l_upper:
            is_np = True
            break

    if is_corp:
        data["area_type"] = "CORPORATION"
    elif is_np:
        data["area_type"] = "NAGARPALIKA"

    # 3. Corporation / Authority Extraction
    if data["area_type"] == "CORPORATION":
        data["detected_category_hint"] = "URBAN_RATES"
        for idx, l in enumerate(lines[:15]):
            # District (Shreedhara repeated HL<,M header or standard label)
            if not data["raw_district"]:
                dm_type1 = re.search(r"HL<,M(?:\s+HL<,M)*\s*[:：\-]\s*([A-Za-z0-9_\u0A80-\u0AFF \t\.\-\(\)/]{3,55})", l, re.IGNORECASE)
                dm = dm_type1 or re.search(r"(?:District|જિલ્લો|જિKલ્લો_s)\s*[:：\-]?\s*([A-Za-z0-9_\u0A80-\u0AFF \t\.\-\(\)/]{3,55})", l, re.IGNORECASE)
                if dm:
                    cand_d = _clean_header_district(dm.group(1))
                    if cand_d:
                        data["raw_district"] = cand_d

            # Taluka / Authority / Local Body (supports colon variants and verified full-line OCR tokens like gAMC / 鼠AUDA -TP)
            lb_matched_line = False
            if not data["raw_taluka"] or not data["local_body"]:
                bm = re.match(r"^([A-Za-z\u0A80-\u0AFF \t\.\-\(\)/]{3,45}?)\s+TF,\]SF", l)
                if bm:
                    cand_t = preserve_pdf_text(bm.group(1))
                    if cand_t and cand_t.upper() not in ("HL", "TF", "HL<,M", "TF,]SF"):
                        lb_matched_line = True
                        if not data["raw_taluka"]:
                            data["raw_taluka"] = cand_t
                        if not data["local_body"]:
                            data["local_body"] = cand_t
                else:
                    tm = re.search(r"(?:Taluka|તાલુકો|તાhલુkકોs|ઓથોsરી\x8eટી\x8e|ઓથોરીટી)\s*[:：\-]?\s*(.+)", l, re.IGNORECASE)
                    if tm:
                        val = preserve_pdf_text(re.sub(r"\b(?:PAGE\s*)?\d+\s+OF\s+\d+.*$", "", tm.group(1), flags=re.IGNORECASE))
                        if val and val.upper() not in ("HL", "TF", "HL<,M", "TF,]SF"):
                            lb_matched_line = True
                            if not data["raw_taluka"]:
                                data["raw_taluka"] = val
                            if not data["local_body"]:
                                data["local_body"] = val
                    else:
                        lb_m = re.match(
                            r"^\s*(?:[^:：]{0,12}[:：]\s*|[A-Za-z\u4e00-\u9fff]{1,3}\s*)?(AMC|AUDA|VMC|VUDA|RMC|RUDA|SMC|SUDA|BADA)(?:\s*[-–]\s*(?:TP|REVENUE))?\s*$",
                            l,
                            re.IGNORECASE,
                        )
                        if lb_m:
                            lb_code = lb_m.group(1).upper()
                            lb_matched_line = True
                            if not data["local_body"]:
                                data["local_body"] = lb_code
                            if not data["raw_taluka"]:
                                data["raw_taluka"] = lb_code

            # Area / Locality / TP Scheme:
            # 1) Explicit Shreedhara / Gujarati / English Area keyword labels
            # 2) Anchored line-start prefix label requiring a genuine colon (: or ：), never mid-line R...-
            raw_area_candidate = None
            am = re.search(
                r"(?:lJ:TFZ\s*GFD(?:\s+lJ:TFZ\s*GFD)*|UFDG\]\s*GFD(?:\s+UFDG\]\s*GFD)*|Area|વિસ્તાર|વિaસ્તાતાhરી|ટી\x8e\.પીj/ગાhમ|ટી\.પી/ગામ)\s*[:：\-]\s*(.+)",
                l,
                re.IGNORECASE,
            )
            used_next_line_for_area = False
            if am:
                raw_area_candidate = am.group(1)
            elif not lb_matched_line and not re.search(
                r"(?:HL<,M|TF,\]SF|\b(?:District|જિલ્લો|Taluka|તાલુકો|ઓથોરીટી|ASR|CORPORATION|AUTHORITY|Survey|Block|Plot|Zone|Rate|Remark|Date|Form)\b|\d+\s+of\s+\d+)",
                l,
                re.IGNORECASE,
            ):
                cm = re.match(r"^\s*[^:：]{0,20}[:：]+\s*(.*)$", l)
                if cm:
                    after_colon = cm.group(1).strip(" \t:：")
                    if after_colon:
                        if (
                            after_colon.upper() not in GUJARAT_MAJOR_DISTRICTS
                            and not after_colon.startswith("(")
                            and not re.match(r"^\d", after_colon)
                        ):
                            raw_area_candidate = after_colon
                    elif idx + 1 < len(lines):
                        nxt = lines[idx + 1].strip()
                        if (
                            nxt
                            and nxt.upper() not in GUJARAT_MAJOR_DISTRICTS
                            and not nxt.startswith("(")
                            and not re.match(r"^\d+\s+of\s+\d+$", nxt, re.IGNORECASE)
                            and not re.search(r"\b(?:AMC|AUDA|ASR|CORPORATION|AUTHORITY)\b", nxt, re.IGNORECASE)
                        ):
                            raw_area_candidate = nxt
                            used_next_line_for_area = True

            if raw_area_candidate:
                raw_area_str = re.sub(r"\b(?:PAGE\s*)?\d+\s+OF\s+\d+.*$", "", raw_area_candidate.strip(), flags=re.IGNORECASE).strip()
                cand_v = None
                cand_tp = None
                if "-" in raw_area_str or "–" in raw_area_str:
                    tp_split = re.search(
                        r"[-–\s]+((?:(?:FINAL|DRAFT|SANCTIONED|UNDER\s+PROCESS|SUBMIT+ED)\b[\s\-–]*(?:SUBMIT+ED\s+|SANCTIONED\s+)?)(?:T\.?\s*P\.?\s*S?\.?\b|TPS\b|SCHEME\b).*)$",
                        raw_area_str,
                        re.IGNORECASE,
                    )
                    if re.search(r"[-–]\s*DASKROI\s*$", raw_area_str, re.IGNORECASE):
                        cand_v = preserve_pdf_text(re.sub(r"[-–]\s*DASKROI\s*$", "", raw_area_str, flags=re.IGNORECASE))
                        if data["raw_taluka"] in (None, "AMC", "AUDA"):
                            data["raw_taluka"] = "DASKROI"
                    elif tp_split and tp_split.start() > 0:
                        cand_v = preserve_pdf_text(raw_area_str[:tp_split.start()])
                        cand_tp = preserve_pdf_text(tp_split.group(1))
                    else:
                        parts = re.split(r"[-–]", raw_area_str, 1)
                        right_up = parts[1].strip().upper()
                        if parts[0].strip() and not re.match(r"^T\.?\s*P\.?\s*S?\b", parts[0].strip(), re.IGNORECASE) and any(
                            k in right_up for k in ("TP", "T.P", "TPS", "SCHEME")
                        ):
                            cand_v = preserve_pdf_text(parts[0])
                            cand_tp = preserve_pdf_text(parts[1])
                        else:
                            cand_v = preserve_pdf_text(raw_area_str)
                elif "TP" in raw_area_str.upper() or "T.P" in raw_area_str.upper():
                    cand_tp = preserve_pdf_text(raw_area_str)
                    cand_v = preserve_pdf_text(raw_area_str)
                else:
                    cand_v = preserve_pdf_text(raw_area_str)

                # Filter out obvious garbage/noise tokens (without rejecting valid - FINAL area headers)
                if cand_v and is_valid_village_candidate(cand_v) and not is_noise(cand_v) and "%" not in cand_v:
                    if not data["raw_village"] or (cand_tp and not data["tp_scheme"]):
                        data["raw_village"] = cand_v
                        if cand_tp:
                            data["tp_scheme"] = cand_tp
                    # Attach wrapped standalone TP scheme line immediately following area header (e.g. T.P.S. NO.- 28 / SUBMITED T.P.S -204)
                    if data["raw_village"] and not data["tp_scheme"]:
                        tp_lookahead_start = idx + 2 if used_next_line_for_area else idx + 1
                        for w_l in lines[tp_lookahead_start : tp_lookahead_start + 4]:
                            w_s = w_l.strip()
                            if (
                                w_s
                                and "ASR" not in w_s.upper()
                                and re.match(
                                    r"^(?:(?:SUBMIT+ED|DRAFT|FINAL|SANCTIONED)\s+)?T\.?\s*P\.?\s*S?\.?\s*(?:NO\.?)?[\s\-–]*\d+\b",
                                    w_s,
                                    re.IGNORECASE,
                                )
                            ):
                                data["tp_scheme"] = preserve_pdf_text(w_s)
                                break

        # Fallback district detection (strict word boundary, skipping area/village lines to avoid ANANDPAR -> ANAND)
        if not data["raw_district"]:
            non_area_top = [
                l.upper() for l in lines[:8]
                if not re.search(r"(?:lJ:TFZ\s*GFD|UFDG\]\s*GFD|\bAREA\b|વિસ્તાર|ગામ)", l, re.IGNORECASE)
            ]
            for d in GUJARAT_MAJOR_DISTRICTS:
                if any(re.search(r"\b" + re.escape(d) + r"\b", l_up) for l_up in non_area_top):
                    data["raw_district"] = d
                    break

        # Fallback local body detection (AMC, AUDA, etc.)
        if not data["local_body"]:
            for b in ["AMC", "AUDA", "VMC", "VUDA", "RMC", "RUDA", "SMC", "SUDA", "BADA"]:
                if any(re.search(r"\b" + b + r"\b", l.upper()) for l in lines[:8]):
                    data["local_body"] = b
                    if not data["raw_taluka"]:
                        data["raw_taluka"] = b
                    break

        # Rates and Survey/FP extraction (supports both Shreedhara native tables and multi-line OCR layout)
        _extract_corporation_tables(lines, data)

        return data

    # 4. Nagarpalika Extraction
    if data["area_type"] == "NAGARPALIKA":
        data["detected_category_hint"] = "COMBINED"
        data["category_flags"] = "AGRICULTURE,NON_AGRICULTURE"
        for l in lines[:15]:
            if not data["raw_district"]:
                # Handle repeated Type1 label: "HL<,M HL<,M ... : AMRELI Page 1 of 64"
                dm_type1 = re.search(r"HL<,M(?:\s+HL<,M)*\s*[:：\-]\s*([A-Za-z0-9_\u0A80-\u0AFF \t\.\-\(\)/]{3,55})", l, re.IGNORECASE)
                dm = dm_type1 or re.search(r"(?:District|જિલ્લો)\s*[:：\-]\s*([A-Za-z0-9_\u0A80-\u0AFF \t\.\-\(\)/]{3,55})", l, re.IGNORECASE)
                if dm:
                    cand_d = _clean_header_district(dm.group(1))
                    if cand_d:
                        data["raw_district"] = cand_d

            if not data["raw_taluka"]:
                # Legacy layout puts Taluka name before TF,]SF label (e.g. "AMRELI TF,]SF TF,]SF ...")
                bm = re.match(r"^([A-Za-z\u0A80-\u0AFF \t\.\-\(\)/]{3,45}?)\s+TF,\]SF", l)
                if bm:
                    cand_t = preserve_pdf_text(bm.group(1))
                    if cand_t and cand_t.upper() not in ("HL", "TF", "HL<,M", "TF,]SF"):
                        data["raw_taluka"] = cand_t
                        if not data["local_body"]:
                            data["local_body"] = cand_t
                else:
                    tm = re.search(r"(?:Taluka|તાલુકો)\s*[:：\-]\s*([A-Za-z\u0A80-\u0AFF \t\.\-\(\)/]{3,45})", l, re.IGNORECASE)
                    if tm:
                        cand_t = preserve_pdf_text(re.sub(r"\b(?:PAGE\s*)?\d+\s+OF\s+\d+.*$", "", tm.group(1), flags=re.IGNORECASE))
                        if cand_t and cand_t.upper() not in ("HL", "TF", "HL<,M", "TF,]SF"):
                            data["raw_taluka"] = cand_t
                            if not data["local_body"]:
                                data["local_body"] = cand_t

            vm = re.search(r"(?:Area|Village(?:\s*Name)?|ગામનું\s*નામ|ગામ|વિસ્તાર|lJ:TFZ\s*GFD(?:\s+lJ:TFZ\s*GFD)*|UFDG\]\s*GFD(?:\s+UFDG\]\s*GFD)*)\s*[:：\-]\s*([A-Za-z\u0A80-\u0AFF \t\.\-\(\)/]{3,60})", l, re.IGNORECASE)
            if vm and not data["raw_village"]:
                cand_v = preserve_pdf_text(re.sub(r"\b(?:PAGE\s*)?\d+\s+OF\s+\d+.*$", "", vm.group(1), flags=re.IGNORECASE))
                if cand_v and is_valid_village_candidate(cand_v):
                    data["raw_village"] = cand_v

        if not data["raw_district"]:
            non_area_top = [
                l.upper() for l in lines[:8]
                if not re.search(r"(?:lJ:TFZ\s*GFD|UFDG\]\s*GFD|\bAREA\b|\bVILLAGE\b|વિસ્તાર|ગામ)", l, re.IGNORECASE)
            ]
            for d in GUJARAT_MAJOR_DISTRICTS:
                if any(re.search(r"\b" + re.escape(d) + r"\b", l_up) for l_up in non_area_top):
                    data["raw_district"] = d
                    break

        # Extract confirmed Tika & Zone identifiers without inventing any numbers
        tika_matches = sorted(set(re.findall(r"\bTIKA\s*[:\-]?\s*([0-9]+(?:/[0-9]+)?)", page_text, re.IGNORECASE)))
        zone_matches = sorted(set(re.findall(r"\bW/\d+/[A-Za-z0-9/]+\b", page_text)))
        if tika_matches:
            tika_nos = sorted(set(t.split("/")[0] for t in tika_matches), key=lambda x: int(x) if x.isdigit() else 9999)
            data["area_sub_type"] = "TIKA"
            data["ward_name"] = ", ".join(f"TIKA:{t}" for t in tika_matches[:5])
            if data["raw_village"] and len(tika_nos) == 1:
                data["tika_display_name"] = f"{data['raw_village']} (Tika No. {tika_nos[0]})"
        elif zone_matches:
            data["area_sub_type"] = "ZONE"
            data["ward_name"] = ", ".join(zone_matches[:5])
        else:
            data["area_sub_type"] = "LOCALITY"

        return data

    # 5. Rural Extraction (Standard Backward-Compatible Logic)
    text_lower = page_text.lower()
    if "algb[tl" in text_lower or "બિનખેતી" in text_lower or "non-agriculture" in text_lower or "બિન ખેતી" in text_lower:
        data["detected_category_hint"] = "NON_AGRICULTURE"
        data["category_flags"] = "NON_AGRICULTURE"
    elif "b[tl hdlg" in text_lower or "ખેતી" in text_lower or "agriculture" in text_lower:
        data["detected_category_hint"] = "AGRICULTURE"
        data["category_flags"] = "AGRICULTURE"

    dist_m = re.search(r"(?:જિલ્લાનું\s*નામ|જિલ્લો|District(?:\s*Name)?)\s*[:\-]\s*([A-Za-z\u0A80-\u0AFF \t\.\-\(\)/,']{2,60})", page_text, re.IGNORECASE)
    if dist_m and not is_noise(dist_m.group(1)):
        data["raw_district"] = preserve_pdf_text(dist_m.group(1))

    tal_m = re.search(r"(?:તાલુકાનું\s*નામ|તાલુકો|Taluka(?:\s*Name)?|Sub[- ]*District)\s*[:\-]\s*([A-Za-z\u0A80-\u0AFF \t\.\-\(\)/,']{2,60})", page_text, re.IGNORECASE)
    if tal_m and not is_noise(tal_m.group(1)):
        data["raw_taluka"] = preserve_pdf_text(tal_m.group(1))

    vil_m = re.search(r"(?:ગામનું\s*નામ|ગામ\s*નામ|ગામ|Village(?:\s*Name)?)\s*[:\-]\s*([A-Za-z\u0A80-\u0AFF \t\.\-\(\)/,']{2,80})", page_text, re.IGNORECASE)
    if vil_m and not is_noise(vil_m.group(1)):
        data["raw_village"] = preserve_pdf_text(vil_m.group(1))

    # Pattern A: Non-Agriculture ASR
    if not data["raw_village"]:
        for i, l in enumerate(lines[:8]):
            m_vil_na = re.match(r"^([A-Za-z\u0A80-\u0AFF][A-Za-z\u0A80-\u0AFF\s\.\-\(\)/,]{1,80}?)\s+(?:Rs\.\s*per|Rs\b|દર|રૂ\.)", l, re.IGNORECASE)
            if m_vil_na:
                cand = preserve_pdf_text(m_vil_na.group(1))
                if cand and not is_noise(cand):
                    data["raw_village"] = cand
                    if not data["raw_district"] and i >= 2:
                        for prev_line in lines[max(0, i-3):i]:
                            dt_m = (
                                re.match(r"^([A-Za-z\u0A80-\u0AFF][A-Za-z\u0A80-\u0AFF \-\.]{2,35}?)\s{2,}([A-Za-z\u0A80-\u0AFF][A-Za-z\u0A80-\u0AFF \-\.]{2,35})$", prev_line.strip())
                                or re.match(r"^([A-Za-z\u0A80-\u0AFF\-]{3,25})\s+([A-Za-z\u0A80-\u0AFF\-]{3,25})$", prev_line.strip())
                            )
                            if dt_m:
                                data["raw_district"] = preserve_pdf_text(dt_m.group(1))
                                data["raw_taluka"] = preserve_pdf_text(dt_m.group(2))
                                break
                    break

    # Pattern B: Agriculture ASR
    if not data["raw_village"]:
        for i, l in enumerate(lines[:12]):
            if any(re.search(pat, l, re.IGNORECASE) for pat in [r"UFDG]\s*GFDP", r"UFDG]", r"ગામનું\s*નામ", r"Village"]):
                for next_l in lines[i+1:i+6]:
                    if is_noise(next_l):
                        continue
                    m_cand = re.match(r"^([A-Za-z\u0A80-\u0AFF][A-Za-z\u0A80-\u0AFF\s\.\-\(\)/,]{1,80})$", next_l.strip())
                    if m_cand:
                        cand = preserve_pdf_text(m_cand.group(1))
                        if cand and not is_noise(cand):
                            data["raw_village"] = cand
                            break
                break

    # Pattern B2: District & Taluka from Agriculture ASR
    if not data["raw_district"] or not data["raw_taluka"]:
        for i, l in enumerate(lines[:6]):
            dist_legacy_m = re.match(r"^([A-Za-z\u0A80-\u0AFF][A-Za-z\u0A80-\u0AFF\s\.\-]{2,35}?)\s*HL<,F", l)
            if dist_legacy_m:
                data["raw_district"] = preserve_pdf_text(dist_legacy_m.group(1))
                for sub_l in lines[i+1:i+4]:
                    sub_s = sub_l.strip()
                    if not sub_s or "Page" in sub_s or re.search(r"\d", sub_s):
                        continue
                    m_tal_cand = re.match(r"^([A-Za-z\u0A80-\u0AFF][A-Za-z\u0A80-\u0AFF\s\-\(\)/,\.]{2,60})$", sub_s)
                    if m_tal_cand:
                        cand_t = preserve_pdf_text(m_tal_cand.group(1))
                        if cand_t and not is_noise(cand_t) and is_valid_village_candidate(cand_t):
                            data["raw_taluka"] = cand_t
                            break
                break

    return data


def _normalize_match_token(val: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (val or "").strip()).lower()


def _compact_taluka_token(val: Optional[str]) -> str:
    """Normalizes spaces and hyphens for exact multi-word/hyphenated taluka matching."""
    return re.sub(r"[\s\-]+", "", (val or "").strip().lower())


# Verified official spelling variants (compact lowercase) -> canonical compact lowercase
VERIFIED_TALUKA_EQUIVALENTS = {
    "lilia": "liliya",
    "liliya": "lilia",
}


def _matches_aliases(aliases_val: Optional[str], candidate: str) -> bool:
    if not aliases_val or not candidate:
        return False
    cand_norm = _normalize_match_token(candidate)
    tokens = [t.strip().lower() for t in re.split(r"[,;|]+", aliases_val) if t.strip()]
    return cand_norm in tokens


def resolve_district_and_taluka(
    db,
    raw_dist: Optional[str],
    raw_tal: Optional[str],
    fallback_district_id: Optional[int]
) -> Tuple[Optional["JantriDistrict"], Optional["JantriTaluka"], str, str]:
    """
    Read-only match of detected district and taluka strings against active, non-deleted masters
    (exact, normalized, or alias). NEVER auto-creates master records during scanning.
    Returns (district, taluka, dist_match_type, tal_match_type).
    """
    from backend.models import JantriDistrict, JantriTaluka

    district = None
    taluka = None
    dist_match = "NEW"
    tal_match = "NEW"

    # Step A: Resolve District (read-only exact normalized match; NEVER substring match or substitute)
    clean_d = (raw_dist or "").strip()
    has_pdf_district = bool(clean_d and clean_d not in ("અજ્ઞાત", "અજ્ઞાત (Unidentified Page)"))
    if has_pdf_district:
        norm_d = _normalize_match_token(clean_d)
        compact_d = _compact_taluka_token(clean_d)
        dist_candidates = db.query(JantriDistrict).filter(
            JantriDistrict.is_deleted == False
        ).all()
        exact_hits = [
            d for d in dist_candidates
            if _normalize_match_token(d.name_gu) == norm_d
            or _normalize_match_token(d.name_en) == norm_d
            or _compact_taluka_token(d.name_gu) == compact_d
            or _compact_taluka_token(d.name_en) == compact_d
        ]
        if exact_hits:
            district = exact_hits[0]
            dist_match = "EXACT"
    elif fallback_district_id:
        # Only use document fallback when the PDF page header itself yielded NO district text
        district = db.query(JantriDistrict).filter_by(id=fallback_district_id, is_deleted=False).first()
        if district:
            dist_match = "FALLBACK"

    # Step B: Resolve Taluka (read-only, includes alias matching; NEVER auto-creates)
    if raw_tal and district:
        clean_t = raw_tal.strip()
        candidates = db.query(JantriTaluka).filter(
            JantriTaluka.district_id == district.id,
            JantriTaluka.is_deleted == False,
        ).all()
        exact = [t for t in candidates if _normalize_match_token(t.name_gu) == _normalize_match_token(clean_t) or _normalize_match_token(t.name_en) == _normalize_match_token(clean_t)]
        if len(exact) == 1:
            taluka = exact[0]
            tal_match = "EXACT"
        elif len(exact) > 1:
            taluka = exact[0]
            tal_match = "DUPLICATE"
        else:
            compact_clean = _compact_taluka_token(clean_t)
            equiv_clean = VERIFIED_TALUKA_EQUIVALENTS.get(compact_clean)
            compact_hits = [
                t for t in candidates
                if _compact_taluka_token(t.name_gu) == compact_clean
                or _compact_taluka_token(t.name_en) == compact_clean
                or (equiv_clean and _compact_taluka_token(t.name_en) == equiv_clean)
            ]
            if len(compact_hits) == 1:
                taluka = compact_hits[0]
                tal_match = "EXACT"
            elif len(compact_hits) > 1:
                taluka = compact_hits[0]
                tal_match = "DUPLICATE"
            else:
                alias_hits = [t for t in candidates if _matches_aliases(t.aliases, clean_t)]
                if alias_hits:
                    taluka = alias_hits[0]
                    tal_match = "ALIAS"
                else:
                    tal_match = "NEW"

    return district, taluka, dist_match, tal_match


def match_existing_village(db, taluka: "JantriTaluka", raw_village: str) -> Tuple[Optional["JantriVillage"], str]:
    """
    Read-only match of a village/area against existing non-deleted JantriVillage records
    under the parent taluka (exact, case-insensitive, or alias). NEVER auto-creates.
    """
    from backend.models import JantriVillage

    clean_v = raw_village.strip()
    norm_v = _normalize_match_token(clean_v)
    candidates = db.query(JantriVillage).filter(
        JantriVillage.taluka_id == taluka.id,
        JantriVillage.is_deleted == False,
    ).all()

    exact = [
        v for v in candidates
        if _normalize_match_token(v.name_gu) == norm_v or _normalize_match_token(v.name_en) == norm_v
    ]
    if len(exact) == 1:
        return exact[0], "EXACT"
    if len(exact) > 1:
        return exact[0], "DUPLICATE"

    alias_hits = [v for v in candidates if _matches_aliases(v.aliases, clean_v)]
    if alias_hits:
        return alias_hits[0], "ALIAS"

    return None, "NEW"


def resolve_or_create_village(db, taluka, raw_village: str):
    """Deprecated during scan: delegates to read-only match_existing_village so scans never auto-create masters."""
    v, _ = match_existing_village(db, taluka, raw_village)
    return v


def queue_staging_candidate(
    db,
    document_id: int,
    scan_job_id: Optional[str],
    entity_type: str,
    raw_name_gu: Optional[str],
    raw_name_en: Optional[str],
    suggested_parent_id: Optional[int],
    matched_master_id: Optional[int],
    match_type: str,
):
    """Stores an extracted master candidate in jantri_master_staging (deduplicated per document+entity+name+parent)."""
    from backend.models import JantriMasterStaging

    clean_gu = (raw_name_gu or "").strip()
    if not clean_gu or clean_gu == "અજ્ઞાત (Unidentified Page)" or clean_gu == "અજ્ઞાત":
        return None

    existing = db.query(JantriMasterStaging).filter_by(
        document_id=document_id,
        entity_type=entity_type,
        raw_name_gu=clean_gu,
        suggested_parent_id=suggested_parent_id,
    ).first()

    if existing:
        if existing.status != "PENDING":
            # Preserve APPROVED / REJECTED staging records and all review metadata untouched
            return existing
        existing.scan_job_id = scan_job_id
        if matched_master_id is not None:
            existing.matched_master_id = matched_master_id
        existing.match_type = match_type
        return existing

    row = JantriMasterStaging(
        document_id=document_id,
        scan_job_id=scan_job_id,
        entity_type=entity_type,
        raw_name_gu=clean_gu,
        raw_name_en=(raw_name_en or clean_gu).strip(),
        suggested_parent_id=suggested_parent_id,
        matched_master_id=matched_master_id,
        match_type=match_type,
        status="PENDING",
    )
    db.add(row)
    db.flush()
    return row


def generate_village_pdf_slice(
    source_pdf_path: str,
    start_page: int,
    end_page: int,
    output_path: str
) -> str:
    """
    Extracts a subset of 1-based pages [start_page, end_page] from source PDF
    into an optimized standalone PDF file for rapid client-side viewing.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    reader = PdfReader(source_pdf_path)
    writer = PdfWriter()

    # 1-based to 0-based indexing
    total = len(reader.pages)
    s_idx = max(0, start_page - 1)
    e_idx = min(total, end_page)

    for i in range(s_idx, e_idx):
        writer.add_page(reader.pages[i])

    with open(output_path, "wb") as f_out:
        writer.write(f_out)

    return output_path


def _utcnow_naive() -> datetime:
    """UTC timestamp stripped of tzinfo for consistent SQLite/PostgreSQL comparisons."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def make_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


def _commit_with_retry(db, max_attempts: int = 6) -> None:
    """Commits the current SQLAlchemy transaction with bounded retry on SQLite lock contention."""
    for attempt in range(1, max_attempts + 1):
        try:
            db.commit()
            return
        except OperationalError as op_err:
            err_lower = str(op_err).lower()
            if "locked" in err_lower or "busy" in err_lower:
                db.rollback()
                if attempt == max_attempts:
                    raise
                time.sleep(0.05 * attempt)
                continue
            raise


def ensure_worker_lease_row(db) -> None:
    """Idempotently guarantees singleton lease row id=1 exists in jantri_worker_leases."""
    exists = db.query(JantriWorkerLease.id).filter_by(id=1).first()
    if exists:
        return
    try:
        db.add(JantriWorkerLease(id=1))
        db.commit()
    except IntegrityError:
        db.rollback()
    except OperationalError:
        db.rollback()


def acquire_worker_lease(
    db,
    job_id: str,
    worker_id: str,
    ttl_seconds: int = DEFAULT_LEASE_TTL_SECONDS,
) -> bool:
    """
    Atomically acquires the global single-scanner DB lease (id=1) across processes.
    Succeeds only if no worker owns the lease, the same worker/job already holds it,
    or the previous lease has expired.
    """
    ensure_worker_lease_row(db)
    for attempt in range(1, 6):
        now = _utcnow_naive()
        expires = now + timedelta(seconds=ttl_seconds)
        try:
            res = db.execute(
                update(JantriWorkerLease)
                .where(
                    JantriWorkerLease.id == 1,
                    or_(
                        JantriWorkerLease.owner_job_id.is_(None),
                        and_(
                            JantriWorkerLease.owner_job_id == job_id,
                            JantriWorkerLease.owner_worker_id == worker_id,
                        ),
                        JantriWorkerLease.lease_expires_at.is_(None),
                        JantriWorkerLease.lease_expires_at < now,
                    ),
                )
                .values(
                    owner_worker_id=worker_id,
                    owner_job_id=job_id,
                    acquired_at=now,
                    heartbeat_at=now,
                    lease_expires_at=expires,
                )
            )
            if res.rowcount == 1:
                db.commit()
                return True
            db.rollback()
            return False
        except OperationalError as op_err:
            db.rollback()
            if ("locked" in str(op_err).lower() or "busy" in str(op_err).lower()) and attempt < 5:
                time.sleep(0.05 * attempt)
                continue
            raise
    return False


def renew_worker_lease(
    db,
    job_id: str,
    worker_id: str,
    ttl_seconds: int = DEFAULT_LEASE_TTL_SECONDS,
) -> bool:
    """Refreshes lease expiration and job heartbeat for the currently owning worker."""
    now = _utcnow_naive()
    expires = now + timedelta(seconds=ttl_seconds)
    res = db.execute(
        update(JantriWorkerLease)
        .where(
            JantriWorkerLease.id == 1,
            JantriWorkerLease.owner_worker_id == worker_id,
            JantriWorkerLease.owner_job_id == job_id,
        )
        .values(heartbeat_at=now, lease_expires_at=expires)
    )
    if res.rowcount != 1:
        return False
    db.execute(
        update(JantriScanJob)
        .where(
            JantriScanJob.job_id == job_id,
            JantriScanJob.worker_id == worker_id,
            JantriScanJob.status == "PROCESSING",
        )
        .values(heartbeat_at=now)
    )
    return True


def release_worker_lease(db, job_id: str, worker_id: str) -> None:
    """Releases the global worker lease only if currently owned by (worker_id, job_id)."""
    try:
        db.execute(
            update(JantriWorkerLease)
            .where(
                JantriWorkerLease.id == 1,
                JantriWorkerLease.owner_worker_id == worker_id,
                JantriWorkerLease.owner_job_id == job_id,
            )
            .values(
                owner_worker_id=None,
                owner_job_id=None,
                acquired_at=None,
                heartbeat_at=None,
                lease_expires_at=None,
            )
        )
        _commit_with_retry(db)
    except Exception as rel_err:
        db.rollback()
        logger.warning(f"[JantriWorker] Could not release lease for {job_id}: {rel_err}")


def recover_stale_jantri_jobs(
    db,
    lease_ttl_seconds: int = DEFAULT_LEASE_TTL_SECONDS,
) -> Dict[str, int]:
    """
    Safely recovers only genuinely stale PROCESSING jobs whose heartbeat and lease have expired.
    - Never interrupts QUEUED or PENDING jobs waiting in the FIFO queue.
    - Never interrupts a PROCESSING job owned by another live worker with a fresh heartbeat/lease.
    """
    ensure_worker_lease_row(db)
    now = _utcnow_naive()
    cutoff = now - timedelta(seconds=lease_ttl_seconds)

    lease = db.query(JantriWorkerLease).filter_by(id=1).first()
    active_lease_job = None
    if lease and lease.owner_job_id and lease.lease_expires_at:
        exp = lease.lease_expires_at.replace(tzinfo=None) if lease.lease_expires_at.tzinfo else lease.lease_expires_at
        if exp >= now:
            active_lease_job = lease.owner_job_id

    recovered_jobs = 0
    recovered_docs = 0
    skipped_live_jobs = 0

    processing_jobs = db.query(JantriScanJob).filter(
        JantriScanJob.status == "PROCESSING"
    ).all()

    fresh_doc_ids = set()
    for j in processing_jobs:
        hb = j.heartbeat_at.replace(tzinfo=None) if (j.heartbeat_at and j.heartbeat_at.tzinfo) else j.heartbeat_at
        has_fresh_hb = bool(hb is not None and hb >= cutoff)
        owns_fresh_lease = bool(active_lease_job == j.job_id)

        if has_fresh_hb or owns_fresh_lease:
            skipped_live_jobs += 1
            fresh_doc_ids.add(j.document_id)
            continue

        cp_page = j.last_checkpoint_page or j.current_page or 0
        j.status = "INTERRUPTED"
        j.error_message = (
            f"સર્વર પુનઃપ્રારંભ થવાના કારણે સ્કેનિંગ અટકી ગયેલ છે. "
            f"ચેકપોઇન્ટ પાના {cp_page} સુધી સુરક્ષિત છે; પુનઃ સ્કેન કરવાથી બાકીના પાનાથી શરૂ થશે. "
            f"(Interrupted due to stale/expired worker lease at page {cp_page})"
        )
        recovered_jobs += 1

        if lease and lease.owner_job_id == j.job_id:
            lease.owner_worker_id = None
            lease.owner_job_id = None
            lease.acquired_at = None
            lease.heartbeat_at = None
            lease.lease_expires_at = None

        doc = db.query(JantriDocument).filter_by(id=j.document_id).first()
        if doc and doc.scan_status == "SCANNING" and j.document_id not in fresh_doc_ids:
            doc.scan_status = "INTERRUPTED"
            recovered_docs += 1

    # Also clear any stale lease pointing to a job that is no longer active
    # (preserve fresh leases where another worker just claimed a QUEUED/PENDING job and is setting PROCESSING)
    if lease and lease.owner_job_id:
        owner_job = db.query(JantriScanJob).filter_by(job_id=lease.owner_job_id).first()
        exp = lease.lease_expires_at.replace(tzinfo=None) if (lease.lease_expires_at and lease.lease_expires_at.tzinfo) else lease.lease_expires_at
        is_lease_expired = bool(exp is None or exp < now)
        if (
            not owner_job
            or owner_job.status not in ("PROCESSING", "QUEUED", "PENDING")
            or (owner_job.status in ("QUEUED", "PENDING") and is_lease_expired)
        ):
            lease.owner_worker_id = None
            lease.owner_job_id = None
            lease.acquired_at = None
            lease.heartbeat_at = None
            lease.lease_expires_at = None

    # Recover orphaned SCANNING docs only if they have no live PROCESSING/QUEUED/PENDING job
    scanning_docs = db.query(JantriDocument).filter(
        JantriDocument.scan_status == "SCANNING"
    ).all()
    for d in scanning_docs:
        if d.id in fresh_doc_ids:
            continue
        live_job = db.query(JantriScanJob).filter(
            JantriScanJob.document_id == d.id,
            JantriScanJob.status.in_(["PROCESSING", "QUEUED", "PENDING"]),
        ).first()
        if not live_job:
            d.scan_status = "INTERRUPTED"
            recovered_docs += 1

    if recovered_jobs or recovered_docs or (lease is not None):
        _commit_with_retry(db)

    return {
        "recovered_jobs": recovered_jobs,
        "recovered_docs": recovered_docs,
        "skipped_live_jobs": skipped_live_jobs,
    }


def claim_next_queued_job(
    db,
    worker_id: str,
    preferred_job_id: Optional[str] = None,
    ttl_seconds: int = DEFAULT_LEASE_TTL_SECONDS,
) -> Optional[Dict[str, Any]]:
    """
    Atomically claims the next FIFO QUEUED/PENDING scan job across all worker processes
    using the database-backed singleton lease (jantri_worker_leases id=1).
    """
    recover_stale_jantri_jobs(db, lease_ttl_seconds=ttl_seconds)

    for _ in range(3):
        query = db.query(JantriScanJob).filter(
            JantriScanJob.status.in_(["QUEUED", "PENDING"])
        )
        if preferred_job_id:
            cand = query.filter(JantriScanJob.job_id == preferred_job_id).first()
            if cand is None:
                cand = query.order_by(JantriScanJob.id.asc()).first()
        else:
            cand = query.order_by(JantriScanJob.id.asc()).first()

        if not cand:
            return None

        if not acquire_worker_lease(db, cand.job_id, worker_id, ttl_seconds=ttl_seconds):
            return None

        now = _utcnow_naive()
        upd = db.execute(
            update(JantriScanJob)
            .where(
                JantriScanJob.job_id == cand.job_id,
                JantriScanJob.status.in_(["QUEUED", "PENDING"]),
            )
            .values(
                status="PROCESSING",
                worker_id=worker_id,
                heartbeat_at=now,
                error_message=None,
            )
        )
        if upd.rowcount != 1:
            db.rollback()
            release_worker_lease(db, cand.job_id, worker_id)
            continue

        doc = db.query(JantriDocument).filter_by(id=cand.document_id).first()
        if doc:
            doc.scan_status = "SCANNING"

        _commit_with_retry(db)
        return {
            "document_id": cand.document_id,
            "job_id": cand.job_id,
            "max_pages": cand.max_pages,
            "worker_id": worker_id,
        }
    return None


def _serialize_page_meta(meta: Dict[str, Any]) -> str:
    return json.dumps(meta, ensure_ascii=False)


def _deserialize_page_meta(raw_json: str) -> Dict[str, Any]:
    return json.loads(raw_json)


def _load_contiguous_page_checkpoints(
    db,
    document_id: int,
    max_page: int,
) -> Tuple[int, List[Dict[str, Any]]]:
    """
    Loads the highest contiguous 1..N prefix of durably saved page metadata checkpoints
    for document_id so a resumed scan never re-processes already-checkpointed pages.
    """
    rows = (
        db.query(JantriScanPageCheckpoint)
        .filter(
            JantriScanPageCheckpoint.document_id == document_id,
            JantriScanPageCheckpoint.page_num >= 1,
            JantriScanPageCheckpoint.page_num <= max_page,
        )
        .order_by(JantriScanPageCheckpoint.page_num.asc())
        .all()
    )
    loaded: List[Dict[str, Any]] = []
    expected_page = 1
    for r in rows:
        if r.page_num != expected_page:
            break
        try:
            meta = _deserialize_page_meta(r.metadata_json)
            meta["page_num"] = r.page_num
            loaded.append(meta)
            expected_page += 1
        except Exception as dec_err:
            logger.warning(f"[JantriCheckpoint] Corrupt checkpoint page {r.page_num} for doc #{document_id}: {dec_err}")
            break
    return len(loaded), loaded


def _upsert_page_checkpoints(db, document_id: int, batch_items: List[Dict[str, Any]]) -> None:
    """Idempotently upserts extracted per-page metadata checkpoints."""
    if not batch_items:
        return
    page_nums = [int(item["page_num"]) for item in batch_items]
    existing_rows = {
        r.page_num: r
        for r in db.query(JantriScanPageCheckpoint)
        .filter(
            JantriScanPageCheckpoint.document_id == document_id,
            JantriScanPageCheckpoint.page_num.in_(page_nums),
        )
        .all()
    }
    now = _utcnow_naive()
    for item in batch_items:
        p_num = int(item["page_num"])
        payload_json = _serialize_page_meta(item)
        method = item.get("detection_method", "Native Text")
        row = existing_rows.get(p_num)
        if row:
            row.detection_method = method
            row.metadata_json = payload_json
            row.updated_at = now
        else:
            db.add(
                JantriScanPageCheckpoint(
                    document_id=document_id,
                    page_num=p_num,
                    detection_method=method,
                    metadata_json=payload_json,
                )
            )


def clear_document_scan_checkpoints(db, document_id: int) -> None:
    """Removes stored page checkpoints for a document (used only for explicit clean full rescan)."""
    db.query(JantriScanPageCheckpoint).filter_by(document_id=document_id).delete(synchronize_session=False)
    _commit_with_retry(db)


def get_resumable_start_page(db, document_id: int) -> int:
    """Returns next 1-based page index if contiguous checkpoints exist (e.g. 1 if none)."""
    rows = (
        db.query(JantriScanPageCheckpoint.page_num)
        .filter(JantriScanPageCheckpoint.document_id == document_id)
        .order_by(JantriScanPageCheckpoint.page_num.asc())
        .all()
    )
    expected = 1
    for (p_num,) in rows:
        if p_num != expected:
            break
        expected += 1
    return expected


def run_jantri_pdf_scan(
    document_id: int,
    job_id: str,
    max_pages: Optional[int] = None,
    *,
    claimed_worker_id: Optional[str] = None,
    lease_ttl_seconds: Optional[int] = None,
    stop_event: Optional[threading.Event] = None,
):
    """
    Globally coordinated worker function to scan a Jantri PDF with:
    - Cross-process DB lease ownership + periodic heartbeat
    - Durable per-page metadata checkpoints + true resume from last checkpoint + 1
    - Preserved Phase 3B/5 Corporation OCR (scale=1.2, conditional native-text skip) & grouping
    - Mid-scan document deletion safety & protected-mapping preservation
    - Thread-safe OCR locking & SQLite lock contention retry
    """
    logger.info(f"[JantriScan] Starting background job {job_id} for Document ID: {document_id}")
    db = _open_session()
    ttl = lease_ttl_seconds if lease_ttl_seconds is not None else DEFAULT_LEASE_TTL_SECONDS
    worker_id = claimed_worker_id or make_worker_id()
    lease_held = False
    pdfium_doc = None

    try:
        # Acquire global lease if called directly (e.g. sync test or direct invocation)
        if claimed_worker_id is None:
            deadline = time.monotonic() + max(ttl + 10, 60)
            while not acquire_worker_lease(db, job_id, worker_id, ttl_seconds=ttl):
                if (stop_event and stop_event.is_set()) or _shutdown_event.is_set():
                    return
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for global Jantri worker lease for job {job_id}.")
                time.sleep(0.1)
            lease_held = True
        else:
            # Dispatcher already acquired lease before launching this run
            lease_held = True

        job = db.query(JantriScanJob).filter_by(job_id=job_id).first()
        doc = db.query(JantriDocument).filter_by(id=document_id).first()

        if not job or not doc:
            logger.error(f"[JantriScan] Job {job_id} or Doc {document_id} not found in DB.")
            return

        effective_max_pages = max_pages if max_pages is not None else job.max_pages
        now = _utcnow_naive()
        job.status = "PROCESSING"
        job.worker_id = worker_id
        job.heartbeat_at = now
        if effective_max_pages is not None:
            job.max_pages = effective_max_pages
        doc.scan_status = "SCANNING"
        renew_worker_lease(db, job_id, worker_id, ttl_seconds=ttl)
        _commit_with_retry(db)

        if not os.path.exists(doc.file_path):
            raise FileNotFoundError(f"PDF file does not exist on disk: {doc.file_path}")

        # Open PDF (and pre-open pypdfium2 document once if needed for OCR)
        logging.getLogger("pypdf").setLevel(logging.ERROR)
        reader = PdfReader(doc.file_path)
        total_pages = len(reader.pages)
        scan_limit = min(total_pages, effective_max_pages) if effective_max_pages else total_pages
        is_partial_scan = bool(effective_max_pages and scan_limit < total_pages)
        job.total_pages = scan_limit
        doc.total_pages = total_pages
        _commit_with_retry(db)

        # Read document configuration
        doc_area_type = getattr(doc, "area_type", "RURAL") or "RURAL"
        doc_local_body = getattr(doc, "local_body", None)

        # Load durable contiguous checkpoints so interrupted jobs resume from checkpoint + 1
        resume_cp_page, pages_meta = _load_contiguous_page_checkpoints(db, doc.id, scan_limit)
        start_page = resume_cp_page + 1
        if resume_cp_page > 0:
            job.resumed_from_page = start_page
            job.last_checkpoint_page = resume_cp_page
            job.current_page = resume_cp_page
            job.progress_percent = int((resume_cp_page / scan_limit) * 85) if scan_limit > 0 else 0
            doc.scanned_pages = resume_cp_page
            logger.info(
                f"[JantriScan] Job {job_id} resuming doc #{doc.id} from page {start_page}/{scan_limit} "
                f"({resume_cp_page} pages loaded from checkpoints)."
            )
        else:
            job.resumed_from_page = 0
            job.last_checkpoint_page = 0
        _commit_with_retry(db)

        try:
            import pypdfium2 as pdfium
            pdfium_doc = pdfium.PdfDocument(doc.file_path)
        except Exception:
            pdfium_doc = None

        pending_cp_batch: List[Dict[str, Any]] = []
        last_hb_ts = time.monotonic()

        # Step 1: Scan remaining pages (start_page..scan_limit) with durable checkpoints
        try:
            for p_idx in range(start_page, scan_limit + 1):
                should_stop = bool((stop_event and stop_event.is_set()) or _shutdown_event.is_set())
                if should_stop:
                    break

                # Refresh lease before slow OCR/page work if approaching 1/3 TTL
                if time.monotonic() - last_hb_ts >= max(1.0, ttl / 3.0):
                    if not renew_worker_lease(db, job_id, worker_id, ttl_seconds=ttl):
                        raise RuntimeError(f"Worker {worker_id} lost global scan lease on job {job_id}.")
                    _commit_with_retry(db)
                    last_hb_ts = time.monotonic()

                page = reader.pages[p_idx - 1]
                try:
                    text = page.extract_text() or ""
                except Exception as e:
                    logger.warning(f"[JantriScan] Error extracting text on page {p_idx}: {e}")
                    text = ""

                detection_method = "Native Text"
                meta = extract_page_metadata(
                    text, p_idx,
                    detection_method=detection_method,
                    default_area_type=doc_area_type,
                    doc_local_body=doc_local_body
                )

                # If text layer is missing, sparse, garbled by Type1 font, or CORPORATION page failed native extraction:
                # attempt serialized embedded OCR fallback (skip OCR when clean native text already parsed CORPORATION headers)
                if meta["is_scanned_or_sparse"] or is_garbled_or_sparse(text) or (doc_area_type == "CORPORATION" and not meta.get("raw_village")):
                    ocr_text, ocr_ok = run_ocr_on_page(doc.file_path, p_idx - 1, pdf_doc=pdfium_doc)
                    if ocr_ok:
                        meta = extract_page_metadata(
                            ocr_text, p_idx,
                            detection_method="RapidOCR",
                            default_area_type=doc_area_type,
                            doc_local_body=doc_local_body
                        )
                        meta["is_ocr_applied"] = True
                        text = ocr_text
                    else:
                        meta["is_ocr_applied"] = False

                meta["page_num"] = p_idx
                meta["page_text"] = text
                pages_meta.append(meta)
                pending_cp_batch.append(meta)

                stop_after_page = bool((stop_event and stop_event.is_set()) or _shutdown_event.is_set())
                should_flush = (
                    p_idx % 5 == 0
                    or p_idx == scan_limit
                    or bool(meta.get("is_ocr_applied"))
                    or stop_after_page
                )
                if should_flush:
                    # Verify document still exists before committing checkpoints (prevents StaleDataError)
                    doc_alive = db.query(JantriDocument.id).filter_by(id=document_id).first()
                    job_obj = db.query(JantriScanJob).filter_by(job_id=job_id).first()
                    if not doc_alive or not job_obj:
                        logger.warning(f"[JantriScan] Document #{document_id} deleted mid-scan; stopping job {job_id} cleanly.")
                        db.rollback()
                        if job_obj and not doc_alive:
                            job_obj.status = "FAILED"
                            job_obj.error_message = "Document was deleted during scan."
                            job_obj.completed_at = _utcnow_naive()
                            _commit_with_retry(db)
                        return

                    _upsert_page_checkpoints(db, document_id, pending_cp_batch)
                    pending_cp_batch.clear()

                    now = _utcnow_naive()
                    job_obj.current_page = p_idx
                    job_obj.last_checkpoint_page = p_idx
                    job_obj.progress_percent = int((p_idx / scan_limit) * 85) if scan_limit > 0 else 0
                    job_obj.heartbeat_at = now
                    doc_row = db.query(JantriDocument).filter_by(id=document_id).first()
                    if doc_row:
                        doc_row.scanned_pages = p_idx
                    renew_worker_lease(db, job_id, worker_id, ttl_seconds=ttl)
                    _commit_with_retry(db)
                    last_hb_ts = time.monotonic()

                    if stop_after_page:
                        break
        finally:
            if pdfium_doc is not None:
                try:
                    pdfium_doc.close()
                except Exception:
                    pass
                pdfium_doc = None

        # Handle graceful interruption (shutdown / simulated crash stop_event) cleanly preserving checkpoints
        if (stop_event and stop_event.is_set()) or _shutdown_event.is_set():
            doc_alive = db.query(JantriDocument).filter_by(id=document_id).first()
            job_obj = db.query(JantriScanJob).filter_by(job_id=job_id).first()
            if pending_cp_batch and doc_alive:
                _upsert_page_checkpoints(db, document_id, pending_cp_batch)
                last_p = int(pending_cp_batch[-1]["page_num"])
                pending_cp_batch.clear()
                if job_obj:
                    job_obj.current_page = last_p
                    job_obj.last_checkpoint_page = last_p
                doc_alive.scanned_pages = last_p
            if job_obj:
                cp_num = job_obj.last_checkpoint_page or job_obj.current_page or 0
                job_obj.status = "INTERRUPTED"
                job_obj.heartbeat_at = _utcnow_naive()
                job_obj.error_message = f"Scan interrupted cleanly at checkpoint page {cp_num}."
            if doc_alive:
                doc_alive.scan_status = "INTERRUPTED"
            _commit_with_retry(db)
            return

        # Verify document still exists before Step 2/3
        doc = db.query(JantriDocument).filter_by(id=document_id).first()
        job = db.query(JantriScanJob).filter_by(job_id=job_id).first()
        if not doc or not job:
            logger.warning(f"[JantriScan] Document #{document_id} removed before mapping persistence; aborting job {job_id}.")
            return

        # Step 2: Consecutive Village Grouping & Boundary Analysis
        groups: List[Dict[str, Any]] = []
        current_group: Optional[Dict[str, Any]] = None

        for item in pages_meta:
            p_num = item["page_num"]
            raw_v = item["raw_village"]
            raw_t = item["raw_taluka"]
            raw_d = item["raw_district"]
            item_area_type = item.get("area_type", doc_area_type)
            item_tp = item.get("tp_scheme")
            printed_p = item["printed_page"]
            is_sparse = item["is_scanned_or_sparse"]
            p_text = item.get("page_text", "")
            method = item.get("detection_method", "Native Text")

            if raw_v:
                # Page explicitly declared a locality / village / area
                same_group = False
                is_new_printed_section = bool(
                    printed_p and re.match(r"^(?:PAGE\s*)?1\s+OF\s+\d+$", printed_p.strip(), re.IGNORECASE)
                )
                if current_group and not is_new_printed_section:
                    same_village_key = (
                        _normalize_village_group_key(current_group["village"])
                        == _normalize_village_group_key(raw_v)
                    )
                    if item_area_type == "CORPORATION":
                        same_group = (
                            same_village_key and
                            _normalize_tp_key(current_group.get("tp_scheme")) == _normalize_tp_key(item_tp) and
                            (not raw_t or current_group["taluka"] == raw_t) and
                            (not item.get("ward_name") or not current_group.get("ward_name") or current_group.get("ward_name") == item.get("ward_name")) and
                            (not item.get("local_body") or not current_group.get("local_body") or current_group.get("local_body") == item.get("local_body"))
                        )
                    elif item_area_type == "NAGARPALIKA":
                        same_group = (
                            same_village_key and
                            (not raw_t or current_group["taluka"] == raw_t)
                        )
                    else:  # RURAL
                        same_group = (
                            same_village_key and
                            (not raw_t or current_group["taluka"] == raw_t) and
                            (not raw_d or current_group["district"] == raw_d)
                        )

                if same_group:
                    # Continuation of current village / TP scheme
                    current_group["end_page"] = p_num
                    if printed_p:
                        current_group["printed_pages"].append(printed_p)
                    current_group["survey_numbers"] = _merge_csv_tokens(current_group.get("survey_numbers"), item.get("survey_numbers"))
                    current_group["fp_number"] = _merge_csv_tokens(current_group.get("fp_number"), item.get("fp_number"))
                    if not current_group.get("rate_details") and item.get("rate_details"):
                        current_group["rate_details"] = item["rate_details"]
                    if not current_group.get("category_flags") and item.get("category_flags"):
                        current_group["category_flags"] = item["category_flags"]
                    if not current_group.get("ward_name") and item.get("ward_name"):
                        current_group["ward_name"] = item["ward_name"]
                else:
                    # New boundary
                    if current_group:
                        groups.append(current_group)

                    current_group = {
                        "village": raw_v,
                        "taluka": raw_t,
                        "district": raw_d,
                        "area_type": item_area_type,
                        "local_body": item.get("local_body") or doc_local_body,
                        "tp_scheme": item.get("tp_scheme"),
                        "ward_name": item.get("ward_name"),
                        "fp_number": item.get("fp_number"),
                        "survey_numbers": item.get("survey_numbers"),
                        "rate_details": item.get("rate_details"),
                        "category_flags": item.get("category_flags"),
                        "start_page": p_num,
                        "end_page": p_num,
                        "printed_pages": [printed_p] if printed_p else [],
                        "confidence": "HIGH",
                        "status": "Auto-detected",
                        "detection_method": method,
                        "is_sparse": is_sparse,
                        "notes": f"[પદ્ધતિ: {method}] ઓટો-ડિટેક્ટેડ સીમા રેન્જ ({item_area_type})"
                    }
            else:
                # Page has NO explicit village name header
                has_table_data_evidence = bool(
                    re.search(
                        r"(?:સર્વે\s*(?:નંબર|નં\.?)|બ્લોક\s*(?:નંબર|નં\.?)|survey\s*(?:no\.?|/)|block\.?\s*no\.?|F\.?\s*P\.?\s*No|C\.?\s*S\.?\s*NO|z[o0]ne\s*b[o0]undary|all\s+other\s+plots|[0-9૦-૯]+\s*\||\b(?:ચો\.?મી\.?|દર\s*રૂ\.|sq\.?\s*m|rs\.?\s*per)\b)",
                        p_text,
                        re.IGNORECASE,
                    )
                )
                is_new_printed_section = bool(printed_p and re.match(r"^1\s+of\s+\d+$", printed_p.strip(), re.IGNORECASE))
                can_continue = (
                    current_group is not None and
                    not is_sparse and
                    not is_new_printed_section and
                    has_table_data_evidence and
                    (not raw_t or current_group["taluka"] == raw_t) and
                    (not raw_d or current_group["district"] == raw_d)
                )

                if can_continue:
                    current_group["end_page"] = p_num
                    if printed_p:
                        current_group["printed_pages"].append(printed_p)
                    current_group["survey_numbers"] = _merge_csv_tokens(current_group.get("survey_numbers"), item.get("survey_numbers"))
                    current_group["fp_number"] = _merge_csv_tokens(current_group.get("fp_number"), item.get("fp_number"))
                    if not current_group.get("rate_details") and item.get("rate_details"):
                        current_group["rate_details"] = item["rate_details"]
                    if not current_group.get("category_flags") and item.get("category_flags"):
                        current_group["category_flags"] = item["category_flags"]
                    if not current_group.get("ward_name") and item.get("ward_name"):
                        current_group["ward_name"] = item["ward_name"]
                    if current_group["confidence"] == "HIGH":
                        current_group["confidence"] = "MEDIUM"
                        current_group["notes"] += f"; પાનું {p_num} ટેબલ સાતત્ય આધારે જૂથબદ્ધ થયેલ છે"
                else:
                    if current_group:
                        groups.append(current_group)
                        current_group = None

                    groups.append({
                        "village": "અજ્ઞાત (Unidentified Page)",
                        "taluka": raw_t or "અજ્ઞાત",
                        "district": raw_d or "અજ્ઞાત",
                        "area_type": item_area_type,
                        "local_body": item.get("local_body") or doc_local_body,
                        "tp_scheme": None,
                        "ward_name": None,
                        "fp_number": None,
                        "survey_numbers": None,
                        "rate_details": None,
                        "category_flags": None,
                        "start_page": p_num,
                        "end_page": p_num,
                        "printed_pages": [printed_p] if printed_p else [],
                        "confidence": "LOW",
                        "status": "Pending Review",
                        "detection_method": method,
                        "is_sparse": is_sparse,
                        "notes": f"[પદ્ધતિ: {method}] અજ્ઞાત અથવા સ્કેન કરેલ પેજ - એડમિન ચકાસણી જરૂરી છે (Requires Admin Review)"
                    })

        if current_group:
            groups.append(current_group)

        # Deduplicate groups by (start_page, end_page, village, tp_scheme) to protect against resume duplicates
        seen_group_keys = set()
        deduped_groups: List[Dict[str, Any]] = []
        for g in groups:
            g_key = (g.get("start_page"), g.get("end_page"), g.get("village"), g.get("tp_scheme"))
            if g_key not in seen_group_keys:
                seen_group_keys.add(g_key)
                deduped_groups.append(g)
        groups = deduped_groups

        # Step 3: Database Mapping Persisting & PDF-First Master Staging
        # Guard: never delete approved, published, reviewed, or manually edited mappings
        from backend.models import JantriLocalBody, JantriTPScheme, JantriMasterStaging, JantriAuditLog
        existing_maps = db.query(JantriVillageMapping).filter_by(document_id=doc.id).all()
        audit_map_ids = {
            row[0]
            for row in db.query(JantriAuditLog.mapping_id)
            .filter(JantriAuditLog.document_id == doc.id, JantriAuditLog.mapping_id.isnot(None))
            .all()
        }
        protected_map_ids = [
            m.id for m in existing_maps
            if bool(m.is_published)
            or m.approval_status in ("Approved", "Rejected")
            or m.reviewed_by is not None
            or m.reviewed_at is not None
            or (m.notes and m.notes.strip() and not m.notes.strip().startswith("[પદ્ધતિ:"))
            or m.id in audit_map_ids
        ]
        if protected_map_ids:
            raise RuntimeError(
                f"Aborted rescan for document #{doc.id}: protected mappings exist (IDs={protected_map_ids[:20]})."
            )

        # Remove only untouched auto-detected/pending mappings and PENDING staging rows
        db.query(JantriVillageMapping).filter(
            JantriVillageMapping.document_id == doc.id,
            JantriVillageMapping.is_published == False,
            JantriVillageMapping.approval_status.in_(["Auto-detected", "Pending Review"]),
            JantriVillageMapping.reviewed_by.is_(None),
            JantriVillageMapping.reviewed_at.is_(None),
        ).delete(synchronize_session="fetch")
        db.query(JantriMasterStaging).filter_by(document_id=doc.id, status="PENDING").delete()
        db.flush()

        detected_villages_count = 0
        mappings_created = 0
        groups_skipped = 0
        unresolved_talukas: List[str] = []
        staging_candidates_count = 0
        default_cat_id = doc.category_id or 1
        fallback_dist_id = doc.district_id

        for grp in groups:
            # Resolve District only; Taluka and Village are NEVER auto-matched (manual admin mapping).
            # Never substitute another district when PDF district text exists but is absent from District Master.
            dist_obj, _, dist_match, _ = resolve_district_and_taluka(
                db, grp["district"], None, fallback_dist_id
            )
            tal_obj = None
            tal_match = "NEW"

            # Queue District staging candidate if PDF extracted a district not present in master
            raw_d_clean = (grp.get("district") or "").strip()
            if raw_d_clean and raw_d_clean not in ("અજ્ઞાત", "અજ્ઞાત (Unidentified Page)") and not dist_obj:
                if queue_staging_candidate(
                    db, doc.id, job_id, "DISTRICT",
                    raw_d_clean, raw_d_clean,
                    None,
                    None,
                    "NEW",
                ):
                    staging_candidates_count += 1

            # Queue Taluka staging candidate with matched_master_id = NULL
            if grp["taluka"] and grp["taluka"] != "અજ્ઞાત":
                if queue_staging_candidate(
                    db, doc.id, job_id, "TALUKA",
                    grp["taluka"], grp["taluka"],
                    dist_obj.id if dist_obj else None,
                    None,
                    "NEW",
                ):
                    staging_candidates_count += 1

            # Queue Local Body candidate if detected (no auto-master link)
            lb_obj = None
            lb_name = (grp.get("local_body") or "").strip()
            if lb_name:
                queue_staging_candidate(
                    db, doc.id, job_id, "LOCAL_BODY",
                    lb_name, lb_name, dist_obj.id if dist_obj else None, None, "NEW",
                )

            # Queue TP Scheme candidate if detected (no auto-master link)
            tp_name = (grp.get("tp_scheme") or "").strip()
            if tp_name:
                queue_staging_candidate(
                    db, doc.id, job_id, "TP_SCHEME",
                    tp_name, tp_name, dist_obj.id if dist_obj else None, None, "NEW",
                )

            village_obj = None
            if grp["village"] != "અજ્ઞાત (Unidentified Page)":
                if queue_staging_candidate(
                    db, doc.id, job_id, "VILLAGE",
                    grp["village"], grp["village"],
                    None,
                    None,
                    "NEW",
                ):
                    staging_candidates_count += 1
                detected_villages_count += 1

            grp_area = grp.get("area_type", doc_area_type or "RURAL")

            printed_str = ", ".join(grp["printed_pages"]) if grp["printed_pages"] else None

            # Determine category_id based on area_type
            mapping_cat_id = default_cat_id
            if grp_area == "CORPORATION":
                mapping_cat_id = 4  # URBAN_RATES
            elif grp_area == "NAGARPALIKA":
                mapping_cat_id = 3  # COMBINED

            # Keep unresolved district_id as NULL (Pending Administrative Mapping) — never silently substitute
            resolved_district_id = dist_obj.id if dist_obj else None
            note_text = grp["notes"]
            if resolved_district_id is None:
                note_text = f"{note_text}; પેન્ડિંગ જિલ્લો મેપિંગ (Pending District Master Mapping)"

            mapping = JantriVillageMapping(
                document_id=doc.id,
                district_id=resolved_district_id,
                taluka_id=None,
                village_id=None,
                local_body_id=None,
                area_type=grp_area,
                area_sub_type=grp.get("area_sub_type") or ("TP_SCHEME" if grp_area == "CORPORATION" else ("LOCALITY" if grp_area == "NAGARPALIKA" else "VILLAGE")),
                local_body=grp.get("local_body"),
                tp_scheme=grp.get("tp_scheme"),
                ward_name=grp.get("ward_name"),
                fp_number=grp.get("fp_number"),
                survey_numbers=grp.get("survey_numbers"),
                rate_details=grp.get("rate_details"),
                category_flags=grp.get("category_flags"),
                raw_village_name=grp["village"],
                raw_taluka_name=grp["taluka"],
                raw_district_name=grp["district"] or (dist_obj.name_gu if dist_obj else "અજ્ઞાત"),
                category_id=mapping_cat_id,
                pdf_start_page=grp["start_page"],
                pdf_end_page=grp["end_page"],
                printed_page_number=printed_str,
                detection_confidence=grp["confidence"],
                approval_status="Pending Review",
                is_published=False,  # Unverified mappings are NEVER automatically published
                notes=note_text
            )
            db.add(mapping)
            mappings_created += 1

        # Re-check document existence right before Step 4 final commit
        if not db.query(JantriDocument.id).filter_by(id=document_id).first():
            db.rollback()
            logger.warning(f"[JantriScan] Document #{document_id} deleted prior to finalization; rolling back cleanly.")
            return

        # Step 4: Finalize Job and Document Status (never mark partial scans as COMPLETED)
        now = _utcnow_naive()
        job.current_page = scan_limit
        job.last_checkpoint_page = scan_limit
        job.detected_villages_count = detected_villages_count
        job.heartbeat_at = now
        job.completed_at = now
        doc.scanned_pages = scan_limit
        doc.updated_at = now

        if mappings_created == 0 or (scan_limit > 0 and detected_villages_count == 0):
            unresolved_summary = ", ".join(unresolved_talukas[:10]) if unresolved_talukas else "None"
            err_msg = (
                f"Zero mappings persisted from {len(groups)} groups "
                f"(mappings={mappings_created}, detected_villages={detected_villages_count}, "
                f"staging={staging_candidates_count}, unresolved_talukas=[{unresolved_summary}])."
            )
            job.progress_percent = int((scan_limit / total_pages) * 100) if (is_partial_scan and total_pages > 0) else 100
            job.status = "FAILED"
            job.error_message = err_msg
            doc.scan_status = "FAILED"
            logger.warning(f"[JantriScan] Job {job_id} marked FAILED: {err_msg}")
        elif is_partial_scan:
            job.progress_percent = int((scan_limit / total_pages) * 100) if total_pages > 0 else 0
            job.status = "PARTIAL"
            job.error_message = None
            doc.scan_status = "PARTIAL"
            logger.info(
                f"[JantriScan] Partial Job {job_id}: {scan_limit}/{total_pages} pages ({job.progress_percent}%), "
                f"{mappings_created} mappings created, {detected_villages_count} unique villages."
            )
        else:
            job.progress_percent = 100
            job.status = "COMPLETED"
            job.error_message = None
            doc.scan_status = "COMPLETED"
            logger.info(
                f"[JantriScan] Completed Job {job_id}: {total_pages} pages, "
                f"{mappings_created} mappings created ({groups_skipped} skipped), "
                f"{detected_villages_count} unique villages."
            )

        _commit_with_retry(db)

    except Exception as e:
        logger.error(f"[JantriScan] Fatal error during job {job_id}: {e}", exc_info=True)
        try:
            db.rollback()
            job = db.query(JantriScanJob).filter_by(job_id=job_id).first()
            doc = db.query(JantriDocument).filter_by(id=document_id).first()
            now = _utcnow_naive()
            if job:
                job.status = "FAILED"
                job.error_message = str(e)
                job.heartbeat_at = now
                job.completed_at = now
            if doc:
                doc.scan_status = "FAILED"
            _commit_with_retry(db)
        except Exception as rollback_err:
            db.rollback()
            logger.error(f"[JantriScan] Error updating failure state: {rollback_err}")
    finally:
        if pdfium_doc is not None:
            try:
                pdfium_doc.close()
            except Exception:
                pass
        if lease_held:
            rel_db = _open_session()
            try:
                release_worker_lease(rel_db, job_id, worker_id)
            finally:
                rel_db.close()
        db.close()


def _worker_dispatcher_loop(lease_ttl_seconds: Optional[int] = None) -> None:
    """
    Single per-process dispatcher loop draining the persistent DB-backed FIFO queue.
    Uses atomic DB lease claiming so across multiple Gunicorn workers only one worker
    ever processes a scan at a time.
    """
    global _dispatcher_thread
    ttl = lease_ttl_seconds if lease_ttl_seconds is not None else DEFAULT_LEASE_TTL_SECONDS
    worker_id = make_worker_id()

    try:
        while not _shutdown_event.is_set():
            db = _open_session()
            claimed = None
            has_pending = False
            try:
                claimed = claim_next_queued_job(db, worker_id, ttl_seconds=ttl)
                if claimed is None:
                    has_pending = bool(
                        db.query(JantriScanJob.id)
                        .filter(JantriScanJob.status.in_(["QUEUED", "PENDING"]))
                        .first()
                    )
            except Exception as claim_err:
                logger.warning(f"[JantriDispatcher] Claim check failed: {claim_err}")
            finally:
                db.close()

            if claimed:
                run_jantri_pdf_scan(
                    claimed["document_id"],
                    claimed["job_id"],
                    max_pages=claimed["max_pages"],
                    claimed_worker_id=worker_id,
                    lease_ttl_seconds=ttl,
                    stop_event=_shutdown_event,
                )
                continue

            if has_pending and not _shutdown_event.is_set():
                # Another Gunicorn process holds the active lease; wait briefly and retry
                _shutdown_event.wait(timeout=0.5)
                continue

            break
    finally:
        with _dispatcher_lock:
            if _dispatcher_thread is threading.current_thread():
                _dispatcher_thread = None


def kick_worker_dispatcher(lease_ttl_seconds: Optional[int] = None) -> None:
    """Ensures a local dispatcher daemon thread is running to drain the persistent FIFO queue."""
    global _dispatcher_thread
    if _shutdown_event.is_set():
        return
    with _dispatcher_lock:
        if _dispatcher_thread is not None and _dispatcher_thread.is_alive():
            return
        _dispatcher_thread = threading.Thread(
            target=_worker_dispatcher_loop,
            args=(lease_ttl_seconds,),
            daemon=True,
            name="JantriGlobalQueueDispatcher",
        )
        _dispatcher_thread.start()


def wait_for_jantri_worker_idle(timeout: float = 30.0) -> bool:
    """Test helper: waits for the active in-process queue dispatcher thread to complete."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with _dispatcher_lock:
            t = _dispatcher_thread
        if t is None or not t.is_alive():
            return True
        t.join(timeout=min(0.2, max(0.01, deadline - time.monotonic())))
    return False


def signal_jantri_worker_shutdown() -> None:
    """Signals any active worker thread to checkpoint and pause cleanly on server shutdown."""
    _shutdown_event.set()


def reset_jantri_worker_shutdown() -> None:
    """Clears shutdown flag (called on FastAPI startup)."""
    _shutdown_event.clear()


def start_async_jantri_scan(
    document_id: int,
    max_pages: Optional[int] = None,
    clear_checkpoints: bool = False,
) -> str:
    """
    Persists a FIFO QUEUED Jantri scan job in the database and kicks the globally
    coordinated worker dispatcher. Deduplicates active jobs for the same document.
    """
    reset_jantri_worker_shutdown()
    db = _open_session()
    try:
        recover_stale_jantri_jobs(db)
        active_job = (
            db.query(JantriScanJob)
            .filter(
                JantriScanJob.document_id == document_id,
                JantriScanJob.status.in_(["QUEUED", "PENDING", "PROCESSING"]),
            )
            .order_by(JantriScanJob.id.desc())
            .first()
        )
        if active_job:
            kick_worker_dispatcher()
            return active_job.job_id

        doc = db.query(JantriDocument).filter_by(id=document_id).first()
        if clear_checkpoints and doc and doc.scan_status == "COMPLETED":
            db.query(JantriScanPageCheckpoint).filter_by(document_id=document_id).delete(synchronize_session=False)

        resume_from = get_resumable_start_page(db, document_id)
        last_cp = max(0, resume_from - 1)

        job_id = f"scan_{uuid.uuid4().hex[:12]}"
        new_job = JantriScanJob(
            job_id=job_id,
            document_id=document_id,
            status="QUEUED",
            total_pages=0,
            current_page=last_cp,
            last_checkpoint_page=last_cp,
            resumed_from_page=resume_from if last_cp > 0 else 0,
            max_pages=max_pages,
            progress_percent=0,
            started_at=_utcnow_naive(),
        )
        db.add(new_job)

        if doc:
            doc.scan_status = "PENDING"

        _commit_with_retry(db)
    finally:
        db.close()

    kick_worker_dispatcher()
    return job_id
