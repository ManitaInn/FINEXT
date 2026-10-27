import { useEffect, useState } from "react";
import {
  Building2,
  CalendarCheck,
  FileText,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  ReceiptText,
  ShieldCheck,
  ShieldAlert,
  Wallet,
  X,
} from "lucide-react";

import WelcomePage from "./pages/WelcomePage";
import LoadingState from "./components/LoadingState";
import Notice from "./components/Notice";
import SyncBanner from "./components/SyncBanner";

import { api, SESSION_TOKEN_KEY, type AuthContext, type AuthResponse, type BusinessWorkspace } from "./lib/api";
import { describeError } from "./lib/errors";
import {
  AuthPage,
  BalancesPage,
  BookkeepingPage,
  BusinessProfilePage,
  OpeningPositionPage,
  RiskDashboardPage,
  StatementsPage,
  MonthEndPage,
  PlatformPolicyPage,
} from "./pages";


type PageKey = "balances" | "bookkeeping" | "statements" | "month-end" | "risk" | "profile" | "opening" | "policy";

const NAV_ITEMS: { key: PageKey; label: string; icon: typeof LayoutDashboard; group: "workspace" | "setup" }[] = [
  { key: "balances", label: "Overview", icon: LayoutDashboard, group: "workspace" },
  { key: "bookkeeping", label: "Bookkeeping", icon: ReceiptText, group: "workspace" },
  { key: "statements", label: "Statements", icon: FileText, group: "workspace" },
  { key: "month-end", label: "Month-end close", icon: CalendarCheck, group: "workspace" },
  { key: "risk", label: "Risk dashboard", icon: ShieldAlert, group: "workspace" },
  { key: "opening", label: "Starting balances", icon: Wallet, group: "setup" },
  { key: "profile", label: "Business profile", icon: Building2, group: "setup" },
  { key: "policy", label: "Platform policy", icon: ShieldCheck, group: "setup" },
];

export default function App() {
  const [activePage, setActivePage] = useState<PageKey>("balances");
  const [authContext, setAuthContext] = useState<AuthContext | null>(null);
  const [businesses, setBusinesses] = useState<BusinessWorkspace[]>([]);
  const [businessListError, setBusinessListError] = useState<string | null>(null);
  const [sessionChecked, setSessionChecked] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => localStorage.getItem("finext.sidebarCollapsed") === "true",
  );
  const business = authContext?.business ?? null;
  const [entryView, setEntryView] = useState<"welcome" | "auth" | "policy">("welcome");
  const [authMode, setAuthMode] = useState<"signup" | "login">("signup");

  useEffect(() => {
    localStorage.setItem("finext.sidebarCollapsed", String(sidebarCollapsed));
  }, [sidebarCollapsed]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setMobileNavOpen(false);
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [mobileNavOpen]);

  useEffect(() => {
    if (!authContext) {
      setBusinesses([]);
      setBusinessListError(null);
      return;
    }

    let current = true;
    const userId = authContext.user.id;
    api.listBusinesses()
      .then((items) => {
        if (!current) return;
        setBusinesses(items);
        const savedBusinessId = sessionStorage.getItem("finext.activeBusinessId");
        const selected = items.find((item) => item.id === savedBusinessId)
          ?? items.find((item) => item.id === authContext.business.id)
          ?? items[0];
        if (selected) {
          sessionStorage.setItem("finext.activeBusinessId", selected.id);
          setAuthContext((previous) => previous?.user.id === userId
            ? {
                ...previous,
                business: selected,
                has_opening_position: selected.has_opening_position,
              }
            : previous);
          setActivePage(selected.has_opening_position ? "balances" : "opening");
        }
      })
      .catch((cause: unknown) => {
        if (current) setBusinessListError(describeError(cause));
      });

    return () => {
      current = false;
    };
  }, [authContext?.user.id]);

  useEffect(() => {
    let current = true;
    if (!sessionStorage.getItem(SESSION_TOKEN_KEY)) {
      setSessionChecked(true);
      return () => { current = false; };
    }
    api.me()
      .then((result) => {
        if (!current) return;
        setAuthContext(result);
        setActivePage(result.has_opening_position ? "balances" : "opening");
      })
      .catch(() => {
        if (!current) return;
        sessionStorage.removeItem(SESSION_TOKEN_KEY);
        setAuthContext(null);
      })
      .finally(() => {
        if (current) setSessionChecked(true);
      });
    return () => { current = false; };
  }, []);

  function handleAuthenticated(response: AuthResponse) {
    sessionStorage.setItem(SESSION_TOKEN_KEY, response.access_token);
    setAuthContext({
      user: response.user,
      business: response.business,
      has_opening_position: response.has_opening_position,
    });
    setActivePage(response.has_opening_position ? "balances" : "opening");
  }

  async function logout() {
    await api.logout().catch(() => null);
    sessionStorage.removeItem(SESSION_TOKEN_KEY);
    sessionStorage.removeItem("finext.activeBusinessId");
    setBusinesses([]);
    setAuthContext(null);
    setActivePage("balances");
    setMobileNavOpen(false);
    setEntryView("welcome");
  }

  function completeOpeningSetup() {
    setAuthContext((current) => current ? { ...current, has_opening_position: true } : current);
    setBusinesses((current) => current.map((item) =>
      item.id === authContext?.business.id ? { ...item, has_opening_position: true } : item
    ));
    setActivePage("balances");
  }

  function selectBusiness(businessId: string) {
    const selected = businesses.find((item) => item.id === businessId);
    if (!selected) return;
    sessionStorage.setItem("finext.activeBusinessId", selected.id);
    setAuthContext((current) => current ? {
      ...current,
      business: selected,
      has_opening_position: selected.has_opening_position,
    } : current);
    setActivePage(selected.has_opening_position ? "balances" : "opening");
    setMobileNavOpen(false);
  }

  function renderPage() {
    if (!authContext) return null;
    if (!authContext.has_opening_position && activePage !== "profile" && activePage !== "policy") {
      return <OpeningPositionPage businessId={authContext.business.id} onComplete={completeOpeningSetup} />;
    }
    if (activePage === "profile") return <BusinessProfilePage business={authContext.business} email={authContext.user.email} onLogout={logout} />;
    if (activePage === "policy") return <PlatformPolicyPage onBack={() => setActivePage("balances")} backLabel="Back to overview" />;
    if (activePage === "opening") return <OpeningPositionPage businessId={authContext.business.id} onComplete={completeOpeningSetup} />;
    if (activePage === "bookkeeping") return <BookkeepingPage businessId={authContext.business.id} />;
    if (activePage === "statements") return <StatementsPage businessId={authContext.business.id} />;
    if (activePage === "month-end") return <MonthEndPage businessId={authContext.business.id} />;
    if (activePage === "risk") return <RiskDashboardPage businessId={authContext.business.id} />;
    return <BalancesPage businessId={authContext.business.id} />;
  }

  if (!sessionChecked) return <LoadingState label="Checking your account" variant="page" />;
  if (!authContext) {
    if (entryView === "policy") {
      return (
        <main className="page-content">
          <PlatformPolicyPage onBack={() => setEntryView("welcome")} backLabel="Back to welcome" />
        </main>
      );
    }
    return entryView === "welcome" ? (
      <WelcomePage
        onSetUp={() => { setAuthMode("signup"); setEntryView("auth"); }}
        onLogin={() => { setAuthMode("login"); setEntryView("auth"); }}
        onViewPolicy={() => setEntryView("policy")}
      />
    ) : (
      <AuthPage initialMode={authMode} onBack={() => setEntryView("welcome")} onAuthenticated={handleAuthenticated} />
    );
  }

  return (
    <div className={`app-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
      <aside className={`sidebar ${mobileNavOpen ? "sidebar-open" : ""}`} aria-label="Main sidebar">
        <div className="sidebar-top">
          <a className="brand" href="#home" title="FINEXT" onClick={(event) => { event.preventDefault(); setActivePage("balances"); setMobileNavOpen(false); }}>
            <Building2 className="brand-mark" size={20} aria-hidden="true" />
            <span className="brand-word">FINEXT<small>SME FINANCE</small></span>
          </a>
          <button
            className="icon-button sidebar-collapse-toggle"
            type="button"
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!sidebarCollapsed}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
          >
            {sidebarCollapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
          </button>
          <button
            className="icon-button sidebar-mobile-close"
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileNavOpen(false)}
          >
            <X size={20} />
          </button>
        </div>
        <div className="sidebar-business" title={business?.business_name ?? "Active business"}>
          <span className="sidebar-business-label">ACTIVE BUSINESS</span>
          <div className="business-switcher">
            <div className="business-avatar">{business?.business_name?.slice(0, 1).toUpperCase() ?? "—"}</div>
            <div className="business-switcher-copy">
              <strong>{business?.business_name}</strong>
              <span>{business?.business_type}</span>
            </div>
          </div>
          {businesses.length > 1 ? (
            <label className="business-select-label">
              SWITCH BUSINESS
              <select
                value={business?.id ?? ""}
                onChange={(event) => selectBusiness(event.target.value)}
                aria-label="Select active business"
              >
                {businesses.map((item) => (
                  <option key={item.id} value={item.id}>{item.business_name}</option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
        <nav className="primary-nav" aria-label="Main navigation">
          {authContext.has_opening_position ? (
            <>
              <span className="nav-label">WORKSPACE</span>
              {NAV_ITEMS.filter((item) => item.group === "workspace").map(({ key, label, icon: Icon }) => (
                <button className={`nav-link ${activePage === key ? "nav-link-active" : ""}`} key={key} type="button" aria-label={label} title={label} onClick={() => { setActivePage(key); setMobileNavOpen(false); }}>
                  <Icon size={18} strokeWidth={1.8} /><span>{label}</span>
                </button>
              ))}
            </>
          ) : null}
          <span className="nav-label nav-label-spaced">BUSINESS SETUP</span>
            {NAV_ITEMS.filter((item) =>
              item.group === "setup" &&
              (item.key !== "opening" || !authContext.has_opening_position)
            ).map(({ key, label, icon: Icon }) => (
              <button className={`nav-link ${activePage === key ? "nav-link-active" : ""}`} key={key} type="button" aria-label={label} title={label} onClick={() => { setActivePage(key); setMobileNavOpen(false); }}>
                <Icon size={18} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
        </nav>
      </aside>

      <main className="main-column">
        <header className="topbar">
          <button className="icon-button mobile-menu" type="button" aria-label={mobileNavOpen ? "Close navigation" : "Open navigation"} aria-expanded={mobileNavOpen} onClick={() => setMobileNavOpen((open) => !open)}>
            {mobileNavOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </header>
        <div className="page-content">
          <SyncBanner />
          {businessListError ? <Notice kind="error">{businessListError}</Notice> : null}
          {renderPage()}
        </div>
      </main>
      {mobileNavOpen ? <button className="mobile-scrim" aria-label="Close navigation" type="button" onClick={() => setMobileNavOpen(false)} /> : null}
    </div>
  );
}