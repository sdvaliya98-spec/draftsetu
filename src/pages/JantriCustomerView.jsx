import React, { useState, useEffect, useRef, useMemo } from 'react';
import Footer from '../components/Footer.jsx';

export const JantriCustomerView = ({ onNavigate }) => {
    // 5-Level Hierarchical Selection state (Area Type -> District -> Taluka/LocalBody -> Village/Area -> Category)
    const [districts, setDistricts] = useState([]);
    const [areaTypes] = useState([
        { code: 'RURAL', label_gu: 'ખેતી / બિનખેતી (ગ્રામ્ય)', label_en: 'Rural (Agriculture / NA)', icon: '🌾' },
        { code: 'NAGARPALIKA', label_gu: 'નગરપાલિકા વિસ્તાર', label_en: 'Nagarpalika', icon: '🏘️' },
        { code: 'CORPORATION', label_gu: 'મહાનગરપાલિકા / સત્તામંડળ', label_en: 'Corporation / Authority', icon: '🏙️' }
    ]);
    const [localBodies, setLocalBodies] = useState([]);
    const [talukas, setTalukas] = useState([]);
    const [villages, setVillages] = useState([]);
    const [localBodyAreas, setLocalBodyAreas] = useState([]);
    const [categories, setCategories] = useState([]);

    const [selectedAreaType, setSelectedAreaType] = useState('RURAL');
    const [selectedDistrictId, setSelectedDistrictId] = useState('');
    const [selectedLocalBody, setSelectedLocalBody] = useState('');
    const [selectedTalukaId, setSelectedTalukaId] = useState('');
    const [selectedVillageId, setSelectedVillageId] = useState('');
    const [selectedMappingId, setSelectedMappingId] = useState('');
    const [selectedCategoryCode, setSelectedCategoryCode] = useState('AGRICULTURE');

    // UI state
    const [villageSearch, setVillageSearch] = useState('');
    const [isLoadingDistricts, setIsLoadingDistricts] = useState(true);
    const [isLoadingLocalBodies, setIsLoadingLocalBodies] = useState(false);
    const [isLoadingTalukas, setIsLoadingTalukas] = useState(false);
    const [isLoadingVillages, setIsLoadingVillages] = useState(false);
    const [isLookingUp, setIsLookingUp] = useState(false);
    const [lookupResult, setLookupResult] = useState(null);
    const [errorMsg, setErrorMsg] = useState(null);

    // PDF Viewer Controls
    const [zoomLevel, setZoomLevel] = useState(100);
    const [copyToast, setCopyToast] = useState(false);
    const iframeRef = useRef(null);

    // Explicit cascading reset handlers to prevent stale selections
    const handleAreaTypeChange = (nextAreaType) => {
        if (nextAreaType === selectedAreaType) return;
        setSelectedAreaType(nextAreaType);
        setSelectedDistrictId('');
        setSelectedLocalBody('');
        setSelectedTalukaId('');
        setSelectedVillageId('');
        setSelectedMappingId('');
        setVillageSearch('');
        setLocalBodies([]);
        setTalukas([]);
        setVillages([]);
        setLocalBodyAreas([]);
        setLookupResult(null);
        setErrorMsg(null);
        setSelectedCategoryCode(
            nextAreaType === 'CORPORATION' ? 'URBAN_RATES' : nextAreaType === 'NAGARPALIKA' ? 'COMBINED' : 'AGRICULTURE'
        );
    };

    const handleDistrictChange = (nextDistrictId) => {
        setSelectedDistrictId(nextDistrictId);
        setSelectedLocalBody('');
        setSelectedTalukaId('');
        setSelectedVillageId('');
        setSelectedMappingId('');
        setVillageSearch('');
        setLocalBodies([]);
        setTalukas([]);
        setVillages([]);
        setLocalBodyAreas([]);
        setLookupResult(null);
        setErrorMsg(null);
    };

    const handleCategoryChange = (nextCategoryCode) => {
        if (nextCategoryCode === selectedCategoryCode) return;
        setSelectedCategoryCode(nextCategoryCode);
        setSelectedDistrictId('');
        setSelectedLocalBody('');
        setSelectedTalukaId('');
        setSelectedVillageId('');
        setSelectedMappingId('');
        setVillageSearch('');
        setDistricts([]);
        setLocalBodies([]);
        setTalukas([]);
        setVillages([]);
        setLocalBodyAreas([]);
        setLookupResult(null);
        setErrorMsg(null);
    };

    const handleTalukaChange = (nextTalukaId) => {
        setSelectedTalukaId(nextTalukaId);
        setSelectedVillageId('');
        setSelectedMappingId('');
        setVillageSearch('');
        setVillages([]);
        setLookupResult(null);
        setErrorMsg(null);
    };

    const handleLocalBodyChange = (nextLocalBody) => {
        setSelectedLocalBody(nextLocalBody);
        setSelectedMappingId('');
        setSelectedVillageId('');
        setVillageSearch('');
        setLocalBodyAreas([]);
        setLookupResult(null);
        setErrorMsg(null);
    };

    // 1. Fetch ONLY districts having published Jantri availability for the selected Area Type & Land Type
    useEffect(() => {
        let isMounted = true;
        const fetchInitial = async () => {
            try {
                setIsLoadingDistricts(true);
                const catParam = (selectedAreaType === 'RURAL' && selectedCategoryCode)
                    ? `&category_code=${encodeURIComponent(selectedCategoryCode)}`
                    : '';
                const [distRes, catRes] = await Promise.all([
                    fetch(`/api/jantri/districts?area_type=${selectedAreaType}${catParam}&published_only=true`),
                    fetch(`/api/jantri/categories?area_type=${selectedAreaType}`)
                ]);

                if (distRes.ok && isMounted) {
                    const distData = await distRes.json();
                    const validDistricts = (Array.isArray(distData) ? distData : []).filter(
                        d => Boolean(d.has_published_data) && (d.published_villages_count || 0) > 0
                    );
                    setDistricts(validDistricts);
                    if (
                        selectedDistrictId &&
                        !validDistricts.some(d => String(d.id) === String(selectedDistrictId))
                    ) {
                        setSelectedDistrictId('');
                        setSelectedTalukaId('');
                        setSelectedLocalBody('');
                        setSelectedVillageId('');
                        setSelectedMappingId('');
                        setTalukas([]);
                        setVillages([]);
                        setLocalBodies([]);
                        setLocalBodyAreas([]);
                        setLookupResult(null);
                    }
                }
                if (catRes.ok && isMounted) {
                    const catData = await catRes.json();
                    setCategories(Array.isArray(catData) ? catData : []);
                }
            } catch (err) {
                console.error('Error loading initial Jantri metadata:', err);
                if (isMounted) setErrorMsg('જંત્રી ડેટા લોડ કરવામાં ક્ષતિ આવી છે. કૃપા કરીને પુનઃ પ્રયાસ કરો.');
            } finally {
                if (isMounted) setIsLoadingDistricts(false);
            }
        };

        fetchInitial();
        return () => { isMounted = false; };
    }, [selectedAreaType, selectedCategoryCode]);

    // 2. When District, Area Type, or Land Type changes -> Fetch Talukas (RURAL) or Local Bodies (NAGARPALIKA / CORPORATION)
    useEffect(() => {
        if (!selectedDistrictId) {
            setLocalBodies([]);
            setTalukas([]);
            return;
        }

        const currentDist = districts.find(d => String(d.id) === String(selectedDistrictId));
        if (!currentDist || !currentDist.has_published_data) {
            setLocalBodies([]);
            setTalukas([]);
            return;
        }

        let isMounted = true;
        if (selectedAreaType === 'CORPORATION' || selectedAreaType === 'NAGARPALIKA') {
            const fetchLocalBodies = async () => {
                try {
                    setIsLoadingLocalBodies(true);
                    const res = await fetch(`/api/jantri/local-bodies?district_id=${selectedDistrictId}&area_type=${selectedAreaType}&published_only=true`);
                    if (res.ok && isMounted) {
                        const data = await res.json();
                        setLocalBodies(Array.isArray(data) ? data : []);
                    }
                } catch (err) {
                    console.error('Error fetching local bodies:', err);
                } finally {
                    if (isMounted) setIsLoadingLocalBodies(false);
                }
            };
            fetchLocalBodies();
        } else {
            const fetchTalukas = async () => {
                try {
                    setIsLoadingTalukas(true);
                    const catParam = selectedCategoryCode ? `&category_code=${encodeURIComponent(selectedCategoryCode)}` : '';
                    const res = await fetch(`/api/jantri/talukas?district_id=${selectedDistrictId}&area_type=RURAL${catParam}&published_only=true`);
                    if (res.ok && isMounted) {
                        const data = await res.json();
                        setTalukas(Array.isArray(data) ? data : []);
                    }
                } catch (err) {
                    console.error('Error fetching talukas:', err);
                } finally {
                    if (isMounted) setIsLoadingTalukas(false);
                }
            };
            fetchTalukas();
        }

        return () => { isMounted = false; };
    }, [selectedDistrictId, selectedAreaType, selectedCategoryCode, districts]);

    // 3A. RURAL: When Taluka or Land Type changes -> load published Villages
    useEffect(() => {
        if (selectedAreaType !== 'RURAL' || !selectedDistrictId || !selectedTalukaId) {
            setVillages([]);
            return;
        }

        let isMounted = true;
        const fetchVillages = async () => {
            try {
                setIsLoadingVillages(true);
                const catParam = selectedCategoryCode ? `&category_code=${encodeURIComponent(selectedCategoryCode)}` : '';
                const res = await fetch(
                    `/api/jantri/villages?district_id=${selectedDistrictId}&taluka_id=${encodeURIComponent(selectedTalukaId)}&area_type=RURAL${catParam}&all=false`
                );
                if (res.ok && isMounted) {
                    const data = await res.json();
                    setVillages(Array.isArray(data) ? data : []);
                }
            } catch (err) {
                console.error('Error fetching villages:', err);
            } finally {
                if (isMounted) setIsLoadingVillages(false);
            }
        };

        fetchVillages();
        return () => { isMounted = false; };
    }, [selectedDistrictId, selectedTalukaId, selectedAreaType, selectedCategoryCode]);

    // 3B. NAGARPALIKA / CORPORATION: When Local Body changes -> load Area / Ward / TP Scheme
    useEffect(() => {
        if (selectedAreaType === 'RURAL' || !selectedDistrictId || !selectedLocalBody) {
            setLocalBodyAreas([]);
            return;
        }

        let isMounted = true;
        const fetchAreas = async () => {
            try {
                setIsLoadingVillages(true);
                const res = await fetch(
                    `/api/jantri/local-body-areas?district_id=${selectedDistrictId}&area_type=${selectedAreaType}&local_body=${encodeURIComponent(selectedLocalBody)}`
                );
                if (res.ok && isMounted) {
                    const data = await res.json();
                    setLocalBodyAreas(Array.isArray(data) ? data : []);
                }
            } catch (err) {
                console.error('Error fetching local body areas:', err);
            } finally {
                if (isMounted) setIsLoadingVillages(false);
            }
        };

        fetchAreas();
        return () => { isMounted = false; };
    }, [selectedDistrictId, selectedAreaType, selectedLocalBody]);

    // Selected district metadata & published availability indicator
    const selectedDistrict = useMemo(() => {
        return districts.find(d => String(d.id) === String(selectedDistrictId));
    }, [districts, selectedDistrictId]);
    const isDistrictAvailable = Boolean(selectedDistrict?.has_published_data);

    // Filtered areas/villages by search query
    const activeAreaItems = selectedAreaType === 'RURAL' ? villages : localBodyAreas;
    const filteredVillages = useMemo(() => {
        if (!villageSearch.trim()) return activeAreaItems;
        const q = villageSearch.trim().toLowerCase();
        return activeAreaItems.filter(v =>
            (v.name_gu && v.name_gu.toLowerCase().includes(q)) ||
            (v.name_en && v.name_en.toLowerCase().includes(q)) ||
            (v.tp_scheme && v.tp_scheme.toLowerCase().includes(q))
        );
    }, [activeAreaItems, villageSearch]);

    // 4. Refresh available categories when District, Taluka, Village, or Area Type changes
    useEffect(() => {
        if (!selectedDistrictId) return;
        let isMounted = true;
        let catUrl = `/api/jantri/categories?district_id=${selectedDistrictId}&area_type=${selectedAreaType}`;
        if (selectedTalukaId) catUrl += `&taluka_id=${encodeURIComponent(selectedTalukaId)}`;
        if (selectedVillageId) catUrl += `&village_id=${encodeURIComponent(selectedVillageId)}`;
        fetch(catUrl)
            .then(r => r.ok ? r.json() : [])
            .then(data => { if (isMounted && Array.isArray(data)) setCategories(data); })
            .catch(() => { });
        return () => { isMounted = false; };
    }, [selectedDistrictId, selectedTalukaId, selectedVillageId, selectedAreaType]);

    // 5. Trigger PDF lookup
    useEffect(() => {
        if (!selectedDistrictId) {
            setLookupResult(null);
            return;
        }
        if (selectedDistrict && !selectedDistrict.has_published_data) {
            setLookupResult(null);
            return;
        }
        if (selectedAreaType === 'RURAL' && (!selectedTalukaId || !selectedVillageId)) {
            setLookupResult(null);
            return;
        }
        if (selectedAreaType !== 'RURAL' && (!selectedLocalBody || !selectedMappingId)) {
            setLookupResult(null);
            return;
        }

        let isMounted = true;
        const performLookup = async () => {
            try {
                setIsLookingUp(true);
                setErrorMsg(null);

                let url = '';
                if (selectedAreaType === 'RURAL') {
                    const talParam = encodeURIComponent(selectedTalukaId);
                    url = `/api/jantri/lookup?district_id=${selectedDistrictId}&taluka_id=${talParam}&area_type=RURAL&category_code=${selectedCategoryCode}`;
                    if (typeof selectedVillageId === 'string' && selectedVillageId.startsWith('raw:')) {
                        url += `&village_id=${encodeURIComponent(selectedVillageId)}`;
                    } else {
                        const vilIdInt = parseInt(selectedVillageId, 10);
                        url += vilIdInt < 0 ? `&mapping_id=${Math.abs(vilIdInt)}` : `&village_id=${vilIdInt}`;
                    }
                } else {
                    url = `/api/jantri/lookup?mapping_id=${selectedMappingId}&area_type=${selectedAreaType}`;
                }

                const res = await fetch(url);
                if (res.ok && isMounted) {
                    const data = await res.json();
                    setLookupResult(data);
                    setZoomLevel(100);
                } else if (isMounted) {
                    setLookupResult({ found: false });
                }
            } catch (err) {
                console.error('Lookup error:', err);
                if (isMounted) {
                    setErrorMsg('જંત્રી માહિતી શોધવામાં ક્ષતિ આવી.');
                    setLookupResult(null);
                }
            } finally {
                if (isMounted) setIsLookingUp(false);
            }
        };

        performLookup();
        return () => { isMounted = false; };
    }, [selectedDistrictId, selectedTalukaId, selectedVillageId, selectedLocalBody, selectedMappingId, selectedAreaType, selectedCategoryCode]);

    // Zoom handlers
    const handleZoomIn = () => setZoomLevel(prev => Math.min(prev + 15, 200));
    const handleZoomOut = () => setZoomLevel(prev => Math.max(prev - 15, 60));
    const handleResetZoom = () => setZoomLevel(100);

    // Print handler
    const handlePrint = () => {
        if (iframeRef.current) {
            try {
                iframeRef.current.contentWindow.print();
            } catch {
                if (lookupResult?.pdf_slice_url) {
                    window.open(lookupResult.pdf_slice_url, '_blank');
                }
            }
        }
    };

    // Share link handler
    const handleShare = () => {
        const url = window.location.href;
        navigator.clipboard.writeText(url).then(() => {
            setCopyToast(true);
            setTimeout(() => setCopyToast(false), 3000);
        });
    };

    return (
        <div className="min-h-screen flex flex-col justify-between bg-slate-50 font-gujarati text-slate-800">
            <div className="flex-1 max-w-6xl mx-auto w-full py-6 md:py-10 px-4 md:px-6 space-y-6">

                {/* 1. Breadcrumb & Navigation Bar */}
                <div className="flex flex-wrap gap-3 justify-between items-center bg-white px-5 py-3 rounded-2xl border border-slate-200/80 shadow-2xs">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-400 uppercase tracking-wide">
                        <button
                            type="button"
                            onClick={() => onNavigate && onNavigate('home')}
                            className="hover:text-blue-900 transition flex items-center gap-1 cursor-pointer"
                        >
                            <span>🏠</span>
                            <span>મુખ્ય પૃષ્ઠ</span>
                        </button>
                        <span>&rarr;</span>
                        <span className="text-slate-500">સહાય કેન્દ્ર (Help Center)</span>
                        <span>&rarr;</span>
                        <span className="text-blue-900 font-black">ગુજરાત ગરવી જંત્રી દર (Garvi Jantri)</span>
                    </div>

                    <div className="flex items-center gap-2">
                        <button
                            type="button"
                            onClick={handleShare}
                            className="flex items-center gap-1.5 text-xs font-bold text-slate-700 hover:text-blue-900 bg-slate-50 hover:bg-blue-50 border border-slate-200 px-3.5 py-1.5 rounded-xl transition cursor-pointer"
                        >
                            <span>🔗</span>
                            <span>શેર કરો</span>
                        </button>
                        <button
                            type="button"
                            onClick={() => onNavigate && onNavigate('home')}
                            className="flex items-center gap-1.5 text-xs font-black text-blue-900 hover:text-blue-700 bg-slate-50 hover:bg-blue-50 border border-slate-200 px-3.5 py-1.5 rounded-xl transition cursor-pointer"
                        >
                            <span>&larr;</span>
                            <span>પાછા જાઓ</span>
                        </button>
                    </div>
                </div>

                {/* 2. Hero Header */}
                <div className="bg-gradient-to-r from-blue-950 via-slate-900 to-blue-900 text-white rounded-[28px] p-6 md:p-8 shadow-lg border border-blue-900/40 relative overflow-hidden">
                    <div className="relative z-10 space-y-2">
                        <div className="inline-flex items-center gap-2 bg-amber-400/20 text-amber-300 border border-amber-400/30 px-3 py-1 rounded-full text-xs font-bold tracking-wide">
                            <span>🏛️</span>
                            <span>મહેસૂલ વિભાગ સત્તાવાર વાર્ષિક મૂલ્યાંકન દર (Garvi Gujarat Jantri)</span>
                        </div>
                        <h1 className="text-2xl md:text-3xl font-black tracking-tight">
                            સત્તાવાર જંત્રી દર શોધો (Official Jantri Rates)
                        </h1>
                        <p className="text-slate-300 text-xs sm:text-sm max-w-2xl leading-relaxed">
                            ગ્રામ્ય (ખેતી/બિનખેતી), નગરપાલિકા તથા મહાનગરપાલિકા / શહેરી વિકાસ સત્તામંડળ (AMC, AUDA વગેરે) ના વાર્ષિક મૂલ્યાંકન દરો અને પીડીએફ સત્તાવાર જુઓ કે ડાઉનલોડ કરો.
                        </p>
                    </div>
                </div>

                {/* 3. Selector Panel (Restored Original Multi-Area Hierarchy) */}
                <div className="bg-white rounded-[28px] border border-slate-200 p-6 md:p-8 shadow-xs space-y-6">
                    <div className="border-b border-slate-100 pb-4 flex items-center justify-between">
                        <h2 className="text-base sm:text-lg font-black text-slate-800 flex items-center gap-2">
                            <span className="w-7 h-7 bg-blue-100 text-blue-800 rounded-lg flex items-center justify-center text-xs font-black">1</span>
                            <span>જમીનનું સ્થાન અને જંત્રી વર્ગીકરણ પસંદ કરો</span>
                        </h2>
                        <span className="text-xs text-slate-400 font-bold hidden sm:inline">પગલું ૧ થી ૫</span>
                    </div>

                    {/* Step 1: Area Type Selection Pills */}
                    <div className="space-y-2">
                        <label className="text-xs font-bold text-slate-700 block">
                            વિસ્તારનો પ્રકાર પસંદ કરો (Area Type):
                        </label>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                            {areaTypes.map(at => {
                                const isSelected = selectedAreaType === at.code;
                                return (
                                    <button
                                        key={at.code}
                                        type="button"
                                        data-testid={`area-type-${at.code}`}
                                        onClick={() => handleAreaTypeChange(at.code)}
                                        className={`flex items-center gap-3 p-3.5 rounded-2xl border text-left transition-all cursor-pointer ${isSelected
                                                ? 'bg-blue-50/90 border-blue-600 ring-2 ring-blue-600/20 shadow-xs'
                                                : 'bg-white border-slate-200 hover:border-slate-300'
                                            }`}
                                    >
                                        <span className="text-2xl">{at.icon}</span>
                                        <div>
                                            <div className="text-xs sm:text-sm font-black text-blue-950">
                                                {at.label_gu}
                                            </div>
                                            <div className="text-[10px] text-slate-500 font-medium">
                                                {at.label_en}
                                            </div>
                                        </div>
                                    </button>
                                );
                            })}
                        </div>
                    </div>

                    {/* Step 1B: Land Type Selector (filters eligible Districts directly when RURAL) */}
                    {selectedAreaType === 'RURAL' && (
                        <div className="pt-2 border-t border-slate-100">
                            <label className="text-xs font-bold text-slate-700 block mb-2.5">
                                જમીનનો પ્રકાર / જંત્રી વર્ગીકરણ (Land Type):
                            </label>
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                <button
                                    type="button"
                                    data-testid="land-type-AGRICULTURE"
                                    onClick={() => handleCategoryChange('AGRICULTURE')}
                                    className={`flex items-center justify-between gap-3 p-3.5 rounded-2xl border text-left transition-all cursor-pointer ${
                                        selectedCategoryCode === 'AGRICULTURE'
                                            ? 'bg-blue-50/90 border-blue-600 ring-2 ring-blue-600/20 shadow-xs'
                                            : 'bg-white border-slate-200 hover:border-slate-300'
                                    }`}
                                >
                                    <div className="flex items-center gap-3">
                                        <span className="text-2xl">🌾</span>
                                        <div>
                                            <div className="text-xs sm:text-sm font-black text-blue-950">
                                                ખેતીની જમીન (Agriculture Land)
                                            </div>
                                            <div className="text-[11px] text-slate-500">
                                                ખેતીલાયક સર્વે નંબરો તથા બ્લોકના વાર્ષિક મૂલ્યાંકન દરો
                                            </div>
                                        </div>
                                    </div>
                                </button>

                                <button
                                    type="button"
                                    data-testid="land-type-NON_AGRICULTURE"
                                    onClick={() => handleCategoryChange('NON_AGRICULTURE')}
                                    className={`flex items-center justify-between gap-3 p-3.5 rounded-2xl border text-left transition-all cursor-pointer ${
                                        selectedCategoryCode === 'NON_AGRICULTURE'
                                            ? 'bg-blue-50/90 border-blue-600 ring-2 ring-blue-600/20 shadow-xs'
                                            : 'bg-white border-slate-200 hover:border-slate-300'
                                    }`}
                                >
                                    <div className="flex items-center gap-3">
                                        <span className="text-2xl">🏢</span>
                                        <div>
                                            <div className="text-xs sm:text-sm font-black text-blue-950">
                                                બિનખેતીની જમીન (Non-Agriculture Land)
                                            </div>
                                            <div className="text-[11px] text-slate-500">
                                                રહેણાંક, વાણિજ્યિક તથા ઔદ્યોગિક વિસ્તારના દરો
                                            </div>
                                        </div>
                                    </div>
                                </button>
                            </div>
                        </div>
                    )}

                    {/* Step 2, 3, 4: Cascading Dropdowns */}
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-5 pt-2">
                        {/* District Dropdown (STRICTLY Districts with published & enabled mappings for selected Land Type) */}
                        <div className="space-y-1.5">
                            <label htmlFor="jantri-district-select" className="text-xs font-bold text-slate-700 flex items-center gap-1">
                                <span>જિલ્લો પસંદ કરો (District)</span>
                                <span className="text-rose-500">*</span>
                            </label>
                            <div className="relative">
                                <select
                                    id="jantri-district-select"
                                    data-testid="district-select"
                                    value={selectedDistrictId}
                                    onChange={(e) => handleDistrictChange(e.target.value)}
                                    disabled={isLoadingDistricts}
                                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm font-bold text-slate-800 focus:bg-white focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition cursor-pointer appearance-none"
                                >
                                    <option value="">
                                        {isLoadingDistricts
                                            ? 'જિલ્લા લોડ થઈ રહ્યા છે...'
                                            : districts.length === 0
                                                ? '-- હાલ કોઈ જિલ્લામાં પ્રકાશિત જંત્રી ઉપલબ્ધ નથી --'
                                                : '-- જિલ્લો પસંદ કરો (Select District) --'}
                                    </option>
                                    {districts.map(d => (
                                        <option key={d.id} value={d.id}>
                                            {d.name_gu} ({d.name_en})
                                        </option>
                                    ))}
                                </select>
                                <span className="absolute right-3.5 top-3 pointer-events-none text-slate-400 text-xs">▼</span>
                            </div>
                        </div>

                        {/* Taluka (RURAL) OR Nagarpalika / Corporation (URBAN) Dropdown */}
                        {selectedAreaType === 'RURAL' ? (
                            <div className="space-y-1.5">
                                <label htmlFor="jantri-taluka-select" className="text-xs font-bold text-slate-700 flex items-center gap-1">
                                    <span>તાલુકો પસંદ કરો (Taluka)</span>
                                    <span className="text-rose-500">*</span>
                                </label>
                                <div className="relative">
                                    <select
                                        id="jantri-taluka-select"
                                        data-testid="taluka-select"
                                        value={selectedTalukaId}
                                        onChange={(e) => handleTalukaChange(e.target.value)}
                                        disabled={!selectedDistrictId || isLoadingTalukas}
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm font-bold text-slate-800 focus:bg-white focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition cursor-pointer appearance-none disabled:opacity-50 disabled:cursor-not-allowed"
                                    >
                                        <option value="">
                                            {isLoadingTalukas
                                                ? 'તાલુકા લોડ થઈ રહ્યા છે...'
                                                : (!selectedDistrictId
                                                    ? '-- પ્રથમ જિલ્લો પસંદ કરો --'
                                                    : '-- તાલુકો પસંદ કરો (Select Taluka) --')}
                                        </option>
                                        {talukas.map(t => (
                                            <option key={t.id} value={t.id}>
                                                {t.name_gu} ({t.name_en})
                                            </option>
                                        ))}
                                    </select>
                                    <span className="absolute right-3.5 top-3 pointer-events-none text-slate-400 text-xs">▼</span>
                                </div>
                            </div>
                        ) : (
                            <div className="space-y-1.5">
                                <label htmlFor="jantri-local-body-select" className="text-xs font-bold text-slate-700 flex items-center gap-1">
                                    <span>
                                        {selectedAreaType === 'CORPORATION'
                                            ? 'સત્તામંડળ / મહાનગરપાલિકા (Corporation / Authority)'
                                            : 'નગરપાલિકા પસંદ કરો (Nagarpalika)'}
                                    </span>
                                    <span className="text-rose-500">*</span>
                                </label>
                                <div className="relative">
                                    <select
                                        id="jantri-local-body-select"
                                        data-testid="local-body-select"
                                        value={selectedLocalBody}
                                        onChange={(e) => handleLocalBodyChange(e.target.value)}
                                        disabled={!selectedDistrictId || isLoadingLocalBodies}
                                        className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm font-bold text-slate-800 focus:bg-white focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition cursor-pointer appearance-none disabled:opacity-50 disabled:cursor-not-allowed"
                                    >
                                        <option value="">
                                            {isLoadingLocalBodies
                                                ? 'લોડ થઈ રહ્યું છે...'
                                                : (!selectedDistrictId
                                                    ? '-- પ્રથમ જિલ્લો પસંદ કરો --'
                                                    : (selectedAreaType === 'CORPORATION' ? '-- સત્તામંડળ પસંદ કરો --' : '-- નગરપાલિકા પસંદ કરો --'))}
                                        </option>
                                        {localBodies.map(lb => (
                                            <option key={lb.local_body} value={lb.local_body}>
                                                {lb.local_body}
                                            </option>
                                        ))}
                                    </select>
                                    <span className="absolute right-3.5 top-3 pointer-events-none text-slate-400 text-xs">▼</span>
                                </div>
                            </div>
                        )}

                        {/* Village (RURAL) OR Area / Ward / TP Scheme (URBAN) Dropdown with Search */}
                        <div className="space-y-1.5">
                            <label htmlFor="jantri-village-select" className="text-xs font-bold text-slate-700 flex items-center gap-1">
                                <span>
                                    {selectedAreaType === 'CORPORATION'
                                        ? 'વિસ્તાર / TP સ્કીમ (TP Scheme / Area)'
                                        : selectedAreaType === 'NAGARPALIKA'
                                            ? 'વિસ્તાર / વોર્ડ પસંદ કરો (Area / Ward)'
                                            : 'ગામ / વિસ્તાર પસંદ કરો (Village / Area)'}
                                </span>
                                <span className="text-rose-500">*</span>
                            </label>
                            <div className="space-y-2">
                                <div className="relative">
                                    {selectedAreaType === 'RURAL' ? (
                                        <select
                                            id="jantri-village-select"
                                            data-testid="village-select"
                                            value={selectedVillageId}
                                            onChange={(e) => setSelectedVillageId(e.target.value)}
                                            disabled={!selectedTalukaId || isLoadingVillages || (selectedDistrict && !selectedDistrict.has_published_data)}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm font-bold text-slate-800 focus:bg-white focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition cursor-pointer appearance-none disabled:opacity-50 disabled:cursor-not-allowed"
                                        >
                                            <option value="">
                                                {isLoadingVillages ? 'ગામો લોડ થઈ રહ્યા છે...' : (!selectedTalukaId ? '-- પ્રથમ તાલુકો પસંદ કરો --' : '-- ગામ પસંદ કરો --')}
                                            </option>
                                            {filteredVillages.map(v => (
                                                <option key={v.id} value={v.id}>
                                                    {v.name_gu} {v.name_en && v.name_en !== v.name_gu ? `(${v.name_en})` : ''} ✓
                                                </option>
                                            ))}
                                        </select>
                                    ) : (
                                        <select
                                            id="jantri-village-select"
                                            data-testid="area-select"
                                            value={selectedMappingId}
                                            onChange={(e) => setSelectedMappingId(e.target.value)}
                                            disabled={!selectedLocalBody || isLoadingVillages || (selectedDistrict && !selectedDistrict.has_published_data)}
                                            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm font-bold text-slate-800 focus:bg-white focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition cursor-pointer appearance-none disabled:opacity-50 disabled:cursor-not-allowed"
                                        >
                                            <option value="">
                                                {isLoadingVillages
                                                    ? 'વિસ્તાર / TP સ્કીમ લોડ થઈ રહ્યા છે...'
                                                    : (!selectedLocalBody
                                                        ? (selectedAreaType === 'CORPORATION' ? '-- પ્રથમ સત્તામંડળ પસંદ કરો --' : '-- પ્રથમ નગરપાલિકા પસંદ કરો --')
                                                        : '-- વિસ્તાર / TP સ્કીમ પસંદ કરો --')}
                                            </option>
                                            {filteredVillages.map(v => (
                                                <option key={v.mapping_id} value={v.mapping_id}>
                                                    {v.name_gu} {v.name_en && v.name_en !== v.name_gu ? `(${v.name_en})` : ''} ✓
                                                </option>
                                            ))}
                                        </select>
                                    )}
                                    <span className="absolute right-3.5 top-3 pointer-events-none text-slate-400 text-xs">▼</span>
                                </div>

                                {activeAreaItems.length > 5 && (
                                    <div className="relative">
                                        <input
                                            type="text"
                                            value={villageSearch}
                                            onChange={(e) => setVillageSearch(e.target.value)}
                                            placeholder="ગામ અથવા TP સ્કીમ શોધો... (દા.ત. અઢેલાઈ, 21)"
                                            className="w-full bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-xs text-slate-700 placeholder-slate-400 focus:outline-none focus:border-blue-500"
                                        />
                                        {villageSearch && (
                                            <button
                                                type="button"
                                                onClick={() => setVillageSearch('')}
                                                className="absolute right-2 top-1.5 text-slate-400 hover:text-slate-600 text-xs"
                                            >
                                                ✕
                                            </button>
                                        )}
                                    </div>
                                )}
                            </div>
                        </div>
                    </div>

                    {/* Step 5: Urban Rate Category Selector (Nagarpalika / Corporation) */}
                    {selectedAreaType !== 'RURAL' && (
                    <div className="pt-2 border-t border-slate-100">
                        <label className="text-xs font-bold text-slate-700 block mb-2.5">
                            જંત્રીનો પ્રકાર (Jantri Rate Category):
                        </label>

                                        {selectedAreaType === 'NAGARPALIKA' && (() => {
                                            const combInfo = categories.find(c => c.code === 'COMBINED');
                                            const npNaInfo = categories.find(c => c.code === 'NON_AGRICULTURE');
                                            const combDisabled = Boolean(selectedDistrictId && (!isDistrictAvailable || (combInfo && !combInfo.is_available)));
                                            return (
                                                <div className="grid grid-cols-1 gap-3">
                                                    <button
                                                        type="button"
                                                        disabled={combDisabled}
                                                        onClick={() => setSelectedCategoryCode('COMBINED')}
                                                        className={`flex items-center justify-between gap-3 p-3.5 rounded-2xl border text-left transition-all ${combDisabled
                                                                ? 'bg-slate-50 border-slate-200 opacity-65 cursor-not-allowed'
                                                                : 'bg-blue-50/90 border-blue-600 ring-2 ring-blue-600/20 shadow-xs cursor-pointer'
                                                            }`}
                                                    >
                                                        <div className="flex items-center gap-3">
                                                            <span className="text-2xl">🏘️</span>
                                                            <div>
                                                                <div className="text-xs sm:text-sm font-black text-blue-950">
                                                                    સંયુક્ત નગરપાલિકા જંત્રી (Combined Jantri)
                                                                </div>
                                                                <div className="text-[11px] text-slate-500">
                                                                    એક જ સંયુક્ત દસ્તાવેજમાં નગરપાલિકાના ખેતી, બિનખેતી, રહેણાંક, વાણિજ્યિક તથા ઔદ્યોગિક દરોની કોલમ ઉપલબ્ધ છે
                                                                </div>
                                                            </div>
                                                        </div>
                                                        {selectedDistrictId && combInfo && (
                                                                <span className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-black ${isDistrictAvailable && combInfo.is_available ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-600'}`}>
                                                                    {isDistrictAvailable && combInfo.is_available ? '✓ ઉપલબ્ધ' : 'હાલ ઉપલબ્ધ નથી'}
                                                                </span>
                                        )}
                                                            </button>
                                    {npNaInfo && npNaInfo.is_available && (
                                                            <button
                                                                type="button"
                                                                onClick={() => setSelectedCategoryCode('NON_AGRICULTURE')}
                                                                className={`flex items-center justify-between gap-3 p-3.5 rounded-2xl border text-left transition-all cursor-pointer ${selectedCategoryCode === 'NON_AGRICULTURE'
                                                                        ? 'bg-blue-50/90 border-blue-600 ring-2 ring-blue-600/20 shadow-xs'
                                                                        : 'bg-white border-slate-200 hover:border-slate-300'
                                                                    }`}
                                                            >
                                                                <div className="flex items-center gap-3">
                                                                    <span className="text-2xl">🏢</span>
                                                                    <div>
                                                                        <div className="text-xs sm:text-sm font-black text-blue-950">
                                                                            નગરપાલિકા બિનખેતી જંત્રી (Nagarpalika Non-Agriculture)
                                                                        </div>
                                                                        <div className="text-[11px] text-slate-500">
                                                                            નગરપાલિકા વિસ્તાર માટે અલગ સત્તાવાર બિનખેતી જંત્રી દસ્તાવેજ
                                                                        </div>
                                                                    </div>
                                                                </div>
                                                                <span className="shrink-0 px-2 py-0.5 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-800">
                                                                    ✓ ઉપલબ્ધ
                                                                </span>
                                                            </button>
                                                        )}
                                                </div>
                                            );
                                        })()}

                                        {selectedAreaType === 'CORPORATION' && (() => {
                                            const corpInfo = categories.find(c => c.code === 'URBAN_RATES');
                                            const corpDisabled = Boolean(selectedDistrictId && (!isDistrictAvailable || (corpInfo && !corpInfo.is_available)));
                                            return (
                                                <div className="grid grid-cols-1 gap-3">
                                                    <button
                                                        type="button"
                                                        disabled={corpDisabled}
                                                        onClick={() => setSelectedCategoryCode('URBAN_RATES')}
                                                        className={`flex items-center justify-between gap-3 p-3.5 rounded-2xl border text-left transition-all ${corpDisabled
                                                                ? 'bg-slate-50 border-slate-200 opacity-65 cursor-not-allowed'
                                                                : 'bg-blue-50/90 border-blue-600 ring-2 ring-blue-600/20 shadow-xs cursor-pointer'
                                                            }`}
                                                    >
                                                        <div className="flex items-center gap-3">
                                                            <span className="text-2xl">🏙️</span>
                                                            <div>
                                                                <div className="text-xs sm:text-sm font-black text-blue-950">
                                                                    શહેરી વાર્ષિક મૂલ્યાંકન દર પત્રક (Urban Corporation Rates)
                                                                </div>
                                                                <div className="text-[11px] text-slate-500">
                                                                    રહેણાંક, ઓફિસ, દુકાન/વાણિજ્યિક, ઔદ્યોગિક અને ખુલ્લા પ્લોટના ચોરસ મીટર દીઠ સત્તાવાર દરો
                                                                </div>
                                                            </div>
                                                        </div>
                                                        {selectedDistrictId && corpInfo && (
                                                                <span className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-black ${isDistrictAvailable && corpInfo.is_available ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-600'}`}>
                                                                    {isDistrictAvailable && corpInfo.is_available ? '✓ ઉપલબ્ધ' : 'હાલ ઉપલબ્ધ નથી'}
                                                                </span>
                                        )}
                                                            </button>
                                </div>
                                            );
                                        })()}
                                </div>
                    )}
                </div>

                    {/* 4. PDF Viewer and Results Section */}
                    {isLookingUp && (
                        <div className="bg-white rounded-[28px] border border-slate-200 p-12 text-center space-y-3 animate-pulse">
                            <div className="w-10 h-10 border-4 border-blue-900 border-t-transparent rounded-full animate-spin mx-auto"></div>
                            <p className="text-xs font-bold text-slate-600">જંત્રી દસ્તાવેજ લોડ થઈ રહ્યો છે...</p>
                        </div>
                    )}

                    {errorMsg && (
                        <div className="bg-rose-50 border border-rose-200 rounded-2xl p-4 text-xs font-bold text-rose-700 flex items-center gap-2">
                            <span>⚠️</span>
                            <span>{errorMsg}</span>
                        </div>
                    )}

                    {lookupResult && lookupResult.found && (
                        <div className="bg-white rounded-[28px] border border-slate-200 shadow-sm overflow-hidden space-y-4">
                            {/* Result Metadata Banner */}
                            <div className="bg-slate-900 text-white p-5 sm:p-6 flex flex-wrap gap-4 items-center justify-between">
                                <div className="space-y-1">
                                    <div className="flex flex-wrap items-center gap-2">
                                        <span className="text-xs text-amber-300 font-bold uppercase tracking-wider flex items-center gap-1.5">
                                            <span>✅</span>
                                            <span>સત્તાવાર જંત્રી દસ્તાવેજ ઉપલબ્ધ</span>
                                        </span>
                                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${lookupResult.area_type === 'CORPORATION' ? 'bg-purple-900 text-purple-200 border border-purple-700' :
                                                lookupResult.area_type === 'NAGARPALIKA' ? 'bg-amber-900 text-amber-200 border border-amber-700' :
                                                    'bg-blue-900 text-blue-200 border border-blue-700'
                                            }`}>
                                            {lookupResult.area_type || 'RURAL'}
                                        </span>
                                        {lookupResult.local_body && (
                                            <span className="bg-slate-800 text-slate-300 px-2 py-0.5 rounded-full text-[10px] font-bold border border-slate-700">
                                                🏢 {lookupResult.local_body}
                                            </span>
                                        )}
                                    </div>

                                    <div className="text-base sm:text-lg font-black text-white">
                                        {lookupResult.tp_scheme && (
                                            <div className="text-amber-300 font-black text-sm mb-0.5">
                                                🏛️ TP સ્કીમ: {lookupResult.tp_scheme}
                                            </div>
                                        )}
                                        સ્થળ: {lookupResult.village_name_gu} • {lookupResult.area_type === 'RURAL' || !lookupResult.local_body ? `તાલુકો: ${lookupResult.taluka_name_gu}` : `સંસ્થા: ${lookupResult.local_body}`} • જિલ્લો: {lookupResult.district_name_gu}
                                    </div>
                                    <div className="text-xs text-slate-300">
                                        પ્રકાર: {lookupResult.category_name_gu} • પાના: {lookupResult.pdf_start_page} થી {lookupResult.pdf_end_page} (કુલ {lookupResult.total_village_pages} પાના)
                                        {lookupResult.printed_page_number && ` • છાપેલ પાના નં: ${lookupResult.printed_page_number}`}
                                        {lookupResult.fp_number && ` • FP: ${lookupResult.fp_number}`}
                                        {lookupResult.survey_numbers && ` • સર્વે નં.: ${lookupResult.survey_numbers}`}
                                    </div>
                                    {lookupResult.file_name && (
                                        <div className="text-[11px] text-slate-400 font-mono">
                                            📄 દસ્તાવેજ #{lookupResult.document_id}: {lookupResult.file_name} ({lookupResult.document_total_pages} પાના)
                                        </div>
                                    )}
                                </div>

                                {/* Viewer Controls */}
                                <div className="flex flex-wrap items-center gap-2">
                                    <div className="flex items-center bg-slate-800 rounded-xl border border-slate-700 p-1">
                                        <button
                                            type="button"
                                            onClick={handleZoomOut}
                                            title="Zoom Out"
                                            className="px-2.5 py-1 text-slate-300 hover:text-white text-xs font-bold transition"
                                        >
                                            -
                                        </button>
                                        <span className="px-2 text-xs font-black text-amber-300 min-w-[45px] text-center">
                                            {zoomLevel}%
                                        </span>
                                        <button
                                            type="button"
                                            onClick={handleZoomIn}
                                            title="Zoom In"
                                            className="px-2.5 py-1 text-slate-300 hover:text-white text-xs font-bold transition"
                                        >
                                            +
                                        </button>
                                        <button
                                            type="button"
                                            onClick={handleResetZoom}
                                            title="Reset Zoom"
                                            className="px-2 py-1 text-slate-400 hover:text-slate-200 text-[10px] font-bold border-l border-slate-700"
                                        >
                                            ૧૦૦%
                                        </button>
                                    </div>

                                    <a
                                        href={lookupResult.pdf_slice_url}
                                        download={`Jantri_${lookupResult.village_name_gu}_${lookupResult.category_code}.pdf`}
                                        className="flex items-center gap-1 bg-amber-500 hover:bg-amber-400 text-slate-950 font-black text-xs px-3.5 py-2 rounded-xl transition shadow-xs"
                                    >
                                        <span>⬇️</span>
                                        <span>ડાઉનલોડ PDF</span>
                                    </a>

                                    <button
                                        type="button"
                                        onClick={handlePrint}
                                        className="flex items-center gap-1 bg-slate-800 hover:bg-slate-700 text-white font-bold text-xs px-3.5 py-2 rounded-xl border border-slate-700 transition"
                                    >
                                        <span>🖨️</span>
                                        <span>પ્રિન્ટ</span>
                                    </button>

                                    <a
                                        href={lookupResult.pdf_slice_url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="flex items-center gap-1 bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white font-bold text-xs px-2.5 py-2 rounded-xl border border-slate-700 transition"
                                        title="Open in new window"
                                    >
                                        <span>↗️</span>
                                    </a>
                                </div>
                            </div>

                            {/* Interactive Rates Breakdown Card if rate_details exists */}
                            {lookupResult.rate_details && Object.keys(lookupResult.rate_details).length > 0 && (
                                <div className="mx-4 sm:mx-6 p-4 bg-amber-50/70 border border-amber-200 rounded-2xl space-y-2">
                                    <div className="flex items-center justify-between">
                                        <h4 className="text-xs font-black text-amber-950 flex items-center gap-1.5">
                                            <span>📊</span>
                                            <span>વાર્ષિક મૂલ્યાંકન સત્તાવાર દર પત્રક (Official Rate Details per Sq. Meter)</span>
                                        </h4>
                                        <span className="text-[10px] font-bold text-amber-800 bg-amber-100 px-2 py-0.5 rounded-full">
                                            ચોરસ મીટર દીઠ ભાવ (₹/Sq.m)
                                        </span>
                                    </div>
                                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 pt-1">
                                        {Object.entries(lookupResult.rate_details).map(([rateKey, rateVal]) => (
                                            <div key={rateKey} className="bg-white p-2.5 rounded-xl border border-amber-100 shadow-2xs">
                                                <div className="text-[10px] font-bold text-slate-500 uppercase tracking-tight">
                                                    {rateKey === 'residential' ? '🏠 રહેણાંક' :
                                                        rateKey === 'office' ? '🏢 ઓફિસ' :
                                                            rateKey === 'commercial' ? '🏪 દુકાન/વાણિજ્યિક' :
                                                                rateKey === 'industrial' ? '🏭 ઔદ્યોગિક' :
                                                                    rateKey === 'open_plot' ? '🟩 ખુલ્લો પ્લોટ' : rateKey}
                                                </div>
                                                <div className="text-base font-black text-slate-900 mt-0.5">
                                                    ₹{rateVal.toLocaleString('en-IN')}
                                                </div>
                                                <div className="text-[9px] text-slate-400">દર પ્રતિ ચો.મી.</div>
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            )}

                            {/* Embedded PDF Viewer Iframe */}
                            <div className="p-4 sm:p-6 bg-slate-100 flex justify-center">
                                <div
                                    className="w-full bg-white rounded-2xl shadow-md border border-slate-200 overflow-hidden transition-all duration-200"
                                    style={{ transform: zoomLevel !== 100 ? `scale(${zoomLevel / 100})` : 'none', transformOrigin: 'top center' }}
                                >
                                    <iframe
                                        ref={iframeRef}
                                        src={`${lookupResult.pdf_slice_url}#toolbar=0&navpanes=0`}
                                        title={`Jantri ${lookupResult.village_name_gu}`}
                                        className="w-full h-[650px] sm:h-[800px] border-0"
                                    />
                                </div>
                            </div>
                        </div>
                    )}

                    {lookupResult && !lookupResult.found && (
                        <div className="bg-white rounded-[28px] border border-slate-200 p-8 sm:p-12 text-center space-y-4 shadow-xs">
                            <div className="text-4xl">📄</div>
                            <h3 className="text-base sm:text-lg font-black text-slate-800">
                                આ ગામ / વિસ્તાર માટે જંત્રી પીડીએફ હાલ ઉપલબ્ધ નથી
                            </h3>
                            <p className="text-xs sm:text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
                                પસંદ કરેલ ગામ માટે જંત્રી દર ડિજિટાઈઝેશન અથવા મંજૂરી પ્રક્રિયા હેઠળ છે. દસ્તાવેજ અપલોડ થઈ સમીક્ષા પૂર્ણ થતાં જ અહીં સીધો ઉપલબ્ધ થશે.
                            </p>
                            <div className="pt-2">
                                <a
                                    href="https://wa.me/917861029433?text=%E0%AA%A8%E0%AA%AE%E0%AA%B8%E0%AB%8D%E0%AA%A4%E0%AB%87%20DraftSetu%20%E0%AA%B8%E0%AA%AA%E0%AB%8B%E0%AA%B0%E0%AB%8D%E0%AA%9F%2C%20%E0%AA%AE%E0%AA%A8%E0%AB%87%20%E0%AA%9C%E0%AA%82%E0%AA%A4%E0%AB%8D%E0%AA%B0%E0%AB%80%20%E0%AA%A6%E0%AA%B0%20%E0%AA%85%E0%AA%82%E0%AA%97%E0%AB%87%20%E0%AA%B8%E0%AA%B9%E0%AA%BE%E0%AA%AF%20%E0%AA%9C%E0%AB%8B%E0%AA%88%E0%AA%8F%20%E0%AA%9B%E0%AB%87."
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs px-4 py-2.5 rounded-xl transition shadow-xs"
                                >
                                    <span>💬</span>
                                    <span>સપોર્ટ ટીમનો સંપર્ક કરો (Contact Support)</span>
                                </a>
                            </div>
                        </div>
                    )}

                    {!lookupResult && !isLookingUp && (
                            <div className="bg-blue-50/60 border border-blue-200/70 rounded-2xl p-6 text-center text-xs text-blue-900 font-bold space-y-1">
                                <div>👆 કૃપા કરીને ઉપર આપેલ યાદીમાંથી જિલ્લો, વિસ્તારનો પ્રકાર, તાલુકો અને ગામ/વિસ્તાર પસંદ કરો.</div>
                                <div className="text-[11px] text-blue-700/80 font-normal">
                                    પસંદગી પૂર્ણ થતાં જ સત્તાવાર જંત્રી પીડીએફ પેજ અને સત્તાવાર દર પત્રક સ્ક્રીન પર દેખાશે.
                                </div>
                            </div>
                    )}

                        </div>

            {/* Copy Toast */}
                    {copyToast && (
                        <div className="fixed bottom-6 right-6 z-50 bg-slate-900 text-white px-5 py-3 rounded-2xl shadow-xl flex items-center gap-2 text-xs font-bold border border-slate-700 animate-fade-in">
                            <span>📋</span>
                            <span>લિંક કૉપિ થઈ ગઈ છે!</span>
                        </div>
                    )}

                    <Footer onNavigate={onNavigate} />
                </div>
                );
};

                export default JantriCustomerView;