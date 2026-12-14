"""HubSpot writer: pushes records the user chose (tasks, meetings, the
client's company and deal, a cleaned import file) into a HubSpot portal.

Kept apart from :mod:`archscope_integrations.hubspot` on purpose. That
client is the audit's read-only adapter and must stay unable to write;
this one is only ever built from the workspace's separate *push* token,
and only the HubSpot page and Data Migration use it.

Writes go through HubSpot's CRM v3 batch endpoints (create, update,
upsert: up to 100 records a call) and the v4 default-association endpoint.
A batch HubSpot rejects as a whole (one bad value fails every record in a
create batch) is retried one record at a time, so a single bad row doesn't
stop the rest. Rate limits (429) are retried with backoff; 401/403 raise
``PortalScopeError``; other failures ``PortalAPIError``.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

import requests

from archscope_domain.ports import PortalAPIError, PortalScopeError

BASE_URL = "https://api.hubapi.com"
BATCH_SIZE = 100
MAX_RETRIES = 5
DEFAULT_BACKOFF_SECONDS = 2.0

JSON = dict[str, Any]


@dataclass(frozen=True)
class PushInput:
    """One record to write. ``ref`` is the caller's id for it (echoed back);
    ``id`` is the HubSpot record to update, or ``id_value`` the value of the
    unique property to upsert on."""

    ref: str
    properties: dict[str, str]
    id: str | None = None
    id_value: str | None = None


@dataclass
class PushOutcome:
    ref: str
    id: str | None = None
    action: str = ""  # "created" | "updated" | "failed"
    error: str = ""


@dataclass
class PushReport:
    outcomes: list[PushOutcome] = field(default_factory=list)

    def by_ref(self) -> dict[str, PushOutcome]:
        return {o.ref: o for o in self.outcomes}


def chunks(items: Sequence[Any], size: int = BATCH_SIZE) -> Iterable[Sequence[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _error_message(payload: Any, fallback: str) -> str:
    """HubSpot's own explanation, made readable ("Property values were not valid: …")."""
    if not isinstance(payload, dict):
        return fallback
    message = str(payload.get("message") or fallback)
    details = []
    for err in payload.get("errors") or []:
        if isinstance(err, dict) and err.get("message"):
            details.append(str(err["message"]))
    if details and all(d not in message for d in details):
        message = f"{message} {' '.join(details)}"
    return message[:600]


class HubSpotWriter:
    """Reads what a push needs (account, properties, owners) and writes records."""

    def __init__(self, token: str, session: requests.Session | None = None):
        if not token:
            raise ValueError("A HubSpot private app access token is required.")
        self.token = token
        self._session = session or requests.Session()

    # ---- transport --------------------------------------------------------

    def _request(self, method: str, path: str, *, params: JSON | None = None, body: Any = None) -> tuple[int, Any]:
        """(status, parsed JSON) for any 2xx or 4xx-with-a-body answer HubSpot
        gives about the records; raises for auth, rate-limit exhaustion and 5xx."""
        url = f"{BASE_URL}{path}"
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
        attempt = 0
        while True:
            try:
                response = self._session.request(method, url, headers=headers, params=params, json=body, timeout=60)
            except requests.RequestException as exc:
                raise PortalAPIError(f"Couldn't reach HubSpot: {exc}") from exc
            # Rate limits are retried up to MAX_RETRIES times; a HubSpot outage (5xx) twice.
            if response.status_code == 429 or (response.status_code >= 500 and attempt < 2):
                attempt += 1
                if attempt > MAX_RETRIES:
                    raise PortalAPIError(f"HubSpot is rate limiting; gave up after {MAX_RETRIES} retries.")
                retry_after = response.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after else DEFAULT_BACKOFF_SECONDS * (2 ** (attempt - 1)))
                continue
            try:
                payload = response.json() if response.content else {}
            except ValueError:
                payload = {"message": response.text[:300]}
            if response.status_code in (401, 403):
                raise PortalScopeError(
                    _error_message(
                        payload,
                        f"HubSpot refused this (HTTP {response.status_code}): the push token is invalid or is missing a scope.",
                    )
                )
            if response.status_code >= 500:
                raise PortalAPIError(_error_message(payload, f"HubSpot error (HTTP {response.status_code})."))
            return response.status_code, payload

    def _get(self, path: str, params: JSON | None = None) -> JSON:
        status, payload = self._request("GET", path, params=params)
        if status >= 400:
            raise PortalAPIError(_error_message(payload, f"HubSpot error (HTTP {status}) calling {path}."))
        return payload if isinstance(payload, dict) else {}

    # ---- reads a push needs ---------------------------------------------------

    def account(self) -> JSON:
        """Portal id, account type, time zone, currency and UI domain."""
        return self._get("/account-info/v3/details")

    def properties(self, object_type: str) -> list[JSON]:
        data = self._get(f"/crm/v3/properties/{object_type}")
        return [p for p in data.get("results", []) if isinstance(p, dict)]

    def owners(self) -> list[JSON]:
        owners: list[JSON] = []
        after: str | None = None
        while True:
            params: JSON = {"limit": 100, "archived": "false"}
            if after:
                params["after"] = after
            data = self._get("/crm/v3/owners", params)
            owners.extend(o for o in data.get("results", []) if isinstance(o, dict))
            after = ((data.get("paging") or {}).get("next") or {}).get("after")
            if not after:
                return owners

    # ---- writes -----------------------------------------------------------------

    def push(self, object_type: str, inputs: Sequence[PushInput], *, id_property: str | None = None) -> PushReport:
        """Create, update or upsert ``inputs``. With ``id_property`` every input
        is upserted on that unique property (e.g. a contact's email); otherwise
        inputs with an ``id`` are updated and the rest created."""
        report = PushReport()
        if id_property:
            upserts = [i for i in inputs if i.id_value]
            report.outcomes += [
                PushOutcome(i.ref, action="failed", error=f"No {id_property} to match on.") for i in inputs if not i.id_value
            ]
            for batch in chunks(upserts):
                report.outcomes += self._write(object_type, "upsert", batch, id_property)
            return report
        for batch in chunks([i for i in inputs if i.id]):
            report.outcomes += self._write(object_type, "update", batch)
        for batch in chunks([i for i in inputs if not i.id]):
            report.outcomes += self._write(object_type, "create", batch)
        return report

    def _body(self, mode: str, batch: Sequence[PushInput], id_property: str | None) -> JSON:
        if mode == "create":
            return {"inputs": [{"properties": i.properties, "objectWriteTraceId": i.ref} for i in batch]}
        if mode == "update":
            return {"inputs": [{"id": i.id, "properties": i.properties, "objectWriteTraceId": i.ref} for i in batch]}
        return {
            "inputs": [
                {"id": i.id_value, "idProperty": id_property, "properties": i.properties, "objectWriteTraceId": i.ref}
                for i in batch
            ]
        }

    def _write(
        self, object_type: str, mode: str, batch: Sequence[PushInput], id_property: str | None = None
    ) -> list[PushOutcome]:
        status, payload = self._request(
            "POST", f"/crm/v3/objects/{object_type}/batch/{mode}", body=self._body(mode, batch, id_property)
        )
        if status >= 400:
            if len(batch) > 1:
                # One bad record fails the whole batch: isolate it.
                return [o for single in batch for o in self._write(object_type, mode, [single], id_property)]
            return [
                PushOutcome(batch[0].ref, action="failed", error=_error_message(payload, f"HubSpot refused it (HTTP {status})."))
            ]
        return self._outcomes(mode, batch, payload)

    @staticmethod
    def _outcomes(mode: str, batch: Sequence[PushInput], payload: Any) -> list[PushOutcome]:
        """Match HubSpot's results (in no guaranteed order) back to the inputs."""
        payload = payload if isinstance(payload, dict) else {}
        results = [r for r in payload.get("results", []) if isinstance(r, dict)]
        by_ref: dict[str, PushOutcome] = {}
        by_id = {i.id: i.ref for i in batch if i.id}
        by_value = {(i.id_value or "").lower(): i.ref for i in batch if i.id_value}
        unmatched: list[JSON] = []
        for r in results:
            ref = r.get("objectWriteTraceId") or by_id.get(str(r.get("id")))
            if not ref and mode == "upsert":
                ref = next(
                    (by_value[str(v).lower()] for v in (r.get("properties") or {}).values() if str(v).lower() in by_value), None
                )
            if ref:
                action = "updated" if mode == "update" or (mode == "upsert" and not r.get("new", False)) else "created"
                by_ref[ref] = PushOutcome(ref, id=str(r.get("id")), action=action)
            else:
                unmatched.append(r)
        # No trace ids echoed and nothing else to go on: fall back to order.
        pending = [i for i in batch if i.ref not in by_ref]
        if unmatched and len(unmatched) == len(pending):
            for i, r in zip(pending, unmatched, strict=True):
                by_ref[i.ref] = PushOutcome(i.ref, id=str(r.get("id")), action="updated" if mode == "update" else "created")
        for err in payload.get("errors") or []:
            if not isinstance(err, dict):
                continue
            refs = ((err.get("context") or {}).get("objectWriteTraceId")) or []
            ids = ((err.get("context") or {}).get("ids")) or []
            targets = [str(r) for r in refs] + [by_id[str(x)] for x in ids if str(x) in by_id]
            for ref in targets:
                by_ref[ref] = PushOutcome(ref, action="failed", error=_error_message(err, "HubSpot refused this record."))
        return [
            by_ref.get(i.ref) or PushOutcome(i.ref, action="failed", error="HubSpot didn't confirm this record.") for i in batch
        ]

    def associate(self, from_type: str, to_type: str, pairs: Sequence[tuple[str, str]]) -> list[str]:
        """Link records with HubSpot's default association label. Returns
        problems (empty when every link was made)."""
        problems: list[str] = []
        for batch in chunks(list(pairs)):
            body = {"inputs": [{"from": {"id": a}, "to": {"id": b}} for a, b in batch]}
            status, payload = self._request(
                "POST", f"/crm/v4/associations/{from_type}/{to_type}/batch/associate/default", body=body
            )
            if status >= 400:
                problems.append(_error_message(payload, f"Couldn't link {from_type} to {to_type} (HTTP {status})."))
            else:
                for err in (payload or {}).get("errors") or []:
                    if isinstance(err, dict):
                        problems.append(_error_message(err, f"Couldn't link some {from_type} to {to_type}."))
        return problems
