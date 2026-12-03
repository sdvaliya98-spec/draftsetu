import React, { useState, useEffect } from 'react';
import AdminJantriMergeMovePreview from './AdminJantriMergeMovePreview.jsx';

export default function AdminJantriMasterTab({ apiBase = '', getAuthHeaders, onMasterChanged }) {
    const [section, setSection] = useState('districts'); // 'districts' | 'talukas' | 'areas' | 'bulk_remap' | 'csv'

    // District Master State
    const [districts, setDistricts] = useState([]);
    const [distSearch, setDistSearch] = useState('');
    const [distForm, setDistForm] = useState({ id: null, name_gu: '', name_en: '', code: '', is_active: true });
    const [isSavingDist, setIsSavingDist] = useState(false);

    // Taluka Master State (unified PDF Extracted + Manually Added + Existing Master)
    const [talukas, setTalukas] = useState([]);
    const [talFilterDistId, setTalFilterDistId] = useState('');
    const [talSourceFilter, setTalSourceFilter] = useState('ALL');
    const [talSearch, setTalSearch] = useState('');
    const [talForm, setTalForm] = useState({ id: null, district_id: '', name_gu: '', name_en: '', aliases: '', is_active: true });
    const [isSavingTal, setIsSavingTal] = useState(false);
    const [pdfMapTarget, setPdfMapTarget] = useState(null);
    const [pdfMapDistrictId, setPdfMapDistrictId] = useState('');
    const [pdfMapMasterTalukaId, setPdfMapMasterTalukaId] = useState('');
    const [pdfMapOptions, setPdfMapOptions] = useState([]);
    const [pdfMapCreateNew, setPdfMapCreateNew] = useState(false);
    const [pdfMapNewGu, setPdfMapNewGu] = useState('');
    const [pdfMapNewEn, setPdfMapNewEn] = useState('');
    const [isMappingPdfTal, setIsMappingPdfTal] = useState(false);

    // Area Master State
    const [areas, setAreas] = useState([]);
    const [areaFilterDistId, setAreaFilterDistId] = useState('');
    const [areaFilterTalId, setAreaFilterTalId] = useState('');
    const [areaFilterType, setAreaFilterType] = useState('ALL');
    const [areaSearch, setAreaSearch] = useState('');
    const [areaPage, setAreaPage] = useState(1);
    const [areaTotal, setAreaTotal] = useState(0);
    const [areaTotalPages, setAreaTotalPages] = useState(1);
    const [areaFormDistId, setAreaFormDistId] = useState('');
    const [areaFormTalukas, setAreaFormTalukas] = useState([]);
    const [showAreaForm, setShowAreaForm] = useState(false);
    const [areaForm, setAreaForm] = useState({ id: null, taluka_id: '', name_gu: '', name_en: '', area_type: 'RURAL', local_body: '', tp_scheme: '', aliases: '', is_active: true });
    const [isSavingArea, setIsSavingArea] = useState(false);

    // Bulk Remapping State
    const [srcDistId, setSrcDistId] = useState('');
    const [srcTalId, setSrcTalId] = useState('');
    const [srcRawDistrictName, setSrcRawDistrictName] = useState('');
    const [srcRawTalukaName, setSrcRawTalukaName] = useState('');
    const [srcUnresolvedOnly, setSrcUnresolvedOnly] = useState(false);
    const [tgtDistId, setTgtDistId] = useState('');
    const [tgtTalId, setTgtTalId] = useState('');
    const [newTalGu, setNewTalGu] = useState('');
    const [newTalEn, setNewTalEn] = useState('');
    const [srcTalukas, setSrcTalukas] = useState([]);
    const [tgtTalukas, setTgtTalukas] = useState([]);
    const [excludedIds, setExcludedIds] = useState([]);
    const [remapPreview, setRemapPreview] = useState(null);
    const [isLoadingPreview, setIsLoadingPreview] = useState(false);
    const [isExecutingRemap, setIsExecutingRemap] = useState(false);
    const [batches, setBatches] = useState([]);

    // CSV Import/Export State
    const [csvText, setCsvText] = useState('');
    const [csvPreview, setCsvPreview] = useState(null);
    const [csvResult, setCsvResult] = useState(null);

    // Availability Matrix State
    const [availMatrix, setAvailMatrix] = useState([]);
    const [availSearch, setAvailSearch] = useState('');
    const [availCatFilter, setAvailCatFilter] = useState('ALL');
    const [isLoadingAvail, setIsLoadingAvail] = useState(false);

    // PDF Extraction Staging State
    const [stagingRows, setStagingRows] = useState([]);
    const [stagingStatusFilter, setStagingStatusFilter] = useState('PENDING');
    const [stagingEntityFilter, setStagingEntityFilter] = useState('ALL');
    const [stagingSearch, setStagingSearch] = useState('');
    const [isLoadingStaging, setIsLoadingStaging] = useState(false);
    const [editingStaging, setEditingStaging] = useState(null);
    const [stagingActionBusy, setStagingActionBusy] = useState(false);

    // Local Body (Nagarpalika / Corporation / Authority) Master State
    const [localBodies, setLocalBodies] = useState([]);
    const [lbFilterDistId, setLbFilterDistId] = useState('');
    const [lbFilterType, setLbFilterType] = useState('ALL');
    const [lbSearch, setLbSearch] = useState('');
    const [lbForm, setLbForm] = useState({ id: null, district_id: '', name_gu: '', name_en: '', body_type: 'NAGARPALIKA', aliases: '', is_active: true });
    const [isSavingLb, setIsSavingLb] = useState(false);

    // TP Scheme Master State
    const [tpSchemes, setTpSchemes] = useState([]);
    const [tpFilterDistId, setTpFilterDistId] = useState('');
    const [tpSearch, setTpSearch] = useState('');
    const [tpForm, setTpForm] = useState({ id: null, district_id: '', taluka_id: '', local_body_id: '', scheme_number: '', name_gu: '', name_en: '', aliases: '', is_active: true });
    const [isSavingTp, setIsSavingTp] = useState(false);

    // View Details Modal State
    const [detailRecord, setDetailRecord] = useState(null);

    // Phase 3B: Soft Delete / Restore & Duplicate Review State
    const [deletedFilter, setDeletedFilter] = useState('ACTIVE_ONLY');
    const [actionModal, setActionModal] = useState(null);
    const [actionBusy, setActionBusy] = useState(false);
    const [duplicates, setDuplicates] = useState([]);
    const [dupEntityFilter, setDupEntityFilter] = useState('ALL');
    const [dupDistFilter, setDupDistFilter] = useState('');
    const [isLoadingDups, setIsLoadingDups] = useState(false);

    const [bannerMsg, setBannerMsg] = useState(null);
    const [errorMsg, setErrorMsg] = useState(null);

    const notify = (msg, isErr = false) => {
        if (isErr) { setErrorMsg(msg); setBannerMsg(null); }
        else { setBannerMsg(msg); setErrorMsg(null); }
    };

    const loadDistricts = async () => {
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/districts?deleted_filter=${deletedFilter}&search=${encodeURIComponent(distSearch)}`, {
            headers: getAuthHeaders(), credentials: 'include'
        });
        if (res.ok) setDistricts(await res.json());
    };

    const loadTalukas = async () => {
        let url = `${apiBase}/api/admin/jantri/masters/talukas?deleted_filter=${deletedFilter}&include_pdf_extracted=true&source_filter=${talSourceFilter}&search=${encodeURIComponent(talSearch)}`;
        if (talFilterDistId) url += `&district_id=${talFilterDistId}`;
        const res = await fetch(url, { headers: getAuthHeaders(), credentials: 'include' });
        if (res.ok) setTalukas(await res.json());
    };

    const loadAreas = async (targetPage = areaPage) => {
        let url = `${apiBase}/api/admin/jantri/masters/areas?deleted_filter=${deletedFilter}&page=${targetPage}&page_size=100&search=${encodeURIComponent(areaSearch)}`;
        if (areaFilterDistId) url += `&district_id=${areaFilterDistId}`;
        if (areaFilterTalId) url += `&taluka_id=${areaFilterTalId}`;
        if (areaFilterType !== 'ALL') url += `&area_type=${areaFilterType}`;
        const res = await fetch(url, { headers: getAuthHeaders(), credentials: 'include' });
        if (res.ok) {
            const data = await res.json();
            if (Array.isArray(data)) {
                setAreas(data);
                setAreaTotal(data.length);
                setAreaTotalPages(1);
            } else {
                setAreas(data.items || []);
                setAreaTotal(data.total || 0);
                setAreaTotalPages(data.total_pages || 1);
            }
        }
    };

    useEffect(() => {
        if (!areaFormDistId) { setAreaFormTalukas([]); return; }
        fetch(`${apiBase}/api/admin/jantri/masters/talukas?district_id=${areaFormDistId}`, {
            headers: getAuthHeaders(), credentials: 'include',
        }).then(r => r.ok ? r.json() : []).then(setAreaFormTalukas);
    }, [areaFormDistId]);

    const loadBatches = async () => {
        const res = await fetch(`${apiBase}/api/admin/jantri/bulk-remap/batches`, {
            headers: getAuthHeaders(), credentials: 'include'
        });
        if (res.ok) setBatches(await res.json());
    };

    const loadAvailabilityMatrix = async () => {
        setIsLoadingAvail(true);
        try {
            let url = `${apiBase}/api/admin/jantri/availability-matrix?search=${encodeURIComponent(availSearch)}`;
            if (availCatFilter !== 'ALL') url += `&category_filter=${availCatFilter}`;
            const res = await fetch(url, { headers: getAuthHeaders(), credentials: 'include' });
            if (res.ok) setAvailMatrix(await res.json());
        } finally {
            setIsLoadingAvail(false);
        }
    };

    const handleToggleAvailability = async (districtId, categoryKey, currentVal) => {
        const res = await fetch(`${apiBase}/api/admin/jantri/availability/${districtId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
            credentials: 'include',
            body: JSON.stringify({ category_key: categoryKey, is_enabled: !currentVal }),
        });
        if (res.ok) {
            notify(`જિલ્લા #${districtId} માટે ${categoryKey} ${!currentVal ? 'સક્રિય (Enabled)' : 'નિષ્ક્રિય (Disabled)'} કરાયું.`);
            loadAvailabilityMatrix();
            if (onMasterChanged) onMasterChanged();
        } else {
            const err = await res.json().catch(() => ({}));
            notify(err.detail || 'Availability update failed', true);
        }
    };

    useEffect(() => { loadDistricts(); }, [distSearch]);
    useEffect(() => { if (section === 'talukas') loadTalukas(); }, [section, talFilterDistId, talSourceFilter, talSearch, deletedFilter]);
    useEffect(() => {
        if (!pdfMapTarget) { setPdfMapOptions([]); return; }
        let url = `${apiBase}/api/admin/jantri/masters/talukas?deleted_filter=ACTIVE_ONLY`;
        if (pdfMapDistrictId) url += `&district_id=${pdfMapDistrictId}`;
        fetch(url, { headers: getAuthHeaders(), credentials: 'include' })
            .then(r => r.ok ? r.json() : [])
            .then(data => setPdfMapOptions(Array.isArray(data) ? data : []))
            .catch(() => setPdfMapOptions([]));
    }, [pdfMapTarget, pdfMapDistrictId]);
    useEffect(() => { if (section === 'areas') loadAreas(); }, [section, areaFilterDistId, areaFilterTalId, areaFilterType, areaSearch]);
    useEffect(() => { if (section === 'bulk_remap') loadBatches(); }, [section]);
    useEffect(() => { if (section === 'availability') loadAvailabilityMatrix(); }, [section, availSearch, availCatFilter]);

    useEffect(() => {
        if (!srcDistId) { setSrcTalukas([]); setSrcTalId(''); return; }
        fetch(`${apiBase}/api/admin/jantri/masters/talukas?district_id=${srcDistId}`, { headers: getAuthHeaders(), credentials: 'include' })
            .then(r => r.ok ? r.json() : []).then(setSrcTalukas);
    }, [srcDistId]);

    useEffect(() => {
        if (!tgtDistId) { setTgtTalukas([]); setTgtTalId(''); return; }
        fetch(`${apiBase}/api/admin/jantri/masters/talukas?district_id=${tgtDistId}`, { headers: getAuthHeaders(), credentials: 'include' })
            .then(r => r.ok ? r.json() : []).then(setTgtTalukas);
    }, [tgtDistId]);

    // District CRUD
    const handleSaveDistrict = async (e) => {
        e.preventDefault();
        setIsSavingDist(true);
        try {
            const isEdit = Boolean(distForm.id);
            const url = isEdit
                ? `${apiBase}/api/admin/jantri/masters/districts/${distForm.id}`
                : `${apiBase}/api/admin/jantri/masters/districts`;
            const res = await fetch(url, {
                method: isEdit ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify(distForm),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'District save failed');
            notify(isEdit ? `જિલ્લો #${distForm.id} અપડેટ થયો.` : `નવો જિલ્લો '${data.name_en}' ઉમેરાયો.`);
            setDistForm({ id: null, name_gu: '', name_en: '', code: '', is_active: true });
            await loadDistricts();
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsSavingDist(false);
        }
    };

    const handleToggleDistrict = async (d) => {
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/districts/${d.id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
            credentials: 'include',
            body: JSON.stringify({ name_gu: d.name_gu, name_en: d.name_en, code: d.code, is_active: !d.is_active }),
        });
        if (res.ok) {
            notify(`જિલ્લો ${d.name_en} ${!d.is_active ? 'સક્રિય' : 'નિષ્ક્રિય'} કરાયો.`);
            loadDistricts();
            if (onMasterChanged) onMasterChanged();
        }
    };

    // Taluka CRUD
    const handleSaveTaluka = async (e) => {
        e.preventDefault();
        setIsSavingTal(true);
        try {
            const isEdit = Boolean(talForm.id);
            const url = isEdit
                ? `${apiBase}/api/admin/jantri/masters/talukas/${talForm.id}`
                : `${apiBase}/api/admin/jantri/masters/talukas`;
            const res = await fetch(url, {
                method: isEdit ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ ...talForm, district_id: parseInt(talForm.district_id) }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Taluka save failed');
            notify(isEdit ? `તાલુકો #${talForm.id} અપડેટ થયો.` : `નવો તાલુકો '${data.name_en}' ઉમેરાયો.`);
            setTalForm({ id: null, district_id: talFilterDistId || '', name_gu: '', name_en: '', aliases: '', is_active: true });
            await loadTalukas();
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsSavingTal(false);
        }
    };

    const openPdfMapModal = (pdfRow) => {
        setPdfMapTarget(pdfRow);
        setPdfMapDistrictId(pdfRow.district_id ? String(pdfRow.district_id) : '');
        setPdfMapMasterTalukaId(pdfRow.matched_master_id ? String(pdfRow.matched_master_id) : '');
        setPdfMapCreateNew(false);
        setPdfMapNewGu(pdfRow.raw_taluka_name || pdfRow.name_gu || '');
        setPdfMapNewEn(pdfRow.name_en || pdfRow.raw_taluka_name || '');
    };

    const handleConfirmPdfTalukaMap = async (e) => {
        e.preventDefault();
        if (!pdfMapTarget) return;
        if (!pdfMapCreateNew && !pdfMapMasterTalukaId) {
            notify('કૃપા કરીને વર્તમાન માસ્ટર તાલુકો પસંદ કરો અથવા નવો બનાવવાનો વિકલ્પ પસંદ કરો.', true);
            return;
        }
        setIsMappingPdfTal(true);
        try {
            const payload = {
                staging_id: pdfMapTarget.staging_id || null,
                document_id: pdfMapTarget.document_id || null,
                raw_taluka_name: pdfMapTarget.raw_taluka_name || pdfMapTarget.name_gu,
                target_taluka_id: !pdfMapCreateNew ? parseInt(pdfMapMasterTalukaId, 10) : null,
                create_new_master: Boolean(pdfMapCreateNew),
                district_id: pdfMapDistrictId ? parseInt(pdfMapDistrictId, 10) : null,
                name_gu: pdfMapCreateNew ? pdfMapNewGu : null,
                name_en: pdfMapCreateNew ? pdfMapNewEn : null,
            };
            const res = await fetch(`${apiBase}/api/admin/jantri/masters/talukas/map-pdf`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify(payload),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'PDF Taluka mapping failed');
            notify(
                `PDF તાલુકો '${data.raw_taluka_name}' સફળતાપૂર્વક માસ્ટર '${data.target_taluka_name_gu} (${data.target_taluka_name_en})' સાથે મેપ થયો (${data.updated_mappings_count} રેકોર્ડ અપડેટ).`
            );
            setPdfMapTarget(null);
            await loadTalukas();
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsMappingPdfTal(false);
        }
    };

    // Area CRUD
    const handleSaveArea = async (e) => {
        e.preventDefault();
        setIsSavingArea(true);
        try {
            const isEdit = Boolean(areaForm.id);
            const url = isEdit
                ? `${apiBase}/api/admin/jantri/masters/areas/${areaForm.id}`
                : `${apiBase}/api/admin/jantri/masters/areas`;
            const res = await fetch(url, {
                method: isEdit ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ ...areaForm, taluka_id: parseInt(areaForm.taluka_id) }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Area save failed');
            notify(isEdit ? `વિસ્તાર #${areaForm.id} અપડેટ થયો.` : `નવો વિસ્તાર '${data.name_en}' ઉમેરાયો.`);
            setAreaForm({ id: null, taluka_id: '', name_gu: '', name_en: '', area_type: 'RURAL', local_body: '', tp_scheme: '', aliases: '', is_active: true });
            await loadAreas();
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsSavingArea(false);
        }
    };

    // Bulk Remap Preview & Execute
    const handlePreviewRemap = async (customExcl = excludedIds) => {
        const hasSource = Boolean(srcTalId || srcRawTalukaName.trim() || srcRawDistrictName.trim() || srcUnresolvedOnly);
        if (!tgtDistId || !hasSource) {
            notify('કૃપા કરીને લક્ષ્ય જિલ્લો અને સ્રોત તાલુકો અથવા PDF જિલ્લો/તાલુકો ફિલ્ટર પસંદ કરો.', true);
            return;
        }
        setIsLoadingPreview(true);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/bulk-remap/preview`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({
                    source_district_id: srcDistId ? parseInt(srcDistId) : null,
                    source_taluka_id: srcTalId ? parseInt(srcTalId) : null,
                    source_raw_district_name: srcRawDistrictName.trim() || null,
                    source_raw_taluka_name: srcRawTalukaName.trim() || null,
                    unresolved_only: srcUnresolvedOnly,
                    target_district_id: parseInt(tgtDistId),
                    target_taluka_id: tgtTalId ? parseInt(tgtTalId) : null,
                    new_taluka_name_gu: newTalGu || null,
                    new_taluka_name_en: newTalEn || null,
                    exclude_mapping_ids: customExcl,
                }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Preview failed');
            setRemapPreview(data);
            setErrorMsg(null);
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsLoadingPreview(false);
        }
    };

    const handleExecuteRemap = async () => {
        if (!remapPreview || remapPreview.total_to_remap === 0) return;
        if (!confirm(`શું તમે ખરેખર ${remapPreview.total_to_remap} મેપિંગ્સને ${remapPreview.source.district_name} → ${remapPreview.source.taluka_name} થી ${remapPreview.target.district_name} → ${remapPreview.target.taluka_name} માં ટ્રાન્સફર કરવા માંગો છો? મૂળ PDF માહિતી સુરક્ષિત રહેશે.`)) return;
        setIsExecutingRemap(true);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/bulk-remap/execute`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({
                    source_district_id: srcDistId ? parseInt(srcDistId) : null,
                    source_taluka_id: srcTalId ? parseInt(srcTalId) : null,
                    source_raw_district_name: srcRawDistrictName.trim() || null,
                    source_raw_taluka_name: srcRawTalukaName.trim() || null,
                    unresolved_only: srcUnresolvedOnly,
                    target_district_id: parseInt(tgtDistId),
                    target_taluka_id: tgtTalId ? parseInt(tgtTalId) : null,
                    new_taluka_name_gu: newTalGu || null,
                    new_taluka_name_en: newTalEn || null,
                    exclude_mapping_ids: excludedIds,
                }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Execution failed');
            notify(`સફળતાપૂર્વક ${data.remapped_count} મેપિંગ્સ રીમેપ થયા! Batch ID: ${data.batch_id}`);
            setRemapPreview(null);
            setExcludedIds([]);
            loadBatches();
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsExecutingRemap(false);
        }
    };

    const handleRollbackBatch = async (batchId) => {
        if (!confirm(`શું તમે Batch ${batchId} ના તમામ ફેરફારો પાછા ખેંચવા (Undo / Rollback) માંગો છો?`)) return;
        const res = await fetch(`${apiBase}/api/admin/jantri/bulk-remap/rollback/${batchId}`, {
            method: 'POST', headers: getAuthHeaders(), credentials: 'include'
        });
        const data = await res.json();
        if (res.ok) {
            notify(`Batch ${batchId} સફળતાપૂર્વક રોલબેક થયો (${data.restored_count} રેકોર્ડ્સ પુનઃસ્થાપિત).`);
            loadBatches();
            if (onMasterChanged) onMasterChanged();
        } else {
            notify(data.detail || 'Rollback failed', true);
        }
    };

    // CSV Handlers
    const handleDownloadCsv = async (templateOnly = false) => {
        const url = templateOnly
            ? `${apiBase}/api/admin/jantri/masters/import-template`
            : `${apiBase}/api/admin/jantri/masters/export-csv`;
        const res = await fetch(url, { headers: getAuthHeaders(), credentials: 'include' });
        if (!res.ok) return;
        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = templateOnly ? 'jantri_masters_template.csv' : 'jantri_masters_export.csv';
        a.click();
    };

    const loadStaging = async () => {
        setIsLoadingStaging(true);
        try {
            const p = new URLSearchParams();
            if (stagingStatusFilter !== 'ALL') p.set('status', stagingStatusFilter);
            if (stagingEntityFilter !== 'ALL') p.set('entity_type', stagingEntityFilter);
            if (stagingSearch.trim()) p.set('search', stagingSearch.trim());
            const res = await fetch(`${apiBase}/api/admin/jantri/staging?${p}`, {
                headers: getAuthHeaders(), credentials: 'include',
            });
            if (res.ok) setStagingRows(await res.json());
        } finally {
            setIsLoadingStaging(false);
        }
    };

    useEffect(() => {
        if (section === 'staging') loadStaging();
    }, [section, stagingStatusFilter, stagingEntityFilter, stagingSearch]);

    const handleStagingAction = async (id, action, body = null, candidate = null) => {
        if (stagingActionBusy) return;
        if (action !== 'edit' && candidate) {
            const actionLabels = { approve: 'મંજૂર (Approve)', reject: 'નામંજૂર (Reject)', 'manual-review': 'મેન્યુઅલ સમીક્ષા (Manual Review)' };
            const ok = window.confirm(
                `શું તમે ખરેખર "${candidate.raw_name_gu}" (${candidate.entity_type}) ને ${actionLabels[action] || action} કરવા માંગો છો?`
            );
            if (!ok) return;
        }
        setStagingActionBusy(true);
        try {
            const method = action === 'edit' ? 'PUT' : 'POST';
            const url = action === 'edit'
                ? `${apiBase}/api/admin/jantri/staging/${id}`
                : `${apiBase}/api/admin/jantri/staging/${id}/${action}`;
            const res = await fetch(url, {
                method,
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: body ? JSON.stringify(body) : undefined,
            });
            const data = await res.json();
            if (res.ok) {
                notify(`સ્ટેજિંગ #${id} (${action}) સફળતાપૂર્વક અપડેટ થયું.`);
                setEditingStaging(null);
                loadStaging();
                loadDistricts();
                if (onMasterChanged) onMasterChanged();
            } else {
                notify(data.detail || 'Staging action failed', true);
            }
        } finally {
            setStagingActionBusy(false);
        }
    };

    const loadLocalBodies = async () => {
        const p = new URLSearchParams();
        p.set('deleted_filter', deletedFilter);
        if (lbFilterDistId) p.set('district_id', lbFilterDistId);
        if (lbFilterType !== 'ALL') p.set('body_type', lbFilterType);
        if (lbSearch.trim()) p.set('search', lbSearch.trim());
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/local-bodies?${p}`, {
            headers: getAuthHeaders(), credentials: 'include',
        });
        if (res.ok) setLocalBodies(await res.json());
    };

    const loadTpSchemes = async () => {
        const p = new URLSearchParams();
        p.set('deleted_filter', deletedFilter);
        if (tpFilterDistId) p.set('district_id', tpFilterDistId);
        if (tpSearch.trim()) p.set('search', tpSearch.trim());
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/tp-schemes?${p}`, {
            headers: getAuthHeaders(), credentials: 'include',
        });
        if (res.ok) setTpSchemes(await res.json());
    };

    const loadDuplicates = async () => {
        setIsLoadingDups(true);
        try {
            const p = new URLSearchParams();
            p.set('entity_type', dupEntityFilter);
            if (dupDistFilter) p.set('district_id', dupDistFilter);
            const res = await fetch(`${apiBase}/api/admin/jantri/masters/duplicates?${p}`, {
                headers: getAuthHeaders(), credentials: 'include',
            });
            if (res.ok) setDuplicates(await res.json());
        } finally {
            setIsLoadingDups(false);
        }
    };

    useEffect(() => {
        if (section === 'duplicates') loadDuplicates();
    }, [section, dupEntityFilter, dupDistFilter]);

    useEffect(() => {
        loadDistricts();
        if (section === 'talukas') loadTalukas();
        if (section === 'areas') loadAreas(1);
        if (section === 'local_bodies') { loadLocalBodies(); loadTpSchemes(); }
    }, [deletedFilter]);

    const openSoftDeleteModal = async (entityType, rec) => {
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/${entityType}/${rec.id}/dependencies`, {
            headers: getAuthHeaders(), credentials: 'include',
        });
        const data = await res.json();
        if (!res.ok) { notify(data.detail || 'Dependency check failed', true); return; }
        setActionModal({ mode: 'DELETE', entityType, entityId: rec.id, nameGu: rec.name_gu, preview: data, reason: '' });
    };

    const openRestoreModal = async (entityType, rec) => {
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/${entityType}/${rec.id}/restore-preview`, {
            headers: getAuthHeaders(), credentials: 'include',
        });
        const data = await res.json();
        if (!res.ok) { notify(data.detail || 'Restore preview failed', true); return; }
        setActionModal({ mode: 'RESTORE', entityType, entityId: rec.id, nameGu: rec.name_gu, preview: data, reason: '' });
    };

    const confirmDeleteOrRestore = async () => {
        if (!actionModal || actionBusy) return;
        setActionBusy(true);
        try {
            const isDel = actionModal.mode === 'DELETE';
            const endpoint = isDel ? 'soft-delete' : 'restore';
            const res = await fetch(`${apiBase}/api/admin/jantri/masters/${actionModal.entityType}/${actionModal.entityId}/${endpoint}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ reason: actionModal.reason || (isDel ? 'Admin soft delete' : 'Admin restore') }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Action failed');
            notify(isDel ? `${actionModal.entityType} #${actionModal.entityId} સોફ્ટ-ડિલીટ કરાયું.` : `${actionModal.entityType} #${actionModal.entityId} પુનઃસ્થાપિત (Restore) કરાયું.`);
            setActionModal(null);
            loadDistricts();
            if (section === 'talukas') loadTalukas();
            if (section === 'areas') loadAreas(areaPage);
            if (section === 'local_bodies') { loadLocalBodies(); loadTpSchemes(); }
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setActionBusy(false);
        }
    };

    useEffect(() => {
        if (section === 'local_bodies') {
            loadLocalBodies();
            loadTpSchemes();
        }
    }, [section, lbFilterDistId, lbFilterType, lbSearch, tpFilterDistId, tpSearch]);

    const handleSaveLocalBody = async (e) => {
        e.preventDefault();
        setIsSavingLb(true);
        try {
            const isEdit = Boolean(lbForm.id);
            const url = isEdit
                ? `${apiBase}/api/admin/jantri/masters/local-bodies/${lbForm.id}`
                : `${apiBase}/api/admin/jantri/masters/local-bodies`;
            const res = await fetch(url, {
                method: isEdit ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ ...lbForm, district_id: parseInt(lbForm.district_id) }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Local Body save failed');
            notify(isEdit ? `સ્થાનિક સંસ્થા #${lbForm.id} અપડેટ થઈ.` : `નવી સંસ્થા '${data.name_en}' ઉમેરાઈ.`);
            setLbForm({ id: null, district_id: lbFilterDistId || '', name_gu: '', name_en: '', body_type: 'NAGARPALIKA', aliases: '', is_active: true });
            await loadLocalBodies();
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsSavingLb(false);
        }
    };

    const handleSaveTpScheme = async (e) => {
        e.preventDefault();
        setIsSavingTp(true);
        try {
            const isEdit = Boolean(tpForm.id);
            const url = isEdit
                ? `${apiBase}/api/admin/jantri/masters/tp-schemes/${tpForm.id}`
                : `${apiBase}/api/admin/jantri/masters/tp-schemes`;
            const res = await fetch(url, {
                method: isEdit ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({
                    ...tpForm,
                    district_id: parseInt(tpForm.district_id),
                    taluka_id: tpForm.taluka_id ? parseInt(tpForm.taluka_id) : null,
                    local_body_id: tpForm.local_body_id ? parseInt(tpForm.local_body_id) : null,
                }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'TP Scheme save failed');
            notify(isEdit ? `TP સ્કીમ #${tpForm.id} અપડેટ થઈ.` : `નવી TP સ્કીમ '${data.name_en}' ઉમેરાઈ.`);
            setTpForm({ id: null, district_id: tpFilterDistId || '', taluka_id: '', local_body_id: '', scheme_number: '', name_gu: '', name_en: '', aliases: '', is_active: true });
            await loadTpSchemes();
            if (onMasterChanged) onMasterChanged();
        } catch (err) {
            notify(err.message, true);
        } finally {
            setIsSavingTp(false);
        }
    };

    const handleCsvPreview = async () => {
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/import-preview`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
            credentials: 'include',
            body: JSON.stringify({ csv_text: csvText }),
        });
        if (res.ok) setCsvPreview(await res.json());
    };

    const handleCsvApply = async () => {
        const res = await fetch(`${apiBase}/api/admin/jantri/masters/import-apply`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
            credentials: 'include',
            body: JSON.stringify({ csv_text: csvText }),
        });
        const data = await res.json();
        if (res.ok) {
            setCsvResult(data);
            notify(`CSV આયાત પૂર્ણ: ${data.updated} અપડેટ, ${data.created} નવા ઉમેરાયા.`);
            loadDistricts();
            if (onMasterChanged) onMasterChanged();
        } else {
            notify(data.detail || 'CSV import failed', true);
        }
    };

    return (
        <div className="space-y-5">
            {/* Section Switcher */}
            <div className="flex flex-wrap gap-2 bg-slate-100 p-2 rounded-2xl border border-slate-200">
                {[
                    { id: 'districts', label: '🏛️ જિલ્લા મેનેજમેન્ટ (District Master)' },
                    { id: 'availability', label: '📊 ઉપલબ્ધતા મેટ્રિક્સ (Availability Matrix)' },
                    { id: 'staging', label: '📥 PDF નિષ્કર્ષણ પૂર્વાવલોકન (Extraction Preview)' },
                    { id: 'talukas', label: '📍 તાલુકા મેનેજમેન્ટ (Taluka Master)' },
                    { id: 'areas', label: '🏘️ વિસ્તાર મેનેજમેન્ટ (Area / TP Master)' },
                    { id: 'local_bodies', label: '🏛️ નગરપાલિકા / કોર્પોરેશન / TP સ્કીમ' },
                    { id: 'duplicates', label: '🔍 ડુપ્લિકેટ તપાસ (Duplicates)' },
                    { id: 'merge_move_preview', label: '🔀 મર્જ / મૂવ પૂર્વાવલોકન (Merge / Move Preview)' },
                    { id: 'bulk_remap', label: '🔄 એકસાથે સુધારો (Bulk Remapping)' },
                    { id: 'csv', label: '📄 CSV આયાત/નિકાસ (Import / Export)' },
                ].map(t => (
                    <button
                        key={t.id}
                        type="button"
                        onClick={() => setSection(t.id)}
                        className={`px-3.5 py-2 rounded-xl text-xs font-black transition cursor-pointer ${
                            section === t.id ? 'bg-blue-900 text-white shadow-xs' : 'bg-white text-slate-700 hover:bg-slate-50'
                        }`}
                    >
                        {t.label}
                    </button>
                ))}
                <div className="ml-auto flex items-center gap-2">
                    <select value={deletedFilter} onChange={e => setDeletedFilter(e.target.value)} className="bg-white border border-slate-300 rounded-xl px-3 py-1.5 text-xs font-black text-slate-700">
                        <option value="ACTIVE_ONLY">🟢 માત્ર સક્રિય (Active Only)</option>
                        <option value="DELETED_ONLY">🗑️ ડિલીટ કરેલા (Deleted Only)</option>
                        <option value="ALL">📋 તમામ (Active + Deleted)</option>
                    </select>
                </div>
            </div>

            {bannerMsg && <div className="p-3.5 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold rounded-2xl">✅ {bannerMsg}</div>}
            {errorMsg && <div className="p-3.5 bg-rose-50 border border-rose-200 text-rose-800 text-xs font-bold rounded-2xl">⚠️ {errorMsg}</div>}

            {/* 1. DISTRICT MASTER */}
            {section === 'districts' && (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                    <form onSubmit={handleSaveDistrict} className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-3 h-fit">
                        <h3 className="text-sm font-black text-slate-800">
                            {distForm.id ? `જિલ્લો સુધારો (#${distForm.id})` : 'નવો જિલ્લો ઉમેરો'}
                        </h3>
                        <input type="text" placeholder="ગુજરાતી નામ (દા.ત. બોટાદ)" value={distForm.name_gu} onChange={e => setDistForm(p => ({ ...p, name_gu: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required />
                        <input type="text" placeholder="English Name (e.g. Botad)" value={distForm.name_en} onChange={e => setDistForm(p => ({ ...p, name_en: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required />
                        <input type="text" placeholder="District Code (e.g. GJ-33)" value={distForm.code} onChange={e => setDistForm(p => ({ ...p, code: e.target.value.toUpperCase() }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold font-mono" required />
                        <div className="flex gap-2">
                            <button type="submit" disabled={isSavingDist} className="flex-1 bg-blue-900 text-white py-2 rounded-xl text-xs font-black cursor-pointer">{distForm.id ? 'અપડેટ કરો' : '+ ઉમેરો'}</button>
                            {distForm.id && <button type="button" onClick={() => setDistForm({ id: null, name_gu: '', name_en: '', code: '', is_active: true })} className="px-3 bg-slate-200 text-slate-700 rounded-xl text-xs font-bold cursor-pointer">રદ</button>}
                        </div>
                    </form>

                    <div className="lg:col-span-2 bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                        <div className="p-4 border-b border-slate-100 flex items-center justify-between gap-3">
                            <span className="text-xs font-black text-slate-800">કુલ જિલ્લા: {districts.length}</span>
                            <input type="text" value={distSearch} onChange={e => setDistSearch(e.target.value)} placeholder="જિલ્લો અથવા કોડ શોધો..." className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold w-60" />
                        </div>
                        <div className="overflow-x-auto max-h-[500px]">
                            <table className="w-full text-left text-xs">
                                <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0">
                                    <tr><th className="p-3">ID</th><th className="p-3">કોડ</th><th className="p-3">નામ (GU / EN)</th><th className="p-3">તાલુકા / ગામો</th><th className="p-3">સ્થિતિ</th><th className="p-3 text-right">ક્રિયા</th></tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                    {districts.map(d => (
                                        <tr key={d.id} className="hover:bg-slate-50">
                                            <td className="p-3 font-mono text-slate-400">#{d.id}</td>
                                            <td className="p-3 font-mono font-bold text-blue-900">{d.code}</td>
                                            <td className="p-3 font-bold">{d.name_gu} <span className="text-slate-400 font-normal">({d.name_en})</span></td>
                                            <td className="p-3 font-bold">{d.taluka_count} તાલુકા • {d.village_count} વિસ્તારો</td>
                                            <td className="p-3"><span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${d.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{d.is_active ? 'સક્રિય' : 'નિષ્ક્રિય'}</span></td>
                                            <td className="p-3 text-right space-x-1 whitespace-nowrap">
                                                <button type="button" onClick={() => setDistForm({ id: d.id, name_gu: d.name_gu, name_en: d.name_en, code: d.code, is_active: d.is_active })} className="px-2 py-1 bg-blue-50 text-blue-700 rounded-lg text-[11px] font-bold cursor-pointer">✏️</button>
                                                <button type="button" onClick={() => handleToggleDistrict(d)} className="px-2 py-1 bg-slate-100 text-slate-700 rounded-lg text-[11px] font-bold cursor-pointer">{d.is_active ? 'નિષ્ક્રિય' : 'સક્રિય'}</button>
                                                {d.is_deleted ? (
                                                    <button type="button" onClick={() => openRestoreModal('DISTRICT', d)} className="px-2 py-1 bg-emerald-50 text-emerald-700 rounded-lg text-[10px] font-black cursor-pointer">♻️ Restore</button>
                                                ) : (
                                                    <button type="button" onClick={() => openSoftDeleteModal('DISTRICT', d)} className="px-2 py-1 bg-rose-50 text-rose-700 rounded-lg text-[10px] font-bold cursor-pointer">🗑️</button>
                                                )}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            )}

            {/* 1B. AVAILABILITY MATRIX */}
            {section === 'availability' && (
                <div className="bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                    <div className="p-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <h3 className="text-sm font-black text-slate-800">📊 જિલ્લાવાર જંત્રી ઉપલબ્ધતા મેટ્રિક્સ (District-wise Availability Matrix)</h3>
                            <p className="text-[11px] text-slate-500">દરેક જિલ્લા માટે ગ્રામ્ય, નગરપાલિકા અને મહાનગરપાલિકા જંત્રી સ્વતંત્ર રીતે ચાલુ/બંધ કરો.</p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                            <select value={availCatFilter} onChange={e => setAvailCatFilter(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                <option value="ALL">તમામ કેટેગરી</option>
                                <option value="RURAL_AGRI">Rural Agriculture</option>
                                <option value="RURAL_NA">Rural Non-Agriculture</option>
                                <option value="NAGARPALIKA_COMBINED">Nagarpalika Combined</option>
                                <option value="NAGARPALIKA_NA">Nagarpalika Non-Agri</option>
                                <option value="CORPORATION_URBAN">Corporation / Authority</option>
                            </select>
                            <input type="text" value={availSearch} onChange={e => setAvailSearch(e.target.value)} placeholder="જિલ્લો / કોડ શોધો..." className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold w-48" />
                        </div>
                    </div>

                    <div className="overflow-x-auto max-h-[560px]">
                        <table className="w-full text-left text-xs">
                            <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0 border-b border-slate-200">
                                <tr>
                                    <th className="p-3">જિલ્લો (District)</th>
                                    <th className="p-3">ગ્રામ્ય ખેતી</th>
                                    <th className="p-3">ગ્રામ્ય બિનખેતી</th>
                                    <th className="p-3">નગરપાલિકા સંયુક્ત</th>
                                    <th className="p-3">નગરપાલિકા બિનખેતી</th>
                                    <th className="p-3">મહાનગરપાલિકા / સત્તામંડળ</th>
                                    <th className="p-3 text-right">દસ્તાવેજ / પ્રકાશિત</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                                {isLoadingAvail ? (
                                    <tr><td colSpan={7} className="p-8 text-center text-slate-400 font-bold">લોડ થઈ રહ્યું છે...</td></tr>
                                ) : availMatrix.map(row => (
                                    <tr key={row.district_id} className="hover:bg-slate-50">
                                        <td className="p-3">
                                            <div className="font-black text-slate-900">{row.name_gu}</div>
                                            <div className="text-[10px] text-slate-500 font-mono">#{row.district_id} • {row.code} • {row.name_en}</div>
                                        </td>
                                        {['RURAL_AGRI', 'RURAL_NA', 'NAGARPALIKA_COMBINED', 'NAGARPALIKA_NA', 'CORPORATION_URBAN'].map(k => {
                                            const c = row.categories[k];
                                            return (
                                                <td key={k} className="p-3 align-top">
                                                    <div className="space-y-1">
                                                        <button
                                                            type="button"
                                                            onClick={() => handleToggleAvailability(row.district_id, k, c.is_enabled)}
                                                            className={`px-2 py-0.5 rounded-full text-[10px] font-black cursor-pointer transition ${c.is_enabled ? 'bg-emerald-100 text-emerald-800 hover:bg-emerald-200' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'}`}
                                                        >
                                                            {c.is_enabled ? '✓ Enabled' : '✕ Disabled'}
                                                        </button>
                                                        <div className="text-[10px]">
                                                            {c.pdf_uploaded ? (
                                                                <span className="text-blue-800 font-bold" title={c.file_name}>📄 PDF ({c.scan_status})</span>
                                                            ) : (
                                                                <span className="text-slate-400">No PDF</span>
                                                            )}
                                                        </div>
                                                        {c.mapping_count > 0 && (
                                                            <div className="text-[9px] text-slate-500 font-mono">
                                                                M:{c.mapping_count} / A:{c.approved_count} / P:{c.published_count}
                                                            </div>
                                                        )}
                                                    </div>
                                                </td>
                                            );
                                        })}
                                        <td className="p-3 text-right font-bold">
                                            <div>{row.uploaded_documents} PDFs</div>
                                            <div className="text-[10px] text-emerald-700">{row.published_mappings} Published</div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* 1C. PDF-FIRST EXTRACTION PREVIEW (STAGING) */}
            {section === 'staging' && (
                <div className="bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                    <div className="p-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <h3 className="text-sm font-black text-slate-800">📥 PDF નિષ્કર્ષણ પૂર્વાવલોકન (PDF-First Master Staging)</h3>
                            <p className="text-[11px] text-slate-500">PDF સ્કેનમાંથી મળેલા નવા/અલિયાસ તાલુકા, ગામ, નગરપાલિકા અને TP સ્કીમ મંજૂરી પછી જ માસ્ટરમાં ઉમેરાશે.</p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                            <select value={stagingStatusFilter} onChange={e => setStagingStatusFilter(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                <option value="PENDING">Pending Review</option>
                                <option value="APPROVED">Approved</option>
                                <option value="REJECTED">Rejected</option>
                                <option value="MANUAL_REVIEW">Manual Review</option>
                                <option value="ALL">તમામ સ્થિતિ</option>
                            </select>
                            <select value={stagingEntityFilter} onChange={e => setStagingEntityFilter(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                <option value="ALL">તમામ પ્રકાર</option>
                                <option value="DISTRICT">District</option>
                                <option value="TALUKA">Taluka</option>
                                <option value="VILLAGE">Village / Area</option>
                                <option value="LOCAL_BODY">Local Body</option>
                                <option value="TP_SCHEME">TP Scheme</option>
                            </select>
                            <input type="text" value={stagingSearch} onChange={e => setStagingSearch(e.target.value)} placeholder="નામ શોધો..." className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold w-44" />
                        </div>
                    </div>

                    {editingStaging && (
                        <div className="p-4 bg-blue-50 border-b border-blue-200 flex flex-wrap items-end gap-3">
                            <div>
                                <label className="text-[10px] font-bold text-blue-900 block mb-1">Gujarati Name</label>
                                <input type="text" value={editingStaging.raw_name_gu} onChange={e => setEditingStaging({ ...editingStaging, raw_name_gu: e.target.value })} className="bg-white border border-blue-200 rounded-xl px-3 py-1.5 text-xs font-bold" />
                            </div>
                            <div>
                                <label className="text-[10px] font-bold text-blue-900 block mb-1">English Name</label>
                                <input type="text" value={editingStaging.raw_name_en} onChange={e => setEditingStaging({ ...editingStaging, raw_name_en: e.target.value })} className="bg-white border border-blue-200 rounded-xl px-3 py-1.5 text-xs font-bold" />
                            </div>
                            <div>
                                <label className="text-[10px] font-bold text-blue-900 block mb-1">Match Existing Master ID (Optional)</label>
                                <input type="number" value={editingStaging.matched_master_id || ''} onChange={e => setEditingStaging({ ...editingStaging, matched_master_id: e.target.value ? parseInt(e.target.value) : null })} className="bg-white border border-blue-200 rounded-xl px-3 py-1.5 text-xs font-bold w-40" />
                            </div>
                            <button type="button" onClick={() => handleStagingAction(editingStaging.id, 'edit', { raw_name_gu: editingStaging.raw_name_gu, raw_name_en: editingStaging.raw_name_en, matched_master_id: editingStaging.matched_master_id })} className="px-4 py-2 bg-blue-900 text-white rounded-xl text-xs font-black cursor-pointer">Save Edit</button>
                            <button type="button" onClick={() => setEditingStaging(null)} className="px-3 py-2 bg-white border border-slate-200 text-slate-600 rounded-xl text-xs font-bold cursor-pointer">Cancel</button>
                        </div>
                    )}

                    <div className="overflow-x-auto max-h-[540px]">
                        <table className="w-full text-left text-xs">
                            <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0 border-b border-slate-200">
                                <tr>
                                    <th className="p-3">PDF / જિલ્લો / તાલુકો</th>
                                    <th className="p-3">પ્રકાર & નામ (GU/EN)</th>
                                    <th className="p-3">Local Body / TP Scheme</th>
                                    <th className="p-3">પાના & વિશ્વાસ</th>
                                    <th className="p-3">મેચ / ચેતવણી</th>
                                    <th className="p-3 text-right">એડમિન એક્શન</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                                {isLoadingStaging ? (
                                    <tr><td colSpan={6} className="p-8 text-center text-slate-400 font-bold">લોડ થઈ રહ્યું છે...</td></tr>
                                ) : stagingRows.length === 0 ? (
                                    <tr><td colSpan={6} className="p-8 text-center text-slate-400 font-bold">હાલ કોઈ સ્ટેજિંગ રેકોર્ડ નથી.</td></tr>
                                ) : stagingRows.map(s => (
                                    <tr key={s.id} className="hover:bg-slate-50">
                                        <td className="p-3">
                                            <div className="font-bold text-slate-800">{s.pdf_filename}</div>
                                            <div className="text-[10px] text-slate-500">{s.original_district || '—'} • {s.original_taluka || '—'}</div>
                                        </td>
                                        <td className="p-3">
                                            <span className="px-2 py-0.5 bg-blue-50 text-blue-900 rounded-full text-[10px] font-black">{s.entity_type}</span>
                                            <div className="font-black text-slate-900 mt-1">{s.raw_name_gu}</div>
                                            <div className="text-[10px] text-slate-500">{s.raw_name_en}</div>
                                        </td>
                                        <td className="p-3 text-[11px] text-slate-600">
                                            {s.local_body && <div>LB: {s.local_body}</div>}
                                            {s.tp_scheme && <div className="text-purple-800">TP: {s.tp_scheme}</div>}
                                            {!s.local_body && !s.tp_scheme && '—'}
                                        </td>
                                        <td className="p-3 text-[11px]">
                                            <div>{s.page_start ? `p.${s.page_start}-${s.page_end}` : '—'}</div>
                                            <span className="text-[10px] font-bold text-slate-500">{s.confidence_score}</span>
                                        </td>
                                        <td className="p-3">
                                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${
                                                s.match_type === 'NEW' ? 'bg-amber-100 text-amber-800' :
                                                s.match_type === 'DUPLICATE' || s.match_type === 'CONFLICT' ? 'bg-rose-100 text-rose-800' :
                                                'bg-emerald-100 text-emerald-800'
                                            }`}>{s.match_type}</span>
                                            {s.matched_master_name && <div className="text-[10px] text-slate-600 mt-1">Match: #{s.matched_master_id} {s.matched_master_name}</div>}
                                        </td>
                                        <td className="p-3 text-right space-x-1 whitespace-nowrap">
                                            <button type="button" disabled={stagingActionBusy} onClick={() => setEditingStaging(s)} className="px-2 py-1 bg-slate-100 text-slate-700 rounded-lg text-[10px] font-bold cursor-pointer disabled:opacity-50">✏️</button>
                                            <button type="button" disabled={stagingActionBusy} onClick={() => handleStagingAction(s.id, 'approve', null, s)} className="px-2 py-1 bg-emerald-100 text-emerald-800 rounded-lg text-[10px] font-black cursor-pointer disabled:opacity-50">✓ Approve</button>
                                            <button type="button" disabled={stagingActionBusy} onClick={() => handleStagingAction(s.id, 'reject', null, s)} className="px-2 py-1 bg-rose-100 text-rose-800 rounded-lg text-[10px] font-black cursor-pointer disabled:opacity-50">✕ Reject</button>
                                            <button type="button" disabled={stagingActionBusy} onClick={() => handleStagingAction(s.id, 'manual-review', null, s)} className="px-2 py-1 bg-amber-100 text-amber-800 rounded-lg text-[10px] font-bold cursor-pointer disabled:opacity-50">⚑ Review</button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* 2. TALUKA MASTER (PDF Extracted + Manually Added + Existing Master) */}
            {section === 'talukas' && (
                <div className="space-y-4">
                    {/* Source summary strip */}
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="px-3 py-1.5 rounded-xl bg-slate-100 text-slate-800 font-black">
                            કુલ તાલુકા રેકોર્ડ: {talukas.length}
                        </span>
                        <span className="px-3 py-1.5 rounded-xl bg-purple-100 text-purple-900 font-black">
                            PDF Extracted: {talukas.filter(t => t.source_type === 'PDF_EXTRACTED').length}
                        </span>
                        <span className="px-3 py-1.5 rounded-xl bg-amber-100 text-amber-900 font-black">
                            Pending Mapping: {talukas.filter(t => t.source_type === 'PDF_EXTRACTED' && t.mapping_status === 'PENDING_MAPPING').length}
                        </span>
                        <span className="px-3 py-1.5 rounded-xl bg-emerald-100 text-emerald-900 font-black">
                            Manually Added: {talukas.filter(t => t.source_type === 'MANUALLY_ADDED').length}
                        </span>
                        <span className="px-3 py-1.5 rounded-xl bg-blue-50 text-blue-900 font-black">
                            Existing Master: {talukas.filter(t => t.source_type === 'EXISTING_MASTER').length}
                        </span>
                    </div>

                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                        <form onSubmit={handleSaveTaluka} className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-3 h-fit">
                            <h3 className="text-sm font-black text-slate-800">{talForm.id ? `તાલુકો સુધારો (#${talForm.id})` : 'નવો તાલુકો ઉમેરો (Manually Added)'}</h3>
                            <select value={talForm.district_id} onChange={e => setTalForm(p => ({ ...p, district_id: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required>
                                <option value="">-- જિલ્લો પસંદ કરો --</option>
                                {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                            </select>
                            <input type="text" placeholder="ગુજરાતી નામ (દા.ત. બરવાળા)" value={talForm.name_gu} onChange={e => setTalForm(p => ({ ...p, name_gu: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required />
                            <input type="text" placeholder="English Name (e.g. Barwala)" value={talForm.name_en} onChange={e => setTalForm(p => ({ ...p, name_en: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <input type="text" placeholder="જૂના નામો / Aliases (દા.ત. BARWALA)" value={talForm.aliases} onChange={e => setTalForm(p => ({ ...p, aliases: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <div className="flex gap-2">
                                <button type="submit" disabled={isSavingTal} className="flex-1 bg-blue-900 text-white py-2 rounded-xl text-xs font-black cursor-pointer">{talForm.id ? 'અપડેટ કરો' : '+ ઉમેરો'}</button>
                                {talForm.id && <button type="button" onClick={() => setTalForm({ id: null, district_id: '', name_gu: '', name_en: '', aliases: '', is_active: true })} className="px-3 bg-slate-200 text-slate-700 rounded-xl text-xs font-bold cursor-pointer">રદ</button>}
                            </div>
                        </form>

                        <div className="lg:col-span-2 bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                            <div className="p-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap items-center gap-2">
                                    <select aria-label="Taluka District Filter" value={talFilterDistId} onChange={e => setTalFilterDistId(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                        <option value="">-- તમામ જિલ્લા --</option>
                                        {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                                    </select>
                                    <select aria-label="Taluka Source Filter" value={talSourceFilter} onChange={e => setTalSourceFilter(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                        <option value="ALL">તમામ સ્રોત (PDF + Manual + Master)</option>
                                        <option value="PDF_EXTRACTED">PDF Extracted (PDF માંથી મળેલ)</option>
                                        <option value="PENDING_MAPPING">Pending Mapping (બાકી મેપિંગ)</option>
                                        <option value="MANUALLY_ADDED">Manually Added (મેન્યુઅલ ઉમેરેલ)</option>
                                        <option value="EXISTING_MASTER">Existing Master (મૂળ માસ્ટર)</option>
                                    </select>
                                </div>
                                <input type="text" value={talSearch} onChange={e => setTalSearch(e.target.value)} placeholder="ગુજરાતી / English નામ શોધો..." className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold w-60" />
                            </div>
                            <div className="overflow-x-auto max-h-[540px]">
                                <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0 border-b border-slate-200">
                                        <tr>
                                            <th className="p-3">ID / સ્રોત</th>
                                            <th className="p-3">તાલુકો (ગુજરાતી / English)</th>
                                            <th className="p-3">જિલ્લો</th>
                                            <th className="p-3">ગામો / મેપિંગ્સ</th>
                                            <th className="p-3">સ્થિતિ</th>
                                            <th className="p-3 text-right">ક્રિયા</th>
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100">
                                        {talukas.length === 0 ? (
                                            <tr><td colSpan={6} className="p-8 text-center text-slate-400 font-bold">પસંદ કરેલ ફિલ્ટર માટે કોઈ તાલુકા રેકોર્ડ મળ્યો નથી.</td></tr>
                                        ) : talukas.map(t => {
                                            const isPdf = t.source_type === 'PDF_EXTRACTED';
                                            return (
                                                <tr key={t.row_key || `tal-${t.id}`} className={`hover:bg-slate-50 ${isPdf && t.mapping_status === 'PENDING_MAPPING' ? 'bg-amber-50/40' : ''}`}>
                                                    <td className="p-3 align-top space-y-1">
                                                        <div className="font-mono text-[11px] text-slate-400">
                                                            {isPdf ? (t.document_id ? `DOC #${t.document_id}` : 'PDF') : `#${t.id}`}
                                                        </div>
                                                        <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-black whitespace-nowrap ${
                                                            t.source_type === 'PDF_EXTRACTED'
                                                                ? 'bg-purple-100 text-purple-800'
                                                                : t.source_type === 'MANUALLY_ADDED'
                                                                    ? 'bg-emerald-100 text-emerald-800'
                                                                    : 'bg-slate-100 text-slate-700'
                                                        }`}>
                                                            {t.source_label || 'Existing Master'}
                                                        </span>
                                                    </td>
                                                    <td className="p-3 align-top">
                                                        <div className="font-black text-slate-900">{t.name_gu}</div>
                                                        <div className="text-[11px] text-slate-500 font-bold">{t.name_en || t.name_gu}</div>
                                                        {isPdf && t.raw_taluka_name && (
                                                            <div className="text-[10px] text-purple-700 font-bold mt-0.5">Raw PDF: {t.raw_taluka_name}</div>
                                                        )}
                                                        {t.aliases && <div className="text-[10px] text-amber-700 mt-0.5">Aliases: {t.aliases}</div>}
                                                    </td>
                                                    <td className="p-3 align-top font-bold text-blue-900">
                                                        <div>{t.district_name_gu}</div>
                                                        {t.district_name_en && t.district_name_en !== t.district_name_gu && (
                                                            <div className="text-[10px] text-slate-400 font-normal">{t.district_name_en}</div>
                                                        )}
                                                    </td>
                                                    <td className="p-3 align-top font-bold whitespace-nowrap">
                                                        <div>{t.village_count} ગામો/વિસ્તારો</div>
                                                        <div className="text-[11px] text-slate-500">{t.mapping_count} મેપિંગ્સ</div>
                                                    </td>
                                                    <td className="p-3 align-top">
                                                        {isPdf ? (
                                                            t.mapping_status === 'MAPPED' ? (
                                                                <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-black bg-blue-100 text-blue-800">
                                                                    ✓ Mapped → {t.matched_master_name}
                                                                </span>
                                                            ) : (
                                                                <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-black bg-amber-100 text-amber-800">
                                                                    ⏳ Pending Mapping
                                                                </span>
                                                            )
                                                        ) : (
                                                            <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-black ${t.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>
                                                                {t.is_active ? 'સક્રિય Master' : 'નિષ્ક્રિય'}
                                                            </span>
                                                        )}
                                                    </td>
                                                    <td className="p-3 align-top text-right space-x-1 whitespace-nowrap">
                                                        {isPdf ? (
                                                            <button
                                                                type="button"
                                                                onClick={() => openPdfMapModal(t)}
                                                                className="px-2.5 py-1 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-[11px] font-black cursor-pointer"
                                                            >
                                                                🔗 {t.mapping_status === 'MAPPED' ? 'મેપ સુધારો' : 'માસ્ટરમાં મેપ કરો'}
                                                            </button>
                                                        ) : (
                                                            <>
                                                                <button type="button" onClick={() => setTalForm({ id: t.id, district_id: t.district_id.toString(), name_gu: t.name_gu, name_en: t.name_en, aliases: t.aliases, is_active: t.is_active })} className="px-2 py-1 bg-blue-50 text-blue-700 rounded-lg text-[11px] font-bold cursor-pointer">✏️</button>
                                                                {t.is_deleted ? (
                                                                    <button type="button" onClick={() => openRestoreModal('TALUKA', t)} className="px-2 py-1 bg-emerald-50 text-emerald-700 rounded-lg text-[10px] font-black cursor-pointer">♻️ Restore</button>
                                                                ) : (
                                                                    <button type="button" onClick={() => openSoftDeleteModal('TALUKA', t)} className="px-2 py-1 bg-rose-50 text-rose-700 rounded-lg text-[10px] font-bold cursor-pointer">🗑️</button>
                                                                )}
                                                            </>
                                                        )}
                                                    </td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>

                    {/* Explicit PDF Taluka -> Master Taluka Mapping Modal */}
                    {pdfMapTarget && (
                        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
                            <form onSubmit={handleConfirmPdfTalukaMap} className="bg-white rounded-[24px] border border-slate-200 max-w-lg w-full p-6 space-y-4 shadow-2xl">
                                <div className="flex items-start justify-between">
                                    <div>
                                        <span className="px-2.5 py-0.5 bg-purple-100 text-purple-800 rounded-full text-[10px] font-black">PDF Extracted → Master Taluka</span>
                                        <h4 className="text-sm font-black text-slate-900 mt-1">PDF તાલુકાને વર્તમાન માસ્ટર તાલુકા સાથે મેપ કરો</h4>
                                    </div>
                                    <button type="button" onClick={() => setPdfMapTarget(null)} className="text-slate-400 hover:text-slate-700 text-sm font-black cursor-pointer">✕</button>
                                </div>

                                <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs space-y-1">
                                    <div><span className="font-bold text-slate-500">Raw PDF Taluka (અપરિવર્તનીય):</span> <span className="font-black text-purple-900">{pdfMapTarget.raw_taluka_name || pdfMapTarget.name_gu}</span></div>
                                    <div><span className="font-bold text-slate-500">PDF દસ્તાવેજ:</span> <span className="font-bold text-slate-700">{pdfMapTarget.document_title || `#${pdfMapTarget.document_id}`}</span> • <span>{pdfMapTarget.mapping_count} રેકોર્ડ ({pdfMapTarget.village_count} ગામો)</span></div>
                                </div>

                                <div className="space-y-2">
                                    <label className="text-xs font-bold text-slate-700 block">જિલ્લો પસંદ કરો (Parent District)</label>
                                    <select value={pdfMapDistrictId} onChange={e => { setPdfMapDistrictId(e.target.value); setPdfMapMasterTalukaId(''); }} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold">
                                        <option value="">-- તમામ જિલ્લા --</option>
                                        {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                                    </select>
                                </div>

                                <div className="flex items-center gap-2 text-xs">
                                    <input id="pdf-map-create-toggle" type="checkbox" checked={pdfMapCreateNew} onChange={e => setPdfMapCreateNew(e.target.checked)} />
                                    <label htmlFor="pdf-map-create-toggle" className="font-bold text-slate-700 cursor-pointer">જો યાદીમાં ન હોય તો નવો માસ્ટર તાલુકો બનાવીને મેપ કરો (ડુપ્લિકેટ વિના)</label>
                                </div>

                                {!pdfMapCreateNew ? (
                                    <div className="space-y-1">
                                        <label className="text-xs font-bold text-slate-700 block">વર્તમાન માસ્ટર તાલુકો પસંદ કરો *</label>
                                        <select value={pdfMapMasterTalukaId} onChange={e => setPdfMapMasterTalukaId(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required>
                                            <option value="">-- માસ્ટર તાલુકો પસંદ કરો --</option>
                                            {pdfMapOptions.map(opt => (
                                                <option key={opt.id} value={opt.id}>{opt.name_gu} ({opt.name_en}) — {opt.district_name_gu}</option>
                                            ))}
                                        </select>
                                    </div>
                                ) : (
                                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                        <input type="text" value={pdfMapNewGu} onChange={e => setPdfMapNewGu(e.target.value)} placeholder="નવો ગુજરાતી તાલુકો" className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required />
                                        <input type="text" value={pdfMapNewEn} onChange={e => setPdfMapNewEn(e.target.value)} placeholder="English Name" className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                                    </div>
                                )}

                                <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-2.5 font-bold">
                                    સુરક્ષા નોંધ: મેપિંગ કરવાથી મૂળ PDF તાલુકા નામ, પાના રેન્જ, મંજૂરી સ્થિતિ કે પ્રકાશન સ્થિતિ આપમેળે બદલાશે નહીં.
                                </p>

                                <div className="flex justify-end gap-2 pt-2">
                                    <button type="button" onClick={() => setPdfMapTarget(null)} className="px-4 py-2 bg-slate-100 text-slate-700 rounded-xl text-xs font-bold cursor-pointer">રદ કરો</button>
                                    <button type="submit" disabled={isMappingPdfTal} className="px-4 py-2 bg-purple-700 hover:bg-purple-800 text-white rounded-xl text-xs font-black cursor-pointer disabled:opacity-50">
                                        {isMappingPdfTal ? 'મેપ થઈ રહ્યું છે...' : '✓ મેપિંગ કન્ફર્મ કરો'}
                                    </button>
                                </div>
                            </form>
                        </div>
                    )}
                </div>
            )}

            {/* 2B. LOCAL BODIES & TP SCHEMES MASTER */}
            {section === 'local_bodies' && (
                <div className="space-y-6">
                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                        <form onSubmit={handleSaveLocalBody} className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-3 h-fit">
                            <h3 className="text-sm font-black text-slate-800">{lbForm.id ? `સંસ્થા સુધારો (#${lbForm.id})` : 'નવી નગરપાલિકા / કોર્પોરેશન / સત્તામંડળ ઉમેરો'}</h3>
                            <select value={lbForm.district_id} onChange={e => setLbForm(p => ({ ...p, district_id: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required>
                                <option value="">-- જિલ્લો પસંદ કરો --</option>
                                {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                            </select>
                            <select value={lbForm.body_type} onChange={e => setLbForm(p => ({ ...p, body_type: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold">
                                <option value="NAGARPALIKA">નગરપાલિકા (Nagarpalika)</option>
                                <option value="CORPORATION">મહાનગરપાલિકા (Corporation)</option>
                                <option value="AUTHORITY">વિકાસ સત્તામંડળ (Authority / AUDA)</option>
                            </select>
                            <input type="text" placeholder="ગુજરાતી નામ" value={lbForm.name_gu} onChange={e => setLbForm(p => ({ ...p, name_gu: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required />
                            <input type="text" placeholder="English Name" value={lbForm.name_en} onChange={e => setLbForm(p => ({ ...p, name_en: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <input type="text" placeholder="Aliases (comma-separated)" value={lbForm.aliases} onChange={e => setLbForm(p => ({ ...p, aliases: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <div className="flex gap-2">
                                <button type="submit" disabled={isSavingLb} className="flex-1 bg-blue-900 text-white py-2 rounded-xl text-xs font-black cursor-pointer">{lbForm.id ? 'અપડેટ કરો' : '+ ઉમેરો'}</button>
                                {lbForm.id && <button type="button" onClick={() => setLbForm({ id: null, district_id: '', name_gu: '', name_en: '', body_type: 'NAGARPALIKA', aliases: '', is_active: true })} className="px-3 bg-slate-200 text-slate-700 rounded-xl text-xs font-bold cursor-pointer">રદ</button>}
                            </div>
                        </form>

                        <div className="lg:col-span-2 bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                            <div className="p-4 border-b border-slate-100 flex flex-wrap items-center gap-2">
                                <select value={lbFilterDistId} onChange={e => setLbFilterDistId(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                    <option value="">-- તમામ જિલ્લા --</option>
                                    {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                                </select>
                                <select value={lbFilterType} onChange={e => setLbFilterType(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                    <option value="ALL">તમામ પ્રકાર</option>
                                    <option value="NAGARPALIKA">Nagarpalika</option>
                                    <option value="CORPORATION">Corporation</option>
                                    <option value="AUTHORITY">Authority</option>
                                </select>
                                <input type="text" value={lbSearch} onChange={e => setLbSearch(e.target.value)} placeholder="સંસ્થા / Alias શોધો..." className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold flex-1 min-w-[180px]" />
                            </div>
                            <div className="overflow-x-auto max-h-[340px]">
                                <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0">
                                        <tr><th className="p-3">ID</th><th className="p-3">સંસ્થા</th><th className="p-3">જિલ્લો & પ્રકાર</th><th className="p-3">સ્થિતિ</th><th className="p-3 text-right">ક્રિયા</th></tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100">
                                        {localBodies.length === 0 ? (
                                            <tr><td colSpan={5} className="p-6 text-center text-slate-400 font-bold">કોઈ સ્થાનિક સંસ્થા રેકોર્ડ નથી.</td></tr>
                                        ) : localBodies.map(lb => (
                                            <tr key={lb.id} className="hover:bg-slate-50">
                                                <td className="p-3 font-mono text-slate-400">#{lb.id}</td>
                                                <td className="p-3 font-bold">{lb.name_gu} <span className="text-slate-400 font-normal">({lb.name_en})</span>{lb.aliases && <div className="text-[10px] text-amber-700">Aliases: {lb.aliases}</div>}</td>
                                                <td className="p-3 font-bold">{lb.district_name_gu} • <span className="px-2 py-0.5 bg-purple-50 text-purple-800 rounded-full text-[10px]">{lb.body_type}</span></td>
                                                <td className="p-3"><span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${lb.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{lb.is_active ? 'સક્રિય' : 'નિષ્ક્રિય'}</span></td>
                                                <td className="p-3 text-right space-x-1 whitespace-nowrap">
                                                    <button type="button" onClick={() => setDetailRecord({ title: 'Local Body Details', data: lb })} className="px-2 py-1 bg-slate-100 text-slate-700 rounded-lg text-[10px] font-bold cursor-pointer">👁️</button>
                                                    <button type="button" onClick={() => setLbForm({ id: lb.id, district_id: lb.district_id.toString(), name_gu: lb.name_gu, name_en: lb.name_en, body_type: lb.body_type, aliases: lb.aliases, is_active: lb.is_active })} className="px-2 py-1 bg-blue-50 text-blue-700 rounded-lg text-[10px] font-bold cursor-pointer">✏️</button>
                                                    {lb.is_deleted ? (
                                                        <button type="button" onClick={() => openRestoreModal('LOCAL_BODY', lb)} className="px-2 py-1 bg-emerald-50 text-emerald-700 rounded-lg text-[10px] font-black cursor-pointer">♻️ Restore</button>
                                                    ) : (
                                                        <button type="button" onClick={() => openSoftDeleteModal('LOCAL_BODY', lb)} className="px-2 py-1 bg-rose-50 text-rose-700 rounded-lg text-[10px] font-bold cursor-pointer">🗑️</button>
                                                    )}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>

                    {/* TP Scheme Master */}
                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                        <form onSubmit={handleSaveTpScheme} className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-3 h-fit">
                            <h3 className="text-sm font-black text-slate-800">{tpForm.id ? `TP સ્કીમ સુધારો (#${tpForm.id})` : 'નવી TP સ્કીમ ઉમેરો'}</h3>
                            <select value={tpForm.district_id} onChange={e => setTpForm(p => ({ ...p, district_id: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required>
                                <option value="">-- જિલ્લો પસંદ કરો --</option>
                                {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                            </select>
                            <input type="text" placeholder="TP સ્કીમ નંબર (દા.ત. 21)" value={tpForm.scheme_number} onChange={e => setTpForm(p => ({ ...p, scheme_number: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <input type="text" placeholder="ગુજરાતી નામ" value={tpForm.name_gu} onChange={e => setTpForm(p => ({ ...p, name_gu: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required />
                            <input type="text" placeholder="English Name (e.g. AMBAWADI FINAL T.P.S. NO 21)" value={tpForm.name_en} onChange={e => setTpForm(p => ({ ...p, name_en: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <input type="text" placeholder="Aliases" value={tpForm.aliases} onChange={e => setTpForm(p => ({ ...p, aliases: e.target.value }))} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <div className="flex gap-2">
                                <button type="submit" disabled={isSavingTp} className="flex-1 bg-blue-900 text-white py-2 rounded-xl text-xs font-black cursor-pointer">{tpForm.id ? 'અપડેટ કરો' : '+ ઉમેરો'}</button>
                                {tpForm.id && <button type="button" onClick={() => setTpForm({ id: null, district_id: '', taluka_id: '', local_body_id: '', scheme_number: '', name_gu: '', name_en: '', aliases: '', is_active: true })} className="px-3 bg-slate-200 text-slate-700 rounded-xl text-xs font-bold cursor-pointer">રદ</button>}
                            </div>
                        </form>

                        <div className="lg:col-span-2 bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                            <div className="p-4 border-b border-slate-100 flex flex-wrap items-center gap-2">
                                <select value={tpFilterDistId} onChange={e => setTpFilterDistId(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                    <option value="">-- તમામ જિલ્લા --</option>
                                    {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                                </select>
                                <input type="text" value={tpSearch} onChange={e => setTpSearch(e.target.value)} placeholder="TP સ્કીમ / નંબર શોધો..." className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold flex-1 min-w-[200px]" />
                            </div>
                            <div className="overflow-x-auto max-h-[340px]">
                                <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0">
                                        <tr><th className="p-3">ID</th><th className="p-3">TP સ્કીમ</th><th className="p-3">નંબર</th><th className="p-3">જિલ્લો</th><th className="p-3 text-right">ક્રિયા</th></tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100">
                                        {tpSchemes.length === 0 ? (
                                            <tr><td colSpan={5} className="p-6 text-center text-slate-400 font-bold">કોઈ TP સ્કીમ રેકોર્ડ નથી.</td></tr>
                                        ) : tpSchemes.map(tp => (
                                            <tr key={tp.id} className="hover:bg-slate-50">
                                                <td className="p-3 font-mono text-slate-400">#{tp.id}</td>
                                                <td className="p-3 font-bold">{tp.name_gu} <span className="text-slate-400 font-normal">({tp.name_en})</span></td>
                                                <td className="p-3 font-mono">{tp.scheme_number || '—'}</td>
                                                <td className="p-3 font-bold">{tp.district_name_gu}</td>
                                                <td className="p-3 text-right space-x-1 whitespace-nowrap">
                                                    <button type="button" onClick={() => setDetailRecord({ title: 'TP Scheme Details', data: tp })} className="px-2 py-1 bg-slate-100 text-slate-700 rounded-lg text-[10px] font-bold cursor-pointer">👁️</button>
                                                    <button type="button" onClick={() => setTpForm({ id: tp.id, district_id: tp.district_id.toString(), taluka_id: tp.taluka_id ? tp.taluka_id.toString() : '', local_body_id: tp.local_body_id ? tp.local_body_id.toString() : '', scheme_number: tp.scheme_number, name_gu: tp.name_gu, name_en: tp.name_en, aliases: tp.aliases, is_active: tp.is_active })} className="px-2 py-1 bg-blue-50 text-blue-700 rounded-lg text-[10px] font-bold cursor-pointer">✏️</button>
                                                    {tp.is_deleted ? (
                                                        <button type="button" onClick={() => openRestoreModal('TP_SCHEME', tp)} className="px-2 py-1 bg-emerald-50 text-emerald-700 rounded-lg text-[10px] font-black cursor-pointer">♻️ Restore</button>
                                                    ) : (
                                                        <button type="button" onClick={() => openSoftDeleteModal('TP_SCHEME', tp)} className="px-2 py-1 bg-rose-50 text-rose-700 rounded-lg text-[10px] font-bold cursor-pointer">🗑️</button>
                                                    )}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>

                    {/* Global View Details Modal/Panel */}
                </div>
            )}

            {/* 3. AREA / LOCALITY / TP SCHEME MASTER */}
            {section === 'areas' && (
                <div className="space-y-4">
                    {showAreaForm && (
                        <form onSubmit={handleSaveArea} className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-3">
                            <div className="flex items-center justify-between">
                                <h3 className="text-sm font-black text-slate-800">{areaForm.id ? `ગામ / વિસ્તાર સુધારો (#${areaForm.id})` : 'નવું ગામ / વિસ્તાર ઉમેરો'}</h3>
                                <button type="button" onClick={() => { setShowAreaForm(false); setAreaForm({ id: null, taluka_id: '', name_gu: '', name_en: '', area_type: 'RURAL', local_body: '', tp_scheme: '', aliases: '', is_active: true }); }} className="text-xs font-bold text-slate-500 cursor-pointer">✕ બંધ કરો</button>
                            </div>
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                                <select value={areaFormDistId} onChange={e => { setAreaFormDistId(e.target.value); setAreaForm(p => ({ ...p, taluka_id: '' })); }} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required>
                                    <option value="">-- જિલ્લો પસંદ કરો * --</option>
                                    {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                                </select>
                                <select value={areaForm.taluka_id} onChange={e => setAreaForm(p => ({ ...p, taluka_id: e.target.value }))} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required>
                                    <option value="">-- તાલુકો પસંદ કરો * --</option>
                                    {areaFormTalukas.map(t => <option key={t.id} value={t.id}>{t.name_gu} ({t.name_en})</option>)}
                                </select>
                                <select value={areaForm.area_type} onChange={e => setAreaForm(p => ({ ...p, area_type: e.target.value }))} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold">
                                    <option value="RURAL">RURAL</option>
                                    <option value="NAGARPALIKA">NAGARPALIKA</option>
                                    <option value="CORPORATION">CORPORATION</option>
                                </select>
                                <input type="text" placeholder="ગુજરાતી નામ *" value={areaForm.name_gu} onChange={e => setAreaForm(p => ({ ...p, name_gu: e.target.value }))} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" required />
                                <input type="text" placeholder="English Name" value={areaForm.name_en} onChange={e => setAreaForm(p => ({ ...p, name_en: e.target.value }))} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                                <input type="text" placeholder="Aliases (comma-separated)" value={areaForm.aliases} onChange={e => setAreaForm(p => ({ ...p, aliases: e.target.value }))} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                                <input type="text" placeholder="Local Body (Optional)" value={areaForm.local_body} onChange={e => setAreaForm(p => ({ ...p, local_body: e.target.value }))} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                                <input type="text" placeholder="TP Scheme (Optional)" value={areaForm.tp_scheme} onChange={e => setAreaForm(p => ({ ...p, tp_scheme: e.target.value }))} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                                <label className="flex items-center gap-2 text-xs font-bold text-slate-700 px-2">
                                    <input type="checkbox" checked={areaForm.is_active} onChange={e => setAreaForm(p => ({ ...p, is_active: e.target.checked }))} />
                                    સક્રિય (Active)
                                </label>
                            </div>
                            <div className="flex justify-end gap-2">
                                <button type="submit" disabled={isSavingArea} className="px-5 py-2 bg-blue-900 text-white rounded-xl text-xs font-black cursor-pointer">{isSavingArea ? 'સેવ થઈ રહ્યું છે...' : (areaForm.id ? 'અપડેટ કરો' : '+ ગામ / વિસ્તાર ઉમેરો')}</button>
                            </div>
                        </form>
                    )}

                    <div className="bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                        <div className="p-4 border-b border-slate-100 flex flex-wrap items-center gap-2">
                            <button type="button" onClick={() => { setAreaForm({ id: null, taluka_id: '', name_gu: '', name_en: '', area_type: 'RURAL', local_body: '', tp_scheme: '', aliases: '', is_active: true }); setAreaFormDistId(areaFilterDistId || ''); setShowAreaForm(true); }} className="px-3.5 py-1.5 bg-blue-900 text-white rounded-xl text-xs font-black cursor-pointer">+ નવું ગામ / વિસ્તાર ઉમેરો</button>
                            <select value={areaFilterDistId} onChange={e => { setAreaFilterDistId(e.target.value); setAreaPage(1); }} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                <option value="">-- તમામ જિલ્લા --</option>
                                {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                            </select>
                            <select value={areaFilterType} onChange={e => { setAreaFilterType(e.target.value); setAreaPage(1); }} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                <option value="ALL">તમામ વિસ્તાર પ્રકાર</option>
                                <option value="RURAL">RURAL</option>
                                <option value="NAGARPALIKA">NAGARPALIKA</option>
                                <option value="CORPORATION">CORPORATION</option>
                            </select>
                            <input type="text" value={areaSearch} onChange={e => { setAreaSearch(e.target.value); setAreaPage(1); }} placeholder="વિસ્તાર / ગામ / TP સ્કીમ શોધો..." className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold flex-1 min-w-[200px]" />
                        </div>
                        <div className="overflow-x-auto max-h-[520px]">
                            <table className="w-full text-left text-xs">
                                <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0">
                                    <tr><th className="p-3">ID</th><th className="p-3">નામ / વિસ્તાર</th><th className="p-3">તાલુકો / જિલ્લો</th><th className="p-3">પ્રકાર / બોડી</th><th className="p-3">સ્થિતિ</th><th className="p-3">મેપિંગ્સ</th><th className="p-3 text-right">ક્રિયા</th></tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                    {areas.map(a => (
                                        <tr key={a.id} className="hover:bg-slate-50">
                                            <td className="p-3 font-mono text-slate-400">#{a.id}</td>
                                            <td className="p-3 font-bold">{a.name_gu} <span className="text-slate-400 font-normal">({a.name_en})</span>{a.aliases && <div className="text-[10px] text-amber-700">Aliases: {a.aliases}</div>}{a.tp_scheme && <div className="text-[10px] text-purple-800">TP: {a.tp_scheme}</div>}</td>
                                            <td className="p-3 font-bold">{a.taluka_name_gu} • <span className="text-slate-500">{a.district_name_en}</span></td>
                                            <td className="p-3"><span className="px-2 py-0.5 bg-blue-50 text-blue-900 rounded-full text-[10px] font-black">{a.area_type}</span>{a.local_body && <div className="text-[10px] text-slate-500">{a.local_body}</div>}</td>
                                            <td className="p-3"><span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${a.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{a.is_active ? 'સક્રિય' : 'નિષ્ક્રિય'}</span></td>
                                            <td className="p-3 font-bold">{a.mapping_count}</td>
                                            <td className="p-3 text-right space-x-1 whitespace-nowrap">
                                                <button type="button" onClick={() => setDetailRecord({ title: 'Village / Area Details', data: a })} className="px-2 py-1 bg-slate-100 text-slate-700 rounded-lg text-[10px] font-bold cursor-pointer">👁️</button>
                                                <button type="button" onClick={() => { setAreaFormDistId(a.district_id.toString()); setAreaForm({ id: a.id, taluka_id: a.taluka_id.toString(), name_gu: a.name_gu, name_en: a.name_en, area_type: a.area_type || 'RURAL', local_body: a.local_body || '', tp_scheme: a.tp_scheme || '', aliases: a.aliases || '', is_active: a.is_active }); setShowAreaForm(true); }} className="px-2 py-1 bg-blue-50 text-blue-700 rounded-lg text-[10px] font-bold cursor-pointer">✏️</button>
                                                {a.is_deleted ? (
                                                    <button type="button" onClick={() => openRestoreModal('VILLAGE', a)} className="px-2 py-1 bg-emerald-50 text-emerald-700 rounded-lg text-[10px] font-black cursor-pointer">♻️ Restore</button>
                                                ) : (
                                                    <button type="button" onClick={() => openSoftDeleteModal('VILLAGE', a)} className="px-2 py-1 bg-rose-50 text-rose-700 rounded-lg text-[10px] font-bold cursor-pointer">🗑️</button>
                                                )}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                        <div className="p-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs font-bold text-slate-600">
                            <span>કુલ રેકોર્ડ: {areaTotal} • પાનું {areaPage} / {areaTotalPages}</span>
                            <div className="flex gap-1.5">
                                <button type="button" disabled={areaPage <= 1} onClick={() => { setAreaPage(1); loadAreas(1); }} className="px-2.5 py-1 bg-slate-100 rounded-lg disabled:opacity-40 cursor-pointer">« First</button>
                                <button type="button" disabled={areaPage <= 1} onClick={() => { const p = areaPage - 1; setAreaPage(p); loadAreas(p); }} className="px-2.5 py-1 bg-slate-100 rounded-lg disabled:opacity-40 cursor-pointer">‹ Prev</button>
                                <button type="button" disabled={areaPage >= areaTotalPages} onClick={() => { const p = areaPage + 1; setAreaPage(p); loadAreas(p); }} className="px-2.5 py-1 bg-slate-100 rounded-lg disabled:opacity-40 cursor-pointer">Next ›</button>
                                <button type="button" disabled={areaPage >= areaTotalPages} onClick={() => { setAreaPage(areaTotalPages); loadAreas(areaTotalPages); }} className="px-2.5 py-1 bg-slate-100 rounded-lg disabled:opacity-40 cursor-pointer">Last »</button>
                            </div>
                        </div>
                    </div>
                </div>
            )}

            {/* 3B. DUPLICATE REVIEW */}
            {section === 'duplicates' && (
                <div className="bg-white rounded-[24px] border border-slate-200 overflow-hidden">
                    <div className="p-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
                        <div>
                            <h3 className="text-sm font-black text-slate-800">🔍 સંભવિત ડુપ્લિકેટ રેકોર્ડ્સ (Duplicate Detection Review)</h3>
                            <p className="text-[11px] text-slate-500">ગુજરાતી, અંગ્રેજી અને Aliases પરથી સમાન પિતૃ હેઠળના ડુપ્લિકેટ્સની યાદી (સ્વચાલિત મર્જ થતું નથી).</p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                            <select value={dupEntityFilter} onChange={e => setDupEntityFilter(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                <option value="ALL">તમામ પ્રકાર</option>
                                <option value="DISTRICT">District</option>
                                <option value="TALUKA">Taluka</option>
                                <option value="VILLAGE">Village / Area</option>
                                <option value="LOCAL_BODY">Local Body</option>
                                <option value="TP_SCHEME">TP Scheme</option>
                            </select>
                            <select value={dupDistFilter} onChange={e => setDupDistFilter(e.target.value)} className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs font-bold">
                                <option value="">-- તમામ જિલ્લા --</option>
                                {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                            </select>
                        </div>
                    </div>
                    <div className="overflow-x-auto max-h-[520px]">
                        <table className="w-full text-left text-xs">
                            <thead className="bg-slate-50 text-slate-600 font-bold sticky top-0">
                                <tr><th className="p-3">પ્રકાર & પિતૃ</th><th className="p-3">રેકોર્ડ A</th><th className="p-3">રેકોર્ડ B</th><th className="p-3">વિશ્વાસ & કારણ</th></tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                                {isLoadingDups ? (
                                    <tr><td colSpan={4} className="p-8 text-center text-slate-400 font-bold">તપાસ થઈ રહી છે...</td></tr>
                                ) : duplicates.length === 0 ? (
                                    <tr><td colSpan={4} className="p-8 text-center text-emerald-700 font-bold">✓ કોઈ ડુપ્લિકેટ રેકોર્ડ મળ્યો નથી.</td></tr>
                                ) : duplicates.map((dup, idx) => (
                                    <tr key={idx} className="hover:bg-slate-50">
                                        <td className="p-3"><span className="px-2 py-0.5 bg-blue-50 text-blue-900 rounded-full text-[10px] font-black">{dup.entity_type}</span><div className="text-[10px] text-slate-500 mt-1">{dup.parent_label}</div></td>
                                        <td className="p-3 font-bold">#{dup.record_a.id} {dup.record_a.name_gu} <span className="text-slate-400 font-normal">({dup.record_a.name_en})</span></td>
                                        <td className="p-3 font-bold">#{dup.record_b.id} {dup.record_b.name_gu} <span className="text-slate-400 font-normal">({dup.record_b.name_en})</span></td>
                                        <td className="p-3"><span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${dup.confidence === 'HIGH' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'}`}>{dup.confidence}</span><div className="text-[11px] text-slate-600 mt-1">{dup.reason}</div></td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* 3C-1. MERGE / MOVE READ-ONLY PREVIEW */}
            {section === 'merge_move_preview' && (
                <AdminJantriMergeMovePreview
                    apiBase={apiBase}
                    getAuthHeaders={getAuthHeaders}
                    districts={districts}
                />
            )}

            {/* 4. BULK REMAPPING & ROLLBACK */}
            {section === 'bulk_remap' && (
                <div className="space-y-5">
                    <div className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-4">
                        <h3 className="text-sm font-black text-slate-800">🔄 એકસાથે તાલુકો / જિલ્લો સુધારો (Bulk Administrative Remapping)</h3>
                        <p className="text-xs text-slate-500">મૂળ PDF ની માહિતી અને પાના રેન્જ યથાવત રાખીને વર્તમાન વહીવટી જિલ્લો/તાલુકો બદલો (દા.ત. અમદાવાદ → બરવાળા ને બોટાદ → બરવાળા માં ફેરવો).</p>
                        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">સ્રોત જિલ્લો (Source District)</label>
                                <select value={srcDistId} onChange={e => { setSrcDistId(e.target.value); setRemapPreview(null); }} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold">
                                    <option value="">-- પસંદ કરો --</option>
                                    {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                                </select>
                            </div>
                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">સ્રોત તાલુકો (Source Taluka)</label>
                                <select value={srcTalId} onChange={e => { setSrcTalId(e.target.value); setRemapPreview(null); }} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold">
                                    <option value="">-- પસંદ કરો --</option>
                                    {srcTalukas.map(t => <option key={t.id} value={t.id}>#{t.id} {t.name_gu} ({t.name_en}) [{t.mapping_count}]</option>)}
                                </select>
                            </div>
                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">લક્ષ્ય જિલ્લો (Target District)</label>
                                <select value={tgtDistId} onChange={e => { setTgtDistId(e.target.value); setRemapPreview(null); }} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold">
                                    <option value="">-- પસંદ કરો --</option>
                                    {districts.map(d => <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>)}
                                </select>
                            </div>
                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">લક્ષ્ય તાલુકો (Target Taluka)</label>
                                <select value={tgtTalId} onChange={e => { setTgtTalId(e.target.value); setRemapPreview(null); }} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold">
                                    <option value="">-- નવો તાલુકો બનાવો --</option>
                                    {tgtTalukas.map(t => <option key={t.id} value={t.id}>#{t.id} {t.name_gu} ({t.name_en})</option>)}
                                </select>
                            </div>
                        </div>

                        {!tgtTalId && tgtDistId && (
                            <div className="grid grid-cols-2 gap-3 bg-blue-50 p-3 rounded-xl">
                                <input type="text" placeholder="નવો તાલુકો ગુજરાતી નામ" value={newTalGu} onChange={e => setNewTalGu(e.target.value)} className="bg-white border border-blue-200 rounded-xl px-3 py-2 text-xs font-bold" />
                                <input type="text" placeholder="New Taluka English Name" value={newTalEn} onChange={e => setNewTalEn(e.target.value)} className="bg-white border border-blue-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            </div>
                        )}

                        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 bg-slate-50 p-3 rounded-xl border border-slate-200 items-center">
                            <input type="text" placeholder="વૈકલ્પિક PDF જિલ્લો નામ (દા.ત. RAJKOT)" value={srcRawDistrictName} onChange={e => { setSrcRawDistrictName(e.target.value); setRemapPreview(null); }} className="bg-white border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <input type="text" placeholder="વૈકલ્પિક PDF તાલુકો નામ (દા.ત. WANKANER)" value={srcRawTalukaName} onChange={e => { setSrcRawTalukaName(e.target.value); setRemapPreview(null); }} className="bg-white border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold" />
                            <label className="flex items-center gap-2 text-xs font-bold text-slate-700 cursor-pointer">
                                <input type="checkbox" checked={srcUnresolvedOnly} onChange={e => { setSrcUnresolvedOnly(e.target.checked); setRemapPreview(null); }} className="rounded" />
                                <span>માત્ર અનમેપ્ડ / પેન્ડિંગ રેકોર્ડ્સ (Unresolved Only)</span>
                            </label>
                        </div>

                        <div className="flex justify-end">
                            <button type="button" onClick={() => handlePreviewRemap(excludedIds)} disabled={isLoadingPreview} className="px-5 py-2 bg-blue-900 text-white rounded-xl text-xs font-black cursor-pointer">
                                {isLoadingPreview ? 'લોડ થઈ રહ્યું છે...' : '🔍 પૂર્વાવલોકન જુઓ (Preview Affected Records)'}
                            </button>
                        </div>
                    </div>

                    {remapPreview && (
                        <div className="bg-amber-50 border border-amber-200 p-5 rounded-[24px] space-y-4">
                            <div className="flex flex-wrap items-center justify-between gap-3">
                                <div>
                                    <h4 className="text-sm font-black text-amber-950">પૂર્વાવલોકન: {remapPreview.source.district_name} ({remapPreview.source.taluka_name}) → {remapPreview.target.district_name} ({remapPreview.target.taluka_name})</h4>
                                    <p className="text-xs font-bold text-amber-800 mt-1">કુલ અસરગ્રસ્ત: {remapPreview.total_to_remap} મેપિંગ્સ (બાકાત: {remapPreview.total_excluded}) • તકરાર (Conflicts): {remapPreview.conflicts.length}</p>
                                </div>
                                <button type="button" onClick={handleExecuteRemap} disabled={isExecutingRemap || remapPreview.total_to_remap === 0} className="px-5 py-2.5 bg-emerald-700 hover:bg-emerald-600 text-white rounded-xl text-xs font-black cursor-pointer disabled:opacity-50">
                                    {isExecutingRemap ? 'અમલ થઈ રહ્યો છે...' : `✅ ખાતરી કરો અને ${remapPreview.total_to_remap} મેપિંગ્સ સુધારો`}
                                </button>
                            </div>

                            <div className="bg-white rounded-xl border border-amber-100 overflow-x-auto max-h-[340px]">
                                <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-50 font-bold sticky top-0">
                                        <tr><th className="p-2.5">બાકાત</th><th className="p-2.5">ID</th><th className="p-2.5">દસ્તાવેજ</th><th className="p-2.5">વિસ્તાર</th><th className="p-2.5">મૂળ PDF</th><th className="p-2.5">પાના</th></tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100">
                                        {remapPreview.items.map(it => (
                                            <tr key={it.mapping_id} className={it.excluded ? 'opacity-40 bg-slate-50' : ''}>
                                                <td className="p-2.5"><input type="checkbox" checked={!it.excluded} onChange={() => {
                                                    const next = it.excluded ? excludedIds.filter(x => x !== it.mapping_id) : [...excludedIds, it.mapping_id];
                                                    setExcludedIds(next);
                                                    handlePreviewRemap(next);
                                                }} /></td>
                                                <td className="p-2.5 font-mono">#{it.mapping_id}</td>
                                                <td className="p-2.5 font-bold">{it.file_name} ({it.area_type})</td>
                                                <td className="p-2.5 font-black">{it.raw_village_name}</td>
                                                <td className="p-2.5 text-slate-500">{it.raw_district_name} / {it.raw_taluka_name}</td>
                                                <td className="p-2.5 font-mono">p.{it.pdf_start_page}-{it.pdf_end_page}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    )}

                    {/* Rollback History */}
                    <div className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-3">
                        <h4 className="text-xs font-black text-slate-800 uppercase">બલ્ક રીમેપિંગ બેચ ઇતિહાસ અને રોલબેક (Batch History & Undo)</h4>
                        {batches.length === 0 ? <div className="text-xs text-slate-400 font-bold">કોઈ બલ્ક રીમેપિંગ બેચ નથી.</div> : (
                            <div className="space-y-2">
                                {batches.map(b => (
                                    <div key={b.batch_id} className="flex items-center justify-between p-3 bg-slate-50 rounded-xl text-xs">
                                        <div><span className="font-mono font-black text-blue-900">{b.batch_id}</span> • {b.affected_count} રેકોર્ડ્સ • {b.performed_by}</div>
                                        {b.is_rolled_back ? <span className="px-2 py-0.5 bg-slate-200 text-slate-600 rounded-full text-[10px] font-black">રોલબેક થયેલ</span> : (
                                            <button type="button" onClick={() => handleRollbackBatch(b.batch_id)} className="px-3 py-1 bg-rose-600 text-white rounded-lg font-bold cursor-pointer">↩️ રોલબેક (Undo)</button>
                                        )}
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>
                </div>
            )}

            {/* 5. CSV IMPORT / EXPORT */}
            {section === 'csv' && (
                <div className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-4">
                    <div className="flex flex-wrap gap-2 justify-between items-center">
                        <h3 className="text-sm font-black text-slate-800">📄 માસ્ટર ડેટા CSV આયાત અને નિકાસ</h3>
                        <div className="flex gap-2">
                            <button type="button" onClick={() => handleDownloadCsv(true)} className="px-3.5 py-2 bg-slate-100 text-slate-800 rounded-xl text-xs font-bold cursor-pointer">📋 ટેમ્પલેટ ડાઉનલોડ</button>
                            <button type="button" onClick={() => handleDownloadCsv(false)} className="px-3.5 py-2 bg-blue-900 text-white rounded-xl text-xs font-black cursor-pointer">⬇️ વર્તમાન માસ્ટર એક્સપોર્ટ</button>
                        </div>
                    </div>
                    <textarea rows={6} value={csvText} onChange={e => setCsvText(e.target.value)} placeholder="CSV ડેટા અહીં પેસ્ટ કરો અથવા ફાઈલ અપલોડ કરો..." className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs font-mono" />
                    <div className="flex gap-2 justify-end">
                        <button type="button" onClick={handleCsvPreview} disabled={!csvText.trim()} className="px-4 py-2 bg-amber-600 text-white rounded-xl text-xs font-black cursor-pointer disabled:opacity-50">🔍 ચકાસો (Validate Preview)</button>
                        {csvPreview && csvPreview.invalid_count === 0 && csvPreview.duplicate_count === 0 && (
                            <button type="button" onClick={handleCsvApply} className="px-4 py-2 bg-emerald-700 text-white rounded-xl text-xs font-black cursor-pointer">✅ આયાત લાગુ કરો ({csvPreview.valid_count})</button>
                        )}
                    </div>
                    {csvPreview && (
                        <div className="p-3 bg-slate-50 rounded-xl text-xs font-bold space-y-1">
                            <div>માન્ય ફેરફારો: {csvPreview.valid_count} | ડુપ્લિકેટ: {csvPreview.duplicate_count} | અમાન્ય: {csvPreview.invalid_count}</div>
                        </div>
                    )}
                </div>
            )}
            {actionModal && (
                <div className="fixed inset-0 z-[150] bg-slate-900/60 flex items-center justify-center p-4">
                    <div className="bg-white rounded-[24px] max-w-lg w-full p-6 space-y-4 shadow-2xl border border-slate-200">
                        <h3 className="text-base font-black text-slate-900">
                            {actionModal.mode === 'DELETE'
                                ? `🗑️ સોફ્ટ-ડિલીટ પૂર્વાવલોકન: ${actionModal.nameGu} (${actionModal.entityType} #${actionModal.entityId})`
                                : `♻️ પુનઃસ્થાપન (Restore) પૂર્વાવલોકન: ${actionModal.nameGu} (${actionModal.entityType} #${actionModal.entityId})`}
                        </h3>

                        {actionModal.mode === 'DELETE' ? (
                            <div className="space-y-2 text-xs bg-slate-50 p-3 rounded-xl border border-slate-200">
                                <div className="font-bold text-slate-700">આશ્રિત રેકોર્ડ્સ (Dependencies):</div>
                                <div className="grid grid-cols-2 gap-1 text-[11px]">
                                    <span>Child Talukas: <b>{actionModal.preview.child_talukas?.count ?? 0}</b></span>
                                    <span>Child Villages: <b>{actionModal.preview.child_villages?.count ?? 0}</b></span>
                                    <span>Local Bodies: <b>{actionModal.preview.local_bodies?.count ?? 0}</b></span>
                                    <span>TP Schemes: <b>{actionModal.preview.tp_schemes?.count ?? 0}</b></span>
                                    <span>PDF Documents: <b>{actionModal.preview.documents?.count ?? 0}</b></span>
                                    <span>Total Mappings: <b>{actionModal.preview.mappings?.count ?? 0}</b></span>
                                    <span>Published Mappings: <b className="text-rose-700">{actionModal.preview.published_mappings?.count ?? 0}</b></span>
                                    <span>Availability Rows: <b>{actionModal.preview.availability_rows?.count ?? 0}</b></span>
                                </div>
                                {!actionModal.preview.can_soft_delete && (
                                    <div className="p-2.5 bg-rose-50 border border-rose-200 rounded-lg text-rose-800 font-bold space-y-1">
                                        <div>⚠️ આ રેકોર્ડ ડિલીટ કરી શકાતો નથી:</div>
                                        {actionModal.preview.blocking_reasons.map((r, i) => <div key={i}>• {r}</div>)}
                                    </div>
                                )}
                            </div>
                        ) : (
                            <div className="space-y-2 text-xs bg-slate-50 p-3 rounded-xl border border-slate-200">
                                <div>બાકી ડિલીટ થયેલા આશ્રિતો (સ્વચાલિત રિસ્ટોર થશે નહીં): Talukas: <b>{actionModal.preview.remaining_deleted_children?.talukas ?? 0}</b>, Villages: <b>{actionModal.preview.remaining_deleted_children?.villages ?? 0}</b></div>
                                {!actionModal.preview.can_restore && (
                                    <div className="p-2.5 bg-rose-50 border border-rose-200 rounded-lg text-rose-800 font-bold space-y-1">
                                        <div>⚠️ રિસ્ટોર શક્ય નથી:</div>
                                        {actionModal.preview.blocking_reasons.map((r, i) => <div key={i}>• {r}</div>)}
                                    </div>
                                )}
                            </div>
                        )}

                        <div>
                            <label className="text-[11px] font-bold text-slate-600 block mb-1">કારણ (Reason) *</label>
                            <input
                                type="text"
                                value={actionModal.reason}
                                onChange={e => setActionModal(p => ({ ...p, reason: e.target.value }))}
                                placeholder="કારણ લખો..."
                                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold"
                            />
                        </div>

                        <div className="flex justify-end gap-2">
                            <button type="button" onClick={() => setActionModal(null)} className="px-4 py-2 bg-slate-100 text-slate-700 rounded-xl text-xs font-bold cursor-pointer">રદ કરો</button>
                            <button
                                type="button"
                                disabled={actionBusy || !actionModal.reason.trim() || (actionModal.mode === 'DELETE' ? !actionModal.preview.can_soft_delete : !actionModal.preview.can_restore)}
                                onClick={confirmDeleteOrRestore}
                                className={`px-4 py-2 text-white rounded-xl text-xs font-black cursor-pointer disabled:opacity-40 ${actionModal.mode === 'DELETE' ? 'bg-rose-700' : 'bg-emerald-700'}`}
                            >
                                {actionBusy ? 'પ્રક્રિયા ચાલુ...' : (actionModal.mode === 'DELETE' ? 'ખાતરીપૂર્વક Soft Delete કરો' : 'ખાતરીપૂર્વક Restore કરો')}
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {detailRecord && (
                <div className="bg-slate-900 text-white p-4 rounded-2xl space-y-2">
                    <div className="flex items-center justify-between">
                        <span className="text-xs font-black uppercase tracking-wider text-amber-300">{detailRecord.title}</span>
                        <button type="button" onClick={() => setDetailRecord(null)} className="px-2 py-1 bg-slate-700 rounded-lg text-xs font-bold cursor-pointer">✕ Close</button>
                    </div>
                    <pre className="text-[11px] font-mono overflow-x-auto">{JSON.stringify(detailRecord.data, null, 2)}</pre>
                </div>
            )}
        </div>
    );
}
