"use client";

/**
 * SOW QA's call transcripts: paste the text of discovery or scoping calls,
 * get suggestions for the SOW's fields (each with the sentence it came from),
 * tick the ones to keep and apply them. Applying fills blanks and adds rows
 * the SOW doesn't have; nothing typed is replaced.
 */

import { useState } from "react";

import { Callout, Checkbox } from "@/components/ui";
import { ApiError, applyTranscriptSuggestions, suggestFromTranscripts, type SowDocument, type SuggestResponse } from "@/lib/api";
import { describeValue } from "@/lib/sow-qa";

import { TextField } from "./fields";

type Transcript = NonNullable<SowDocument["transcripts"]>[number];

export function TranscriptsTab({ doc, set, replace }: { doc: SowDocument; set: (patch: Partial<SowDocument>) => void; replace: (next: SowDocument) => void }) {
  const transcripts = doc.transcripts ?? [];
  const [result, setResult] = useState<SuggestResponse | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [useAi, setUseAi] = useState(true);
  const [busy, setBusy] = useState<"suggest" | "apply" | null>(null);
  const [message, setMessage] = useState<{ tone: "success" | "error" | "info"; text: string } | null>(null);

  const update = (i: number, patch: Partial<Transcript>) => set({ transcripts: transcripts.map((t, j) => (j === i ? { ...t, ...patch } : t)) });
  const add = () =>
    set({ transcripts: [...transcripts, { id: `c${Date.now()}`, title: `Call ${transcripts.length + 1}`, date: new Date().toISOString().slice(0, 10), text: "" }] });

  const suggest = async () => {
    setBusy("suggest");
    setMessage(null);
    try {
      const found = await suggestFromTranscripts(doc, useAi);
      setResult(found);
      setPicked(new Set(found.suggestions.map((s) => s.id ?? "")));
      if (!found.suggestions.length) setMessage({ tone: "info", text: found.note || "Nothing to suggest from these transcripts." });
    } catch (e) {
      setMessage({ tone: "error", text: e instanceof ApiError ? e.message : "Couldn't read the transcripts." });
    } finally {
      setBusy(null);
    }
  };

  const apply = async () => {
    if (!result) return;
    setBusy("apply");
    setMessage(null);
    try {
      const chosen = result.suggestions.filter((s) => picked.has(s.id ?? ""));
      const applied = await applyTranscriptSuggestions(doc, chosen);
      replace(applied.sow);
      setMessage({
        tone: "success",
        text: applied.changed.length ? `Added to the SOW: ${applied.changed.join(", ")}. Review them in each tab.` : "Nothing new: the SOW already has these.",
      });
      setResult(null);
    } catch (e) {
      setMessage({ tone: "error", text: e instanceof ApiError ? e.message : "Couldn't apply the suggestions." });
    } finally {
      setBusy(null);
    }
  };

  const groups = new Map<string, NonNullable<SuggestResponse["suggestions"]>>();
  for (const s of result?.suggestions ?? []) groups.set(s.label || s.target, [...(groups.get(s.label || s.target) ?? []), s]);

  return (
    <div className="stack" style={{ gap: 22 }}>
      <Callout tone="info" title="Paste call transcripts to fill the SOW faster">
        Paste the text of discovery or scoping calls (from Zoom, Teams, Gong or notes). Suggestions show the sentence they came from; nothing changes until you
        apply the ones you tick, and applying never replaces what you typed. Transcripts are saved with this project.
      </Callout>

      {transcripts.map((t, i) => (
        <section key={t.id || i} className="card stack" style={{ gap: 10 }} aria-label={t.title || `Transcript ${i + 1}`}>
          <div className="grid-3">
            <TextField label="Call" value={t.title} onChange={(title) => update(i, { title })} />
            <label className="field">
              <span className="field-label">Date</span>
              <input type="date" className="input" value={(t.date ?? "").slice(0, 10)} onChange={(e) => update(i, { date: e.target.value })} />
            </label>
            <div style={{ alignSelf: "end", justifySelf: "end" }}>
              <button
                type="button"
                className="btn-link"
                onClick={() => {
                  if (!t.text?.trim() || window.confirm("Remove this transcript?")) set({ transcripts: transcripts.filter((_, j) => j !== i) });
                }}
              >
                Remove
              </button>
            </div>
          </div>
          <label className="field">
            <span className="field-label">Transcript</span>
            <textarea className="textarea" rows={10} placeholder="Paste the call transcript here." value={t.text ?? ""} onChange={(e) => update(i, { text: e.target.value })} />
            <span className="t-caption">{(t.text ?? "").trim() ? `${(t.text ?? "").trim().split(/\s+/).length.toLocaleString()} words` : "Empty"}</span>
          </label>
        </section>
      ))}

      <div className="row">
        <button type="button" className="btn btn-secondary" onClick={add}>
          + Add a transcript
        </button>
        <button type="button" className="btn btn-primary" disabled={busy !== null || !transcripts.some((t) => t.text?.trim())} onClick={suggest}>
          {busy === "suggest" ? "Reading…" : "Suggest from transcripts"}
        </button>
        <Checkbox checked={useAi} onChange={setUseAi}>
          Use the workspace&apos;s AI model when one is set up
        </Checkbox>
      </div>

      {busy === "suggest" && useAi && (
        <span className="t-caption" role="status">
          Asking the AI model. This can take a few minutes on a free-tier key; untick the box above for instant keyword suggestions.
        </span>
      )}
      {message && <Callout tone={message.tone} title={message.text} />}

      {result && result.suggestions.length > 0 && (
        <section className="stack" style={{ gap: 14 }} aria-label="Suggestions">
          <div className="heading-row">
            <h2 className="t-section">
              {result.suggestions.length} suggestion{result.suggestions.length === 1 ? "" : "s"}
              <span className="t-caption"> · {result.source === "AI" ? `from ${result.model || "the AI model"}` : "from keyword detection"}</span>
            </h2>
            <div className="row">
              <button type="button" className="btn-link" onClick={() => setPicked(new Set(result.suggestions.map((s) => s.id ?? "")))}>
                Select all
              </button>
              <button type="button" className="btn-link" onClick={() => setPicked(new Set())}>
                Clear
              </button>
              <button type="button" className="btn btn-primary" disabled={busy !== null || picked.size === 0} onClick={apply}>
                {busy === "apply" ? "Applying…" : `Apply ${picked.size} selected`}
              </button>
            </div>
          </div>
          {result.note && <span className="t-caption">{result.note}</span>}
          {[...groups.entries()].map(([label, items]) => (
            <div key={label} className="stack sowqa-suggestions" style={{ gap: 6 }}>
              <h3 className="t-card-title">{label}</h3>
              {items.map((s) => (
                <div key={s.id} className="sowqa-suggestion">
                  <Checkbox
                    checked={picked.has(s.id ?? "")}
                    onChange={(on) =>
                      setPicked((prev) => {
                        const next = new Set(prev);
                        if (on) next.add(s.id ?? "");
                        else next.delete(s.id ?? "");
                        return next;
                      })
                    }
                  >
                    {describeValue(s.value)}
                  </Checkbox>
                  {s.evidence && <q className="sowqa-evidence">{s.evidence}</q>}
                </div>
              ))}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
