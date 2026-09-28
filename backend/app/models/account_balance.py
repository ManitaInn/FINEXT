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
    FIXED_ASSETS = "fixed_assets"
    # Liabilities
    ACCOUNTS_PAYABLE = "accounts_payable"
    LOANS = "loans"
    # Equity
    OWNER_CAPITAL = "owner_capital"
    OWNER_WITHDRAWAL = "owner_withdrawal"
    # Revenue
    REVENUE = "revenue"
    # Expenses
    COGS = "cogs"
    OPERATING_EXPENSE = "operating_expense"
    INTEREST_EXPENSE = "interest_expense"


ASSET_ACCOUNTS = (
    AccountName.CASH,
    AccountName.BANK,
    AccountName.MOBILE_WALLET,
    AccountName.ACCOUNTS_RECEIVABLE,
    AccountName.INVENTORY,
    AccountName.FIXED_ASSETS,
)
LIABILITY_ACCOUNTS = (AccountName.ACCOUNTS_PAYABLE, AccountName.LOANS)
EXPENSE_ACCOUNTS = (
    AccountName.COGS,
    AccountName.OPERATING_EXPENSE,
    AccountName.INTEREST_EXPENSE,
)


class AccountBalance(Base):
    """Current balance of one account for one business (natural, positive balance)."""

    __tablename__ = "account_balances"
    __table_args__ = (UniqueConstraint("business_id", "account", name="uq_business_account"),)

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    account = Column(String(40), nullable=False)
    balance = Column(Numeric(14, 2), nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())