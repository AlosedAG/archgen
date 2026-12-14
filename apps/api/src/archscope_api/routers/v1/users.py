"""The Users page: add and manage users in every workspace. Only for the
emails in ARCHSCOPE_USER_ADMINS; everyone else gets 403."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ...persistence.models import User
from ...schemas.users import (
    ManagedUser,
    MembershipSet,
    PasswordReset,
    UserCreate,
    UserCreated,
    UserMembership,
    UserUpdate,
    WorkspaceSummary,
)
from ...services import user_admin
from ...services.auth import Principal
from ..deps import DbDep, PrincipalDep, SettingsDep


def _user_admin(principal: PrincipalDep, settings: SettingsDep) -> Principal:
    user_admin.require_user_admin(principal, settings.user_admin_emails)
    return principal


AdminDep = Annotated[Principal, Depends(_user_admin)]

router = APIRouter(prefix="/users", tags=["users"])


def _out(user: User) -> ManagedUser:
    return ManagedUser(
        id=user.id,
        email=user.email,
        name=user.name,
        is_active=user.is_active,
        has_password=user.password_hash is not None,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        memberships=[
            UserMembership(workspace_id=m.workspace_id, workspace_name=m.workspace.name, role=m.role)
            for m in sorted(user.memberships, key=lambda m: m.workspace.name.lower())
        ],
    )


@router.get("", response_model=list[ManagedUser], summary="Everyone, in every workspace")
def list_users(_: AdminDep, db: DbDep) -> list[ManagedUser]:
    return [_out(u) for u in user_admin.list_users(db)]


@router.get("/workspaces", response_model=list[WorkspaceSummary], summary="Every workspace, with its member count")
def list_workspaces(_: AdminDep, db: DbDep) -> list[WorkspaceSummary]:
    return [WorkspaceSummary.model_validate(w) for w in user_admin.list_workspaces(db)]


@router.post("", response_model=UserCreated, status_code=201, summary="Add a user (returns a temporary password)")
def add_user(body: UserCreate, _: AdminDep, db: DbDep) -> UserCreated:
    user, password = user_admin.add_user(
        db,
        email=body.email,
        name=body.name,
        role=body.role,
        workspace_id=body.workspace_id,
        new_workspace=body.new_workspace,
        google_only=body.google_only,
    )
    return UserCreated(user=_out(user), temporary_password=password)


@router.patch("/{user_id}", response_model=ManagedUser, summary="Rename, or turn an account off / on")
def update_user(user_id: str, body: UserUpdate, principal: AdminDep, db: DbDep) -> ManagedUser:
    return _out(user_admin.update_user(db, principal, user_id, name=body.name, is_active=body.is_active))


@router.put("/{user_id}/workspaces/{workspace_id}", response_model=ManagedUser, summary="Add to a workspace or change role")
def set_membership(user_id: str, workspace_id: str, body: MembershipSet, principal: AdminDep, db: DbDep) -> ManagedUser:
    return _out(user_admin.set_membership(db, principal, user_id, workspace_id, body.role))


@router.delete("/{user_id}/workspaces/{workspace_id}", response_model=ManagedUser, summary="Remove from a workspace")
def remove_membership(user_id: str, workspace_id: str, principal: AdminDep, db: DbDep) -> ManagedUser:
    return _out(user_admin.remove_membership(db, principal, user_id, workspace_id))


@router.post("/{user_id}/reset-password", response_model=PasswordReset, summary="New temporary password (signs them out)")
def reset_password(user_id: str, principal: AdminDep, db: DbDep) -> PasswordReset:
    return PasswordReset(temporary_password=user_admin.reset_password(db, principal, user_id))
