import { Fragment, useEffect, useState, type FormEvent } from "react";
import { ArrowRight, LoaderCircle, Plus, RotateCcw, Trash2 } from "lucide-react";

import { api, type OpeningInventoryItem, type OpeningPosition, type OpeningPositionCreate, type PartyOpeningBalance, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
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
  { key: "prepaid_expenses", label: "Prepaid expenses", group: "Current assets" },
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
];

// Start Fresh only collects money the business holds today.
const FRESH_KEYS: (keyof OpeningPositionCreate)[] = ["cash", "bank_balance", "mobile_wallet_balance"];

const ENTRY_COPY = {
  start_fresh: { title: "Start from today", help: "Enter the money you have right now. No past records needed." },
  historical: { title: "Enter existing balances", help: "Recreate your current balance sheet from your existing records." },
} as const;

function newParty(): PartyOpeningBalance {
  return { party_name: "", amount: "" };
}

function newInventoryItem(): OpeningInventoryItem {
  return { item_name: "", quantity: "", unit_cost: "" };
}

export default function OpeningPositionPage({ businessId, onComplete }: OpeningPositionPageProps) {
  const [entryMethod, setEntryMethod] = useState<OpeningPositionCreate["entry_method"]>("start_fresh");
  const [asOfDate, setAsOfDate] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [longTermMonths, setLongTermMonths] = useState("");
  const [customers, setCustomers] = useState<PartyOpeningBalance[]>([]);
  const [customerDeposits, setCustomerDeposits] = useState<PartyOpeningBalance[]>([]);
  const [suppliers, setSuppliers] = useState<PartyOpeningBalance[]>([]);
  const [openingInventoryItems, setOpeningInventoryItems] = useState<OpeningInventoryItem[]>([]);
  const [saved, setSaved] = useState<OpeningPosition | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const isFresh = entryMethod === "start_fresh";
  const visibleFields = isFresh ? BALANCE_FIELDS.filter((f) => FRESH_KEYS.includes(f.key)) : BALANCE_FIELDS;
  const visibleGroups = Array.from(new Set(visibleFields.map((f) => f.group)));
  const populatedInventoryItems = openingInventoryItems.filter((item) => item.item_name.trim() && item.quantity !== "" && item.unit_cost !== "");
  const openingInventoryTotal = populatedInventoryItems.reduce((total, item) => total + Number(item.quantity) * Number(item.unit_cost), 0).toFixed(2);
  const hasOpeningInventoryTotal = populatedInventoryItems.length > 0;
  const hasLongTermLoans = visibleFields.some((field) => field.key === "long_term_loans") && Number(values.long_term_loans || 0) > 0;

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

  function setOpeningInventoryItem(index: number, key: keyof OpeningInventoryItem, value: string) {
    setOpeningInventoryItems((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, [key]: value } : item));
  }

  async function saveOpening(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    const payload: OpeningPositionCreate = { entry_method: entryMethod };
    if (asOfDate) payload.as_of_date = asOfDate;
    // Only send fields that belong to the chosen method, so hidden values are never submitted.
    for (const { key } of visibleFields) {
      if (values[key]) (payload as any)[key] = values[key];
    }
    if (payload.long_term_loans && Number(payload.long_term_loans) > 0) {
      payload.long_term_loans_term_months = Number(longTermMonths);
    }
    if (!isFresh) {
      payload.customer_receivables = customers.filter((item) => item.party_name.trim() && item.amount !== "");
      payload.customer_deposit_balances = customerDeposits.filter((item) => item.party_name.trim() && item.amount !== "");
      payload.supplier_payables = suppliers.filter((item) => item.party_name.trim() && item.amount !== "");
      payload.opening_inventory_items = populatedInventoryItems;
      if (hasOpeningInventoryTotal) payload.inventory = openingInventoryTotal;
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
      <PageHeading eyebrow="BUSINESS SETUP / OPENING POSITION" title="Starting balances" description="Set the starting point for this business. This can only be saved once." />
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
                    <span>{isFresh ? "Starting date" : "Balances as of"}</span>
                    <input type="date" required={isFresh} value={asOfDate} onChange={(event) => setAsOfDate(event.target.value)} />
                  </label>
                </div>
              </section>
              {visibleGroups.map((group) => (
                <section className="surface form-surface" key={group}>
                  <div className="section-title-row"><div><h2>{group}</h2><p>Enter the value for each account, or leave it blank.</p></div></div>
                  <div className="form-grid">
                    {visibleFields.filter((field) => field.group === group).map(({ key, label }) => (
                      <Fragment key={key}>
                        <label className="field"><span>{label}{key === "owners_equity" ? " (calculated if blank)" : ""}{key === "inventory" && hasOpeningInventoryTotal ? " (calculated)" : ""}</span><input min="0" step="0.01" type="number" inputMode="decimal" readOnly={key === "inventory" && hasOpeningInventoryTotal} value={key === "inventory" && hasOpeningInventoryTotal ? openingInventoryTotal : values[key] ?? ""} onChange={(event) => setValues((current) => ({ ...current, [key]: event.target.value }))} placeholder="0.00" /></label>
                        {key === "long_term_loans" && hasLongTermLoans ? (
                          <label className="field"><span>Months left to repay the long-term loans <small>Counted from the date above; month-end moves the part due within 12 months to short-term loans</small></span><input required min="1" max="600" step="1" type="number" inputMode="numeric" value={longTermMonths} onChange={(event) => setLongTermMonths(event.target.value)} placeholder="e.g. 24" /></label>
                        ) : null}
                      </Fragment>
                    ))}
                  </div>
                </section>
              ))}

              {!isFresh && (
                <section className="surface form-surface">
                  <div className="section-title-row"><div><h2>Opening inventory items</h2><p>Optional: enter products once so stock can be tracked after setup. The inventory total is calculated automatically.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add opening inventory item" onClick={() => setOpeningInventoryItems((current) => [...current, newInventoryItem()])}><Plus size={17} /></button></div>
                  {openingInventoryItems.length ? openingInventoryItems.map((item, index) => (
                    <div className="opening-inventory-row" key={`opening-inventory-${index}`}><label className="field"><span>Product</span><input value={item.item_name} onChange={(event) => setOpeningInventoryItem(index, "item_name", event.target.value)} placeholder="e.g. Rice" /></label><label className="field"><span>Quantity</span><input min="0.001" step="0.001" type="number" value={item.quantity} onChange={(event) => setOpeningInventoryItem(index, "quantity", event.target.value)} placeholder="0.000" /></label><label className="field"><span>Unit cost</span><input min="0.0001" step="0.0001" type="number" value={item.unit_cost} onChange={(event) => setOpeningInventoryItem(index, "unit_cost", event.target.value)} placeholder="0.0000" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove opening inventory item" onClick={() => setOpeningInventoryItems((current) => current.filter((_, itemIndex) => itemIndex !== index))}><Trash2 size={16} /></button></div>
                  )) : <p className="inline-empty">No opening inventory items added.</p>}
                  {hasOpeningInventoryTotal ? <p className="form-footnote">Opening inventory total: {openingInventoryTotal}</p> : null}
                </section>
              )}

              {!isFresh && (
                <>
                  <section className="surface form-surface">
                    <div className="section-title-row"><div><h2>Outstanding customer balances</h2><p>Allocate the receivables total to individual customers.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add customer balance" onClick={() => setCustomers((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                    {customers.length ? customers.map((item, index) => (
                      <div className="party-row" key={`customer-${index}`}><label className="field"><span>Customer</span><input value={item.party_name} onChange={(event) => setParty(setCustomers, customers, index, "party_name", event.target.value)} placeholder="Customer name" /></label><label className="field"><span>Amount due</span><input min="0" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setCustomers, customers, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove customer" onClick={() => setCustomers((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                    )) : <p className="inline-empty">No customer allocations added.</p>}
                  </section>

                  <section className="surface form-surface">
                    <div className="section-title-row"><div><h2>Customer deposits held</h2><p>Allocate deposits received in advance to the customers who paid them.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add customer deposit" onClick={() => setCustomerDeposits((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                    {customerDeposits.length ? customerDeposits.map((item, index) => (
                      <div className="party-row" key={`customer-deposit-${index}`}><label className="field"><span>Customer</span><input value={item.party_name} onChange={(event) => setParty(setCustomerDeposits, customerDeposits, index, "party_name", event.target.value)} placeholder="Customer name" /></label><label className="field"><span>Deposit held</span><input min="0" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setCustomerDeposits, customerDeposits, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove customer deposit" onClick={() => setCustomerDeposits((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                    )) : <p className="inline-empty">No customer deposit allocations added.</p>}
                  </section>

                  <section className="surface form-surface">
                    <div className="section-title-row"><div><h2>Outstanding supplier balances</h2><p>Allocate the payables total to individual suppliers.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add supplier balance" onClick={() => setSuppliers((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                    {suppliers.length ? suppliers.map((item, index) => (
                      <div className="party-row" key={`supplier-${index}`}><label className="field"><span>Supplier</span><input value={item.party_name} onChange={(event) => setParty(setSuppliers, suppliers, index, "party_name", event.target.value)} placeholder="Supplier name" /></label><label className="field"><span>Amount due</span><input min="0" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setSuppliers, suppliers, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove supplier" onClick={() => setSuppliers((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                    )) : <p className="inline-empty">No supplier allocations added.</p>}
                  </section>
                </>
              )}
          <div className="form-actions"><button className="button button-primary" type="submit" disabled={busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <ArrowRight size={16} />} Save opening position</button></div>
        </form>
      )}
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
      {saved ? <button className="button button-quiet" type="button" onClick={() => setRefreshKey((key) => key + 1)}><RotateCcw size={15} /> Refresh data</button> : null}
    </div>
  );
}