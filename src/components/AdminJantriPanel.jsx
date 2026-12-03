import React, { useState, useEffect, useRef } from 'react';
import AdminJantriMasterTab from './AdminJantriMasterTab.jsx';

export const AdminJantriPanel = ({ token, refreshTrigger }) => {
    const apiBase = window.API_BASE || '';

    // Subtabs: 'coverage' | 'overview' | 'review'
    const [activeSubTab, setActiveSubTab] = useState('coverage');

    // Stats
    const [stats, setStats] = useState({
        total_documents: 0,
        total_pages: 0,
        scanned_pages: 0,
        detected_villages: 0,
        approved_mappings: 0,
        pending_review: 0,
        rejected_mappings: 0,
        published_villages: 0
    });
    const [isLoadingStats, setIsLoadingStats] = useState(false);

    // Coverage Dashboard Data
    const [coverageData, setCoverageData] = useState({
        summary: {
            total_districts: 33,
            districts_with_agriculture: 0,
            districts_with_non_agriculture: 0,
            districts_with_published_data: 0,
            total_documents: 0,
            total_pages_scanned: 0,
            total_villages_detected: 0,
            total_villages_approved: 0,
            total_villages_published: 0
        },
        districts: []
    });
    const [isLoadingCoverage, setIsLoadingCoverage] = useState(false);
    const [coverageSearch, setCoverageSearch] = useState('');
    const [coverageFilterStatus, setCoverageFilterStatus] = useState('ALL');

    // Documents list
    const [documents, setDocuments] = useState([]);
    const [isLoadingDocs, setIsLoadingDocs] = useState(false);

    // Districts and categories for dropdowns
    const [districts, setDistricts] = useState([]);
    const [categories, setCategories] = useState([]);

    // Upload form state
    const [uploadFile, setUploadFile] = useState(null);
    const [uploadDistrictId, setUploadDistrictId] = useState('');
    const [uploadAreaType, setUploadAreaType] = useState('RURAL');
    const [uploadLocalBody, setUploadLocalBody] = useState('');
    const [uploadSourceRef, setUploadSourceRef] = useState('');
    const [uploadCategoryId, setUploadCategoryId] = useState('1');
    const [uploadTitle, setUploadTitle] = useState('');
    const [forceDuplicate, setForceDuplicate] = useState(false);
    const [isUploading, setIsUploading] = useState(false);
    const [uploadError, setUploadError] = useState(null);
    const [uploadSuccess, setUploadSuccess] = useState(null);

    // Active scan job polling
    const [activeScanJobId, setActiveScanJobId] = useState(null);
    const [scanProgress, setScanProgress] = useState(null);

    // Review mappings list & filters
    const [mappings, setMappings] = useState([]);
    const [reviewFilterDocId, setReviewFilterDocId] = useState('');
    const [reviewFilterDistrictId, setReviewFilterDistrictId] = useState('');
    const [reviewFilterTalukaId, setReviewFilterTalukaId] = useState('');
    const [reviewFilterCategoryId, setReviewFilterCategoryId] = useState('');
    const [reviewFilterAreaType, setReviewFilterAreaType] = useState('ALL');
    const [reviewFilterLocalBody, setReviewFilterLocalBody] = useState('');
    const [reviewFilterTpScheme, setReviewFilterTpScheme] = useState('');
    const [reviewFilterRawDistrict, setReviewFilterRawDistrict] = useState('');
    const [reviewFilterRawTaluka, setReviewFilterRawTaluka] = useState('');
    const [reviewFilterConfidence, setReviewFilterConfidence] = useState('ALL');
    const [reviewFilterStatus, setReviewFilterStatus] = useState('ALL');
    const [reviewSearch, setReviewSearch] = useState('');
    const [reviewTalukas, setReviewTalukas] = useState([]);
    const [selectedMappingIds, setSelectedMappingIds] = useState([]);
    const [isPublishPreviewOpen, setIsPublishPreviewOpen] = useState(false);
    const [publishPreviewData, setPublishPreviewData] = useState(null);
    const [isLoadingPublishPreview, setIsLoadingPublishPreview] = useState(false);
    const [auditTrailMapping, setAuditTrailMapping] = useState(null);
    const [auditTrailData, setAuditTrailData] = useState(null);
    const [isLoadingAuditTrail, setIsLoadingAuditTrail] = useState(false);
    const [reviewSummary, setReviewSummary] = useState({
        total_reviewed: 0,
        total_pending: 0,
        total_approved: 0,
        total_published: 0,
        total_rejected: 0
    });
    const [reviewPage, setReviewPage] = useState(1);
    const [reviewPageSize, setReviewPageSize] = useState(100);
    const [reviewTotalCount, setReviewTotalCount] = useState(0);
    const [reviewTotalPages, setReviewTotalPages] = useState(1);
    const [isLoadingMappings, setIsLoadingMappings] = useState(false);
    const reviewFetchSeqRef = useRef(0);
    const reviewAbortRef = useRef(null);
    const [isExportingExcel, setIsExportingExcel] = useState(false);
    const [processingActionId, setProcessingActionId] = useState(null);
    const [isBatchProcessing, setIsBatchProcessing] = useState(false);

    // Modals
    const [previewMapping, setPreviewMapping] = useState(null);
    const [editMapping, setEditMapping] = useState(null);
    const [editTalukas, setEditTalukas] = useState([]);
    const [pendingRangePreview, setPendingRangePreview] = useState(null);
    const [isSavingEdit, setIsSavingEdit] = useState(false);

    // Manual Master Assignment Modal state (Phase 27C.21)
    const [manualAssignMapping, setManualAssignMapping] = useState(null);
    const [manualAssignTalukas, setManualAssignTalukas] = useState([]);
    const [manualAssignVillages, setManualAssignVillages] = useState([]);
    const [manualAssignDistrictId, setManualAssignDistrictId] = useState('');
    const [manualAssignTalukaId, setManualAssignTalukaId] = useState('');
    const [manualAssignVillageId, setManualAssignVillageId] = useState('');
    const [manualAssignNotes, setManualAssignNotes] = useState('');
    const [manualAssignAuditLogs, setManualAssignAuditLogs] = useState([]);
    const [isLoadingManualAudit, setIsLoadingManualAudit] = useState(false);
    const [isSavingManualAssign, setIsSavingManualAssign] = useState(false);
    const [isUndoingManualAssign, setIsUndoingManualAssign] = useState(false);
    const [manualAssignFeedback, setManualAssignFeedback] = useState(null);

    // Review Bulk Reassign Modal state
    const [isBulkReassignOpen, setIsBulkReassignOpen] = useState(false);
    const [bulkReassignDistrictId, setBulkReassignDistrictId] = useState('');
    const [bulkReassignTalukaId, setBulkReassignTalukaId] = useState('');
    const [bulkReassignVillageId, setBulkReassignVillageId] = useState('');
    const [bulkReassignTalukas, setBulkReassignTalukas] = useState([]);
    const [bulkReassignVillages, setBulkReassignVillages] = useState([]);
    const [isSavingBulkReassign, setIsSavingBulkReassign] = useState(false);
    const [lastBulkBatch, setLastBulkBatch] = useState(null);
    const [isRollingBackBatch, setIsRollingBackBatch] = useState(false);
    const [editForm, setEditForm] = useState({
        district_id: '',
        taluka_id: '',
        raw_village_name: '',
        pdf_start_page: 1,
        pdf_end_page: 1,
        printed_page_number: '',
        approval_status: 'Approved',
        notes: '',
        area_type: 'RURAL',
        local_body: '',
        tp_scheme: '',
        fp_number: '',
        survey_numbers: ''
    });

    // Load Talukas for selected District in Edit Modal
    const loadTalukasForDistrict = async (distId) => {
        if (!distId) {
            setEditTalukas([]);
            return;
        }
        try {
            const res = await fetch(`${apiBase}/api/jantri/talukas?district_id=${distId}&all=true`);
            if (res.ok) {
                const data = await res.json();
                setEditTalukas(data);
            }
        } catch (e) {
            console.error('Error fetching talukas for district:', e);
        }
    };

    // Helper: Auth Token & Headers
    const getAuthToken = () => {
        return token || localStorage.getItem('authToken') || localStorage.getItem('token') || '';
    };

    const getAuthHeaders = () => {
        const currentToken = getAuthToken();
        return currentToken ? { 'Authorization': `Bearer ${currentToken}` } : {};
    };

    // 1. Load Stats
    const loadStats = async () => {
        try {
            setIsLoadingStats(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/stats`, { credentials: 'include', headers: getAuthHeaders() });
            if (res.ok) {
                const data = await res.json();
                setStats(data);
            }
        } catch (e) {
            console.error('Error fetching Jantri stats:', e);
        } finally {
            setIsLoadingStats(false);
        }
    };

    // 2. Load Coverage Dashboard
    const loadCoverage = async () => {
        try {
            setIsLoadingCoverage(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/coverage`, { credentials: 'include', headers: getAuthHeaders() });
            if (res.ok) {
                const data = await res.json();
                setCoverageData(data);
            }
        } catch (e) {
            console.error('Error fetching coverage dashboard:', e);
        } finally {
            setIsLoadingCoverage(false);
        }
    };

    // 3. Load Documents
    const loadDocuments = async () => {
        try {
            setIsLoadingDocs(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/documents`, { credentials: 'include', headers: getAuthHeaders() });
            if (res.ok) {
                const data = await res.json();
                setDocuments(data);
            }
        } catch (e) {
            console.error('Error fetching documents:', e);
        } finally {
            setIsLoadingDocs(false);
        }
    };

    // 4. Load Metadata (Districts, Categories)
    const loadMetadata = async () => {
        try {
            const [distRes, catRes] = await Promise.all([
                fetch(`${apiBase}/api/jantri/districts?all=true`),
                fetch(`${apiBase}/api/jantri/categories`)
            ]);
            if (distRes.ok) setDistricts(await distRes.json());
            if (catRes.ok) setCategories(await catRes.json());
        } catch (e) {
            console.error('Error loading Jantri metadata:', e);
        }
    };

    // 5. Load Review Mappings
    const loadReviewMappings = async () => {
        const requestSeq = ++reviewFetchSeqRef.current;
        if (reviewAbortRef.current) {
            reviewAbortRef.current.abort();
        }
        const controller = new AbortController();
        reviewAbortRef.current = controller;

        try {
            setIsLoadingMappings(true);
            let url = `${apiBase}/api/admin/jantri/review?page=${reviewPage}&page_size=${reviewPageSize}`;
            if (reviewFilterDocId) url += `&document_id=${reviewFilterDocId}`;
            if (reviewFilterDistrictId) url += `&district_id=${reviewFilterDistrictId}`;
            if (reviewFilterTalukaId) url += `&taluka_id=${reviewFilterTalukaId}`;
            if (reviewFilterCategoryId) url += `&category_id=${reviewFilterCategoryId}`;
            if (reviewFilterAreaType && reviewFilterAreaType !== 'ALL') url += `&area_type=${reviewFilterAreaType}`;
            if (reviewFilterLocalBody && reviewFilterLocalBody.trim()) url += `&local_body=${encodeURIComponent(reviewFilterLocalBody.trim())}`;
            if (reviewFilterTpScheme && reviewFilterTpScheme.trim()) url += `&tp_scheme=${encodeURIComponent(reviewFilterTpScheme.trim())}`;
            if (reviewFilterRawDistrict && reviewFilterRawDistrict.trim()) url += `&raw_district=${encodeURIComponent(reviewFilterRawDistrict.trim())}`;
            if (reviewFilterRawTaluka && reviewFilterRawTaluka.trim()) url += `&raw_taluka=${encodeURIComponent(reviewFilterRawTaluka.trim())}`;
            if (reviewFilterConfidence && reviewFilterConfidence !== 'ALL') url += `&confidence=${reviewFilterConfidence}`;
            if (reviewFilterStatus && reviewFilterStatus !== 'ALL') url += `&status=${encodeURIComponent(reviewFilterStatus)}`;
            if (reviewSearch.trim()) url += `&search=${encodeURIComponent(reviewSearch.trim())}`;

            const res = await fetch(url, {
                credentials: 'include',
                headers: getAuthHeaders(),
                signal: controller.signal
            });
            if (requestSeq !== reviewFetchSeqRef.current) return;
            if (res.ok) {
                const data = await res.json();
                if (requestSeq !== reviewFetchSeqRef.current) return;
                setMappings(data.items || []);
                setReviewTotalPages(data.total_pages || 1);
                setReviewTotalCount(data.total || 0);
                if (data.summary) {
                    setReviewSummary(data.summary);
                }
            }
        } catch (e) {
            if (e?.name === 'AbortError') return;
            console.error('Error loading review mappings:', e);
        } finally {
            if (requestSeq === reviewFetchSeqRef.current) {
                setIsLoadingMappings(false);
            }
        }
    };

    // Export all filtered mappings as Excel (.xlsx)
    const handleExportExcel = async () => {
        if (isExportingExcel) return;
        try {
            setIsExportingExcel(true);
            const params = new URLSearchParams();
            if (reviewFilterDocId) params.set('document_id', reviewFilterDocId);
            if (reviewFilterDistrictId) params.set('district_id', reviewFilterDistrictId);
            if (reviewFilterTalukaId) params.set('taluka_id', reviewFilterTalukaId);
            if (reviewFilterCategoryId) params.set('category_id', reviewFilterCategoryId);
            if (reviewFilterAreaType && reviewFilterAreaType !== 'ALL') params.set('area_type', reviewFilterAreaType);
            if (reviewFilterLocalBody && reviewFilterLocalBody.trim()) params.set('local_body', reviewFilterLocalBody.trim());
            if (reviewFilterTpScheme && reviewFilterTpScheme.trim()) params.set('tp_scheme', reviewFilterTpScheme.trim());
            if (reviewFilterRawDistrict && reviewFilterRawDistrict.trim()) params.set('raw_district', reviewFilterRawDistrict.trim());
            if (reviewFilterRawTaluka && reviewFilterRawTaluka.trim()) params.set('raw_taluka', reviewFilterRawTaluka.trim());
            if (reviewFilterConfidence && reviewFilterConfidence !== 'ALL') params.set('confidence', reviewFilterConfidence);
            if (reviewFilterStatus && reviewFilterStatus !== 'ALL') params.set('status', reviewFilterStatus);
            if (reviewSearch.trim()) params.set('search', reviewSearch.trim());

            const res = await fetch(`${apiBase}/api/admin/jantri/review/export?${params.toString()}`, {
                credentials: 'include',
                headers: getAuthHeaders()
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'Excel નિકાસ કરવામાં ક્ષતિ આવી.');
                return;
            }
            const blob = await res.blob();
            const dlUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = dlUrl;
            a.download = `jantri_review_export_${new Date().toISOString().slice(0, 10)}.xlsx`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(dlUrl);
        } catch (e) {
            console.error('Excel export error:', e);
            alert('Excel નિકાસ કરવામાં ક્ષતિ આવી.');
        } finally {
            setIsExportingExcel(false);
        }
    };

    // Load Talukas for Review filter
    useEffect(() => {
        if (!reviewFilterDistrictId) {
            setReviewTalukas([]);
            setReviewFilterTalukaId('');
            return;
        }
        const fetchReviewTalukas = async () => {
            try {
                const res = await fetch(`${apiBase}/api/jantri/talukas?district_id=${reviewFilterDistrictId}&all=true`);
                if (res.ok) {
                    const data = await res.json();
                    setReviewTalukas(data);
                }
            } catch (err) {
                console.error('Error fetching talukas for filter:', err);
            }
        };
        fetchReviewTalukas();
    }, [reviewFilterDistrictId]);

    useEffect(() => {
        loadStats();
        loadCoverage();
        loadDocuments();
        loadMetadata();
    }, [refreshTrigger]);

    useEffect(() => {
        if (activeSubTab === 'coverage') {
            loadCoverage();
        } else if (activeSubTab === 'overview') {
            loadDocuments();
        } else if (activeSubTab === 'review') {
            loadReviewMappings();
        }
    }, [
        activeSubTab,
        reviewFilterDocId,
        reviewFilterDistrictId,
        reviewFilterTalukaId,
        reviewFilterCategoryId,
        reviewFilterAreaType,
        reviewFilterLocalBody,
        reviewFilterTpScheme,
        reviewFilterRawDistrict,
        reviewFilterRawTaluka,
        reviewFilterConfidence,
        reviewFilterStatus,
        reviewSearch,
        reviewPage,
        reviewPageSize
    ]);

    // Polling active scan job
    useEffect(() => {
        if (!activeScanJobId) return;

        const interval = setInterval(async () => {
            try {
                const res = await fetch(`${apiBase}/api/admin/jantri/scan-status/${activeScanJobId}`, {
                    credentials: 'include',
                    headers: getAuthHeaders()
                });
                if (res.ok) {
                    const data = await res.json();
                    setScanProgress(data);
                    if (
                        data.status === 'COMPLETED' ||
                        data.status === 'FAILED' ||
                        data.status === 'INTERRUPTED' ||
                        data.status === 'PARTIAL'
                    ) {
                        clearInterval(interval);
                        loadStats();
                        loadCoverage();
                        loadDocuments();
                        if (activeSubTab === 'review') loadReviewMappings();
                    }
                }
            } catch (e) {
                console.error('Error polling scan status:', e);
            }
        }, 2000);

        return () => clearInterval(interval);
    }, [activeScanJobId, activeSubTab]);

    // Handle Upload
    const handleUploadSubmit = async (e) => {
        e.preventDefault();
        if (!uploadFile) {
            setUploadError('કૃપા કરીને PDF ફાઈલ પસંદ કરો.');
            return;
        }

        const currentToken = getAuthToken();
        if (!currentToken) {
            setUploadError('સત્ર અધિકૃત નથી (401 Not Authenticated). કૃપા કરીને એડમિન તરીકે લૉગિન કરો.');
            return;
        }

        const uploadUrl = `${apiBase}/api/admin/jantri/upload`;
        // Safe diagnostic logging: logs endpoint, filename, and size without exposing auth tokens
        console.log(`[AdminJantriPanel] Initiating PDF upload to: ${uploadUrl} (File: ${uploadFile.name}, Size: ${(uploadFile.size / (1024 * 1024)).toFixed(2)} MB)`);

        try {
            setIsUploading(true);
            setUploadError(null);
            setUploadSuccess(null);

            const formData = new FormData();
            formData.append('file', uploadFile);
            if (uploadDistrictId) formData.append('district_id', uploadDistrictId);
            formData.append('area_type', uploadAreaType);
            if (uploadLocalBody && uploadLocalBody.trim()) formData.append('local_body', uploadLocalBody.trim());
            if (uploadSourceRef && uploadSourceRef.trim()) formData.append('source_ref', uploadSourceRef.trim());
            if (uploadCategoryId) formData.append('category_id', uploadCategoryId);
            if (uploadTitle) formData.append('title', uploadTitle);
            formData.append('auto_scan', 'true');
            if (forceDuplicate) formData.append('force_duplicate', 'true');

            // Do NOT manually set Content-Type so browser includes multipart boundary
            const res = await fetch(uploadUrl, {
                method: 'POST',
                credentials: 'include',
                headers: {
                    'Authorization': `Bearer ${currentToken}`
                },
                body: formData
            });

            if (res.ok) {
                const data = await res.json();
                setUploadSuccess(`પીડીએફ સફળતાપૂર્વક અપલોડ થઈ! કુલ પાના: ${data.total_pages}. સ્કેનિંગ આપમેળે શરૂ થયું છે.`);
                setUploadFile(null);
                setUploadTitle('');
                setForceDuplicate(false);
                if (data.job_id) {
                    setActiveScanJobId(data.job_id);
                }
                loadStats();
                loadCoverage();
                loadDocuments();
            } else {
                let errorMsg = 'પીડીએફ અપલોડ કરવામાં ક્ષતિ આવી.';
                try {
                    const err = await res.json();
                    errorMsg = err.detail || errorMsg;
                } catch (_) {
                    if (res.status === 401) {
                        errorMsg = 'સત્ર સમાપ્ત થઈ ગયું છે અથવા તમે અધિકૃત નથી (401 Not Authenticated). કૃપા કરીને ફરી લૉગિન કરો.';
                    } else if (res.status === 403) {
                        errorMsg = 'આ ક્રિયા માટે એડમિન પરવાનગી જરૂરી છે (403 Forbidden).';
                    } else if (res.status === 409) {
                        errorMsg = 'આ પીડીએફ ફાઇલ પહેલેથી જ અપલોડ થયેલ છે (409 Conflict). જો ફરી અપલોડ કરવી હોય તો "ફરજિયાત ફરીથી અપલોડ" ચેકબોક્સ પસંદ કરો.';
                    } else if (res.status === 413) {
                        errorMsg = 'ફાઇલનું કદ 500 MB મર્યાદા કરતાં વધુ છે (413 Payload Too Large).';
                    } else if (res.status === 500) {
                        errorMsg = 'સર્વર પર આંતરિક ક્ષતિ આવી છે (500 Internal Server Error). કૃપા કરીને સર્વર લૉગ્સ તપાસો.';
                    } else {
                        errorMsg = `સર્વર ક્ષતિ (${res.status} ${res.statusText || 'Error'})`;
                    }
                }
                setUploadError(`[HTTP ${res.status}] ${errorMsg}`);
            }
        } catch (err) {
            if (err.name === 'TypeError' || (err.message && err.message.includes('Failed to fetch'))) {
                setUploadError(`નેટવર્ક ક્ષતિ: સર્વર સાથે સંપર્ક થઈ શક્યો નથી અથવા CORS પ્રીફ્લાઇટ બ્લૉક થયો છે (URL: ${uploadUrl}). કૃપા કરીને ખાતરી કરો કે બેકએન્ડ સર્વર ચાલુ છે.`);
            } else {
                setUploadError(`અપલોડ એરર: ${err.message} (URL: ${uploadUrl})`);
            }
        } finally {
            setIsUploading(false);
        }
    };

    // Trigger re-scan / retry
    const handleTriggerScan = async (docId) => {
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/retry-document/${docId}`, {
                method: 'POST',
                credentials: 'include',
                headers: getAuthHeaders()
            });
            if (res.ok) {
                const data = await res.json();
                const trackedJobId = data.new_job_id || data.job_id;
                if (trackedJobId) {
                    setScanProgress(null);
                    setActiveScanJobId(trackedJobId);
                }
                const resumeHint = data.resumed_from_page && data.resumed_from_page > 1
                    ? ` (ચેકપોઇન્ટ પાના ${data.resumed_from_page} થી આગળ ચાલુ)`
                    : '';
                alert(`સ્કેનિંગ શરૂ થઈ ગયું છે! (Job ID: ${trackedJobId})${resumeHint}`);
                loadDocuments();
            } else {
                const err = await res.json();
                alert(`સ્કેનિંગ શરૂ કરવામાં નિષ્ફળ: ${err.detail || 'Unknown error'}`);
            }
        } catch (e) {
            alert('સ્કેનિંગ શરૂ કરવામાં નિષ્ફળ.');
        }
    };

    // Selection handlers for controlled publishing & batch review
    const toggleSelectMapping = (id) => {
        setSelectedMappingIds(prev =>
            prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]
        );
    };

    const toggleSelectAllOnPage = () => {
        const pageIds = mappings.map(m => m.id);
        const allSelected = pageIds.length > 0 && pageIds.every(id => selectedMappingIds.includes(id));
        if (allSelected) {
            setSelectedMappingIds(prev => prev.filter(id => !pageIds.includes(id)));
        } else {
            setSelectedMappingIds(prev => Array.from(new Set([...prev, ...pageIds])));
        }
    };

    const handleClearSelection = () => {
        setSelectedMappingIds([]);
    };

    // Single approve / reject
    const handleApproveMapping = async (mappingId) => {
        if (processingActionId || isBatchProcessing) return;
        try {
            setProcessingActionId(mappingId);
            const res = await fetch(`${apiBase}/api/admin/jantri/approve`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: [mappingId] })
            });
            if (res.ok) {
                const data = await res.json().catch(() => ({}));
                setSelectedMappingIds(prev => prev.filter(id => id !== mappingId));
                if (data.failed_ids?.length) {
                    alert(`મેપિંગ #${mappingId} મંજૂર થઈ શક્યું નથી.`);
                }
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'ગામ મંજૂર કરવામાં ક્ષતિ આવી.');
            }
        } catch (e) {
            console.error('Approval error:', e);
            alert('સર્વર સાથે સંપર્ક કરવામાં ક્ષતિ. કૃપા કરીને ફરી પ્રયાસ કરો.');
        } finally {
            setProcessingActionId(null);
        }
    };

    const handleRevertApprovalMapping = async (m) => {
        if (processingActionId || isBatchProcessing) return;
        if (!window.confirm(`શું તમે '${m.raw_village_name}' ની મંજૂરી રદ કરી તેને ફરી 'Pending Review' સ્થિતિમાં મૂકવા માંગો છો?`)) return;
        try {
            setProcessingActionId(m.id);
            const res = await fetch(`${apiBase}/api/admin/jantri/mapping/${m.id}/revert-approval`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(data?.detail || 'મંજૂરી પૂર્વવત કરવામાં ક્ષતિ આવી.');
            await Promise.all([loadReviewMappings(), loadStats(), loadCoverage()]);
        } catch (e) {
            alert('Error: ' + e.message);
        } finally {
            setProcessingActionId(null);
        }
    };

    const handleRejectMapping = async (mappingId) => {
        if (processingActionId || isBatchProcessing) return;
        if (!confirm('શું તમે આ ગામ મેપિંગ અસ્વીકાર (Reject) કરવા માંગો છો?')) return;
        try {
            setProcessingActionId(mappingId);
            const res = await fetch(`${apiBase}/api/admin/jantri/reject`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: [mappingId] })
            });
            if (res.ok) {
                const data = await res.json().catch(() => ({}));
                setSelectedMappingIds(prev => prev.filter(id => id !== mappingId));
                if (data.failed_ids?.length) {
                    alert(`મેપિંગ #${mappingId} મંજૂર થઈ શક્યું નથી.`);
                }
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'ગામ અસ્વીકાર કરવામાં ક્ષતિ આવી.');
            }
        } catch (e) {
            console.error('Reject error:', e);
            alert('સર્વર સાથે સંપર્ક કરવામાં ક્ષતિ. કૃપા કરીને ફરી પ્રયાસ કરો.');
        } finally {
            setProcessingActionId(null);
        }
    };

    // Single Publish for approved mapping
    const handlePublishSingleMapping = async (m) => {
        if (processingActionId || isBatchProcessing) return;
        if (m.approval_status !== 'Approved') {
            alert(`ગામ પહેલા મંજૂર (Approved) હોવું જરૂરી છે. હાલની સ્થિતિ: ${m.approval_status}`);
            return;
        }
        if (m.detection_confidence === 'LOW') {
            alert('LOW confidence ધરાવતું મેપિંગ સીધું પ્રકાશિત થઈ શકતું નથી. કૃપા કરીને પહેલા વિગતો ચકાસો અથવા સુધારો.');
            return;
        }
        if (!confirm(`શું તમે ગામ '${m.raw_village_name}' (પાના ${m.pdf_start_page}-${m.pdf_end_page}) સત્તાવાર રીતે હેલ્પ સેન્ટરમાં પ્રકાશિત કરવા માંગો છો?`)) return;

        try {
            setProcessingActionId(m.id);
            const res = await fetch(`${apiBase}/api/admin/jantri/publish`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: [m.id] })
            });
            if (res.ok) {
                const data = await res.json();
                alert(`ગામ '${m.raw_village_name}' સફળતાપૂર્વક હેલ્પ સેન્ટરમાં પ્રકાશિત થયું!`);
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage(), loadDocuments()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'પ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
            }
        } catch (e) {
            alert('પ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
        } finally {
            setProcessingActionId(null);
        }
    };

    // Single Unpublish for published mapping
    const handleUnpublishSingleMapping = async (m) => {
        if (processingActionId || isBatchProcessing) return;
        if (!confirm(`શું તમે ગામ '${m.raw_village_name}' ને અપ્રકાશિત (Unpublish / Draft) કરવા માંગો છો? આનાથી ગ્રાહકો માટે આ ગામ અદ્રશ્ય થશે.`)) return;

        try {
            setProcessingActionId(m.id);
            const res = await fetch(`${apiBase}/api/admin/jantri/unpublish`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: [m.id] })
            });
            if (res.ok) {
                alert(`ગામ '${m.raw_village_name}' સફળતાપૂર્વક અપ્રકાશિત થયું.`);
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage(), loadDocuments()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'અપ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
            }
        } catch (e) {
            alert('અપ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
        } finally {
            setProcessingActionId(null);
        }
    };

    // Batch approve explicitly selected mappings
    const handleApproveSelected = async () => {
        if (isBatchProcessing || !selectedMappingIds.length) {
            alert('કૃપા કરીને મંજૂર કરવા માટે ઓછામાં ઓછું એક ગામ પસંદ કરો.');
            return;
        }
        if (!confirm(`શું તમે પસંદ કરેલા ${selectedMappingIds.length} ગામોને મંજૂર (Approved) કરવા માંગો છો?`)) return;
        try {
            setIsBatchProcessing(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/approve`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: selectedMappingIds })
            });
            if (res.ok) {
                const data = await res.json();
                const failedNote = data.failed_ids?.length ? ` (નિષ્ફળ IDs: ${data.failed_ids.join(', ')})` : '';
                const skippedNote = data.already_approved_ids?.length ? ` (${data.already_approved_ids.length} પહેલેથી મંજૂર હતા)` : '';
                alert(`${data.approved_count} મેપિંગ્સ સફળતાપૂર્વક મંજૂર કરવામાં આવ્યા!${skippedNote}${failedNote}`);
                setSelectedMappingIds([]);
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'મંજૂરી પ્રક્રિયામાં ક્ષતિ.');
            }
        } catch (e) {
            alert('મંજૂરી પ્રક્રિયામાં ક્ષતિ.');
        } finally {
            setIsBatchProcessing(false);
        }
    };

    // Batch reject explicitly selected mappings
    const handleRejectSelected = async () => {
        if (isBatchProcessing || !selectedMappingIds.length) {
            alert('કૃપા કરીને અસ્વીકાર કરવા માટે ઓછામાં ઓછું એક ગામ પસંદ કરો.');
            return;
        }
        if (!confirm(`શું તમે પસંદ કરેલા ${selectedMappingIds.length} ગામોને અસ્વીકાર (Rejected) કરવા માંગો છો?`)) return;
        try {
            setIsBatchProcessing(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/reject`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: selectedMappingIds })
            });
            if (res.ok) {
                const data = await res.json();
                alert(`${data.rejected_count} મેપિંગ્સ અસ્વીકાર કરવામાં આવ્યા.`);
                setSelectedMappingIds([]);
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'અસ્વીકાર પ્રક્રિયામાં ક્ષતિ.');
            }
        } catch (e) {
            alert('અસ્વીકાર પ્રક્રિયામાં ક્ષતિ.');
        } finally {
            setIsBatchProcessing(false);
        }
    };

    // Controlled Publishing: Open Preview Modal for selected mappings
    const handleOpenPublishPreview = async () => {
        if (isBatchProcessing || !selectedMappingIds.length) {
            alert('કૃપા કરીને પ્રકાશિત કરવા માટે ઓછામાં ઓછું એક ગામ પસંદ કરો.');
            return;
        }
        try {
            setIsLoadingPublishPreview(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/publish-preview`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: selectedMappingIds })
            });
            if (res.ok) {
                const data = await res.json();
                setPublishPreviewData(data);
                setIsPublishPreviewOpen(true);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'પ્રકાશન પ્રીવ્યૂ લોડ કરવામાં ક્ષતિ.');
            }
        } catch (e) {
            alert('પ્રકાશન પ્રીવ્યૂ લોડ કરવામાં ક્ષતિ.');
        } finally {
            setIsLoadingPublishPreview(false);
        }
    };

    // Controlled Publishing: Final explicit confirmation & publishing
    const handleConfirmPublish = async () => {
        if (!publishPreviewData || !publishPreviewData.eligible || publishPreviewData.eligible.length === 0) {
            alert('પ્રકાશિત કરવા યોગ્ય કોઈ ગામ નથી.');
            return;
        }
        const eligibleIds = publishPreviewData.eligible.map(x => x.id);
        try {
            setIsBatchProcessing(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/publish`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: eligibleIds })
            });
            if (res.ok) {
                const data = await res.json();
                alert(`${data.published_count} ગામો સફળતાપૂર્વક હેલ્પ સેન્ટરમાં જાહેર જનતા માટે પ્રકાશિત થયા!`);
                setIsPublishPreviewOpen(false);
                setPublishPreviewData(null);
                setSelectedMappingIds([]);
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage(), loadDocuments()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'પ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
            }
        } catch (e) {
            alert('પ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
        } finally {
            setIsBatchProcessing(false);
        }
    };

    // Batch unpublish explicitly selected mappings
    const handleUnpublishSelected = async () => {
        if (isBatchProcessing || !selectedMappingIds.length) {
            alert('કૃપા કરીને અપ્રકાશિત કરવા માટે ઓછામાં ઓછું એક ગામ પસંદ કરો.');
            return;
        }
        if (!confirm(`શું તમે પસંદ કરેલા ${selectedMappingIds.length} ગામોને અપ્રકાશિત (Unpublish / Draft) કરવા માંગો છો?`)) return;
        try {
            setIsBatchProcessing(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/unpublish`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({ mapping_ids: selectedMappingIds })
            });
            if (res.ok) {
                const data = await res.json();
                alert(`${data.unpublished_count} ગામો સફળતાપૂર્વક અપ્રકાશિત (Draft) થયા.`);
                setSelectedMappingIds([]);
                await Promise.all([loadReviewMappings(), loadStats(), loadCoverage(), loadDocuments()]);
            } else {
                const err = await res.json().catch(() => ({}));
                alert(err.detail || 'અપ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
            }
        } catch (e) {
            alert('અપ્રકાશન પ્રક્રિયામાં ક્ષતિ.');
        } finally {
            setIsBatchProcessing(false);
        }
    };

    // Open Audit Trail Modal
    const handleOpenAuditTrail = async (m) => {
        setAuditTrailMapping(m);
        setAuditTrailData(null);
        setIsLoadingAuditTrail(true);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/mapping/${m.id}/audit-trail`, {
                headers: getAuthHeaders(),
                credentials: 'include'
            });
            if (res.ok) {
                const data = await res.json();
                setAuditTrailData(data);
            }
        } catch (e) {
            console.error('Audit trail load error:', e);
        } finally {
            setIsLoadingAuditTrail(false);
        }
    };

    // Open Manual Master Assignment Modal (Phase 27C.21)
    const loadManualAssignAudit = async (mappingId) => {
        setIsLoadingManualAudit(true);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/mapping/${mappingId}/audit-trail`, {
                headers: getAuthHeaders(),
                credentials: 'include'
            });
            if (res.ok) {
                const data = await res.json();
                setManualAssignAuditLogs(Array.isArray(data?.audit_logs) ? data.audit_logs : []);
            }
        } catch (err) {
            console.error('Error loading manual assign audit trail:', err);
        } finally {
            setIsLoadingManualAudit(false);
        }
    };

    const loadManualTalukasForDistrict = async (distId) => {
        if (!distId) {
            setManualAssignTalukas([]);
            return [];
        }
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/masters/talukas?district_id=${distId}&include_inactive=false&deleted_filter=ACTIVE_ONLY`, {
                headers: getAuthHeaders(),
                credentials: 'include'
            });
            if (res.ok) {
                const tData = await res.json();
                const list = Array.isArray(tData) ? tData : [];
                setManualAssignTalukas(list);
                return list;
            }
            setManualAssignTalukas([]);
        } catch (err) {
            console.error('Error loading manual talukas:', err);
            setManualAssignTalukas([]);
        }
        return [];
    };

    const loadManualVillagesForTaluka = async (talId, distId) => {
        if (!talId) {
            setManualAssignVillages([]);
            return;
        }
        try {
            const q = distId ? `&district_id=${distId}` : '';
            const res = await fetch(`${apiBase}/api/admin/jantri/masters/areas?taluka_id=${talId}${q}&include_inactive=false&deleted_filter=ACTIVE_ONLY&page=1&page_size=500`, {
                headers: getAuthHeaders(),
                credentials: 'include'
            });
            if (res.ok) {
                const data = await res.json();
                const list = Array.isArray(data) ? data : (Array.isArray(data?.items) ? data.items : []);
                setManualAssignVillages(list);
            } else {
                setManualAssignVillages([]);
            }
        } catch (err) {
            console.error('Error loading manual villages:', err);
            setManualAssignVillages([]);
        }
    };

    const handleOpenManualAssign = async (m) => {
        setManualAssignMapping(m);
        setManualAssignFeedback(null);
        setManualAssignNotes(m.notes || '');
        const distId = m.district_id ? String(m.district_id) : '';
        const initialTalId = m.taluka_id ? String(m.taluka_id) : '';
        const initialVilId = m.village_id ? String(m.village_id) : '';
        setManualAssignDistrictId(distId);
        setManualAssignTalukaId(initialTalId);
        setManualAssignVillageId(initialVilId);
        setManualAssignTalukas([]);
        setManualAssignVillages([]);
        setManualAssignAuditLogs([]);

        if (distId) {
            await loadManualTalukasForDistrict(distId);
        }
        if (initialTalId) {
            loadManualVillagesForTaluka(initialTalId, distId);
        }
        loadManualAssignAudit(m.id);
    };

    const handleManualDistrictChange = (nextDistId) => {
        setManualAssignDistrictId(nextDistId);
        setManualAssignTalukaId('');
        setManualAssignVillageId('');
        setManualAssignVillages([]);
        setManualAssignFeedback(null);
        loadManualTalukasForDistrict(nextDistId);
    };

    const handleManualTalukaChange = (nextTalId) => {
        setManualAssignTalukaId(nextTalId);
        setManualAssignVillageId('');
        setManualAssignFeedback(null);
        loadManualVillagesForTaluka(nextTalId, manualAssignDistrictId);
    };

    const handleSaveManualAssign = async (e) => {
        if (e && e.preventDefault) e.preventDefault();
        if (!manualAssignMapping) return;
        const distId = manualAssignDistrictId ? parseInt(manualAssignDistrictId, 10) : null;
        const talId = manualAssignTalukaId ? parseInt(manualAssignTalukaId, 10) : null;
        const vilId = manualAssignVillageId ? parseInt(manualAssignVillageId, 10) : null;
        if (distId === null && talId === null && vilId === null) {
            setManualAssignFeedback({ type: 'error', text: 'કૃપા કરીને ઓછામાં ઓછો માસ્ટર જિલ્લો, તાલુકો અથવા ગામ પસંદ કરો.' });
            return;
        }
        setIsSavingManualAssign(true);
        setManualAssignFeedback(null);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/mapping/${manualAssignMapping.id}/assign-master`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({
                    district_id: distId,
                    taluka_id: talId,
                    village_id: vilId,
                    notes: manualAssignNotes !== '' ? manualAssignNotes : null
                })
            });
            const data = await res.json();
            if (!res.ok) {
                setManualAssignFeedback({ type: 'error', text: data?.detail || 'માસ્ટર અસાઇનમેન્ટ નિષ્ફળ ગયું.' });
                return;
            }
            const selectedDist = districts.find(d => String(d.id) === String(data.district_id));
            const selectedTal = manualAssignTalukas.find(t => String(t.id) === String(data.taluka_id));
            const selectedVil = manualAssignVillages.find(v => String(v.id) === String(data.village_id));
            setManualAssignMapping(prev => prev ? ({
                ...prev,
                district_id: data.district_id,
                taluka_id: data.taluka_id,
                village_id: data.village_id,
                district_name_gu: selectedDist ? selectedDist.name_gu : (data.district_id ? prev.district_name_gu : prev.raw_district_name),
                taluka_name_gu: selectedTal ? selectedTal.name_gu : (data.taluka_id ? prev.taluka_name_gu : prev.raw_taluka_name),
                village_name_gu: selectedVil ? selectedVil.name_gu : (data.village_id ? prev.village_name_gu : prev.raw_village_name),
                approval_status: data.approval_status,
                is_published: data.is_published,
                reviewed_by: data.reviewed_by || prev.reviewed_by,
                reviewed_at: data.reviewed_at || prev.reviewed_at
            }) : null);
            setManualAssignFeedback({
                type: 'success',
                text: data.no_change
                    ? 'કોઈ ફેરફાર નથી — પસંદ કરેલ માસ્ટર પહેલેથી જ અસાઇન કરેલ છે.'
                    : 'મેન્યુઅલ માસ્ટર અસાઇનમેન્ટ સફળતાપૂર્વક સાચવવામાં આવ્યું (મૂળ PDF નામો યથાવત રાખેલ છે).'
            });
            await Promise.all([
                loadReviewMappings(),
                loadManualAssignAudit(manualAssignMapping.id)
            ]);
        } catch (err) {
            setManualAssignFeedback({ type: 'error', text: 'નેટવર્ક અથવા સર્વર ભૂલ: ' + err.message });
        } finally {
            setIsSavingManualAssign(false);
        }
    };

    const handleUndoManualAssign = async () => {
        if (!manualAssignMapping) return;
        if (!window.confirm('શું તમે છેલ્લું મેન્યુઅલ માસ્ટર અસાઇનમેન્ટ પૂર્વવત (Undo) કરવા માંગો છો?')) return;
        setIsUndoingManualAssign(true);
        setManualAssignFeedback(null);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/mapping/${manualAssignMapping.id}/undo`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({})
            });
            const data = await res.json();
            if (!res.ok) {
                setManualAssignFeedback({ type: 'error', text: data?.detail || 'Undo નિષ્ફળ ગયું.' });
                return;
            }
            const nextDistStr = data.district_id ? String(data.district_id) : '';
            const nextTalStr = data.taluka_id ? String(data.taluka_id) : '';
            const nextVilStr = data.village_id ? String(data.village_id) : '';
            setManualAssignDistrictId(nextDistStr);
            setManualAssignTalukaId(nextTalStr);
            setManualAssignVillageId(nextVilStr);
            if (nextDistStr) {
                await loadManualTalukasForDistrict(nextDistStr);
            } else {
                setManualAssignTalukas([]);
            }
            if (nextTalStr) {
                await loadManualVillagesForTaluka(nextTalStr, nextDistStr);
            } else {
                setManualAssignVillages([]);
            }
            setManualAssignMapping(prev => prev ? ({
                ...prev,
                district_id: data.district_id,
                taluka_id: data.taluka_id,
                village_id: data.village_id,
                approval_status: data.approval_status,
                is_published: data.is_published
            }) : null);
            setManualAssignFeedback({ type: 'success', text: 'છેલ્લું મેન્યુઅલ અસાઇનમેન્ટ સફળતાપૂર્વક પૂર્વવત (Undo) કરવામાં આવ્યું.' });
            await Promise.all([
                loadReviewMappings(),
                loadManualAssignAudit(manualAssignMapping.id)
            ]);
        } catch (err) {
            setManualAssignFeedback({ type: 'error', text: 'નેટવર્ક અથવા સર્વર ભૂલ: ' + err.message });
        } finally {
            setIsUndoingManualAssign(false);
        }
    };

    const handleOpenBulkReassign = () => {
        setBulkReassignDistrictId('');
        setBulkReassignTalukaId('');
        setBulkReassignVillageId('');
        setBulkReassignTalukas([]);
        setBulkReassignVillages([]);
        setIsBulkReassignOpen(true);
    };

    const handleBulkReassignDistrictChange = async (nextDistId) => {
        setBulkReassignDistrictId(nextDistId);
        setBulkReassignTalukaId('');
        setBulkReassignVillageId('');
        setBulkReassignVillages([]);
        if (!nextDistId) {
            setBulkReassignTalukas([]);
            return;
        }
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/masters/talukas?district_id=${nextDistId}&include_inactive=false&deleted_filter=ACTIVE_ONLY`, {
                headers: getAuthHeaders(),
                credentials: 'include'
            });
            if (res.ok) {
                const tData = await res.json();
                setBulkReassignTalukas(Array.isArray(tData) ? tData : []);
            }
        } catch (err) {
            console.error('Error loading bulk reassign talukas:', err);
        }
    };

    const handleBulkReassignTalukaChange = async (nextTalId) => {
        setBulkReassignTalukaId(nextTalId);
        setBulkReassignVillageId('');
        if (!nextTalId) {
            setBulkReassignVillages([]);
            return;
        }
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/masters/areas?taluka_id=${nextTalId}&include_inactive=false&deleted_filter=ACTIVE_ONLY&page=1&page_size=500`, {
                headers: getAuthHeaders(),
                credentials: 'include'
            });
            if (res.ok) {
                const vData = await res.json();
                setBulkReassignVillages(Array.isArray(vData?.items) ? vData.items : (Array.isArray(vData) ? vData : []));
            }
        } catch (err) {
            console.error('Error loading bulk reassign villages:', err);
        }
    };

    const handleSubmitBulkReassign = async (e) => {
        if (e && e.preventDefault) e.preventDefault();
        if (!bulkReassignDistrictId || selectedMappingIds.length === 0) return;
        const distLabel = districts.find(d => String(d.id) === String(bulkReassignDistrictId))?.name_gu || `#${bulkReassignDistrictId}`;
        const talLabel = bulkReassignTalukaId
            ? (bulkReassignTalukas.find(t => String(t.id) === String(bulkReassignTalukaId))?.name_gu || `#${bulkReassignTalukaId}`)
            : 'વર્તમાન / પસંદ કરેલ નથી';
        const vilLabel = bulkReassignVillageId
            ? (bulkReassignVillages.find(v => String(v.id) === String(bulkReassignVillageId))?.name_gu || `#${bulkReassignVillageId}`)
            : 'મૂળ રાખો';
        if (!window.confirm(
            `ખાતરી કરો: પસંદ કરેલ ${selectedMappingIds.length} રેકોર્ડ્સને વહીવટી રીતે "${distLabel} / ${talLabel} / ${vilLabel}" માં બલ્ક-અસાઇન કરવા છે?\n(મૂળ PDF નામો, પાના રેન્જ અને Pending Review સ્થિતિ યથાવત રહેશે.)`
        )) return;

        setIsSavingBulkReassign(true);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/review/bulk-reassign`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({
                    mapping_ids: selectedMappingIds,
                    target_district_id: parseInt(bulkReassignDistrictId, 10),
                    target_taluka_id: bulkReassignTalukaId ? parseInt(bulkReassignTalukaId, 10) : null,
                    target_village_id: bulkReassignVillageId ? parseInt(bulkReassignVillageId, 10) : null,
                }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data?.detail || 'બલ્ક રીમેપ નિષ્ફળ ગયું.');
            setIsBulkReassignOpen(false);
            setSelectedMappingIds([]);
            setLastBulkBatch({ batch_id: data.batch_id, updated_count: data.updated_count });
            await Promise.all([loadReviewMappings(), loadStats(), loadCoverage()]);
            alert(`સફળતાપૂર્વક ${data.updated_count} મેપિંગ્સ અપડેટ થયા (બેચ: ${data.batch_id}).`);
        } catch (err) {
            alert('Error: ' + err.message);
        } finally {
            setIsSavingBulkReassign(false);
        }
    };

    const handleRollbackLastBulkBatch = async () => {
        if (!lastBulkBatch?.batch_id || isRollingBackBatch) return;
        if (!window.confirm(`શું તમે બેચ ${lastBulkBatch.batch_id} (${lastBulkBatch.updated_count} રેકોર્ડ્સ) રોલબેક (Undo) કરવા માંગો છો?`)) return;
        setIsRollingBackBatch(true);
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/bulk-remap/rollback/${lastBulkBatch.batch_id}`, {
                method: 'POST',
                headers: getAuthHeaders(),
                credentials: 'include',
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data?.detail || 'રોલબેક નિષ્ફળ ગયું.');
            setLastBulkBatch(null);
            await Promise.all([loadReviewMappings(), loadStats(), loadCoverage()]);
            alert(`બેચ ${data.batch_id} સફળતાપૂર્વક રોલબેક (${data.restored_count} રેકોર્ડ્સ) થયું.`);
        } catch (err) {
            alert('Error: ' + err.message);
        } finally {
            setIsRollingBackBatch(false);
        }
    };

    // Open Edit Modal
    const handleOpenEdit = (m) => {
        setEditMapping(m);
        setPendingRangePreview(null);
        const distId = m.district_id || (documents.find(d => d.id === m.document_id)?.district_id) || '';
        loadTalukasForDistrict(distId);
        setEditForm({
            district_id: distId,
            taluka_id: m.taluka_id || '',
            raw_village_name: m.village_name_gu || m.raw_village_name || '',
            pdf_start_page: m.pdf_start_page || 1,
            pdf_end_page: m.pdf_end_page || 1,
            printed_page_number: m.printed_page_number || '',
            approval_status: m.approval_status || 'Approved',
            notes: m.notes || '',
            area_type: m.area_type || 'RURAL',
            area_sub_type: m.area_sub_type || 'VILLAGE',
            local_body: m.local_body || '',
            tp_scheme: m.tp_scheme || '',
            ward_name: m.ward_name || '',
            fp_number: m.fp_number || '',
            survey_numbers: m.survey_numbers || ''
        });
    };

    // Request Save Edit (First queries preview to show confirmation)
    const handleRequestSaveEdit = async (e) => {
        if (e && e.preventDefault) e.preventDefault();
        if (!editMapping) return;

        try {
            setIsSavingEdit(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/correct-range`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({
                    document_id: editMapping.document_id,
                    start_page: parseInt(editForm.pdf_start_page),
                    end_page: parseInt(editForm.pdf_end_page),
                    raw_village_name: editForm.raw_village_name.trim(),
                    taluka_id: editForm.taluka_id ? parseInt(editForm.taluka_id) : null,
                    district_id: editForm.district_id ? parseInt(editForm.district_id) : undefined,
                    approval_status: editForm.approval_status,
                    notes: editForm.notes,
                    area_type: editForm.area_type,
                    area_sub_type: editForm.area_sub_type,
                    local_body: editForm.local_body,
                    tp_scheme: editForm.tp_scheme,
                    ward_name: editForm.ward_name,
                    preview_only: true
                })
            });

            if (res.ok) {
                const previewData = await res.json();
                setPendingRangePreview(previewData);
            } else {
                handleConfirmApplyEdit();
            }
        } catch (err) {
            console.error('Range preview check error:', err);
            handleConfirmApplyEdit();
        } finally {
            setIsSavingEdit(false);
        }
    };

    // Confirm and Apply Range Edit strictly for [start_page, end_page]
    const handleConfirmApplyEdit = async () => {
        if (!editMapping) return;

        try {
            setIsSavingEdit(true);
            const res = await fetch(`${apiBase}/api/admin/jantri/correct-range`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                credentials: 'include',
                body: JSON.stringify({
                    document_id: editMapping.document_id,
                    start_page: parseInt(editForm.pdf_start_page),
                    end_page: parseInt(editForm.pdf_end_page),
                    raw_village_name: editForm.raw_village_name.trim(),
                    taluka_id: editForm.taluka_id ? parseInt(editForm.taluka_id) : null,
                    district_id: editForm.district_id ? parseInt(editForm.district_id) : undefined,
                    approval_status: editForm.approval_status,
                    notes: editForm.notes,
                    area_type: editForm.area_type,
                    area_sub_type: editForm.area_sub_type,
                    local_body: editForm.local_body,
                    tp_scheme: editForm.tp_scheme,
                    ward_name: editForm.ward_name,
                    preview_only: false
                })
            });

            if (res.ok) {
                setEditMapping(null);
                setPendingRangePreview(null);
                loadReviewMappings();
                loadStats();
                loadCoverage();
            } else {
                const errData = await res.json();
                alert(`સુધારો સાચવવામાં ક્ષતિ આવી: ${errData.detail || 'Unknown error'}`);
            }
        } catch (err) {
            alert(`સુધારો સાચવવામાં નિષ્ફળ: ${err.message}`);
        } finally {
            setIsSavingEdit(false);
        }
    };

    // Delete Document
    const handleDeleteDocument = async (docId) => {
        if (!confirm('શું તમે ખરેખર આ જંત્રી દસ્તાવેજ અને તેના તમામ ગામો ડિલીટ કરવા માંગો છો?')) return;
        try {
            const res = await fetch(`${apiBase}/api/admin/jantri/document/${docId}`, {
                method: 'DELETE',
                credentials: 'include',
                headers: getAuthHeaders()
            });
            if (res.ok) {
                loadDocuments();
                loadStats();
                loadCoverage();
                if (activeSubTab === 'review') loadReviewMappings();
            }
        } catch (e) {
            alert('ડિલીટ કરવામાં નિષ્ફળ.');
        }
    };

    // Quick switch to upload tab with district selected
    const handleQuickUploadForDistrict = (districtId) => {
        setUploadDistrictId(districtId.toString());
        setActiveSubTab('overview');
        window.scrollTo({ top: 0, behavior: 'smooth' });
    };

    // Filtered districts for coverage table
    const filteredDistricts = (coverageData.districts || []).filter(d => {
        const matchesSearch = coverageSearch.trim() === '' ||
            d.name_gu.toLowerCase().includes(coverageSearch.toLowerCase()) ||
            d.name_en.toLowerCase().includes(coverageSearch.toLowerCase()) ||
            (d.code && d.code.toLowerCase().includes(coverageSearch.toLowerCase()));

        if (!matchesSearch) return false;

        if (coverageFilterStatus === 'ALL') return true;
        if (coverageFilterStatus === 'PUBLISHED') return d.status_code === 'FULLY_PUBLISHED' || d.status_code === 'PARTIALLY_PUBLISHED';
        if (coverageFilterStatus === 'AGRI_AVAILABLE') return d.agriculture_available;
        if (coverageFilterStatus === 'NON_AGRI_AVAILABLE') return d.non_agriculture_available;
        if (coverageFilterStatus === 'IN_PROGRESS') return d.status_code === 'IN_PROGRESS';
        if (coverageFilterStatus === 'NOT_UPLOADED') return d.status_code === 'NOT_UPLOADED';
        return true;
    });

    return (
        <div className="space-y-6 font-gujarati text-slate-800">

            {/* 1. Header & Navigation Subtabs */}
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-5">
                <div>
                    <h2 className="text-xl font-black text-slate-800 tracking-tight flex items-center gap-2">
                        <span>📑</span>
                        <span>જંત્રી મેનેજમેન્ટ અને ઓપરેશન્સ સિસ્ટમ (Jantri Management & Operations)</span>
                    </h2>
                    <p className="text-xs text-slate-500 mt-1">
                        ગુજરાતના તમામ ૩૩ જિલ્લાઓ માટે વાર્ષિક મૂલ્યાંકન દર (જંત્રી) પીડીએફ મેનેજમેન્ટ, ઓટો-સ્કેનિંગ, રિવ્યુ અને પબ્લિશિંગ.
                    </p>
                </div>

                {/* Subtab Buttons */}
                <div className="flex items-center gap-2 bg-slate-100 p-1.5 rounded-2xl border border-slate-200">
                    <button
                        type="button"
                        onClick={() => setActiveSubTab('coverage')}
                        className={`px-4 py-2 text-xs font-black rounded-xl transition cursor-pointer flex items-center gap-1.5 ${activeSubTab === 'coverage'
                            ? 'bg-white text-blue-900 shadow-sm'
                            : 'text-slate-600 hover:text-slate-900'
                            }`}
                    >
                        <span>📊</span>
                        <span>રાજ્યવ્યાપી કવરેજ (33 Districts)</span>
                    </button>
                    <button
                        type="button"
                        onClick={() => setActiveSubTab('overview')}
                        className={`px-4 py-2 text-xs font-black rounded-xl transition cursor-pointer flex items-center gap-1.5 ${activeSubTab === 'overview'
                            ? 'bg-white text-blue-900 shadow-sm'
                            : 'text-slate-600 hover:text-slate-900'
                            }`}
                    >
                        <span>📁</span>
                        <span>દસ્તાવેજો અને અપલોડ</span>
                    </button>
                    <button
                        type="button"
                        onClick={() => setActiveSubTab('review')}
                        className={`px-4 py-2 text-xs font-black rounded-xl transition cursor-pointer flex items-center gap-1.5 ${activeSubTab === 'review'
                            ? 'bg-white text-blue-900 shadow-sm'
                            : 'text-slate-600 hover:text-slate-900'
                            }`}
                    >
                        <span>🔍</span>
                        <span>સમીક્ષા અને મંજૂરી (Review)</span>
                    </button>
                    <button
                        type="button"
                        onClick={() => setActiveSubTab('masters')}
                        className={`px-4 py-2 text-xs font-black rounded-xl transition cursor-pointer flex items-center gap-1.5 ${activeSubTab === 'masters'
                            ? 'bg-white text-blue-900 shadow-sm'
                            : 'text-slate-600 hover:text-slate-900'
                            }`}
                    >
                        <span>🏛️</span>
                        <span>માસ્ટર અને બલ્ક રીમેપિંગ (Masters)</span>
                    </button>
                </div>
            </div>

            {/* Metric KPI Summary Cards */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                <div className="bg-white p-4 rounded-2xl border border-slate-100 shadow-xs">
                    <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">કુલ PDFs</div>
                    <div className="text-xl font-black text-slate-800 mt-1">{stats.total_documents}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-slate-100 shadow-xs">
                    <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">કુલ પાના</div>
                    <div className="text-xl font-black text-slate-800 mt-1">{stats.total_pages}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-slate-100 shadow-xs">
                    <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">શોધાયેલા ગામો</div>
                    <div className="text-xl font-black text-blue-700 mt-1">{stats.detected_villages}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-slate-100 shadow-xs">
                    <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">મંજૂર થયેલ</div>
                    <div className="text-xl font-black text-emerald-600 mt-1">{stats.approved_mappings}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-slate-100 shadow-xs">
                    <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">બાકી સમીક્ષા</div>
                    <div className="text-xl font-black text-amber-600 mt-1">{stats.pending_review}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-slate-100 shadow-xs">
                    <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">પ્રકાશિત ગામો</div>
                    <div className="text-xl font-black text-indigo-700 mt-1">{stats.published_villages}</div>
                </div>
            </div>

            {/* Live Scan Job Progress / Recovery Notification */}
            {scanProgress && ['QUEUED', 'PENDING', 'PROCESSING'].includes(scanProgress.status) && (
                <div className="bg-blue-50 border border-blue-200 rounded-2xl p-4 space-y-2 animate-pulse">
                    <div className="flex items-center justify-between text-xs font-black text-blue-900">
                        <span className="flex items-center gap-2">
                            <span className="animate-spin text-sm">⏳</span>
                            <span>
                                {scanProgress.status === 'QUEUED' || scanProgress.status === 'PENDING'
                                    ? `સ્કેનિંગ કતારમાં છે (Queued)... (Job: ${scanProgress.job_id})`
                                    : `ઓટોમેટિક સ્કેનિંગ ચાલુ છે... (Job: ${scanProgress.job_id})`}
                            </span>
                        </span>
                        <span>{scanProgress.progress_percent}% પૂર્ણ</span>
                    </div>
                    <div className="w-full bg-blue-100 rounded-full h-2.5 overflow-hidden">
                        <div
                            className="bg-blue-600 h-2.5 rounded-full transition-all duration-300"
                            style={{ width: `${scanProgress.progress_percent}%` }}
                        ></div>
                    </div>
                    <div className="text-[11px] text-blue-700 font-bold flex justify-between">
                        <span>પાનું: {scanProgress.current_page} / {scanProgress.total_pages}</span>
                        <span>ડિટેક્ટ થયેલ ગામો: {scanProgress.detected_villages_count}</span>
                    </div>
                </div>
            )}

            {scanProgress && (scanProgress.status === 'INTERRUPTED' || scanProgress.status === 'FAILED') && (
                <div className={`border rounded-2xl p-4 space-y-1.5 ${scanProgress.status === 'INTERRUPTED'
                        ? 'bg-amber-50 border-amber-200 text-amber-900'
                        : 'bg-rose-50 border-rose-200 text-rose-900'
                    }`}>
                    <div className="flex items-center justify-between text-xs font-black">
                        <span>
                            {scanProgress.status === 'INTERRUPTED' ? '⚠️ સ્કેન અટકી ગયેલ છે (Interrupted)' : '❌ સ્કેન નિષ્ફળ (Failed)'} — Job: {scanProgress.job_id}
                        </span>
                        <span>ચેકપોઇન્ટ પાનું: {scanProgress.last_checkpoint_page || scanProgress.current_page || 0} / {scanProgress.total_pages || 0}</span>
                    </div>
                    {scanProgress.error_message && (
                        <div className="text-[11px] font-bold">{scanProgress.error_message}</div>
                    )}
                </div>
            )}

            {/* ═══════════════════════════════════════════════════════════════════ */}
            {/* SUBTAB 1: STATEWIDE 33-DISTRICT COVERAGE DASHBOARD                 */}
            {/* ═══════════════════════════════════════════════════════════════════ */}
            {activeSubTab === 'coverage' && (
                <div className="space-y-6">

                    {/* Coverage Highlights Banner */}
                    <div className="bg-gradient-to-r from-blue-950 via-slate-900 to-indigo-950 text-white p-6 rounded-[28px] shadow-sm space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-4">
                            <div>
                                <span className="px-2.5 py-1 bg-amber-400/20 text-amber-300 border border-amber-400/30 rounded-full text-[11px] font-black uppercase tracking-wider">
                                    ગુજરાત રાજ્યવ્યાપી કવરેજ ડેશબોર્ડ
                                </span>
                                <h3 className="text-lg font-black mt-2 text-white">
                                    કુલ ૩૩ જિલ્લાઓ — ખેતી અને બિનખેતી જંત્રી ઉપલબ્ધતા
                                </h3>
                                <p className="text-xs text-slate-300 mt-1 max-w-2xl leading-relaxed">
                                    આ ડેશબોર્ડ તમામ ૩૩ મહેસૂલી જિલ્લાઓમાં અપલોડ થયેલ PDFs, સ્કેન થયેલ પાના, ડિટેક્ટેડ અને મંજૂર થયેલા ગામો તથા ગ્રાહકો માટે પ્રકાશિત ડેટાની પારદર્શક સ્થિતિ દર્શાવે છે.
                                </p>
                            </div>
                            <button
                                type="button"
                                onClick={loadCoverage}
                                className="px-4 py-2 bg-white/10 hover:bg-white/20 text-white rounded-xl text-xs font-bold transition flex items-center gap-1.5"
                            >
                                <span>🔄</span>
                                <span>રિફ્રેશ ડેટા</span>
                            </button>
                        </div>

                        {/* Statewide Coverage KPI Pill Grid */}
                        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-3 pt-2 border-t border-white/10">
                            <div className="bg-white/5 p-3 rounded-xl border border-white/10">
                                <div className="text-[10px] text-slate-400 font-bold uppercase">કુલ જિલ્લાઓ</div>
                                <div className="text-base font-black text-white mt-0.5">{coverageData.summary.total_districts}</div>
                            </div>
                            <div className="bg-white/5 p-3 rounded-xl border border-white/10">
                                <div className="text-[10px] text-slate-400 font-bold uppercase">ખેતી જંત્રી કવર</div>
                                <div className="text-base font-black text-emerald-400 mt-0.5">{coverageData.summary.districts_with_agriculture} / 33</div>
                            </div>
                            <div className="bg-white/5 p-3 rounded-xl border border-white/10">
                                <div className="text-[10px] text-slate-400 font-bold uppercase">બિનખેતી જંત્રી કવર</div>
                                <div className="text-base font-black text-cyan-400 mt-0.5">{coverageData.summary.districts_with_non_agriculture} / 33</div>
                            </div>
                            <div className="bg-white/5 p-3 rounded-xl border border-white/10">
                                <div className="text-[10px] text-slate-400 font-bold uppercase">પ્રકાશિત જિલ્લાઓ</div>
                                <div className="text-base font-black text-amber-300 mt-0.5">{coverageData.summary.districts_with_published_data} / 33</div>
                            </div>
                            <div className="bg-white/5 p-3 rounded-xl border border-white/10">
                                <div className="text-[10px] text-slate-400 font-bold uppercase">સ્કેન થયેલ પાના</div>
                                <div className="text-base font-black text-white mt-0.5">{coverageData.summary.total_pages_scanned}</div>
                            </div>
                            <div className="bg-white/5 p-3 rounded-xl border border-white/10">
                                <div className="text-[10px] text-slate-400 font-bold uppercase">પ્રકાશિત ગામો</div>
                                <div className="text-base font-black text-emerald-300 mt-0.5">{coverageData.summary.total_villages_published}</div>
                            </div>
                        </div>
                    </div>

                    {/* Filter & Search Bar */}
                    <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs flex flex-wrap items-center justify-between gap-3">
                        <div className="flex flex-wrap items-center gap-2">
                            <span className="text-xs font-bold text-slate-500">ફિલ્ટર:</span>
                            {[
                                { id: 'ALL', label: 'તમામ (33)' },
                                { id: 'PUBLISHED', label: 'પ્રકાશિત (Published)' },
                                { id: 'AGRI_AVAILABLE', label: 'ખેતી જંત્રી ઉપલબ્ધ' },
                                { id: 'NON_AGRI_AVAILABLE', label: 'બિનખેતી ઉપલબ્ધ' },
                                { id: 'IN_PROGRESS', label: 'પ્રક્રિયામાં (In Review)' },
                                { id: 'NOT_UPLOADED', label: 'બાકી (Not Uploaded)' }
                            ].map(tab => (
                                <button
                                    key={tab.id}
                                    type="button"
                                    onClick={() => setCoverageFilterStatus(tab.id)}
                                    className={`px-3 py-1.5 rounded-xl text-xs font-bold transition cursor-pointer ${coverageFilterStatus === tab.id
                                        ? 'bg-blue-900 text-white shadow-xs'
                                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                                        }`}
                                >
                                    {tab.label}
                                </button>
                            ))}
                        </div>

                        <div className="w-full sm:w-64">
                            <input
                                type="text"
                                value={coverageSearch}
                                onChange={(e) => setCoverageSearch(e.target.value)}
                                placeholder="જિલ્લો અથવા RTO કોડ શોધો..."
                                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white focus:border-blue-600 outline-none"
                            />
                        </div>
                    </div>

                    {/* 33-Districts Table */}
                    <div className="bg-white rounded-[28px] border border-slate-200 shadow-xs overflow-hidden">
                        {isLoadingCoverage ? (
                            <div className="p-12 text-center text-xs font-bold text-slate-400">
                                કવરેજ ડેટા લોડ થઈ રહ્યો છે...
                            </div>
                        ) : filteredDistricts.length === 0 ? (
                            <div className="p-12 text-center text-xs font-bold text-slate-400">
                                પસંદ કરેલ ફિલ્ટર મુજબ કોઈ જિલ્લો મળ્યો નથી.
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-100">
                                        <tr>
                                            <th className="p-3.5">કોડ / જિલ્લો</th>
                                            <th className="p-3.5">તાલુકા</th>
                                            <th className="p-3.5">ખેતી જંત્રી (Agri)</th>
                                            <th className="p-3.5">બિનખેતી જંત્રી (Non-Agri)</th>
                                            <th className="p-3.5">સ્કેન પાના</th>
                                            <th className="p-3.5">ગામો (શોધાયેલ / મંજૂર)</th>
                                            <th className="p-3.5">પ્રકાશિત ગામો</th>
                                            <th className="p-3.5">કવરેજ સ્થિતિ</th>
                                            <th className="p-3.5 text-right">ક્રિયા</th>
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100">
                                        {filteredDistricts.map(d => (
                                            <tr key={d.district_id} className="hover:bg-slate-50/70 transition">
                                                <td className="p-3.5 font-bold">
                                                    <div className="flex items-center gap-2">
                                                        <span className="px-1.5 py-0.5 bg-slate-100 text-slate-600 rounded font-mono text-[10px] font-black border border-slate-200">
                                                            {d.code || `GJ-${d.district_id}`}
                                                        </span>
                                                        <span className="text-slate-900 font-black text-sm">{d.name_gu}</span>
                                                    </div>
                                                    <div className="text-[11px] text-slate-400 mt-0.5">{d.name_en}</div>
                                                </td>

                                                <td className="p-3.5 font-bold text-slate-600">
                                                    {d.talukas_count} તાલુકા
                                                </td>

                                                {/* Agriculture PDF Availability */}
                                                <td className="p-3.5 font-bold">
                                                    {d.agriculture_published ? (
                                                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-800">
                                                            <span>✓</span>
                                                            <span>પ્રકાશિત ({d.agriculture_docs_count})</span>
                                                        </span>
                                                    ) : d.agriculture_docs_count > 0 ? (
                                                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-black bg-blue-100 text-blue-800">
                                                            <span>⏳</span>
                                                            <span>સમીક્ષા હેઠળ ({d.agriculture_docs_count})</span>
                                                        </span>
                                                    ) : (
                                                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-bold bg-slate-100 text-slate-400">
                                                            <span>—</span>
                                                            <span>બાકી</span>
                                                        </span>
                                                    )}
                                                </td>

                                                {/* Non-Agriculture PDF Availability */}
                                                <td className="p-3.5 font-bold">
                                                    {d.non_agriculture_published ? (
                                                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-800">
                                                            <span>✓</span>
                                                            <span>પ્રકાશિત ({d.non_agriculture_docs_count})</span>
                                                        </span>
                                                    ) : d.non_agriculture_docs_count > 0 ? (
                                                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-black bg-blue-100 text-blue-800">
                                                            <span>⏳</span>
                                                            <span>સમીક્ષા હેઠળ ({d.non_agriculture_docs_count})</span>
                                                        </span>
                                                    ) : (
                                                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-bold bg-slate-100 text-slate-400">
                                                            <span>—</span>
                                                            <span>બાકી</span>
                                                        </span>
                                                    )}
                                                </td>

                                                <td className="p-3.5 font-bold text-slate-700">
                                                    {d.total_pages_scanned} પાના
                                                </td>

                                                <td className="p-3.5 font-bold">
                                                    <span className="text-slate-800">{d.villages_detected}</span>
                                                    <span className="text-slate-400"> / </span>
                                                    <span className="text-emerald-700">{d.villages_approved}</span>
                                                </td>

                                                <td className="p-3.5 font-black">
                                                    <span className={d.villages_published > 0 ? 'text-indigo-700 font-black' : 'text-slate-400'}>
                                                        {d.villages_published} ગામો
                                                    </span>
                                                </td>

                                                <td className="p-3.5">
                                                    <span className={`px-2.5 py-1 rounded-full text-[10px] font-black ${d.status_code === 'FULLY_PUBLISHED' ? 'bg-emerald-100 text-emerald-800' :
                                                        d.status_code === 'PARTIALLY_PUBLISHED' ? 'bg-indigo-100 text-indigo-800' :
                                                            d.status_code === 'IN_PROGRESS' ? 'bg-amber-100 text-amber-800' :
                                                                'bg-slate-100 text-slate-500'
                                                        }`}>
                                                        {d.status_text}
                                                    </span>
                                                </td>

                                                <td className="p-3.5 text-right whitespace-nowrap">
                                                    <button
                                                        type="button"
                                                        onClick={() => handleQuickUploadForDistrict(d.district_id)}
                                                        className="px-2.5 py-1.5 bg-blue-50 text-blue-800 hover:bg-blue-100 rounded-lg text-xs font-bold transition flex items-center gap-1 ml-auto cursor-pointer"
                                                        title="આ જિલ્લા માટે PDF અપલોડ કરો"
                                                    >
                                                        <span>📤</span>
                                                        <span>અપલોડ</span>
                                                    </button>
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </div>

                </div>
            )}

            {/* ═══════════════════════════════════════════════════════════════════ */}
            {/* SUBTAB 2: DOCUMENTS LIST & UPLOAD WORKFLOW                        */}
            {/* ═══════════════════════════════════════════════════════════════════ */}
            {activeSubTab === 'overview' && (
                <div className="space-y-6">

                    {/* Upload Section Card */}
                    <div className="bg-white p-6 rounded-[28px] border border-slate-200 shadow-xs space-y-5">
                        <div className="border-b border-slate-100 pb-3 flex items-center justify-between">
                            <div>
                                <h3 className="text-sm font-black text-slate-800 flex items-center gap-2">
                                    <span>📤</span>
                                    <span>નવી જંત્રી પીડીએફ અપલોડ કરો (Upload Jantri PDF)</span>
                                </h3>
                                <p className="text-xs text-slate-400 mt-0.5">
                                    ગુજરાતના તમામ ૩૩ જિલ્લાઓ માટે બહુવિધ (multiple) PDFs સપોર્ટેડ છે. ઓટોમેટિક OCR અને વિલેજ સ્કેનિંગ શરૂ થશે.
                                </p>
                            </div>
                            <span className="text-[11px] text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-full font-bold border border-emerald-100">
                                ✓ ઓટો-ડુપ્લિકેટ સુરક્ષા
                            </span>
                        </div>

                        <form onSubmit={handleUploadSubmit} className="space-y-4">
                            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                                {/* Title */}
                                <div className="space-y-1">
                                    <label className="text-xs font-bold text-slate-700">દસ્તાવેજ શીર્ષક (Title)</label>
                                    <input
                                        type="text"
                                        value={uploadTitle}
                                        onChange={(e) => setUploadTitle(e.target.value)}
                                        placeholder="દા.ત. અમદાવાદ AMC અંબાવાડી TP જંત્રી"
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white focus:border-blue-600 outline-none"
                                    />
                                </div>

                                {/* District */}
                                <div className="space-y-1">
                                    <label className="text-xs font-bold text-slate-700">જિલ્લો (District - ૩૩ જિલ્લા)</label>
                                    <select
                                        value={uploadDistrictId}
                                        onChange={(e) => setUploadDistrictId(e.target.value)}
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white focus:border-blue-600 outline-none"
                                    >
                                        <option value="">-- જિલ્લો પસંદ કરો (અથવા ઓટો-ડિટેક્ટ) --</option>
                                        {districts.map(d => (
                                            <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>
                                        ))}
                                    </select>
                                </div>

                                {/* Area Type */}
                                <div className="space-y-1">
                                    <label className="text-xs font-bold text-slate-700">વિસ્તાર પ્રકાર (Area Type)</label>
                                    <select
                                        value={uploadAreaType}
                                        onChange={(e) => setUploadAreaType(e.target.value)}
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white focus:border-blue-600 outline-none"
                                    >
                                        <option value="RURAL">ગ્રામ્ય (Rural)</option>
                                        <option value="NAGARPALIKA">નગરપાલિકા (Nagarpalika)</option>
                                        <option value="CORPORATION">મહાનગરપાલિકા / સત્તામંડળ (Corporation / Authority)</option>
                                    </select>
                                </div>

                                {/* Local Body (Shown for NP or Corp) */}
                                {uploadAreaType !== 'RURAL' ? (
                                    <div className="space-y-1">
                                        <label className="text-xs font-bold text-blue-900">સ્થાનિક સત્તામંડળ / બોડી (Local Body)</label>
                                        <input
                                            type="text"
                                            value={uploadLocalBody}
                                            onChange={(e) => setUploadLocalBody(e.target.value)}
                                            placeholder="દા.ત. AMC, AUDA, બારવાળા નગરપાલિકા"
                                            className="w-full bg-blue-50/50 border border-blue-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white focus:border-blue-600 outline-none"
                                        />
                                    </div>
                                ) : (
                                    /* Category for Rural */
                                    <div className="space-y-1">
                                        <label className="text-xs font-bold text-slate-700">જંત્રી પ્રકાર (Category)</label>
                                        <select
                                            value={uploadCategoryId}
                                            onChange={(e) => setUploadCategoryId(e.target.value)}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white focus:border-blue-600 outline-none"
                                        >
                                            <option value="1">ખેતીની જમીન (Agriculture Land)</option>
                                            <option value="2">બિનખેતીની જમીન (Non-Agriculture Land)</option>
                                        </select>
                                    </div>
                                )}
                            </div>

                            {/* Additional metadata row for NP / Corp or Source ref */}
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                {uploadAreaType !== 'RURAL' && (
                                    <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs flex items-center justify-between">
                                        <div>
                                            <span className="font-bold text-slate-700">દર કેટેગરી વર્ગીકરણ:</span>
                                            <span className="ml-2 px-2.5 py-0.5 rounded-full text-[10px] font-black bg-blue-100 text-blue-800">
                                                {uploadAreaType === 'CORPORATION' ? 'શહેરી વિવિધ દર (રહેણાંક, ઓફિસ, દુકાન, ઔદ્યોગિક)' : 'સંયુક્ત દર (ખેતી અને બિનખેતી)'}
                                            </span>
                                        </div>
                                        <span className="text-[10px] text-slate-400 font-bold">ઓટો-ડિટેક્ટ થશે</span>
                                    </div>
                                )}
                                <div className="space-y-1">
                                    <label className="text-xs font-bold text-slate-700">સત્તાવાર સ્ત્રોત / સંદર્ભ વિગત (Source Reference - Optional)</label>
                                    <input
                                        type="text"
                                        value={uploadSourceRef}
                                        onChange={(e) => setUploadSourceRef(e.target.value)}
                                        placeholder="દા.ત. ASR 2011 Final / Garvi Portal Notification"
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white focus:border-blue-600 outline-none"
                                    />
                                </div>
                            </div>

                            {/* File Input */}
                            <div className="border-2 border-dashed border-slate-200 rounded-2xl p-6 text-center space-y-2 hover:border-blue-500 transition cursor-pointer">
                                <input
                                    type="file"
                                    accept=".pdf"
                                    onChange={(e) => setUploadFile(e.target.files[0] || null)}
                                    className="hidden"
                                    id="jantri-file-input"
                                />
                                <label htmlFor="jantri-file-input" className="cursor-pointer space-y-1 block">
                                    <div className="text-3xl">📄</div>
                                    <div className="text-xs font-black text-blue-900">
                                        {uploadFile ? uploadFile.name : 'જંત્રી PDF પસંદ કરવા માટે અહીં ક્લિક કરો'}
                                    </div>
                                    <div className="text-[11px] text-slate-400">
                                        મહત્તમ ૫૦૦ MB • હજારો પાના ધરાવતી સરકારી પીડીએફ ફાઈલો પણ સપોર્ટેડ છે
                                    </div>
                                </label>
                            </div>

                            {/* Force Duplicate Checkbox */}
                            <div className="flex items-center gap-2">
                                <input
                                    type="checkbox"
                                    id="force-dup-check"
                                    checked={forceDuplicate}
                                    onChange={(e) => setForceDuplicate(e.target.checked)}
                                    className="rounded border-slate-300 text-blue-900 focus:ring-blue-800"
                                />
                                <label htmlFor="force-dup-check" className="text-xs text-slate-600 font-bold cursor-pointer">
                                    ડુપ્લિકેટ ફાઇલ હોવા છતાં બળપૂર્વક પુનઃ અપલોડ કરો (Force re-upload if hash already exists)
                                </label>
                            </div>

                            {uploadError && (
                                <div className="text-xs text-rose-700 bg-rose-50 p-3.5 rounded-xl border border-rose-200 font-bold leading-relaxed">
                                    ⚠️ {uploadError}
                                </div>
                            )}

                            {uploadSuccess && (
                                <div className="text-xs text-emerald-700 bg-emerald-50 p-3.5 rounded-xl border border-emerald-200 font-bold">
                                    ✅ {uploadSuccess}
                                </div>
                            )}

                            <div className="flex justify-end">
                                <button
                                    type="submit"
                                    disabled={isUploading || !uploadFile}
                                    className="px-6 py-2.5 bg-blue-900 hover:bg-blue-800 text-white font-black text-xs rounded-xl transition shadow-xs disabled:opacity-50 flex items-center gap-2 cursor-pointer"
                                >
                                    {isUploading ? (
                                        <>
                                            <span className="animate-spin text-sm">⏳</span>
                                            <span>અપલોડ અને પ્રોસેસિંગ થઈ રહ્યું છે...</span>
                                        </>
                                    ) : (
                                        <>
                                            <span>🚀</span>
                                            <span>અપલોડ કરો અને સ્કેનિંગ શરૂ કરો</span>
                                        </>
                                    )}
                                </button>
                            </div>
                        </form>
                    </div>

                    {/* Uploaded Documents List */}
                    <div className="bg-white rounded-[28px] border border-slate-200 shadow-xs overflow-hidden">
                        <div className="p-5 border-b border-slate-100 flex items-center justify-between">
                            <div>
                                <h3 className="text-sm font-black text-slate-800">અપલોડ થયેલા જંત્રી દસ્તાવેજો (Uploaded Documents)</h3>
                                <p className="text-xs text-slate-400 mt-0.5">ફાઈલ સાઈઝ, કુલ પાના, SHA-256 હેશ અને સ્કેનિંગ સ્થિતિ</p>
                            </div>
                            <button
                                type="button"
                                onClick={loadDocuments}
                                className="text-xs text-blue-700 hover:text-blue-900 font-bold flex items-center gap-1 cursor-pointer"
                            >
                                <span>🔄</span>
                                <span>રિફ્રેશ</span>
                            </button>
                        </div>

                        {documents.length === 0 ? (
                            <div className="p-8 text-center text-xs text-slate-400 font-bold">
                                કોઈ જંત્રી પીડીએફ દસ્તાવેજ અપલોડ થયેલ નથી.
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-100">
                                        <tr>
                                            <th className="p-3.5">ID</th>
                                            <th className="p-3.5">શીર્ષક / ફાઈલ / SHA-256</th>
                                            <th className="p-3.5">જિલ્લો</th>
                                            <th className="p-3.5">વિસ્તાર / સંસ્થા / પ્રકાર</th>
                                            <th className="p-3.5">પાના</th>
                                            <th className="p-3.5">સ્કેન સ્થિતિ</th>
                                            <th className="p-3.5">ગામો</th>
                                            <th className="p-3.5">પ્રકાશન</th>
                                            <th className="p-3.5 text-right">ક્રિયાઓ</th>
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100">
                                        {documents.map(d => (
                                            <tr key={d.id} className="hover:bg-slate-50/70 transition">
                                                <td className="p-3.5 font-bold text-slate-400">#{d.id}</td>
                                                <td className="p-3.5 font-bold text-slate-800">
                                                    <div className="font-black text-slate-900">{d.title}</div>
                                                    <div className="text-[10px] text-slate-400 mt-0.5">{d.file_name} • {d.file_size_mb} MB</div>
                                                    {d.file_hash && (
                                                        <div className="text-[9px] text-slate-400 font-mono mt-0.5" title={d.file_hash}>
                                                            SHA-256: {d.file_hash.substring(0, 16)}...
                                                        </div>
                                                    )}
                                                </td>
                                                <td className="p-3.5 font-bold">{d.district_name_gu}</td>
                                                <td className="p-3.5 font-bold">
                                                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${d.area_type === 'CORPORATION' ? 'bg-purple-100 text-purple-800' :
                                                        d.area_type === 'NAGARPALIKA' ? 'bg-amber-100 text-amber-800' :
                                                            'bg-blue-100 text-blue-800'
                                                        }`}>
                                                        {d.area_type || 'RURAL'}
                                                    </span>
                                                    {d.local_body && (
                                                        <div className="text-[10px] text-slate-600 font-bold mt-0.5">🏢 {d.local_body}</div>
                                                    )}
                                                    <div className="text-[11px] text-slate-500 font-normal mt-0.5">{d.category_name_gu}</div>
                                                    {d.source_ref && (
                                                        <div className="text-[9px] text-slate-400 mt-0.5 font-mono truncate max-w-[150px]" title={d.source_ref}>
                                                            📋 {d.source_ref}
                                                        </div>
                                                    )}
                                                </td>
                                                <td className="p-3.5 font-bold">{d.scanned_pages} / {d.total_pages}</td>
                                                <td className="p-3.5">
                                                    <div>
                                                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${d.scan_status === 'COMPLETED' ? 'bg-emerald-100 text-emerald-800' :
                                                            d.scan_status === 'SCANNING' ? 'bg-blue-100 text-blue-800 animate-pulse' :
                                                                (d.scan_status === 'INTERRUPTED' || d.scan_status === 'PARTIAL') ? 'bg-amber-100 text-amber-800' :
                                                                    d.scan_status === 'FAILED' ? 'bg-rose-100 text-rose-800' : 'bg-slate-100 text-slate-700'
                                                            }`}>
                                                            {d.scan_status}
                                                        </span>
                                                        {d.error_message && (
                                                            <div className="text-[10px] text-rose-600 mt-1 max-w-xs truncate" title={d.error_message}>
                                                                {d.error_message}
                                                            </div>
                                                        )}
                                                    </div>
                                                </td>
                                                <td className="p-3.5 font-bold">
                                                    <span className="text-emerald-700 font-black">{d.approved_count}</span>
                                                    <span className="text-slate-400"> / {d.mappings_count}</span>
                                                </td>
                                                <td className="p-3.5">
                                                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${d.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                                                        }`}>
                                                        {d.is_published ? 'પ્રકાશિત' : 'ડ્રાફ્ટ'}
                                                    </span>
                                                </td>
                                                <td className="p-3.5 text-right space-x-1.5 whitespace-nowrap">
                                                    <button
                                                        type="button"
                                                        onClick={() => {
                                                            setReviewFilterDocId(d.id.toString());
                                                            setActiveSubTab('review');
                                                        }}
                                                        className="px-2.5 py-1 bg-blue-50 text-blue-700 hover:bg-blue-100 rounded-lg text-xs font-bold transition cursor-pointer"
                                                        title="ગામોની સમીક્ષા કરો"
                                                    >
                                                        🔍 સમીક્ષા
                                                    </button>
                                                    <button
                                                        type="button"
                                                        onClick={() => handleTriggerScan(d.id)}
                                                        className="px-2 py-1 bg-amber-50 text-amber-800 hover:bg-amber-100 rounded-lg text-xs font-bold transition cursor-pointer"
                                                        title="અધૂરું સ્કેન પુનઃ શરૂ કરો (Retry Scan)"
                                                    >
                                                        🔄 પુનઃ સ્કેન
                                                    </button>
                                                    <button
                                                        type="button"
                                                        onClick={() => handleDeleteDocument(d.id)}
                                                        className="px-2 py-1 bg-rose-50 text-rose-600 hover:bg-rose-100 rounded-lg text-xs font-bold transition cursor-pointer"
                                                        title="દસ્તાવેજ ડિલીટ કરો"
                                                    >
                                                        🗑️
                                                    </button>
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </div>

                </div>
            )}

            {activeSubTab === 'masters' && (
                <AdminJantriMasterTab
                    apiBase={apiBase}
                    getAuthHeaders={getAuthHeaders}
                    onMasterChanged={() => {
                        loadDistricts();
                        loadStats();
                        loadCoverage();
                        loadReviewMappings();
                    }}
                />
            )}

            {/* ═══════════════════════════════════════════════════════════════════ */}
            {/* SUBTAB 3: REVIEW, VALIDATION & PUBLISH WORKFLOW                    */}
            {/* ═══════════════════════════════════════════════════════════════════ */}
            {activeSubTab === 'review' && (
                <div className="space-y-5">

                    {/* Important Customer Visibility Notice */}
                    <div className="bg-indigo-50 border border-indigo-200 rounded-2xl p-4 text-xs font-bold text-indigo-900 flex items-center justify-between gap-3">
                        <div className="flex items-center gap-2">
                            <span className="text-base">ℹ️</span>
                            <span>
                                <strong>મહત્વની સૂચના:</strong> માત્ર 'મંજૂર' (Approved) અને ત્યારબાદ સ્પષ્ટ રીતે 'પ્રકાશિત' (Published) કરેલ ગામો જ હેલ્પ સેન્ટરમાં જાહેર જનતાને દેખાશે. અપ્રકાશિત ડ્રાફ્ટ ડેટા જાહેર ગ્રાહકો જોઈ શકતા નથી.
                            </span>
                        </div>
                    </div>

                    {/* Summary Metric Badges */}
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                        <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-2xs">
                            <div className="text-[11px] font-bold text-slate-500 uppercase">કુલ સમીક્ષા થયેલ</div>
                            <div className="text-xl font-black text-slate-900 mt-1">{reviewSummary.total_reviewed}</div>
                            <div className="text-[10px] text-slate-400">મંજૂર + અસ્વીકૃત</div>
                        </div>
                        <div className="bg-white p-3.5 rounded-2xl border border-amber-200 shadow-2xs">
                            <div className="text-[11px] font-bold text-amber-700 uppercase">બાકી સમીક્ષા (Pending)</div>
                            <div className="text-xl font-black text-amber-900 mt-1">{reviewSummary.total_pending}</div>
                            <div className="text-[10px] text-amber-600">ઓટો-ડિટેક્ટેડ ડ્રાફ્ટ</div>
                        </div>
                        <div className="bg-white p-3.5 rounded-2xl border border-blue-200 shadow-2xs">
                            <div className="text-[11px] font-bold text-blue-700 uppercase">મંજૂર થયેલ ડ્રાફ્ટ</div>
                            <div className="text-xl font-black text-blue-900 mt-1">{reviewSummary.total_approved}</div>
                            <div className="text-[10px] text-blue-600">પ્રકાશન માટે તૈયાર</div>
                        </div>
                        <div className="bg-white p-3.5 rounded-2xl border border-emerald-200 shadow-2xs">
                            <div className="text-[11px] font-bold text-emerald-700 uppercase">ગ્રાહકો માટે પ્રકાશિત</div>
                            <div className="text-xl font-black text-emerald-900 mt-1">{reviewSummary.total_published}</div>
                            <div className="text-[10px] text-emerald-600">સત્તાવાર લાઈવ</div>
                        </div>
                        <div className="bg-white p-3.5 rounded-2xl border border-rose-200 shadow-2xs col-span-2 sm:col-span-1">
                            <div className="text-[11px] font-bold text-rose-700 uppercase">અસ્વીકાર કરેલ (Rejected)</div>
                            <div className="text-xl font-black text-rose-900 mt-1">{reviewSummary.total_rejected}</div>
                            <div className="text-[10px] text-rose-600">સુધારણા જરૂરી</div>
                        </div>
                    </div>

                    {/* Filter and Action Bar */}
                    <div className="bg-white p-5 rounded-[28px] border border-slate-200 shadow-xs space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
                            <h3 className="text-sm font-black text-slate-800 flex items-center gap-2">
                                <span>🔍</span>
                                <span>વિલેજ મેપિંગ સમીક્ષા અને ચકાસણી (Validation & Review Dashboard)</span>
                            </h3>

                            <div className="flex flex-wrap items-center gap-2">
                                <button
                                    type="button"
                                    data-testid="export-excel-btn"
                                    disabled={isExportingExcel}
                                    onClick={handleExportExcel}
                                    className="px-3.5 py-1.5 bg-emerald-700 hover:bg-emerald-600 text-white font-black text-xs rounded-xl transition shadow-xs cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
                                >
                                    <span>{isExportingExcel ? '⌛' : '📊'}</span>
                                    <span>{isExportingExcel ? `નિકાસ ચાલુ છે (${reviewTotalCount})...` : `Export Excel (${reviewTotalCount})`}</span>
                                </button>

                                {selectedMappingIds.length > 0 ? (
                                    <div className="flex flex-wrap items-center gap-2">
                                        <span className="text-xs font-black bg-blue-100 text-blue-900 px-3 py-1.5 rounded-xl">
                                            📌 {selectedMappingIds.length} ગામ પસંદ કરેલ છે
                                        </span>
                                        <button
                                            type="button"
                                            disabled={isBatchProcessing}
                                            onClick={handleApproveSelected}
                                            className="px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white font-black text-xs rounded-xl transition shadow-xs cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
                                        >
                                            <span>{isBatchProcessing ? '⌛' : '✅'}</span>
                                            <span>પસંદ કરેલા મંજૂર કરો</span>
                                        </button>
                                        <button
                                            type="button"
                                            disabled={isBatchProcessing}
                                            onClick={handleRejectSelected}
                                            className="px-3.5 py-1.5 bg-rose-600 hover:bg-rose-500 text-white font-black text-xs rounded-xl transition shadow-xs cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
                                        >
                                            <span>{isBatchProcessing ? '⌛' : '❌'}</span>
                                            <span>અસ્વીકાર</span>
                                        </button>
                                        <button
                                            type="button"
                                            disabled={isBatchProcessing || isLoadingPublishPreview}
                                            onClick={handleOpenPublishPreview}
                                            className="px-3.5 py-1.5 bg-blue-900 hover:bg-blue-800 text-white font-black text-xs rounded-xl transition shadow-xs cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
                                        >
                                            <span>{isLoadingPublishPreview ? '⌛' : '🚀'}</span>
                                            <span>સુરક્ષિત પ્રકાશન (Publish Selected)</span>
                                        </button>
                                        <button
                                            type="button"
                                            disabled={isBatchProcessing}
                                            onClick={handleUnpublishSelected}
                                            className="px-3.5 py-1.5 bg-amber-600 hover:bg-amber-500 text-white font-black text-xs rounded-xl transition shadow-xs cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
                                        >
                                            <span>{isBatchProcessing ? '⌛' : '↩️'}</span>
                                            <span>અપ્રકાશિત કરો (Draft)</span>
                                        </button>
                                        <button
                                            type="button"
                                            disabled={isBatchProcessing}
                                            onClick={handleOpenBulkReassign}
                                            className="px-3.5 py-1.5 bg-violet-600 hover:bg-violet-500 text-white font-black text-xs rounded-xl transition shadow-xs cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
                                        >
                                            <span>🔄</span>
                                            <span>જિલ્લો/તાલુકો બદલો</span>
                                        </button>
                                        <button
                                            type="button"
                                            disabled={isBatchProcessing}
                                            onClick={handleClearSelection}
                                            className="px-2.5 py-1.5 text-slate-500 hover:text-slate-800 text-xs font-bold rounded-xl transition cursor-pointer disabled:opacity-50"
                                        >
                                            પસંદગી રદ
                                        </button>
                                    </div>
                                ) : (
                                    <div className="text-xs font-bold text-slate-400">
                                        કોષ્ટકમાંથી ગામો પસંદ કરી નિયંત્રિત મંજૂરી અથવા પ્રકાશન કરો.
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* Multi-level Filter Controls */}
                        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-3">
                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">દસ્તાવેજ</label>
                                <select
                                    value={reviewFilterDocId}
                                    onChange={(e) => { setReviewFilterDocId(e.target.value); setReviewPage(1); }}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                >
                                    <option value="">-- તમામ દસ્તાવેજો --</option>
                                    {documents.map(d => (
                                        <option key={d.id} value={d.id}>#{d.id} {d.title} ({d.district_name_gu})</option>
                                    ))}
                                </select>
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">વિસ્તાર પ્રકાર</label>
                                <select
                                    value={reviewFilterAreaType}
                                    onChange={(e) => { setReviewFilterAreaType(e.target.value); setReviewPage(1); }}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                >
                                    <option value="ALL">-- તમામ વિસ્તાર --</option>
                                    <option value="RURAL">Rural (ગ્રામ્ય)</option>
                                    <option value="NAGARPALIKA">Nagarpalika (નગરપાલિકા)</option>
                                    <option value="CORPORATION">Corporation / Authority</option>
                                </select>
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">જિલ્લો</label>
                                <select
                                    value={reviewFilterDistrictId}
                                    onChange={(e) => { setReviewFilterDistrictId(e.target.value); setReviewPage(1); }}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                >
                                    <option value="">-- તમામ જિલ્લા --</option>
                                    <option value="-1">⚠️ પેન્ડિંગ / અનમેપ્ડ જિલ્લો</option>
                                    {districts.map(d => (
                                        <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>
                                    ))}
                                </select>
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">તાલુકો</label>
                                <select
                                    value={reviewFilterTalukaId}
                                    onChange={(e) => { setReviewFilterTalukaId(e.target.value); setReviewPage(1); }}
                                    disabled={!reviewFilterDistrictId && reviewTalukas.length === 0}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none disabled:opacity-50"
                                >
                                    <option value="">-- તમામ તાલુકા --</option>
                                    {reviewTalukas.map(t => (
                                        <option key={t.id} value={t.id}>{t.name_gu} ({t.name_en})</option>
                                    ))}
                                </select>
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">TP સ્કીમ</label>
                                <input
                                    type="text"
                                    value={reviewFilterTpScheme}
                                    onChange={(e) => { setReviewFilterTpScheme(e.target.value); setReviewPage(1); }}
                                    placeholder="TP સ્કીમ દા.ત. 21..."
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                />
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">સંસ્થા / બોડી</label>
                                <input
                                    type="text"
                                    value={reviewFilterLocalBody}
                                    onChange={(e) => { setReviewFilterLocalBody(e.target.value); setReviewPage(1); }}
                                    placeholder="AMC / AUDA..."
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                />
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">મૂળ PDF જિલ્લો</label>
                                <input
                                    type="text"
                                    value={reviewFilterRawDistrict}
                                    onChange={(e) => { setReviewFilterRawDistrict(e.target.value); setReviewPage(1); }}
                                    placeholder="દા.ત. AHMEDABAD"
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                />
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">મૂળ PDF તાલુકો</label>
                                <input
                                    type="text"
                                    value={reviewFilterRawTaluka}
                                    onChange={(e) => { setReviewFilterRawTaluka(e.target.value); setReviewPage(1); }}
                                    placeholder="દા.ત. DASKROI / AMC"
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                />
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">જંત્રી પ્રકાર</label>
                                <select
                                    value={reviewFilterCategoryId}
                                    onChange={(e) => { setReviewFilterCategoryId(e.target.value); setReviewPage(1); }}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                >
                                    <option value="">-- તમામ પ્રકાર --</option>
                                    {categories.map(c => (
                                        <option key={c.id} value={c.id}>{c.name_gu}</option>
                                    ))}
                                </select>
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">વિશ્વાસપાત્રતા</label>
                                <select
                                    value={reviewFilterConfidence}
                                    onChange={(e) => { setReviewFilterConfidence(e.target.value); setReviewPage(1); }}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                >
                                    <option value="ALL">તમામ કક્ષા (All)</option>
                                    <option value="HIGH">HIGH (સંપૂર્ણ ખાતરી)</option>
                                    <option value="MEDIUM">MEDIUM (ટેબલ ચાલુ)</option>
                                    <option value="LOW">LOW (અચોક્કસ)</option>
                                </select>
                            </div>

                            <div>
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">સ્થિતિ</label>
                                <select
                                    value={reviewFilterStatus}
                                    onChange={(e) => { setReviewFilterStatus(e.target.value); setReviewPage(1); setSelectedMappingIds([]); }}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs font-bold focus:bg-white outline-none"
                                >
                                    <option value="ALL">તમામ સ્થિતિ</option>
                                    <option value="Auto-detected">ઓટો-ડિટેક્ટેડ</option>
                                    <option value="Pending Review">બાકી સમીક્ષા</option>
                                    <option value="Approved">મંજૂર (Approved)</option>
                                    <option value="Rejected">અસ્વીકૃત (Rejected)</option>
                                    <option value="PUBLISHED">પ્રકાશિત (Published)</option>
                                    <option value="UNPUBLISHED">અપ્રકાશિત (Draft)</option>
                                </select>
                            </div>

                            <div className="col-span-1 sm:col-span-2 md:col-span-4 lg:col-span-5">
                                <label className="text-[10px] font-bold text-slate-500 uppercase block mb-1">શોધ (Village, Locality, TP Scheme, FP, અથવા PDF પાનું નં.)</label>
                                <input
                                    type="text"
                                    value={reviewSearch}
                                    onChange={(e) => { setReviewSearch(e.target.value); setReviewPage(1); }}
                                    placeholder="ગામ / વિસ્તાર / TP સ્કીમ / સર્વે / પાનું નં. (દા.ત. 503)..."
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                />
                            </div>
                        </div>

                        {lastBulkBatch && (
                            <div className="flex flex-wrap items-center justify-between gap-2 bg-violet-50 border border-violet-200 rounded-2xl px-4 py-2.5 text-xs">
                                <div className="font-bold text-violet-950">
                                    🔄 છેલ્લું બલ્ક અસાઇનમેન્ટ: <span className="font-mono font-black">{lastBulkBatch.batch_id}</span> ({lastBulkBatch.updated_count} રેકોર્ડ્સ)
                                </div>
                                <button
                                    type="button"
                                    disabled={isRollingBackBatch}
                                    onClick={handleRollbackLastBulkBatch}
                                    className="px-3 py-1 bg-rose-600 hover:bg-rose-500 text-white font-black rounded-xl text-xs cursor-pointer disabled:opacity-50"
                                >
                                    {isRollingBackBatch ? 'પૂર્વવત થાય છે...' : '↩️ બલ્ક બેચ Undo કરો'}
                                </button>
                            </div>
                        )}
                    </div>

                    {/* Mappings Table */}
                    <div className="bg-white rounded-[28px] border border-slate-200 shadow-xs overflow-hidden">
                        {isLoadingMappings ? (
                            <div className="p-12 text-center text-xs font-bold text-slate-400">
                                મેપિંગ્સ લોડ થઈ રહ્યા છે...
                            </div>
                        ) : mappings.length === 0 ? (
                            <div className="p-12 text-center text-xs font-bold text-slate-400">
                                પસંદ કરેલ ફિલ્ટર મુજબ કોઈ વિલેજ મેપિંગ મળ્યું નથી.
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <table className="w-full text-left text-xs">
                                    <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-100">
                                        <tr>
                                            <th className="p-3.5 w-10 text-center">
                                                <input
                                                    type="checkbox"
                                                    checked={mappings.length > 0 && mappings.every(m => selectedMappingIds.includes(m.id))}
                                                    onChange={toggleSelectAllOnPage}
                                                    className="w-4 h-4 rounded text-blue-900 cursor-pointer"
                                                    title="વર્તમાન પેજના તમામ પસંદ કરો"
                                                />
                                            </th>
                                            <th className="p-3.5">ગામ / વિસ્તાર / TP સ્કીમ</th>
                                            <th className="p-3.5">તાલુકો / જિલ્લો / સંસ્થા</th>
                                            <th className="p-3.5">વિસ્તાર પ્રકાર / કેટેગરી</th>
                                            <th className="p-3.5">PDF પાના રેન્જ</th>
                                            <th className="p-3.5">સર્વે / FP / છાપેલ પાનું</th>
                                            <th className="p-3.5">વિશ્વાસપાત્રતા</th>
                                            <th className="p-3.5">ઓળખ પદ્ધતિ</th>
                                            <th className="p-3.5">સ્થિતિ</th>
                                            <th className="p-3.5">પ્રકાશન</th>
                                            <th className="p-3.5">સમીક્ષક / તારીખ</th>
                                            <th className="p-3.5 text-right">સમીક્ષા ક્રિયાઓ</th>
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100">
                                        {mappings.map(m => {
                                            const isSelected = selectedMappingIds.includes(m.id);
                                            return (
                                                <tr
                                                    key={m.id}
                                                    className={`transition ${isSelected ? 'bg-blue-50/70 font-semibold' : 'hover:bg-slate-50/70'}`}
                                                >
                                                    <td className="p-3.5 text-center">
                                                        <input
                                                            type="checkbox"
                                                            checked={isSelected}
                                                            onChange={() => toggleSelectMapping(m.id)}
                                                            className="w-4 h-4 rounded text-blue-900 cursor-pointer"
                                                        />
                                                    </td>
                                                    <td className="p-3.5 font-bold text-slate-900">
                                                        <div className="text-sm font-black">{m.village_name_gu || m.raw_village_name}</div>
                                                        {m.tp_scheme && (
                                                            <div className="text-[11px] text-purple-900 font-black mt-0.5 flex items-center gap-1">
                                                                <span>🏛️ TP:</span>
                                                                <span>{m.tp_scheme}</span>
                                                            </div>
                                                        )}
                                                        {m.raw_village_name !== m.village_name_gu && (
                                                            <div className="text-[10px] text-slate-500 font-mono">{m.raw_village_name}</div>
                                                        )}
                                                        {m.rate_details && Object.keys(m.rate_details).length > 0 && (
                                                            <div className="mt-1 flex flex-wrap gap-1">
                                                                {Object.entries(m.rate_details).slice(0, 3).map(([k, v]) => (
                                                                    <span key={k} className="text-[9px] bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded font-mono">
                                                                        {k}: ₹{v}
                                                                    </span>
                                                                ))}
                                                                {Object.keys(m.rate_details).length > 3 && (
                                                                    <span className="text-[9px] text-slate-400">+{Object.keys(m.rate_details).length - 3}</span>
                                                                )}
                                                            </div>
                                                        )}
                                                        {m.notes && <div className="text-[10px] text-slate-400 mt-0.5">{m.notes}</div>}
                                                    </td>
                                                    <td className="p-3.5 font-bold">
                                                        <div>{m.taluka_name_gu || m.raw_taluka_name}</div>
                                                        <div className="text-[10px] text-slate-600 flex items-center gap-1">
                                                            <span>{m.district_name_gu || 'અજ્ઞાત'}</span>
                                                            {!m.district_id && (
                                                                <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[9px] font-black">પેન્ડિંગ જિલ્લો</span>
                                                            )}
                                                        </div>
                                                        {(m.raw_district_name || m.raw_taluka_name) && (
                                                            <div className="text-[9px] text-slate-400 font-mono mt-0.5" title="મૂળ PDF જિલ્લો / તાલુકો">
                                                                PDF: {m.raw_district_name || '-'} / {m.raw_taluka_name || '-'}
                                                            </div>
                                                        )}
                                                        {m.local_body && (
                                                            <div className="text-[10px] text-amber-800 font-semibold mt-0.5">
                                                                🏢 {m.local_body}
                                                            </div>
                                                        )}
                                                    </td>
                                                    <td className="p-3.5 font-bold">
                                                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${m.area_type === 'CORPORATION' ? 'bg-purple-100 text-purple-800' :
                                                            m.area_type === 'NAGARPALIKA' ? 'bg-amber-100 text-amber-800' :
                                                                'bg-blue-100 text-blue-800'
                                                            }`}>
                                                            {m.area_type || 'RURAL'}
                                                        </span>
                                                        <div className="text-[11px] text-slate-600 mt-1">{m.category_name_gu}</div>
                                                    </td>
                                                    <td className="p-3.5 font-bold">
                                                        પાના {m.pdf_start_page} - {m.pdf_end_page} ({m.page_count} પાના)
                                                    </td>
                                                    <td className="p-3.5 text-slate-600 font-mono text-[11px]">
                                                        {m.fp_number && <div className="font-bold text-slate-800">FP: {m.fp_number}</div>}
                                                        {m.survey_numbers && <div className="truncate max-w-[120px] text-[10px]" title={m.survey_numbers}>સર્વે: {m.survey_numbers}</div>}
                                                        {m.printed_page_number && <div className="text-slate-400 text-[10px]">પાનું: {m.printed_page_number}</div>}
                                                        {!m.fp_number && !m.survey_numbers && !m.printed_page_number && '-'}
                                                    </td>
                                                    <td className="p-3.5">
                                                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${m.detection_confidence === 'HIGH' ? 'bg-emerald-100 text-emerald-800' :
                                                            m.detection_confidence === 'MEDIUM' ? 'bg-amber-100 text-amber-800' : 'bg-rose-100 text-rose-800'
                                                            }`}>
                                                            {m.detection_confidence}
                                                        </span>
                                                    </td>
                                                    <td className="p-3.5">
                                                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${m.detection_method === 'RapidOCR' ? 'bg-purple-100 text-purple-800' : 'bg-sky-100 text-sky-800'
                                                            }`}>
                                                            {m.detection_method || 'Native Text'}
                                                        </span>
                                                    </td>
                                                    <td className="p-3.5">
                                                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${m.approval_status === 'Approved' ? 'bg-emerald-100 text-emerald-800' :
                                                            m.approval_status === 'Auto-detected' ? 'bg-blue-100 text-blue-800' :
                                                                m.approval_status === 'Rejected' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'
                                                            }`}>
                                                            {m.approval_status}
                                                        </span>
                                                    </td>
                                                    <td className="p-3.5">
                                                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${m.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-500'
                                                            }`}>
                                                            {m.is_published ? 'પ્રકાશિત ✓' : 'ડ્રાફ્ટ'}
                                                        </span>
                                                    </td>
                                                    <td className="p-3.5 text-[11px] text-slate-500">
                                                        {m.reviewed_by ? (
                                                            <div>
                                                                <span className="font-bold text-slate-700">{m.reviewed_by}</span>
                                                                {m.reviewed_at && (
                                                                    <div className="text-[10px] text-slate-400">
                                                                        {new Date(m.reviewed_at).toLocaleDateString('gu-IN')}
                                                                    </div>
                                                                )}
                                                            </div>
                                                        ) : (
                                                            <span className="text-slate-400">-</span>
                                                        )}
                                                    </td>
                                                    <td className="p-3.5 text-right space-x-1 whitespace-nowrap">
                                                        <button
                                                            type="button"
                                                            disabled={processingActionId === m.id || isBatchProcessing}
                                                            onClick={() => setPreviewMapping(m)}
                                                            className="px-2 py-1 bg-slate-100 text-slate-700 hover:bg-slate-200 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                            title="PDF સ્લાઈસ પ્રીવ્યૂ જુઓ"
                                                        >
                                                            👁️
                                                        </button>
                                                        <button
                                                            type="button"
                                                            disabled={processingActionId === m.id || isBatchProcessing}
                                                            onClick={() => handleOpenAuditTrail(m)}
                                                            className="px-2 py-1 bg-amber-50 text-amber-800 hover:bg-amber-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                            title="ઓડિટ ટ્રેઇલ જુઓ (Audit History)"
                                                        >
                                                            🕒
                                                        </button>
                                                        <button
                                                            type="button"
                                                            disabled={processingActionId === m.id || isBatchProcessing}
                                                            onClick={() => handleOpenManualAssign(m)}
                                                            className="px-2 py-1 bg-violet-50 text-violet-700 hover:bg-violet-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                            title="માસ્ટર તાલુકો/ગામ મેન્યુઅલ અસાઇન કરો (Manual Master Mapping)"
                                                        >
                                                            🔗
                                                        </button>
                                                        <button
                                                            type="button"
                                                            disabled={processingActionId === m.id || isBatchProcessing}
                                                            onClick={() => handleOpenEdit(m)}
                                                            className="px-2 py-1 bg-blue-50 text-blue-700 hover:bg-blue-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                            title="મેપિંગ સુધારો"
                                                        >
                                                            ✏️
                                                        </button>
                                                        {m.approval_status !== 'Approved' && (
                                                            <button
                                                                type="button"
                                                                disabled={processingActionId === m.id || isBatchProcessing}
                                                                onClick={() => handleApproveMapping(m.id)}
                                                                className="px-2 py-1 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                                title="મંજૂર કરો (Approve)"
                                                            >
                                                                {processingActionId === m.id ? '⌛' : '✅'}
                                                            </button>
                                                        )}
                                                        {m.approval_status !== 'Rejected' && (
                                                            <button
                                                                type="button"
                                                                disabled={processingActionId === m.id || isBatchProcessing}
                                                                onClick={() => handleRejectMapping(m.id)}
                                                                className="px-2 py-1 bg-rose-50 text-rose-700 hover:bg-rose-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                                title="અસ્વીકૃત કરો (Reject)"
                                                            >
                                                                {processingActionId === m.id ? '⌛' : '❌'}
                                                            </button>
                                                        )}
                                                        {m.approval_status === 'Approved' && !m.is_published && (
                                                            <>
                                                                <button
                                                                    type="button"
                                                                    disabled={processingActionId === m.id || isBatchProcessing}
                                                                    onClick={() => handleRevertApprovalMapping(m)}
                                                                    className="px-2 py-1 bg-amber-50 text-amber-800 hover:bg-amber-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                                    title="મંજૂરી પૂર્વવત કરો (Revert to Pending Review)"
                                                                >
                                                                    ↩️
                                                                </button>
                                                                <button
                                                                    type="button"
                                                                    disabled={processingActionId === m.id || isBatchProcessing}
                                                                    onClick={() => handlePublishSingleMapping(m)}
                                                                    className="px-2 py-1 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                                    title="સુરક્ષિત પ્રકાશન કરો (Publish to Help Center)"
                                                                >
                                                                    {processingActionId === m.id ? '⌛' : '🚀'}
                                                                </button>
                                                            </>
                                                        )}
                                                        {m.is_published && (
                                                            <button
                                                                type="button"
                                                                disabled={processingActionId === m.id || isBatchProcessing}
                                                                onClick={() => handleUnpublishSingleMapping(m)}
                                                                className="px-2 py-1 bg-amber-50 text-amber-800 hover:bg-amber-100 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-40"
                                                                title="અપ્રકાશિત કરો (Unpublish back to Draft)"
                                                            >
                                                                {processingActionId === m.id ? '⌛' : '↩️'}
                                                            </button>
                                                        )}
                                                    </td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            </div>
                        )}

                        {/* Pagination Footer */}
                        {(mappings.length > 0 || reviewTotalCount > 0) && (
                            <div className="bg-slate-50 px-5 py-3.5 border-t border-slate-100 flex flex-col sm:flex-row items-center justify-between gap-3">
                                {/* Left: Record summary */}
                                <div className="flex items-center gap-3">
                                    <span className="text-xs font-bold text-slate-700">
                                        પૃષ્ઠ <span className="font-black text-slate-900">{reviewPage}</span> / {reviewTotalPages}
                                    </span>
                                    <span className="text-[11px] font-semibold text-slate-500 bg-slate-200/60 px-2.5 py-1 rounded-lg">
                                        કુલ {reviewTotalCount.toLocaleString('gu-IN')} રેકોર્ડ્સ
                                    </span>
                                    {isLoadingMappings && (
                                        <span className="text-xs font-bold text-blue-600 animate-pulse flex items-center gap-1">
                                            <span>🔄</span> લોડિંગ...
                                        </span>
                                    )}
                                </div>

                                {/* Center / Right: Page Size Selector & Navigation Controls */}
                                <div className="flex flex-wrap items-center gap-2 sm:gap-3">
                                    {/* Page size dropdown */}
                                    <div className="flex items-center gap-1.5">
                                        <label className="text-[11px] font-bold text-slate-500 whitespace-nowrap">પૃષ્ઠ દીઠ:</label>
                                        <select
                                            value={reviewPageSize}
                                            onChange={(e) => {
                                                const newSize = Number(e.target.value);
                                                setReviewPageSize(newSize);
                                                setReviewPage(1);
                                            }}
                                            className="bg-white border border-slate-200 text-slate-800 text-xs font-bold rounded-xl px-2.5 py-1.5 focus:border-blue-500 focus:outline-none cursor-pointer"
                                        >
                                            <option value={100}>100 / પૃષ્ઠ</option>
                                            <option value={200}>200 / પૃષ્ઠ</option>
                                            <option value={400}>400 / પૃષ્ઠ</option>
                                        </select>
                                    </div>

                                    {/* Navigation Buttons: First, Previous, Next, Last */}
                                    <div className="flex items-center gap-1">
                                        <button
                                            type="button"
                                            disabled={reviewPage <= 1 || isLoadingMappings}
                                            onClick={() => setReviewPage(1)}
                                            className="px-2.5 py-1.5 bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 rounded-xl text-xs font-bold disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer transition shadow-2xs"
                                            title="પ્રથમ પૃષ્ઠ (First Page)"
                                        >
                                            |&larr; પ્રથમ
                                        </button>
                                        <button
                                            type="button"
                                            disabled={reviewPage <= 1 || isLoadingMappings}
                                            onClick={() => setReviewPage(p => Math.max(1, p - 1))}
                                            className="px-3 py-1.5 bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 rounded-xl text-xs font-bold disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer transition shadow-2xs"
                                            title="પાછળ (Previous Page)"
                                        >
                                            &larr; પાછળ
                                        </button>
                                        <button
                                            type="button"
                                            disabled={reviewPage >= reviewTotalPages || isLoadingMappings}
                                            onClick={() => setReviewPage(p => Math.min(reviewTotalPages, p + 1))}
                                            className="px-3 py-1.5 bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 rounded-xl text-xs font-bold disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer transition shadow-2xs"
                                            title="આગળ (Next Page)"
                                        >
                                            આગળ &rarr;
                                        </button>
                                        <button
                                            type="button"
                                            disabled={reviewPage >= reviewTotalPages || isLoadingMappings}
                                            onClick={() => setReviewPage(reviewTotalPages)}
                                            className="px-2.5 py-1.5 bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 rounded-xl text-xs font-bold disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer transition shadow-2xs"
                                            title="છેલ્લું પૃષ્ઠ (Last Page)"
                                        >
                                            છેલ્લું &rarr;|
                                        </button>
                                    </div>
                                </div>
                            </div>
                        )}
                    </div>

                </div>
            )}

            {/* ─── MODAL 1: PREVIEW PDF SLICE ───────────────────────────────── */}
            {previewMapping && (
                <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-[200] p-4">
                    <div className="bg-white rounded-[28px] shadow-2xl w-full max-w-4xl max-h-[90vh] flex flex-col overflow-hidden border border-slate-200 animate-fade-in">
                        <div className="p-4 sm:p-5 bg-slate-900 text-white flex items-center justify-between">
                            <div>
                                <h3 className="text-sm font-black">
                                    ગામ પ્રીવ્યૂ: {previewMapping.village_name_gu || previewMapping.raw_village_name} ({previewMapping.taluka_name_gu})
                                </h3>
                                <div className="text-[11px] text-slate-300">
                                    પાના {previewMapping.pdf_start_page} થી {previewMapping.pdf_end_page} (કુલ {previewMapping.page_count} પાના)
                                </div>
                            </div>
                            <button
                                type="button"
                                onClick={() => setPreviewMapping(null)}
                                className="text-slate-400 hover:text-white text-xl px-2 cursor-pointer"
                            >
                                ✕
                            </button>
                        </div>
                        <div className="flex-1 p-2 bg-slate-100">
                            <iframe
                                src={`${previewMapping.preview_url.startsWith('http') ? '' : apiBase}${previewMapping.preview_url}${previewMapping.preview_url.includes('?') ? '&' : '?'}token=${getAuthToken()}#toolbar=1`}
                                title="Village Jantri Preview"
                                className="w-full h-[600px] border-0 rounded-xl"
                            />
                        </div>
                    </div>
                </div>
            )}

            {/* ─── MODAL 2: EDIT MAPPING ────────────────────────────────────── */}
            {editMapping && (
                <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-[200] p-4">
                    <div className="bg-white rounded-[28px] shadow-2xl w-full max-w-lg p-6 space-y-4 border border-slate-200 animate-fade-in max-h-[90vh] overflow-y-auto">
                        <div className="border-b border-slate-100 pb-3 flex items-center justify-between">
                            <h3 className="text-sm font-black text-slate-800">
                                વિલેજ મેપિંગ સુધારો (Edit Village Mapping #{editMapping.id})
                            </h3>
                            <button
                                type="button"
                                onClick={() => { setEditMapping(null); setPendingRangePreview(null); }}
                                className="text-slate-400 hover:text-slate-700 text-xl cursor-pointer"
                            >
                                ✕
                            </button>
                        </div>

                        {pendingRangePreview ? (
                            <div className="space-y-4 p-4 bg-amber-50 rounded-2xl border border-amber-200 animate-fade-in">
                                <div className="flex items-start gap-3">
                                    <span className="text-2xl">⚠️</span>
                                    <div className="space-y-1">
                                        <h4 className="text-sm font-black text-amber-900">
                                            રેન્જ સુધારો પૂર્વાવલોકન અને પુષ્ટિ (Confirmation Required)
                                        </h4>
                                        <p className="text-xs text-amber-800 leading-relaxed font-bold">
                                            તમે આ સુધારો પાના <strong>{pendingRangePreview.target_range.start_page}</strong> થી <strong>{pendingRangePreview.target_range.end_page}</strong> સુધી લાગુ કરી રહ્યા છો. શું તમે આગળ વધવા માંગો છો?
                                        </p>
                                    </div>
                                </div>

                                <div className="bg-white p-3.5 rounded-xl border border-amber-100 text-xs space-y-2">
                                    <div className="flex justify-between border-b border-slate-100 pb-1.5">
                                        <span className="text-slate-500 font-bold">લક્ષ્ય ગામ:</span>
                                        <span className="font-black text-slate-800">{pendingRangePreview.new_village_name}</span>
                                    </div>
                                    <div className="flex justify-between border-b border-slate-100 pb-1.5">
                                        <span className="text-slate-500 font-bold">તાલુકો / જિલ્લો:</span>
                                        <span className="font-black text-slate-800">{pendingRangePreview.taluka_name} ({pendingRangePreview.district_name})</span>
                                    </div>
                                    <div className="flex justify-between border-b border-slate-100 pb-1.5">
                                        <span className="text-slate-500 font-bold">અસરગ્રસ્ત પાના રેન્જ:</span>
                                        <span className="font-black text-blue-900">પાના {pendingRangePreview.target_range.start_page} થી {pendingRangePreview.target_range.end_page} (કુલ {(pendingRangePreview.target_range.end_page - pendingRangePreview.target_range.start_page) + 1} પાના)</span>
                                    </div>
                                    <div className="flex justify-between">
                                        <span className="text-slate-500 font-bold">પ્રભાવિત મેપિંગ્સ:</span>
                                        <span className="font-bold text-slate-700">{pendingRangePreview.affected_mappings_count} મેપિંગ(્સ)</span>
                                    </div>
                                </div>

                                <div className="text-[11px] text-slate-500 font-bold">
                                    ℹ️ આ સુધારો માત્ર પસંદ કરેલ પાના રેન્જ પર જ કડકાઈથી લાગુ થશે. સંબંધિત ન હોય તેવા અન્ય પાનાઓ યથાવત રહેશે.
                                </div>

                                <div className="flex justify-end gap-2 pt-2">
                                    <button
                                        type="button"
                                        onClick={() => setPendingRangePreview(null)}
                                        className="px-4 py-2 bg-slate-200 hover:bg-slate-300 text-slate-700 rounded-xl text-xs font-bold transition cursor-pointer"
                                    >
                                        પાછળ જાઓ (Cancel)
                                    </button>
                                    <button
                                        type="button"
                                        disabled={isSavingEdit}
                                        onClick={handleConfirmApplyEdit}
                                        className="px-5 py-2 bg-emerald-700 hover:bg-emerald-600 text-white rounded-xl text-xs font-black transition cursor-pointer flex items-center gap-1.5"
                                    >
                                        {isSavingEdit ? (
                                            <>
                                                <span className="animate-spin text-sm">⏳</span>
                                                <span>સાચવી રહ્યું છે...</span>
                                            </>
                                        ) : (
                                            <>
                                                <span>✓</span>
                                                <span>ખાતરી કરો અને લાગુ કરો</span>
                                            </>
                                        )}
                                    </button>
                                </div>
                            </div>
                        ) : (
                            <form onSubmit={handleRequestSaveEdit} className="space-y-3">
                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">વિસ્તાર પ્રકાર (Area Type)</label>
                                        <select
                                            value={editForm.area_type || 'RURAL'}
                                            onChange={(e) => setEditForm(p => ({ ...p, area_type: e.target.value }))}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        >
                                            <option value="RURAL">Rural (ગ્રામ્ય)</option>
                                            <option value="NAGARPALIKA">Nagarpalika (નગરપાલિકા)</option>
                                            <option value="CORPORATION">Corporation / Authority</option>
                                        </select>
                                    </div>
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">
                                            સ્થાનિક સંસ્થા (Local Body) {editForm.area_type !== 'RURAL' && <span className="text-rose-500">*</span>}
                                        </label>
                                        <input
                                            type="text"
                                            value={editForm.local_body || ''}
                                            onChange={(e) => setEditForm(p => ({ ...p, local_body: e.target.value }))}
                                            placeholder="દા.ત. AMC, AUDA, AMRELI NAGARPALIKA"
                                            required={editForm.area_type !== 'RURAL'}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        />
                                    </div>
                                </div>

                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">વિસ્તાર પેટા-પ્રકાર (Area Subtype)</label>
                                        <select
                                            value={editForm.area_sub_type || 'VILLAGE'}
                                            onChange={(e) => setEditForm(p => ({ ...p, area_sub_type: e.target.value }))}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        >
                                            <option value="VILLAGE">Village (ગામ)</option>
                                            <option value="ZONE">Zone / Ward (ઝોન / વોર્ડ)</option>
                                            <option value="TIKA">Tika (ટીકા)</option>
                                            <option value="LOCALITY">Locality / Area (વિસ્તાર)</option>
                                            <option value="CITY_SURVEY_ZONE">City Survey Zone</option>
                                            <option value="TP_SCHEME">TP Scheme</option>
                                        </select>
                                    </div>
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">ઝોન / ટીકા / વોર્ડ (Zone / Tika / Ward)</label>
                                        <input
                                            type="text"
                                            value={editForm.ward_name || ''}
                                            onChange={(e) => setEditForm(p => ({ ...p, ward_name: e.target.value }))}
                                            placeholder="દા.ત. W/0/1, TIKA:1/1"
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        />
                                    </div>
                                </div>

                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">જિલ્લો (District)</label>
                                        <select
                                            value={editForm.district_id}
                                            onChange={(e) => {
                                                const dId = e.target.value;
                                                setEditForm(p => ({ ...p, district_id: dId, taluka_id: '' }));
                                                loadTalukasForDistrict(dId);
                                            }}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        >
                                            <option value="">-- જિલ્લો પસંદ કરો --</option>
                                            {districts.map(d => (
                                                <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en})</option>
                                            ))}
                                        </select>
                                    </div>
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">
                                            તાલુકો (Taluka) {editForm.area_type === 'RURAL' ? <span className="text-rose-500">*</span> : <span className="text-slate-400">(વૈકલ્પિક)</span>}
                                        </label>
                                        <select
                                            value={editForm.taluka_id}
                                            onChange={(e) => setEditForm(p => ({ ...p, taluka_id: e.target.value }))}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                            required={editForm.area_type === 'RURAL'}
                                        >
                                            <option value="">-- તાલુકો પસંદ કરો --</option>
                                            {editTalukas.map(t => (
                                                <option key={t.id} value={t.id}>{t.name_gu} ({t.name_en})</option>
                                            ))}
                                        </select>
                                    </div>
                                </div>

                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">ગામ / વિસ્તાર (Village / Area Name)</label>
                                        <input
                                            type="text"
                                            value={editForm.raw_village_name}
                                            onChange={(e) => setEditForm(p => ({ ...p, raw_village_name: e.target.value }))}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                            required
                                        />
                                    </div>
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">TP સ્કીમ (TP Scheme)</label>
                                        <input
                                            type="text"
                                            value={editForm.tp_scheme || ''}
                                            onChange={(e) => setEditForm(p => ({ ...p, tp_scheme: e.target.value }))}
                                            placeholder="દા.ત. FINAL T.P.S. NO - 21"
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        />
                                    </div>
                                </div>

                                <div className="grid grid-cols-2 gap-3">
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">શરૂઆત પાનું (Start Page)</label>
                                        <input
                                            type="number"
                                            min="1"
                                            value={editForm.pdf_start_page}
                                            onChange={(e) => setEditForm(p => ({ ...p, pdf_start_page: parseInt(e.target.value) || 1 }))}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                            required
                                        />
                                    </div>
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">અંતિમ પાનું (End Page)</label>
                                        <input
                                            type="number"
                                            min="1"
                                            value={editForm.pdf_end_page}
                                            onChange={(e) => setEditForm(p => ({ ...p, pdf_end_page: parseInt(e.target.value) || 1 }))}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                            required
                                        />
                                    </div>
                                </div>

                                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">છાપેલ પાના નં.</label>
                                        <input
                                            type="text"
                                            value={editForm.printed_page_number}
                                            onChange={(e) => setEditForm(p => ({ ...p, printed_page_number: e.target.value }))}
                                            placeholder="દા.ત. 12, 13"
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        />
                                    </div>
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">FP નંબર</label>
                                        <input
                                            type="text"
                                            value={editForm.fp_number || ''}
                                            onChange={(e) => setEditForm(p => ({ ...p, fp_number: e.target.value }))}
                                            placeholder="દા.ત. 102/1"
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        />
                                    </div>
                                    <div>
                                        <label className="text-xs font-bold text-slate-700 block mb-1">સર્વે નંબર(્સ)</label>
                                        <input
                                            type="text"
                                            value={editForm.survey_numbers || ''}
                                            onChange={(e) => setEditForm(p => ({ ...p, survey_numbers: e.target.value }))}
                                            placeholder="દા.ત. 45, 46/1"
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                        />
                                    </div>
                                </div>

                                <div>
                                    <label className="text-xs font-bold text-slate-700 block mb-1">મંજૂરી સ્થિતિ (Status)</label>
                                    <select
                                        value={editForm.approval_status}
                                        onChange={(e) => setEditForm(p => ({ ...p, approval_status: e.target.value }))}
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                    >
                                        <option value="Approved">મંજૂર (Approved)</option>
                                        <option value="Auto-detected">ઓટો-ડિટેક્ટેડ (Auto-detected)</option>
                                        <option value="Pending Review">બાકી સમીક્ષા (Pending Review)</option>
                                        <option value="Rejected">અસ્વીકૃત (Rejected)</option>
                                    </select>
                                </div>

                                <div>
                                    <label className="text-xs font-bold text-slate-700 block mb-1">નોંધ (Notes)</label>
                                    <textarea
                                        value={editForm.notes}
                                        onChange={(e) => setEditForm(p => ({ ...p, notes: e.target.value }))}
                                        rows={2}
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold focus:bg-white outline-none"
                                    />
                                </div>

                                <div className="flex justify-end gap-2 pt-2">
                                    <button
                                        type="button"
                                        onClick={() => setEditMapping(null)}
                                        className="px-4 py-2 bg-slate-100 text-slate-700 rounded-xl text-xs font-bold cursor-pointer"
                                    >
                                        રદ કરો
                                    </button>
                                    <button
                                        type="submit"
                                        disabled={isSavingEdit}
                                        className="px-5 py-2 bg-blue-900 hover:bg-blue-800 text-white rounded-xl text-xs font-black transition cursor-pointer flex items-center gap-1.5"
                                    >
                                        {isSavingEdit ? (
                                            <>
                                                <span className="animate-spin text-sm">⏳</span>
                                                <span>ચકાસણી...</span>
                                            </>
                                        ) : (
                                            <>
                                                <span>🔍</span>
                                                <span>ચકાસો અને સાચવો</span>
                                            </>
                                        )}
                                    </button>
                                </div>
                            </form>
                        )}
                    </div>
                </div>
            )}

            {/* ─── MODAL 3: CONTROLLED PUBLISH PREVIEW & CONFIRMATION ─────── */}
            {isPublishPreviewOpen && publishPreviewData && (
                <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-[200] p-4">
                    <div className="bg-white rounded-[28px] shadow-2xl w-full max-w-2xl max-h-[90vh] flex flex-col overflow-hidden border border-slate-200 animate-fade-in">
                        <div className="p-4 sm:p-5 bg-blue-950 text-white flex items-center justify-between">
                            <div>
                                <h3 className="text-sm font-black flex items-center gap-2">
                                    <span>🚀</span>
                                    <span>સુરક્ષિત પ્રકાશન પૂર્વાવલોકન અને પુષ્ટિ (Controlled Publishing)</span>
                                </h3>
                                <div className="text-[11px] text-blue-200">
                                    ગ્રાહકો માટે જાહેર જનતા સમક્ષ પ્રકાશન કરતાં પહેલાં ગામોની કક્ષા ચકાસો.
                                </div>
                            </div>
                            <button
                                type="button"
                                onClick={() => { setIsPublishPreviewOpen(false); setPublishPreviewData(null); }}
                                className="text-slate-400 hover:text-white text-xl px-2 cursor-pointer"
                            >
                                ✕
                            </button>
                        </div>

                        <div className="flex-1 p-5 overflow-y-auto space-y-4">
                            {/* Summary count pills */}
                            <div className="grid grid-cols-2 gap-3">
                                <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-3">
                                    <div className="text-[11px] font-bold text-emerald-800 uppercase">પ્રકાશિત થવા યોગ્ય (Eligible)</div>
                                    <div className="text-2xl font-black text-emerald-950 mt-0.5">{publishPreviewData.eligible_count} ગામ</div>
                                    <div className="text-[10px] text-emerald-700">મંજૂર થયેલ અને HIGH/MEDIUM કક્ષા</div>
                                </div>
                                <div className="bg-rose-50 border border-rose-200 rounded-2xl p-3">
                                    <div className="text-[11px] font-bold text-rose-800 uppercase">અયોગ્ય / બાકી (Ineligible / Blocked)</div>
                                    <div className="text-2xl font-black text-rose-950 mt-0.5">{publishPreviewData.ineligible_count} ગામ</div>
                                    <div className="text-[10px] text-rose-700">LOW કક્ષા અથવા મંજૂર ન થયેલ</div>
                                </div>
                            </div>

                            {/* Ineligible warning banner */}
                            {publishPreviewData.ineligible_count > 0 && (
                                <div className="p-3.5 bg-rose-50 border border-rose-200 rounded-2xl text-xs space-y-2">
                                    <div className="font-bold text-rose-900 flex items-center gap-1.5">
                                        <span>⚠️</span>
                                        <span>નીચે દર્શાવેલ ગામો સીધા પ્રકાશિત કરી શકાતા નથી:</span>
                                    </div>
                                    <div className="space-y-1">
                                        {publishPreviewData.ineligible.map(item => (
                                            <div key={item.id} className="text-[11px] text-rose-800 bg-white/70 p-2 rounded-lg border border-rose-100 flex items-center justify-between">
                                                <span className="font-bold">{item.village_name_gu} ({item.taluka_name_gu})</span>
                                                <span className="text-rose-600 font-semibold">{item.reason}</span>
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            )}

                            {/* Eligible list */}
                            {publishPreviewData.eligible_count > 0 ? (
                                <div className="space-y-2">
                                    <div className="text-xs font-black text-slate-800">
                                        પ્રકાશિત થનારા ગામોની યાદી:
                                    </div>
                                    <div className="border border-slate-200 rounded-2xl overflow-hidden text-xs">
                                        <table className="w-full text-left">
                                            <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-100">
                                                <tr>
                                                    <th className="p-2.5">ગામનું નામ</th>
                                                    <th className="p-2.5">તાલુકો</th>
                                                    <th className="p-2.5">પ્રકાર</th>
                                                    <th className="p-2.5">પાના</th>
                                                    <th className="p-2.5">કક્ષા</th>
                                                </tr>
                                            </thead>
                                            <tbody className="divide-y divide-slate-100">
                                                {publishPreviewData.eligible.map(item => (
                                                    <tr key={item.id} className="hover:bg-slate-50">
                                                        <td className="p-2.5 font-bold text-slate-900">{item.village_name_gu}</td>
                                                        <td className="p-2.5 font-medium">{item.taluka_name_gu}</td>
                                                        <td className="p-2.5 text-blue-900">{item.category_name_gu}</td>
                                                        <td className="p-2.5 font-mono">{item.pdf_start_page}-{item.pdf_end_page}</td>
                                                        <td className="p-2.5">
                                                            <span className="bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded-full text-[10px] font-black">
                                                                {item.confidence}
                                                            </span>
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                            ) : (
                                <div className="p-6 text-center text-xs font-bold text-slate-500 bg-slate-50 rounded-2xl">
                                    પસંદ કરેલ કોઈ પણ ગામ પ્રકાશિત કરવા યોગ્ય નથી. કૃપા કરીને પહેલા તેને 'Approved' કરો.
                                </div>
                            )}
                        </div>

                        <div className="p-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
                            <div className="text-[11px] text-slate-500 font-bold">
                                ℹ️ પ્રકાશન પછી આ ગામો હેલ્પ સેન્ટરમાં જાહેર જનતા માટે ઉપલબ્ધ બનશે.
                            </div>
                            <div className="flex items-center gap-2">
                                <button
                                    type="button"
                                    onClick={() => { setIsPublishPreviewOpen(false); setPublishPreviewData(null); }}
                                    className="px-4 py-2 bg-slate-200 hover:bg-slate-300 text-slate-700 text-xs font-bold rounded-xl cursor-pointer"
                                >
                                    રદ કરો (Cancel)
                                </button>
                                <button
                                    type="button"
                                    disabled={publishPreviewData.eligible_count === 0}
                                    onClick={handleConfirmPublish}
                                    className="px-5 py-2 bg-blue-900 hover:bg-blue-800 disabled:opacity-50 text-white text-xs font-black rounded-xl transition shadow-xs cursor-pointer flex items-center gap-1.5"
                                >
                                    <span>🚀</span>
                                    <span>ખાતરી કરો અને પ્રકાશિત કરો ({publishPreviewData.eligible_count} ગામ)</span>
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            )}

            {/* ─── MODAL 4: AUDIT TRAIL MODAL ───────────────────────────────── */}
            {auditTrailMapping && (
                <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-[200] p-4">
                    <div className="bg-white rounded-[28px] shadow-2xl w-full max-w-xl max-h-[90vh] flex flex-col overflow-hidden border border-slate-200 animate-fade-in">
                        <div className="p-4 sm:p-5 bg-slate-900 text-white flex items-center justify-between">
                            <div>
                                <h3 className="text-sm font-black flex items-center gap-2">
                                    <span>🕒</span>
                                    <span>ઓડિટ હિસ્ટ્રી (Audit Trail): {auditTrailMapping.village_name_gu || auditTrailMapping.raw_village_name}</span>
                                </h3>
                                <div className="text-[11px] text-slate-300">
                                    {auditTrailMapping.taluka_name_gu} ({auditTrailMapping.district_name_gu}) • પાના {auditTrailMapping.pdf_start_page}-{auditTrailMapping.pdf_end_page}
                                </div>
                            </div>
                            <button
                                type="button"
                                onClick={() => { setAuditTrailMapping(null); setAuditTrailData(null); }}
                                className="text-slate-400 hover:text-white text-xl px-2 cursor-pointer"
                            >
                                ✕
                            </button>
                        </div>

                        <div className="p-5 flex-1 overflow-y-auto space-y-4 text-xs">
                            {/* Current Summary Status */}
                            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-slate-50 p-3.5 rounded-2xl border border-slate-200">
                                <div>
                                    <div className="text-[10px] text-slate-400 font-bold uppercase">વર્તમાન સ્થિતિ</div>
                                    <div className="font-black text-slate-800 mt-0.5">{auditTrailMapping.approval_status}</div>
                                </div>
                                <div>
                                    <div className="text-[10px] text-slate-400 font-bold uppercase">પ્રકાશન સ્થિતિ</div>
                                    <div className="font-black text-slate-800 mt-0.5">{auditTrailMapping.is_published ? 'પ્રકાશિત ✓' : 'ડ્રાફ્ટ'}</div>
                                </div>
                                <div>
                                    <div className="text-[10px] text-slate-400 font-bold uppercase">સમીક્ષક (Reviewed By)</div>
                                    <div className="font-black text-slate-800 mt-0.5">{auditTrailData?.reviewed_by || auditTrailMapping.reviewed_by || '-'}</div>
                                </div>
                                <div>
                                    <div className="text-[10px] text-slate-400 font-bold uppercase">પ્રકાશક (Published By)</div>
                                    <div className="font-black text-slate-800 mt-0.5">{auditTrailData?.published_by || auditTrailMapping.published_by || '-'}</div>
                                </div>
                            </div>

                            {/* Logs list */}
                            <div className="space-y-2">
                                <div className="font-black text-slate-800 flex items-center gap-1.5">
                                    <span>📜</span>
                                    <span>સમયાનુક્રમિક લૉગ્સ (Audit Action History):</span>
                                </div>

                                {isLoadingAuditTrail ? (
                                    <div className="p-8 text-center text-slate-400 font-bold">
                                        ઓડિટ ડેટા લોડ થઈ રહ્યો છે...
                                    </div>
                                ) : !auditTrailData || !auditTrailData.audit_logs || auditTrailData.audit_logs.length === 0 ? (
                                    <div className="p-6 text-center text-slate-400 bg-slate-50 rounded-2xl border border-slate-200">
                                        આ ગામ માટે હજુ સુધી કોઈ સ્પષ્ટ મેન્યુઅલ ક્રિયા નોંધાયેલ નથી. મૂળ સ્કેન ઓટો-ડિટેક્ટેડ છે.
                                    </div>
                                ) : (
                                    <div className="space-y-2">
                                        {auditTrailData.audit_logs.map(log => (
                                            <div key={log.id} className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs space-y-1">
                                                <div className="flex items-center justify-between">
                                                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${log.action === 'PUBLISHED' ? 'bg-blue-100 text-blue-900' :
                                                        log.action === 'APPROVED' ? 'bg-emerald-100 text-emerald-900' :
                                                            log.action === 'REJECTED' ? 'bg-rose-100 text-rose-900' :
                                                                'bg-amber-100 text-amber-900'
                                                        }`}>
                                                        {log.action}
                                                    </span>
                                                    <span className="text-[11px] text-slate-400">
                                                        {new Date(log.created_at).toLocaleString('gu-IN')}
                                                    </span>
                                                </div>
                                                <div className="text-slate-800 font-medium">
                                                    {log.details || log.action}
                                                </div>
                                                <div className="text-[10px] text-slate-400 font-mono">
                                                    કર્મચારી / એડમિન: <strong>{log.performed_by}</strong>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        </div>

                        <div className="p-4 bg-slate-50 border-t border-slate-200 text-right">
                            <button
                                type="button"
                                onClick={() => { setAuditTrailMapping(null); setAuditTrailData(null); }}
                                className="px-4 py-2 bg-slate-900 text-white rounded-xl text-xs font-bold cursor-pointer"
                            >
                                બંધ કરો
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* ─── MODAL 6: MANUAL MASTER ASSIGNMENT & PDF PREVIEW (Phase 27C.21) ───────── */}
            {manualAssignMapping && (
                <div className="fixed inset-0 bg-slate-900/65 backdrop-blur-sm flex items-center justify-center z-[210] p-3 sm:p-4">
                    <div className="bg-white rounded-[28px] shadow-2xl w-full max-w-6xl max-h-[92vh] flex flex-col overflow-hidden border border-slate-200 animate-fade-in">
                        <div className="p-4 sm:p-5 bg-slate-900 text-white flex items-center justify-between gap-3">
                            <div>
                                <h3 className="text-sm sm:text-base font-black">
                                    🔗 મેન્યુઅલ માસ્ટર મેપિંગ (Manual Master Assignment) — #{manualAssignMapping.id}
                                </h3>
                                <div className="text-[11px] text-slate-300 mt-0.5">
                                    દસ્તાવેજ #{manualAssignMapping.document_id} • પાના {manualAssignMapping.pdf_start_page} થી {manualAssignMapping.pdf_end_page}
                                    {manualAssignMapping.printed_page_number ? ` (મુદ્રિત: ${manualAssignMapping.printed_page_number})` : ''}
                                </div>
                            </div>
                            <button
                                type="button"
                                onClick={() => setManualAssignMapping(null)}
                                className="text-slate-400 hover:text-white text-xl px-2 cursor-pointer"
                                aria-label="Close Manual Assignment Modal"
                            >
                                ✕
                            </button>
                        </div>

                        <div className="flex-1 overflow-y-auto p-4 sm:p-6 grid grid-cols-1 lg:grid-cols-2 gap-5">
                            {/* Left: Exact PDF Names, Manual Dropdowns, Feedback & Audit History */}
                            <div className="space-y-4">
                                {/* Exact PDF-Extracted Read-Only Card */}
                                <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                                    <div className="text-[11px] font-black uppercase tracking-wider text-slate-500">
                                        મૂળ PDF માંથી મળેલ ચોક્કસ વિગતો (Original PDF Text — Read Only)
                                    </div>
                                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                                        <div className="bg-white p-2.5 rounded-xl border border-slate-200">
                                            <div className="text-[10px] text-slate-400 font-bold">PDF જિલ્લો</div>
                                            <div className="font-mono font-bold text-slate-800 break-words">
                                                {manualAssignMapping.raw_district_name || '-'}
                                            </div>
                                        </div>
                                        <div className="bg-white p-2.5 rounded-xl border border-slate-200">
                                            <div className="text-[10px] text-slate-400 font-bold">PDF તાલુકો</div>
                                            <div className="font-mono font-bold text-slate-800 break-words">
                                                {manualAssignMapping.raw_taluka_name || '-'}
                                            </div>
                                        </div>
                                        <div className="bg-white p-2.5 rounded-xl border border-slate-200">
                                            <div className="text-[10px] text-slate-400 font-bold">PDF ગામ</div>
                                            <div className="font-mono font-bold text-slate-800 break-words">
                                                {manualAssignMapping.raw_village_name || '-'}
                                            </div>
                                        </div>
                                    </div>
                                    <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px]">
                                        <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 font-bold">
                                            સ્થિતિ: {manualAssignMapping.approval_status}
                                        </span>
                                        <span className={`px-2 py-0.5 rounded-full font-bold ${manualAssignMapping.is_published ? 'bg-emerald-100 text-emerald-900' : 'bg-slate-200 text-slate-700'}`}>
                                            {manualAssignMapping.is_published ? 'પ્રકાશિત ✓' : 'અપ્રકાશિત (Draft)'}
                                        </span>
                                        <span className="text-slate-600">
                                            વર્તમાન માસ્ટર: <strong>{manualAssignMapping.district_id ? (manualAssignMapping.district_name_gu || `#${manualAssignMapping.district_id}`) : 'જિલ્લો અસાઇન નથી'}</strong> / <strong>{manualAssignMapping.taluka_id ? (manualAssignMapping.taluka_name_gu || `#${manualAssignMapping.taluka_id}`) : 'તાલુકો અસાઇન નથી'}</strong> / <strong>{manualAssignMapping.village_id ? (manualAssignMapping.village_name_gu || `#${manualAssignMapping.village_id}`) : 'ગામ અસાઇન નથી'}</strong>
                                        </span>
                                    </div>
                                </div>

                                {/* Feedback Banner */}
                                {manualAssignFeedback && (
                                    <div
                                        role="alert"
                                        className={`p-3 rounded-xl text-xs font-bold border ${manualAssignFeedback.type === 'success'
                                            ? 'bg-emerald-50 text-emerald-900 border-emerald-200'
                                            : 'bg-rose-50 text-rose-900 border-rose-200'
                                            }`}
                                    >
                                        {manualAssignFeedback.text}
                                    </div>
                                )}

                                {/* Manual Selection Form (Never auto-selected) */}
                                <form onSubmit={handleSaveManualAssign} className="space-y-3">
                                    <div>
                                        <label className="block text-xs font-bold text-slate-700 mb-1">
                                            માસ્ટર જિલ્લો પસંદ કરો (વહીવટી જિલ્લો બદલી શકાય છે)
                                        </label>
                                        <select
                                            value={manualAssignDistrictId}
                                            onChange={e => handleManualDistrictChange(e.target.value)}
                                            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-900 bg-white focus:outline-none focus:border-blue-600"
                                        >
                                            <option value="">-- માસ્ટર જિલ્લો પસંદ કરો --</option>
                                            {districts.map(d => (
                                                <option key={d.id} value={d.id}>
                                                    {d.name_gu} ({d.name_en || d.id})
                                                </option>
                                            ))}
                                        </select>
                                    </div>

                                    <div>
                                        <label className="block text-xs font-bold text-slate-700 mb-1">
                                            માસ્ટર તાલુકો પસંદ કરો
                                        </label>
                                        <select
                                            value={manualAssignTalukaId}
                                            onChange={e => handleManualTalukaChange(e.target.value)}
                                            disabled={!manualAssignDistrictId}
                                            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-900 bg-white focus:outline-none focus:border-blue-600 disabled:bg-slate-100"
                                        >
                                            <option value="">
                                                {manualAssignDistrictId ? '-- માસ્ટર તાલુકો પસંદ કરો (વૈકલ્પિક) --' : '-- પહેલા માસ્ટર જિલ્લો પસંદ કરો --'}
                                            </option>
                                            {manualAssignTalukas.map(t => (
                                                <option key={t.id} value={t.id}>
                                                    {t.name_gu} ({t.name_en || t.id})
                                                </option>
                                            ))}
                                        </select>
                                    </div>

                                    <div>
                                        <label className="block text-xs font-bold text-slate-700 mb-1">
                                            માસ્ટર ગામ પસંદ કરો (પસંદ કરેલ તાલુકા મુજબ)
                                        </label>
                                        <select
                                            value={manualAssignVillageId}
                                            onChange={e => { setManualAssignVillageId(e.target.value); setManualAssignFeedback(null); }}
                                            disabled={!manualAssignTalukaId}
                                            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-900 bg-white focus:outline-none focus:border-blue-600 disabled:bg-slate-100"
                                        >
                                            <option value="">
                                                {manualAssignTalukaId ? '-- માસ્ટર ગામ પસંદ કરો (વૈકલ્પિક) --' : '-- પહેલા માસ્ટર તાલુકો પસંદ કરો --'}
                                            </option>
                                            {manualAssignVillages.map(v => (
                                                <option key={v.id} value={v.id}>
                                                    {v.name_gu} ({v.name_en || v.id})
                                                </option>
                                            ))}
                                        </select>
                                    </div>

                                    <div>
                                        <label className="block text-xs font-bold text-slate-700 mb-1">એડમિન નોંધ (વૈકલ્પિક)</label>
                                        <input
                                            type="text"
                                            value={manualAssignNotes}
                                            onChange={e => setManualAssignNotes(e.target.value)}
                                            placeholder="દા.ત. PDF પાના મુજબ ચકાસેલ..."
                                            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-blue-600"
                                        />
                                    </div>

                                    <div className="flex flex-wrap items-center gap-2 pt-1">
                                        <button
                                            type="submit"
                                            disabled={isSavingManualAssign || isUndoingManualAssign}
                                            className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-xs font-black cursor-pointer disabled:opacity-40 transition"
                                        >
                                            {isSavingManualAssign ? 'સાચવાઈ રહ્યું છે...' : '✓ મેન્યુઅલ અસાઇનમેન્ટ સાચવો'}
                                        </button>
                                        <button
                                            type="button"
                                            onClick={handleUndoManualAssign}
                                            disabled={isSavingManualAssign || isUndoingManualAssign}
                                            className="px-4 py-2 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-black cursor-pointer disabled:opacity-40 transition"
                                        >
                                            {isUndoingManualAssign ? 'પૂર્વવત થાય છે...' : '↩ છેલ્લું અસાઇનમેન્ટ Undo કરો'}
                                        </button>
                                    </div>
                                </form>

                                {/* Audit History */}
                                <div className="border-t border-slate-200 pt-3">
                                    <div className="text-xs font-black text-slate-700 mb-2">
                                        🕒 અસાઇનમેન્ટ ઓડિટ ઇતિહાસ (Audit History)
                                    </div>
                                    {isLoadingManualAudit ? (
                                        <div className="text-xs text-slate-400">લોડ થઈ રહ્યું છે...</div>
                                    ) : manualAssignAuditLogs.length === 0 ? (
                                        <div className="text-xs text-slate-400 bg-slate-50 p-3 rounded-xl border border-slate-200">
                                            હજુ સુધી કોઈ મેન્યુઅલ અસાઇનમેન્ટ નોંધાયેલ નથી.
                                        </div>
                                    ) : (
                                        <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
                                            {manualAssignAuditLogs.map(log => (
                                                <div key={log.id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px]">
                                                    <div className="flex items-center justify-between gap-2">
                                                        <span className="font-black text-slate-800">{log.action}</span>
                                                        <span className="text-[10px] text-slate-400">
                                                            {new Date(log.created_at).toLocaleString('gu-IN')}
                                                        </span>
                                                    </div>
                                                    <div className="text-slate-600 mt-0.5">{log.details}</div>
                                                    <div className="text-[10px] text-slate-400 font-mono">એડમિન: {log.performed_by}</div>
                                                </div>
                                            ))}
                                        </div>
                                    )}
                                </div>
                            </div>

                            {/* Right: Original PDF Slice Preview */}
                            <div className="flex flex-col bg-slate-100 rounded-2xl border border-slate-200 overflow-hidden min-h-[380px]">
                                <div className="px-4 py-2.5 bg-slate-200 text-slate-800 text-xs font-bold flex items-center justify-between">
                                    <span>📄 મૂળ PDF સ્લાઈસ પ્રીવ્યૂ</span>
                                    <span className="font-mono text-[11px]">
                                        પાના {manualAssignMapping.pdf_start_page}–{manualAssignMapping.pdf_end_page} ({manualAssignMapping.page_count} પાના)
                                    </span>
                                </div>
                                {manualAssignMapping.preview_url ? (
                                    <iframe
                                        src={`${manualAssignMapping.preview_url.startsWith('http') ? '' : apiBase}${manualAssignMapping.preview_url}${manualAssignMapping.preview_url.includes('?') ? '&' : '?'}token=${getAuthToken()}#toolbar=1`}
                                        title="Manual Mapping PDF Slice Preview"
                                        className="w-full flex-1 min-h-[420px] border-0"
                                    />
                                ) : (
                                    <div className="flex-1 flex items-center justify-center text-xs text-slate-500 p-6">
                                        PDF પ્રીવ્યૂ URL ઉપલબ્ધ નથી.
                                    </div>
                                )}
                            </div>
                        </div>

                        <div className="p-3 sm:p-4 bg-slate-50 border-t border-slate-200 text-right">
                            <button
                                type="button"
                                onClick={() => setManualAssignMapping(null)}
                                className="px-4 py-2 bg-slate-900 text-white rounded-xl text-xs font-bold cursor-pointer"
                            >
                                બંધ કરો
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* BULK REASSIGN MODAL (Selected Review Rows -> New District / Taluka) */}
            {isBulkReassignOpen && (
                <div className="fixed inset-0 z-[150] bg-slate-900/60 flex items-center justify-center p-4">
                    <form onSubmit={handleSubmitBulkReassign} className="bg-white rounded-[24px] max-w-md w-full p-6 space-y-4 shadow-2xl border border-slate-200">
                        <div>
                            <h3 className="text-base font-black text-slate-900">🔄 પસંદ કરેલ {selectedMappingIds.length} મેપિંગ્સનો જિલ્લો/તાલુકો બદલો</h3>
                            <p className="text-xs text-slate-500 mt-1">મૂળ PDF નામો (raw_district/raw_taluka) અને પાના રેન્જ યથાવત રહેશે. માત્ર વર્તમાન વહીવટી વર્ગીકરણ બદલાશે.</p>
                        </div>
                        <div>
                            <label className="block text-xs font-bold text-slate-700 mb-1">લક્ષ્ય જિલ્લો (Target District) *</label>
                            <select
                                required
                                value={bulkReassignDistrictId}
                                onChange={e => handleBulkReassignDistrictChange(e.target.value)}
                                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-bold text-slate-900 bg-white"
                            >
                                <option value="">-- લક્ષ્ય જિલ્લો પસંદ કરો --</option>
                                {districts.map(d => (
                                    <option key={d.id} value={d.id}>{d.name_gu} ({d.name_en || d.id})</option>
                                ))}
                            </select>
                        </div>
                        <div>
                            <label className="block text-xs font-bold text-slate-700 mb-1">લક્ષ્ય તાલુકો (Target Taluka — વૈકલ્પિક)</label>
                            <select
                                value={bulkReassignTalukaId}
                                onChange={e => handleBulkReassignTalukaChange(e.target.value)}
                                disabled={!bulkReassignDistrictId}
                                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-bold text-slate-900 bg-white disabled:bg-slate-100"
                            >
                                <option value="">-- માત્ર જિલ્લો બદલો / તાલુકો વૈકલ્પિક --</option>
                                {bulkReassignTalukas.map(t => (
                                    <option key={t.id} value={t.id}>{t.name_gu} ({t.name_en || t.id})</option>
                                ))}
                            </select>
                        </div>
                        <div>
                            <label className="block text-xs font-bold text-slate-700 mb-1">લક્ષ્ય ગામ / વિસ્તાર (Target Village — વૈકલ્પિક)</label>
                            <select
                                value={bulkReassignVillageId}
                                onChange={e => setBulkReassignVillageId(e.target.value)}
                                disabled={!bulkReassignTalukaId}
                                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-bold text-slate-900 bg-white disabled:bg-slate-100"
                            >
                                <option value="">-- ગામ મૂળ રાખો / પસંદગી વૈકલ્પિક --</option>
                                {bulkReassignVillages.map(v => (
                                    <option key={v.id} value={v.id}>{v.name_gu} ({v.name_en || v.id})</option>
                                ))}
                            </select>
                        </div>
                        <div className="flex justify-end gap-2 pt-2">
                            <button type="button" onClick={() => setIsBulkReassignOpen(false)} className="px-4 py-2 bg-slate-100 text-slate-700 rounded-xl text-xs font-bold cursor-pointer">રદ કરો</button>
                            <button type="submit" disabled={isSavingBulkReassign || !bulkReassignDistrictId} className="px-4 py-2 bg-violet-600 hover:bg-violet-700 text-white rounded-xl text-xs font-black cursor-pointer disabled:opacity-50">
                                {isSavingBulkReassign ? 'સાચવાઈ રહ્યું છે...' : '✓ બલ્ક અપડેટ કરો'}
                            </button>
                        </div>
                    </form>
                </div>
            )}

        </div>
    );
};

export default AdminJantriPanel;