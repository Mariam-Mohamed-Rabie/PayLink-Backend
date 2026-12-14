"""Pydantic v2 schemas for the Accounts API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


RoleLiteral = Literal["customer", "agent", "support", "admin"]
LevelLiteral = Literal["basic", "verified"]


class RegisterIn(BaseModel):
    # NOTE: deliberately NO role field. Register always creates a customer.
    phone: str = Field(..., examples=["+201234567890"])
    password: str = Field(..., min_length=8)
    full_name: str
    email: EmailStr | None = None


class LoginIn(BaseModel):
    phone: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    phone: str
    full_name: str
    email: str | None
    role: RoleLiteral
    is_active: bool
    # NO password_hash, ever


class CustomerProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: int
    verification_level: LevelLiteral
    verified_at: datetime | None
