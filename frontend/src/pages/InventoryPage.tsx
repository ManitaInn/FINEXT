import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Boxes, ClipboardCheck, LoaderCircle } from "lucide-react";

import { api, type AccountBalances, type InventoryItem, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";
import LoadingState from "../components/LoadingState";

interface InventoryPageProps {
  businessId: UUID;
}

function money(value: string | number) {
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function InventoryPage({ businessId }: InventoryPageProps) {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [balances, setBalances] = useState<AccountBalances | null>(null);
  const [selectedItem, setSelectedItem] = useState("");
  const [actualQuantity, setActualQuantity] = useState("");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [inventoryItems, accountBalances] = await Promise.all([api.listInventoryItems(businessId), api.getBalances(businessId)]);
      setItems(inventoryItems);
      setBalances(accountBalances);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setLoading(false);
    }
  }, [businessId]);

  useEffect(() => { void load(); }, [load, refreshKey]);

  async function reconcileStock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await api.reconcileInventory(businessId, { item_name: selectedItem, actual_quantity: actualQuantity, reason: reason.trim() });
      setSuccess("Inventory reconciled and the adjustment was recorded.");
      setActualQuantity("");
      setReason("");
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  const onBooks = balances?.balances.inventory ?? 0;

  return (
    <div className="page-stack">
      <PageHeading eyebrow="WORKSPACE / INVENTORY" title="Inventory overview" description="Purchases and sales in Bookkeeping update these stock quantities automatically." />
      <div className="inventory-summary-row inventory-summary-two">
        <section className="surface inventory-stat"><span className="eyebrow">TRACKED ITEMS</span><strong>{items.length}</strong><span>Products with named stock</span></section>
        <section className="surface inventory-stat"><span className="eyebrow">VALUE ON BOOKS</span><strong>{money(onBooks)}</strong><span>General-ledger inventory balance</span></section>
      </div>

      <div className="inventory-layout">
        <section className="surface inventory-table-surface">
          <div className="history-heading"><div><span className="eyebrow">STOCK REGISTER</span><h2>Tracked items</h2><p>Average unit cost is used to calculate COGS when stock is sold.</p></div></div>
          {loading ? <LoadingState label="Loading stock register" /> : items.length ? <div className="table-scroll"><table><thead><tr><th>Item</th><th className="numeric-cell">Quantity</th><th className="numeric-cell">Average cost</th><th className="numeric-cell">Total value</th></tr></thead><tbody>{items.map((item) => <tr key={item.item_name}><td><strong>{item.item_name}</strong></td><td className="numeric-cell">{Number(item.quantity).toLocaleString(undefined, { maximumFractionDigits: 3 })}</td><td className="numeric-cell">{money(item.average_unit_cost)}</td><td className="numeric-cell"><strong>{money(item.total_cost)}</strong></td></tr>)}</tbody></table></div> : <div className="empty-state"><div className="empty-icon"><Boxes size={21} /></div><h3>No named items</h3><p>Add opening inventory items during setup. Record new purchases in Bookkeeping.</p></div>}
        </section>

        <section className="surface form-surface add-stock-surface">
          <div className="section-title-row"><div className="section-icon"><ClipboardCheck size={18} /></div><div><h2>Reconcile stock</h2><p>Compare a physical count with the quantity recorded in FINEXT.</p></div></div>
          <form className="stack-form" onSubmit={reconcileStock}>
            <label className="field"><span>Product</span><select required disabled={!items.length} value={selectedItem} onChange={(event) => setSelectedItem(event.target.value)}><option value="">{items.length ? "Choose a product" : "No products available yet"}</option>{items.map((item) => <option key={item.item_name} value={item.item_name}>{item.item_name} · {Number(item.quantity).toLocaleString(undefined, { maximumFractionDigits: 3 })} recorded</option>)}</select></label>
            <label className="field"><span>Actual quantity counted</span><input required min="0" step="0.001" type="number" value={actualQuantity} onChange={(event) => setActualQuantity(event.target.value)} placeholder="0.000" /></label>
            <label className="field"><span>Reason</span><textarea required rows={3} maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Damaged stock found during count" /></label>
            <button className="button button-primary full-button" type="submit" disabled={busy || !items.length}>{busy ? <LoaderCircle size={16} className="spin" /> : <ClipboardCheck size={16} />} Record adjustment</button>
          </form>
          <p className="form-footnote">Purchases and sales should be entered in Bookkeeping. Reconciliation records only the difference and its reason.</p>
        </section>
      </div>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
    </div>
  );
}