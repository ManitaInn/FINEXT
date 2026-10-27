import { useEffect, useState, type FormEvent } from "react";
import {
  BadgeCheck,
  Briefcase,
  Building2,
  CalendarClock,
  CheckCircle2,
  Download,
  Eye,
  FileText,
  Languages,
  LoaderCircle,
  LogOut,
  MapPin,
  Package,
  Pencil,
  Phone,
  ShieldCheck,
  Tags,
  Trash2,
  Upload,
  User,
  X,
} from "lucide-react";

import { api, type Business, type BusinessDocument, type BusinessDocumentType, type BusinessProfileUpdate } from "../lib/api";
import { INDUSTRIES, PROVINCES } from "../lib/businessOptions";
import { askConfirm } from "../components/Dialog";
import { describeError } from "../lib/errors";
import { setPlainLanguage, usePlainLanguage } from "../lib/wording";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface BusinessProfilePageProps {
  business: Business;
  email: string;
  onBusinessUpdated: (business: Business) => void;
  onLogout: () => Promise<void>;
  onViewPolicy: () => void;
}

type ProfileForm = Omit<BusinessProfileUpdate, "years_of_operation" | "business_sub_type" | "registration_number" | "main_products_services"> & {
  years_of_operation: string;
  business_sub_type: string;
  registration_number: string;
  main_products_services: string;
};

function formFrom(business: Business): ProfileForm {
  return {
    business_name: business.business_name,
    owner_name: business.owner_name,
    contact: business.contact,
    business_type: business.business_type,
    business_sub_type: business.business_sub_type ?? "",
    location: business.location,
    registration_status: business.registration_status ?? "unregistered",
    registration_number: business.registration_number ?? "",
    years_of_operation: String(business.years_of_operation),
    main_products_services: business.main_products_services ?? "",
  };
}

/** Keeps a saved value selectable even when it is not one of today's choices. */
function withCurrent(options: string[], current: string): string[] {
  return current && !options.includes(current) ? [current, ...options] : options;
}

export default function BusinessProfilePage({ business, email, onBusinessUpdated, onLogout, onViewPolicy }: BusinessProfilePageProps) {
  const [busy, setBusy] = useState(false);
  const plainLanguage = usePlainLanguage();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<ProfileForm>(() => formFrom(business));
  const [saving, setSaving] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileNotice, setProfileNotice] = useState<string | null>(null);
  const [documents, setDocuments] = useState<BusinessDocument[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [documentError, setDocumentError] = useState<string | null>(null);
  const [documentNotice, setDocumentNotice] = useState<string | null>(null);
  const [documentBusy, setDocumentBusy] = useState<BusinessDocumentType | null>(null);
  const [inputVersion, setInputVersion] = useState(0);
  const [viewer, setViewer] = useState<{ url: string; filename: string; label: string; isPdf: boolean } | null>(null);

  // Free the file from memory when the viewer closes or the page is left.
  useEffect(() => () => {
    if (viewer) URL.revokeObjectURL(viewer.url);
  }, [viewer]);

  useEffect(() => {
    if (!viewer) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setViewer(null);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [viewer]);

  useEffect(() => {
    let current = true;
    setDocumentsLoading(true);
    setDocumentError(null);
    api.listBusinessDocuments(business.id)
      .then((result) => {
        if (current) setDocuments(result);
      })
      .catch((cause: unknown) => {
        if (current) setDocumentError(describeError(cause));
      })
      .finally(() => {
        if (current) setDocumentsLoading(false);
      });
    return () => {
      current = false;
    };
  }, [business.id]);

  async function uploadDocument(documentType: BusinessDocumentType, file?: File) {
    if (!file) return;
    setDocumentBusy(documentType);
    setDocumentError(null);
    setDocumentNotice(null);
    try {
      const savedDocument = await api.uploadBusinessDocument(business.id, documentType, file);
      setDocuments((current) => [
        ...current.filter((document) => document.document_type !== documentType),
        savedDocument,
      ]);
      setDocumentNotice(`${documentLabel(documentType)} uploaded.`);
    } catch (cause: unknown) {
      setDocumentError(describeError(cause));
    } finally {
      setDocumentBusy(null);
      setInputVersion((value) => value + 1);
    }
  }

  async function viewDocument(documentType: BusinessDocumentType, saved: BusinessDocument) {
    setDocumentBusy(documentType);
    setDocumentError(null);
    try {
      const blob = await api.downloadBusinessDocument(business.id, documentType);
      const typed = new Blob([blob], { type: saved.content_type });
      setViewer({
        url: URL.createObjectURL(typed),
        filename: saved.filename,
        label: documentLabel(documentType),
        isPdf: saved.content_type === "application/pdf",
      });
    } catch (cause: unknown) {
      setDocumentError(describeError(cause));
    } finally {
      setDocumentBusy(null);
    }
  }

  async function deleteDocument(documentType: BusinessDocumentType) {
    const confirmed = await askConfirm({
      title: "Remove this document?",
      message: `${documentLabel(documentType)} will be deleted from this business profile. You can upload it again later.`,
      confirmLabel: "Remove",
      tone: "danger",
      icon: "trash",
    });
    if (!confirmed) return;
    setDocumentBusy(documentType);
    setDocumentError(null);
    setDocumentNotice(null);
    try {
      await api.deleteBusinessDocument(business.id, documentType);
      setDocuments((current) => current.filter((document) => document.document_type !== documentType));
      setDocumentNotice(`${documentLabel(documentType)} removed.`);
    } catch (cause: unknown) {
      setDocumentError(describeError(cause));
    } finally {
      setDocumentBusy(null);
    }
  }

  function startEditing() {
    setForm(formFrom(business));
    setProfileError(null);
    setProfileNotice(null);
    setEditing(true);
  }

  function updateForm<K extends keyof ProfileForm>(field: K, value: ProfileForm[K]) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setProfileError(null);
    try {
      const updated = await api.updateBusiness(business.id, {
        ...form,
        years_of_operation: Number(form.years_of_operation),
        business_sub_type: form.business_sub_type.trim() || null,
        registration_number: form.registration_status === "registered" ? form.registration_number.trim() || null : null,
        main_products_services: form.main_products_services.trim() || null,
      });
      onBusinessUpdated(updated);
      setEditing(false);
      setProfileNotice("Business profile updated.");
    } catch (cause: unknown) {
      setProfileError(describeError(cause));
    } finally {
      setSaving(false);
    }
  }

  async function logout() {
    setBusy(true);
    await onLogout();
  }

  const documentTypes: BusinessDocumentType[] = [
    "certificate_of_incorporation",
    "patent_tax_certificate",
  ];

  const initials = business.business_name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase())
    .join("");
  const registered = business.registration_status === "registered";
  const details: { icon: typeof User; label: string; value: string | null | undefined; wide?: boolean }[] = [
    { icon: User, label: "Owner", value: business.owner_name },
    { icon: Phone, label: "Contact", value: business.contact },
    { icon: Briefcase, label: "Industry", value: business.business_type },
    { icon: Tags, label: "Specific business type", value: business.business_sub_type },
    { icon: MapPin, label: "Province / municipality", value: business.location },
    { icon: CalendarClock, label: "Years operating", value: String(business.years_of_operation) },
    { icon: BadgeCheck, label: "Registration", value: registered ? business.registration_number || "Registered" : "Unregistered" },
    { icon: Package, label: "Products or services", value: business.main_products_services, wide: true },
  ];
  const uploadedCount = documentTypes.filter((type) => documents.some((document) => document.document_type === type)).length;

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="ACCOUNT / BUSINESS"
        title="Business profile"
        description="Business information saved with your account."
      />

      <section className="surface bp-hero">
        <div className="bp-avatar" aria-hidden="true">{initials || <Building2 size={26} />}</div>
        <div className="bp-hero-copy">
          <h2>{business.business_name}</h2>
          <p>{[business.business_sub_type || business.business_type, business.location].filter(Boolean).join(" · ")}</p>
          <div className="bp-hero-chips">
            <span className={`bp-chip${registered ? " bp-chip-good" : ""}`}>
              <BadgeCheck size={14} /> {registered ? "Registered" : "Unregistered"}
            </span>
            <span className="bp-chip">
              <CalendarClock size={14} /> {business.years_of_operation} {business.years_of_operation === 1 ? "year" : "years"} operating
            </span>
          </div>
        </div>
        {!editing ? (
          <button className="button button-secondary bp-edit-button" type="button" onClick={startEditing}>
            <Pencil size={16} /> Edit profile
          </button>
        ) : null}
      </section>

      {profileNotice && !editing ? <Notice kind="success">{profileNotice}</Notice> : null}

      {editing ? (
        <form className="surface bp-card bp-edit-form" onSubmit={saveProfile}>
          <div className="bp-card-head">
            <h2>Edit business details</h2>
          </div>
          {profileError ? <Notice kind="error">{profileError}</Notice> : null}
          <div className="bp-edit-grid">
            <label className="field"><span>Business name</span><input required maxLength={160} value={form.business_name} onChange={(event) => updateForm("business_name", event.target.value)} /></label>
            <label className="field"><span>Owner</span><input required maxLength={160} value={form.owner_name} onChange={(event) => updateForm("owner_name", event.target.value)} /></label>
            <label className="field"><span>Contact</span><input required maxLength={160} value={form.contact} onChange={(event) => updateForm("contact", event.target.value)} /></label>
            <label className="field"><span>Industry</span>
              <select required value={form.business_type} onChange={(event) => updateForm("business_type", event.target.value)}>
                {withCurrent(INDUSTRIES, form.business_type).map((industry) => <option key={industry}>{industry}</option>)}
              </select>
            </label>
            <label className="field"><span>Specific business type <small>Optional</small></span><input maxLength={120} placeholder="e.g. Grocery shop" value={form.business_sub_type} onChange={(event) => updateForm("business_sub_type", event.target.value)} /></label>
            <label className="field"><span>Province / municipality</span>
              <select required value={form.location} onChange={(event) => updateForm("location", event.target.value)}>
                {withCurrent(PROVINCES, form.location).map((province) => <option key={province}>{province}</option>)}
              </select>
            </label>
            <label className="field"><span>Years operating</span><input required min="0" max="200" step="1" type="number" value={form.years_of_operation} onChange={(event) => updateForm("years_of_operation", event.target.value)} /></label>
            <label className="field"><span>Registration status</span>
              <select value={form.registration_status} onChange={(event) => updateForm("registration_status", event.target.value as ProfileForm["registration_status"])}>
                <option value="unregistered">Unregistered</option>
                <option value="registered">Registered</option>
              </select>
            </label>
            {form.registration_status === "registered" ? (
              <label className="field"><span>Registration number <small>Optional</small></span><input maxLength={120} value={form.registration_number} onChange={(event) => updateForm("registration_number", event.target.value)} /></label>
            ) : null}
            <label className="field bp-edit-wide"><span>Products or services <small>Optional</small></span><textarea rows={3} maxLength={1000} value={form.main_products_services} onChange={(event) => updateForm("main_products_services", event.target.value)} /></label>
          </div>
          <div className="bp-edit-actions">
            <button className="button button-secondary" type="button" disabled={saving} onClick={() => { setEditing(false); setProfileError(null); }}>Cancel</button>
            <button className="button button-primary" type="submit" disabled={saving}>
              {saving ? <LoaderCircle size={16} className="spin" /> : null}
              {saving ? "Saving…" : "Save changes"}
            </button>
          </div>
        </form>
      ) : (
      <section className="surface bp-card">
        <div className="bp-card-head">
          <h2>Business details</h2>
        </div>
        <dl className="bp-detail-grid">
          {details.map(({ icon: Icon, label, value, wide }) => (
            <div className={`bp-detail${wide ? " bp-detail-wide" : ""}`} key={label}>
              <span className="bp-detail-icon"><Icon size={16} /></span>
              <div>
                <dt>{label}</dt>
                <dd className={value ? undefined : "bp-detail-empty"}>{value || "Not provided"}</dd>
              </div>
            </div>
          ))}
        </dl>
      </section>
      )}

      <div className="bp-columns">
        <section className="surface bp-card business-documents">
          <div className="bp-card-head">
            <h2>Business documents</h2>
            <span className={`bp-count${uploadedCount === documentTypes.length ? " bp-count-done" : ""}`}>
              {documentsLoading ? "…" : `${uploadedCount} of ${documentTypes.length} uploaded`}
            </span>
          </div>
          <p className="bp-card-intro">Keep your registration and tax documents with this business profile.</p>
          {documentError ? <Notice kind="error">{documentError}</Notice> : null}
          {documentNotice ? <Notice kind="success">{documentNotice}</Notice> : null}
          <div className="business-document-list">
            {documentTypes.map((documentType) => {
              const saved = documents.find((document) => document.document_type === documentType);
              const label = documentLabel(documentType);
              return (
                <article className={`business-document-row${saved ? " business-document-saved" : ""}`} key={documentType}>
                  <span className="bp-doc-icon">{saved ? <CheckCircle2 size={18} /> : <FileText size={18} />}</span>
                  <div className="business-document-copy">
                    <strong>{label}</strong>
                    <span>
                      {documentsLoading
                        ? "Checking upload status…"
                        : saved
                          ? `${saved.filename} · ${formatDocumentSize(saved.size_bytes)}`
                          : "Not uploaded yet"}
                    </span>
                  </div>
                  <div className="business-document-actions">
                    {saved ? (
                      <>
                        <button
                          className="button button-secondary button-small"
                          type="button"
                          disabled={documentBusy !== null}
                          onClick={() => viewDocument(documentType, saved)}
                        >
                          {documentBusy === documentType
                            ? <LoaderCircle size={15} className="spin" />
                            : <Eye size={15} />}
                          View
                        </button>
                        <button
                          className="icon-button bordered-icon"
                          type="button"
                          aria-label={`Remove ${label}`}
                          title={`Remove ${label}`}
                          disabled={documentBusy !== null}
                          onClick={() => deleteDocument(documentType)}
                        >
                          {documentBusy === documentType
                            ? <LoaderCircle size={15} className="spin" />
                            : <Trash2 size={15} />}
                        </button>
                      </>
                    ) : null}
                    <label className={`button ${saved ? "button-secondary" : "button-primary"} button-small business-document-upload`}>
                      <Upload size={15} />
                      {saved ? "Replace" : "Upload"}
                      <input
                        key={`${documentType}-${inputVersion}`}
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                        disabled={documentBusy !== null || documentsLoading}
                        onChange={(event) => {
                          void uploadDocument(documentType, event.target.files?.[0]);
                        }}
                      />
                    </label>
                  </div>
                </article>
              );
            })}
          </div>
          <p className="business-document-disclaimer">
            PDF, JPEG, or PNG · 10 MB maximum per document. Files are stored privately for this business and are accessible only to its authorized members. FINEXT does not verify document authenticity or determine whether a lender requires these documents.
          </p>
        </section>

        <div className="bp-side">
          <section className="surface bp-card">
            <div className="bp-card-head">
              <h2>Preferences</h2>
            </div>
            <div className="bp-setting">
              <span className="bp-detail-icon"><Languages size={16} /></span>
              <div className="bp-setting-copy">
                <strong>Plain language</strong>
                <p>Everyday words for hard accounting terms, like "Earnings vs. loan payments" for DSCR.</p>
              </div>
              <button
                className={`toggle-switch${plainLanguage ? " toggle-switch-on" : ""}`}
                type="button"
                role="switch"
                aria-checked={plainLanguage}
                aria-label="Plain language"
                onClick={() => setPlainLanguage(!plainLanguage)}
              >
                <span />
              </button>
            </div>
          </section>

          <section className="surface bp-card">
            <div className="bp-card-head">
              <h2>Account</h2>
            </div>
            <div className="bp-account">
              <span className="bp-detail-icon"><User size={16} /></span>
              <div>
                <span className="bp-account-label">Signed in as</span>
                <strong>{email}</strong>
              </div>
            </div>
            <div className="bp-account-actions">
              <button className="button button-secondary" type="button" onClick={onViewPolicy}>
                <ShieldCheck size={16} />
                Platform policy
              </button>
              <button className="button button-secondary bp-logout" disabled={busy} type="button" onClick={logout}>
                {busy ? <LoaderCircle size={16} className="spin" /> : <LogOut size={16} />}
                Log out
              </button>
            </div>
          </section>
        </div>
      </div>

      {viewer ? (
        <div className="doc-viewer-backdrop" role="presentation" onClick={() => setViewer(null)}>
          <div
            className="doc-viewer"
            role="dialog"
            aria-modal="true"
            aria-label={viewer.label}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="doc-viewer-head">
              <div className="doc-viewer-title">
                <strong>{viewer.label}</strong>
                <span>{viewer.filename}</span>
              </div>
              <a className="button button-secondary button-small" href={viewer.url} download={viewer.filename}>
                <Download size={15} /> Download
              </a>
              <button className="icon-button bordered-icon" type="button" aria-label="Close" autoFocus onClick={() => setViewer(null)}>
                <X size={17} />
              </button>
            </div>
            <div className="doc-viewer-body">
              {viewer.isPdf
                ? <iframe title={viewer.label} src={viewer.url} />
                : <img src={viewer.url} alt={viewer.label} />}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function documentLabel(documentType: BusinessDocumentType): string {
  return documentType === "certificate_of_incorporation"
    ? "Certificate of Incorporation / Business Registration Certificate"
    : "Patent Tax Certificate";
}

function formatDocumentSize(sizeBytes: number): string {
  return `${(sizeBytes / (1024 * 1024)).toFixed(2)} MB`;
}
