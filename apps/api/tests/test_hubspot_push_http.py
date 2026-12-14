"""HubSpot push over HTTP: connection status, writable properties, pushes
(with associations and missing required fields), and the push token kept
separate from the audit's read-only token."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from httpx import AsyncClient

from archscope_api.routers.deps import find_hubspot_writer
from archscope_integrations.hubspot_push import PushInput, PushOutcome, PushReport


class FakeWriter:
    def __init__(self) -> None:
        self.pushed: list[tuple[str, list[PushInput], str | None]] = []
        self.linked: list[tuple[str, str, list[tuple[str, str]]]] = []

    def account(self) -> dict[str, Any]:
        return {"portalId": 123, "accountType": "STANDARD", "timeZone": "US/Eastern", "uiDomain": "app.hubspot.com"}

    def properties(self, object_type: str) -> list[dict[str, Any]]:
        return [
            {"name": "hs_task_subject", "label": "Task Title", "type": "string", "fieldType": "text"},
            {"name": "hs_timestamp", "label": "Due date", "type": "datetime", "fieldType": "date"},
            {
                "name": "hs_task_status",
                "label": "Task Status",
                "type": "enumeration",
                "fieldType": "select",
                "options": [{"label": "Completed", "value": "COMPLETED"}, {"label": "Old", "value": "OLD", "hidden": True}],
            },
            {
                "name": "hs_createdate",
                "label": "Created",
                "type": "datetime",
                "fieldType": "date",
                "modificationMetadata": {"readOnlyValue": True},
            },
            {"name": "score", "label": "Score", "type": "number", "fieldType": "calculation_score"},
        ]

    def owners(self) -> list[dict[str, Any]]:
        return [{"id": "9", "email": "ana@x.com", "firstName": "Ana", "lastName": "Ruiz"}]

    def push(self, object_type: str, inputs: list[PushInput], *, id_property: str | None = None) -> PushReport:
        self.pushed.append((object_type, list(inputs), id_property))
        return PushReport(
            [PushOutcome(i.ref, id=i.id or f"new-{i.ref}", action="updated" if i.id else "created") for i in inputs]
        )

    def associate(self, from_type: str, to_type: str, pairs: list[tuple[str, str]]) -> list[str]:
        self.linked.append((from_type, to_type, list(pairs)))
        return []


def _use(app: FastAPI, writer: FakeWriter | None) -> None:
    app.dependency_overrides[find_hubspot_writer] = lambda: writer


async def test_connection_without_a_push_token(app: FastAPI, client: AsyncClient) -> None:
    _use(app, None)
    body = (await client.get("/api/v1/hubspot/connection")).json()
    assert body["connected"] is False
    assert body["ok"] is False


async def test_connection_reports_the_portal(app: FastAPI, client: AsyncClient) -> None:
    _use(app, FakeWriter())
    body = (await client.get("/api/v1/hubspot/connection")).json()
    assert body["ok"] is True
    assert body["portal_id"] == 123
    assert body["ui_domain"] == "app.hubspot.com"


async def test_properties_leave_out_read_only_computed_and_hidden_options(app: FastAPI, client: AsyncClient) -> None:
    _use(app, FakeWriter())
    props = (await client.get("/api/v1/hubspot/objects/tasks/properties")).json()
    names = [p["name"] for p in props]
    assert "hs_createdate" not in names
    assert "score" not in names
    assert names[0] == "hs_timestamp"  # required to create a task: listed first
    status = next(p for p in props if p["name"] == "hs_task_status")
    assert status["options"] == [{"label": "Completed", "value": "COMPLETED"}]


async def test_push_creates_updates_and_links(app: FastAPI, client: AsyncClient) -> None:
    writer = FakeWriter()
    _use(app, writer)
    response = await client.post(
        "/api/v1/hubspot/objects/tasks/push",
        json={
            "records": [
                {"ref": "t1", "properties": {"hs_task_subject": "Kickoff", "hs_timestamp": "2026-12-01", "hs_task_body": ""}},
                {"ref": "t2", "id": "55", "properties": {"hs_task_subject": "Design"}},
                {"ref": "t3", "properties": {"hs_task_subject": "No due date"}},
            ],
            "associate": [{"object_type": "companies", "id": "77"}],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert [r["action"] for r in body["results"]] == ["created", "updated", "failed"]
    assert "hs_timestamp" in body["results"][2]["error"]
    assert (body["created"], body["updated"], body["failed"]) == (1, 1, 1)
    # Blank values aren't sent (they would clear the property in HubSpot).
    assert "hs_task_body" not in writer.pushed[0][1][0].properties
    assert writer.linked == [("tasks", "companies", [("new-t1", "77"), ("55", "77")])]


async def test_push_needs_the_push_token(app: FastAPI, client: AsyncClient) -> None:
    _use(app, None)
    response = await client.post("/api/v1/hubspot/objects/tasks/push", json={"records": [{"ref": "t1", "properties": {}}]})
    assert response.status_code == 400
    assert response.json()["type"].endswith("/hubspot-push-not-connected")


async def test_object_type_is_validated(app: FastAPI, client: AsyncClient) -> None:
    _use(app, FakeWriter())
    response = await client.get("/api/v1/hubspot/objects/..%2Fsecrets/properties")
    assert response.status_code in (404, 422)


async def test_push_token_is_a_separate_secret(client: AsyncClient) -> None:
    names = {s["name"] for s in (await client.get("/api/v1/workspace/secrets")).json()}
    assert {"hubspot_token", "hubspot_push_token"} <= names
