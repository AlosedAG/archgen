"""User administration across every workspace, for the people listed in
ARCHSCOPE_USER_ADMINS: see everyone, add a user (with a temporary password
to pass on), change their role or workspaces, reset a password, and turn an
account off or on. The admin CLI does the same from a terminal."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..persistence.models import ROLE_OWNER, ROLES, AuthSession, Membership, User, Workspace
from ..persistence.security import hash_password
from . import auth
from .auth import Principal
from .errors import Conflict, Forbidden, InvalidInput, NotFound


def require_user_admin(principal: Principal, admins: set[str]) -> None:
    if principal.email.lower() not in admins:
        raise Forbidden("Only the app's user administrators can manage users.")


def temporary_password() -> str:
    """Easy to read out or paste, and long enough for the password rules."""
    return f"Hub-{secrets.token_urlsafe(12)}"


@dataclass(frozen=True)
class WorkspaceRow:
    id: str
    name: str
    members: int


def list_workspaces(db: Session) -> list[WorkspaceRow]:
    counts = dict(db.execute(select(Membership.workspace_id, func.count()).group_by(Membership.workspace_id)).all())
    return [WorkspaceRow(w.id, w.name, int(counts.get(w.id, 0))) for w in db.scalars(select(Workspace).order_by(Workspace.name))]


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at)))


def _user(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("No such user.")
    return user


def _workspace(db: Session, workspace_id: str | None, new_name: str) -> Workspace:
    if workspace_id:
        workspace = db.get(Workspace, workspace_id)
        if workspace is None:
            raise NotFound("No such workspace.")
        return workspace
    name = new_name.strip()
    if not name:
        raise InvalidInput("Choose a workspace or name a new one.")
    if db.scalar(select(Workspace).where(func.lower(Workspace.name) == name.lower())) is not None:
        raise Conflict(f"A workspace called “{name}” already exists: choose it from the list.")
    workspace = Workspace(name=name)
    db.add(workspace)
    db.flush()
    return workspace


def _role(role: str) -> str:
    if role not in ROLES:
        raise InvalidInput(f"Role must be one of {', '.join(ROLES)}.")
    return role


def add_user(
    db: Session, *, email: str, name: str, role: str, workspace_id: str | None, new_workspace: str, google_only: bool
) -> tuple[User, str | None]:
    """Create the user in a workspace. Returns them and their temporary
    password (None for Google sign-in only)."""
    email = email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise InvalidInput("Enter a valid email address.")
    workspace = _workspace(db, workspace_id, new_workspace)
    password = None if google_only else temporary_password()
    user = auth.create_user(db, email=email, name=name, password=password, workspace_id=workspace.id, role=_role(role))
    return user, password


def update_user(db: Session, principal: Principal, user_id: str, *, name: str | None, is_active: bool | None) -> User:
    user = _user(db, user_id)
    if name is not None:
        user.name = name.strip()
    if is_active is not None and is_active != user.is_active:
        if user.id == principal.user_id and not is_active:
            raise Conflict("You can't turn off your own account.")
        user.is_active = is_active
        if not is_active:
            # Off means off now: every browser they're signed in on is signed out.
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.flush()
    return user


def _owners_left(db: Session, workspace_id: str, without_user: str) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.workspace_id == workspace_id, Membership.role == ROLE_OWNER, Membership.user_id != without_user)
        )
        or 0
    )


def set_membership(db: Session, principal: Principal, user_id: str, workspace_id: str, role: str) -> User:
    """Add the user to a workspace, or change their role in it."""
    user = _user(db, user_id)
    workspace = _workspace(db, workspace_id, "")
    role = _role(role)
    membership = db.get(Membership, (user.id, workspace.id))
    if membership is None:
        db.add(Membership(user_id=user.id, workspace_id=workspace.id, role=role))
    else:
        if membership.role == ROLE_OWNER and role != ROLE_OWNER and not _owners_left(db, workspace.id, user.id):
            raise Conflict(f"{workspace.name} needs at least one owner: make someone else owner first.")
        if (
            user.id == principal.user_id
            and workspace.id == principal.workspace_id
            and role != membership.role
            and role != ROLE_OWNER
        ):
            raise Conflict("You can't lower your own role in the workspace you're signed in to.")
        membership.role = role
    db.flush()
    db.refresh(user)
    return user


def remove_membership(db: Session, principal: Principal, user_id: str, workspace_id: str) -> User:
    user = _user(db, user_id)
    membership = db.get(Membership, (user.id, workspace_id))
    if membership is None:
        raise NotFound("They're not in that workspace.")
    if user.id == principal.user_id and workspace_id == principal.workspace_id:
        raise Conflict("You can't remove yourself from the workspace you're signed in to.")
    if len(user.memberships) == 1:
        raise Conflict("That's their only workspace: turn the account off instead.")
    if membership.role == ROLE_OWNER and not _owners_left(db, workspace_id, user.id):
        raise Conflict("That workspace needs at least one owner: make someone else owner first.")
    db.delete(membership)
    # Sessions opened in that workspace end with it.
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.workspace_id == workspace_id))
    db.flush()
    db.refresh(user)
    return user


def reset_password(db: Session, principal: Principal, user_id: str) -> str:
    """A new temporary password; signs them out everywhere."""
    user = _user(db, user_id)
    if user.id == principal.user_id:
        raise Conflict("Change your own password on your Account page.")
    password = temporary_password()
    user.password_hash = hash_password(password)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    auth.clear_failed_sign_ins(user.email)
    db.flush()
    return password
