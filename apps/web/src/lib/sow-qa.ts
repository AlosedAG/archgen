/**
 * SOW QA: the table columns and choice lists that mirror
 * archscope_domain.sow_qa, the conversions between SOW rows and
 * editable-table rows, and the W- / S- / R-ID numbering (the same rule the
 * API uses, so an ID never changes once given).
 */

import type { Column, Row } from "@/components/project/EditableTable";

import type { SowDocument, SowWorkstream, WorkstreamKind } from "./api";

export const STATUS_READY = "Ready to send";
export const SCOPE_STATUSES = ["In Scope", "Out of Scope", "Optional Add-on", "Client Responsibility"];
export const FEE_TYPES = ["Fixed fee", "Time and materials", "Usage based", "Recurring", "Not included"];
export const PRIORITIES = ["Must Have", "Should Have", "Nice to Have", "To Confirm"];
export const OWNERS = ["SonaMation", "Client", "Joint"];
export const DIRECTIONS = ["Into HubSpot", "From HubSpot", "Both ways"];
export const CADENCES = ["Real time", "Every 15 minutes", "Every 30 minutes", "Hourly", "Every 4 hours", "Nightly", "Weekly", "On demand"];
export const COMPLEXITIES = ["Native connector", "Native connector plus configuration", "Middleware (Zapier, Make or similar)", "Custom integration"];
export const HUBS = ["Smart CRM", "Marketing Hub", "Sales Hub", "Service Hub", "Content Hub", "Data Hub", "Commerce Hub"];
export const TIERS = ["Starter", "Professional", "Enterprise", "Free"];
export const CURRENCIES = ["USD", "CAD", "MXN", "EUR", "GBP"];
export const INVOICING_OPTIONS = ["Per milestone, on acceptance", "Monthly in arrears", "50% at signing, 50% on completion", "On completion"];
export const DUE_TERMS = ["Due on receipt", "Net 15", "Net 30", "Net 45"];

export const KINDS: { id: WorkstreamKind; label: string; hint: string }[] = [
  { id: "migration", label: "Data migration", hint: "Migration meetings, data-quality treatment and cleanup controls." },
  { id: "setup", label: "Setup and training", hint: "Core setup, a strategy meeting plan and a training meeting plan." },
  { id: "integration", label: "Integration", hint: "Synchronized data, sync schedule, matching, source of truth and risks." },
  { id: "general", label: "Other work", hint: "A blank workstream." },
];

export const PLAN_KINDS = [
  { id: "decisions", label: "Decision meetings" },
  { id: "strategy", label: "Strategy sessions" },
  { id: "training", label: "Training sessions" },
] as const;

/** Switchable sections; they print only when switched on and filled in. */
export const OPTIONAL_SECTIONS: Record<string, string> = {
  scope_at_a_glance: "Scope at a Glance",
  traceability: "Appendix: Requirements Traceability",
  team: "Project Team",
  risks: "Risk Register",
  glossary: "Appendix: Glossary",
  signatures: "Signatures",
};

const wide = "minmax(240px, 2fr)";

export const COLUMNS = {
  scope: [
    { key: "id", label: "ID", width: "70px", placeholder: "auto" },
    { key: "status", label: "Status", kind: "select", options: SCOPE_STATUSES, width: "170px" },
    { key: "item", label: "Item", kind: "textarea", width: wide },
    { key: "quantity", label: "Limit / quantity", width: "170px", placeholder: "e.g. Up to 15 hours" },
    { key: "acceptance_criteria", label: "Acceptance criteria", kind: "textarea", width: "minmax(200px, 1.4fr)" },
    { key: "requirement_ids", label: "Req. ID", width: "100px", placeholder: "R-1, R-3" },
  ],
  exclusions: [
    { key: "id", label: "ID", width: "70px", placeholder: "auto" },
    { key: "item", label: "Excluded", kind: "textarea", width: "minmax(320px, 1fr)" },
    { key: "requirement_ids", label: "Req. ID", width: "100px", placeholder: "R-2" },
  ],
  fee_lines: [
    { key: "item", label: "Item", width: "minmax(180px, 1.2fr)" },
    { key: "type", label: "Type", kind: "select", options: FEE_TYPES, width: "170px" },
    { key: "basis", label: "Fee basis", kind: "textarea", width: wide },
    { key: "hours", label: "Hours", kind: "number", width: "80px", placeholder: "-" },
    { key: "amount", label: "Amount", kind: "number", width: "110px" },
    { key: "bundled_amount", label: "Bundled", kind: "number", width: "100px", placeholder: "-" },
    { key: "unit", label: "Unit", width: "150px", placeholder: "per month / per contact" },
  ],
  sessions: [
    { key: "session", label: "Session", width: "minmax(160px, 1fr)" },
    { key: "duration", label: "Duration", width: "120px", placeholder: "Up to 1 hr" },
    { key: "audience", label: "Audience (training)", width: "minmax(140px, 0.8fr)" },
    { key: "topics", label: "Topics", kind: "textarea", width: wide },
    { key: "outputs", label: "Outputs / decisions / outcome", kind: "textarea", width: wide },
  ],
  data_quality: [
    { key: "issue", label: "Observed issue", kind: "textarea", width: "minmax(180px, 1fr)" },
    { key: "treatment", label: "Included treatment", kind: "textarea", width: wide },
    { key: "decision", label: "Risk or client decision", kind: "textarea", width: wide },
    { key: "owner", label: "Decides", kind: "select", options: ["Client", "SonaMation"], width: "130px" },
  ],
  schedule: [
    { key: "cadence", label: "When", kind: "select", options: CADENCES, width: "170px" },
    { key: "what", label: "What runs", kind: "textarea", width: "minmax(320px, 1fr)" },
  ],
  source_of_truth: [
    { key: "system", label: "System", width: "180px" },
    { key: "owns", label: "Is the source of truth for", kind: "textarea", width: "minmax(320px, 1fr)" },
  ],
  requirements: [
    { key: "id", label: "ID", width: "70px", placeholder: "auto" },
    { key: "requirement", label: "Requirement", kind: "textarea", width: wide },
    { key: "priority", label: "Priority", kind: "select", options: PRIORITIES, width: "150px" },
    { key: "source", label: "Source", width: "minmax(140px, 0.8fr)" },
  ],
  current_tools: [
    { key: "name", label: "Tool", width: "180px" },
    { key: "used_for", label: "Used for", width: "minmax(180px, 1fr)" },
    { key: "problem", label: "Problem it causes", kind: "textarea", width: wide },
  ],
  hubs: [
    { key: "hub", label: "Hub", kind: "select", options: HUBS, width: "180px" },
    { key: "tier", label: "Tier", kind: "select", options: TIERS, width: "160px" },
    { key: "seats", label: "Seats", kind: "number", width: "100px", placeholder: "-" },
  ],
  timeline: [
    { key: "phase", label: "Phase", width: "minmax(200px, 1.4fr)" },
    { key: "owner", label: "Owner", kind: "select", options: OWNERS, width: "140px" },
    { key: "start_week", label: "Start week", kind: "number", width: "110px", placeholder: "auto" },
    { key: "weeks", label: "Weeks", kind: "number", width: "90px" },
    { key: "optional", label: "Optional", kind: "checkbox", width: "90px" },
  ],
  milestones: [
    { key: "name", label: "Milestone", width: "minmax(180px, 1fr)" },
    { key: "week", label: "Week", kind: "number", width: "90px", placeholder: "-" },
    { key: "evidence", label: "Acceptance evidence", kind: "textarea", width: wide },
  ],
  installments: [
    { key: "trigger", label: "Invoiced", width: "minmax(220px, 1fr)", placeholder: "on signing / at UAT" },
    { key: "percent", label: "Percent", kind: "number", width: "110px" },
  ],
  team: [
    { key: "side", label: "Side", kind: "select", options: ["SonaMation", "Client", "Third Party"], width: "140px" },
    { key: "role", label: "Role" },
    { key: "name", label: "Name" },
    { key: "responsibilities", label: "Responsibilities", kind: "textarea", width: wide },
  ],
  risks: [
    { key: "risk", label: "Risk", kind: "textarea", width: wide },
    { key: "mitigation", label: "Mitigation", kind: "textarea", width: wide },
    { key: "owner", label: "Owner", width: "150px" },
  ],
  glossary: [
    { key: "term", label: "Term", width: "200px" },
    { key: "definition", label: "Definition", kind: "textarea", width: "minmax(320px, 1fr)" },
  ],
} satisfies Record<string, Column[]>;

export type TableKey = keyof typeof COLUMNS;

/** SOW rows → editable rows (numbers as text; a number column with a hint shows the hint instead of 0). */
export function toRows(rows: object[] | undefined, columns: Column[]): Row[] {
  return (rows ?? []).map((raw) => {
    const r = raw as Record<string, unknown>;
    return Object.fromEntries(
      columns.map((c) => [
        c.key,
        c.kind === "checkbox" ? r[c.key] === true : r[c.key] == null || (c.kind === "number" && c.placeholder && Number(r[c.key]) === 0) ? "" : String(r[c.key]),
      ]),
    );
  });
}

/** Editable rows → SOW rows, keeping fields the table doesn't show (e.g. a scope item's parent). */
export function fromRows<T>(rows: Row[], columns: Column[], previous: object[] = []): T[] {
  return rows.map((r, i) => {
    const out: Record<string, unknown> = { ...((previous[i] as Record<string, unknown>) ?? {}) };
    for (const c of columns) {
      const v = r[c.key];
      if (c.kind === "number") {
        const n = Number.parseFloat(String(v ?? "").replace(/[,$%]/g, ""));
        out[c.key] = Number.isFinite(n) ? n : 0;
      } else out[c.key] = c.kind === "checkbox" ? v === true : String(v ?? "");
    }
    return out as T;
  });
}

/** Text with one item per line ↔ a list of strings. */
export const linesToList = (value: string) => value.split("\n").map((l) => l.trim()).filter(Boolean);

const ID_RE = /^\s*([A-Za-z]+)\s*-?\s*0*(\d+)\s*$/;

function numberRows<T extends { id?: string }>(rows: T[], prefix: string, has: (r: T) => boolean): T[] {
  const used = new Set<number>();
  for (const r of rows) {
    const m = ID_RE.exec(r.id ?? "");
    if (m && m[1]?.toUpperCase() === prefix) used.add(Number(m[2]));
  }
  let n = 0;
  return rows.map((r) => {
    if ((r.id ?? "").trim() || !has(r)) return r;
    n += 1;
    while (used.has(n)) n += 1;
    used.add(n);
    return { ...r, id: prefix === "W" ? `W${n}` : `${prefix}-${n}` };
  });
}

/** The SOW with every workstream, scope item and requirement numbered. */
export function withIds(sow: SowDocument): SowDocument {
  const workstreams = numberRows(sow.workstreams ?? [], "W", () => true);
  // Scope IDs run across every workstream and the general exclusions.
  type Item = NonNullable<SowWorkstream["scope"]>[number];
  const flat: { ws: number; i: number; row: Item }[] = [];
  workstreams.forEach((w, ws) => (w.scope ?? []).forEach((row, i) => flat.push({ ws, i, row })));
  (sow.exclusions ?? []).forEach((row, i) => flat.push({ ws: -1, i, row }));
  const numbered = numberRows(
    flat.map((f) => f.row),
    "S",
    (r) => Boolean(r.item?.trim()),
  );
  const nextWs = workstreams.map((w) => ({ ...w, scope: [...(w.scope ?? [])] }));
  const exclusions = [...(sow.exclusions ?? [])];
  flat.forEach((f, k) => {
    if (f.ws === -1) exclusions[f.i] = numbered[k]!;
    else nextWs[f.ws]!.scope![f.i] = numbered[k]!;
  });
  const requirements = numberRows(sow.requirements ?? [], "R", (r) => Boolean(r.requirement?.trim()));
  return { ...sow, workstreams: nextWs, exclusions, requirements };
}

export function money(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency: currency || "USD", maximumFractionDigits: amount % 1 ? 2 : 0 }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}

/** A suggestion's value as one line of text. */
export function describeValue(value: unknown): string {
  if (value == null) return "";
  if (typeof value === "string" || typeof value === "number") return String(value);
  const v = value as Record<string, unknown>;
  if (v.kind && v.name !== undefined) return `${KINDS.find((k) => k.id === v.kind)?.label ?? String(v.kind)}${v.name ? `: ${String(v.name)}` : ""}`;
  if (v.hub) return [v.hub, v.tier].filter(Boolean).join(" ");
  if (v.system) return [`${String(v.system)}`, v.direction, v.cadence].filter(Boolean).join(" · ");
  if (v.audience) return `${String(v.audience)}${v.topics ? `: ${String(v.topics)}` : ""}`;
  if (v.name) return `${String(v.name)}${v.problem ? ` (${String(v.problem)})` : ""}`;
  if (v.item) return `${String(v.item)}${v.quantity ? ` (${String(v.quantity)})` : ""}`;
  if (v.issue) return String(v.issue);
  return JSON.stringify(value);
}
