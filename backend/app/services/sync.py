"""Keep Supabase as the system of record with a local SQLite fallback.

Online:  requests use Supabase; after writes the local mirror is refreshed from it.
Offline: requests use the local mirror; every successful write request is saved
         in the local outbox. When Supabase is reachable again each queued
         request is replayed through the same API (so all accounting rules run
         again against Supabase), with ids of rows created offline remapped to
         the ids Supabase assigned. A replay that is rejected stops the queue and
         is shown to the user to retry or discard. Once the queue is empty the
         local mirror is rebuilt from Supabase.
"""
import json
import logging
import re
import shutil
import threading
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

from fastapi.responses import JSONResponse
from sqlalchemy import Column, DateTime, Integer, JSON, LargeBinary, String, Text, event, func, select
from sqlalchemy.orm import Session, declarative_base
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware

from app.database import (
    REPLAY_HEADER,
    REPLAY_SECRET,
    Base,
    LocalSession,
    PrimarySession,
    init_schema,
    local_engine,
    primary_available,
    primary_engine,
    replay_user_id,
)
from app.tables.auth import AuthSession, User
from app.tables.business import Business
from app.tables.loan import LoanRecord
from app.tables.transaction import Transaction
from app.security import hash_session_token

log = logging.getLogger("finext.sync")

SyncBase = declarative_base()  # local-only tables: never created in Supabase, never mirrored


class SyncOutbox(SyncBase):
    __tablename__ = "sync_outbox"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user_id = Column(String(36), nullable=False, index=True)
    business_id = Column(String(36), nullable=True)
    method = Column(String(10), nullable=False)
    path = Column(String(500), nullable=False)
    query = Column(String(2000), nullable=False, default="")
    content_type = Column(String(200), nullable=True)
    body = Column(LargeBinary, nullable=False, default=b"")
    status = Column(String(10), nullable=False, default="pending")  # pending | failed | done
    error = Column(Text, nullable=True)
    local_ids = Column(JSON, nullable=False, default=dict)
    remote_ids = Column(JSON, nullable=True)
    attempts = Column(Integer, nullable=False, default=0)


class SyncMeta(SyncBase):
    __tablename__ = "sync_meta"

    key = Column(String(50), primary_key=True)
    value = Column(Text, nullable=False)


WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# Write-method endpoints that change nothing, or that manage sessions (merged separately).
NOT_QUEUED = re.compile(r"(/preview$|/loan-readiness/scenario$|^/auth/(login|logout)$|^/sync/)")
# Creating accounts or businesses offline would fork their ids, so these wait for Supabase.
ONLINE_ONLY = re.compile(r"^(/auth/signup|/business/?)$")
BUSINESS_IN_PATH = re.compile(r"^/business/([0-9a-fA-F-]{36})")
TRACKED_MODELS = {"transactions": Transaction, "loans": LoanRecord}
# Request fields that refer to rows that may have been created offline.
REFERENCE_FIELDS = {
    "linked_transaction_id": "transactions",
    "return_of_transaction_id": "transactions",
    "loan_id": "loans",
}
TRANSACTION_IN_PATH = re.compile(r"/transactions/(\d+)")
LOAN_IN_PATH = re.compile(r"/loans/(\d+)")
CREATED_HEADER = "X-Finext-Created"
WORKER_INTERVAL_SECONDS = 10

_created_rows: ContextVar[dict | None] = ContextVar("finext_created_rows", default=None)
_sync_lock = threading.Lock()
_mirror_dirty = threading.Event()
_state = {"last_synced_at": None, "last_mirrored_at": None, "last_error": None}


def _now():
    return datetime.now(timezone.utc)


@event.listens_for(Session, "after_flush")
def _collect_created_rows(session, _flush_context):
    rows = _created_rows.get()
    if rows is None:
        return
    for obj in session.new:
        for key, model in TRACKED_MODELS.items():
            if isinstance(obj, model):
                rows[key].append(obj.id)


def _empty_rows() -> dict:
    return {key: [] for key in TRACKED_MODELS}


# --------------------------------------------------------------------------- middleware
class SyncMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if primary_engine is None or request.method not in WRITE_METHODS or NOT_QUEUED.search(path):
            return await call_next(request)
        replaying = replay_user_id(request) is not None
        if not replaying and ONLINE_ONLY.match(path) and not await run_in_threadpool(primary_available):
            return JSONResponse(
                status_code=503,
                content={"detail": "Creating an account or a business needs a connection to Supabase. Please try again once you are back online."},
            )
        body = await request.body()
        rows = _empty_rows()
        token = _created_rows.set(rows)
        try:
            response = await call_next(request)
        finally:
            _created_rows.reset(token)
        if response.status_code >= 400:
            return response
        if replaying:
            response.headers[CREATED_HEADER] = json.dumps({k: sorted(v) for k, v in rows.items()})
        elif getattr(request.state, "db_offline", None):
            await run_in_threadpool(_queue_offline_write, request, body, rows)
        elif getattr(request.state, "db_offline", None) is False:
            _mirror_dirty.set()
        return response


def _queue_offline_write(request, body: bytes, rows: dict) -> None:
    authorization = request.headers.get("authorization", "")
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    with LocalSession() as db:
        session = db.get(AuthSession, hash_session_token(token)) if token else None
        if session is None:
            log.error("Offline write to %s had no signed-in user and cannot be synced", request.url.path)
            return
        match = BUSINESS_IN_PATH.match(request.url.path)
        db.add(
            SyncOutbox(
                user_id=str(session.user_id),
                business_id=match.group(1) if match else None,
                method=request.method,
                path=request.url.path,
                query=request.url.query,
                content_type=request.headers.get("content-type"),
                body=body,
                local_ids={k: sorted(v) for k, v in rows.items()},
            )
        )
        db.commit()


# --------------------------------------------------------------------------- replay
class ReplayStopped(Exception):
    """Replay cannot continue now (Supabase went away); retry later."""


def _id_maps(ops) -> tuple[dict, dict]:
    """Local->remote id maps from replayed ops, plus every id created while offline."""
    maps = {key: {} for key in TRACKED_MODELS}
    offline_ids = {key: set() for key in TRACKED_MODELS}
    for op in ops:
        for key in TRACKED_MODELS:
            local = (op.local_ids or {}).get(key, [])
            offline_ids[key].update(local)
            if op.status == "done" and op.remote_ids is not None:
                maps[key].update(zip(local, op.remote_ids.get(key, [])))
    return maps, offline_ids


def _map_id(kind: str, value: int, maps: dict, offline_ids: dict) -> int:
    if value in maps[kind]:
        return maps[kind][value]
    if value in offline_ids[kind]:
        raise ValueError(f"depends on an offline entry ({kind[:-1]} {value}) that has not been synced")
    return value  # existed before going offline, so the id is the same in Supabase


def _rewrite(op, maps: dict, offline_ids: dict) -> tuple[str, bytes]:
    path = TRANSACTION_IN_PATH.sub(
        lambda m: f"/transactions/{_map_id('transactions', int(m.group(1)), maps, offline_ids)}", op.path
    )
    path = LOAN_IN_PATH.sub(lambda m: f"/loans/{_map_id('loans', int(m.group(1)), maps, offline_ids)}", path)
    body = op.body or b""
    if body and (op.content_type or "").startswith("application/json"):
        payload = json.loads(body)
        if isinstance(payload, dict):
            for field, kind in REFERENCE_FIELDS.items():
                if isinstance(payload.get(field), int):
                    payload[field] = _map_id(kind, payload[field], maps, offline_ids)
            body = json.dumps(payload).encode()
    return path, body


def _replay_pending(client) -> int:
    replayed = 0
    with LocalSession() as db:
        ops = db.query(SyncOutbox).order_by(SyncOutbox.id).all()
        maps, offline_ids = _id_maps(ops)
        for op in ops:
            if op.status == "done":
                continue
            if op.status in ("failed", "sending"):
                break  # keep order: later entries may depend on this one
            # Claim the entry so a second worker (another server process) never sends it twice.
            claimed = db.query(SyncOutbox).filter(
                SyncOutbox.id == op.id, SyncOutbox.status == "pending"
            ).update({SyncOutbox.status: "sending"})
            db.commit()
            if not claimed:
                break
            db.refresh(op)
            op.attempts += 1
            try:
                path, body = _rewrite(op, maps, offline_ids)
            except ValueError as exc:
                op.status, op.error = "failed", f"Could not sync: {exc}."
                db.commit()
                break
            headers = {REPLAY_HEADER: f"{REPLAY_SECRET}:{op.user_id}"}
            if op.content_type:
                headers["content-type"] = op.content_type
            url = path + (f"?{op.query}" if op.query else "")
            response = client.request(op.method, url, content=body, headers=headers)
            if response.status_code == 503 or response.status_code >= 500 and not primary_available(force=True):
                op.status = "pending"  # nothing was committed in Supabase; send again later
                db.commit()
                raise ReplayStopped("Supabase became unavailable during sync")
            if response.status_code >= 400:
                op.status, op.error = "failed", _describe_failure(response)
                db.commit()
                break
            created = json.loads(response.headers.get(CREATED_HEADER, "{}"))
            if any(len(created.get(k, [])) != len((op.local_ids or {}).get(k, [])) for k in TRACKED_MODELS):
                op.status, op.error = "failed", "Synced, but Supabase created a different number of records than this computer did. Please review this entry."
                op.remote_ids = created
                db.commit()
                break
            op.status, op.error, op.remote_ids = "done", None, created
            for key in TRACKED_MODELS:
                maps[key].update(zip(op.local_ids.get(key, []), created.get(key, [])))
            db.commit()
            replayed += 1
    return replayed


def _describe_failure(response) -> str:
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = response.text
    if isinstance(detail, dict) and "errors" in detail:
        detail = "; ".join(map(str, detail["errors"]))
    elif isinstance(detail, list):
        detail = "; ".join(item.get("msg", str(item)) if isinstance(item, dict) else str(item) for item in detail)
    return f"Supabase rejected this entry ({response.status_code}): {detail}"


def _merge_sessions() -> None:
    """Copy sign-ins and sign-outs made offline to Supabase."""
    with LocalSession() as local, PrimarySession() as remote:
        remote_sessions = {row.token_hash: row for row in remote.query(AuthSession).all()}
        known_users = {str(user_id) for (user_id,) in remote.query(User.id).all()}
        for row in local.query(AuthSession).all():
            existing = remote_sessions.get(row.token_hash)
            if existing is None and str(row.user_id) in known_users:
                remote.add(
                    AuthSession(
                        token_hash=row.token_hash,
                        user_id=row.user_id,
                        expires_at=row.expires_at,
                        revoked_at=row.revoked_at,
                    )
                )
            elif existing is not None and row.revoked_at and not existing.revoked_at:
                existing.revoked_at = row.revoked_at
        remote.commit()


# --------------------------------------------------------------------------- mirror
def _mirror_allowed() -> bool:
    """Never overwrite local data that has not been copied into Supabase."""
    with LocalSession() as db:
        if db.get(SyncMeta, "mirror_ready") is not None:
            return True
        if db.query(Business.id).first() is None:
            db.add(SyncMeta(key="mirror_ready", value=_now().isoformat()))
            db.commit()
            return True
    log.warning("Local database has records that were never copied to Supabase; run import_local_to_supabase.py first.")
    return False


def _backup_local_file() -> None:
    path = Path(local_engine.url.database or "")
    if path.is_file():
        backup = path.with_name(f"{path.name}.backup-{_now():%Y%m%d-%H%M%S}")
        shutil.copy2(path, backup)


def refresh_local_mirror() -> None:
    """Replace every local table with the current Supabase contents."""
    tables = Base.metadata.sorted_tables
    with LocalSession() as db:
        first_mirror = db.get(SyncMeta, "last_mirrored_at") is None
    if first_mirror:
        _backup_local_file()
    with primary_engine.connect() as source, local_engine.begin() as target:
        snapshot = {table.name: [dict(row) for row in source.execute(select(table)).mappings()] for table in tables}
        for table in reversed(tables):
            target.execute(table.delete())
        for table in tables:
            if snapshot[table.name]:
                target.execute(table.insert(), snapshot[table.name])
        target.execute(
            SyncMeta.__table__.delete().where(SyncMeta.key == "last_mirrored_at")
        )
        target.execute(SyncMeta.__table__.insert(), [{"key": "last_mirrored_at", "value": _now().isoformat()}])
    _state["last_mirrored_at"] = _now().isoformat()


# --------------------------------------------------------------------------- worker
_primary_schema_ready = threading.Event()


def _replay_client():
    """In-process client: replays run the same API code as the original request."""
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


def sync_now() -> None:
    """Replay queued offline writes, then refresh the mirror when nothing is left to sync."""
    if primary_engine is None or not primary_available(force=True):
        return
    with _sync_lock:
        try:
            if not _primary_schema_ready.is_set():
                init_schema(primary_engine)
                _primary_schema_ready.set()
            _merge_sessions()
            replayed = _replay_pending(_replay_client())
            with LocalSession() as db:
                waiting = db.query(SyncOutbox).filter(SyncOutbox.status != "done").count()
                never_mirrored = db.get(SyncMeta, "last_mirrored_at") is None
            if waiting == 0 and (replayed or never_mirrored or _mirror_dirty.is_set()) and _mirror_allowed():
                _mirror_dirty.clear()
                refresh_local_mirror()
                with LocalSession() as db:
                    db.query(SyncOutbox).filter(SyncOutbox.status == "done").delete()
                    db.commit()
            _state["last_synced_at"] = _now().isoformat()
            _state["last_error"] = None
        except ReplayStopped as exc:
            _state["last_error"] = str(exc)
        except Exception as exc:  # keep the worker alive; report on the status endpoint
            log.exception("Sync failed")
            _state["last_error"] = f"{type(exc).__name__}: {exc}"


def _worker() -> None:
    stop = threading.Event()
    sync_now()  # first run right away: checks Supabase's schema, then syncs
    while not stop.wait(WORKER_INTERVAL_SECONDS):
        sync_now()


def start_sync() -> None:
    """Prepare the local mirror and start the background sync thread."""
    SyncBase.metadata.create_all(bind=local_engine)
    with LocalSession() as db:
        # A restart while an entry was being sent: it may or may not have reached Supabase.
        db.query(SyncOutbox).filter(SyncOutbox.status == "sending").update(
            {
                SyncOutbox.status: "failed",
                SyncOutbox.error: "Sync was interrupted while sending this entry. Check whether it already "
                "appears in your records: discard it if it does, retry if it does not.",
            }
        )
        db.commit()
    if primary_engine is None:
        return
    threading.Thread(target=_worker, name="finext-sync", daemon=True).start()


def sync_status(user_id) -> dict:
    with LocalSession() as db:
        ops = (
            db.query(SyncOutbox)
            .filter(SyncOutbox.user_id == str(user_id), SyncOutbox.status != "done")
            .order_by(SyncOutbox.id)
            .all()
        )
    configured = primary_engine is not None
    return {
        "mode": "local_only" if not configured else "online" if primary_available() else "offline",
        "pending": sum(op.status in ("pending", "sending") for op in ops),
        "failed": [
            {
                "id": op.id,
                "created_at": op.created_at,
                "method": op.method,
                "path": op.path,
                "summary": _summarize(op),
                "error": op.error,
            }
            for op in ops
            if op.status == "failed"
        ],
        **_state,
    }


def _summarize(op) -> str:
    label = re.sub(r"^/business/[0-9a-fA-F-]{36}/?", "", op.path) or "business"
    detail = ""
    if (op.content_type or "").startswith("application/json") and op.body:
        try:
            payload = json.loads(op.body)
            if isinstance(payload, dict):
                parts = [str(payload[k]) for k in ("transaction_type", "transaction_date", "amount") if payload.get(k)]
                detail = " · ".join(parts)
        except ValueError:
            pass
    return f"{op.method} {label}" + (f" ({detail})" if detail else "")


def retry_failed(user_id) -> None:
    with LocalSession() as db:
        db.query(SyncOutbox).filter(
            SyncOutbox.user_id == str(user_id), SyncOutbox.status == "failed"
        ).update({SyncOutbox.status: "pending", SyncOutbox.error: None})
        db.commit()
    sync_now()


def discard_failed(user_id, op_id: int) -> bool:
    with LocalSession() as db:
        op = db.get(SyncOutbox, op_id)
        if op is None or op.user_id != str(user_id) or op.status != "failed":
            return False
        db.delete(op)
        db.commit()
    sync_now()
    return True
