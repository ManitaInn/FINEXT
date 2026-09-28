"""Business-rule validation that needs database state (balances, stock, business existence)."""
from sqlalchemy.orm import Session

from app.models.account_balance import AccountName as A
from app.models.business import Business
from app.models.transaction import TransactionType as T
from app.schemas.transaction import TransactionCreate
from app.services import inventory, party_ledger
from app.services.accounting import build_effects, get_balances


class BusinessNotFoundError(Exception):
    pass


class TransactionValidationError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


_LIMIT_MESSAGES = {
    A.ACCOUNTS_RECEIVABLE: "Customer payment ({amount}) exceeds the outstanding accounts receivable ({balance}).",
    A.ACCOUNTS_PAYABLE: "Supplier payment ({amount}) exceeds the outstanding accounts payable ({balance}).",
    A.LOANS: "Loan repayment ({amount}) exceeds the outstanding loan balance ({balance}).",
    A.INVENTORY: "Cost of goods sold ({amount}) exceeds available inventory ({balance}).",
}


def validate_transaction(db: Session, business_id, data: TransactionCreate) -> None:
    """Field-level checks already ran in the Pydantic schema. This checks balances and stock."""
    if db.get(Business, business_id) is None:
        raise BusinessNotFoundError(f"Business {business_id} not found")

    balances = get_balances(db, business_id)
    errors: list[str] = []

    # R7: quantity sold must not exceed the quantity available; cost comes from the average cost.
    cogs = None
    can_check_effects = True
    if data.transaction_type == T.INVENTORY_SOLD:
        item = inventory.get_item(db, business_id, data.item_name)
        name = inventory.clean_name(data.item_name)
        if item is None:
            errors.append(
                f"No stock recorded for '{name}'. Record an inventory purchase "
                f"(or add it as opening stock) before selling it."
            )
            can_check_effects = False
        elif data.quantity > item.quantity:
            errors.append(
                f"Quantity sold ({data.quantity}) exceeds available quantity of '{name}' ({item.quantity})."
            )
            can_check_effects = False
        else:
            cogs = inventory.compute_cogs(item, data.quantity)

    if can_check_effects:
        for account, delta in build_effects(data, cogs):
            if delta >= 0:
                continue
            needed, available = -delta, balances[account.value]
            if available - needed < 0:
                template = _LIMIT_MESSAGES.get(
                    account,
                    "Insufficient funds in {label}: needs {amount}, available {balance}.",
                )
                errors.append(
                    template.format(
                        amount=needed,
                        balance=available,
                        label=account.value.replace("_", " "),
                    )
                )

    if data.transaction_type == T.CUSTOMER_PAYMENT:
        outstanding = party_ledger.get_party_balance(
            db, business_id, "customer", data.party_name
        )
        if data.amount > outstanding:
            errors.append(
                f"Customer payment ({data.amount}) exceeds the outstanding balance for "
                f"'{data.party_name}' ({outstanding})."
            )
    elif data.transaction_type == T.SUPPLIER_PAYMENT:
        outstanding = party_ledger.get_party_balance(
            db, business_id, "supplier", data.party_name
        )
        if data.amount > outstanding:
            errors.append(
                f"Supplier payment ({data.amount}) exceeds the outstanding balance for "
                f"'{data.party_name}' ({outstanding})."
            )

    if errors:
        raise TransactionValidationError(errors)