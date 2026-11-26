import enum

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class TransactionType(str, enum.Enum):
    # Finance-team transaction types
    PRODUCT_SALE = "product_sale"
    CUSTOMER_DEPOSIT = "customer_deposit"
    DEPOSIT_APPLICATION = "deposit_application"
    SALES_RETURN = "sales_return"
    SUPPLIER_RETURN = "supplier_return"
    OTHER_INCOME = "other_income"
    RENT = "rent"
    WAGES = "wages"
    UTILITIES = "utilities"
    TRANSPORT = "transport"
    MARKETING = "marketing"
    REPAIRS = "repairs"
    FEES_LICENCES = "fees_licences"
    OTHER_COST = "other_cost"
    STOCK_MATERIALS = "stock_materials"
    # Goods bought to resell, counted as cost of goods sold when bought (no stock tracking).
    GOODS_FOR_RESALE = "goods_for_resale"
    EQUIPMENT_PURCHASE = "equipment_purchase"
    INCOME_TAX = "income_tax"
    OWNER_DRAWINGS = "owner_drawings"
    # Previously supported transaction types, retained for existing clients/data.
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
    OWNER_CAPITAL = "owner_capital"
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
    TransactionType.PRODUCT_SALE,
    TransactionType.RENT,
    TransactionType.WAGES,
    TransactionType.UTILITIES,
    TransactionType.TRANSPORT,
    TransactionType.MARKETING,
    TransactionType.REPAIRS,
    TransactionType.FEES_LICENCES,
    TransactionType.OTHER_COST,
    TransactionType.STOCK_MATERIALS,
    TransactionType.GOODS_FOR_RESALE,
    TransactionType.EQUIPMENT_PURCHASE,
    TransactionType.SALE,
    TransactionType.OPERATING_EXPENSE,
    TransactionType.INVENTORY_PURCHASE,
    TransactionType.FIXED_ASSET_PURCHASE,
}

# Types that move stock in or out and therefore need item_name + quantity
STOCK_TYPES = {
    TransactionType.INVENTORY_PURCHASE,
    TransactionType.INVENTORY_SOLD,
    TransactionType.STOCK_MATERIALS,
}

EXPENSE_TRANSACTION_ACCOUNTS = {
    TransactionType.RENT: "rent_expense",
    TransactionType.WAGES: "wages_expense",
    TransactionType.UTILITIES: "utilities_expense",
    TransactionType.TRANSPORT: "transport_expense",
    TransactionType.MARKETING: "marketing_expense",
    TransactionType.REPAIRS: "repairs_expense",
    TransactionType.FEES_LICENCES: "licences_expense",
    TransactionType.OTHER_COST: "other_expense",
    TransactionType.GOODS_FOR_RESALE: "cogs",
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
    cost = Column(Numeric(14, 2), nullable=True)
    asset_name = Column(String(120), nullable=True)
    useful_life_years = Column(Integer, nullable=True)
    lender = Column(String(120), nullable=True)
    lender_type = Column(String(30), nullable=True)
    term_months = Column(Integer, nullable=True)
    interest_amount = Column(Numeric(14, 2), nullable=True)
    reversal_of_id = Column(Integer, nullable=True, index=True)
    loan_id = Column(Integer, nullable=True, index=True)
    loan_account = Column(String(40), nullable=True)
    # Loan repayments only: principal taken from the reclassified current portion (2400).
    current_portion_amount = Column(Numeric(14, 2), nullable=True)
    linked_transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True, index=True)
    return_of_transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())