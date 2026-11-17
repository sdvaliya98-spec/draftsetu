import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { DateInputField } from './InputField.jsx';
import HybridDropdownField from './HybridDropdownField.jsx';
import ApplicantMultiSelectField from './ApplicantMultiSelectField.jsx';
import PreviewModal from './PreviewModal.jsx';
import PdfPreviewModal from './PdfPreviewModal.jsx';
import { showAlertDialog, showConfirmDialog } from './CustomDialog.jsx';
import { trackEvent } from '../utils/analytics.js';
import { getHumanFieldLabel, getFieldPlaceholder } from '../utils/formUtils.js';

const {
    processFieldValue,
    getFieldType,
    validateField,
    REPEATER_FIELD_LABELS,
    getRepeaterTitle
} = window;

const DynamicRepeater = React.memo(({ name, fields, data, setData, isLocked, showRequiredErrors, templateFields = {}, peerGroups = [], onCopyRow, onCopyAll }) => {
    const isFinalized = isLocked === true;
    const list = Array.isArray(data[name]) ? data[name] : [];

    const titleInfo = getRepeaterTitle(name);

    // Derive structured applicant list dynamically for multi-applicant mapping & auto-suggestions
    const applicantsList = React.useMemo(() => {
        const rawList = Array.isArray(data?.APPLICANTS) ? data.APPLICANTS :
                        Array.isArray(data?.applicants) ? data.applicants : [];
        return rawList.map((a, i) => {
            const idx = a?.index !== undefined && a?.index !== null && String(a?.index).trim() !== ''
                ? (parseInt(a.index, 10) || (i + 1))
                : (i + 1);
            const nameStr = typeof a?.name === 'string' ? a.name.trim() : '';
            return {
                index: idx,
                name: nameStr,
                displayLabel: nameStr ? `${idx}. ${nameStr}` : `Applicant ${idx}`
            };
        });
    }, [data?.APPLICANTS, data?.applicants]);

    // Derive applicant names for backward compatibility suggestions
    const applicantNames = React.useMemo(() => {
        return applicantsList.map(a => a.name).filter(Boolean);
    }, [applicantsList]);

    // Sync indices helper
    const syncRowIndices = (rawList) => {
        return rawList.map((item, i) => ({
            ...item,
            index: String(i + 1)
        }));
    };


    const addItem = () => {
        const newItem = { index: String(list.length + 1) };
        fields.forEach(f => {
            if (f.name !== 'index') {
                newItem[f.name] = '';
            }
        });
        setData(prev => ({
            ...prev,
            [name]: syncRowIndices([...list, newItem])
        }));
    };

    const updateItem = (index, field, value) => {
        const processedVal = processFieldValue(field, value);
        const newList = [...list];
        newList[index] = { ...newList[index], [field]: processedVal };

        // Auto word field inside repeater
        if (field === 'amount') {
            const hasAmountInWords = fields.some(f => f.name === 'amount_in_words');
            if (hasAmountInWords) {
                newList[index]['amount_in_words'] = numberToGujaratiWords
                    ? numberToGujaratiWords(processedVal)
                    : processedVal;
            }
        }

        setData(prev => ({
            ...prev,
            [name]: syncRowIndices(newList)
        }));
    };

    const removeItem = (index) => {
        const filtered = list.filter((_, i) => i !== index);
        setData(prev => ({
            ...prev,
            [name]: syncRowIndices(filtered)
        }));
    };

    const duplicateItem = (index) => {
        const target = list[index];
        if (!target) return;

        const duplicated = { ...target };
        const newList = [...list];
        newList.splice(index + 1, 0, duplicated);

        setData(prev => ({
            ...prev,
            [name]: syncRowIndices(newList)
        }));
    };

    const inputFields = fields.filter(f => f.name !== 'index');

    return (
        <div id={`repeater-section-${name}`} data-repeater={name} className="mb-6 sm:mb-8 w-full min-w-0 border border-slate-200 rounded-2xl sm:rounded-[24px] bg-white shadow-sm overflow-hidden animate-modal">
            {/* Header section with Gujarati title and icon */}
            <div className="flex justify-between items-center px-3.5 sm:px-6 py-3 sm:py-4 bg-slate-50 border-b border-slate-200 gap-2 flex-wrap">
                <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
                    <span className="text-xl sm:text-2xl flex-shrink-0">{titleInfo.icon}</span>
                    <div className="min-w-0">
                        <h3 className="font-black text-slate-800 text-sm tracking-tight">{titleInfo.gu}</h3>
                        <p className="text-[11px] font-semibold text-slate-500 mt-0.5 font-sans">
                            દસ્તાવેજ માટેની વિગતો નીચે ઉમેરો (Details List)
                        </p>
                    </div>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                    {/* Copy All to peer groups */}
                    {!isFinalized && peerGroups.length > 0 && onCopyAll && peerGroups.map(peer => (
                        <button
                            key={peer.name}
                            type="button"
                            onClick={() => onCopyAll(peer.name)}
                            title={`Copy all rows to ${peer.label}`}
                            className="bg-violet-50 hover:bg-violet-100 text-violet-700 border border-violet-200 px-3 py-2 rounded-xl text-xs font-black tracking-wider transition-all flex items-center gap-1.5 shadow-sm active:scale-95 font-sans"
                        >
                            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                            </svg>
                            <span>Copy All → {peer.label}</span>
                        </button>
                    ))}
                    {!isFinalized && (
                        <button
                            id={`btn-add-row-${name}`}
                            type="button"
                            onClick={addItem}
                            className="bg-blue-600 hover:bg-blue-700 text-white px-3.5 sm:px-4 py-2 rounded-xl text-xs font-black tracking-wider transition-all flex items-center gap-1.5 shadow-md active:scale-95 font-sans min-h-[38px]"
                        >
                            <span>+ Add Row</span>
                        </button>
                    )}
                </div>
            </div>

            {inputFields.length > 2 && (
                <div className="px-3.5 py-1.5 bg-slate-50/70 border-b border-slate-100 text-[11px] font-semibold text-slate-500 flex items-center justify-between gap-2 font-sans">
                    <span>↔ વધુ વિગતો જોવા ટેબલ જમણી બાજુ સ્ક્રોલ કરો</span>
                    <span className="text-[10px] text-slate-400 uppercase tracking-wider">{list.length} {list.length === 1 ? 'row' : 'rows'}</span>
                </div>
            )}

            {/* Table layout container */}
            <div className="p-2.5 sm:p-4 w-full min-w-0 overflow-x-auto custom-scrollbar">
                <table className="w-full min-w-max border-collapse text-left" style={{ tableLayout: 'auto' }}>
                    <thead>
                        <tr className="border-b border-slate-100 bg-slate-50/50">
                            {/* No. Column */}
                            <th className="py-3 px-3 text-[10px] font-black text-slate-400 uppercase tracking-wider w-16 text-center font-sans">
                                No.
                            </th>
                            {/* Field Columns */}
                            {inputFields.map(f => {
                                const isRequired = templateFields[f.name]?.required === true;
                                const headerLabel = getHumanFieldLabel(f.name, templateFields[f.name] || {});
                                return (
                                    <th key={f.name} className="py-3 px-3 text-[11px] font-bold text-slate-600 tracking-wide font-sans whitespace-nowrap">
                                        {headerLabel}
                                        {isRequired && <span className="text-red-500 ml-1">*</span>}
                                    </th>
                                );
                            })}
                            {/* Actions Column */}
                            <th className="py-3 px-3 text-[10px] font-black text-slate-400 uppercase tracking-wider w-28 text-center font-sans">
                                Actions
                            </th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {list.length === 0 && (
                            <tr>
                                <td colSpan={inputFields.length + 2} className="py-8 px-4 text-center text-xs font-semibold text-slate-400 font-sans">
                                    No rows added yet. Click &quot;+ Add Row&quot; to add a row.
                                </td>
                            </tr>
                        )}
                        {list.map((item, i) => (
                            <tr key={i} className="hover:bg-slate-50/40 transition-colors">
                                {/* Index Badge Cell */}
                                <td className="py-3 px-3 text-center align-middle">
                                    <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-blue-50 text-blue-700 text-xs font-black border border-blue-100 font-sans">
                                        {i + 1}
                                    </span>
                                </td>
                                {/* Inputs Cells */}
                                {inputFields.map(f => {
                                    const fieldConfig = (templateFields && templateFields[f.name]) || {};
                                    const fOptions = (window.parseOptionsList ? window.parseOptionsList(fieldConfig.options || f.options || []) : (fieldConfig.options || f.options || []));
                                    const rawFType = fieldConfig.type || f.type || 'text';
                                    const fType = (fOptions && fOptions.length > 0 && rawFType === 'text')
                                        ? 'select'
                                        : getFieldType(f.name, rawFType);
                                    const isAutoWordField = f.name === 'amount_in_words';
                                    const isOwnerNameField = Boolean(f.name && f.name.toLowerCase() === 'owner_name');
                                    const isLandRecordsOccupant = (name.toUpperCase() === 'LAND_RECORDS' || name.toLowerCase() === 'land_records') && isOwnerNameField;
                                    const isFieldRequired = fieldConfig.required === true;
                                    let fieldError = validateField(f.name, item[f.name]);
                                    if (!fieldError && isFieldRequired && showRequiredErrors) {
                                        if (isLandRecordsOccupant) {
                                            const hasSelection = (Array.isArray(item.owner_applicant_indices) && item.owner_applicant_indices.length > 0) ||
                                                                 (Array.isArray(item.owner_other_names) && item.owner_other_names.length > 0) ||
                                                                 (typeof item.owner_name === 'string' && item.owner_name.trim() !== '');
                                            if (!hasSelection) {
                                                fieldError = "કબજેદાર પસંદ કરો (Required)";
                                            }
                                        } else if (!item[f.name] || String(item[f.name]).trim() === '') {
                                            fieldError = "ફરજિયાત (Required)";
                                        }
                                    }
                                    const borderClass = fieldError
                                        ? "border-red-300 focus:border-red-500 focus:ring-red-500 focus:ring-1"
                                        : "border-slate-200 focus:border-blue-500 focus:ring-1 focus:ring-blue-500";
                                    const pathStr = `${name}.${i}.${f.name}`;
                                    const triggerFocus = () => {
                                        window.activeFocusedFieldPath = pathStr;
                                        window.dispatchEvent(new CustomEvent('focus-preview-field', { detail: { path: pathStr } }));
                                    };

                                    const repeaterOptions = isOwnerNameField
                                        ? applicantNames
                                        : (window.parseOptionsList ? window.parseOptionsList(fieldConfig.options || f.options || []) : (fieldConfig.options || f.options || []));

                                    return (
                                        <td key={f.name} className="py-2 px-2 align-middle">
                                            <div className="flex items-center gap-1">
                                                {isLandRecordsOccupant ? (
                                                    <ApplicantMultiSelectField
                                                        selectedIndices={item.owner_applicant_indices || []}
                                                        otherNames={item.owner_other_names || []}
                                                        applicants={applicantsList}
                                                        ownerName={item.owner_name || ''}
                                                        onChange={(newIndices, newOtherNames, newOwnerNameStr, newOwnerNamesArr) => {
                                                            const newList = [...list];
                                                            newList[i] = {
                                                                ...newList[i],
                                                                owner_applicant_indices: newIndices,
                                                                owner_other_names: newOtherNames,
                                                                owner_name: newOwnerNameStr,
                                                                owner_names: newOwnerNamesArr
                                                            };
                                                            setData(prev => ({
                                                                ...prev,
                                                                [name]: syncRowIndices(newList)
                                                            }));
                                                        }}
                                                        onFocus={triggerFocus}
                                                        disabled={isFinalized}
                                                        borderClass={borderClass}
                                                        variable={`${name}.${i}.${f.name}`}
                                                        placeholder="કબજેદાર પસંદ કરો..."
                                                    />
                                                ) : fType === 'textarea' ? (
                                                    <textarea
                                                        ref={el => {
                                                            if (el) {
                                                                el.style.height = 'auto';
                                                                el.style.height = Math.max(el.scrollHeight, 48) + 'px';
                                                            }
                                                        }}
                                                        value={item[f.name] || ''}
                                                        onChange={e => {
                                                            updateItem(i, f.name, e.target.value);
                                                            e.target.style.height = 'auto';
                                                            e.target.style.height = Math.max(e.target.scrollHeight, 48) + 'px';
                                                        }}
                                                        onFocus={triggerFocus}
                                                        disabled={isFinalized}
                                                        rows={2}
                                                        placeholder={getFieldPlaceholder(f.name, getHumanFieldLabel(f.name, templateFields[f.name] || {}), fType)}
                                                        className={`w-full min-w-[200px] px-3 py-1.5 border rounded-lg text-xs leading-relaxed font-semibold focus:outline-none custom-scrollbar resize-y ${borderClass} ${isFinalized ? 'bg-slate-50 text-slate-400 cursor-not-allowed' : 'bg-white'}`}
                                                    />
                                                ) : fType === 'date' ? (
                                                    <DateInputField
                                                        value={item[f.name] || ''}
                                                        onChange={v => updateItem(i, f.name, v)}
                                                        disabled={isFinalized}
                                                        borderClass={borderClass}
                                                        placeholder="DD/MM/YYYY"
                                                        onFocus={triggerFocus}
                                                        className={`w-full min-w-[140px] px-3 py-1.5 border rounded-lg text-xs font-semibold focus:outline-none ${borderClass} ${isFinalized ? 'bg-slate-50 text-slate-400 cursor-not-allowed' : 'bg-white'}`}
                                                        variable={`${name}.${i}.${f.name}`}
                                                    />
                                                ) : (isOwnerNameField || fType === 'hybrid-dropdown') ? (
                                                    <HybridDropdownField
                                                        value={item[f.name] || ''}
                                                        onChange={v => updateItem(i, f.name, v)}
                                                        onFocus={triggerFocus}
                                                        disabled={isFinalized}
                                                        options={repeaterOptions}
                                                        variable={isOwnerNameField ? `owner-name-suggestions-${name}-${i}` : `hybrid-${name}-${i}-${f.name}`}
                                                        borderClass={`min-w-[140px] px-3 py-1.5 rounded-lg text-xs font-semibold ${borderClass}`}
                                                        placeholder={getFieldPlaceholder(f.name, getHumanFieldLabel(f.name, templateFields[f.name] || {}), fType)}
                                                    />
                                                ) : (fType === 'select' || fType === 'dropdown') ? (
                                                    <select
                                                        value={item[f.name] || ''}
                                                        onChange={e => updateItem(i, f.name, e.target.value)}
                                                        onFocus={triggerFocus}
                                                        disabled={isFinalized}
                                                        className={`w-full min-w-[140px] px-3 py-1.5 border rounded-lg text-xs font-semibold bg-white focus:outline-none ${borderClass} ${isFinalized ? 'bg-slate-50 text-slate-400 cursor-not-allowed' : 'bg-white'}`}
                                                    >
                                                        <option value="">-- પસંદ કરો (Select) --</option>
                                                        {repeaterOptions.map((opt, optIdx) => (
                                                            <option key={optIdx} value={opt}>{opt}</option>
                                                        ))}
                                                    </select>
                                                ) : (
                                                    <input
                                                        id={`input-${name}-${i}-${f.name}`}
                                                        name={`${name}[${i}].${f.name}`}
                                                        data-field-name={f.name}
                                                        type={fType}
                                                        value={fType === 'number' ? String(item[f.name] || '').replace(/,/g, '') : (item[f.name] || '')}
                                                        onChange={e => updateItem(i, f.name, e.target.value)}
                                                        onFocus={triggerFocus}
                                                        disabled={isFinalized || isAutoWordField}
                                                        placeholder={getFieldPlaceholder(f.name, getHumanFieldLabel(f.name, templateFields[f.name] || {}), fType)}
                                                        className={`w-full min-w-[140px] px-3 py-1.5 border rounded-lg text-xs font-semibold focus:outline-none ${borderClass} ${isFinalized || isAutoWordField ? 'bg-slate-50 text-slate-400 cursor-not-allowed' : 'bg-white'}`}
                                                    />
                                                )}
                                                <button
                                                    type="button"
                                                    onClick={triggerFocus}
                                                    title="દસ્તાવેજમાં જુઓ (View in Document)"
                                                    aria-label="દસ્તાવેજમાં જુઓ (View in Document)"
                                                    className="p-1.5 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors flex-shrink-0"
                                                >
                                                    👁
                                                </button>
                                            </div>
                                            {fieldError && (
                                                <p className="mt-1 text-[9px] text-red-500 font-bold font-sans leading-tight whitespace-nowrap">{fieldError}</p>
                                            )}
                                        </td>
                                    );
                                })}
                                {/* Actions Cell */}
                                <td className="py-2 px-2 align-middle text-center">
                                    <div className="flex items-center justify-center gap-1.5 flex-wrap">
                                        {!isFinalized && (
                                            <>
                                                {/* Copy to peer group buttons */}
                                                {peerGroups.length > 0 && onCopyRow && peerGroups.map(peer => (
                                                    <button
                                                        key={peer.name}
                                                        type="button"
                                                        onClick={() => onCopyRow(item, peer.name)}
                                                        title={`Copy row to ${peer.label}`}
                                                        className="p-1.5 text-violet-500 hover:text-violet-700 rounded-lg hover:bg-violet-50 transition-colors"
                                                    >
                                                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                                                        </svg>
                                                    </button>
                                                ))}
                                                {/* Duplicate Row */}
                                                <button
                                                    type="button"
                                                    onClick={() => duplicateItem(i)}
                                                    title="Duplicate Row"
                                                    className="p-1.5 text-slate-400 hover:text-blue-600 rounded-lg hover:bg-blue-50 transition-colors"
                                                >
                                                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7v8a2 2 0 002 2h6M8 7V5a2 2 0 012-2h4.586a1 1 0 01.707.293l4.414 5.414a1 1 0 01.293.707V15a2 2 0 01-2 2h-2M8 7H6a2 2 0 00-2 2v10a2 2 0 002 2h8a2 2 0 002-2v-2" />
                                                    </svg>
                                                </button>
                                                {/* Remove Row */}
                                                <button
                                                    id={`btn-remove-row-${name}-${i}`}
                                                    type="button"
                                                    onClick={() => removeItem(i)}
                                                    title="Remove Row"
                                                    className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition-colors"
                                                >
                                                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                                                    </svg>
                                                </button>
                                            </>
                                        )}
                                    </div>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {list.length === 0 && (
                <div className="hidden" />
            )}
        </div>
    );
});

// ─── Main FormPanel ──────────────────────────────────────────────────────────

const FormPanel = ({
    templates,
    activeTemplateId,
    onTemplateChange,
    data,
    setData,
    onEditTemplate,
    onNewTemplate,
    role,
    isLocked,
    trackingId,
    onSaveDraft,
    onFinalSubmit,
    onGenerateDocx,
    onGeneratePdf,
    isSavingDraft,
    draftError,
    templateLoadError,
    isDownloading,
    setIsDownloading,
    isFinalizing,
    userCredits,
    isLoggedIn,
    onLogin,
    onNewDocument,
    onOpenWallet,
    onNavigate,
    hasUserEdited = false,
    isDemoDataLoaded = false
}) => {
    const handleRechargeWallet = () => {
        if (typeof onOpenWallet === 'function') {
            onOpenWallet();
        } else if (typeof window.openWalletModal === 'function') {
            window.openWalletModal();
        }
    };

    const hasAuthToken = Boolean(localStorage.getItem('authToken') || localStorage.getItem('token'));
    const isVisitor = isLoggedIn !== undefined ? !isLoggedIn : !hasAuthToken;

    const triggerLoginPrompt = React.useCallback((context) => {
        if (typeof onLogin === 'function') {
            onLogin(context);
        } else if (typeof window.openAuthModal === 'function') {
            window.openAuthModal(context);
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
    }, [onLogin]);

    const hasPopulatedFormValues = React.useMemo(() => {
        if (!data || typeof data !== 'object') return false;
        return Object.entries(data).some(([key, val]) => {
            if (!key) return false;
            if (Array.isArray(val)) {
                return val.some(item => {
                    if (item && typeof item === 'object') {
                        return Object.values(item).some(v => v !== null && v !== undefined && String(v).trim() !== '');
                    }
                    return item !== null && item !== undefined && String(item).trim() !== '';
                });
            }
            if (val && typeof val === 'object') {
                return Object.values(val).some(v => v !== null && v !== undefined && String(v).trim() !== '');
            }
            return val !== null && val !== undefined && String(val).trim() !== '';
        });
    }, [data]);

    const activeTemplate = templates.find(t =>
        t.id === activeTemplateId ||
        String(t.id) === String(activeTemplateId) ||
        String(t.numeric_id) === String(activeTemplateId) ||
        String(t.template_id) === String(activeTemplateId)
    );
    const selectedTemplate = activeTemplate;

    useEffect(() => {
        if (activeTemplateId) {
            trackEvent('document_editor_opened', {
                template_id: activeTemplateId,
                template_category: activeTemplate?.category || 'General'
            });
        }
    }, [activeTemplateId]);

    const vars = (() => {
        const v = activeTemplate?.variables;
        if (!v) return activeTemplate?.fieldOrder || [];
        if (Array.isArray(v)) return v.length > 0 ? v : (activeTemplate?.fieldOrder || []);
        if (typeof v === 'object') {
            if (v.groups || v.single_variables) return v;
            if (Object.keys(v).length > 0) return v;
        }
        return activeTemplate?.fieldOrder || [];
    })();

    // Auto-detect and structure variables (handles repeater blocks and document order)
    const structuredVariables = React.useMemo(() => {
        if (!vars) return [];

        if (typeof vars === 'object' && !Array.isArray(vars)) {
            const result = [];
            const orderList = Array.isArray(vars.order) ? vars.order :
                             Array.isArray(vars.field_order) ? vars.field_order :
                             Array.isArray(vars.ordered) ? vars.ordered : null;

            const addedSet = new Set();

            if (orderList && orderList.length > 0) {
                orderList.forEach(item => {
                    const itemName = typeof item === 'string' ? item : (item.name || item.variable);
                    if (!itemName || addedSet.has(itemName)) return;

                    if (vars.groups && vars.groups[itemName]) {
                        result.push({
                            type: 'repeater',
                            name: itemName,
                            fields: (vars.groups[itemName] || []).map(f => ({ name: typeof f === 'string' ? f : (f.name || f) }))
                        });
                        addedSet.add(itemName);
                    } else if (!vars.single_variables || vars.single_variables.includes(itemName) || !vars.groups || !vars.groups[itemName]) {
                        result.push({ type: 'text', name: itemName });
                        addedSet.add(itemName);
                    }
                });

                // Append any single variables or groups not included in orderList
                if (vars.single_variables) {
                    vars.single_variables.forEach(v => {
                        if (!addedSet.has(v)) {
                            result.push({ type: 'text', name: v });
                            addedSet.add(v);
                        }
                    });
                }
                if (vars.groups) {
                    Object.entries(vars.groups).forEach(([groupName, groupFields]) => {
                        if (!addedSet.has(groupName)) {
                            result.push({
                                type: 'repeater',
                                name: groupName,
                                fields: (groupFields || []).map(f => ({ name: typeof f === 'string' ? f : (f.name || f) }))
                            });
                            addedSet.add(groupName);
                        }
                    });
                }
                return result;
            }

            // Fallback if no order list: Single variables first, then groups
            if (vars.single_variables) {
                vars.single_variables.forEach(v => {
                    if (!addedSet.has(v)) {
                        result.push({ type: 'text', name: v });
                        addedSet.add(v);
                    }
                });
            }
            if (vars.groups) {
                Object.entries(vars.groups).forEach(([groupName, groupFields]) => {
                    if (!addedSet.has(groupName)) {
                        result.push({
                            type: 'repeater',
                            name: groupName,
                            fields: (groupFields || []).map(f => ({ name: typeof f === 'string' ? f : (f.name || f) }))
                        });
                        addedSet.add(groupName);
                    }
                });
            }
            return result;
        }

        if (!Array.isArray(vars) || vars.length === 0) return [];

        const result = [];
        const stack = [];
        let current = result;
        const seenRepeaters = new Map();

        vars.forEach(v => {
            if (typeof v === 'object' && v && v.name) {
                result.push(v);
            } else if (typeof v === 'string') {
                if (v.startsWith('#')) {
                    const rName = v.slice(1);
                    if (seenRepeaters.has(rName)) {
                        const existingRepeater = seenRepeaters.get(rName);
                        stack.push(current);
                        current = existingRepeater.fields;
                    } else {
                        const repeater = { type: 'repeater', name: rName, fields: [] };
                        current.push(repeater);
                        seenRepeaters.set(rName, repeater);
                        stack.push(current);
                        current = repeater.fields;
                    }
                } else if (v.startsWith('/')) {
                    current = stack.pop() || result;
                } else {
                    const fieldAlreadyExists = current.some(f => (typeof f === 'string' ? f : f.name) === v);
                    if (!fieldAlreadyExists) {
                        current.push({ type: 'text', name: v });
                    }
                }
            }
        });
        return result;
    }, [vars]);

    // Helper to evaluate conditional visibility for single variables and repeaters
    const isItemVisible = React.useCallback((itemName, itemType) => {
        const condition = activeTemplate?.conditions?.[itemName]
            || activeTemplate?.variables?.conditions?.[itemName]
            || activeTemplate?.fieldOrder?.conditions?.[itemName]
            || activeTemplate?.fields?.[itemName]?.condition;

        if (!condition) return true;

        const cleanVal = (v) => {
            if (v === undefined || v === null) return '';
            let s = String(v).trim();
            if ((s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'"))) {
                s = s.slice(1, -1).trim();
            }
            return s.toLowerCase();
        };

        const checkSingleCond = (cond) => {
            if (!cond) return true;
            if (typeof cond === 'string') {
                const cleanCond = cond.replace(/^\(+|\)+$/g, '').trim();
                const m = cleanCond.match(/^\s*([a-zA-Z0-9_\u0A80-\u0AFF]+)\s*(==|!=)\s*["']?([^"']+)["']?\s*$/);
                if (m) {
                    const [, fieldName, op, targetVal] = m;
                    let rawVal = data[fieldName];
                    if (rawVal === undefined) {
                        const foundKey = Object.keys(data).find(k => k.toLowerCase() === fieldName.toLowerCase());
                        if (foundKey) rawVal = data[foundKey];
                    }
                    if (rawVal === undefined || rawVal === null || String(rawVal).trim() === '') {
                        const defaultVal = activeTemplate?.fields?.[fieldName]?.default
                            || activeTemplate?.fields?.[fieldName.toLowerCase()]?.default
                            || activeTemplate?.fields?.[fieldName.toUpperCase()]?.default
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
                    if (op === '==') return currentVal === cleanTarget;
                    if (op === '!=') return currentVal !== cleanTarget;
                }
                return true;
            }
            if (typeof cond === 'object') {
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
                let rawVal = data[fieldName];
                if (rawVal === undefined) {
                    const foundKey = Object.keys(data).find(k => k.toLowerCase() === fieldName.toLowerCase());
                    if (foundKey) rawVal = data[foundKey];
                }
                if (rawVal === undefined || rawVal === null || String(rawVal).trim() === '') {
                    const defaultVal = activeTemplate?.fields?.[fieldName]?.default
                        || activeTemplate?.fields?.[fieldName.toLowerCase()]?.default
                        || activeTemplate?.fields?.[fieldName.toUpperCase()]?.default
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
                if (op === '==') return currentVal === cleanTarget;
                if (op === '!=') return currentVal !== cleanTarget;
            }
            return true;
        };

        if (Array.isArray(condition)) {
            return condition.every(checkSingleCond);
        }
        return checkSingleCond(condition);
    }, [activeTemplate, data]);

    const [pdfStatus, setPdfStatus] = React.useState({ available: null, engine: null });
    const pdfAvailable = pdfStatus?.available;
    const [isGenerating, setIsGenerating] = React.useState(false);
    const [isPdfLoading, setIsPdfLoading] = React.useState(false);
    const [generateError, setGenerateError] = React.useState(null);
    const [generateSuccess, setGenerateSuccess] = React.useState(null);

    const [showRequiredErrors, setShowRequiredErrors] = React.useState(false);
    const previewAbortControllerRef = React.useRef(null);
    const generateAbortControllerRef = React.useRef(null);

    React.useEffect(() => {
        return () => {
            if (previewAbortControllerRef.current) {
                previewAbortControllerRef.current.abort();
            }
            if (generateAbortControllerRef.current) {
                generateAbortControllerRef.current.abort();
            }
        };
    }, []);

    // PREVIEW STATE
    const previewRef = React.useRef(null);
    const renderingRef = React.useRef(false);
    const [previewOpen, setPreviewOpen] = React.useState(false);
    const [previewBlob, setPreviewBlob] = React.useState(null);
    const [previewLoading, setPreviewLoading] = React.useState(false);
    const [previewError, setPreviewError] = React.useState("");
    const [previewRendered, setPreviewRendered] = React.useState(false);

    // PDF PREVIEW STATE
    const [pdfPreviewOpen, setPdfPreviewOpen] = React.useState(false);
    const [pdfPreviewUrl, setPdfPreviewUrl] = React.useState("");
    const [pdfPreviewLoading, setPdfPreviewLoading] = React.useState(false);
    const [pdfPreviewError, setPdfPreviewError] = React.useState("");

    // Expose active template ID globally for DocumentPreview component and clear generateError
    React.useEffect(() => {
        window._activeTemplateId = activeTemplateId;
        setGenerateError(null);
        setGenerateSuccess(null);
        setShowRequiredErrors(false);
    }, [activeTemplateId]);

    // Check PDF engine availability (deduplicated via shared getter)
    React.useEffect(() => {
        if (isDownloading) return;
        const fetchStatus = typeof window._getLibreOfficeStatus === 'function'
            ? window._getLibreOfficeStatus()
            : window.apiFetch('/api/documents/libreoffice-status').then(r => r.json());

        fetchStatus
            .then(d => setPdfStatus(d || { available: false, engine: null }))
            .catch(() => setPdfStatus({ available: false, engine: null }));
    }, [isDownloading]);

    // Auto-detect and format initial field values and word fields
    React.useEffect(() => {
        if (isDownloading) return;
        if (!data || !structuredVariables) return;
        let changed = false;
        const newData = { ...data };

        const formatNestedList = (list, fields, parentIndexStr = '') => {
            if (!Array.isArray(list)) return { list: [], changed: false };
            let listChanged = false;

            const newList = list.map((item, i) => {
                const newItem = { ...item };
                const currentIndexStr = parentIndexStr ? `${parentIndexStr}.${i + 1}` : String(i + 1);
                if (newItem.index !== currentIndexStr) {
                    newItem.index = currentIndexStr;
                    listChanged = true;
                }

                fields.forEach(f => {
                    if (f.type !== 'repeater' && f.name !== 'children') {
                        const val = item[f.name];
                        if (val !== undefined && val !== null) {
                            const processed = processFieldValue(f.name, val);
                            if (processed !== val) {
                                newItem[f.name] = processed;
                                listChanged = true;
                            }
                        }
                        if (f.name === 'amount') {
                            const hasWordField = fields.some(rf => rf.name === 'amount_in_words');
                            if (hasWordField && (!newItem['amount_in_words'] || newItem['amount_in_words'] === '')) {
                                newItem['amount_in_words'] = numberToGujaratiWords
                                    ? numberToGujaratiWords(newItem['amount'])
                                    : newItem['amount'];
                                listChanged = true;
                            }
                        }
                    }
                });

                if (Array.isArray(item.children) || fields.some(f => f.name === 'children' || f.type === 'repeater')) {
                    const childFields = fields.find(f => f.name === 'children' || f.type === 'repeater')?.fields || fields;
                    const { list: formattedChildren, changed: childrenChanged } = formatNestedList(item.children || [], childFields, currentIndexStr);
                    if (childrenChanged) {
                        newItem.children = formattedChildren;
                        listChanged = true;
                    }
                }

                return newItem;
            });

            return { list: newList, changed: listChanged };
        };

        structuredVariables.forEach(group => {
            if (group.type === 'text') {
                const name = group.name;
                const val = data[name];
                if (val !== undefined && val !== null) {
                    const processed = processFieldValue(name, val);
                    if (processed !== val) {
                        newData[name] = processed;
                        changed = true;
                    }
                }
            } else if (group.type === 'repeater') {
                const name = group.name;
                const list = data[name];
                if (Array.isArray(list)) {
                    const isNestedRepeater = name.toLowerCase().includes('children') ||
                        name.toLowerCase().includes('heir') ||
                        name.toLowerCase().includes('family') ||
                        name.toLowerCase().includes('member') ||
                        name.toLowerCase().includes('pedhinamu') ||
                        name.toLowerCase().includes('varasai') ||
                        group.fields.some(f => f.type === 'repeater');

                    if (isNestedRepeater) {
                        const { list: formatted, changed: listChanged } = formatNestedList(list, group.fields);
                        if (listChanged) {
                            newData[name] = formatted;
                            changed = true;
                        }
                    } else {
                        let listChanged = false;
                        const newList = list.map((item, i) => {
                            const newItem = { ...item };
                            if (newItem.index !== String(i + 1)) {
                                newItem.index = String(i + 1);
                                listChanged = true;
                            }
                            group.fields.forEach(f => {
                                const val = item[f.name];
                                if (val !== undefined && val !== null) {
                                    const processed = processFieldValue(f.name, val);
                                    if (processed !== val) {
                                        newItem[f.name] = processed;
                                        listChanged = true;
                                    }
                                }
                                if (f.name === 'amount') {
                                    const hasWordField = group.fields.some(rf => rf.name === 'amount_in_words');
                                    if (hasWordField && (!newItem['amount_in_words'] || newItem['amount_in_words'] === '')) {
                                        newItem['amount_in_words'] = numberToGujaratiWords
                                            ? numberToGujaratiWords(newItem['amount'])
                                            : newItem['amount'];
                                        listChanged = true;
                                    }
                                }
                            });
                            return newItem;
                        });
                        if (listChanged) {
                            newData[name] = newList;
                            changed = true;
                        }
                    }
                }
            }
        });

        // Generate amount_in_words if it is missing or empty
        const hasAmount = 'amount' in newData;
        const hasAmountInWords = structuredVariables.some(v => v.name === 'amount_in_words');
        if (hasAmount && hasAmountInWords && (!newData['amount_in_words'] || newData['amount_in_words'] === '')) {
            const amountVal = newData['amount'];
            newData['amount_in_words'] = numberToGujaratiWords
                ? numberToGujaratiWords(amountVal)
                : amountVal;
            changed = true;
        }

        if (changed) {
            setData(newData, { isSystemSync: true });
        }
    }, [activeTemplateId, structuredVariables, data, isDownloading]);

    const handleDocumentPreview = async () => {
        setPreviewOpen(true);

        try {
            setPreviewError(null);
            setPreviewLoading(true);

            if (!activeTemplateId || !activeTemplate) {
                throw new Error('No template selected. Please select a template first.');
            }
            if (!docx) {
                throw new Error("DOCX Preview library failed to load");
            }

            const token = localStorage.getItem('authToken') || localStorage.getItem('token');
            if (!token) {
                throw new Error("Login required");
            }

            if (previewAbortControllerRef.current) {
                previewAbortControllerRef.current.abort();
            }
            const controller = new AbortController();
            previewAbortControllerRef.current = controller;

            const response = await fetch(
                `${window.API_BASE || ''}/api/documents/generate?format=docx&preview=true`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "Authorization": `Bearer ${token}`
                    },
                    body: JSON.stringify({
                        template_id: String(activeTemplateId),
                        data: (window.sanitizeTemplatePayload ? window.sanitizeTemplatePayload(data || {}, activeTemplate) : (data || {})),
                        format: "docx",
                        preview: true
                    }),
                    signal: controller.signal
                }
            );

            if (!response.ok) {
                let errMsg = "Document generation failed";
                try {
                    const errData = await response.json();
                    errMsg = errData.detail || errMsg;
                } catch (_) { }
                throw new Error(errMsg);
            }

            const blob = await response.blob();
            const arrayBuffer = await blob.arrayBuffer();
            setPreviewBlob(arrayBuffer);
        } catch (err) {
            if (err.name === 'AbortError') return;
            setPreviewError(err?.message || "Preview failed");
        } finally {
            setPreviewLoading(false);
        }
    };

    React.useEffect(() => {
        if (!previewBlob || !previewRef.current) return;

        const renderPreview = async () => {
            try {
                setPreviewError(null);

                if (!previewRef.current) {
                    return;
                }
                previewRef.current.innerHTML = "";

                const docxLib = window.docx || (window.loadDocxPreview ? await window.loadDocxPreview() : null);
                if (!docxLib) {
                    throw new Error("docx-preview not loaded");
                }

                await docxLib.renderAsync(
                    previewBlob,
                    previewRef.current,
                    undefined,
                    {
                        breakPages: true,
                        inWrapper: true
                    }
                );

                setPreviewRendered(true);
            } catch (err) {
                setPreviewError(err.message || "Preview failed");
            }
        };

        renderPreview();

        return () => {
            if (previewRef.current) {
                previewRef.current.innerHTML = "";
            }
        };
    }, [previewBlob, previewOpen]);

    const handlePdfPreview = async () => {
        trackEvent('pdf_preview_opened', {
            template_id: activeTemplateId || '',
            authenticated: !isVisitor
        });

        if (isVisitor) {
            const context = {
                reason: 'pdf_preview',
                title: 'PDF Preview માટે Login / Register કરો',
                message: 'PDF Preview જોવા માટે તમારા DraftSetu Accountમાં Login કરો અથવા નવું Account બનાવો.'
            };
            triggerLoginPrompt(context);
            return;
        }

        if (!activeTemplateId || !activeTemplate) {
            setPdfPreviewError('Please select a template first.');
            showAlertDialog({
                title: 'Template Required',
                subtitle: 'કૃપા કરીને ટેમ્પલેટ પસંદ કરો',
                message: 'કૃપા કરીને પહેલા ટેમ્પલેટ પસંદ કરો (Please select a template first).',
                type: 'warning'
            });
            return;
        }

        const tplId = activeTemplate?.template_id || activeTemplateId;

        if (!activeTemplate?.file_path) {
            setPdfPreviewError('This template has no DOCX file attached.');
            showAlertDialog({
                title: 'No DOCX File',
                subtitle: 'ટેમ્પલેટ ફાઇલ ખૂટે છે',
                message: 'આ ટેમ્પલેટમાં કોઈ DOCX ફાઇલ શામેલ નથી (This template has no DOCX file attached).',
                type: 'warning'
            });
            return;
        }

        setPdfPreviewLoading(true);
        setPdfPreviewError("");

        try {
            const token = localStorage.getItem('authToken') || localStorage.getItem('token');
            if (!token) {
                if (typeof onLogin === 'function') {
                    onLogin();
                } else if (typeof window.openAuthModal === 'function') {
                    window.openAuthModal();
                }
                throw new Error("સત્ર સમાપ્ત થઈ ગયું છે, કૃપા કરીને ફરીથી લોગિન કરો (Session expired. Please login again).");
            }

            if (previewAbortControllerRef.current) {
                previewAbortControllerRef.current.abort();
            }
            const controller = new AbortController();
            previewAbortControllerRef.current = controller;

            // Call the preview-pdf endpoint
            const res = await fetch(`${window.API_BASE || ''}/api/documents/preview-pdf`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                },
                body: JSON.stringify({
                    template_id: tplId,
                    data: (window.sanitizeTemplatePayload ? window.sanitizeTemplatePayload(data || {}, activeTemplate) : (data || {}))
                }),
                signal: controller.signal
            });

            if (!res.ok) {
                let errMsg = "PDF preview generation failed";
                try {
                    const errData = await res.json();
                    errMsg = errData.detail || errMsg;
                } catch (_) { }
                throw new Error(errMsg);
            }

            const resJson = await res.json();
            if (!resJson.success || !resJson.url) {
                throw new Error("પીડીએફ પૂર્વદર્શન બનાવવામાં નિષ્ફળતા (Failed to generate PDF preview)");
            }

            // Fetch the PDF binary via GET
            const pdfRes = await fetch(`${window.API_BASE || ''}${resJson.url}`, {
                headers: {
                    'Authorization': `Bearer ${token}`
                },
                signal: controller.signal
            });

            if (!pdfRes.ok) {
                throw new Error("પીડીએફ ફાઇલ ડાઉનલોડ કરવામાં નિષ્ફળતા (Failed to fetch PDF file)");
            }

            const blob = await pdfRes.blob();
            const pdfBlob = new Blob([blob], { type: 'application/pdf' });
            const blobUrl = URL.createObjectURL(pdfBlob);
            setPdfPreviewUrl(blobUrl);
            setPdfPreviewOpen(true);

        } catch (err) {
            if (err.name === 'AbortError') return;
            console.error('[FormPanel] PDF Preview error:', err);
            const msg = err.message === 'SERVER_OFFLINE'
                ? 'સર્વર ઓફલાઈન છે. કૃપા કરીને બેકએન્ડ ચાલુ કરો (Server offline. Please start the backend).'
                : (err.message || 'પીડીએફ પૂર્વદર્શન લોડ કરવામાં ભૂલ આવી (Error loading PDF preview).');
            setPdfPreviewError(msg);
            showAlertDialog({
                title: 'Preview Error',
                subtitle: 'પૂર્વદર્શન ભૂલ',
                message: `પૂર્વદર્શન ભૂલ (Preview Error): ${msg}`,
                type: 'danger'
            });
        } finally {
            setPdfPreviewLoading(false);
        }
    };

    const handleClosePdfPreview = () => {
        setPdfPreviewOpen(false);
        if (pdfPreviewUrl) {
            URL.revokeObjectURL(pdfPreviewUrl);
            setPdfPreviewUrl("");
        }
    };


    // ─── Document Generation (DOCX Engine) ────────────────────────────────

    const validateRequiredFields = () => {
        let hasEmptyRequired = false;
        structuredVariables.forEach(group => {
            if (!isItemVisible(group.name, group.type)) return;
            if (group.type === 'text') {
                const variable = group.name;
                const fieldConfig = (selectedTemplate?.fields && selectedTemplate.fields[variable]) || {};
                const isRequired = fieldConfig.required === true;
                const val = data[variable];
                if (isRequired && (val === null || val === undefined || String(val).trim() === '')) {
                    hasEmptyRequired = true;
                }
            } else if (group.type === 'repeater') {
                const list = data[group.name];
                if (Array.isArray(list)) {
                    list.forEach(item => {
                        group.fields.forEach(f => {
                            const fieldConfig = (selectedTemplate?.fields && selectedTemplate.fields[f.name]) || {};
                            if (fieldConfig.required === true) {
                                const val = item[f.name];
                                if (val === null || val === undefined || String(val).trim() === '') {
                                    hasEmptyRequired = true;
                                }
                            }
                        });
                    });
                }
            }
        });
        return !hasEmptyRequired;
    };

    const validateFormatFields = () => {
        let hasFormatErrors = false;
        structuredVariables.forEach(group => {
            if (!isItemVisible(group.name, group.type)) return;
            if (group.type === 'text') {
                const err = validateField(group.name, data[group.name]);
                if (err) hasFormatErrors = true;
            } else if (group.type === 'repeater') {
                const list = data[group.name];
                if (Array.isArray(list)) {
                    list.forEach(item => {
                        group.fields.forEach(f => {
                            const err = validateField(f.name, item[f.name]);
                            if (err) hasFormatErrors = true;
                        });
                    });
                }
            }
        });
        return !hasFormatErrors;
    };

    const LockIcon = () => (
        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
        </svg>
    );

    return (
        <div className="h-full flex flex-col bg-gray-50 border-r border-gray-200">


            {/* Template Selector */}
            <div className="p-3 sm:p-4 border-b border-gray-200 bg-white">
                <div className="mb-2 sm:mb-3">
                    <button
                        type="button"
                        id="btn-back-to-doc-services"
                        onClick={() => {
                            if (typeof onNavigate === 'function') {
                                onNavigate('/document-services');
                            } else if (typeof window.handleAppNavigate === 'function') {
                                window.handleAppNavigate('/document-services');
                            } else if (typeof window.handleNavigate === 'function') {
                                window.handleNavigate('/document-services');
                            } else {
                                window.history.back();
                            }
                        }}
                        className="inline-flex items-center gap-1.5 text-xs font-bold text-blue-700 hover:text-blue-900 bg-blue-50 hover:bg-blue-100 px-3 py-1.5 rounded-xl border border-blue-200 transition active:scale-95 cursor-pointer"
                    >
                        <span>←</span>
                        <span>દસ્તાવેજ સેવાઓ (Document Services)</span>
                    </button>
                </div>
                <div className="flex items-center justify-between gap-2 flex-wrap mb-2.5 sm:mb-4">
                    <h2 className="text-xl sm:text-2xl lg:text-[28px] font-black tracking-tight text-[#0f2460] leading-tight">
                        1. દસ્તાવેજ પસંદ કરો
                    </h2>
                    <button
                        type="button"
                        onClick={(e) => {
                            e.preventDefault();
                            e.stopPropagation();
                            handlePdfPreview();
                        }}
                        disabled={pdfPreviewLoading || isGenerating || isPdfLoading}
                        className="inline-flex items-center gap-2 rounded-xl bg-blue-700 hover:bg-blue-800 disabled:bg-slate-400 text-white px-4 py-2 font-bold shadow-lg transition-all active:scale-95 disabled:cursor-not-allowed"
                        style={{ position: "relative", zIndex: 9999 }}
                        id="btn-pdf-preview-top"
                    >
                        {pdfPreviewLoading ? (
                            <>
                                <svg className="animate-spin h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                                </svg>
                                <span>લોડ થઈ રહ્યું છે...</span>
                            </>
                        ) : (
                            <>📄 PDF Preview</>
                        )}
                    </button>
                </div>
                {templateLoadError && (
                    <div className="mb-3 bg-red-50 border border-red-200 text-red-700 px-3 py-2.5 rounded-lg text-xs font-semibold animate-fade-in">
                        ❌ {templateLoadError}
                    </div>
                )}
                <select
                    value={activeTemplate?.id || activeTemplateId || ""}
                    onChange={(e) => onTemplateChange(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:border-blue-500 font-semibold mb-1"
                    id="template-selector"
                >
                    <option value="" disabled>Select a DOCX template</option>
                    {templates.map(t => (
                        <option key={t.id} value={t.id}>{t.name}</option>
                    ))}
                </select>

                {/* Template status indicator (clean human-readable title, never expose internal file hashes) */}
                {activeTemplate && (
                    <div className={`flex items-center gap-2 text-xs font-bold mt-2 px-2.5 py-1.5 rounded-lg ${activeTemplate.file_path ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'}`}>
                        <span>{activeTemplate.file_path ? '✓' : '⚠'}</span>
                        <span className="flex-1 truncate">
                            {activeTemplate.file_path
                                ? `ટેમ્પલેટ તૈયાર: ${activeTemplate.name || 'દસ્તાવેજ ટેમ્પલેટ'}`
                                : 'દસ્તાવેજ ટેમ્પલેટ ફાઇલ ઉપલબ્ધ નથી — કૃપા કરીને અન્ય ટેમ્પલેટ પસંદ કરો'}
                        </span>
                    </div>
                )}

                {/* Document Session Actions */}
                {activeTemplate && (
                    <div className="flex items-center justify-between mt-2.5 pt-2 border-t border-slate-100 gap-2">
                        <div className="text-[11px] font-semibold truncate">
                            {trackingId ? (
                                <span className="text-amber-700 font-bold inline-flex items-center gap-1">
                                    <span>📝 Draft:</span>
                                    <span className="font-mono text-slate-800 bg-amber-50 px-1.5 py-0.5 rounded border border-amber-200 text-[10px] font-bold">{trackingId}</span>
                                </span>
                            ) : isLocked ? (
                                <span className="text-emerald-700 font-bold inline-flex items-center gap-1">
                                    <span>🔒 Locked:</span>
                                    <span className="font-mono text-slate-800 bg-emerald-50 px-1.5 py-0.5 rounded border border-emerald-200 text-[10px] font-bold">{trackingId}</span>
                                </span>
                            ) : (
                                <span className="text-slate-400">✨ નવો દસ્તાવેજ સત્ર (New Session)</span>
                            )}
                        </div>
                        <button
                            type="button"
                            onClick={() => {
                                if (typeof onNewDocument === 'function') {
                                    onNewDocument();
                                }
                            }}
                            className="px-2.5 py-1 text-xs font-bold text-blue-700 bg-blue-50 hover:bg-blue-100 rounded-lg transition-all border border-blue-200 flex items-center gap-1 shadow-sm active:scale-95 shrink-0"
                            id="btn-new-document"
                            title="Start a fresh new document session with empty fields"
                        >
                            <span>➕</span>
                            <span>નવો દસ્તાવેજ (New Document)</span>
                        </button>
                    </div>
                )}

                <p className="text-xs text-slate-500 mt-1.5 font-medium">દસ્તાવેજમાં દર્શાવેલ વિગતો અહીં ભરો — લાઈવ પ્રિવ્યૂ આપોઆપ અપડેટ થશે.</p>
            </div>

            {/* Input Fields & Actions Block (only if activeTemplate exists) */}
            {!activeTemplate ? (
                <div className="flex-1 flex flex-col items-center justify-center p-8 bg-slate-50">
                    <div className="text-center text-slate-400 p-8 max-w-sm">
                        <div className="text-6xl mb-4">📄</div>
                        <h3 className="font-black text-slate-700 text-lg">No template selected</h3>
                        <p className="text-xs text-slate-400 mt-2 leading-relaxed">
                            Select a DOCX template from the dropdown above to begin entering document details.
                        </p>
                    </div>
                </div>
            ) : (
                <div id="form-panel-content" className="flex-1 w-full min-w-0 overflow-y-auto p-3.5 sm:p-5 lg:p-6 custom-scrollbar flex flex-col">
                    <h2 className="text-lg sm:text-xl font-bold mb-3 sm:mb-4 text-primary">
                        2. માહિતી દાખલ કરો (Data Input)
                    </h2>

                    <div className="bg-white p-3 sm:p-4 rounded-lg shadow-sm border border-gray-200 w-full min-w-0">
                        {structuredVariables.length === 0 && (
                            <div className="text-center text-gray-500 py-8">
                                <div className="text-3xl mb-2">🔍</div>
                                <p className="font-medium">No variables found.</p>
                                <p className="text-sm text-gray-500 mt-1">
                                    આ નમૂના માટે વિગતો ઉપલબ્ધ નથી — કૃપા કરીને અન્ય દસ્તાવેજ નમૂનો પસંદ કરો.
                                </p>
                            </div>
                        )}
                        {structuredVariables.map(group => {
                            if (!isItemVisible(group.name, group.type)) {
                                return null;
                            }
                            if (group.type === 'repeater') {
                                const isNestedRepeater = group.name.toLowerCase().includes('children') ||
                                    group.name.toLowerCase().includes('heir') ||
                                    group.name.toLowerCase().includes('family') ||
                                    group.name.toLowerCase().includes('member') ||
                                    group.name.toLowerCase().includes('pedhinamu') ||
                                    group.name.toLowerCase().includes('varasai') ||
                                    group.fields.some(f => f.type === 'repeater');

                                if (isNestedRepeater && NestedRepeater) {
                                    return (
                                        <NestedRepeater
                                            key={group.name}
                                            name={group.name}
                                            fields={group.fields}
                                            data={data}
                                            setData={setData}
                                            isLocked={isLocked}
                                            showRequiredErrors={showRequiredErrors}
                                            templateFields={activeTemplate?.fields || {}}
                                        />
                                    );
                                }

                                // ── Cross-Repeater Copy Logic ──────────────────────────
                                // Peer groups are flat repeaters that share canonical pair:
                                // BUYERS ↔ SELLERS (case-insensitive)
                                const CROSS_COPY_PAIRS = [
                                    ['buyers', 'sellers']
                                ];
                                const nameLower = group.name.toLowerCase();
                                const peerGroupDefs = [];

                                CROSS_COPY_PAIRS.forEach(([a, b]) => {
                                    let peerName = null;
                                    if (nameLower === a) peerName = b;
                                    else if (nameLower === b) peerName = a;

                                    if (peerName) {
                                        // find the peer group object in structuredVariables
                                        const peerGroup = structuredVariables.find(
                                            g => g.type === 'repeater' && g.name.toLowerCase() === peerName
                                        );
                                        if (peerGroup) {
                                            peerGroupDefs.push({
                                                name: peerGroup.name,
                                                fields: peerGroup.fields,
                                                label: getRepeaterTitle(peerGroup.name).gu
                                            });
                                        }
                                    }
                                });

                                // Sync indices helper (local)
                                const syncIdx = (rawList) =>
                                    rawList.map((item, i) => ({ ...item, index: String(i + 1) }));

                                // Copy a single row from this group into a target group
                                const handleCopyRow = (sourceRow, targetGroupName) => {
                                    const targetGroupDef = structuredVariables.find(
                                        g => g.type === 'repeater' && g.name === targetGroupName
                                    );
                                    if (!targetGroupDef) return;

                                    const targetFieldNames = new Set(
                                        targetGroupDef.fields.map(f => f.name)
                                    );

                                    // Build new row for target: copy only matching fields
                                    const newRow = { index: '' };
                                    targetGroupDef.fields.forEach(f => {
                                        if (f.name !== 'index' && targetFieldNames.has(f.name)) {
                                            newRow[f.name] = sourceRow[f.name] !== undefined ? sourceRow[f.name] : '';
                                        }
                                    });

                                    setData(prev => {
                                        const targetList = Array.isArray(prev[targetGroupName]) ? prev[targetGroupName] : [];
                                        return {
                                            ...prev,
                                            [targetGroupName]: syncIdx([...targetList, newRow])
                                        };
                                    });
                                };

                                // Copy ALL rows from this group into a target group
                                const handleCopyAll = (targetGroupName) => {
                                    const sourceList = Array.isArray(data[group.name]) ? data[group.name] : [];
                                    if (sourceList.length === 0) return;

                                    const targetGroupDef = structuredVariables.find(
                                        g => g.type === 'repeater' && g.name === targetGroupName
                                    );
                                    if (!targetGroupDef) return;

                                    const targetFieldNames = new Set(
                                        targetGroupDef.fields.map(f => f.name)
                                    );

                                    setData(prev => {
                                        const targetList = Array.isArray(prev[targetGroupName]) ? prev[targetGroupName] : [];
                                        const newRows = sourceList.map(sourceRow => {
                                            const newRow = { index: '' };
                                            targetGroupDef.fields.forEach(f => {
                                                if (f.name !== 'index' && targetFieldNames.has(f.name)) {
                                                    newRow[f.name] = sourceRow[f.name] !== undefined ? sourceRow[f.name] : '';
                                                }
                                            });
                                            return newRow;
                                        });
                                        return {
                                            ...prev,
                                            [targetGroupName]: syncIdx([...targetList, ...newRows])
                                        };
                                    });
                                };

                                return (
                                    <DynamicRepeater
                                        key={group.name}
                                        name={group.name}
                                        fields={group.fields}
                                        data={data}
                                        setData={setData}
                                        isLocked={isLocked}
                                        showRequiredErrors={showRequiredErrors}
                                        templateFields={activeTemplate?.fields || {}}
                                        peerGroups={peerGroupDefs}
                                        onCopyRow={handleCopyRow}
                                        onCopyAll={handleCopyAll}
                                    />
                                );
                            }

                            const variable = group.name;
                            const fieldConfig = (activeTemplate?.fields && activeTemplate.fields[variable]) || {};
                            const readableLabel = getHumanFieldLabel(variable, fieldConfig);
                            const parsedOptions = window.parseOptionsList ? window.parseOptionsList(fieldConfig.options || []) : (fieldConfig.options || []);
                            const inputType = (parsedOptions && parsedOptions.length > 0 && (!fieldConfig.type || fieldConfig.type === 'text'))
                                ? 'select'
                                : getFieldType(variable, fieldConfig.type || 'text');

                            const isFieldRequired = fieldConfig.required === true;
                            const val = data[variable] || '';
                            let fieldError = validateField(variable, val);
                            if (!fieldError && isFieldRequired && String(val).trim() === '' && showRequiredErrors) {
                                fieldError = "આ માહિતી ફરજિયાત છે (This field is required)";
                            }

                            return (
                                <InputField
                                    key={variable}
                                    variable={variable}
                                    type={inputType}
                                    label={readableLabel}
                                    value={val}
                                    options={parsedOptions}
                                    onChange={(val) => {
                                        setData(prev => {
                                            const processedVal = processFieldValue(variable, val);
                                            const resetFn = window.resetInactiveBranchData;
                                            let newData = resetFn ? resetFn(prev, variable, processedVal, activeTemplate) : { ...prev, [variable]: processedVal };
                                            newData[variable] = processedVal;
                                            if (variable === 'amount') {
                                                const hasAmountInWords = structuredVariables.some(v => v.name === 'amount_in_words');
                                                if (hasAmountInWords) {
                                                    newData['amount_in_words'] = numberToGujaratiWords
                                                        ? numberToGujaratiWords(processedVal)
                                                        : processedVal;
                                                }
                                            }
                                            return newData;
                                        });
                                    }}
                                    disabled={isLocked}
                                    error={fieldError}
                                    required={isFieldRequired}
                                    placeholder={getFieldPlaceholder(variable, readableLabel, inputType)}
                                />
                            );
                        })}
                    </div>

                    {/* Draft Save (for logged in users) */}
                    {(role === 'user' || role === 'admin') && (
                        <div className="mt-4 bg-white p-4 rounded-lg shadow-sm border border-gray-200">
                            {generateError && (
                                <div className="mb-3 bg-red-50 border border-red-200 text-red-700 px-3 py-2 rounded-lg text-xs font-semibold animate-fade-in">
                                    ❌ {generateError}
                                </div>
                            )}
                            {draftError && (
                                <div className="mb-3 bg-red-50 border border-red-200 text-red-700 px-3 py-2 rounded-lg text-xs font-semibold animate-fade-in">
                                    ❌ {draftError}
                                </div>
                            )}
                            {isLocked ? (
                                <>
                                    <h3 className="font-bold text-gray-800 mb-4 border-b pb-2 flex items-center gap-2">
                                        <span className="text-emerald-700">🔒 Document Finalized</span>
                                    </h3>
                                    <div className="mb-4 bg-emerald-50 border border-emerald-200 text-emerald-800 px-3 py-2 rounded text-sm font-medium flex items-center justify-between shadow-inner">
                                        <span className="flex items-center gap-1">Status: <span className="font-bold bg-emerald-100 px-2 py-0.5 rounded uppercase tracking-wider text-xs">LOCKED</span></span>
                                        <span className="font-mono bg-white px-2 py-0.5 rounded text-xs border border-emerald-300 font-bold">
                                            ID: {trackingId}
                                        </span>
                                    </div>
                                    <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg text-sm font-semibold text-amber-800 flex flex-col gap-3">
                                        <div className="flex items-start gap-3">
                                            <span className="text-lg">ℹ️</span>
                                            <div>This document has been finalized and can no longer be edited. To make changes, please create a new document.</div>
                                        </div>
                                        <button
                                            type="button"
                                            onClick={() => {
                                                if (typeof onNewDocument === 'function') {
                                                    onNewDocument();
                                                }
                                            }}
                                            className="w-full py-2 px-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg text-xs font-bold transition flex items-center justify-center gap-2 shadow-sm cursor-pointer"
                                            id="btn-new-document-locked"
                                        >
                                            <span>➕</span>
                                            <span>નવો દસ્તાવેજ બનાવો (Create New Document)</span>
                                        </button>
                                    </div>
                                </>
                            ) : (
                                <>
                                    <h3 className="font-bold text-gray-800 mb-4 border-b pb-2">3. ડ્રાફ્ટ સેવ / લોક (Draft Save / Lock)</h3>
                                    {trackingId && (
                                        <div className="mb-4 bg-amber-50 border border-amber-200 text-amber-800 px-3 py-2 rounded text-sm font-medium flex items-center justify-between">
                                            <span>Status: <span className="font-bold tracking-wider">DRAFT</span></span>
                                            <span className="font-mono bg-white px-2 py-0.5 rounded text-xs border border-amber-300 font-bold">
                                                ID: {trackingId}
                                            </span>
                                        </div>
                                    )}
                                    <div className="flex flex-col gap-3">
                                        {isDemoDataLoaded && !hasUserEdited && (
                                            <div className="mb-2 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-xs font-medium flex items-center gap-2">
                                                <span>🧪 નમૂનાનો ડેમો ડેટા લોડ થયેલ છે (Sample Demo Data — Auto-save paused until edited)</span>
                                            </div>
                                        )}
                                        <button
                                            type="button"
                                            onClick={async () => {
                                                const shouldConfirmOverwrite = (Boolean(hasUserEdited) || Boolean(trackingId)) && hasPopulatedFormValues;
                                                if (shouldConfirmOverwrite) {
                                                    const confirmed = await showConfirmDialog({
                                                        title: 'ડેમો ડેટા લોડ કરો? (Load Demo Data?)',
                                                        message: 'શું તમે ડેમો ડેટા લોડ કરવા માંગો છો? હાલ ભરેલી વિગતો બદલાઈ શકે છે.\n\nLoad demo data? Existing form details may be replaced with sample values.',
                                                        confirmText: 'હા, ડેમો ડેટા લોડ કરો (Load Demo Data)',
                                                        cancelText: 'રદ કરો (Cancel)',
                                                        type: 'warning',
                                                        icon: '🧪'
                                                    });
                                                    if (!confirmed) return;
                                                }
                                                try {
                                                    const stableTemplateId = activeTemplate?.template_id || (activeTemplate?.id && String(activeTemplate.id).startsWith('tpl_') ? activeTemplate.id : null) || (activeTemplateId && String(activeTemplateId).startsWith('tpl_') ? activeTemplateId : null);

                                                    let nameCandidate = null;
                                                    let baseName = activeTemplate?.slug;
                                                    if (!baseName && activeTemplate?.name) {
                                                        baseName = activeTemplate.name.trim().toLowerCase().replace(/[\s-]+/g, '_');
                                                    }
                                                    if (baseName && !/[/\\()[\]{}]/.test(baseName)) {
                                                        nameCandidate = `${baseName}_demo`;
                                                    }

                                                    const templateIdCandidate = stableTemplateId ? `${stableTemplateId}_demo` : (activeTemplateId ? `${activeTemplateId}_demo` : null);

                                                    let res = null;
                                                    if (nameCandidate) {
                                                        try {
                                                            const checkRes = await window.apiFetch(`/api/demo-datasets/${nameCandidate}`);
                                                            if (checkRes.ok) {
                                                                res = checkRes;
                                                            }
                                                        } catch (_) {
                                                            res = null;
                                                        }
                                                    }

                                                    if (!res && templateIdCandidate) {
                                                        res = await window.apiFetch(`/api/demo-datasets/${templateIdCandidate}`);
                                                    }

                                                    if (res && res.ok) {
                                                        const dataset = await res.json();
                                                        const mappedDataset = { ...dataset };
                                                        structuredVariables.forEach(group => {
                                                            if (group.type === 'repeater') {
                                                                const targetKey = group.name;
                                                                if (!mappedDataset[targetKey]) {
                                                                    // Find any key in the dataset that matches case-insensitively or is a known alias
                                                                    const foundKey = Object.keys(mappedDataset).find(k => {
                                                                        if (k.toLowerCase() === targetKey.toLowerCase()) return true;
                                                                        const aliases = ['family_members', 'members', 'heirs', 'heir_tree'];
                                                                        if (aliases.includes(k.toLowerCase()) && aliases.includes(targetKey.toLowerCase())) return true;
                                                                        return false;
                                                                    });
                                                                    if (foundKey) {
                                                                        mappedDataset[targetKey] = mappedDataset[foundKey];
                                                                    }
                                                                }
                                                            }
                                                        });

                                                        // ── EXTRA_PARAGRAPHS → paragraph textarea mapping ──
                                                        // Demo JSON stores paragraphs as EXTRA_PARAGRAPHS: [{text: "..."}, ...],
                                                        // but some templates use a single textarea variable (para.text or
                                                        // EXTRA_PARAGRAPHS_TEXT) instead of a repeater loop.
                                                        // The backend docx_engine handles this conversion at render time,
                                                        // so PDF works. But the frontend form needs explicit mapping.
                                                        const extraParas = mappedDataset['EXTRA_PARAGRAPHS'] || mappedDataset['extra_paragraphs'];
                                                        if (Array.isArray(extraParas) && extraParas.length > 0) {
                                                            // Check if the form uses a single textarea field for paragraphs
                                                            // (i.e., para.text or EXTRA_PARAGRAPHS_TEXT exists as a text field,
                                                            // NOT as a repeater group named EXTRA_PARAGRAPHS)
                                                            const paragraphTextFieldNames = ['para.text', 'EXTRA_PARAGRAPHS_TEXT'];
                                                            const hasRepeaterGroup = structuredVariables.some(
                                                                g => g.type === 'repeater' && g.name.toUpperCase() === 'EXTRA_PARAGRAPHS'
                                                            );
                                                            const textFieldVar = structuredVariables.find(
                                                                g => g.type === 'text' && paragraphTextFieldNames.some(
                                                                    pn => pn.toLowerCase() === g.name.toLowerCase()
                                                                )
                                                            );

                                                            if (textFieldVar && !hasRepeaterGroup) {
                                                                const combinedText = extraParas
                                                                    .map(p => (typeof p === 'string' ? p : (p?.text || '')))
                                                                    .filter(t => t.trim())
                                                                    .join('\n\n');
                                                                mappedDataset[textFieldVar.name] = combinedText;
                                                            }
                                                        }

                                                        setData(mappedDataset, { isDemoData: true });
                                                    } else {
                                                        showAlertDialog({
                                                            title: 'Demo Data',
                                                            subtitle: 'No Demo Dataset',
                                                            message: 'No demo dataset found for this template.',
                                                            type: 'info'
                                                        });
                                                    }
                                                } catch (err) {
                                                    console.error(err);
                                                    showAlertDialog({
                                                        title: 'Demo Data Error',
                                                        subtitle: 'Failed to load',
                                                        message: 'Failed to load demo dataset.',
                                                        type: 'danger'
                                                    });
                                                }
                                            }}
                                            className="w-full py-2.5 rounded font-bold transition flex items-center justify-center gap-2 bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100"
                                        >
                                            🧪 Load Demo Data
                                        </button>
                                        <div className="space-y-3 pt-2">
                                            {isVisitor ? (
                                                <div id="form-panel-visitor-cta" className="space-y-3">
                                                    <div className="p-3 bg-blue-50/90 border border-blue-200 rounded-xl text-xs text-blue-900 flex items-start gap-2.5">
                                                        <span className="text-base flex-shrink-0">💡</span>
                                                        <div className="leading-relaxed">
                                                            <span className="font-bold">મુક્તપણે ફોર્મ ભરો:</span> દસ્તાવેજ સાચવવા, PDF Preview અથવા ફાઇનલ લોક કરવા માટે એકાઉન્ટ જરૂરી છે (નવા યુઝર્સને ૧૦૦ ફ્રી ક્રેડિટ મળે છે).
                                                        </div>
                                                    </div>

                                                    <button
                                                        type="button"
                                                        onClick={handlePdfPreview}
                                                        className="w-full py-2.5 rounded font-black transition flex items-center justify-center gap-2 text-white bg-amber-500 hover:bg-amber-600 shadow active:scale-[0.99] cursor-pointer"
                                                        id="btn-pdf-preview-actions"
                                                    >
                                                        <span>📄 PDF Preview (પૂર્વદર્શન)</span>
                                                        <span className="text-[10px] bg-amber-700/50 px-1.5 py-0.5 rounded text-amber-100 font-semibold">Login Required</span>
                                                    </button>

                                                    <button
                                                        type="button"
                                                        onClick={() => {
                                                            const context = {
                                                                reason: 'save_draft',
                                                                title: 'ડ્રાફ્ટ સેવ કરવા માટે Login કરો',
                                                                message: 'તમારો દસ્તાવેજ સુરક્ષિત રીતે સેવ કરવા માટે કૃપા કરીને તમારા DraftSetu એકાઉન્ટમાં Login / Register કરો.'
                                                            };
                                                            triggerLoginPrompt(context);
                                                        }}
                                                        className="w-full py-2.5 rounded font-bold transition border flex items-center justify-center gap-2 bg-white text-blue-600 border-blue-600 hover:bg-blue-50 shadow-sm cursor-pointer"
                                                        id="btn-save-draft"
                                                    >
                                                        <span>સેવ ડ્રાફ્ટ (Save Draft)</span>
                                                        <span className="text-[10px] bg-blue-100 px-1.5 py-0.5 rounded text-blue-700 font-semibold">Login Required</span>
                                                    </button>

                                                    {(() => {
                                                        const creditCost = activeTemplate ? (activeTemplate.credit_cost !== undefined ? activeTemplate.credit_cost : 10) : 10;
                                                        return (
                                                            <>
                                                                <div className="p-2.5 rounded-lg border border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-700 flex items-center gap-2">
                                                                    <span>🪙</span>
                                                                    <div className="flex-1">
                                                                        આ ટેમ્પલેટ લોક કરવાની કિંમત: <span className="font-bold underline text-blue-700">{creditCost} ક્રેડિટ્સ</span>.
                                                                    </div>
                                                                </div>
                                                                <button
                                                                    type="button"
                                                                    onClick={() => {
                                                                        const context = {
                                                                            reason: 'final_lock',
                                                                            title: 'દસ્તાવેજ લોક કરવા માટે Login કરો',
                                                                            message: `આ દસ્તાવેજ (${creditCost} Credits) ફાઇનલ લોક કરવા માટે કૃપા કરીને તમારા DraftSetu એકાઉન્ટમાં Login / Register કરો.`
                                                                        };
                                                                        triggerLoginPrompt(context);
                                                                    }}
                                                                    className="w-full py-2.5 rounded font-bold transition flex items-center justify-center gap-2 text-white bg-red-600 hover:bg-red-700 shadow cursor-pointer"
                                                                    id="btn-final-lock"
                                                                >
                                                                    <LockIcon />
                                                                    <span>ફાઈનલ લોક કરો (Final Lock - {creditCost} Credits)</span>
                                                                    <span className="text-[10px] bg-red-800/60 px-1.5 py-0.5 rounded text-red-100 font-semibold">Login Required</span>
                                                                </button>
                                                            </>
                                                        );
                                                    })()}
                                                </div>
                                            ) : (
                                                <>
                                                    <button
                                                        type="button"
                                                        onClick={handlePdfPreview}
                                                        disabled={pdfPreviewLoading || isSavingDraft || isFinalizing || isGenerating || isPdfLoading}
                                                        className="w-full py-2.5 rounded font-black transition flex items-center justify-center gap-2 text-white bg-amber-500 hover:bg-amber-600 disabled:opacity-50 disabled:cursor-not-allowed shadow active:scale-[0.99]"
                                                        id="btn-pdf-preview-actions"
                                                    >
                                                        {pdfPreviewLoading ? (
                                                            <>
                                                                <svg className="animate-spin h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                                                                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                                                                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                                                                </svg>
                                                                <span>લોડ થઈ રહ્યું છે (Loading Preview)...</span>
                                                            </>
                                                        ) : (
                                                            <>📄 PDF Preview (પૂર્વદર્શન)</>
                                                        )}
                                                    </button>
                                                    <button
                                                        onClick={onSaveDraft}
                                                        disabled={isSavingDraft || isFinalizing}
                                                        className={`w-full py-2.5 rounded font-bold transition border flex items-center justify-center gap-2 ${isSavingDraft || isFinalizing
                                                            ? 'bg-gray-100 text-gray-400 border-gray-200 cursor-not-allowed'
                                                            : 'bg-white text-blue-600 border-blue-600 hover:bg-blue-50'
                                                            }`}
                                                        id="btn-save-draft"
                                                    >
                                                        {isSavingDraft ? (
                                                            <>
                                                                <div className="w-4 h-4 border-2 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
                                                                <span>સેવ થઈ રહ્યું છે (Saving...)</span>
                                                            </>
                                                        ) : (
                                                            <span>સેવ ડ્રાફ્ટ (Save Draft)</span>
                                                        )}
                                                    </button>
                                                    {(() => {
                                                        const creditCost = activeTemplate ? (activeTemplate.credit_cost !== undefined ? activeTemplate.credit_cost : 10) : 10;
                                                        const hasInsufficientCredits = userCredits !== null && userCredits !== undefined && userCredits < creditCost;

                                                        return (
                                                            <>
                                                                {userCredits !== null && userCredits !== undefined && (
                                                                    <div className={`p-3 rounded-lg border text-[11px] font-bold transition flex flex-col gap-1 mb-1
                                                                        ${hasInsufficientCredits
                                                                            ? 'bg-amber-50 border-amber-200 text-amber-900'
                                                                            : 'bg-blue-50 border-blue-100 text-blue-800'
                                                                        }`}
                                                                    >
                                                                        <div className="flex items-center gap-2">
                                                                            <span>🪙</span>
                                                                            <div className="flex-1">
                                                                                આ ટેમ્પલેટ લોક કરવાની કિંમત: <span className="underline">{creditCost} ક્રેડિટ્સ</span>.
                                                                            </div>
                                                                        </div>
                                                                        {hasInsufficientCredits ? (
                                                                            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mt-1 pt-1 border-t border-amber-200/60">
                                                                                <div className="text-[10px] text-amber-800 font-semibold">
                                                                                    તમારી પાસે અપૂરતી ક્રેડિટ છે (ઉપલબ્ધ: {userCredits} / જરૂરી: {creditCost}).
                                                                                </div>
                                                                                <button
                                                                                    type="button"
                                                                                    onClick={() => {
                                                                                        trackEvent('recharge_cta_clicked', {
                                                                                            source: 'insufficient_credits_banner',
                                                                                            template_id: activeTemplateId,
                                                                                            credit_cost: creditCost,
                                                                                            current_credits: userCredits
                                                                                        });
                                                                                        handleRechargeWallet();
                                                                                    }}
                                                                                    className="shrink-0 self-start sm:self-center px-2.5 py-1 bg-amber-600 hover:bg-amber-700 text-white rounded-md text-[11px] font-bold transition shadow-sm flex items-center gap-1 cursor-pointer"
                                                                                >
                                                                                    <span>💳</span>
                                                                                    <span>ક્રેડિટ્સ ઉમેરો (Recharge Now)</span>
                                                                                </button>
                                                                            </div>
                                                                        ) : (
                                                                            <div className="text-[10px] text-blue-600 mt-0.5 font-semibold">
                                                                                તમારી વર્તમાન ક્રેડિટ: {userCredits} (Current credits: {userCredits}).
                                                                            </div>
                                                                        )}
                                                                    </div>
                                                                )}
                                                                <button
                                                                    onClick={async () => {
                                                                        if (hasInsufficientCredits) {
                                                                            const shouldRecharge = await showConfirmDialog({
                                                                                title: 'અપૂરતી ક્રેડિટ (Insufficient Credits)',
                                                                                subtitle: 'Recharge Required',
                                                                                message: `આ દસ્તાવેજ લોક કરવા માટે ${creditCost} ક્રેડિટ જરૂરી છે. તમારી પાસે ${userCredits} ક્રેડિટ ઉપલબ્ધ છે.\n\nશું તમે અત્યારે વોલેટમાં ક્રેડિટ્સ ઉમેરવા (Recharge) માંગો છો? તમારા ફોર્મનો ડેટા સુરક્ષિત રહેશે.`,
                                                                                confirmText: 'ક્રેડિટ્સ ઉમેરો (Recharge Now)',
                                                                                cancelText: 'રદ કરો (Cancel)',
                                                                                type: 'primary',
                                                                                icon: '💳'
                                                                            });
                                                                            if (shouldRecharge) {
                                                                                trackEvent('recharge_cta_clicked', {
                                                                                    source: 'lock_button_prompt',
                                                                                    template_id: activeTemplateId,
                                                                                    credit_cost: creditCost,
                                                                                    current_credits: userCredits
                                                                                });
                                                                                handleRechargeWallet();
                                                                            }
                                                                            return;
                                                                        }
                                                                        const isValid = validateRequiredFields();
                                                                        if (!isValid) {
                                                                            setShowRequiredErrors(true);
                                                                            setGenerateError("કૃપા કરીને બધી ફરજિયાત માહિતી ભરો (Please fill all required fields).");
                                                                            return;
                                                                        }
                                                                        const isFormatValid = validateFormatFields();
                                                                        if (!isFormatValid) {
                                                                            setGenerateError("કૃપા કરીને અમાન્ય આધાર, પાન અથવા મોબાઈલ વિગતો સુધારો (Please correct invalid Aadhaar, PAN, or Mobile details).");
                                                                            return;
                                                                        }
                                                                        onFinalSubmit();
                                                                    }}
                                                                    disabled={isSavingDraft || isFinalizing}
                                                                    className={`w-full py-2.5 rounded font-bold transition flex items-center justify-center gap-2 text-white shadow
                                                                    ${isSavingDraft || isFinalizing
                                                                            ? 'bg-gray-400 cursor-not-allowed opacity-60'
                                                                            : hasInsufficientCredits
                                                                                ? 'bg-amber-600 hover:bg-amber-700'
                                                                                : 'bg-red-600 hover:bg-red-700'
                                                                        }`}
                                                                    id="btn-final-lock"
                                                                >
                                                                    {isFinalizing ? (
                                                                        <>
                                                                            <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                                                                            <span>લોક થઈ રહ્યું છે... (Finalizing...)</span>
                                                                        </>
                                                                    ) : hasInsufficientCredits ? (
                                                                        <>
                                                                            <span>💳 ક્રેડિટ્સ ઉમેરો અને લોક કરો (Recharge & Lock)</span>
                                                                        </>
                                                                    ) : (
                                                                        <>
                                                                            <LockIcon /> ફાઈનલ લોક કરો (Final Lock - {creditCost} Credits)
                                                                        </>
                                                                    )}
                                                                </button>
                                                            </>
                                                        );
                                                    })()}
                                                </>
                                            )}
                                        </div>
                                    </div>
                                </>
                            )}
                        </div>
                    )}
                </div>
            )}

            {/* PREVIEW MODAL */}
            {previewOpen && (
                <PreviewModal
                    previewRef={previewRef}
                    previewLoading={previewLoading}
                    previewError={previewError}
                    onClose={() => {
                        setPreviewOpen(false);
                        setPreviewBlob(null);
                        setPreviewRendered(false);
                    }}
                />
            )}

            {/* PDF PREVIEW MODAL */}
            {pdfPreviewOpen && (
                <PdfPreviewModal
                    pdfUrl={pdfPreviewUrl}
                    onClose={handleClosePdfPreview}
                    activeTemplateId={activeTemplateId}
                />
            )}
        </div>
    );
};

window.FormPanel = React.memo(FormPanel);
export default FormPanel;
