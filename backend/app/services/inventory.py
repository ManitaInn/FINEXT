"""Stock tracking per product using the weighted average cost method.

Average unit cost = total cost of stock on hand / quantity on hand.
Selling N units costs N x average unit cost (rounded to cents); selling every remaining
unit costs exactly the remaining total, so no rounding is left behind.
"""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.models.inventory_item import InventoryItem

CENT = Decimal("0.01")


def clean_name(name: str) -> str:
    return " ".join(name.split())


def item_key(name: str) -> str:
    return clean_name(name).lower()


def get_item(db: Session, business_id, name: str):
    return (
        db.query(InventoryItem)
        .filter(InventoryItem.business_id == business_id, InventoryItem.item_key == item_key(name))
        .first()
    )


def list_items(db: Session, business_id):
    return (
        db.query(InventoryItem)
        .filter(InventoryItem.business_id == business_id)
        .order_by(InventoryItem.item_name)
        .all()
    )


def untracked_value(db: Session, business_id, inventory_balance: Decimal) -> Decimal:
    """Inventory value on the books that is not yet assigned to a named product."""
    return inventory_balance - sum((i.total_cost for i in list_items(db, business_id)), Decimal("0"))


def compute_cogs(item, quantity: Decimal) -> Decimal:
    if quantity == item.quantity:
        return item.total_cost
    return (item.total_cost * quantity / item.quantity).quantize(CENT, rounding=ROUND_HALF_UP)


def receive_stock(db: Session, business_id, name: str, quantity: Decimal, cost: Decimal):
    item = get_item(db, business_id, name)
    if item is None:
        item = InventoryItem(
            business_id=business_id,
            item_name=clean_name(name),
            item_key=item_key(name),
            quantity=quantity,
            total_cost=cost,
        )
        db.add(item)
    else:
        item.quantity = item.quantity + quantity
        item.total_cost = item.total_cost + cost
    db.flush()
    return item


def issue_stock(item, quantity: Decimal, cost: Decimal) -> None:
    item.quantity = item.quantity - quantity
    item.total_cost = item.total_cost - cost