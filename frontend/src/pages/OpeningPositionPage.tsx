import { Fragment, useEffect, useState, type FormEvent } from "react";
import { ArrowRight, LoaderCircle, Plus, RotateCcw, Trash2 } from "lucide-react";

import { api, type OpeningPosition, type OpeningPositionCreate, type PartyOpeningBalance, type UUID } from "../lib/api";
import { BALANCE_ERROR, describeError } from "../lib/errors";
import { Term } from "../lib/wording";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";
import LoadingState from "../components/LoadingState";

interface OpeningPositionPageProps {
  businessId: UUID;
  onComplete: () => void;
}

const BALANCE_FIELDS: { key: keyof OpeningPositionCreate; label: string; group: string }[] = [
  { key: "cash", label: "Cash on hand", group: "Current assets" },
  { key: "bank_balance", label: "Bank balance", group: "Current assets" },
  { key: "mobile_wallet_balance", label: "Mobile wallet", group: "Current assets" },
  { key: "inventory", label: "Inventory value", group: "Current assets" },
  { key: "prepaid_expenses", label: "Prepaid & other current assets", group: "Current assets" },
  { key: "accounts_receivable", label: "Accounts receivable", group: "Current assets" },
  { key: "fixed_assets", label: "Fixed assets", group: "Long-term assets" },
  { key: "accumulated_depreciation", label: "Accumulated depreciation", group: "Long-term assets" },
  { key: "other_long_term_assets", label: "Other long-term assets", group: "Long-term assets" },
  { key: "outstanding_loans", label: "Other / unclassified loans", group: "Liabilities" },
  { key: "short_term_bank_loans", label: "Short-term bank / MFI loans", group: "Liabilities" },
  { key: "short_term_borrowings", label: "Short-term informal borrowings", group: "Liabilities" },
  { key: "long_term_loans", label: "Long-term loans", group: "Liabilities" },
  { key: "lease_obligations", label: "Lease obligations", group: "Liabilities" },
  { key: "accounts_payable", label: "Accounts payable", group: "Liabilities" },
  { key: "customer_deposits", label: "Customer deposits held", group: "Liabilities" },
  { key: "accrued_expenses", label: "Accrued expenses", group: "Liabilities" },
  { key: "taxes_payable", label: "Taxes payable", group: "Liabilities" },
  { key: "owners_equity", label: "Owner capital", group: "Equity" },
  { key: "retained_earnings", label: "Retained earnings", group: "Equity" },
  { key: "revenue", label: "Sales revenue", group: "Sales & other income" },
  { key: "other_income", label: "Other income", group: "Sales & other income" },
  { key: "cost_of_goods_sold", label: "Cost of goods sold", group: "Cost of sales" },
  { key: "wages_expense", label: "Salaries & wages", group: "Operating expenses" },
  { key: "rent_expense", label: "Rent", group: "Operating expenses" },
  { key: "utilities_expense", label: "Utilities", group: "Operating expenses" },
  { key: "marketing_expense", label: "Marketing & advertising", group: "Operating expenses" },
  { key: "transport_expense", label: "Transport & delivery", group: "Operating expenses" },
  { key: "depreciation_expense", label: "Depreciation", group: "Operating expenses" },
  { key: "other_operating_expenses", label: "Other operating expenses", group: "Operating expenses" },
  { key: "interest_expense", label: "Interest expense", group: "Interest & tax" },
  { key: "income_tax_expense", label: "Income tax", group: "Interest & tax" },
  { key: "owner_drawings", label: "Owner drawings", group: "Owner activity" },
];

const PERIOD_GROUPS = new Set(["Sales & other income", "Cost of sales", "Operating expenses", "Interest & tax", "Owner activity"]);
const FRESH_KEYS = BALANCE_FIELDS.filter((field) => !PERIOD_GROUPS.has(field.group)).map((field) => field.key);

const ENTRY_COPY = {
  start_fresh: { title: "Start from today", help: "Enter what the business owns and owes today. No earlier income figures needed." },
  historical: { title: "Enter existing balances", help: "Enter current balances and income totals from your records, through the date you select." },
} as const;

function newParty(): PartyOpeningBalance {
  return { party_name: "", amount: "" };
}

export default function OpeningPositionPage({ businessId, onComplete }: OpeningPositionPageProps) {
  const [entryMethod, setEntryMethod] = useState<OpeningPositionCreate["entry_method"]>("start_fresh");
  const [asOfDate, setAsOfDate] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [longTermMonths, setLongTermMonths] = useState("");
  const [equipmentYears, setEquipmentYears] = useState("");
  const [customers, setCustomers] = useState<PartyOpeningBalance[]>([]);
  const [customerDeposits, setCustomerDeposits] = useState<PartyOpeningBalance[]>([]);
  const [suppliers, setSuppliers] = useState<PartyOpeningBalance[]>([]);
  const [showIncompleteConfirm, setShowIncompleteConfirm] = useState(false);
  const [showZeroStartConfirm, setShowZeroStartConfirm] = useState(false);
  const [saved, setSaved] = useState<OpeningPosition | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const isFresh = entryMethod === "start_fresh";
  const visibleFields = isFresh ? BALANCE_FIELDS.filter((f) => FRESH_KEYS.includes(f.key)) : BALANCE_FIELDS;
  const visibleGroups = Array.from(new Set(visibleFields.map((f) => f.group)));
  const missingBalanceFields = visibleFields.filter(({ key }) => key !== "owners_equity" && !values[key]?.trim());
  const hasLongTermLoans = visibleFields.some((field) => field.key === "long_term_loans") && Number(values.long_term_loans || 0) > 0;
  const hasEquipment = visibleFields.some((field) => field.key === "fixed_assets") && Number(values.fixed_assets || 0) > 0;

  useEffect(() => {
    let current = true;
    setLoading(true);
    api.getOpeningPosition(businessId)
      .then((position) => { if (current) setSaved(position); })
      .catch((cause: unknown) => {
        if (!current) return;
        if ("status" in (cause as object) && (cause as { status?: number }).status !== 404) setError(describeError(cause));
        setSaved(null);
      })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [businessId, refreshKey]);

  // Start Fresh begins today, so default the date.
  useEffect(() => {
    if (isFresh && !asOfDate) setAsOfDate(new Date().toISOString().slice(0, 10));
  }, [isFresh]);

  function setParty(setter: (items: PartyOpeningBalance[]) => void, current: PartyOpeningBalance[], index: number, key: keyof PartyOpeningBalance, value: string) {
    setter(current.map((item, itemIndex) => itemIndex === index ? { ...item, [key]: value } : item));
  }

  function saveOpening(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSuccess(null);

    const enteredBalance = visibleFields.some(({ key }) => key !== "owners_equity" && Boolean(values[key]?.trim()));
    if (!enteredBalance) {
      if (isFresh) {
        setShowZeroStartConfirm(true);
        return;
      }
      setError("Enter at least one balance or historical income amount before saving.");
      return;
    }
    const allocationError = validateAllocations([
      { rows: customers, balance: values.accounts_receivable, label: "Customer receivables" },
      { rows: customerDeposits, balance: values.customer_deposits, label: "Customer deposits" },
      { rows: suppliers, balance: values.accounts_payable, label: "Supplier payables" },
    ]);
    if (allocationError) {
      setError(allocationError);
      return;
    }

    if (missingBalanceFields.length > 0) {
      setShowIncompleteConfirm(true);
      return;
    }
    void persistOpening();
  }

  async function persistOpening() {
    setBusy(true);
    const payload: OpeningPositionCreate = { entry_method: entryMethod };
    if (asOfDate) payload.as_of_date = asOfDate;
    // Only send fields that belong to the chosen method, so hidden values are never submitted.
    for (const { key } of visibleFields) {
      if (values[key]) (payload as any)[key] = values[key];
    }
    if (payload.long_term_loans && Number(payload.long_term_loans) > 0) {
      payload.long_term_loans_term_months = Number(longTermMonths);
    }
    if (payload.fixed_assets && Number(payload.fixed_assets) > 0 && equipmentYears) {
      payload.fixed_assets_useful_life_years = Number(equipmentYears);
    }
    if (!isFresh) {
      payload.customer_receivables = customers.filter((item) => item.party_name.trim() && item.amount !== "");
      payload.customer_deposit_balances = customerDeposits.filter((item) => item.party_name.trim() && item.amount !== "");
      payload.supplier_payables = suppliers.filter((item) => item.party_name.trim() && item.amount !== "");
    }
    try {
      const result = await api.createOpeningPosition(businessId, payload);
      setSaved(result);
      setSuccess("Opening balances saved successfully. Taking you to your Overview…");
      setTimeout(onComplete, 1500);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <LoadingState label="Loading opening position" />;

  return (
    <div className="page-stack">
      <PageHeading eyebrow="BUSINESS SETUP / OPENING POSITION" title="Starting balances" description="Enter the date and at least one balance or historical activity amount. Leave accounts that do not apply blank. This can only be saved once." />
      {saved ? (
        <section className="surface saved-position">
          <div className="saved-position-top"><div><span className="eyebrow">OPENING POSITION SET</span><h2>{saved.as_of_date || "Starting balances"}</h2></div><span className="status-pill status-good">Saved</span></div>
          <div className="balance-chip-grid">
            {BALANCE_FIELDS.filter(({ key }) => saved[key] != null).map(({ key, label }) => <div className="balance-chip" key={key}><span>{label}</span><strong>{Number(saved[key]).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong></div>)}
            {saved.long_term_loans_term_months ? <div className="balance-chip"><span>Long-term loans: months left to repay</span><strong>{saved.long_term_loans_term_months}</strong></div> : null}
          </div>
          <p className="muted-copy">Opening positions are immutable through this form. To correct one, contact the backend administrator.</p>
        </section>
      ) : (
        <form onSubmit={saveOpening} className="page-stack compact-stack">
              <section className="surface form-surface">
                <div className="choice-grid">
                  {(Object.keys(ENTRY_COPY) as (keyof typeof ENTRY_COPY)[]).map((method) => (
                    <button type="button" key={method} className={`choice-card ${entryMethod === method ? "choice-active" : ""}`} onClick={() => setEntryMethod(method)}>
                      <strong>{ENTRY_COPY[method].title}</strong>
                      <span>{ENTRY_COPY[method].help}</span>
                    </button>
                  ))}
                </div>
                <div className="form-grid opening-meta">
                  <label className="field">
                    <span>{isFresh ? "Starting date" : "Balances and activity through"}</span>
                    <input type="date" required value={asOfDate} onChange={(event) => setAsOfDate(event.target.value)} />
                  </label>
                </div>
              </section>
              {visibleGroups.map((group) => (
                <section className="surface form-surface" key={group}>
                  <div className="section-title-row"><div><h2><Term>{group}</Term></h2><p>Enter the value for each account, or leave it blank.</p></div></div>
                  <div className="form-grid">
                    {visibleFields.filter((field) => field.group === group).map(({ key, label }) => (
                      <Fragment key={key}>
                        <label className="field"><span><Term>{label}</Term>{key === "owners_equity" ? " (calculated if blank)" : ""}</span><input min={key === "retained_earnings" || key === "owners_equity" ? undefined : "0"} step="0.01" type="number" inputMode="decimal" value={values[key] ?? ""} onChange={(event) => setValues((current) => ({ ...current, [key]: event.target.value }))} placeholder="0.00" /></label>
                        {key === "inventory" ? (
                          <p className="field-note">Stock you already have is counted as cost of goods on your first day, the same way new stock is counted when you buy it.</p>
                        ) : null}
                        {key === "fixed_assets" && hasEquipment ? (
                          <label className="field"><span>Years the equipment will still be used <small>Its remaining value is spread over these years at month-end</small></span><input required min="1" max="100" step="1" type="number" inputMode="numeric" value={equipmentYears} onChange={(event) => setEquipmentYears(event.target.value)} placeholder="e.g. 5" /></label>
                        ) : null}
                        {key === "long_term_loans" && hasLongTermLoans ? (
                          <label className="field"><span>Months left to repay the long-term loans <small>Counted from the date above; month-end moves the part due within 12 months to short-term loans</small></span><input required min="1" max="600" step="1" type="number" inputMode="numeric" value={longTermMonths} onChange={(event) => setLongTermMonths(event.target.value)} placeholder="e.g. 24" /></label>
                        ) : null}
                      </Fragment>
                    ))}
                  </div>
                </section>
              ))}

              {!isFresh && (
                <>
                  <section className="surface form-surface">
                    <div className="section-title-row"><div><h2>Outstanding customer balances</h2><p>Allocate the receivables total to individual customers.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add customer balance" onClick={() => setCustomers((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                    {customers.length ? customers.map((item, index) => (
                      <div className="party-row" key={`customer-${index}`}><label className="field"><span>Customer</span><input required value={item.party_name} onChange={(event) => setParty(setCustomers, customers, index, "party_name", event.target.value)} placeholder="Customer name" /></label><label className="field"><span>Amount due</span><input required min="0.01" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setCustomers, customers, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove customer" onClick={() => setCustomers((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                    )) : <p className="inline-empty">No customer allocations added.</p>}
                  </section>

                  <section className="surface form-surface">
                    <div className="section-title-row"><div><h2>Customer deposits held</h2><p>Allocate deposits received in advance to the customers who paid them.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add customer deposit" onClick={() => setCustomerDeposits((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                    {customerDeposits.length ? customerDeposits.map((item, index) => (
                      <div className="party-row" key={`customer-deposit-${index}`}><label className="field"><span>Customer</span><input required value={item.party_name} onChange={(event) => setParty(setCustomerDeposits, customerDeposits, index, "party_name", event.target.value)} placeholder="Customer name" /></label><label className="field"><span>Deposit held</span><input required min="0.01" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setCustomerDeposits, customerDeposits, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove customer deposit" onClick={() => setCustomerDeposits((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                    )) : <p className="inline-empty">No customer deposit allocations added.</p>}
                  </section>

                  <section className="surface form-surface">
                    <div className="section-title-row"><div><h2>Outstanding supplier balances</h2><p>Allocate the payables total to individual suppliers.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add supplier balance" onClick={() => setSuppliers((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                    {suppliers.length ? suppliers.map((item, index) => (
                      <div className="party-row" key={`supplier-${index}`}><label className="field"><span>Supplier</span><input required value={item.party_name} onChange={(event) => setParty(setSuppliers, suppliers, index, "party_name", event.target.value)} placeholder="Supplier name" /></label><label className="field"><span>Amount due</span><input required min="0.01" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setSuppliers, suppliers, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove supplier" onClick={() => setSuppliers((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                    )) : <p className="inline-empty">No supplier allocations added.</p>}
                  </section>
                </>
              )}
          <div className="form-actions"><button className="button button-primary" type="submit" disabled={busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <ArrowRight size={16} />} Save opening position</button></div>
        </form>
      )}
      {success ? <Notice kind="success">{success}</Notice> : null}
      {saved ? <button className="button button-quiet" type="button" onClick={() => setRefreshKey((key) => key + 1)}><RotateCcw size={15} /> Refresh data</button> : null}
      {error ? (
        <div className="opening-confirm-backdrop" onClick={(event) => { if (event.target === event.currentTarget) setError(null); }}>
          <section className="opening-confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="opening-error-title" aria-describedby="opening-error-copy">
            <span className="eyebrow">CHECK YOUR ENTRIES</span>
            <h2 id="opening-error-title">{error === BALANCE_ERROR ? "Your starting balances don't add up" : "A required entry is missing or invalid"}</h2>
            <p id="opening-error-copy">{error}</p>
            <div className="opening-confirm-actions">
              <button className="button button-primary" type="button" autoFocus onClick={() => setError(null)}>Review entries</button>
            </div>
          </section>
        </div>
      ) : null}
      {showZeroStartConfirm ? (
        <div className="opening-confirm-backdrop" onClick={(event) => { if (event.target === event.currentTarget) setShowZeroStartConfirm(false); }}>
          <section className="opening-confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="zero-start-title" aria-describedby="zero-start-copy">
            <span className="eyebrow">CONFIRM STARTING FROM ZERO</span>
            <h2 id="zero-start-title">Start this business at $0?</h2>
            <p id="zero-start-copy">You haven’t entered any starting balances. Are you sure you want to begin from $0 as of {asOfDate}?</p>
            <div className="opening-confirm-actions">
              <button className="button button-secondary" type="button" onClick={() => setShowZeroStartConfirm(false)}>Review entries</button>
              <button className="button button-primary" type="button" disabled={busy} onClick={() => { setShowZeroStartConfirm(false); void persistOpening(); }}>Yes, start from $0</button>
            </div>
          </section>
        </div>
      ) : null}
      {showIncompleteConfirm ? (
        <div className="opening-confirm-backdrop" onClick={(event) => { if (event.target === event.currentTarget) setShowIncompleteConfirm(false); }}>
          <section className="opening-confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="opening-confirm-title" aria-describedby="opening-confirm-copy">
            <span className="eyebrow">{isFresh ? "CONFIRM STARTING BALANCES" : "CHECK YOUR ENTRIES"}</span>
            <h2 id="opening-confirm-title">{isFresh ? "Start from these amounts?" : "Some fields are blank"}</h2>
            <p id="opening-confirm-copy">{isFresh
              ? `This sets your starting point as of ${asOfDate}. Any of the ${missingBalanceFields.length} blank balances will start at zero. Are you sure you want to continue?`
              : `You left ${missingBalanceFields.length} balance or activity fields blank. Blank fields will be saved as zero. Owner capital will be calculated if left blank.`}</p>
            <div className="opening-confirm-actions">
              <button className="button button-secondary" type="button" onClick={() => setShowIncompleteConfirm(false)}>Review {isFresh ? "amounts" : "entries"}</button>
              <button className="button button-primary" type="button" disabled={busy} onClick={() => { setShowIncompleteConfirm(false); void persistOpening(); }}>{isFresh ? "Yes, start today" : "Continue and save"}</button>
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
}

function validateAllocations(groups: Array<{ rows: PartyOpeningBalance[]; balance: string | undefined; label: string }>) {
  for (const { rows, balance, label } of groups) {
    const filled = rows.filter((row) => row.party_name.trim() || row.amount !== "");
    if (!filled.length) continue;
    if (filled.some((row) => !row.party_name.trim() || row.amount === "" || Number(row.amount) <= 0)) {
      return `Complete or remove every ${label.toLowerCase()} allocation row.`;
    }
    if (balance === undefined || balance === "") {
      return `Enter the ${label.toLowerCase()} total before allocating it to parties.`;
    }
    const allocatedCents = filled.reduce((total, row) => total + Math.round(Number(row.amount) * 100), 0);
    const balanceCents = Math.round(Number(balance) * 100);
    if (allocatedCents !== balanceCents) {
      return `${label} allocations must add up to ${Number(balance).toFixed(2)}.`;
    }
  }
  return null;
}
