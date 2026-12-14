"""SOW QA: the Statement of Work builder being prototyped for the HubSpot
marketplace app, kept apart from the Proposal & SOW Builder (proposal.py).

The document follows SonaMation's standard SOW: a cover with a short scope
summary, an executive summary with a Scope Overview table, **one section per
workstream** (fee, included scope, meeting plans with one row per session,
data-quality treatment, integration detail, optional upgrades), the
implementation plan with a Gantt chart and key milestones, responsibilities,
assumptions and exclusions, and pricing grouped by workstream. On top of that
it keeps the builder's own layers: Scope at a Glance (every scope item in one
of four buckets, with an S-ID) and requirement-to-scope traceability.

A SOW is one JSON-serializable ``dict`` with snake_case keys (see
:func:`default_sow`); workstream detail is nested inside each workstream.
Starter content for a workstream comes in the reference's shape and stays
editable; blanks the seller must fill are written ``[[like this]]`` and
``{{client}}`` / ``{{seller}}`` fill in from the SOW (see sow_clauses). Every
rule lives here so the builder's tabs, the timeline preview and the PDF all
read the same calculation. Pure Python; no other domain module but
sow_clauses, so it can move into the marketplace app on its own.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from archscope_domain.sow_clauses import PLACEHOLDER_RE, clause_blanks, default_clauses, render_clause

SCHEMA_VERSION = 1

STATUS_DRAFT = "Draft"
STATUS_READY = "Ready to send"

SCOPE_IN = "In Scope"
SCOPE_OUT = "Out of Scope"
SCOPE_OPTIONAL = "Optional Add-on"
SCOPE_CLIENT = "Client Responsibility"
SCOPE_STATUSES = [SCOPE_IN, SCOPE_OUT, SCOPE_OPTIONAL, SCOPE_CLIENT]

KIND_MIGRATION = "migration"
KIND_SETUP = "setup"
KIND_INTEGRATION = "integration"
KIND_GENERAL = "general"
KINDS = {
    KIND_MIGRATION: "Data migration",
    KIND_SETUP: "Setup and training",
    KIND_INTEGRATION: "Integration",
    KIND_GENERAL: "Other work",
}

FEE_FIXED = "Fixed fee"
FEE_TM = "Time and materials"
FEE_USAGE = "Usage based"
FEE_RECURRING = "Recurring"
FEE_NOT_INCLUDED = "Not included"
FEE_TYPES = [FEE_FIXED, FEE_TM, FEE_USAGE, FEE_RECURRING, FEE_NOT_INCLUDED]
RECURRING_UNITS = {"per month": 1, "per quarter": 3, "per year": 12}

# Meeting plans: which columns a plan has.
PLAN_DECISIONS = "decisions"  # Meeting / Topics / Required decisions and outputs
PLAN_STRATEGY = "strategy"  # Session / Duration / Topics / Outputs
PLAN_TRAINING = "training"  # Session / Duration / Audience and topics / Expected outcome
PLAN_KINDS = {
    PLAN_DECISIONS: "Decision meetings",
    PLAN_STRATEGY: "Strategy sessions",
    PLAN_TRAINING: "Training sessions",
}

SYNC_DIRECTIONS = ["Into HubSpot", "From HubSpot", "Both ways"]
SYNC_CADENCES = ["Real time", "Every 15 minutes", "Every 30 minutes", "Hourly", "Every 4 hours", "Nightly", "Weekly", "On demand"]
COMPLEXITIES = [
    "Native connector",
    "Native connector plus configuration",
    "Middleware (Zapier, Make or similar)",
    "Custom integration",
]
OWNERS = ["SonaMation", "Client", "Joint"]
PRIORITIES = ["Must Have", "Should Have", "Nice to Have", "To Confirm"]
DATA_OWNERS = ["Client", "SonaMation"]
HUBS = ["Smart CRM", "Marketing Hub", "Sales Hub", "Service Hub", "Content Hub", "Data Hub", "Commerce Hub"]
TIERS = ["Free", "Starter", "Professional", "Enterprise"]
INVOICING_OPTIONS = [
    "Per milestone, on acceptance",
    "Monthly in arrears",
    "50% at signing, 50% on completion",
    "On completion",
]
DUE_TERMS = ["Due on receipt", "Net 15", "Net 30", "Net 45"]

# Sections that render only when switched on and filled in.
OPTIONAL_SECTIONS = {
    "scope_at_a_glance": "Scope at a Glance",
    "traceability": "Appendix: Requirements Traceability",
    "team": "Project Team",
    "risks": "Risk Register",
    "glossary": "Appendix: Glossary",
    "signatures": "Signatures",
}

# ---- Row shapes (key order = column order) --------------------------------------------

ROWS: dict[str, dict[str, Any]] = {
    "scope": {
        "id": "",
        "item": "",
        "status": SCOPE_IN,
        "quantity": "",
        "requirement_ids": "",
        "acceptance_criteria": "",
        "parent": "",
    },
    "fee_line": {
        "item": "",
        "basis": "",
        "type": FEE_FIXED,
        "hours": 0.0,
        "amount": 0.0,
        "bundled_amount": 0.0,
        "unit": "",
    },
    "session": {"session": "", "duration": "", "audience": "", "topics": "", "outputs": ""},
    "data_quality": {"issue": "", "treatment": "", "decision": "", "owner": "Client"},
    "schedule": {"cadence": "Every 30 minutes", "what": ""},
    "source_of_truth": {"system": "", "owns": ""},
    "requirement": {"id": "", "requirement": "", "priority": "To Confirm", "source": ""},
    "current_tool": {"name": "", "used_for": "", "problem": ""},
    "hub": {"hub": "Sales Hub", "tier": "Professional", "seats": 0.0},
    "timeline": {"phase": "", "owner": "SonaMation", "start_week": 0.0, "weeks": 0.0, "optional": False},
    "milestone": {"name": "", "week": 0.0, "evidence": ""},
    "installment": {"trigger": "", "percent": 0.0},
    "team": {"side": "SonaMation", "role": "", "name": "", "responsibilities": ""},
    "risk": {"risk": "", "mitigation": "", "owner": ""},
    "glossary": {"term": "", "definition": ""},
    "transcript": {"id": "", "title": "", "date": "", "text": ""},
}


def row(kind: str, **values: Any) -> dict[str, Any]:
    return {**copy.deepcopy(ROWS[kind]), **values}


# ---- Starter content, in the shape of SonaMation's standard SOW -------------------------

_MIGRATION_SESSIONS = [
    (
        "Source inventory and data audit",
        "Confirm included record types and volume; review sample problems; identify exports, source IDs, field owners and restricted data.",
    ),
    (
        "HubSpot data architecture",
        "Approve target objects, contact and company properties, associations, custom-object need, lifecycle fields and source-of-truth rules.",
    ),
    (
        "Mapping and deduplication rules",
        "Approve field mapping, normalization standards, duplicate hierarchy, survivor rules and treatment of records with weak identifiers.",
    ),
    (
        "Enrichment and exception policy",
        "Approve enrichment fields, confidence thresholds, usage-based charges and records to withhold or return for client cleanup.",
    ),
    (
        "Pilot validation and production import",
        "Review pilot results and exception counts; approve corrections, production import, post-import checks and final acceptance.",
    ),
]

_DATA_QUALITY = [
    (
        "Email username used as contact name",
        "Parse only when a reliable full name can be confirmed from approved source or enrichment data.",
        "Do not infer a legal name from an email username alone. Import with a flagged value, withhold, or return for client review.",
    ),
    (
        "All-uppercase, all-lowercase or extra-space names",
        "Trim whitespace and standardize capitalization, preserving approved exceptions.",
        "Acronyms, initials and intentional capitalization may require exception review.",
    ),
    (
        "Names stored as Last, First",
        "Parse into first and last name where the pattern is unambiguous.",
        "Suffixes, compound surnames and unclear comma usage require review.",
    ),
    (
        "First name only or company in the name field",
        "Use other reliable fields or enrichment results to propose a corrected identity.",
        "If identity remains ambiguous, withhold or import as an exception rather than fabricate a name.",
    ),
    (
        "Malformed or incomplete email and phone values",
        "Validate syntax, normalize complete phone numbers and separate invalid values from the import-ready set.",
        "Truncated numbers, scientific-notation conversions and incomplete domains cannot be reconstructed safely without a trusted source.",
    ),
    (
        "No email or phone",
        "Attempt enrichment from known name, employer, title and location when authorized.",
        "Enrichment coverage and accuracy are not guaranteed. Contacts without a reliable match require client disposition.",
    ),
    (
        "Potential duplicates",
        "Use source ID, exact normalized email, approved company-domain rules and normalized phone as strong identifiers; produce an exception list for weaker matches.",
        "Records will not be merged on name alone. Ambiguous merges require {{client}}'s approval.",
    ),
]

_STRATEGY_SESSIONS = [
    (
        "Sales process and CRM architecture",
        "Lifecycle definitions; lead-to-deal handoff; ownership; contacts, companies, deals and required associations; data standards.",
        "Approved process map, object model, lifecycle definitions, ownership rules and configuration backlog.",
    ),
    (
        "Prospecting and activity strategy",
        "Sales Workspace; lead object and stages; lead status; task queues; activity logging; email and calendar connection; sequences if licensed.",
        "Prospecting workflow, activity standards, task and sequence requirements and adoption measures.",
    ),
    (
        "Deal pipeline and forecasting",
        "Pipeline structure; stage definitions and exit criteria; required fields; lead-to-deal conversion; close-date and forecast-category practices.",
        "Configured pipeline requirements, stage governance, forecast rules and exception list.",
    ),
    (
        "Sales reporting and governance",
        "Rep and manager KPIs; pipeline health; activity consistency; stage conversion; deal velocity; forecast accuracy; dashboard roles.",
        "Dashboard design, report inventory, KPI definitions and ongoing data-governance responsibilities.",
    ),
    (
        "Quoting process",
        "Current quote workflow; products and line items; pricing and discounts; approvals; signatures; payments; quote status and ownership.",
        "Approved future-state quoting workflow, field and approval requirements and template content checklist.",
    ),
    (
        "Template and handoff design",
        "Quote-template layouts; brand and legal content; deal-to-quote data; quote-to-close handoff; downstream billing considerations.",
        "Approved template designs, mapping rules, build backlog, testing scenarios and user-acceptance criteria.",
    ),
]

_TRAINING_SESSIONS = [
    (
        "Sales Workspace and prospecting",
        "Sales representatives",
        "Navigation, leads, daily workspace, tasks, email and calendar logging, activities and prospecting standards.",
        "Representatives can find assigned work, complete outreach and log activity consistently.",
    ),
    (
        "Deal execution and forecasting",
        "Sales representatives and managers",
        "Create and update deals, satisfy stage requirements, maintain close dates, use forecast categories and identify stalled deals.",
        "Pipeline updates reflect the agreed process and support reliable forecasting.",
    ),
    (
        "Sales management and power user",
        "Sales leadership or RevOps",
        "Dashboards, coaching views, data-quality monitoring, permissions, pipeline settings, notifications and safe administration boundaries.",
        "Designated power users can manage routine changes and monitor adoption without destabilizing the system.",
    ),
    (
        "Quotes",
        "Sales team",
        "Select products, build line items, use the custom templates, route approvals, send and track quotes and address common errors.",
        "Sales users can create compliant quotes using the approved process and templates.",
    ),
]

_SCHEDULE = [
    (
        "Every 30 minutes",
        "Review in-scope records in [[source system]]; compare identifiers and modification timestamps with the stored sync state; create or update only the applicable HubSpot records and associations.",
    ),
    (
        "Every 4 hours",
        "Retrieve the agreed rolling date windows for high-volume data and upsert changed data into the approved HubSpot structure.",
    ),
    (
        "Nightly",
        "Run a broader reconciliation of all in-scope active records to catch missed changes, inactive records and mapping exceptions.",
    ),
    (
        "On demand",
        "Allow an authorized SonaMation administrator to rerun a failed job or start a scoped reconciliation when troubleshooting is required.",
    ),
]


def _blank_workstream(kind: str) -> dict[str, Any]:
    return {
        "id": "",
        "name": "",
        "kind": kind,
        "outcome": "",
        "key_quantities": "",
        "fee_text": "",
        "intro": "",
        "scope": [],
        "fee_lines": [],
        "meeting_plans": [],
        "data_quality": [],
        "blocks": [],
        "options": [],
        "integration": None,
    }


def _workstream_template(kind: str) -> dict[str, Any]:
    """A new workstream of ``kind`` with the reference SOW's starter content."""
    base = _blank_workstream(kind)
    if kind == KIND_MIGRATION:
        base.update(
            name="Data Migration, Deduplication and Cleanup",
            outcome="[[source system]] data migrated into a governed HubSpot data model, with deduplication and cleanup.",
            scope=[
                row(
                    "scope",
                    item="Migrate data from one source system, [[source system]], into HubSpot.",
                    quantity="1 source; approximately [[record volume]] records",
                ),
                row(
                    "scope",
                    item="Export the agreed source data and retain the source identifiers needed for traceability and matching.",
                ),
                row(
                    "scope",
                    item="Data cleanup and formatting: deterministic name cleanup, whitespace and capitalization normalization, field-format standardization and preparation for import.",
                    quantity="Up to [[cleanup hours]] hours",
                ),
                row(
                    "scope",
                    item="Design and create the required HubSpot properties and, where supported by the subscription and approved during architecture, custom objects and associations.",
                ),
                row(
                    "scope",
                    item="Map source fields to HubSpot objects, run a pilot import, validate record counts, property population and associations, and complete the production import after approval.",
                    acceptance_criteria="Pilot records reconcile to the approved source set.",
                ),
                row(
                    "scope",
                    item="Deduplicate source records and compare the migration set with existing HubSpot records using approved matching rules.",
                    acceptance_criteria="Duplicate rules applied; exception list reviewed by {{client}}.",
                ),
            ],
            meeting_plans=[
                {
                    "title": "Migration and Architecture Meetings",
                    "kind": PLAN_DECISIONS,
                    "sessions": [row("session", session=s, topics="", outputs=o) for s, o in _MIGRATION_SESSIONS],
                }
            ],
            data_quality=[row("data_quality", issue=i, treatment=t, decision=d) for i, t, d in _DATA_QUALITY],
            blocks=[
                {
                    "title": "Cleanup and Enrichment Controls",
                    "intro": "",
                    "items": [
                        "SonaMation will return candidate values for review before the production update.",
                        "{{client}} will approve the minimum confidence standard for accepting corrected or enriched values.",
                        "Third-party data sources may return no match, stale information or conflicting values. {{client}} decides whether enriched data may be lawfully stored and used for outreach.",
                        "Usage-based enrichment is excluded unless {{client}} authorizes the charge or a written maximum spend.",
                    ],
                }
            ],
            fee_lines=[
                row(
                    "fee_line",
                    item="Data migration, deduplication and cleanup",
                    basis="Fixed fee; includes five migration and architecture meetings, approximately [[record volume]] records and up to [[cleanup hours]] cleanup hours.",
                ),
            ],
        )
    elif kind == KIND_SETUP:
        base.update(
            name="HubSpot Setup and Training",
            outcome="HubSpot configured, documented and adopted by users and administrators.",
            intro="Exact features depend on {{client}}'s HubSpot subscription tier and enabled products.",
            scope=[
                row(
                    "scope",
                    item="CRM configuration for contacts, companies, users, teams, permissions, ownership and agreed default settings.",
                ),
                row(
                    "scope",
                    item="Deal-pipeline design, stage definitions, exit criteria, required properties, ownership rules and forecasting conventions.",
                    quantity="[[number]] pipeline(s)",
                ),
                row("scope", item="Custom property architecture aligned to the sales process and reporting requirements."),
                row(
                    "scope",
                    item="Baseline reporting and dashboard configuration using available HubSpot capabilities and agreed key performance indicators.",
                    quantity="Up to [[number]] dashboards",
                ),
                row("scope", item="Weekly progress and action-item emails."),
            ],
            meeting_plans=[
                {
                    "title": "Strategy Meeting Plan",
                    "kind": PLAN_STRATEGY,
                    "sessions": [
                        row("session", session=s, duration="Up to 1 hr", topics=t, outputs=o) for s, t, o in _STRATEGY_SESSIONS
                    ],
                },
                {
                    "title": "Training Meeting Plan",
                    "kind": PLAN_TRAINING,
                    "sessions": [
                        row("session", session=s, duration="Up to 45 min", audience=a, topics=t, outputs=o)
                        for s, a, t, o in _TRAINING_SESSIONS
                    ],
                },
            ],
            blocks=[
                {
                    "title": "Implementation Allowance",
                    "intro": "",
                    "items": [
                        "Up to [[allowance hours]] hours to customize framework assets or build new processes within the approved scope.",
                        "Work beyond the included allowance requires an approved change order.",
                    ],
                }
            ],
            fee_lines=[
                row(
                    "fee_line",
                    item="HubSpot setup and training",
                    basis="Fixed fee; includes six strategy meetings of up to one hour each, four training meetings and project management.",
                ),
            ],
        )
    elif kind == KIND_INTEGRATION:
        base.update(
            name="HubSpot [[source system]] Integration",
            outcome="[[source system]] data available in HubSpot, with controlled updates back where agreed.",
            scope=[
                row(
                    "scope",
                    item="Synchronize the agreed [[source system]] objects and fields into HubSpot, creating or updating records and associations using the agreed matching rules.",
                ),
                row(
                    "scope",
                    item="Testing of the agreed integration test cases in a test environment or an approved limited production test.",
                    acceptance_criteria="Agreed test cases pass.",
                ),
                row("scope", status=SCOPE_OUT, item="Synchronizing fields or objects not specifically listed in this SOW."),
                row("scope", status=SCOPE_OUT, item="Historical data cleanup or manual deduplication."),
                row("scope", status=SCOPE_OUT, item="Changes to the native connector itself."),
                row("scope", status=SCOPE_OUT, item="Custom user interfaces in HubSpot or [[source system]]."),
            ],
            integration={
                "system": "[[source system]]",
                "complexity": "Custom integration",
                "sync_areas": [
                    {
                        "name": "[[source system]] to HubSpot data synchronization",
                        "direction": "Into HubSpot",
                        "description": "The integration will synchronize the following data into HubSpot:",
                        "objects": [
                            {"object": "Company", "fields": ["Company name", "Address", "Source system identifier"]},
                            {
                                "object": "Contact",
                                "fields": ["Full name", "Email address", "Phone number", "Association to the company"],
                            },
                        ],
                    }
                ],
                "schedule": [row("schedule", cadence=c, what=w) for c, w in _SCHEDULE],
                "schedule_notes": "A change in [[source system]] updates HubSpot on the next successful sync run, subject to API availability, rate limits, permissions, record-matching rules and validation. The final polling windows, historical lookback and expected volumes will be confirmed during technical discovery.",
                "matching": "The integration will use available [[source system]] identifiers and agreed HubSpot identifiers to match records. Where reliable identifiers are unavailable, SonaMation and {{client}} will agree on the matching rule before synchronization is enabled.",
                "source_of_truth": [
                    row(
                        "source_of_truth",
                        system="[[source system]]",
                        owns="Operational and billing data synchronized into HubSpot.",
                    ),
                    row(
                        "source_of_truth",
                        system="HubSpot",
                        owns="Changes made in HubSpot that are specifically intended to update [[source system]].",
                    ),
                ],
                "risks": [
                    "Missing or inconsistent identifiers may prevent reliable record matching.",
                    "Duplicate or inconsistent existing data may require remediation outside this scope.",
                    "API rate limits, outages, authentication changes or vendor API changes may temporarily interrupt synchronization.",
                    "A native connector must not be configured to make conflicting updates to fields managed by this integration.",
                ],
            },
            fee_lines=[
                row("fee_line", item="Custom integration", basis="One-time fee."),
                row(
                    "fee_line",
                    item="Ongoing data sync",
                    basis="Recurring fee covering the server costs for the ongoing synchronization.",
                    type=FEE_RECURRING,
                    unit="per month",
                ),
            ],
        )
    else:
        base.update(scope=[row("scope")], fee_lines=[row("fee_line")])
    return base


DEFAULT_ASSUMPTIONS = [
    "{{client}}'s HubSpot subscriptions include the capabilities required for the approved design. Features unavailable in the subscribed tier will require a revised design or a subscription change.",
    "Third-party data and enrichment are best-effort and are not guaranteed to produce a match or a current, accurate value.",
    "{{client}} will provide stable identifiers or approve alternative matching rules before automated merges or synchronization are enabled.",
    "The required APIs, endpoints, objects, fields, permissions and rate limits are available during implementation and operation.",
    "Calendar dates will be finalized after kickoff and technical discovery. Delays in access, source delivery, approvals, user testing or vendor availability may move the schedule.",
]

DEFAULT_EXCLUSIONS = [
    "Manual record-by-record research or correction beyond the included cleanup allowance.",
    "Merging records based only on a name, company label or other weak identifier without {{client}}'s approval.",
    "Recovery of information that is absent, truncated, corrupted or converted incorrectly in the source data when no trusted source is available.",
    "Lead scoring, complex workflows, complex lists or segmentation, advanced attribution or custom reports beyond the baseline reporting scope.",
    "Additional pipelines, custom objects, templates, integrations, fields, historical synchronization or data sources not stated in this SOW.",
    "Software subscriptions, vendor usage charges, taxes and third-party consulting or development fees unless expressly listed in the pricing section.",
    "Ongoing managed services, production monitoring or post-launch support after the agreed implementation and validation period unless separately contracted.",
]

DEFAULT_SELLER_RESPONSIBILITIES = [
    "Facilitate the meetings, maintain the implementation backlog and provide weekly progress and action-item emails.",
    "Document the approved architecture, mappings, deduplication rules, exception policy, configuration decisions and integration source-of-truth rules.",
    "Perform the included configuration, cleanup, imports, integration development, testing and training described in this SOW.",
    "Provide exception lists and test results for {{client}}'s review and obtain approval before material production imports or synchronization changes.",
    "Protect unrelated existing records by using pilot imports, approved identifiers and scoped synchronization rules.",
]

DEFAULT_CLIENT_RESPONSIBILITIES = [
    "Provide administrative or otherwise sufficient access to HubSpot, the source systems, relevant APIs and any required test environment.",
    "Provide complete exports, current data dictionaries, user and team lists, roles, permissions, pipeline requirements and reporting priorities.",
    "Designate business and technical decision makers who can approve architecture, mappings, duplicate rules, integration behavior and user acceptance results.",
    "Review exception lists and decide whether ambiguous, invalid, incomplete or high-risk records are corrected, withheld or imported with a defined status.",
    "Confirm that {{client}} has the legal right and required consent to migrate, enrich, store and use the provided data.",
    "Maintain the required HubSpot and other vendor subscriptions, licenses, API entitlements and credentials.",
    "Complete user acceptance testing and provide consolidated feedback in time to support the agreed schedule.",
]

DEFAULT_CHANGE_CONTROL = (
    "A change order is required when requested work materially changes the included record types, volume, source systems, "
    "properties, custom objects, mappings, duplicate rules, templates, integration fields, business rules, synchronization "
    "behavior, meeting quantities or included-hour allowances. SonaMation will document the requested change, its impact on "
    "fees and timing, and revised acceptance criteria. Work on the changed scope begins after written approval by both parties."
)

DEFAULT_ACCEPTANCE = (
    "Each workstream will be accepted when the applicable deliverables and milestone evidence described in this SOW have been "
    "provided and {{client}} has completed the agreed review or user acceptance testing. Defects within the approved scope will "
    "be corrected. New requirements or preference changes are handled through change control."
)

DEFAULT_CONFIDENTIALITY = (
    "This Statement of Work and its pricing are confidential and intended only for {{client}}. They may not be shared with third "
    "parties without SonaMation's written consent."
)


def default_sow() -> dict[str, Any]:
    """A new SOW: SonaMation's standard text filled in, the deal-specific parts blank."""
    return {
        "schema_version": SCHEMA_VERSION,
        "status": STATUS_DRAFT,
        # ---- Cover ----
        "title": "HubSpot Implementation",
        "title_accent": "",
        "document_label": "Statement of Work",
        "client": {"company": "", "contact": "", "email": "", "phone": "", "address": ""},
        "seller": {"company": "SonaMation", "contact": "", "email": "", "phone": "", "address": ""},
        "prepared_date": "",
        "reference_number": "",
        "effective_date": "",
        "valid_until": "",
        "currency": "USD",
        "scope_summary": "",
        # ---- Executive summary ----
        "executive_summary": "",
        "current_tools": [],
        # ---- What the client bought ----
        "purchased": {"hubs": [], "package": "", "hours": 0.0, "source": "Entered by hand", "notes": ""},
        # ---- Workstreams and scope ----
        "workstreams": [],
        "exclusions": [row("scope", item=text, status=SCOPE_OUT) for text in DEFAULT_EXCLUSIONS],
        "requirements": [],
        "assumptions": list(DEFAULT_ASSUMPTIONS),
        # ---- Plan ----
        "timeline_intro": "",
        "timeline": [],
        "buffer_weeks": 1.0,
        "buffer_label": "Go-live validation and buffer",
        "milestones": [],
        # ---- Responsibilities ----
        "seller_responsibilities": list(DEFAULT_SELLER_RESPONSIBILITIES),
        "client_responsibilities": list(DEFAULT_CLIENT_RESPONSIBILITIES),
        "team": [],
        "risks": [],
        "glossary": [],
        # ---- Pricing and terms ----
        "bundle": {"applies": True, "label": "when purchased alongside onboarding"},
        "payment": {"installments": [], "invoicing": "", "due_terms": "", "notes": ""},
        "change_control": DEFAULT_CHANGE_CONTROL,
        "acceptance": DEFAULT_ACCEPTANCE,
        "confidentiality": DEFAULT_CONFIDENTIALITY,
        "clauses": default_clauses(),
        # ---- Inputs ----
        "transcripts": [],
        "sections": {key: True for key in OPTIONAL_SECTIONS},
    }


# ---- Helpers ------------------------------------------------------------------------------


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value != value:
        return ""
    return str(value).strip()


def num(value: Any) -> float:
    try:
        return float(str(value).replace(",", "").replace("$", "").strip() or 0)
    except (TypeError, ValueError):
        return 0.0


def same(value: Any) -> str:
    """Comparable form: case, spacing and punctuation don't make two texts different."""
    return " ".join(re.sub(r"[^\w\s]", " ", text(value).lower()).split())


def money(amount: float, currency: str = "USD") -> str:
    symbol = {"USD": "$", "CAD": "CA$", "MXN": "MX$", "EUR": "EUR ", "GBP": "GBP "}.get(currency, f"{currency} ")
    whole = abs(amount - round(amount)) < 0.005
    figure = f"{amount:,.0f}" if whole else f"{amount:,.2f}"
    return f"-{symbol}{figure[1:]}" if figure.startswith("-") else f"{symbol}{figure}"


def in_sentence(name: str) -> str:
    """A title-cased name as it reads mid-sentence: "Reports and Dashboard Upgrade" becomes
    "reports and dashboard upgrade", while names like HubSpot, BigTime or CRM keep their capitals."""
    return " ".join(w.lower() if w[:1].isupper() and w[1:].islower() else w for w in name.split(" "))


def fill(sow: dict[str, Any], value: str) -> str:
    """``value`` with ``{{tokens}}`` filled from the SOW (a missing one becomes a [[blank]])."""
    return render_clause(sow, value or "")


def lines(value: Any) -> list[str]:
    """A list of strings from a list or newline-separated text, blanks dropped."""
    items = value if isinstance(value, list) else text(value).splitlines()
    return [text(i) for i in items if text(i)]


def workstreams(sow: dict[str, Any]) -> list[dict[str, Any]]:
    """The workstreams with a stable ID each (W1, W2…) and their number in the document."""
    out = []
    used = {text(w.get("id")) for w in sow.get("workstreams") or [] if text(w.get("id"))}
    n = 0
    for i, w in enumerate(sow.get("workstreams") or []):
        w = {**_blank_workstream(w.get("kind") or KIND_GENERAL), **w} if isinstance(w, dict) else _blank_workstream(KIND_GENERAL)
        if not text(w.get("id")):
            n += 1
            while f"W{n}" in used:
                n += 1
            w["id"] = f"W{n}"
            used.add(w["id"])
        w["number"] = i + 1
        out.append(w)
    return out


_ID_RE = re.compile(r"^\s*([A-Za-z]+)\s*-\s*0*(\d+)\s*$")


def id_key(value: Any) -> str:
    m = _ID_RE.match(text(value))
    return f"{m.group(1).upper()}-{int(m.group(2))}" if m else text(value).upper()


def _number(rows: list[dict[str, Any]], prefix: str, used: set[int]) -> None:
    for r in rows:
        m = _ID_RE.match(text(r.get("id")))
        if m and m.group(1).upper() == prefix:
            used.add(int(m.group(2)))
    n = 0
    for r in rows:
        if text(r.get("id")):
            continue
        n += 1
        while n in used:
            n += 1
        used.add(n)
        r["id"] = f"{prefix}-{n}"


def numbered(sow: dict[str, Any]) -> dict[str, Any]:
    """A copy of the SOW with every workstream, scope item and requirement numbered
    (W-, S- and R-IDs that never change once given, so a change request can cite them)."""
    s = copy.deepcopy(sow)
    s["workstreams"] = workstreams(s)
    scope_rows = [r for w in s["workstreams"] for r in w.get("scope") or []] + list(s.get("exclusions") or [])
    _number([r for r in scope_rows if text(r.get("item"))], "S", set())
    _number([r for r in s.get("requirements") or [] if text(r.get("requirement"))], "R", set())
    for w in s["workstreams"]:
        w.pop("number", None)
    return s


def all_scope(sow: dict[str, Any]) -> list[dict[str, Any]]:
    """Every scope item with its workstream's ID and name (general exclusions have none)."""
    s = numbered(sow)
    out = []
    for w in workstreams(s):
        for r in w.get("scope") or []:
            if text(r.get("item")):
                out.append({**r, "workstream": w["id"], "workstream_name": text(w.get("name"))})
    for r in s.get("exclusions") or []:
        if text(r.get("item")):
            out.append({**r, "status": text(r.get("status")) or SCOPE_OUT, "workstream": "", "workstream_name": ""})
    return out


def scope_by_status(sow: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Scope at a Glance: every item in exactly one of the four buckets (unknown statuses count as In Scope)."""
    groups: dict[str, list[dict[str, Any]]] = {s: [] for s in SCOPE_STATUSES}
    for r in all_scope(sow):
        status = text(r.get("status"))
        groups[status if status in groups else SCOPE_IN].append(r)
    for w in workstreams(sow):
        for option in w.get("options") or []:
            if text(option.get("name")):
                groups[SCOPE_OPTIONAL].append(
                    {
                        "id": "",
                        "item": text(option.get("name")),
                        "status": SCOPE_OPTIONAL,
                        "quantity": "",
                        "workstream": w["id"],
                        "workstream_name": text(w.get("name")),
                    }
                )
    return groups


COVERAGE_LABELS = {
    SCOPE_IN: "Covered",
    SCOPE_OPTIONAL: "Available as add-on",
    SCOPE_CLIENT: "Client responsibility",
    SCOPE_OUT: "Excluded",
}
COVERAGE_NONE = "Not covered"


def requirement_coverage(sow: dict[str, Any]) -> list[dict[str, str]]:
    """Each requirement, the scope items that cite it in "Req. ID", and what that means.
    Only a requirement no item cites is a gap; one cited by an Out of Scope item was dealt with."""
    s = numbered(sow)
    scope = all_scope(s)
    out = []
    for req in s.get("requirements") or []:
        if not text(req.get("requirement")):
            continue
        rid = id_key(req.get("id"))
        linked = [r for r in scope if rid in {id_key(p) for p in text(r.get("requirement_ids")).split(",") if p.strip()}]
        statuses = {text(r.get("status")) or SCOPE_IN for r in linked}
        coverage = next(
            (COVERAGE_LABELS[st] for st in (SCOPE_IN, SCOPE_OPTIONAL, SCOPE_CLIENT, SCOPE_OUT) if st in statuses), COVERAGE_NONE
        )
        out.append(
            {
                "id": text(req.get("id")),
                "requirement": text(req.get("requirement")),
                "priority": text(req.get("priority")),
                "scope_items": ", ".join(text(r.get("id")) for r in linked),
                "coverage": coverage,
            }
        )
    return out


# ---- Pricing -------------------------------------------------------------------------------


def _line_amount_text(line: dict[str, Any], currency: str, bundle: bool) -> str:
    """The pricing table's Amount column, written the way the reference SOW does."""
    kind = text(line.get("type")) or FEE_FIXED
    amount, bundled = num(line.get("amount")), num(line.get("bundled_amount"))
    unit = text(line.get("unit"))
    hours = num(line.get("hours"))
    if kind == FEE_NOT_INCLUDED:
        return "Not included"
    if kind == FEE_USAGE:
        return f"{money(amount, currency)} {unit or 'per unit'}".strip()
    if kind == FEE_RECURRING:
        return f"{money(amount, currency)} {unit or 'per month'}"
    if kind == FEE_TM:
        return f"{money(amount, currency)} estimate" + (f" ({hours:g} hours)" if hours else "")
    if bundle and 0 < bundled < amount:
        return f"{money(amount, currency)} or {money(bundled, currency)} bundled"
    return f"{money(amount, currency)} one time" + (f" ({hours:g} hours)" if hours else "")


def _option_amount_text(option: dict[str, Any], currency: str, bundle: bool) -> str:
    price, bundled = num(option.get("price")), num(option.get("bundled_price"))
    if bundle and 0 < bundled < price:
        return f"{money(price, currency)} or {money(bundled, currency)} bundled"
    return f"{money(price, currency)} one time"


def pricing(sow: dict[str, Any]) -> dict[str, Any]:
    """Fees by workstream and the totals. One-time, recurring and usage-based money are
    never added together. Bundled prices apply when the bundle is on."""
    currency = text(sow.get("currency")) or "USD"
    bundle = bool((sow.get("bundle") or {}).get("applies"))
    groups = []
    core = core_standard = optional = 0.0
    recurring: dict[str, float] = {}
    usage: list[str] = []
    hours = 0.0
    for w in workstreams(sow):
        lines_out = []
        fee = 0.0
        for line in w.get("fee_lines") or []:
            if not text(line.get("item")):
                continue
            kind = text(line.get("type")) or FEE_FIXED
            amount, bundled = num(line.get("amount")), num(line.get("bundled_amount"))
            hours += num(line.get("hours"))
            if kind in (FEE_FIXED, FEE_TM):
                used = bundled if bundle and 0 < bundled < amount else amount
                core += used
                core_standard += amount
                fee += used
            elif kind == FEE_RECURRING:
                unit = text(line.get("unit")) or "per month"
                recurring[unit] = recurring.get(unit, 0.0) + amount
            elif kind == FEE_USAGE:
                usage.append(f"{text(line.get('item'))}: {money(amount, currency)} {text(line.get('unit')) or 'per unit'}")
            lines_out.append(
                {
                    "item": text(line.get("item")),
                    "basis": text(line.get("basis")),
                    "type": kind,
                    "amount_text": _line_amount_text(line, currency, bundle),
                    "optional": False,
                }
            )
        for option in w.get("options") or []:
            if not text(option.get("name")):
                continue
            price, bundled = num(option.get("price")), num(option.get("bundled_price"))
            optional += bundled if bundle and 0 < bundled < price else price
            lines_out.append(
                {
                    "item": text(option.get("name")),
                    "basis": text(option.get("basis")) or text(option.get("description")),
                    "type": "Optional",
                    "amount_text": _option_amount_text(option, currency, bundle),
                    "optional": True,
                }
            )
        groups.append({"workstream": w["id"], "number": w["number"], "name": text(w.get("name")), "fee": fee, "lines": lines_out})
    return {
        "currency": currency,
        "workstreams": groups,
        "core_total": core,
        "core_standard_total": core_standard,
        "bundle_saving": round(core_standard - core, 2),
        "optional_total": optional,
        "with_optional_total": core + optional,
        "recurring": recurring,
        "usage": usage,
        "hours": hours,
    }


def _recurring_text(recurring: dict[str, float], currency: str) -> str:
    return ", plus ".join(f"{money(v, currency)} {unit}" for unit, v in recurring.items() if v)


def investment_text(sow: dict[str, Any]) -> dict[str, str]:
    """The two totals boxes under the pricing table."""
    p = pricing(sow)
    currency = p["currency"]
    names = [f"{g['number']}" for g in p["workstreams"] if g["fee"]]
    which = ""
    if names:
        which = f" for Workstream{'s' if len(names) > 1 else ''} " + (
            ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
        )
    bundle = sow.get("bundle") or {}
    when = (
        f" {text(bundle.get('label'))}" if bundle.get("applies") and p["bundle_saving"] > 0 and text(bundle.get("label")) else ""
    )
    recurring = _recurring_text(p["recurring"], currency)
    core = f"{money(p['core_total'], currency)} one time{which}{when}" + (f", plus {recurring}" if recurring else "") + "."
    excluded = "Usage-based charges, software and vendor fees and applicable taxes are excluded from these totals."
    with_optional = ""
    if p["optional_total"]:
        with_optional = (
            f"{money(p['with_optional_total'], currency)} one time"
            + (f", plus {recurring}" if recurring else "")
            + f". {excluded}"
        )
    return {"core": core, "with_optional": with_optional, "excluded": excluded}


def workstream_fee_text(sow: dict[str, Any], w: dict[str, Any]) -> str:
    """The FEE box: the typed text, or one written from the workstream's fee lines."""
    if text(w.get("fee_text")):
        return text(w.get("fee_text"))
    currency = text(sow.get("currency")) or "USD"
    bundle = bool((sow.get("bundle") or {}).get("applies"))
    label = text((sow.get("bundle") or {}).get("label"))
    parts = []
    for line in w.get("fee_lines") or []:
        if not text(line.get("item")):
            continue
        kind = text(line.get("type")) or FEE_FIXED
        amount, bundled = num(line.get("amount")), num(line.get("bundled_amount"))
        item = text(line.get("item"))
        if kind == FEE_FIXED:
            sentence = f"The fixed fee for {in_sentence(item) if item else 'this workstream'} is {money(amount, currency)}"
            if bundle and 0 < bundled < amount:
                sentence += f", discounted to {money(bundled, currency)} {label}".rstrip()
            parts.append(sentence + ".")
        elif kind == FEE_TM:
            parts.append(
                f"{item} is billed on time and materials, estimated at {money(amount, currency)}"
                + (f" for {num(line.get('hours')):g} hours." if num(line.get("hours")) else ".")
            )
        elif kind == FEE_USAGE:
            parts.append(
                f"{item} is optional and billed separately at {money(amount, currency)} {text(line.get('unit')) or 'per unit'}."
            )
        elif kind == FEE_RECURRING:
            parts.append(
                f"A recurring {money(amount, currency)} {text(line.get('unit')) or 'per month'} fee covers {in_sentence(item)}."
            )
    return " ".join(parts)


def key_quantities(sow: dict[str, Any], w: dict[str, Any]) -> str:
    """The Scope Overview's Key Quantities: the typed text, or the fee, scope limits and meeting counts."""
    if text(w.get("key_quantities")):
        return text(w.get("key_quantities"))
    currency = text(sow.get("currency")) or "USD"
    bits = []
    fixed = [
        ln
        for ln in w.get("fee_lines") or []
        if text(ln.get("item")) and (text(ln.get("type")) or FEE_FIXED) == FEE_FIXED and num(ln.get("amount"))
    ]
    if fixed:
        bits.append(f"{money(sum(num(ln.get('amount')) for ln in fixed), currency)} fixed fee")
    for plan in w.get("meeting_plans") or []:
        n = len([s for s in plan.get("sessions") or [] if text(s.get("session"))])
        if n:
            what = re.sub(r"\s+plan$", "", text(plan.get("title")), flags=re.I).lower() or "meetings"
            bits.append(f"{n} {what if what.endswith('s') else what + 's'}")
    for r in w.get("scope") or []:
        if (text(r.get("status")) or SCOPE_IN) == SCOPE_IN and text(r.get("quantity")):
            bits.append(text(r.get("quantity")))
    integration = w.get("integration") or {}
    areas = [a for a in integration.get("sync_areas") or [] if text(a.get("name"))]
    if areas:
        bits.append(f"{len(areas)} synchronization area{'s' if len(areas) != 1 else ''}")
    return "; ".join(bits)


def scope_summary(sow: dict[str, Any]) -> str:
    """The cover's dark box: the typed text, or the workstreams named in one sentence."""
    if text(sow.get("scope_summary")):
        return text(sow.get("scope_summary"))
    names = [text(w.get("name")) for w in workstreams(sow) if text(w.get("name"))]
    if not names:
        return ""
    joined = names[0] if len(names) == 1 else "; ".join(names[:-1]) + "; and " + names[-1]
    return f"Scope includes: {joined}."


# ---- Timeline ------------------------------------------------------------------------------


def timeline_chart(sow: dict[str, Any]) -> dict[str, Any]:
    """Gantt bars in weeks from 1. A phase without a start week follows the ones before
    it; phases may overlap; the buffer follows the last phase."""
    bars = []
    cursor = 1.0
    for r in sow.get("timeline") or []:
        weeks = num(r.get("weeks"))
        if not text(r.get("phase")) or weeks <= 0:
            continue
        start = num(r.get("start_week")) or cursor
        owner = text(r.get("owner"))
        bars.append(
            {
                "phase": text(r.get("phase")),
                "start": start,
                "weeks": weeks,
                "owner": owner if owner in OWNERS else "SonaMation",
                "optional": bool(r.get("optional")),
                "buffer": False,
            }
        )
        cursor = max(cursor, start + weeks)
    buffer = num(sow.get("buffer_weeks"))
    if bars and buffer > 0:
        bars.append(
            {
                "phase": text(sow.get("buffer_label")) or "Validation and buffer",
                "start": cursor,
                "weeks": buffer,
                "owner": "Joint",
                "optional": False,
                "buffer": True,
            }
        )
        cursor += buffer
    markers = [
        {"name": text(m.get("name")), "week": num(m.get("week"))}
        for m in sow.get("milestones") or []
        if text(m.get("name")) and num(m.get("week")) > 0
    ]
    return {"bars": bars, "total_weeks": round(cursor - 1), "milestones": markers}


def draft_timeline(sow: dict[str, Any]) -> dict[str, Any]:
    """Draft phases and key milestones from the workstreams (only when none have weeks yet)."""
    s = copy.deepcopy(sow)
    if any(num(r.get("weeks")) > 0 for r in s.get("timeline") or []):
        return s
    ws = workstreams(s)
    kinds = {w.get("kind") for w in ws}
    phases: list[dict[str, Any]] = [row("timeline", phase="Kickoff and architecture", owner="Joint", start_week=1.0, weeks=2.0)]
    if KIND_MIGRATION in kinds:
        phases += [
            row("timeline", phase="Source export and data audit", owner="Client", start_week=1.0, weeks=3.0),
            row("timeline", phase="Deduplication rules and cleanup", owner="SonaMation", start_week=2.0, weeks=4.0),
        ]
    if KIND_SETUP in kinds:
        phases += [
            row("timeline", phase="Strategy sessions", owner="Joint", start_week=2.0, weeks=5.0),
            row("timeline", phase="HubSpot configuration", owner="SonaMation", start_week=5.0, weeks=5.0),
        ]
    if KIND_INTEGRATION in kinds:
        phases.append(row("timeline", phase="Integration design and build", owner="SonaMation", start_week=5.0, weeks=5.0))
    for w in ws:
        if w.get("options"):
            phases.append(
                row(
                    "timeline",
                    phase=f"Optional: {text(w['options'][0].get('name'))}",
                    owner="SonaMation",
                    start_week=7.0,
                    weeks=3.0,
                    optional=True,
                )
            )
    if KIND_MIGRATION in kinds:
        phases.append(row("timeline", phase="Pilot import and validation", owner="Joint", start_week=8.0, weeks=2.0))
    phases.append(row("timeline", phase="Training and user acceptance testing", owner="Client", start_week=9.0, weeks=2.0))
    s["timeline"] = [r for r in s.get("timeline") or [] if text(r.get("phase"))] + phases
    if not [m for m in s.get("milestones") or [] if text(m.get("name"))]:
        # Milestone weeks follow the drafted phases: the pilot ends with its phase, UAT readiness is when
        # testing starts, go-live is the last week.
        last = float(timeline_chart(s)["total_weeks"])
        pilot = next((num(r["start_week"]) + num(r["weeks"]) - 1 for r in phases if r["phase"].startswith("Pilot")), last - 2)
        ready = next((num(r["start_week"]) for r in phases if r["phase"].startswith("Training")), last - 2)
        ms = [
            row(
                "milestone",
                name="Architecture approved",
                week=2.0,
                evidence="Object and property model, mapping, deduplication rules and source-of-truth decisions approved.",
            )
        ]
        if KIND_MIGRATION in kinds:
            ms.append(
                row(
                    "milestone",
                    name="Pilot migration complete",
                    week=pilot,
                    evidence="Pilot records reconcile to the approved source set; mappings, associations and exception treatment are accepted.",
                )
            )
        if KIND_SETUP in kinds:
            ms.append(
                row(
                    "milestone",
                    name="HubSpot build ready for UAT",
                    week=ready,
                    evidence="Pipelines, dashboards and configuration are available for testing.",
                )
            )
        if KIND_INTEGRATION in kinds:
            ms.append(
                row(
                    "milestone",
                    name="Integration ready for UAT",
                    week=ready,
                    evidence="Agreed integration test cases pass in the test environment or an approved limited production test.",
                )
            )
        ms.append(
            row(
                "milestone",
                name="Go-live",
                week=last,
                evidence="Production data is validated, required users are trained, approved integrations are enabled and critical UAT issues are resolved.",
            )
        )
        s["milestones"] = ms
    if not text(s.get("timeline_intro")):
        total = timeline_chart(s)["total_weeks"]
        s["timeline_intro"] = (
            f"The schedule below is an indicative {total}-week implementation sequence. It assumes timely access, decisions and "
            f"approvals and may change after technical discovery. Overlap is intentional. The final week provides launch "
            f"validation and buffer for data-quality exceptions, user acceptance testing and vendor issues."
        )
    return s


# ---- Building the SOW ----------------------------------------------------------------------


def add_workstream(sow: dict[str, Any], kind: str, name: str = "") -> dict[str, Any]:
    """Append a workstream of ``kind`` with its starter content."""
    s = copy.deepcopy(sow)
    w = _workstream_template(kind if kind in KINDS else KIND_GENERAL)
    if name:
        w["name"] = name
    s["workstreams"] = [*(s.get("workstreams") or []), w]
    return numbered(s)


def is_migration(sow: dict[str, Any]) -> bool:
    return any(w.get("kind") == KIND_MIGRATION for w in workstreams(sow))


def payment_defined(sow: dict[str, Any]) -> bool:
    payment = sow.get("payment") or {}
    installments = [i for i in payment.get("installments") or [] if text(i.get("trigger"))]
    has_plan = bool(text(payment.get("invoicing"))) or (
        installments and abs(sum(num(i.get("percent")) for i in installments) - 100) < 0.01
    )
    return bool(has_plan and text(payment.get("due_terms")))


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


_SECTION_FIELDS = {"team": ("team",), "risks": ("risks",), "glossary": ("glossary",)}
_FIELD_LABELS = {
    "workstreams": "Workstreams",
    "exclusions": "General exclusions",
    "assumptions": "Assumptions",
    "seller_responsibilities": "SonaMation responsibilities",
    "client_responsibilities": "Client responsibilities",
    "executive_summary": "Executive summary",
    "scope_summary": "Cover scope summary",
    "change_control": "Change control",
    "acceptance": "Acceptance",
    "timeline_intro": "Timeline introduction",
}


def unfilled_blanks(sow: dict[str, Any]) -> dict[str, list[str]]:
    """``[[blanks]]`` still in the document, by part (switched-off sections, the clauses,
    which are checked on their own, and pasted transcripts are skipped)."""
    sections = sow.get("sections") or {}
    skip = {f for key, fields in _SECTION_FIELDS.items() if sections.get(key) is False for f in fields}
    skip |= {"sections", "status", "clauses", "transcripts", "purchased"}
    found: dict[str, list[str]] = {}
    for key, value in sow.items():
        if key in skip:
            continue
        if key == "workstreams":
            for w in workstreams(sow):
                label = f"Workstream {w['number']}" + (
                    f" ({text(w.get('name'))})" if text(w.get("name")) and "[[" not in text(w.get("name")) else ""
                )
                for s in _strings({k: v for k, v in w.items() if k != "number"}):
                    for blank in PLACEHOLDER_RE.findall(s):
                        if f"[[{blank}]]" not in found.setdefault(label, []):
                            found[label].append(f"[[{blank}]]")
            continue
        for s in _strings(value):
            for blank in PLACEHOLDER_RE.findall(s):
                label = _FIELD_LABELS.get(key, key.replace("_", " ").capitalize())
                if f"[[{blank}]]" not in found.setdefault(label, []):
                    found[label].append(f"[[{blank}]]")
    return found


def readiness_issues(sow: dict[str, Any]) -> list[str]:
    """What stops the SOW from being marked "Ready to send" (every one must be fixed)."""
    issues = []
    if not payment_defined(sow):
        issues.append("Payment schedule: set the installments (adding up to 100%) or how invoices are raised, and the due terms.")
    if is_migration(sow) and not any(
        text(r.get("issue")) for w in workstreams(sow) if w.get("kind") == KIND_MIGRATION for r in w.get("data_quality") or []
    ):
        issues.append("This SOW includes a data migration: list at least one data-quality issue, its treatment and who decides.")
    for label, blanks in unfilled_blanks(sow).items():
        issues.append(f"{label}: fill in {', '.join(blanks)}.")
    for title, blanks in clause_blanks(sow).items():
        issues.append(f"Terms - {title}: fill in {', '.join(blanks)}.")
    return issues


def is_ready(sow: dict[str, Any]) -> bool:
    return text(sow.get("status")) == STATUS_READY and not readiness_issues(sow)


def warnings(sow: dict[str, Any]) -> list[str]:
    """Gaps a client would ask about. None of these block the PDF or sending."""
    out = []
    if not text((sow.get("client") or {}).get("company")):
        out.append("Client company name is blank.")
    if not text(sow.get("executive_summary")):
        out.append("Executive summary is blank.")
    ws = workstreams(sow)
    if not ws:
        out.append("No workstreams yet: the SOW is organized by workstream.")
    for w in ws:
        name = f"Workstream {w['number']}"
        if not any(text(r.get("item")) and (text(r.get("status")) or SCOPE_IN) == SCOPE_IN for r in w.get("scope") or []):
            out.append(f"{name}: nothing is listed as included scope.")
        if not any(text(ln.get("item")) for ln in w.get("fee_lines") or []):
            out.append(f"{name}: no fee lines, so it has no price.")
    groups = scope_by_status(sow)
    if not groups[SCOPE_OUT]:
        out.append("Nothing is listed as out of scope. Listing exclusions explicitly prevents most scope disputes.")
    gaps = [r["id"] for r in requirement_coverage(sow) if r["coverage"] == COVERAGE_NONE]
    if gaps:
        out.append(f"Requirements not addressed by any scope item: {', '.join(gaps)}.")
    if ws and pricing(sow)["core_total"] <= 0:
        out.append("The core one-time total is $0: add the fee amounts in each workstream.")
    if not timeline_chart(sow)["bars"]:
        out.append("No timeline yet: give the phases a length in weeks.")
    missing = [text(m.get("name")) for m in sow.get("milestones") or [] if text(m.get("name")) and not text(m.get("evidence"))]
    if missing:
        out.append(f"Milestones without acceptance evidence: {', '.join(missing)}.")
    return out


# ---- Starting from the Proposal & SOW Builder ------------------------------------------------

_KIND_PATTERNS = (
    (KIND_MIGRATION, re.compile(r"migrat|import|data clean|dedup", re.I)),
    (KIND_INTEGRATION, re.compile(r"integrat|sync|connector|api\b", re.I)),
    (KIND_SETUP, re.compile(r"setup|set up|onboard|config|training|implementation|hub\b", re.I)),
)


def kind_for(name: str) -> str:
    for kind, pattern in _KIND_PATTERNS:
        if pattern.search(name or ""):
            return kind
    return KIND_GENERAL


def from_proposal(proposal: dict[str, Any], base: dict[str, Any] | None = None) -> dict[str, Any]:
    """A SOW built from a Proposal & SOW Builder document (domain form, labelled columns):
    workstreams from the scope's "Workstream" column, milestone fees as fee lines,
    requirements, responsibilities, timeline, risks and terms carried over."""
    s = copy.deepcopy(base) if base else default_sow()
    for key in ("title", "reference_number", "effective_date", "valid_until", "currency", "executive_summary"):
        if text(proposal.get(key)):
            s[key] = text(proposal.get(key))
    for party in ("client", "seller"):
        for k, v in (proposal.get(party) or {}).items():
            if text(v) and k in s[party]:
                s[party][k] = text(v)
    by_name: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    def ws_for(name: str) -> dict[str, Any]:
        key = same(name) or "general"
        if key not in by_name:
            w = _blank_workstream(kind_for(name))
            w["name"] = name or "General"
            by_name[key] = w
            order.append(key)
        return by_name[key]

    exclusions = []
    for r in proposal.get("scope") or []:
        item = text(r.get("Item"))
        if not item:
            continue
        status = text(r.get("Status")) or SCOPE_IN
        new = row(
            "scope",
            id=text(r.get("ID")),
            item=item,
            status=status if status in SCOPE_STATUSES else SCOPE_IN,
            quantity=text(r.get("Quantity / Limit")),
            requirement_ids=text(r.get("Req. ID")),
            acceptance_criteria=text(r.get("Acceptance Criteria")),
        )
        workstream = text(r.get("Workstream"))
        if status == SCOPE_OUT and not workstream:
            exclusions.append(new)
        else:
            ws_for(workstream)["scope"].append(new)
    for m in proposal.get("milestones") or []:
        if not text(m.get("Milestone")):
            continue
        w = ws_for(text(m.get("Workstream / Phase")))
        if num(m.get("Fee")) or text(m.get("Fee Basis")):
            w["fee_lines"].append(
                row(
                    "fee_line",
                    item=text(m.get("Milestone")),
                    basis=text(m.get("Fee Basis")) or text(m.get("Deliverables")),
                    amount=num(m.get("Fee")),
                )
            )
        if text(m.get("Acceptance Evidence")):
            s["milestones"].append(row("milestone", name=text(m.get("Milestone")), evidence=text(m.get("Acceptance Evidence"))))
    for r in proposal.get("recurring_fees") or []:
        if text(r.get("Service")):
            cadence = {"Monthly": "per month", "Quarterly": "per quarter", "Per Year": "per year"}.get(
                text(r.get("Cadence")), "per month"
            )
            ws_for("General")["fee_lines"].append(
                row(
                    "fee_line",
                    item=text(r.get("Service")),
                    basis=text(r.get("Includes")),
                    type=FEE_RECURRING,
                    amount=num(r.get("Amount")),
                    unit=cadence,
                )
            )
    for a in proposal.get("addons") or []:
        if text(a.get("Service")) and a.get("Add to Total") is not True:
            ws = ws_for("General")
            ws["options"].append(
                {
                    "name": text(a.get("Service")),
                    "description": text(a.get("Includes")),
                    "basis": "",
                    "price": num(a.get("Cost")),
                    "bundled_price": 0.0,
                    "items": [],
                }
            )
    s["workstreams"] = [by_name[k] for k in order if by_name[k]["scope"] or by_name[k]["fee_lines"] or by_name[k]["options"]]
    if exclusions:
        known = {same(r["item"]) for r in s["exclusions"]}
        s["exclusions"] += [r for r in exclusions if same(r["item"]) not in known]
    s["requirements"] = [
        row(
            "requirement",
            id=text(r.get("ID")),
            requirement=text(r.get("Requirement")),
            priority=text(r.get("Priority")) or "To Confirm",
            source=text(r.get("Source")),
        )
        for r in proposal.get("requirements") or []
        if text(r.get("Requirement"))
    ]
    for key, src in (
        ("client_responsibilities", "client_responsibilities"),
        ("seller_responsibilities", "vendor_responsibilities"),
    ):
        items = [text(r.get("Responsibility")) for r in proposal.get(src) or [] if text(r.get("Responsibility"))]
        if items:
            s[key] = items
    assumptions = [text(r.get("Assumption")) for r in proposal.get("assumptions") or [] if text(r.get("Assumption"))]
    if assumptions:
        s["assumptions"] = assumptions
    s["timeline"] = [
        row(
            "timeline",
            phase=text(r.get("Phase / Milestone")),
            start_week=num(r.get("Start Week")),
            weeks=num(r.get("Duration (Weeks)")),
        )
        for r in proposal.get("timeline") or []
        if text(r.get("Phase / Milestone"))
    ]
    if proposal.get("timeline_buffer_weeks") is not None:
        s["buffer_weeks"] = num(proposal.get("timeline_buffer_weeks"))
    s["team"] = [
        row(
            "team",
            side=text(r.get("Side")) or "SonaMation",
            role=text(r.get("Role")),
            name=text(r.get("Name")),
            responsibilities=text(r.get("Responsibilities")),
        )
        for r in proposal.get("team") or []
        if text(r.get("Role")) or text(r.get("Name"))
    ]
    s["risks"] = [
        row("risk", risk=text(r.get("Risk")), mitigation=text(r.get("Mitigation")), owner=text(r.get("Owner")))
        for r in proposal.get("risks") or []
        if text(r.get("Risk"))
    ]
    s["glossary"] = [
        row("glossary", term=text(r.get("Term")), definition=text(r.get("Definition")))
        for r in proposal.get("glossary") or []
        if text(r.get("Term"))
    ]
    migration_dq = [
        row(
            "data_quality",
            issue=text(r.get("Issue")),
            decision=text(r.get("Risk if Not Resolved")),
            owner=text(r.get("Owner")) or "Client",
        )
        for r in proposal.get("data_quality") or []
        if text(r.get("Issue"))
    ]
    if migration_dq:
        target = next((w for w in s["workstreams"] if w["kind"] == KIND_MIGRATION), None)
        if target is not None:
            target["data_quality"] = migration_dq
    schedule = proposal.get("payment_schedule") or {}
    s["payment"].update({k: text(schedule.get(k)) for k in ("invoicing", "due_terms", "notes") if text(schedule.get(k))})
    if proposal.get("clauses"):
        s["clauses"] = copy.deepcopy(proposal["clauses"])
    for key, src in (
        ("change_control", "change_process"),
        ("acceptance", "acceptance_process"),
        ("confidentiality", "confidentiality"),
    ):
        if text(proposal.get(src)):
            s[key] = text(proposal.get(src))
    return numbered(s)


# ---- JSON ------------------------------------------------------------------------------------


def from_json(raw: str | bytes) -> dict[str, Any]:
    """Load a saved SOW; missing keys fall back to the defaults."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("A SOW file must contain a JSON object.")
    merged = default_sow()
    for key, value in data.items():
        if key in ("client", "seller", "purchased", "bundle", "payment", "sections") and isinstance(value, dict):
            merged[key].update(value)
        elif key in merged:
            merged[key] = value
    return merged
