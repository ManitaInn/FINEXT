import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { CalendarCheck, Check, LoaderCircle, Plus, X } from "lucide-react";

import {
  api,
  type InventoryItem,
  type LoanRecord,
  type MonthEndClose,
  type MonthEndCloseRequest,
  type MonthEndExpenseAccount,
  type MonthEndExpenseAdjustment,
  type MonthEndPreview,
  type UUID,
} from "../lib/api";
import { describeError } from "../lib/errors";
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

interface StockDraft {
  key: number;
  item_name: string;
  actual_quantity: string;
}

function previousMonth() {
  const now = new Date();
  const date = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}

function amount(value: string | number) {
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

interface MonthEndPageProps {
  businessId: UUID;
}

export default function MonthEndPage({ businessId }: MonthEndPageProps) {
  const [period, setPeriod] = useState(previousMonth);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [loans, setLoans] = useState<LoanRecord[]>([]);
  const [closes, setCloses] = useState<MonthEndClose[]>([]);
  const [accruals, setAccruals] = useState<ExpenseDraft[]>([]);
  const [prepaidReleases, setPrepaidReleases] = useState<ExpenseDraft[]>([]);
  const [stockCounts, setStockCounts] = useState<StockDraft[]>([]);
  const [preview, setPreview] = useState<MonthEndPreview | null>(null);
  const [termInputs, setTermInputs] = useState<Record<number, string>>({});
  const [previewRequest, setPreviewRequest] = useState<MonthEndCloseRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    Promise.all([
      api.listInventoryItems(businessId),
      api.listLoans(businessId),
      api.listMonthEndCloses(businessId),
    ])
      .then(([items, openLoans, history]) => {
        if (!current) return;
        setInventory(items);
        setLoans(openLoans);
        setCloses(history);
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
      { key: Date.now() + current.length, account: "rent_expense", amount: "", description: "" },
    ]);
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

  function payload(): MonthEndCloseRequest {
    return {
      period: `${period}-01`,
      accruals: accruals
        .filter((item) => item.amount !== "" && item.description.trim())
        .map((item) => ({ account: item.account, amount: item.amount, description: item.description })),
      prepaid_releases: prepaidReleases
        .filter((item) => item.amount !== "" && item.description.trim())
        .map((item) => ({ account: item.account, amount: item.amount, description: item.description })),
      stock_counts: stockCounts
        .filter((item) => item.item_name && item.actual_quantity !== "")
        .map(({ item_name, actual_quantity }) => ({ item_name, actual_quantity })),
    };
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

  async function confirmClose() {
    if (!preview || !previewRequest) return;
    if (!window.confirm(`Confirm and post the ${period} month-end adjustments? This cannot be edited; corrections require a new journal adjustment.`)) return;
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await api.closeMonth(businessId, previewRequest);
      setPreview(null);
      setPreviewRequest(null);
      setSuccess(`Month ${period} was closed and its journal entries were posted.`);
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <LoadingState label="Loading month-end data" />;

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="WORKSPACE / PERIOD CLOSE"
        title="Month-end close"
        description="Preview depreciation and adjustments before posting the confirmed month-end journal."
      />
      <section className="surface form-surface">
        <div className="section-title-row">
          <div className="direction-mark direction-transfer"><CalendarCheck size={18} /></div>
          <div><h2>Close period</h2><p>Depreciation starts in the asset purchase month; skipped months are included in the next close.</p></div>
        </div>
        <label className="field"><span>Month</span><input type="month" required value={period} onChange={(event) => { setPeriod(event.target.value); setPreview(null); }} /></label>

        <div className="section-title-row">
          <div><h3>Accrued expenses</h3><p>Debit an expense and credit accrued expenses.</p></div>
          <button className="icon-button bordered-icon" type="button" aria-label="Add accrued expense" onClick={() => addExpense(setAccruals)}><Plus size={17} /></button>
        </div>
        {accruals.map((item) => (
          <div className="party-row" key={item.key}>
            <label className="field"><span>Expense account</span><select value={item.account} onChange={(event) => updateExpense(setAccruals, item.key, "account", event.target.value)}>{EXPENSE_ACCOUNTS.map((account) => <option key={account.value} value={account.value}>{account.label}</option>)}</select></label>
            <label className="field"><span>Amount</span><input type="number" min="0.01" step="0.01" value={item.amount} onChange={(event) => updateExpense(setAccruals, item.key, "amount", event.target.value)} /></label>
            <label className="field"><span>Description</span><input value={item.description} onChange={(event) => updateExpense(setAccruals, item.key, "description", event.target.value)} /></label>
            <button className="icon-button danger-icon" type="button" aria-label="Remove accrued expense" onClick={() => { setAccruals((current) => current.filter((row) => row.key !== item.key)); setPreview(null); }}><X size={16} /></button>
          </div>
        ))}

        <div className="section-title-row">
          <div><h3>Prepaid expense releases</h3><p>Release existing prepaid amounts into the period expense.</p></div>
          <button className="icon-button bordered-icon" type="button" aria-label="Add prepaid release" onClick={() => addExpense(setPrepaidReleases)}><Plus size={17} /></button>
        </div>
        {prepaidReleases.map((item) => (
          <div className="party-row" key={item.key}>
            <label className="field"><span>Expense account</span><select value={item.account} onChange={(event) => updateExpense(setPrepaidReleases, item.key, "account", event.target.value)}>{EXPENSE_ACCOUNTS.map((account) => <option key={account.value} value={account.value}>{account.label}</option>)}</select></label>
            <label className="field"><span>Amount</span><input type="number" min="0.01" step="0.01" value={item.amount} onChange={(event) => updateExpense(setPrepaidReleases, item.key, "amount", event.target.value)} /></label>
            <label className="field"><span>Description</span><input value={item.description} onChange={(event) => updateExpense(setPrepaidReleases, item.key, "description", event.target.value)} /></label>
            <button className="icon-button danger-icon" type="button" aria-label="Remove prepaid release" onClick={() => { setPrepaidReleases((current) => current.filter((row) => row.key !== item.key)); setPreview(null); }}><X size={16} /></button>
          </div>
        ))}

        <div className="section-title-row">
          <div><h3>Physical stock counts</h3><p>Differences use each item's weighted-average cost and post to inventory and COGS.</p></div>
          <button className="icon-button bordered-icon" type="button" aria-label="Add stock count" onClick={() => setStockCounts((current) => [...current, { key: Date.now() + current.length, item_name: "", actual_quantity: "" }])}><Plus size={17} /></button>
        </div>
        {stockCounts.map((count) => (
          <div className="party-row" key={count.key}>
            <label className="field"><span>Inventory item</span><select value={count.item_name} onChange={(event) => { setStockCounts((current) => current.map((row) => row.key === count.key ? { ...row, item_name: event.target.value } : row)); setPreview(null); }}><option value="">Select item</option>{inventory.map((item) => <option key={item.item_name} value={item.item_name}>{item.item_name} · On hand {item.quantity}</option>)}</select></label>
            <label className="field"><span>Actual quantity</span><input type="number" min="0" step="0.001" value={count.actual_quantity} onChange={(event) => { setStockCounts((current) => current.map((row) => row.key === count.key ? { ...row, actual_quantity: event.target.value } : row)); setPreview(null); }} /></label>
            <button className="icon-button danger-icon" type="button" aria-label="Remove stock count" onClick={() => { setStockCounts((current) => current.filter((row) => row.key !== count.key)); setPreview(null); }}><X size={16} /></button>
          </div>
        ))}

        {loans.some((loan) => loan.account_name === "long_term_loans") ? (
          <div className="section-title-row">
            <div><h3>Long-term loan reclassification</h3><p>Automatic: the part of each long-term loan due within the next 12 months moves to short-term loans (2600 → 2400). It appears in the preview.</p></div>
          </div>
        ) : null}
        <div className="form-actions">
          <button className="button button-primary" type="button" disabled={busy || !period} onClick={() => void runPreview()}>{busy ? <LoaderCircle size={16} className="spin" /> : <CalendarCheck size={16} />} Preview month-end</button>
        </div>
      </section>

      {preview ? (
        <section className="surface form-surface">
          <div className="section-title-row"><div><span className="eyebrow">REVIEW BEFORE POSTING</span><h2>Preview for {preview.period.slice(0, 7)}</h2><p>Nothing is posted until you confirm.</p></div></div>
          <div className="balance-chip-grid">
            <div className="balance-chip"><span>Depreciation lines</span><strong>{preview.depreciation.length}</strong></div>
            <div className="balance-chip"><span>Accruals</span><strong>{preview.accruals.length}</strong></div>
            <div className="balance-chip"><span>Prepaid releases</span><strong>{preview.prepaid_releases.length}</strong></div>
            <div className="balance-chip"><span>Stock adjustments</span><strong>{preview.stock_count_adjustments.length}</strong></div>
            <div className="balance-chip"><span>Loan reclassifications</span><strong>{preview.loan_reclassifications.length}</strong></div>
          </div>
          {preview.depreciation.map((line) => <p className="form-footnote" key={line.asset_id}>{line.asset_name}: {line.months} month(s) · {amount(line.amount)}</p>)}
          {preview.stock_count_adjustments.map((line) => <p className="form-footnote" key={line.item_name}>{line.item_name}: {line.recorded_quantity} → {line.actual_quantity} · value change {amount(line.value_delta)}</p>)}
          {preview.loan_reclassifications.map((line) => <p className="form-footnote" key={line.loan_id}>{line.lender}: {amount(line.amount)} moved to short-term loans · due within 12 months now {amount(line.current_portion_after)}</p>)}
          {preview.loan_reclassifications_skipped.map((line) => (
            <div className="party-row" key={line.loan_id}>
              <p className="form-footnote">
                {line.lender} ({amount(line.outstanding_balance)} outstanding) has no repayment term, so the part due within 12 months can't be worked out. Enter its term to include it.
              </p>
              <label className="field">
                <span>Months to repay, counted from {line.start_date}</span>
                <input type="number" min="1" max="600" step="1" value={termInputs[line.loan_id] ?? ""} onChange={(event) => setTermInputs((current) => ({ ...current, [line.loan_id]: event.target.value }))} placeholder="e.g. 24" />
              </label>
              <button className="button button-secondary" type="button" disabled={busy || !termInputs[line.loan_id]} onClick={() => void saveLoanTerm(line.loan_id)}>Save term</button>
            </div>
          ))}
          <div className="form-actions">
            <button className="button button-primary" type="button" disabled={busy} onClick={() => void confirmClose()}>{busy ? <LoaderCircle size={16} className="spin" /> : <Check size={16} />} Confirm and post close</button>
            <button className="button button-secondary" type="button" disabled={busy} onClick={() => { setPreview(null); setPreviewRequest(null); }}>Discard preview</button>
          </div>
        </section>
      ) : null}

      {closes.length ? (
        <section className="surface form-surface">
          <div className="section-title-row"><div><h2>Closed periods</h2><p>Previously confirmed periods cannot be closed again.</p></div></div>
          {closes.map((close) => <p className="form-footnote" key={close.period}>{close.period.slice(0, 7)} · Journal {close.journal_entry_id ?? "No adjustments"}</p>)}
        </section>
      ) : null}
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
    </div>
  );
}
