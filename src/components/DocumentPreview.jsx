import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { trackEvent } from '../utils/analytics.js';
import { getHumanFieldLabel } from '../utils/formUtils.js';
/**
 * DocumentPreview — DOCX Template Engine Preview
 * ================================================
 * Architecture: DOCX → LibreOffice → PDF
 */
const DocumentPreview = ({ template, data, printRef, pageSize = 'A4', templateId, isDownloading, setIsDownloading, allTemplates, isLoggedIn, onLogin, onResetSplitLayout, splitRatio }) => {
    const [lastError, setLastError] = useState(null);
    const [pdfAvailable, setPdfAvailable] = useState(null);

    const hasAuthToken = Boolean(localStorage.getItem('authToken') || localStorage.getItem('token'));
    const isUserAuthenticated = isLoggedIn !== undefined ? Boolean(isLoggedIn) : hasAuthToken;
    const isVisitor = !isUserAuthenticated;

    useEffect(() => {
        const tId = template?.id || templateId;
        if (tId) {
            trackEvent('live_preview_opened', { template_id: tId });
        }
    }, [template?.id, templateId]);

    // Live Preview state
    const [isPreviewLoading, setIsPreviewLoading] = useState(false);
    const [previewError, setPreviewError] = useState(null);
    const [previewBlob, setPreviewBlob] = useState(null);
    const [autoSync, setAutoSync] = useState(true);
    const [showHighlights, setShowHighlights] = useState(true);
    const [isVarsExpanded, setIsVarsExpanded] = useState(false);
    const [isGuideExpanded, setIsGuideExpanded] = useState(false);
    const [searchQuery, setSearchQuery] = useState("");

    const previewContainerRef = React.useRef(null);
    const originalHtmlRef = React.useRef("");
    
    const activeFetchControllerRef = React.useRef(null);
    const previewVersionRef = React.useRef(0);
    const activeTimeoutsRef = React.useRef([]);

    const safeSetTimeout = (fn, delay) => {
        const id = setTimeout(fn, delay);
        activeTimeoutsRef.current.push(id);
        return id;
    };

    useEffect(() => {
        return () => {
            if (activeFetchControllerRef.current) {
                activeFetchControllerRef.current.abort();
            }
            activeTimeoutsRef.current.forEach(id => clearTimeout(id));
        };
    }, []);

    // ── Preview Protection (Disables copying, drag-selection, context menu strictly on preview content) ──
    useEffect(() => {
        const handleGlobalKeyDown = (e) => {
            const activeEl = document.activeElement;
            const isInsideInput = activeEl && (
                activeEl.tagName === 'INPUT' ||
                activeEl.tagName === 'TEXTAREA' ||
                activeEl.isContentEditable ||
                activeEl.closest('input') ||
                activeEl.closest('textarea')
            );
            if (isInsideInput) return;

            const isCtrlOrCmd = e.ctrlKey || e.metaKey;
            if (!isCtrlOrCmd) return;

            const key = e.key.toLowerCase();
            if (['a', 'c', 'x', 'p', 's'].includes(key)) {
                const previewEl = previewContainerRef.current;
                if (!previewEl) return;

                const selection = window.getSelection();
                const isSelectionInPreview = selection && selection.rangeCount > 0 &&
                    previewEl.contains(selection.getRangeAt(0).commonAncestorContainer);
                const isFocusInPreview = activeEl && previewEl.contains(activeEl);

                if (isSelectionInPreview || isFocusInPreview) {
                    e.preventDefault();
                    e.stopPropagation();
                    if (key === 'c' || key === 'x' || key === 'a') {
                        if (selection) selection.removeAllRanges();
                    }
                }
            }
        };

        const handleGlobalCopy = (e) => {
            const activeEl = document.activeElement;
            const isInsideInput = activeEl && (
                activeEl.tagName === 'INPUT' ||
                activeEl.tagName === 'TEXTAREA' ||
                activeEl.isContentEditable
            );
            if (isInsideInput) return;

            const previewEl = previewContainerRef.current;
            if (!previewEl) return;

            const selection = window.getSelection();
            if (selection && selection.rangeCount > 0) {
                const range = selection.getRangeAt(0);
                if (previewEl.contains(range.commonAncestorContainer) || previewEl.contains(range.startContainer)) {
                    e.preventDefault();
                    e.stopPropagation();
                    selection.removeAllRanges();
                }
            }
        };

        const handleSelectStart = (e) => {
            const previewEl = previewContainerRef.current;
            if (previewEl && previewEl.contains(e.target)) {
                const activeEl = document.activeElement;
                if (!activeEl || (activeEl.tagName !== 'INPUT' && activeEl.tagName !== 'TEXTAREA')) {
                    e.preventDefault();
                }
            }
        };

        document.addEventListener('keydown', handleGlobalKeyDown, true);
        document.addEventListener('copy', handleGlobalCopy, true);
        document.addEventListener('cut', handleGlobalCopy, true);
        document.addEventListener('selectstart', handleSelectStart, true);

        return () => {
            document.removeEventListener('keydown', handleGlobalKeyDown, true);
            document.removeEventListener('copy', handleGlobalCopy, true);
            document.removeEventListener('cut', handleGlobalCopy, true);
            document.removeEventListener('selectstart', handleSelectStart, true);
        };
    }, []);

    // Check LibreOffice availability on mount (deduplicated via shared getter)
    useEffect(() => {
        if (isDownloading) return;
        const fetchStatus = typeof window._getLibreOfficeStatus === 'function'
            ? window._getLibreOfficeStatus()
            : (window.apiFetch ? window.apiFetch('/api/documents/libreoffice-status').then(r => r.json()) : Promise.resolve({ available: false }));

        fetchStatus
            .then(d => setPdfAvailable(Boolean(d?.available)))
            .catch(() => setPdfAvailable(false));
    }, [isDownloading]);

    // Pre-warm DOCX preview libraries in background without blocking editor startup
    useEffect(() => {
        if (typeof window.loadDocxPreview === 'function' && (!window.docx || !window.JSZip)) {
            window.loadDocxPreview().catch(err => {
                console.warn('[DocumentPreview] Pre-warm notice (will retry on demand):', err?.message || err);
            });
        }
    }, []);

    // Clear stale errors when template changes
    useEffect(() => {
        setLastError(null);
        setPreviewError(null);
    }, [templateId]);

    const activeTemplateId = templateId || window._activeTemplateId;

    // Get template variables only (no stale cached fields)
    const templateKeys = React.useMemo(() => {
        const vars = template?.variables;
        if (!vars) return [];
        if (Array.isArray(vars)) {
            return vars.filter(v => !v.startsWith('#') && !v.startsWith('/'));
        }
        if (typeof vars === 'object') {
            const singles = vars.single_variables || [];
            const groups = Object.keys(vars.groups || {});
            return [...singles, ...groups];
        }
        return [];
    }, [template]);

    const filledCount = templateKeys.filter(key => {
        const val = data?.[key];
        return val !== null && val !== undefined && val !== '' && !(Array.isArray(val) && val.length === 0);
    }).length;
    const totalKeys = templateKeys.length;

    const applyHighlights = (highlight) => {
        if (!originalHtmlRef.current || !previewContainerRef.current) return;

        let html = originalHtmlRef.current;
        if (highlight) {
            // Replace filled markers
            html = html.replace(/\[\[\[VAR_START:([^\]]+)\]\]\]([\s\S]*?)\[\[\[VAR_END\]\]\]/g, (match, key, content) => {
                const displayName = key.split('.').pop().replace(/_/g, ' ');
                if (content.includes('[[[VAR_MISSING:')) {
                    if (displayName.toLowerCase() === 'index') {
                        return `<span class="dp-highlight-filled" data-var-path="${key}" title="Index: ${key}"></span>`;
                    }
                    return `<span class="dp-highlight-missing" data-var-path="${key}" title="Required field: ${key}">[${displayName} Required]</span>`;
                }
                return `<span class="dp-highlight-filled" data-var-path="${key}" title="Variable: ${key}">${content}</span>`;
            });
        } else {
            // Strip markers and replace missing markers with empty string
            html = html.replace(/\[\[\[VAR_START:([^\]]+)\]\]\]([\s\S]*?)\[\[\[VAR_END\]\]\]/g, (match, key, content) => {
                if (content.includes('[[[VAR_MISSING:')) {
                    return `<span data-var-path="${key}"></span>`;
                }
                return `<span data-var-path="${key}">${content}</span>`;
            });
        }
        previewContainerRef.current.innerHTML = html;
    };

    const scrollToField = (path, smooth = true) => {
        if (!path || !previewContainerRef.current) return;
        let element = previewContainerRef.current.querySelector(`[data-var-path="${path}"]`);

        // Fallback for paragraph repeaters / aliases
        if (!element) {
            const lowerPath = path.toLowerCase();
            if (lowerPath === 'para.text' || lowerPath === 'extra_paragraphs_text' || lowerPath === 'extra_paragraphs') {
                element = previewContainerRef.current.querySelector('[data-var-path^="EXTRA_PARAGRAPHS."]') ||
                          previewContainerRef.current.querySelector('[data-var-path="EXTRA_PARAGRAPHS"]') ||
                          previewContainerRef.current.querySelector('[data-var-path="para.text"]') ||
                          previewContainerRef.current.querySelector('[data-var-path="EXTRA_PARAGRAPHS_TEXT"]');
            } else if (path.includes('.')) {
                const parts = path.split('.');
                const lastPart = parts[parts.length - 1];
                element = previewContainerRef.current.querySelector(`[data-var-path="${lastPart}"]`) ||
                          previewContainerRef.current.querySelector(`[data-var-path^="${parts[0]}."]`);
            }
        }

        if (element) {
            element.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'center' });
            element.classList.remove('dp-pulse-active');
            void element.offsetWidth; // Force reflow
            element.classList.add('dp-pulse-active');
            safeSetTimeout(() => {
                element.classList.remove('dp-pulse-active');
            }, 2400);
        }
    };

    useEffect(() => {
        const handleScrollEvent = (e) => {
            const { path } = e.detail;
            scrollToField(path, true);
        };
        window.addEventListener('focus-preview-field', handleScrollEvent);
        return () => {
            window.removeEventListener('focus-preview-field', handleScrollEvent);
        };
    }, []);

    // Live preview fetch helper
    const fetchLivePreview = async (signal = null, customData = null) => {
        if (!activeTemplateId || !template) return;

        // Abort previous in-flight fetch
        if (activeFetchControllerRef.current) {
            activeFetchControllerRef.current.abort();
        }

        const controller = signal ? null : new AbortController();
        if (controller) {
            activeFetchControllerRef.current = controller;
        }

        const fetchSignal = signal || controller?.signal;
        const currentVersion = ++previewVersionRef.current;
        const rawData = customData !== null && customData !== undefined ? customData : (data || {});

        const activeTpl = template || (allTemplates && allTemplates.find(t =>
            t.id === activeTemplateId ||
            String(t.id) === String(activeTemplateId) ||
            String(t.numeric_id) === String(activeTemplateId) ||
            String(t.template_id) === String(activeTemplateId)
        ));

        const sanitizePayload = (raw) => {
            if (!raw || typeof raw !== 'object') return raw;
            const conds = activeTpl?.conditions || activeTpl?.variables?.conditions;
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

            // Known repeater collections extracted from template metadata
            const tplGroups = activeTpl?.groups || activeTpl?.variables?.groups || null;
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
                // Exclude all known scalar suffixes and entity scalar fields
                if (scalarSuffixes.some(s => lower.endsWith(s) || lower.includes('_entity_'))) {
                    return false;
                }
                if (tplGroupNames.length > 0) {
                    return tplGroupNames.some(g => g.toLowerCase() === lower);
                }
                // Fallback: Plural words or representative identifiers or already an array in raw
                return (
                    lower.includes('representative') ||
                    lower.includes('rep') ||
                    lower.endsWith('s') ||
                    Array.isArray(raw[name]) ||
                    Array.isArray(raw[Object.keys(raw).find(k => k.toLowerCase() === lower)])
                );
            };

            // Detect party pairs: e.g. VENDORS <-> VENDOR_REPRESENTATIVES, PURCHASERS <-> PURCHASER_REPRESENTATIVES
            // CRITICAL: party collection aliasing must ONLY apply to genuine repeater collections,
            // NEVER to scalar fields like VENDOR_ENTITY_NAME or VENDOR_ENTITY_PAN!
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

            // Defense-in-depth: Ensure NO scalar variable ever contains a list or object
            for (const [key, val] of Object.entries(out)) {
                if (!isRepeaterCollection(key)) {
                    if (Array.isArray(val) || (val !== null && typeof val === 'object')) {
                        out[key] = '';
                    }
                }
            }
            return out;
        };

        const payloadData = window.sanitizeTemplatePayload
            ? window.sanitizeTemplatePayload(rawData, activeTpl)
            : sanitizePayload(rawData);

        setIsPreviewLoading(true);
        setPreviewError(null);
        try {
            const token = localStorage.getItem('authToken') || localStorage.getItem('token');
            const headers = {
                'Content-Type': 'application/json'
            };
            if (token) {
                headers['Authorization'] = `Bearer ${token}`;
            }

            let res = await fetch(`${window.API_BASE || ''}/api/documents/generate?format=docx&preview=true`, {
                method: 'POST',
                headers,
                body: JSON.stringify({
                    template_id: String(activeTemplateId),
                    data: payloadData,
                    format: 'docx',
                    preview: true
                }),
                signal: fetchSignal
            });

            if (!res.ok) {
                let errMsg = `Preview generation failed (${res.status})`;
                try {
                    const errData = await res.json();
                    errMsg = errData.detail || errMsg;
                } catch (_) { }
                throw new Error(errMsg);
            }

            const blob = await res.blob();
            const arrayBuffer = await blob.arrayBuffer();

            if (currentVersion === previewVersionRef.current && !fetchSignal?.aborted) {
                setPreviewBlob(arrayBuffer);
            }
        } catch (err) {
            if (err.name === 'AbortError') return;
            console.error('[DocumentPreview] Live preview fetch error:', err);
            if (currentVersion === previewVersionRef.current && !fetchSignal?.aborted) {
                const msg = err.message || 'Failed to generate live preview';
                if (!msg.toLowerCase().includes('authenticated') && !msg.toLowerCase().includes('login')) {
                    setPreviewError(msg);
                }
            }
        } finally {
            if (currentVersion === previewVersionRef.current && !fetchSignal?.aborted) {
                setIsPreviewLoading(false);
            }
        }
    };

    // Debounced automatic updates upon data / template change
    useEffect(() => {
        if (!activeTemplateId || !template || !autoSync) return;

        const currentData = data;
        const timeoutId = safeSetTimeout(() => {
            fetchLivePreview(null, currentData);
        }, 300);

        return () => {
            clearTimeout(timeoutId);
        };
    }, [activeTemplateId, template, data, autoSync]);

    // docx-preview rendering effect
    useEffect(() => {
        let active = true;
        if (!previewBlob || !previewContainerRef.current) return;

        const renderPreview = async () => {
            try {
                if ((!window.docx || !window.JSZip) && window.loadDocxPreview) {
                    await window.loadDocxPreview();
                }
                if (!window.docx || !window.JSZip) {
                    throw new Error("docx-preview library or JSZip is not loaded");
                }
                previewContainerRef.current.innerHTML = "";
                await window.docx.renderAsync(
                    previewBlob,
                    previewContainerRef.current,
                    undefined,
                    {
                        breakPages: true,
                        inWrapper: true,
                        ignoreWidth: false,
                        ignoreHeight: false,
                        experimental: true
                    }
                );
                if (active) {
                    originalHtmlRef.current = previewContainerRef.current.innerHTML;
                    applyHighlights(showHighlights);
                    if (window.activeFocusedFieldPath) {
                        safeSetTimeout(() => {
                            scrollToField(window.activeFocusedFieldPath, false);
                        }, 50);
                    }
                }
            } catch (err) {
                console.error('[DocumentPreview] Render error:', err);
                if (active) {
                    setPreviewError("Render failed: " + err.message);
                }
            }
        };

        renderPreview();

        return () => {
            active = false;
        };
    }, [previewBlob, showHighlights]);

    // Fast toggle update effect without fetching from server
    useEffect(() => {
        if (originalHtmlRef.current && previewContainerRef.current) {
            applyHighlights(showHighlights);
        }
    }, [showHighlights]);



    if (!template || !activeTemplateId) {
        return (
            <div className="h-full w-full flex items-center justify-center bg-slate-50 dp-container">
                <div className="text-center text-slate-400 p-8">
                    <div className="text-5xl mb-4">📄</div>
                    <p className="font-black uppercase tracking-widest text-sm">Select a template to begin</p>
                </div>
            </div>
        );
    }

    const hasDocxFile = template?.file_path || template?.filePath;

    return (
        <div ref={printRef} className="h-full w-full overflow-hidden flex flex-col relative dp-container">
            {/* Scoped Styling Header */}
            <div className="px-3 sm:px-6 py-3 sm:py-4 border-b border-slate-200 bg-white/80 backdrop-blur-sm z-10 dp-header flex-shrink-0">
                <div className="flex flex-wrap items-center justify-between gap-2 sm:gap-4">
                    <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
                        <div className="p-2 sm:p-2.5 bg-blue-600 rounded-xl text-white shadow-lg shadow-blue-200 flex-shrink-0">
                            <svg width="18" height="18" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                            </svg>
                        </div>
                        <div className="min-w-0">
                            <h3 className="font-black text-slate-800 text-sm tracking-tight truncate">દસ્તાવેજ પ્રિવ્યૂ (Live Preview)</h3>
                            <p className="text-[11px] font-semibold text-slate-500 mt-0.5 truncate">
                                અસલ ફોર્મેટિંગ સાથે જીવંત દસ્તાવેજ પૂર્વદર્શન
                            </p>
                        </div>
                    </div>

                    {/* Status Indicators row */}
                    <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                        {/* Highlight Toggle */}
                        <div className="flex items-center gap-2 bg-slate-50 border border-slate-100 rounded-full px-3 py-1.5 shadow-sm">
                            <span className="text-[10px] font-black text-slate-500 uppercase tracking-wider">Highlight Variables</span>
                            <label className="dp-switch">
                                <input
                                    type="checkbox"
                                    checked={showHighlights}
                                    onChange={(e) => setShowHighlights(e.target.checked)}
                                    id="toggle-show-highlights"
                                />
                                <span className="dp-slider"></span>
                            </label>
                        </div>

                        {/* Auto Sync Toggle */}
                        <div className="flex items-center gap-2 bg-slate-50 border border-slate-100 rounded-full px-3 py-1.5 shadow-sm">
                            <span className="text-[10px] font-black text-slate-500 uppercase tracking-wider">Live Sync</span>
                            <label className="dp-switch">
                                <input
                                    type="checkbox"
                                    checked={autoSync}
                                    onChange={(e) => setAutoSync(e.target.checked)}
                                    id="toggle-auto-sync"
                                />
                                <span className="dp-slider"></span>
                            </label>
                        </div>

                        {/* PDF Engine Status badge */}
                        <span className={`dp-status-badge ${pdfAvailable ? 'dp-status-ready' : 'dp-status-info'}`}>
                            <span className="w-1.5 h-1.5 rounded-full bg-current"></span>
                            {pdfAvailable === null ? 'Checking PDF Engine...' : pdfAvailable ? 'PDF Engine: Ready' : 'DOCX only'}
                        </span>

                        {/* Reset Layout Control (Desktop) */}
                        {typeof onResetSplitLayout === 'function' && (
                            <button
                                id="btn-preview-reset-layout"
                                type="button"
                                onClick={onResetSplitLayout}
                                title="Reset Form & Preview Layout to 38:62 (લેઆઉટ રીસેટ કરો)"
                                aria-label="Reset Form and Preview Layout to 38:62"
                                className="hidden lg:flex items-center gap-1.5 bg-white hover:bg-blue-50 border border-slate-200 hover:border-blue-300 text-slate-700 hover:text-blue-600 rounded-full px-3 py-1.5 text-[11px] font-black shadow-xs transition active:scale-95 cursor-pointer"
                            >
                                <span className="text-blue-600">↺</span>
                                <span>38:62 Layout</span>
                                {splitRatio && Math.round(splitRatio) !== 38 && (
                                    <span className="text-[10px] text-slate-400 font-bold">({Math.round(splitRatio)}:{Math.round(100 - splitRatio)})</span>
                                )}
                            </button>
                        )}
                    </div>
                </div>
            </div>

            <div className="flex-1 overflow-y-auto custom-scrollbar p-6 space-y-6">

                {/* Public Visitor Sample Notice Banner */}
                {isVisitor && (
                    <div id="public-sample-preview-banner" className="bg-gradient-to-r from-blue-50 to-indigo-50 border-2 border-blue-200 rounded-2xl p-4 shadow-sm">
                        <div className="flex items-start justify-between gap-4 flex-wrap sm:flex-nowrap">
                            <div className="flex items-start gap-3">
                                <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center flex-shrink-0 shadow-md">
                                    <span className="text-xl">📄</span>
                                </div>
                                <div>
                                    <div className="flex items-center gap-2">
                                        <span className="text-[10px] font-black uppercase tracking-widest px-2 py-0.5 bg-blue-100 text-blue-800 rounded-md">
                                            નમૂનો / Sample
                                        </span>
                                        <h4 className="font-bold text-slate-800 text-sm">
                                            આ દસ્તાવેજનો નમૂનો (Sample Document Preview)
                                        </h4>
                                    </div>
                                    <p className="text-slate-600 text-xs mt-1 leading-relaxed">
                                        Login વગર પૂર્વદર્શન જોઈ શકો છો. તમારી વિગતો સાથે સાચો દસ્તાવેજ બનાવવા અને ડાઉનલોડ કરવા માટે લૉગિન કરો.
                                    </p>
                                </div>
                            </div>
                            <button
                                type="button"
                                id="btn-public-preview-login"
                                onClick={() => {
                                    if (typeof onLogin === 'function') {
                                        onLogin();
                                    } else if (typeof window.openAuthModal === 'function') {
                                        window.openAuthModal();
                                    } else {
                                        const desktopBtn = document.getElementById('gov-header-login-btn');
                                        const mobileBtn = document.getElementById('gov-header-mobile-login-btn');
                                        const targetBtn = (desktopBtn && desktopBtn.offsetParent !== null)
                                            ? desktopBtn
                                            : (mobileBtn && mobileBtn.offsetParent !== null)
                                                ? mobileBtn
                                                : (desktopBtn || mobileBtn);
                                        if (targetBtn) targetBtn.click();
                                    }
                                }}
                                className="whitespace-nowrap px-4 py-2.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-black rounded-xl shadow-md transition-all active:scale-95 flex items-center gap-1.5 flex-shrink-0 cursor-pointer"
                            >
                                <span>🚀 Login / Register to Generate</span>
                            </button>
                        </div>
                    </div>
                )}

                {/* Dashboard Card */}
                <div className="dp-card p-5 space-y-4">
                    {/* Header Details */}
                    <div className="flex flex-wrap items-center justify-between gap-4 pb-3 border-b border-slate-100">
                        <div>
                            <span className="text-[10px] font-bold text-slate-500 tracking-wide">સક્રિય નમૂનો (Active Template)</span>
                            <h4 className="font-extrabold text-slate-800 text-base mt-0.5">{template?.name || '—'}</h4>
                        </div>
                        <div className="text-right">
                            <span className="text-[10px] font-bold text-slate-500 tracking-wide">પ્રગતિ (Completion)</span>
                            <div className="flex items-center gap-2 mt-0.5">
                                <span className="text-xs font-black text-blue-700">{filledCount} / {totalKeys} વિગતો</span>
                                <span className="text-[10px] font-extrabold px-1.5 py-0.5 bg-blue-50 text-blue-700 rounded-md">
                                    {totalKeys > 0 ? Math.round((filledCount / totalKeys) * 100) : 0}%
                                </span>
                            </div>
                        </div>
                    </div>

                    {/* Progress Bar */}
                    <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                        <div
                            className="h-full bg-gradient-to-r from-blue-500 to-emerald-500 rounded-full transition-all duration-500"
                            style={{ width: `${totalKeys > 0 ? (filledCount / totalKeys) * 100 : 0}%` }}
                        />
                    </div>

                    {/* Action Buttons & Sync */}
                    <div className="w-full">
                        <button
                            onClick={() => fetchLivePreview()}
                            disabled={isPreviewLoading || !activeTemplateId}
                            className="dp-btn dp-btn-secondary w-full"
                            id="btn-sync-preview"
                            title="Force sync preview"
                        >
                            {isPreviewLoading ? (
                                <>
                                    <svg className="animate-spin w-4 h-4" fill="none" viewBox="0 0 24 24">
                                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                                    </svg>
                                    Syncing...
                                </>
                            ) : (
                                <>
                                    <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M4 4v5h.582m15.356 2A8.001 8.001 0 1121.21 8H12" />
                                    </svg>
                                    પ્રિવ્યૂ અપડેટ કરો (Sync Preview)
                                </>
                            )}
                        </button>
                    </div>
                </div>

                {/* Collapsible Variable Summary Card */}
                {totalKeys > 0 && (
                    <div className="dp-card">
                        <button
                            type="button"
                            onClick={() => setIsVarsExpanded(!isVarsExpanded)}
                            className="w-full px-5 py-4 flex items-center justify-between text-left hover:bg-slate-50/50 transition-colors"
                        >
                            <div className="flex items-center gap-2">
                                <span className="text-sm">🔍</span>
                                <span className="text-xs font-black text-slate-700 tracking-wide">
                                    ભરેલી વિગતોનો સારાંશ (Field Summary: {filledCount}/{totalKeys})
                                </span>
                            </div>
                            <svg
                                className={`w-4 h-4 text-slate-500 transition-transform duration-200 ${isVarsExpanded ? 'rotate-180' : ''}`}
                                fill="none" stroke="currentColor" viewBox="0 0 24 24"
                            >
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M19 9l-7 7-7-7" />
                            </svg>
                        </button>

                        {isVarsExpanded && (
                            <div className="px-5 pb-5 pt-1 border-t border-slate-100 space-y-4">
                                {/* Search input */}
                                <div className="relative mt-3">
                                    <span className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-400 text-xs">
                                        🔍
                                    </span>
                                    <input
                                        type="text"
                                        placeholder="વિગત શોધો (Search fields)..."
                                        aria-label="વિગત શોધો (Search fields)"
                                        value={searchQuery}
                                        onChange={(e) => setSearchQuery(e.target.value)}
                                        className="w-full pl-8 pr-3 py-2 border border-slate-200 rounded-lg text-xs font-medium text-slate-700 focus:outline-none focus:border-blue-500"
                                    />
                                </div>

                                <div className="space-y-1.5 max-h-56 overflow-y-auto custom-scrollbar">
                                    {templateKeys
                                        .filter(k => {
                                            const q = searchQuery.toLowerCase();
                                            if (!q) return true;
                                            const fieldLabel = getHumanFieldLabel(k, template?.fields?.[k] || {}).toLowerCase();
                                            return k.toLowerCase().includes(q) || fieldLabel.includes(q);
                                        })
                                        .map(key => {
                                            const val = data?.[key];
                                            const isEmpty = val === '' || val === null || val === undefined ||
                                                (Array.isArray(val) && val.length === 0);
                                            const fieldLabel = getHumanFieldLabel(key, template?.fields?.[key] || {});
                                            return (
                                                <div key={key} className="dp-var-row">
                                                    <div className="flex items-center gap-2 min-w-0">
                                                        <span className={`w-2 h-2 rounded-full flex-shrink-0 ${isEmpty ? 'bg-amber-400' : 'bg-emerald-500'}`} />
                                                        <span className="dp-var-name truncate max-w-[200px]" title={fieldLabel}>
                                                            {fieldLabel}
                                                        </span>
                                                    </div>
                                                    <span className={`dp-var-value truncate ${isEmpty ? 'dp-var-empty' : ''}`}>
                                                        {isEmpty ? 'બાકી' : Array.isArray(val) ? `[${val.length} વિગત]` : String(val)}
                                                    </span>
                                                </div>
                                            );
                                        })}
                                </div>
                            </div>
                        )}
                    </div>
                )}

                {/* Errors/Success alerts */}
                {lastError && (
                    <div className="bg-red-50 border border-red-200 rounded-2xl p-4 flex items-start gap-3">
                        <span className="text-xl flex-shrink-0">❌</span>
                        <div>
                            <p className="font-black text-red-800 text-sm mb-1">Action Failed</p>
                            <p className="text-red-600 text-xs leading-relaxed">{lastError}</p>
                        </div>
                    </div>
                )}

                {previewError && (
                    <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 flex items-start gap-3">
                        <span className="text-xl flex-shrink-0">⚠️</span>
                        <div>
                            <p className="font-black text-amber-800 text-sm mb-1">Preview Notice</p>
                            <p className="text-amber-600 text-xs leading-relaxed">{previewError}</p>
                        </div>
                    </div>
                )}



                {!hasDocxFile && (
                    <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 flex items-start gap-3">
                        <span className="text-xl flex-shrink-0">⚠️</span>
                        <div>
                            <p className="font-black text-amber-800 text-sm mb-1">No DOCX Template Attached</p>
                            <p className="text-amber-600 text-xs leading-relaxed">
                                આ નમૂનાની ફાઇલ હાલમાં ઉપલબ્ધ નથી — કૃપા કરીને અન્ય દસ્તાવેજ પસંદ કરો અથવા સપોર્ટનો સંપર્ક કરો.
                            </p>
                        </div>
                    </div>
                )}

                {/* Inline Document Preview Workspace */}
                <div className="space-y-3">
                    <div className="flex items-center justify-between">
                        <h5 className="text-[10px] font-black text-slate-400 uppercase tracking-widest">
                            {isVisitor ? "Document Preview (Sample / નમૂનો)" : "Document Preview (Live)"}
                        </h5>
                        {isPreviewLoading && (
                            <span className="text-[10px] font-bold text-blue-500 animate-pulse">
                                Recompiling...
                            </span>
                        )}
                    </div>

                    {/* Preview Notice Banner */}
                    <div id="dp-preview-security-notice" className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 border border-slate-200/90 rounded-2xl px-4 py-2.5 text-xs text-slate-700 shadow-2xs">
                        <div className="flex items-center gap-2">
                            <span className="text-sm">🔒</span>
                            <span className="font-bold text-slate-700">
                                Preview only. Final document is available after Finalize.
                            </span>
                            <span className="text-slate-400 hidden md:inline">•</span>
                            <span className="font-gujarati text-slate-500 hidden md:inline text-[11px]">
                                આ માત્ર પ્રિવ્યૂ છે. અંતિમ દસ્તાવેજ Finalize કર્યા પછી ઉપલબ્ધ થશે.
                            </span>
                        </div>
                        <span className="text-[10px] font-black uppercase tracking-wider text-blue-700 bg-blue-50 border border-blue-200/80 px-2.5 py-0.5 rounded-md">
                            Protected Preview
                        </span>
                    </div>

                    <div
                        className="dp-preview-workspace select-none"
                        onContextMenu={(e) => { e.preventDefault(); e.stopPropagation(); }}
                        onCopy={(e) => { e.preventDefault(); e.stopPropagation(); }}
                        onCut={(e) => { e.preventDefault(); e.stopPropagation(); }}
                        onDragStart={(e) => { e.preventDefault(); e.stopPropagation(); }}
                    >
                        <div className="dp-paper-container select-none">
                            {/* Loader / Skeletons */}
                            {isPreviewLoading && !previewBlob && (
                                <div className="p-16 space-y-6">
                                    <div className="dp-skeleton-title"></div>
                                    <div className="space-y-3">
                                        <div className="dp-skeleton-line w-full"></div>
                                        <div className="dp-skeleton-line w-[95%]"></div>
                                        <div className="dp-skeleton-line w-[98%]"></div>
                                        <div className="dp-skeleton-line w-[90%]"></div>
                                        <div className="dp-skeleton-line w-[85%]"></div>
                                    </div>
                                    <div className="pt-8 space-y-3">
                                        <div className="dp-skeleton-line w-[40%]"></div>
                                        <div className="dp-skeleton-line w-[45%]"></div>
                                    </div>
                                </div>
                            )}

                            {/* Render Target */}
                            <div
                                ref={previewContainerRef}
                                className="w-full select-none"
                                style={{ display: (!isPreviewLoading || previewBlob) ? 'block' : 'none' }}
                            />

                            {/* Empty Preview Message */}
                            {!previewBlob && !isPreviewLoading && (
                                <div className="text-center py-24 text-slate-400 p-8">
                                    <div className="text-4xl mb-3">📄</div>
                                    <p className="text-xs font-bold tracking-wider text-slate-600">
                                        પૂર્વદર્શન તૈયાર નથી (No preview loaded)
                                    </p>
                                    <p className="text-[11px] text-slate-500 mt-1">
                                        ફોર્મમાં વિગતો ભરો અથવા &quot;Sync Preview&quot; પર ક્લિક કરો.
                                    </p>
                                </div>
                            )}
                        </div>
                    </div>
                </div>

                {/* Collapsible Workflow Guide */}
                <div className="dp-card">
                    <button
                        onClick={() => setIsGuideExpanded(!isGuideExpanded)}
                        className="w-full px-5 py-4 flex items-center justify-between text-left hover:bg-slate-50/50 transition-colors"
                    >
                        <div className="flex items-center gap-2">
                            <span className="text-sm">💡</span>
                            <span className="text-xs font-black text-slate-700 tracking-wide">
                                આ પ્રક્રિયા કેવી રીતે કામ કરે છે? (How It Works)
                            </span>
                        </div>
                        <svg
                            className={`w-4 h-4 text-slate-500 transition-transform duration-200 ${isGuideExpanded ? 'rotate-180' : ''}`}
                            fill="none" stroke="currentColor" viewBox="0 0 24 24"
                        >
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M19 9l-7 7-7-7" />
                        </svg>
                    </button>

                    {isGuideExpanded && (
                        <div className="px-5 pb-5 pt-1 border-t border-slate-100 space-y-3.5">
                            <div className="h-4" />
                            {[
                                { step: '1', icon: '📋', title: 'યોગ્ય દસ્તાવેજ નમૂનો પસંદ કરો', desc: 'તમારી જરૂરિયાત મુજબ પ્રમાણિત ગુજરાતી કાનૂની નમૂનો પસંદ કરો' },
                                { step: '2', icon: '🔍', title: 'જરૂરી વિગતોનું સરળ ફોર્મ', desc: 'દસ્તાવેજમાં આવતી તમામ વિગતો વિભાગ મુજબ અહીં દેખાય છે' },
                                { step: '3', icon: '✍️', title: 'ફોર્મમાં સાચી માહિતી ભરો', desc: 'પક્ષકારો, મિલકત અને તારીખની વિગતો દાખલ કરો અને ડ્રાફ્ટ સેવ કરો' },
                                { step: '4', icon: '⚙️', title: 'ચોકસાઈપૂર્વક દસ્તાવેજ તૈયાર થાય છે', desc: 'તમામ માહિતી અસલ કોર્ટ/કચેરી ફોર્મેટિંગ સાથે ગોઠવાઈ જાય છે' },
                                { step: '5', icon: '📥', title: 'ફાઇનલ લોક અને ડાઉનલોડ', desc: 'પ્રિવ્યૂ ચકાસીને ફાઇનલ લોક કરો અને Word (DOCX) કે PDF ડાઉનલોડ કરો' },
                            ].map(item => (
                                <div key={item.step} className="flex items-start gap-3">
                                    <span className="w-5.5 h-5.5 bg-blue-50 text-blue-600 border border-blue-100 rounded-full text-[10px] font-black flex items-center justify-center flex-shrink-0 mt-0.5">
                                        {item.step}
                                    </span>
                                    <div>
                                        <span className="text-xs font-extrabold text-slate-700">{item.icon} {item.title}</span>
                                        <p className="text-[10px] text-slate-400 font-medium leading-normal mt-0.5">{item.desc}</p>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>

            </div>
        </div>
    );
};

// Global backward compatibility
window.DocumentPreview = DocumentPreview;
export default DocumentPreview;
