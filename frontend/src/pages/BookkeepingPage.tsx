import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, ArrowLeftRight, ArrowRight, Check, ChevronDown, ChevronUp, EllipsisVertical, LoaderCircle, ReceiptText, RotateCcw } from "lucide-react";

import { api, type LoanRecord, type PaymentMethod, type Transaction, type TransactionCreate, type TransactionPreview, type TransactionType, type UUID } from "../lib/api";
import { accountLabel } from "../lib/accounts";
import { describeError } from "../lib/errors";
import { takeJumpMonth } from "../lib/businessOptions";
import { askAmount, askConfirm } from "../components/Dialog";
import { Term, useTermText } from "../lib/wording";
import Notice from "../components/Notice";
import LoadingState from "../components/LoadingState";
import PageHeading from "../components/PageHeading";

type EntryTab = "in" | "out" | "transfer";

const TRANSACTION_OPTIONS: { value: TransactionType; label: string; direction: "in" | "out" | "transfer" | "adjustment" }[] = [
  { value: "product_sale", label: "Product sale", direction: "in" },
  { value: "customer_deposit", label: "Customer deposit", direction: "in" },
  { value: "deposit_application", label: "Apply customer deposit", direction: "adjustment" },
  { value: "sales_return", label: "Customer refund / sales return", direction: "out" },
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
  { value: "goods_for_resale", label: "Stock & goods for resale", direction: "out" },
  { value: "equipment_purchase", label: "Equipment or vehicle", direction: "out" },
  { value: "income_tax", label: "Income tax", direction: "out" },
  { value: "owner_drawings", label: "Owner's drawings", direction: "out" },
  { value: "sale", label: "Sale", direction: "in" },
  { value: "customer_payment", label: "Customer payment", direction: "in" },
  { value: "loan_received", label: "Loan received", direction: "in" },
  { value: "owner_contribution", label: "Owner contribution (legacy)", direction: "in" },
  { value: "operating_expense", label: "Operating expense", direction: "out" },
  { value: "supplier_payment", label: "Supplier payment", direction: "out" },
  { value: "fixed_asset_purchase", label: "Fixed asset purchase", direction: "out" },
  { value: "loan_repayment", label: "Loan repayment", direction: "out" },
  { value: "loan_interest_payment", label: "Loan interest payment", direction: "out" },
  { value: "owner_withdrawal", label: "Owner withdrawal", direction: "out" },
  { value: "transfer", label: "Account transfer", direction: "transfer" },
];

const ENTRY_GROUPS: Record<EntryTab, { title: string; description: string; types: TransactionType[] }[]> = {
  in: [
    { title: "Sales", description: "Products, services, customer deposits", types: ["product_sale", "customer_deposit"] },
    { title: "Customer payments", description: "A customer paying what they owe, or using their advance", types: ["customer_payment", "deposit_application"] },
    { title: "Other money in", description: "Loans, money you put in, other income", types: ["loan_received", "owner_capital", "other_income"] },
  ],
  out: [
    { title: "Monthly expenses", description: "Rent, utilities, salaries and more", types: ["rent", "wages", "utilities", "transport", "marketing", "repairs", "fees_licences", "other_cost"] },
    { title: "Stock & equipment", description: "Goods to resell, machines and vehicles", types: ["goods_for_resale", "equipment_purchase"] },
    { title: "Pay a supplier", description: "Paying off a bill you bought on credit", types: ["supplier_payment"] },
    { title: "Loans, tax & owner", description: "Repayments, tax, money you take out", types: ["loan_repayment", "income_tax", "owner_drawings"] },
    { title: "Returns & refunds", description: "Customer refunds and sales returns", types: ["sales_return"] },
  ],
  transfer: [
    { title: "Move money", description: "Between your own cash, bank and wallet accounts", types: ["transfer"] },
  ],
};

// Older general types (sale, operating_expense, ...) stay in TRANSACTION_OPTIONS so existing
// entries still show their labels, but new entries are only made through the cards above.
const PARTIAL_TYPES = new Set<TransactionType>(["sale", "operating_expense", "fixed_asset_purchase"]);
const FINANCE_PARTIAL_TYPES = new Set<TransactionType>([
  "product_sale", "rent", "wages", "utilities", "transport", "marketing", "repairs",
  "fees_licences", "other_cost", "goods_for_resale", "equipment_purchase",
]);
const RETURN_TYPES = new Set<TransactionType>(["sales_return"]);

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

function methodLabel(method: string) {
  return method === "mobile_wallet" ? "Mobile wallet" : method === "bank" ? "Bank" : "Cash";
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
  if (["goods_for_resale", "equipment_purchase", "fixed_asset_purchase"].includes(type)) return "Stock & equipment";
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
  const termText = useTermText();
  const [transactionType, setTransactionType] = useState<TransactionType>("product_sale");
  const [entryTab, setEntryTab] = useState<EntryTab>("in");
  const [displayMonth, setDisplayMonth] = useState(() => takeJumpMonth() ?? currentMonthIso());
  const [transactionDate, setTransactionDate] = useState(todayIso());
  const [amount, setAmount] = useState("");
  const [amountPaid, setAmountPaid] = useState("");
  const [showPartPaid, setShowPartPaid] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("cash");
  const [toAccount, setToAccount] = useState<PaymentMethod>("bank");
  const [partyName, setPartyName] = useState("");
  const [description, setDescription] = useState("");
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
  const [openEntryGroup, setOpenEntryGroup] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [actionMenuId, setActionMenuId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [preview, setPreview] = useState<TransactionPreview | null>(null);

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

  const isDepositApplication = transactionType === "deposit_application";
  const isSalesReturn = transactionType === "sales_return";
  const isReturn = isSalesReturn;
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
    setShowPartPaid(false);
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

  function buildPayload(): TransactionCreate {
    const payload: TransactionCreate = {
      transaction_date: transactionDate,
      transaction_type: transactionType,
      payment_method: isDepositApplication || (isReturn && refundAsCredit) ? null : paymentMethod,
    };
    payload.amount = amount;
    if (isPartial && amountPaid !== "") payload.amount_paid = amountPaid;
    if (transactionType === "transfer") payload.to_account = toAccount;
    if (partyName.trim()) payload.party_name = partyName.trim();
    if (description.trim()) payload.description = description.trim();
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
    return payload;
  }

  // "This will record…": ask the server what saving would post, using the same rules as saving.
  const payloadKey = JSON.stringify(buildPayload());
  useEffect(() => {
    setPreview(null);
    if (!(Number(amount) > 0)) return;
    let current = true;
    const timer = window.setTimeout(() => {
      api.previewTransaction(businessId, JSON.parse(payloadKey) as TransactionCreate)
        .then((result) => { if (current) setPreview(result); })
        .catch(() => { if (current) setPreview(null); }); // incomplete form: just show nothing yet
    }, 450);
    return () => { current = false; window.clearTimeout(timer); };
  }, [businessId, payloadKey, refreshKey]);

  async function submitTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    const payload = buildPayload();
    try {
      await api.createTransaction(businessId, payload);
      setSuccess("Transaction recorded and balances updated.");
      setAmount("");
      setAmountPaid("");
      setShowPartPaid(false);
      setPartyName("");
      setDescription("");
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
    const confirmed = await askConfirm({
      title: "Reverse this entry?",
      message: "A reversal cancels its effect on your balances. The original entry stays in the history.",
      confirmLabel: "Reverse entry",
      tone: "danger",
      icon: "undo",
    });
    if (!confirmed) return;
    setDeletingId(transactionId);
    setError(null);
    setSuccess(null);
    try {
      const reversal = await api.reverseTransaction(businessId, transactionId);
      // Show the reversal straight away (same date as the original, so same month);
      // the background refresh below then confirms every number from the server.
      setMonthTransactions((current) => (current.some((row) => row.id === reversal.id) ? current : [...current, reversal]));
      setSuccess("Entry reversed. Its effect on your balances has been cancelled.");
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
      const answer = await askAmount({
        title: "Record a part payment",
        message: `Still open on this item: ${showAmount(remaining)}`,
        label: "How much was paid?",
        max: remaining,
        formatAmount: showAmount,
        confirmLabel: "Record payment",
        icon: "wallet",
      });
      if (answer === null) return;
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
      "transport", "marketing", "repairs", "fees_licences", "other_cost", "goods_for_resale",
      "fixed_asset_purchase", "equipment_purchase",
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

  const moneyOutGroups = new Set(["Monthly expenses", "Stock & equipment", "Loans, tax & owner"]);
  const excludedFromSummary = new Set(["Move money", "Other entries"]);

  return (
    <div className="page-stack add-entry-page">
      <PageHeading
        eyebrow="WORKSPACE / BOOKKEEPING"
        title="Add an entry"
        description="Record money in, money out, or money moved between your own accounts."
      />
      {error ? <Notice kind="error">{error}</Notice> : null}
      {success ? <Notice kind="success">{success}</Notice> : null}
      <div className="add-entry-layout">
        <section className="surface add-entry-form-surface">
          <form className="entry-form" onSubmit={submitTransaction}>
            <div className="be-step">
            <h2 className="entry-step-heading"><span className="entry-step-number" aria-hidden="true">1</span>What is it for?</h2>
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
            <div className="entry-category-groups">
              {ENTRY_GROUPS[entryTab].map((group) => {
                // A one-type card only picks directly when it is the tab's only card (Move money);
                // otherwise it opens like the other cards so every card works the same way.
                const single = group.types.length === 1 && ENTRY_GROUPS[entryTab].length === 1;
                const chosen = group.types.find((type) => type === transactionType);
                const chosenLabel = chosen ? termText(typeLabel(chosen)) : undefined;
                // The only choice in this tab (Move money): already picked by the tab, so just explain it.
                if (single) return (
                  <div className="entry-move-note" key={group.title}>
                    <span className="entry-move-icon"><ArrowLeftRight size={18} /></span>
                    <span className="entry-category-copy">
                      <strong>Moving money between your own accounts</strong>
                      <small>{group.description}. Nothing is earned or spent, so profit doesn't change.</small>
                    </span>
                  </div>
                );
                const isOpen = !single && openEntryGroup === group.title;
                return (
                  <section className={`entry-category-group${chosen ? " entry-category-group-chosen" : ""}${isOpen ? " entry-category-group-open" : ""}`} key={group.title}>
                    <button
                      type="button"
                      className="entry-category-toggle"
                      aria-expanded={single ? undefined : isOpen}
                      aria-pressed={single ? Boolean(chosen) : undefined}
                      onClick={() => {
                        if (single) {
                          chooseTransactionType(group.types[0]);
                          setOpenEntryGroup(null);
                        } else {
                          setOpenEntryGroup(isOpen ? null : group.title);
                        }
                      }}
                    >
                      <span className="entry-category-copy">
                        <strong>{group.title}</strong>
                        <small>{chosenLabel && !single ? chosenLabel : group.description}</small>
                      </span>
                      {single ? null : <ChevronDown size={18} className="entry-category-chevron" />}
                    </button>
                    {isOpen ? (
                      <div className="entry-category-options" role="radiogroup" aria-label={group.title}>
                        {group.types.map((type) => {
                          const option = TRANSACTION_OPTIONS.find((item) => item.value === type)!;
                          const selected = transactionType === type;
                          return (
                            <button
                              key={type}
                              type="button"
                              role="radio"
                              aria-checked={selected}
                              className={selected ? "entry-category entry-category-selected" : "entry-category"}
                              onClick={() => { chooseTransactionType(type); setOpenEntryGroup(null); }}
                            >
                              {termText(option.label)}
                              {selected ? <Check size={16} /> : null}
                            </button>
                          );
                        })}
                      </div>
                    ) : null}
                  </section>
                );
              })}
            </div>
            </div>

            <div className="be-step">
            <h2 className="entry-step-heading"><span className="entry-step-number" aria-hidden="true">2</span>How much?</h2>
            {
              <label className="entry-amount-field">
                <span className="currency-symbol">$</span>
                <input required min="0.01" step="0.01" type="number" inputMode="decimal" aria-label="Transaction amount" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="0.00" />
              </label>
            }

            {!isDepositApplication && transactionType !== "transfer" ? (
              <div className="entry-method-field">
                <h3>{isSalesReturn ? "How did you refund it?" : entryTab === "in" ? "How did you receive it?" : "How did you pay?"}</h3>
                {isReturn ? (
                  <div className="entry-method-options entry-segmented" role="group" aria-label="Refunded with">
                    {[
                      ["cash", "Cash"],
                      ["bank", "Bank or wallet"],
                      ["credit", termText("Credit note")],
                    ].map(([value, label]) => <button key={value} type="button" className={(refundAsCredit ? value === "credit" : paymentMethod === value) ? "entry-method entry-method-selected" : "entry-method"} aria-pressed={refundAsCredit ? value === "credit" : paymentMethod === value} onClick={() => { setRefundAsCredit(value === "credit"); if (value !== "credit") setPaymentMethod(value as PaymentMethod); }}>{label}</button>)}
                  </div>
                ) : (
                  <>
                    <div className={`entry-method-options entry-segmented${amountPaid === "0" ? " entry-segmented-off" : ""}`} role="group" aria-label="Paid with">
                      {([["cash", "Cash"], ["bank", "Bank"], ["mobile_wallet", "Mobile wallet"]] as const).map(([method, label]) => (
                        <button key={method} type="button" className={amountPaid !== "0" && paymentMethod === method ? "entry-method entry-method-selected" : "entry-method"} aria-pressed={amountPaid !== "0" && paymentMethod === method} onClick={() => { setPaymentMethod(method); if (amountPaid === "0") setAmountPaid(""); }}>{label}</button>
                      ))}
                    </div>
                    {isPartial ? (
                      <div className="entry-credit-options">
                        <button type="button" className={`entry-later${amountPaid === "0" ? " entry-later-on" : ""}`} aria-pressed={amountPaid === "0"} onClick={() => { setAmountPaid(amountPaid === "0" ? "" : "0"); setShowPartPaid(false); }}>
                          <span className="entry-later-box" aria-hidden="true">{amountPaid === "0" ? <Check size={13} /> : null}</span>
                          {entryTab === "in" ? "Customer pays later" : "I'll pay later"}
                        </button>
                        {amountPaid !== "0" && !showPartPaid && !amountPaid ? (
                          <button type="button" className="entry-link" onClick={() => setShowPartPaid(true)}>Only part paid now?</button>
                        ) : null}
                      </div>
                    ) : null}
                  </>
                )}
                {isPartial && amountPaid !== "0" && (showPartPaid || amountPaid) ? <label className="field entry-paid-field"><span>Amount paid now <small>The rest is owed</small></span><input autoFocus={showPartPaid && !amountPaid} min="0" step="0.01" type="number" inputMode="decimal" value={amountPaid} onChange={(event) => setAmountPaid(event.target.value)} placeholder="0.00" /></label> : null}
              </div>
            ) : null}
            </div>

            <div className="be-step">
            <h2 className="entry-step-heading"><span className="entry-step-number" aria-hidden="true">3</span>When and details</h2>
            <label className="field entry-date-field"><span>Date</span><input type="date" required max={todayIso()} value={transactionDate} onChange={(event) => setTransactionDate(event.target.value)} /></label>
            {transactionType === "transfer" ? <div className="entry-detail-grid"><label className="field"><span>From account</span><select value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value as PaymentMethod)}><option value="cash">Cash</option><option value="bank">Bank</option><option value="mobile_wallet">Mobile wallet</option></select></label><label className="field"><span>To account</span><select value={toAccount} onChange={(event) => setToAccount(event.target.value as PaymentMethod)}><option value="cash">Cash</option><option value="bank">Bank</option><option value="mobile_wallet">Mobile wallet</option></select></label></div> : null}

            {transactionType === "equipment_purchase" ? <div className="entry-detail-grid"><label className="field"><span>Asset name</span><input required value={assetName} onChange={(event) => setAssetName(event.target.value)} placeholder="e.g. Delivery vehicle" /></label><label className="field"><span><Term>Useful life (years)</Term></span><input required min="1" max="100" step="1" type="number" value={usefulLifeYears} onChange={(event) => setUsefulLifeYears(event.target.value)} /></label></div> : null}
            {transactionType === "loan_received" ? <div className="entry-detail-grid"><label className="field"><span>Lender</span><input required value={lender} onChange={(event) => setLender(event.target.value)} placeholder="Bank or lender name" /></label><label className="field"><span><Term>Lender type</Term></span><select value={lenderType} onChange={(event) => setLenderType(event.target.value as "bank_mfi" | "family_informal")}><option value="bank_mfi">{termText("Bank / MFI")}</option><option value="family_informal">{termText("Family / informal")}</option></select></label><label className="field"><span>Loan term (months)</span><input required min="1" max="600" step="1" type="number" value={termMonths} onChange={(event) => setTermMonths(event.target.value)} /></label></div> : null}
            {transactionType === "loan_repayment" ? <div className="entry-detail-grid"><label className="field field-wide"><span>Loan</span><select required value={loanId} onChange={(event) => setLoanId(event.target.value)}><option value="">Select the loan being repaid</option>{loans.map((loan) => <option key={loan.id} value={loan.id}>{loan.lender} · {loan.account_name.replaceAll("_", " ")} · Outstanding {showAmount(loan.outstanding_balance)}</option>)}</select>{loans.length === 0 ? <small>No open loan records. Record a loan first.</small> : null}</label><label className="field"><span><Term>Interest part</Term> <small>Optional; remainder reduces principal</small></span><input min="0" step="0.01" type="number" inputMode="decimal" value={interestAmount} onChange={(event) => setInterestAmount(event.target.value)} placeholder="0.00" /></label></div> : null}
            {needsParty ? <label className="field"><span>{["customer_payment", "product_sale", "sale", "customer_deposit"].includes(transactionType) ? "Customer" : "Supplier"}</span><input required value={partyName} onChange={(event) => setPartyName(event.target.value)} placeholder="Party name" /></label> : null}

            <label className="field"><span>Note <small>{["other_income", "other_cost"].includes(transactionType) ? "Required" : "Optional"}</small></span><input maxLength={500} required={["other_income", "other_cost"].includes(transactionType)} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="e.g. October shop rent" /></label>
            </div>

            <div className="be-save">
              <p className="be-summary" aria-live="polite">
                <strong>{termText(typeLabel(transactionType))}</strong>
                {amount ? <span>${showAmount(Number(amount))}</span> : <span className="be-summary-missing">amount needed</span>}
                {transactionType === "transfer"
                  ? <span>{methodLabel(paymentMethod)} → {methodLabel(toAccount)}</span>
                  : isDepositApplication
                    ? null
                    : isReturn
                      ? <span>{refundAsCredit ? "as a credit note" : `refunded by ${methodLabel(paymentMethod)}`}</span>
                      : amountPaid === "0"
                        ? <span>{entryTab === "in" ? "customer pays later" : "pay later"}</span>
                        : <span>{entryTab === "in" ? "received by" : "paid by"} {methodLabel(paymentMethod)}</span>}
                <span>{new Date(`${transactionDate}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}</span>
              </p>
              {preview?.lines.length ? (
                <div className="be-preview" aria-live="polite">
                  <span className="be-preview-title">This will record</span>
                  <ul>
                    {preview.lines.map((line) => {
                      const change = Number(line.change);
                      return (
                        <li key={line.account}>
                          <span>{termText(accountLabel(line.account))}</span>
                          <b className={change < 0 ? "be-preview-down" : "be-preview-up"}>{change < 0 ? "−" : "+"}${showAmount(Math.abs(change))}</b>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ) : null}
              <button className="entry-submit" type="submit" disabled={busy}>{busy ? <LoaderCircle size={18} className="spin" /> : <ReceiptText size={18} />} Save entry</button>
              <p className="entry-form-footnote">Every entry updates your balances and statements.</p>
            </div>
          </form>
        </section>

        <section className="surface month-overview-surface" aria-label="Monthly transaction overview">
          <div className="month-overview-header">
            <div><h2>This month</h2><p>{monthLabel(displayMonth)}</p></div>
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
          <p className="month-summary-note">Moving money between your own accounts doesn't change these totals.</p>
          {monthLoading ? <LoadingState label="Loading this month's entries" shape="list" /> : monthlyGroups.length ? (
            <div className="month-entry-groups">
              {monthlyGroups.map((group) => {
                const isOpen = expandedGroups.includes(group.name);
                const isOut = moneyOutGroups.has(group.name);
                const total = isOut ? -group.total : group.total;
                return (
                  <section className={`month-entry-group ${excludedFromSummary.has(group.name) ? "month-group-neutral" : isOut ? "month-group-out" : "month-group-in"}`} key={group.name}>
                    <button className="month-group-toggle" type="button" aria-expanded={isOpen} onClick={() => toggleGroup(group.name)}>
                      <span><strong>{group.name}</strong><small>{group.entries.length} {group.entries.length === 1 ? "entry" : "entries"}</small></span>
                      <strong className={excludedFromSummary.has(group.name) ? "month-neutral" : total < 0 ? "month-negative" : "month-positive"}>{group.name === "Move money" ? "No profit effect" : excludedFromSummary.has(group.name) ? "See entries" : `${total < 0 ? "−" : "+"}$${showAmount(Math.abs(total))}`}</strong>
                      {isOpen ? <ChevronUp size={17} /> : <ChevronDown size={17} />}
                    </button>
                    {isOpen ? <div className="month-group-entries">{group.entries.map((transaction) => {
                      const entryAmount = signedTransactionAmount(transaction) * (isOut ? -1 : 1) * (RETURN_TYPES.has(transaction.transaction_type) ? -1 : 1);
                      const reversing = deletingId === transaction.id;
                      const reversed = monthTransactions.some((row) => row.reversal_of_id === transaction.id);
                      return (
                        <div className={`month-entry-row${reversing ? " month-entry-pending" : ""}${reversed ? " month-entry-reversed" : ""}`} key={transaction.id}>
                          <div className="month-entry-copy">
                            <strong>{transaction.reversal_of_id ? "Reversal · " : ""}{termText(typeLabel(transaction.transaction_type))}{reversed ? <em className="month-entry-tag">Reversed</em> : null}</strong>
                            <span>{new Date(`${transaction.transaction_date}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" })}{transaction.party_name ? ` · ${transaction.party_name}` : ""}</span>
                            {transaction.description ? <small>{transaction.description}</small> : null}
                          </div>
                          {reversing
                            ? <strong className="month-entry-status"><LoaderCircle size={14} className="spin" /> Reversing…</strong>
                            : <strong className={entryAmount < 0 ? "month-negative" : "month-positive"}>{entryAmount < 0 ? "−" : "+"}${showAmount(Math.abs(entryAmount))}</strong>}
                          {transaction.reversal_of_id == null && !reversed ? <div className="transaction-action-menu"><button className="icon-button" type="button" aria-label={`Actions for ${typeLabel(transaction.transaction_type)}`} aria-expanded={actionMenuId === transaction.id} title="Transaction actions" disabled={deletingId !== null || transaction.reversal_of_id != null} onClick={() => setActionMenuId(actionMenuId === transaction.id ? null : transaction.id)}><EllipsisVertical size={16} /></button>{actionMenuId === transaction.id ? <div className="transaction-menu">{openBalance(transaction) > 0 ? <><button type="button" disabled={deletingId !== null} onClick={() => { setActionMenuId(null); void settleTransaction(transaction.id, false); }}>Mark remaining balance paid</button><button type="button" disabled={deletingId !== null} onClick={() => { setActionMenuId(null); void settleTransaction(transaction.id, true); }}>Record a part payment</button></> : null}<button className="transaction-menu-delete" type="button" disabled={deletingId !== null} onClick={() => { setActionMenuId(null); void reverseTransaction(transaction.id); }}>{deletingId === transaction.id ? <LoaderCircle size={14} className="spin" /> : <RotateCcw size={14} />} Reverse transaction</button></div> : null}</div> : null}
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
    </div>
  );
}
