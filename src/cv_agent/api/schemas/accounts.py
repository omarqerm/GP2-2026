from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator

from cv_agent.api.schemas.common import ORMModel
from cv_agent.security import PASSWORD_MIN, PASSWORD_RULE, check_password_rules

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SignupRole = Literal["job_seeker", "hr_manager", "integrator"]
AnyRole = Literal["job_seeker", "hr_manager", "integrator", "admin"]


NewPassword = Annotated[
    str,
    Field(min_length=PASSWORD_MIN, max_length=128, description=PASSWORD_RULE),
    AfterValidator(check_password_rules),
]


def _email(value: str) -> str:
    value = value.strip().lower()
    if not _EMAIL.match(value):
        raise ValueError("not a valid email address")
    return value


class RegisterIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254)
    password: NewPassword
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
    code: str | None = Field(
        default=None,
        max_length=32,
        description="Two-factor code from the phone, or a backup code. Only for accounts that "
        "turned it on; without it the answer is 401 with code two_factor_required",
    )

    _check_email = field_validator("email")(_email)


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    role: str
    company_name: str | None
    is_active: bool
    two_factor_enabled: bool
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


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: NewPassword


class PasswordConfirmIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class TwoFactorSetupOut(BaseModel):
    secret: str = Field(description="Setup key, for typing into the app by hand")
    uri: str = Field(description="The same key as a link; show it as a QR code")


class TwoFactorCodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=32)


class BackupCodesOut(BaseModel):
    backup_codes: list[str] = Field(description="Shown only once; each code works one time")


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
    password: NewPassword | None = None
    two_factor_enabled: Literal[False] | None = Field(
        default=None, description="false turns two-factor off for a user who lost their phone"
    )
