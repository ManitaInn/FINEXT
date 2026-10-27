import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, ChevronDown, ChevronUp, EllipsisVertical, LoaderCircle, ReceiptText, RotateCcw } from "lucide-react";

import { api, type LoanRecord, type PaymentMethod, type Transaction, type TransactionCreate, type TransactionType, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "../components/Notice";
import LoadingState from "../components/LoadingState";

type EntryTab = "in" | "out" | "transfer";

const TRANSACTION_OPTIONS: { value: TransactionType; label: string; direction: "in" | "out" | "transfer" | "adjustment" }[] = [
  { value: "product_sale", label: "Product sale", direction: "in" },
  { value: "customer_deposit", label: "Customer deposit", direction: "in" },
  { value: "deposit_application", label: "Apply customer deposit", direction: "adjustment" },
  { value: "sales_return", label: "Customer refund / sales return", direction: "out" },
  { value: "supplier_return", label: "Return goods to supplier", direction: "out" },
  { value: "owner_capital", label: "Money I put into the business", direction: "in" },
  { value: "other_income", label: "Other income", direction: "in" },
  { value: "rent", label: "Rent", direction: "out" },
  { value: "wages", label: "Salaries & wages", direction: "out" },
  { value: "utilities", label: "Utilities", direction: "out" },
  { value: "transport", label: "Transport & delivery", direction: "out" },
  { value: "marketing", label: "Marketing", direction: "out" },
  { value: "repairs", label: "Repairs & maintenance", direction: "out" },
  { value: "fees_licences", label: "Fees & licences", direction: "out" },
  { value: "other_cost", label: "Other monthly cost", direction: "out" },
  { value: "stock_materials", label: "Stock & materials", direction: "out" },
  { value: "equipment_purchase", label: "Equipment or vehicle", direction: "out" },
  { value: "income_tax", label: "Income tax", direction: "out" },
  { value: "owner_drawings", label: "Owner's drawings", direction: "out" },
  { value: "sale", label: "Sale", direction: "in" },
  { value: "customer_payment", label: "Customer payment", direction: "in" },
  { value: "loan_received", label: "Loan received", direction: "in" },
  { value: "owner_contribution", label: "Owner contribution (legacy)", direction: "in" },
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

const ENTRY_GROUPS: Record<EntryTab, { title: string; description: string; types: TransactionType[] }[]> = {
  in: [
    { title: "Sales", description: "Products, services, customer deposits", types: ["product_sale", "customer_deposit"] },
    { title: "Other money in", description: "Loans, money you put in, other income", types: ["loan_received", "owner_capital", "other_income"] },
  ],
  out: [
    { title: "Monthly expenses", description: "Rent, utilities, salaries and more", types: ["rent", "wages", "utilities", "transport", "marketing", "repairs", "fees_licences", "other_cost"] },
    { title: "Stock & equipment", description: "Goods to sell, machines, vehicles", types: ["stock_materials", "equipment_purchase"] },
    { title: "Loans, tax & owner", description: "Repayments, tax, money you take out", types: ["loan_repayment", "income_tax", "owner_drawings"] },
    { title: "Returns & refunds", description: "Customer refunds and goods sent back to suppliers", types: ["sales_return", "supplier_return"] },
  ],
  transfer: [
    { title: "Move money", description: "Between your own cash, bank and wallet accounts", types: ["transfer"] },
  ],
};

const COMMON_ENTRY_TYPES = new Set(Object.values(ENTRY_GROUPS).flatMap((groups) => groups.flatMap((group) => group.types)));
const LEGACY_TYPES = TRANSACTION_OPTIONS.filter((item) => !COMMON_ENTRY_TYPES.has(item.value));
const PARTIAL_TYPES = new Set<TransactionType>(["sale", "operating_expense", "inventory_purchase", "fixed_asset_purchase"]);
const STOCK_TYPES = new Set<TransactionType>(["inventory_purchase", "inventory_sold", "stock_materials"]);
const FINANCE_PARTIAL_TYPES = new Set<TransactionType>([
  "product_sale", "rent", "wages", "utilities", "transport", "marketing", "repairs",
  "other_cost", "stock_materials", "equipment_purchase",
]);
// Returns reduce the total of the group they sit in (sales, or stock bought).
const RETURN_TYPES = new Set<TransactionType>(["sales_return", "supplier_return"]);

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

function currentMonthIso() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function monthBounds(month: string) {
  const [year, monthNumber] = month.split("-").map(Number);
  const lastDay = new Date(year, monthNumber, 0).getDate();
  return {
    start: `${month}-01`,
    end: `${month}-${String(lastDay).padStart(2, "0")}`,
  };
}

function monthLabel(month: string) {
  const [year, monthNumber] = month.split("-").map(Number);
  return new Date(year, monthNumber - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

function entryGroup(transaction: Transaction) {
  const type = transaction.transaction_type;
  if (type === "transfer") return "Move money";
  if (["product_sale", "sale", "customer_deposit", "customer_payment", "sales_return"].includes(type)) return "Sales";
  if (["loan_received", "owner_capital", "owner_contribution", "other_income"].includes(type)) return "Other money in";
  if (["rent", "wages", "utilities", "transport", "marketing", "repairs", "fees_licences", "other_cost", "operating_expense", "loan_interest_payment"].includes(type)) return "Monthly expenses";
  if (["stock_materials", "inventory_purchase", "inventory_sold", "equipment_purchase", "fixed_asset_purchase", "supplier_payment", "supplier_return"].includes(type)) return "Stock & equipment";
  if (["loan_repayment", "income_tax", "owner_drawings", "owner_withdrawal"].includes(type)) return "Loans, tax & owner";
  return "Other entries";
}

function signedTransactionAmount(transaction: Transaction) {
  const amount = Number(transaction.amount);
  return transaction.reversal_of_id != null ? -amount : amount;
}

interface BookkeepingPageProps {
  businessId: UUID;
}

export default function BookkeepingPage({ businessId }: BookkeepingPageProps) {
  const [transactionType, setTransactionType] = useState<TransactionType>("product_sale");
  const [entryTab, setEntryTab] = useState<EntryTab>("in");
  const [displayMonth, setDisplayMonth] = useState(currentMonthIso);
  const [transactionDate, setTransactionDate] = useState(todayIso());
  const [amount, setAmount] = useState("");
  const [amountPaid, setAmountPaid] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("cash");
  const [toAccount, setToAccount] = useState<PaymentMethod>("bank");
  const [partyName, setPartyName] = useState("");
  const [description, setDescription] = useState("");
  const [itemName, setItemName] = useState("");
  const [quantity, setQuantity] = useState("");
  const [cost, setCost] = useState("");
  const [assetName, setAssetName] = useState("");
  const [usefulLifeYears, setUsefulLifeYears] = useState("");
  const [lender, setLender] = useState("");
  const [lenderType, setLenderType] = useState<"bank_mfi" | "family_informal">("bank_mfi");
  const [termMonths, setTermMonths] = useState("");
  const [interestAmount, setInterestAmount] = useState("");
  const [loanId, setLoanId] = useState("");
  const [returnSaleId, setReturnSaleId] = useState("");
  const [refundAsCredit, setRefundAsCredit] = useState(false);
  const [loans, setLoans] = useState<LoanRecord[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [monthTransactions, setMonthTransactions] = useState<Transaction[]>([]);
  const [monthLoading, setMonthLoading] = useState(true);
  const [expandedGroups, setExpandedGroups] = useState<string[]>(["Monthly expenses"]);
  const [busy, setBusy] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [actionMenuId, setActionMenuId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let current = true;
    api.listTransactions(businessId, { limit: 200 })
      .then((result) => { if (current) setTransactions(result); })
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); });
    return () => { current = false; };
  }, [businessId, refreshKey]);

  useEffect(() => {
    let current = true;
    const { start, end } = monthBounds(displayMonth);
    setMonthLoading(true);
    async function loadMonth() {
      const result: Transaction[] = [];
      let skip = 0;
      let page: Transaction[];
      do {
        page = await api.listTransactions(businessId, { limit: 200, skip, start_date: start, end_date: end });
        result.push(...page);
        skip += page.length;
      } while (page.length === 200);
      if (current) setMonthTransactions(result);
    }
    loadMonth()
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); })
      .finally(() => { if (current) setMonthLoading(false); });
    return () => { current = false; };
  }, [businessId, displayMonth, refreshKey]);

  useEffect(() => {
    let current = true;
    api.listLoans(businessId)
      .then((result) => { if (current) setLoans(result); })
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); });
    return () => { current = false; };
  }, [businessId, refreshKey]);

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

  const needsStock = STOCK_TYPES.has(transactionType);
  const isProductSale = transactionType === "product_sale";
  const isInventorySold = transactionType === "inventory_sold";
  const isDepositApplication = transactionType === "deposit_application";
  const isSalesReturn = transactionType === "sales_return";
  const isSupplierReturn = transactionType === "supplier_return";
  const isReturn = isSalesReturn || isSupplierReturn;
  const isFinancePartial = FINANCE_PARTIAL_TYPES.has(transactionType);
  const isPartial = PARTIAL_TYPES.has(transactionType) || isFinancePartial;
  const needsParty = transactionType === "customer_payment" || transactionType === "supplier_payment" ||
    transactionType === "customer_deposit" || isDepositApplication || isReturn ||
    (isPartial && amountPaid !== "" && Number(amountPaid) < Number(amount));

  const groupNames = ["Sales", "Other money in", "Monthly expenses", "Stock & equipment", "Loans, tax & owner", "Other entries"];
  const monthlyGroups = groupNames.map((name) => {
    const entries = monthTransactions
      .filter((transaction) => entryGroup(transaction) === name)
      .sort((a, b) => b.transaction_date.localeCompare(a.transaction_date) || b.id - a.id);
    const total = entries.reduce((sum, transaction) => {
      const amount = signedTransactionAmount(transaction);
      return sum + (RETURN_TYPES.has(transaction.transaction_type) ? -amount : amount);
    }, 0);
    return { name, entries, total };
  }).filter((group) => group.entries.length);
  const transferGroup = monthTransactions.filter((transaction) => transaction.transaction_type === "transfer");
  if (transferGroup.length) {
    monthlyGroups.push({
      name: "Move money",
      entries: transferGroup.sort((a, b) => b.transaction_date.localeCompare(a.transaction_date) || b.id - a.id),
      total: 0,
    });
  }
  const totalIn = monthlyGroups
    .filter((group) => group.name === "Sales" || group.name === "Other money in")
    .reduce((sum, group) => sum + group.total, 0);
  const totalOut = monthlyGroups
    .filter((group) => ["Monthly expenses", "Stock & equipment", "Loans, tax & owner"].includes(group.name))
    .reduce((sum, group) => sum + group.total, 0);

  function chooseTransactionType(nextType: TransactionType) {
    setTransactionType(nextType);
    const option = TRANSACTION_OPTIONS.find((item) => item.value === nextType);
    if (option && option.direction !== "adjustment") setEntryTab(option.direction);
    setAmountPaid("");
    setPartyName("");
    setLoanId("");
    setReturnSaleId("");
    setRefundAsCredit(false);
  }

  function toggleGroup(name: string) {
    setExpandedGroups((groups) => groups.includes(name)
      ? groups.filter((group) => group !== name)
      : [...groups, name]);
  }

  function shiftMonth(delta: number) {
    const [year, month] = displayMonth.split("-").map(Number);
    const next = new Date(year, month - 1 + delta, 1);
    setDisplayMonth(`${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, "0")}`);
  }

  async function submitTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    const payload: TransactionCreate = {
      transaction_date: transactionDate,
      transaction_type: transactionType,
      payment_method: isInventorySold || isDepositApplication || (isReturn && refundAsCredit) ? null : paymentMethod,
    };
    if (!isInventorySold) payload.amount = amount;
    if (isPartial && amountPaid !== "") payload.amount_paid = amountPaid;
    if (transactionType === "transfer") payload.to_account = toAccount;
    if (needsStock || isSupplierReturn || (isProductSale && (itemName.trim() || quantity !== "")) || (isSalesReturn && itemName.trim() && quantity !== "")) {
      payload.item_name = itemName.trim();
      payload.quantity = quantity;
    }
    if (partyName.trim()) payload.party_name = partyName.trim();
    if (description.trim()) payload.description = description.trim();
    if ((transactionType === "product_sale" || isSalesReturn) && cost !== "") payload.cost = cost;
    if (isReturn && returnSaleId !== "") payload.return_of_transaction_id = Number(returnSaleId);
    if (transactionType === "equipment_purchase") {
      payload.asset_name = assetName.trim();
      payload.useful_life_years = Number(usefulLifeYears);
    }
    if (transactionType === "loan_received") {
      payload.lender = lender.trim();
      payload.lender_type = lenderType;
      payload.term_months = Number(termMonths);
    }
    if (transactionType === "loan_repayment" && interestAmount !== "") payload.interest_amount = interestAmount;
    if (transactionType === "loan_repayment" && loanId !== "") payload.loan_id = Number(loanId);
    try {
      await api.createTransaction(businessId, payload);
      setSuccess("Transaction recorded and balances updated.");
      setAmount("");
      setAmountPaid("");
      setPartyName("");
      setDescription("");
      setItemName("");
      setQuantity("");
      setCost("");
      setAssetName("");
      setUsefulLifeYears("");
      setLender("");
      setTermMonths("");
      setInterestAmount("");
      setLoanId("");
      setReturnSaleId("");
      setRefundAsCredit(false);
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  async function reverseTransaction(transactionId: number) {
    if (!window.confirm("Post a reversal for this transaction? The original entry will remain in the ledger.")) return;
    setDeletingId(transactionId);
    setError(null);
    setSuccess(null);
    try {
      await api.reverseTransaction(businessId, transactionId);
      setSuccess("Reversal posted and balances updated.");
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setDeletingId(null);
    }
  }

  async function settleTransaction(transactionId: number, partial: boolean) {
    let amountToPay: string | undefined;
    if (partial) {
      const remaining = openBalance(transactions.concat(monthTransactions).find((row) => row.id === transactionId)!);
      const answer = window.prompt(`How much was paid? Open balance: ${showAmount(remaining)}`);
      if (answer === null) return;
      if (!(Number(answer) > 0) || Number(answer) > remaining) {
        setError(`Enter an amount above 0 and no more than the open balance (${showAmount(remaining)}).`);
        return;
      }
      amountToPay = answer;
    }
    setDeletingId(transactionId);
    setError(null);
    setSuccess(null);
    try {
      await api.settleTransaction(businessId, transactionId, amountToPay ? { amount: amountToPay } : {});
      setSuccess(amountToPay ? "Part payment recorded against this item." : "Remaining customer or supplier balance settled.");
      setRefreshKey((key) => key + 1);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setDeletingId(null);
    }
  }

  // Unpaid amount left on a credit sale or bill: less payments made against it and credit returns.
  function openBalance(transaction: Transaction) {
    const settleableTypes = new Set<TransactionType>([
      "sale", "product_sale", "operating_expense", "rent", "wages", "utilities",
      "transport", "marketing", "repairs", "fees_licences", "other_cost",
      "inventory_purchase", "stock_materials", "fixed_asset_purchase", "equipment_purchase",
    ]);
    if (!settleableTypes.has(transaction.transaction_type) || transaction.reversal_of_id != null) return 0;
    const originallyPaid = transaction.amount_paid ?? transaction.amount;
    const knownTransactions = [...new Map([...transactions, ...monthTransactions].map((row) => [row.id, row])).values()];
    const reversedIds = new Set(knownTransactions.flatMap((row) => row.reversal_of_id == null ? [] : [row.reversal_of_id]));
    const active = knownTransactions.filter((row) => row.reversal_of_id == null && !reversedIds.has(row.id));
    const settled = active
      .filter((row) => row.linked_transaction_id === transaction.id)
      .reduce((total, row) => total + Number(row.amount), 0);
    const credited = active
      .filter((row) => row.return_of_transaction_id === transaction.id && row.payment_method == null)
      .reduce((total, row) => total + Number(row.amount), 0);
    return Number(transaction.amount) - Number(originallyPaid) - settled - credited;
  }

  const availableTransactions = [...new Map([...transactions, ...monthTransactions].map((row) => [row.id, row])).values()];
  const moneyOutGroups = new Set(["Monthly expenses", "Stock & equipment", "Loans, tax & owner"]);
  const excludedFromSummary = new Set(["Move money", "Other entries"]);

  return (
    <div className="page-stack add-entry-page">
      <div className="add-entry-heading">
        <div><span className="eyebrow">WORKSPACE / BOOKKEEPING</span><h1>Add an entry</h1><p>Record money in, money out, or money moved between your own accounts.</p></div>
      </div>
      <div className="add-entry-layout">
        <section className="surface add-entry-form-surface">
          <form className="entry-form" onSubmit={submitTransaction}>
            <div className="entry-direction-tabs" role="tablist" aria-label="Transaction direction">
              {([
                ["in", "Money in"],
                ["out", "Money out"],
                ["transfer", "Move money"],
              ] as const).map(([tab, label]) => (
                <button key={tab} className={entryTab === tab ? "entry-tab entry-tab-active" : "entry-tab"} type="button" role="tab" aria-selected={entryTab === tab} onClick={() => { setEntryTab(tab); if (ENTRY_GROUPS[tab][0]?.types[0]) chooseTransactionType(ENTRY_GROUPS[tab][0].types[0]); }}>
                  {label}
                </button>
              ))}
            </div>
            <h2 className="entry-step-heading">1. What is it for?</h2>
            <div className="entry-category-groups">
              {ENTRY_GROUPS[entryTab].map((group) => (
                <section className="entry-category-group" key={group.title}>
                  <h3>{group.title}</h3><p>{group.description}</p>
                  <div className="entry-category-options">
                    {group.types.map((type) => {
                      const option = TRANSACTION_OPTIONS.find((item) => item.value === type)!;
                      return <button key={type} type="button" className={transactionType === type ? "entry-category entry-category-selected" : "entry-category"} aria-pressed={transactionType === type} onClick={() => chooseTransactionType(type)}>{option.label}</button>;
                    })}
                  </div>
                </section>
              ))}
            </div>
            <details className="entry-advanced-types">
              <summary>Other transaction types</summary>
              <label className="field"><span>Transaction type</span><select value={LEGACY_TYPES.some((item) => item.value === transactionType) ? transactionType : ""} onChange={(event) => { if (event.target.value) chooseTransactionType(event.target.value as TransactionType); }}><option value="">Choose another entry type</option>{LEGACY_TYPES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
            </details>

            <h2 className="entry-step-heading">2. How much?</h2>
            {isInventorySold ? <div className="calculated-field"><span>Amount</span><strong>Calculated from stock cost</strong><small>Cost of goods sold is calculated from the recorded stock.</small></div> : (
              <label className="entry-amount-field">
                <span className="currency-symbol">$</span>
                <input required min="0.01" step="0.01" type="number" inputMode="decimal" aria-label="Transaction amount" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="0.00" />
              </label>
            )}

            {!isInventorySold && !isDepositApplication && transactionType !== "transfer" ? (
              <div className="entry-method-field">
                <h3>{isSalesReturn ? "How did you refund it?" : isSupplierReturn ? "How did the supplier refund you?" : entryTab === "in" ? "How did you receive it?" : "How did you pay?"}</h3>
                {isReturn ? (
                  <div className="entry-method-options">
                    {[
                      ["cash", "Cash"],
                      ["bank", "Bank or wallet"],
                      ["credit", isSupplierReturn ? "Reduce what I owe" : "Credit note"],
                    ].map(([value, label]) => <button key={value} type="button" className={(refundAsCredit ? value === "credit" : paymentMethod === value) ? "entry-method entry-method-selected" : "entry-method"} aria-pressed={refundAsCredit ? value === "credit" : paymentMethod === value} onClick={() => { setRefundAsCredit(value === "credit"); if (value !== "credit") setPaymentMethod(value as PaymentMethod); }}>{label}</button>)}
                  </div>
                ) : (
                  <div className="entry-method-options">
                    <button type="button" className={amountPaid !== "0" && paymentMethod === "cash" ? "entry-method entry-method-selected" : "entry-method"} aria-pressed={amountPaid !== "0" && paymentMethod === "cash"} onClick={() => { setPaymentMethod("cash"); if (amountPaid === "0") setAmountPaid(""); }}>Cash</button>
                    <button type="button" className={amountPaid !== "0" && paymentMethod === "bank" ? "entry-method entry-method-selected" : "entry-method"} aria-pressed={amountPaid !== "0" && paymentMethod === "bank"} onClick={() => { setPaymentMethod("bank"); if (amountPaid === "0") setAmountPaid(""); }}>Bank</button>
                    <button type="button" className={amountPaid !== "0" && paymentMethod === "mobile_wallet" ? "entry-method entry-method-selected" : "entry-method"} aria-pressed={amountPaid !== "0" && paymentMethod === "mobile_wallet"} onClick={() => { setPaymentMethod("mobile_wallet"); if (amountPaid === "0") setAmountPaid(""); }}>Mobile wallet</button>
                    {isPartial ? <button type="button" className={amountPaid === "0" ? "entry-method entry-method-selected" : "entry-method"} aria-pressed={amountPaid === "0"} onClick={() => setAmountPaid("0")}>{entryTab === "in" ? "Customer pays later" : "I will pay later"}</button> : null}
                  </div>
                )}
                {isPartial && amountPaid !== "0" ? <label className="field entry-paid-field"><span>Amount paid now <small>Leave blank if fully paid</small></span><input min="0" step="0.01" type="number" inputMode="decimal" value={amountPaid} onChange={(event) => setAmountPaid(event.target.value)} placeholder="Full amount" /></label> : null}
              </div>
            ) : null}

            {transactionType === "transfer" ? <div className="entry-detail-grid"><label className="field"><span>From account</span><select value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value as PaymentMethod)}><option value="cash">Cash</option><option value="bank">Bank</option><option value="mobile_wallet">Mobile wallet</option></select></label><label className="field"><span>To account</span><select value={toAccount} onChange={(event) => setToAccount(event.target.value as PaymentMethod)}><option value="cash">Cash</option><option value="bank">Bank</option><option value="mobile_wallet">Mobile wallet</option></select></label></div> : null}

            {needsStock ? <div className="entry-detail-grid"><label className="field"><span>Item name</span><input required value={itemName} onChange={(event) => setItemName(event.target.value)} placeholder="e.g. Rice" /></label><label className="field"><span>Quantity</span><input required min="0.001" step="0.001" type="number" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="0" /></label></div> : null}
            {isProductSale ? <details className="entry-advanced-details"><summary>Product and cost details (optional)</summary><div className="entry-detail-grid"><label className="field"><span>Product <small>Enter a product and quantity to track stock</small></span><input value={itemName} onChange={(event) => setItemName(event.target.value)} placeholder="e.g. Rice" /></label><label className="field"><span>Quantity</span><input min="0.001" step="0.001" type="number" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="Optional" /></label>{itemName.trim() && quantity ? <div className="calculated-field field-wide"><span>Cost of goods sold</span><strong>Calculated using weighted-average stock cost</strong></div> : <label className="field field-wide"><span>Cost of goods sold <small>Estimated from past sales if left blank</small></span><input min="0" step="0.01" type="number" inputMode="decimal" value={cost} onChange={(event) => setCost(event.target.value)} placeholder="Estimated cost" /></label>}</div></details> : null}
            {isSalesReturn ? <div className="entry-detail-grid"><label className="field field-wide"><span>Original sale</span><select required value={returnSaleId} onChange={(event) => { const id = event.target.value; setReturnSaleId(id); const sale = availableTransactions.find((row) => row.id === Number(id)); if (sale?.party_name) setPartyName(sale.party_name); if (sale?.item_name) setItemName(sale.item_name); }}><option value="">Select the sale being refunded</option>{availableTransactions.filter((row) => ["sale", "product_sale"].includes(row.transaction_type) && row.reversal_of_id == null).map((sale) => <option key={sale.id} value={sale.id}>#{sale.id} · {sale.transaction_date} · {sale.party_name || "Customer"} · {showAmount(sale.amount)}</option>)}</select></label><label className="field"><span>Returned product <small>Optional; enter quantity and cost to restock</small></span><input value={itemName} onChange={(event) => setItemName(event.target.value)} placeholder="Product sold" /></label><label className="field"><span>Returned quantity</span><input min="0.001" step="0.001" type="number" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="Optional" /></label><label className="field field-wide"><span>Returned stock cost <small>Required to restock returned goods</small></span><input min="0.01" step="0.01" type="number" inputMode="decimal" value={cost} onChange={(event) => setCost(event.target.value)} placeholder="0.00" /></label></div> : null}
            {isSupplierReturn ? <div className="entry-detail-grid"><label className="field field-wide"><span>Original purchase</span><select required value={returnSaleId} onChange={(event) => { const id = event.target.value; setReturnSaleId(id); const purchase = availableTransactions.find((row) => row.id === Number(id)); setPartyName(purchase?.party_name ?? ""); setItemName(purchase?.item_name ?? ""); }}><option value="">Select the stock purchase being returned</option>{availableTransactions.filter((row) => ["stock_materials", "inventory_purchase"].includes(row.transaction_type) && row.reversal_of_id == null && row.party_name).map((purchase) => <option key={purchase.id} value={purchase.id}>#{purchase.id} · {purchase.transaction_date} · {purchase.party_name} · {purchase.item_name} · {showAmount(purchase.amount)}</option>)}</select></label><label className="field"><span>Returned item</span><input required readOnly value={itemName} placeholder="From the original purchase" /></label><label className="field"><span>Returned quantity</span><input required min="0.001" step="0.001" type="number" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="0" /></label></div> : null}
            {transactionType === "equipment_purchase" ? <div className="entry-detail-grid"><label className="field"><span>Asset name</span><input required value={assetName} onChange={(event) => setAssetName(event.target.value)} placeholder="e.g. Delivery vehicle" /></label><label className="field"><span>Useful life (years)</span><input required min="1" max="100" step="1" type="number" value={usefulLifeYears} onChange={(event) => setUsefulLifeYears(event.target.value)} /></label></div> : null}
            {transactionType === "loan_received" ? <div className="entry-detail-grid"><label className="field"><span>Lender</span><input required value={lender} onChange={(event) => setLender(event.target.value)} placeholder="Bank or lender name" /></label><label className="field"><span>Lender type</span><select value={lenderType} onChange={(event) => setLenderType(event.target.value as "bank_mfi" | "family_informal")}><option value="bank_mfi">Bank / MFI</option><option value="family_informal">Family / informal</option></select></label><label className="field"><span>Loan term (months)</span><input required min="1" max="600" step="1" type="number" value={termMonths} onChange={(event) => setTermMonths(event.target.value)} /></label></div> : null}
            {transactionType === "loan_repayment" ? <div className="entry-detail-grid"><label className="field field-wide"><span>Loan</span><select required value={loanId} onChange={(event) => setLoanId(event.target.value)}><option value="">Select the loan being repaid</option>{loans.map((loan) => <option key={loan.id} value={loan.id}>{loan.lender} · {loan.account_name.replaceAll("_", " ")} · Outstanding {showAmount(loan.outstanding_balance)}</option>)}</select>{loans.length === 0 ? <small>No open loan records. Record a loan first.</small> : null}</label><label className="field"><span>Interest part <small>Optional; remainder reduces principal</small></span><input min="0" step="0.01" type="number" inputMode="decimal" value={interestAmount} onChange={(event) => setInterestAmount(event.target.value)} placeholder="0.00" /></label></div> : null}
            {needsParty ? <label className="field"><span>{["customer_payment", "product_sale", "sale", "customer_deposit"].includes(transactionType) ? "Customer" : "Supplier"}</span><input required value={partyName} onChange={(event) => setPartyName(event.target.value)} placeholder="Party name" /></label> : null}

            <details className="entry-advanced-details" open={["other_income", "other_cost"].includes(transactionType)}>
              <summary>Add details (optional)</summary>
              <div className="entry-detail-grid">
                <label className="field"><span>Description <small>{["other_income", "other_cost"].includes(transactionType) ? "Required" : "Optional"}</small></span><input maxLength={500} required={["other_income", "other_cost"].includes(transactionType)} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Add a note" /></label>
              </div>
            </details>

            <label className="field entry-date-field"><span>Entry date</span><input type="date" required max={todayIso()} value={transactionDate} onChange={(event) => setTransactionDate(event.target.value)} /></label>
            <button className="entry-submit" type="submit" disabled={busy}>{busy ? <LoaderCircle size={18} className="spin" /> : <ReceiptText size={18} />} Save entry</button>
            <p className="entry-form-footnote">Every entry updates your accounting records and statements.</p>
          </form>
        </section>

        <section className="surface month-overview-surface" aria-label="Monthly transaction overview">
          <div className="month-overview-header">
            <div><h2>This month</h2><p>{monthLabel(displayMonth)}, grouped</p></div>
            <div className="month-switcher">
              <button type="button" className="icon-button" aria-label="Previous month" onClick={() => shiftMonth(-1)}><ArrowLeft size={16} /></button>
              <input type="month" aria-label="Choose month" value={displayMonth} max={currentMonthIso()} onChange={(event) => { if (event.target.value) setDisplayMonth(event.target.value); }} />
              <button type="button" className="icon-button" aria-label="Next month" disabled={displayMonth >= currentMonthIso()} onClick={() => shiftMonth(1)}><ArrowRight size={16} /></button>
            </div>
          </div>
          <div className="month-summary-cards">
            <div className="month-summary-card month-in"><span>Money in</span><strong>${showAmount(totalIn)}</strong></div>
            <div className="month-summary-card month-out"><span>Money out</span><strong>${showAmount(totalOut)}</strong></div>
            <div className="month-summary-card month-left"><span>Left over</span><strong>{totalIn - totalOut < 0 ? "−" : "+"}${showAmount(Math.abs(totalIn - totalOut))}</strong></div>
          </div>
          <p className="month-summary-note">Transfers and non-cash adjustments are listed separately and do not affect this total.</p>
          {monthLoading ? <LoadingState label="Loading this month's entries" /> : monthlyGroups.length ? (
            <div className="month-entry-groups">
              {monthlyGroups.map((group) => {
                const isOpen = expandedGroups.includes(group.name);
                const isOut = moneyOutGroups.has(group.name);
                const total = isOut ? -group.total : group.total;
                return (
                  <section className="month-entry-group" key={group.name}>
                    <button className="month-group-toggle" type="button" aria-expanded={isOpen} onClick={() => toggleGroup(group.name)}>
                      <span><strong>{group.name}</strong><small>{group.entries.length} {group.entries.length === 1 ? "entry" : "entries"}</small></span>
                      <strong className={excludedFromSummary.has(group.name) ? "month-neutral" : total < 0 ? "month-negative" : "month-positive"}>{group.name === "Move money" ? "No profit effect" : excludedFromSummary.has(group.name) ? "See entries" : `${total < 0 ? "−" : "+"}$${showAmount(Math.abs(total))}`}</strong>
                      {isOpen ? <ChevronUp size={17} /> : <ChevronDown size={17} />}
                    </button>
                    {isOpen ? <div className="month-group-entries">{group.entries.map((transaction) => {
                      const entryAmount = signedTransactionAmount(transaction) * (isOut ? -1 : 1) * (RETURN_TYPES.has(transaction.transaction_type) ? -1 : 1);
                      return (
                        <div className="month-entry-row" key={transaction.id}>
                          <div className="month-entry-copy">
                            <strong>{transaction.reversal_of_id ? "Reversal · " : ""}{typeLabel(transaction.transaction_type)}</strong>
                            <span>{new Date(`${transaction.transaction_date}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" })}{transaction.party_name ? ` · ${transaction.party_name}` : ""}</span>
                            {transaction.description ? <small>{transaction.description}</small> : null}
                          </div>
                          <strong className={entryAmount < 0 ? "month-negative" : "month-positive"}>{entryAmount < 0 ? "−" : "+"}${showAmount(Math.abs(entryAmount))}</strong>
                          <div className="transaction-action-menu"><button className="icon-button" type="button" aria-label={`Actions for ${typeLabel(transaction.transaction_type)}`} aria-expanded={actionMenuId === transaction.id} title="Transaction actions" disabled={deletingId !== null || transaction.reversal_of_id != null} onClick={() => setActionMenuId(actionMenuId === transaction.id ? null : transaction.id)}><EllipsisVertical size={16} /></button>{actionMenuId === transaction.id ? <div className="transaction-menu">{openBalance(transaction) > 0 ? <><button type="button" disabled={deletingId !== null} onClick={() => { setActionMenuId(null); void settleTransaction(transaction.id, false); }}>Mark remaining balance paid</button><button type="button" disabled={deletingId !== null} onClick={() => { setActionMenuId(null); void settleTransaction(transaction.id, true); }}>Record a part payment</button></> : null}<button className="transaction-menu-delete" type="button" disabled={deletingId !== null} onClick={() => { setActionMenuId(null); void reverseTransaction(transaction.id); }}>{deletingId === transaction.id ? <LoaderCircle size={14} className="spin" /> : <RotateCcw size={14} />} Reverse transaction</button></div> : null}</div>
                        </div>
                      );
                    })}</div> : null}
                  </section>
                );
              })}
            </div>
          ) : <div className="month-empty-state"><ReceiptText size={22} /><strong>No entries for {monthLabel(displayMonth)}</strong><span>Saved transactions for this month will appear here.</span></div>}
        </section>
      </div>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
    </div>
  );
}