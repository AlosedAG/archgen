"""SOW QA: the Statement of Work prototype. Workstream starter content, IDs,
pricing (bundles, recurring and usage fees kept apart), Scope at a Glance,
traceability, the timeline, readiness, starting from a Proposal & SOW
document, transcript suggestions and the PDF."""

from __future__ import annotations

from typing import Any

from archscope_domain import proposal as pp
from archscope_domain import sow_qa as sq
from archscope_domain import sow_qa_transcript as st
from archscope_domain.sow_qa_pdf import sow_to_pdf


def _sow() -> dict[str, Any]:
    s = sq.default_sow()
    s["client"]["company"] = "The Wyse Group"
    for kind in (sq.KIND_MIGRATION, sq.KIND_SETUP, sq.KIND_INTEGRATION):
        s = sq.add_workstream(s, kind)
    migration, setup, integration = s["workstreams"]
    migration["fee_lines"][0]["amount"] = 4000.0
    migration["fee_lines"].append(
        sq.row("fee_line", item="Phone enrichment", type=sq.FEE_USAGE, amount=1.0, unit="per contact found")
    )
    setup["fee_lines"][0]["amount"] = 3950.0
    setup["options"] = [
        {"name": "Reports upgrade", "description": "", "basis": "", "price": 3200.0, "bundled_price": 2000.0, "items": []}
    ]
    integration["fee_lines"][0].update(amount=6000.0, bundled_amount=5000.0)
    integration["fee_lines"][1]["amount"] = 100.0
    return s


def test_starter_content_follows_the_reference_shape() -> None:
    s = _sow()
    migration, setup, integration = s["workstreams"]
    assert [w["id"] for w in s["workstreams"]] == ["W1", "W2", "W3"]
    assert len(migration["meeting_plans"][0]["sessions"]) == 5
    assert len(migration["data_quality"]) == 7
    assert [len(p["sessions"]) for p in setup["meeting_plans"]] == [6, 4]
    assert all(x["audience"] for x in setup["meeting_plans"][1]["sessions"])
    assert [r["cadence"] for r in integration["integration"]["schedule"]] == [
        "Every 30 minutes",
        "Every 4 hours",
        "Nightly",
        "On demand",
    ]


def test_scope_ids_run_across_workstreams_and_never_change() -> None:
    s = _sow()
    ids = [r["id"] for r in sq.all_scope(s)]
    assert len(ids) == len(set(ids))
    assert all(i.startswith("S-") for i in ids)
    s["workstreams"][1]["scope"].insert(0, sq.row("scope", item="New item"))
    again = sq.numbered(s)
    assert [r["id"] for r in sq.all_scope(again) if r["item"] != "New item"] == ids
    new_id = next(r["id"] for r in sq.all_scope(again) if r["item"] == "New item")
    assert new_id not in ids


def test_pricing_keeps_one_time_recurring_and_usage_apart() -> None:
    p = sq.pricing(_sow())
    assert p["core_total"] == 4000 + 3950 + 5000  # bundled price for the integration
    assert p["core_standard_total"] == 4000 + 3950 + 6000
    assert p["optional_total"] == 2000
    assert p["recurring"] == {"per month": 100.0}
    assert p["usage"] == ["Phone enrichment: $1 per contact found"]
    amounts = {line["item"]: line["amount_text"] for g in p["workstreams"] for line in g["lines"]}
    assert amounts["Custom integration"] == "$6,000 or $5,000 bundled"
    assert amounts["Ongoing data sync"] == "$100 per month"
    assert amounts["Reports upgrade"] == "$3,200 or $2,000 bundled"
    boxes = sq.investment_text(_sow())
    assert boxes["core"].startswith("$12,950 one time for Workstreams 1, 2 and 3")
    assert "plus $100 per month" in boxes["core"]
    assert boxes["with_optional"].startswith("$14,950 one time")


def test_without_the_bundle_standard_prices_apply() -> None:
    s = _sow()
    s["bundle"]["applies"] = False
    assert sq.pricing(s)["core_total"] == 13950
    assert sq.workstream_fee_text(s, sq.workstreams(s)[2]).startswith("The fixed fee for custom integration is $6,000.")


def test_scope_overview_and_fee_box_are_written_when_blank() -> None:
    s = _sow()
    w1 = sq.workstreams(s)[0]
    assert sq.key_quantities(s, w1).startswith("$4,000 fixed fee; 5 migration and architecture meetings")
    assert "Phone enrichment is optional and billed separately at $1 per contact found." in sq.workstream_fee_text(s, w1)
    w1["key_quantities"] = "Typed by hand"
    assert sq.key_quantities(s, w1) == "Typed by hand"


def test_scope_at_a_glance_and_traceability() -> None:
    s = _sow()
    s["requirements"] = [sq.row("requirement", requirement="Migrate contacts"), sq.row("requirement", requirement="Lead scoring")]
    s = sq.numbered(s)
    s["workstreams"][0]["scope"][0]["requirement_ids"] = "r-01"
    s["exclusions"][3]["requirement_ids"] = "R-2"  # lead scoring is a general exclusion
    groups = sq.scope_by_status(s)
    assert groups[sq.SCOPE_OPTIONAL][0]["item"] == "Reports upgrade"
    assert all(r["workstream"] == "" for r in groups[sq.SCOPE_OUT] if r["item"] in {x["item"] for x in s["exclusions"]})
    coverage = {r["id"]: r["coverage"] for r in sq.requirement_coverage(s)}
    assert coverage == {"R-1": "Covered", "R-2": "Excluded"}


def test_readiness_gate() -> None:
    s = _sow()
    issues = sq.readiness_issues(s)
    assert any(i.startswith("Payment schedule") for i in issues)
    assert any("[[record volume]]" in i for i in issues)  # starter blanks hold it up
    s["workstreams"][0]["data_quality"] = []
    assert any("data migration" in i for i in sq.readiness_issues(s))
    s["payment"].update(
        installments=[{"trigger": "on signing", "percent": 40}, {"trigger": "at UAT", "percent": 60}], due_terms="Net 30"
    )
    assert sq.payment_defined(s)
    s["payment"]["installments"][1]["percent"] = 50
    assert not sq.payment_defined(s)  # installments must add up to 100%


def test_draft_timeline_has_owners_overlap_buffer_and_milestones() -> None:
    s = sq.draft_timeline(_sow())
    chart = sq.timeline_chart(s)
    assert chart["bars"][-1]["buffer"]
    assert any(b["optional"] for b in chart["bars"])
    assert {b["owner"] for b in chart["bars"]} >= {"SonaMation", "Client", "Joint"}
    assert [m["name"] for m in s["milestones"]][-1] == "Go-live"
    assert chart["total_weeks"] >= 11
    assert sq.draft_timeline(s)["timeline"] == s["timeline"]  # weeks already set: left alone


def test_from_proposal_builds_workstreams_and_fee_lines() -> None:
    proposal = pp.default_proposal()
    proposal["client"]["company"] = "Acme"
    proposal["scope"] = [
        {**pp.BLANK_ROWS["scope"], "ID": "S-1", "Workstream": "Data migration", "Item": "Import contacts", "Req. ID": "R-1"},
        {**pp.BLANK_ROWS["scope"], "ID": "S-2", "Workstream": "", "Item": "Custom code", "Status": pp.SCOPE_OUT},
    ]
    proposal["milestones"] = [
        {
            **pp.BLANK_ROWS["milestones"],
            "Milestone": "Migration",
            "Workstream / Phase": "Data migration",
            "Fee": 2500.0,
            "Acceptance Evidence": "Pilot signed off",
        }
    ]
    proposal["requirements"] = [{"ID": "R-1", "Requirement": "Contacts in HubSpot", "Priority": "Must Have", "Source": ""}]
    s = sq.from_proposal(proposal)
    assert s["client"]["company"] == "Acme"
    [w] = s["workstreams"]
    assert (w["name"], w["kind"], w["fee_lines"][0]["amount"]) == ("Data migration", sq.KIND_MIGRATION, 2500.0)
    assert w["scope"][0]["id"] == "S-1"
    assert "Custom code" in [r["item"] for r in s["exclusions"]]
    assert s["milestones"][0]["evidence"] == "Pilot signed off"
    assert sq.requirement_coverage(s)[0]["coverage"] == "Covered"


TRANSCRIPT = """Dana: Right now everything lives in 4Degrees and a couple of spreadsheets, it's honestly a mess with lots of duplicates.
Sam: We bought Sales Hub Professional and Commerce Hub, plus the 15 hour onboarding package.
Dana: We have about 10,000 contacts to migrate. We also need BigTime to sync into HubSpot every 30 minutes.
Sam: The sales reps will need training on deals and forecasting.
Dana: We don't need marketing automation right now, that's phase two. We'll provide the exports from 4Degrees."""


def test_detect_finds_tools_hubs_volumes_integrations_and_exclusions() -> None:
    found = st.detect(TRANSCRIPT)
    by = {}
    for s in found:
        by.setdefault(s["target"], []).append(s["value"])
    assert [t["name"] for t in by["current_tool"]] == ["4Degrees", "Spreadsheets", "BigTime"]
    assert {"hub": "Sales Hub", "tier": "Professional"} in by["purchased_hub"]
    assert by["purchased_hours"] == [15.0]
    assert any("10,000 contacts" in a for a in by["assumption"])
    assert by["integration"][0] == {"system": "BigTime", "direction": "Into HubSpot", "cadence": "Every 30 minutes"}
    assert {w["kind"] for w in by["workstream"]} >= {sq.KIND_MIGRATION, sq.KIND_INTEGRATION}
    assert by["training_session"][0]["audience"] == "Sales representatives"
    assert by["exclusion"] == ["We don't need marketing automation right now, that's phase two."]
    assert all(s["evidence"] for s in found)


def test_apply_fills_blanks_and_never_replaces_typed_values() -> None:
    s = sq.default_sow()
    s["executive_summary"] = "Typed by the seller."
    found = [*st.detect(TRANSCRIPT), st._suggestion("executive_summary", "From the AI.", "")]
    applied, changed = st.apply_suggestions(s, found)
    assert applied["executive_summary"] == "Typed by the seller."
    assert {w["kind"] for w in applied["workstreams"]} >= {sq.KIND_MIGRATION, sq.KIND_INTEGRATION, sq.KIND_SETUP}
    integration = next(w for w in applied["workstreams"] if w["kind"] == sq.KIND_INTEGRATION)
    assert integration["integration"]["system"] == "BigTime"
    assert "[[source system]]" not in integration["name"]
    assert applied["purchased"]["hours"] == 15.0
    assert "requirements" not in changed or all(r["priority"] == "To Confirm" for r in applied["requirements"])
    again, _ = st.apply_suggestions(applied, found)
    assert len(again["current_tools"]) == len(applied["current_tools"])  # applying twice adds nothing
    assert len(again["exclusions"]) == len(applied["exclusions"])


def test_parse_model_keeps_only_usable_suggestions() -> None:
    parsed = st.parse_model(
        {
            "suggestions": [
                {"target": "current_tool", "value": {"name": "Pipedrive"}, "evidence": "We use Pipedrive."},
                {"target": "current_tool", "value": "not an object", "evidence": "x"},
                {"target": "made_up", "value": "x", "evidence": "x"},
                {"target": "requirement", "value": "Quotes in HubSpot", "evidence": ""},
                {"target": "executive_summary", "value": "A summary.", "evidence": ""},
            ]
        }
    )
    assert [(p["target"], p["source"]) for p in parsed] == [("current_tool", "AI"), ("executive_summary", "AI")]


def test_pdf_renders_every_section() -> None:
    s = sq.draft_timeline(_sow())
    s["requirements"] = [sq.row("requirement", requirement="Migrate contacts")]
    s["executive_summary"] = "First paragraph.\n\nSecond paragraph."
    pdf = sow_to_pdf(s)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 20_000
    assert sow_to_pdf(sq.default_sow()).startswith(b"%PDF")  # an empty SOW still renders


def test_drafted_milestones_fall_inside_the_timeline() -> None:
    s = sq.draft_timeline(_sow())
    chart = sq.timeline_chart(s)
    weeks = {m["name"]: m["week"] for m in s["milestones"]}
    assert weeks["Go-live"] == chart["total_weeks"]
    assert weeks["Pilot migration complete"] < weeks["Go-live"]
    assert all(0 < w <= chart["total_weeks"] for w in weeks.values())
