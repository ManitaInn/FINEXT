import enum
from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from app.database import Base
from sqlalchemy.dialects.postgresql import UUID


class AccountName(str, enum.Enum):
    # Assets
    CASH = "cash"
    BANK = "bank"
    MOBILE_WALLET = "mobile_wallet"
    ACCOUNTS_RECEIVABLE = "accounts_receivable"
    INVENTORY = "inventory"
    PREPAID_EXPENSES = "prepaid_expenses"
    FIXED_ASSETS = "fixed_assets"
    ACCUMULATED_DEPRECIATION = "accumulated_depreciation"
    OTHER_LONG_TERM_ASSETS = "other_long_term_assets"
    # Liabilities
    ACCOUNTS_PAYABLE = "accounts_payable"
    CUSTOMER_DEPOSITS = "customer_deposits"
    ACCRUED_EXPENSES = "accrued_expenses"
    TAXES_PAYABLE = "taxes_payable"
    SHORT_TERM_BANK_LOANS = "short_term_bank_loans"
    SHORT_TERM_BORROWINGS = "short_term_borrowings"
    LOANS = "loans"
    LONG_TERM_LOANS = "long_term_loans"
    LEASE_OBLIGATIONS = "lease_obligations"
    # Equity
    OWNER_CAPITAL = "owner_capital"
    RETAINED_EARNINGS = "retained_earnings"
    OWNER_WITHDRAWAL = "owner_withdrawal"
    # Revenue
    REVENUE = "revenue"
    OTHER_INCOME = "other_income"
    SALES_RETURNS = "sales_returns"
    # Expenses
    COGS = "cogs"
    OPERATING_EXPENSE = "operating_expense"
    RENT_EXPENSE = "rent_expense"
    WAGES_EXPENSE = "wages_expense"
    UTILITIES_EXPENSE = "utilities_expense"
    INTERNET_PHONE_EXPENSE = "internet_phone_expense"
    TRANSPORT_EXPENSE = "transport_expense"
    MARKETING_EXPENSE = "marketing_expense"
    REPAIRS_EXPENSE = "repairs_expense"
    INSURANCE_EXPENSE = "insurance_expense"
    DEPRECIATION_EXPENSE = "depreciation_expense"
    BANK_FEES_EXPENSE = "bank_fees_expense"
    LICENCES_EXPENSE = "licences_expense"
    OTHER_EXPENSE = "other_expense"
    INTEREST_EXPENSE = "interest_expense"
    INCOME_TAX_EXPENSE = "income_tax_expense"


ASSET_ACCOUNTS = (
    AccountName.CASH,
    AccountName.BANK,
    AccountName.MOBILE_WALLET,
    AccountName.ACCOUNTS_RECEIVABLE,
    AccountName.INVENTORY,
    AccountName.FIXED_ASSETS,
    AccountName.PREPAID_EXPENSES,
    AccountName.ACCUMULATED_DEPRECIATION,
    AccountName.OTHER_LONG_TERM_ASSETS,
)
LIABILITY_ACCOUNTS = (
    AccountName.ACCOUNTS_PAYABLE,
    AccountName.CUSTOMER_DEPOSITS,
    AccountName.ACCRUED_EXPENSES,
    AccountName.TAXES_PAYABLE,
    AccountName.LOANS,
    AccountName.SHORT_TERM_BANK_LOANS,
    AccountName.SHORT_TERM_BORROWINGS,
    AccountName.LONG_TERM_LOANS,
    AccountName.LEASE_OBLIGATIONS,
)
EXPENSE_ACCOUNTS = (
    AccountName.COGS,
    AccountName.OPERATING_EXPENSE,
    AccountName.RENT_EXPENSE,
    AccountName.WAGES_EXPENSE,
    AccountName.UTILITIES_EXPENSE,
    AccountName.INTERNET_PHONE_EXPENSE,
    AccountName.TRANSPORT_EXPENSE,
    AccountName.MARKETING_EXPENSE,
    AccountName.REPAIRS_EXPENSE,
    AccountName.INSURANCE_EXPENSE,
    AccountName.DEPRECIATION_EXPENSE,
    AccountName.BANK_FEES_EXPENSE,
    AccountName.LICENCES_EXPENSE,
    AccountName.OTHER_EXPENSE,
    AccountName.INTEREST_EXPENSE,
    AccountName.INCOME_TAX_EXPENSE,
)

ACCOUNT_CODES = {
    AccountName.CASH: "1000",
    AccountName.BANK: "1010",
    AccountName.MOBILE_WALLET: "1010",
    AccountName.ACCOUNTS_RECEIVABLE: "1100",
    AccountName.INVENTORY: "1200",
    AccountName.PREPAID_EXPENSES: "1300",
    AccountName.FIXED_ASSETS: "1500",
    AccountName.ACCUMULATED_DEPRECIATION: "1590",
    AccountName.OTHER_LONG_TERM_ASSETS: "1600",
    AccountName.ACCOUNTS_PAYABLE: "2000",
    AccountName.CUSTOMER_DEPOSITS: "2100",
    AccountName.ACCRUED_EXPENSES: "2200",
    AccountName.TAXES_PAYABLE: "2300",
    AccountName.SHORT_TERM_BANK_LOANS: "2400",
    AccountName.SHORT_TERM_BORROWINGS: "2500",
    AccountName.LOANS: "2600",
    AccountName.LONG_TERM_LOANS: "2600",
    AccountName.LEASE_OBLIGATIONS: "2700",
    AccountName.OWNER_CAPITAL: "3000",
    AccountName.RETAINED_EARNINGS: "3100",
    AccountName.OWNER_WITHDRAWAL: "3200",
    AccountName.REVENUE: "4000",
    AccountName.OTHER_INCOME: "4200",
    AccountName.SALES_RETURNS: "4900",
    AccountName.COGS: "5000",
    AccountName.RENT_EXPENSE: "6000",
    AccountName.WAGES_EXPENSE: "6100",
    AccountName.UTILITIES_EXPENSE: "6200",
    AccountName.INTERNET_PHONE_EXPENSE: "6300",
    AccountName.TRANSPORT_EXPENSE: "6400",
    AccountName.MARKETING_EXPENSE: "6500",
    AccountName.REPAIRS_EXPENSE: "6600",
    AccountName.INSURANCE_EXPENSE: "6700",
    AccountName.DEPRECIATION_EXPENSE: "6800",
    AccountName.BANK_FEES_EXPENSE: "6900",
    AccountName.LICENCES_EXPENSE: "6950",
    AccountName.OPERATING_EXPENSE: "6990",
    AccountName.OTHER_EXPENSE: "6990",
    AccountName.INTEREST_EXPENSE: "7000",
    AccountName.INCOME_TAX_EXPENSE: "7100",
}


class AccountBalance(Base):
    """Current balance of one account for one business (natural, positive balance)."""

    __tablename__ = "account_balances"
    __table_args__ = (UniqueConstraint("business_id", "account", name="uq_business_account"),)

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    account = Column(String(40), nullable=False)
    balance = Column(Numeric(14, 2), nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())