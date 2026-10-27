import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { CalendarCheck, ChevronDown, Lock, LoaderCircle, Plus, Wrench, X } from "lucide-react";

import {
  api,
  type MonthEndClose,
  type MonthEndCloseRequest,
  type MonthEndExpenseAccount,
  type MonthEndExpenseAdjustment,
  type MonthEndPreview,
  type UUID,
} from "../lib/api";
import { describeError } from "../lib/errors";
import { Term, useTermText } from "../lib/wording";
import { askConfirm } from "../components/Dialog";
import ClosedMonthView from "../components/ClosedMonthView";
import LoadingState from "../components/LoadingState";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

const EXPENSE_ACCOUNTS: { value: MonthEndExpenseAccount; label: string }[] = [
  { value: "rent_expense", label: "Rent" },
  { value: "wages_expense", label: "Wages" },
  { value: "utilities_expense", label: "Utilities" },
  { value: "internet_phone_expense", label: "Internet & phone" },
  { value: "transport_expense", label: "Transport" },
  { value: "marketing_expense", label: "Marketing" },
  { value: "repairs_expense", label: "Repairs" },
  { value: "insurance_expense", label: "Insurance" },
  { value: "bank_fees_expense", label: "Bank fees" },
  { value: "licences_expense", label: "Fees & licences" },
  { value: "other_expense", label: "Other expense" },
  { value: "interest_expense", label: "Interest" },
  { value: "income_tax_expense", label: "Income tax" },
  { value: "operating_expense", label: "Operating expense" },
];

interface ExpenseDraft extends MonthEndExpenseAdjustment {
  key: number;
}

function monthKey(date: Date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}

function previousMonth() {
  const now = new Date();
  return monthKey(new Date(now.getFullYear(), now.getMonth() - 1, 1));
}

/** The month after the latest close, as long as it has already ended; otherwise last month. */
function nextMonthToClose(closes: MonthEndClose[]) {
  const latest = closes.map((close) => close.period.slice(0, 7)).sort().at(-1);
  if (!latest) return previousMonth();
  const [year, month] = latest.split("-").map(Number);
  const next = monthKey(new Date(year, month, 1));
  return next <= previousMonth() ? next : previousMonth();
}

function monthName(period: string) {
  const date = new Date(`${period.slice(0, 7)}-01T00:00:00`);
  return Number.isNaN(date.getTime()) ? period : date.toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

function amount(value: string | number) {
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function accountLabel(account: string) {
  return EXPENSE_ACCOUNTS.find((item) => item.value === account)?.label ?? account;
}

interface MonthEndPageProps {
  businessId: UUID;
  onOpenMonth?: (page: "statements" | "bookkeeping", month: string) => void;
}

export default function MonthEndPage({ businessId, onOpenMonth }: MonthEndPageProps) {
  const termText = useTermText();
  const [period, setPeriod] = useState(previousMonth);
  const [closes, setCloses] = useState<MonthEndClose[]>([]);
  const [accruals, setAccruals] = useState<ExpenseDraft[]>([]);
  const [prepaidReleases, setPrepaidReleases] = useState<ExpenseDraft[]>([]);
  const [extrasOpen, setExtrasOpen] = useState(false);
  const [preview, setPreview] = useState<MonthEndPreview | null>(null);
  const [termInputs, setTermInputs] = useState<Record<number, string>>({});
  const [equipmentYears, setEquipmentYears] = useState("");
  const [previewRequest, setPreviewRequest] = useState<MonthEndCloseRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [viewing, setViewing] = useState<MonthEndClose | null>(null);

  useEffect(() => {
    let current = true;
    setLoading(true);
    api.listMonthEndCloses(businessId)
      .then((history) => {
        if (!current) return;
        setCloses(history);
        setPeriod(nextMonthToClose(history));
      })
      .catch((cause: unknown) => {
        if (current) setError(describeError(cause));
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [businessId, refreshKey]);

  function addExpense(setter: Dispatch<SetStateAction<ExpenseDraft[]>>) {
    setter((current) => [
      ...current,
      { key: Date.now() + current.length, account: "utilities_expense", amount: "", description: "" },
    ]);
    setPreview(null);
  }

  function updateExpense(
    setter: Dispatch<SetStateAction<ExpenseDraft[]>>,
    key: number,
    field: keyof MonthEndExpenseAdjustment,
    value: string,
  ) {
    setter((current) => current.map((item) => (
      item.key === key ? { ...item, [field]: value } : item
    )));
    setPreview(null);
  }

  function removeExpense(setter: Dispatch<SetStateAction<ExpenseDraft[]>>, key: number) {
    setter((current) => current.filter((row) => row.key !== key));
    setPreview(null);
  }

  function payload(): MonthEndCloseRequest {
    const complete = (items: ExpenseDraft[]) => items
      .filter((item) => item.amount !== "" && item.description.trim())
      .map((item) => ({ account: item.account, amount: item.amount, description: item.description }));
    return { period: `${period}-01`, accruals: complete(accruals), prepaid_releases: complete(prepaidReleases) };
  }

  async function runPreview() {
    setBusy(true);
    setError(null);
    setSuccess(null);
    setPreview(null);
    const request = payload();
    try {
      const result = await api.previewMonthEnd(businessId, request);
      setPreviewRequest(request);
      setPreview(result);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  async function saveLoanTerm(loanId: number) {
    setBusy(true);
    setError(null);
    try {
      await api.setLoanTerm(businessId, loanId, Number(termInputs[loanId]));
      setTermInputs((current) => ({ ...current, [loanId]: "" }));
    } catch (cause) {
      setError(describeError(cause));
      setBusy(false);
      return;
    }
    setBusy(false);
    await runPreview();
  }

  async function saveEquipmentLife() {
    setBusy(true);
    setError(null);
    try {
      await api.setOpeningEquipmentLife(businessId, Number(equipmentYears));
      setEquipmentYears("");
    } catch (cause) {
      setError(describeError(cause));
      setBusy(false);
      return;
    }
    setBusy(false);
    await runPreview();
  }

  async function confirmClose() {
    if (!preview || !previewRequest) return;
    const confirmed = await askConfirm({
      title: `Close ${monthName(period)}?`,
      message: "The month will be locked. Nothing can be added to or changed in it afterwards.",
      confirmLabel: `Close ${monthName(period)}`,
      icon: "lock",
    });
    if (!confirmed) return;
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await api.closeMonth(businessId, previewRequest);
      setPreview(null);
      setPreviewRequest(null);
      setAccruals([]);
      setPrepaidReleases([]);
      setSuccess(`${monthName(period)} is closed and locked.`);
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <LoadingState label="Loading month-end data" />;

  const alreadyClosed = closes.some((close) => close.period.slice(0, 7) === period);
  const extrasCount = accruals.length + prepaidReleases.length;
  const sortedCloses = [...closes].sort((a, b) => b.period.localeCompare(a.period));
  const previewGroups = preview ? [
    {
      title: termText("Depreciation"),
      note: "Equipment wearing out this month",
      lines: preview.depreciation.map((line) => ({ key: `d-${line.asset_id ?? "start"}`, label: `${line.asset_name}${line.months > 1 ? ` · ${line.months} months` : ""}`, value: line.amount })),
    },
    {
      title: termText("Accrued expenses"),
      note: "Reverse automatically on the 1st of next month",
      lines: preview.accruals.map((line, index) => ({ key: `a-${index}`, label: `${accountLabel(line.account)} · ${line.description}`, value: line.amount })),
    },
    {
      title: termText("Prepaid releases"),
      note: "Advance payments counted as this month's cost",
      lines: preview.prepaid_releases.map((line, index) => ({ key: `p-${index}`, label: `${accountLabel(line.account)} · ${line.description}`, value: line.amount })),
    },
    {
      title: "Loans due within 12 months",
      note: "Moved from long-term to short-term loans",
      lines: preview.loan_reclassifications.map((line) => ({ key: `l-${line.loan_id}`, label: line.lender, value: line.amount })),
    },
  ].filter((group) => group.lines.length) : [];

  function expenseRows(items: ExpenseDraft[], setter: Dispatch<SetStateAction<ExpenseDraft[]>>, noun: string) {
    return items.map((item) => (
      <div className="me-extra-row" key={item.key}>
        <label className="field"><span>Cost type</span><select value={item.account} onChange={(event) => updateExpense(setter, item.key, "account", event.target.value)}>{EXPENSE_ACCOUNTS.map((account) => <option key={account.value} value={account.value}>{account.label}</option>)}</select></label>
        <label className="field"><span>Amount</span><input type="number" min="0.01" step="0.01" inputMode="decimal" placeholder="0.00" value={item.amount} onChange={(event) => updateExpense(setter, item.key, "amount", event.target.value)} /></label>
        <label className="field me-extra-description"><span>What is it for?</span><input placeholder="e.g. October electricity" value={item.description} onChange={(event) => updateExpense(setter, item.key, "description", event.target.value)} /></label>
        <button className="icon-button danger-icon" type="button" aria-label={`Remove ${noun}`} onClick={() => removeExpense(setter, item.key)}><X size={16} /></button>
      </div>
    ));
  }

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="WORKSPACE / PERIOD CLOSE"
        title="Month-end close"
        description="Finish a month: count equipment wear and other adjustments, then lock it so the numbers stay final."
      />
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}

      <div className="me-layout">
        <section className="surface me-flow">
          <div className="me-step">
            <h2 className="me-step-heading"><span className="me-step-number" aria-hidden="true">1</span>Which month?</h2>
            <div className="me-month-row">
              <label className="field me-month-field"><span>Month to close</span><input type="month" required max={previousMonth()} value={period} onChange={(event) => { setPeriod(event.target.value); setPreview(null); }} /></label>
              <p className="me-month-hint">
                {alreadyClosed
                  ? "This month is already closed."
                  : sortedCloses.length
                    ? `Last closed: ${monthName(sortedCloses[0].period)}. Months are closed in order.`
                    : "Months are closed in order, starting with your first month."}
              </p>
            </div>
          </div>

          <div className="me-step">
            <button className="me-extras-toggle" type="button" aria-expanded={extrasOpen || extrasCount > 0} onClick={() => setExtrasOpen((open) => !open)}>
              <h2 className="me-step-heading"><span className="me-step-number" aria-hidden="true">2</span>Anything else to add? <small>Optional</small></h2>
              {extrasCount ? <span className="me-extras-count">{extrasCount} added</span> : null}
              <ChevronDown size={18} className="me-extras-chevron" />
            </button>
            {extrasOpen || extrasCount > 0 ? (
              <div className="me-extras">
                <div className="me-extra-card">
                  <div className="me-extra-head">
                    <div><h3><Term>Accrued expenses</Term></h3><p>A cost from this month whose bill hasn't arrived yet. It reverses on the 1st of next month, so record the real bill as usual.</p></div>
                    <button className="button button-secondary button-small" type="button" onClick={() => addExpense(setAccruals)}><Plus size={15} /> Add</button>
                  </div>
                  {expenseRows(accruals, setAccruals, "unbilled cost")}
                </div>
                <div className="me-extra-card">
                  <div className="me-extra-head">
                    <div><h3><Term>Prepaid expense releases</Term></h3><p>Part of a cost you paid in advance (like several months' rent) that belongs to this month.</p></div>
                    <button className="button button-secondary button-small" type="button" onClick={() => addExpense(setPrepaidReleases)}><Plus size={15} /> Add</button>
                  </div>
                  {expenseRows(prepaidReleases, setPrepaidReleases, "advance payment")}
                </div>
              </div>
            ) : (
              <p className="me-step-note">Most months need nothing here. Equipment wear and loans are worked out for you.</p>
            )}
          </div>

          <div className="me-step">
            <h2 className="me-step-heading"><span className="me-step-number" aria-hidden="true">3</span>Review and close</h2>
            {!preview ? (
              <button className="button button-primary me-primary" type="button" disabled={busy || !period || alreadyClosed} onClick={() => void runPreview()}>
                {busy ? <LoaderCircle size={16} className="spin" /> : <CalendarCheck size={16} />} Review {monthName(period)}
              </button>
            ) : (
              <div className="me-review">
                {previewGroups.length ? previewGroups.map((group) => (
                  <div className="me-review-group" key={group.title}>
                    <div className="me-review-group-head">
                      <strong>{group.title}</strong>
                      <span>{group.note}</span>
                    </div>
                    {group.lines.map((line) => (
                      <div className="me-review-line" key={line.key}>
                        <span>{line.label}</span>
                        <strong>{amount(line.value)}</strong>
                      </div>
                    ))}
                  </div>
                )) : (
                  <p className="me-review-empty"><Wrench size={16} /> Nothing to adjust this month. Closing simply locks it.</p>
                )}

                {preview.opening_equipment_needs_life ? (
                  <div className="me-loan-term">
                    <p><strong>Starting equipment</strong> ({amount(preview.opening_equipment_needs_life.net_value)} left to wear out) has no lifespan yet, so its {termText("Depreciation").toLowerCase()} can't be worked out. Months since you started are caught up in this close.</p>
                    <div className="me-loan-term-row">
                      <label className="field"><span>Years it will still be used</span><input type="number" min="1" max="100" step="1" placeholder="e.g. 5" value={equipmentYears} onChange={(event) => setEquipmentYears(event.target.value)} /></label>
                      <button className="button button-secondary" type="button" disabled={busy || !equipmentYears} onClick={() => void saveEquipmentLife()}>Save</button>
                    </div>
                  </div>
                ) : null}

                {preview.loan_reclassifications_skipped.map((line) => (
                  <div className="me-loan-term" key={line.loan_id}>
                    <p><strong>{line.lender}</strong> ({amount(line.outstanding_balance)} owed) has no repayment term, so the part due within 12 months can't be worked out.</p>
                    <div className="me-loan-term-row">
                      <label className="field"><span>Months to repay, from {line.start_date}</span><input type="number" min="1" max="600" step="1" placeholder="e.g. 24" value={termInputs[line.loan_id] ?? ""} onChange={(event) => setTermInputs((current) => ({ ...current, [line.loan_id]: event.target.value }))} /></label>
                      <button className="button button-secondary" type="button" disabled={busy || !termInputs[line.loan_id]} onClick={() => void saveLoanTerm(line.loan_id)}>Save term</button>
                    </div>
                  </div>
                ))}

                <p className="me-lock-note"><Lock size={15} /> After closing, entries can't be added to or changed in {monthName(period)}.</p>
                <div className="me-actions">
                  <button className="button button-secondary" type="button" disabled={busy} onClick={() => { setPreview(null); setPreviewRequest(null); }}>Back</button>
                  <button className="button button-primary" type="button" disabled={busy} onClick={() => void confirmClose()}>
                    {busy ? <LoaderCircle size={16} className="spin" /> : <Lock size={16} />} Close {monthName(period)}
                  </button>
                </div>
              </div>
            )}
          </div>
        </section>

        <aside className="surface me-history">
          <h2>Closed months</h2>
          {sortedCloses.length ? (
            <ul>
              {sortedCloses.map((close) => (
                <li key={close.period}>
                  <button className="me-history-item" type="button" onClick={() => setViewing(close)}>
                    <span>{monthName(close.period)}</span>
                    <span className="me-locked"><Lock size={12} /> View</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p>No months closed yet. Your first close will appear here.</p>
          )}
        </aside>
      </div>
      {viewing ? (
        <ClosedMonthView
          businessId={businessId}
          close={viewing}
          accountLabel={accountLabel}
          onClose={() => setViewing(null)}
          onOpenStatements={onOpenMonth ? () => onOpenMonth("statements", viewing.period.slice(0, 7)) : undefined}
          onOpenEntries={onOpenMonth ? () => onOpenMonth("bookkeeping", viewing.period.slice(0, 7)) : undefined}
        />
      ) : null}
    </div>
  );
}
