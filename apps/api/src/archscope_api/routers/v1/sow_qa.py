"""SOW QA: the Statement of Work prototype for the HubSpot marketplace app.
The SOW is saved as the project's ``sow_qa`` module state; these endpoints
compute on it, add starter content, read pasted call transcripts and render
the PDF."""

from __future__ import annotations

from fastapi import APIRouter, Response

from archscope_domain import discovery as dd
from archscope_domain import sow_qa_transcript as st

from ...schemas.sow_qa import (
    AddWorkstreamRequest,
    ApplySuggestionsRequest,
    ApplySuggestionsResponse,
    FromProposalRequest,
    SowAnalysis,
    SowDocument,
    SowRequest,
    SuggestRequest,
    SuggestResponse,
    TranscriptSuggestion,
)
from ...services import sow_qa
from ..deps import AiBackendOrNoneDep, SettingsDep, binary_responses, file_response, offload
from .discovery import _classify_gemini

router = APIRouter(prefix="/sow-qa", tags=["sow-qa"])


@router.get("/default", response_model=SowDocument, summary="A new SOW with SonaMation's standard text")
async def default() -> SowDocument:
    return SowDocument.from_domain(sow_qa.default_sow())


@router.post(
    "/analysis", response_model=SowAnalysis, summary="Pricing, scope groups, traceability, timeline, warnings and readiness"
)
async def analyse(body: SowRequest) -> SowAnalysis:
    result = await offload(sow_qa.analyse, body.sow.to_domain())
    return SowAnalysis.model_validate(result.__dict__)


@router.post("/workstreams", response_model=SowDocument, summary="Add a workstream with its starter content")
async def add_workstream(body: AddWorkstreamRequest) -> SowDocument:
    return SowDocument.from_domain(await offload(sow_qa.add_workstream, body.sow.to_domain(), body.kind, body.name))


@router.post("/timeline/draft", response_model=SowDocument, summary="Draft phases and key milestones from the workstreams")
async def draft_timeline(body: SowRequest) -> SowDocument:
    return SowDocument.from_domain(await offload(sow_qa.draft_timeline, body.sow.to_domain()))


@router.post("/from-proposal", response_model=SowDocument, summary="Start from the project's Proposal & SOW Builder document")
async def from_proposal(body: FromProposalRequest) -> SowDocument:
    return SowDocument.from_domain(await offload(sow_qa.from_proposal, body.sow.to_domain(), body.proposal.to_domain()))


@router.post(
    "/transcripts/suggest",
    response_model=SuggestResponse,
    summary="Suggestions for the SOW's fields from pasted call transcripts",
)
async def suggest(body: SuggestRequest, ai: AiBackendOrNoneDep, settings: SettingsDep) -> SuggestResponse:
    sow = body.sow.to_domain()
    transcripts = [t for t in sow.get("transcripts") or [] if (t.get("text") or "").strip()]
    if not transcripts:
        return SuggestResponse(suggestions=[], source="Detected", note="Paste a call transcript first.")
    note = ""
    if body.use_ai and ai is not None:
        try:
            found, model = await offload(
                st.ask_model,
                ai.provider,
                ai.client,
                transcripts,
                (sow.get("client") or {}).get("company") or "",
                anthropic_model=settings.anthropic_model or dd.model_id(),
                gemini_models=ai.models,
                classify=_classify_gemini,
            )
            return SuggestResponse(suggestions=[TranscriptSuggestion.model_validate(s) for s in found], source="AI", model=model)
        except Exception:  # any AI failure falls back to the rules below
            note = "The AI model didn't answer, so these come from keyword detection."
    elif body.use_ai:
        note = "No AI key is set up for this workspace, so these come from keyword detection."
    found = await offload(sow_qa.detect, sow)
    return SuggestResponse(suggestions=[TranscriptSuggestion.model_validate(s) for s in found], source="Detected", note=note)


@router.post(
    "/transcripts/apply",
    response_model=ApplySuggestionsResponse,
    summary="Apply the chosen suggestions (blanks and new rows only)",
)
async def apply(body: ApplySuggestionsRequest) -> ApplySuggestionsResponse:
    sow, changed = await offload(sow_qa.apply_suggestions, body.sow.to_domain(), [s.model_dump() for s in body.suggestions])
    return ApplySuggestionsResponse(sow=SowDocument.from_domain(sow), changed=changed)


@router.post("/pdf", response_class=Response, responses=binary_responses("pdf"), summary="Render the SOW PDF")
async def render_pdf(body: SowRequest) -> Response:
    content = await offload(sow_qa.render_pdf, body.sow.to_domain())
    return file_response(content, stem=f"{body.sow.client.company or 'client'}_Statement_of_Work", ext="pdf")
