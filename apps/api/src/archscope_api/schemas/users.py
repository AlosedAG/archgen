"""User administration (the Users page): everyone, in every workspace."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from .base import ApiModel

Role = Literal["owner", "admin", "member"]


class WorkspaceSummary(ApiModel):
    id: str
    name: str
    members: int


class UserMembership(ApiModel):
    workspace_id: str
    workspace_name: str
    role: Role


class ManagedUser(ApiModel):
    id: str
    email: str
    name: str
    is_active: bool
    has_password: bool = Field(description="False: signs in with Google only.")
    created_at: datetime
    last_login_at: datetime | None = None
    memberships: list[UserMembership]


class UserCreate(ApiModel):
    email: str = Field(min_length=3, max_length=320)
    name: str = Field("", max_length=200)
    role: Role = "member"
    workspace_id: str | None = Field(None, description="An existing workspace…")
    new_workspace: str = Field("", max_length=200, description="…or the name of a new one.")
    google_only: bool = Field(False, description="No password: they sign in with Google.")


class UserCreated(ApiModel):
    user: ManagedUser
    temporary_password: str | None = Field(None, description="Shown once: pass it on; they change it on their Account page.")


class UserUpdate(ApiModel):
    name: str | None = Field(None, max_length=200)
    is_active: bool | None = None


class MembershipSet(ApiModel):
    role: Role


class PasswordReset(ApiModel):
    temporary_password: str
