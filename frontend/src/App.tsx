import { useEffect, useState } from "react";
import {
  Boxes,
  Building2,
  ChevronDown,
  LayoutDashboard,
  LoaderCircle,
  Menu,
  ReceiptText,
  Wallet,
} from "lucide-react";

import WelcomePage from "./pages/WelcomePage";

import { api, SESSION_TOKEN_KEY, type AuthContext, type AuthResponse } from "./lib/api";
import {
  AuthPage,
  BalancesPage,
  BookkeepingPage,
  BusinessProfilePage,
  InventoryPage,
  OpeningPositionPage,
} from "./pages";


type PageKey = "balances" | "bookkeeping" | "inventory" | "profile" | "opening";

const NAV_ITEMS: { key: PageKey; label: string; icon: typeof LayoutDashboard; group: "workspace" | "setup" }[] = [
  { key: "balances", label: "Overview", icon: LayoutDashboard, group: "workspace" },
  { key: "bookkeeping", label: "Bookkeeping", icon: ReceiptText, group: "workspace" },
  { key: "inventory", label: "Inventory", icon: Boxes, group: "workspace" },
  { key: "opening", label: "Starting balances", icon: Wallet, group: "setup" },
  { key: "profile", label: "Business profile", icon: Building2, group: "setup" },
];

export default function App() {
  const [activePage, setActivePage] = useState<PageKey>("balances");
  const [authContext, setAuthContext] = useState<AuthContext | null>(null);
  const [sessionChecked, setSessionChecked] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const business = authContext?.business ?? null;
  const [entryView, setEntryView] = useState<"welcome" | "auth">("welcome");
  const [authMode, setAuthMode] = useState<"signup" | "login">("signup");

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
    setAuthContext(null);
    setActivePage("balances");
    setMobileNavOpen(false);
    setEntryView("welcome");
  }

  function completeOpeningSetup() {
    setAuthContext((current) => current ? { ...current, has_opening_position: true } : current);
    setActivePage("balances");
  }

  function renderPage() {
    if (!authContext) return null;
    if (!authContext.has_opening_position && activePage !== "profile") {
      return <OpeningPositionPage businessId={authContext.business.id} onComplete={completeOpeningSetup} />;
    }
    if (activePage === "profile") return <BusinessProfilePage business={authContext.business} email={authContext.user.email} onLogout={logout} />;
    if (activePage === "opening") return <OpeningPositionPage businessId={authContext.business.id} onComplete={completeOpeningSetup} />;
    if (activePage === "bookkeeping") return <BookkeepingPage businessId={authContext.business.id} />;
    if (activePage === "inventory") return <InventoryPage businessId={authContext.business.id} />;
    return <BalancesPage businessId={authContext.business.id} />;
  }

  if (!sessionChecked) return <div className="loading-state"><LoaderCircle className="spin" /> Checking your account…</div>;
  if (!authContext) {
    return entryView === "welcome" ? (
      <WelcomePage
        onSetUp={() => { setAuthMode("signup"); setEntryView("auth"); }}
        onLogin={() => { setAuthMode("login"); setEntryView("auth"); }}
      />
    ) : (
      <AuthPage initialMode={authMode} onBack={() => setEntryView("welcome")} onAuthenticated={handleAuthenticated} />
    );
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileNavOpen ? "sidebar-open" : ""}`}>
        <a className="brand" href="#home" onClick={(event) => { event.preventDefault(); setActivePage("balances"); }}>
          <span className="brand-word">FINEXT<small>SME FINANCE</small></span>
        </a>
        <div className="sidebar-business">
          <span className="sidebar-business-label">ACTIVE BUSINESS</span>
          <div className="business-switcher">
            <div className="business-avatar">{business?.business_name?.slice(0, 1).toUpperCase() ?? "—"}</div>
            <div className="business-switcher-copy">
              <strong>{business?.business_name}</strong>
              <span>{business?.business_type}</span>
            </div>
            <ChevronDown size={15} />
          </div>
        </div>
        <nav className="primary-nav" aria-label="Main navigation">
          {authContext.has_opening_position ? (
            <>
              <span className="nav-label">WORKSPACE</span>
              {NAV_ITEMS.filter((item) =>
                item.group === "setup" &&
                (item.key !== "opening" || !authContext.has_opening_position)
              ).map(({ key, label, icon: Icon }) => (
                <button className={`nav-link ${activePage === key ? "nav-link-active" : ""}`} key={key} type="button" onClick={() => { setActivePage(key); setMobileNavOpen(false); }}>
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
              <button className={`nav-link ${activePage === key ? "nav-link-active" : ""}`} key={key} type="button" onClick={() => { setActivePage(key); setMobileNavOpen(false); }}>
                <Icon size={18} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
        </nav>
      </aside>

      <main className="main-column">
        <header className="topbar">
          <button className="icon-button mobile-menu" type="button" aria-label="Open navigation" onClick={() => setMobileNavOpen((open) => !open)}><Menu size={20} /></button>
        </header>
        <div className="page-content">{renderPage()}</div>
      </main>
      {mobileNavOpen ? <button className="mobile-scrim" aria-label="Close navigation" type="button" onClick={() => setMobileNavOpen(false)} /> : null}
    </div>
  );
}