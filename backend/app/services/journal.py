from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.tables.account_balance import (
    ACCOUNT_CODES,
    ASSET_ACCOUNTS,
    EXPENSE_ACCOUNTS,
    AccountName,
)
from app.tables.journal_entry import JournalEntry, JournalLine
from app.tables.fixed_asset import FixedAsset
from app.tables.loan import LoanRecord
from app.tables.opening_position import OpeningPosition
from app.tables.transaction import Transaction, TransactionType

ZERO = Decimal("0")
DEBIT_NORMAL_ACCOUNTS = (
    set(ASSET_ACCOUNTS)
    - {AccountName.ACCUMULATED_DEPRECIATION}
) | set(EXPENSE_ACCOUNTS) | {AccountName.SALES_RETURNS, AccountName.OWNER_WITHDRAWAL}
CREDIT_NORMAL_ACCOUNTS = (
    set(AccountName)
    - DEBIT_NORMAL_ACCOUNTS
)


def _validate_journal_entry(entry: JournalEntry) -> None:
    debits = sum((Decimal(line.debit) for line in entry.lines), ZERO)
    credits = sum((Decimal(line.credit) for line in entry.lines), ZERO)
    if not entry.lines:
        raise ValueError("Journal entry must contain at least one nonzero line")
    if any(
        Decimal(line.debit) < ZERO
        or Decimal(line.credit) < ZERO
        or (Decimal(line.debit) and Decimal(line.credit))
        for line in entry.lines
    ):
        raise ValueError("Journal lines must have nonnegative amounts on only one side")
    if debits != credits:
        raise ValueError(f"Journal entry is not balanced: debits {debits}, credits {credits}")


def record_journal_entry(
    db: Session,
    business_id,
    entry_date,
    effects,
    description: str | None = None,
    transaction_id: int | None = None,
    reversal_of_id: int | None = None,
    source_type: str = "transaction",
) -> JournalEntry:
    """Persist balanced debit/credit lines from natural-balance account effects."""
    totals: dict[AccountName, Decimal] = defaultdict(lambda: ZERO)
    for account, delta in effects:
        totals[account] += Decimal(str(delta))

    entry = JournalEntry(
        business_id=business_id,
        transaction_id=transaction_id,
        reversal_of_id=reversal_of_id,
        entry_date=entry_date,
        description=description,
        source_type=source_type,
    )
    for account, delta in totals.items():
        if not delta:
            continue
        normal_debit = account in DEBIT_NORMAL_ACCOUNTS
        debit = delta if normal_debit and delta > 0 else -delta if not normal_debit and delta < 0 else ZERO
        credit = delta if not normal_debit and delta > 0 else -delta if normal_debit and delta < 0 else ZERO
        entry.lines.append(
            JournalLine(
                account_code=ACCOUNT_CODES[account],
                account_name=account.value,
                debit=debit,
                credit=credit,
            )
        )

    _validate_journal_entry(entry)
    db.add(entry)
    db.flush()
    return entry


def reverse_journal_entry(
    db: Session,
    original: JournalEntry,
    transaction_id: int | None = None,
    entry_date=None,
    description: str | None = None,
) -> JournalEntry:
    entry = JournalEntry(
        business_id=original.business_id,
        transaction_id=transaction_id,
        reversal_of_id=original.id,
        entry_date=entry_date or original.entry_date,
        description=description or f"Reversal of journal entry {original.id}",
        source_type="reversal",
    )
    for line in original.lines:
        entry.lines.append(
            JournalLine(
                account_code=line.account_code,
                account_name=line.account_name,
                debit=line.credit,
                credit=line.debit,
            )
        )
    _validate_journal_entry(entry)
    db.add(entry)
    db.flush()
    return entry


def backfill_journal_entries(db: Session) -> None:
    """Create journal rows for opening positions and transactions recorded before journaling."""
    from app.services.accounting import (
        _opening_account_values,
        _transaction_data,
        build_effects,
        resolve_loan_account,
    )

    positions = db.query(OpeningPosition).order_by(OpeningPosition.created_at.asc()).all()
    for position in positions:
        opening_loans = (
            db.query(LoanRecord)
            .filter(
                LoanRecord.business_id == position.business_id,
                LoanRecord.origin_transaction_id.is_(None),
            )
            .first()
        )
        if opening_loans is None:
            for account, amount, lender, lender_type, term_months in (
                (AccountName.LOANS, position.outstanding_loans, "Opening loan balance", None, None),
                (AccountName.SHORT_TERM_BANK_LOANS, position.short_term_bank_loans, "Opening bank loan", "bank_mfi", None),
                (AccountName.SHORT_TERM_BORROWINGS, position.short_term_borrowings, "Opening short-term borrowing", "family_informal", None),
                (AccountName.LONG_TERM_LOANS, position.long_term_loans, "Opening long-term loan", None,
                 position.long_term_loans_term_months),
            ):
                if amount:
                    db.add(
                        LoanRecord(
                            business_id=position.business_id,
                            lender=lender,
                            lender_type=lender_type,
                            term_months=term_months,
                            account_name=account.value,
                            principal=amount,
                            outstanding_balance=amount,
                            start_date=position.as_of_date or date.today(),
                        )
                    )
        exists = (
            db.query(JournalEntry.id)
            .filter(
                JournalEntry.business_id == position.business_id,
                JournalEntry.source_type == "opening_position",
            )
            .first()
        )
        if exists:
            continue
        values = _opening_account_values(position)
        effects = [
            (AccountName(account), Decimal(str(balance)))
            for account, balance in values.items()
            if balance
        ]
        if effects:
            record_journal_entry(
                db,
                position.business_id,
                position.as_of_date or (
                    position.created_at.date() if position.created_at else date.today()
                ),
                effects,
                description="Opening balances",
                source_type="opening_position",
            )

    transactions = (
        db.query(Transaction)
        .order_by(Transaction.id.asc())
        .all()
    )
    reversed_transaction_ids = {
        transaction.reversal_of_id
        for transaction in transactions
        if transaction.reversal_of_id is not None
    }
    active_transactions = [
        transaction
        for transaction in transactions
        if transaction.reversal_of_id is None
        and transaction.id not in reversed_transaction_ids
    ]
    active_ids = {transaction.id for transaction in active_transactions}
    # Loaded once: this runs at every startup, against Supabase over the network.
    assets_by_origin = {asset.origin_transaction_id: asset for asset in db.query(FixedAsset).all()}
    loans_by_origin = {
        loan.origin_transaction_id: loan
        for loan in db.query(LoanRecord).filter(LoanRecord.origin_transaction_id.isnot(None)).all()
    }
    for transaction in transactions:
        if transaction.transaction_type == TransactionType.EQUIPMENT_PURCHASE.value:
            asset = assets_by_origin.get(transaction.id)
            if asset is None:
                db.add(
                    FixedAsset(
                        business_id=transaction.business_id,
                        origin_transaction_id=transaction.id,
                        asset_name=transaction.asset_name or "Equipment",
                        cost=transaction.amount,
                        useful_life_years=transaction.useful_life_years or 1,
                        purchase_date=transaction.transaction_date,
                        active=transaction.id in active_ids,
                    )
                )
            elif asset.active != (transaction.id in active_ids):
                asset.active = transaction.id in active_ids
        if transaction.transaction_type != TransactionType.LOAN_RECEIVED.value:
            continue
        loan = loans_by_origin.get(transaction.id)
        if loan is None:
            account = transaction.loan_account or resolve_loan_account(
                transaction.lender_type, transaction.term_months
            ).value
            db.add(
                LoanRecord(
                    business_id=transaction.business_id,
                    origin_transaction_id=transaction.id,
                    lender=(transaction.lender or "Legacy loan"),
                    lender_type=transaction.lender_type,
                    term_months=transaction.term_months,
                    account_name=account,
                    principal=transaction.amount,
                    outstanding_balance=transaction.amount if transaction.id in active_ids else ZERO,
                    start_date=transaction.transaction_date,
                )
            )
    db.flush()

    active_loans = (
        db.query(LoanRecord)
        .filter(
            or_(
                LoanRecord.origin_transaction_id.is_(None),
                LoanRecord.origin_transaction_id.in_(active_ids or {-1}),
            )
        )
        .order_by(LoanRecord.start_date.asc(), LoanRecord.id.asc())
        .all()
    )
    loan_by_id = {loan.id: loan for loan in active_loans}
    for loan in db.query(LoanRecord).all():
        loan.outstanding_balance = (
            loan.principal
            if loan.origin_transaction_id is None or loan.origin_transaction_id in active_ids
            else ZERO
        )
    for transaction in active_transactions:
        if transaction.transaction_type != TransactionType.LOAN_REPAYMENT.value:
            continue
        loan = loan_by_id.get(transaction.loan_id)
        if loan is None and transaction.loan_id is None:
            loan = next(
                (
                    candidate
                    for candidate in active_loans
                    if candidate.business_id == transaction.business_id
                    and candidate.account_name == "loans"
                    and candidate.outstanding_balance
                    >= transaction.amount - (transaction.interest_amount or ZERO)
                ),
                None,
            )
            if loan is not None:
                transaction.loan_id = loan.id
                transaction.loan_account = loan.account_name
        if loan is not None:
            principal = transaction.amount - (transaction.interest_amount or ZERO)
            if principal <= loan.outstanding_balance:
                loan.outstanding_balance -= principal

    journaled_ids = {
        transaction_id
        for (transaction_id,) in db.query(JournalEntry.transaction_id)
        .filter(JournalEntry.transaction_id.isnot(None))
        .all()
    }
    for transaction in transactions:
        if transaction.id in journaled_ids:
            continue
        if transaction.reversal_of_id is not None:
            original = (
                db.query(JournalEntry)
                .filter(JournalEntry.transaction_id == transaction.reversal_of_id)
                .first()
            )
            if original is None:
                raise ValueError(
                    f"Cannot backfill reversal for transaction {transaction.id}: "
                    "the original journal entry is missing"
                )
            reverse_journal_entry(
                db,
                original,
                transaction_id=transaction.id,
                entry_date=transaction.transaction_date,
                description=transaction.description,
            )
            continue
        data = _transaction_data(transaction)
        cogs = (
            transaction.amount
            if data.transaction_type == TransactionType.INVENTORY_SOLD
            else None
        )
        record_journal_entry(
            db,
            transaction.business_id,
            transaction.transaction_date,
            build_effects(data, cogs),
            description=transaction.description,
            transaction_id=transaction.id,
        )
