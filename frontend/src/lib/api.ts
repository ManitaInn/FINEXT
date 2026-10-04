export type UUID = string;
export type DecimalInput = string | number;
export type DecimalValue = string | number;

export type PaymentMethod = "cash" | "bank" | "mobile_wallet";
export type TransactionType =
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
  location: string;
  registration_status?: "registered" | "unregistered";
  registration_number?: string | null;
  years_of_operation: number;
  main_products_services?: string | null;
}

export interface Business extends BusinessCreate {
  id: UUID;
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

export interface OpeningInventoryItem {
  item_name: string;
  quantity: DecimalInput;
  unit_cost: DecimalInput;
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
  outstanding_loans?: DecimalInput | null;
  accounts_payable?: DecimalInput | null;
  owners_equity?: DecimalInput | null;
  customer_receivables?: PartyOpeningBalance[];
  supplier_payables?: PartyOpeningBalance[];
  opening_inventory_items?: OpeningInventoryItem[];
}

export interface OpeningPosition extends OpeningPositionCreate {
  id: UUID;
  business_id: UUID;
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
}

export interface Transaction extends TransactionCreate {
  id: number;
  business_id: UUID;
  amount: DecimalValue;
  amount_paid: DecimalValue | null;
  quantity: DecimalValue | null;
  created_at: string | null;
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
  cost_of_goods_sold: DecimalValue;
  gross_profit: DecimalValue;
  operating_expenses: DecimalValue;
  interest_expense: DecimalValue;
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

export interface FinancialStatements {
  income_statement: IncomeStatement;
  balance_sheet: BalanceSheet;
  cash_flow_statement: CashFlowStatement;
}

export interface RiskMetrics {
  gross_profit: DecimalValue;
  net_income: DecimalValue;
  gross_profit_margin: DecimalValue;
  net_profit_margin: DecimalValue;
  current_assets: DecimalValue;
  current_liabilities: DecimalValue;
  working_capital: DecimalValue;
  current_ratio: DecimalValue;
  debt_to_equity_ratio: DecimalValue;
  debt_to_asset_ratio: DecimalValue;
  operating_cash_flow: DecimalValue;
}

export interface RiskSignal {
  category: string;
  severity: "low" | "medium" | "high";
  metric: string;
  value: DecimalValue;
  threshold: DecimalValue;
  detected_pattern: string;
  supporting_indicator: string;
  explanation: string;
}

export interface AIHealthPrediction {
  available: boolean;
  status: "ready" | "fallback";
  model: string;
  prediction: "Healthy" | "Needs Attention" | "At Risk";
  confidence: number;
  message: string;
  training_samples: number;
  fallback_used?: boolean;
  features?: Record<string, number>;
}

export interface RepaymentCapacity {
  debt_service_coverage_ratio: DecimalValue;
  monthly_cash_generation: DecimalValue;
  recommended_limit: DecimalValue;
  capacity_status: "Strong" | "Moderate" | "Weak";
}

export interface LoanReadinessProfile {
  score: number;
  status: "Eligible" | "Borderline" | "Not Ready";
  decision: "Approved" | "Review" | "Declined";
  summary: string;
  key_factors: string[];
  repayment_capacity?: RepaymentCapacity;
  metrics_snapshot: Record<string, DecimalValue>;
}

export interface RiskAnalysis {
  metrics: RiskMetrics;
  signals: RiskSignal[];
  overall_health: "Healthy" | "Needs Attention" | "At Risk";
  risk_count: number;
  ai_prediction?: AIHealthPrediction;
  loan_readiness?: LoanReadinessProfile;
}

export interface PlatformPolicySection {
  title: string;
  summary: string;
  controls: string[];
}

export interface PlatformPolicy {
  title: string;
  version: string;
  status: string;
  prepared_on: string;
  notice: string;
  sections: PlatformPolicySection[];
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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = sessionStorage.getItem(SESSION_TOKEN_KEY);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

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

  return responseBody as T;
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

export const api = {
  health: () => request<{ status: string }>("/health"),

  getPlatformPolicy: () => request<PlatformPolicy>("/platform-policy/"),

  signup: (payload: SignupPayload) => request<AuthResponse>("/auth/signup", jsonBody(payload)),

  login: (payload: { email: string; password: string }) =>
    request<AuthResponse>("/auth/login", jsonBody(payload)),

  me: () => request<AuthContext>("/auth/me"),

  logout: () => request<null>("/auth/logout", { method: "POST" }),

  createBusiness: (payload: BusinessCreate) =>
    request<Business>("/business/", jsonBody(payload)),

  getBusiness: (businessId: UUID) =>
    request<Business>(`/business/${encodeURIComponent(businessId)}`),

  createOpeningPosition: (businessId: UUID, payload: OpeningPositionCreate) =>
    request<OpeningPosition>(
      `/business/${encodeURIComponent(businessId)}/opening-position`,
      jsonBody(payload),
    ),

  getOpeningPosition: (businessId: UUID) =>
    request<OpeningPosition>(`/business/${encodeURIComponent(businessId)}/opening-position`),

  createTransaction: (businessId: UUID, payload: TransactionCreate) =>
    request<Transaction>(
      `/business/${encodeURIComponent(businessId)}/transactions`,
      jsonBody(payload),
    ),

  listTransactions: (businessId: UUID, options: { transaction_type?: TransactionType; skip?: number; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (options.transaction_type) query.set("transaction_type", options.transaction_type);
    if (options.skip !== undefined) query.set("skip", String(options.skip));
    if (options.limit !== undefined) query.set("limit", String(options.limit));
    const suffix = query.size ? `?${query.toString()}` : "";
    return request<Transaction[]>(`/business/${encodeURIComponent(businessId)}/transactions${suffix}`);
  },

  deleteTransaction: (businessId: UUID, transactionId: number) =>
    request<void>(
      `/business/${encodeURIComponent(businessId)}/transactions/${transactionId}`,
      { method: "DELETE" },
    ),

  getBalances: (businessId: UUID) =>
    request<AccountBalances>(`/business/${encodeURIComponent(businessId)}/balances`),

  getFinancialStatements: (businessId: UUID) =>
    request<FinancialStatements>(`/business/${encodeURIComponent(businessId)}/financial-statements`),

  getRiskAnalysis: (businessId: UUID) =>
    request<RiskAnalysis>(`/business/${encodeURIComponent(businessId)}/risk-analysis`),

  getLoanReadiness: (businessId: UUID) =>
    request<LoanReadinessProfile>(`/business/${encodeURIComponent(businessId)}/loan-readiness`),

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