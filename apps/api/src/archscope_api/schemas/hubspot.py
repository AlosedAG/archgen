"""HubSpot push: connection status, what a portal accepts (properties and
owners), and pushing records into it."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .base import ApiModel

OBJECT_TYPE_PATTERN = r"^[a-z0-9_\-]{1,64}$"


class HubSpotConnection(ApiModel):
    """Whether a push token is stored and, if so, which portal it reaches."""

    connected: bool = Field(description="A push token is stored.")
    hint: str = Field("", description="Last 4 characters of the stored push token.")
    read_connected: bool = Field(False, description="The read-only audit token is stored.")
    ok: bool = Field(False, description="HubSpot accepted the push token just now.")
    portal_id: int | None = None
    account_type: str = ""
    time_zone: str = ""
    currency: str = ""
    ui_domain: str = Field("", description='e.g. "app.hubspot.com" or "app-eu1.hubspot.com", for record links.')
    error: str = ""


class PropertyOption(ApiModel):
    label: str
    value: str


class HubSpotProperty(ApiModel):
    """A property records can be written to."""

    name: str = Field(description="Internal name, used when writing.")
    label: str
    type: str = Field(description="string, number, date, datetime, enumeration, bool, phone_number…")
    field_type: str = Field(description="text, textarea, number, date, select, radio, checkbox, booleancheckbox…")
    group: str = ""
    description: str = ""
    options: list[PropertyOption] = Field(default_factory=list)
    unique: bool = Field(False, description="Values are unique, so records can be matched (upserted) on it.")
    required_on_create: bool = Field(False, description="HubSpot rejects a new record without it.")


class HubSpotOwner(ApiModel):
    id: str
    email: str = ""
    name: str = ""


class PushRecord(ApiModel):
    ref: str = Field(min_length=1, max_length=200, description="Your id for this record; echoed in the result.")
    id: str | None = Field(None, max_length=40, description="HubSpot id of the record to update instead of creating one.")
    properties: dict[str, str] = Field(default_factory=dict)


class AssociateTarget(ApiModel):
    object_type: str = Field(pattern=OBJECT_TYPE_PATTERN)
    id: str = Field(min_length=1, max_length=40)


class PushRequest(ApiModel):
    records: list[PushRecord] = Field(
        min_length=1, max_length=100, description="At most 100 per call: send larger sets in chunks."
    )
    id_property: str | None = Field(
        None,
        max_length=100,
        description="Match existing records on this unique property (e.g. email) and update them instead of creating duplicates.",
    )
    associate: list[AssociateTarget] = Field(
        default_factory=list, max_length=10, description="Records every pushed record is linked to (e.g. the client's company)."
    )


class PushResult(ApiModel):
    ref: str
    id: str | None = None
    action: Literal["created", "updated", "failed"]
    error: str = ""


class PushResponse(ApiModel):
    results: list[PushResult]
    created: int
    updated: int
    failed: int
    association_errors: list[str] = Field(default_factory=list)
