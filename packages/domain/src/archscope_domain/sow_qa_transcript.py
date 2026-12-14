"""SOW QA: suggestions from pasted call transcripts.

The seller pastes the text of discovery or scoping calls; this module turns it
into suggestions for the SOW's fields (current tools, the HubSpot hubs bought,
workstreams, record volumes, integrations, training audiences, requirements,
assumptions, exclusions…), each with the sentence it came from. Nothing is
applied until the seller ticks it, and applying only fills blanks or adds rows
the SOW doesn't have (:func:`apply_suggestions`).

Two sources, same suggestion shape:

- :func:`detect` reads the transcript with plain rules (named tools, hub and
  tier names, record counts, sync wording, training roles, "we need" sentences).
  It needs no AI, so it always works.
- :func:`ask_model` asks the workspace's AI model (Claude or Gemini client,
  passed in by duck typing) for the same suggestions, including a drafted
  executive summary; :func:`parse_model` keeps only well-formed ones.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Callable, Sequence
from typing import Any

from archscope_domain import sow_qa as sq

# What a suggestion can fill.
TARGETS = {
    "executive_summary": "Executive summary",
    "current_tool": "Current tool",
    "purchased_hub": "HubSpot hub bought",
    "purchased_hours": "Hours bought",
    "workstream": "Workstream",
    "scope_item": "Included scope",
    "exclusion": "Exclusion",
    "requirement": "Requirement",
    "assumption": "Assumption",
    "client_responsibility": "Client responsibility",
    "training_session": "Training session",
    "integration": "Integration",
    "data_quality": "Data-quality issue",
}

MAX_TRANSCRIPT_CHARS = 120_000
_MAX_PER_TARGET = 8
_IDENTITY = {
    "current_tool": ("name",),
    "purchased_hub": ("hub",),
    "workstream": ("kind",),
    "integration": ("system",),
    "training_session": ("audience",),
}

KNOWN_TOOLS = [
    "Salesforce",
    "Pipedrive",
    "Zoho",
    "Microsoft Dynamics",
    "Dynamics 365",
    "4Degrees",
    "BigTime",
    "QuickBooks",
    "Xero",
    "NetSuite",
    "Sage",
    "Mailchimp",
    "Marketo",
    "Pardot",
    "Account Engagement",
    "ActiveCampaign",
    "Constant Contact",
    "Keap",
    "Outreach",
    "Salesloft",
    "Apollo",
    "ZoomInfo",
    "Clay",
    "LinkedIn Sales Navigator",
    "Gong",
    "Zendesk",
    "Intercom",
    "Freshdesk",
    "Freshsales",
    "Shopify",
    "WooCommerce",
    "Stripe",
    "Chargebee",
    "DocuSign",
    "PandaDoc",
    "Calendly",
    "Aircall",
    "RingCentral",
    "Slack",
    "Microsoft Teams",
    "Zoom",
    "Monday.com",
    "Asana",
    "Jira",
    "Airtable",
    "Notion",
    "Google Sheets",
    "Excel",
    "Copper",
    "Close",
    "Insightly",
    "Act!",
    "Bullhorn",
    "Procore",
    "ServiceTitan",
    "Veeva",
    "WordPress",
    "Webflow",
    "Wix",
    "Squarespace",
]

_HUB_RE = re.compile(
    r"\b(Marketing|Sales|Service|Content|CMS|Operations|Ops|Data|Commerce)\s+Hub\b(?:\s+(Starter|Pro(?:fessional)?|Enterprise))?",
    re.I,
)
_SMART_CRM_RE = re.compile(r"\bSmart CRM\b", re.I)
_VOLUME_RE = re.compile(
    r"\b(?:about|around|roughly|approximately|approx\.?|over|nearly|maybe|close to)?\s*(\d[\d,.]*)\s*(k|thousand|million|m)?\s+"
    r"(records|contacts|companies|accounts|deals|tickets|rows|leads|customers)\b",
    re.I,
)
_HOURS_RE = re.compile(r"\b(\d{1,4})\s*(?:hours|hrs|hour)\b", re.I)
_HOURS_CONTEXT = re.compile(r"onboard|package|block|bought|purchas|included|allowance|bank|retainer|budget", re.I)
_USERS_RE = re.compile(r"\b(\d{1,5})\s+(users|seats|reps|sales reps|agents|licen[cs]es)\b", re.I)
_MIGRATION_RE = re.compile(
    r"\bmigrat\w*|\bimport(?:ing)?\b.{0,40}\b(data|contacts|records)|move (?:all )?(?:of )?(?:our|the|their) data", re.I
)
_INTEGRATION_RE = re.compile(r"\bintegrat\w*|\bsync\w*|\bconnect(?:ion|or)?\b", re.I)
_SETUP_RE = re.compile(r"\bonboarding\b|\bset ?up\b|\bimplement\w*|\bpipelines?\b|\bconfigur\w*", re.I)
_TRAINING_RE = re.compile(r"\btrain\w*", re.I)
_ROLES = [
    ("Sales representatives", re.compile(r"\b(sales )?reps?\b|sales team|account executives|\bAEs?\b|\bSDRs?\b|\bBDRs?\b", re.I)),
    ("Sales managers", re.compile(r"sales (managers?|leadership|leaders)|\bmanagers\b", re.I)),
    ("Administrators", re.compile(r"\badmins?\b|administrators?|power users?|rev ?ops|ops team", re.I)),
    ("Marketing team", re.compile(r"marketing team|marketers", re.I)),
    ("Service team", re.compile(r"service team|support team|support agents|customer success", re.I)),
]
_NEED_RE = re.compile(
    r"\b(we|they|i) (really )?(need|needs|want|wants|would like|have to|must)\b|\bneed(s)? to be able to\b|\brequirement\b", re.I
)
_NOT_RE = re.compile(
    r"\b(don'?t|do not|won'?t|not) (need|want|include|going to|doing)\b|\bout of scope\b|\bnot part of\b|\bphase two\b|\blater phase\b",
    re.I,
)
_CLIENT_DO_RE = re.compile(r"\b(we'?ll|we will|our team will|we can) (provide|send|give|export|handle|own|get you)\b", re.I)
_DUPES_RE = re.compile(r"\bduplicat\w*|\bdupes?\b|messy|dirty data|bad data|inconsistent|missing (emails?|phones?|data)", re.I)
_TIMING_RE = re.compile(
    r"\b(by|before|until|end of|launch in|go[- ]live in|go live by)\s+(january|february|march|april|may|june|july|august|september|october|november|december|q[1-4]|next (month|quarter|year)|the end of the (month|quarter|year)|\d{1,2} (weeks|months))\b",
    re.I,
)
_CADENCE_PATTERNS = [
    ("Real time", re.compile(r"real[- ]?time|instant", re.I)),
    ("Every 15 minutes", re.compile(r"every 15 min", re.I)),
    ("Every 30 minutes", re.compile(r"every (30|thirty) min|half[- ]hour", re.I)),
    ("Hourly", re.compile(r"hourly|every hour", re.I)),
    ("Nightly", re.compile(r"nightly|overnight|once a day|daily", re.I)),
    ("Weekly", re.compile(r"weekly|once a week", re.I)),
]


def _sentences(transcript: str) -> list[str]:
    """The transcript as sentences, speaker labels ("Dana:") and timestamps removed."""
    out = []
    for raw in transcript.splitlines():
        line = re.sub(r"^\s*(\[?\d{1,2}:\d{2}(:\d{2})?\]?\s*)?([A-Z][\w .'-]{0,40}:\s+)?", "", raw).strip()
        for part in re.split(r"(?<=[.!?])\s+", line):
            part = part.strip()
            if len(part) >= 4:
                out.append(part)
    return out


def _short(sentence: str, limit: int = 240) -> str:
    sentence = " ".join(sentence.split())
    return sentence if len(sentence) <= limit else sentence[: limit - 1].rsplit(" ", 1)[0] + "…"


def _suggestion(target: str, value: Any, evidence: str, source: str = "Detected") -> dict[str, Any]:
    return {"target": target, "label": TARGETS[target], "value": value, "evidence": _short(evidence), "source": source}


def _volume(match: re.Match[str]) -> int:
    n = float(match.group(1).replace(",", ""))
    scale = (match.group(2) or "").lower()
    if scale in ("k", "thousand"):
        n *= 1000
    elif scale in ("m", "million"):
        n *= 1_000_000
    return int(n)


def detect(transcript: str) -> list[dict[str, Any]]:
    """Suggestions found with plain rules, each with its sentence (no AI)."""
    found: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def add(target: str, value: Any, evidence: str) -> None:
        # One suggestion per tool, hub, system, workstream kind or audience; texts by their wording.
        ident = next((value[k] for k in _IDENTITY.get(target, ()) if isinstance(value, dict) and value.get(k)), None)
        key = (
            target,
            sq.same(ident if ident is not None else value if isinstance(value, str) else json.dumps(value, sort_keys=True)),
        )
        if key in seen or sum(1 for s in found if s["target"] == target) >= _MAX_PER_TARGET:
            return
        seen.add(key)
        found.append(_suggestion(target, value, evidence))

    sentences = _sentences(transcript[:MAX_TRANSCRIPT_CHARS])
    tool_res = [(t, re.compile(rf"(?<![\w]){re.escape(t)}(?![\w])", re.I)) for t in KNOWN_TOOLS]
    spreadsheet_re = re.compile(r"\bspreadsheets?\b", re.I)
    for s in sentences:
        tools_here = [t for t, rx in tool_res if rx.search(s)]
        if spreadsheet_re.search(s) and "Excel" not in tools_here and "Google Sheets" not in tools_here:
            tools_here.append("Spreadsheets")
        for tool in tools_here:
            problem = (
                s
                if re.search(r"problem|issue|pain|frustrat|manual|messy|slow|hate|doesn'?t|can'?t|broken|duplicate", s, re.I)
                else ""
            )
            add("current_tool", {"name": tool, "used_for": "", "problem": _short(problem, 160)}, s)

        for m in _HUB_RE.finditer(s):
            hub = {"cms": "Content", "ops": "Operations", "operations": "Data"}.get(
                m.group(1).lower(), m.group(1).capitalize()
            ) + " Hub"
            tier = (m.group(2) or "").lower()
            tier = "Professional" if tier.startswith("pro") else tier.capitalize() if tier else ""
            add("purchased_hub", {"hub": hub, "tier": tier}, s)
        if _SMART_CRM_RE.search(s):
            add("purchased_hub", {"hub": "Smart CRM", "tier": ""}, s)

        for m in _HOURS_RE.finditer(s):
            if _HOURS_CONTEXT.search(s):
                add("purchased_hours", float(m.group(1)), s)

        volume = _VOLUME_RE.search(s)
        if volume:
            n = _volume(volume)
            add(
                "assumption",
                f"The migration includes approximately {n:,} {volume.group(3).lower()}. A material increase in volume, additional source systems or new record types may require a change order.",
                s,
            )

        users = _USERS_RE.search(s)
        if users:
            add("assumption", f"The rollout covers approximately {users.group(1)} {users.group(2).lower()}.", s)

        if _MIGRATION_RE.search(s):
            source = next((t for t in tools_here if t not in ("Excel", "Google Sheets")), "")
            add("workstream", {"kind": sq.KIND_MIGRATION, "name": f"{source} Data Migration and Cleanup".strip()}, s)

        if _INTEGRATION_RE.search(s) and tools_here:
            system = tools_here[0]
            direction = (
                "Both ways"
                if re.search(r"two[- ]way|bi-?directional|both ways|back and forth", s, re.I)
                else (
                    "From HubSpot"
                    if re.search(r"(from|out of) hubspot|back (in)?to " + re.escape(system), s, re.I)
                    else "Into HubSpot"
                )
            )
            cadence = next((c for c, rx in _CADENCE_PATTERNS if rx.search(s)), "")
            add("integration", {"system": system, "direction": direction, "cadence": cadence}, s)
            add("workstream", {"kind": sq.KIND_INTEGRATION, "name": f"HubSpot {system} Integration"}, s)

        if _SETUP_RE.search(s) and re.search(r"hubspot|crm|pipeline|hub\b", s, re.I):
            add("workstream", {"kind": sq.KIND_SETUP, "name": "HubSpot Setup and Training"}, s)

        if _TRAINING_RE.search(s):
            for role, rx in _ROLES:
                if rx.search(s):
                    add("training_session", {"audience": role, "topics": _short(s, 160)}, s)

        if _DUPES_RE.search(s):
            add("data_quality", {"issue": _short(s, 160)}, s)

        if _NOT_RE.search(s):
            add("exclusion", _short(s, 200), s)
        elif _CLIENT_DO_RE.search(s):
            add("client_responsibility", _short(s, 200), s)
        elif _NEED_RE.search(s) and len(s.split()) >= 5:
            add("requirement", _short(s, 200), s)

        timing = _TIMING_RE.search(s)
        if timing:
            add("assumption", f"Target timing discussed: {timing.group(0)}. Calendar dates will be confirmed after kickoff.", s)
    for i, suggestion in enumerate(found):
        suggestion["id"] = f"t{i + 1}"
    return found


# ---- AI ------------------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a senior HubSpot solutions architect at SonaMation, a HubSpot partner, \
preparing a Statement of Work from call transcripts.

Rules:
- Use only facts stated in the transcripts. Never invent names, numbers, dates, systems or prices.
- Every suggestion must quote the transcript sentence it comes from in "evidence" (exact words, max 240 characters).
- Plain professional business English, no emoji, no marketing language.
- Return a single JSON object, no markdown fences, no commentary."""

_SHAPES = """Return {"suggestions": [ ... ]} where each item is {"target": ..., "value": ..., "evidence": "..."} and target/value are one of:
- "executive_summary": string, 1-3 short paragraphs for a decision maker: the client's situation and named current tools, the outcomes they want, why now, and SonaMation's role in one sentence. At most one.
- "current_tool": {"name": str, "used_for": str, "problem": str}
- "purchased_hub": {"hub": one of Smart CRM, Marketing Hub, Sales Hub, Service Hub, Content Hub, Data Hub, Commerce Hub; "tier": one of Starter, Professional, Enterprise or ""}
- "purchased_hours": number (onboarding or implementation hours the client bought)
- "workstream": {"kind": "migration" | "setup" | "integration" | "general", "name": str}
- "scope_item": {"kind": workstream kind, "item": str, "quantity": str}
- "exclusion": str (something explicitly not wanted or deferred)
- "requirement": str
- "assumption": str (volumes, user counts, timing, subscription facts)
- "client_responsibility": str
- "training_session": {"audience": str, "topics": str}
- "integration": {"system": str, "direction": "Into HubSpot" | "From HubSpot" | "Both ways", "cadence": str or ""}
- "data_quality": {"issue": str}
Up to 8 suggestions per target. Skip anything the transcripts don't support."""


def user_message(transcripts: list[dict[str, Any]], client: str) -> str:
    joined = "\n\n".join(
        f"--- {sq.text(t.get('title')) or 'Call'} {sq.text(t.get('date'))} ---\n{sq.text(t.get('text'))}"
        for t in transcripts
        if sq.text(t.get("text"))
    )[:MAX_TRANSCRIPT_CHARS]
    return f"CLIENT: {client or 'unknown'}\n\nTRANSCRIPTS:\n{joined}\n\n{_SHAPES}"


def parse_model(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """The model's suggestions that have a known target, a usable value and evidence."""
    out = []
    for item in answer.get("suggestions") or []:
        if not isinstance(item, dict) or item.get("target") not in TARGETS:
            continue
        value = item.get("value")
        if isinstance(value, str):
            value = value.strip()
        if not value or (not sq.text(item.get("evidence")) and item["target"] != "executive_summary"):
            continue
        if item["target"] == "purchased_hours":
            value = sq.num(value)
            if value <= 0:
                continue
        if item["target"] in (
            "current_tool",
            "purchased_hub",
            "workstream",
            "scope_item",
            "training_session",
            "integration",
            "data_quality",
        ) and not isinstance(value, dict):
            continue
        out.append(_suggestion(item["target"], value, sq.text(item.get("evidence")), source="AI"))
    for i, s in enumerate(out):
        s["id"] = f"a{i + 1}"
    return out


def _parse_json(raw: str) -> dict[str, Any]:
    raw = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S)
    if fenced:
        raw = fenced.group(1)
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("The model didn't return suggestions.")
    value = json.loads(raw[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("The model didn't return suggestions.")
    return value


def ask_model(
    provider: str,
    client: Any,
    transcripts: list[dict[str, Any]],
    client_name: str,
    *,
    anthropic_model: str,
    gemini_models: Sequence[str] = (),
    classify: Callable[[Exception], str | None] = lambda e: None,
) -> tuple[list[dict[str, Any]], str]:
    """Ask the workspace's model; returns the parsed suggestions and the model used."""
    message = user_message(transcripts, client_name)
    if provider == "gemini":
        last: Exception | None = None
        for model in gemini_models:
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=message,
                    config={
                        "system_instruction": SYSTEM_PROMPT,
                        "response_mime_type": "application/json",
                        "max_output_tokens": 16384,
                    },
                )
            except Exception as exc:
                if classify(exc) is None:
                    raise
                last = exc
                continue
            return parse_model(_parse_json(getattr(response, "text", "") or "")), model
        assert last is not None
        raise last
    response = client.messages.create(
        model=anthropic_model,
        max_tokens=8000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": message}],
    )
    raw = "".join(getattr(b, "text", "") for b in response.content if getattr(b, "type", "") == "text")
    return parse_model(_parse_json(raw)), anthropic_model


# ---- Applying ------------------------------------------------------------------------------


def _workstream_of(sow: dict[str, Any], kind: str, name: str = "") -> dict[str, Any]:
    """The SOW's first workstream of ``kind``, added with its starter content if missing."""
    workstreams: list[dict[str, Any]] = sow["workstreams"]
    for w in workstreams:
        if w.get("kind") == kind:
            return w
    workstreams = sq.add_workstream(sow, kind, name)["workstreams"]
    sow["workstreams"] = workstreams
    return workstreams[-1]


def _append_text(items: list[str], value: str) -> bool:
    if sq.same(value) in {sq.same(i) for i in items}:
        return False
    items.append(value)
    return True


def apply_suggestions(sow: dict[str, Any], suggestions: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    """The SOW with the ticked suggestions applied: blanks are filled and rows the SOW
    doesn't have are added; nothing typed is replaced. Returns the SOW and what changed."""
    s = sq.numbered(sow)
    changed: list[str] = []

    def note(label: str) -> None:
        if label not in changed:
            changed.append(label)

    for sug in suggestions:
        target, value = sug.get("target"), sug.get("value")
        if target == "executive_summary" and isinstance(value, str) and not sq.text(s.get("executive_summary")):
            s["executive_summary"] = value.strip()
            note("executive summary")
        elif target == "current_tool" and isinstance(value, dict) and sq.text(value.get("name")):
            names = {sq.same(t.get("name")) for t in s["current_tools"]}
            if sq.same(value["name"]) not in names:
                s["current_tools"].append(
                    sq.row(
                        "current_tool",
                        name=sq.text(value["name"]),
                        used_for=sq.text(value.get("used_for")),
                        problem=sq.text(value.get("problem")),
                    )
                )
                note("current tools")
        elif target == "purchased_hub" and isinstance(value, dict) and sq.text(value.get("hub")):
            hubs = s["purchased"].setdefault("hubs", [])
            if sq.same(value["hub"]) not in {sq.same(h.get("hub")) for h in hubs}:
                tier = sq.text(value.get("tier"))
                hubs.append(sq.row("hub", hub=sq.text(value["hub"]), tier=tier if tier in sq.TIERS else ""))
                s["purchased"]["source"] = "Call transcript"
                note("hubs bought")
        elif target == "purchased_hours" and not sq.num(s["purchased"].get("hours")):
            s["purchased"]["hours"] = sq.num(value)
            note("hours bought")
        elif target == "workstream" and isinstance(value, dict):
            kind = value.get("kind") if value.get("kind") in sq.KINDS else sq.KIND_GENERAL
            if not any(w.get("kind") == kind for w in s["workstreams"]):
                _workstream_of(s, str(kind), sq.text(value.get("name")))
                note("workstreams")
        elif target == "scope_item" and isinstance(value, dict) and sq.text(value.get("item")):
            w = _workstream_of(s, str(value.get("kind")) if value.get("kind") in sq.KINDS else sq.KIND_GENERAL)
            if sq.same(value["item"]) not in {sq.same(r.get("item")) for r in w["scope"]}:
                w["scope"].append(sq.row("scope", item=sq.text(value["item"]), quantity=sq.text(value.get("quantity"))))
                note("included scope")
        elif target == "exclusion" and isinstance(value, str):
            if sq.same(value) not in {sq.same(r.get("item")) for r in s["exclusions"]}:
                s["exclusions"].append(sq.row("scope", item=value, status=sq.SCOPE_OUT))
                note("exclusions")
        elif target == "requirement" and isinstance(value, str):
            if sq.same(value) not in {sq.same(r.get("requirement")) for r in s["requirements"]}:
                s["requirements"].append(
                    sq.row("requirement", requirement=value, priority="To Confirm", source="Call transcript")
                )
                note("requirements")
        elif target == "assumption" and isinstance(value, str):
            if _append_text(s["assumptions"], value):
                note("assumptions")
        elif target == "client_responsibility" and isinstance(value, str):
            if _append_text(s["client_responsibilities"], value):
                note("client responsibilities")
        elif target == "training_session" and isinstance(value, dict) and sq.text(value.get("audience")):
            w = _workstream_of(s, sq.KIND_SETUP)
            plan = next((p for p in w["meeting_plans"] if p.get("kind") == sq.PLAN_TRAINING), None)
            if plan is None:
                plan = {"title": "Training Meeting Plan", "kind": sq.PLAN_TRAINING, "sessions": []}
                w["meeting_plans"].append(plan)
            if sq.same(value["audience"]) not in {sq.same(x.get("audience")) for x in plan["sessions"]}:
                plan["sessions"].append(
                    sq.row(
                        "session",
                        session=f"{sq.text(value['audience'])} training",
                        duration="Up to 45 min",
                        audience=sq.text(value["audience"]),
                        topics=sq.text(value.get("topics")),
                    )
                )
                note("training sessions")
        elif target == "integration" and isinstance(value, dict) and sq.text(value.get("system")):
            system = sq.text(value["system"])
            w = _workstream_of(s, sq.KIND_INTEGRATION, f"HubSpot {system} Integration")
            integration = w.get("integration") or copy.deepcopy(sq._workstream_template(sq.KIND_INTEGRATION)["integration"])
            if "[[" in sq.text(integration.get("system")) or not sq.text(integration.get("system")):
                integration["system"] = system
                for key in ("schedule_notes", "matching"):
                    integration[key] = sq.text(integration.get(key)).replace("[[source system]]", system)
                for area in integration.get("sync_areas") or []:
                    area["name"] = sq.text(area.get("name")).replace("[[source system]]", system)
                for r in integration.get("schedule") or []:
                    r["what"] = sq.text(r.get("what")).replace("[[source system]]", system)
                for r in integration.get("source_of_truth") or []:
                    r["system"] = sq.text(r.get("system")).replace("[[source system]]", system)
                    r["owns"] = sq.text(r.get("owns")).replace("[[source system]]", system)
                if "[[" in sq.text(w.get("name")):
                    w["name"] = sq.text(w["name"]).replace("[[source system]]", system)
                if "[[" in sq.text(w.get("outcome")):
                    w["outcome"] = sq.text(w["outcome"]).replace("[[source system]]", system)
                for r in w.get("scope") or []:
                    r["item"] = sq.text(r.get("item")).replace("[[source system]]", system)
            areas = integration.setdefault("sync_areas", [])
            direction = value.get("direction") if value.get("direction") in sq.SYNC_DIRECTIONS else "Into HubSpot"
            if areas and areas[0].get("direction") != direction and direction == "Both ways":
                areas[0]["direction"] = direction
            cadence = sq.text(value.get("cadence"))
            if cadence and cadence not in {sq.text(r.get("cadence")) for r in integration.get("schedule") or []}:
                integration.setdefault("schedule", []).insert(
                    0, sq.row("schedule", cadence=cadence, what=f"Synchronize the agreed {system} records.")
                )
            w["integration"] = integration
            note("integration")
        elif target == "data_quality" and isinstance(value, dict) and sq.text(value.get("issue")):
            w = _workstream_of(s, sq.KIND_MIGRATION)
            if sq.same(value["issue"]) not in {sq.same(r.get("issue")) for r in w["data_quality"]}:
                w["data_quality"].append(
                    sq.row("data_quality", issue=sq.text(value["issue"]), decision="To be agreed with {{client}}.")
                )
                note("data-quality issues")
    return sq.numbered(s), changed
