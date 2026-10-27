"""Offline fallback and sync: two SQLite files stand in for Supabase and the local mirror."""
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

import app.database as database
from app.api import auth_routes, business_routes, sync_routes, transaction_routes
from app.models.journal_entry import JournalEntry, JournalLine
from app.models.loan import LoanRecord
from app.models.transaction import Transaction
from app.services import sync

TODAY = date.today().isoformat()


@pytest.fixture
def env(tmp_path, monkeypatch):
    primary = create_engine(f"sqlite:///{tmp_path / 'supabase.db'}", connect_args={"check_same_thread": False})
    local = create_engine(f"sqlite:///{tmp_path / 'local.db'}", connect_args={"check_same_thread": False})
    database.init_schema(primary)
    database.init_schema(local)
    sync.SyncBase.metadata.create_all(bind=local)
    primary_session = sessionmaker(bind=primary, autoflush=False)
    local_session = sessionmaker(bind=local, autoflush=False)
    online = {"value": True}
    for module in (database, sync):
        monkeypatch.setattr(module, "primary_engine", primary)
        monkeypatch.setattr(module, "local_engine", local)
        monkeypatch.setattr(module, "PrimarySession", primary_session)
        monkeypatch.setattr(module, "LocalSession", local_session)
        monkeypatch.setattr(module, "primary_available", lambda force=False: online["value"])
    sync._primary_schema_ready.set()
    sync._mirror_dirty.clear()

    test_app = FastAPI()
    test_app.add_middleware(sync.SyncMiddleware)
    for routes in (auth_routes, business_routes, transaction_routes, sync_routes):
        test_app.include_router(routes.router)
    monkeypatch.setattr(sync, "_replay_client", lambda: TestClient(test_app, raise_server_exceptions=False))

    client = TestClient(test_app)
    signup = client.post(
        "/auth/signup",
        json={
            "email": "sync@example.com",
            "password": "Test-password-1234",
            "business": {
                "business_name": "Sync shop",
                "owner_name": "Owner",
                "contact": "sync@example.com",
                "business_type": "retail",
                "location": "Phnom Penh",
                "years_of_operation": 1,
            },
        },
    )
    assert signup.status_code == 201, signup.text
    client.headers["Authorization"] = f"Bearer {signup.json()['access_token']}"
    bid = signup.json()["business"]["id"]
    opening = client.post(
        f"/business/{bid}/opening-position",
        json={"entry_method": "start_fresh", "cash": "1000.00", "owners_equity": "1000.00"},
    )
    assert opening.status_code == 200, opening.text
    sync.sync_now()  # first mirror: the local file now matches "Supabase"
    yield {"client": client, "bid": bid, "online": online, "primary": primary_session, "local": local_session}
    primary.dispose()
    local.dispose()


def post_tx(env, **body):
    body.setdefault("transaction_date", TODAY)
    body.setdefault("payment_method", "cash")
    return env["client"].post(f"/business/{env['bid']}/transactions", json=body)


def counts(session_factory):
    with session_factory() as db:
        return {
            "transactions": db.query(Transaction).count(),
            "loans": db.query(LoanRecord).count(),
            "journal_entries": db.query(JournalEntry).count(),
        }


def unbalanced_entries(session_factory):
    with session_factory() as db:
        return db.execute(
            select(JournalLine.journal_entry_id)
            .group_by(JournalLine.journal_entry_id)
            .having(func.sum(JournalLine.debit) != func.sum(JournalLine.credit))
        ).all()


def test_writes_go_to_supabase_and_mirror_locally_when_online(env):
    response = post_tx(env, transaction_type="sale", amount="50.00")
    assert response.status_code == 201
    assert counts(env["primary"])["transactions"] == 1
    sync.sync_now()
    assert counts(env["local"]) == counts(env["primary"])


def test_offline_writes_are_queued_then_replayed_with_remapped_ids(env):
    env["online"]["value"] = False
    sale = post_tx(env, transaction_type="sale", amount="300.00", amount_paid="0", party_name="Sok").json()
    paid = env["client"].post(
        f"/business/{env['bid']}/transactions/{sale['id']}/settle", json={"amount": "100.00"}
    )
    assert paid.status_code == 201, paid.text
    post_tx(env, transaction_type="loan_received", amount="500.00", lender="ABA", lender_type="bank_mfi", term_months=12)
    with env["local"]() as db:
        local_loan = db.query(LoanRecord).one().id
    repay = post_tx(env, transaction_type="loan_repayment", amount="50.00", loan_id=local_loan)
    assert repay.status_code == 201, repay.text
    blocked = env["client"].post("/business/", json={})
    assert blocked.status_code == 503  # creating a business needs Supabase

    assert counts(env["primary"])["transactions"] == 0  # nothing reached Supabase yet
    status = env["client"].get("/sync/status").json()
    assert status["mode"] == "offline" and status["pending"] == 4

    # Another device writes to Supabase meanwhile, so offline ids no longer match Supabase ids.
    env["online"]["value"] = True
    assert post_tx(env, transaction_type="sale", amount="10.00").status_code == 201
    assert post_tx(env, transaction_type="loan_received", amount="200.00", lender="Aunt",
                   lender_type="family_informal", term_months=6).status_code == 201

    sync.sync_now()

    with env["primary"]() as db:
        remote_sale = db.query(Transaction).filter_by(transaction_type="sale", party_name="Sok").one()
        settlement = db.query(Transaction).filter_by(transaction_type="customer_payment").one()
        remote_loan = db.query(LoanRecord).filter_by(lender="ABA").one()
        repayment = db.query(Transaction).filter_by(transaction_type="loan_repayment").one()
        assert remote_sale.id != sale["id"]
        assert settlement.linked_transaction_id == remote_sale.id
        assert remote_loan.id != local_loan
        assert repayment.loan_id == remote_loan.id
        assert remote_loan.outstanding_balance == 450
    assert counts(env["primary"])["transactions"] == 6
    assert counts(env["local"]) == counts(env["primary"])  # mirror rebuilt after the queue emptied
    assert not unbalanced_entries(env["primary"])
    status = env["client"].get("/sync/status").json()
    assert status["mode"] == "online" and status["pending"] == 0 and status["failed"] == []


def test_rejected_replay_stops_the_queue_until_discarded(env):
    env["online"]["value"] = False
    assert post_tx(env, transaction_type="rent", amount="900.00").status_code == 201  # fine locally
    assert post_tx(env, transaction_type="wages", amount="50.00").status_code == 201

    env["online"]["value"] = True
    assert post_tx(env, transaction_type="owner_drawings", amount="800.00").status_code == 201  # spends Supabase cash
    sync.sync_now()

    status = env["client"].get("/sync/status").json()
    assert status["pending"] == 1  # the wages entry waits behind the rejected rent entry
    assert len(status["failed"]) == 1
    assert "Insufficient funds in cash" in status["failed"][0]["error"]
    assert "rent" in status["failed"][0]["summary"]

    discarded = env["client"].post(f"/sync/outbox/{status['failed'][0]['id']}/discard").json()
    assert discarded["pending"] == 0 and discarded["failed"] == []
    with env["primary"]() as db:
        assert db.query(Transaction).filter_by(transaction_type="wages").count() == 1
        assert db.query(Transaction).filter_by(transaction_type="rent").count() == 0
    assert counts(env["local"]) == counts(env["primary"])
