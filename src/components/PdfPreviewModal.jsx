import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { createPortal } from 'react-dom';

const PdfPreviewModal = ({ pdfUrl, onClose, activeTemplateId }) => {
    const [zoom, setZoom] = useState(100);

    // ── ESC key handler ──
    useEffect(() => {
        const handleKeyDown = (e) => {
            if (e.key === 'Escape') {
                e.preventDefault();
                e.stopPropagation();
                onClose();
            }
        };
        document.addEventListener('keydown', handleKeyDown);
        return () => document.removeEventListener('keydown', handleKeyDown);
    }, [onClose]);

    // ── Body scroll lock ──
    useEffect(() => {
        const originalOverflow = document.body.style.overflow;
        const originalPaddingRight = document.body.style.paddingRight;

        // Calculate scrollbar width to prevent layout shift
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

    const handleBackdropClick = (e) => {
        if (e.target === e.currentTarget) {
            onClose();
        }
    };

    const handleZoomIn = () => {
        setZoom(prev => Math.min(prev + 25, 200));
    };

    const handleZoomOut = () => {
        setZoom(prev => Math.max(prev - 25, 50));
    };

    const handleDownload = () => {
        if (!pdfUrl) return;
        const a = document.createElement('a');
        a.href = pdfUrl;
        a.download = `preview_${activeTemplateId || 'document'}.pdf`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
    };

    const modalMarkup = (
        <div
            className="fixed inset-0 bg-slate-900/80 backdrop-blur-sm z-[99999] flex items-center justify-center p-4 md:p-6"
            onClick={handleBackdropClick}
            role="dialog"
            aria-modal="true"
            aria-label="PDF Preview"
        >
            {/* Modal Container */}
            <div className="bg-slate-950 border border-slate-800 rounded-2xl w-full max-w-5xl h-[90vh] flex flex-col overflow-hidden shadow-2xl animate-fade-in">
                
                {/* ── Sticky Top Toolbar ── */}
                <div className="flex flex-wrap items-center justify-between gap-2.5 px-3 py-3 sm:px-6 sm:py-4 bg-slate-900 border-b border-slate-800 text-white shrink-0">
                    
                    {/* Left: Title */}
                    <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
                        <span className="text-lg sm:text-xl shrink-0">📄</span>
                        <div className="min-w-0">
                            <h2 className="font-black text-white text-sm sm:text-base tracking-tight truncate">
                                દસ્તાવેજ પીડીએફ પૂર્વદર્શન
                            </h2>
                            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-widest mt-0.5 font-sans truncate">
                                PDF Document Layout Preview
                            </p>
                        </div>
                    </div>

                    {/* Middle + Right: Controls & Close */}
                    <div className="flex items-center gap-2 sm:gap-3 flex-wrap ml-auto">
                        <div className="flex items-center bg-slate-800 rounded-xl p-1 border border-slate-700">
                            <button
                                onClick={handleZoomOut}
                                disabled={zoom <= 50}
                                className="p-2 text-slate-300 hover:text-white disabled:opacity-40 hover:bg-slate-700 rounded-lg transition-all min-w-[36px] min-h-[36px] flex items-center justify-center"
                                title="નાનું કરો (Zoom Out)"
                                aria-label="નાનું કરો (Zoom Out)"
                                type="button"
                            >
                                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M20 12H4" />
                                </svg>
                            </button>
                            <span className="px-2 sm:px-3 text-xs font-black text-slate-300 w-11 sm:w-12 text-center font-sans">
                                {zoom}%
                            </span>
                            <button
                                onClick={handleZoomIn}
                                disabled={zoom >= 200}
                                className="p-2 text-slate-300 hover:text-white disabled:opacity-40 hover:bg-slate-700 rounded-lg transition-all min-w-[36px] min-h-[36px] flex items-center justify-center"
                                title="મોટું કરો (Zoom In)"
                                aria-label="મોટું કરો (Zoom In)"
                                type="button"
                            >
                                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M12 4v16m8-8H4" />
                                </svg>
                            </button>
                        </div>

                        <button
                            onClick={handleDownload}
                            className="bg-blue-600 hover:bg-blue-700 text-white px-3 sm:px-4 py-2 rounded-xl text-xs font-black tracking-wider transition-all flex items-center gap-1.5 shadow-md active:scale-95 font-sans min-h-[40px]"
                            title="પીડીએફ ડાઉનલોડ કરો (Download Watermarked Preview PDF)"
                            aria-label="Download Preview PDF"
                            type="button"
                        >
                            <svg className="w-4 h-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                            </svg>
                            <span>Download Preview PDF</span>
                        </button>

                        <button
                            onClick={onClose}
                            className="p-2 hover:bg-red-500/20 hover:text-red-400 text-slate-300 rounded-xl transition-all min-w-[40px] min-h-[40px] flex items-center justify-center"
                            title="બંધ કરો (Close) — ESC"
                            aria-label="પૂર્વદર્શન બંધ કરો (Close PDF Preview)"
                            id="btn-pdf-preview-close"
                            type="button"
                        >
                            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M6 18L18 6M6 6l12 12" />
                            </svg>
                        </button>
                    </div>
                </div>

                {/* ── Sub-header: Preview Notice ── */}
                <div className="bg-amber-950/70 border-b border-amber-800/60 px-3 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-200 shrink-0">
                    <div className="flex items-center gap-2 min-w-0">
                        <span className="text-sm shrink-0">🔒</span>
                        <span className="font-bold">
                            Preview only. Final document is available after Finalize.
                        </span>
                        <span className="text-amber-500/60 hidden sm:inline">•</span>
                        <span className="font-gujarati text-amber-300/80 hidden sm:inline text-[11px]">
                            આ માત્ર પ્રિવ્યૂ છે. અંતિમ દસ્તાવેજ Finalize કર્યા પછી ઉપલબ્ધ થશે.
                        </span>
                    </div>
                    <span className="text-[10px] font-black uppercase tracking-wider px-2 py-0.5 rounded bg-amber-900/60 text-amber-300 border border-amber-700/50">
                        Watermarked Copy
                    </span>
                </div>

                {/* Mobile browser inline PDF tip */}
                <div className="sm:hidden bg-slate-800/95 border-b border-slate-700 px-3 py-2 flex items-center justify-between gap-2 text-[11px] text-slate-200 shrink-0">
                    <span>મોબાઈલમાં PDF ન દેખાય તો સીધું ડાઉનલોડ કરો:</span>
                    <button
                        type="button"
                        onClick={handleDownload}
                        className="px-2.5 py-1 bg-blue-600 text-white rounded-lg font-bold shrink-0"
                    >
                        📥 PDF ખોલો
                    </button>
                </div>

                {/* ── Modal Body (PDF Viewer) ── */}
                <div className="flex-1 bg-slate-800 overflow-auto p-3 sm:p-6 flex justify-center items-start custom-scrollbar">
                    <div
                        style={{
                            width: `${zoom}%`,
                            height: '100%',
                            minHeight: '75vh',
                            transition: 'width 0.2s ease'
                        }}
                        className="bg-white rounded-xl shadow-2xl overflow-hidden flex flex-col"
                    >
                        <object
                            data={pdfUrl}
                            type="application/pdf"
                            className="w-full h-full min-h-[75vh] flex-1 rounded-xl"
                            aria-label="PDF Document Preview"
                        >
                            <iframe
                                src={`${pdfUrl}#toolbar=1`}
                                className="w-full h-full border-0 min-h-[75vh]"
                                title="PDF Preview Viewer"
                            >
                                <div className="p-8 text-center text-slate-700 font-sans">
                                    <p className="mb-3 font-bold">
                                        તમારું બ્રાઉઝર સીધું PDF પૂર્વદર્શન દર્શાવી શકતું નથી.
                                    </p>
                                    <button
                                        type="button"
                                        onClick={handleDownload}
                                        className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-lg text-sm shadow-md"
                                    >
                                        📄 PDF ડાઉનલોડ કરો (Download PDF)
                                    </button>
                                </div>
                            </iframe>
                        </object>
                    </div>
                </div>
            </div>
        </div>
    );

    return typeof document !== 'undefined' ? createPortal(modalMarkup, document.body) : modalMarkup;
};

// Global backward compatibility
window.PdfPreviewModal = PdfPreviewModal;
export default PdfPreviewModal;
