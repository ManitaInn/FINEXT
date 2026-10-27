from decimal import Decimal

from sqlalchemy.orm import Session

from app.tables.party_balance import PartyBalance


def normalize_party_name(name: str) -> str:
    return " ".join(name.split())


def party_key(name: str) -> str:
    return normalize_party_name(name).casefold()


def get_party_row(db: Session, business_id, party_type: str, party_name: str):
    return (
        db.query(PartyBalance)
        .filter(
            PartyBalance.business_id == business_id,
            PartyBalance.party_type == party_type,
            PartyBalance.party_key == party_key(party_name),
        )
        .first()
    )


def get_party_balance(db: Session, business_id, party_type: str, party_name: str) -> Decimal:
    row = get_party_row(db, business_id, party_type, party_name)
    return row.balance if row is not None else Decimal("0")


def apply_party_delta(
    db: Session, business_id, party_type: str, party_name: str, delta: Decimal
) -> None:
    row = get_party_row(db, business_id, party_type, party_name)
    if row is None:
        row = PartyBalance(
            business_id=business_id,
            party_type=party_type,
            party_name=normalize_party_name(party_name),
            party_key=party_key(party_name),
            opening_balance=Decimal("0"),
            balance=Decimal("0"),
        )
        db.add(row)

    new_balance = row.balance + delta
    if new_balance < 0:
        raise ValueError("Party balance cannot become negative")
    row.balance = new_balance
    db.flush()