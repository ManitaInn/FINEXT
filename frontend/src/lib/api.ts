export type UUID = string;
export type DecimalInput = string | number;
export type DecimalValue = string | number;

export type PaymentMethod = "cash" | "bank" | "mobile_wallet";
export type TransactionType =
  | "product_sale"
  | "customer_deposit"
  | "deposit_application"
  | "sales_return"
  | "supplier_return"
  | "other_income"
  | "rent"
  | "wages"
  | "utilities"
  | "transport"
  | "marketing"
  | "repairs"
  | "fees_licences"
  | "other_cost"
  | "goods_for_resale"
  | "stock_materials"
  | "equipment_purchase"
  | "income_tax"
  | "owner_drawings"
  | "owner_capital"
  | "sale"
  | "customer_payment"
  | "operating_expense"
  | "inventory_purchase"
  | "inventory_sold"
  | "supplier_payment"
  | "fixed_asset_purchase"
  | "loan_received"
  | "loan_repayment"
  | "loan_interest_payment"
  | "owner_contribution"
  | "owner_withdrawal"
  | "transfer";

export interface BusinessCreate {
  business_name: string;
  owner_name: string;
  contact: string;
  business_type: string;
  business_sub_type?: string | null;
  location: string;
  registration_status?: "registered" | "unregistered";
  registration_number?: string | null;
  years_of_operation: number;
  main_products_services?: string | null;
  currency?: string;
}

export type BusinessProfileUpdate = Required<Omit<BusinessCreate, "currency">>;

export interface Business extends Omit<BusinessCreate, "currency"> {
  id: UUID;
  currency: string;
}

export interface BusinessWorkspace extends Business {
  has_opening_position: boolean;
}

export type BusinessDocumentType = "certificate_of_incorporation" | "patent_tax_certificate";

export interface BusinessDocument {
  document_type: BusinessDocumentType;
  filename: string;
  content_type: "application/pdf" | "image/jpeg" | "image/png";
  size_bytes: number;
  uploaded_at: string | null;
  updated_at: string | null;
}

export interface AuthUser {
  id: UUID;
  email: string;
}

export interface AuthContext {
  user: AuthUser;
  business: Business;
  has_opening_position: boolean;
}

export interface SignupPayload {
  email: string;
  password: string;
  business: BusinessCreate;
}

export interface AuthResponse extends AuthContext {
  access_token: string;
  token_type: "bearer";
}

export const SESSION_TOKEN_KEY = "finext.sessionToken";

export interface PartyOpeningBalance {
  party_name: string;
  amount: DecimalInput;
}

export interface OpeningPositionCreate {
  entry_method: "start_fresh" | "historical" | "import";
  as_of_date?: string | null;
  cash?: DecimalInput | null;
  bank_balance?: DecimalInput | null;
  mobile_wallet_balance?: DecimalInput | null;
  inventory?: DecimalInput | null;
  accounts_receivable?: DecimalInput | null;
  fixed_assets?: DecimalInput | null;
  accumulated_depreciation?: DecimalInput | null;
  other_long_term_assets?: DecimalInput | null;
  prepaid_expenses?: DecimalInput | null;
  outstanding_loans?: DecimalInput | null;
  short_term_bank_loans?: DecimalInput | null;
  short_term_borrowings?: DecimalInput | null;
  long_term_loans?: DecimalInput | null;
  long_term_loans_term_months?: number | null;
  fixed_assets_useful_life_years?: number | null;
  lease_obligations?: DecimalInput | null;
  accounts_payable?: DecimalInput | null;
  customer_deposits?: DecimalInput | null;
  accrued_expenses?: DecimalInput | null;
  taxes_payable?: DecimalInput | null;
  retained_earnings?: DecimalInput | null;
  owners_equity?: DecimalInput | null;
  revenue?: DecimalInput | null;
  other_income?: DecimalInput | null;
  cost_of_goods_sold?: DecimalInput | null;
  wages_expense?: DecimalInput | null;
  rent_expense?: DecimalInput | null;
  utilities_expense?: DecimalInput | null;
  marketing_expense?: DecimalInput | null;
  transport_expense?: DecimalInput | null;
  depreciation_expense?: DecimalInput | null;
  other_operating_expenses?: DecimalInput | null;
  interest_expense?: DecimalInput | null;
  income_tax_expense?: DecimalInput | null;
  owner_drawings?: DecimalInput | null;
  customer_receivables?: PartyOpeningBalance[];
  customer_deposit_balances?: PartyOpeningBalance[];
  supplier_payables?: PartyOpeningBalance[];
}

export interface OpeningPosition extends OpeningPositionCreate {
  id: UUID;
  business_id: UUID;
}

/** What saving an entry would record: each account and how much it goes up (+) or down (-). */
export interface TransactionPreview {
  amount: DecimalValue;
  lines: { account: string; change: DecimalValue }[];
}

export interface TransactionCreate {
  transaction_date: string;
  transaction_type: TransactionType;
  amount?: DecimalInput | null;
  amount_paid?: DecimalInput | null;
  payment_method?: PaymentMethod | null;
  to_account?: PaymentMethod | null;
  item_name?: string | null;
  quantity?: DecimalInput | null;
  party_name?: string | null;
  description?: string | null;
  cost?: DecimalInput | null;
  asset_name?: string | null;
  useful_life_years?: number | null;
  lender?: string | null;
  lender_type?: "bank_mfi" | "family_informal" | null;
  term_months?: number | null;
  interest_amount?: DecimalInput | null;
  loan_id?: number | null;
  return_of_transaction_id?: number | null;
}

export interface Transaction extends TransactionCreate {
  id: number;
  business_id: UUID;
  amount: DecimalValue;
  amount_paid: DecimalValue | null;
  quantity: DecimalValue | null;
  linked_transaction_id?: number | null;
  return_of_transaction_id?: number | null;
  reversal_of_id?: number | null;
  current_portion_amount?: DecimalValue | null;
  created_at: string | null;
}

export interface SettlementRequest {
  amount?: DecimalInput | null;
  payment_method?: PaymentMethod | null;
  transaction_date?: string | null;
}

export interface LoanRecord {
  id: number;
  lender: string;
  lender_type: "bank_mfi" | "family_informal" | null;
  term_months: number | null;
  account_name: string;
  principal: DecimalValue;
  outstanding_balance: DecimalValue;
  current_portion?: DecimalValue;
  start_date: string;
}

export type MonthEndExpenseAccount =
  | "operating_expense"
  | "rent_expense"
  | "wages_expense"
  | "utilities_expense"
  | "internet_phone_expense"
  | "transport_expense"
  | "marketing_expense"
  | "repairs_expense"
  | "insurance_expense"
  | "depreciation_expense"
  | "bank_fees_expense"
  | "licences_expense"
  | "other_expense"
  | "interest_expense"
  | "income_tax_expense";

export interface MonthEndExpenseAdjustment {
  account: MonthEndExpenseAccount;
  amount: DecimalInput;
  description: string;
}

export interface MonthEndCloseRequest {
  period: string;
  accruals: MonthEndExpenseAdjustment[];
  prepaid_releases: MonthEndExpenseAdjustment[];
  stock_counts?: Array<{ item_name: string; actual_quantity: DecimalInput }>;
}

export interface MonthEndPreview {
  period: string;
  close_date: string;
  depreciation: Array<{ asset_id: number | null; asset_name: string; months: number; amount: DecimalValue }>;
  accruals: MonthEndExpenseAdjustment[];
  prepaid_releases: MonthEndExpenseAdjustment[];
  stock_count_adjustments: Array<{
    item_name: string;
    recorded_quantity: DecimalValue;
    actual_quantity: DecimalValue;
    quantity_delta: DecimalValue;
    value_delta: DecimalValue;
  }>;
  loan_reclassifications: Array<{
    loan_id: number;
    lender: string;
    from_account: string;
    to_account: string;
    amount: DecimalValue;
    current_portion_after: DecimalValue;
  }>;
  loan_reclassifications_skipped: Array<{
    loan_id: number;
    lender: string;
    reason: string;
    start_date: string;
    outstanding_balance: DecimalValue;
  }>;
  opening_equipment_needs_life?: { net_value: DecimalValue } | null;
  journal_lines: Array<{ account: string; change: DecimalValue }>;
}

export interface MonthEndClose {
  period: string;
  closed_at: string;
  journal_entry_id: number | null;
  details?: {
    request?: { accruals?: MonthEndExpenseAdjustment[]; prepaid_releases?: MonthEndExpenseAdjustment[] };
    depreciation?: Array<{ asset_name: string; months: number; amount: DecimalValue }>;
    loan_reclassifications?: Array<{ loan_id: number; lender: string; current_portion_change?: DecimalValue }>;
  };
  journal_lines?: Array<{ account_name: string; debit: DecimalValue; credit: DecimalValue }>;
}

export interface InventoryItemCreate {
  item_name: string;
  quantity: DecimalInput;
  unit_cost: DecimalInput;
}

export interface InventoryItem {
  item_name: string;
  quantity: DecimalValue;
  total_cost: DecimalValue;
  average_unit_cost: DecimalValue;
}

export interface InventoryReconciliationCreate {
  item_name: string;
  actual_quantity: DecimalInput;
  reason: string;
}

export interface AccountBalances {
  balances: Record<string, DecimalValue>;
  equation_balanced: boolean;
}

export interface IncomeStatement {
  revenue: DecimalValue;
  sales_revenue: DecimalValue;
  sales_returns: DecimalValue;
  cost_of_goods_sold: DecimalValue;
  gross_profit: DecimalValue;
  operating_expenses: DecimalValue;
  operating_profit: DecimalValue;
  other_income: DecimalValue;
  interest_expense: DecimalValue;
  income_tax_expense: DecimalValue;
  net_income: DecimalValue;
}

export interface BalanceSheet {
  assets_total: DecimalValue;
  liabilities_total: DecimalValue;
  equity_total: DecimalValue;
  balance_check: boolean;
}

export interface CashFlowCategory {
  inflows: DecimalValue;
  outflows: DecimalValue;
  net: DecimalValue;
}

export interface CashFlowStatement {
  operating_activities: CashFlowCategory;
  investing_activities: CashFlowCategory;
  financing_activities: CashFlowCategory;
  net_cash_change: DecimalValue;
}

export interface ComparativeStatementValues {
  [key: string]: DecimalValue | null;
}

export interface ComparativeCashFlowCategory {
  [key: string]: DecimalValue;
}

export interface ComparativeFinancialStatements {
  business: {
    business_name: string;
    currency: string;
  };
  periods: {
    current_start: string;
    current_end: string;
    prior_start: string;
    prior_end: string;
  };
  income_statement: {
    current: ComparativeStatementValues;
    prior: ComparativeStatementValues;
  };
  balance_sheet: {
    current: ComparativeStatementValues;
    prior: ComparativeStatementValues;
  };
  cash_flow_statement: {
    operating_activities: ComparativeCashFlowCategory;
    investing_activities: ComparativeCashFlowCategory;
    financing_activities: ComparativeCashFlowCategory;
    net_cash_change: DecimalValue;
    cash_at_start: DecimalValue;
    cash_at_end: DecimalValue;
    cash_check: DecimalValue;
  };
}

export interface FinancialStatements {
  income_statement: IncomeStatement;
  balance_sheet: BalanceSheet;
  cash_flow_statement: CashFlowStatement;
}

export interface RiskMetrics {
  revenue: DecimalValue;
  gross_profit: DecimalValue;
  net_income: DecimalValue;
  gross_profit_margin: DecimalValue;
  net_profit_margin: DecimalValue;
  current_assets: DecimalValue;
  current_liabilities: DecimalValue;
  working_capital: DecimalValue;
  current_ratio: DecimalValue | null;
  debt_to_equity_ratio: DecimalValue;
  debt_to_asset_ratio: DecimalValue;
  operating_cash_flow: DecimalValue;
}

export interface FinancialRatio {
  key: string;
  /** Money figures behind the ratio, from the same period as its value. */
  breakdown?: { label: string; amount: DecimalValue; total?: boolean }[];
  label: string;
  value: DecimalValue | null;
  unit: "x" | "%" | "days";
  frequency: "Monthly" | "Quarterly";
  status: "green" | "yellow" | "red" | "baseline_building" | "unavailable";
  available: boolean;
  period: string | null;
  comparison_value: DecimalValue | null;
  comparison_type:
    | "own_baseline"
    | "baseline_building"
    | "industry_reference"
    | "industry_reference_while_baseline_builds";
  benchmark: DecimalValue;
  yellow: DecimalValue;
  red: DecimalValue;
  direction: "higher" | "lower";
  baseline_periods: number;
}

export interface RatioFramework {
  stage: "external_benchmark" | "own_baseline";
  completed_months: number;
  comparison_primary: "Industry benchmark" | "Own history";
  comparison_secondary: "Industry benchmark" | null;
  quarterly_review_available: boolean;
  ratios: FinancialRatio[];
}

export interface RiskSignal {
  category: string;
  severity: "low" | "medium" | "high";
  metric: string;
  value: DecimalValue;
  threshold: DecimalValue;
  severity_threshold?: DecimalValue;
  detected_pattern: string;
  supporting_indicator: string;
  explanation: string;
  trigger?: number;
  suggested_action?: string;
}

export interface RepaymentCapacity {
  monthly_cash_generation: DecimalValue | null;
  months_used: number;
}

export type DebtZone = "green" | "yellow" | "red" | "unavailable";

export interface DebtCheck {
  key: string;
  label: string;
  value: DecimalValue | null;
  unit: "x" | "%" | "money";
  status: DebtZone;
  rule: string;
}

export interface BorrowingLevel {
  additional_debt: DecimalValue;
  additional_monthly_payment: DecimalValue | null;
  by_term: Record<"12" | "24" | "36", DecimalValue | null>;
}

export interface DebtAssessment {
  over_indebtedness: {
    status: "no_debt" | "healthy" | "approaching" | "over_indebted";
    label: string;
    reasons: string[];
    checks: DebtCheck[];
  };
  borrowing: {
    recommendation: "can_borrow" | "caution" | "do_not_borrow" | "insufficient_history";
    label: string;
    reasons: string[];
    capacity: { comfortable: BorrowingLevel; maximum: BorrowingLevel };
  };
  basis: {
    months_used: number;
    completed_months: number;
    debt: DecimalValue;
    total_assets: DecimalValue;
    equity: DecimalValue;
    monthly_ebitda: DecimalValue | null;
    monthly_debt_service: DecimalValue;
  };
  note: string;
}

export interface LoanScenarioAssessment {
  debt_after_loan?: {
    after: Record<"debt_to_equity" | "debt_to_asset" | "debt_service_coverage", DecimalValue | null>;
    zones: Record<"debt_to_equity" | "debt_to_asset" | "debt_service_coverage", DebtZone>;
    verdict: string;
  };
  available: boolean;
  status: "scenario_estimate" | "insufficient_history";
  proposed_amount?: DecimalValue;
  proposed_monthly_payment?: DecimalValue;
  monthly_operating_cash_flow?: DecimalValue;
  remaining_monthly_cash_flow?: DecimalValue;
  payment_coverage_ratio?: DecimalValue | null;
  assessment?: "Strained" | "Caution" | "Within observed cash flow";
  months_used?: number;
  months_available?: number;
  required_months?: number;
  message: string;
}

export interface RiskTrends {
  months_available: number;
  revenue_change_pct: DecimalValue | null;
  cash_change_pct: DecimalValue | null;
  accounts_payable_change_pct: DecimalValue | null;
  debt_change_pct: DecimalValue | null;
  negative_operating_cash_flow_streak: number;
}

export interface LoanReadinessProfile {
  score: number;
  readiness_level: "High" | "Moderate" | "Low";
  summary: string;
  key_factors: string[];
  repayment_capacity?: RepaymentCapacity;
  metrics_snapshot: Record<string, DecimalValue | null>;
}

export interface RiskAnalysis {
  metrics: RiskMetrics;
  monthly_history: Array<{
    month: string;
    revenue: DecimalValue;
    net_income: DecimalValue;
    operating_cash_flow: DecimalValue;
  }>;
  ratio_framework: RatioFramework;
  signals: RiskSignal[];
  overall_health: "Healthy" | "Needs Attention" | "At Risk";
  overall_risk_score: number;
  risk_aggregation: {
    method: string;
    points: number;
    category_points: Record<string, number>;
    thresholds: { needs_attention: number; at_risk: number };
  };
  trends: RiskTrends;
  risk_count: number;
  loan_readiness?: LoanReadinessProfile;
  debt_assessment?: DebtAssessment;
}

export interface ImportPreview {
  headers: string[];
  suggested_mapping: Record<string, string>;
  mapping: Record<string, string>;
  row_count: number;
  sample_rows: Array<Record<string, unknown>>;
  valid_rows?: number;
  errors?: Array<{ row: number; errors: string[] }>;
  normalized_opening_position?: OpeningPositionCreate;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly detail: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(
  /\/$/,
  "",
);

// Pages unmount when the user navigates, so returning to a page otherwise
// repeats the same remote reads. Keep a small, session-scoped cache for quick
// back navigation and discard it as soon as any write succeeds.
const GET_CACHE_TTL_MS = 60_000;
const getCache = new Map<string, { expiresAt: number; value: unknown }>();
const getInFlight = new Map<string, Promise<unknown>>();
let getCacheGeneration = 0;

/** Forget remembered results so the next load fetches fresh data (used by Refresh buttons). */
export function clearGetCache() {
  getCacheGeneration += 1;
  getCache.clear();
  getInFlight.clear();
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = sessionStorage.getItem(SESSION_TOKEN_KEY);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const method = (init.method || "GET").toUpperCase();
  const cacheKey = method === "GET" && !path.startsWith("/sync/status")
    ? `${token ?? "anonymous"}:${API_BASE_URL}${path}`
    : null;
  if (cacheKey) {
    const cached = getCache.get(cacheKey);
    if (cached && cached.expiresAt > Date.now()) return cached.value as T;
    if (cached) getCache.delete(cacheKey);
    const pending = getInFlight.get(cacheKey);
    if (pending) return pending as Promise<T>;
  }
  const cacheGeneration = getCacheGeneration;

  const fetchRequest = async (): Promise<T> => {
    const response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
    const responseBody: unknown = await response.json().catch(() => null);

    if (!response.ok) {
      const detail =
        responseBody && typeof responseBody === "object" && "detail" in responseBody
          ? responseBody.detail
          : responseBody;
      const message = typeof detail === "string" ? detail : JSON.stringify(detail ?? response.statusText);
      throw new ApiError(message, response.status, detail);
    }

    if (method !== "GET") clearGetCache();
    else if (cacheKey && cacheGeneration === getCacheGeneration) {
      getCache.set(cacheKey, { value: responseBody, expiresAt: Date.now() + GET_CACHE_TTL_MS });
    }
    return responseBody as T;
  };

  if (!cacheKey) return fetchRequest();
  const pending = fetchRequest();
  getInFlight.set(cacheKey, pending);
  try {
    return await pending;
  } finally {
    if (getInFlight.get(cacheKey) === pending) getInFlight.delete(cacheKey);
  }
}

async function requestBlob(path: string): Promise<Blob> {
  const headers = new Headers();
  const token = sessionStorage.getItem(SESSION_TOKEN_KEY);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API_BASE_URL}${path}`, { headers });
  if (!response.ok) {
    const responseBody: unknown = await response.json().catch(() => null);
    const detail =
      responseBody && typeof responseBody === "object" && "detail" in responseBody
        ? responseBody.detail
        : undefined;
    throw new ApiError(
      typeof detail === "string" ? detail : `Request failed with status ${response.status}`,
      response.status,
      detail,
    );
  }
  return response.blob();
}

function jsonBody(value: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(value) };
}

function importForm(file: File, mapping?: Record<string, string>, dateFormat?: string): FormData {
  const form = new FormData();
  form.append("file", file);
  if (mapping) form.append("column_mapping", JSON.stringify(mapping));
  if (dateFormat) form.append("date_format", dateFormat);
  return form;
}

export interface SyncStatus {
  mode: "online" | "offline" | "local_only";
  pending: number;
  failed: Array<{ id: number; created_at: string | null; method: string; path: string; summary: string; error: string | null }>;
  last_synced_at: string | null;
  last_mirrored_at: string | null;
  last_error: string | null;
}

export const api = {
  health: () => request<{ status: string; database: "supabase" | "local" }>("/health"),

  getSyncStatus: () => request<SyncStatus>("/sync/status"),

  retrySync: () => request<SyncStatus>("/sync/retry", { method: "POST" }),

  discardSyncEntry: (entryId: number) =>
    request<SyncStatus>(`/sync/outbox/${entryId}/discard`, { method: "POST" }),

  signup: (payload: SignupPayload) => request<AuthResponse>("/auth/signup", jsonBody(payload)),

  login: (payload: { email: string; password: string }) =>
    request<AuthResponse>("/auth/login", jsonBody(payload)),

  me: () => request<AuthContext>("/auth/me"),

  logout: () => request<null>("/auth/logout", { method: "POST" }),

  createBusiness: (payload: BusinessCreate) =>
    request<Business>("/business/", jsonBody(payload)),

  listBusinesses: () => request<BusinessWorkspace[]>("/business/"),

  getBusiness: (businessId: UUID) =>
    request<Business>(`/business/${encodeURIComponent(businessId)}`),

  listBusinessDocuments: (businessId: UUID) =>
    request<BusinessDocument[]>(`/business/${encodeURIComponent(businessId)}/documents`),

  uploadBusinessDocument: (businessId: UUID, documentType: BusinessDocumentType, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<BusinessDocument>(
      `/business/${encodeURIComponent(businessId)}/documents/${documentType}`,
      { method: "PUT", body: form },
    );
  },

  downloadBusinessDocument: (businessId: UUID, documentType: BusinessDocumentType) =>
    requestBlob(
      `/business/${encodeURIComponent(businessId)}/documents/${documentType}/file`,
    ),

  deleteBusinessDocument: (businessId: UUID, documentType: BusinessDocumentType) =>
    request<null>(
      `/business/${encodeURIComponent(businessId)}/documents/${documentType}`,
      { method: "DELETE" },
    ),

  updateBusiness: (businessId: UUID, payload: BusinessProfileUpdate) =>
    request<Business>(`/business/${encodeURIComponent(businessId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  updateBusinessFinancialSettings: (businessId: UUID, payload: { currency: string }) =>
    request<Business>(
      `/business/${encodeURIComponent(businessId)}/financial-settings`,
      { method: "PATCH", body: JSON.stringify(payload) },
    ),

  createOpeningPosition: (businessId: UUID, payload: OpeningPositionCreate) =>
    request<OpeningPosition>(
      `/business/${encodeURIComponent(businessId)}/opening-position`,
      jsonBody(payload),
    ),

  getOpeningPosition: (businessId: UUID) =>
    request<OpeningPosition>(`/business/${encodeURIComponent(businessId)}/opening-position`),

  previewTransaction: (businessId: UUID, payload: TransactionCreate) =>
    request<TransactionPreview>(
      `/business/${encodeURIComponent(businessId)}/transactions/preview`,
      jsonBody(payload),
    ),
  createTransaction: (businessId: UUID, payload: TransactionCreate) =>
    request<Transaction>(
      `/business/${encodeURIComponent(businessId)}/transactions`,
      jsonBody(payload),
    ),

  listTransactions: (businessId: UUID, options: { transaction_type?: TransactionType; skip?: number; limit?: number; start_date?: string; end_date?: string } = {}) => {
    const query = new URLSearchParams();
    if (options.transaction_type) query.set("transaction_type", options.transaction_type);
    if (options.skip !== undefined) query.set("skip", String(options.skip));
    if (options.limit !== undefined) query.set("limit", String(options.limit));
    if (options.start_date) query.set("start_date", options.start_date);
    if (options.end_date) query.set("end_date", options.end_date);
    const suffix = query.size ? `?${query.toString()}` : "";
    return request<Transaction[]>(`/business/${encodeURIComponent(businessId)}/transactions${suffix}`);
  },

  listLoans: (businessId: UUID) =>
    request<LoanRecord[]>(`/business/${encodeURIComponent(businessId)}/loans`),

  setOpeningEquipmentLife: (businessId: UUID, usefulLifeYears: number) =>
    request<{ useful_life_years: number }>(
      `/business/${encodeURIComponent(businessId)}/opening-equipment`,
      { method: "PATCH", body: JSON.stringify({ useful_life_years: usefulLifeYears }) },
    ),

  setLoanTerm: (businessId: UUID, loanId: number, termMonths: number) =>
    request<LoanRecord>(
      `/business/${encodeURIComponent(businessId)}/loans/${loanId}`,
      { method: "PATCH", body: JSON.stringify({ term_months: termMonths }) },
    ),

  previewMonthEnd: (businessId: UUID, payload: MonthEndCloseRequest) =>
    request<MonthEndPreview>(
      `/business/${encodeURIComponent(businessId)}/month-end/preview`,
      jsonBody(payload),
    ),

  closeMonth: (businessId: UUID, payload: MonthEndCloseRequest) =>
    request<{ closed: boolean; period: string; journal_entry_id: number | null }>(
      `/business/${encodeURIComponent(businessId)}/month-end/close`,
      jsonBody(payload),
    ),

  listMonthEndCloses: (businessId: UUID) =>
    request<MonthEndClose[]>(`/business/${encodeURIComponent(businessId)}/month-end`),

  reverseTransaction: (businessId: UUID, transactionId: number) =>
    request<Transaction>(
      `/business/${encodeURIComponent(businessId)}/transactions/${transactionId}/reverse`,
      { method: "POST" },
    ),

  settleTransaction: (businessId: UUID, transactionId: number, settlement: SettlementRequest = {}) =>
    request<Transaction>(
      `/business/${encodeURIComponent(businessId)}/transactions/${transactionId}/settle`,
      jsonBody(settlement),
    ),

  getBalances: (businessId: UUID) =>
    request<AccountBalances>(`/business/${encodeURIComponent(businessId)}/balances`),

  getFinancialStatements: (
    businessId: UUID,
    periods: { start_date: string; end_date: string; prior_start_date: string; prior_end_date: string },
  ) => {
    const query = new URLSearchParams(periods);
    return request<ComparativeFinancialStatements>(
      `/business/${encodeURIComponent(businessId)}/financial-statements?${query.toString()}`,
    );
  },

  getRiskAnalysis: (businessId: UUID) =>
    request<RiskAnalysis>(`/business/${encodeURIComponent(businessId)}/risk-analysis`),

  getLoanReadiness: (businessId: UUID) =>
    request<LoanReadinessProfile>(`/business/${encodeURIComponent(businessId)}/loan-readiness`),

  assessLoanScenario: (
    businessId: UUID,
    payload: { proposed_amount: DecimalInput; proposed_monthly_payment: DecimalInput },
  ) =>
    request<LoanScenarioAssessment>(
      `/business/${encodeURIComponent(businessId)}/loan-readiness/scenario`,
      jsonBody(payload),
    ),

  listInventoryItems: (businessId: UUID) =>
    request<InventoryItem[]>(`/business/${encodeURIComponent(businessId)}/inventory-items`),

  addOpeningStock: (businessId: UUID, payload: InventoryItemCreate) =>
    request<InventoryItem>(
      `/business/${encodeURIComponent(businessId)}/inventory-items`,
      jsonBody(payload),
    ),

  reconcileInventory: (businessId: UUID, payload: InventoryReconciliationCreate) =>
    request<InventoryItem>(
      `/business/${encodeURIComponent(businessId)}/inventory-reconciliation`,
      jsonBody(payload),
    ),

  previewOpeningPositionImport: (businessId: UUID, file: File, mapping?: Record<string, string>, dateFormat?: string) =>
    request<ImportPreview>(
      `/business/${encodeURIComponent(businessId)}/imports/opening-position/preview`,
      { method: "POST", body: importForm(file, mapping, dateFormat) },
    ),

  confirmOpeningPositionImport: (businessId: UUID, file: File, mapping: Record<string, string>, dateFormat?: string) =>
    request<{ imported: boolean; opening_position: OpeningPosition }>(
      `/business/${encodeURIComponent(businessId)}/imports/opening-position/confirm`,
      { method: "POST", body: importForm(file, mapping, dateFormat) },
    ),

  previewTransactionImport: (businessId: UUID, file: File, mapping?: Record<string, string>, dateFormat?: string) =>
    request<ImportPreview>(
      `/business/${encodeURIComponent(businessId)}/imports/transactions/preview`,
      { method: "POST", body: importForm(file, mapping, dateFormat) },
    ),

  confirmTransactionImport: (businessId: UUID, file: File, mapping: Record<string, string>, dateFormat?: string) =>
    request<{ imported: boolean; count: number }>(
      `/business/${encodeURIComponent(businessId)}/imports/transactions/confirm`,
      { method: "POST", body: importForm(file, mapping, dateFormat) },
    ),
};
