import uuid
from sqlalchemy import Column, Numeric, ForeignKey, DateTime, String, Date, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database import Base


class OpeningPosition(Base):
    __tablename__ = "opening_positions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)

    # how the position was established: "start_fresh" | "historical" | "import"
    entry_method = Column(String, nullable=False)
    as_of_date = Column(Date, nullable=True)

    # null = the user didn't provide it (different from a real zero)
    cash = Column(Numeric(14, 2), nullable=True)
    bank_balance = Column(Numeric(14, 2), nullable=True)
    mobile_wallet_balance = Column(Numeric(14, 2), nullable=True)
    inventory = Column(Numeric(14, 2), nullable=True)
    prepaid_expenses = Column(Numeric(14, 2), nullable=True)
    accounts_receivable = Column(Numeric(14, 2), nullable=True)
    fixed_assets = Column(Numeric(14, 2), nullable=True)
    accumulated_depreciation = Column(Numeric(14, 2), nullable=True)
    # Years the starting equipment will still be used; month-end spreads its remaining value over them.
    fixed_assets_useful_life_years = Column(Integer, nullable=True)
    opening_equipment_months_depreciated = Column(Integer, nullable=True)
    opening_equipment_depreciated = Column(Numeric(14, 2), nullable=True)
    other_long_term_assets = Column(Numeric(14, 2), nullable=True)
    outstanding_loans = Column(Numeric(14, 2), nullable=True)
    short_term_bank_loans = Column(Numeric(14, 2), nullable=True)
    short_term_borrowings = Column(Numeric(14, 2), nullable=True)
    long_term_loans = Column(Numeric(14, 2), nullable=True)
    # Months left to repay the long-term loans, counted from the opening date.
    long_term_loans_term_months = Column(Integer, nullable=True)
    lease_obligations = Column(Numeric(14, 2), nullable=True)
    accounts_payable = Column(Numeric(14, 2), nullable=True)
    customer_deposits = Column(Numeric(14, 2), nullable=True)
    accrued_expenses = Column(Numeric(14, 2), nullable=True)
    taxes_payable = Column(Numeric(14, 2), nullable=True)
    retained_earnings = Column(Numeric(14, 2), nullable=True)
    owners_equity = Column(Numeric(14, 2), nullable=True)

    # Period-to-date operating figures supplied when existing records are available.
    revenue = Column(Numeric(14, 2), nullable=True)
    other_income = Column(Numeric(14, 2), nullable=True)
    cost_of_goods_sold = Column(Numeric(14, 2), nullable=True)
    wages_expense = Column(Numeric(14, 2), nullable=True)
    rent_expense = Column(Numeric(14, 2), nullable=True)
    utilities_expense = Column(Numeric(14, 2), nullable=True)
    marketing_expense = Column(Numeric(14, 2), nullable=True)
    transport_expense = Column(Numeric(14, 2), nullable=True)
    depreciation_expense = Column(Numeric(14, 2), nullable=True)
    other_operating_expenses = Column(Numeric(14, 2), nullable=True)
    interest_expense = Column(Numeric(14, 2), nullable=True)
    income_tax_expense = Column(Numeric(14, 2), nullable=True)
    owner_drawings = Column(Numeric(14, 2), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
