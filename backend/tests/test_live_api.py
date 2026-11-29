"""Live end-to-end tests through the real API and the REAL database from your .env.

Each test creates its own throwaway account and business and removes them afterwards.
Run with:   pytest -m live
"""
import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.tables.account_balance import AccountBalance
from app.tables.auth import AuthSession, BusinessMembership, User
from app.tables.business import Business
from app.tables.inventory_item import InventoryItem
from app.tables.journal_entry import JournalEntry, JournalLine
from app.tables.loan import LoanRecord
from app.tables.opening_position import OpeningPosition
from sqlalchemy import inspect, text

from app.tables.party_balance import PartyBalance
from app.tables.transaction import Transaction

pytestmark = pytest.mark.live

BUSINESS_PAYLOAD = {
    "business_name": "Pytest Test Shop",
    "owner_name": "Test Owner",
    "contact": "test@example.com",
    "business_type": "retail",
    "business_sub_type": "Grocery store",
    "location": "Phnom Penh",
    "years_of_operation": 1,
    "main_products_services": "test goods",
}

D = Decimal


def _key(business_id: str):
    try:
        return uuid.UUID(business_id)
    except ValueError:
        return int(business_id)


def _cleanup(business_id: str, user_id: str):
    key = _key(business_id)
    user_key = uuid.UUID(user_id)
    gen = get_db()
    db = next(gen)
    try:
        journal_ids = (
            db.query(JournalEntry.id)
            .filter(JournalEntry.business_id == key)
            .subquery()
        )
        db.query(JournalLine).filter(
            JournalLine.journal_entry_id.in_(journal_ids)
        ).delete(synchronize_session=False)
        db.query(JournalEntry).filter(
            JournalEntry.business_id == key
        ).update({JournalEntry.reversal_of_id: None}, synchronize_session=False)
        db.query(JournalEntry).filter(
            JournalEntry.business_id == key
        ).delete(synchronize_session=False)
        db.query(LoanRecord).filter(LoanRecord.business_id == key).delete(
            synchronize_session=False
        )
        db.query(Transaction).filter(Transaction.business_id == key).delete()
        db.query(AccountBalance).filter(AccountBalance.business_id == key).delete()
        db.query(InventoryItem).filter(InventoryItem.business_id == key).delete()
        db.query(PartyBalance).filter(PartyBalance.business_id == key).delete()
        if "risk_forecasts" in inspect(db.get_bind()).get_table_names():  # left by the removed ML forecast
            db.execute(text("DELETE FROM risk_forecasts WHERE business_id = :bid"), {"bid": key})
        if hasattr(OpeningPosition, "business_id"):
            db.query(OpeningPosition).filter(OpeningPosition.business_id == key).delete()
        db.query(BusinessMembership).filter(BusinessMembership.business_id == key).delete()
        db.query(Business).filter(Business.id == key).delete()
        db.query(AuthSession).filter(AuthSession.user_id == user_key).delete()
        db.query(User).filter(User.id == user_key).delete()
        db.commit()
    finally:
        gen.close()


@pytest.fixture(scope="module")
def client():
    from app.main import app  # imported here so a normal `pytest` run never touches the database

    return TestClient(app)


@pytest.fixture()
def signed_up_account(client):
    signup_payload = {
        "email": f"test-{uuid.uuid4().hex}@example.com",
        "password": "Test-password-1234",
        "business": BUSINESS_PAYLOAD,
    }
    response = client.post("/auth/signup", json=signup_payload)
    assert response.status_code == 201, (
        "Could not create the test account and business.\n"
        f"Status {response.status_code}: {response.text}"
    )
    result = response.json()
    assert result["business"]["business_sub_type"] == BUSINESS_PAYLOAD["business_sub_type"]
    bid = str(result["business"]["id"])
    user_id = str(result["user"]["id"])
    client.headers["Authorization"] = f"Bearer {result['access_token']}"
    yield result
    client.headers.pop("Authorization", None)
    _cleanup(bid, user_id)


@pytest.fixture()
def business_id(client, signed_up_account):
    bid = str(signed_up_account["business"]["id"])
    response = client.post(
        f"/business/{bid}/opening-position",
        json={"entry_method": "start_fresh"},
    )
    assert response.status_code == 200, response.text
    return bid


def post_tx(client, bid, **body):
    body.setdefault("transaction_date", date.today().isoformat())
    body.setdefault("payment_method", "cash")
    return client.post(f"/business/{bid}/transactions", json=body)


def get_balances(client, bid):
    response = client.get(f"/business/{bid}/balances")
    assert response.status_code == 200, response.text
    data = response.json()
    return {k: D(str(v)) for k, v in data["balances"].items()}, data["equation_balanced"]


def test_new_business_starts_at_zero_and_balanced(client, business_id):
    balances, balanced = get_balances(client, business_id)
    assert balanced
    assert all(v == 0 for v in balances.values())


def test_workspace_requires_opening_position(client, signed_up_account):
    business_id = str(signed_up_account["business"]["id"])
    response = client.get(f"/business/{business_id}/balances")
    assert response.status_code == 409

    response = client.post(
        f"/business/{business_id}/opening-position",
        json={"entry_method": "start_fresh"},
    )
    assert response.status_code == 200, response.text
    assert client.get(f"/business/{business_id}/balances").status_code == 200


def test_new_account_lists_only_its_fresh_business(client, signed_up_account):
    response = client.get("/business/")

    assert response.status_code == 200, response.text
    businesses = response.json()
    assert len(businesses) == 1
    assert businesses[0]["id"] == signed_up_account["business"]["id"]
    assert businesses[0]["has_opening_position"] is False


def test_realistic_flow(client, business_id):
    r = post_tx(client, business_id, transaction_type="owner_contribution", amount="1000.00")
    assert r.status_code == 201, r.text

    # R2: partially paid sale -> cash up 40, receivable up 60, revenue up 100
    r = post_tx(client, business_id, transaction_type="sale", amount="100.00",
                amount_paid="40.00", party_name="Sok")
    assert r.status_code == 201, r.text
    b, ok = get_balances(client, business_id)
    assert ok and b["cash"] == 1040 and b["accounts_receivable"] == 60 and b["revenue"] == 100

    # Customer tries to pay more than owed -> rejected, nothing changes
    r = post_tx(client, business_id, transaction_type="customer_payment", amount="100.00", party_name="Sok")
    assert r.status_code == 422
    assert any("receivable" in e.lower() for e in r.json()["detail"]["errors"])
    assert get_balances(client, business_id)[0]["cash"] == 1040

    # Exact payment -> accepted
    r = post_tx(client, business_id, transaction_type="customer_payment", amount="60.00", party_name="Sok")
    assert r.status_code == 201, r.text
    b, ok = get_balances(client, business_id)
    assert ok and b["accounts_receivable"] == 0 and b["cash"] == 1100

    # Expense larger than cash -> rejected
    r = post_tx(client, business_id, transaction_type="operating_expense", amount="5000.00")
    assert r.status_code == 422

    # Transfer cash -> bank
    r = post_tx(client, business_id, transaction_type="transfer", amount="200.00", to_account="bank")
    assert r.status_code == 201, r.text
    b, ok = get_balances(client, business_id)
    assert ok and b["cash"] == 900 and b["bank"] == 200

    # History: 4 accepted transactions, newest first, rejected ones not stored
    r = client.get(f"/business/{business_id}/transactions")
    assert r.status_code == 200
    history = r.json()
    assert len(history) == 4
    assert history[0]["transaction_type"] == "transfer"


def test_bad_input_is_rejected_by_the_api(client, business_id):
    assert post_tx(client, business_id, transaction_type="sale", amount="-5").status_code == 422
    assert post_tx(client, business_id, transaction_type="sale", amount="10",
                   transaction_date="2999-01-01").status_code == 422
    assert post_tx(client, business_id, transaction_type="transfer", amount="10").status_code == 422


def test_unknown_business_returns_404(client, business_id):
    ghost = str(uuid.uuid4())
    assert post_tx(client, ghost, transaction_type="sale", amount="10").status_code == 404
    assert client.get(f"/business/{ghost}/balances").status_code == 404
    assert client.get(f"/business/{ghost}/transactions").status_code == 404


def test_business_data_requires_an_authenticated_session(client, business_id):
    authorization = client.headers.pop("Authorization", None)
    try:
        assert client.get(f"/business/{business_id}/balances").status_code == 401
        assert client.get(f"/business/{business_id}").status_code == 401
    finally:
        if authorization:
            client.headers["Authorization"] = authorization


def test_logout_revokes_the_session(client, business_id):
    response = client.post("/auth/logout")
    assert response.status_code == 204
    assert client.get(f"/business/{business_id}/balances").status_code == 401


@pytest.mark.skip(reason="The item-level inventory API (/inventory-items) was removed from the app; stock is tracked through transactions.")
def test_inventory_uses_weighted_average_cost(client, business_id):
    assert post_tx(client, business_id, transaction_type="owner_contribution", amount="1000.00").status_code == 201

    # 10 units for 100, then 10 more for 200 (same product, different capitalisation) -> average 15
    r = post_tx(client, business_id, transaction_type="inventory_purchase", amount="100.00",
                item_name="Rice", quantity="10")
    assert r.status_code == 201, r.text
    r = post_tx(client, business_id, transaction_type="inventory_purchase", amount="200.00",
                item_name="rice", quantity="10")
    assert r.status_code == 201, r.text

    # R7: selling 4 units costs 4 x 15 = 60, calculated by the system
    r = post_tx(client, business_id, transaction_type="inventory_sold", item_name="Rice", quantity="4")
    assert r.status_code == 201, r.text
    assert D(str(r.json()["amount"])) == 60
    b, ok = get_balances(client, business_id)
    assert ok and b["inventory"] == 240 and b["cogs"] == 60

    items = client.get(f"/business/{business_id}/inventory-items").json()
    assert len(items) == 1
    assert D(str(items[0]["quantity"])) == 16
    assert D(str(items[0]["total_cost"])) == 240
    assert D(str(items[0]["average_unit_cost"])) == 15

    # more than available, and an item that was never bought -> rejected
    r = post_tx(client, business_id, transaction_type="inventory_sold", item_name="Rice", quantity="17")
    assert r.status_code == 422
    assert any("available quantity" in e.lower() for e in r.json()["detail"]["errors"])
    r = post_tx(client, business_id, transaction_type="inventory_sold", item_name="Beans", quantity="1")
    assert r.status_code == 422

    # a manual COGS amount is not accepted any more
    r = post_tx(client, business_id, transaction_type="inventory_sold", item_name="Rice",
                quantity="1", amount="5.00")
    assert r.status_code == 422


@pytest.mark.skip(reason="The item-level inventory API (/inventory-items) was removed from the app; stock is tracked through transactions.")
def test_opening_stock_needs_unassigned_inventory_value(client, business_id):
    # A brand-new business has no inventory on its books, so nothing can be assigned to a product.
    r = client.post(f"/business/{business_id}/inventory-items",
                    json={"item_name": "Rice", "quantity": "10", "unit_cost": "5"})
    assert r.status_code == 422