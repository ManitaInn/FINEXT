"""Database engines.

Supabase (DATABASE_URL) is the primary database for every request while it is
reachable. The local SQLite file is a mirror of it and only serves requests
while Supabase is unreachable; writes made then are queued and replayed into
Supabase by app.services.sync once it is back.
"""
import hmac
import secrets
import threading
import time

from fastapi import HTTPException, Request
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

SQLITE_DATABASE_URL = "sqlite:///./app.db"
PRIMARY_RETRY_SECONDS = 15


def _make_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, connect_args={"connect_timeout": 5}, pool_pre_ping=True)


def create_database_engine(database_url: str | None = None):
    """Return an engine for the URL, or the local SQLite file when it is unreachable."""
    selected_url = (database_url or settings.database_url or SQLITE_DATABASE_URL).strip() or SQLITE_DATABASE_URL
    engine = _make_engine(selected_url)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return engine
    except Exception:
        if selected_url == SQLITE_DATABASE_URL:
            return engine
        return _make_engine(SQLITE_DATABASE_URL)


_configured_url = (settings.database_url or "").strip()
if _configured_url and not _configured_url.startswith("sqlite"):
    primary_engine = _make_engine(_configured_url)
    local_engine = _make_engine(SQLITE_DATABASE_URL)
else:
    # No remote database configured: the SQLite file is the only database and nothing syncs.
    primary_engine = None
    local_engine = _make_engine(_configured_url or SQLITE_DATABASE_URL)

PrimarySession = sessionmaker(autocommit=False, autoflush=False, bind=primary_engine) if primary_engine else None
LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=local_engine)


class _PrimaryStatus:
    def __init__(self):
        self.lock = threading.Lock()
        self.available: bool | None = None
        self.checked_at = 0.0
        self.last_error: str | None = None


_primary = _PrimaryStatus()


def primary_available(force: bool = False) -> bool:
    """Whether Supabase is reachable; a failure is retried at most every PRIMARY_RETRY_SECONDS."""
    if primary_engine is None:
        return False
    with _primary.lock:
        fresh = time.monotonic() - _primary.checked_at < PRIMARY_RETRY_SECONDS
        if not force and _primary.available is not None and (_primary.available or fresh):
            return _primary.available
        try:
            with primary_engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            _primary.available, _primary.last_error = True, None
        except Exception as exc:
            _primary.available, _primary.last_error = False, type(exc).__name__
        _primary.checked_at = time.monotonic()
        return _primary.available


def mark_primary_down(reason: str) -> None:
    with _primary.lock:
        _primary.available, _primary.last_error, _primary.checked_at = False, reason, time.monotonic()


def primary_status() -> dict:
    return {
        "configured": primary_engine is not None,
        "available": bool(_primary.available),
        "last_error": _primary.last_error,
    }


# Scripts and startup use whichever database is reachable now.
engine = primary_engine if primary_available() else local_engine
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def migrate_transaction_metadata(target=None):
    """Add optional finance-team fields to existing transaction tables."""
    target = target or engine
    columns = {
        column["name"]
        for column in inspect(target).get_columns("transactions")
    }
    additions = {
        "cost": "NUMERIC(14, 2)",
        "asset_name": "VARCHAR(120)",
        "useful_life_years": "INTEGER",
        "lender": "VARCHAR(120)",
        "lender_type": "VARCHAR(30)",
        "term_months": "INTEGER",
        "interest_amount": "NUMERIC(14, 2)",
        "reversal_of_id": "INTEGER",
        "loan_id": "INTEGER",
        "loan_account": "VARCHAR(40)",
        "current_portion_amount": "NUMERIC(14, 2)",
        "linked_transaction_id": "INTEGER",
        "return_of_transaction_id": "INTEGER",
    }
    missing = [(name, sql_type) for name, sql_type in additions.items() if name not in columns]
    if missing:
        with target.begin() as connection:
            for name, sql_type in missing:
                connection.execute(text(f"ALTER TABLE transactions ADD COLUMN {name} {sql_type}"))


def migrate_opening_position_metadata(target=None):
    target = target or engine
    columns = {
        column["name"]
        for column in inspect(target).get_columns("opening_positions")
    }
    additions = {
        "prepaid_expenses": "NUMERIC(14, 2)",
        "accumulated_depreciation": "NUMERIC(14, 2)",
        "fixed_assets_useful_life_years": "INTEGER",
        "opening_equipment_months_depreciated": "INTEGER",
        "opening_equipment_depreciated": "NUMERIC(14, 2)",
        "other_long_term_assets": "NUMERIC(14, 2)",
        "short_term_bank_loans": "NUMERIC(14, 2)",
        "short_term_borrowings": "NUMERIC(14, 2)",
        "long_term_loans": "NUMERIC(14, 2)",
        "long_term_loans_term_months": "INTEGER",
        "lease_obligations": "NUMERIC(14, 2)",
        "customer_deposits": "NUMERIC(14, 2)",
        "accrued_expenses": "NUMERIC(14, 2)",
        "taxes_payable": "NUMERIC(14, 2)",
        "retained_earnings": "NUMERIC(14, 2)",
        "revenue": "NUMERIC(14, 2)",
        "other_income": "NUMERIC(14, 2)",
        "cost_of_goods_sold": "NUMERIC(14, 2)",
        "wages_expense": "NUMERIC(14, 2)",
        "rent_expense": "NUMERIC(14, 2)",
        "utilities_expense": "NUMERIC(14, 2)",
        "marketing_expense": "NUMERIC(14, 2)",
        "transport_expense": "NUMERIC(14, 2)",
        "depreciation_expense": "NUMERIC(14, 2)",
        "other_operating_expenses": "NUMERIC(14, 2)",
        "interest_expense": "NUMERIC(14, 2)",
        "income_tax_expense": "NUMERIC(14, 2)",
        "owner_drawings": "NUMERIC(14, 2)",
    }
    missing = [(name, sql_type) for name, sql_type in additions.items() if name not in columns]
    if missing:
        with target.begin() as connection:
            for name, sql_type in missing:
                connection.execute(text(f"ALTER TABLE opening_positions ADD COLUMN {name} {sql_type}"))


def migrate_journal_metadata(target=None):
    target = target or engine
    columns = {
        column["name"]
        for column in inspect(target).get_columns("journal_entries")
    }
    if "source_type" not in columns:
        with target.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE journal_entries ADD COLUMN source_type "
                    "VARCHAR(30) NOT NULL DEFAULT 'transaction'"
                )
            )
            connection.execute(
                text(
                    "UPDATE journal_entries SET source_type = 'opening_position' "
                    "WHERE transaction_id IS NULL AND reversal_of_id IS NULL"
                )
            )


def migrate_month_end_metadata(target=None):
    target = target or engine
    if "month_end_closes" not in inspect(target).get_table_names():
        return
    columns = {
        column["name"]
        for column in inspect(target).get_columns("month_end_closes")
    }
    if "details" not in columns:
        with target.begin() as connection:
            connection.execute(
                text("ALTER TABLE month_end_closes ADD COLUMN details JSON")
            )
            connection.execute(
                text("UPDATE month_end_closes SET details = '{}' WHERE details IS NULL")
            )


def migrate_loan_metadata(target=None):
    target = target or engine
    if "loans" not in inspect(target).get_table_names():
        return
    columns = {column["name"] for column in inspect(target).get_columns("loans")}
    if "current_portion" not in columns:
        with target.begin() as connection:
            connection.execute(
                text("ALTER TABLE loans ADD COLUMN current_portion NUMERIC(14, 2) NOT NULL DEFAULT 0")
            )


def migrate_business_currency(target=None):
    target = target or engine
    if "businesses" not in inspect(target).get_table_names():
        return
    columns = {column["name"] for column in inspect(target).get_columns("businesses")}
    if "currency" not in columns:
        with target.begin() as connection:
            connection.execute(
                text("ALTER TABLE businesses ADD COLUMN currency VARCHAR(3) NOT NULL DEFAULT 'USD'")
            )


def migrate_business_sub_type(target=None):
    target = target or engine
    if "businesses" not in inspect(target).get_table_names():
        return
    columns = {column["name"] for column in inspect(target).get_columns("businesses")}
    if "business_sub_type" not in columns:
        with target.begin() as connection:
            connection.execute(
                text("ALTER TABLE businesses ADD COLUMN business_sub_type VARCHAR(120)")
            )


def init_schema(target) -> None:
    """Create missing tables and columns, then backfill journals, on one database."""
    from app.services.journal import backfill_journal_entries

    Base.metadata.create_all(bind=target)
    for migrate in (
        migrate_transaction_metadata,
        migrate_opening_position_metadata,
        migrate_journal_metadata,
        migrate_month_end_metadata,
        migrate_loan_metadata,
        migrate_business_currency,
        migrate_business_sub_type,
    ):
        migrate(target)
    with sessionmaker(bind=target).begin() as db:
        backfill_journal_entries(db)


REPLAY_HEADER = "X-Finext-Sync-Replay"
# Sent only by the in-process sync worker as "<secret>:<user id>"; regenerated on every start.
REPLAY_SECRET = secrets.token_hex(32)


def replay_user_id(request: Request | None):
    """The user a sync replay acts for, or None when the request is not a genuine replay."""
    if request is None:
        return None
    secret, _, user_id = request.headers.get(REPLAY_HEADER, "").partition(":")
    if not user_id or not hmac.compare_digest(secret, REPLAY_SECRET):
        return None
    return user_id


def get_db(request: Request = None):
    """Session on Supabase when reachable, otherwise on the local mirror (marked offline)."""
    replaying = replay_user_id(request) is not None
    use_primary = primary_available()
    if replaying and not use_primary:
        raise HTTPException(status_code=503, detail="Supabase is unavailable; sync will retry.")
    db = PrimarySession() if use_primary else LocalSession()
    offline = primary_engine is not None and not use_primary
    db.info["offline"] = offline
    if request is not None:
        request.state.db_offline = offline
    try:
        yield db
    except DBAPIError as exc:
        if use_primary and (exc.connection_invalidated or isinstance(exc, OperationalError)):
            mark_primary_down(type(exc.orig).__name__ if exc.orig else "connection lost")
        raise
    finally:
        db.close()
