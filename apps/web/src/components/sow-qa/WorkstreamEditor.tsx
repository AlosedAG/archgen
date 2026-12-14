"use client";

/**
 * One workstream of the SOW, edited as it prints: name and Scope Overview
 * line, the FEE box and its fee lines, included scope, meeting plans (one row
 * per session), data-quality treatment, integration detail, extra blocks and
 * optional upgrades. Blank auto-written fields show what the PDF will print.
 */

import type { SowAnalysis, SowWorkstream } from "@/lib/api";
import { COLUMNS, COMPLEXITIES, DIRECTIONS, KINDS, PLAN_KINDS } from "@/lib/sow-qa";

import { ListField, NumberField, RowsTable, SelectField, TextField } from "./fields";

type Ws = SowWorkstream;
type Integration = NonNullable<Ws["integration"]>;
type Plan = NonNullable<Ws["meeting_plans"]>[number];
type Option = NonNullable<Ws["options"]>[number];
type Block = NonNullable<Ws["blocks"]>[number];
type Area = NonNullable<Integration["sync_areas"]>[number];

const BLANK_INTEGRATION: Integration = {
  system: "",
  complexity: "Custom integration",
  sync_areas: [],
  schedule: [],
  schedule_notes: "",
  matching: "",
  source_of_truth: [],
  risks: [],
};

function replaceAt<T>(list: T[] | undefined, i: number, value: T): T[] {
  return (list ?? []).map((x, j) => (j === i ? value : x));
}

function removeAt<T>(list: T[] | undefined, i: number): T[] {
  return (list ?? []).filter((_, j) => j !== i);
}

function SubCard({ title, onRemove, children }: { title: string; onRemove?: () => void; children: React.ReactNode }) {
  return (
    <div className="card stack sowqa-subcard" style={{ gap: 12 }}>
      <div className="heading-row">
        <span className="t-card-title">{title}</span>
        {onRemove && (
          <button type="button" className="btn-link" onClick={onRemove}>
            Remove
          </button>
        )}
      </div>
      {children}
    </div>
  );
}

export function WorkstreamEditor({
  ws,
  number,
  summary,
  onChange,
}: {
  ws: Ws;
  number: number;
  summary: SowAnalysis["workstreams"][number] | undefined;
  onChange: (next: Ws) => void;
}) {
  const set = (patch: Partial<Ws>) => onChange({ ...ws, ...patch });
  const integration = ws.integration ?? null;
  const setIntegration = (patch: Partial<Integration>) => set({ integration: { ...(integration ?? BLANK_INTEGRATION), ...patch } });

  return (
    <div className="stack" style={{ gap: 22 }}>
      <section className="card stack" style={{ gap: 12 }} aria-label={`Workstream ${number} overview`}>
        <div className="grid-3">
          <TextField label={`Workstream ${number} name`} value={ws.name} onChange={(name) => set({ name })} />
          <SelectField label="Kind" value={ws.kind ?? "general"} options={KINDS.map((k) => ({ id: k.id, label: k.label }))} onChange={(kind) => set({ kind: kind as Ws["kind"] })} />
          <span className="t-caption" style={{ alignSelf: "end" }}>
            {KINDS.find((k) => k.id === ws.kind)?.hint}
          </span>
        </div>
        <TextField label="Primary outcome (Scope Overview)" value={ws.outcome} onChange={(outcome) => set({ outcome })} rows={2} placeholder="What the client has when this workstream is done." />
        <TextField
          label="Key quantities (Scope Overview)"
          value={ws.key_quantities}
          onChange={(key_quantities) => set({ key_quantities })}
          rows={2}
          placeholder={summary?.key_quantities || "Written from the fee, limits and meetings when left blank."}
          help="Left blank, the PDF prints the placeholder text above."
        />
        <TextField label="Introduction (optional)" value={ws.intro} onChange={(intro) => set({ intro })} rows={2} />
      </section>

      <section className="stack" style={{ gap: 10 }}>
        <h3 className="t-section">Fee</h3>
        <RowsTable
          columns={COLUMNS.fee_lines}
          rows={ws.fee_lines}
          onChange={(fee_lines) => set({ fee_lines })}
          addLabel="+ Add fee line"
          caption="Fixed and time-and-materials fees add to the one-time total; recurring and usage-based fees are shown apart. 'Bundled' is the price when the bundle applies (Pricing tab)."
        />
        <TextField
          label="FEE box text"
          value={ws.fee_text}
          onChange={(fee_text) => set({ fee_text })}
          rows={3}
          placeholder={summary?.fee_text || "Written from the fee lines when left blank."}
          help="Left blank, the PDF prints the placeholder text above."
        />
      </section>

      <RowsTable
        title="Objectives and included scope"
        caption="Every item sits in one bucket. In Scope items print as this workstream's bullets; Out of Scope ones under its own Out of Scope list. Req. ID links an item to the requirements it addresses."
        columns={COLUMNS.scope}
        rows={ws.scope}
        onChange={(scope) => set({ scope })}
        addLabel="+ Add scope item"
      />

      <section className="stack" style={{ gap: 12 }}>
        <div className="heading-row">
          <h3 className="t-section">Meeting plans</h3>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => set({ meeting_plans: [...(ws.meeting_plans ?? []), { title: "Meeting Plan", kind: "strategy", sessions: [] }] })}
          >
            + Add meeting plan
          </button>
        </div>
        <span className="t-caption">One row per session, as the SOW prints it. The pill on the PDF counts the rows.</span>
        {(ws.meeting_plans ?? []).map((plan: Plan, i) => (
          <SubCard key={i} title={plan.title || "Meeting plan"} onRemove={() => set({ meeting_plans: removeAt(ws.meeting_plans, i) })}>
            <div className="grid-2">
              <TextField label="Title" value={plan.title} onChange={(title) => set({ meeting_plans: replaceAt(ws.meeting_plans, i, { ...plan, title }) })} />
              <SelectField
                label="Columns"
                value={plan.kind ?? "strategy"}
                options={PLAN_KINDS}
                onChange={(kind) => set({ meeting_plans: replaceAt(ws.meeting_plans, i, { ...plan, kind: kind as Plan["kind"] }) })}
              />
            </div>
            <RowsTable
              columns={COLUMNS.sessions}
              rows={plan.sessions}
              onChange={(sessions) => set({ meeting_plans: replaceAt(ws.meeting_plans, i, { ...plan, sessions }) })}
              addLabel="+ Add session"
            />
          </SubCard>
        ))}
      </section>

      {(ws.kind === "migration" || (ws.data_quality ?? []).length > 0) && (
        <RowsTable
          title="Data quality treatment"
          caption="Each problem in the source data, what the fee covers for it, and what the client must decide. Required before a migration SOW can be sent."
          columns={COLUMNS.data_quality}
          rows={ws.data_quality}
          onChange={(data_quality) => set({ data_quality })}
          addLabel="+ Add issue"
        />
      )}

      {ws.kind === "integration" && (
        <section className="stack" style={{ gap: 14 }} aria-label="Integration detail">
          <h3 className="t-section">Integration detail</h3>
          <div className="grid-2">
            <TextField label="Other system" value={integration?.system} onChange={(system) => setIntegration({ system })} placeholder="e.g. BigTime" />
            <SelectField label="Complexity" value={integration?.complexity || COMPLEXITIES[3]!} options={COMPLEXITIES} onChange={(complexity) => setIntegration({ complexity })} />
          </div>
          <div className="heading-row">
            <h3 className="t-card-title">Synchronized data</h3>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setIntegration({ sync_areas: [...(integration?.sync_areas ?? []), { name: "", direction: "Into HubSpot", description: "", objects: [] }] })}
            >
              + Add sync area
            </button>
          </div>
          {(integration?.sync_areas ?? []).map((area: Area, i) => {
            const setArea = (patch: Partial<Area>) => setIntegration({ sync_areas: replaceAt(integration?.sync_areas, i, { ...area, ...patch }) });
            return (
              <SubCard key={i} title={area.name || `Sync area ${i + 1}`} onRemove={() => setIntegration({ sync_areas: removeAt(integration?.sync_areas, i) })}>
                <div className="grid-2">
                  <TextField label="Name" value={area.name} onChange={(name) => setArea({ name })} placeholder="e.g. BigTime to HubSpot data synchronization" />
                  <SelectField label="Direction" value={area.direction ?? "Into HubSpot"} options={DIRECTIONS} onChange={(direction) => setArea({ direction: direction as Area["direction"] })} />
                </div>
                <TextField label="Description" value={area.description} onChange={(description) => setArea({ description })} rows={2} />
                <div className="grid-2" style={{ alignItems: "start" }}>
                  {(area.objects ?? []).map((obj, j) => (
                    <div key={j} className="stack" style={{ gap: 6 }}>
                      <div className="heading-row">
                        <TextField label="Object" value={obj.object} onChange={(object) => setArea({ objects: replaceAt(area.objects, j, { ...obj, object }) })} />
                        <button type="button" className="btn-link" onClick={() => setArea({ objects: removeAt(area.objects, j) })}>
                          Remove
                        </button>
                      </div>
                      <ListField label="Fields" items={obj.fields} rows={4} onChange={(fields) => setArea({ objects: replaceAt(area.objects, j, { ...obj, fields }) })} />
                    </div>
                  ))}
                </div>
                <button type="button" className="btn btn-secondary" style={{ width: "fit-content" }} onClick={() => setArea({ objects: [...(area.objects ?? []), { object: "", fields: [] }] })}>
                  + Add object
                </button>
              </SubCard>
            );
          })}
          <RowsTable
            title="Synchronization schedule"
            caption="When each job runs and what it does."
            columns={COLUMNS.schedule}
            rows={integration?.schedule}
            onChange={(schedule) => setIntegration({ schedule })}
            addLabel="+ Add schedule row"
          />
          <TextField label="Change handling notes" value={integration?.schedule_notes} onChange={(schedule_notes) => setIntegration({ schedule_notes })} rows={3} />
          <TextField label="Record matching" value={integration?.matching} onChange={(matching) => setIntegration({ matching })} rows={3} />
          <RowsTable
            title="Source of truth"
            columns={COLUMNS.source_of_truth}
            rows={integration?.source_of_truth}
            onChange={(source_of_truth) => setIntegration({ source_of_truth })}
            addLabel="+ Add system"
          />
          <ListField label="Risks and dependencies" items={integration?.risks} onChange={(risks) => setIntegration({ risks })} />
        </section>
      )}

      <section className="stack" style={{ gap: 12 }}>
        <div className="heading-row">
          <h3 className="t-section">More detail blocks</h3>
          <button type="button" className="btn btn-secondary" onClick={() => set({ blocks: [...(ws.blocks ?? []), { title: "", intro: "", items: [] }] })}>
            + Add block
          </button>
        </div>
        <span className="t-caption">A titled list, e.g. controls, allowances or deliverables for one part of the work.</span>
        {(ws.blocks ?? []).map((block: Block, i) => (
          <SubCard key={i} title={block.title || "Block"} onRemove={() => set({ blocks: removeAt(ws.blocks, i) })}>
            <TextField label="Title" value={block.title} onChange={(title) => set({ blocks: replaceAt(ws.blocks, i, { ...block, title }) })} />
            <TextField label="Introduction (optional)" value={block.intro} rows={2} onChange={(intro) => set({ blocks: replaceAt(ws.blocks, i, { ...block, intro }) })} />
            <ListField label="Items" items={block.items} onChange={(items) => set({ blocks: replaceAt(ws.blocks, i, { ...block, items }) })} />
          </SubCard>
        ))}
      </section>

      <section className="stack" style={{ gap: 12 }}>
        <div className="heading-row">
          <h3 className="t-section">Optional upgrades</h3>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => set({ options: [...(ws.options ?? []), { name: "", description: "", basis: "", price: 0, bundled_price: 0, items: [] }] })}
          >
            + Add optional upgrade
          </button>
        </div>
        <span className="t-caption">Printed in its own box with an &ldquo;Optional&rdquo; tag, priced on its own and kept out of the core total.</span>
        {(ws.options ?? []).map((option: Option, i) => {
          const setOption = (patch: Partial<Option>) => set({ options: replaceAt(ws.options, i, { ...option, ...patch }) });
          return (
            <SubCard key={i} title={option.name || "Optional upgrade"} onRemove={() => set({ options: removeAt(ws.options, i) })}>
              <div className="grid-3">
                <TextField label="Name" value={option.name} onChange={(name) => setOption({ name })} />
                <NumberField label="Standard price" value={option.price} onChange={(price) => setOption({ price })} />
                <NumberField label="Bundled price" value={option.bundled_price} onChange={(bundled_price) => setOption({ bundled_price })} />
              </div>
              <TextField label="Description" value={option.description} rows={2} onChange={(description) => setOption({ description })} />
              <TextField label="Fee basis (pricing table)" value={option.basis} onChange={(basis) => setOption({ basis })} placeholder="The description when left blank." />
              <ListField label="Includes" items={option.items} onChange={(items) => setOption({ items })} />
            </SubCard>
          );
        })}
      </section>
    </div>
  );
}
