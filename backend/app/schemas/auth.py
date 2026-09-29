import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.business import BusinessCreate, BusinessOut


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    business: BusinessCreate


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr

    model_config = ConfigDict(from_attributes=True)


class AuthContextOut(BaseModel):
    user: UserOut
    business: BusinessOut
    has_opening_position: bool


class AuthResponse(AuthContextOut):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
