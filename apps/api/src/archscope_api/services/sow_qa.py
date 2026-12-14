"""SOW QA use cases: the Statement of Work prototype for the HubSpot
marketplace app. SOWs are domain documents (``dict[str, Any]``)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from archscope_domain import sow_qa as sq
from archscope_domain import sow_qa_transcript as st
from archscope_domain.sow_qa_pdf import sow_to_pdf

Sow = dict[str, Any]


@dataclass(frozen=True)
class Analysis:
    pricing: dict[str, Any]
    investment: dict[str, str]
    workstreams: list[dict[str, Any]]
    scope_by_status: dict[str, list[dict[str, Any]]]
    coverage: list[dict[str, str]]
    timeline: dict[str, Any]
    scope_summary: str
    warnings: list[str]
    readiness: list[str]
    is_migration: bool


def analyse(sow: Sow) -> Analysis:
    """Everything the builder shows beside the document, from one version of it."""
    s = sq.numbered(sow)
    return Analysis(
        pricing=sq.pricing(s),
        investment=sq.investment_text(s),
        workstreams=[
            {
                "id": w["id"],
                "number": w["number"],
                "name": sq.text(w.get("name")),
                "kind": w.get("kind") if w.get("kind") in sq.KINDS else sq.KIND_GENERAL,
                "fee_text": sq.workstream_fee_text(s, w),
                "key_quantities": sq.key_quantities(s, w),
                "sessions": sum(
                    len([x for x in p.get("sessions") or [] if sq.text(x.get("session"))]) for p in w.get("meeting_plans") or []
                ),
            }
            for w in sq.workstreams(s)
        ],
        scope_by_status={
            status: [
                {
                    "id": sq.text(r.get("id")),
                    "item": sq.text(r.get("item")),
                    "status": status,
                    "quantity": sq.text(r.get("quantity")),
                    "workstream": sq.text(r.get("workstream")),
                    "workstream_name": sq.text(r.get("workstream_name")),
                }
                for r in rows
            ]
            for status, rows in sq.scope_by_status(s).items()
        },
        coverage=sq.requirement_coverage(s),
        timeline=sq.timeline_chart(s),
        scope_summary=sq.scope_summary(s),
        warnings=sq.warnings(s),
        readiness=sq.readiness_issues(s),
        is_migration=sq.is_migration(s),
    )


def default_sow() -> Sow:
    return sq.numbered(sq.default_sow())


def add_workstream(sow: Sow, kind: str, name: str) -> Sow:
    return sq.add_workstream(sow, kind, name)


def draft_timeline(sow: Sow) -> Sow:
    return sq.numbered(sq.draft_timeline(sow))


def from_proposal(sow: Sow, proposal: dict[str, Any]) -> Sow:
    """Start the SOW from the project's Proposal & SOW Builder document, keeping this SOW's transcripts."""
    built = sq.from_proposal(proposal)
    built["transcripts"] = sow.get("transcripts") or []
    built["purchased"] = sow.get("purchased") or built["purchased"]
    built["current_tools"] = sow.get("current_tools") or []
    return built


def detect(sow: Sow) -> list[dict[str, Any]]:
    text = "\n\n".join(sq.text(t.get("text")) for t in sow.get("transcripts") or [])
    return st.detect(text)


def apply_suggestions(sow: Sow, suggestions: list[dict[str, Any]]) -> tuple[Sow, list[str]]:
    return st.apply_suggestions(sow, suggestions)


def render_pdf(sow: Sow) -> bytes:
    return sow_to_pdf(sow)
