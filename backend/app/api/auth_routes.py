from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_session, get_current_user
from app.tables.auth import AuthSession, BusinessMembership, User
from app.tables.business import Business
from app.tables.opening_position import OpeningPosition
from app.schemas.auth import (
    AuthContextOut,
    AuthResponse,
    LoginRequest,
    SignupRequest,
    UserOut,
)
from app.schemas.business import BusinessOut
from app.password_policy import password_problems
from app.security import (
    SESSION_DURATION,
    create_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _auth_context(db: Session, user: User) -> AuthContextOut:
    business = (
        db.query(Business)
        .join(BusinessMembership, BusinessMembership.business_id == Business.id)
        .filter(BusinessMembership.user_id == user.id)
        .first()
    )
    if business is None:
        raise HTTPException(status_code=403, detail="No business is connected to this account.")

    has_opening_position = (
        db.query(OpeningPosition.id)
        .filter(OpeningPosition.business_id == business.id)
        .first()
        is not None
    )
    return AuthContextOut(
        user=UserOut.model_validate(user),
        business=BusinessOut.model_validate(business),
        has_opening_position=has_opening_position,
    )


def _issue_session(db: Session, user: User) -> str:
    token = create_session_token()
    db.add(
        AuthSession(
            token_hash=hash_session_token(token),
            user_id=user.id,
            expires_at=datetime.now(timezone.utc) + SESSION_DURATION,
        )
    )
    return token


def _login_response(db: Session, user: User, token: str) -> AuthResponse:
    context = _auth_context(db, user)
    return AuthResponse(
        access_token=token,
        user=context.user,
        business=context.business,
        has_opening_position=context.has_opening_position,
    )


@router.post("/signup", response_model=AuthResponse, status_code=201)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    problems = password_problems(payload.password, email)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))
    if db.query(User).filter(User.email == email).first() is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(email=email, password_hash=hash_password(payload.password))
    business = Business(**payload.business.model_dump())
    try:
        db.add_all([user, business])
        db.flush()
        db.add(BusinessMembership(user_id=user.id, business_id=business.id))
        token = _issue_session(db, user)
        db.commit()
        db.refresh(user)
        db.refresh(business)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc

    return _login_response(db, user, token)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")

    token = _issue_session(db, user)
    db.commit()
    return _login_response(db, user, token)


@router.get("/me", response_model=AuthContextOut)
def get_account(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _auth_context(db, current_user)


@router.post("/logout", status_code=204)
def logout(
    auth_session: AuthSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    auth_session.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=204)
