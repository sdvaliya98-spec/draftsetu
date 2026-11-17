import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';

const processFieldValue = (name, val) => {
    if (val === null || val === undefined) return '';
    const sVal = String(val);
    const lowerName = name.toLowerCase();

    // Aadhaar variables
    if (lowerName === 'aadhaar' || lowerName === 'buyer_aadhaar' || lowerName === 'seller_aadhaar') {
        return sVal;
    }

    // PAN variables
    if (lowerName === 'pan' || lowerName === 'buyer_pan' || lowerName === 'seller_pan') {
        return sVal.toUpperCase();
    }

    // Mobile variables
    if (lowerName === 'mobile' || lowerName === 'phone') {
        return sVal.replace(/\D/g, '').slice(0, 10);
    }

    // Amount variable
    if (lowerName === 'amount') {
        let clean = sVal.replace(/,/g, '').replace(/[^\d.]/g, '');
        const parts = clean.split('.');
        if (parts.length > 2) {
            clean = parts[0] + '.' + parts.slice(1).join('');
        }
        if (clean === '') return '';

        const decParts = clean.split('.');
        let integerPart = decParts[0];
        const decimalPart = decParts.length > 1 ? '.' + decParts[1] : '';

        const lastThree = integerPart.substring(integerPart.length - 3);
        const otherNumbers = integerPart.substring(0, integerPart.length - 3);
        if (otherNumbers !== '') {
            const formattedOthers = otherNumbers.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
            return formattedOthers + ',' + lastThree + decimalPart;
        } else {
            return lastThree + decimalPart;
        }
    }

    return val;
};

const parseOptionsList = (opts) => {
    if (!opts) return [];
    let list = [];
    if (Array.isArray(opts)) {
        list = opts;
    } else if (typeof opts === 'string') {
        list = opts.includes('\n') ? opts.split('\n') : opts.split(',');
    }
    const clean = [];
    const seen = new Set();
    for (const item of list) {
        const val = typeof item === 'object' && item !== null ? (item.value || item.label || '') : String(item || '');
        const trimmed = val.trim();
        if (trimmed && !seen.has(trimmed)) {
            seen.add(trimmed);
            clean.push(trimmed);
        }
    }
    return clean;
};

const getFieldType = (variableName, fallbackType = 'text') => {
    const raw = String(variableName || '').trim();
    const lowerName = raw.toLowerCase();

    // 1. If an explicit custom type other than 'text' is configured (e.g. 'hybrid-dropdown', 'select', 'dropdown', 'number', 'textarea'), respect it
    if (fallbackType && fallbackType !== 'text') {
        return fallbackType;
    }

    // 2. Strict Date field detection
    if (lowerName.includes('date') || lowerName.includes('dob') || lowerName.includes('તારીખ')) {
        return 'date';
    }

    // 3. Short single-line field protection (Requirement 1):
    // Name, Age, PAN, Aadhaar, Mobile, Survey Number, Khata Number MUST remain single-line inputs
    const isShortField = (
        lowerName === 'name' || lowerName.endsWith('_name') || lowerName.includes('name_') || lowerName.includes('witness') ||
        lowerName === 'age' || lowerName.endsWith('_age') || lowerName.includes('age_') ||
        lowerName === 'pan' || lowerName.endsWith('_pan') || lowerName.includes('pan_') || lowerName.includes('pan_no') ||
        lowerName.includes('aadhaar') || lowerName.includes('aadhar') || lowerName.includes('uid') ||
        lowerName.includes('mobile') || lowerName.includes('phone') || lowerName.includes('contact') ||
        lowerName.includes('survey') || lowerName.includes('block_no') || lowerName.includes('plot_no') ||
        lowerName.includes('khata') || lowerName.includes('account_no') || lowerName.includes('khatano') ||
        lowerName.includes('pincode') || lowerName.includes('pin_code') ||
        lowerName === 'email' || lowerName.endsWith('_email') ||
        lowerName.includes('cheque_no') || lowerName.includes('dd_no') || lowerName.includes('ifsc')
    );

    if (isShortField) {
        return 'text';
    }

    // 4. Appropriate Multi-line Textareas (Requirement 2):
    // Full Address
    const isAddressField = (
        lowerName.includes('address') ||
        lowerName.includes('સરનામું') ||
        lowerName.includes('સરનામુ')
    );

    // Property Boundaries (East, West, North, South)
    const isBoundaryField = (
        lowerName.includes('boundary') ||
        lowerName.includes('boundaries') ||
        lowerName.includes('east_') || lowerName.includes('_east') || lowerName === 'east' ||
        lowerName.includes('west_') || lowerName.includes('_west') || lowerName === 'west' ||
        lowerName.includes('north_') || lowerName.includes('_north') || lowerName === 'north' ||
        lowerName.includes('south_') || lowerName.includes('_south') || lowerName === 'south' ||
        lowerName.includes('દિશા') || lowerName.includes('સીમા') || lowerName.includes('ચતુર્દિશા')
    );

    // Land / Property Description
    const isDescriptionField = (
        lowerName.includes('description') ||
        lowerName.includes('narrative') ||
        lowerName.includes('વર્ણન') ||
        lowerName.includes('વિગત') ||
        (lowerName.includes('property') && !lowerName.includes('type')) ||
        (lowerName.includes('land') && !lowerName.includes('type') && !lowerName.includes('area') && !lowerName.includes('assessment'))
    );

    // Consideration / Payment Details
    const isConsiderationOrPaymentField = (
        lowerName.includes('consideration') ||
        lowerName.includes('payment_details') ||
        lowerName.includes('payment_terms') ||
        lowerName.includes('અવેજ') ||
        lowerName.includes('ચુકવણી')
    );

    // Legal Descriptions, Remarks, Notes, Clauses and other narrative fields
    const isRemarksOrNotesField = (
        lowerName === 'text' ||
        lowerName === 'paragraph' ||
        lowerName.includes('paragraph') ||
        lowerName.includes('clause') ||
        lowerName.includes('remark') ||
        lowerName.includes('note') ||
        lowerName.includes('condition') ||
        lowerName.includes('extra_paragraphs') ||
        lowerName === 'para.text' ||
        lowerName === 'extra_paragraphs_text' ||
        lowerName.includes('legal_') || lowerName.includes('_legal') ||
        lowerName.includes('pedhinamu') || lowerName.includes('warisdar') ||
        lowerName.includes('શરત') ||
        lowerName.includes('નોંધ')
    );

    if (isAddressField || isBoundaryField || isDescriptionField || isConsiderationOrPaymentField || isRemarksOrNotesField) {
        return 'textarea';
    }

    return fallbackType || 'text';
};

const isLeapYear = (year) => {
    return (year % 4 === 0 && year % 100 !== 0) || (year % 400 === 0);
};

const isValidRealDate = (day, month, year) => {
    if (!Number.isInteger(day) || !Number.isInteger(month) || !Number.isInteger(year)) {
        return false;
    }
    if (year < 1900 || year > 2100) {
        return false;
    }
    if (month < 1 || month > 12) {
        return false;
    }
    const daysInMonth = [31, (isLeapYear(year) ? 29 : 28), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if (day < 1 || day > daysInMonth[month - 1]) {
        return false;
    }
    const dateObj = new Date(year, month - 1, day);
    if (dateObj.getFullYear() !== year || dateObj.getMonth() !== month - 1 || dateObj.getDate() !== day) {
        return false;
    }
    return true;
};

const validateField = (name, val) => {
    if (val === null || val === undefined || val === '') {
        return null;
    }
    const sVal = String(val);
    const lowerName = name.toLowerCase();

    // Mobile check
    if (lowerName === 'mobile' || lowerName === 'phone') {
        if (sVal.length !== 10) {
            return "અમાન્ય મોબાઈલ નંબર: ૧૦ અંક હોવા જોઈએ (Invalid Mobile: must be 10 digits)";
        }
    }

    // Date check
    if (lowerName.includes('date') || lowerName.includes('dob')) {
        if (/^\d{4}-\d{2}-\d{2}$/.test(sVal)) {
            const parts = sVal.split("-");
            const year = parseInt(parts[0], 10);
            const month = parseInt(parts[1], 10);
            const day = parseInt(parts[2], 10);
            
            if (!isValidRealDate(day, month, year)) {
                return "અમાન્ય તારીખ (Invalid Date)";
            }
            return null;
        }
        if (/^\d{2}\/\d{2}\/\d{4}$/.test(sVal)) {
            const parts = sVal.split("/");
            const day = parseInt(parts[0], 10);
            const month = parseInt(parts[1], 10);
            const year = parseInt(parts[2], 10);
            
            if (!isValidRealDate(day, month, year)) {
                return "અમાન્ય તારીખ (Invalid Date)";
            }
            return null;
        }
        return "અમાન્ય તારીખ: કૃપા કરીને સાચી તારીખ DD/MM/YYYY ફોર્મેટમાં લખો (Invalid date: please use DD/MM/YYYY format)";
    }

    return null;
};

const REPEATER_TITLES = {
    BUYERS: { gu: 'ખરીદનારાઓ (Buyers)', icon: '👥' },
    SELLERS: { gu: 'વેચનારાઓ (Sellers)', icon: '👥' },
    VENDORS: { gu: 'વેચનારાઓ (Vendors)', icon: '👥' },
    VENDOR_REPRESENTATIVES: { gu: 'વેચનાર પ્રતિનિધિઓ (Vendor Representatives)', icon: '👤' },
    PURCHASERS: { gu: 'ખરીદનારાઓ (Purchasers)', icon: '👥' },
    PURCHASER_REPRESENTATIVES: { gu: 'ખરીદનાર પ્રતિનિધિઓ (Purchaser Representatives)', icon: '👤' },
    PLOTS: { gu: 'પ્લોટ્સ વિગતો (Plots)', icon: '📐' },
    WITNESSES: { gu: 'સાક્ષીઓ (Witnesses)', icon: '✍️' },
    LAND_RECORDS: { gu: 'જમીન વિગતો / રેકોર્ડ્સ (Land Records)', icon: '🏗️' },
    PAYMENTS: { gu: 'ચુકવણી વિગતો / હપ્તાઓ (Payments)', icon: '💰' },
    HEIRS: { gu: 'વારસદારો (Heirs)', icon: '👪' },
    APPLICANTS: { gu: 'અરજદારો (Applicants)', icon: '📝' }
};

const REPEATER_FIELD_LABELS = {
    name: 'નામ (Name)',
    owner_name: 'આ નોંધથી દાખલ કબજેદાર (Occupant Applicants)',
    address: 'સરનામું (Address)',
    pan: 'પાન કાર્ડ (PAN)',
    aadhaar: 'આધાર નંબર (Aadhaar)',
    mobile: 'મોબાઈલ (Mobile)',
    phone: 'ફોન (Phone)',
    amount: 'રકમ (Amount)',
    date: 'તારીખ (Date)',
    index: 'ક્રમ (No.)'
};

const getRepeaterTitle = (name) => {
    const key = name.toUpperCase();
    if (REPEATER_TITLES[key]) {
        return REPEATER_TITLES[key];
    }
    return { gu: name.replace(/_/g, ' ').toUpperCase(), icon: '📋' };
};

const sanitizeTemplatePayload = (raw, activeTpl) => {
    if (!raw || typeof raw !== 'object') return raw;
    const conds = activeTpl?.conditions || activeTpl?.variables?.conditions || activeTpl?.fieldOrder?.conditions;
    if (!conds || typeof conds !== 'object' || Object.keys(conds).length === 0) {
        return raw;
    }
    const cleanVal = (v) => {
        if (v === undefined || v === null) return '';
        let s = String(v).trim();
        if ((s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'"))) {
            s = s.slice(1, -1).trim();
        }
        return s.toLowerCase();
    };

    const out = { ...raw };

    const checkCondActive = (cond) => {
        if (!cond) return true;
        let fieldName = cond.field || cond.var || cond.variable;
        let op = cond.op || cond.operator || '==';
        let targetVal = cond.value !== undefined ? cond.value : (cond.val !== undefined ? cond.val : '');
        if (!fieldName && cond.raw && typeof cond.raw === 'string') {
            const cleanCond = cond.raw.replace(/^\(+|\)+$/g, '').trim();
            const m = cleanCond.match(/^\s*([a-zA-Z0-9_\u0A80-\u0AFF]+)\s*(==|!=)\s*["']?([^"']+)["']?\s*$/);
            if (m) {
                fieldName = m[1];
                op = m[2];
                targetVal = m[3];
            }
        }
        if (!fieldName) return true;
        let rawVal = raw[fieldName];
        if (rawVal === undefined) {
            const foundKey = Object.keys(raw).find(k => k.toLowerCase() === fieldName.toLowerCase());
            if (foundKey) rawVal = raw[foundKey];
        }
        if (rawVal === undefined || rawVal === null || String(rawVal).trim() === '') {
            const defaultVal = activeTpl?.fields?.[fieldName]?.default
                || activeTpl?.fields?.[fieldName.toLowerCase()]?.default
                || activeTpl?.fields?.[fieldName.toUpperCase()]?.default
                || '';
            rawVal = defaultVal;
        }
        const currentVal = cleanVal(rawVal);
        const cleanTarget = cleanVal(targetVal);
        if (cleanTarget === 'true' || cleanTarget === 'false') {
            const isTruthy = Boolean(rawVal) && String(rawVal).trim() !== '' && String(rawVal).trim().toLowerCase() !== 'false' && String(rawVal).trim() !== '0';
            const expected = cleanTarget === 'true';
            return op === '==' ? (isTruthy === expected) : (isTruthy !== expected);
        }
        return op === '==' ? (currentVal === cleanTarget) : (currentVal !== cleanTarget);
    };

    const tplGroups = activeTpl?.groups || activeTpl?.variables?.groups || activeTpl?.fieldOrder?.groups || null;
    const tplGroupNames = tplGroups
        ? (Array.isArray(tplGroups)
            ? tplGroups.map(g => (typeof g === 'string' ? g : (g.name || g.group || ''))).filter(Boolean)
            : Object.keys(tplGroups))
        : [];

    const scalarSuffixes = [
        '_name', '_pan', '_address', '_type', '_aadhaar', '_share',
        '_age', '_relation', '_mobile', '_email', '_phone', '_date',
        '_amount', '_no', '_number', '_details', '_desc', '_status'
    ];

    const isRepeaterCollection = (name) => {
        if (!name || typeof name !== 'string') return false;
        const lower = name.toLowerCase();
        if (scalarSuffixes.some(s => lower.endsWith(s) || lower.includes('_entity_'))) {
            return false;
        }
        if (tplGroupNames.length > 0) {
            return tplGroupNames.some(g => g.toLowerCase() === lower);
        }
        return (
            lower.includes('representative') ||
            lower.includes('rep') ||
            lower.endsWith('s') ||
            Array.isArray(raw[name]) ||
            Array.isArray(raw[Object.keys(raw).find(k => k.toLowerCase() === lower)])
        );
    };

    const partyPairs = [];
    const handledGroups = new Set();
    for (const [gRep, cRep] of Object.entries(conds)) {
        if (!cRep || !isRepeaterCollection(gRep)) continue;
        const field = cRep.field || cRep.var || cRep.variable;
        const gRepLower = gRep.toLowerCase();
        if (gRepLower.includes('representative') || gRepLower.includes('rep') || gRepLower.includes('agent')) {
            for (const [gBase, cBase] of Object.entries(conds)) {
                if (gBase === gRep || !isRepeaterCollection(gBase)) continue;
                const gBaseLower = gBase.toLowerCase();
                if (gBaseLower.includes('representative') || gBaseLower.includes('rep') || gBaseLower.includes('agent')) continue;
                const baseField = cBase?.field || cBase?.var || cBase?.variable;
                if (baseField && baseField.toLowerCase() === (field || '').toLowerCase()) {
                    partyPairs.push({ gBase, gRep, field, cBase, cRep });
                    handledGroups.add(gBase.toLowerCase());
                    handledGroups.add(gRep.toLowerCase());
                }
            }
        }
    }

    const deduplicateRows = (list) => {
        if (!Array.isArray(list) || list.length <= 1) return Array.isArray(list) ? list : [];
        const seen = new Set();
        const unique = [];
        list.forEach((item, idx) => {
            if (!item || typeof item !== 'object') {
                unique.push(item);
                return;
            }
            const nonIndexEntries = Object.entries(item)
                .filter(([k]) => k.toLowerCase() !== 'index' && k.toLowerCase() !== '_index' && k.toLowerCase() !== 'id')
                .map(([k, v]) => `${k.toLowerCase()}:${String(v ?? '').trim().toLowerCase()}`)
                .sort();
            const sig = nonIndexEntries.filter(s => !s.endsWith(':')).join('|');
            if (sig && seen.has(sig)) {
                return;
            }
            if (sig) seen.add(sig);
            unique.push({ ...item, index: String(unique.length + 1) });
        });
        return unique;
    };

    for (const { gBase, gRep, cBase, cRep } of partyPairs) {
        const repActive = checkCondActive(cRep);
        const baseActive = checkCondActive(cBase);

        const baseKeys = Object.keys(out).filter(k => k.toLowerCase() === gBase.toLowerCase());
        if (baseKeys.length === 0) baseKeys.push(gBase);
        const repKeys = Object.keys(out).filter(k => k.toLowerCase() === gRep.toLowerCase());
        if (repKeys.length === 0) repKeys.push(gRep);

        if (repActive) {
            let rawReps = null;
            for (const rk of repKeys) {
                if (Array.isArray(raw[rk]) && raw[rk].length > 0) {
                    rawReps = raw[rk];
                    break;
                }
            }
            if (!rawReps) rawReps = raw[repKeys[0]] || [];
            const reps = deduplicateRows(rawReps);
            for (const rk of repKeys) out[rk] = reps;
            for (const bk of baseKeys) out[bk] = reps;
        } else if (baseActive) {
            let rawBase = null;
            for (const bk of baseKeys) {
                if (Array.isArray(raw[bk]) && raw[bk].length > 0) {
                    rawBase = raw[bk];
                    break;
                }
            }
            if (!rawBase) rawBase = raw[baseKeys[0]] || [];
            const baseData = deduplicateRows(rawBase);
            for (const bk of baseKeys) out[bk] = baseData;
            for (const rk of repKeys) out[rk] = [];
        } else {
            for (const bk of baseKeys) out[bk] = [];
            for (const rk of repKeys) out[rk] = [];
        }
    }

    for (const [itemName, cond] of Object.entries(conds)) {
        if (handledGroups.has(itemName.toLowerCase())) continue;
        if (!checkCondActive(cond)) {
            if (Array.isArray(out[itemName])) {
                out[itemName] = [];
            } else if (typeof out[itemName] === 'string' || out[itemName] === undefined) {
                out[itemName] = '';
            }
        }
    }

    for (const [key, val] of Object.entries(out)) {
        if (!isRepeaterCollection(key)) {
            if (Array.isArray(val) || (val !== null && typeof val === 'object')) {
                out[key] = '';
            }
        }
    }
    return out;
};

const resetInactiveBranchData = (currentData, fieldName, newVal, tpl) => {
    if (!currentData || typeof currentData !== 'object') return currentData;
    const conds = tpl?.conditions || tpl?.variables?.conditions || tpl?.fieldOrder?.conditions;
    if (!conds || typeof conds !== 'object') return { ...currentData, [fieldName]: newVal };

    const clean = (v) => {
        if (v === undefined || v === null) return '';
        let s = String(v).trim();
        if ((s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'"))) {
            s = s.slice(1, -1).trim();
        }
        return s.toLowerCase();
    };

    const nextData = { ...currentData, [fieldName]: newVal };

    const checkCond = (cond) => {
        if (!cond) return true;
        let cField = cond.field || cond.var || cond.variable;
        let op = cond.op || cond.operator || '==';
        let targetVal = cond.value !== undefined ? cond.value : (cond.val !== undefined ? cond.val : '');
        if (!cField && cond.raw && typeof cond.raw === 'string') {
            const cleanCond = cond.raw.replace(/^\(+|\)+$/g, '').trim();
            const m = cleanCond.match(/^\s*([a-zA-Z0-9_\u0A80-\u0AFF]+)\s*(==|!=)\s*["']?([^"']+)["']?\s*$/);
            if (m) {
                cField = m[1];
                op = m[2];
                targetVal = m[3];
            }
        }
        if (!cField) return true;
        let valToCheck = nextData[cField];
        if (valToCheck === undefined) {
            const foundKey = Object.keys(nextData).find(k => k.toLowerCase() === cField.toLowerCase());
            if (foundKey) valToCheck = nextData[foundKey];
        }
        if (valToCheck === undefined || valToCheck === null || String(valToCheck).trim() === '') {
            const defaultVal = tpl?.fields?.[cField]?.default
                || tpl?.fields?.[cField.toLowerCase()]?.default
                || tpl?.fields?.[cField.toUpperCase()]?.default
                || '';
            valToCheck = defaultVal;
        }
        const curVal = clean(valToCheck);
        const tgtVal = clean(targetVal);
        if (tgtVal === 'true' || tgtVal === 'false') {
            const isTruthy = Boolean(valToCheck) && String(valToCheck).trim() !== '' && String(valToCheck).trim().toLowerCase() !== 'false' && String(valToCheck).trim() !== '0';
            const expected = tgtVal === 'true';
            return op === '==' ? (isTruthy === expected) : (isTruthy !== expected);
        }
        return op === '==' ? (curVal === tgtVal) : (curVal !== tgtVal);
    };

    for (const [targetName, cond] of Object.entries(conds)) {
        if (!cond) continue;
        let cField = cond.field || cond.var || cond.variable;
        if (!cField && cond.raw && typeof cond.raw === 'string') {
            const m = cond.raw.match(/^\s*([a-zA-Z0-9_\u0A80-\u0AFF]+)\s*(==|!=)/);
            if (m) cField = m[1];
        }
        // Only reset if this condition actually depends on the field that changed
        if (cField && cField.toLowerCase() === fieldName.toLowerCase()) {
            const isActive = checkCond(cond);
            if (!isActive) {
                // Inactive! Reset matching keys in nextData
                const matchingKeys = Object.keys(nextData).filter(k => k.toLowerCase() === targetName.toLowerCase());
                if (matchingKeys.length === 0) matchingKeys.push(targetName);
                for (const mk of matchingKeys) {
                    if (Array.isArray(nextData[mk]) || Array.isArray(currentData[mk])) {
                        nextData[mk] = [];
                    } else if (typeof nextData[mk] === 'string' || nextData[mk] !== undefined) {
                        nextData[mk] = '';
                    }
                }
            }
        }
    }
    return nextData;
};

const EXTRA_FIELD_LABELS = {
    sr_no: 'ક્રમ નં. (Sr. No.)',
    no: 'નંબર (No.)',
    full_name: 'પૂરું નામ (Full Name)',
    applicant_name: 'અરજદારનું નામ (Applicant Name)',
    applicant_age: 'અરજદારની ઉંમર (Age)',
    applicant_occupation: 'અરજદારનો વ્યવસાય (Occupation)',
    applicant_address: 'અરજદારનું સરનામું (Address)',
    applicant_address_1: 'અરજદારનું સરનામું - ૧ (Address Line 1)',
    applicant_address_2: 'અરજદારનું સરનામું - ૨ (Address Line 2)',
    applicant_death_person: 'મૃતક સાથેનો સંબંધ (Relation with Deceased)',
    deceased_name: 'મૃતકનું નામ (Deceased Name)',
    deceased_person_name: 'મૃતકનું નામ (Deceased Person Name)',
    buyer_name: 'ખરીદનારનું નામ (Buyer Name)',
    seller_name: 'વેચનારનું નામ (Seller Name)',
    attorney_name: 'મુખત્યારનું નામ (Attorney Name)',
    donor_name: 'દાતાનું નામ (Donor Name)',
    donee_name: 'દાન લેનારનું નામ (Donee Name)',
    lessor_name: 'ભાડે આપનારનું નામ (Lessor / Owner)',
    lessee_name: 'ભાડુઆતનું નામ (Lessee / Tenant)',
    landlord_name: 'મકાન/જમીન માલિકનું નામ (Landlord Name)',
    tenant_name: 'ભાડુઆતનું નામ (Tenant Name)',
    witness_name: 'સાક્ષીનું નામ (Witness Name)',
    partner_name: 'ભાગીદારનું નામ (Partner Name)',
    executant_name: 'લખી આપનારનું નામ (Executant)',
    claimant_name: 'લખી લેનારનું નામ (Claimant)',
    deponent_name: 'સોગંદ લેનારનું નામ (Deponent)',
    heir_name: 'વારસદારનું નામ (Heir Name)',
    beneficiary_name: 'લાભાર્થીનું નામ (Beneficiary Name)',
    member_name: 'સભ્યનું નામ (Member Name)',
    father_name: 'પિતાનું નામ (Father Name)',
    husband_name: 'પતિનું નામ (Husband Name)',
    spouse_name: 'પતિ/પત્નીનું નામ (Spouse Name)',
    mother_name: 'માતાનું નામ (Mother Name)',
    son_of: 'પુત્ર / પુત્રી (Son / Daughter of)',
    wife_of: 'પત્ની (Wife of)',
    age: 'ઉંમર (Age)',
    dob: 'જન્મ તારીખ (Date of Birth)',
    birth_date: 'જન્મ તારીખ (Birth Date)',
    gender: 'જાતિ / લિંગ (Gender)',
    religion: 'ધર્મ (Religion)',
    caste: 'જ્ઞાતિ (Caste)',
    occupation: 'વ્યવસાય / ધંધો (Occupation)',
    relation: 'સંબંધ (Relation)',
    relationship: 'સંબંધ (Relationship)',
    status: 'સ્થિતિ (Status)',
    marital_status: 'વૈવાહિક સ્થિતિ (Marital Status)',
    nationality: 'રાષ્ટ્રીયતા (Nationality)',
    city: 'શહેર (City)',
    pincode: 'પિન કોડ (Pincode)',
    pin_code: 'પિન કોડ (Pin Code)',
    state: 'રાજ્ય (State)',
    district: 'જિલ્લો (District)',
    taluka: 'તાલુકો (Taluka)',
    sub_district: 'પેટા-જિલ્લો / તાલુકો (Sub-District)',
    village: 'ગામ / મોજે (Village)',
    village_name: 'ગામનું નામ (Village Name)',
    moje: 'મોજે (Moje / Village)',
    survey_no: 'સર્વે નંબર (Survey No.)',
    new_survey_no: 'નવો સર્વે નંબર (New Survey No.)',
    old_survey_no: 'જૂનો સર્વે નંબર (Old Survey No.)',
    block_no: 'બ્લોક નંબર (Block No.)',
    city_survey_no: 'સિટી સર્વે નં. (City Survey No.)',
    khata_no: 'ખાતા નંબર (Khata No.)',
    tp_no: 'ટી.પી. નંબર (T.P. No.)',
    fp_no: 'એફ.પી. નંબર (F.P. No.)',
    plot_no: 'પ્લોટ નંબર (Plot No.)',
    flat_no: 'ફ્લેટ નંબર (Flat No.)',
    shop_no: 'દુકાન નંબર (Shop No.)',
    property_no: 'મિલકત નંબર (Property No.)',
    ward_no: 'વોર્ડ નંબર (Ward No.)',
    area: 'ક્ષેત્રફળ (Area)',
    land_area: 'જમીનનું ક્ષેત્રફળ (Land Area)',
    land_assessment: 'આકાર / મહેસૂલ (Land Assessment)',
    land_type: 'જમીનનો પ્રકાર (Land Type)',
    aakar: 'આકાર (Assessment)',
    east: 'પૂર્વ દિશા (East)',
    west: 'પશ્ચિમ દિશા (West)',
    north: 'ઉત્તર દિશા (North)',
    south: 'દક્ષિણ દિશા (South)',
    east_boundary: 'પૂર્વ સીમા (East Boundary)',
    west_boundary: 'પશ્ચિમ સીમા (West Boundary)',
    north_boundary: 'ઉત્તર સીમા (North Boundary)',
    south_boundary: 'દક્ષિણ સીમા (South Boundary)',
    pan_no: 'PAN નંબર (PAN No.)',
    pan_number: 'PAN નંબર (PAN Number)',
    aadhar: 'આધાર નંબર (Aadhaar No.)',
    aadhaar_no: 'આધાર નંબર (Aadhaar No.)',
    aadhar_no: 'આધાર નંબર (Aadhaar No.)',
    mobile_no: 'મોબાઇલ નંબર (Mobile No.)',
    contact_no: 'સંપર્ક નંબર (Contact No.)',
    email: 'ઈમેલ (Email)',
    id_proof: 'ઓળખ પુરાવો (ID Proof)',
    total_amount: 'કુલ રકમ ₹ (Total Amount)',
    amount_in_words: 'રકમ શબ્દોમાં (Amount in Words)',
    total_amount_words: 'કુલ રકમ શબ્દોમાં (Total Amount in Words)',
    consideration_amount: 'અવેજની રકમ ₹ (Consideration Amount)',
    sale_amount: 'વેચાણ કિંમત ₹ (Sale Price)',
    rent_amount: 'માસિક ભાડું ₹ (Monthly Rent)',
    monthly_rent: 'માસિક ભાડું ₹ (Monthly Rent)',
    deposit_amount: 'ડિપોઝિટ રકમ ₹ (Deposit Amount)',
    security_deposit: 'સિક્યોરિટી ડિપોઝિટ ₹ (Security Deposit)',
    advance_amount: 'અગાઉથી આપેલ રકમ ₹ (Advance Amount)',
    balance_amount: 'બાકી રકમ ₹ (Balance Amount)',
    token_amount: 'બાનાની રકમ ₹ (Token / Earnest Money)',
    stamp_duty: 'સ્ટેમ્પ ડ્યુટી ₹ (Stamp Duty)',
    registration_fee: 'રજીસ્ટ્રેશન ફી ₹ (Registration Fee)',
    jantri_value: 'જંત્રી મૂલ્ય ₹ (Jantri Value)',
    market_value: 'બજાર કિંમત ₹ (Market Value)',
    share: 'હિસ્સો / ભાગ (Share)',
    share_percentage: 'હિસ્સાની ટકાવારી (%)',
    document_date: 'દસ્તાવેજની તારીખ (Document Date)',
    execution_date: 'કબૂલાત/સહીની તારીખ (Execution Date)',
    agreement_date: 'કરારની તારીખ (Agreement Date)',
    registration_date: 'નોંધણી તારીખ (Registration Date)',
    death_date: 'મૃત્યુ તારીખ (Death Date)',
    death_place: 'મૃત્યુ સ્થળ (Place of Death)',
    start_date: 'શરૂઆતની તારીખ (Start Date)',
    end_date: 'અંતિમ તારીખ (End Date)',
    lease_start_date: 'ભાડા કરાર શરૂ તારીખ (Lease Start Date)',
    lease_end_date: 'ભાડા કરાર અંતિમ તારીખ (Lease End Date)',
    today_date: 'આજની તારીખ (Date)',
    period: 'સમયગાળો (Period)',
    duration: 'મુદત / સમયગાળો (Duration)',
    tenure: 'કરારની મુદત (Tenure)',
    place: 'સ્થળ (Place)',
    office_name: 'કચેરીનું નામ (Office Name)',
    sub_registrar_office: 'સબ-રજીસ્ટ્રાર કચેરી (Sub-Registrar Office)',
    registration_number: 'નોંધણી નંબર (Registration No.)',
    reg_no: 'રજી. નંબર (Reg. No.)',
    index_2_no: 'ઇન્ડેક્સ-૨ નંબર (Index-2 No.)',
    cheque_no: 'ચેક નંબર (Cheque No.)',
    bank_name: 'બેંકનું નામ (Bank Name)',
    branch_name: 'શાખાનું નામ (Branch Name)',
    ifsc_code: 'IFSC કોડ',
    payment_mode: 'ચુકવણીનો પ્રકાર (Payment Mode)',
    purpose: 'હેતુ / કારણ (Purpose)',
    reason: 'કારણ (Reason)',
    remarks: 'નોંધ / વિશેષ વિગત (Remarks)',
    note: 'નોંધ (Note)',
    notes: 'નોંધો (Notes)',
    description: 'વર્ણન (Description)',
    details: 'વિગતો (Details)',
    conditions: 'શરતો (Conditions)',
    extra_paragraphs: 'વધારાના ફકરા / વિગતો (Extra Paragraphs)',
    permanent_address: 'કાયમી સરનામું (Permanent Address)',
    present_address: 'હાલનું સરનામું (Present Address)',
    property_address: 'મિલકતનું સરનામું (Property Address)'
};
Object.assign(REPEATER_FIELD_LABELS, EXTRA_FIELD_LABELS);

const toReadableEnglishTitle = (rawKey) => {
    if (!rawKey) return '';
    return String(rawKey)
        .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
        .replace(/_/g, ' ')
        .trim()
        .replace(/\b\w/g, (c) => c.toUpperCase());
};

const getHumanFieldLabel = (varName, fieldConfig = {}) => {
    const rawKey = String(varName || '').trim();
    const cfgLabel = fieldConfig && typeof fieldConfig === 'object' ? String(fieldConfig.label || '').trim() : '';
    const hasGujaratiChars = (txt) => /[\u0A80-\u0AFF]/.test(txt || '');
    const isRawCfgLabel = !cfgLabel
        || cfgLabel.toLowerCase() === rawKey.toLowerCase()
        || /^[A-Z0-9_ ]+$/.test(cfgLabel);
    if (cfgLabel && !isRawCfgLabel && hasGujaratiChars(cfgLabel)) {
        return cfgLabel;
    }

    const lower = rawKey.toLowerCase();
    if (REPEATER_FIELD_LABELS[lower]) {
        return REPEATER_FIELD_LABELS[lower];
    }
    if (cfgLabel && !isRawCfgLabel) {
        const cfgAsKey = cfgLabel.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
        if (REPEATER_FIELD_LABELS[cfgAsKey]) {
            return REPEATER_FIELD_LABELS[cfgAsKey];
        }
    }

    // Smart suffix rules for compound variable keys (e.g. second_party_mobile, land_survey_no)
    const suffixMap = [
        ['_name', 'નામ'],
        ['_address', 'સરનામું'],
        ['_age', 'ઉંમર'],
        ['_date', 'તારીખ'],
        ['_mobile', 'મોબાઇલ નં.'],
        ['_phone', 'ફોન નં.'],
        ['_pan', 'PAN નંબર'],
        ['_aadhaar', 'આધાર નંબર'],
        ['_aadhar', 'આધાર નંબર'],
        ['_amount_words', 'રકમ શબ્દોમાં'],
        ['_amount', 'રકમ ₹'],
        ['_village', 'ગામ'],
        ['_taluka', 'તાલુકો'],
        ['_district', 'જિલ્લો'],
        ['_city', 'શહેર'],
        ['_pincode', 'પિન કોડ'],
        ['_area', 'ક્ષેત્રફળ'],
        ['_share', 'હિસ્સો'],
        ['_relation', 'સંબંધ'],
        ['_occupation', 'વ્યવસાય'],
        ['_remarks', 'નોંધ'],
        ['_number', 'નંબર'],
        ['_no', 'નંબર']
    ];
    for (const [suffix, guWord] of suffixMap) {
        if (lower.endsWith(suffix)) {
            const prefixRaw = rawKey.slice(0, rawKey.length - suffix.length);
            const prefixTitle = toReadableEnglishTitle(prefixRaw);
            return prefixTitle ? `${prefixTitle} — ${guWord}` : guWord;
        }
    }

    if (cfgLabel && !isRawCfgLabel) {
        return cfgLabel;
    }
    return toReadableEnglishTitle(rawKey) || rawKey;
};

const getFieldPlaceholder = (varName, humanLabel = '', fieldType = 'text') => {
    const lower = String(varName || '').toLowerCase();
    if (fieldType === 'date' || lower.includes('date') || lower.includes('તારીખ')) {
        return 'DD/MM/YYYY';
    }
    if (lower === 'pan' || lower.endsWith('_pan') || lower.includes('pan_no')) {
        return 'દા.ત. ABCDE1234F (પાન નંબર)';
    }
    if (lower.includes('aadhaar') || lower.includes('aadhar')) {
        return 'દા.ત. 1234 5678 9012 (આધાર નંબર)';
    }
    if (lower.includes('mobile') || lower.includes('phone') || lower.includes('contact')) {
        return 'દા.ત. 9876543210 (૧૦ અંકનો મોબાઇલ નંબર)';
    }
    if (lower.includes('survey')) {
        return 'દા.ત. 125/2 (સર્વે નંબર)';
    }
    if (lower.includes('khata') || lower.includes('account_no')) {
        return 'દા.ત. 458 (ખાતા નંબર)';
    }
    if (lower.includes('pincode') || lower.includes('pin_code')) {
        return 'દા.ત. 380001 (૬ અંકનો પિન કોડ)';
    }
    if (lower.includes('email')) {
        return 'example@domain.com';
    }
    if (fieldType === 'textarea') {
        if (lower.includes('address') || lower.includes('સરનામું')) {
            return 'સંપૂર્ણ સરનામું દાખલ કરો (દા.ત. મકાન નં., સોસાયટી, ગામ/શહેર, જિલ્લો, પિન કોડ)...';
        }
        if (lower.includes('boundary') || lower.includes('દિશા') || lower.includes('સીમા') || lower.includes('east') || lower.includes('west') || lower.includes('north') || lower.includes('south')) {
            return 'ચતુર્દિશા / સીમા વિગત દાખલ કરો (દા.ત. પૂર્વે રસ્તો, પશ્ચિમે ખેડૂતની જમીન)...';
        }
        if (lower.includes('property') || lower.includes('land') || lower.includes('description') || lower.includes('વર્ણન')) {
            return 'મિલકત / જમીનનું સંપૂર્ણ કાનૂની વર્ણન અહીં દાખલ કરો...';
        }
        if (lower.includes('consideration') || lower.includes('payment') || lower.includes('અવેજ') || lower.includes('ચુકવણી')) {
            return 'કુલ અવેજ / ચુકવણીની વિગતો, ચેક નં., બેંકનું નામ અને શરતો...';
        }
        if (lower.includes('remark') || lower.includes('note') || lower.includes('condition') || lower.includes('શરત') || lower.includes('નોંધ')) {
            return 'વિશેષ નોંધ, શરતો અથવા કાનૂની વિગતો અહીં લખો...';
        }
    }
    const cleanLabel = String(humanLabel || getHumanFieldLabel(varName)).replace(/\s*\([^)]*\)\s*$/, '').trim();
    return cleanLabel ? `${cleanLabel} દાખલ કરો...` : 'વિગત દાખલ કરો...';
};

// Global backward compatibility
if (typeof window !== 'undefined') {
    window.processFieldValue = processFieldValue;
    window.getFieldType = getFieldType;
    window.validateField = validateField;
    window.isLeapYear = isLeapYear;
    window.isValidRealDate = isValidRealDate;
    window.REPEATER_TITLES = REPEATER_TITLES;
    window.REPEATER_FIELD_LABELS = REPEATER_FIELD_LABELS;
    window.getHumanFieldLabel = getHumanFieldLabel;
    window.getFieldPlaceholder = getFieldPlaceholder;
    window.getRepeaterTitle = getRepeaterTitle;
    window.parseOptionsList = parseOptionsList;
    window.sanitizeTemplatePayload = sanitizeTemplatePayload;
    window.resetInactiveBranchData = resetInactiveBranchData;
}

export {
    processFieldValue,
    getFieldType,
    validateField,
    isLeapYear,
    isValidRealDate,
    REPEATER_TITLES,
    REPEATER_FIELD_LABELS,
    getHumanFieldLabel,
    getFieldPlaceholder,
    getRepeaterTitle,
    parseOptionsList,
    sanitizeTemplatePayload,
    resetInactiveBranchData
};
