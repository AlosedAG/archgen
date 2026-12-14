"""HubSpot writer: batches, matches results back to inputs, isolates the
record HubSpot rejects, and stays separate from the read-only client.
No network access."""

from __future__ import annotations

from typing import Any

import pytest

from archscope_domain.ports import PortalScopeError
from archscope_integrations import hubspot, hubspot_push
from archscope_integrations.hubspot_push import HubSpotWriter, PushInput


class _Response:
    def __init__(self, status: int, payload: Any = None, headers: dict[str, str] | None = None):
        self.status_code = status
        self._payload = payload
        self.content = b"x" if payload is not None else b""
        self.text = str(payload)
        self.headers = headers or {}

    def json(self) -> Any:
        return self._payload


class _Session:
    """Answers each call with ``respond(method, url, body)``; records the calls."""

    def __init__(self, respond: Any):
        self.respond = respond
        self.calls: list[tuple[str, str, Any]] = []

    def request(self, method: str, url: str, *, json: Any = None, **_: Any) -> _Response:
        self.calls.append((method, url, json))
        return self.respond(method, url, json)


def _created(body: Any, *, echo: bool = True) -> _Response:
    results = [
        {"id": str(1000 + n), **({"objectWriteTraceId": i["objectWriteTraceId"]} if echo else {}), "properties": i["properties"]}
        for n, i in enumerate(body["inputs"])
    ]
    return _Response(201, {"status": "COMPLETE", "results": list(reversed(results))})


def test_the_read_only_client_still_cannot_write() -> None:
    assert not hasattr(hubspot.HubSpotClient, "push")
    assert hubspot_push.HubSpotWriter is not hubspot.HubSpotClient


def test_creates_in_batches_of_100_and_matches_results_by_trace_id() -> None:
    session = _Session(lambda m, u, body: _created(body))
    writer = HubSpotWriter("pat-test", session=session)  # type: ignore[arg-type]
    inputs = [PushInput(ref=f"r{n}", properties={"hs_task_subject": f"Task {n}"}) for n in range(150)]

    report = writer.push("tasks", inputs)

    assert [len(c[2]["inputs"]) for c in session.calls] == [100, 50]
    assert session.calls[0][1].endswith("/crm/v3/objects/tasks/batch/create")
    by_ref = report.by_ref()
    assert by_ref["r0"].action == "created"
    assert by_ref["r0"].id == "1000"
    assert by_ref["r149"].id == "1049"


def test_inputs_with_an_id_are_updated() -> None:
    session = _Session(lambda m, u, body: _Response(200, {"results": [{"id": i["id"]} for i in body["inputs"]]}))
    writer = HubSpotWriter("pat-test", session=session)  # type: ignore[arg-type]

    report = writer.push("companies", [PushInput(ref="client", id="77", properties={"name": "Acme"})])

    assert session.calls[0][1].endswith("/batch/update")
    assert report.outcomes[0].action == "updated"
    assert report.outcomes[0].id == "77"


def test_one_bad_record_does_not_fail_the_rest() -> None:
    def respond(method: str, url: str, body: Any) -> _Response:
        if any(i["properties"].get("amount") == "lots" for i in body["inputs"]):
            return _Response(
                400, {"message": "Property values were not valid", "errors": [{"message": "'lots' is not a number"}]}
            )
        return _created(body)

    writer = HubSpotWriter("pat-test", session=_Session(respond))  # type: ignore[arg-type]
    inputs = [
        PushInput(ref="a", properties={"dealname": "A", "amount": "10"}),
        PushInput(ref="b", properties={"dealname": "B", "amount": "lots"}),
        PushInput(ref="c", properties={"dealname": "C", "amount": "30"}),
    ]

    by_ref = writer.push("deals", inputs).by_ref()

    assert by_ref["a"].action == by_ref["c"].action == "created"
    assert by_ref["b"].action == "failed"
    assert "not a number" in by_ref["b"].error


def test_upsert_matches_on_the_unique_property() -> None:
    def respond(method: str, url: str, body: Any) -> _Response:
        assert body["inputs"][0]["idProperty"] == "email"
        return _Response(200, {"results": [{"id": "5", "new": False, "properties": {"email": "ana@x.com"}}]})

    writer = HubSpotWriter("pat-test", session=_Session(respond))  # type: ignore[arg-type]
    report = writer.push(
        "contacts",
        [PushInput(ref="row2", id_value="ana@x.com", properties={"email": "ana@x.com"}), PushInput(ref="row3", properties={})],
        id_property="email",
    )

    by_ref = report.by_ref()
    assert by_ref["row2"].action == "updated"
    assert by_ref["row2"].id == "5"
    assert by_ref["row3"].action == "failed"


def test_results_without_trace_ids_fall_back_to_order() -> None:
    writer = HubSpotWriter("pat-test", session=_Session(lambda m, u, body: _created(body, echo=False)))  # type: ignore[arg-type]
    report = writer.push("tasks", [PushInput(ref="only", properties={"hs_task_subject": "x"})])
    assert report.outcomes[0].action == "created"


def test_a_missing_scope_is_a_scope_error() -> None:
    writer = HubSpotWriter("pat-test", session=_Session(lambda m, u, body: _Response(403, {"message": "missing scopes"})))  # type: ignore[arg-type]
    with pytest.raises(PortalScopeError, match="missing scopes"):
        writer.push("tasks", [PushInput(ref="x", properties={"hs_task_subject": "x"})])


def test_associations_use_the_default_label() -> None:
    session = _Session(lambda m, u, body: _Response(200, {"status": "COMPLETE", "results": []}))
    writer = HubSpotWriter("pat-test", session=session)  # type: ignore[arg-type]

    assert writer.associate("tasks", "companies", [("1", "9"), ("2", "9")]) == []
    _method, url, body = session.calls[0]
    assert url.endswith("/crm/v4/associations/tasks/companies/batch/associate/default")
    assert body["inputs"][1] == {"from": {"id": "2"}, "to": {"id": "9"}}
