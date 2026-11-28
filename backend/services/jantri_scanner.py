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
import time
import uuid
import logging
import threading
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone

from pypdf import PdfReader, PdfWriter

# OCR Fallback imports
_ocr_engine = None

def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
            logging.getLogger("backend.jantri_scanner").info("✅ Embedded RapidOCR engine initialized successfully.")
        except Exception as e:
            logging.getLogger("backend.jantri_scanner").warning(f"RapidOCR unavailable: {e}")
    return _ocr_engine

def run_ocr_on_page(pdf_path: str, page_idx_0: int) -> Tuple[str, bool]:
    """
    Renders a PDF page to PIL image using pypdfium2 and applies embedded RapidOCR.
    Returns (extracted_text, is_ocr_successful).
    """
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_path)
        if page_idx_0 < 0 or page_idx_0 >= len(pdf):
            return "", False
        page = pdf[page_idx_0]
        # 1.5x scale provides an optimal tradeoff between OCR accuracy and latency
        bitmap = page.render(scale=1.5)
        pil_img = bitmap.to_pil()

        engine = get_ocr_engine()
        if engine:
            result, _ = engine(pil_img)
            if result:
                lines = [line[1] for line in result if line and len(line) > 1 and line[1].strip()]
                text = "\n".join(lines).strip()
                return text, len(text) > 20
    except Exception as err:
        logging.getLogger("backend.jantri_scanner").warning(f"[OCR] Error scanning page {page_idx_0 + 1}: {err}")
    return "", False

from backend.database import SessionLocal
from backend.models import (
    JantriDistrict, JantriTaluka, JantriVillage,
    JantriCategory, JantriDocument, JantriVillageMapping, JantriScanJob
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
    "superintendent", "stamps", "gandhinagar", "gujarat", "asr", "final", "statement",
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

def is_noise(line: str) -> bool:
    """Returns True if the line consists mostly of boilerplate noise tokens."""
    l = line.lower()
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
        for l in lines[:15]:
            # District
            dm = re.search(r"(?:District|જિલ્લો|જિKલ્લો_s)\s*[:：\-]?\s*([A-Za-z\u0A80-\u0AFF\s]{3,35})", l, re.IGNORECASE)
            if dm and not data["raw_district"]:
                cand_d = clean_val(dm.group(1))
                if cand_d and not is_noise(cand_d):
                    data["raw_district"] = cand_d

            # Taluka / Authority / Local Body
            tm = re.search(r"(?:Taluka|તાલુકો|તાhલુkકોs|ઓથોsરી\x8eટી\x8e|ઓથોરીટી)\s*[:：\-]?\s*(.+)", l, re.IGNORECASE)
            if tm and not data["local_body"]:
                val = clean_val(tm.group(1))
                if val:
                    data["local_body"] = val
                    data["raw_taluka"] = val

            # Area / Locality / TP Scheme
            # Require word boundary or explicit colon/dash to avoid matching random garbage like %RdR1%2.
            am = re.search(r"(?:Area|વિસ્તાર|વિaસ્તાતાhરી|ટી\x8e\.પીj/ગાhમ|ટી\.પી/ગામ|\bR[dI]*R\s*P?\b|\bRR\s*P?\b)\s*[:：\-]\s*(.+)", l, re.IGNORECASE)
            if not am:
                am = re.search(r"\b(?:Area|વિસ્તાર)\b\s*[:：\-]?\s*(.+)", l, re.IGNORECASE)
            if not am and l.startswith(":") and not any(x in l.upper() for x in ["AHMEDABAD", "AMC", "AUDA", "VMC", "SMC", "RMC"]):
                # Fallback for OCR-cropped label leaving leading colon (e.g., ":AMBLI-DASKROI")
                am = re.match(r"^[:：]\s*([A-Za-z].+)", l)

            if am:
                raw_area_str = am.group(1).strip()
                cand_v = None
                cand_tp = None
                if "-" in raw_area_str or "–" in raw_area_str:
                    parts = re.split(r"[-–]", raw_area_str, 1)
                    cand_v = clean_val(parts[0])
                    cand_tp = clean_val(parts[1])
                elif "TP" in raw_area_str.upper() or "T.P" in raw_area_str.upper():
                    cand_tp = clean_val(raw_area_str)
                    cand_v = clean_val(raw_area_str)
                else:
                    cand_v = clean_val(raw_area_str)

                # Filter out obvious garbage/noise tokens
                if cand_v and is_valid_village_candidate(cand_v) and not is_noise(cand_v) and "%" not in cand_v:
                    if not data["raw_village"] or (cand_tp and not data["tp_scheme"]):
                        data["raw_village"] = cand_v
                        if cand_tp:
                            data["tp_scheme"] = cand_tp

        # Fallback district detection if OCR cropped label
        if not data["raw_district"]:
            for d in GUJARAT_MAJOR_DISTRICTS:
                if any(d in l.upper() for l in lines[:8]):
                    data["raw_district"] = d
                    break

        # Fallback local body detection (AMC, AUDA, etc.)
        if not data["local_body"]:
            for b in ["AMC", "AUDA", "VMC", "VUDA", "RMC", "RUDA", "SMC", "SUDA", "BADA"]:
                if any(re.search(r"\b" + b + r"\b", l.upper()) for l in lines[:8]):
                    data["local_body"] = b
                    data["raw_taluka"] = b
                    break

        # Rates and Survey/FP extraction
        surveys = []
        fps = []
        for l in lines[8:]:
            sm = re.match(r"^(\d+/\d+(?:/[A-Z0-9]+)?)$", l.strip())
            if sm:
                surveys.append(sm.group(1))
            if "FP." in l or "F.P." in l or "FP No" in l or "FP. No" in l:
                fp_matches = re.findall(r"\b\d+\b", l)
                if fp_matches:
                    fps.extend(fp_matches[:15])

        if surveys:
            data["survey_numbers"] = ", ".join(surveys[:20])
        if fps:
            data["fp_number"] = ", ".join(fps[:20])

        # Rate table extraction
        numbers = [int(l.strip()) for l in lines[8:30] if re.match(r"^\d{4,6}$", l.strip())]
        if len(numbers) >= 4:
            rates = {
                "residential": numbers[0],
                "office": numbers[1],
                "commercial": numbers[2],
                "industrial": numbers[3]
            }
            if len(numbers) >= 5:
                rates["open_plot"] = numbers[4]
            data["rate_details"] = json.dumps(rates)
            data["category_flags"] = "RESIDENTIAL,OFFICE,COMMERCIAL,INDUSTRIAL"

        return data

    # 4. Nagarpalika Extraction
    if data["area_type"] == "NAGARPALIKA":
        data["detected_category_hint"] = "COMBINED"
        data["category_flags"] = "AGRICULTURE,NON_AGRICULTURE"
        for l in lines[:15]:
            if not data["raw_district"]:
                # Handle repeated Type1 label: "HL<,M HL<,M ... : AMRELI Page 1 of 64"
                dm_type1 = re.search(r"HL<,M(?:\s+HL<,M)*\s*[:：\-]\s*([A-Za-z\u0A80-\u0AFF\s]{3,35})", l, re.IGNORECASE)
                dm = dm_type1 or re.search(r"(?:District|જિલ્લો)\s*[:：\-]\s*([A-Za-z\u0A80-\u0AFF\s]{3,35})", l, re.IGNORECASE)
                if dm:
                    cand_d = clean_val(re.sub(r"\bPAGE\b.*$", "", dm.group(1), flags=re.IGNORECASE).strip())
                    if cand_d and cand_d.upper() not in ("HL", "TF"):
                        data["raw_district"] = cand_d

            if not data["raw_taluka"]:
                # Legacy layout puts Taluka name before TF,]SF label (e.g. "AMRELI TF,]SF TF,]SF ...")
                bm = re.match(r"^([A-Za-z\s]{3,35}?)\s+TF,\]SF", l)
                if bm:
                    cand_t = clean_val(bm.group(1))
                    if cand_t and cand_t.upper() not in ("HL", "TF"):
                        data["raw_taluka"] = cand_t
                        data["local_body"] = cand_t
                else:
                    tm = re.search(r"(?:Taluka|તાલુકો)\s*[:：\-]\s*([A-Za-z\u0A80-\u0AFF\s]{3,35})", l, re.IGNORECASE)
                    if tm:
                        cand_t = clean_val(tm.group(1))
                        if cand_t and cand_t.upper() not in ("HL", "TF"):
                            data["raw_taluka"] = cand_t
                            data["local_body"] = cand_t

            vm = re.search(r"(?:Area|ગામનું\s*નામ|ગામ|વિસ્તાર|lJ:TFZ\s*GFD|UFDG\]\s*GFD)\s*[:：\-]\s*([A-Za-z\u0A80-\u0AFF\s\(\)/\-]{3,45})", l, re.IGNORECASE)
            if vm and not data["raw_village"]:
                cand_v = clean_val(vm.group(1))
                if cand_v and is_valid_village_candidate(cand_v):
                    data["raw_village"] = cand_v

        if not data["raw_district"]:
            for d in GUJARAT_MAJOR_DISTRICTS:
                if any(d in l.upper() for l in lines[:8]):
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

    dist_m = re.search(r"(?:જિલ્લાનું\s*નામ|જિલ્લો|District(?:\s*Name)?)\s*[:\-]\s*([A-Za-z\u0A80-\u0AFF\s]{2,40})", page_text, re.IGNORECASE)
    if dist_m and not is_noise(dist_m.group(1)):
        data["raw_district"] = clean_val(dist_m.group(1))

    tal_m = re.search(r"(?:તાલુકાનું\s*નામ|તાલુકો|Taluka(?:\s*Name)?|Sub[- ]*District)\s*[:\-]\s*([A-Za-z\u0A80-\u0AFF\s]{2,40})", page_text, re.IGNORECASE)
    if tal_m and not is_noise(tal_m.group(1)):
        data["raw_taluka"] = clean_val(tal_m.group(1))

    vil_m = re.search(r"(?:ગામનું\s*નામ|ગામ\s*નામ|ગામ|Village(?:\s*Name)?)\s*[:\-]\s*([A-Za-z\u0A80-\u0AFF\s]{2,40})", page_text, re.IGNORECASE)
    if vil_m and not is_noise(vil_m.group(1)):
        data["raw_village"] = clean_val(vil_m.group(1))

    # Pattern A: Non-Agriculture ASR
    if not data["raw_village"]:
        for i, l in enumerate(lines[:8]):
            m_vil_na = re.match(r"^([A-Z\u0A80-\u0AFF][A-Z\u0A80-\u0AFF\s\.\-\(\)/]{1,50}?)\s+(?:Rs\.\s*per|Rs\b|દર|રૂ\.)", l, re.IGNORECASE)
            if m_vil_na:
                cand = clean_val(m_vil_na.group(1))
                if cand and not is_noise(cand):
                    data["raw_village"] = cand
                    if not data["raw_district"] and i >= 2:
                        for prev_line in lines[max(0, i-3):i]:
                            dt_m = re.match(r"^([A-Z\u0A80-\u0AFF]{3,25})\s+([A-Z\u0A80-\u0AFF]{3,25})$", prev_line.strip())
                            if dt_m:
                                data["raw_district"] = clean_val(dt_m.group(1))
                                data["raw_taluka"] = clean_val(dt_m.group(2))
                                break
                    break

    # Pattern B: Agriculture ASR
    if not data["raw_village"]:
        for i, l in enumerate(lines[:12]):
            if any(re.search(pat, l, re.IGNORECASE) for pat in [r"UFDG]\s*GFDP", r"UFDG]", r"ગામનું\s*નામ", r"Village"]):
                for next_l in lines[i+1:i+6]:
                    if is_noise(next_l):
                        continue
                    m_cand = re.match(r"^([A-Z\u0A80-\u0AFF][A-Z\u0A80-\u0AFF\s\.\-\(\)/]{1,50})$", next_l.strip())
                    if m_cand:
                        cand = clean_val(m_cand.group(1))
                        if cand and not is_noise(cand):
                            data["raw_village"] = cand
                            break
                break

    # Pattern B2: District & Taluka from Agriculture ASR
    if not data["raw_district"] or not data["raw_taluka"]:
        for i, l in enumerate(lines[:6]):
            dist_legacy_m = re.match(r"^([A-Z\u0A80-\u0AFF][A-Z\u0A80-\u0AFF\s]{2,35}?)\s*HL<,F", l)
            if dist_legacy_m:
                data["raw_district"] = clean_val(dist_legacy_m.group(1))
                for sub_l in lines[i+1:i+4]:
                    sub_s = sub_l.strip()
                    if not sub_s or "Page" in sub_s or re.search(r"\d", sub_s):
                        continue
                    m_tal_cand = re.match(r"^([A-Z\u0A80-\u0AFF][A-Z\u0A80-\u0AFF\s\-]{2,45})$", sub_s)
                    if m_tal_cand:
                        cand_t = clean_val(m_tal_cand.group(1))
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

    # Step A: Resolve District (read-only)
    if raw_dist:
        clean_d = raw_dist.strip()
        district = db.query(JantriDistrict).filter(
            JantriDistrict.is_deleted == False,
            (
                (JantriDistrict.name_gu == clean_d) |
                (JantriDistrict.name_en.ilike(f"%{clean_d}%")) |
                (JantriDistrict.name_gu.ilike(f"%{clean_d}%"))
            )
        ).first()
        if district:
            dist_match = "EXACT"

    if not district and fallback_district_id:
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


def run_jantri_pdf_scan(document_id: int, job_id: str, max_pages: Optional[int] = None):
    """
    Worker function executed in background thread to scan an uploaded Jantri PDF.
    Maintains safe independent DB session, commits progress incrementally,
    and groups consecutive pages into village mappings.
    """
    logger.info(f"[JantriScan] Starting background job {job_id} for Document ID: {document_id}")
    db = SessionLocal()

    try:
        job = db.query(JantriScanJob).filter_by(job_id=job_id).first()
        doc = db.query(JantriDocument).filter_by(id=document_id).first()

        if not job or not doc:
            logger.error(f"[JantriScan] Job {job_id} or Doc {document_id} not found in DB.")
            return

        job.status = "PROCESSING"
        doc.scan_status = "SCANNING"
        db.commit()

        if not os.path.exists(doc.file_path):
            raise FileNotFoundError(f"PDF file does not exist on disk: {doc.file_path}")

        # Open PDF
        reader = PdfReader(doc.file_path)
        total_pages = len(reader.pages)
        scan_limit = min(total_pages, max_pages) if max_pages else total_pages
        job.total_pages = scan_limit
        doc.total_pages = total_pages
        db.commit()

        # Read document configuration
        doc_area_type = getattr(doc, "area_type", "RURAL") or "RURAL"
        doc_local_body = getattr(doc, "local_body", None)

        # Step 1: Scan all pages and collect metadata
        pages_meta = []
        for p_idx in range(1, scan_limit + 1):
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
            
            # If text layer is missing, sparse, garbled by Type1 font, or doc is CORPORATION:
            # attempt embedded OCR fallback
            if meta["is_scanned_or_sparse"] or doc_area_type == "CORPORATION" or is_garbled_or_sparse(text):
                ocr_text, ocr_ok = run_ocr_on_page(doc.file_path, p_idx - 1)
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

            # Update job progress every 5 pages or on last page
            if p_idx % 5 == 0 or p_idx == scan_limit:
                job.current_page = p_idx
                job.progress_percent = int((p_idx / scan_limit) * 85)  # 0-85% is page scanning
                doc.scanned_pages = p_idx
                db.commit()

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
                if current_group:
                    if item_area_type == "CORPORATION":
                        same_group = (
                            current_group["village"] == raw_v and
                            current_group.get("tp_scheme") == item_tp and
                            (not raw_t or current_group["taluka"] == raw_t)
                        )
                    elif item_area_type == "NAGARPALIKA":
                        same_group = (
                            current_group["village"] == raw_v and
                            (not raw_t or current_group["taluka"] == raw_t)
                        )
                    else:  # RURAL
                        same_group = (
                            current_group["village"] == raw_v and
                            (not raw_t or current_group["taluka"] == raw_t) and
                            (not raw_d or current_group["district"] == raw_d)
                        )

                if same_group:
                    # Continuation of current village / TP scheme
                    current_group["end_page"] = p_num
                    if printed_p:
                        current_group["printed_pages"].append(printed_p)
                    if item.get("survey_numbers"):
                        existing_s = current_group.get("survey_numbers", "")
                        current_group["survey_numbers"] = (existing_s + ", " + item["survey_numbers"]).strip(", ")
                    if item.get("fp_number"):
                        existing_fp = current_group.get("fp_number", "")
                        current_group["fp_number"] = (existing_fp + ", " + item["fp_number"]).strip(", ")
                    if not current_group.get("rate_details") and item.get("rate_details"):
                        current_group["rate_details"] = item["rate_details"]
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
                    re.search(r"(?:સર્વે\s*(?:નંબર|નં\.?)|બ્લોક\s*(?:નંબર|નં\.?)|survey\s*(?:no\.?|/)|block\s*no\.?|[0-9૦-૯]+\s*\||\b(?:ચો\.?મી\.?|દર\s*રૂ\.|sq\.?\s*m|rs\.?\s*per)\b)", p_text, re.IGNORECASE)
                )
                can_continue = (
                    current_group is not None and
                    not is_sparse and
                    has_table_data_evidence and
                    (not raw_t or current_group["taluka"] == raw_t) and
                    (not raw_d or current_group["district"] == raw_d)
                )

                if can_continue:
                    current_group["end_page"] = p_num
                    if printed_p:
                        current_group["printed_pages"].append(printed_p)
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
        ).delete(synchronize_session=False)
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
            dist_obj, tal_obj, dist_match, tal_match = resolve_district_and_taluka(
                db, grp["district"], grp["taluka"], fallback_dist_id
            )

            # Queue Taluka candidate if NEW, ALIAS, or DUPLICATE
            if grp["taluka"] and grp["taluka"] != "અજ્ઞાત" and tal_match in ("NEW", "ALIAS", "DUPLICATE"):
                if queue_staging_candidate(
                    db, doc.id, job_id, "TALUKA",
                    grp["taluka"], grp["taluka"],
                    dist_obj.id if dist_obj else fallback_dist_id,
                    tal_obj.id if tal_obj else None,
                    tal_match,
                ):
                    staging_candidates_count += 1

            # Queue Local Body candidate if detected
            lb_obj = None
            lb_name = (grp.get("local_body") or "").strip()
            if lb_name and dist_obj:
                lb_obj = db.query(JantriLocalBody).filter(
                    JantriLocalBody.district_id == dist_obj.id,
                    JantriLocalBody.is_deleted == False,
                    ((JantriLocalBody.name_gu == lb_name) | (JantriLocalBody.name_en.ilike(lb_name)))
                ).first()
                if not lb_obj:
                    queue_staging_candidate(
                        db, doc.id, job_id, "LOCAL_BODY",
                        lb_name, lb_name, dist_obj.id, None, "NEW",
                    )

            # Queue TP Scheme candidate if detected
            tp_name = (grp.get("tp_scheme") or "").strip()
            if tp_name and dist_obj:
                tp_obj = db.query(JantriTPScheme).filter(
                    JantriTPScheme.district_id == dist_obj.id,
                    JantriTPScheme.is_deleted == False,
                    ((JantriTPScheme.name_gu == tp_name) | (JantriTPScheme.name_en.ilike(tp_name)))
                ).first()
                if not tp_obj:
                    queue_staging_candidate(
                        db, doc.id, job_id, "TP_SCHEME",
                        tp_name, tp_name, tal_obj.id if tal_obj else dist_obj.id, None, "NEW",
                    )

            village_obj = None
            v_match = "NEW"
            if grp["village"] != "અજ્ઞાત (Unidentified Page)":
                if tal_obj:
                    village_obj, v_match = match_existing_village(db, tal_obj, grp["village"])
                if v_match in ("NEW", "ALIAS", "DUPLICATE"):
                    queue_staging_candidate(
                        db, doc.id, job_id, "VILLAGE",
                        grp["village"], grp["village"],
                        tal_obj.id if tal_obj else None,
                        village_obj.id if village_obj else None,
                        v_match,
                    )
                if village_obj:
                    detected_villages_count += 1

            grp_area = grp.get("area_type", doc_area_type or "RURAL")
            # Rural mappings require a resolved Taluka; Nagarpalika/Corporation may use taluka_id=NULL with local_body
            if not tal_obj and (grp_area == "RURAL" or not lb_name):
                groups_skipped += 1
                raw_t_val = (grp.get("taluka") or "").strip()
                if raw_t_val and raw_t_val not in unresolved_talukas:
                    unresolved_talukas.append(raw_t_val)
                continue

            printed_str = ", ".join(grp["printed_pages"]) if grp["printed_pages"] else None

            # Determine category_id based on area_type
            mapping_cat_id = default_cat_id
            if grp_area == "CORPORATION":
                mapping_cat_id = 4  # URBAN_RATES
            elif grp_area == "NAGARPALIKA":
                mapping_cat_id = 3  # COMBINED

            mapping = JantriVillageMapping(
                document_id=doc.id,
                district_id=dist_obj.id if dist_obj else (fallback_dist_id or 1),
                taluka_id=tal_obj.id if tal_obj else None,
                village_id=village_obj.id if village_obj else None,
                local_body_id=lb_obj.id if lb_obj else None,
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
                raw_taluka_name=grp["taluka"] or tal_obj.name_gu,
                raw_district_name=grp["district"] or (dist_obj.name_gu if dist_obj else "અજ્ઞાત"),
                category_id=mapping_cat_id,
                pdf_start_page=grp["start_page"],
                pdf_end_page=grp["end_page"],
                printed_page_number=printed_str,
                detection_confidence=grp["confidence"],
                approval_status=grp["status"],
                is_published=False,  # Unverified mappings are NEVER automatically published
                notes=grp["notes"]
            )
            db.add(mapping)
            mappings_created += 1

        # Step 4: Finalize Job and Document Status
        job.progress_percent = 100
        job.current_page = total_pages
        job.detected_villages_count = detected_villages_count
        job.completed_at = datetime.now(timezone.utc)
        doc.scanned_pages = total_pages
        doc.updated_at = datetime.now(timezone.utc)

        if mappings_created == 0:
            unresolved_summary = ", ".join(unresolved_talukas[:10]) if unresolved_talukas else "None"
            err_msg = (
                f"Zero mappings persisted from {len(groups)} groups "
                f"(skipped={groups_skipped}, staging={staging_candidates_count}, "
                f"unresolved_talukas=[{unresolved_summary}])."
            )
            job.status = "FAILED"
            job.error_message = err_msg
            doc.scan_status = "FAILED"
            logger.warning(f"[JantriScan] Job {job_id} finished with 0 mappings: {err_msg}")
        else:
            job.status = "COMPLETED"
            job.error_message = None
            doc.scan_status = "COMPLETED"
            logger.info(
                f"[JantriScan] Completed Job {job_id}: {total_pages} pages, "
                f"{mappings_created} mappings created ({groups_skipped} skipped), "
                f"{detected_villages_count} unique villages."
            )

        db.commit()

    except Exception as e:
        logger.error(f"[JantriScan] Fatal error during job {job_id}: {e}", exc_info=True)
        try:
            db.rollback()
            job = db.query(JantriScanJob).filter_by(job_id=job_id).first()
            if job:
                job.status = "FAILED"
                job.error_message = str(e)
                job.completed_at = datetime.now(timezone.utc)
            doc = db.query(JantriDocument).filter_by(id=document_id).first()
            if doc:
                doc.scan_status = "FAILED"
            db.commit()
        except Exception as rollback_err:
            db.rollback()
            logger.error(f"[JantriScan] Error updating failure state: {rollback_err}")
    finally:
        db.close()


def start_async_jantri_scan(document_id: int, max_pages: Optional[int] = None) -> str:
    """
    Spawns background worker thread to process a Jantri PDF scan job without blocking API responses.
    Returns generated job_id.
    """
    job_id = f"scan_{uuid.uuid4().hex[:12]}"
    db = SessionLocal()
    try:
        new_job = JantriScanJob(
            job_id=job_id,
            document_id=document_id,
            status="PENDING",
            total_pages=0,
            current_page=0,
            progress_percent=0,
            started_at=datetime.now(timezone.utc)
        )
        db.add(new_job)

        doc = db.query(JantriDocument).filter_by(id=document_id).first()
        if doc:
            doc.scan_status = "PENDING"

        db.commit()
    finally:
        db.close()

    thread = threading.Thread(
        target=run_jantri_pdf_scan,
        args=(document_id, job_id, max_pages),
        daemon=True,
        name=f"JantriWorker-{job_id}"
    )
    thread.start()
    return job_id
