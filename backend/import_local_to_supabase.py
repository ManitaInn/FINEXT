"""One-time copy of the local SQLite records (app.db) into Supabase.

Integer ids are renumbered by Supabase and every reference to them (transactions,
loans, journal entries, month-end details) is rewritten. UUID records (users,
businesses, opening positions, sessions) keep their ids. Everything runs in one
Supabase transaction: it is checked before committing and rolled back on any
problem. Afterwards the local file is marked as safe to replace with the
Supabase mirror.

Run from the backend folder:  python import_local_to_supabase.py [--dry-run]
"""
import argparse
import copy
import sys
from collections import Counter
from decimal import Decimal

from sqlalchemy import func, select

from app.database import Base, LocalSession, init_schema, local_engine, primary_available, primary_engine
from app.tables import (  # noqa: F401  (register every table on Base.metadata)
    account_balance,
    auth,
    business,
    business_document,
    fixed_asset,
    inventory_item,
    journal_entry,
    loan,
    month_end_close,
    opening_position,
    party_balance,
    transaction,
)
from app.services.sync import SyncBase, SyncMeta, _now

T = {table.name: table for table in Base.metadata.sorted_tables}
UUID_TABLES = ("users", "businesses", "business_memberships", "opening_positions", "auth_sessions")
PLAIN_INT_TABLES = ("business_documents", "account_balances", "inventory_items", "party_balances")


def rows(source, name, order_by="id"):
    table = T[name]
    query = select(table)
    if order_by is not None and order_by in table.c:
        query = query.order_by(table.c[order_by])
    return [dict(row) for row in source.execute(query).mappings()]


def insert_returning_id(target, name, row):
    row = {k: v for k, v in row.items() if k != "id"}
    return target.execute(T[name].insert().returning(T[name].c.id), row).scalar_one()


def copy_all(source, target) -> Counter:
    copied = Counter()
    existing_businesses = {r[0] for r in target.execute(select(T["businesses"].c.id))}
    existing_emails = {r[0].lower() for r in target.execute(select(T["users"].c.email))}
    for row in rows(source, "businesses"):
        if row["id"] in existing_businesses:
            raise SystemExit(f"Business {row['business_name']} ({row['id']}) is already in Supabase; nothing was copied.")
    for row in rows(source, "users"):
        if row["email"].lower() in existing_emails:
            raise SystemExit(f"A Supabase account already uses {row['email']}; nothing was copied.")

    for name in UUID_TABLES:
        data = rows(source, name, order_by=None)
        if data:
            target.execute(T[name].insert(), data)
        copied[name] = len(data)

    for name in PLAIN_INT_TABLES:
        for row in rows(source, name):
            insert_returning_id(target, name, row)
            copied[name] += 1

    txn_map = {}
    deferred_loans = []
    for row in rows(source, "transactions"):
        old_id = row["id"]
        for field in ("linked_transaction_id", "return_of_transaction_id", "reversal_of_id"):
            if row.get(field) is not None:
                row[field] = txn_map[row[field]]  # always an earlier transaction
        if row.get("loan_id") is not None:
            deferred_loans.append((old_id, row["loan_id"]))
            row["loan_id"] = None  # loans point back at transactions, so fixed after loans exist
        txn_map[old_id] = insert_returning_id(target, "transactions", row)
        copied["transactions"] += 1

    loan_map = {}
    for row in rows(source, "loans"):
        if row.get("origin_transaction_id") is not None:
            row["origin_transaction_id"] = txn_map[row["origin_transaction_id"]]
        loan_map[row["id"]] = insert_returning_id(target, "loans", row)
        copied["loans"] += 1
    for old_txn, old_loan in deferred_loans:
        target.execute(
            T["transactions"].update()
            .where(T["transactions"].c.id == txn_map[old_txn])
            .values(loan_id=loan_map[old_loan])
        )

    for row in rows(source, "fixed_assets_register"):
        row["origin_transaction_id"] = txn_map[row["origin_transaction_id"]]
        insert_returning_id(target, "fixed_assets_register", row)
        copied["fixed_assets_register"] += 1

    journal_map = {}
    for row in rows(source, "journal_entries"):
        if row.get("transaction_id") is not None:
            row["transaction_id"] = txn_map[row["transaction_id"]]
        if row.get("reversal_of_id") is not None:
            row["reversal_of_id"] = journal_map[row["reversal_of_id"]]
        journal_map[row["id"]] = insert_returning_id(target, "journal_entries", row)
        copied["journal_entries"] += 1
    for row in rows(source, "journal_lines"):
        row["journal_entry_id"] = journal_map[row["journal_entry_id"]]
        insert_returning_id(target, "journal_lines", row)
        copied["journal_lines"] += 1

    for row in rows(source, "month_end_closes"):
        if row.get("journal_entry_id") is not None:
            row["journal_entry_id"] = journal_map[row["journal_entry_id"]]
        details = copy.deepcopy(row.get("details") or {})
        for item in details.get("loan_reclassifications", []):
            item["loan_id"] = loan_map[item["loan_id"]]
        for item in (details.get("request") or {}).get("loan_reclassifications", []):
            item["loan_id"] = loan_map[item["loan_id"]]
        row["details"] = details
        insert_returning_id(target, "month_end_closes", row)
        copied["month_end_closes"] += 1
    return copied


def verify(source, target, copied: Counter) -> None:
    business_ids = [r["id"] for r in rows(source, "businesses")]
    for name, count in copied.items():
        table = T[name]
        if "business_id" in table.c:
            remote = target.execute(
                select(func.count()).select_from(table).where(table.c.business_id.in_(business_ids))
            ).scalar_one()
            assert remote == count, f"{name}: copied {count} but Supabase has {remote}"

    balances = T["account_balances"]
    local_balances = {
        (r["business_id"], r["account"]): Decimal(str(r["balance"])) for r in rows(source, "account_balances")
    }
    for row in target.execute(select(balances).where(balances.c.business_id.in_(business_ids))).mappings():
        assert Decimal(str(row["balance"])) == local_balances[(row["business_id"], row["account"])], row["account"]

    lines, entries = T["journal_lines"], T["journal_entries"]
    unbalanced = target.execute(
        select(entries.c.id)
        .join(lines, lines.c.journal_entry_id == entries.c.id)
        .where(entries.c.business_id.in_(business_ids))
        .group_by(entries.c.id)
        .having(func.sum(lines.c.debit) != func.sum(lines.c.credit))
    ).all()
    assert not unbalanced, f"Unbalanced journal entries after copy: {unbalanced}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="copy and verify, then roll back")
    args = parser.parse_args()

    if primary_engine is None or not primary_available(force=True):
        raise SystemExit("Supabase is not reachable; check DATABASE_URL in backend/.env.")
    init_schema(local_engine)
    init_schema(primary_engine)
    SyncBase.metadata.create_all(bind=local_engine)

    with LocalSession() as db:
        if db.get(SyncMeta, "mirror_ready") is not None:
            raise SystemExit("The local records were already copied to Supabase; nothing to do.")

    with local_engine.connect() as source, primary_engine.connect() as target:
        transaction = target.begin()
        try:
            copied = copy_all(source, target)
            verify(source, target, copied)
        except BaseException:
            transaction.rollback()
            raise
        for name, count in sorted(copied.items()):
            print(f"  {name:25} {count}")
        if args.dry_run:
            transaction.rollback()
            print("Dry run: everything copied and verified, then rolled back.")
            return
        transaction.commit()

    with LocalSession() as db:
        db.merge(SyncMeta(key="mirror_ready", value=_now().isoformat()))
        db.commit()
    print("Copied to Supabase and verified. The local file will now mirror Supabase.")


if __name__ == "__main__":
    sys.exit(main())
