"use client";

/**
 * SOW QA: the Statement of Work builder being prototyped for the HubSpot
 * marketplace app. It follows SonaMation's standard SOW (one section per
 * workstream with its fee, scope, meeting plans, data-quality treatment and
 * integration detail; the plan with a Gantt chart; responsibilities;
 * assumptions and exclusions; pricing by workstream) and keeps Scope at a
 * Glance and requirement traceability on top. Pasted call transcripts can
 * suggest values for the fields. The SOW is saved to the project; every rule
 * (pricing, numbering, readiness, the PDF) is the API's.
 */

import { useEffect, useState } from "react";

import { useAppSession } from "@/components/AppSession";
import { DataTable } from "@/components/project/DataTable";
import { ProjectHeader } from "@/components/project/ProjectHeader";
import { SaveBanner } from "@/components/project/SaveBanner";
import { Stats } from "@/components/project/Stats";
import { TermsTab } from "@/components/project/TermsTab";
import { ListField, NumberField, RowsTable, SelectField, TextField } from "@/components/sow-qa/fields";
import { SowGantt } from "@/components/sow-qa/SowGantt";
import { TranscriptsTab } from "@/components/sow-qa/TranscriptsTab";
import { WorkstreamEditor } from "@/components/sow-qa/WorkstreamEditor";
import { Callout, Checkbox, ExportFooter, TabPanel, Tabs } from "@/components/ui";
import {
  addSowWorkstream,
  analyseSow,
  ApiError,
  defaultSow,
  draftSowTimeline,
  getModuleState,
  sowFromProposal,
  sowPdf,
  textFile,
  type Project,
  type ProposalDocument,
  type SowAnalysis,
  type SowDocument,
  type WorkstreamKind,
} from "@/lib/api";
import { useModuleState, type ModuleStore } from "@/lib/module-state";
import {
  COLUMNS,
  CURRENCIES,
  DUE_TERMS,
  INVOICING_OPTIONS,
  KINDS,
  money,
  OPTIONAL_SECTIONS,
  SCOPE_STATUSES,
  STATUS_READY,
  withIds,
} from "@/lib/sow-qa";

type SowState = { doc: SowDocument | null };
type Store = ModuleStore<SowState>;
type TabId = "setup" | "transcripts" | "summary" | "workstreams" | "scope" | "plan" | "pricing" | "review";
type Props = { doc: SowDocument; set: (patch: Partial<SowDocument>) => void };

const normalize = (raw: unknown): SowState => ({ doc: ((raw as SowState | null)?.doc ?? null) as SowDocument | null });

const SCOPE_HINTS: Record<string, string> = {
  "In Scope": "Included, up to the stated limit.",
  "Out of Scope": "Not included; only through a change order.",
  "Optional Add-on": "Priced separately; can be added.",
  "Client Responsibility": "Provided by the client.",
};

const SUMMARY_CHECKLIST = [
  "Opens with this client's situation, not a generic CRM pitch.",
  "Names the current tools or processes causing problems.",
  "States the business outcomes the client wants.",
  "Says why now is the right time.",
  "Mentions SonaMation's role briefly.",
  "One to three paragraphs, written for a decision maker (exec or CFO).",
];

type Party = NonNullable<SowDocument["client"]>;

/** A party with every field present, ``patch`` applied. */
function party(p: Partial<Party> | undefined, patch: Partial<Party>): Party {
  return { company: "", contact: "", address: "", phone: "", email: "", ...p, ...patch };
}

function addressed(doc: SowDocument, company: string, today: string): SowDocument {
  return { ...doc, client: party(doc.client, { company: doc.client?.company || company }), prepared_date: doc.prepared_date || today };
}

// ---- Setup ------------------------------------------------------------------------------

function Setup({ doc, set, project, apply, busy }: Props & { project: Project; apply: (label: string, work: () => Promise<SowDocument>) => void; busy: boolean }) {
  const clientName = project.client_name || project.name;
  const purchased = doc.purchased ?? { hubs: [], package: "", hours: 0, source: "Entered by hand", notes: "" };
  const setPurchased = (patch: Partial<typeof purchased>) => set({ purchased: { ...purchased, ...patch } });
  return (
    <div className="stack" style={{ gap: 24 }}>
      <div className="card stack" style={{ gap: 12 }}>
        <span className="t-card-title">Start from existing work</span>
        <span className="t-caption">
          Pasting call transcripts (next tab) suggests values for most fields. You can also start from this project&apos;s Proposal &amp; SOW Builder: its scope becomes
          workstreams, its milestone fees become fee lines, and its requirements, responsibilities, timeline and terms carry over.
        </span>
        <div className="row">
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy}
            onClick={() => {
              if (!(doc.workstreams ?? []).length || window.confirm("Replace this SOW with one built from the Proposal & SOW Builder? Transcripts and what the client bought are kept.")) {
                apply("Started from the Proposal & SOW Builder", async () => {
                  const saved = await getModuleState(project.id, "proposal");
                  const proposal = (saved.data as { doc?: ProposalDocument } | null)?.doc;
                  if (!proposal) throw new ApiError("This project's Proposal & SOW Builder is empty.");
                  return sowFromProposal(doc, proposal);
                });
              }
            }}
          >
            Start from the Proposal &amp; SOW Builder
          </button>
          <button
            type="button"
            className="btn-link"
            disabled={busy}
            onClick={() => {
              if (window.confirm("Reset this SOW to SonaMation's defaults? Everything typed here, including transcripts, is cleared.")) {
                apply("Reset to SonaMation defaults", async () => addressed(await defaultSow(), clientName, new Date().toISOString().slice(0, 10)));
              }
            }}
          >
            Reset to defaults
          </button>
        </div>
      </div>

      <section className="card stack" style={{ gap: 12 }} aria-label="Cover">
        <h2 className="t-section">Cover</h2>
        <div className="grid-2">
          <TextField label="Title" value={doc.title} onChange={(title) => set({ title })} placeholder="HubSpot Data Migration and Sales Hub Implementation" />
          <TextField label="Title, second line (printed in teal)" value={doc.title_accent} onChange={(title_accent) => set({ title_accent })} placeholder="and BigTime Integration" />
        </div>
        <div className="grid-4">
          <TextField label="Prepared for" value={doc.client?.company} onChange={(company) => set({ client: party(doc.client, { company }) })} />
          <TextField label="Prepared by" value={doc.seller?.company} onChange={(company) => set({ seller: party(doc.seller, { company }) })} />
          <label className="field">
            <span className="field-label">Date</span>
            <input type="date" className="input" value={(doc.prepared_date ?? "").slice(0, 10)} onChange={(e) => set({ prepared_date: e.target.value })} />
          </label>
          <SelectField label="Currency" value={doc.currency || "USD"} options={CURRENCIES} onChange={(currency) => set({ currency })} />
        </div>
        <div className="grid-2">
          <TextField label="Reference / SOW number" value={doc.reference_number} onChange={(reference_number) => set({ reference_number })} />
          <TextField label="Document label" value={doc.document_label} onChange={(document_label) => set({ document_label })} />
        </div>
      </section>

      <section className="card stack" style={{ gap: 12 }} aria-label="What the client bought">
        <h2 className="t-section">What the client bought</h2>
        <span className="t-caption">
          The HubSpot hubs and the onboarding package on the deal. In the marketplace app this fills from the HubSpot deal&apos;s line items; here it&apos;s entered by
          hand or from a call transcript. Source: {purchased.source || "Entered by hand"}.
        </span>
        <RowsTable columns={COLUMNS.hubs} rows={purchased.hubs} onChange={(hubs) => setPurchased({ hubs })} addLabel="+ Add hub" />
        <div className="grid-3">
          <TextField label="Onboarding package" value={purchased.package} onChange={(pkg) => setPurchased({ package: pkg })} placeholder="e.g. Sales Hub Professional onboarding" />
          <NumberField label="Implementation hours bought" value={purchased.hours} onChange={(hours) => setPurchased({ hours })} />
          <TextField label="Notes" value={purchased.notes} onChange={(notes) => setPurchased({ notes })} />
        </div>
      </section>

      <RowsTable
        title="The client's current tools"
        caption="The systems and processes in place today and the problem each causes. The executive summary should name them."
        columns={COLUMNS.current_tools}
        rows={doc.current_tools}
        onChange={(current_tools) => set({ current_tools })}
        addLabel="+ Add tool"
      />
    </div>
  );
}

// ---- Executive summary ------------------------------------------------------------------

function SummaryTab({ doc, set, analysis }: Props & { analysis: SowAnalysis | null }) {
  const currency = doc.currency || "USD";
  return (
    <div className="stack" style={{ gap: 24 }}>
      <div className="sowqa-split">
        <TextField
          label="Executive summary"
          value={doc.executive_summary}
          onChange={(executive_summary) => set({ executive_summary })}
          rows={14}
          placeholder="Leave a blank line between paragraphs."
          help={`${(doc.executive_summary ?? "").split(/\n\s*\n/).filter((p) => p.trim()).length} paragraph(s). Leave a blank line between paragraphs.`}
        />
        <aside className="card stack sowqa-guide" style={{ gap: 8 }} aria-label="What a good executive summary does">
          <span className="t-card-title">What it should do</span>
          <ul>
            {SUMMARY_CHECKLIST.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
          {(doc.current_tools ?? []).some((t) => t.name) && (
            <span className="t-caption">Current tools on file: {(doc.current_tools ?? []).map((t) => t.name).filter(Boolean).join(", ")}.</span>
          )}
          {analysis && <span className="t-caption">Core investment: {analysis.investment.core}</span>}
        </aside>
      </div>
      <TextField
        label="Cover scope summary (the dark box)"
        value={doc.scope_summary}
        onChange={(scope_summary) => set({ scope_summary })}
        rows={2}
        placeholder={analysis?.scope_summary || "Written from the workstream names when left blank."}
      />
      <section className="stack" style={{ gap: 10 }}>
        <h3 className="t-card-title">Scope Overview (as printed)</h3>
        {analysis && analysis.workstreams.length ? (
          <DataTable
            label="Scope Overview"
            columns={[
              { key: "no", label: "No.", width: "60px" },
              { key: "outcome", label: "Primary outcome", width: "minmax(220px, 1fr)" },
              { key: "quantities", label: "Key quantities", width: "minmax(260px, 1.2fr)" },
            ]}
            rows={analysis.workstreams.map((w) => {
              const ws = (doc.workstreams ?? []).find((x) => x.id === w.id);
              return { no: String(w.number), outcome: ws?.outcome || w.name, quantities: w.key_quantities || "—" };
            })}
          />
        ) : (
          <span className="t-caption">Add workstreams to see the Scope Overview.</span>
        )}
        {analysis && <span className="t-caption">Fees: {money(analysis.pricing.core_total, currency)} one-time core.</span>}
      </section>
    </div>
  );
}

// ---- Workstreams ------------------------------------------------------------------------

function WorkstreamsTab({ doc, set, analysis, apply, busy }: Props & { analysis: SowAnalysis | null; apply: (label: string, work: () => Promise<SowDocument>) => void; busy: boolean }) {
  const workstreams = doc.workstreams ?? [];
  const [active, setActive] = useState(0);
  const [kind, setKind] = useState<WorkstreamKind>("setup");
  const current = Math.min(active, Math.max(0, workstreams.length - 1));
  const ws = workstreams[current];
  const move = (by: number) => {
    const to = current + by;
    if (to < 0 || to >= workstreams.length) return;
    const next = [...workstreams];
    [next[current], next[to]] = [next[to]!, next[current]!];
    set({ workstreams: next });
    setActive(to);
  };
  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="card row" style={{ gap: 12, alignItems: "end" }}>
        <SelectField label="Add a workstream" value={kind} options={KINDS.map((k) => ({ id: k.id, label: k.label }))} onChange={(v) => setKind(v as WorkstreamKind)} />
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={() =>
            apply(`Added a ${KINDS.find((k) => k.id === kind)?.label.toLowerCase()} workstream`, async () => {
              const next = await addSowWorkstream(doc, kind);
              setActive((next.workstreams ?? []).length - 1);
              return next;
            })
          }
        >
          Add with starter content
        </button>
        <span className="t-caption" style={{ flex: 1 }}>
          {KINDS.find((k) => k.id === kind)?.hint} Everything is editable; [[blanks]] must be filled before the SOW can be sent.
        </span>
      </div>

      {workstreams.length === 0 ? (
        <Callout tone="info" title="No workstreams yet">
          The SOW is organized by workstream, each with its own fee and scope. Add one above, or apply transcript suggestions.
        </Callout>
      ) : (
        <>
          <div className="sowqa-ws-tabs" role="tablist" aria-label="Workstreams">
            {workstreams.map((w, i) => (
              <button key={w.id || i} type="button" role="tab" aria-selected={i === current} className="sowqa-ws-tab" onClick={() => setActive(i)}>
                <span className="sowqa-ws-num">{i + 1}</span>
                <span>{w.name || "Untitled workstream"}</span>
              </button>
            ))}
          </div>
          {ws && (
            <>
              <div className="row">
                <button type="button" className="btn-link" disabled={current === 0} onClick={() => move(-1)}>
                  Move earlier
                </button>
                <button type="button" className="btn-link" disabled={current === workstreams.length - 1} onClick={() => move(1)}>
                  Move later
                </button>
                <button
                  type="button"
                  className="btn-link"
                  onClick={() => {
                    if (window.confirm(`Remove workstream ${current + 1}${ws.name ? ` (${ws.name})` : ""} and everything in it?`)) {
                      set({ workstreams: workstreams.filter((_, j) => j !== current) });
                      setActive(Math.max(0, current - 1));
                    }
                  }}
                >
                  Remove workstream
                </button>
              </div>
              <WorkstreamEditor
                key={ws.id || current}
                ws={ws}
                number={current + 1}
                summary={analysis?.workstreams.find((w) => w.id === ws.id)}
                onChange={(next) => set({ workstreams: workstreams.map((w, j) => (j === current ? next : w)) })}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}

// ---- Scope & traceability ---------------------------------------------------------------

function ScopeTab({ doc, set, analysis }: Props & { analysis: SowAnalysis | null }) {
  const coverage = analysis?.coverage ?? [];
  const gaps = coverage.filter((r) => r.coverage === "Not covered").map((r) => r.id);
  return (
    <div className="stack" style={{ gap: 24 }}>
      <section className="stack" style={{ gap: 12 }}>
        <h3 className="t-card-title">Scope at a Glance</h3>
        <span className="t-caption">Every item in the SOW in exactly one bucket, with the ID a change request can cite.</span>
        <div className="scope-buckets">
          {SCOPE_STATUSES.map((s) => {
            const rows = analysis?.scope_by_status?.[s] ?? [];
            return (
              <div key={s} className="scope-bucket" data-status={s}>
                <div className="scope-bucket-head">
                  {s} ({rows.length})<span>{SCOPE_HINTS[s]}</span>
                </div>
                <ul>
                  {rows.length ? (
                    rows.map((r, i) => (
                      <li key={`${r.id}-${i}`}>
                        {r.id && <strong>{r.id}</strong>} {r.item}
                        {r.quantity && <span className="t-caption"> · {r.quantity}</span>}
                        <span className="t-caption"> · {r.workstream || "General"}</span>
                      </li>
                    ))
                  ) : (
                    <li className="t-caption">Nothing listed</li>
                  )}
                </ul>
              </div>
            );
          })}
        </div>
      </section>

      <RowsTable
        title="Requirements"
        caption="Put a requirement's ID in the Req. ID column of the scope item that addresses it (in its workstream, or in the exclusions below)."
        columns={COLUMNS.requirements}
        rows={doc.requirements}
        onChange={(requirements) => set({ requirements })}
        addLabel="+ Add requirement"
      />
      <section className="stack" style={{ gap: 12 }}>
        <h3 className="t-card-title">Requirements traceability</h3>
        {coverage.length ? (
          <>
            <DataTable
              label="Requirements traceability"
              columns={[
                { key: "id", label: "ID", width: "70px" },
                { key: "requirement", label: "Requirement", width: "minmax(220px, 2fr)" },
                { key: "priority", label: "Priority", width: "130px" },
                { key: "coverage", label: "Coverage", width: "170px" },
                { key: "scope", label: "Scope items", width: "minmax(110px, 1fr)" },
              ]}
              rows={coverage.map((r) => ({ id: r.id, requirement: r.requirement, priority: r.priority, coverage: r.coverage, scope: r.scope_items || "—" }))}
            />
            {gaps.length ? (
              <Callout tone="warning" title={`Not addressed by any scope item: ${gaps.join(", ")}`}>
                Cite the requirement from the In Scope item that delivers it, or from an Out of Scope item so the exclusion is stated.
              </Callout>
            ) : (
              <Callout tone="success" title="Every requirement is addressed by a scope item" />
            )}
          </>
        ) : (
          <span className="t-caption">Add requirements above to check coverage.</span>
        )}
      </section>

      <RowsTable
        title="General exclusions"
        caption="Out of Scope items that belong to no single workstream. A workstream's own exclusions live in its scope table."
        columns={COLUMNS.exclusions}
        rows={doc.exclusions}
        onChange={(exclusions) => set({ exclusions: exclusions.map((r) => ({ ...r, status: "Out of Scope" })) })}
        addLabel="+ Add exclusion"
      />
      <ListField label="Assumptions" items={doc.assumptions} onChange={(assumptions) => set({ assumptions })} rows={6} help="One per line. State caps and volumes (hours, records, sessions)." />
      <RowsTable title="Glossary (appendix)" columns={COLUMNS.glossary} rows={doc.glossary} onChange={(glossary) => set({ glossary })} addLabel="+ Add term" />
    </div>
  );
}

// ---- Plan & responsibilities -----------------------------------------------------------

function PlanTab({ doc, set, analysis, apply, busy }: Props & { analysis: SowAnalysis | null; apply: (label: string, work: () => Promise<SowDocument>) => void; busy: boolean }) {
  return (
    <div className="stack" style={{ gap: 24 }}>
      <section className="stack" style={{ gap: 12 }}>
        <div className="heading-row">
          <h2 className="t-section">Implementation plan and timeline</h2>
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => apply("Drafted the timeline from the workstreams", () => draftSowTimeline(doc))}>
            Draft from the workstreams
          </button>
        </div>
        <span className="t-caption">
          Give each phase its weeks; leave the start week blank to begin after the phase before, or set it to overlap. The owner colours the bar (SonaMation, client or
          joint); optional phases are hatched. Drafting only runs while no phase has weeks.
        </span>
        <TextField label="Introduction" value={doc.timeline_intro} onChange={(timeline_intro) => set({ timeline_intro })} rows={3} />
        <RowsTable columns={COLUMNS.timeline} rows={doc.timeline} onChange={(timeline) => set({ timeline })} addLabel="+ Add phase" />
        <div className="grid-4">
          <NumberField label="Buffer weeks" value={doc.buffer_weeks} onChange={(buffer_weeks) => set({ buffer_weeks })} />
          <TextField label="Buffer label" value={doc.buffer_label} onChange={(buffer_label) => set({ buffer_label })} />
        </div>
        {analysis && <SowGantt chart={analysis.timeline} />}
        <RowsTable
          title="Key milestones"
          caption="What the client receives to accept each milestone. A week puts a marker on the chart."
          columns={COLUMNS.milestones}
          rows={doc.milestones}
          onChange={(milestones) => set({ milestones })}
          addLabel="+ Add milestone"
        />
      </section>

      <section className="stack" style={{ gap: 12 }}>
        <h2 className="t-section">Responsibilities</h2>
        <div className="grid-2" style={{ alignItems: "start" }}>
          <ListField label={`${doc.seller?.company || "SonaMation"} responsibilities`} items={doc.seller_responsibilities} onChange={(seller_responsibilities) => set({ seller_responsibilities })} rows={8} />
          <ListField label={`${doc.client?.company || "Client"} responsibilities`} items={doc.client_responsibilities} onChange={(client_responsibilities) => set({ client_responsibilities })} rows={8} />
        </div>
        <RowsTable title="Project team (optional)" columns={COLUMNS.team} rows={doc.team} onChange={(team) => set({ team })} addLabel="+ Add team member" />
        <RowsTable title="Risk register (optional)" columns={COLUMNS.risks} rows={doc.risks} onChange={(risks) => set({ risks })} addLabel="+ Add risk" />
      </section>
    </div>
  );
}

// ---- Pricing & terms ---------------------------------------------------------------------

function PricingTab({ doc, set, analysis }: Props & { analysis: SowAnalysis | null }) {
  const currency = doc.currency || "USD";
  const payment = doc.payment ?? { installments: [], invoicing: "", due_terms: "", notes: "" };
  const setPayment = (patch: Partial<typeof payment>) => set({ payment: { ...payment, ...patch } });
  const bundle = doc.bundle ?? { applies: true, label: "" };
  const pricing = analysis?.pricing;
  const percent = (payment.installments ?? []).filter((i) => i.trigger).reduce((sum, i) => sum + Number(i.percent || 0), 0);
  return (
    <div className="stack" style={{ gap: 24 }}>
      <section className="card stack" style={{ gap: 10 }} aria-label="Bundle">
        <Checkbox checked={bundle.applies !== false} onChange={(applies) => set({ bundle: { ...bundle, applies } })}>
          Bundled prices apply
        </Checkbox>
        <TextField
          label="When the bundle applies"
          value={bundle.label}
          onChange={(label) => set({ bundle: { ...bundle, label } })}
          placeholder="when purchased alongside onboarding"
          help="Fee lines and optional upgrades with a bundled price print both, e.g. “$6,000 or $5,000 bundled”."
        />
      </section>

      {pricing && (
        <section className="stack" style={{ gap: 10 }}>
          <h3 className="t-card-title">Pricing as printed</h3>
          <span className="t-caption">Edit the fee lines in each workstream. Recurring and usage-based fees never add to the one-time totals.</span>
          <DataTable
            label="Pricing"
            columns={[
              { key: "ws", label: "Workstream", width: "110px" },
              { key: "item", label: "Item", width: "minmax(180px, 1fr)" },
              { key: "basis", label: "Fee basis", width: "minmax(220px, 1.6fr)" },
              { key: "amount", label: "Amount", width: "180px" },
            ]}
            rows={pricing.workstreams.flatMap((g) =>
              g.lines.map((l, i) => ({ ws: i === 0 ? `W${g.number}` : "", item: l.optional ? `${l.item} (optional)` : l.item, basis: l.basis || "—", amount: l.amount_text })),
            )}
          />
          <Stats
            items={[
              ["Core one-time", money(pricing.core_total, currency)],
              ["Bundle saving", money(pricing.bundle_saving, currency)],
              ["Optional upgrades", money(pricing.optional_total, currency)],
              ...Object.entries(pricing.recurring).map(([unit, v]): [string, string] => [`Recurring ${unit}`, money(Number(v), currency)]),
            ]}
          />
          {analysis && (
            <div className="grid-2">
              <div className="sowqa-total sowqa-total-dark">
                <span>Core investment</span>
                {analysis.investment.core}
              </div>
              {analysis.investment.with_optional && (
                <div className="sowqa-total">
                  <span>Core with optional upgrades</span>
                  {analysis.investment.with_optional}
                </div>
              )}
            </div>
          )}
        </section>
      )}

      <section className="card stack" style={{ gap: 12 }} aria-label="Payment schedule">
        <h3 className="t-card-title">Payment schedule</h3>
        <span className="t-caption">Required before the SOW can be sent: installments adding up to 100% (or how invoices are raised), and the due terms.</span>
        <RowsTable
          columns={COLUMNS.installments}
          rows={payment.installments}
          onChange={(installments) => setPayment({ installments })}
          addLabel="+ Add installment"
          caption={percent ? `Installments add up to ${percent}%${Math.abs(percent - 100) > 0.01 ? " (should be 100%)" : ""}.` : "e.g. 40% on signing, 30% at roadmap delivery, 30% at UAT."}
        />
        <div className="grid-3">
          <TextField label="Or invoices are raised" value={payment.invoicing} onChange={(invoicing) => setPayment({ invoicing })} placeholder={INVOICING_OPTIONS[0]} />
          <SelectField label="Due" value={payment.due_terms || ""} options={["", ...DUE_TERMS]} onChange={(due_terms) => setPayment({ due_terms })} />
          <TextField label="Notes (optional)" value={payment.notes} onChange={(notes) => setPayment({ notes })} />
        </div>
      </section>

      <TextField label="Change control (standard text)" value={doc.change_control} onChange={(change_control) => set({ change_control })} rows={5} />
      <TextField label="Acceptance (standard text)" value={doc.acceptance} onChange={(acceptance) => set({ acceptance })} rows={4} />
      <TermsTab doc={doc} set={set} />
    </div>
  );
}

// ---- Page ---------------------------------------------------------------------------------

function Builder({ project, store }: { project: Project; store: Store }) {
  const doc = store.state.doc;
  const [tab, setTab] = useState<TabId>("setup");
  const [analysis, setAnalysis] = useState<SowAnalysis | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const { replace, change } = store;
  const clientName = project.client_name || project.name;

  useEffect(() => {
    if (doc) return;
    void defaultSow().then((fresh) => replace({ doc: addressed(fresh, clientName, new Date().toISOString().slice(0, 10)) }));
  }, [doc, replace, clientName]);

  // "Ready to send" only holds while the checks pass.
  useEffect(() => {
    if (doc?.status === STATUS_READY && analysis && analysis.readiness.length) {
      change((s) => ({ doc: { ...(s.doc as SowDocument), status: "Draft" } }));
    }
  }, [analysis, doc?.status, change]);

  useEffect(() => {
    if (!doc) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      analyseSow(doc, controller.signal)
        .then(setAnalysis)
        .catch(() => undefined); // the last analysis stays; edits keep saving
    }, 400);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [doc]);

  if (!doc) return <div className="skeleton" style={{ height: 320 }} aria-busy="true" />;

  const set = (patch: Partial<SowDocument>) => change((s) => ({ doc: withIds({ ...(s.doc as SowDocument), ...patch }) }));
  const apply = (label: string, work: () => Promise<SowDocument>) => {
    setBusy(true);
    setNotice(null);
    work()
      .then((next) => {
        replace({ doc: withIds(next) });
        setNotice({ tone: "success", text: label });
      })
      .catch((e: unknown) => setNotice({ tone: "error", text: e instanceof ApiError ? e.message : "That didn't work." }))
      .finally(() => setBusy(false));
  };
  const props = { doc, set };
  const currency = doc.currency || "USD";
  const stub = `${(doc.client?.company || clientName || "Client").trim()}_Statement_of_Work`.replace(/\s+/g, "_");
  const count = (s: string) => analysis?.scope_by_status?.[s]?.length ?? 0;

  return (
    <>
      <Tabs<TabId>
        label="SOW QA"
        layoutId="sowqa-tabs"
        variant="primary"
        tabs={[
          { id: "setup", label: "1 · Setup" },
          { id: "transcripts", label: "2 · Call transcripts" },
          { id: "summary", label: "3 · Executive summary" },
          { id: "workstreams", label: "4 · Workstreams" },
          { id: "scope", label: "5 · Scope & traceability" },
          { id: "plan", label: "6 · Plan & responsibilities" },
          { id: "pricing", label: "7 · Pricing & terms" },
          { id: "review", label: "8 · Review & generate" },
        ]}
        active={tab}
        onChange={(next) => {
          setTab(next);
          setNotice(null);
        }}
      />
      {notice && (
        <Callout tone={notice.tone} title={notice.tone === "success" ? notice.text : "Couldn't apply that"}>
          {notice.tone === "error" ? notice.text : undefined}
        </Callout>
      )}

      <TabPanel panelKey={tab} id="sowqa-tabs">
        {tab === "setup" && <Setup {...props} project={project} apply={apply} busy={busy} />}
        {tab === "transcripts" && <TranscriptsTab {...props} replace={(next) => replace({ doc: withIds(next) })} />}
        {tab === "summary" && <SummaryTab {...props} analysis={analysis} />}
        {tab === "workstreams" && <WorkstreamsTab {...props} analysis={analysis} apply={apply} busy={busy} />}
        {tab === "scope" && <ScopeTab {...props} analysis={analysis} />}
        {tab === "plan" && <PlanTab {...props} analysis={analysis} apply={apply} busy={busy} />}
        {tab === "pricing" && <PricingTab {...props} analysis={analysis} />}
        {tab === "review" && (
          <div className="stack" style={{ gap: 24 }}>
            <section className="card stack" style={{ gap: 10 }} aria-label="Status">
              <div className="heading-row">
                <h2 className="t-section">Status: {doc.status === STATUS_READY ? "Ready to send" : "Draft"}</h2>
                {doc.status === STATUS_READY ? (
                  <button type="button" className="btn btn-secondary" onClick={() => set({ status: "Draft" })}>
                    Back to draft
                  </button>
                ) : (
                  <button type="button" className="btn btn-primary" disabled={!analysis || analysis.readiness.length > 0} onClick={() => set({ status: STATUS_READY })}>
                    Mark ready to send
                  </button>
                )}
              </div>
              {analysis && analysis.readiness.length > 0 ? (
                <Callout tone="error" title="Can't be marked ready to send yet">
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {analysis.readiness.map((r) => (
                      <li key={r}>{r}</li>
                    ))}
                  </ul>
                </Callout>
              ) : (
                <span className="t-caption">{doc.status === STATUS_READY ? "The PDF is final (no DRAFT tag)." : "All checks pass. Until you mark it ready, the PDF carries a DRAFT tag."}</span>
              )}
            </section>
            <Stats
              items={[
                ["Workstreams", (doc.workstreams ?? []).length],
                ["In scope", count("In Scope")],
                ["Out of scope", count("Out of Scope")],
                ["Core one-time", analysis ? money(analysis.pricing.core_total, currency) : "—"],
              ]}
            />
            {analysis &&
              (analysis.warnings.length ? (
                <Callout tone="warning" title="Before sending, check">
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {analysis.warnings.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                </Callout>
              ) : (
                <Callout tone="success" title="No gaps found" />
              ))}
            <section className="stack" style={{ gap: 10 }}>
              <h2 className="t-section">Sections to include</h2>
              <span className="t-caption">Each prints only when switched on and filled in.</span>
              <div className="grid-3">
                {Object.entries(OPTIONAL_SECTIONS).map(([key, label]) => (
                  <Checkbox key={key} checked={doc.sections?.[key] !== false} onChange={(on) => set({ sections: { ...doc.sections, [key]: on } })}>
                    {label}
                  </Checkbox>
                ))}
              </div>
            </section>
            <ExportFooter
              library={{ projectId: project.id, documentType: "SOW QA" }}
              actions={[
                { label: ".pdf", make: () => sowPdf(doc, stub) },
                { label: ".json", make: () => textFile(JSON.stringify(doc, null, 2), `${stub}.json`, "application/json") },
              ]}
            />
          </div>
        )}
      </TabPanel>
    </>
  );
}

export default function SowQaPage() {
  const { project } = useAppSession();
  const store = useModuleState<SowState>(project?.id ?? "", "sow_qa", normalize);
  if (!project) return null;
  return (
    <>
      <ProjectHeader
        eyebrow="STEP 4 / PROPOSE"
        title="SOW QA"
        description="The Statement of Work in SonaMation's standard structure, with transcript suggestions. Prototype for the HubSpot marketplace app."
      />
      <div className="page-content">
        {!store.loaded ? (
          store.status === "error" ? (
            <Callout tone="error" title="Can't load this SOW">
              {store.error}
            </Callout>
          ) : (
            <div className="skeleton" style={{ height: 320 }} aria-busy="true" />
          )
        ) : (
          <>
            <SaveBanner store={store} />
            <Builder project={project} store={store} />
          </>
        )}
      </div>
    </>
  );
}
