from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from cv_agent.api.schemas.common import ORMModel

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SignupRole = Literal["job_seeker", "hr_manager", "integrator"]
AnyRole = Literal["job_seeker", "hr_manager", "integrator", "admin"]


def _email(value: str) -> str:
    value = value.strip().lower()
    if not _EMAIL.match(value):
        raise ValueError("not a valid email address")
    return value


class RegisterIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    role: SignupRole = "job_seeker"
    company_name: str | None = Field(default=None, max_length=160)
    remember: bool = False

    _check_email = field_validator("email")(_email)

    @field_validator("first_name", "last_name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False

    _check_email = field_validator("email")(_email)


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    role: str
    company_name: str | None
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    role: str
    expires_in: int = Field(description="Seconds of inactivity before the session ends")
    user: UserOut


class MeOut(BaseModel):
    user: UserOut | None
    role: str
    auth: str = Field(description="session, api_key or static_key")
    sections: list[str] = Field(description="Sections this account can run, in display order")
    default_sections: list[str] = Field(description="Sections ticked by default")


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ApiKeyOut(ORMModel):
    id: uuid.UUID
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None


class ApiKeyCreated(ApiKeyOut):
    key: str = Field(description="Shown only once; store it safely")


class UserUpdateIn(BaseModel):
    is_active: bool | None = None
    role: AnyRole | None = None
    password: str | None = Field(
        default=None, min_length=8, max_length=128, description="Set a new password"
    )
