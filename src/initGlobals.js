import React from 'react';
import ReactDOM from 'react-dom/client';

window.React = React;
window.ReactDOM = ReactDOM;

// Shim React internal symbols for Recharts / UMD libraries if needed
try {
    if (!React.ForwardRef) React.ForwardRef = Symbol.for('react.forward_ref');
    if (!React.Memo) React.Memo = Symbol.for('react.memo');
    if (!React.Fragment) React.Fragment = Symbol.for('react.fragment');
    if (!React.Portal) React.Portal = Symbol.for('react.portal');
    if (!React.Profiler) React.Profiler = Symbol.for('react.profiler');
    if (!React.StrictMode) React.StrictMode = Symbol.for('react.strict_mode');
    if (!React.Suspense) React.Suspense = Symbol.for('react.suspense');
    if (!React.ContextProvider) React.ContextProvider = Symbol.for('react.provider');
    if (!React.ContextConsumer) React.ContextConsumer = Symbol.for('react.context');
} catch (e) {
    console.warn('[initGlobals] React compat shim failed:', e.message);
}

window.useState = React.useState;
window.useEffect = React.useEffect;
window.useRef = React.useRef;
window.useMemo = React.useMemo;
window.useCallback = React.useCallback;
window.useContext = React.useContext;
window.useReducer = React.useReducer;

// Shared cached promise for LibreOffice / PDF engine status to prevent duplicate concurrent network calls
let _libreOfficeStatusPromise = null;
window._getLibreOfficeStatus = function (forceRefresh = false) {
    if (!_libreOfficeStatusPromise || forceRefresh) {
        const fetcher = window.apiFetch
            ? window.apiFetch('/api/documents/libreoffice-status')
            : fetch(`${window.API_BASE || ''}/api/documents/libreoffice-status`);
        _libreOfficeStatusPromise = Promise.resolve(fetcher)
            .then(r => {
                if (typeof r.json === 'function') return r.json();
                return r;
            })
            .catch(err => {
                _libreOfficeStatusPromise = null;
                throw err;
            });
    }
    return _libreOfficeStatusPromise;
};

// Safe pre-warming and concurrency deduplication for DOCX preview libraries
let _docxPreviewLoadPromise = null;
const origLoadDocxPreview = window.loadDocxPreview;
window.loadDocxPreview = function () {
    if (window.docx && window.JSZip) return Promise.resolve(window.docx);
    if (_docxPreviewLoadPromise) return _docxPreviewLoadPromise;
    const loader = typeof origLoadDocxPreview === 'function' ? origLoadDocxPreview : null;
    if (loader) {
        _docxPreviewLoadPromise = loader().catch(err => {
            _docxPreviewLoadPromise = null;
            throw err;
        });
        return _docxPreviewLoadPromise;
    }
    if (window.loadScript) {
        _docxPreviewLoadPromise = (async () => {
            if (!window.JSZip) {
                try {
                    await window.loadScript('/vendor/jszip.min.js');
                } catch (_) {
                    await window.loadScript('https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js');
                }
            }
            if (!window.docx) {
                try {
                    await window.loadScript('/vendor/docx-preview.min.js');
                } catch (_) {
                    await window.loadScript('https://cdn.jsdelivr.net/npm/docx-preview@0.1.15/dist/docx-preview.min.js');
                }
            }
            return window.docx;
        })().catch(err => {
            _docxPreviewLoadPromise = null;
            throw err;
        });
        return _docxPreviewLoadPromise;
    }
    return Promise.resolve(window.docx);
};
