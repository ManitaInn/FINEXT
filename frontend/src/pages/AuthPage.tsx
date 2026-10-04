import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, LoaderCircle } from "lucide-react";

import { api, type AuthResponse, type BusinessCreate } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "../components/Notice";

interface AuthPageProps {
  onAuthenticated: (response: AuthResponse) => void;
  initialMode?: "signup" | "login";
  onBack?: () => void;
}

const EMPTY_BUSINESS: BusinessCreate = {
  business_name: "",
  owner_name: "",
  contact: "",
  business_type: "retail",
  location: "",
  years_of_operation: 0,
  registration_status: "unregistered",
  registration_number: "",
  main_products_services: "",
};

export default function AuthPage({ onAuthenticated, initialMode = "signup", onBack }: AuthPageProps) {
  const [mode, setMode] = useState<"signup" | "login">(initialMode);
  // Signup is split in two: 1 = login details, 2 = business details.
  // Login mode only ever uses step 1.
  const [step, setStep] = useState<1 | 2>(1);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [business, setBusiness] = useState<BusinessCreate>(EMPTY_BUSINESS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSignup = mode === "signup";
  const onBusinessStep = isSignup && step === 2;

  function updateBusiness(field: keyof BusinessCreate, value: string | number) {
    setBusiness((current) => ({ ...current, [field]: value }));
  }

  function handleBack() {
    setError(null);
    if (onBusinessStep) {
      // State lives in this component, so everything typed in step 1 is kept.
      setStep(1);
    } else {
      onBack?.();
    }
  }

  function switchMode() {
    setMode(isSignup ? "login" : "signup");
    setStep(1);
    setError(null);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    // Step 1 of signup: validate, then move on. Nothing is sent to the API yet.
    if (isSignup && step === 1) {
      if (password !== confirmPassword) {
        setError("Those passwords do not match. Check them and try again.");
        return;
      }
      setStep(2);
      return;
    }

    setBusy(true);
    try {
      const response = isSignup
        ? await api.signup({
            email,
            password,
            business: {
              ...business,
              registration_number: business.registration_number || null,
              main_products_services: business.main_products_services || null,
            },
          })
        : await api.login({ email, password });
      onAuthenticated(response);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  const eyebrow = !isSignup ? "ACCOUNT ACCESS" : `ACCOUNT SETUP · STEP ${step} OF 2`;
  const heading = !isSignup ? "Welcome back" : step === 1 ? "Create your account" : "Tell us about your business";
  const subheading = !isSignup
    ? "Sign in to continue to your business workspace."
    : step === 1
      ? "Start with your login details. Your business details come next."
      : "These details will be saved to your business profile, then you can set its starting balances.";
  const submitLabel = !isSignup ? "Sign in" : step === 1 ? "Continue" : "Create account and business";

  return (
    <main className="auth-page">
      <div className="auth-intro">
        <a className="auth-brand" href="#home">FINEXT<small>SME FINANCE</small></a>
        {onBack || onBusinessStep ? (
          <button className="button button-quiet auth-back" type="button" onClick={handleBack}>
            <ArrowLeft size={15} /> Back
          </button>
        ) : null}
        <div className="auth-heading">
          <span className="eyebrow">{eyebrow}</span>
          <h1>{heading}</h1>
          <p>{subheading}</p>
        </div>
      </div>
      <section className={`surface auth-surface ${isSignup ? "" : "auth-surface-login"}`}>

        <form className={`form-grid auth-form ${isSignup ? "" : "auth-form-login"}`} onSubmit={submit}>
          {!onBusinessStep ? (
            <>
              <label className="field"><span>Email address</span><input autoComplete="email" required type="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label>
              <label className="field"><span>Password{isSignup ? " (at least 12 characters)" : ""}</span><input autoComplete={isSignup ? "new-password" : "current-password"} minLength={isSignup ? 12 : 1} maxLength={128} required type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
              {isSignup ? <label className="field"><span>Confirm password</span><input autoComplete="new-password" minLength={12} maxLength={128} required type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label> : null}
            </>
          ) : (
            <>
              <label className="field"><span>Business name</span><input autoFocus maxLength={160} required value={business.business_name} onChange={(event) => updateBusiness("business_name", event.target.value)} /></label>
              <label className="field"><span>Owner name</span><input maxLength={160} required value={business.owner_name} onChange={(event) => updateBusiness("owner_name", event.target.value)} /></label>
              <label className="field"><span>Phone or email</span><input maxLength={160} required value={business.contact} onChange={(event) => updateBusiness("contact", event.target.value)} /></label>
              <label className="field"><span>Business category</span><input maxLength={120} required value={business.business_type} onChange={(event) => updateBusiness("business_type", event.target.value)} /></label>
              <label className="field"><span>Location</span><input maxLength={160} required value={business.location} onChange={(event) => updateBusiness("location", event.target.value)} /></label>
              <label className="field"><span>Years operating</span><input min="0" step="1" required type="number" value={business.years_of_operation} onChange={(event) => updateBusiness("years_of_operation", Number(event.target.value))} /></label>
              <label className="field"><span>Registration status</span><select value={business.registration_status} onChange={(event) => updateBusiness("registration_status", event.target.value)}><option value="unregistered">Unregistered</option><option value="registered">Registered</option></select></label>
              {business.registration_status === "registered" ? <label className="field"><span>Registration number</span><input value={business.registration_number ?? ""} onChange={(event) => updateBusiness("registration_number", event.target.value)} /></label> : null}
              <label className="field field-wide"><span>Main products or services</span><textarea rows={2} value={business.main_products_services ?? ""} onChange={(event) => updateBusiness("main_products_services", event.target.value)} /></label>
            </>
          )}

          <div className="field-wide">
            {error ? <Notice kind="error">{error}</Notice> : null}
            <button className="button button-primary full-button auth-submit" disabled={busy} type="submit">
              {busy ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}
              {submitLabel}
            </button>
          </div>
        </form>

        <p className="auth-switch">
          {isSignup ? "Already have an account? " : "New to FINEXT? "}
          <button type="button" className="link-button" onClick={switchMode}>
            {isSignup ? "Log in" : "Set up your business"}
          </button>
        </p>

      </section>
    </main>
  );
}