import { useEffect, useState, type FormEvent } from "react";
import { ArrowDownLeft, ArrowRightLeft, ArrowUpRight, ChevronDown, EllipsisVertical, LoaderCircle, ReceiptText, Trash2 } from "lucide-react";

import { api, type PaymentMethod, type Transaction, type TransactionCreate, type TransactionType, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";
import LoadingState from "../components/LoadingState";

const TRANSACTION_OPTIONS: { value: TransactionType; label: string; direction: "in" | "out" | "transfer" }[] = [
  { value: "sale", label: "Sale", direction: "in" },
  { value: "customer_payment", label: "Customer payment", direction: "in" },
  { value: "loan_received", label: "Loan received", direction: "in" },
  { value: "owner_contribution", label: "Owner contribution", direction: "in" },
  { value: "operating_expense", label: "Operating expense", direction: "out" },
  { value: "inventory_purchase", label: "Inventory purchase", direction: "out" },
  { value: "inventory_sold", label: "Inventory sold", direction: "out" },
  { value: "supplier_payment", label: "Supplier payment", direction: "out" },
  { value: "fixed_asset_purchase", label: "Fixed asset purchase", direction: "out" },
  { value: "loan_repayment", label: "Loan principal repayment", direction: "out" },
  { value: "loan_interest_payment", label: "Loan interest payment", direction: "out" },
  { value: "owner_withdrawal", label: "Owner withdrawal", direction: "out" },
  { value: "transfer", label: "Account transfer", direction: "transfer" },
];

const PARTIAL_TYPES = new Set<TransactionType>(["sale", "operating_expense", "inventory_purchase", "fixed_asset_purchase"]);
const STOCK_TYPES = new Set<TransactionType>(["inventory_purchase", "inventory_sold"]);

function todayIso() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function showAmount(amount: string | number) {
  return Number(amount).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function typeLabel(value: string) {
  return TRANSACTION_OPTIONS.find((option) => option.value === value)?.label ?? value.replaceAll("_", " ");
}

interface BookkeepingPageProps {
  businessId: UUID;
}

export default function BookkeepingPage({ businessId }: BookkeepingPageProps) {
  const [transactionType, setTransactionType] = useState<TransactionType>("sale");
  const [transactionDate, setTransactionDate] = useState(todayIso());
  const [amount, setAmount] = useState("");
  const [amountPaid, setAmountPaid] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("cash");
  const [toAccount, setToAccount] = useState<PaymentMethod>("bank");
  const [partyName, setPartyName] = useState("");
  const [description, setDescription] = useState("");
  const [itemName, setItemName] = useState("");
  const [quantity, setQuantity] = useState("");
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [filter, setFilter] = useState<"all" | TransactionType>("all");
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [actionMenuId, setActionMenuId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    api.listTransactions(businessId, { limit: 50, transaction_type: filter === "all" ? undefined : filter })
      .then((result) => { if (current) { setTransactions(result); setHasMore(result.length === 50); } })
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [businessId, filter, refreshKey]);

  async function loadMoreTransactions() {
    setLoadingMore(true);
    setError(null);
    try {
      const result = await api.listTransactions(businessId, {
        limit: 50,
        skip: transactions.length,
        transaction_type: filter === "all" ? undefined : filter,
      });
      setTransactions((current) => [...current, ...result]);
      setHasMore(result.length === 50);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setLoadingMore(false);
    }
  }

  useEffect(() => {
    if (actionMenuId === null) return;
    function closeMenu(event: MouseEvent | KeyboardEvent) {
      if (event instanceof KeyboardEvent && event.key !== "Escape") return;
      if (event instanceof MouseEvent && event.target instanceof Element && event.target.closest(".transaction-action-menu")) return;
      setActionMenuId(null);
    }
    document.addEventListener("mousedown", closeMenu);
    document.addEventListener("keydown", closeMenu);
    return () => {
      document.removeEventListener("mousedown", closeMenu);
      document.removeEventListener("keydown", closeMenu);
    };
  }, [actionMenuId]);

  const selectedType = TRANSACTION_OPTIONS.find((item) => item.value === transactionType)!;
  const needsStock = STOCK_TYPES.has(transactionType);
  const isInventorySold = transactionType === "inventory_sold";
  const needsParty = transactionType === "customer_payment" || transactionType === "supplier_payment" ||
    (PARTIAL_TYPES.has(transactionType) && amountPaid !== "" && Number(amountPaid) < Number(amount));

  async function submitTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    const payload: TransactionCreate = {
      transaction_date: transactionDate,
      transaction_type: transactionType,
      payment_method: isInventorySold ? null : paymentMethod,
    };
    if (!isInventorySold) payload.amount = amount;
    if (PARTIAL_TYPES.has(transactionType) && amountPaid !== "") payload.amount_paid = amountPaid;
    if (transactionType === "transfer") payload.to_account = toAccount;
    if (needsStock) {
      payload.item_name = itemName.trim();
      payload.quantity = quantity;
    }
    if (partyName.trim()) payload.party_name = partyName.trim();
    if (description.trim()) payload.description = description.trim();
    try {
      await api.createTransaction(businessId, payload);
      setSuccess("Transaction recorded and balances updated.");
      setAmount("");
      setAmountPaid("");
      setPartyName("");
      setDescription("");
      setItemName("");
      setQuantity("");
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  async function deleteTransaction(transactionId: number) {
    if (!window.confirm("Delete the most recent transaction? Its balance effects will be reversed.")) return;
    setDeletingId(transactionId);
    setError(null);
    setSuccess(null);
    try {
      await api.deleteTransaction(businessId, transactionId);
      setSuccess("Transaction deleted and balances updated.");
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="page-stack">
      <PageHeading eyebrow="WORKSPACE / DAILY BOOKKEEPING" title="Bookkeeping" description="Record a transaction. Account balances update automatically after validation." />

      <div className="bookkeeping-layout">
        <section className="surface form-surface transaction-form-surface">
          <div className="section-title-row"><div className={`direction-mark direction-${selectedType.direction}`}>{selectedType.direction === "in" ? <ArrowDownLeft size={18} /> : selectedType.direction === "out" ? <ArrowUpRight size={18} /> : <ArrowRightLeft size={18} />}</div><div><h2>New transaction</h2><p>{selectedType.direction === "in" ? "Money in" : selectedType.direction === "out" ? "Money out" : "Between business accounts"}</p></div></div>
          <form className="stack-form" onSubmit={submitTransaction}>
            <label className="field"><span>Transaction type</span><select value={transactionType} onChange={(event) => { setTransactionType(event.target.value as TransactionType); setAmountPaid(""); setPartyName(""); }}>
              <optgroup label="Money in">{TRANSACTION_OPTIONS.filter((item) => item.direction === "in").map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</optgroup>
              <optgroup label="Money out">{TRANSACTION_OPTIONS.filter((item) => item.direction === "out").map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</optgroup>
              <optgroup label="Transfer">{TRANSACTION_OPTIONS.filter((item) => item.direction === "transfer").map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</optgroup>
            </select></label>
            <label className="field"><span>Date</span><input type="date" required max={todayIso()} value={transactionDate} onChange={(event) => setTransactionDate(event.target.value)} /></label>
            {isInventorySold ? <div className="calculated-field"><span>Amount</span><strong>Calculated from stock cost</strong><small>Cost of goods sold is calculated by the backend.</small></div> : <label className="field"><span>Amount</span><input required min="0.01" step="0.01" type="number" inputMode="decimal" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="0.00" /></label>}
            {PARTIAL_TYPES.has(transactionType) ? <label className="field"><span>Amount paid now <small>Leave blank if fully paid</small></span><input min="0" step="0.01" type="number" inputMode="decimal" value={amountPaid} onChange={(event) => setAmountPaid(event.target.value)} placeholder="Full amount" /></label> : null}
            {!isInventorySold ? <label className="field"><span>{transactionType === "transfer" ? "From account" : "Payment account"}</span><select value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value as PaymentMethod)}><option value="cash">Cash</option><option value="bank">Bank</option><option value="mobile_wallet">Mobile wallet</option></select></label> : null}
            {transactionType === "transfer" ? <label className="field"><span>To account</span><select value={toAccount} onChange={(event) => setToAccount(event.target.value as PaymentMethod)}><option value="cash">Cash</option><option value="bank">Bank</option><option value="mobile_wallet">Mobile wallet</option></select></label> : null}
            {needsStock ? <><label className="field"><span>Item name</span><input required value={itemName} onChange={(event) => setItemName(event.target.value)} placeholder="e.g. Rice" /></label><label className="field"><span>Quantity</span><input required min="0.001" step="0.001" type="number" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="0" /></label></> : null}
            {needsParty ? <label className="field"><span>{transactionType === "customer_payment" || transactionType === "sale" ? "Customer" : "Supplier"}</span><input required value={partyName} onChange={(event) => setPartyName(event.target.value)} placeholder="Party name" /></label> : null}
            <label className="field"><span>Description <small>Optional</small></span><textarea rows={2} maxLength={500} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Add a note" /></label>
            <button className="button button-primary full-button" type="submit" disabled={busy}>{busy ? <LoaderCircle size={16} className="spin" /> : <ReceiptText size={16} />} Record transaction</button>
          </form>
        </section>

        <section className="surface history-surface">
          <div className="history-heading"><div><span className="eyebrow">LEDGER</span><h2>Recent transactions</h2><p>Newest entries appear first. Use row actions to delete an entry.</p></div><label className="field filter-field"><span>Filter</span><select value={filter} onChange={(event) => setFilter(event.target.value as "all" | TransactionType)}><option value="all">All types</option>{TRANSACTION_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label></div>
          {loading ? <LoadingState label="Loading transactions" /> : transactions.length ? (
            <>
            <div className="table-scroll"><table><thead><tr><th>Date</th><th>Transaction</th><th>Account / party</th><th className="numeric-cell">Amount</th><th aria-label="Actions" /></tr></thead><tbody>
              {transactions.map((transaction) => {
                return (
                  <tr key={transaction.id}>
                      <td className="nowrap-cell">{transaction.transaction_date}</td>
                      <td><strong>{typeLabel(transaction.transaction_type)}</strong>{transaction.description ? <small className="table-secondary">{transaction.description}</small> : null}{transaction.item_name ? <small className="table-secondary">{transaction.item_name} · {transaction.quantity}</small> : null}</td>
                      <td>{transaction.payment_method?.replaceAll("_", " ") ?? "Inventory"}{transaction.party_name ? <small className="table-secondary">{transaction.party_name}</small> : null}</td>
                      <td className="numeric-cell"><strong>{showAmount(transaction.amount)}</strong>{transaction.amount_paid != null ? <small className="table-secondary">Paid {showAmount(transaction.amount_paid)}</small> : null}</td>
                      <td className="transaction-action-cell"><div className="transaction-action-menu"><button className="icon-button" type="button" aria-label="Open transaction actions" aria-expanded={actionMenuId === transaction.id} title="Transaction actions" disabled={deletingId !== null} onClick={() => setActionMenuId(actionMenuId === transaction.id ? null : transaction.id)}><EllipsisVertical size={16} /></button>{actionMenuId === transaction.id ? <div className="transaction-menu"><button className="transaction-menu-delete" type="button" disabled={deletingId !== null} onClick={() => { setActionMenuId(null); void deleteTransaction(transaction.id); }}>{deletingId === transaction.id ? <LoaderCircle size={14} className="spin" /> : <Trash2 size={14} />} Delete</button></div> : null}</div></td>
                    </tr>
                );
              })}
            </tbody></table></div>
            {hasMore ? <div className="load-more-row"><button className="button button-secondary" type="button" disabled={loadingMore} onClick={() => void loadMoreTransactions()}>{loadingMore ? <LoaderCircle size={15} className="spin" /> : <ChevronDown size={15} />} Load more transactions</button></div> : null}
            </>
          ) : <div className="empty-state"><div className="empty-icon"><ReceiptText size={21} /></div><h3>No transactions yet</h3><p>Recorded transactions will appear here.</p></div>}
        </section>
      </div>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
    </div>
  );
}