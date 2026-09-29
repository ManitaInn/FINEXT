import enum

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class TransactionType(str, enum.Enum):
    SALE = "sale"                                    # R1-R3
    CUSTOMER_PAYMENT = "customer_payment"            # R4
    OPERATING_EXPENSE = "operating_expense"          # R5
    INVENTORY_PURCHASE = "inventory_purchase"        # R6
    INVENTORY_SOLD = "inventory_sold"                # R7 (COGS = quantity x average unit cost)
    SUPPLIER_PAYMENT = "supplier_payment"            # R8
    FIXED_ASSET_PURCHASE = "fixed_asset_purchase"    # R9
    LOAN_RECEIVED = "loan_received"                  # R10
    LOAN_REPAYMENT = "loan_repayment"                # R10 (principal)
    LOAN_INTEREST_PAYMENT = "loan_interest_payment"  # R10 (interest)
    OWNER_CONTRIBUTION = "owner_contribution"        # R11
    OWNER_WITHDRAWAL = "owner_withdrawal"            # R11
    TRANSFER = "transfer"                            # R11
    INVENTORY_ADJUSTMENT = "inventory_adjustment"    # Stock reconciliation


class PaymentMethod(str, enum.Enum):
    CASH = "cash"
    BANK = "bank"
    MOBILE_WALLET = "mobile_wallet"


# Types where the user may pay only part of the amount now (the rest is on credit)
PARTIAL_PAYMENT_TYPES = {
    TransactionType.SALE,
    TransactionType.OPERATING_EXPENSE,
    TransactionType.INVENTORY_PURCHASE,
    TransactionType.FIXED_ASSET_PURCHASE,
}

# Types that move stock in or out and therefore need item_name + quantity
STOCK_TYPES = {
    TransactionType.INVENTORY_PURCHASE,
    TransactionType.INVENTORY_SOLD,
}


class Transaction(Base):
    """Append-only record of every processed transaction."""

    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, index=True)
    transaction_date = Column(Date, nullable=False, index=True)
    transaction_type = Column(String(30), nullable=False, index=True)
    amount = Column(Numeric(14, 2), nullable=False)  # for inventory_sold: the calculated COGS
    amount_paid = Column(Numeric(14, 2), nullable=True)
    payment_method = Column(String(20), nullable=True)
    to_account = Column(String(20), nullable=True)  # transfers only
    item_name = Column(String(120), nullable=True)  # inventory purchase / sold
    quantity = Column(Numeric(14, 3), nullable=True)  # inventory purchase / sold
    party_name = Column(String(120), nullable=True)  # customer or supplier
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())