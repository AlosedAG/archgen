"""HubSpot push: connect a write-capable token, look up what the portal
accepts, and push records into it. The audit pages keep using the separate
read-only token (``routers.v1.portal``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path

from ...schemas.hubspot import (
    OBJECT_TYPE_PATTERN,
    HubSpotConnection,
    HubSpotOwner,
    HubSpotProperty,
    PushRequest,
    PushResponse,
    PushResult,
)
from ...services import hubspot_push, workspace_secrets
from ..deps import DbDep, HubSpotLookupDep, HubSpotWriterDep, HubSpotWriterOrNoneDep, PrincipalDep, offload

router = APIRouter(prefix="/hubspot", tags=["hubspot"])

ObjectType = Annotated[
    str, Path(pattern=OBJECT_TYPE_PATTERN, description="contacts, companies, deals, tickets, tasks, meetings…")
]


@router.get("/connection", response_model=HubSpotConnection, summary="Is a push token stored, and which portal does it reach?")
async def get_connection(writer: HubSpotWriterOrNoneDep, principal: PrincipalDep, db: DbDep) -> HubSpotConnection:
    stored = {s.name: s for s in workspace_secrets.list_status(db, principal)}
    push = stored[workspace_secrets.HUBSPOT_PUSH_TOKEN]
    status = await offload(hubspot_push.connection, writer)
    return HubSpotConnection(
        connected=push.configured,
        hint=push.hint,
        read_connected=stored[workspace_secrets.HUBSPOT_TOKEN].configured,
        **status,
    )


@router.get(
    "/objects/{object_type}/properties",
    response_model=list[HubSpotProperty],
    summary="The properties records of this object can be written to",
)
async def list_properties(object_type: ObjectType, hubspot: HubSpotLookupDep) -> list[HubSpotProperty]:
    """Read-only, computed and hidden properties are left out. Uses the push
    token, or the audit's read-only token when no push token is stored."""
    props = await offload(hubspot_push.writable_properties, hubspot, object_type)
    return [HubSpotProperty.model_validate(p) for p in props]


@router.get("/owners", response_model=list[HubSpotOwner], summary="The portal's users records can be assigned to")
async def list_owners(hubspot: HubSpotLookupDep) -> list[HubSpotOwner]:
    return [HubSpotOwner.model_validate(o) for o in await offload(hubspot_push.owners, hubspot)]


@router.post("/objects/{object_type}/push", response_model=PushResponse, summary="Create or update up to 100 records")
async def push_records(object_type: ObjectType, body: PushRequest, writer: HubSpotWriterDep) -> PushResponse:
    """Records with an ``id`` are updated; with ``id_property`` they're matched
    on that unique property; the rest are created. One record HubSpot
    rejects doesn't stop the others: each result says what happened."""
    report, problems = await offload(
        hubspot_push.push,
        writer,
        object_type,
        [r.model_dump() for r in body.records],
        id_property=body.id_property,
        associate=[a.model_dump() for a in body.associate],
    )
    results = [PushResult(ref=o.ref, id=o.id, action=o.action, error=o.error) for o in report.outcomes]
    return PushResponse(
        results=results,
        created=sum(r.action == "created" for r in results),
        updated=sum(r.action == "updated" for r in results),
        failed=sum(r.action == "failed" for r in results),
        association_errors=problems,
    )
