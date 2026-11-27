import React, { useState, useEffect, useMemo, useRef, Suspense } from 'react';
import GovHeader from './src/components/GovHeader.jsx';
import UserMenu from './src/components/UserMenu.jsx';
import AuthModal from './src/components/AuthModal.jsx';
import HomePage from './src/pages/HomePage.jsx';
import StaticPageView from './src/pages/StaticPageView.jsx';
import PrivacyPolicyPage from './src/pages/PrivacyPolicyPage.jsx';
import TermsOfServicePage from './src/pages/TermsOfServicePage.jsx';
import TemplateLandingPage from './src/pages/TemplateLandingPage.jsx';
import JantriCustomerView from './src/pages/JantriCustomerView.jsx';
import { trackPageView, trackEvent } from './src/utils/analytics.js';
import { getTemplateSlug, findTemplateBySlug } from './src/utils/slugUtils.js';

// ─── Global API Configuration and Helpers ───

const getErrorMessage = async (res) => {
    try {
        const data = await res.json();
        return data.detail || `Server error (${res.status})`;
    } catch {
        return `Server error (${res.status}) - Could not parse JSON response.`;
    }
};

// Clean public static pages for SEO & clean routing
export const CLEAN_STATIC_PAGES = ['non-agricultural', 'user-guide', 'faqs', 'heirship', 'relinquishment', 'contact', 'jantri'];

// --- Main App Component ---

const DEFAULT_INITIAL_DATA = {
    village: 'કોઠ',
    amount: '4500000',
    amount_in_words: '',
    survey_no: '૪૪૪',
    area: '૧-૫૦-૩૬',
    buyer_name: 'ઘનશ્યામસિંહ ભૂરુભા પરમાર',
    buyer_address: 'દાયમાં ફળી, ગાંગડ તા.બાવળા જી.અમદાવાદ-૩૮૨૨૪૦',
    buyer_pan: 'FFFP8792M',
    seller_name: 'વિઠ્ઠલ ભાઈ રામજીભાઈ સોલંકી',
    seller_address: 'વણકર વાસ, કોઠ, તા.ધોળકા-૩૮૨૨૪૦',
    seller_pan: 'XXXXX'
};

const getTemplateEmptyState = (template, useDefaultInitial = false) => {
    if (!template) return {};
    const vars = template.variables || template.fieldOrder || [];
    const fieldsConfig = template.fields || {};
    const emptyState = {};

    const fillValue = (v) => {
        if (useDefaultInitial && v in DEFAULT_INITIAL_DATA) {
            return DEFAULT_INITIAL_DATA[v];
        }
        const fieldCfg = fieldsConfig[v] || {};
        if (fieldCfg.default !== undefined && fieldCfg.default !== null && fieldCfg.default !== '') {
            return fieldCfg.default;
        }
        if (Array.isArray(fieldCfg.options) && fieldCfg.options.length > 0) {
            const first = fieldCfg.options[0];
            return typeof first === 'object' && first !== null ? (first.value ?? first.label ?? '') : first;
        }
        return fieldCfg.default !== undefined ? fieldCfg.default : '';
    };

    if (typeof vars === 'object' && !Array.isArray(vars)) {
        if (vars.groups) {
            Object.keys(vars.groups).forEach(groupName => {
                emptyState[groupName] = [];
            });
        }
        if (vars.single_variables) {
            vars.single_variables.forEach(v => {
                emptyState[v] = fillValue(v);
            });
        }
    } else if (Array.isArray(vars)) {
        vars.forEach(v => {
            if (v.startsWith('#')) {
                emptyState[v.slice(1)] = [];
            } else if (!v.startsWith('/')) {
                emptyState[v] = fillValue(v);
            }
        });
    }

    return emptyState;
};

const LazyFallback = () => (
    <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center z-[200]">
        <div className="bg-white px-6 py-4 rounded-2xl shadow-xl flex items-center gap-3 border border-slate-100 animate-pulse">
            <span className="inline-block animate-spin text-lg">⏳</span>
            <span className="text-sm font-bold text-slate-700 font-gujarati">લોડ થઈ રહ્યું છે...</span>
        </div>
    </div>
);

const EditorSkeletonFallback = () => (
    <div className="flex flex-col lg:flex-row flex-1 h-full min-h-0 overflow-hidden bg-slate-100">
        <div className="w-full lg:w-[440px] xl:w-[480px] flex-shrink-0 flex-1 lg:flex-none lg:h-full bg-white shadow-xl z-20 overflow-y-auto custom-scrollbar flex flex-col lg:border-r border-slate-200 p-4 sm:p-6 space-y-5 animate-pulse">
            <div className="h-7 bg-slate-200 rounded-lg w-2/3"></div>
            <div className="h-4 bg-slate-100 rounded w-1/2"></div>
            <div className="space-y-3 pt-4">
                <div className="h-10 bg-slate-100 rounded-xl"></div>
                <div className="h-10 bg-slate-100 rounded-xl"></div>
                <div className="h-10 bg-slate-100 rounded-xl"></div>
                <div className="h-10 bg-slate-100 rounded-xl"></div>
            </div>
        </div>
        <div className="hidden lg:block flex-1 h-full overflow-hidden p-6 space-y-4 animate-pulse">
            <div className="h-14 bg-white rounded-2xl border border-slate-200 shadow-xs"></div>
            <div className="h-32 bg-white rounded-2xl border border-slate-200 shadow-xs"></div>
            <div className="h-96 bg-white rounded-2xl border border-slate-200 shadow-xs"></div>
        </div>
    </div>
);

const LazyAdminPanel = React.lazy(() => import('./src/components/AdminPanel.jsx'));
const LazyWalletDashboard = React.lazy(() => import('./src/components/WalletDashboard.jsx'));
const LazyTemplateEditorModal = React.lazy(() => import('./src/components/TemplateEditorModal.jsx'));
const LazyMyDocumentsModal = React.lazy(() => import('./src/components/MyDocumentsModal.jsx'));
const LazyDocumentServicesPanel = React.lazy(() => import('./src/components/DocumentServicesPanel.jsx'));
const LazyDocumentServicesPage = React.lazy(() => import('./src/pages/DocumentServicesPage.jsx'));
const LazyFormPanel = React.lazy(() => import('./src/components/FormPanel.jsx'));
const LazyDocumentPreview = React.lazy(() => import('./src/components/DocumentPreview.jsx'));
const LazyUserProfileModal = React.lazy(() => import('./src/components/UserProfileModal.jsx'));
import { CustomDialogContainer, showConfirmDialog, showAlertDialog } from './src/components/CustomDialog.jsx';

const App = () => {
    const isInitialLoadRef = useRef(true);
    const skipRecoveryRef = useRef(false);
    const viewHistoryRef = useRef([]);
    const [isDownloading, setIsDownloading] = useState(false);
    const [isFinalizing, setIsFinalizing] = useState(false);
    const [currentView, setCurrentView] = useState(() => {
        try {
            const path = window.location.pathname.toLowerCase().replace(/\/+$/, '') || '/';
            if (path === '/privacy-policy') return 'privacy-policy';
            if (path === '/terms-of-service') return 'terms-of-service';
            if (path === '/document-services' || path === '/documents-services') return 'document-services';
            if (path === '/jantri') return 'jantri';
            if (CLEAN_STATIC_PAGES.includes(path.slice(1))) return 'page';
            if (path.startsWith('/templates/')) {
                const slug = path.slice(11).trim().replace(/\/+$/, '');
                if (slug) return 'template-landing';
            }
            if (path.startsWith('/page:')) {
                const slug = path.slice(6).trim();
                if (slug) return 'page';
            }
            const searchParams = new URLSearchParams(window.location.search);
            if (searchParams.get('view') === 'editor' || searchParams.get('template')) return 'editor';
            if (searchParams.get('view') === 'document-services') return 'document-services';
            const pageParam = searchParams.get('page');
            if (pageParam && pageParam.trim()) return 'page';
            const tplParam = searchParams.get('template_slug');
            if (tplParam && tplParam.trim()) return 'template-landing';

            const storedView = localStorage.getItem('currentView');
            if (storedView === 'editor') {
                return 'editor';
            } else if (storedView) {
                localStorage.removeItem('currentView');
            }
        } catch { }
        return 'home';
    }); // 'home' | 'editor' | 'page' | 'privacy-policy' | 'terms-of-service' | 'template-landing'
    const [editingTemplate, setEditingTemplate] = useState(null); // null = closed, object = being edited
    const [isTemplateEditorOpen, setIsTemplateEditorOpen] = useState(false);
    const [currentPageSlug, setCurrentPageSlug] = useState(() => {
        try {
            const path = window.location.pathname;
            const lowerPath = path.toLowerCase().replace(/\/+$/, '') || '/';
            const pathSlug = lowerPath.slice(1);
            if (CLEAN_STATIC_PAGES.includes(pathSlug)) {
                return pathSlug;
            }
            if (lowerPath.startsWith('/page:')) {
                const slug = path.slice(6).trim();
                if (slug) return slug;
            }
            const searchParams = new URLSearchParams(window.location.search);
            const pageParam = searchParams.get('page');
            if (pageParam && pageParam.trim()) return pageParam.trim();
        } catch { }
        return '';
    });
    const [currentTemplateSlug, setCurrentTemplateSlug] = useState(() => {
        try {
            const path = window.location.pathname;
            if (path.toLowerCase().startsWith('/templates/')) {
                const slug = path.slice(11).trim().replace(/\/+$/, '');
                if (slug) return slug;
            }
            const searchParams = new URLSearchParams(window.location.search);
            const tplParam = searchParams.get('template_slug');
            if (tplParam && tplParam.trim()) return tplParam.trim();
        } catch { }
        return '';
    });
    const [templates, setTemplates] = useState([]);
    const [activeTemplateId, setActiveTemplateId] = useState(() => {
        try {
            const searchParams = new URLSearchParams(window.location.search);
            return searchParams.get('template') || localStorage.getItem('activeTemplateId') || '';
        } catch { }
        return '';
    });
    const [role, setRole] = useState(() => localStorage.getItem('appRole') || 'user');
    const [isViewingDrafts, setIsViewingDrafts] = useState(false);
    const [authModalContext, setAuthModalContext] = useState(null);
    const [isAuthModalOpen, setIsAuthModalOpen] = useState(() => {
        try {
            const params = new URLSearchParams(window.location.search);
            return !!(params.get('reset_token') || params.get('token'));
        } catch {
            return false;
        }
    });
    window.openAuthModal = (context = null) => {
        setAuthModalContext(context || null);
        setIsAuthModalOpen(true);
    };

    const [isAuthHydrated, setIsAuthHydrated] = useState(false);
    const [currentUser, setCurrentUser] = useState(() => localStorage.getItem('currentUser') || null);
    const [authToken, setAuthToken] = useState(() => localStorage.getItem('authToken') || null);
    const [isAdminUser, setIsAdminUser] = useState(() => localStorage.getItem('isAdminUser') === 'true');
    const user = useMemo(() => {
        if (!currentUser) return null;
        return {
            username: currentUser,
            is_admin: isAdminUser
        };
    }, [currentUser, isAdminUser]);
    const [isAdminPanelOpen, setIsAdminPanelOpen] = useState(() => localStorage.getItem('isAdminPanelOpen') === 'true');
    const [adminPanelTab, setAdminPanelTab] = useState(() => localStorage.getItem('adminPanelTab') || 'templates');
    const [userCredits, setUserCredits] = useState(null);
    const [isViewingWallet, setIsViewingWallet] = useState(false);
    const [isUserProfileOpen, setIsUserProfileOpen] = useState(false);
    const [menuOpen, setMenuOpen] = useState(true);
    const [menuItems, setMenuItems] = useState([]);
    const [dbTpls, setDbTpls] = useState([]);
    const [isTemplatesLoading, setIsTemplatesLoading] = useState(true);
    const [isPreviewModalOpen, setIsPreviewModalOpen] = useState(false);
    const [templateLoadError, setTemplateLoadError] = useState(null);
    const [isDocServicesPanelOpen, setIsDocServicesPanelOpen] = useState(false);
    const [mobileEditorTab, setMobileEditorTab] = useState('form');

    // ── Resizable Split Layout (38:62 Default, 38% - 60% range on desktop) ──
    const DEFAULT_SPLIT_RATIO = 38;
    const MIN_SPLIT_RATIO = 38;
    const MAX_SPLIT_RATIO = 60;

    const [splitRatio, setSplitRatio] = useState(() => {
        try {
            const saved = localStorage.getItem('draftsetu_editor_split_ratio');
            if (saved !== null) {
                const num = parseFloat(saved);
                if (!isNaN(num) && num >= MIN_SPLIT_RATIO && num <= MAX_SPLIT_RATIO) {
                    return num;
                }
            }
        } catch (_) {}
        return DEFAULT_SPLIT_RATIO;
    });

    const [isDraggingSplit, setIsDraggingSplit] = useState(false);
    const editorContainerRef = useRef(null);

    const [isDesktop, setIsDesktop] = useState(() => {
        if (typeof window !== 'undefined') {
            return window.innerWidth >= 1024;
        }
        return true;
    });

    useEffect(() => {
        const handleResize = () => {
            setIsDesktop(window.innerWidth >= 1024);
        };
        window.addEventListener('resize', handleResize);
        return () => window.removeEventListener('resize', handleResize);
    }, []);

    const handleResetSplit = useCallback(() => {
        setSplitRatio(DEFAULT_SPLIT_RATIO);
        try {
            localStorage.setItem('draftsetu_editor_split_ratio', String(DEFAULT_SPLIT_RATIO));
        } catch (_) {}
    }, []);

    useEffect(() => {
        const handleMouseMove = (e) => {
            if (!isDraggingSplit || !editorContainerRef.current) return;
            const rect = editorContainerRef.current.getBoundingClientRect();
            const clientX = e.touches ? e.touches[0].clientX : e.clientX;
            const offset = clientX - rect.left;
            let newRatio = (offset / rect.width) * 100;
            if (newRatio < MIN_SPLIT_RATIO) newRatio = MIN_SPLIT_RATIO;
            if (newRatio > MAX_SPLIT_RATIO) newRatio = MAX_SPLIT_RATIO;
            newRatio = Math.round(newRatio * 10) / 10;
            setSplitRatio(newRatio);
        };

        const handleMouseUp = () => {
            if (!isDraggingSplit) return;
            setIsDraggingSplit(false);
            document.body.style.cursor = '';
            document.body.style.userSelect = '';
            try {
                localStorage.setItem('draftsetu_editor_split_ratio', String(splitRatio));
            } catch (_) {}
        };

        if (isDraggingSplit) {
            document.body.style.cursor = 'col-resize';
            document.body.style.userSelect = 'none';
            window.addEventListener('mousemove', handleMouseMove);
            window.addEventListener('mouseup', handleMouseUp);
            window.addEventListener('touchmove', handleMouseMove, { passive: false });
            window.addEventListener('touchend', handleMouseUp);
        }

        return () => {
            window.removeEventListener('mousemove', handleMouseMove);
            window.removeEventListener('mouseup', handleMouseUp);
            window.removeEventListener('touchmove', handleMouseMove);
            window.removeEventListener('touchend', handleMouseUp);
        };
    }, [isDraggingSplit, splitRatio]);

    const handleDividerKeyDown = (e) => {
        if (e.key === 'ArrowLeft') {
            e.preventDefault();
            setSplitRatio(prev => {
                const next = Math.max(MIN_SPLIT_RATIO, Math.round((prev - 1) * 10) / 10);
                try { localStorage.setItem('draftsetu_editor_split_ratio', String(next)); } catch (_) {}
                return next;
            });
        } else if (e.key === 'ArrowRight') {
            e.preventDefault();
            setSplitRatio(prev => {
                const next = Math.min(MAX_SPLIT_RATIO, Math.round((prev + 1) * 10) / 10);
                try { localStorage.setItem('draftsetu_editor_split_ratio', String(next)); } catch (_) {}
                return next;
            });
        } else if (e.key === 'Home') {
            e.preventDefault();
            setSplitRatio(MIN_SPLIT_RATIO);
            try { localStorage.setItem('draftsetu_editor_split_ratio', String(MIN_SPLIT_RATIO)); } catch (_) {}
        } else if (e.key === 'End') {
            e.preventDefault();
            setSplitRatio(MAX_SPLIT_RATIO);
            try { localStorage.setItem('draftsetu_editor_split_ratio', String(MAX_SPLIT_RATIO)); } catch (_) {}
        } else if (e.key === 'Enter' || e.key === ' ' || e.key.toLowerCase() === 'r') {
            e.preventDefault();
            handleResetSplit();
        }
    };

    // Centralized Session Expiry Event Listener
    useEffect(() => {
        const onSessionExpired = () => {
            setCurrentUser(null);
            setAuthToken(null);
            setIsAdminUser(false);
            setRole('user');
            setIsAdminPanelOpen(false);
            setIsViewingWallet(false);
            setIsUserProfileOpen(false);
            setIsViewingDrafts(false);
            setUserCredits(null);
            setIsAuthHydrated(true);
        };

        window.addEventListener('draftsetu:session-expired', onSessionExpired);
        window.openWalletModal = () => setIsViewingWallet(true);
        return () => {
            window.removeEventListener('draftsetu:session-expired', onSessionExpired);
            delete window.openWalletModal;
        };
    }, []);

    // Global Auth Hydration on startup
    useEffect(() => {
        let isMounted = true;
        const hydrateAuth = async () => {
            const token = localStorage.getItem('authToken');
            if (!token) {
                if (isMounted) {
                    setIsAuthHydrated(true);
                }
                return;
            }

            try {
                const res = await window.apiFetch('/api/auth/me', {
                    headers: { 'Authorization': `Bearer ${token}` }
                });
                const userData = await res.json();

                if (userData && isMounted) {
                    const verifiedUsername = userData.username || localStorage.getItem('currentUser');
                    const verifiedIsAdmin = Boolean(userData.is_admin);
                    setCurrentUser(verifiedUsername);
                    setIsAdminUser(verifiedIsAdmin);
                    localStorage.setItem('currentUser', verifiedUsername);
                    localStorage.setItem('isAdminUser', String(verifiedIsAdmin));

                    if (verifiedIsAdmin) {
                        const savedRole = localStorage.getItem('appRole');
                        const targetRole = (savedRole === 'admin' || savedRole === 'user') ? savedRole : 'admin';
                        setRole(targetRole);
                        localStorage.setItem('appRole', targetRole);
                    } else {
                        setRole('user');
                        localStorage.setItem('appRole', 'user');
                    }
                }
            } catch (err) {
                console.warn("Auth hydration verification notice:", err);
                if (err.status === 401 || err.status === 403 || err.isSessionExpired) {
                    if (isMounted) {
                        setCurrentUser(null);
                        setAuthToken(null);
                        setIsAdminUser(false);
                        setRole('user');
                        localStorage.removeItem('currentUser');
                        localStorage.removeItem('authToken');
                        localStorage.removeItem('isAdminUser');
                        localStorage.setItem('appRole', 'user');
                    }
                }
            } finally {
                if (isMounted) {
                    setIsAuthHydrated(true);
                }
            }
        };

        hydrateAuth();
        return () => {
            isMounted = false;
        };
    }, []);

    const isFetchingTemplatesRef = useRef(false);
    const refreshTemplates = async () => {
        if (isDownloading) return;
        if (isFetchingTemplatesRef.current) return;
        isFetchingTemplatesRef.current = true;
        setIsTemplatesLoading(true);
        setTemplateLoadError(null);
        try {
            const res = await window.apiFetch('/api/templates/');
            const rawData = await res.json();
            const data = rawData.map(t => {
                let fields = t.fields;
                if (!fields && t.fields_json) {
                    try { fields = JSON.parse(t.fields_json); } catch (e) { fields = {}; }
                }
                let fieldOrder = t.fieldOrder;
                if (!fieldOrder && t.field_order_json) {
                    try { fieldOrder = JSON.parse(t.field_order_json); } catch (e) { fieldOrder = []; }
                }
                let variables = t.variables || fieldOrder || [];
                return { ...t, fields: fields || {}, fieldOrder: fieldOrder || [], variables };
            });
            setDbTpls(data);
        }
        catch (err) {
            console.error("❌ [App] refreshTemplates failed:", err);
            setDbTpls([]);
            setTemplateLoadError(
                err.message === 'SERVER_OFFLINE'
                    ? 'સર્વર ઓફલાઈન છે. કૃપા કરીને તપાસો કે બેકએન્ડ ચાલુ છે (Server is offline. Please check if the backend is running).'
                    : `ટેમ્પલેટ્સ લોડ કરવામાં અસમર્થ: ${err.message || 'અજ્ઞાત ભૂલ'}`
            );
        } finally {
            setIsTemplatesLoading(false);
            isFetchingTemplatesRef.current = false;
        }
    };

    // Fetch user-facing menu from backend
    const refreshMenu = () => {
        if (isDownloading) return;
        window.apiFetch('/api/menu/')
            .then(r => r.json())
            .then(data => {
                // Ensure "My Documents" is always at the top for easy access
                const myDocsItem = {
                    id: 'internal-my-docs',
                    label: 'મારું દસ્તાવેજ ફોલ્ડર (My Documents)',
                    url: 'documents',
                    icon: '📂',
                    children: []
                };

                // Avoid duplicates if already in DB
                const filteredData = Array.isArray(data) ? data.filter(item => item.url !== 'documents') : [];
                setMenuItems([myDocsItem, ...filteredData]);
            })
            .catch(err => {
                console.error("❌ [App] refreshMenu failed:", err);
                // Even if backend fails, show My Documents
                setMenuItems([{
                    id: 'internal-my-docs',
                    label: 'મારું દસ્તાવેજ ફોલ્ડર (My Documents)',
                    url: 'documents',
                    icon: '📂',
                    children: []
                }]);
            });
    };

    useEffect(() => {
        if (isDownloading) return;
        refreshMenu();
        refreshTemplates();
    }, [isDownloading]);

    useEffect(() => {
        if (typeof window.hideSplashScreen === 'function') {
            window.hideSplashScreen();
        }
    }, []);

    const refreshCredits = async () => {
        if (!currentUser || !authToken) {
            setUserCredits(null);
            return;
        }
        try {
            const res = await window.apiFetch('/api/wallet/balance', {
                headers: { 'Authorization': `Bearer ${authToken}` }
            });
            if (res.ok) {
                const creditData = await res.json();
                setUserCredits(creditData.balance);
            }
        } catch (e) {
            console.error("Failed to refresh credits:", e);
        }
    };

    useEffect(() => {
        refreshCredits();
    }, [currentUser, authToken]);

    // SPA Analytics Page View Tracking & Dynamic Canonical
    useEffect(() => {
        let path = '/';
        if (currentView === 'privacy-policy') path = '/privacy-policy';
        else if (currentView === 'terms-of-service') path = '/terms-of-service';
        else if (currentView === 'document-services') path = '/document-services';
        else if (currentView === 'page' && currentPageSlug) {
            const isClean = CLEAN_STATIC_PAGES.includes(currentPageSlug);
            path = isClean ? `/${currentPageSlug}` : `/page:${currentPageSlug}`;
            if (isClean && typeof window !== 'undefined' && window.location.pathname.toLowerCase().startsWith('/page:')) {
                try {
                    window.history.replaceState({ view: 'page', slug: currentPageSlug }, '', `/${currentPageSlug}`);
                } catch { }
            }
        }
        else if (currentView === 'template-landing' && currentTemplateSlug) path = `/templates/${currentTemplateSlug}`;
        else if (currentView === 'editor') path = activeTemplateId ? `/editor?template=${activeTemplateId}` : '/editor';
        else path = '/';

        trackPageView(path);

        // Ensure homepage canonical is explicitly set when on home view
        if (currentView === 'home') {
            let canonicalLink = document.querySelector('link[rel="canonical"]');
            if (!canonicalLink) {
                canonicalLink = document.createElement('link');
                canonicalLink.setAttribute('rel', 'canonical');
                document.head.appendChild(canonicalLink);
            }
            canonicalLink.setAttribute('href', 'https://draftsetu.in/');
            let robotsMeta = document.querySelector('meta[name="robots"]');
            if (!robotsMeta) {
                robotsMeta = document.createElement('meta');
                robotsMeta.setAttribute('name', 'robots');
                document.head.appendChild(robotsMeta);
            }
            robotsMeta.setAttribute('content', 'index, follow');
        }
    }, [currentView, currentPageSlug, currentTemplateSlug, activeTemplateId]);


    // Flat dictionary for all dynamic data inputs
    const [data, setData] = useState(DEFAULT_INITIAL_DATA);
    const hasUserEditedRef = useRef(false);
    const [hasUserEdited, setHasUserEdited] = useState(false);
    const isDemoDataRef = useRef(false);
    const [isDemoDataLoaded, setIsDemoDataLoaded] = useState(false);

    const markFormDirty = (dirty, isDemo = false) => {
        hasUserEditedRef.current = dirty;
        setHasUserEdited(dirty);
        isDemoDataRef.current = isDemo;
        setIsDemoDataLoaded(isDemo);
    };

    const handleFormSetData = (updaterOrValue, meta = {}) => {
        if (meta && meta.isDemoData) {
            markFormDirty(false, true);
        } else if (!meta || !meta.isSystemSync) {
            markFormDirty(true, false);
        }
        setData(updaterOrValue);
    };

    const persistLocalDraftIfDirty = (tId, draftState, trackId, lockedState) => {
        if (!tId || !window.DraftCacheManager || !draftState || Object.keys(draftState).length === 0) return;
        if (isDemoDataRef.current) return;
        if (!hasUserEditedRef.current && !trackId) return;
        const tpl = allTemplates.find(t => t.id === tId);
        const baseline = tpl ? getTemplateEmptyState(tpl, false) : {};
        if (!trackId && typeof window.DraftCacheManager.isMeaningfulDraft === 'function' && !window.DraftCacheManager.isMeaningfulDraft(draftState, baseline)) {
            return;
        }
        window.DraftCacheManager.save(tId, draftState, trackId, lockedState, currentUser);
    };

    // Stability and Polish States
    const [isSavingDraft, setIsSavingDraft] = useState(false);
    const [draftError, setDraftError] = useState(null);
    const [toast, setToast] = useState(null);

    const showToast = (message, type = 'success') => {
        setToast({ message, type });
        setTimeout(() => setToast(null), 4000);
    };

    let handleTemplateSelect;
    let loadTemplate;

    const [isLocked, setIsLocked] = useState(false);
    const [trackingId, setTrackingId] = useState(null);
    const [currentDocument, setCurrentDocument] = useState(null);
    const saveDebounceRef = useRef(null);

    const normalizeDates = (inputData) => {
        if (!inputData) return inputData;
        const normalized = { ...inputData };
        const toISO = (val) => {
            if (typeof val === 'string') {
                const trimmed = val.trim();
                if (/^\d{2}\/\d{2}\/\d{4}$/.test(trimmed)) {
                    const parts = trimmed.split("/");
                    return `${parts[2]}-${parts[1]}-${parts[0]}`;
                }
            }
            return val;
        };

        Object.keys(normalized).forEach(key => {
            const lowerKey = key.toLowerCase();
            const val = normalized[key];

            if (Array.isArray(val)) {
                normalized[key] = val.map(item => {
                    if (item && typeof item === 'object') {
                        const newItem = { ...item };
                        Object.keys(newItem).forEach(subKey => {
                            const lowerSubKey = subKey.toLowerCase();
                            if (lowerSubKey.includes('date') || lowerSubKey.includes('dob')) {
                                newItem[subKey] = toISO(newItem[subKey]);
                            }
                        });
                        return newItem;
                    }
                    return item;
                });
            } else if (lowerKey.includes('date') || lowerKey.includes('dob')) {
                normalized[key] = toISO(val);
            }
        });
        return normalized;
    };

    const showDocumentLimitDialog = async () => {
        const shouldOpenMyDocs = await showConfirmDialog({
            title: '10-Document Limit Reached',
            message: 'તમારા accountમાં maximum 10 saved documents રાખી શકાય છે.\n\nનવું document save કરવા માટે પહેલા My Documents માંથી કોઈ એક જૂનું document delete કરો.',
            confirmText: 'My Documents',
            cancelText: 'OK',
            type: 'warning',
            icon: '⚠️'
        });
        if (shouldOpenMyDocs) {
            setIsViewingDrafts(true);
        }
    };

    const handleNewDocument = (targetTemplateId = activeTemplateId) => {
        const tId = targetTemplateId || activeTemplateId;
        if (!tId) return;

        // Clear in-memory session & local recovery cache for this template
        if (window.SessionManager) {
            window.SessionManager.clearSession(tId);
        }
        if (window.DraftCacheManager) {
            window.DraftCacheManager.clear(tId, currentUser);
        } else {
            localStorage.removeItem(`temp_draft_${tId}`);
            localStorage.removeItem(`temp_tracking_id_${tId}`);
            localStorage.removeItem(`temp_locked_${tId}`);
        }

        const activeTemplate = allTemplates.find(t => t.id === tId);
        const emptyState = getTemplateEmptyState(activeTemplate, false);

        markFormDirty(false, false);
        setData(emptyState);
        setTrackingId(null);
        setIsLocked(false);
        setDraftError(null);

        if (window.SessionManager) {
            window.SessionManager.saveSession(tId, { data: emptyState, trackingId: null, isLocked: false, isDirty: false });
        }

        showToast("નવા દસ્તાવેજ માટે ફોર્મ તૈયાર છે (Ready for new document)", "info");
    };

    const handleSaveDraft = async () => {
        if (!currentUser) {
            setIsAuthModalOpen(true);
            return;
        }
        if (isSavingDraft) return;
        setIsSavingDraft(true);
        setDraftError(null);
        const targetTemplateId = activeTemplateId;
        try {
            // Frontend limit verification
            if (!trackingId) {
                try {
                    const countRes = await window.apiFetch('/api/documents/');
                    if (countRes.ok) {
                        const docs = await countRes.json();
                        const headerLimit = countRes.headers.get('X-Document-Limit');
                        let effectiveLimit = null;
                        if (headerLimit) {
                            if (headerLimit.toLowerCase() !== 'unlimited' && headerLimit !== 'null' && headerLimit !== 'none') {
                                const parsed = parseInt(headerLimit, 10);
                                if (!isNaN(parsed) && parsed > 0) effectiveLimit = parsed;
                            }
                        } else if (currentUser && typeof currentUser === 'object' && currentUser.document_limit !== undefined) {
                            effectiveLimit = currentUser.document_limit;
                        }
                        if (effectiveLimit !== null && docs.length >= effectiveLimit) {
                            if (activeTemplateId === targetTemplateId) {
                                const limitMsg = `Maximum ${effectiveLimit} saved documents allowed. Please delete old documents before saving new ones.`;
                                setDraftError(limitMsg);
                                showToast(limitMsg, "error");
                                showDocumentLimitDialog();
                            }
                            setIsSavingDraft(false);
                            return;
                        }
                    }
                } catch (e) {
                    console.warn("Could not pre-verify document count", e);
                }
            }

            const path = trackingId ? `/api/documents/${trackingId}` : '/api/documents/draft';
            const method = trackingId ? 'PUT' : 'POST';

            const targetTpl = allTemplates?.find(t => t.id === targetTemplateId || String(t.id) === String(targetTemplateId) || String(t.template_id) === String(targetTemplateId));
            const normalizedData = normalizeDates(data);
            const sanitizedData = window.sanitizeTemplatePayload
                ? window.sanitizeTemplatePayload(normalizedData, targetTpl)
                : normalizedData;
            const response = await window.apiFetch(path, {
                method: method,
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${authToken}`
                },
                body: JSON.stringify({
                    ...sanitizedData,
                    survey_no: sanitizedData.survey_no || '',
                    buyer_name: sanitizedData.buyer_name || '',
                    amount: sanitizedData.amount || '',
                    template_id: targetTemplateId,
                    is_final: false
                })
            });
            const resData = await response.json();
            if (response.ok) {
                if (activeTemplateId !== targetTemplateId) return;

                // Clear any pending debounce saves
                if (saveDebounceRef.current) {
                    clearTimeout(saveDebounceRef.current);
                    saveDebounceRef.current = null;
                }

                const savedTrackingId = resData.tracking_id || trackingId;
                setTrackingId(savedTrackingId);
                setIsLocked(false);
                markFormDirty(false, false);

                // Update session in SessionManager
                if (window.SessionManager) {
                    window.SessionManager.saveSession(targetTemplateId, {
                        data: sanitizedData,
                        trackingId: savedTrackingId,
                        isLocked: false
                    });
                }

                // Update cache in DraftCacheManager
                if (window.DraftCacheManager) {
                    window.DraftCacheManager.save(targetTemplateId, sanitizedData, savedTrackingId, false, currentUser);
                }

                trackEvent('draft_saved', { template_id: targetTemplateId, tracking_id: savedTrackingId });
                showToast("ડ્રાફ્ટ સફળતાપૂર્વક સેવ થયું (Draft saved to My Documents)", "success");
            } else {
                throw new Error(resData.detail || `Server status ${response.status}`);
            }
        } catch (err) {
            if (activeTemplateId !== targetTemplateId) return;
            console.error('❌ [Save Draft Error]', err);
            const msg = err.message === 'SERVER_OFFLINE'
                ? 'સર્વર અક્ષમ છે. કૃપા કરીને તપાસો કે બેકએન્ડ ચાલુ છે (Server unreachable. Check backend connection).'
                : (err.message || 'ડ્રાફ્ટ સેવ કરવામાં નિષ્ફળતા (Failed to save draft).');
            setDraftError(msg);
            showToast("ડ્રાફ્ટ સેવ કરવામાં ભૂલ આવી", "error");
            if (typeof msg === 'string' && msg.toLowerCase().includes('maximum') && msg.toLowerCase().includes('saved documents allowed')) {
                showDocumentLimitDialog();
            }
        } finally {
            if (activeTemplateId === targetTemplateId) {
                setIsSavingDraft(false);
            }
        }
    };

    const handleFinalSubmit = async () => {
        if (!currentUser) {
            setIsAuthModalOpen(true);
            return;
        }
        if (!trackingId) {
            await showAlertDialog({
                title: 'ડ્રાફ્ટ સેવ કરવો જરૂરી છે (Draft Required)',
                message: 'કૃપા કરીને ફાઈનલ લોક કરતાં પહેલાં દસ્તાવેજને ડ્રાફ્ટ તરીકે સેવ કરો.\n\nPlease save the document as a draft before final locking.',
                type: 'warning',
                icon: '📝'
            });
            return;
        }
        const confirmSubmit = await showConfirmDialog({
            title: 'દસ્તાવેજ ફાઇનલ લોક કરો (Final Lock Document)',
            message: 'શું તમે આ દસ્તાવેજને ફાઇનલ લોક કરવા માંગો છો? એકવાર લોક થયા પછી તમે તેમાં કોઈપણ ફેરફાર કરી શકશો નહીં.\n\nAre you sure you want to finalize and lock this document? Once locked, you will not be able to edit it.',
            confirmText: 'હા, ફાઇનલ લોક કરો (Final Lock)',
            cancelText: 'રદ કરો (Cancel)',
            type: 'warning',
            icon: '🔒'
        });
        if (confirmSubmit) {
            setDraftError(null);
            setIsFinalizing(true);
            const targetTemplateId = activeTemplateId;
            try {
                // Frontend limit verification
                try {
                    const countRes = await window.apiFetch('/api/documents/');
                    if (countRes.ok) {
                        const docs = await countRes.json();
                        const isNew = !docs.some(d => d.tracking_id === trackingId);
                        const headerLimit = countRes.headers.get('X-Document-Limit');
                        let effectiveLimit = null;
                        if (headerLimit) {
                            if (headerLimit.toLowerCase() !== 'unlimited' && headerLimit !== 'null' && headerLimit !== 'none') {
                                const parsed = parseInt(headerLimit, 10);
                                if (!isNaN(parsed) && parsed > 0) effectiveLimit = parsed;
                            }
                        } else if (currentUser && typeof currentUser === 'object' && currentUser.document_limit !== undefined) {
                            effectiveLimit = currentUser.document_limit;
                        }
                        if (isNew && effectiveLimit !== null && docs.length >= effectiveLimit) {
                            if (activeTemplateId === targetTemplateId) {
                                const limitMsg = `Maximum ${effectiveLimit} saved documents allowed. Please delete old documents before saving new ones.`;
                                setDraftError(limitMsg);
                                showToast(limitMsg, "error");
                                showDocumentLimitDialog();
                            }
                            setIsFinalizing(false);
                            return;
                        }
                    }
                } catch (e) {
                    console.warn("Could not pre-verify document count", e);
                }

                trackEvent('document_final_lock_attempt', {
                    template_id: targetTemplateId,
                    authenticated: Boolean(currentUser)
                });

                const targetTpl = allTemplates?.find(t => t.id === targetTemplateId || String(t.id) === String(targetTemplateId) || String(t.template_id) === String(targetTemplateId));
                const normalizedData = normalizeDates(data);
                const sanitizedData = window.sanitizeTemplatePayload
                    ? window.sanitizeTemplatePayload(normalizedData, targetTpl)
                    : normalizedData;
                const response = await window.apiFetch(`/api/documents/${trackingId}`, {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': `Bearer ${authToken}`
                    },
                    body: JSON.stringify({
                        ...sanitizedData,
                        survey_no: sanitizedData.survey_no || '',
                        buyer_name: sanitizedData.buyer_name || '',
                        amount: sanitizedData.amount || '',
                        template_id: targetTemplateId,
                        is_final: true
                    })
                });
                const resData = await response.json();
                if (response.ok) {
                    if (activeTemplateId !== targetTemplateId) return;

                    // Clear session in SessionManager
                    window.SessionManager.clearSession(targetTemplateId);

                    // Clear cache
                    if (window.DraftCacheManager) {
                        window.DraftCacheManager.clear(targetTemplateId, currentUser);
                    } else {
                        localStorage.removeItem(`temp_draft_${targetTemplateId}`);
                        localStorage.removeItem(`temp_tracking_id_${targetTemplateId}`);
                        localStorage.removeItem(`temp_locked_${targetTemplateId}`);
                    }

                    // Reinitialize template to fresh empty state
                    const activeTemplate = allTemplates.find(t => t.id === targetTemplateId);
                    const emptyState = getTemplateEmptyState(activeTemplate, false);
                    markFormDirty(false, false);
                    setData(emptyState);
                    setTrackingId(null);
                    setIsLocked(false);

                    trackEvent('document_final_locked', { template_id: targetTemplateId });
                    showToast("Document finalized successfully! View and download it from My Documents.", "success");
                    refreshCredits();
                } else {
                    throw new Error(resData.detail || `Server status ${response.status}`);
                }
            } catch (err) {
                if (activeTemplateId !== targetTemplateId) return;
                console.error('❌ [Upload Error]', err);
                const msg = err.message === 'SERVER_OFFLINE'
                    ? 'સર્વર અક્ષમ છે. કૃપા કરીને તપાસો કે બેકએન્ડ ચાલુ છે (Server unreachable).'
                    : (err.message || 'દસ્તાવેજ લોક કરવામાં નિષ્ફળતા (Failed to lock document).');
                setDraftError(msg);
                showToast("દસ્તાવેજ લોક કરવામાં ભૂલ આવી", "error");
                if (typeof msg === 'string' && msg.toLowerCase().includes('maximum') && msg.toLowerCase().includes('saved documents allowed')) {
                    showDocumentLimitDialog();
                }
            } finally {
                if (activeTemplateId === targetTemplateId) {
                    setIsFinalizing(false);
                }
            }
        }
    };

    // Synchronize browser URL on popstate (Back / Forward buttons)
    useEffect(() => {
        // Safe redirect: If user loaded legacy /page:*, replaceState with clean canonical URL
        const initialPath = window.location.pathname.toLowerCase().replace(/\/+$/, '');
        if (initialPath.startsWith('/page:')) {
            const legacySlug = initialPath.slice(6).trim();
            if (CLEAN_STATIC_PAGES.includes(legacySlug)) {
                window.history.replaceState({ view: 'page', slug: legacySlug }, '', `/${legacySlug}`);
            }
        }

        const handlePopState = (event) => {
            const state = event && event.state;
            if (state && state.view) {
                if (state.view === 'privacy-policy') {
                    setCurrentView('privacy-policy');
                    setCurrentPageSlug('');
                    setCurrentTemplateSlug('');
                } else if (state.view === 'terms-of-service') {
                    setCurrentView('terms-of-service');
                    setCurrentPageSlug('');
                    setCurrentTemplateSlug('');
                } else if (state.view === 'page' && state.slug) {
                    setCurrentView('page');
                    setCurrentPageSlug(state.slug);
                    setCurrentTemplateSlug('');
                } else if (state.view === 'template-landing' && state.templateSlug) {
                    setCurrentView('template-landing');
                    setCurrentPageSlug('');
                    setCurrentTemplateSlug(state.templateSlug);
                } else if (state.view === 'editor') {
                    setCurrentView('editor');
                    setCurrentPageSlug('');
                    setCurrentTemplateSlug('');
                    if (state.templateId) {
                        setActiveTemplateId(state.templateId);
                        if (typeof loadTemplate === 'function') loadTemplate(state.templateId);
                    }
                } else {
                    setCurrentView('home');
                    setCurrentPageSlug('');
                    setCurrentTemplateSlug('');
                }
                return;
            }

            const path = window.location.pathname.toLowerCase().replace(/\/+$/, '') || '/';
            if (path === '/privacy-policy') {
                setCurrentView('privacy-policy');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
            } else if (path === '/terms-of-service') {
                setCurrentView('terms-of-service');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
            } else if (path === '/document-services' || path === '/documents-services') {
                setCurrentView('document-services');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
            } else if (path === '/jantri') {
                setCurrentView('jantri');
                setCurrentPageSlug('jantri');
                setCurrentTemplateSlug('');
            } else if (CLEAN_STATIC_PAGES.includes(path.slice(1))) {
                const cleanSlug = path.slice(1);
                setCurrentView('page');
                setCurrentPageSlug(cleanSlug);
                setCurrentTemplateSlug('');
            } else if (path.startsWith('/templates/')) {
                setCurrentView('template-landing');
                setCurrentPageSlug('');
                setCurrentTemplateSlug(window.location.pathname.slice(11).trim().replace(/\/+$/, ''));
            } else if (path.startsWith('/page:')) {
                const slug = window.location.pathname.slice(6).trim();
                const lowerSlug = slug.toLowerCase();
                if (CLEAN_STATIC_PAGES.includes(lowerSlug)) {
                    setCurrentView('page');
                    setCurrentPageSlug(lowerSlug);
                    setCurrentTemplateSlug('');
                    if (window.location.pathname !== `/${lowerSlug}`) {
                        window.history.replaceState({ view: 'page', slug: lowerSlug }, '', `/${lowerSlug}`);
                    }
                } else {
                    setCurrentView('page');
                    setCurrentPageSlug(slug);
                    setCurrentTemplateSlug('');
                }
            } else {
                const searchParams = new URLSearchParams(window.location.search);
                const pageParam = searchParams.get('page');
                const tplParam = searchParams.get('template_slug');
                if (pageParam) {
                    setCurrentView('page');
                    setCurrentPageSlug(pageParam);
                    setCurrentTemplateSlug('');
                } else if (tplParam) {
                    setCurrentView('template-landing');
                    setCurrentPageSlug('');
                    setCurrentTemplateSlug(tplParam);
                } else {
                    setCurrentView('home');
                    setCurrentPageSlug('');
                    setCurrentTemplateSlug('');
                }
            }
        };

        window.addEventListener('popstate', handlePopState);
        return () => window.removeEventListener('popstate', handlePopState);
    }, []);

    const handleNavigate = (urlOrMenu) => {
        if (!urlOrMenu) return;

        let url = urlOrMenu;
        let menuTemplateId = null;

        if (typeof urlOrMenu === 'object' && urlOrMenu !== null) {
            const menu = urlOrMenu;
            if (menu.type === 'document_services_panel') {
                handleNavigate('/document-services');
                return;
            }
            if (menu.type === 'template') {
                url = 'editor';
                menuTemplateId = menu.template_id;
            } else {
                url = menu.url;
            }
        }

        if (!url || url === '#') return;

        // Modals (Do not change view or push history)
        if (url === 'documents') {
            if (!currentUser || !authToken) {
                setAuthModalContext({
                    reason: 'my_documents',
                    title: 'મારા દસ્તાવેજો જોવા માટે Login કરો',
                    message: 'તમારા સાચવેલા ડ્રાફ્ટ્સ અને દસ્તાવેજો ઍક્સેસ કરવા માટે કૃપા કરીને તમારા DraftSetu એકાઉન્ટમાં Login / Register કરો.',
                    postLoginAction: 'open_my_docs'
                });
                setIsAuthModalOpen(true);
                return;
            }
            setIsViewingDrafts(true);
            return;
        }
        if (url === 'wallet') {
            setIsViewingWallet(true);
            return;
        }
        if (url === 'profile') {
            setIsUserProfileOpen(true);
            return;
        }

        // External URLs
        if (url.startsWith('http://') || url.startsWith('https://') || url.startsWith('mailto:') || url.startsWith('tel:')) {
            window.open(url, '_blank');
            return;
        }

        // --- BACK NAVIGATION (Pop exactly 1 previous view) ---
        if (url === 'back' || url === '/back') {
            if (viewHistoryRef.current.length === 0) {
                // Stack empty -> graceful fallback to Home
                setCurrentView('home');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
                if (window.location.pathname !== '/') {
                    window.history.pushState({ view: 'home' }, '', '/');
                }
                window.scrollTo({ top: 0, behavior: 'instant' });
                return;
            }

            const target = viewHistoryRef.current.pop();
            if (!target) {
                setCurrentView('home');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
                if (window.location.pathname !== '/') {
                    window.history.pushState({ view: 'home' }, '', '/');
                }
                window.scrollTo({ top: 0, behavior: 'instant' });
                return;
            }

            // Restore target view
            if (target.view === 'editor') {
                setCurrentView('editor');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
                if (target.templateId) {
                    setActiveTemplateId(target.templateId);
                    if (typeof loadTemplate === 'function') loadTemplate(target.templateId);
                }
                if (window.location.pathname !== '/') {
                    window.history.pushState({ view: 'editor', templateId: target.templateId }, '', '/');
                }
            } else if (target.view === 'template-landing' && target.templateSlug) {
                setCurrentView('template-landing');
                setCurrentPageSlug('');
                setCurrentTemplateSlug(target.templateSlug);
                if (window.location.pathname !== `/templates/${target.templateSlug}`) {
                    window.history.pushState({ view: 'template-landing', templateSlug: target.templateSlug }, '', `/templates/${target.templateSlug}`);
                }
            } else if (target.view === 'page' && target.slug) {
                setCurrentView('page');
                setCurrentPageSlug(target.slug);
                setCurrentTemplateSlug('');
                const targetUrl = CLEAN_STATIC_PAGES.includes(target.slug) ? `/${target.slug}` : '/';
                if (window.location.pathname !== targetUrl) {
                    window.history.pushState({ view: 'page', slug: target.slug }, '', targetUrl);
                }
            } else if (target.view === 'privacy-policy') {
                setCurrentView('privacy-policy');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
                if (window.location.pathname !== '/privacy-policy') {
                    window.history.pushState({ view: 'privacy-policy' }, '', '/privacy-policy');
                }
            } else if (target.view === 'terms-of-service') {
                setCurrentView('terms-of-service');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
                if (window.location.pathname !== '/terms-of-service') {
                    window.history.pushState({ view: 'terms-of-service' }, '', '/terms-of-service');
                }
            } else if (target.view === 'document-services') {
                setCurrentView('document-services');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
                if (window.location.pathname !== '/document-services') {
                    window.history.pushState({ view: 'document-services' }, '', '/document-services');
                }
            } else {
                // target is home
                setCurrentView('home');
                setCurrentPageSlug('');
                setCurrentTemplateSlug('');
                if (window.location.pathname !== '/') {
                    window.history.pushState({ view: 'home' }, '', '/');
                }
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        // Explicit Home Navigation -> reset stack to root
        if (url === 'home' || url === '/') {
            viewHistoryRef.current = [];
            setCurrentView('home');
            setCurrentPageSlug('');
            setCurrentTemplateSlug('');
            if (window.location.pathname !== '/') {
                window.history.pushState({ view: 'home' }, '', '/');
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        // --- FORWARD NAVIGATION ---
        // Save current editor session if navigating away from active editor
        if (currentView === 'editor' && activeTemplateId && window.SessionManager) {
            window.SessionManager.saveSession(activeTemplateId, { data, trackingId, isLocked, isDirty: hasUserEditedRef.current });
            persistLocalDraftIfDirty(activeTemplateId, data, trackingId, isLocked);
        }

        // Push current view snapshot before transitioning
        const currentSnapshot = {
            view: currentView,
            slug: currentPageSlug,
            templateSlug: currentTemplateSlug,
            templateId: activeTemplateId || ''
        };
        viewHistoryRef.current.push(currentSnapshot);
        if (viewHistoryRef.current.length > 50) {
            viewHistoryRef.current.shift();
        }

        if (url === '/document-services' || url === 'document-services') {
            setCurrentView('document-services');
            setCurrentPageSlug('');
            setCurrentTemplateSlug('');
            if (window.location.pathname !== '/document-services') {
                window.history.pushState({ view: 'document-services' }, '', '/document-services');
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        if (url === '/privacy-policy' || url === 'privacy-policy') {
            setCurrentView('privacy-policy');
            setCurrentPageSlug('');
            setCurrentTemplateSlug('');
            if (window.location.pathname !== '/privacy-policy') {
                window.history.pushState({ view: 'privacy-policy' }, '', '/privacy-policy');
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        if (url === '/terms-of-service' || url === 'terms-of-service') {
            setCurrentView('terms-of-service');
            setCurrentPageSlug('');
            setCurrentTemplateSlug('');
            if (window.location.pathname !== '/terms-of-service') {
                window.history.pushState({ view: 'terms-of-service' }, '', '/terms-of-service');
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        if (url.startsWith('templates/') || url.startsWith('/templates/')) {
            const raw = url.startsWith('/') ? url.slice(1) : url;
            const slug = raw.slice(10).trim().replace(/\/+$/, '');
            setCurrentView('template-landing');
            setCurrentPageSlug('');
            setCurrentTemplateSlug(slug);
            if (window.location.pathname !== `/templates/${slug}`) {
                window.history.pushState({ view: 'template-landing', templateSlug: slug }, '', `/templates/${slug}`);
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        if (url.startsWith('editor')) {
            setCurrentView('editor');
            setCurrentPageSlug('');
            setCurrentTemplateSlug('');
            const match = url.match(/template=([^&]+)/);
            const templateId = menuTemplateId || (match && match[1] ? match[1] : activeTemplateId);
            if (window.location.pathname !== '/') {
                window.history.pushState({ view: 'editor', templateId }, '', '/');
            }
            if (templateId) {
                if (typeof loadTemplate === 'function') loadTemplate(templateId);
                else setActiveTemplateId(templateId);
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        // Clean static public pages navigation
        const normalizedNav = (url.startsWith('/') ? url.slice(1) : url).toLowerCase().replace(/\/+$/, '');
        if (normalizedNav.startsWith('page:')) {
            const legacySlug = normalizedNav.slice(5).trim();
            if (CLEAN_STATIC_PAGES.includes(legacySlug)) {
                setCurrentView('page');
                setCurrentPageSlug(legacySlug);
                setCurrentTemplateSlug('');
                if (window.location.pathname !== `/${legacySlug}`) {
                    window.history.pushState({ view: 'page', slug: legacySlug }, '', `/${legacySlug}`);
                }
                window.scrollTo({ top: 0, behavior: 'instant' });
                return;
            }
            setCurrentView('page');
            setCurrentPageSlug(legacySlug);
            setCurrentTemplateSlug('');
            if (window.location.pathname !== '/') {
                window.history.pushState({ view: 'page', slug: legacySlug }, '', '/');
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        if (normalizedNav === 'jantri' || normalizedNav === 'page:jantri') {
            setCurrentView('jantri');
            setCurrentPageSlug('jantri');
            setCurrentTemplateSlug('');
            if (window.location.pathname !== '/jantri') {
                window.history.pushState({ view: 'jantri', slug: 'jantri' }, '', '/jantri');
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        if (CLEAN_STATIC_PAGES.includes(normalizedNav)) {
            setCurrentView('page');
            setCurrentPageSlug(normalizedNav);
            setCurrentTemplateSlug('');
            if (window.location.pathname !== `/${normalizedNav}`) {
                window.history.pushState({ view: 'page', slug: normalizedNav }, '', `/${normalizedNav}`);
            }
            window.scrollTo({ top: 0, behavior: 'instant' });
            return;
        }

        window.open(url, '_blank');
    };

    window.handleNavigate = handleNavigate;
    window.handleAppNavigate = handleNavigate;

    const printRef = useRef(null);

    useEffect(() => {
        try {
            if (currentView === 'editor') {
                localStorage.setItem('currentView', 'editor');
            } else {
                localStorage.removeItem('currentView');
            }
            // Always purge any stale slug keys
            localStorage.removeItem('currentPageSlug');
            localStorage.removeItem('currentTemplateSlug');
            localStorage.removeItem('pageSlug');
        } catch (e) { }
    }, [currentView]);

    useEffect(() => {
        try {
            // Clean up any legacy or stale navigation state keys from earlier versions
            if (localStorage.getItem('currentView') !== 'editor') {
                localStorage.removeItem('currentView');
            }
            localStorage.removeItem('currentPageSlug');
            localStorage.removeItem('currentTemplateSlug');
            localStorage.removeItem('pageSlug');
        } catch (e) { }

        const savedTemplates = localStorage.getItem('customTemplates');
        const savedRole = localStorage.getItem('appRole');
        if (savedTemplates) { try { setTemplates(JSON.parse(savedTemplates)); } catch (e) { } }
        if (savedRole) { setRole(savedRole); }
        if (window.DraftCacheManager) {
            window.DraftCacheManager.purgeStaleDrafts();
        }
    }, []);

    // Template-specific draft recovery load with user confirmation dialog
    const isPromptingRecoveryRef = useRef(false);

    useEffect(() => {
        let active = true;
        if (isDownloading) return;
        if (!activeTemplateId) return;

        // Defer recovery check until the editor view is actually active!
        if (currentView !== 'editor') return;

        if (skipRecoveryRef.current) {
            skipRecoveryRef.current = false;
            return;
        }

        // Check if an in-memory session is already registered in SessionManager
        const existingSession = window.SessionManager ? window.SessionManager.restoreSession(activeTemplateId) : null;
        if (existingSession && window.DraftCacheManager && window.DraftCacheManager.isMeaningfulDraft(existingSession.data, getTemplateEmptyState(allTemplates.find(t => t.id === activeTemplateId), false))) {
            // Already actively working in memory for this session
            if (!active) return;
            setData(existingSession.data);
            setTrackingId(existingSession.trackingId || null);
            setIsLocked(Boolean(existingSession.isLocked));
            return;
        }

        const activeTemplate = allTemplates.find(t => t.id === activeTemplateId);
        const emptyState = getTemplateEmptyState(activeTemplate, isInitialLoadRef.current);
        isInitialLoadRef.current = false;

        const cachedDraft = window.DraftCacheManager ? window.DraftCacheManager.load(activeTemplateId, currentUser) : null;

        if (cachedDraft && !cachedDraft.isLocked && window.DraftCacheManager && window.DraftCacheManager.isMeaningfulDraft(cachedDraft.data, emptyState)) {
            // Safeguard B: Ensure cached template ID matches active template ID
            if (cachedDraft.templateId && cachedDraft.templateId !== activeTemplateId) {
                if (!active) return;
                setData(emptyState);
                setTrackingId(null);
                setIsLocked(false);
                window.SessionManager.saveSession(activeTemplateId, { data: emptyState, trackingId: null, isLocked: false });
                return;
            }

            const { data: cachedData, trackingId: cachedTrackId } = cachedDraft;

            // Scenario 1: Saved draft with trackingId -> Auto-restore from backend (source of truth)
            if (cachedTrackId && authToken) {
                (async () => {
                    try {
                        const res = await window.apiFetch(`/api/documents/${cachedTrackId}`, {
                            headers: { 'Authorization': `Bearer ${authToken}` }
                        });
                        if (!active) return;
                        if (res.ok) {
                            const docData = await res.json();
                            // Safeguard: Ensure document template matches active template
                            if (docData.template_id && docData.template_id !== activeTemplateId && docData.template_id !== '—') {
                                setData(emptyState);
                                setTrackingId(null);
                                setIsLocked(false);
                                return;
                            }
                            if (docData.is_locked) {
                                if (window.DraftCacheManager) window.DraftCacheManager.clear(activeTemplateId, currentUser);
                                setTrackingId(docData.tracking_id);
                                setIsLocked(true);
                                try {
                                    const parsed = typeof docData.data_json === 'string' ? JSON.parse(docData.data_json) : (docData.data_json || {});
                                    setData(parsed);
                                    window.SessionManager.saveSession(activeTemplateId, { data: parsed, trackingId: docData.tracking_id, isLocked: true });
                                } catch (e) {
                                    setData(cachedData);
                                }
                                return;
                            }
                            try {
                                const parsed = typeof docData.data_json === 'string' ? JSON.parse(docData.data_json) : (docData.data_json || {});
                                setData(parsed);
                                setTrackingId(docData.tracking_id);
                                setIsLocked(false);
                                if (window.DraftCacheManager) window.DraftCacheManager.save(activeTemplateId, parsed, docData.tracking_id, false, currentUser);
                                window.SessionManager.saveSession(activeTemplateId, { data: parsed, trackingId: docData.tracking_id, isLocked: false });
                                showToast("ડ્રાફ્ટ સફળતાપૂર્વક પુનઃપ્રાપ્ત થયો (Draft restored)", "success");
                            } catch (e) {
                                console.error("❌ [App] Error parsing database draft JSON:", e);
                                setData(cachedData);
                                setTrackingId(docData.tracking_id);
                                setIsLocked(false);
                                window.SessionManager.saveSession(activeTemplateId, { data: cachedData, trackingId: docData.tracking_id, isLocked: false });
                                showToast("ડ્રાફ્ટ સફળતાપૂર્વક પુનઃપ્રાપ્ત થયો (Draft restored)", "success");
                            }
                        } else if (res.status === 404) {
                            // Saved draft was deleted from DB -> clean up stale local reference safely
                            if (window.DraftCacheManager) window.DraftCacheManager.clear(activeTemplateId, currentUser);
                            if (window.SessionManager) window.SessionManager.clearSession(activeTemplateId);
                            setData(emptyState);
                            setTrackingId(null);
                            setIsLocked(false);
                        } else {
                            // Server error fallback
                            setData(cachedData);
                            setTrackingId(cachedTrackId);
                            setIsLocked(false);
                            window.SessionManager.saveSession(activeTemplateId, { data: cachedData, trackingId: cachedTrackId, isLocked: false });
                            showToast("ડ્રાફ્ટ સફળતાપૂર્વક પુનઃપ્રાપ્ત થયો (Draft restored)", "success");
                        }
                    } catch (err) {
                        if (!active) return;
                        console.error("❌ [App] Network exception during draft restore verification:", err);
                        setData(cachedData);
                        setTrackingId(cachedTrackId);
                        setIsLocked(false);
                        window.SessionManager.saveSession(activeTemplateId, { data: cachedData, trackingId: cachedTrackId, isLocked: false });
                        showToast("ડ્રાફ્ટ સફળતાપૂર્વક પુનઃપ્રાપ્ત થયો (Draft restored)", "success");
                    }
                })();
                return;
            }

            // Scenario 2: Truly unsaved local input (no trackingId) -> Prompt user
            if (isPromptingRecoveryRef.current) return;
            isPromptingRecoveryRef.current = true;

            trackEvent('draft_recovery_shown', { template_id: activeTemplateId });

            showConfirmDialog({
                title: 'Unsaved data found (અધૂરો ડેટા મળ્યો છે)',
                message: 'તમારો અગાઉનો અધૂરો ડેટા મળ્યો છે. શું તમે તેને restore કરવા માંગો છો?\n\nUnsaved draft data from your previous session was found. Would you like to restore it?',
                confirmText: 'Restore (પુનઃપ્રાપ્ત કરો)',
                cancelText: 'Discard (કાઢી નાખો)',
                type: 'primary',
                icon: '📝',
                closeOnOverlayClick: false
            }).then((userWantsRestore) => {
                isPromptingRecoveryRef.current = false;
                if (!active) return;

                if (userWantsRestore) {
                    trackEvent('draft_recovery_restored', { template_id: activeTemplateId });
                    markFormDirty(true, false);
                    setData(cachedData);
                    setTrackingId(null);
                    setIsLocked(false);
                    window.SessionManager.saveSession(activeTemplateId, { data: cachedData, trackingId: null, isLocked: false, isDirty: true });
                    showToast("ડ્રાફ્ટ સફળતાપૂર્વક પુનઃપ્રાપ્ત થયો (Draft restored)", "success");
                } else {
                    // User chose Discard
                    trackEvent('draft_recovery_discarded', { template_id: activeTemplateId });
                    if (window.DraftCacheManager) window.DraftCacheManager.clear(activeTemplateId, currentUser);
                    markFormDirty(false, false);
                    setData(emptyState);
                    setTrackingId(null);
                    setIsLocked(false);
                    window.SessionManager.saveSession(activeTemplateId, { data: emptyState, trackingId: null, isLocked: false, isDirty: false });
                    showToast("અધૂરો ડેટા કાઢી નાખવામાં આવ્યો (Unsaved draft discarded)", "info");
                }
            }).catch((err) => {
                isPromptingRecoveryRef.current = false;
                console.error("❌ [App] Error in recovery confirmation dialog:", err);
            });
        } else {
            if (cachedDraft && cachedDraft.isLocked) {
                if (window.DraftCacheManager) window.DraftCacheManager.clear(activeTemplateId, currentUser);
            }
            if (!active) return;
            markFormDirty(false, false);
            setData(emptyState);
            setTrackingId(null);
            setIsLocked(false);
            window.SessionManager.saveSession(activeTemplateId, { data: emptyState, trackingId: null, isLocked: false, isDirty: false });
        }

        return () => {
            active = false;
        };
    }, [activeTemplateId, authToken, isDownloading, currentView, currentUser]);

    // Template-specific draft recovery save using DraftCacheManager (user-isolated)
    useEffect(() => {
        if (isDownloading) return;
        if (currentView !== 'editor') return;
        if (!activeTemplateId) return;
        if (isPromptingRecoveryRef.current) return;
        if (saveDebounceRef.current) clearTimeout(saveDebounceRef.current);
        saveDebounceRef.current = setTimeout(() => {
            if (isPromptingRecoveryRef.current) return;
            persistLocalDraftIfDirty(activeTemplateId, data, trackingId, isLocked);
        }, 500);
        return () => {
            if (saveDebounceRef.current) clearTimeout(saveDebounceRef.current);
        };
    }, [data, trackingId, isLocked, activeTemplateId, isDownloading, currentUser, currentView]);

    useEffect(() => { localStorage.setItem('customTemplates', JSON.stringify(templates)); }, [templates]);
    useEffect(() => { localStorage.setItem('appRole', role); }, [role]);
    useEffect(() => { localStorage.setItem('isAdminPanelOpen', isAdminPanelOpen); }, [isAdminPanelOpen]);
    useEffect(() => { localStorage.setItem('adminPanelTab', adminPanelTab); }, [adminPanelTab]);

    // Auto-select first active template on startup if none is set
    useEffect(() => {
        if (!activeTemplateId && dbTpls.length > 0) {
            const firstActive = dbTpls.find(t => t.is_active);
            if (firstActive) {
                setActiveTemplateId(firstActive.template_id);
            }
        }
    }, [dbTpls, activeTemplateId]);

    // Hide splash screen on React App Mount
    useEffect(() => {
        if (typeof window.hideSplashScreen === 'function') {
            window.hideSplashScreen();
        }
    }, []);

    const openNewTemplateEditor = () => {
        const newId = `user_tpl_${Date.now()}`;
        setEditingTemplate({ id: newId, name: '', header: '', content: '', content2: '', footer: '', fields: {}, fieldOrder: [], _isNew: true });
        setIsTemplateEditorOpen(true);
    };

    const handleTemplateSave = async (updatedTemplate) => {
        try {
            if (updatedTemplate._isNew) {
                const { _isNew, id, ...clean } = updatedTemplate;
                const finalName = clean.name.trim() || 'Untitled Template';

                await window.apiFetch('/api/templates', {
                    method: 'POST',
                    body: {
                        name: finalName,
                        category: clean.category || 'General',
                        header: clean.header,
                        content: clean.content,
                        content2: clean.content2,
                        footer: clean.footer,
                        fields_json: JSON.stringify(clean.fields),
                        field_order_json: JSON.stringify(clean.fieldOrder),
                        file_path: clean.file_path,
                        menu_item_id: clean.menu_item_id,
                        credit_cost: clean.credit_cost,
                        document_identity_field: clean.document_identity_field,
                        document_secondary_field: clean.document_secondary_field,
                        identity_field: clean.identity_field,
                        secondary_field: clean.secondary_field
                    }
                });
                showToast("✅ Template created in database!", "success");
            } else if (updatedTemplate._source === 'db' || updatedTemplate.template_id || updatedTemplate.id) {
                const tId = updatedTemplate.template_id || updatedTemplate.id;

                try {
                    await window.apiFetch(`/api/templates/${tId}`, {
                        method: 'PUT',
                        body: {
                            name: updatedTemplate.name,
                            category: updatedTemplate.category || 'General',
                            header: updatedTemplate.header,
                            content: updatedTemplate.content,
                            content2: updatedTemplate.content2,
                            footer: updatedTemplate.footer,
                            fields_json: JSON.stringify(updatedTemplate.fields),
                            field_order_json: JSON.stringify(updatedTemplate.fieldOrder),
                            file_path: updatedTemplate.file_path,
                            menu_item_id: updatedTemplate.menu_item_id,
                            credit_cost: updatedTemplate.credit_cost,
                            document_identity_field: updatedTemplate.document_identity_field,
                            document_secondary_field: updatedTemplate.document_secondary_field,
                            identity_field: updatedTemplate.identity_field,
                            secondary_field: updatedTemplate.secondary_field
                        }
                    });
                    showToast("✅ Template updated successfully!", "success");
                } catch (putErr) {
                    if (putErr.status === 404) {
                        await window.apiFetch('/api/templates', {
                            method: 'POST',
                            body: {
                                name: updatedTemplate.name,
                                category: updatedTemplate.category || 'General',
                                header: updatedTemplate.header,
                                content: updatedTemplate.content,
                                content2: updatedTemplate.content2,
                                footer: updatedTemplate.footer,
                                fields_json: JSON.stringify(updatedTemplate.fields),
                                field_order_json: JSON.stringify(updatedTemplate.fieldOrder),
                                file_path: updatedTemplate.file_path,
                                menu_item_id: updatedTemplate.menu_item_id,
                                credit_cost: updatedTemplate.credit_cost,
                                document_identity_field: updatedTemplate.document_identity_field,
                                document_secondary_field: updatedTemplate.document_secondary_field,
                                identity_field: updatedTemplate.identity_field,
                                secondary_field: updatedTemplate.secondary_field
                            }
                        });
                        showToast("✅ Template created in database!", "success");
                    } else {
                        throw putErr;
                    }
                }
            } else {
                setTemplates(prev => prev.map(t => t.id === updatedTemplate.id ? updatedTemplate : t));
            }

            setIsTemplateEditorOpen(false);
            refreshTemplates();
        } catch (err) {
            console.error("Template save error:", err);
            let userErrMsg = err.message;
            if (err.message === 'SERVER_OFFLINE') {
                userErrMsg = 'Unable to reach the server. Please check your network connection.';
            } else if (err.status === 401) {
                userErrMsg = 'Authentication required. Please log in as an administrator.';
            } else if (err.status === 403) {
                userErrMsg = 'Permission denied. Administrator access is required to edit templates.';
            } else if (err.status === 404) {
                userErrMsg = 'Template not found.';
            } else if (err.status === 422) {
                userErrMsg = `Validation error: ${err.message}`;
            }
            await showAlertDialog({
                title: 'Template Save Failed',
                message: userErrMsg,
                type: 'error'
            });
        }
    };

    const allTemplates = useMemo(() => {
        const activeDbTpls = (dbTpls || []).filter(t => t.is_active !== false && t.status !== 'ARCHIVED' && t.status !== 'DELETED');
        const dbIds = new Set(activeDbTpls.map(t => t.template_id));
        const filteredLocals = (templates || []).filter(t => !dbIds.has(t.id) && t.is_active !== false && t.status !== 'ARCHIVED' && t.status !== 'DELETED');
        const apiTemplates = [
            ...filteredLocals.map(t => ({ ...t, numeric_id: t.id, _source: 'local' })),
            ...activeDbTpls.map(t => ({ ...t, numeric_id: t.id, id: t.template_id, _source: 'db' }))
        ];
        const normalizedTemplates = apiTemplates.map(t => ({
            ...t,
            variables:
                t.variables ||
                t.fieldOrder ||
                Object.keys(t.fields || {}) ||
                [],
            fieldOrder:
                t.fieldOrder ||
                t.variables ||
                Object.keys(t.fields || {}) ||
                []
        }));
        return normalizedTemplates;
    }, [templates, dbTpls]);

    handleTemplateSelect = (newTemplateId, initialData = null) => {
        window.activeFocusedFieldPath = null;

        console.log(`[handleTemplateSelect] Switching from ${activeTemplateId} to ${newTemplateId}`);

        // Save the CURRENT states of the ACTIVE template before switching ONLY if currently in active editor view
        if (currentView === 'editor' && activeTemplateId) {
            console.log(`[handleTemplateSelect] Saving session for ${activeTemplateId}: data=${JSON.stringify(data)} trackingId=${trackingId} isLocked=${isLocked}`);
            window.SessionManager.saveSession(activeTemplateId, { data, trackingId, isLocked, isDirty: hasUserEditedRef.current });
            persistLocalDraftIfDirty(activeTemplateId, data, trackingId, isLocked);
        }

        const newTpl = allTemplates.find(t => String(t.id) === String(newTemplateId) || String(t.numeric_id) === String(newTemplateId) || String(t.template_id) === String(newTemplateId));
        if (!newTpl) {
            setActiveTemplateId(newTemplateId);
            return;
        }
        const effectiveId = newTpl.id;

        trackEvent('template_selected', {
            template_id: effectiveId,
            template_category: newTpl.category || 'General',
            template_name: newTpl.name || ''
        });

        if (initialData && typeof initialData === 'object' && Object.keys(initialData).length > 0) {
            const empty = getTemplateEmptyState(newTpl, false);
            const populated = { ...empty, ...initialData };
            console.log(`[handleTemplateSelect] Initializing with custom initial options/data for ${effectiveId}`);
            markFormDirty(true, false);
            setData(populated);
            setTrackingId(null);
            setIsLocked(false);
            skipRecoveryRef.current = true;
            window.SessionManager.saveSession(effectiveId, { data: populated, trackingId: null, isLocked: false, isDirty: true });
        } else {
            const session = window.SessionManager.restoreSession(effectiveId);
            if (session) {
                console.log(`[handleTemplateSelect] Restoring in-memory session for ${effectiveId}`);
                markFormDirty(Boolean(session.isDirty), false);
                setData(session.data);
                setTrackingId(session.trackingId);
                setIsLocked(session.isLocked);
                skipRecoveryRef.current = true;
            } else {
                const cachedDraft = window.DraftCacheManager ? window.DraftCacheManager.load(effectiveId, currentUser) : null;
                const empty = getTemplateEmptyState(newTpl, false);
                const isMeaningful = cachedDraft && !cachedDraft.isLocked && window.DraftCacheManager && window.DraftCacheManager.isMeaningfulDraft(cachedDraft.data, empty);

                if (isMeaningful) {
                    console.log(`[handleTemplateSelect] Found meaningful recovery cache for ${effectiveId}, letting recovery effect prompt user`);
                    markFormDirty(false, false);
                    skipRecoveryRef.current = false;
                } else {
                    console.log(`[handleTemplateSelect] No session or meaningful cache for ${effectiveId}, initializing with empty state`);
                    markFormDirty(false, false);
                    setData(empty);
                    setTrackingId(null);
                    setIsLocked(false);
                    skipRecoveryRef.current = true;
                    window.SessionManager.saveSession(effectiveId, { data: empty, trackingId: null, isLocked: false, isDirty: false });
                }
            }
        }

        setActiveTemplateId(effectiveId);
    };

    loadTemplate = handleTemplateSelect;

    useEffect(() => {
        try {
            if (activeTemplateId) {
                localStorage.setItem('activeTemplateId', activeTemplateId);
            }
        } catch (e) { }
    }, [activeTemplateId]);

    useEffect(() => {
        if (currentView === 'editor' && allTemplates.length > 0) {
            const savedTplId = activeTemplateId || localStorage.getItem('activeTemplateId');
            const targetTpl = (savedTplId && allTemplates.find(t => String(t.id) === String(savedTplId) || String(t.numeric_id) === String(savedTplId) || String(t.template_id) === String(savedTplId))) || allTemplates[0];
            if (targetTpl && (!activeTemplateId || String(activeTemplateId) !== String(targetTpl.id))) {
                handleTemplateSelect(targetTpl.id);
            }
        }
    }, [currentView, activeTemplateId, allTemplates]);

    const dynamicMenuItems = useMemo(() => {
        if (!menuItems || menuItems.length === 0) return [];

        const assignedTemplateIds = new Set();

        const processMenuTree = (nodes, isUnderCategoryParent = false) => {
            return nodes.map(node => {
                const processedNode = { ...node };

                const normLabel = (processedNode.label || '').toLowerCase();
                const isCurrentNodeCategoryParent = normLabel.includes('document services') || normLabel.includes('legal services');

                if (processedNode.children && processedNode.children.length > 0) {
                    processedNode.children = processMenuTree(processedNode.children, isCurrentNodeCategoryParent);
                }

                // If this is a static page link, preserve it as a page and do not mutate
                if (processedNode.type === 'page') {
                    return processedNode;
                }

                if (isUnderCategoryParent) {
                    const originalTemplateId = processedNode.template_id;

                    const matchingTemplates = allTemplates.filter(t => {
                        if (assignedTemplateIds.has(t.id)) return false;

                        const isIdMatch = originalTemplateId && (t.id === originalTemplateId || t.template_id === originalTemplateId);
                        const isSubmenuIdMatch = t.menu_item_id === processedNode.id;
                        const matched = isIdMatch || isSubmenuIdMatch;

                        return matched;
                    });

                    if (matchingTemplates.length > 0) {
                        matchingTemplates.forEach(t => {
                            assignedTemplateIds.add(t.id);
                        });

                        const templateChildren = matchingTemplates.map(t => ({
                            id: `dynamic-tpl-${t.id}`,
                            label: t.name,
                            url: `editor?template=${t.id}`,
                            icon: '📄',
                            type: 'template',
                            template_id: t.id,
                            children: []
                        }));

                        processedNode.children = [...(processedNode.children || []), ...templateChildren];

                        // If node has multiple child templates, make it a dropdown
                        if (processedNode.children.length > 1) {
                            processedNode.type = 'dropdown';
                            processedNode.url = '#';
                            processedNode.template_id = null;
                        }
                    }
                }

                return processedNode;
            });
        };

        return processMenuTree(menuItems);
    }, [menuItems, allTemplates]);

    const docServicesMenuItem = useMemo(() => {
        return dynamicMenuItems.find(item => (item.label || '').toLowerCase().includes('document services'));
    }, [dynamicMenuItems]);

    const activeTemplate = useMemo(() => {
        return allTemplates.find(t => String(t.id) === String(activeTemplateId) || String(t.numeric_id) === String(activeTemplateId) || String(t.template_id) === String(activeTemplateId));
    }, [allTemplates, activeTemplateId]);

    const handleRoleChange = (newRole) => {
        if (newRole === 'admin' && !isAdminUser) {
            setRole('user');
            localStorage.setItem('appRole', 'user');
            return;
        }
        setRole(newRole);
        localStorage.setItem('appRole', newRole);
    };

    return (
        <div className="app-wrapper flex flex-col h-screen overflow-hidden bg-slate-50 font-gujarati">
            <GovHeader
                menuItems={dynamicMenuItems}
                currentUser={currentUser}
                user={user}
                role={role}
                currentView={currentView}
                onRoleChange={handleRoleChange}
                onLoginClick={(context) => {
                    const isExplicitContext = context && typeof context === 'object' && !context.nativeEvent && context.reason;
                    setAuthModalContext(isExplicitContext ? context : { reason: 'header_login' });
                    setIsAuthModalOpen(true);
                }}
                onLogout={async () => {
                    try {
                        await window.apiFetch('/api/logout', { method: 'POST' });
                    } catch (e) {
                        console.warn("Failed to log logout", e);
                    }
                    if (window.SessionManager) window.SessionManager.clearAll();
                    setCurrentUser(null);
                    setAuthToken(null);
                    setIsAdminUser(false);
                    setRole('user');
                    setIsAdminPanelOpen(false);
                    setIsUserProfileOpen(false);
                    setIsViewingWallet(false);
                    setIsViewingDrafts(false);
                    setUserCredits(null);
                    setIsAuthHydrated(true);
                    localStorage.removeItem('currentUser');
                    localStorage.removeItem('authToken');
                    localStorage.removeItem('isAdminUser');
                    localStorage.setItem('appRole', 'user');
                }}
                onAdminPanelOpen={() => setIsAdminPanelOpen(true)}
                onProfileOpen={() => setIsUserProfileOpen(true)}
                onNavigate={handleNavigate}
                userCredits={userCredits}
                refreshCredits={refreshCredits}
                isAuthHydrated={isAuthHydrated}
                authLoading={!isAuthHydrated}
            />

            <main className="flex flex-1 overflow-hidden bg-slate-100">
                <div className="flex-1 flex overflow-hidden">
                    {currentView === 'home' && (
                        <div className="flex-1 overflow-y-auto">
                            <HomePage
                                currentUser={currentUser}
                                onNavigate={handleNavigate}
                                onLogin={(context) => {
                                    setAuthModalContext(context || null);
                                    setIsAuthModalOpen(true);
                                }}
                                templates={allTemplates}
                                isAuthHydrated={isAuthHydrated}
                            />
                        </div>
                    )}
                    {currentView === 'privacy-policy' && (
                        <div className="flex-1 overflow-y-auto">
                            <PrivacyPolicyPage onNavigate={handleNavigate} />
                        </div>
                    )}
                    {currentView === 'terms-of-service' && (
                        <div className="flex-1 overflow-y-auto">
                            <TermsOfServicePage onNavigate={handleNavigate} />
                        </div>
                    )}
                    {currentView === 'template-landing' && (
                        <div className="flex-1 overflow-y-auto">
                            <TemplateLandingPage
                                templateSlug={currentTemplateSlug}
                                templates={allTemplates}
                                isTemplatesLoading={isTemplatesLoading}
                                onNavigate={handleNavigate}
                                onLogin={(context) => {
                                    setAuthModalContext(context || null);
                                    setIsAuthModalOpen(true);
                                }}
                                currentUser={currentUser}
                            />
                        </div>
                    )}
                    {currentView === 'page' && (
                        <div className="flex-1 overflow-y-auto">
                            <StaticPageView slug={currentPageSlug} onNavigate={handleNavigate} />
                        </div>
                    )}
                    {currentView === 'jantri' && (
                        <div className="flex-1 overflow-y-auto">
                            <JantriCustomerView onNavigate={handleNavigate} />
                        </div>
                    )}
                    {currentView === 'document-services' && (
                        <div className="flex-1 overflow-y-auto">
                            <React.Suspense fallback={<LazyFallback />}>
                                <LazyDocumentServicesPage
                                    menuItem={docServicesMenuItem}
                                    allTemplates={allTemplates}
                                    onSelectTemplate={(templateId, initialData) => {
                                        const currentSnapshot = {
                                            view: 'document-services',
                                            slug: '',
                                            templateSlug: '',
                                            templateId: ''
                                        };
                                        viewHistoryRef.current.push(currentSnapshot);
                                        setCurrentView('editor');
                                        setCurrentPageSlug('');
                                        setCurrentTemplateSlug('');
                                        if (window.location.pathname !== '/') {
                                            window.history.pushState({ view: 'editor', templateId }, '', '/');
                                        }
                                        handleTemplateSelect(templateId, initialData);
                                    }}
                                    onNavigate={handleNavigate}
                                />
                            </React.Suspense>
                        </div>
                    )}
                    {currentView === 'editor' && (
                        <React.Suspense fallback={<EditorSkeletonFallback />}>
                            <div
                                ref={editorContainerRef}
                                className="flex flex-col lg:flex-row flex-1 h-full min-h-0 w-full overflow-hidden bg-slate-100 relative"
                            >
                                {/* Mobile & Tablet Segmented Switcher (< 1024px) */}
                                <div
                                    className="lg:hidden flex items-center gap-1.5 px-3 py-2 bg-white border-b border-slate-200 flex-shrink-0 z-30 shadow-sm"
                                    role="tablist"
                                    aria-label="Editor View Switcher"
                                >
                                    <button
                                        id="btn-mobile-tab-form"
                                        type="button"
                                        role="tab"
                                        aria-selected={mobileEditorTab === 'form'}
                                        onClick={() => setMobileEditorTab('form')}
                                        className={`flex-1 min-h-[44px] py-2 px-2 sm:px-3 rounded-xl text-xs font-black tracking-wide whitespace-nowrap transition-all flex items-center justify-center gap-1.5 ${
                                            mobileEditorTab === 'form'
                                                ? 'bg-blue-600 text-white shadow-sm'
                                                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                                        }`}
                                    >
                                        <span aria-hidden="true">📝</span>
                                        <span>ફોર્મ (Form)</span>
                                    </button>
                                    <button
                                        id="btn-mobile-tab-preview"
                                        type="button"
                                        role="tab"
                                        aria-selected={mobileEditorTab === 'preview'}
                                        onClick={() => setMobileEditorTab('preview')}
                                        className={`flex-1 min-h-[44px] py-2 px-2 sm:px-3 rounded-xl text-xs font-black tracking-wide whitespace-nowrap transition-all flex items-center justify-center gap-1.5 ${
                                            mobileEditorTab === 'preview'
                                                ? 'bg-blue-600 text-white shadow-sm'
                                                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                                        }`}
                                    >
                                        <span aria-hidden="true">📄</span>
                                        <span>પ્રિવ્યૂ (Preview)</span>
                                    </button>
                                </div>

                                {/* Left: Form Panel (Default 38%, adjustable 38% - 60% on desktop) */}
                                <div
                                    id="editor-form-pane"
                                    style={isDesktop ? { width: `${splitRatio}%`, flex: `0 0 ${splitRatio}%` } : {}}
                                    className={`${mobileEditorTab === 'form' ? 'flex' : 'hidden'} lg:flex w-full lg:flex-shrink-0 flex-1 lg:flex-none lg:h-full min-h-0 min-w-0 bg-white shadow-xl z-20 overflow-y-auto custom-scrollbar flex-col`}
                                >
                                    <LazyFormPanel
                                        templates={allTemplates}
                                        activeTemplateId={activeTemplateId}
                                        onTemplateChange={handleTemplateSelect}
                                        data={data}
                                        setData={handleFormSetData}
                                        hasUserEdited={hasUserEdited}
                                        isDemoDataLoaded={isDemoDataLoaded}
                                        onEditTemplate={() => { setEditingTemplate({ ...activeTemplate }); setIsTemplateEditorOpen(true); }}
                                        onNewTemplate={openNewTemplateEditor}
                                        role={role}
                                        isLocked={isLocked}
                                        trackingId={trackingId}
                                        onSaveDraft={handleSaveDraft}
                                        onFinalSubmit={handleFinalSubmit}
                                        isSavingDraft={isSavingDraft}
                                        draftError={draftError}
                                        templateLoadError={templateLoadError}
                                        isDownloading={isDownloading}
                                        setIsDownloading={setIsDownloading}
                                        isFinalizing={isFinalizing}
                                        userCredits={userCredits}
                                        isLoggedIn={Boolean(currentUser && authToken)}
                                        onLogin={(context) => {
                                            setAuthModalContext(context || null);
                                            setIsAuthModalOpen(true);
                                        }}
                                        onNewDocument={handleNewDocument}
                                        onOpenWallet={() => setIsViewingWallet(true)}
                                        onNavigate={handleNavigate}
                                    />
                                </div>

                                {/* Draggable Divider (Desktop >= 1024px) */}
                                <div
                                    id="editor-drag-divider"
                                    role="separator"
                                    tabIndex={0}
                                    aria-orientation="vertical"
                                    aria-label="Resize Form and Preview panels"
                                    aria-valuenow={Math.round(splitRatio)}
                                    aria-valuemin={MIN_SPLIT_RATIO}
                                    aria-valuemax={MAX_SPLIT_RATIO}
                                    onKeyDown={handleDividerKeyDown}
                                    onMouseDown={(e) => {
                                        e.preventDefault();
                                        setIsDraggingSplit(true);
                                    }}
                                    onTouchStart={() => {
                                        setIsDraggingSplit(true);
                                    }}
                                    className={`hidden lg:flex flex-col items-center justify-center relative w-3.5 -mx-1.5 z-30 cursor-col-resize transition-all select-none group focus:outline-none focus:ring-2 focus:ring-blue-500 shrink-0 ${
                                        isDraggingSplit ? 'bg-blue-600/20' : 'bg-transparent hover:bg-blue-500/10'
                                    }`}
                                    title="Drag to resize panels (Arrow keys to adjust, Enter or click to reset to 38:62)"
                                >
                                    {/* Visual separator line */}
                                    <div className={`w-[2px] h-full transition-colors ${
                                        isDraggingSplit ? 'bg-blue-600' : 'bg-slate-200 group-hover:bg-blue-400 group-focus:bg-blue-500'
                                    }`} />

                                    {/* Center Grab Handle with Grip dots */}
                                    <div className={`absolute top-1/2 -translate-y-1/2 flex flex-col items-center justify-center py-3.5 px-1 rounded-full border shadow-sm transition-all pointer-events-none ${
                                        isDraggingSplit
                                            ? 'bg-blue-600 text-white border-blue-600 shadow-md scale-110'
                                             : 'bg-white text-slate-400 group-hover:text-blue-600 group-hover:border-blue-300 border-slate-200 group-hover:shadow-md'
                                    }`}>
                                        <div className="flex flex-col gap-0.5">
                                            <span className="w-1 h-1 rounded-full bg-current"></span>
                                            <span className="w-1 h-1 rounded-full bg-current"></span>
                                            <span className="w-1 h-1 rounded-full bg-current"></span>
                                            <span className="w-1 h-1 rounded-full bg-current"></span>
                                        </div>
                                    </div>

                                    {/* Floating Reset Control / Live Ratio Pill */}
                                    <div className="absolute top-3 opacity-0 group-hover:opacity-100 group-focus:opacity-100 transition-opacity pointer-events-auto">
                                        <button
                                            id="btn-reset-split-layout"
                                            type="button"
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                handleResetSplit();
                                            }}
                                            title="Reset layout to 38:62 (લેઆઉટ રીસેટ કરો)"
                                            aria-label="Reset layout to 38:62 split"
                                            className="px-2 py-0.5 bg-white hover:bg-blue-50 text-slate-700 hover:text-blue-700 border border-slate-300 rounded-full text-[10px] font-black shadow-md flex items-center gap-1 whitespace-nowrap cursor-pointer transition active:scale-95"
                                        >
                                            <span>↺</span>
                                            <span>{Math.round(splitRatio)}:{Math.round(100 - splitRatio)}</span>
                                            <span className="text-[9px] text-blue-600 font-bold ml-0.5">Reset</span>
                                        </button>
                                    </div>
                                </div>

                                {/* Right: DOCX Preview Panel (Default 62%, adjustable 40% - 62% on desktop) */}
                                <div
                                    id="editor-preview-pane"
                                    style={isDesktop ? { width: `${100 - splitRatio}%`, flex: '1 1 0%' } : {}}
                                    className={`${mobileEditorTab === 'preview' ? 'flex' : 'hidden'} lg:flex flex-1 w-full min-w-0 min-h-0 h-full overflow-hidden flex-col`}
                                >
                                    <LazyDocumentPreview
                                        template={activeTemplate}
                                        data={data}
                                        printRef={printRef}
                                        pageSize={activeTemplate?.pageSize || 'A4'}
                                        templateId={activeTemplate?.template_id || activeTemplateId}
                                        isDownloading={isDownloading}
                                        setIsDownloading={setIsDownloading}
                                        allTemplates={allTemplates}
                                        isLoggedIn={Boolean(currentUser && authToken)}
                                        onLogin={(context) => {
                                            setAuthModalContext(context || null);
                                            setIsAuthModalOpen(true);
                                        }}
                                        onResetSplitLayout={handleResetSplit}
                                        splitRatio={splitRatio}
                                    />
                                </div>
                            </div>
                        </React.Suspense>
                    )}
                </div>
            </main>

            <React.Suspense fallback={<LazyFallback />}>
                {isTemplateEditorOpen && (
                    <LazyTemplateEditorModal
                        isOpen={isTemplateEditorOpen}
                        token={authToken}
                        template={editingTemplate || { id: 'temp', name: '', content: '', fields: {}, fieldOrder: [] }}
                        onSave={handleTemplateSave}
                        onClose={() => setIsTemplateEditorOpen(false)}
                    />
                )}
            </React.Suspense>

            <React.Suspense fallback={<LazyFallback />}>
                {isViewingWallet && (
                    <LazyWalletDashboard
                        onClose={() => setIsViewingWallet(false)}
                        token={authToken}
                        userCredits={userCredits}
                        refreshCredits={refreshCredits}
                    />
                )}
            </React.Suspense>

            <React.Suspense fallback={<LazyFallback />}>
                {isViewingDrafts && (
                    <LazyMyDocumentsModal
                        onClose={() => setIsViewingDrafts(false)}
                        token={authToken}
                        templates={allTemplates}
                        isDownloading={isDownloading}
                        setIsDownloading={setIsDownloading}
                        onSelectDraft={(draft) => {
                            if (draft.is_locked) {
                                showToast("This document is finalized and cannot be edited.", "error");
                                return;
                            }
                            try {
                                const draftData = JSON.parse(draft.data_json);
                                const tId = draftData.template_id || activeTemplateId;

                                // Save the CURRENT states of the ACTIVE template before loading the draft
                                if (activeTemplateId) {
                                    window.SessionManager.saveSession(activeTemplateId, { data, trackingId, isLocked });
                                }

                                skipRecoveryRef.current = true;

                                if (window.DraftCacheManager) {
                                    window.DraftCacheManager.save(tId, draftData, draft.tracking_id, draft.is_locked, currentUser);
                                } else {
                                    localStorage.setItem(`temp_draft_${tId}`, draft.data_json);
                                    if (draft.tracking_id) {
                                        localStorage.setItem(`temp_tracking_id_${tId}`, draft.tracking_id);
                                    } else {
                                        localStorage.removeItem(`temp_tracking_id_${tId}`);
                                    }
                                    localStorage.setItem(`temp_locked_${tId}`, String(draft.is_locked));
                                }

                                // Overwrite/register the session in SessionManager
                                window.SessionManager.saveSession(tId, { data: draftData, trackingId: draft.tracking_id, isLocked: draft.is_locked });

                                setActiveTemplateId(tId);
                                setData(draftData);
                                setTrackingId(draft.tracking_id);
                                setIsLocked(draft.is_locked);
                                setIsViewingDrafts(false);
                                setCurrentView('editor');
                                window.scrollTo({ top: 0, behavior: 'smooth' });
                                showToast("Draft loaded successfully", "success");
                            } catch (e) {
                                console.error("Error loading draft", e);
                                showToast("Error loading draft", "error");
                            }
                        }}
                        onDraftDeleted={(deletedId, templateId) => {
                            const targetTemplateId = templateId || activeTemplateId;

                            window.SessionManager.clearSession(targetTemplateId);

                            if (window.DraftCacheManager) {
                                window.DraftCacheManager.clear(targetTemplateId, currentUser);
                            } else {
                                localStorage.removeItem(`temp_draft_${targetTemplateId}`);
                                localStorage.removeItem(`temp_tracking_id_${targetTemplateId}`);
                                localStorage.removeItem(`temp_locked_${targetTemplateId}`);
                            }

                            if (trackingId === deletedId) {
                                setTrackingId(null);
                                setIsLocked(false);
                                const activeTemplate = allTemplates.find(t => t.id === targetTemplateId);
                                setData(getTemplateEmptyState(activeTemplate, false));
                                if (window.DraftCacheManager) {
                                    window.DraftCacheManager.clear(targetTemplateId, currentUser);
                                }
                            }
                        }}
                    />
                )}
            </React.Suspense>

            {isAuthModalOpen && (
                <AuthModal
                    initialToken={(() => {
                        try {
                            const p = new URLSearchParams(window.location.search);
                            return p.get('reset_token') || p.get('token') || '';
                        } catch { return ''; }
                    })()}
                    initialView={(() => {
                        try {
                            const p = new URLSearchParams(window.location.search);
                            return (p.get('reset_token') || p.get('token')) ? 'forgot-reset' : 'login';
                        } catch { return 'login'; }
                    })()}
                    authContext={authModalContext}
                    onClose={() => {
                        setIsAuthModalOpen(false);
                        setAuthModalContext(null);
                    }}
                    onLoginSuccess={(username, token, isAdmin) => {
                        setCurrentUser(username); setAuthToken(token); setIsAdminUser(isAdmin);
                        setRole(isAdmin ? 'admin' : 'user');
                        setIsAuthHydrated(true);
                        localStorage.setItem('currentUser', username);
                        localStorage.setItem('authToken', token);
                        localStorage.setItem('isAdminUser', String(isAdmin));
                        localStorage.setItem('appRole', isAdmin ? 'admin' : 'user');
                        setIsAuthModalOpen(false);
                        if (authModalContext && authModalContext.postLoginAction === 'open_my_docs') {
                            setIsViewingDrafts(true);
                        }
                        setAuthModalContext(null);
                    }}
                />
            )}

            <React.Suspense fallback={<LazyFallback />}>
                {isAdminPanelOpen && user && user.is_admin === true && (
                    <LazyAdminPanel
                        onClose={() => setIsAdminPanelOpen(false)}
                        currentUser={currentUser}
                        tab={adminPanelTab}
                        setTab={setAdminPanelTab}
                        templates={templates}
                        dbTemplates={dbTpls}
                        isLoadingTemplates={isTemplatesLoading}
                        onEditTemplate={(t) => { setEditingTemplate({ ...t }); setIsTemplateEditorOpen(true); }}
                        onNewTemplate={() => { openNewTemplateEditor(); setIsTemplateEditorOpen(true); }}
                        onDeleteLocalTemplate={(id) => setTemplates(prev => prev.filter(t => t.id !== id))}
                        onMenuUpdate={refreshMenu}
                        onTemplatesUpdate={refreshTemplates}
                    />
                )}
            </React.Suspense>

            <React.Suspense fallback={<LazyFallback />}>
                {isDocServicesPanelOpen && (
                    <LazyDocumentServicesPanel
                        isOpen={isDocServicesPanelOpen}
                        onClose={() => setIsDocServicesPanelOpen(false)}
                        menuItem={docServicesMenuItem}
                        allTemplates={allTemplates}
                        onSelectTemplate={(templateId, initialData) => {
                            setCurrentView('editor');
                            setCurrentPageSlug('');
                            handleTemplateSelect(templateId, initialData);
                        }}
                    />
                )}
            </React.Suspense>

            <React.Suspense fallback={<LazyFallback />}>
                {isUserProfileOpen && (
                    <LazyUserProfileModal
                        isOpen={isUserProfileOpen}
                        onClose={() => setIsUserProfileOpen(false)}
                        onUserUpdated={(updatedUser) => {
                            if (updatedUser.username && updatedUser.username !== currentUser) {
                                setCurrentUser(updatedUser.username);
                            }
                            showToast("પ્રોફાઇલ સફળતાપૂર્વક અપડેટ થઈ ગઈ છે (Profile updated successfully)", "success");
                        }}
                    />
                )}
            </React.Suspense>

            <CustomDialogContainer />

            {toast && (
                <div className={`fixed bottom-5 right-5 z-50 flex items-center gap-3 px-6 py-4 rounded-2xl shadow-2xl border transition-all duration-300 animate-fade-in
                    ${toast.type === 'success'
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                        : 'bg-rose-50 border-rose-200 text-rose-800'
                    }`}
                >
                    <span className="text-xl">{toast.type === 'success' ? '✅' : '⚠️'}</span>
                    <span className="font-bold text-sm">{toast.message}</span>
                </div>
            )}
        </div>
    );
};

export default App;

