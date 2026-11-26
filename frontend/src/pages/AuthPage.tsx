import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, Check, Eye, EyeOff, LoaderCircle } from "lucide-react";

import { api, type AuthResponse, type BusinessCreate } from "../lib/api";
import { INDUSTRIES, PROVINCES } from "../lib/businessOptions";
import { describeError } from "../lib/errors";
import { checkPassword } from "../lib/passwordPolicy";
import Notice from "../components/Notice";

interface AuthPageProps {
  onAuthenticated: (response: AuthResponse) => void;
  initialMode?: "signup" | "login";
  onBack?: () => void;
}

type BusinessForm = Omit<BusinessCreate, "years_of_operation" | "registration_status"> & {
  years_of_operation: string;
  registration_status: NonNullable<BusinessCreate["registration_status"]> | "";
};

const EMPTY_BUSINESS: BusinessForm = {
  business_name: "",
  owner_name: "",
  contact: "",
  business_type: "",
  location: "",
  years_of_operation: "",
  registration_status: "",
  registration_number: "",
  main_products_services: "",
};

export default function AuthPage({ onAuthenticated, initialMode = "signup", onBack }: AuthPageProps) {
  const [mode, setMode] = useState<"signup" | "login">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [signupStep, setSignupStep] = useState<1 | 2>(1);
  const [business, setBusiness] = useState<BusinessForm>(EMPTY_BUSINESS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSignup = mode === "signup";
  const passwordRules = checkPassword(password, email);
  const passwordOk = passwordRules.every((rule) => rule.met);

  function updateBusiness(field: keyof BusinessForm, value: string | number) {
    setBusiness((current) => ({ ...current, [field]: value }) as BusinessForm);
  }

  function handleBack() {
    setError(null);
    onBack?.();
  }

  function switchMode() {
    setMode(isSignup ? "login" : "signup");
    setSignupStep(1);
    setError(null);
  }

  function continueToBusinessDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!passwordOk) {
      setError("Your password doesn't meet all the requirements yet. Check the list under the password field.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Those passwords do not match. Check them and try again.");
      return;
    }
    setSignupStep(2);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    if (isSignup && password !== confirmPassword) {
      setError("Those passwords do not match. Check them and try again.");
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
              years_of_operation: Number(business.years_of_operation),
              registration_status: business.registration_status || "unregistered",
              business_sub_type: business.business_sub_type || null,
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

  const eyebrow = !isSignup ? "ACCOUNT ACCESS" : "ACCOUNT SETUP";
  const heading = !isSignup ? "Welcome back" : "Create your account";
  const subheading = !isSignup
    ? "Log in to continue to your business workspace."
    : "Set up your login and business profile together. You can add starting balances next.";
  const submitLabel = !isSignup ? "Log in" : "Create account and business";

  return (
    <main className={`auth-page ${isSignup ? "auth-page-signup" : ""}`}>
      <div className="auth-intro">
        <a className="auth-brand" href="#home" aria-label="FINEXT home"><img src="/finext-logo.png" alt="FINEXT" /></a>
        {onBack ? (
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
      <section className={`surface auth-surface ${isSignup ? "auth-surface-signup" : "auth-surface-login"}`}>

        <form className={`form-grid auth-form ${isSignup ? "" : "auth-form-login"}`} onSubmit={isSignup && signupStep === 1 ? continueToBusinessDetails : submit}>
          {isSignup ? (
            signupStep === 1 ? (
              <>
              <div className="auth-form-section">
                <h2>Owner details <span className="auth-step-count">Step 1 of 2</span></h2>
                <p>Set up your login and owner contact information.</p>
              </div>
              <label className="field"><span>Email address</span><input autoComplete="email" required type="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label>
              <label className="field"><span>Password</span><span className="password-input-wrap"><input autoComplete="new-password" minLength={12} maxLength={128} required aria-describedby="password-rules" type={showPassword ? "text" : "password"} value={password} onChange={(event) => setPassword(event.target.value)} /><button className="password-toggle" type="button" aria-label={showPassword ? "Hide password" : "Show password"} aria-pressed={showPassword} onClick={() => setShowPassword((visible) => !visible)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></span>
                {password ? (() => {
                  const core = passwordRules.filter((rule) => rule.core);
                  const metCount = core.filter((rule) => rule.met).length;
                  const missing = core.filter((rule) => !rule.met).map((rule) => rule.label);
                  const problem = passwordRules.find((rule) => !rule.core && !rule.met);
                  const tone = problem || metCount <= 2 ? "weak" : metCount < core.length ? "fair" : "strong";
                  return (
                    <span id="password-rules" className={`password-meter password-meter-${tone}`} aria-live="polite">
                      <span className="password-meter-bar" aria-hidden="true">
                        {core.map((rule, index) => <i key={rule.label} className={index < metCount ? "on" : ""} />)}
                      </span>
                      <small>
                        {problem
                          ? problem.label
                          : missing.length
                            ? `Still needed: ${missing.join(", ")}`
                            : <><Check size={13} aria-hidden /> Strong password</>}
                      </small>
                    </span>
                  );
                })() : null}
              </label>
              <label className="field"><span>Confirm password</span><span className="password-input-wrap"><input autoComplete="new-password" minLength={12} maxLength={128} required type={showConfirmPassword ? "text" : "password"} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /><button className="password-toggle" type="button" aria-label={showConfirmPassword ? "Hide confirm password" : "Show confirm password"} aria-pressed={showConfirmPassword} onClick={() => setShowConfirmPassword((visible) => !visible)}>{showConfirmPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></span></label>
              <label className="field"><span>Owner name</span><input autoComplete="name" maxLength={160} required value={business.owner_name} onChange={(event) => updateBusiness("owner_name", event.target.value)} /></label>
              <label className="field"><span>Owner contact (phone or email)</span><input autoComplete="tel" maxLength={160} required value={business.contact} onChange={(event) => updateBusiness("contact", event.target.value)} /></label>
              <div className="field-wide">
                {error ? <Notice kind="error">{error}</Notice> : null}
                <button className="button button-primary full-button auth-submit" type="submit">
                  Next: Business details <ArrowRight size={16} />
                </button>
              </div>
              </>
            ) : (
              <>
              <div className="auth-form-section">
                <h2>Business details <span className="auth-step-count">Step 2 of 2</span></h2>
                <p>Tell us about the business you are setting up.</p>
              </div>
              <label className="field"><span>Business name</span><input autoComplete="organization" maxLength={160} required value={business.business_name} onChange={(event) => updateBusiness("business_name", event.target.value)} /></label>
              <label className="field"><span>Industry</span>
                <select required value={business.business_type} onChange={(event) => updateBusiness("business_type", event.target.value)}>
                  <option value="" disabled>Select an industry</option>
                  {INDUSTRIES.map((industry) => <option key={industry}>{industry}</option>)}
                </select>
              </label>
              <label className="field"><span>Province / municipality</span>
                <select required value={business.location} onChange={(event) => updateBusiness("location", event.target.value)}>
                  <option value="" disabled>Select a province or municipality</option>
                  {PROVINCES.map((province) => <option key={province}>{province}</option>)}
                </select>
              </label>
              <label className="field"><span>Years operating</span><input min="0" step="1" placeholder="e.g. 2" required type="number" value={business.years_of_operation} onChange={(event) => updateBusiness("years_of_operation", event.target.value)} /></label>
              <label className="field"><span>Registration status</span><select required value={business.registration_status} onChange={(event) => updateBusiness("registration_status", event.target.value)}><option value="" disabled>Select status</option><option value="unregistered">Unregistered</option><option value="registered">Registered</option></select></label>
              {business.registration_status === "registered" ? <label className="field"><span>Registration number</span><input value={business.registration_number ?? ""} onChange={(event) => updateBusiness("registration_number", event.target.value)} /></label> : null}
              <label className="field field-wide"><span>Main products or services</span><textarea rows={2} value={business.main_products_services ?? ""} onChange={(event) => updateBusiness("main_products_services", event.target.value)} /></label>
              <div className="field-wide auth-step-actions">
                <button className="button button-secondary" type="button" onClick={() => { setError(null); setSignupStep(1); }}>
                  <ArrowLeft size={16} /> Back
                </button>
                {error ? <Notice kind="error">{error}</Notice> : null}
                <button className="button button-primary auth-submit" disabled={busy} type="submit">
                  {busy ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}
                  {submitLabel}
                </button>
              </div>
              </>
              )
            ) : (
            <>
              <div className="auth-form-section auth-login-section">
                <h2>Your login details</h2>
                <p>Use your FINEXT account email and password.</p>
              </div>
              <label className="field"><span>Email address</span><input autoComplete="email" required type="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label>
              <label className="field"><span>Password</span><span className="password-input-wrap"><input autoComplete="current-password" maxLength={128} required type={showPassword ? "text" : "password"} value={password} onChange={(event) => setPassword(event.target.value)} /><button className="password-toggle" type="button" aria-label={showPassword ? "Hide password" : "Show password"} aria-pressed={showPassword} onClick={() => setShowPassword((visible) => !visible)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></span></label>
            </>
          )}

          {!isSignup ? <div className="field-wide">
            {error ? <Notice kind="error">{error}</Notice> : null}
            <button className="button button-primary full-button auth-submit" disabled={busy} type="submit">
              {busy ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}
              {submitLabel}
            </button>
          </div> : null}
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
