from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from app.dependencies import get_current_user
from app.models.auth import User
from app.services import sync

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/status")
def get_sync_status(current_user: User = Depends(get_current_user)):
    """Which database is in use, and this user's offline entries still waiting for Supabase."""
    return sync.sync_status(current_user.id)


@router.post("/retry")
async def retry_sync(current_user: User = Depends(get_current_user)):
    await run_in_threadpool(sync.retry_failed, current_user.id)
    return sync.sync_status(current_user.id)


@router.post("/outbox/{op_id}/discard")
async def discard_offline_entry(op_id: int, current_user: User = Depends(get_current_user)):
    """Drop an offline entry Supabase rejected; it is removed from this computer at the next refresh."""
    if not await run_in_threadpool(sync.discard_failed, current_user.id, op_id):
        raise HTTPException(status_code=404, detail="No rejected offline entry with that id.")
    return sync.sync_status(current_user.id)
