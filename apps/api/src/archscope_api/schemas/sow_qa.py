"""SOW QA contract: the Statement of Work prototype for the HubSpot marketplace app.

The domain document (archscope_domain.sow_qa) already uses snake_case keys,
so these models mirror it one to one; only the terms (clauses) are converted,
because the shared clause library keeps its label-keyed rows.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from archscope_domain import sow_qa as sq
from archscope_domain import sow_qa_transcript as st

from .base import ApiModel
from .proposal import ClauseRow, Party, ProposalDocument

ScopeStatus = Literal["In Scope", "Out of Scope", "Optional Add-on", "Client Responsibility"]
WorkstreamKind = Literal["migration", "setup", "integration", "general"]
FeeType = Literal["Fixed fee", "Time and materials", "Usage based", "Recurring", "Not included"]
PlanKind = Literal["decisions", "strategy", "training"]
Direction = Literal["Into HubSpot", "From HubSpot", "Both ways"]
Owner = Literal["SonaMation", "Client", "Joint"]
Priority = Literal["Must Have", "Should Have", "Nice to Have", "To Confirm"]
DataOwner = Literal["Client", "SonaMation"]
Status = Literal["Draft", "Ready to send"]
SuggestionTarget = Literal[
    "executive_summary",
    "current_tool",
    "purchased_hub",
    "purchased_hours",
    "workstream",
    "scope_item",
    "exclusion",
    "requirement",
    "assumption",
    "client_responsibility",
    "training_session",
    "integration",
    "data_quality",
]


class ScopeItem(ApiModel):
    id: str = Field("", description="S-N, given automatically and never changed.")
    item: str = ""
    status: ScopeStatus = "In Scope"
    quantity: str = Field("", description="The limit, e.g. 'Up to 15 hours' or 'Approximately 10,000 records'.")
    requirement_ids: str = Field("", description="Requirements this item addresses, e.g. 'R-1, R-3'.")
    acceptance_criteria: str = ""
    parent: str = Field("", description="The S-ID of the deliverable this item belongs to.")


class FeeLine(ApiModel):
    item: str = ""
    basis: str = Field("", description="What the fee covers, as printed in the pricing table.")
    type: FeeType = "Fixed fee"
    hours: float = Field(0.0, ge=0)
    amount: float = Field(0.0, ge=0)
    bundled_amount: float = Field(0.0, ge=0, description="The price when the bundle applies; 0 = no bundle price.")
    unit: str = Field("", description="Usage based: e.g. 'per contact found'. Recurring: per month / per quarter / per year.")


class Session(ApiModel):
    session: str = ""
    duration: str = ""
    audience: str = Field("", description="Training sessions: the role or team.")
    topics: str = ""
    outputs: str = Field("", description="Outputs, required decisions or the expected outcome.")


class MeetingPlan(ApiModel):
    title: str = ""
    kind: PlanKind = "strategy"
    sessions: list[Session] = Field(default_factory=list)


class SowDataQualityRow(ApiModel):
    issue: str = ""
    treatment: str = ""
    decision: str = Field("", description="The risk, or the decision the client must make.")
    owner: DataOwner = "Client"


class Block(ApiModel):
    title: str = ""
    intro: str = ""
    items: list[str] = Field(default_factory=list)


class OptionalUpgrade(ApiModel):
    name: str = ""
    description: str = ""
    basis: str = Field("", description="The fee basis in the pricing table (the description when blank).")
    price: float = Field(0.0, ge=0)
    bundled_price: float = Field(0.0, ge=0)
    items: list[str] = Field(default_factory=list)


class SyncObject(ApiModel):
    object: str = ""
    fields: list[str] = Field(default_factory=list)


class SyncArea(ApiModel):
    name: str = ""
    direction: Direction = "Into HubSpot"
    description: str = ""
    objects: list[SyncObject] = Field(default_factory=list)


class ScheduleRow(ApiModel):
    cadence: str = ""
    what: str = ""


class SourceOfTruth(ApiModel):
    system: str = ""
    owns: str = ""


class Integration(ApiModel):
    system: str = ""
    complexity: str = ""
    sync_areas: list[SyncArea] = Field(default_factory=list)
    schedule: list[ScheduleRow] = Field(default_factory=list)
    schedule_notes: str = ""
    matching: str = ""
    source_of_truth: list[SourceOfTruth] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class SowWorkstream(ApiModel):
    id: str = Field("", description="W-N, given automatically.")
    name: str = ""
    kind: WorkstreamKind = "general"
    outcome: str = Field("", description="The Scope Overview's primary outcome.")
    key_quantities: str = Field(
        "", description="The Scope Overview's key quantities; written from the fees, limits and meetings when blank."
    )
    fee_text: str = Field("", description="The FEE box; written from the fee lines when blank.")
    intro: str = ""
    scope: list[ScopeItem] = Field(default_factory=list)
    fee_lines: list[FeeLine] = Field(default_factory=list)
    meeting_plans: list[MeetingPlan] = Field(default_factory=list)
    data_quality: list[SowDataQualityRow] = Field(default_factory=list)
    blocks: list[Block] = Field(default_factory=list)
    options: list[OptionalUpgrade] = Field(default_factory=list)
    integration: Integration | None = None


class Requirement(ApiModel):
    id: str = ""
    requirement: str = ""
    priority: Priority = "To Confirm"
    source: str = ""


class CurrentTool(ApiModel):
    name: str = ""
    used_for: str = ""
    problem: str = ""


class HubRow(ApiModel):
    hub: str = ""
    tier: str = ""
    seats: float = Field(0.0, ge=0)


class Purchased(ApiModel):
    hubs: list[HubRow] = Field(default_factory=list)
    package: str = Field("", description="The onboarding package bought, e.g. 'Sales Hub Professional onboarding'.")
    hours: float = Field(0.0, ge=0, description="Implementation hours bought.")
    source: str = "Entered by hand"
    notes: str = ""


class SowTimelineRow(ApiModel):
    phase: str = ""
    owner: Owner = "SonaMation"
    start_week: float = Field(0.0, ge=0, description="0 = right after the phases before it.")
    weeks: float = Field(0.0, ge=0)
    optional: bool = False


class Milestone(ApiModel):
    name: str = ""
    week: float = Field(0.0, ge=0)
    evidence: str = ""


class Installment(ApiModel):
    trigger: str = ""
    percent: float = Field(0.0, ge=0, le=100)


class Payment(ApiModel):
    installments: list[Installment] = Field(default_factory=list)
    invoicing: str = ""
    due_terms: str = ""
    notes: str = ""


class Bundle(ApiModel):
    applies: bool = True
    label: str = ""


class SowTeamRow(ApiModel):
    side: str = "SonaMation"
    role: str = ""
    name: str = ""
    responsibilities: str = ""


class SowRiskRow(ApiModel):
    risk: str = ""
    mitigation: str = ""
    owner: str = ""


class GlossaryRow(ApiModel):
    term: str = ""
    definition: str = ""


class Transcript(ApiModel):
    id: str = ""
    title: str = ""
    date: str = ""
    text: str = Field("", max_length=st.MAX_TRANSCRIPT_CHARS)


class SowDocument(ApiModel):
    """A complete SOW. Start from ``GET /sow-qa/default``."""

    schema_version: int = sq.SCHEMA_VERSION
    status: Status = "Draft"
    title: str = ""
    title_accent: str = Field("", description="The cover title's second line, printed in teal.")
    document_label: str = "Statement of Work"
    client: Party = Field(default_factory=Party)
    seller: Party = Field(default_factory=Party)
    prepared_date: str = ""
    reference_number: str = ""
    effective_date: str = ""
    valid_until: str = ""
    currency: str = Field("USD", min_length=3, max_length=3)
    scope_summary: str = Field("", description="The cover's dark box; written from the workstreams when blank.")
    executive_summary: str = ""
    current_tools: list[CurrentTool] = Field(default_factory=list)
    purchased: Purchased = Field(default_factory=Purchased)
    workstreams: list[SowWorkstream] = Field(default_factory=list)
    exclusions: list[ScopeItem] = Field(
        default_factory=list, description="General exclusions (Out of Scope items without a workstream)."
    )
    requirements: list[Requirement] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    timeline_intro: str = ""
    timeline: list[SowTimelineRow] = Field(default_factory=list)
    buffer_weeks: float = Field(0.0, ge=0)
    buffer_label: str = ""
    milestones: list[Milestone] = Field(default_factory=list)
    seller_responsibilities: list[str] = Field(default_factory=list)
    client_responsibilities: list[str] = Field(default_factory=list)
    team: list[SowTeamRow] = Field(default_factory=list)
    risks: list[SowRiskRow] = Field(default_factory=list)
    glossary: list[GlossaryRow] = Field(default_factory=list)
    bundle: Bundle = Field(default_factory=Bundle)
    payment: Payment = Field(default_factory=Payment)
    change_control: str = ""
    acceptance: str = ""
    confidentiality: str = ""
    clauses: list[ClauseRow] = Field(default_factory=list)
    transcripts: list[Transcript] = Field(default_factory=list)
    sections: dict[str, bool] = Field(default_factory=dict, description=f"Optional sections: {', '.join(sq.OPTIONAL_SECTIONS)}.")

    def to_domain(self) -> dict[str, Any]:
        doc = self.model_dump()
        doc["clauses"] = [c.to_row() for c in self.clauses]
        return doc

    @classmethod
    def from_domain(cls, sow: dict[str, Any]) -> SowDocument:
        data = dict(sow)
        data["clauses"] = [ClauseRow.from_row(c) if "Title" in c or "Body" in c else c for c in sow.get("clauses") or []]
        return cls.model_validate(data)


# ---- requests ------------------------------------------------------------------------------


class SowRequest(ApiModel):
    sow: SowDocument


class AddWorkstreamRequest(ApiModel):
    sow: SowDocument
    kind: WorkstreamKind
    name: str = ""


class FromProposalRequest(ApiModel):
    sow: SowDocument
    proposal: ProposalDocument


class SuggestRequest(ApiModel):
    sow: SowDocument
    use_ai: bool = Field(True, description="Ask the workspace's AI model when one is set up; keyword detection otherwise.")


class TranscriptSuggestion(ApiModel):
    id: str = ""
    target: SuggestionTarget
    label: str = ""
    value: Any = Field(description="A string, a number, or an object whose shape depends on the target.")
    evidence: str = Field("", description="The transcript sentence the suggestion comes from.")
    source: Literal["Detected", "AI"] = "Detected"


class SuggestResponse(ApiModel):
    suggestions: list[TranscriptSuggestion]
    source: Literal["Detected", "AI"]
    model: str = ""
    note: str = ""


class ApplySuggestionsRequest(ApiModel):
    sow: SowDocument
    suggestions: list[TranscriptSuggestion]


class ApplySuggestionsResponse(ApiModel):
    sow: SowDocument
    changed: list[str]


# ---- analysis ------------------------------------------------------------------------------


class PricingLine(ApiModel):
    item: str
    basis: str
    type: str
    amount_text: str
    optional: bool


class WorkstreamPricing(ApiModel):
    workstream: str
    number: int
    name: str
    fee: float
    lines: list[PricingLine]


class SowPricing(ApiModel):
    currency: str
    workstreams: list[WorkstreamPricing]
    core_total: float
    core_standard_total: float
    bundle_saving: float
    optional_total: float
    with_optional_total: float
    recurring: dict[str, float]
    usage: list[str]
    hours: float


class Investment(ApiModel):
    core: str
    with_optional: str
    excluded: str


class WorkstreamSummary(ApiModel):
    id: str
    number: int
    name: str
    kind: WorkstreamKind
    fee_text: str
    key_quantities: str
    sessions: int


class GlanceItem(ApiModel):
    id: str
    item: str
    status: str
    quantity: str
    workstream: str
    workstream_name: str


class Coverage(ApiModel):
    id: str
    requirement: str
    priority: str
    scope_items: str
    coverage: str


class GanttBar(ApiModel):
    phase: str
    start: float
    weeks: float
    owner: Owner
    optional: bool
    buffer: bool


class GanttMilestone(ApiModel):
    name: str
    week: float


class Gantt(ApiModel):
    bars: list[GanttBar]
    total_weeks: int
    milestones: list[GanttMilestone]


class SowAnalysis(ApiModel):
    pricing: SowPricing
    investment: Investment
    workstreams: list[WorkstreamSummary]
    scope_by_status: dict[str, list[GlanceItem]]
    coverage: list[Coverage]
    timeline: Gantt
    scope_summary: str
    warnings: list[str]
    readiness: list[str]
    is_migration: bool
