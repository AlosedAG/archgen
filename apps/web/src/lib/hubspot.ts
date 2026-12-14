/**
 * HubSpot push: what can be pushed from a project (its tasks, meetings, the
 * client's company and the project's deal), how each source field maps to a
 * HubSpot property, and turning values into what HubSpot accepts.
 *
 * A mapping says, per source field, which property it fills; per dropdown
 * property, which HubSpot option each source value becomes; and any fixed
 * values every record gets (a deal's pipeline and stage, say). Mappings and
 * the HubSpot ids of records already pushed are saved as the project's
 * "hubspot" module state, so pushing again updates those records instead of
 * creating duplicates.
 */

import type { HubSpotOwner, HubSpotProperty, Member, Project, PushResponse } from "./api";
import type { DiscoveryState } from "./discovery-state";
import type { ScheduleState } from "./schedule-state";
import { STAGES, type TasksState } from "./tasks-state";

// ---- Sources ------------------------------------------------------------------------------

export type FieldKind = "text" | "longtext" | "number" | "date" | "datetime" | "bool" | "person" | "choice";

export type SourceField = { key: string; label: string; kind: FieldKind };

export type SourceRecord = { ref: string; label: string; values: Record<string, string> };

export type Mapping = {
  /** Source field key → HubSpot property name ("" = not pushed). */
  fields: Record<string, string>;
  /** Per dropdown property: source value → HubSpot option value. */
  values: Record<string, Record<string, string>>;
  /** Property → value every record gets. */
  fixed: Record<string, string>;
  /** Other sources' records to link each pushed record to ("company", "deal"). */
  associate: string[];
  /** Match existing records on this unique property instead of creating new ones. */
  idProperty: string;
};

export type PushSource = {
  id: string;
  title: string;
  description: string;
  /** HubSpot object type (API name) and how people call it. */
  objectType: string;
  objectLabel: string;
  fields: SourceField[];
  records: SourceRecord[];
  /** Why there's nothing to push, when records is empty. */
  empty: string;
  defaults: Mapping;
  /** Sources this one can be linked to once they're pushed. */
  linkable: string[];
};

export const EMPTY_MAPPING: Mapping = { fields: {}, values: {}, fixed: {}, associate: [], idProperty: "" };

/** What ``listMembers`` gives: enough to turn a member into a HubSpot owner by email. */
type People = Pick<Member, "id" | "email" | "name">[];

const iso = (date: string, time = "09:00") => {
  const d = new Date(`${date}T${time || "09:00"}`);
  return Number.isNaN(d.getTime()) ? "" : d.toISOString();
};

export function companySource(project: Project, discovery: DiscoveryState | null): PushSource {
  const name = (discovery?.clientName || project.client_name || project.name).trim();
  const website = (discovery?.clientWebsite || discovery?.companyOverview?.website || "").trim();
  const domain = website.replace(/^[a-z]+:\/\//i, "").replace(/^www\./i, "").split(/[/?#]/)[0] ?? "";
  return {
    id: "company",
    title: "Client company",
    description: "The client as a company record: name, website and industry from Discovery.",
    objectType: "companies",
    objectLabel: "Company",
    fields: [
      { key: "name", label: "Company name", kind: "text" },
      { key: "domain", label: "Website domain", kind: "text" },
      { key: "website", label: "Website URL", kind: "text" },
      { key: "industry", label: "Business type", kind: "choice" },
    ],
    records: name
      ? [{ ref: "company", label: name, values: { name, domain, website: website && !/^https?:/i.test(website) ? `https://${website}` : website, industry: discovery?.businessType ?? "" } }]
      : [],
    empty: "Add the client's name to the project first.",
    defaults: { ...EMPTY_MAPPING, fields: { name: "name", domain: "domain", website: "website", industry: "" } },
    linkable: [],
  };
}

export function dealSource(project: Project, schedule: ScheduleState | null): PushSource {
  return {
    id: "deal",
    title: "Project deal",
    description: "The engagement as a deal: name, close date (the go-live date) and the person in charge as its owner.",
    objectType: "deals",
    objectLabel: "Deal",
    fields: [
      { key: "name", label: "Project name", kind: "text" },
      { key: "close", label: "Go-live date (Schedule)", kind: "date" },
      { key: "start", label: "Start date (Schedule)", kind: "date" },
      { key: "owner", label: "Person in charge", kind: "person" },
    ],
    records: [
      {
        ref: "deal",
        label: project.name,
        values: { name: project.name, close: schedule?.settings.goLiveDate ?? "", start: schedule?.settings.startDate ?? "", owner: project.lead?.email ?? "" },
      },
    ],
    empty: "",
    defaults: { ...EMPTY_MAPPING, fields: { name: "dealname", close: "closedate", start: "", owner: "hubspot_owner_id" }, associate: ["company"] },
    linkable: ["company"],
  };
}

export function tasksSource(tasks: TasksState | null, people: People): PushSource {
  const stageName = Object.fromEntries(STAGES.map((s) => [s.id, s.name]));
  const email = (id: string | null) => people.find((p) => p.id === id)?.email ?? "";
  const records = (tasks?.tasks ?? []).map((t) => {
    const stage = tasks!.stages[t.stage];
    const due = t.done && t.doneAt ? t.doneAt.slice(0, 10) : (stage.finishedOn ?? new Date().toISOString().slice(0, 10));
    return {
      ref: t.id,
      label: t.title,
      values: {
        title: t.title,
        body: [t.source && `Source: ${t.source}`, t.notes].filter(Boolean).join("\n\n"),
        status: t.done ? "Done" : "Open",
        due,
        stage: stageName[t.stage] ?? t.stage,
        owner: email(stage.ownerId),
      },
    };
  });
  return {
    id: "tasks",
    title: "Tasks",
    description: "The project's task tracker as HubSpot tasks: done or not, due date, and the stage owner as the task owner.",
    objectType: "tasks",
    objectLabel: "Task",
    fields: [
      { key: "title", label: "Task", kind: "text" },
      { key: "body", label: "Source and notes", kind: "longtext" },
      { key: "status", label: "Done / Open", kind: "choice" },
      { key: "due", label: "Due (checked or stage finish date, else today)", kind: "datetime" },
      { key: "stage", label: "Stage", kind: "choice" },
      { key: "owner", label: "Stage owner", kind: "person" },
    ],
    records,
    empty: "This project has no tasks yet: add them on the Tasks page.",
    defaults: {
      ...EMPTY_MAPPING,
      fields: { title: "hs_task_subject", body: "hs_task_body", status: "hs_task_status", due: "hs_timestamp", stage: "", owner: "hubspot_owner_id" },
      values: { hs_task_status: { Done: "COMPLETED", Open: "NOT_STARTED" } },
      fixed: { hs_task_type: "TODO" },
      associate: ["company", "deal"],
    },
    linkable: ["company", "deal"],
  };
}

export function meetingsSource(schedule: ScheduleState | null): PushSource {
  const dated = (schedule?.meetings ?? []).filter((m) => m.date);
  const status: Record<string, string> = { tentative: "Tentative", confirmed: "Confirmed", done: "Done", cancelled: "Cancelled" };
  return {
    id: "meetings",
    title: "Meetings",
    description: "The Schedule Planner's meetings (those with a date) as HubSpot meetings, with agenda, link and outcome.",
    objectType: "meetings",
    objectLabel: "Meeting",
    fields: [
      { key: "title", label: "Meeting", kind: "text" },
      { key: "body", label: "Purpose and agenda", kind: "longtext" },
      { key: "start", label: "Start", kind: "datetime" },
      { key: "end", label: "End", kind: "datetime" },
      { key: "link", label: "Video link", kind: "text" },
      { key: "location", label: "Location", kind: "text" },
      { key: "status", label: "Status", kind: "choice" },
    ],
    records: dated.map((m) => {
      const start = iso(m.date, m.time);
      const end = start ? new Date(new Date(start).getTime() + (m.duration || 60) * 60_000).toISOString() : "";
      return {
        ref: m.id,
        label: `${m.title} · ${m.date}`,
        values: {
          title: m.title,
          body: [m.purpose, m.agenda.length ? `Agenda:\n${m.agenda.map((a) => `- ${a}`).join("\n")}` : ""].filter(Boolean).join("\n\n"),
          start,
          end,
          link: m.link,
          location: m.location,
          status: status[m.status] ?? m.status,
        },
      };
    }),
    empty: "No meetings with a date yet: plan them in the Schedule Planner.",
    defaults: {
      ...EMPTY_MAPPING,
      fields: {
        title: "hs_meeting_title",
        body: "hs_meeting_body",
        start: "hs_meeting_start_time",
        end: "hs_meeting_end_time",
        link: "hs_meeting_external_url",
        location: "hs_meeting_location",
        status: "hs_meeting_outcome",
      },
      values: { hs_meeting_outcome: { Tentative: "SCHEDULED", Confirmed: "SCHEDULED", Done: "COMPLETED", Cancelled: "CANCELED" } },
      associate: ["company", "deal"],
    },
    linkable: ["company", "deal"],
  };
}

// ---- Saved state ----------------------------------------------------------------------------

export type PushLog = {
  portalId: number | null;
  /** Source record ref → HubSpot record id. */
  ids: Record<string, string>;
  at: string;
  by: string;
  created: number;
  updated: number;
  failed: number;
};

export type HubSpotState = { mappings: Record<string, Mapping>; pushed: Record<string, PushLog> };

export function normalizeHubSpot(raw: unknown): HubSpotState {
  const s = (typeof raw === "object" && raw ? raw : {}) as Partial<HubSpotState>;
  return { mappings: s.mappings ?? {}, pushed: s.pushed ?? {} };
}

/** The saved mapping, with any field the source gained since filled from its defaults. */
export function mappingFor(state: HubSpotState, source: PushSource): Mapping {
  const saved = state.mappings[source.id];
  if (!saved) return source.defaults;
  return {
    ...EMPTY_MAPPING,
    ...saved,
    fields: { ...source.defaults.fields, ...saved.fields },
  };
}

/** HubSpot ids pushed to this portal before (ids from another portal are ignored). */
export function pushedIds(state: HubSpotState, sourceId: string, portalId: number | null | undefined): Record<string, string> {
  const log = state.pushed[sourceId];
  return log && portalId && log.portalId === portalId ? log.ids : {};
}

// ---- Values -------------------------------------------------------------------------------

export const fold = (v: string) => v.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "");

export const isChoice = (p: HubSpotProperty) => p.type === "enumeration" && p.field_type !== "booleancheckbox";
export const isOwner = (p: HubSpotProperty) => /(^|_)owner_id$/.test(p.name) || p.name === "hubspot_owner_id";

/** The HubSpot option a value most likely is: same value, or same label, ignoring case and punctuation. */
export function guessOption(value: string, property: HubSpotProperty): string {
  const key = fold(value);
  if (!key) return "";
  const options = property.options ?? [];
  return (options.find((o) => fold(o.value) === key) ?? options.find((o) => fold(o.label) === key))?.value ?? "";
}

const TRUE = new Set(["true", "yes", "y", "si", "1", "x", "done", "checked", "on"]);
const FALSE = new Set(["false", "no", "n", "0", "open", "unchecked", "off"]);

export type Converted = { value: string; problem?: string };

/** One value as ``property`` accepts it. */
export function convert(raw: string, property: HubSpotProperty, mapping: Mapping, owners: HubSpotOwner[]): Converted {
  const v = (raw ?? "").trim();
  if (!v) return { value: "" };
  if (isOwner(property)) {
    const owner = owners.find((o) => o.email.toLowerCase() === v.toLowerCase() || o.id === v);
    return owner ? { value: owner.id } : { value: "", problem: `No HubSpot user with the email ${v}` };
  }
  if (property.type === "bool" || property.field_type === "booleancheckbox") {
    const key = fold(v);
    if (TRUE.has(key)) return { value: "true" };
    if (FALSE.has(key)) return { value: "false" };
    return { value: "", problem: `“${v}” isn't yes or no` };
  }
  if (isChoice(property)) {
    const chosen = mapping.values[property.name] ?? {};
    const parts = property.field_type === "checkbox" ? v.split(/\s*;\s*/) : [v];
    const mapped = parts.map((p) => chosen[p] ?? guessOption(p, property));
    const missing = parts.filter((_, i) => !mapped[i]);
    if (missing.length) return { value: mapped.filter(Boolean).join(";"), problem: `“${missing.join("”, “")}” isn't an option of ${property.label}` };
    return { value: mapped.join(";") };
  }
  if (property.type === "number") {
    const n = v.replace(/[^\d.,-]/g, "").replace(/,(?=\d{3}\b)/g, "").replace(",", ".");
    return Number.isFinite(Number(n)) && n !== "" ? { value: n } : { value: "", problem: `“${v}” isn't a number` };
  }
  if (property.type === "date") {
    const d = v.slice(0, 10);
    return /^\d{4}-\d{2}-\d{2}$/.test(d) ? { value: d } : { value: "", problem: `“${v}” isn't a date` };
  }
  if (property.type === "datetime") {
    const t = /^\d{4}-\d{2}-\d{2}$/.test(v) ? new Date(`${v}T12:00`) : new Date(v);
    return Number.isNaN(t.getTime()) ? { value: "", problem: `“${v}” isn't a date` } : { value: t.toISOString() };
  }
  return { value: v };
}

export type PreparedRecord = { ref: string; label: string; id?: string; properties: Record<string, string>; problems: string[] };

/** Every record's properties as they'll be sent, with what's wrong with each. */
export function prepare(
  source: PushSource,
  mapping: Mapping,
  properties: HubSpotProperty[],
  owners: HubSpotOwner[],
  ids: Record<string, string>,
): PreparedRecord[] {
  const byName = new Map(properties.map((p) => [p.name, p]));
  const required = properties.filter((p) => p.required_on_create).map((p) => p.name);
  return source.records.map((r) => {
    const props: Record<string, string> = {};
    const problems: string[] = [];
    for (const [name, value] of Object.entries(mapping.fixed)) if (byName.has(name) && value) props[name] = value;
    for (const [field, name] of Object.entries(mapping.fields)) {
      const property = name ? byName.get(name) : undefined;
      if (!property) continue;
      let value = r.values[field] ?? "";
      // Datetime fields mapped onto a date property: keep the day.
      if (property.type === "date" && value.includes("T")) value = new Date(value).toISOString().slice(0, 10);
      const out = convert(value, property, mapping, owners);
      if (out.value) props[name] = out.value;
      if (out.problem) problems.push(out.problem);
    }
    const id = ids[r.ref];
    if (!id && !mapping.idProperty) {
      for (const name of required) if (!props[name]) problems.push(`${byName.get(name)?.label ?? name} is required by HubSpot`);
    }
    return { ref: r.ref, label: r.label, id, properties: props, problems };
  });
}

/** Distinct values of a source field, for mapping them to dropdown options. */
export function distinctValues(source: PushSource, field: string): string[] {
  const values = source.records.flatMap((r) => (r.values[field] ?? "").split(/\s*;\s*/)).map((v) => v.trim()).filter(Boolean);
  return [...new Set(values)].slice(0, 80);
}

export const totals = (responses: PushResponse[]) => ({
  created: responses.reduce((n, r) => n + r.created, 0),
  updated: responses.reduce((n, r) => n + r.updated, 0),
  failed: responses.reduce((n, r) => n + r.failed, 0),
});

/** A link to a record in HubSpot (companies, contacts, deals and tickets have record pages). */
export function recordUrl(uiDomain: string, portalId: number | null | undefined, objectType: string, id: string): string | null {
  const typeId: Record<string, string> = { contacts: "0-1", companies: "0-2", deals: "0-3", tickets: "0-5" };
  if (!portalId || !typeId[objectType]) return null;
  return `https://${uiDomain || "app.hubspot.com"}/contacts/${portalId}/record/${typeId[objectType]}/${id}`;
}

/** "company" → "companies", "task" → "tasks". */
export const pluralOf = (noun: string) => (/[^aeiou]y$/i.test(noun) ? `${noun.slice(0, -1)}ies` : `${noun}s`);

/** The objects a client's data file can be imported into. */
export const OBJECTS = [
  { id: "contacts", label: "Contacts", one: "Contact" },
  { id: "companies", label: "Companies", one: "Company" },
  { id: "deals", label: "Deals", one: "Deal" },
  { id: "tickets", label: "Tickets", one: "Ticket" },
] as const;
