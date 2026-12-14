"""The Proposal & SOW builder's PDF (Module 10), in SonaMation's standard SOW style.

Same look as the SOW QA document (``sow_qa_pdf``): Source Serif headings, IBM
Plex Sans text, warm off-white pages, a teal accent, numbered sections ("01
Executive Summary"), uppercase grey table headers, hairline rules, a DRAFT tag
on every page until the document is ready, and signature cards at the end.
The drawing primitives are shared by subclassing ``SowPDF``.

Order: cover (with the parties' contacts), executive summary, Scope at a
Glance, the three proposal volumes (Technical, Management, Cost), then terms
and signatures. Empty optional parts print nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from fpdf.enums import XPos, YPos

from archscope_domain import sow_qa as sq
from archscope_domain import sow_qa_pdf as style
from archscope_domain.proposal import (
    OPTIONAL_SECTIONS,
    SCOPE_CLIENT,
    SCOPE_IN,
    SCOPE_OPTIONAL,
    SCOPE_OUT,
    format_money,
    is_migration,
    is_ready,
    nonblank,
    number_requirements,
    pricing_summary,
    recurring_rows,
    requirement_coverage,
    scope_by_status,
    timeline_chart,
    to_bool,
    to_float,
)
from archscope_domain.sow_clauses import included_clauses
from archscope_domain.sow_qa_pdf import (
    BEIGE,
    INK,
    LABEL,
    MUTED,
    SANS,
    SANS_MEDIUM,
    SERIF,
    TABLE_SIZE,
    SowPDF,
)

# Scope groups: (heading, one-line explainer)
SCOPE_GROUPS: dict[str, tuple[str, str]] = {
    SCOPE_IN: ("Included", "Delivered under this agreement, up to the stated limit."),
    SCOPE_OUT: ("Not Included", "Not part of this agreement; can be added only through a Change Request."),
    SCOPE_OPTIONAL: ("Available as Add-on", "Pre-priced options that can be added at any time; see the Cost volume."),
    SCOPE_CLIENT: ("Your Team Provides", "Client responsibilities the schedule depends on."),
}

Column = tuple[str, float, str]  # header, width share, grid style


def _cap(value: str) -> str:
    return value[:1].upper() + value[1:]


class _ProposalPDF(SowPDF):
    def __init__(self, proposal: dict[str, Any]):
        super().__init__(proposal)
        self.p = proposal
        # Marked on every page until the SOW is "Ready to send" and passes its checks.
        self.draft = not is_ready(proposal)
        self.set_title(self.t(f"{proposal.get('document_type', '')} - {proposal.get('title', '')}"))

    def h3(self, title: str, pill: str = "", *, keep: float = 52) -> None:
        # Keep a heading with its explainer and the first rows of its table.
        super().h3(title, pill, keep=keep)

    def subhead(self, title: str) -> None:
        """A small bold heading inside an h3 block."""
        self.ensure(40)
        self.ln(1)
        self.font(SANS, "B", 9.8, INK)
        self.multi_cell(0, 5.4, self.t(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)

    def note(self, value: str) -> None:
        """A short muted line: an explainer under a heading, or "None specified."."""
        self.font(SANS, "", 9, MUTED)
        self.multi_cell(0, 4.8, self.t(value), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(2.4)

    def rows_table(
        self,
        rows: list[dict[str, Any]],
        columns: list[Column],
        keys: list[str] | None = None,
        *,
        formatters: dict[str, Callable[[Any], str]] | None = None,
        empty: str = "None specified.",
        size: float = TABLE_SIZE,
    ) -> None:
        """Rows of dicts as a grid; ``keys`` name the row fields when they differ from the headers."""
        formatters = formatters or {}
        keys = keys or [c[0] for c in columns]
        values = [[formatters[k](r.get(k)) if k in formatters else sq.text(r.get(k)) for k in keys] for r in rows]
        if not any(any(v for v in row) for row in values):
            if empty:
                self.note(empty)
            return
        self.grid(columns, values, size=size)


# ---- Sections -----------------------------------------------------------------


def _cover(pdf: _ProposalPDF) -> None:
    p = pdf.p
    pdf.add_page()
    pdf.set_xy(pdf.l_margin, 19.5)
    pdf.eyebrow(pdf.seller, color=INK, size=8.6, spacing=2.6)
    pdf.set_y(28)
    pdf.rule()
    pdf.set_y(64)
    pdf.font(SERIF, "B", 34, INK)
    pdf.multi_cell(pdf.cw * 0.86, 14.2, pdf.t(p.get("title") or "Untitled"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)
    pdf.font(SERIF, "", 21, LABEL)
    pdf.cell(0, 10, pdf.t(p.get("document_type") or "Proposal"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_y(max(pdf.get_y() + 9, 138))
    pdf.rule(dark=True)

    facts = [
        ("Prepared for", pdf.client),
        ("Prepared by", pdf.seller),
        ("Date", style._date(sq.text(p.get("issue_date")) or date.today().isoformat())),
        ("Reference", sq.text(p.get("reference_number"))),
        ("Effective date", style._date(sq.text(p.get("effective_date")))),
        ("Expiration date", style._date(sq.text(p.get("expiration_date")))),
        ("Proposal valid until", style._date(sq.text(p.get("valid_until")))),
    ]
    facts = [(label, value) for label, value in facts if value]
    col = pdf.cw / 3
    y = pdf.get_y() + 6.5
    for start in range(0, len(facts), 3):
        bottom = y
        for i, (label, value) in enumerate(facts[start : start + 3]):
            pdf.set_xy(pdf.l_margin + i * col, y)
            pdf.eyebrow(label, color=LABEL, size=7.2, spacing=0.8)
            pdf.set_xy(pdf.l_margin + i * col, y + 5.6)
            pdf.font(SANS_MEDIUM, "", 10.5, INK)
            pdf.multi_cell(col - 4, 5.2, pdf.t(value), new_x=XPos.LEFT, new_y=YPos.NEXT)
            bottom = max(bottom, pdf.get_y())
        y = bottom + 5
    pdf.set_y(y + 1)
    pdf.rule()

    client, seller = p.get("client") or {}, p.get("seller") or {}
    fields = [("Primary contact", "contact"), ("Address", "address"), ("Phone", "phone"), ("Email", "email")]
    rows = [[label, sq.text(client.get(key)), sq.text(seller.get(key))] for label, key in fields]
    rows = [r for r in rows if r[1] or r[2]]
    if rows:
        pdf.ln(6)
        pdf.eyebrow("Addresses and contacts for notices", color=LABEL, size=7.2, spacing=0.8)
        pdf.ln(7)
        pdf.grid([("", 1.6, "muted"), (_cap(pdf.client), 3.2, "text"), (pdf.seller, 3.2, "text")], rows, size=9)


def _at_a_glance(pdf: _ProposalPDF) -> None:
    """The executive summary's facts for a non-technical approver: what it
    costs, the key risks, what delivery depends on, and how long it takes."""
    p = pdf.p
    currency = p.get("currency", "USD")
    totals = pricing_summary(p)
    investment = f"{format_money(totals['total'], currency)} one-time"
    for billing, amount in totals["recurring"].items():
        investment += f" + {format_money(amount, currency)} {billing.lower()}"

    def listed(items: list[str]) -> str:
        return "; ".join(str(i).strip().rstrip(".") for i in items) + ("." if items else "")

    risks = (p.get("exec_key_risks") or "").strip() or listed([r["Risk"] for r in nonblank(p.get("risks", []), "Risk")[:3]])
    depends = (p.get("exec_dependencies") or "").strip() or listed(
        [r["Responsibility"] for r in nonblank(p.get("client_responsibilities", []), "Responsibility")[:3]]
    )
    chart = timeline_chart(p)
    rows = [["Total investment", investment]]
    if chart["bars"]:
        rows.append(["Timeline", f"About {chart['total_weeks']:g} weeks from kickoff"])
    if risks:
        rows.append(["Key risks", risks])
    if depends:
        rows.append(["Delivery depends on", depends])
    pdf.h3("At a Glance")
    pdf.grid([("Topic", 2.4, "bold"), ("Summary", 7, "text")], rows)


def _executive_summary(pdf: _ProposalPDF, sections: dict[str, bool]) -> None:
    p = pdf.p
    overview = sq.text(p.get("company_overview")) if sections["company_overview"] else ""
    if sections["executive_summary"] and any(
        sq.text(p.get(k)) for k in ("executive_summary", "exec_key_risks", "exec_dependencies")
    ):
        pdf.add_page()
        pdf.section("Executive Summary")
        pdf.para(p.get("executive_summary"))
        _at_a_glance(pdf)
        if overview:
            pdf.h3(f"About {pdf.seller}")
            pdf.para(overview)
    elif overview:
        pdf.add_page()
        pdf.section(f"About {pdf.seller}")
        pdf.para(overview)


def _scope_at_a_glance(pdf: _ProposalPDF) -> None:
    p = pdf.p
    groups = scope_by_status(p)
    totals = pricing_summary(p)
    currency = p.get("currency", "USD")
    if pdf.page_no() == 1:
        pdf.add_page()
    pdf.section("Scope at a Glance")
    pdf.para(
        "Every item a client might ask about sits in exactly one of the lists below. Anything not listed as Included is "
        "not part of this agreement; it can still be added through the Change Request process. Items carry an ID "
        "(S-1, S-2…) so a question or change request can refer to them directly."
    )

    tiles = [
        (str(len(groups[SCOPE_IN])), "Included items"),
        (str(len(groups[SCOPE_OUT])), "Excluded items"),
        (str(len(groups[SCOPE_OPTIONAL])), "Optional add-ons"),
        (format_money(totals["total"], currency), "Total one-time fee"),
    ]
    gap = 3.6
    tile_w = (pdf.cw - gap * (len(tiles) - 1)) / len(tiles)
    pdf.ensure(28)
    y = pdf.get_y() + 1
    for i, (value, label) in enumerate(tiles):
        x = pdf.l_margin + i * (tile_w + gap)
        pdf.set_fill_color(*(INK if i == len(tiles) - 1 else BEIGE))
        pdf.rect(x, y, tile_w, 20, style="F", round_corners=True, corner_radius=2.2)
        pdf.set_xy(x + 4.4, y + 3.8)
        pdf.font(SERIF, "B", 15, (255, 255, 255) if i == len(tiles) - 1 else INK)
        pdf.cell(tile_w - 8.8, 7, pdf.t(value))
        pdf.set_xy(x + 4.4, y + 12)
        pdf.eyebrow(label, color=style.TEAL_SOFT if i == len(tiles) - 1 else style.TEAL, size=6.8, spacing=0.7)
    pdf.set_y(y + 26)

    addon_prices = {str(a.get("Service", "")).strip().lower(): a for a in nonblank(p.get("addons", []), "Service")}
    for status in (SCOPE_IN, SCOPE_OUT, SCOPE_OPTIONAL, SCOPE_CLIENT):
        items = groups[status]
        if status == SCOPE_CLIENT and not items:
            continue
        heading, explainer = SCOPE_GROUPS[status]
        pdf.h3(heading, f"{len(items)} item{'s' if len(items) != 1 else ''}", keep=48)
        pdf.note(explainer)
        if not items:
            pdf.note("Nothing listed.")
            continue
        if status == SCOPE_OPTIONAL:
            rows: list[list[str]] = []
            for item in items:
                addon = addon_prices.get(str(item.get("Item", "")).strip().lower())
                price = (
                    f"{format_money(to_float(addon.get('Cost')), currency)} {addon.get('Billing', '')}".strip() if addon else ""
                )
                rows.append([sq.text(item.get("ID")), sq.text(item.get("Item")), sq.text(item.get("Quantity / Limit")), price])
            pdf.grid(
                [("ID", 0.75, "bold"), ("Item", 4.6, "text"), ("Limit", 2.0, "muted"), ("Price", 2.3, "right")], rows, size=8.8
            )
            continue
        pdf.grid(
            [("ID", 0.75, "bold"), ("Item", 5.0, "text"), ("Limit", 2.2, "muted"), ("Workstream", 1.7, "muted")],
            [
                [
                    sq.text(i.get("ID")),
                    sq.text(i.get("Item")),
                    sq.text(i.get("Quantity / Limit")),
                    sq.text(i.get("Workstream")) or "General",
                ]
                for i in items
            ],
            size=8.8,
        )


def _volume(pdf: _ProposalPDF, number: str, title: str, lead: str) -> None:
    pdf.add_page()
    pdf.section(title, eyebrow=f"Volume {number}")
    pdf.para(lead, color=MUTED)


def _technical(pdf: _ProposalPDF, sections: dict[str, bool]) -> None:
    p = pdf.p
    _volume(
        pdf,
        "I",
        "Technical Approach",
        f"Our understanding of the problem, the proposed solution, and the specific tools, techniques and procedures "
        f"{pdf.seller} will use to implement it, including the detailed scope of work.",
    )
    pdf.h3("1.1 Understanding of the Problem")
    if sq.text(p.get("problem_statement")):
        pdf.para(p.get("problem_statement"))
    else:
        pdf.note("To be completed.")
    if sq.text(p.get("current_state")):
        pdf.subhead("Current state")
        pdf.para(p["current_state"])

    pdf.h3("1.2 Objectives")
    pdf.rows_table(nonblank(p.get("objectives", []), "Objective"), [("Objective", 5.5, "bold"), ("Success Measure", 4, "text")])

    pdf.h3("1.3 Requirements")
    pdf.note("Requirements the solution must satisfy. Each one is traced to the scope items that deliver it (section 1.8).")
    reqs = number_requirements(nonblank(p.get("requirements", []), "Requirement"))
    pdf.rows_table(reqs, [("ID", 0.9, "bold"), ("Requirement", 5.6, "text"), ("Priority", 1.4, "muted"), ("Source", 2, "muted")])

    pdf.h3("1.4 Proposed Solution")
    if sq.text(p.get("solution_overview")):
        pdf.para(p.get("solution_overview"))
    else:
        pdf.note("To be completed.")

    pdf.h3("1.5 Methodology")
    pdf.rows_table(
        nonblank(p.get("methodology", []), "Phase"), [("Phase", 2.4, "bold"), ("Activities", 4.4, "text"), ("Outputs", 3, "text")]
    )

    pdf.h3("1.6 Tools & Platforms")
    pdf.rows_table(
        nonblank(p.get("tools", []), "Tool / Platform"),
        [("Tool / Platform", 3, "bold"), ("Purpose", 5.2, "text"), ("Provided By", 1.7, "muted")],
    )

    pdf.h3("1.7 Techniques & Procedures")
    pdf.rows_table(
        nonblank(p.get("techniques", []), "Technique / Procedure"),
        [("Technique / Procedure", 3.2, "bold"), ("How It Is Applied", 6.6, "text")],
    )

    groups = scope_by_status(p)
    pdf.h3("1.8 Detailed Scope of Work")
    pdf.note(
        "The complete list of work included in this agreement. Quantities are upper limits; each item is complete when it "
        "meets its acceptance criteria."
    )
    pdf.rows_table(
        groups[SCOPE_IN],
        [
            ("ID", 0.8, "bold"),
            ("Workstream", 1.75, "muted"),
            ("Item", 2.45, "text"),
            ("Limit", 1.4, "muted"),
            ("Tools / Techniques", 1.6, "text"),
            ("Acceptance Criteria", 1.95, "text"),
            ("Req.", 0.75, "muted"),
        ],
        ["ID", "Workstream", "Item", "Quantity / Limit", "Tools / Techniques", "Acceptance Criteria", "Req. ID"],
        empty="No items are marked In Scope yet.",
        size=8.2,
    )

    scope_cols: list[Column] = [("ID", 0.8, "bold"), ("Workstream", 2, "muted"), ("Item", 5, "text"), ("Limit", 1.9, "muted")]
    scope_keys = ["ID", "Workstream", "Item", "Quantity / Limit"]
    pdf.subhead("Out of scope")
    pdf.note("Explicitly excluded. Any of these can be added through a Change Request.")
    pdf.rows_table(groups[SCOPE_OUT], scope_cols, scope_keys, size=8.8)

    if groups[SCOPE_CLIENT]:
        pdf.subhead("Client responsibilities")
        pdf.rows_table(
            groups[SCOPE_CLIENT],
            [("ID", 0.8, "bold"), ("Item", 6, "text"), ("Limit", 1.7, "muted"), ("Milestone", 1.4, "muted")],
            ["ID", "Item", "Quantity / Limit", "Milestone"],
            size=8.8,
        )

    if groups[SCOPE_OPTIONAL]:
        pdf.subhead("Optional add-ons")
        pdf.note("Available at the prices in the Cost volume; not included unless selected.")
        pdf.rows_table(groups[SCOPE_OPTIONAL], scope_cols, scope_keys, size=8.8)

    pdf.subhead("Requirements traceability")
    pdf.rows_table(
        requirement_coverage(p),
        [("ID", 0.9, "bold"), ("Requirement", 5.8, "text"), ("Scope Items", 1.6, "text"), ("Coverage", 1.6, "bold")],
        size=8.8,
    )

    pdf.h3("1.9 Assumptions")
    assumptions = [row["Assumption"] for row in nonblank(p.get("assumptions", []), "Assumption")]
    if assumptions:
        pdf.bullets(assumptions)
    else:
        pdf.note("None specified.")
    if sections.get("tier_assumption") and sq.text(p.get("tier_assumption")):
        pdf.subhead("Subscription tier")
        pdf.para(p["tier_assumption"])

    pdf.h3("1.10 Change Request Process")
    pdf.para(p.get("change_process"))

    glossary = nonblank(p.get("glossary", []), "Term")
    if sections.get("glossary") and glossary:
        pdf.h3("1.11 Glossary of Terms")
        pdf.rows_table(glossary, [("Term", 2.6, "bold"), ("Definition", 7.4, "text")], size=8.8)


def _management(pdf: _ProposalPDF, sections: dict[str, bool]) -> None:
    p = pdf.p
    _volume(
        pdf,
        "II",
        "Management Approach",
        f"How {pdf.seller} will manage contract performance: who is involved, how progress is reported, the schedule, "
        "how risks are handled, and how deliverables are accepted.",
    )
    pdf.h3("2.1 Project Team & Roles")
    pdf.rows_table(
        nonblank(p.get("team", []), "Name", "Role"),
        [
            ("Side", 1.3, "muted"),
            ("Role", 2, "bold"),
            ("Name", 2, "text"),
            ("Email", 2.4, "text"),
            ("Responsibilities", 2.3, "text"),
        ],
        size=8.8,
    )

    n = 2
    client_r = [r["Responsibility"] for r in nonblank(p.get("client_responsibilities", []), "Responsibility")]
    vendor_r = [r["Responsibility"] for r in nonblank(p.get("vendor_responsibilities", []), "Responsibility")]
    if sections.get("responsibilities") and (client_r or vendor_r):
        pdf.h3(f"2.{n} Responsibilities")
        n += 1
        pdf.note("What each party commits to. The schedule depends on both lists being met.")
        if vendor_r:
            pdf.subhead(f"{pdf.seller} Responsibilities")
            pdf.bullets(vendor_r)
        if client_r:
            pdf.subhead(f"{_cap(pdf.client)} Responsibilities")
            pdf.bullets(client_r)

    pdf.h3(f"2.{n} Governance & Communication")
    n += 1
    pdf.rows_table(
        nonblank(p.get("governance", []), "Meeting / Report"),
        [("Meeting / Report", 2.3, "bold"), ("Cadence", 1.5, "muted"), ("Participants", 2.4, "text"), ("Purpose", 3.9, "text")],
    )

    pdf.h3(f"2.{n} Schedule")
    n += 1
    chart = timeline_chart(p)
    if sections.get("timeline_chart") and chart["bars"]:
        buffer = next((b for b in chart["bars"] if b["Buffer"]), None)
        pdf.subhead("Indicative Timeline")
        pdf.para(
            f"About {chart['total_weeks']:g} weeks from kickoff"
            + (f", including {buffer['Weeks']:g} weeks of {buffer['Phase'].lower()}" if buffer else "")
            + ". Indicative: dates are confirmed at kickoff and depend on the client responsibilities above."
        )
        bars = [
            {
                "phase": b["Phase"],
                "start": float(b["Start"]),
                "weeks": float(b["Weeks"]),
                "buffer": b["Buffer"],
                "optional": False,
                "owner": pdf.seller,
            }
            for b in chart["bars"]
        ]
        style._gantt(pdf, {"bars": bars, "total_weeks": chart["total_weeks"]}, legend=False)

    def weeks(v: Any) -> str:
        return f"{to_float(v):g}" if to_float(v) else ""

    pdf.rows_table(
        nonblank(p.get("timeline", []), "Phase / Milestone"),
        [
            ("Phase / Milestone", 2.6, "bold"),
            ("Start Week", 1, "muted"),
            ("Weeks", 0.9, "muted"),
            ("Start", 1.3, "muted"),
            ("End", 1.3, "muted"),
            ("Key Deliverables", 3, "text"),
        ],
        ["Phase / Milestone", "Start Week", "Duration (Weeks)", "Start", "End", "Key Deliverables"],
        formatters={"Start Week": weeks, "Duration (Weeks)": weeks},
        size=8.8,
    )

    if sections.get("risks"):
        pdf.h3(f"2.{n} Risk Management")
        n += 1
        pdf.rows_table(
            nonblank(p.get("risks", []), "Risk"),
            [
                ("Risk", 3, "bold"),
                ("Likelihood", 1.2, "muted"),
                ("Impact", 1.1, "muted"),
                ("Mitigation", 3.3, "text"),
                ("Owner", 1.4, "muted"),
            ],
            size=8.8,
        )
    if sections.get("kpis"):
        pdf.h3(f"2.{n} Targeted KPIs")
        n += 1
        pdf.note("Primary KPIs are the value drivers tied to return on investment; secondary KPIs track operational improvement.")
        pdf.rows_table(
            nonblank(p.get("kpis", []), "KPI"),
            [("KPI", 2.5, "bold"), ("Type", 1.2, "muted"), ("Definition", 4.4, "text"), ("Target", 1.9, "text")],
        )
    quality = nonblank(p.get("data_quality", []), "Issue")
    if sections.get("data_quality") and (quality or is_migration(p)):
        pdf.h3(f"2.{n} Data Quality & Known Issues")
        n += 1
        pdf.note(
            "Known problems in the client's data and what happens if they are not resolved before or during the work. The owner "
            f"is responsible for resolving each one; {pdf.seller} is not liable for the consequences of issues listed here that "
            "remain unresolved."
        )
        pdf.rows_table(
            quality,
            [("Issue", 4, "text"), ("Risk if Not Resolved", 4.3, "text"), ("Owner", 1.5, "bold")],
            empty="No known data-quality issues listed.",
        )
    pdf.h3(f"2.{n} Acceptance Process")
    n += 1
    pdf.para(p.get("acceptance_process"))
    evidence = [m for m in nonblank(p.get("milestones", []), "Milestone") if sq.text(m.get("Acceptance Evidence"))]
    if sections.get("milestone_acceptance") and evidence:
        pdf.h3(f"2.{n} Milestone Acceptance Evidence")
        pdf.note("What the client receives for each milestone, and accepts it against.")
        pdf.rows_table(
            evidence, [("Milestone", 2.3, "bold"), ("Deliverables", 3.9, "text"), ("Acceptance Evidence", 3.9, "text")]
        )


def _cost(pdf: _ProposalPDF, sections: dict[str, bool]) -> None:
    p = pdf.p
    currency = p.get("currency", "USD")

    def money(value: Any) -> str:
        return format_money(to_float(value), currency)

    totals = pricing_summary(p)
    _volume(
        pdf,
        "III",
        "Cost & Pricing",
        "What the proposed work costs, when it is invoiced, and the price of anything beyond the agreed scope.",
    )
    pdf.h3("3.1 Deliverables & Milestone Schedule")
    milestones = nonblank(p.get("milestones", []), "Milestone")
    columns: list[Column] = [
        ("Milestone", 2.3, "bold"),
        ("Deliverables", 3.7, "text"),
        ("Start On or Before", 1.4, "muted"),
        ("Due On or Before", 1.4, "muted"),
        ("Fee", 1.4, "right"),
    ]
    keys = ["Milestone", "Deliverables", "Start On or Before", "Due On or Before", "Fee"]
    groups = totals["workstreams"]
    if len(groups) <= 1 and (not groups or groups[0]["workstream"] == "General"):
        # No workstreams named: one table with its total.
        total = [{"Milestone": "Total", "Fee": totals["milestone_total"]}] if milestones else []
        pdf.rows_table(milestones + total, columns, keys, formatters={"Fee": money})
    else:
        pdf.note("Fees are grouped by workstream; each group states what its fee covers.")
        for g in groups:
            pdf.subhead(f"{g['workstream']}  ·  {money(g['fee'])}")
            if g["fee_basis"]:
                pdf.note(f"Fee basis: {g['fee_basis']}")
            rows = [m for m in milestones if (sq.text(m.get("Workstream / Phase")) or "General") == g["workstream"]]
            pdf.rows_table(rows, columns, keys, formatters={"Fee": money}, size=8.8)
        summary_rows = [{"Workstream": g["workstream"], "Fee Basis": g["fee_basis"], "Fee": g["fee"]} for g in groups]
        summary_rows.append({"Workstream": "Total", "Fee": totals["milestone_total"]})
        pdf.subhead("Fees by workstream")
        pdf.rows_table(
            summary_rows,
            [("Workstream", 2.8, "bold"), ("Fee Basis", 5.6, "text"), ("Fee", 1.6, "right")],
            formatters={"Fee": money},
        )

    addons = nonblank(p.get("addons", []), "Service")
    n = 2
    recurring = recurring_rows(p)
    if sections.get("recurring_fees") and recurring:
        pdf.h3(f"3.{n} Recurring Fees")
        n += 1
        pdf.note("Billed every period for the term shown, separately from the one-time fees.")
        pdf.rows_table(
            recurring,
            [
                ("Service", 2.2, "bold"),
                ("Includes", 2.9, "text"),
                ("Amount", 1.4, "right"),
                ("Cadence", 1.2, "muted"),
                ("Term (Months)", 1.2, "muted"),
                ("Starts", 1.2, "muted"),
            ],
            formatters={"Amount": money, "Term (Months)": lambda v: f"{to_float(v):g}"},
            size=8.8,
        )
    if sections.get("addons") and addons:
        pdf.h3(f"3.{n} Optional Add-on Services Menu")
        n += 1
        pdf.note("Pre-priced services the client can add at any time. Items marked Selected are included in the total below.")
        rows = [{**a, "Selected": "Selected" if to_bool(a.get("Add to Total")) else ""} for a in addons]
        pdf.rows_table(
            rows,
            [
                ("Service", 2.5, "bold"),
                ("Includes", 3.7, "text"),
                ("Cost", 1.3, "right"),
                ("Billing", 1.1, "muted"),
                ("Selected", 1.4, "bold"),
            ],
            formatters={"Cost": money},
            size=8.8,
        )

    rates = nonblank(p.get("rate_card", []), "Role")
    if sections.get("rate_card") and rates:
        pdf.h3(f"3.{n} Rate Card")
        n += 1
        pdf.note("Used to price approved Change Requests that are not on the add-on menu.")
        pdf.rows_table(rates, [("Role", 7, "bold"), ("Hourly Rate", 3, "right")], formatters={"Hourly Rate": money})

    pdf.h3(f"3.{n} Pricing Summary")
    n += 1
    pdf.note("One-time and recurring fees are totalled separately; they are never added together.")
    summary = [["Milestone fees", money(totals["milestone_total"])]]
    if totals["selected_addons_one_time"]:
        summary.append(["Selected one-time add-ons", money(totals["selected_addons_one_time"])])
    if totals["discount"]:
        summary.append([f"Discount ({totals['discount_pct']:g}%)", money(-totals["discount"])])
    summary.append(["Total one-time fee", money(totals["total"])])
    for billing, amount in totals["recurring"].items():
        summary.append([f"Recurring fees, {billing.lower()}", money(amount)])
    if totals["recurring_term_total"]:
        summary.append(["Recurring fees over their terms", money(totals["recurring_term_total"])])
    pdf.grid([("Item", 7, "bold"), ("Amount", 3, "right")], summary)

    schedule = p.get("payment_schedule") or {}
    pdf.h3(f"3.{n} Payment Schedule")
    n += 1
    deposit_value = to_float(schedule.get("deposit_value"))
    if deposit_value <= 0:
        deposit = "None"
    elif schedule.get("deposit_type") == "Amount":
        deposit = f"{money(deposit_value)}, invoiced on signature"
    else:
        deposit = (
            f"{deposit_value:g}% of the one-time total ({money(totals['total'] * deposit_value / 100)}), invoiced on signature"
        )
    terms: list[list[str]] = [
        ["Deposit", deposit],
        ["Invoicing", sq.text(schedule.get("invoicing")) or "To be agreed"],
        ["Due", sq.text(schedule.get("due_terms")) or "To be agreed"],
    ]
    if recurring:
        terms.append(["Recurring fees", "Invoiced at the start of each billing period for the term shown."])
    if sq.text(schedule.get("notes")):
        terms.append(["Notes", sq.text(schedule["notes"])])
    pdf.grid([("Term", 2.2, "bold"), ("Detail", 7.8, "text")], terms)

    if sq.text(p.get("payment_terms")):
        pdf.h3(f"3.{n} Payment Terms")
        n += 1
        pdf.para(p.get("payment_terms"))
    if sq.text(p.get("expenses")):
        pdf.h3(f"3.{n} Expenses")
        pdf.para(p.get("expenses"))


def _terms(pdf: _ProposalPDF, sections: dict[str, bool]) -> None:
    p = pdf.p
    clauses = included_clauses(p)
    if not (sq.text(p.get("confidentiality")) or clauses or sections["signatures"]):
        return
    pdf.add_page()
    pdf.section("Terms and Acceptance")
    if clauses:
        pdf.h3("Terms & Conditions")
        for clause in clauses:
            pdf.ensure(18)
            pdf.font(SANS, "B", 9.6, INK)
            pdf.multi_cell(0, 5.4, pdf.t(clause["Title"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.para(clause["Body"], size=9.2, line_height=5.3)
    if sq.text(p.get("confidentiality")):
        pdf.h3("Confidentiality")
        pdf.para(p.get("confidentiality"), size=9.2, line_height=5.3)
    if sections["signatures"]:
        pdf.h3("Acceptance & Signatures", keep=95)
        pdf.para(
            f"By signing below, the parties agree to this {p.get('document_type') or 'agreement'}, including the scope, "
            "exclusions, assumptions and fees described above, effective as of the effective date."
        )
        style._signatures(pdf)


def proposal_to_pdf(proposal: dict[str, Any]) -> bytes:
    sections = {key: bool(proposal.get("sections", {}).get(key, True)) for key in OPTIONAL_SECTIONS}
    pdf = _ProposalPDF(proposal)
    _cover(pdf)
    _executive_summary(pdf, sections)
    _scope_at_a_glance(pdf)
    _technical(pdf, sections)
    _management(pdf, sections)
    _cost(pdf, sections)
    _terms(pdf, sections)
    return bytes(pdf.output())
