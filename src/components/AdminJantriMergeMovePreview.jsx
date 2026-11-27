import React, { useState, useEffect } from 'react';

const ENTITY_OPTIONS = [
    { value: 'TALUKA', label: 'તાલુકો (Taluka)' },
    { value: 'VILLAGE', label: 'ગામ / વિસ્તાર (Village / Area)' },
    { value: 'DISTRICT', label: 'જિલ્લો (District)' },
    { value: 'LOCAL_BODY', label: 'નગરપાલિકા / સત્તામંડળ (Local Body)' },
    { value: 'TP_SCHEME', label: 'TP સ્કીમ (TP Scheme)' },
];

export default function AdminJantriMergeMovePreview({ apiBase = '', getAuthHeaders, districts = [] }) {
    const [mode, setMode] = useState('MERGE'); // 'MERGE' | 'MOVE'
    const [entityType, setEntityType] = useState('TALUKA');
    const [sourceId, setSourceId] = useState('');
    const [targetId, setTargetId] = useState('');

    const [sourceOptions, setSourceOptions] = useState([]);
    const [targetOptions, setTargetOptions] = useState([]);
    const [loadingOpts, setLoadingOpts] = useState(false);

    const [preview, setPreview] = useState(null);
    const [loadingPreview, setLoadingPreview] = useState(false);
    const [errMsg, setErrMsg] = useState('');

    // Load candidate master records for selectors (read-only)
    useEffect(() => {
        let mounted = true;
        setSourceId('');
        setTargetId('');
        setPreview(null);
        setErrMsg('');

        const loadOptions = async () => {
            setLoadingOpts(true);
            try {
                const headers = getAuthHeaders ? getAuthHeaders() : {};
                let url = '';
                if (entityType === 'DISTRICT') {
                    url = `${apiBase}/api/admin/jantri/masters/districts?deleted_filter=ACTIVE_ONLY`;
                } else if (entityType === 'TALUKA') {
                    url = `${apiBase}/api/admin/jantri/masters/talukas?deleted_filter=ACTIVE_ONLY`;
                } else if (entityType === 'VILLAGE') {
                    url = `${apiBase}/api/admin/jantri/masters/areas?page=1&limit=300&deleted_filter=ACTIVE_ONLY`;
                } else if (entityType === 'LOCAL_BODY') {
                    url = `${apiBase}/api/admin/jantri/masters/local-bodies?deleted_filter=ACTIVE_ONLY`;
                } else if (entityType === 'TP_SCHEME') {
                    url = `${apiBase}/api/admin/jantri/masters/tp-schemes?deleted_filter=ACTIVE_ONLY`;
                }
                const res = await fetch(url, { headers, credentials: 'include' });
                const data = await res.json();
                const list = Array.isArray(data) ? data : (data.items || []);
                if (mounted) {
                    setSourceOptions(list);
                    if (mode === 'MERGE') {
                        setTargetOptions(list);
                    } else if (entityType === 'VILLAGE') {
                        const tRes = await fetch(`${apiBase}/api/admin/jantri/masters/talukas?deleted_filter=ACTIVE_ONLY`, { headers, credentials: 'include' });
                        const tData = await tRes.json();
                        if (mounted) setTargetOptions(Array.isArray(tData) ? tData : []);
                    } else {
                        setTargetOptions(districts);
                    }
                }
            } catch (e) {
                if (mounted) setErrMsg('માસ્ટર યાદી લોડ કરવામાં ક્ષતિ આવી.');
            } finally {
                if (mounted) setLoadingOpts(false);
            }
        };
        loadOptions();
        return () => { mounted = false; };
    }, [entityType, mode]);

    const runPreview = async (customEntity, customSrc, customTgt, customMode) => {
        const m = customMode || mode;
        const et = customEntity || entityType;
        const sId = customSrc ?? sourceId;
        const tId = customTgt ?? targetId;
        if (!sId || !tId) {
            setErrMsg('કૃપા કરીને સ્રોત (Source) અને લક્ષ્ય (Target) બંને પસંદ કરો.');
            return;
        }
        setLoadingPreview(true);
        setErrMsg('');
        setPreview(null);
        try {
            const headers = getAuthHeaders ? getAuthHeaders() : {};
            const url = m === 'MERGE'
                ? `${apiBase}/api/admin/jantri/masters/merge-preview?entity_type=${et}&source_id=${sId}&target_id=${tId}`
                : `${apiBase}/api/admin/jantri/masters/move-preview?entity_type=${et}&source_id=${sId}&target_parent_id=${tId}`;
            const res = await fetch(url, { headers, credentials: 'include' });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Preview failed');
            setPreview(data);
        } catch (e) {
            setErrMsg(e.message || 'પૂર્વાવલોકન લોડ કરવામાં ક્ષતિ આવી.');
        } finally {
            setLoadingPreview(false);
        }
    };

    const handleBarwalaPreset = () => {
        setMode('MERGE');
        setEntityType('TALUKA');
        setSourceId('258');
        setTargetId('231');
        runPreview('TALUKA', '258', '231', 'MERGE');
    };

    const exportReport = () => {
        if (!preview) return;
        const blob = new Blob([JSON.stringify(preview, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `jantri_${preview.mode.toLowerCase()}_${preview.entity_type}_${preview.source?.id}.json`;
        a.click();
        URL.revokeObjectURL(url);
    };

    return (
        <div className="space-y-5" data-testid="merge-move-preview-panel">
            {/* Header & Read-Only Guard Banner */}
            <div className="bg-blue-50 border border-blue-200 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                    <div className="text-sm font-black text-blue-950">
                        🔀 મર્જ / મૂવ પૂર્વાવલોકન (Phase 3C-1 Read-Only Preview)
                    </div>
                    <p className="text-xs text-blue-800 mt-0.5">
                        આ માત્ર વાંચન-માત્ર (Read-Only) વિશ્લેષણ છે. અહીંથી કોઈ પણ ડેટા મર્જ, મૂવ કે અપડેટ થતો નથી.
                    </p>
                </div>
                <button
                    type="button"
                    data-testid="barwala-preset-btn"
                    onClick={handleBarwalaPreset}
                    className="px-3.5 py-2 bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-black rounded-xl transition cursor-pointer"
                >
                    🔍 Barwala #258 → #231 પૂર્વાવલોકન
                </button>
            </div>

            {/* Mode + Entity + Source/Target Selectors */}
            <div className="bg-white p-5 rounded-[24px] border border-slate-200 space-y-4">
                <div className="flex flex-wrap gap-2">
                    <button
                        type="button"
                        data-testid="mode-merge-btn"
                        onClick={() => { setMode('MERGE'); setPreview(null); }}
                        className={`px-4 py-2 rounded-xl text-xs font-black transition cursor-pointer ${mode === 'MERGE' ? 'bg-blue-900 text-white' : 'bg-slate-100 text-slate-700'}`}
                    >
                        🔀 મર્જ પૂર્વાવલોકન (Merge Preview)
                    </button>
                    <button
                        type="button"
                        data-testid="mode-move-btn"
                        onClick={() => { setMode('MOVE'); setPreview(null); if (entityType === 'DISTRICT') setEntityType('TALUKA'); }}
                        className={`px-4 py-2 rounded-xl text-xs font-black transition cursor-pointer ${mode === 'MOVE' ? 'bg-blue-900 text-white' : 'bg-slate-100 text-slate-700'}`}
                    >
                        📦 મૂવ પૂર્વાવલોકન (Move Preview)
                    </button>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
                    <div>
                        <label className="text-[11px] font-bold text-slate-600 block mb-1">એન્ટિટી પ્રકાર (Entity Type)</label>
                        <select
                            data-testid="preview-entity-select"
                            value={entityType}
                            onChange={(e) => setEntityType(e.target.value)}
                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold"
                        >
                            {ENTITY_OPTIONS.filter(o => mode === 'MERGE' || o.value !== 'DISTRICT').map(o => (
                                <option key={o.value} value={o.value}>{o.label}</option>
                            ))}
                        </select>
                    </div>

                    <div>
                        <label className="text-[11px] font-bold text-slate-600 block mb-1">સ્રોત રેકોર્ડ (Source)</label>
                        <select
                            data-testid="preview-source-select"
                            value={sourceId}
                            onChange={(e) => setSourceId(e.target.value)}
                            disabled={loadingOpts}
                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold"
                        >
                            <option value="">-- સ્રોત પસંદ કરો --</option>
                            {sourceOptions.map(item => (
                                <option key={item.id} value={item.id}>
                                    #{item.id} — {item.name_gu} ({item.name_en || ''})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div>
                        <label className="text-[11px] font-bold text-slate-600 block mb-1">
                            {mode === 'MERGE' ? 'લક્ષ્ય રેકોર્ડ (Target)' : 'નવું પેરેન્ટ (Target Parent)'}
                        </label>
                        <select
                            data-testid="preview-target-select"
                            value={targetId}
                            onChange={(e) => setTargetId(e.target.value)}
                            disabled={loadingOpts}
                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-bold"
                        >
                            <option value="">-- લક્ષ્ય પસંદ કરો (Auto-select નથી) --</option>
                            {targetOptions.map(item => (
                                <option key={item.id} value={item.id}>
                                    #{item.id} — {item.name_gu} ({item.name_en || ''})
                                </option>
                            ))}
                        </select>
                    </div>

                    <button
                        type="button"
                        data-testid="run-preview-btn"
                        disabled={loadingPreview || !sourceId || !targetId}
                        onClick={() => runPreview()}
                        className="px-4 py-2 bg-blue-900 hover:bg-blue-800 disabled:opacity-50 text-white text-xs font-black rounded-xl transition cursor-pointer"
                    >
                        {loadingPreview ? 'વિશ્લેષણ ચાલુ છે...' : '🔍 પૂર્વાવલોકન જુઓ'}
                    </button>
                </div>
            </div>

            {errMsg && (
                <div className="p-3.5 bg-rose-50 border border-rose-200 text-rose-800 text-xs font-bold rounded-2xl">
                    ⚠️ {errMsg}
                </div>
            )}

            {/* Preview Results */}
            {preview && (
                <div className="space-y-4" data-testid="preview-results">
                    <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900 text-white p-4 rounded-2xl">
                        <div className="text-xs sm:text-sm font-black">
                            {preview.mode === 'MERGE_PREVIEW'
                                ? `મર્જ પૂર્વાવલોકન: #${preview.source?.id} (${preview.source?.name_en}) → #${preview.target?.id} (${preview.target?.name_en})`
                                : `મૂવ પૂર્વાવલોકન: #${preview.source?.id} (${preview.source?.name_en}) → ${preview.parent_type} #${preview.target_parent?.id}`}
                        </div>
                        <button
                            type="button"
                            onClick={exportReport}
                            className="px-3 py-1.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-black rounded-xl cursor-pointer"
                        >
                            📥 રિપોર્ટ ડાઉનલોડ (JSON)
                        </button>
                    </div>

                    {/* Blocking Reasons & Warnings */}
                    {preview.blocking_reasons?.length > 0 && (
                        <div className="p-4 bg-rose-50 border border-rose-200 rounded-2xl space-y-1">
                            <div className="text-xs font-black text-rose-900">⛔ અવરોધક કારણો (Blocking Reasons):</div>
                            {preview.blocking_reasons.map((r, i) => (
                                <div key={i} className="text-xs text-rose-800">• {r}</div>
                            ))}
                        </div>
                    )}

                    {preview.warnings?.length > 0 && (
                        <div className="p-4 bg-amber-50 border border-amber-200 rounded-2xl space-y-1">
                            <div className="text-xs font-black text-amber-900">⚠️ ચેતવણીઓ (Warnings):</div>
                            {preview.warnings.map((w, i) => (
                                <div key={i} className="text-xs text-amber-800">• {w}</div>
                            ))}
                        </div>
                    )}

                    {/* Master Comparison */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div className="bg-white p-4 rounded-2xl border border-slate-200 space-y-1 text-xs">
                            <div className="font-black text-slate-800">સ્રોત માસ્ટર (Source)</div>
                            <div>ID: #{preview.source?.id} • {preview.source?.name_gu} ({preview.source?.name_en})</div>
                            <div className="text-slate-500">જિલ્લો: {preview.source?.district_name}</div>
                        </div>
                        <div className="bg-white p-4 rounded-2xl border border-slate-200 space-y-1 text-xs">
                            <div className="font-black text-slate-800">
                                {preview.mode === 'MERGE_PREVIEW' ? 'લક્ષ્ય માસ્ટર (Target)' : 'લક્ષ્ય પેરેન્ટ (Target Parent)'}
                            </div>
                            {(() => {
                                const tgt = preview.mode === 'MERGE_PREVIEW' ? preview.target : preview.target_parent;
                                return (
                                    <>
                                        <div>ID: #{tgt?.id} • {tgt?.name_gu} ({tgt?.name_en})</div>
                                        <div className="text-slate-500">જિલ્લો: {tgt?.district_name}</div>
                                    </>
                                );
                            })()}
                        </div>
                    </div>

                    {/* Mapping Impact Summary */}
                    {preview.mapping_impact && (
                        <div className="bg-white p-4 rounded-2xl border border-slate-200 space-y-3">
                            <div className="text-xs font-black text-slate-800">📊 મેપિંગ અને PDF અસર (Mapping & PDF Impact)</div>
                            {preview.mode === 'MERGE_PREVIEW' ? (
                                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Source Mappings: <b>{preview.mapping_impact.source.total}</b> (Pub: {preview.mapping_impact.source.published})</div>
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Target Mappings: <b>{preview.mapping_impact.target.total}</b> (Pub: {preview.mapping_impact.target.published})</div>
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Agri / NA: <b>{preview.mapping_impact.source.agriculture + preview.mapping_impact.target.agriculture}</b> / <b>{preview.mapping_impact.source.non_agriculture + preview.mapping_impact.target.non_agriculture}</b></div>
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Nagarpalika: <b>{preview.mapping_impact.source.nagarpalika + preview.mapping_impact.target.nagarpalika}</b></div>
                                </div>
                            ) : (
                                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Total Mappings: <b>{preview.mapping_impact.total}</b></div>
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Published: <b>{preview.mapping_impact.published}</b></div>
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Agri / NA: <b>{preview.mapping_impact.agriculture}</b> / <b>{preview.mapping_impact.non_agriculture}</b></div>
                                    <div className="p-2.5 bg-slate-50 rounded-xl">Child Villages: <b>{preview.child_villages_count}</b></div>
                                </div>
                            )}
                        </div>
                    )}

                    {/* Children / Duplicate Comparison */}
                    {preview.children_comparison && (
                        <div className="bg-white p-4 rounded-2xl border border-slate-200 space-y-2 text-xs">
                            <div className="font-black text-slate-800">
                                🏘️ ચાઇલ્ડ અને ડુપ્લિકેટ તુલના ({preview.children_comparison.child_type}): Source {preview.children_comparison.source_count} | Target {preview.children_comparison.target_count} | Duplicates {preview.children_comparison.duplicate_count}
                            </div>
                            {preview.children_comparison.duplicates?.length > 0 && (
                                <div className="overflow-x-auto">
                                    <table className="w-full text-left border-collapse text-[11px]">
                                        <thead>
                                            <tr className="bg-slate-100 text-slate-700">
                                                <th className="p-2">Source</th>
                                                <th className="p-2">Target</th>
                                                <th className="p-2">Matched On</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {preview.children_comparison.duplicates.map((d, idx) => (
                                                <tr key={idx} className="border-t border-slate-100">
                                                    <td className="p-2">#{d.source_id} {d.source_name_gu} ({d.source_name_en})</td>
                                                    <td className="p-2">#{d.target_id} {d.target_name_gu} ({d.target_name_en})</td>
                                                    <td className="p-2 font-mono">{(d.matched_on || []).join(', ')}</td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                </div>
                            )}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}
