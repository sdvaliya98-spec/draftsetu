import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';

// Leap year calculation: divisible by 4, except century years unless divisible by 400
const isLeapYear = (year) => {
    return (year % 4 === 0 && year % 100 !== 0) || (year % 400 === 0);
};

// Strict real calendar date validation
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

// Format as user types (digit-only or slash-separated)
const formatDateOnType = (val, prevVal = '') => {
    if (!val) return '';

    const isDeleting = prevVal && val.length < prevVal.length;
    const sanitized = val.replace(/[^\d/]/g, '');

    // If no slashes exist, auto-insert slashes as digits are typed
    if (!sanitized.includes('/')) {
        const digits = sanitized.slice(0, 8);
        if (digits.length <= 2) {
            return digits;
        } else if (digits.length <= 4) {
            return `${digits.slice(0, 2)}/${digits.slice(2)}`;
        } else {
            return `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4, 8)}`;
        }
    }

    // Slashes exist (user typed or already formatted)
    const parts = sanitized.split('/');
    let day = (parts[0] || '').replace(/\D/g, '').slice(0, 2);
    let month = (parts[1] || '').replace(/\D/g, '');
    let year = (parts[2] || '').replace(/\D/g, '').slice(0, 4);

    // If month has more than 2 digits (e.g. user typed month + year without typing second slash)
    if (month.length > 2 && !year) {
        year = month.slice(2, 6);
        month = month.slice(0, 2);
    } else {
        month = month.slice(0, 2);
    }

    if (parts.length === 2 && !parts[1] && isDeleting) {
        return day;
    }

    if (parts.length === 3 && !parts[2] && isDeleting) {
        return `${day}/${month}`;
    }

    if (year) {
        return `${day}/${month}/${year}`;
    }

    if (parts.length === 1) {
        return day;
    }

    if (parts.length === 2 && parts[1] === '') {
        return `${day}/`;
    }

    if (parts.length === 3 && parts[2] === '') {
        return `${day}/${month}/`;
    }

    return `${day}/${month}`;
};

const DateInputField = ({ value, onChange, disabled, borderClass, placeholder = "DD/MM/YYYY", className, onFocus, variable }) => {
    const inputRef = React.useRef(null);
    const buttonRef = React.useRef(null);
    const fpRef = React.useRef(null);
    const [displayVal, setDisplayVal] = React.useState("");
    const isDirtyRef = React.useRef(false);

    // Diagnostic tracking for state before/after updates
    const prevValueRef = React.useRef(value);
    React.useEffect(() => {
        if (prevValueRef.current !== value) {
            console.log(`[DateInputField Diagnostic] Field: ${variable || 'date'}, State before update: "${prevValueRef.current}", State after update: "${value}"`);
            prevValueRef.current = value;
        }
    }, [value, variable]);

    // Keep latest onChange in a ref to prevent recreating flatpickr
    const onChangeRef = React.useRef(onChange);
    React.useEffect(() => {
        onChangeRef.current = onChange;
    }, [onChange]);

    // Helper to format ISO YYYY-MM-DD or raw date to DD/MM/YYYY
    const toDisplay = (val) => {
        if (!val) return "";
        const str = String(val).trim();
        if (/^\d{4}-\d{2}-\d{2}$/.test(str)) {
            const parts = str.split("-");
            return `${parts[2]}/${parts[1]}/${parts[0]}`;
        }
        if (/^\d{4}-\d{2}-\d{2}[ T].*$/.test(str)) {
            const parts = str.substring(0, 10).split("-");
            return `${parts[2]}/${parts[1]}/${parts[0]}`;
        }
        return window.formatDateDDMMYYYY ? window.formatDateDDMMYYYY(str) : str;
    };

    // Helper to convert DD/MM/YYYY to ISO YYYY-MM-DD if valid
    const toStorage = (val) => {
        if (!val) return "";
        const str = String(val).trim();
        const m = str.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
        if (m) {
            const day = parseInt(m[1], 10);
            const month = parseInt(m[2], 10);
            const year = parseInt(m[3], 10);
            if (isValidRealDate(day, month, year)) {
                return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
            }
        }
        return str; // Return raw string if invalid/incomplete so validation handles it
    };

    // Sync external value to displayVal and Flatpickr instance
    React.useEffect(() => {
        setDisplayVal(toDisplay(value));
        isDirtyRef.current = false;
        if (fpRef.current && value) {
            if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
                const parts = value.split("-");
                const y = parseInt(parts[0], 10);
                const m = parseInt(parts[1], 10);
                const d = parseInt(parts[2], 10);
                if (isValidRealDate(d, m, y)) {
                    fpRef.current.setDate(new Date(y, m - 1, d), false);
                }
            } else if (/^\d{2}\/\d{2}\/\d{4}$/.test(value)) {
                const parts = value.split("/");
                const d = parseInt(parts[0], 10);
                const m = parseInt(parts[1], 10);
                const y = parseInt(parts[2], 10);
                if (isValidRealDate(d, m, y)) {
                    fpRef.current.setDate(new Date(y, m - 1, d), false);
                }
            }
        }
    }, [value]);

    // Ensure Flatpickr is instantiated on buttonRef and positioned to inputRef
    const ensureFp = useCallback(async () => {
        if (fpRef.current) return fpRef.current;
        if (!buttonRef.current || !inputRef.current) return null;

        if (!window.flatpickr && window.loadFlatpickr) {
            try {
                await window.loadFlatpickr();
            } catch (err) {
                console.warn("Failed to load flatpickr dynamically:", err);
                return null;
            }
        }

        if (!buttonRef.current || !inputRef.current || !window.flatpickr) return null;

        fpRef.current = window.flatpickr(buttonRef.current, {
            positionElement: inputRef.current,
            dateFormat: "d/m/Y",
            clickOpens: false,
            onChange: (selectedDates) => {
                if (selectedDates && selectedDates.length > 0) {
                    const dateObj = selectedDates[0];
                    const year = dateObj.getFullYear();
                    const month = String(dateObj.getMonth() + 1).padStart(2, '0');
                    const day = String(dateObj.getDate()).padStart(2, '0');
                    const isoDate = `${year}-${month}-${day}`;
                    const displayDate = `${day}/${month}/${year}`;
                    setDisplayVal(displayDate);
                    isDirtyRef.current = false;
                    console.log(`[DateInputField Selected] Field: ${variable || 'date'}, Selected date value: "${isoDate}"`);
                    onChangeRef.current(isoDate);
                }
            }
        });

        // Sync initial date into picker if present
        if (value && fpRef.current) {
            if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
                const parts = value.split("-");
                const y = parseInt(parts[0], 10);
                const m = parseInt(parts[1], 10);
                const d = parseInt(parts[2], 10);
                if (isValidRealDate(d, m, y)) {
                    fpRef.current.setDate(new Date(y, m - 1, d), false);
                }
            }
        }

        return fpRef.current;
    }, [variable, value]);

    // Initialize Flatpickr on mount & handle scroll repositioning
    React.useEffect(() => {
        let isMounted = true;
        ensureFp();

        const scrollContainer = inputRef.current?.closest('.overflow-y-auto, [class*="overflow-y"]') || window;
        const handleScroll = () => {
            if (fpRef.current && fpRef.current.isOpen) {
                fpRef.current._positionCalendar();
            }
        };
        scrollContainer.addEventListener('scroll', handleScroll, { passive: true });

        return () => {
            isMounted = false;
            scrollContainer.removeEventListener('scroll', handleScroll);
            if (fpRef.current) {
                fpRef.current.destroy();
                fpRef.current = null;
            }
        };
    }, [ensureFp]);

    // Handle keystroke typing & auto-slashing
    const handleInputChange = (e) => {
        const raw = e.target.value;
        const formatted = formatDateOnType(raw, displayVal);
        setDisplayVal(formatted);

        // Propagate complete 10-char date or empty string immediately
        if (formatted.length === 10) {
            const stored = toStorage(formatted);
            onChangeRef.current(stored);
            isDirtyRef.current = false;
            // Sync Flatpickr selected date if valid
            if (fpRef.current && stored !== formatted) {
                const parts = formatted.split("/");
                const day = parseInt(parts[0], 10);
                const month = parseInt(parts[1], 10);
                const year = parseInt(parts[2], 10);
                if (isValidRealDate(day, month, year)) {
                    fpRef.current.setDate(new Date(year, month - 1, day), false);
                }
            }
        } else if (formatted === "") {
            onChangeRef.current("");
            isDirtyRef.current = false;
            if (fpRef.current) fpRef.current.clear(false);
        } else {
            // Keep dirty state while actively typing partial string
            isDirtyRef.current = true;
        }
    };

    const handleInputBlur = () => {
        if (isDirtyRef.current) {
            const m = displayVal.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
            if (m) {
                const day = parseInt(m[1], 10);
                const month = parseInt(m[2], 10);
                const year = parseInt(m[3], 10);
                if (isValidRealDate(day, month, year)) {
                    const normalized = `${String(day).padStart(2, '0')}/${String(month).padStart(2, '0')}/${year}`;
                    setDisplayVal(normalized);
                    onChangeRef.current(`${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`);
                    isDirtyRef.current = false;
                    return;
                }
            }
            onChangeRef.current(toStorage(displayVal));
            isDirtyRef.current = false;
        }
    };

    const handleCalendarToggle = async (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (disabled) return;

        let fp = fpRef.current;
        if (!fp) {
            fp = await ensureFp();
        }
        if (!fp) return;

        if (!fp.isOpen) {
            // Pre-sync calendar to current date if valid
            if (displayVal) {
                const m = displayVal.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
                if (m) {
                    const day = parseInt(m[1], 10);
                    const month = parseInt(m[2], 10);
                    const year = parseInt(m[3], 10);
                    if (isValidRealDate(day, month, year)) {
                        fp.setDate(new Date(year, month - 1, day), false);
                    }
                }
            } else if (value && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
                const dateObj = window.flatpickr?.parseDate(value, "Y-m-d");
                if (dateObj) fp.setDate(dateObj, false);
            } else {
                fp.clear(false);
            }
        }

        fp.toggle();
    };

    const finalClass = className || `w-full px-3 py-2 border rounded-lg text-sm text-slate-900 bg-white placeholder:text-slate-500 transition-all duration-150 min-h-[44px] focus:outline-none ${borderClass} ${disabled ? 'bg-slate-100 text-slate-400 cursor-not-allowed' : ''}`;

    const handleInputFocusInternal = (e) => {
        if (typeof onFocus === 'function') {
            onFocus(e);
        }
        if (typeof window !== 'undefined' && window.innerWidth <= 768) {
            setTimeout(() => {
                if (inputRef.current) {
                    inputRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }
            }, 280);
        }
    };

    return (
        <div className="relative w-full">
            <input
                ref={inputRef}
                type="text"
                value={displayVal}
                onChange={handleInputChange}
                onBlur={handleInputBlur}
                onFocus={handleInputFocusInternal}
                placeholder={placeholder || "DD/MM/YYYY"}
                disabled={disabled}
                className={`${finalClass} pr-10`}
                id={`field-${variable}`}
                name={variable}
                data-field-key={variable}
                data-testid="custom-date-input"
                autoComplete="off"
            />
            <button
                ref={buttonRef}
                type="button"
                onClick={handleCalendarToggle}
                disabled={disabled}
                tabIndex={0}
                aria-label={`Open calendar for ${variable || 'date'}`}
                title="કૅલેન્ડર ખોલો (Open calendar)"
                data-testid="calendar-toggle-btn"
                data-field-key={variable}
                className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-500 hover:text-blue-600 focus:outline-none focus:text-blue-600 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50 min-w-[40px] justify-center"
            >
                <svg className="w-5 h-5 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                </svg>
            </button>
        </div>
    );
};

const getInitialRows = (variableName) => {
    const lower = (variableName || '').toLowerCase();
    // Narrative and legal clauses: 5 lines
    if (
        lower.includes('extra_paragraphs') ||
        lower.includes('para.text') ||
        lower.includes('legal_description') ||
        lower.includes('property_description') ||
        lower.includes('land_description') ||
        lower.includes('consideration') ||
        lower.includes('payment_details') ||
        lower.includes('payment_terms') ||
        lower.includes('pedhinamu') ||
        lower.includes('warisdar') ||
        lower.includes('વર્ણન')
    ) {
        return 5;
    }
    // Addresses, boundaries, notes, remarks: 3 lines
    return 3;
};

const AutoGrowingTextarea = ({
    id,
    name,
    variable,
    value,
    onChange,
    onFocus,
    placeholder,
    disabled,
    borderClass,
    initialRows = 3
}) => {
    const textareaRef = useRef(null);

    const adjustHeight = useCallback(() => {
        const el = textareaRef.current;
        if (!el) return;
        el.style.height = 'auto';
        // Base line height is ~22px, padding is 16px (py-2) -> approx 82px for 3 rows, 126px for 5 rows
        const minH = (initialRows * 22) + 16;
        const targetH = Math.max(el.scrollHeight, minH);
        el.style.height = `${targetH}px`;
    }, [initialRows]);

    useEffect(() => {
        adjustHeight();
    }, [value, adjustHeight]);

    useEffect(() => {
        window.addEventListener('resize', adjustHeight);
        return () => window.removeEventListener('resize', adjustHeight);
    }, [adjustHeight]);

    const handleTextareaFocus = (e) => {
        if (typeof onFocus === 'function') {
            onFocus(e);
        }
        if (typeof window !== 'undefined' && window.innerWidth <= 768) {
            setTimeout(() => {
                if (textareaRef.current) {
                    textareaRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }
            }, 280);
        }
    };

    return (
        <textarea
            ref={textareaRef}
            id={id}
            name={name}
            data-field-key={variable}
            value={value || ''}
            onChange={(e) => {
                onChange(e.target.value);
                adjustHeight();
            }}
            onFocus={handleTextareaFocus}
            placeholder={placeholder}
            disabled={disabled}
            rows={initialRows}
            className={`w-full px-3 py-2 border rounded-lg text-sm sm:text-sm leading-relaxed text-slate-900 placeholder:text-slate-500 focus:outline-none custom-scrollbar transition-[height,border-color,box-shadow] duration-150 resize-y font-sans min-h-[44px] ${borderClass} ${disabled ? 'bg-slate-100 text-slate-400 cursor-not-allowed' : 'bg-white'}`}
            style={{ minHeight: `${(initialRows * 22) + 16}px` }}
        />
    );
};

const InputField = ({
    label,
    value,
    onChange,
    type = "text",
    placeholder = "",
    disabled = false,
    options = [],
    error = null,
    required = false,
    variable = "",
    path = "",
    onFocus,
    onBlur,
    ...restProps
}) => {
    const borderClass = error 
        ? "border-red-400 bg-red-50/20 text-red-900 focus:border-red-600 focus:ring-2 focus:ring-red-500/20"
        : "border-slate-300 hover:border-slate-400 focus:border-blue-600 focus:ring-2 focus:ring-blue-500/20";
        
    const lowerVar = (variable || "").toLowerCase();
    const isAadhaar = lowerVar === "aadhaar" || lowerVar === "buyer_aadhaar" || lowerVar === "seller_aadhaar" || lowerVar.includes("aadhaar");
    const finalPlaceholder = isAadhaar ? "123456789012 / XXXX XXXX 4587" : placeholder;

    const focusPath = path || variable;
    const triggerFocus = useCallback(() => {
        if (!focusPath) return;
        window.activeFocusedFieldPath = focusPath;
        window.dispatchEvent(new CustomEvent('focus-preview-field', { detail: { path: focusPath } }));
    }, [focusPath]);

    const handleInputFocus = useCallback((e) => {
        if (typeof onFocus === 'function') {
            onFocus(e);
        }
        triggerFocus();

        // Mobile virtual keyboard visibility helper: scroll active input into view smoothly
        if (typeof window !== 'undefined' && window.innerWidth <= 768) {
            const targetEl = e?.target;
            if (targetEl && typeof targetEl.scrollIntoView === 'function') {
                setTimeout(() => {
                    targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }, 280);
            }
        }
    }, [onFocus, triggerFocus]);

    const handleInputBlur = useCallback((e) => {
        if (typeof onBlur === 'function') {
            onBlur(e);
        }
    }, [onBlur]);

    return (
        <div className="mb-4 input-field-container">
            <div className="flex items-center justify-between gap-2 mb-1.5">
                <label
                    htmlFor={variable ? `field-${variable}` : undefined}
                    className="flex items-center flex-wrap text-sm font-semibold text-slate-800 input-field-label"
                >
                    <span>{label}</span>
                    {required ? (
                        <span className="inline-flex items-center text-red-600 font-bold ml-1.5 text-xs input-field-required-badge" title="આ ક્ષેત્ર ભરવું ફરજિયાત છે">
                            * <span className="font-medium text-[11px] ml-0.5">(ફરજિયાત)</span>
                            <span className="sr-only">ફરજિયાત ક્ષેત્ર</span>
                        </span>
                    ) : (
                        <span className="inline-flex items-center text-slate-400 font-normal ml-1.5 text-[11px] input-field-optional-badge">
                            (મરજિયાત)
                        </span>
                    )}
                </label>
                {focusPath && (
                    <button
                        type="button"
                        onClick={triggerFocus}
                        title="દસ્તાવેજમાં જુઓ (View in Document)"
                        aria-label="દસ્તાવેજમાં જુઓ (View in Document)"
                        className="text-xs text-blue-600 hover:text-blue-800 flex items-center gap-1 font-bold font-sans transition-colors active:scale-95 min-h-[32px] px-1.5 rounded hover:bg-blue-50 shrink-0"
                    >
                        👁 <span className="underline">દસ્તાવેજમાં જુઓ</span>
                    </button>
                )}
            </div>
            {type === "textarea" ? (
                <AutoGrowingTextarea
                    id={`field-${variable}`}
                    name={variable}
                    variable={variable}
                    value={value}
                    onChange={onChange}
                    onFocus={handleInputFocus}
                    placeholder={placeholder}
                    disabled={disabled}
                    borderClass={borderClass}
                    initialRows={getInitialRows(variable)}
                />
            ) : (type === "select" || type === "dropdown") ? (
                <select
                    id={`field-${variable}`}
                    name={variable}
                    data-field-key={variable}
                    value={value}
                    onChange={e => onChange(e.target.value)}
                    onFocus={handleInputFocus}
                    onBlur={handleInputBlur}
                    disabled={disabled}
                    className={`w-full px-3 py-2 border rounded-lg bg-white text-sm text-slate-900 min-h-[44px] focus:outline-none transition-all duration-150 ${borderClass} ${disabled ? 'bg-slate-100 text-slate-400 cursor-not-allowed' : ''}`}
                >
                    <option value="">-- પસંદ કરો: {label} (Select) --</option>
                    {(window.parseOptionsList ? window.parseOptionsList(options) : options).map((opt, i) => (
                        <option key={i} value={opt}>{opt}</option>
                    ))}
                </select>
            ) : type === "hybrid-dropdown" ? (
                <HybridDropdownField
                    value={value}
                    onChange={onChange}
                    onFocus={handleInputFocus}
                    placeholder={placeholder}
                    disabled={disabled}
                    options={window.parseOptionsList ? window.parseOptionsList(options) : options}
                    variable={variable}
                    borderClass={borderClass}
                />
            ) : type === "date" ? (
                <DateInputField
                    value={value}
                    onChange={onChange}
                    disabled={disabled}
                    borderClass={borderClass}
                    placeholder={placeholder || "DD/MM/YYYY"}
                    onFocus={handleInputFocus}
                    variable={variable}
                />
            ) : (
                <input
                    id={`field-${variable}`}
                    name={variable}
                    data-field-key={variable}
                    type={type}
                    value={(type === 'number' && typeof value === 'string') ? value.replace(/,/g, '') : (value || "")}
                    onChange={e => onChange(e.target.value)}
                    onFocus={handleInputFocus}
                    onBlur={handleInputBlur}
                    placeholder={finalPlaceholder}
                    disabled={disabled}
                    className={`w-full px-3 py-2 border rounded-lg text-sm text-slate-900 placeholder:text-slate-500 bg-white min-h-[44px] focus:outline-none transition-all duration-150 ${borderClass} ${disabled ? 'bg-slate-100 text-slate-400 cursor-not-allowed' : ''}`}
                    {...restProps}
                />
            )}
            {error && (
                <p className="mt-1.5 text-xs text-red-600 font-semibold font-sans flex items-center gap-1.5 input-field-error-msg" role="alert">
                    <svg className="w-3.5 h-3.5 text-red-500 shrink-0" fill="currentColor" viewBox="0 0 20 20" aria-hidden="true">
                        <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                    </svg>
                    <span>{error}</span>
                </p>
            )}
        </div>
    );
};

// Global backward compatibility
if (typeof window !== 'undefined') {
    window.DateInputField = DateInputField;
    window.InputField = InputField;
    window.isLeapYear = isLeapYear;
    window.isValidRealDate = isValidRealDate;
    window.formatDateOnType = formatDateOnType;
}

export { DateInputField, isLeapYear, isValidRealDate, formatDateOnType };
export default InputField;

