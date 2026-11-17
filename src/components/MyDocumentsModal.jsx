import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { CopyIcon } from './Icons.jsx';
import { trackEvent } from '../utils/analytics.js';

const MyDocumentsModal = ({ onClose, onSelectDraft, onDraftDeleted, token, templates = [], isDownloading, setIsDownloading }) => {
    React.useEffect(() => {
        trackEvent('my_documents_opened', {
            authenticated: Boolean(token)
        });
    }, []);

    const [drafts, setDrafts] = React.useState([]);
    const [docLimit, setDocLimit] = React.useState(10); // null means unlimited, positive int is limit
    const [loading, setLoading] = React.useState(true);
    const [fetchError, setFetchError] = React.useState(false);
    const [statusFilter, setStatusFilter] = React.useState('all'); // 'all' | 'draft' | 'locked'
    const [trackingInput, setTrackingInput] = React.useState('');
    const [trackingError, setTrackingError] = React.useState('');
    const [searchQuery, setSearchQuery] = React.useState('');
    const [loadingById, setLoadingById] = React.useState(false);
    const [previewDoc, setPreviewDoc] = React.useState(null);
    const [docToDelete, setDocToDelete] = React.useState(null);
    const [isDeleting, setIsDeleting] = React.useState(false);
    const [toast, setToast] = React.useState('');

    const showToast = (msg) => {
        setToast(msg);
        setTimeout(() => setToast(''), 3000);
    };

    const safeFormatDateTime = (dateStr) => {
        if (typeof window.formatIndiaDateTime === 'function') {
            return window.formatIndiaDateTime(dateStr);
        }
        if (typeof formatIndiaDateTime === 'function') {
            return formatIndiaDateTime(dateStr);
        }
        if (!dateStr) return '—';
        try {
            const d = new Date(dateStr);
            return d.toLocaleDateString('en-GB', { timeZone: 'Asia/Kolkata', day: '2-digit', month: '2-digit', year: 'numeric' }) + ', ' + d.toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' });
        } catch {
            return dateStr;
        }
    };

    // ESC key handler
    useEffect(() => {
        const handleKeyDown = (e) => {
            if (e.key === 'Escape') {
                if (docToDelete && !isDeleting) {
                    setDocToDelete(null);
                } else if (previewDoc) {
                    setPreviewDoc(null);
                } else if (typeof onClose === 'function') {
                    onClose();
                }
            }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [docToDelete, isDeleting, previewDoc, onClose]);

    // Body scroll lock
    useEffect(() => {
        const originalOverflow = document.body.style.overflow;
        const originalPaddingRight = document.body.style.paddingRight;
        const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;
        document.body.style.overflow = 'hidden';
        if (scrollbarWidth > 0) {
            document.body.style.paddingRight = `${scrollbarWidth}px`;
        }

        return () => {
            document.body.style.overflow = originalOverflow;
            document.body.style.paddingRight = originalPaddingRight;
        };
    }, []);

    // Fetch user profile to read document_limit
    React.useEffect(() => {
        if (!token) return;
        window.apiFetch('/api/auth/me', { headers: { 'Authorization': `Bearer ${token}` } })
            .then(res => res.ok ? res.json() : null)
            .then(userData => {
                if (userData && 'document_limit' in userData) {
                    setDocLimit(userData.document_limit);
                }
            })
            .catch(() => {});
    }, [token]);

    const fetchDrafts = React.useCallback((showSpinner = false) => {
        if (!token) return;
        if (showSpinner) setLoading(true);
        setFetchError(false);
        window.apiFetch('/api/documents/', { headers: { 'Authorization': `Bearer ${token}` } })
            .then(res => {
                const headerLimit = res.headers.get('X-Document-Limit');
                if (headerLimit) {
                    if (headerLimit.toLowerCase() === 'unlimited' || headerLimit === 'null' || headerLimit === 'None') {
                        setDocLimit(null);
                    } else {
                        const parsed = parseInt(headerLimit, 10);
                        if (!isNaN(parsed) && parsed > 0) setDocLimit(parsed);
                    }
                }
                if (!res.ok) throw new Error();
                return res.json();
            })
            .then(data => {
                setDrafts(Array.isArray(data) ? data : []);
                setFetchError(false);
                setLoading(false);
            })
            .catch(() => {
                setFetchError(true);
                setLoading(false);
            });
    }, [token]);

    React.useEffect(() => {
        if (isDownloading) return;
        fetchDrafts(false);
    }, [token, isDownloading, fetchDrafts]);

    React.useEffect(() => {
        const handleKeyDown = (e) => {
            if (e.key !== 'Escape') return;
            if (docToDelete) {
                if (!isDeleting) setDocToDelete(null);
            } else if (previewDoc) {
                setPreviewDoc(null);
            } else if (typeof onClose === 'function') {
                onClose();
            }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [docToDelete, isDeleting, previewDoc, onClose]);

    React.useEffect(() => {
        if (isDownloading) return;
        const hasPending = drafts.some(d => d.is_locked && d.pdf_generation_in_progress);
        if (!hasPending) return;

        const interval = setInterval(() => {
            window.apiFetch('/api/documents/', { headers: { 'Authorization': `Bearer ${token}` } })
                .then(res => { if (res.ok) return res.json(); throw new Error(); })
                .then(data => { setDrafts(data); })
                .catch(err => console.error("Polling drafts failed", err));
        }, 3000);

        return () => clearInterval(interval);
    }, [drafts, token, isDownloading]);

    React.useEffect(() => {
        if (previewDoc) {
            const updated = drafts.find(d => d.tracking_id === previewDoc.tracking_id);
            if (updated && (
                updated.pdf_ready !== previewDoc.pdf_ready || 
                updated.is_locked !== previewDoc.is_locked ||
                updated.pdf_generation_in_progress !== previewDoc.pdf_generation_in_progress
            )) {
                setPreviewDoc(updated);
            }
        }
    }, [drafts, previewDoc]);

    const handleLoadById = async () => {
        const id = trackingInput.trim().toUpperCase();
        if (!id) return;
        setLoadingById(true);
        setTrackingError('');
        try {
            const res = await window.apiFetch(`/api/documents/${id}`, { headers: { 'Authorization': `Bearer ${token}` } });
            if (!res.ok) {
                setTrackingError(`Document not found or access denied for ID: ${id}`);
                return;
            }
            const doc = await res.json();
            if (doc.is_locked) {
                setTrackingError('આ દસ્તાવેજ ફાઇનલ લોક થયેલ છે અને એડિટ કરી શકાતો નથી. (This document is locked and cannot be edited.)');
                return;
            }
            onSelectDraft(doc);
        } catch (err) {
            if (err.message === 'SERVER_DOWN') {
                setTrackingError('❌ સર્વર સાથે સંપર્ક થઈ શક્યો નથી. કૃપા કરીને થોડી વાર પછી ફરી પ્રયાસ કરો. (Unable to connect to server. Please try again shortly.)');
            } else if (err.status === 404 || (err.message && err.message.toLowerCase().includes('not found'))) {
                setTrackingError(`દસ્તાવેજ મળ્યો નથી: "${id}". કૃપા કરીને સાચો Tracking ID દાખલ કરો. (Document not found for Tracking ID: ${id})`);
            } else if (err.status === 403 || (err.message && err.message.toLowerCase().includes('not authorized'))) {
                setTrackingError('આ દસ્તાવેજ એક્સેસ કરવાની તમને મંજૂરી નથી. (Access denied for this document.)');
            } else if (err.status === 401) {
                setTrackingError('સેશન સમાપ્ત થયું છે. કૃપા કરીને ફરી લૉગિન કરો. (Session expired. Please log in again.)');
            } else {
                setTrackingError(err.message || 'દસ્તાવેજ લોડ કરવામાં ભૂલ આવી. (Failed to load document.)');
            }
        } finally {
            setLoadingById(false);
        }
    };

    const handleDownload = async (trackingId, format = 'pdf') => {
        const fmtUpper = format.toUpperCase();
        try {
            if (setIsDownloading) setIsDownloading(true);
            showToast(`Starting ${fmtUpper} download...`);
            const res = await window.apiFetch(`/api/documents/${trackingId}/download?format=${format}`, { headers: { 'Authorization': `Bearer ${token}` } });
            if (!res.ok) {
                if (res.status === 500) {
                    showToast(`${fmtUpper} generation failed.`);
                } else {
                    const errData = await res.json().catch(() => ({}));
                    showToast(errData.detail || `Final ${fmtUpper} not available.`);
                }
                return;
            }
            const blob = await res.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a'); 
            a.href = url; 
            a.download = `${trackingId}.${format}`; 
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);

            const doc = drafts.find(d => d.tracking_id === trackingId);
            let tId = doc?.template_id || '';
            if (!tId && doc?.data_json) {
                try {
                    const parsed = JSON.parse(doc.data_json);
                    tId = parsed.template_id || '';
                } catch (_) {}
            }
            trackEvent('document_generated', {
                template_id: tId || 'unknown',
                format: (format || 'pdf').toLowerCase()
            });

            showToast('Download complete!');
        } catch { 
            showToast('Download failed. Please try again.'); 
        } finally {
            if (setIsDownloading) setIsDownloading(false);
        }
    };

    const handleRetryPdf = async (trackingId) => {
        try {
            showToast('Retrying PDF generation...');
            const res = await window.apiFetch(`/api/documents/${trackingId}/retry-pdf`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` }
            });
            if (!res.ok) {
                const errData = await res.json().catch(() => ({}));
                showToast(errData.detail || 'Failed to retry PDF generation.');
                return;
            }
            showToast('PDF generation restarted!');
            
            // Refresh list
            const draftsRes = await window.apiFetch('/api/documents/', { headers: { 'Authorization': `Bearer ${token}` } });
            if (draftsRes.ok) {
                const data = await draftsRes.json();
                setDrafts(data);
            }
        } catch (err) {
            showToast('Connection error. Failed to retry.');
        }
    };

    const promptDeleteDocument = (e, doc) => {
        if (e) {
            e.preventDefault();
            e.stopPropagation();
        }
        setDocToDelete(doc);
    };

    const confirmDeleteDocument = async () => {
        if (!docToDelete || isDeleting) return;
        setIsDeleting(true);
        const doc = docToDelete;

        try {
            const res = await window.apiFetch(`/api/documents/${doc.tracking_id}`, { 
                method: 'DELETE',
                headers: { 'Authorization': `Bearer ${token}` }
            });
            if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                throw new Error(data.detail || 'Failed to delete document');
            }
            let templateId = null;
            try {
                if (doc.data_json) {
                    const parsed = JSON.parse(doc.data_json);
                    templateId = parsed.template_id;
                }
            } catch (err) {
                console.error("⚠️ [MyDocumentsModal] Failed to parse template_id from data_json", err);
            }
            setDrafts(prev => prev.filter(item => item.tracking_id !== doc.tracking_id));
            if (onDraftDeleted) onDraftDeleted(doc.tracking_id, templateId);
            showToast(doc.is_locked ? 'Document deleted successfully' : 'Draft deleted successfully');
            setDocToDelete(null);
        } catch (err) {
            showToast(`Delete failed: ${err.message}`);
        } finally {
            setIsDeleting(false);
        }
    };

    const handleDuplicate = async (doc) => {
        if (docLimit !== null && docLimit !== undefined && drafts.length >= docLimit) {
            showToast(`❌ Maximum document limit (${docLimit}) reached`);
            return;
        }

        try {
            showToast("Duplicating document...");
            const res = await window.apiFetch(`/api/documents/${doc.tracking_id}/duplicate`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` }
            });

            if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                showToast(data.detail || "Failed to duplicate document.");
                return;
            }

            const newDoc = await res.json();
            showToast("✅ Document duplicated successfully");

            // Refresh documents list
            const draftsRes = await window.apiFetch('/api/documents/', { headers: { 'Authorization': `Bearer ${token}` } });
            if (draftsRes.ok) {
                const data = await draftsRes.json();
                setDrafts(data);
            }

            // UX Enhancement: Automatically open duplicated draft in editor
            setTimeout(() => {
                onSelectDraft(newDoc);
            }, 1000);

        } catch (err) {
            showToast("Connection error. Failed to duplicate.");
        }
    };

    const getDocumentTitle = (doc) => {
        try {
            const data = JSON.parse(doc.data_json || '{}');

            // 1. document_summary.title
            if (data.document_summary) {
                let summary = data.document_summary;
                if (typeof summary === 'string') {
                    try {
                        summary = JSON.parse(summary);
                    } catch (e) {}
                }
                if (summary && summary.title) {
                    return summary.title;
                }
            }

            // 2. stored document_name column or field in data
            if (doc.document_name) {
                return doc.document_name;
            }
            if (data.document_name) {
                return data.document_name;
            }

            // 3. template display name
            const templateId = data.template_id || doc.template_id;
            if (templateId) {
                const match = templates.find(t => t.id === templateId || t.template_id === templateId);
                if (match && match.name) {
                    return match.name;
                }
                const fallbackMap = {
                    'sale_deed_simple': 'વેચાણ દસ્તાવેજ (Sale Deed)',
                    'varasai_pedhinamu': 'વારસાઈ આંબો / પેઢીનામું (Pedhinamu)'
                };
                if (fallbackMap[templateId]) {
                    return fallbackMap[templateId];
                }
            }

            // 4. template_id
            if (templateId) {
                return templateId;
            }

            // 5. "Draft Document"
            return 'Draft Document';
        } catch (err) {
            if (doc.document_name) return doc.document_name;
            const templateId = doc.template_id;
            if (templateId) return templateId;
            return 'Draft Document';
        }
    };

    const getTemplateForDoc = (doc) => {
        const templateId = doc.template_id;
        if (!templateId) return null;
        return templates.find(t => t.id === templateId || t.template_id === templateId) || null;
    };

    const getCardTemplateName = (doc) => {
        if (doc.template_name) return doc.template_name;
        const tpl = getTemplateForDoc(doc);
        if (tpl && tpl.name) return tpl.name;
        const templateId = doc.template_id;
        const fallbackMap = {
            'sale_deed_simple': 'વેચાણ દસ્તાવેજ (Sale Deed)',
            'varasai_pedhinamu': 'વારસાઈ આંબો / પેઢીનામું (Pedhinamu)'
        };
        if (templateId && fallbackMap[templateId]) {
            return fallbackMap[templateId];
        }
        return templateId
            ? String(templateId).replace(/^tpl_/, '').replace(/_/g, ' ').replace(/\b\w/g, ch => ch.toUpperCase())
            : 'દસ્તાવેજ ટેમ્પલેટ (Document Template)';
    };

    const resolveFieldValue = (data, path) => {
        if (!path || !data) return null;
        const parts = path.split('.');
        let current = data;
        for (let part of parts) {
            if (current && typeof current === 'object' && !Array.isArray(current)) {
                if (part in current) {
                    current = current[part];
                } else {
                    let matched = false;
                    for (let k of Object.keys(current)) {
                        if (k.toLowerCase() === part.toLowerCase()) {
                            current = current[k];
                            matched = true;
                            break;
                        }
                    }
                    if (!matched) return null;
                }
            } else if (Array.isArray(current)) {
                const idx = parseInt(part, 10);
                if (!isNaN(idx) && idx >= 0 && idx < current.length) {
                    current = current[idx];
                } else {
                    return null;
                }
            } else {
                return null;
            }
        }
        return current;
    };

    const getDocumentSearchableText = useCallback((d) => {
        const parts = [
            d.tracking_id || '',
            d.template_id || '',
            d.template_name || '',
            d.document_name || '',
            d.document_identity || '',
            d.document_secondary || '',
            d.survey_no || '',
            d.buyer_name || '',
            getCardTemplateName(d),
            getDocumentTitle(d),
        ];

        if (d.data_json) {
            try {
                const data = typeof d.data_json === 'string' ? JSON.parse(d.data_json) : d.data_json;
                const extractValues = (obj) => {
                    if (!obj) return;
                    if (typeof obj === 'string' || typeof obj === 'number' || typeof obj === 'boolean') {
                        parts.push(String(obj));
                    } else if (Array.isArray(obj)) {
                        for (const item of obj) extractValues(item);
                    } else if (typeof obj === 'object') {
                        for (const k of Object.keys(obj)) {
                            extractValues(obj[k]);
                        }
                    }
                };
                extractValues(data);
            } catch (_) {
                parts.push(String(d.data_json));
            }
        }
        return parts.join(' ').toLowerCase();
    }, [templates]);

    const statusCounts = useMemo(() => {
        const total = drafts.length;
        const locked = drafts.filter(d => d.is_locked).length;
        const draftOnly = total - locked;
        return { all: total, draft: draftOnly, locked };
    }, [drafts]);

    const filteredDrafts = useMemo(() => {
        let base = drafts;
        if (statusFilter === 'draft') {
            base = drafts.filter(d => !d.is_locked);
        } else if (statusFilter === 'locked') {
            base = drafts.filter(d => d.is_locked);
        }
        const q = searchQuery.trim().toLowerCase();
        if (!q) return base;
        return base.filter(d => {
            const text = getDocumentSearchableText(d);
            return text.includes(q);
        });
    }, [drafts, statusFilter, searchQuery, getDocumentSearchableText]);

    const modalContent = (
        <div 
            id="my-documents-modal-backdrop" 
            className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-[9999] p-3 sm:p-4"
            onClick={(e) => {
                if (e.target === e.currentTarget && typeof onClose === 'function') {
                    onClose();
                }
            }}
        >
            <div 
                id="my-documents-modal-dialog"
                role="dialog"
                aria-modal="true"
                aria-labelledby="my-documents-modal-title"
                className="bg-white rounded-2xl shadow-2xl w-full max-w-4xl max-h-[90vh] h-[88vh] flex flex-col overflow-hidden animate-fade-in"
                onClick={e => e.stopPropagation()}
            >
                {/* Header */}
                <div className="p-4 sm:p-5 border-b border-slate-200 bg-slate-50/80 flex justify-between items-center flex-shrink-0 relative gap-2">
                    <h2 id="my-documents-modal-title" className="text-base sm:text-xl font-bold text-slate-800 flex items-center gap-2 font-gujarati">
                        📂 મારા દસ્તાવેજો <span className="hidden sm:inline text-sm font-semibold text-slate-500 font-sans">(My Documents)</span>
                    </h2>
                    {toast && (
                        <div className="absolute left-1/2 -translate-x-1/2 top-3 sm:top-4 bg-slate-800 text-white px-4 py-1.5 rounded-full text-xs font-semibold shadow-lg animate-fade-in-up z-10">
                            {toast}
                        </div>
                    )}
                    <div className="flex items-center gap-2 sm:gap-4 shrink-0">
                        <span className={`text-xs font-bold px-2.5 sm:px-3 py-1 rounded-full border transition-all duration-300 ${
                            docLimit !== null && drafts.length >= docLimit
                                ? 'bg-rose-50 text-rose-700 border-rose-200 animate-pulse'
                                : docLimit !== null && drafts.length >= Math.floor(docLimit * 0.8)
                                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                                    : 'bg-blue-50 text-blue-700 border-blue-100'
                        }`}>
                            દસ્તાવેજો: {drafts.length} / {docLimit === null ? 'અમર્યાદિત (Unlimited)' : docLimit}
                        </span>
                        <button 
                            onClick={onClose} 
                            className="w-9 h-9 flex items-center justify-center text-slate-500 hover:text-slate-800 hover:bg-slate-200/70 text-2xl leading-none rounded-lg transition bg-transparent border-0 cursor-pointer" 
                            type="button"
                            title="બંધ કરો (Close)"
                            aria-label="મારા દસ્તાવેજો બંધ કરો (Close My Documents)"
                        >
                            &times;
                        </button>
                    </div>
                </div>

                {/* Warning Banner */}
                {docLimit !== null && drafts.length >= docLimit && (
                    <div className="bg-rose-50 border-b border-rose-100 px-5 py-2.5 flex items-center gap-2 text-rose-800 text-xs font-semibold flex-shrink-0 animate-fade-in">
                        <span>⚠️</span>
                        <span>સ્ટોરેજ મર્યાદા પૂરી થઈ ગઈ છે ({drafts.length}/{docLimit}). નવા દસ્તાવેજ સેવ કરવા જૂના દસ્તાવેજો ડિલીટ કરો.</span>
                    </div>
                )}

                {/* Load by Tracking ID */}
                <div className="px-4 sm:px-5 py-3 border-b border-slate-100 bg-blue-50/60 flex-shrink-0">
                    <label htmlFor="input-tracking-id" className="block text-xs font-semibold text-blue-800 mb-2">
                        📌 ટ્રેકિંગ આઈડી દ્વારા ડ્રાફ્ટ ખોલો (Load Draft by Tracking ID)
                    </label>
                    <div className="flex gap-2">
                        <input
                            id="input-tracking-id"
                            aria-label="ટ્રેકિંગ આઈડી દાખલ કરો (Tracking ID)"
                            value={trackingInput}
                            onChange={e => { setTrackingInput(e.target.value); setTrackingError(''); }}
                            onKeyDown={e => e.key === 'Enter' && handleLoadById()}
                            placeholder="ઉદા. DOC-A1B2C3D4"
                            className="flex-1 px-3.5 py-2 min-h-[40px] border border-blue-200 rounded-xl text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 bg-white"
                        />
                        <button 
                            id="btn-load-by-id"
                            onClick={handleLoadById} 
                            disabled={loadingById}
                            className="px-4 sm:px-5 py-2 min-h-[40px] bg-blue-600 hover:bg-blue-700 text-white text-xs sm:text-sm font-bold rounded-xl transition shadow-sm disabled:opacity-60 cursor-pointer border-0 shrink-0"
                            type="button"
                        >
                            {loadingById ? '...' : 'ખોલો (Load)'}
                        </button>
                    </div>
                    {trackingError && <p id="msg-tracking-error" className="text-xs text-red-600 mt-1.5 font-semibold">{trackingError}</p>}
                </div>

                {/* Search & Status Filter Bar */}
                <div className="px-4 sm:px-5 py-3 border-b border-slate-200 bg-white flex-shrink-0 space-y-2.5">
                    <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
                        <div className="relative flex items-center flex-1">
                            <span className="absolute left-3.5 text-slate-400 text-sm select-none pointer-events-none">
                                🔍
                            </span>
                            <input
                                id="input-search-my-documents"
                                type="text"
                                value={searchQuery}
                                onChange={e => setSearchQuery(e.target.value)}
                                placeholder="દસ્તાવેજ શોધો... (Search by title, ID, village, or details)"
                                aria-label="મારા દસ્તાવેજો શોધો (Search my documents)"
                                className="w-full pl-10 pr-10 py-2.5 min-h-[40px] bg-slate-50 border border-slate-200 rounded-xl text-xs sm:text-sm font-medium text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 focus:bg-white transition"
                            />
                            {searchQuery && (
                                <button
                                    id="btn-clear-my-documents-search"
                                    type="button"
                                    onClick={() => setSearchQuery('')}
                                    className="absolute right-2 text-slate-400 hover:text-slate-600 w-7 h-7 flex items-center justify-center text-xs font-bold rounded-full hover:bg-slate-200 transition border-0 bg-transparent cursor-pointer"
                                    title="શોધ સાફ કરો (Clear search)"
                                    aria-label="શોધ સાફ કરો (Clear search)"
                                >
                                    ✕
                                </button>
                            )}
                        </div>

                        {/* Status Filter Tabs */}
                        <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 sm:pb-0 shrink-0" role="tablist" aria-label="દસ્તાવેજ સ્થિતિ ફિલ્ટર (Filter documents by status)">
                            {[
                                { id: 'all', label: `બધા (${statusCounts.all})` },
                                { id: 'draft', label: `ડ્રાફ્ટ (${statusCounts.draft})` },
                                { id: 'locked', label: `લોક થયેલ (${statusCounts.locked})` }
                            ].map(tab => (
                                <button
                                    key={tab.id}
                                    type="button"
                                    id={`btn-filter-docs-${tab.id}`}
                                    role="tab"
                                    aria-selected={statusFilter === tab.id}
                                    onClick={() => setStatusFilter(tab.id)}
                                    className={`px-3 py-2 min-h-[38px] rounded-xl text-xs font-bold transition whitespace-nowrap cursor-pointer border ${
                                        statusFilter === tab.id
                                            ? 'bg-blue-900 text-white border-blue-900 shadow-xs'
                                            : 'bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200'
                                    }`}
                                >
                                    {tab.label}
                                </button>
                            ))}
                        </div>
                    </div>

                    {(searchQuery || statusFilter !== 'all') && (
                        <div className="flex items-center justify-between text-[11px] font-semibold text-slate-500 px-1">
                            <span id="my-documents-search-count">
                                પરિણામો (Found): <strong className="text-blue-700">{filteredDrafts.length}</strong> of {drafts.length}
                            </span>
                            <button
                                type="button"
                                onClick={() => { setSearchQuery(''); setStatusFilter('all'); }}
                                className="text-blue-600 hover:underline cursor-pointer border-0 bg-transparent text-[11px] font-bold"
                            >
                                બધા જુઓ (Clear Filter)
                            </button>
                        </div>
                    )}
                </div>

                {/* Draft List */}
                <div className="flex-1 overflow-y-auto overflow-x-hidden p-4 sm:p-5 bg-slate-50/50 custom-scrollbar">
                    {loading ? (
                        <div className="text-center text-slate-500 py-16 flex flex-col items-center gap-2">
                            <span className="text-2xl animate-spin">⏳</span>
                            <span className="text-sm font-semibold">દસ્તાવેજો લોડ થઈ રહ્યા છે... (Loading documents...)</span>
                        </div>
                    ) : fetchError && drafts.length === 0 ? (
                        <div id="my-documents-fetch-error" className="text-center bg-rose-50/70 border border-rose-200 rounded-2xl p-10 sm:p-14 text-slate-700 space-y-3 animate-fade-in">
                            <div className="text-4xl">⚠️</div>
                            <h3 className="text-base font-bold text-rose-800">
                                દસ્તાવેજો લોડ કરવામાં સમસ્યા આવી (Unable to load documents)
                            </h3>
                            <p className="text-xs text-slate-600 max-w-md mx-auto leading-relaxed">
                                સર્વર સાથે સંપર્ક થઈ શક્યો નથી. કૃપા કરીને તમારું ઇન્ટરનેટ કનેક્શન તપાસો અથવા ફરી પ્રયાસ કરો.
                            </p>
                            <button
                                type="button"
                                id="btn-retry-fetch-documents"
                                onClick={() => fetchDrafts(true)}
                                className="px-5 py-2.5 min-h-[42px] bg-blue-700 hover:bg-blue-800 text-white rounded-xl text-xs font-bold transition shadow-sm cursor-pointer border-0"
                            >
                                🔄 ફરી પ્રયાસ કરો (Retry)
                            </button>
                        </div>
                    ) : drafts.length === 0 ? (
                        <div className="text-center bg-white border border-dashed border-slate-200 rounded-2xl p-12 sm:p-16 text-slate-500">
                            <div className="text-5xl mb-3">📄</div>
                            <h3 className="text-base font-bold text-slate-700 mb-1">હજી કોઈ દસ્તાવેજ સેવ કરેલ નથી (No saved documents found)</h3>
                            <p className="text-xs text-slate-500">કોઈપણ નમૂનો પસંદ કરી ડ્રાફ્ટ સેવ કરશો એટલે તે અહીં જોવા મળશે.</p>
                        </div>
                    ) : filteredDrafts.length === 0 ? (
                        <div className="text-center bg-white border border-dashed border-slate-200 rounded-2xl p-10 sm:p-14 text-slate-400 animate-fade-in">
                            <div className="text-4xl mb-2.5">🔍</div>
                            <h3 id="msg-no-documents-found" className="text-sm sm:text-base font-bold text-slate-700 mb-1">
                                કોઈ દસ્તાવેજ મળ્યો નથી (No documents found)
                            </h3>
                            <p className="text-xs text-slate-500 max-w-sm mx-auto mb-4">
                                {searchQuery
                                    ? `"${searchQuery}" માટે કોઈ પરિણામ મળ્યું નથી. કૃપા કરીને સ્પેલિંગ તપાસો અથવા ફિલ્ટર સાફ કરો.`
                                    : 'પસંદ કરેલ ફિલ્ટરમાં કોઈ દસ્તાવેજ ઉપલબ્ધ નથી.'}
                            </p>
                            <button
                                type="button"
                                id="btn-no-results-clear-search"
                                onClick={() => { setSearchQuery(''); setStatusFilter('all'); }}
                                className="px-4 py-2 min-h-[40px] bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-xs border-0 cursor-pointer"
                            >
                                બધા દસ્તાવેજો જુઓ (Clear Filter)
                            </button>
                        </div>
                    ) : (
                        <div className="grid gap-3">
                            {filteredDrafts.map(d => (
                                <div 
                                    key={d.tracking_id}
                                    className={`bg-white border rounded-xl p-4 sm:p-5 flex flex-col gap-3.5 transition-all shadow-sm
                                        ${d.is_locked
                                            ? 'border-slate-200 opacity-90 cursor-default'
                                            : 'border-slate-200 hover:border-blue-400 hover:shadow-md cursor-pointer group'}`}
                                    onClick={() => !d.is_locked && onSelectDraft(d)}
                                >
                                    {/* Top Row: Icon, Titles & Status (Left) and Date/Time (Right) */}
                                    <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 min-w-0">
                                        {/* Left Side: Icon + Title & Metadata */}
                                        <div className="flex items-start gap-3 min-w-0 flex-1">
                                            <div className={`w-10 h-10 rounded-xl flex items-center justify-center text-lg sm:text-xl flex-shrink-0 mt-0.5 shadow-sm
                                                ${d.is_locked ? 'bg-slate-100 text-slate-600 border border-slate-200' : 'bg-blue-50 text-blue-600 border border-blue-100'}`}>
                                                {d.is_locked ? '🔒' : '📝'}
                                            </div>
                                            <div className="min-w-0 flex-1">
                                                {/* Title + Status Badge */}
                                                <div className="flex flex-wrap items-center gap-2 mb-1">
                                                    <h3 
                                                        className="font-bold text-sm sm:text-base text-slate-800 leading-snug break-words font-gujarati"
                                                        style={{ overflowWrap: 'anywhere', wordBreak: 'normal' }}
                                                    >
                                                        {getCardTemplateName(d)}
                                                    </h3>
                                                    {d.is_locked ? (
                                                        d.pdf_ready ? (
                                                            <span className="inline-flex items-center gap-1 text-[10px] sm:text-[11px] bg-emerald-50 text-emerald-700 px-2.5 py-0.5 rounded-full font-bold border border-emerald-200 shadow-sm">
                                                                ✅ અધિકૃત PDF તૈયાર (Verified PDF Ready)
                                                            </span>
                                                        ) : d.pdf_generation_in_progress ? (
                                                            <span className="inline-flex items-center gap-1 text-[10px] sm:text-[11px] bg-blue-50 text-blue-700 px-2.5 py-0.5 rounded-full font-bold border border-blue-200 shadow-sm animate-pulse">
                                                                ⏳ PDF તૈયાર થઈ રહી છે...
                                                            </span>
                                                        ) : (
                                                            <span className="inline-flex items-center gap-1 text-[10px] sm:text-[11px] bg-rose-50 text-rose-700 px-2.5 py-0.5 rounded-full font-bold border border-rose-200 shadow-sm">
                                                                ❌ PDF નિષ્ફળ (Failed)
                                                            </span>
                                                        )
                                                    ) : (
                                                        <span className="inline-flex items-center text-[10px] sm:text-[11px] bg-amber-50 text-amber-700 px-2.5 py-0.5 rounded-full font-bold uppercase border border-amber-200 shadow-sm">
                                                            ડ્રાફ્ટ (DRAFT)
                                                        </span>
                                                    )}
                                                </div>

                                                {/* Tracking ID */}
                                                <div className="text-xs text-slate-500 font-mono mt-0.5">
                                                    <span className="font-semibold text-slate-700">ID:</span> {d.tracking_id}
                                                </div>
                                                
                                                {/* Line 2: Identity Value */}
                                                {(() => {
                                                    const identity = (d.document_identity && d.document_identity !== '-') ? d.document_identity.trim() : '';
                                                    const templateName = getCardTemplateName(d);
                                                    if (identity && identity !== templateName && identity.toLowerCase() !== 'draft document') {
                                                        return (
                                                            <div className="text-xs sm:text-sm text-slate-700 font-semibold mt-1 break-words">
                                                                {identity}
                                                            </div>
                                                        );
                                                    }
                                                    return null;
                                                })()}

                                                {/* Line 3: Secondary Value */}
                                                {(() => {
                                                    const secondary = (d.document_secondary && d.document_secondary !== '-') ? d.document_secondary.trim() : '';
                                                    const templateName = getCardTemplateName(d);
                                                    const identity = (d.document_identity && d.document_identity !== '-') ? d.document_identity.trim() : '';
                                                    const hasSec = d.has_secondary;
                                                    if (hasSec && secondary && secondary !== templateName && secondary !== identity && secondary.toLowerCase() !== 'draft document') {
                                                        return (
                                                            <div className="text-xs sm:text-sm text-slate-500 mt-0.5 break-words">
                                                                {secondary}
                                                            </div>
                                                        );
                                                    }
                                                    return null;
                                                })()}
                                            </div>
                                        </div>

                                        {/* Right Side: Created Date/Time */}
                                        <div className="sm:text-right flex-shrink-0 self-start text-xs text-slate-500 font-sans font-medium bg-slate-50 sm:bg-transparent px-2.5 py-1 sm:p-0 rounded-lg sm:rounded-none">
                                            <span className="sm:hidden text-slate-500 font-normal mr-1">તારીખ: </span>
                                            {safeFormatDateTime(d.created_at || d.updated_at)}
                                        </div>
                                    </div>

                                    {/* Bottom Row / Action Buttons Toolbar */}
                                    <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                                        <div className="flex flex-wrap items-center gap-2">
                                            <button 
                                                onClick={e => { e.stopPropagation(); setPreviewDoc(d); }}
                                                className="text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg font-bold transition flex items-center gap-1 border-0 cursor-pointer shadow-sm" 
                                                type="button"
                                            >
                                                👁 પ્રિવ્યૂ (Preview)
                                            </button>
                                            <button 
                                                onClick={e => { e.stopPropagation(); handleDuplicate(d); }}
                                                className="text-xs bg-blue-50 text-blue-700 hover:bg-blue-100 px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg font-bold transition flex items-center gap-1.5 border-0 cursor-pointer shadow-sm"
                                                type="button"
                                            >
                                                <CopyIcon size={12} /> નકલ (Duplicate)
                                            </button>
                                            {!d.is_locked && (
                                                <button 
                                                    onClick={e => { e.stopPropagation(); onSelectDraft(d); }} 
                                                    className="text-xs bg-blue-600 hover:bg-blue-700 text-white px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg font-bold transition flex items-center gap-1 border-0 cursor-pointer shadow-sm" 
                                                    type="button"
                                                >
                                                    ✏️ એડિટ (Edit) →
                                                </button>
                                            )}
                                        </div>

                                        <div className="flex flex-wrap items-center gap-2">
                                            {d.is_locked && (
                                                <>
                                                    <button 
                                                        onClick={e => { e.stopPropagation(); !isDownloading && handleDownload(d.tracking_id, 'docx'); }}
                                                        disabled={isDownloading}
                                                        className={`text-xs px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg font-bold transition shadow-sm flex items-center gap-1 border-0 cursor-pointer
                                                            ${isDownloading
                                                                ? 'bg-slate-200 text-slate-400 cursor-not-allowed opacity-60' 
                                                                : 'bg-blue-600 text-white hover:bg-blue-700'
                                                            }`}
                                                        type="button"
                                                    >
                                                        ⬇ DOCX
                                                    </button>
                                                    <button 
                                                        onClick={e => { e.stopPropagation(); !isDownloading && d.pdf_ready && handleDownload(d.tracking_id, 'pdf'); }}
                                                        disabled={isDownloading || !d.pdf_ready}
                                                        className={`text-xs px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg font-bold transition shadow-sm flex items-center gap-1 border-0 cursor-pointer
                                                            ${isDownloading || !d.pdf_ready
                                                                ? 'bg-slate-200 text-slate-400 cursor-not-allowed opacity-60' 
                                                                : 'bg-emerald-600 text-white hover:bg-emerald-700'
                                                            }`}
                                                        type="button"
                                                    >
                                                        ⬇ PDF
                                                    </button>
                                                    {!d.pdf_ready && !d.pdf_generation_in_progress && (
                                                        <button 
                                                            onClick={e => { e.stopPropagation(); handleRetryPdf(d.tracking_id); }}
                                                            className="text-xs bg-amber-500 hover:bg-amber-600 text-white px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg font-bold transition shadow-sm flex items-center gap-1 border-0 cursor-pointer"
                                                            type="button"
                                                        >
                                                            🔄 Retry PDF
                                                        </button>
                                                    )}
                                                </>
                                            )}
                                            <button 
                                                onClick={e => promptDeleteDocument(e, d)}
                                                className="text-xs border border-rose-300 text-rose-600 px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg font-bold hover:bg-rose-50 hover:border-rose-400 transition flex items-center gap-1 bg-white cursor-pointer shadow-sm"
                                                type="button"
                                            >
                                                🗑 ડિલીટ (Delete)
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            </div>

            {/* Preview Modal */}
            {previewDoc && (
                <div 
                    className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-[10000] p-4 animate-fade-in" 
                    onClick={() => setPreviewDoc(null)}
                >
                    <div 
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="my-doc-preview-title"
                        className="bg-white rounded-2xl shadow-2xl w-full max-w-lg max-h-[85vh] flex flex-col overflow-hidden" 
                        onClick={e => e.stopPropagation()}
                    >
                        <div className="flex justify-between items-center px-6 py-4 border-b border-slate-100 bg-slate-50/80">
                            <div>
                                <div className="flex items-center gap-2">
                                    <span id="my-doc-preview-title" className="font-mono text-sm font-bold text-blue-600">{previewDoc.tracking_id}</span>
                                    {previewDoc.is_locked 
                                        ? (
                                            previewDoc.pdf_ready
                                                ? <span className="text-[10px] bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded-full font-bold">✅ Verified PDF Ready</span>
                                                : previewDoc.pdf_generation_in_progress
                                                    ? <span className="text-[10px] bg-blue-100 text-blue-800 px-2 py-0.5 rounded-full font-bold animate-pulse">⏳ PDF તૈયાર થઈ રહી છે...</span>
                                                    : <span className="text-[10px] bg-rose-100 text-rose-800 px-2 py-0.5 rounded-full font-bold">❌ PDF નિષ્ફળ</span>
                                          )
                                        : <span className="text-[10px] bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full font-bold uppercase">ડ્રાફ્ટ (Draft)</span>
                                    }
                                </div>
                                <div className="text-[11px] text-slate-500 mt-1">
                                    તારીખ (Created): {safeFormatDateTime(previewDoc.created_at || previewDoc.updated_at)}
                                </div>
                            </div>
                            <button 
                                onClick={() => setPreviewDoc(null)} 
                                className="w-8 h-8 flex items-center justify-center text-slate-500 hover:text-slate-800 text-2xl leading-none rounded-lg hover:bg-slate-200/70 bg-transparent border-0 cursor-pointer" 
                                type="button"
                                title="બંધ કરો (Close)"
                                aria-label="પ્રિવ્યૂ બંધ કરો (Close Preview)"
                            >
                                &times;
                            </button>
                        </div>
                        <div className="flex-1 overflow-y-auto p-6 custom-scrollbar">
                            {(() => {
                                try {
                                    const fields = JSON.parse(previewDoc.data_json || '{}');
                                    return (
                                        <table className="w-full text-sm">
                                            <tbody>
                                                {Object.entries(fields).filter(([k]) => k !== 'is_final').map(([k, v]) => (
                                                    <tr key={k} className="border-b border-slate-50">
                                                        <td className="py-2 pr-4 font-semibold text-slate-600 w-2/5 font-gujarati">{window.getHumanFieldLabel ? window.getHumanFieldLabel(k) : k.replace(/_/g, ' ')}</td>
                                                        <td className="py-2 text-slate-800 font-medium">{Array.isArray(v) ? v.map(p => p.name || JSON.stringify(p)).join(', ') : String(v || '—')}</td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    );
                                } catch { return <p className="text-slate-400">કોઈ વિગત ઉપલબ્ધ નથી (No data available)</p>; }
                            })()}
                        </div>
                        {previewDoc.is_locked && (
                            <div className="px-6 py-4 border-t border-slate-100 flex flex-wrap justify-end gap-2 bg-slate-50/50">
                                {!previewDoc.pdf_ready && !previewDoc.pdf_generation_in_progress && (
                                    <button 
                                        onClick={() => handleRetryPdf(previewDoc.tracking_id)}
                                        className="px-3.5 py-2 bg-amber-500 hover:bg-amber-600 text-white rounded-xl text-xs font-bold shadow-sm transition flex items-center gap-1 border-0 cursor-pointer"
                                        type="button"
                                    >
                                        🔄 Retry PDF
                                    </button>
                                )}
                                <button 
                                    onClick={e => { promptDeleteDocument(e, previewDoc); setPreviewDoc(null); }}
                                    className="px-3.5 py-2 border border-rose-300 text-rose-600 rounded-xl text-xs font-bold hover:bg-rose-50 transition flex items-center gap-1 bg-white cursor-pointer"
                                    type="button"
                                >
                                    🗑 Delete
                                </button>
                                <button 
                                    onClick={() => !isDownloading && handleDownload(previewDoc.tracking_id, 'docx')} 
                                    disabled={isDownloading}
                                    className={`px-3.5 py-2 rounded-xl text-xs font-bold shadow-sm transition border-0 cursor-pointer
                                        ${isDownloading
                                            ? 'bg-slate-200 text-slate-400 cursor-not-allowed opacity-60'
                                            : 'bg-blue-600 text-white hover:bg-blue-700'
                                        }`}
                                    type="button"
                                >
                                    ⬇ Download DOCX
                                </button>
                                <button 
                                    onClick={() => !isDownloading && previewDoc.pdf_ready && handleDownload(previewDoc.tracking_id, 'pdf')} 
                                    disabled={isDownloading || !previewDoc.pdf_ready}
                                    className={`px-3.5 py-2 rounded-xl text-xs font-bold shadow-sm transition border-0 cursor-pointer
                                        ${isDownloading || !previewDoc.pdf_ready
                                            ? 'bg-slate-200 text-slate-400 cursor-not-allowed opacity-60'
                                            : 'bg-emerald-600 text-white hover:bg-emerald-700'
                                        }`}
                                    type="button"
                                >
                                    ⬇ Download PDF
                                </button>
                            </div>
                        )}
                    </div>
                </div>
            )}

            {/* Custom Delete Confirmation Modal */}
            {docToDelete && (
                <div 
                    className="fixed inset-0 bg-slate-900/60 backdrop-blur-md flex items-center justify-center z-[10001] p-4 font-gujarati animate-fade-in"
                    onClick={() => !isDeleting && setDocToDelete(null)}
                >
                    <div 
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="my-doc-delete-title"
                        className="bg-white rounded-3xl shadow-2xl w-full max-w-md overflow-hidden animate-modal border border-slate-100" 
                        onClick={e => e.stopPropagation()}
                    >
                        <div className="p-6 text-center space-y-4">
                            <div className="w-14 h-14 bg-rose-50 text-rose-600 rounded-2xl mx-auto flex items-center justify-center text-2xl shadow-inner">
                                🗑️
                            </div>
                            <div>
                                <h3 id="my-doc-delete-title" className="text-xl font-black text-slate-800 tracking-tight">
                                    {docToDelete.is_locked ? "દસ્તાવેજ ડિલીટ કરવો છે? (Delete Document?)" : "ડ્રાફ્ટ ડિલીટ કરવો છે? (Delete Draft?)"}
                                </h3>
                                {docToDelete.tracking_id && (
                                    <span className="inline-block mt-1 font-mono text-xs font-bold text-slate-500 bg-slate-100 px-2.5 py-0.5 rounded-full">
                                        {docToDelete.tracking_id}
                                    </span>
                                )}
                            </div>
                            <div className="bg-rose-50/70 border border-rose-100 rounded-2xl p-4 text-center text-xs text-slate-700 space-y-2">
                                <p className="font-semibold text-slate-700">
                                    {docToDelete.is_locked 
                                        ? "શું તમે ખરેખર આ દસ્તાવેજ કાયમ માટે ડિલીટ કરવા માંગો છો?"
                                        : "શું તમે ખરેખર આ ડ્રાફ્ટ કાયમ માટે ડિલીટ કરવા માંગો છો?"}
                                </p>
                                <p className="text-[11px] font-bold text-rose-600">
                                    ⚠️ એકવાર ડિલીટ કર્યા પછી આ માહિતી પાછી મેળવી શકાશે નહીં. (Cannot be undone)
                                </p>
                            </div>
                        </div>
                        <div className="bg-slate-50 px-6 py-4 border-t border-slate-100 flex items-center justify-end gap-3 rounded-b-3xl">
                            <button
                                type="button"
                                disabled={isDeleting}
                                onClick={() => setDocToDelete(null)}
                                className="px-5 py-2.5 min-h-[42px] border border-slate-200 rounded-xl font-black text-xs text-slate-600 hover:bg-white hover:text-slate-800 transition-all disabled:opacity-50 cursor-pointer"
                            >
                                રદ કરો (Cancel)
                            </button>
                            <button
                                type="button"
                                disabled={isDeleting}
                                onClick={confirmDeleteDocument}
                                className="px-6 py-2.5 min-h-[42px] bg-rose-600 hover:bg-rose-700 text-white rounded-xl font-black text-xs shadow-lg shadow-rose-200 transition-all active:scale-95 flex items-center gap-2 disabled:opacity-50 cursor-pointer"
                            >
                                {isDeleting ? (
                                    <>
                                        <span className="inline-block animate-spin text-xs">⏳</span>
                                        <span>ડિલીટ થઈ રહ્યું છે...</span>
                                    </>
                                ) : (
                                    <span>{docToDelete.is_locked ? "હા, ડિલીટ કરો (Delete)" : "હા, ડ્રાફ્ટ ડિલીટ કરો (Delete Draft)"}</span>
                                )}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );

    if (typeof document !== 'undefined') {
        return createPortal(modalContent, document.body);
    }
    return modalContent;
};

// Global backward compatibility
window.MyDocumentsModal = MyDocumentsModal;
export default MyDocumentsModal;
