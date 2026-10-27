import { useState } from "react";
import { Check, FileCheck2, FileSpreadsheet, LoaderCircle, Upload, X } from "lucide-react";

import { api, type ImportPreview, type OpeningPosition, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "./Notice";

import ImportSuccess from "./ImportSuccess";

type ImportKind = "opening" | "transactions";

const DATE_FORMAT_OPTIONS = [
  ["%Y-%m-%d", "YYYY-MM-DD · 2026-09-30"],
  ["%d/%m/%Y", "DD/MM/YYYY · 30/09/2026"],
  ["%m/%d/%Y", "MM/DD/YYYY · 09/30/2026"],
  ["%d-%m-%Y", "DD-MM-YYYY · 30-09-2026"],
] as const;

const OPENING_FIELDS = [
  ["as_of_date", "As-of date"],
  ["cash", "Cash"],
  ["bank_balance", "Bank balance"],
  ["mobile_wallet_balance", "Mobile wallet"],
  ["inventory", "Inventory value"],
  ["accounts_receivable", "Accounts receivable total"],
  ["customer_name", "Customer name"],
  ["receivable_amount", "Customer amount due"],
  ["fixed_assets", "Fixed assets"],
  ["outstanding_loans", "Outstanding loans"],
  ["long_term_loans", "Long-term loans"],
  ["long_term_loans_term_months", "Months left on long-term loans"],
  ["accounts_payable", "Accounts payable total"],
  ["supplier_name", "Supplier name"],
  ["payable_amount", "Supplier amount due"],
  ["item_name", "Opening item name"],
  ["item_quantity", "Opening item quantity"],
  ["item_unit_cost", "Opening item unit cost"],
  ["owners_equity", "Owner equity"],
];

const TRANSACTION_FIELDS = [
  ["transaction_date", "Transaction date"],
  ["transaction_type", "Transaction type"],
  ["amount", "Amount (omit for inventory sold)"],
  ["amount_paid", "Amount paid"],
  ["payment_method", "Payment account"],
  ["to_account", "Transfer destination"],
  ["item_name", "Inventory item"],
  ["quantity", "Quantity"],
  ["party_name", "Customer or supplier"],
  ["description", "Description"],
];

interface ImportWizardProps {
  kind: ImportKind;
  businessId: UUID;
  onComplete: () => void;
}

export default function ImportWizard({ kind, businessId, onComplete }: ImportWizardProps) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [mappingChecked, setMappingChecked] = useState(false);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [dateFormat, setDateFormat] = useState("%Y-%m-%d");
  const [customDateFormat, setCustomDateFormat] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const fields = kind === "opening" ? OPENING_FIELDS : TRANSACTION_FIELDS;
  const [imported, setImported] = useState<OpeningPosition | null>(null);

  function clearFeedback() {
    setError(null);
    setSuccess(null);
  }

  function clearFile() {
    setFile(null);
    setPreview(null);
    setMappingChecked(false);
    setMapping({});
    clearFeedback();
  }

  async function previewFile(useMapping: boolean) {
    if (!file) return;
    clearFeedback();
    setBusy(true);
    try {
      const result = kind === "opening"
        ? await api.previewOpeningPositionImport(businessId, file, useMapping ? mapping : undefined, dateFormat)
        : await api.previewTransactionImport(businessId, file, useMapping ? mapping : undefined, dateFormat);
      setPreview(result);
      setMappingChecked(useMapping);
      if (!useMapping) setMapping(result.suggested_mapping);
    } catch (cause) {
      setError(describeError(cause));
      setPreview(null);
      setMappingChecked(false);
    } finally {
      setBusy(false);
    }
  }

  async function confirmImport() {
  if (!file) return;
  clearFeedback();
  setBusy(true);
  try {
    if (kind === "opening") {
      const result = await api.confirmOpeningPositionImport(businessId, file, mapping, dateFormat);
      setImported(result.opening_position); // show ImportSuccess instead of calling onComplete now
    } else {
      const result = await api.confirmTransactionImport(businessId, file, mapping, dateFormat);
      setSuccess(`${result.count} transactions imported.`);
      setPreview(null);
      onComplete();
    }
  } catch (cause) {
    setError(describeError(cause));
  } finally {
    setBusy(false);
  }
}

  const canConfirm = Boolean(
  preview && !preview.errors?.length && (kind === "opening" || preview.valid_rows === preview.row_count),
);

if (imported) return <ImportSuccess position={imported} onContinue={onComplete} />;

  return (
    <section className="import-panel">
      <div className="section-title-row">
        <div className="section-icon"><FileSpreadsheet size={18} /></div>
        <div>
          <h2>Import from spreadsheet</h2>
          <p>Upload a CSV or Excel file, review its columns, then confirm the import.</p>
        </div>
      </div>

      <div className="import-controls">
        <div className="file-picker-wrap">
          <label className={`file-picker ${file ? "file-picker-selected" : ""}`}>
            {file ? <FileCheck2 size={17} /> : <Upload size={17} />}
            <span>{file ? `Selected: ${file.name}` : "Choose .csv or .xlsx"}</span>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(event) => {
                setFile(event.target.files?.[0] ?? null);
                setPreview(null);
                setMapping({});
                setMappingChecked(false);
                clearFeedback();
              }}
            />
          </label>
          {file ? <button className="icon-button file-clear-button" type="button" aria-label="Remove selected file" title="Remove selected file" onClick={clearFile}><X size={16} /></button> : null}
        </div>
        <label className="field date-format-field">
          <span>Date format in your CSV</span>
          <select value={customDateFormat ? "custom" : dateFormat} onChange={(event) => {
            setCustomDateFormat(event.target.value === "custom");
            if (event.target.value !== "custom") setDateFormat(event.target.value);
          }}>
            {DATE_FORMAT_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            <option value="custom">Custom format</option>
          </select>
          {customDateFormat ? <input value={dateFormat} onChange={(event) => setDateFormat(event.target.value)} placeholder="e.g. %d.%m.%Y" aria-label="Custom CSV date format" /> : null}
        </label>
        <button className="button button-secondary" type="button" disabled={!file || busy} onClick={() => previewFile(false)}>
          {busy ? <LoaderCircle className="spin" size={16} /> : null}
          Detect columns
        </button>
      </div>

      {preview ? (
        <div className="mapping-area">
          <div className="mapping-heading">
            <div>
              <h3>Match your columns</h3>
              <p>{preview.row_count} data rows · first {preview.sample_rows.length} shown</p>
            </div>
            <button className="button button-secondary button-small" type="button" disabled={busy} onClick={() => previewFile(true)}>
              {mappingChecked ? "Data validated" : "Validate imported data"}
            </button>
          </div>
          <div className="mapping-grid">
            {fields.map(([fieldName, label]) => (
              <label className="field" key={fieldName}>
                <span>{label}</span>
                <select
                  value={mapping[fieldName] ?? ""}
                  onChange={(event) => setMapping((current) => ({ ...current, [fieldName]: event.target.value }))}
                >
                  <option value="">Not mapped</option>
                  {preview.headers.map((header) => <option key={header} value={header}>{header}</option>)}
                </select>
              </label>
            ))}
          </div>
          <div className="table-scroll import-sample">
            <table>
              <thead><tr>{preview.headers.map((header) => <th key={header}>{header}</th>)}</tr></thead>
              <tbody>
                {preview.sample_rows.map((row, index) => (
                  <tr key={index}>{preview.headers.map((header) => <td key={header}>{String(row[header] ?? "—")}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.valid_rows !== undefined ? (
            <p className={`import-result ${preview.errors?.length ? "text-danger" : "text-success"}`}>
              {preview.valid_rows} of {preview.row_count} rows passed validation.
            </p>
          ) : null}
          {preview.errors?.length ? (
            <div className="row-errors">
              {preview.errors.map((rowError) => (
                <p key={rowError.row}>Row {rowError.row}: {rowError.errors.join(" ")}</p>
              ))}
            </div>
          ) : null}
          {kind === "opening" && preview.normalized_opening_position ? (
            <p className={`import-result ${mappingChecked ? "text-success" : ""}`}>{mappingChecked ? "Data validated. Opening balances are ready for confirmation." : "Review the mapping, then validate the imported data."}</p>
          ) : null}
          <div className="confirm-row">
            <span>{canConfirm ? "Ready to import after confirmation." : "Validate the mapping before importing."}</span>
            <button className="button button-primary" type="button" disabled={!canConfirm || busy} onClick={confirmImport}>
              {busy ? <LoaderCircle className="spin" size={16} /> : <Check size={16} />}
              Confirm import
            </button>
          </div>
        </div>
      ) : null}

      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
    </section>
  );
}