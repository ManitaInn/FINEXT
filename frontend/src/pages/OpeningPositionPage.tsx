import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, LoaderCircle, Plus, RotateCcw, Trash2 } from "lucide-react";

import { api, type OpeningPosition, type OpeningPositionCreate, type PartyOpeningBalance, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import ImportWizard from "../components/ImportWizard";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface OpeningPositionPageProps {
  businessId: UUID;
  onComplete: () => void;
}

const BALANCE_FIELDS: { key: keyof OpeningPositionCreate; label: string; group: string }[] = [
  { key: "cash", label: "Cash on hand", group: "Current assets" },
  { key: "bank_balance", label: "Bank balance", group: "Current assets" },
  { key: "mobile_wallet_balance", label: "Mobile wallet", group: "Current assets" },
  { key: "inventory", label: "Inventory value", group: "Current assets" },
  { key: "accounts_receivable", label: "Accounts receivable", group: "Current assets" },
  { key: "fixed_assets", label: "Fixed assets", group: "Long-term assets" },
  { key: "outstanding_loans", label: "Outstanding loans", group: "Liabilities" },
  { key: "accounts_payable", label: "Accounts payable", group: "Liabilities" },
  { key: "owners_equity", label: "Owner equity", group: "Equity" },
];

const AMOUNT_FIELDS = BALANCE_FIELDS.map((field) => field.key).filter((key) => key !== "owners_equity") as Exclude<keyof OpeningPositionCreate, "entry_method" | "as_of_date" | "owners_equity" | "customer_receivables" | "supplier_payables">[];

function newParty(): PartyOpeningBalance {
  return { party_name: "", amount: "" };
}

export default function OpeningPositionPage({ businessId, onComplete }: OpeningPositionPageProps) {
  const [mode, setMode] = useState<"manual" | "import">("manual");
  const [entryMethod, setEntryMethod] = useState<OpeningPositionCreate["entry_method"]>("start_fresh");
  const [asOfDate, setAsOfDate] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [customers, setCustomers] = useState<PartyOpeningBalance[]>([]);
  const [suppliers, setSuppliers] = useState<PartyOpeningBalance[]>([]);
  const [saved, setSaved] = useState<OpeningPosition | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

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

  function setParty(setter: (items: PartyOpeningBalance[]) => void, current: PartyOpeningBalance[], index: number, key: keyof PartyOpeningBalance, value: string) {
    setter(current.map((item, itemIndex) => itemIndex === index ? { ...item, [key]: value } : item));
  }

  async function saveOpening(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    const payload: OpeningPositionCreate = { entry_method: entryMethod };
    if (asOfDate) payload.as_of_date = asOfDate;
    for (const key of AMOUNT_FIELDS) {
      if (values[key]) payload[key] = values[key];
    }
    if (values.owners_equity) payload.owners_equity = values.owners_equity;
    payload.customer_receivables = customers.filter((item) => item.party_name.trim() && item.amount !== "");
    payload.supplier_payables = suppliers.filter((item) => item.party_name.trim() && item.amount !== "");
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

  if (loading) return <div className="loading-state"><LoaderCircle className="spin" /> Loading opening position…</div>;

  return (
    <div className="page-stack">
      <PageHeading eyebrow="BUSINESS SETUP / OPENING POSITION" title="Starting balances" description="Set the starting point for this business. This can only be saved once." />
      {saved ? (
        <section className="surface saved-position">
          <div className="saved-position-top"><div><span className="eyebrow">OPENING POSITION SET</span><h2>{saved.as_of_date || "Starting balances"}</h2></div><span className="status-pill status-good">Saved</span></div>
          <div className="balance-chip-grid">
            {BALANCE_FIELDS.map(({ key, label }) => <div className="balance-chip" key={key}><span>{label}</span><strong>{saved[key] == null ? "0.00" : Number(saved[key]).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong></div>)}
          </div>
          <p className="muted-copy">Opening positions are immutable through this form. To correct one, contact the backend administrator.</p>
        </section>
      ) : (
        <>
          <div className="segmented-control" role="tablist" aria-label="Opening position entry method">
            <button type="button" role="tab" aria-selected={mode === "manual"} className={mode === "manual" ? "segment-active" : ""} onClick={() => setMode("manual")}>Enter balances</button>
            <button type="button" role="tab" aria-selected={mode === "import"} className={mode === "import" ? "segment-active" : ""} onClick={() => setMode("import")}>Upload a sheet</button>
          </div>
          {mode === "manual" ? (
            <form onSubmit={saveOpening} className="page-stack compact-stack">
              <section className="surface form-surface">
                <div className="form-grid opening-meta">
                  <label className="field"><span>How are you starting?</span><select value={entryMethod} onChange={(event) => setEntryMethod(event.target.value as OpeningPositionCreate["entry_method"])}><option value="start_fresh">Start fresh</option><option value="historical">Enter historical balances</option></select></label>
                  <label className="field"><span>Balances as of</span><input type="date" value={asOfDate} onChange={(event) => setAsOfDate(event.target.value)} /></label>
                </div>
              </section>
              {(["Current assets", "Long-term assets", "Liabilities", "Equity"] as const).map((group) => (
                <section className="surface form-surface" key={group}>
                  <div className="section-title-row"><div><h2>{group}</h2><p>Enter the value for each account, or leave it blank.</p></div></div>
                  <div className="form-grid">
                    {BALANCE_FIELDS.filter((field) => field.group === group).map(({ key, label }) => (
                      <label className="field" key={key}><span>{label}{key === "owners_equity" ? " (calculated if blank)" : ""}</span><input min="0" step="0.01" type="number" inputMode="decimal" value={values[key] ?? ""} onChange={(event) => setValues((current) => ({ ...current, [key]: event.target.value }))} placeholder="0.00" /></label>
                    ))}
                  </div>
                </section>
              ))}

              <section className="surface form-surface">
                <div className="section-title-row"><div><h2>Outstanding customer balances</h2><p>Allocate the receivables total to individual customers.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add customer balance" onClick={() => setCustomers((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                {customers.length ? customers.map((item, index) => (
                  <div className="party-row" key={`customer-${index}`}><label className="field"><span>Customer</span><input value={item.party_name} onChange={(event) => setParty(setCustomers, customers, index, "party_name", event.target.value)} placeholder="Customer name" /></label><label className="field"><span>Amount due</span><input min="0" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setCustomers, customers, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove customer" onClick={() => setCustomers((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                )) : <p className="inline-empty">No customer allocations added.</p>}
              </section>

              <section className="surface form-surface">
                <div className="section-title-row"><div><h2>Outstanding supplier balances</h2><p>Allocate the payables total to individual suppliers.</p></div><button className="icon-button bordered-icon" type="button" aria-label="Add supplier balance" onClick={() => setSuppliers((current) => [...current, newParty()])}><Plus size={17} /></button></div>
                {suppliers.length ? suppliers.map((item, index) => (
                  <div className="party-row" key={`supplier-${index}`}><label className="field"><span>Supplier</span><input value={item.party_name} onChange={(event) => setParty(setSuppliers, suppliers, index, "party_name", event.target.value)} placeholder="Supplier name" /></label><label className="field"><span>Amount due</span><input min="0" step="0.01" type="number" value={item.amount} onChange={(event) => setParty(setSuppliers, suppliers, index, "amount", event.target.value)} placeholder="0.00" /></label><button className="icon-button danger-icon" type="button" aria-label="Remove supplier" onClick={() => setSuppliers((current) => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></div>
                )) : <p className="inline-empty">No supplier allocations added.</p>}
              </section>
              <div className="form-actions"><button className="button button-primary" type="submit" disabled={busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <ArrowRight size={16} />} Save opening position</button></div>
            </form>
          ) : <ImportWizard kind="opening" businessId={businessId} onComplete={onComplete} />}
        </>
      )}
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
      {saved ? <button className="button button-quiet" type="button" onClick={() => setRefreshKey((key) => key + 1)}><RotateCcw size={15} /> Refresh data</button> : null}
    </div>
  );
}