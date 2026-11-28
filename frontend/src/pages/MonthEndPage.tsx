import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { CalendarCheck, ChevronDown, ChevronLeft, ChevronRight, Clock, Landmark, Lock, LoaderCircle, Plus, ReceiptText, Wrench, X } from "lucide-react";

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

function monthsBetween(from: string, to: string) {
  const [fy, fm] = from.split("-").map(Number);
  const [ty, tm] = to.split("-").map(Number);
  return (ty - fy) * 12 + (tm - fm);
}

const SHORT_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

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
  const [timelineYear, setTimelineYear] = useState(() => Number(previousMonth().slice(0, 4)));
  // First month the books cover (from the starting balances); earlier months have nothing to close.
  const [firstMonth, setFirstMonth] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    api.getOpeningPosition(businessId)
      .then((opening) => {
        if (!current || !opening.as_of_date) return;
        const start = new Date(`${opening.as_of_date}T00:00:00`);
        // Existing balances are "through" that date, so the books start the next day.
        if (opening.entry_method !== "start_fresh") start.setDate(start.getDate() + 1);
        setFirstMonth(`${start.getFullYear()}-${String(start.getMonth() + 1).padStart(2, "0")}`);
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [businessId]);

  useEffect(() => {
    let current = true;
    setLoading(true);
    api.listMonthEndCloses(businessId)
      .then((history) => {
        if (!current) return;
        setCloses(history);
        const next = nextMonthToClose(history);
        setPeriod(next);
        setTimelineYear(Number(next.slice(0, 4)));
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
  const closedMonths = new Map(closes.map((close) => [close.period.slice(0, 7), close]));
  const lastClosed = [...closedMonths.keys()].sort().at(-1) ?? null;
  const lastFinished = previousMonth();
  const thisMonth = monthKey(new Date());
  const waiting = lastClosed ? Math.max(0, monthsBetween(lastClosed, lastFinished)) : null;
  const status = !lastClosed
    ? { tone: "info", label: "Not started", text: "Close your first month to lock its numbers." }
    : waiting === 0
      ? { tone: "good", label: "Up to date", text: `Every finished month is closed. ${monthName(thisMonth)} can be closed once it ends.` }
      : { tone: "warning", label: `${waiting} ${waiting === 1 ? "month" : "months"} to close`, text: `${monthName(nextMonthToClose(closes))} is next. Months are closed in order.` };
  const pickMonth = (key: string) => { setPeriod(key); setPreview(null); setPreviewRequest(null); };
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
  const addedCosts = preview
    ? [...preview.depreciation, ...preview.accruals, ...preview.prepaid_releases].reduce((sum, line) => sum + Number(line.amount), 0)
    : 0;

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

      <section className={`surface me-hero me-hero-${status.tone}`}>
        <div className="me-hero-copy">
          <span className="eyebrow">CLOSING STATUS</span>
          <h2>{status.label}</h2>
          <p>{status.text}</p>
        </div>
        <dl className="me-hero-stats">
          <div><dt>Last closed</dt><dd>{lastClosed ? monthName(lastClosed) : "None yet"}</dd></div>
          <div><dt>Months closed</dt><dd>{closes.length}</dd></div>
          <div><dt>Next to close</dt><dd>{waiting === 0 ? "—" : monthName(nextMonthToClose(closes))}</dd></div>
        </dl>
      </section>

      <section className="surface me-timeline">
        <div className="me-timeline-head">
          <h2>{timelineYear}</h2>
          <div className="me-timeline-legend" aria-hidden="true">
            <span><i className="me-dot me-dot-closed" />Closed</span>
            <span><i className="me-dot me-dot-open" />To close</span>
            <span><i className="me-dot me-dot-current" />In progress</span>
            <span><i className="me-dot me-dot-none" />Nothing to close</span>
          </div>
          <div className="me-timeline-nav">
            <button className="icon-button bordered-icon" type="button" aria-label="Previous year" onClick={() => setTimelineYear((year) => year - 1)}><ChevronLeft size={16} /></button>
            <button className="icon-button bordered-icon" type="button" aria-label="Next year" disabled={timelineYear >= Number(thisMonth.slice(0, 4))} onClick={() => setTimelineYear((year) => year + 1)}><ChevronRight size={16} /></button>
          </div>
        </div>
        <div className="me-months">
          {SHORT_MONTHS.map((short, index) => {
            const key = `${timelineYear}-${String(index + 1).padStart(2, "0")}`;
            const closed = closedMonths.get(key);
            const beforeStart = !closed && firstMonth !== null && key < firstMonth;
            const state = closed ? "closed" : beforeStart ? "future" : key === thisMonth ? "current" : key > thisMonth ? "future" : "open";
            const selected = !closed && key === period;
            return (
              <button
                key={key}
                type="button"
                className={`me-month me-month-${state}${selected ? " me-month-selected" : ""}`}
                disabled={state === "future" || state === "current"}
                aria-pressed={selected}
                onClick={() => (closed ? setViewing(closed) : pickMonth(key))}
              >
                <strong>{short}</strong>
                <span>
                  {state === "closed" ? <><Lock size={11} /> Closed</> : state === "current" ? "In progress" : state === "future" ? "—" : selected ? "Selected" : "To close"}
                </span>
              </button>
            );
          })}
        </div>
      </section>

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

                {addedCosts ? (
                  <div className="me-review-total">
                    <span>Added to {monthName(period)}'s costs</span>
                    <strong>{amount(addedCosts)}</strong>
                  </div>
                ) : null}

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

        <aside className="surface me-guide">
          <h2>What closing does</h2>
          <ul>
            <li><span className="me-guide-icon"><Wrench size={15} /></span><div><strong>{termText("Depreciation")}</strong><small>Worked out for each piece of equipment. Automatic.</small></div></li>
            <li><span className="me-guide-icon"><Landmark size={15} /></span><div><strong>Loans due this year</strong><small>Moved to short-term loans. Automatic.</small></div></li>
            <li><span className="me-guide-icon"><ReceiptText size={15} /></span><div><strong>Bills and prepayments</strong><small>Only if you add them in step 2.</small></div></li>
            <li><span className="me-guide-icon"><Lock size={15} /></span><div><strong>Locks the month</strong><small>Its entries can't change, so statements stay final.</small></div></li>
          </ul>
          <p className="me-guide-note"><Clock size={14} /> Close each month soon after it ends. Click a closed month above to review it.</p>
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
