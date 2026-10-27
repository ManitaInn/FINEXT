"""Business-rule validation that needs database state (balances, stock, business existence)."""
from sqlalchemy.orm import Session

from app.models.account_balance import AccountName as A
from app.models.business import Business
from app.models.loan import LoanRecord
from app.models.transaction import Transaction, TransactionType as T
from app.schemas.transaction import TransactionCreate
from app.services import inventory, party_ledger
from app.services.accounting import build_effects, get_balances


class BusinessNotFoundError(Exception):
    pass


class TransactionValidationError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _customer_deposit_balance(db: Session, business_id, party_name: str):
    ledger_balance = party_ledger.get_party_balance(
        db, business_id, "customer_deposit", party_name
    )
    if ledger_balance:
        return ledger_balance
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.business_id == business_id,
            Transaction.transaction_type.in_(
                [T.CUSTOMER_DEPOSIT.value, T.DEPOSIT_APPLICATION.value]
            ),
        )
        .all()
    )
    reversed_ids = {row.reversal_of_id for row in rows if row.reversal_of_id is not None}
    key = " ".join(party_name.split()).casefold()
    balance = 0
    for row in rows:
        if row.reversal_of_id is not None or row.id in reversed_ids:
            continue
        if " ".join((row.party_name or "").split()).casefold() != key:
            continue
        balance += row.amount if row.transaction_type == T.CUSTOMER_DEPOSIT.value else -row.amount
    return balance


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
    loan = None
    if data.transaction_type == T.LOAN_REPAYMENT and data.loan_id is not None:
        loan = (
            db.query(LoanRecord)
            .filter(
                LoanRecord.business_id == business_id,
                LoanRecord.id == data.loan_id,
            )
            .first()
        )
        if loan is None:
            errors.append("Loan record was not found for this business.")
        else:
            data.loan_account = loan.account_name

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
    elif data.transaction_type == T.PRODUCT_SALE and data.item_name:
        item = inventory.get_item(db, business_id, data.item_name)
        if item is None:
            errors.append(f"No stock recorded for '{inventory.clean_name(data.item_name)}'.")
            can_check_effects = False
        elif data.quantity > item.quantity:
            errors.append(
                f"Quantity sold ({data.quantity}) exceeds available quantity of "
                f"'{item.item_name}' ({item.quantity})."
            )
            can_check_effects = False
    elif data.transaction_type == T.SUPPLIER_RETURN:
        item = inventory.get_item(db, business_id, data.item_name)
        if item is None:
            errors.append(f"No stock recorded for '{inventory.clean_name(data.item_name)}'.")
        else:
            if data.quantity > item.quantity:
                errors.append(
                    f"Returned quantity ({data.quantity}) exceeds the quantity on hand of "
                    f"'{item.item_name}' ({item.quantity})."
                )
            if data.amount > item.total_cost:
                errors.append(
                    f"Return value ({data.amount}) exceeds the stock value on hand of "
                    f"'{item.item_name}' ({item.total_cost})."
                )
        if data.payment_method is None:
            outstanding = party_ledger.get_party_balance(db, business_id, "supplier", data.party_name)
            if data.amount > outstanding:
                errors.append(
                    f"Supplier credit ({data.amount}) exceeds the outstanding balance for "
                    f"'{data.party_name}' ({outstanding})."
                )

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
    elif data.transaction_type == T.DEPOSIT_APPLICATION:
        outstanding = party_ledger.get_party_balance(
            db, business_id, "customer", data.party_name
        )
        deposit_balance = _customer_deposit_balance(db, business_id, data.party_name)
        if data.amount > outstanding:
            errors.append(
                f"Deposit application ({data.amount}) exceeds the customer receivable "
                f"({outstanding}) for '{data.party_name}'."
            )
        if data.amount > deposit_balance:
            errors.append(
                f"Deposit application ({data.amount}) exceeds the customer's available "
                f"deposit ({deposit_balance})."
            )
    elif data.transaction_type == T.LOAN_REPAYMENT and data.loan_id is not None:
        if loan is not None:
            principal = data.amount - (data.interest_amount or 0)
            if principal > loan.outstanding_balance:
                errors.append(
                    f"Loan principal repayment ({principal}) exceeds the outstanding balance "
                    f"for '{loan.lender}' ({loan.outstanding_balance})."
                )

    if errors:
        raise TransactionValidationError(errors)