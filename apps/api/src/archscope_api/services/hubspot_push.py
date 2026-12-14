"""HubSpot push use cases: check the connection, describe what a portal
accepts, and push records into it (through the write-capable
:class:`HubSpotWriter`, never the audit's read-only client)."""

from __future__ import annotations

from typing import Any

from archscope_domain.ports import PortalAPIError, PortalScopeError
from archscope_integrations.hubspot_push import HubSpotWriter, PushInput, PushOutcome, PushReport

# Field types HubSpot computes itself: never written.
_COMPUTED_FIELD_TYPES = {"calculation_equation", "calculation_rollup", "calculation_score", "calculation_read_time"}

# What HubSpot requires to create a record, by object (the API rejects a
# record without them). Surfaced so the mapper can insist on them.
REQUIRED_ON_CREATE: dict[str, set[str]] = {
    "tasks": {"hs_timestamp"},
    "meetings": {"hs_timestamp"},
    "notes": {"hs_timestamp"},
    "calls": {"hs_timestamp"},
    "deals": {"dealname"},
    "tickets": {"subject", "hs_pipeline", "hs_pipeline_stage"},
}


def _text(value: Any) -> str | None:
    return str(value).strip() or None if value is not None else None


def connection(writer: HubSpotWriter | None) -> dict[str, Any]:
    """Which portal the push token reaches (or why it doesn't)."""
    if writer is None:
        return {"ok": False}
    try:
        info = writer.account()
    except (PortalScopeError, PortalAPIError) as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "portal_id": info.get("portalId"),
        "account_type": str(info.get("accountType") or ""),
        "time_zone": str(info.get("timeZone") or ""),
        "currency": str(info.get("companyCurrency") or ""),
        "ui_domain": str(info.get("uiDomain") or ""),
    }


def writable_properties(writer: HubSpotWriter, object_type: str) -> list[dict[str, Any]]:
    """The object's properties a push can set: not read-only, computed or hidden."""
    required = REQUIRED_ON_CREATE.get(object_type, set())
    out = []
    for p in writer.properties(object_type):
        meta = p.get("modificationMetadata") or {}
        if meta.get("readOnlyValue") or p.get("calculated") or p.get("hidden") or p.get("fieldType") in _COMPUTED_FIELD_TYPES:
            continue
        out.append(
            {
                "name": str(p.get("name", "")),
                "label": str(p.get("label") or p.get("name", "")),
                "type": str(p.get("type", "")),
                "field_type": str(p.get("fieldType", "")),
                "group": str(p.get("groupName", "")),
                "description": str(p.get("description", ""))[:300],
                "options": [
                    {"label": str(o.get("label", "")), "value": str(o.get("value", ""))}
                    for o in p.get("options") or []
                    if isinstance(o, dict) and not o.get("hidden")
                ],
                "unique": bool(p.get("hasUniqueValue")) or (object_type == "contacts" and p.get("name") == "email"),
                "required_on_create": p.get("name") in required,
            }
        )
    return sorted(out, key=lambda p: (not p["required_on_create"], p["label"].lower()))


def owners(writer: HubSpotWriter) -> list[dict[str, str]]:
    result = []
    for o in writer.owners():
        name = " ".join(x for x in (o.get("firstName"), o.get("lastName")) if x)
        result.append({"id": str(o.get("id", "")), "email": str(o.get("email") or ""), "name": name})
    return result


def push(
    writer: HubSpotWriter,
    object_type: str,
    records: list[dict[str, Any]],
    *,
    id_property: str | None,
    associate: list[dict[str, str]],
) -> tuple[PushReport, list[str]]:
    """Write ``records``, then link every record written to each ``associate`` target."""
    # Empty values are left out: HubSpot would clear the property on update.
    inputs = [
        PushInput(
            ref=r["ref"],
            id=r.get("id") or None,
            id_value=_text(r["properties"].get(id_property)) if id_property else None,
            properties={k: v for k, v in r["properties"].items() if v is not None and str(v).strip() != ""},
        )
        for r in records
    ]
    missing = REQUIRED_ON_CREATE.get(object_type, set())
    report = PushReport()
    ready = []
    for i in inputs:
        absent = sorted(m for m in missing if m not in i.properties) if not i.id and not id_property else []
        if absent:
            report.outcomes.append(
                PushOutcome(i.ref, action="failed", error=f"HubSpot needs {', '.join(absent)} to create this record.")
            )
        else:
            ready.append(i)
    if ready:
        report.outcomes += writer.push(object_type, ready, id_property=id_property).outcomes
    problems: list[str] = []
    written = [o.id for o in report.outcomes if o.id and o.action != "failed"]
    for target in associate:
        if written:
            problems += writer.associate(object_type, target["object_type"], [(rid, target["id"]) for rid in written])
    order = {r["ref"]: n for n, r in enumerate(records)}
    report.outcomes.sort(key=lambda o: order.get(o.ref, 0))
    return report, problems
