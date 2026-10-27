import { useSyncExternalStore } from "react";

/**
 * Plain-language mode: swaps hard accounting terms for short everyday words.
 * Familiar words (revenue, profit, cash, balance sheet...) are left as they are,
 * and the official term stays available as a hover hint. PDFs keep official terms.
 */

interface PlainTerm {
  plain: string;
  hint: string;
}

const TERMS: Record<string, PlainTerm> = {
  "ebitda margin": { plain: "Day-to-day profit", hint: "Profit from day-to-day running, before loans, tax and equipment wear, as a share of sales." },
  "debt service coverage (dscr)": { plain: "Earnings vs. loan payments", hint: "Can your earnings cover your loan payments?" },
  "debt service coverage": { plain: "Earnings vs. loan payments", hint: "Can your earnings cover your loan payments?" },
  "interest coverage": { plain: "Profit vs. interest", hint: "How many times your profit covers loan interest." },
  "debt-to-equity": { plain: "Loans vs. owner money", hint: "Borrowed money compared with the owner's money in the business." },
  "debt-to-asset": { plain: "Bought with loans", hint: "How much of what you own is paid for with loans." },
  "current ratio": { plain: "Money to cover bills", hint: "Can you pay the bills due within the next year?" },
  "working capital": { plain: "Cash cushion", hint: "What is left after paying short-term bills." },
  "receivable days": { plain: "Days to get paid", hint: "How long customers take to pay you, on average." },
  "inventory days": { plain: "Days to sell stock", hint: "How long stock sits before it sells, on average." },
  "operating expense ratio": { plain: "Spent on running costs", hint: "Share of sales spent on running costs." },
  "accounts receivable": { plain: "Owed to you", hint: "Money customers still owe you." },
  "change in accounts receivable": { plain: "Change in owed to you", hint: "Accounts receivable: money customers still owe you." },
  "accounts payable": { plain: "You owe", hint: "Money you still owe suppliers." },
  "taxes payable": { plain: "Tax due", hint: "Taxes payable: tax owed but not yet paid." },
  "change in accounts payable": { plain: "Change in you owe", hint: "Accounts payable: money you still owe suppliers." },
  "cost of goods sold": { plain: "Cost of goods", hint: "What the goods you sold cost you." },
  "cogs": { plain: "Cost of goods", hint: "Cost of goods sold: what the goods you sold cost you." },
  "depreciation": { plain: "Equipment wear", hint: "The part of equipment cost used up this period." },
  "depreciation lines": { plain: "Equipment wear lines", hint: "Depreciation: the part of equipment cost used up this period." },
  "accumulated depreciation": { plain: "Total wear", hint: "Equipment wear counted so far." },
  "accrued expenses": { plain: "Unbilled costs", hint: "Costs from this month whose bill has not arrived yet." },
  "accruals": { plain: "Unbilled costs", hint: "Accrued expenses: costs whose bill has not arrived yet." },
  "accrued expenses and taxes payable": { plain: "Unbilled costs & tax due", hint: "Accrued expenses and taxes payable." },
  "change in accrued expenses and taxes": { plain: "Change in unbilled costs & tax", hint: "Accrued expenses and taxes payable." },
  "prepaid expenses": { plain: "Paid in advance", hint: "Costs paid before they are used, such as rent in advance." },
  "prepaid & other current assets": { plain: "Paid in advance & other", hint: "Prepaid expenses and other short-term assets." },
  "prepaid and other current assets": { plain: "Paid in advance & other", hint: "Prepaid expenses and other short-term assets." },
  "change in prepaid and other current assets": { plain: "Change in paid in advance", hint: "Prepaid expenses and other short-term assets." },
  "prepaid expense releases": { plain: "Advance payments used", hint: "Prepaid expense releases: moving advance payments into this month's costs." },
  "prepaid releases": { plain: "Advance payments used", hint: "Prepaid expense releases." },
  "retained earnings": { plain: "Kept profit", hint: "Past profit kept in the business." },
  "retained earnings brought forward": { plain: "Kept profit from before", hint: "Retained earnings: past profit kept in the business." },
  "total equity": { plain: "Total owner's share", hint: "Owner's equity: the owner's share of the business." },
  "total liabilities and equity": { plain: "You owe + owner's share", hint: "Liabilities and equity." },
  "assets": { plain: "What you own", hint: "Assets: cash, stock, money owed to you, equipment and anything else of value." },
  "current assets": { plain: "What you own (short-term)", hint: "Current assets: cash and things that turn into cash within a year." },
  "long-term assets": { plain: "What you own (long-term)", hint: "Non-current assets: equipment, vehicles and other things kept for years." },
  "total assets": { plain: "Everything you own", hint: "Total assets." },
  "total current assets": { plain: "Short-term you own", hint: "Total current assets: cash and things that turn into cash within a year." },
  "total non-current assets": { plain: "Long-term you own", hint: "Total non-current assets: equipment and other things kept for years." },
  "liabilities": { plain: "What you owe", hint: "Liabilities: loans, unpaid bills and other money the business owes." },
  "total liabilities": { plain: "Everything you owe", hint: "Total liabilities." },
  "total current liabilities": { plain: "Short-term you owe", hint: "Total current liabilities: due within a year." },
  "total non-current liabilities": { plain: "Long-term you owe", hint: "Total non-current liabilities: due after more than a year." },
  "equity": { plain: "Owner's share", hint: "Equity: what the business is worth to the owner after paying everything it owes." },
  "owner capital": { plain: "Owner's money in", hint: "Owner capital: money the owner has put into the business." },
  "owner's capital": { plain: "Owner's money in", hint: "Owner capital: money the owner has put into the business." },
  "owner capital contributed": { plain: "Owner's money put in", hint: "Owner capital contributed during this period." },
  "owner drawings": { plain: "Owner took out", hint: "Drawings: money the owner took out of the business." },
  "owner withdrawal": { plain: "Owner took out", hint: "Drawings: money the owner took out of the business." },
  "less: owner's drawings": { plain: "Less: owner took out", hint: "Drawings: money the owner took out of the business." },
  "gross profit": { plain: "Profit after goods", hint: "Sales minus the cost of the goods sold." },
  // Financial health page
  "profit margin": { plain: "Profit from each sale", hint: "Net profit margin: profit as a share of sales." },
  "net profit margin": { plain: "Profit from each sale", hint: "Net profit margin: profit as a share of sales." },
  "gross profit margin": { plain: "Kept after paying for goods", hint: "Gross profit margin: sales minus cost of goods, as a share of sales." },
  "revenue growth": { plain: "Sales growth", hint: "Revenue growth: change in sales compared with the month before." },
  "net income": { plain: "Final profit", hint: "Net income: profit after every cost, interest and tax." },
  "operating cash flow": { plain: "Day-to-day cash", hint: "Operating cash flow: cash in minus cash out from running the business." },
  "average monthly operating cash flow": { plain: "Average monthly day-to-day cash", hint: "Operating cash flow: cash in minus cash out from running the business." },
  "ratios": { plain: "Health checks", hint: "Financial ratios: numbers that compare parts of the business." },
  "all ratios": { plain: "All health checks", hint: "Financial ratios." },
  "select ratio": { plain: "Pick a health check", hint: "Financial ratio." },
  "ratio": { plain: "Check", hint: "Financial ratio." },
  "actual": { plain: "Now", hint: "The current value." },
  "cadence": { plain: "Checked", hint: "Cadence: how often this is reviewed." },
  "comparison": { plain: "Compared with", hint: "Your own average, or the guide while your history builds up." },
  "guide benchmark": { plain: "Guide target", hint: "Benchmark: the reference level from the FINEXT guide, with its watch and act lines." },
  "financing readiness": { plain: "Ready to borrow?", hint: "Financing readiness: how prepared the business looks for a loan." },
  "explore a proposed repayment": { plain: "Try a loan payment", hint: "A what-if check, not a loan approval." },
  "proposed loan amount": { plain: "Loan amount", hint: "The loan you are thinking about." },
  "proposed monthly payment": { plain: "Monthly payment", hint: "What you would repay each month." },
  "check scenario": { plain: "Check it", hint: "Run the what-if check." },
  "over-indebtedness": { plain: "Too much debt?", hint: "Over-indebtedness: owing more than the business can comfortably handle." },
  "is the business over-indebted, and could it take on another loan?": { plain: "Does the business owe too much, and could it borrow more?", hint: "Over-indebtedness and borrowing capacity." },
  "ratio review cadence": { plain: "How often each check runs", hint: "Ratio review cadence." },
  "comparison stage": { plain: "What we compare with", hint: "Guide values first, then your own history." },
  "persistent trends": { plain: "Ongoing trends", hint: "Patterns that repeat across several months." },
  "building baseline": { plain: "Learning your usual level", hint: "Building baseline: FINEXT is still collecting enough months of your own history." },
  "comfortable new borrowing": { plain: "Safe amount to borrow", hint: "Keeps every debt check at its guide target." },
  "maximum new borrowing": { plain: "Most you could borrow", hint: "Stops just before any debt check reaches its watch line." },
  // Bookkeeping entry types and fields
  "customer deposit": { plain: "Customer paid in advance", hint: "Customer deposit: money received before the goods or service are delivered." },
  "apply customer deposit": { plain: "Use a customer's advance", hint: "Apply customer deposit: use money a customer paid in advance against what they owe." },
  "customer refund / sales return": { plain: "Refund to a customer", hint: "Sales return: goods sent back or money given back to a customer." },
  "customer payment": { plain: "Customer paid what they owe", hint: "Customer payment: a customer paying off an earlier sale on credit." },
  "supplier payment": { plain: "Paid a supplier you owe", hint: "Supplier payment: paying off an earlier bill bought on credit." },
  "operating expense": { plain: "Running cost", hint: "Operating expense: a day-to-day cost of running the business." },
  "operating expenses": { plain: "Running costs", hint: "Operating expenses: day-to-day costs of running the business." },
  "fixed asset purchase": { plain: "Bought equipment", hint: "Fixed asset purchase: equipment or vehicles kept for years." },
  "fixed assets": { plain: "Equipment & vehicles", hint: "Fixed assets: equipment, vehicles and other things kept for years." },
  "loan interest payment": { plain: "Paid loan interest", hint: "Loan interest payment: the cost of borrowing, not paying back the loan itself." },
  "owner contribution (legacy)": { plain: "Owner put money in (old)", hint: "Owner contribution: an older entry type for money the owner put in." },
  "account transfer": { plain: "Move money", hint: "Account transfer: moving money between your own cash, bank and wallet." },
  "transaction type": { plain: "Entry type", hint: "Transaction type: what kind of entry this is." },
  "useful life (years)": { plain: "Years it will last", hint: "Useful life: how many years the equipment will be used. Its cost is spread over these years." },
  "lender type": { plain: "Who lent it", hint: "Lender type: a bank or microfinance institution, or family and friends." },
  "bank / mfi": { plain: "Bank or microfinance", hint: "MFI: microfinance institution." },
  "family / informal": { plain: "Family or friends", hint: "Informal lender: family, friends or other non-bank lenders." },
  "credit note": { plain: "Credit for next time", hint: "Credit note: the customer gets credit against what they owe instead of cash back." },
  "interest part": { plain: "Interest included", hint: "The part of the repayment that is interest; the rest pays back the loan." },
};

const STORAGE_KEY = "finext.plainLanguage";
const listeners = new Set<() => void>();

function readStored(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

let plainLanguage = readStored();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setPlainLanguage(value: boolean) {
  plainLanguage = value;
  try {
    localStorage.setItem(STORAGE_KEY, String(value));
  } catch {
    // Storage can be unavailable (private mode); the switch still works for this visit.
  }
  listeners.forEach((listener) => listener());
}

export function usePlainLanguage(): boolean {
  return useSyncExternalStore(subscribe, () => plainLanguage, () => false);
}

function lookup(official: string): PlainTerm | undefined {
  return TERMS[official.trim().toLowerCase()];
}

/** Plain name for an official term regardless of the switch (the glossary shows it as a tag). */
export function plainNameFor(official: string): string | undefined {
  return lookup(official)?.plain;
}

// Phrases inside sentences written by the server (risk signals, debt checks, loan readiness).
// Longer phrases come first so "debt service coverage (DSCR)" wins over "DSCR".
const PHRASES: [string, string][] = [
  ["debt service coverage (dscr)", "earnings vs. loan payments"],
  ["debt service coverage", "earnings vs. loan payments"],
  ["cash earnings (ebitda)", "day-to-day profit"],
  ["ebitda margin", "day-to-day profit"],
  ["ebitda", "day-to-day profit"],
  ["dscr", "earnings vs. loan payments"],
  ["interest coverage", "profit vs. interest"],
  ["debt-to-equity", "loans vs. owner money"],
  ["debt-to-asset", "bought with loans"],
  ["current ratio", "money to cover bills"],
  ["working capital", "cash cushion"],
  ["working-capital", "cash cushion"],
  ["receivable days", "days to get paid"],
  ["inventory days", "days to sell stock"],
  ["operating expense ratio", "spent on running costs"],
  ["gross profit margin", "kept after paying for goods"],
  ["gross profit", "profit after goods"],
  ["accounts receivable", "money owed to you"],
  ["receivables", "money owed to you"],
  ["accounts payable", "money you owe"],
  ["payables", "money you owe"],
  ["cost of goods sold", "cost of goods"],
  ["cogs", "cost of goods"],
  ["accumulated depreciation", "total equipment wear"],
  ["depreciation", "equipment wear"],
  ["accrued expenses", "unbilled costs"],
  ["retained earnings", "kept profit"],
  ["retain earnings", "keep profit"],
  ["drawings", "owner withdrawals"],
  ["over-indebtedness", "too much debt"],
  ["over-indebted", "too much debt"],
  ["liquidity", "cash"],
  ["solvency", "debts vs. what you own"],
  ["equity", "owner's share"],
  ["total assets", "everything you own"],
  ["total liabilities", "everything you owe"],
  ["liabilities", "what you owe"],
  ["assets", "what you own"],
  ["yellow line", "watch line"],
  ["quarterly ebit ÷ interest expense", "3 months of profit before interest and tax ÷ interest paid"],
  ["quarterly ebitda ÷ scheduled principal plus interest", "3 months of running profit ÷ loan repayments plus interest"],
  ["ebit", "profit before interest and tax"],
  ["borrowing capacity", "room to borrow"],
  ["principal instalments", "loan repayments"],
  ["financing readiness", "readiness to borrow"],
  ["financial indicators", "numbers"],
  ["red range", "act zone"],
  ["action threshold", "act line"],
  ["debt tests", "debt checks"],
  ["debt test", "debt check"],
  ["credit terms", "pay-later terms"],
  ["open items", "unpaid items"],
  ["against assets of", "compared with what you own:"],
  ["capacity", "room to borrow"],
  ["benchmarks", "guide targets"],
  ["industry benchmark", "industry guide"],
  ["payment coverage", "payment cover"],
  ["average monthly operating cash flow", "average monthly day-to-day cash"],
  ["operating cash flow", "day-to-day cash"],
  ["net income", "final profit"],
  ["net profit margin", "profit from each sale"],
  ["profit margin", "profit from each sale"],
  ["revenue growth", "sales growth"],
  ["profitability/efficiency ratios", "profit and cost checks"],
  ["debt ratios", "debt checks"],
  ["quarterly coverage", "quarterly cover checks"],
  ["own baseline developing", "learning your usual level"],
  ["own baseline", "your usual level"],
  ["baseline", "usual level"],
  ["guide thresholds", "guide limits"],
  ["thresholds", "limits"],
  ["threshold", "limit"],
  ["benchmark", "guide target"],
  ["proposed", "planned"],
  ["scenario", "what-if check"],
  ["ratios", "health checks"],
  ["ratio", "health check"],
  ["metrics", "numbers"],
  ["metric", "number"],
];

const PHRASE_PATTERN = new RegExp(
  `(?<![\\w-])(${PHRASES.map(([official]) => official.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?![\\w-])`,
  "gi",
);
const PHRASE_LOOKUP = new Map(PHRASES);

export function toPlainText(text: string): string {
  return text.replace(PHRASE_PATTERN, (match) => {
    const plain = PHRASE_LOOKUP.get(match.toLowerCase()) ?? match;
    return match[0] === match[0].toUpperCase() && match[0] !== match[0].toLowerCase()
      ? plain.charAt(0).toUpperCase() + plain.slice(1)
      : plain;
  });
}

/** Rewords whole sentences (server-written explanations) when plain language is on. */
export function usePlainText(): (text: string) => string {
  const plain = usePlainLanguage();
  return (text) => (plain ? toPlainText(text) : text);
}

/** Returns the label to show as plain text (for <option>, sentences, aria labels). */
export function useTermText(): (official: string) => string {
  const plain = usePlainLanguage();
  return (official) => (plain ? lookup(official)?.plain ?? official : official);
}

/** Renders an official label, or its plain wording with the official term on hover. */
export function Term({ children }: { children: string }) {
  const plain = usePlainLanguage();
  const term = plain ? lookup(children) : undefined;
  if (!term) return <>{children}</>;
  return (
    <span className="plain-term" title={`${children}: ${term.hint}`}>
      {term.plain}
    </span>
  );
}
