from datetime import datetime, timezone
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db, replay_user_id
from app.tables.auth import AuthSession, BusinessMembership, User
from app.tables.business import Business
from app.tables.opening_position import OpeningPosition
from app.security import hash_session_token


_bearer = HTTPBearer(auto_error=False)


def get_current_session(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> AuthSession:
    replay_user = replay_user_id(request)
    if replay_user is not None:
        # Sync worker replaying a request the user made while offline.
        return AuthSession(token_hash="sync-replay", user_id=UUID(replay_user))
    if credentials is None:
        raise HTTPException(status_code=401, detail="Please sign in to continue.", headers={"WWW-Authenticate": "Bearer"})

    session = db.get(AuthSession, hash_session_token(credentials.credentials))
    now = datetime.now(timezone.utc)
    if session is None or session.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Your session has expired. Please sign in again.", headers={"WWW-Authenticate": "Bearer"})
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=401, detail="Your session has expired. Please sign in again.", headers={"WWW-Authenticate": "Bearer"})
    return session


def get_current_user(
    auth_session: AuthSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, auth_session.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_business_access(
    business_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Business:
    business = (
        db.query(Business)
        .join(BusinessMembership, BusinessMembership.business_id == Business.id)
        .filter(
            Business.id == business_id,
            BusinessMembership.user_id == current_user.id,
        )
        .first()
    )
    if business is None:
        raise HTTPException(status_code=404, detail="Business not found.")
    return business


def require_completed_setup(
    business: Business = Depends(require_business_access),
    db: Session = Depends(get_db),
) -> Business:
    opening_position = (
        db.query(OpeningPosition.id)
        .filter(OpeningPosition.business_id == business.id)
        .first()
    )
    if opening_position is None:
        raise HTTPException(
            status_code=409,
            detail="Complete setup by saving the opening balances before using the workspace.",
        )
    return business
