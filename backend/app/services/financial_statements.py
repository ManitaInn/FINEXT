from datetime import timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.tables.account_balance import (
    ACCOUNT_CODES,
    ASSET_ACCOUNTS,
    EXPENSE_ACCOUNTS,
    LIABILITY_ACCOUNTS,
    AccountName,
)
from app.tables.journal_entry import JournalEntry, JournalLine
from app.tables.transaction import Transaction
from app.services.accounting import ensure_balances
from app.services.journal import DEBIT_NORMAL_ACCOUNTS

ZERO = Decimal("0")


def _as_decimal(value) -> Decimal:
    return Decimal(str(value or 0))


def _fetch_account_balance(balances: dict[str, object], account_name: str) -> Decimal:
    row = balances.get(account_name)
    if row is None:
        return ZERO
    return _as_decimal(getattr(row, "balance", ZERO))


def _list_transactions(db: Session, business_id, start_date=None, end_date=None):
    query = db.query(Transaction).filter(Transaction.business_id == business_id)
    if start_date is not None:
        query = query.filter(Transaction.transaction_date >= start_date)
    if end_date is not None:
        query = query.filter(Transaction.transaction_date <= end_date)
    return query.order_by(Transaction.transaction_date.asc(), Transaction.id.asc()).all()


OPENING_SOURCE = "opening_position"


def _journal_totals(db: Session, business_id, start_date=None, end_date=None, opening=None):
    """Natural-balance totals per account; `opening` = "only" or "exclude" filters onboarding entries."""
    query = (
        db.query(JournalLine.account_name, JournalLine.debit, JournalLine.credit)
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .filter(JournalEntry.business_id == business_id)
    )
    if start_date is not None:
        query = query.filter(JournalEntry.entry_date >= start_date)
    if end_date is not None:
        query = query.filter(JournalEntry.entry_date <= end_date)
    if opening == "only":
        query = query.filter(JournalEntry.source_type == OPENING_SOURCE)
    elif opening == "exclude":
        query = query.filter(JournalEntry.source_type != OPENING_SOURCE)

    totals = {account.value: ZERO for account in AccountName}
    for account_name, debit, credit in query.all():
        debit_value = _as_decimal(debit)
        credit_value = _as_decimal(credit)
        if account_name not in totals:
            raise ValueError(f"Journal contains an unknown account: {account_name}")
        if AccountName(account_name) in DEBIT_NORMAL_ACCOUNTS:
            totals[account_name] += debit_value - credit_value
        else:
            totals[account_name] += credit_value - debit_value
    return totals


def _period_income_statement(totals: dict[str, Decimal]) -> dict[str, Decimal]:
    sales_revenue = totals[AccountName.REVENUE.value]
    sales_returns = totals[AccountName.SALES_RETURNS.value]
    revenue = sales_revenue - sales_returns
    cogs = totals[AccountName.COGS.value]
    operating_accounts = (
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
    )
    operating_expenses = sum((totals[account.value] for account in operating_accounts), ZERO)
    other_income = totals[AccountName.OTHER_INCOME.value]
    interest_expense = totals[AccountName.INTEREST_EXPENSE.value]
    income_tax_expense = totals[AccountName.INCOME_TAX_EXPENSE.value]
    gross_profit = revenue - cogs
    operating_profit = gross_profit - operating_expenses
    profit_before_tax = operating_profit + other_income - interest_expense
    net_income = profit_before_tax - income_tax_expense
    return {
        "sales_revenue": sales_revenue,
        "sales_returns": sales_returns,
        "revenue": revenue,
        "cost_of_goods_sold": cogs,
        "gross_profit": gross_profit,
        "wages_expense": totals[AccountName.WAGES_EXPENSE.value],
        "rent_expense": totals[AccountName.RENT_EXPENSE.value],
        "utilities_expense": totals[AccountName.UTILITIES_EXPENSE.value]
        + totals[AccountName.INTERNET_PHONE_EXPENSE.value],
        "marketing_expense": totals[AccountName.MARKETING_EXPENSE.value],
        "transport_expense": totals[AccountName.TRANSPORT_EXPENSE.value],
        "depreciation_expense": totals[AccountName.DEPRECIATION_EXPENSE.value],
        "other_operating_expenses": sum(
            (
                totals[account.value]
                for account in operating_accounts
                if account
                not in {
                    AccountName.WAGES_EXPENSE,
                    AccountName.RENT_EXPENSE,
                    AccountName.UTILITIES_EXPENSE,
                    AccountName.INTERNET_PHONE_EXPENSE,
                    AccountName.MARKETING_EXPENSE,
                    AccountName.TRANSPORT_EXPENSE,
                    AccountName.DEPRECIATION_EXPENSE,
                }
            ),
            ZERO,
        ),
        "operating_expenses": operating_expenses,
        "operating_profit": operating_profit,
        "other_income": other_income,
        "interest_expense": interest_expense,
        "profit_before_tax": profit_before_tax,
        "income_tax_expense": income_tax_expense,
        "net_income": net_income,
        "gross_margin": revenue and gross_profit / revenue or ZERO,
        "net_profit_margin": revenue and net_income / revenue or ZERO,
    }


def _balance_sheet_from_totals(
    balances: dict[str, Decimal],
    income_statement: dict[str, Decimal],
    prior_period_end,
    db: Session,
    business_id,
) -> dict:
    cash_and_bank = sum(
        (
            balances[AccountName.CASH.value],
            balances[AccountName.BANK.value],
            balances[AccountName.MOBILE_WALLET.value],
        ),
        ZERO,
    )
    receivables = balances[AccountName.ACCOUNTS_RECEIVABLE.value]
    inventory = balances[AccountName.INVENTORY.value]
    prepaid_and_other_current = balances[AccountName.PREPAID_EXPENSES.value]
    current_assets = cash_and_bank + receivables + inventory + prepaid_and_other_current
    fixed_assets_net = (
        balances[AccountName.FIXED_ASSETS.value]
        - balances[AccountName.ACCUMULATED_DEPRECIATION.value]
    )
    other_long_term_assets = balances[AccountName.OTHER_LONG_TERM_ASSETS.value]
    non_current_assets = fixed_assets_net + other_long_term_assets
    assets_total = current_assets + non_current_assets

    accounts_payable = balances[AccountName.ACCOUNTS_PAYABLE.value]
    customer_deposits = balances[AccountName.CUSTOMER_DEPOSITS.value]
    accrued_and_taxes = (
        balances[AccountName.ACCRUED_EXPENSES.value]
        + balances[AccountName.TAXES_PAYABLE.value]
    )
    short_term_loans = balances[AccountName.SHORT_TERM_BANK_LOANS.value]
    other_short_term_borrowings = balances[AccountName.SHORT_TERM_BORROWINGS.value]
    current_liabilities = (
        accounts_payable
        + customer_deposits
        + accrued_and_taxes
        + short_term_loans
        + other_short_term_borrowings
    )
    # Legacy unclassified loans carry code 2600, so they are long-term.
    long_term_loans = (
        balances[AccountName.LONG_TERM_LOANS.value] + balances[AccountName.LOANS.value]
    )
    lease_obligations = balances[AccountName.LEASE_OBLIGATIONS.value]
    non_current_liabilities = long_term_loans + lease_obligations
    liabilities_total = current_liabilities + non_current_liabilities

    # Retained earnings b/f = 3100 + earlier periods' net profit - earlier drawings;
    # the drawings line is this period's 3200 only (no closing entries in v1).
    prior_balances = _journal_totals(db, business_id, end_date=prior_period_end)
    prior_activity = _period_income_statement(prior_balances)
    prior_drawings = prior_balances[AccountName.OWNER_WITHDRAWAL.value]
    retained_earnings_brought_forward = (
        balances[AccountName.RETAINED_EARNINGS.value]
        + prior_activity["net_income"]
        - prior_drawings
    )
    drawings = balances[AccountName.OWNER_WITHDRAWAL.value] - prior_drawings
    equity_total = (
        balances[AccountName.OWNER_CAPITAL.value]
        + retained_earnings_brought_forward
        + income_statement["net_income"]
        - drawings
    )
    liabilities_and_equity = liabilities_total + equity_total
    balance_check = (assets_total - liabilities_and_equity).quantize(Decimal("0.01"))
    return {
        "cash_and_bank_balances": cash_and_bank,
        "accounts_receivable": receivables,
        "inventory": inventory,
        "prepaid_and_other_current_assets": prepaid_and_other_current,
        "total_current_assets": current_assets,
        "property_equipment_vehicles_net": fixed_assets_net,
        "other_long_term_assets": other_long_term_assets,
        "total_non_current_assets": non_current_assets,
        "assets_total": assets_total,
        "accounts_payable": accounts_payable,
        "customer_deposits": customer_deposits,
        "accrued_expenses_and_taxes_payable": accrued_and_taxes,
        "short_term_loans": short_term_loans,
        "other_short_term_borrowings": other_short_term_borrowings,
        "total_current_liabilities": current_liabilities,
        "long_term_loans": long_term_loans,
        "lease_obligations": lease_obligations,
        "total_non_current_liabilities": non_current_liabilities,
        "liabilities_total": liabilities_total,
        "owners_capital": balances[AccountName.OWNER_CAPITAL.value],
        "retained_earnings_brought_forward": retained_earnings_brought_forward,
        "net_profit_for_period": income_statement["net_income"],
        "owners_drawings": drawings,
        "equity_total": equity_total,
        "liabilities_and_equity_total": liabilities_and_equity,
        "balance_check": balance_check,
        "current_ratio": current_assets / current_liabilities if current_liabilities else None,
        "debt_to_equity": liabilities_total / equity_total if equity_total else None,
    }


def build_template_statements(
    db: Session,
    business_id,
    start_date,
    end_date,
    prior_start_date,
    prior_end_date,
) -> dict:
    current_income = _period_income_statement(
        _journal_totals(db, business_id, start_date=start_date, end_date=end_date)
    )
    prior_income = _period_income_statement(
        _journal_totals(
            db,
            business_id,
            start_date=prior_start_date,
            end_date=prior_end_date,
        )
    )
    current_balances = _journal_totals(db, business_id, end_date=end_date)
    prior_balances = _journal_totals(db, business_id, end_date=prior_end_date)
    current_balance_sheet = _balance_sheet_from_totals(
        current_balances, current_income, start_date - timedelta(days=1), db, business_id
    )
    prior_balance_sheet = _balance_sheet_from_totals(
        prior_balances,
        prior_income,
        prior_start_date - timedelta(days=1),
        db,
        business_id,
    )
    # Opening balances dated inside the period are where the business started, not cash it
    # generated: they join the starting position, and their year-to-date profit and drawings
    # stay out of this period's flows, so the statement reconciles to the change in cash.
    opening_in_period = _journal_totals(
        db, business_id, start_date=start_date, end_date=end_date, opening="only"
    )
    if any(opening_in_period.values()):
        start_totals = {
            account: prior_balances[account] + opening_in_period[account]
            for account in prior_balances
        }
        flow_activity = _journal_totals(
            db, business_id, start_date=start_date, end_date=end_date, opening="exclude"
        )
        flow_income = _period_income_statement(flow_activity)
        flow_start = _balance_sheet_from_totals(
            start_totals, flow_income, start_date - timedelta(days=1), db, business_id
        )
        flow_end = {
            **current_balance_sheet,
            "owners_drawings": flow_activity[AccountName.OWNER_WITHDRAWAL.value],
        }
        cash_flow = _indirect_cash_flow_statement(flow_income, flow_end, flow_start)
    else:
        cash_flow = _indirect_cash_flow_statement(
            current_income, current_balance_sheet, prior_balance_sheet
        )
    return {
        "periods": {
            "current_start": start_date,
            "current_end": end_date,
            "prior_start": prior_start_date,
            "prior_end": prior_end_date,
        },
        "income_statement": {"current": current_income, "prior": prior_income},
        "balance_sheet": {
            "current": current_balance_sheet,
            "prior": prior_balance_sheet,
        },
        "cash_flow_statement": cash_flow,
    }


def _indirect_cash_flow_statement(income, current, prior) -> dict:
    depreciation = income["depreciation_expense"]
    ar_change = prior["accounts_receivable"] - current["accounts_receivable"]
    inventory_change = prior["inventory"] - current["inventory"]
    prepaid_change = (
        prior["prepaid_and_other_current_assets"]
        - current["prepaid_and_other_current_assets"]
    )
    payable_change = current["accounts_payable"] - prior["accounts_payable"]
    deposit_change = current["customer_deposits"] - prior["customer_deposits"]
    accrual_change = (
        current["accrued_expenses_and_taxes_payable"]
        - prior["accrued_expenses_and_taxes_payable"]
    )
    operating_lines = {
        "net_profit": income["net_income"],
        "depreciation": depreciation,
        "accounts_receivable_change": ar_change,
        "inventory_change": inventory_change,
        "prepaid_and_other_current_assets_change": prepaid_change,
        "accounts_payable_change": payable_change,
        "customer_deposits_change": deposit_change,
        "accrued_expenses_and_taxes_change": accrual_change,
    }
    operating_net = sum(operating_lines.values(), ZERO)

    fixed_asset_cash_flow = -(
        current["property_equipment_vehicles_net"]
        - prior["property_equipment_vehicles_net"]
        + depreciation
    )
    other_long_term_asset_cash_flow = (
        prior["other_long_term_assets"] - current["other_long_term_assets"]
    )
    investing_lines = {
        "property_equipment_vehicles": fixed_asset_cash_flow,
        "other_long_term_assets_change": other_long_term_asset_cash_flow,
    }
    investing_net = sum(investing_lines.values(), ZERO)

    # Change in 2400, 2500, 2600, 2700 + change in 3000 - this period's drawings.
    financing_lines = {
        "short_term_loans_change": current["short_term_loans"] - prior["short_term_loans"],
        "other_short_term_borrowings_change": (
            current["other_short_term_borrowings"] - prior["other_short_term_borrowings"]
        ),
        "long_term_loans_change": current["long_term_loans"] - prior["long_term_loans"],
        "lease_obligations_change": current["lease_obligations"] - prior["lease_obligations"],
        "owners_capital_contributed": current["owners_capital"] - prior["owners_capital"],
        "owners_drawings": -current["owners_drawings"],
    }
    financing_net = sum(financing_lines.values(), ZERO)
    net_change = operating_net + investing_net + financing_net
    cash_at_start = prior["cash_and_bank_balances"]
    cash_at_end = current["cash_and_bank_balances"]
    return {
        "operating_activities": {
            **operating_lines,
            "net": operating_net,
        },
        "investing_activities": {**investing_lines, "net": investing_net},
        "financing_activities": {**financing_lines, "net": financing_net},
        "net_cash_change": net_change,
        "cash_at_start": cash_at_start,
        "cash_at_end": cash_at_end,
        "cash_check": (net_change - (cash_at_end - cash_at_start)).quantize(
            Decimal("0.01")
        ),
    }


def build_income_statement(db: Session, business_id) -> dict[str, Decimal]:
    balances = ensure_balances(db, business_id)
    sales_revenue = _fetch_account_balance(balances, AccountName.REVENUE.value)
    sales_returns = _fetch_account_balance(balances, AccountName.SALES_RETURNS.value)
    revenue = sales_revenue - sales_returns
    other_income = _fetch_account_balance(balances, AccountName.OTHER_INCOME.value)
    cogs = _fetch_account_balance(balances, AccountName.COGS.value)
    operating_accounts = (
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
    )
    operating_expenses = sum(
        _fetch_account_balance(balances, account.value) for account in operating_accounts
    )
    interest_expense = _fetch_account_balance(balances, AccountName.INTEREST_EXPENSE.value)
    income_tax_expense = _fetch_account_balance(balances, AccountName.INCOME_TAX_EXPENSE.value)

    gross_profit = revenue - cogs
    operating_profit = gross_profit - operating_expenses
    net_income = operating_profit + other_income - interest_expense - income_tax_expense

    return {
        "revenue": revenue,
        "sales_revenue": sales_revenue,
        "sales_returns": sales_returns,
        "cost_of_goods_sold": cogs,
        "gross_profit": gross_profit,
        "operating_expenses": operating_expenses,
        "operating_profit": operating_profit,
        "other_income": other_income,
        "interest_expense": interest_expense,
        "income_tax_expense": income_tax_expense,
        "net_income": net_income,
    }


def build_balance_sheet(db: Session, business_id) -> dict[str, Decimal | bool]:
    balances = ensure_balances(db, business_id)

    assets_total = sum(
        (
            -_fetch_account_balance(balances, account.value)
            if account == AccountName.ACCUMULATED_DEPRECIATION
            else _fetch_account_balance(balances, account.value)
        )
        for account in ASSET_ACCOUNTS
    )
    liabilities_total = sum(
        _fetch_account_balance(balances, account.value) for account in LIABILITY_ACCOUNTS
    )
    equity_total = _fetch_account_balance(balances, AccountName.OWNER_CAPITAL.value)
    equity_total += _fetch_account_balance(balances, AccountName.RETAINED_EARNINGS.value)
    equity_total -= _fetch_account_balance(balances, AccountName.OWNER_WITHDRAWAL.value)
    equity_total += _fetch_account_balance(balances, AccountName.REVENUE.value)
    equity_total += _fetch_account_balance(balances, AccountName.OTHER_INCOME.value)
    equity_total -= _fetch_account_balance(balances, AccountName.SALES_RETURNS.value)
    equity_total -= _fetch_account_balance(balances, AccountName.COGS.value)
    for account in EXPENSE_ACCOUNTS:
        if account != AccountName.COGS:
            equity_total -= _fetch_account_balance(balances, account.value)

    balance_check = assets_total == liabilities_total + equity_total
    return {
        "assets_total": assets_total,
        "liabilities_total": liabilities_total,
        "equity_total": equity_total,
        "balance_check": balance_check,
    }


def build_cash_flow_statement(db: Session, business_id, start_date=None, end_date=None) -> dict[str, dict[str, Decimal] | Decimal]:
    transactions = _list_transactions(db, business_id, start_date, end_date)

    operating_inflows = ZERO
    operating_outflows = ZERO
    investing_inflows = ZERO
    investing_outflows = ZERO
    financing_inflows = ZERO
    financing_outflows = ZERO

    for txn in transactions:
        paid = getattr(txn, "amount_paid", None)
        cash_amount = _as_decimal(txn.amount if paid is None else paid)
        direction = -1 if getattr(txn, "reversal_of_id", None) is not None else 1
        if (
            getattr(txn, "transaction_type", None) in {"sales_return", "supplier_return"}
            and getattr(txn, "payment_method", None) is None
        ):
            cash_amount = ZERO
        if cash_amount == ZERO:
            continue

        type_name = getattr(txn, "transaction_type", None)
        if type_name == "loan_repayment":
            interest = _as_decimal(getattr(txn, "interest_amount", None))
            financing_outflows += (cash_amount - interest) * direction
            operating_outflows += interest * direction
            continue
        signed_cash_amount = cash_amount * direction
        if type_name in {
            "sale", "product_sale", "customer_payment", "customer_deposit", "other_income",
            "supplier_return",
        }:
            operating_inflows += signed_cash_amount
        elif type_name == "sales_return":
            operating_outflows += signed_cash_amount
        elif type_name in {
            "operating_expense", "rent", "wages", "utilities", "transport", "marketing",
            "repairs", "fees_licences", "other_cost", "goods_for_resale", "inventory_purchase", "stock_materials",
            "supplier_payment", "loan_interest_payment", "income_tax",
        }:
            operating_outflows += signed_cash_amount
        elif type_name in {"fixed_asset_purchase", "equipment_purchase"}:
            investing_outflows += signed_cash_amount
        elif type_name in {"loan_received"}:
            financing_inflows += signed_cash_amount
        elif type_name in {"owner_withdrawal", "owner_drawings"}:
            financing_outflows += signed_cash_amount
        elif type_name == "owner_capital" or type_name == "owner_contribution":
            financing_inflows += signed_cash_amount

    operating_activities = {
        "inflows": operating_inflows,
        "outflows": operating_outflows,
        "net": operating_inflows - operating_outflows,
    }
    investing_activities = {
        "inflows": investing_inflows,
        "outflows": investing_outflows,
        "net": investing_inflows - investing_outflows,
    }
    financing_activities = {
        "inflows": financing_inflows,
        "outflows": financing_outflows,
        "net": financing_inflows - financing_outflows,
    }

    net_cash_change = (
        operating_activities["net"]
        + investing_activities["net"]
        + financing_activities["net"]
    )

    return {
        "operating_activities": operating_activities,
        "investing_activities": investing_activities,
        "financing_activities": financing_activities,
        "net_cash_change": net_cash_change,
    }
