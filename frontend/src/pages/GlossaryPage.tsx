import { useMemo, useState } from "react";
import { ArrowLeft, Search } from "lucide-react";

import PageHeading from "../components/PageHeading";

type GlossaryCategory =
  | "Bookkeeping & accounts"
  | "Statements & profit"
  | "Inventory"
  | "Financial health & risk"
  | "Loan readiness";

interface GlossaryEntry {
  term: string;
  category: GlossaryCategory;
  definition: string;
}

interface GlossaryPageProps {
  onBack?: () => void;
  backLabel?: string;
}

const CATEGORIES: GlossaryCategory[] = [
  "Bookkeeping & accounts",
  "Statements & profit",
  "Inventory",
  "Financial health & risk",
  "Loan readiness",
];

const TERMS: GlossaryEntry[] = [
  { term: "Account balance", category: "Bookkeeping & accounts", definition: "The value currently recorded in one account after its opening amount and later transactions are included." },
  { term: "Accounting equation", category: "Bookkeeping & accounts", definition: "The basic check that Assets = Liabilities + Equity. If the two sides do not match, the records need review." },
  { term: "Accounts payable", category: "Bookkeeping & accounts", definition: "Money the business owes suppliers for goods or services it has received." },
  { term: "Accounts receivable", category: "Bookkeeping & accounts", definition: "Money customers still owe the business for sales already recorded." },
  { term: "Asset", category: "Bookkeeping & accounts", definition: "Something the business owns or controls that has value, such as cash, stock, money owed by customers, or equipment." },
  { term: "Current asset", category: "Bookkeeping & accounts", definition: "An asset expected to be used, sold, or turned into cash in the near term. FINEXT includes cash, bank and mobile-wallet balances, receivables, and inventory in this measure." },
  { term: "Current liability", category: "Bookkeeping & accounts", definition: "Money the business owes. FINEXT currently includes recorded accounts payable and loans in the liabilities used for its liquidity ratios." },
  { term: "Equity", category: "Bookkeeping & accounts", definition: "The owner's remaining interest in the business after liabilities are subtracted from assets. FINEXT updates equity from owner capital, withdrawals, and recorded income and expenses." },
  { term: "Liability", category: "Bookkeeping & accounts", definition: "Money or another obligation the business owes, such as supplier bills or a loan." },
  { term: "Opening balance", category: "Bookkeeping & accounts", definition: "The amount entered for an account when the business starts using FINEXT. It is the starting point for later balance calculations." },
  { term: "Opening position", category: "Bookkeeping & accounts", definition: "A snapshot of the business's assets, liabilities, and equity on its setup date. It may be entered as today's starting point or from historical records." },
  { term: "Transaction", category: "Bookkeeping & accounts", definition: "A dated business event recorded in the ledger, such as a sale, expense, payment, loan, or transfer." },
  { term: "Owner contribution", category: "Bookkeeping & accounts", definition: "Money or value the owner puts into the business. It increases the owner's investment; it is not sales revenue." },
  { term: "Owner withdrawal", category: "Bookkeeping & accounts", definition: "Money or value the owner takes out for personal use. It reduces the owner's equity; it is not an operating expense." },
  { term: "Loan principal", category: "Bookkeeping & accounts", definition: "The amount borrowed that still needs to be repaid. A principal repayment reduces the loan balance; it is separate from interest." },
  { term: "Interest expense", category: "Bookkeeping & accounts", definition: "The cost charged for borrowing money. It is an expense, unlike repayment of loan principal." },
  { term: "Operating expense", category: "Bookkeeping & accounts", definition: "A day-to-day cost of running the business, such as rent or utilities. Inventory cost is tracked separately as cost of goods sold." },
  { term: "Partial payment", category: "Bookkeeping & accounts", definition: "When only part of a sale, purchase, or expense is paid now. The unpaid remainder stays due from a customer or to a supplier." },
  { term: "Payment account", category: "Bookkeeping & accounts", definition: "Where money moves, such as cash, a bank account, or a mobile wallet." },
  { term: "Transfer", category: "Bookkeeping & accounts", definition: "Moving money between the business's own accounts. A transfer changes where cash is held, not the business's total income or expense." },

  { term: "Revenue", category: "Statements & profit", definition: "The value of goods or services sold during a period. A sale can count as revenue before the customer pays, so revenue is not the same as cash received." },
  { term: "Cost of goods sold (COGS)", category: "Statements & profit", definition: "The recorded cost of the inventory that was sold. FINEXT uses the item's weighted-average cost when tracked stock is sold." },
  { term: "Gross profit", category: "Statements & profit", definition: "Revenue minus cost of goods sold. It shows what remains from sales before operating expenses and interest." },
  { term: "Gross profit margin", category: "Statements & profit", definition: "Gross profit as a percentage of revenue. It shows how much of each sales dollar remains after the cost of goods sold." },
  { term: "Net income", category: "Statements & profit", definition: "The result after cost of goods sold, operating expenses, and interest expense are subtracted from revenue. It may be positive (profit) or negative (loss)." },
  { term: "Net profit margin", category: "Statements & profit", definition: "Net income as a percentage of revenue. It shows how much of each sales dollar remains after the expenses included in FINEXT's income statement." },
  { term: "Income statement", category: "Statements & profit", definition: "A report of revenue, cost of goods sold, expenses, and net income over the period represented by the current ledger." },
  { term: "Balance sheet", category: "Statements & profit", definition: "A snapshot of assets, liabilities, and equity at a point in time. FINEXT shows current balances and checks whether the accounting equation balances." },
  { term: "Cash flow statement", category: "Statements & profit", definition: "A summary of recorded money received and paid, grouped into operating, investing, and financing activities. It can differ from revenue and profit because it follows recorded amounts paid." },
  { term: "Cash inflow", category: "Statements & profit", definition: "Money received by the business during the period being reported." },
  { term: "Cash outflow", category: "Statements & profit", definition: "Money paid by the business during the period being reported." },
  { term: "Operating activities", category: "Statements & profit", definition: "Cash movements from day-to-day business activity, such as customer receipts and payments for operating costs, inventory, suppliers, or interest." },
  { term: "Investing activities", category: "Statements & profit", definition: "Cash movements related to buying or selling long-term assets. FINEXT currently records fixed-asset purchases here." },
  { term: "Financing activities", category: "Statements & profit", definition: "Cash movements involving funding from owners or lenders, such as receiving a loan, repaying loan principal, or an owner withdrawal." },
  { term: "Operating cash flow", category: "Statements & profit", definition: "Operating cash inflows minus operating cash outflows in FINEXT's cash-flow report. It is about cash movement, not accounting profit." },
  { term: "Net cash change", category: "Statements & profit", definition: "The combined net cash movement from operating, investing, and financing activities in the reported period." },
  { term: "Financial statement", category: "Statements & profit", definition: "A structured report of a business's financial activity or position. FINEXT provides an income statement, balance sheet, and cash flow statement." },

  { term: "Inventory", category: "Inventory", definition: "Goods the business holds to sell. FINEXT tracks both the ledger's total inventory value and, when entered, named product quantities and costs." },
  { term: "Unit cost", category: "Inventory", definition: "The cost assigned to one unit of a product." },
  { term: "Average unit cost", category: "Inventory", definition: "The total recorded cost of a tracked item divided by the quantity on hand. FINEXT uses the weighted-average cost method as stock is purchased and sold." },
  { term: "Weighted-average cost", category: "Inventory", definition: "A costing method that blends the cost of units currently in stock. New purchases update the average used to cost later sales." },
  { term: "Stock reconciliation", category: "Inventory", definition: "Comparing the quantity on FINEXT's records with a physical count and recording an adjustment with a reason." },
  { term: "Untracked inventory value", category: "Inventory", definition: "The portion of the inventory balance on the books that has not been assigned to named products in the stock register." },

  { term: "Financial health", category: "Financial health & risk", definition: "A summary view of profitability, liquidity, debt, and cash flow. FINEXT labels it Healthy, Needs Attention, or At Risk based on its rules and indicators." },
  { term: "Profitability", category: "Financial health & risk", definition: "The ability to earn more from sales than the costs and expenses recorded for the same business activity." },
  { term: "Liquidity", category: "Financial health & risk", definition: "The ability to meet near-term obligations using cash and other short-term resources." },
  { term: "Working capital", category: "Financial health & risk", definition: "Current assets minus current liabilities. Positive working capital means the listed short-term resources exceed the listed obligations." },
  { term: "Current ratio", category: "Financial health & risk", definition: "Current assets divided by current liabilities. A ratio of 1.0 means the amounts are equal; below 1.0 means current liabilities are larger. FINEXT's inputs include all recorded loans." },
  { term: "Debt-to-equity ratio", category: "Financial health & risk", definition: "A comparison of amounts owed with owner's equity. FINEXT divides total liabilities, including payables and loans, by equity; it does not use loan balances alone." },
  { term: "Debt-to-assets ratio", category: "Financial health & risk", definition: "The share of assets matched by liabilities. FINEXT divides total liabilities by total assets." },
  { term: "Risk signal", category: "Financial health & risk", definition: "A notice that a metric has crossed a threshold set in FINEXT's rules. It highlights something to review; it is not a diagnosis or lending decision." },
  { term: "Threshold", category: "Financial health & risk", definition: "A comparison point used by a rule. FINEXT can flag a current ratio below 1.0 because current liabilities then exceed current assets; if current liabilities are zero, the ratio is shown as not applicable." },
  { term: "Severity", category: "Financial health & risk", definition: "A low, medium, or high label showing how strongly a risk rule was triggered. It describes the signal, not the certainty of an outcome." },
  { term: "Health status", category: "Financial health & risk", definition: "FINEXT's overall rule-based label: Healthy, Needs Attention, or At Risk. It is based on available records and does not guarantee future performance." },

  { term: "Loan readiness", category: "Loan readiness", definition: "An indicative profile based on FINEXT's financial rules. It is not a credit decision, loan offer, guarantee, or promise of approval." },
  { term: "Readiness score", category: "Loan readiness", definition: "A 0–100 rule-based score that subtracts points when selected financial thresholds are missed. It is a product indicator, not a lender's credit score." },
  { term: "Readiness level", category: "Loan readiness", definition: "FINEXT's High, Moderate, or Low indicator based on the readiness score. It is not a loan approval, decline, or other lending decision." },
  { term: "Repayment capacity", category: "Loan readiness", definition: "An estimate of whether recorded cash generation may support loan payments. It depends on the data and simplified assumptions used by FINEXT." },
  { term: "Monthly operating cash flow", category: "Loan readiness", definition: "FINEXT's average recorded operating cash flow per month over up to the latest six completed months. It is historical, can be negative, and is not guaranteed future cash." },
  { term: "Loan repayment scenario", category: "Loan readiness", definition: "An illustrative comparison between a proposed monthly payment and recent operating cash flow. Existing scheduled debt payments, loan terms, fees, and lender criteria may not be represented, so this is not an approval or lending limit." },
  { term: "Human review", category: "Loan readiness", definition: "A qualified person checks the source records, context, and applicable lending criteria before any consequential lending decision. A FINEXT score should not replace that review." },
];

const ALL_CATEGORIES = "All categories";

export default function GlossaryPage({ onBack, backLabel = "Back to overview" }: GlossaryPageProps) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<GlossaryCategory | typeof ALL_CATEGORIES>(ALL_CATEGORIES);

  const filteredTerms = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return TERMS.filter((entry) => {
      const matchesCategory = category === ALL_CATEGORIES || entry.category === category;
      const matchesQuery = !normalizedQuery || `${entry.term} ${entry.definition} ${entry.category}`.toLowerCase().includes(normalizedQuery);
      return matchesCategory && matchesQuery;
    });
  }, [category, query]);

  return (
    <div className="page-stack glossary-page">
      <div className="glossary-page-header">
        {onBack ? <button className="button button-primary glossary-back-button" type="button" onClick={onBack}><ArrowLeft size={18} /> {backLabel}</button> : null}
        <PageHeading
          eyebrow="FINEXT / LEARNING"
          title="Finance glossary"
          description="Plain-language explanations for the terms and numbers used across FINEXT."
        />
      </div>

      <section className="glossary-toolbar" aria-label="Glossary search and filters">
        <label className="field glossary-search">
          <span>Search terms</span>
          <div className="glossary-search-box"><Search size={18} /><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Try “working capital” or “COGS”" /></div>
        </label>
        <label className="field glossary-category-filter">
          <span>Topic</span>
          <select value={category} onChange={(event) => setCategory(event.target.value as GlossaryCategory | typeof ALL_CATEGORIES)}>
            <option>{ALL_CATEGORIES}</option>
            {CATEGORIES.map((item) => <option key={item}>{item}</option>)}
          </select>
        </label>
        <span className="glossary-result-count">{filteredTerms.length} {filteredTerms.length === 1 ? "term" : "terms"}</span>
      </section>

      {filteredTerms.length ? CATEGORIES.filter((item) => category === ALL_CATEGORIES || item === category).map((item) => {
        const entries = filteredTerms.filter((entry) => entry.category === item);
        if (!entries.length) return null;
        return (
          <section className="glossary-category-section" key={item}>
            <div className="glossary-category-heading"><h2>{item}</h2><span>{entries.length}</span></div>
            <div className="glossary-entry-list">
              {entries.map((entry) => (
                <article className="glossary-entry" key={entry.term}>
                  <h3>{entry.term}</h3>
                  <p>{entry.definition}</p>
                </article>
              ))}
            </div>
          </section>
        );
      }) : (
        <div className="glossary-empty" role="status">
          <h2>No matching terms</h2>
          <p>Try another search or select a different topic.</p>
        </div>
      )}
    </div>
  );
}