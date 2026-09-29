import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Boxes, LoaderCircle, PackagePlus, Plus } from "lucide-react";

import { api, type AccountBalances, type InventoryItem, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface InventoryPageProps {
  businessId: UUID;
}

function money(value: string | number) {
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function InventoryPage({ businessId }: InventoryPageProps) {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [balances, setBalances] = useState<AccountBalances | null>(null);
  const [itemName, setItemName] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unitCost, setUnitCost] = useState("");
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

  async function addStock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await api.addOpeningStock(businessId, { item_name: itemName.trim(), quantity, unit_cost: unitCost });
      setSuccess("Opening stock assigned to inventory.");
      setItemName("");
      setQuantity("");
      setUnitCost("");
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  const onBooks = balances?.balances.inventory ?? 0;
  const namedValue = items.reduce((sum, item) => sum + Number(item.total_cost), 0);
  const unassignedValue = Math.max(0, Number(onBooks) - namedValue);

  return (
    <div className="page-stack">
      <PageHeading eyebrow="WORKSPACE / INVENTORY" title="Inventory" description="Track named products and their weighted-average cost." />
      <div className="inventory-summary-row">
        <section className="surface inventory-stat"><span className="eyebrow">TRACKED ITEMS</span><strong>{items.length}</strong><span>Products with named stock</span></section>
        <section className="surface inventory-stat"><span className="eyebrow">VALUE ON BOOKS</span><strong>{money(onBooks)}</strong><span>General-ledger inventory balance</span></section>
        <section className="surface inventory-stat"><span className="eyebrow">UNASSIGNED OPENING VALUE</span><strong>{money(unassignedValue)}</strong><span>Available to assign to named items</span></section>
      </div>

      <div className="inventory-layout">
        <section className="surface inventory-table-surface">
          <div className="history-heading"><div><span className="eyebrow">STOCK REGISTER</span><h2>Tracked items</h2><p>Average unit cost is used to calculate COGS when stock is sold.</p></div></div>
          {loading ? <div className="loading-state"><LoaderCircle className="spin" /> Loading inventory…</div> : items.length ? <div className="table-scroll"><table><thead><tr><th>Item</th><th className="numeric-cell">Quantity</th><th className="numeric-cell">Average cost</th><th className="numeric-cell">Total value</th></tr></thead><tbody>{items.map((item) => <tr key={item.item_name}><td><strong>{item.item_name}</strong></td><td className="numeric-cell">{Number(item.quantity).toLocaleString(undefined, { maximumFractionDigits: 3 })}</td><td className="numeric-cell">{money(item.average_unit_cost)}</td><td className="numeric-cell"><strong>{money(item.total_cost)}</strong></td></tr>)}</tbody></table></div> : <div className="empty-state"><div className="empty-icon"><Boxes size={21} /></div><h3>No named items</h3><p>Assign existing opening inventory here. Record new purchases in Bookkeeping.</p></div>}
        </section>

        <section className="surface form-surface add-stock-surface">
          <div className="section-title-row"><div className="section-icon"><PackagePlus size={18} /></div><div><h2>Assign opening stock</h2><p>Uses unassigned inventory value already on the books.</p></div></div>
          <form className="stack-form" onSubmit={addStock}>
            <label className="field"><span>Product name</span><input required value={itemName} onChange={(event) => setItemName(event.target.value)} placeholder="e.g. Rice" /></label>
            <label className="field"><span>Quantity on hand</span><input required min="0.001" step="0.001" type="number" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="0.000" /></label>
            <label className="field"><span>Unit cost</span><input required min="0.0001" step="0.0001" type="number" value={unitCost} onChange={(event) => setUnitCost(event.target.value)} placeholder="0.0000" /></label>
            <button className="button button-primary full-button" type="submit" disabled={busy || unassignedValue <= 0}>{busy ? <LoaderCircle size={16} className="spin" /> : <Plus size={16} />} Assign stock</button>
          </form>
          <p className="form-footnote">New purchases should be entered as inventory purchase transactions so cash/payables and stock update together.</p>
        </section>
      </div>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
    </div>
  );
}