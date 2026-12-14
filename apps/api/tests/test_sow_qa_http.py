"""SOW QA over HTTP: a new SOW, adding workstreams, the analysis, transcript
suggestions (keyword detection when no AI key is set up), applying them, and
the PDF."""

from __future__ import annotations

from httpx import AsyncClient


async def test_build_analyse_suggest_and_render(client: AsyncClient) -> None:
    sow = (await client.get("/api/v1/sow-qa/default")).json()
    assert sow["workstreams"] == []
    assert sow["exclusions"][0]["id"].startswith("S-")

    for kind in ("migration", "integration"):
        added = await client.post("/api/v1/sow-qa/workstreams", json={"sow": sow, "kind": kind})
        assert added.status_code == 200
        sow = added.json()
    assert [w["id"] for w in sow["workstreams"]] == ["W1", "W2"]
    sow["workstreams"][0]["fee_lines"][0]["amount"] = 4000

    analysis = (await client.post("/api/v1/sow-qa/analysis", json={"sow": sow})).json()
    assert analysis["pricing"]["core_total"] == 4000
    assert analysis["is_migration"] is True
    assert analysis["workstreams"][0]["key_quantities"].startswith("$4,000 fixed fee")
    assert any(r.startswith("Payment schedule") for r in analysis["readiness"])

    sow["transcripts"] = [
        {"id": "c1", "title": "Discovery", "date": "2026-11-01", "text": "We need BigTime to sync into HubSpot nightly."}
    ]
    suggested = (await client.post("/api/v1/sow-qa/transcripts/suggest", json={"sow": sow, "use_ai": False})).json()
    assert suggested["source"] == "Detected"
    integration = next(s for s in suggested["suggestions"] if s["target"] == "integration")
    assert integration["value"]["cadence"] == "Nightly"

    applied = (await client.post("/api/v1/sow-qa/transcripts/apply", json={"sow": sow, "suggestions": [integration]})).json()
    assert applied["changed"] == ["integration"]
    assert applied["sow"]["workstreams"][1]["integration"]["system"] == "BigTime"

    pdf = await client.post("/api/v1/sow-qa/pdf", json={"sow": applied["sow"]})
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


async def test_no_ai_key_falls_back_to_detection(client: AsyncClient) -> None:
    sow = (await client.get("/api/v1/sow-qa/default")).json()
    sow["transcripts"] = [{"id": "c1", "title": "", "date": "", "text": "We use Salesforce today."}]
    body = (await client.post("/api/v1/sow-qa/transcripts/suggest", json={"sow": sow, "use_ai": True})).json()
    assert body["source"] == "Detected"
    assert "No AI key" in body["note"]
    assert body["suggestions"][0]["value"]["name"] == "Salesforce"
