import { useEffect, useState } from "react";
import { Building2, Download, FileText, LoaderCircle, LogOut, Trash2, Upload } from "lucide-react";

import { api, type Business, type BusinessDocument, type BusinessDocumentType } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface BusinessProfilePageProps {
  business: Business;
  email: string;
  onLogout: () => Promise<void>;
}

export default function BusinessProfilePage({ business, email, onLogout }: BusinessProfilePageProps) {
  const [busy, setBusy] = useState(false);
  const [documents, setDocuments] = useState<BusinessDocument[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [documentError, setDocumentError] = useState<string | null>(null);
  const [documentNotice, setDocumentNotice] = useState<string | null>(null);
  const [documentBusy, setDocumentBusy] = useState<BusinessDocumentType | null>(null);
  const [inputVersion, setInputVersion] = useState(0);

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

  async function downloadDocument(documentType: BusinessDocumentType, filename: string) {
    setDocumentBusy(documentType);
    setDocumentError(null);
    try {
      const blob = await api.downloadBusinessDocument(business.id, documentType);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (cause: unknown) {
      setDocumentError(describeError(cause));
    } finally {
      setDocumentBusy(null);
    }
  }

  async function deleteDocument(documentType: BusinessDocumentType) {
    if (!window.confirm(`Remove the uploaded ${documentLabel(documentType)}?`)) return;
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

  async function logout() {
    setBusy(true);
    await onLogout();
  }

  const documentTypes: BusinessDocumentType[] = [
    "certificate_of_incorporation",
    "patent_tax_certificate",
  ];

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="ACCOUNT / BUSINESS"
        title="Business profile"
        description="Business information saved with your account."
      />

      <section className="surface form-surface">
        <div className="section-title-row">
          <div className="section-icon"><Building2 size={18} /></div>
          <div><h2>{business.business_name}</h2><p>Business information</p></div>
        </div>
        <dl className="profile-detail-grid">
          <div><dt>Owner</dt><dd>{business.owner_name}</dd></div>
          <div><dt>Contact</dt><dd>{business.contact}</dd></div>
          <div><dt>Industry</dt><dd>{business.business_type}</dd></div>
          <div><dt>Specific business type</dt><dd>{business.business_sub_type || "Not provided"}</dd></div>
          <div><dt>Province / municipality</dt><dd>{business.location}</dd></div>
          <div><dt>Years operating</dt><dd>{business.years_of_operation}</dd></div>
          <div><dt>Registration</dt><dd>{business.registration_status === "registered" ? business.registration_number || "Registered" : "Unregistered"}</dd></div>
          <div className="profile-detail-wide"><dt>Products or services</dt><dd>{business.main_products_services || "Not provided"}</dd></div>
        </dl>
      </section>

      <section className="surface form-surface business-documents">
        <div className="section-title-row">
          <div className="section-icon"><FileText size={18} /></div>
          <div>
            <h2>Business documents</h2>
            <p>Keep your registration and tax documents with this business profile.</p>
          </div>
        </div>
        {documentError ? <Notice kind="error">{documentError}</Notice> : null}
        {documentNotice ? <Notice kind="success">{documentNotice}</Notice> : null}
        <div className="business-document-list">
          {documentTypes.map((documentType) => {
            const saved = documents.find((document) => document.document_type === documentType);
            const label = documentLabel(documentType);
            return (
              <article className="business-document-row" key={documentType}>
                <div className="business-document-copy">
                  <strong>{label}</strong>
                  <span>
                    {documentsLoading
                      ? "Checking upload status…"
                      : saved
                        ? `${saved.filename} · ${formatDocumentSize(saved.size_bytes)}`
                        : "Not uploaded"}
                  </span>
                </div>
                <div className="business-document-actions">
                  {saved ? (
                    <>
                      <button
                        className="button button-secondary button-small"
                        type="button"
                        disabled={documentBusy !== null}
                        onClick={() => downloadDocument(documentType, saved.filename)}
                      >
                        {documentBusy === documentType
                          ? <LoaderCircle size={15} className="spin" />
                          : <Download size={15} />}
                        Download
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
                  <label className="button button-primary button-small business-document-upload">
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

      <section className="surface profile-account-row">
        <div><span className="eyebrow">ACCOUNT</span><strong>{email}</strong></div>
        <button className="button button-secondary" disabled={busy} type="button" onClick={logout}>
          {busy ? <LoaderCircle size={16} className="spin" /> : <LogOut size={16} />}
          Log out
        </button>
      </section>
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