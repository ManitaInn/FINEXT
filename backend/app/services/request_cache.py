"""Remember read-only results for the rest of one database session.

One dashboard request reads the same balances and journal history several times; over the
network to Supabase every repeat costs a round trip. Results live in `session.info` and are
dropped on any flush or rollback, so a write is always followed by a fresh read.
"""
from sqlalchemy import event
from sqlalchemy.orm import Session

_KEY = "finext_request_cache"


def get_cached(db, key, compute):
    info = getattr(db, "info", None)
    if not isinstance(info, dict):  # stand-in sessions in tests
        return compute()
    cache = info.setdefault(_KEY, {})
    if key not in cache:
        cache[key] = compute()
    return cache[key]


@event.listens_for(Session, "after_flush")
@event.listens_for(Session, "after_rollback")
def _forget(session, *_):
    session.info.pop(_KEY, None)
