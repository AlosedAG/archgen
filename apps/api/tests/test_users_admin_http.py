"""The Users page API: only ARCHSCOPE_USER_ADMINS get in; add users with a
temporary password, change roles and workspaces, reset passwords, turn
accounts off; and the guards against locking a workspace or yourself out."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from archscope_api.services.auth import Principal
from archscope_api.settings import Settings, get_settings


@pytest.fixture
def admins(app: FastAPI, settings: Settings, principal: Principal) -> Settings:
    allowed = settings.model_copy(update={"user_admins": f" {principal.email.upper()} , other@x.com"})
    app.dependency_overrides[get_settings] = lambda: allowed
    return allowed


async def test_only_listed_emails_get_in(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/users")).status_code == 403
    assert (await client.get("/api/v1/auth/me")).json()["can_manage_users"] is False


async def test_me_says_who_can_manage_users(client: AsyncClient, admins: Settings) -> None:
    assert (await client.get("/api/v1/auth/me")).json()["can_manage_users"] is True


async def test_add_a_user_and_sign_in_with_the_temporary_password(
    client: AsyncClient, anon_client: AsyncClient, admins: Settings, principal: Principal
) -> None:
    created = await client.post(
        "/api/v1/users", json={"email": " Ben@SonaMation.com ", "name": "Ben", "workspace_id": principal.workspace_id}
    )
    assert created.status_code == 201
    body = created.json()
    assert body["user"]["email"] == "ben@sonamation.com"
    assert body["user"]["memberships"] == [
        {"workspace_id": principal.workspace_id, "workspace_name": "SonaMation", "role": "member"}
    ]
    signed_in = await anon_client.post(
        "/api/v1/auth/sign-in", json={"email": "ben@sonamation.com", "password": body["temporary_password"]}
    )
    assert signed_in.status_code == 200
    duplicate = await client.post("/api/v1/users", json={"email": "ben@sonamation.com", "workspace_id": principal.workspace_id})
    assert duplicate.status_code == 409


async def test_new_workspace_and_google_only(client: AsyncClient, admins: Settings) -> None:
    created = (
        await client.post(
            "/api/v1/users", json={"email": "cy@client.com", "role": "owner", "new_workspace": "Client Co", "google_only": True}
        )
    ).json()
    assert created["temporary_password"] is None
    assert created["user"]["has_password"] is False
    names = {w["name"]: w["members"] for w in (await client.get("/api/v1/users/workspaces")).json()}
    assert names == {"SonaMation": 1, "Client Co": 1}
    again = await client.post("/api/v1/users", json={"email": "dee@client.com", "new_workspace": "client co"})
    assert again.status_code == 409


async def test_roles_workspaces_and_the_last_owner(client: AsyncClient, admins: Settings, principal: Principal) -> None:
    cy = (
        await client.post("/api/v1/users", json={"email": "cy@client.com", "role": "owner", "new_workspace": "Client Co"})
    ).json()
    uid, client_ws = cy["user"]["id"], cy["user"]["memberships"][0]["workspace_id"]
    demote = await client.put(f"/api/v1/users/{uid}/workspaces/{client_ws}", json={"role": "member"})
    assert demote.status_code == 409  # Client Co would have no owner
    added = await client.put(f"/api/v1/users/{uid}/workspaces/{principal.workspace_id}", json={"role": "admin"})
    assert {m["workspace_name"]: m["role"] for m in added.json()["memberships"]} == {"Client Co": "owner", "SonaMation": "admin"}
    removed = await client.delete(f"/api/v1/users/{uid}/workspaces/{principal.workspace_id}")
    assert [m["workspace_name"] for m in removed.json()["memberships"]] == ["Client Co"]
    only = await client.delete(f"/api/v1/users/{uid}/workspaces/{client_ws}")
    assert only.status_code == 409  # their only workspace


async def test_you_cannot_lock_yourself_out(client: AsyncClient, admins: Settings, principal: Principal) -> None:
    me = principal.user_id
    assert (await client.patch(f"/api/v1/users/{me}", json={"is_active": False})).status_code == 409
    assert (
        await client.put(f"/api/v1/users/{me}/workspaces/{principal.workspace_id}", json={"role": "member"})
    ).status_code == 409
    assert (await client.post(f"/api/v1/users/{me}/reset-password")).status_code == 409


async def test_turn_off_and_reset_password(
    client: AsyncClient, anon_client: AsyncClient, admins: Settings, principal: Principal
) -> None:
    ben = (await client.post("/api/v1/users", json={"email": "ben@x.com", "workspace_id": principal.workspace_id})).json()
    uid = ben["user"]["id"]
    new = (await client.post(f"/api/v1/users/{uid}/reset-password")).json()["temporary_password"]
    assert new != ben["temporary_password"]
    old = await anon_client.post("/api/v1/auth/sign-in", json={"email": "ben@x.com", "password": ben["temporary_password"]})
    assert old.status_code == 401
    off = await client.patch(f"/api/v1/users/{uid}", json={"is_active": False, "name": "Ben R."})
    assert off.json()["is_active"] is False
    assert off.json()["name"] == "Ben R."
    refused = await anon_client.post("/api/v1/auth/sign-in", json={"email": "ben@x.com", "password": new})
    assert refused.status_code in (401, 403)
