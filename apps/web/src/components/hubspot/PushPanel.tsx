"use client";

/**
 * Map one source (tasks, meetings, a cleaned import file…) onto a HubSpot
 * object and push it: each source field picks the property it fills (from
 * the portal's own properties), each dropdown property's values are matched
 * to its real options, fixed values apply to every record, and pushed
 * records can be linked to the client's company and deal. A preview shows
 * exactly what will be sent and what's wrong before anything is written.
 * Records go up 100 at a time; records pushed before are updated, not
 * duplicated.
 */

import { useEffect, useMemo, useState } from "react";

import { DataTable } from "@/components/project/DataTable";
import { Callout, Checkbox } from "@/components/ui";
import {
  ApiError,
  listHubSpotOwners,
  listHubSpotProperties,
  pushToHubSpot,
  type HubSpotConnection,
  type HubSpotOwner,
  type HubSpotProperty,
  type PushResponse,
} from "@/lib/api";
import {
  distinctValues,
  guessOption,
  isChoice,
  isOwner,
  pluralOf,
  prepare,
  recordUrl,
  totals,
  type Mapping,
  type PushSource,
} from "@/lib/hubspot";

const CHUNK = 100;

// Properties and owners are read once per page visit (per object type).
const propertyCache = new Map<string, Promise<HubSpotProperty[]>>();
let ownerCache: Promise<HubSpotOwner[]> | null = null;

export function useHubSpotProperties(objectType: string, enabled = true) {
  // Kept with the object they belong to, so switching objects never shows the last one's.
  const [loaded, setLoaded] = useState<{ objectType: string; list: HubSpotProperty[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!enabled || !objectType) return;
    let live = true;
    setError(null);
    if (!propertyCache.has(objectType)) propertyCache.set(objectType, listHubSpotProperties(objectType));
    propertyCache.get(objectType)!.then(
      (list) => live && setLoaded({ objectType, list }),
      (e: unknown) => {
        propertyCache.delete(objectType);
        if (live) setError(e instanceof ApiError ? e.message : "Couldn't read the portal's properties.");
      },
    );
    return () => {
      live = false;
    };
  }, [objectType, enabled, attempt]);
  const properties = loaded?.objectType === objectType ? loaded.list : null;
  return { properties, error, retry: () => setAttempt((n) => n + 1) };
}

function useOwners(enabled: boolean) {
  const [owners, setOwners] = useState<HubSpotOwner[]>([]);
  useEffect(() => {
    if (!enabled) return;
    ownerCache ??= listHubSpotOwners().catch(() => {
      ownerCache = null;
      return [];
    });
    void ownerCache.then(setOwners);
  }, [enabled]);
  return owners;
}

/** "Task Status *" (the star marks properties HubSpot needs to create a record). */
const describe = (p: HubSpotProperty) => `${p.label}${p.required_on_create ? " *" : ""}`;
const TYPE_LABEL: Record<string, string> = {
  text: "Single-line text",
  textarea: "Multi-line text",
  number: "Number",
  date: "Date",
  select: "Dropdown select",
  radio: "Radio select",
  checkbox: "Multiple checkboxes",
  booleancheckbox: "Single checkbox",
  phonenumber: "Phone number",
  html: "Rich text",
  file: "File",
};
const typeOf = (p: HubSpotProperty) => (isOwner(p) ? "HubSpot user" : p.type === "datetime" ? "Date and time" : TYPE_LABEL[p.field_type] ?? p.type);

export function PropertySelect({
  properties,
  value,
  onChange,
  label,
  placeholder = "Don't push",
}: {
  properties: HubSpotProperty[];
  value: string;
  onChange: (name: string) => void;
  label: string;
  placeholder?: string;
}) {
  const groups = useMemo(() => {
    const required = properties.filter((p) => p.required_on_create);
    const rest = properties.filter((p) => !p.required_on_create);
    return { required, rest };
  }, [properties]);
  const known = !value || properties.some((p) => p.name === value);
  return (
    <select className="input" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{placeholder}</option>
      {!known && <option value={value}>{value} (not in this portal)</option>}
      {groups.required.length > 0 && (
        <optgroup label="Required to create">
          {groups.required.map((p) => (
            <option key={p.name} value={p.name}>
              {describe(p)} · {typeOf(p)}
            </option>
          ))}
        </optgroup>
      )}
      <optgroup label="Properties">
        {groups.rest.map((p) => (
          <option key={p.name} value={p.name}>
            {describe(p)} · {typeOf(p)}
          </option>
        ))}
      </optgroup>
    </select>
  );
}

export type LinkTarget = { sourceId: string; label: string; objectType: string; id: string };

export function PushPanel({
  source,
  mapping,
  onMapping,
  connection,
  ids,
  linkTargets = [],
  matchOn = false,
  onPushed,
}: {
  source: PushSource;
  mapping: Mapping;
  onMapping: (m: Mapping) => void;
  connection: HubSpotConnection | null;
  /** HubSpot ids of this source's records pushed before (updated, not re-created). */
  ids: Record<string, string>;
  /** Pushed records this source can be linked to. */
  linkTargets?: LinkTarget[];
  /** Offer matching existing records on a unique property (imports). */
  matchOn?: boolean;
  onPushed: (result: { ids: Record<string, string>; created: number; updated: number; failed: number }) => void;
}) {
  const { properties, error, retry } = useHubSpotProperties(source.objectType, Boolean(connection?.connected || connection?.read_connected));
  const byName = useMemo(() => new Map((properties ?? []).map((p) => [p.name, p])), [properties]);
  const usesOwner = Object.values(mapping.fields).some((n) => n && byName.get(n) && isOwner(byName.get(n)!));
  const owners = useOwners(usesOwner);
  const [pushing, setPushing] = useState<{ done: number; total: number } | null>(null);
  const [results, setResults] = useState<PushResponse[] | null>(null);
  const [pushError, setPushError] = useState<string | null>(null);
  const [fixedPick, setFixedPick] = useState("");

  const prepared = useMemo(
    () => (properties ? prepare(source, mapping, properties, owners, ids) : []),
    [source, mapping, properties, owners, ids],
  );
  const withProblems = prepared.filter((r) => r.problems.length);
  const set = (patch: Partial<Mapping>) => onMapping({ ...mapping, ...patch });
  const linked = linkTargets.filter((t) => source.linkable.includes(t.sourceId));
  const canPush = Boolean(connection?.connected && connection.ok) && prepared.length > 0 && !pushing;

  if (!connection?.connected && !connection?.read_connected) {
    return <p className="t-caption">Connect HubSpot above to map these fields to the portal&apos;s properties.</p>;
  }
  if (error) {
    return (
      <Callout tone="error" title={`Couldn't read the portal's ${source.objectLabel.toLowerCase()} properties`}>
        {error}{" "}
        <button type="button" className="btn-link" onClick={retry}>
          Try again
        </button>
      </Callout>
    );
  }
  if (!properties) return <div className="skeleton" style={{ height: 160 }} aria-busy="true" />;

  const choiceFields = Object.entries(mapping.fields)
    .map(([field, name]) => ({ field, property: byName.get(name) }))
    .filter((x): x is { field: string; property: HubSpotProperty } => Boolean(x.property && isChoice(x.property)));
  const unique = properties.filter((p) => p.unique);

  const push = async () => {
    setPushError(null);
    setResults(null);
    const records = prepared;
    const responses: PushResponse[] = [];
    const pushedIds = { ...ids };
    setPushing({ done: 0, total: records.length });
    try {
      for (let start = 0; start < records.length; start += CHUNK) {
        const chunk = records.slice(start, start + CHUNK);
        const response = await pushToHubSpot(source.objectType, {
          records: chunk.map((r) => ({ ref: r.ref, id: mapping.idProperty ? null : (r.id ?? null), properties: r.properties })),
          id_property: mapping.idProperty || null,
          associate: linked.filter((t) => mapping.associate.includes(t.sourceId)).map((t) => ({ object_type: t.objectType, id: t.id })),
        });
        responses.push(response);
        for (const r of response.results) if (r.id && r.action !== "failed") pushedIds[r.ref] = r.id;
        setPushing({ done: Math.min(start + CHUNK, records.length), total: records.length });
        setResults([...responses]);
      }
    } catch (e) {
      setPushError(e instanceof ApiError ? e.message : "The push stopped. Records already sent are in HubSpot; push again to finish.");
    }
    setPushing(null);
    if (responses.length) onPushed({ ids: pushedIds, ...totals(responses) });
  };

  const sum = results ? totals(results) : null;
  const failures = (results ?? []).flatMap((r) => r.results.filter((x) => x.action === "failed"));
  const linkErrors = (results ?? []).flatMap((r) => r.association_errors);
  const labelOf = new Map(source.records.map((r) => [r.ref, r.label]));
  const sample = source.records[0]?.values ?? {};

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="stack" style={{ gap: 8 }}>
        <h4 className="t-card-title">Fields</h4>
        <DataTable
          label={`${source.title} fields`}
          columns={[
            { key: "field", label: "From the project", width: "minmax(160px, 1fr)" },
            { key: "sample", label: "Example", width: "minmax(160px, 1.1fr)" },
            { key: "property", label: `HubSpot ${source.objectLabel.toLowerCase()} property`, width: "minmax(240px, 1.4fr)" },
          ]}
          rows={source.fields.map((f) => ({
            field: <span className="dm-cell-strong">{f.label}</span>,
            sample: <span className="t-caption hs-sample">{sample[f.key] || "—"}</span>,
            property: (
              <PropertySelect
                properties={properties}
                value={mapping.fields[f.key] ?? ""}
                label={`HubSpot property for ${f.label}`}
                onChange={(name) => set({ fields: { ...mapping.fields, [f.key]: name } })}
              />
            ),
          }))}
        />
      </div>

      {choiceFields.map(({ field, property }) => {
        const values = distinctValues(source, field);
        if (!values.length) return null;
        const chosen = mapping.values[property.name] ?? {};
        return (
          <div key={property.name} className="stack" style={{ gap: 8 }}>
            <h4 className="t-card-title">
              Values for {property.label} <span className="t-caption">({typeOf(property)})</span>
            </h4>
            <DataTable
              label={`Values for ${property.label}`}
              columns={[
                { key: "value", label: "In the project", width: "minmax(160px, 1fr)" },
                { key: "option", label: "HubSpot option", width: "minmax(220px, 1.4fr)" },
              ]}
              rows={values.map((v) => {
                const current = chosen[v] ?? guessOption(v, property);
                return {
                  value: <span className="dm-value">{v}</span>,
                  option: (
                    <select
                      className="input"
                      aria-label={`HubSpot option for ${v}`}
                      value={current}
                      data-missing={!current || undefined}
                      onChange={(e) => set({ values: { ...mapping.values, [property.name]: { ...chosen, [v]: e.target.value } } })}
                    >
                      <option value="">Leave empty</option>
                      {(property.options ?? []).map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  ),
                };
              })}
            />
          </div>
        );
      })}

      <div className="stack" style={{ gap: 8 }}>
        <h4 className="t-card-title">Same value on every record</h4>
        {Object.entries(mapping.fixed).map(([name, value]) => {
          const p = byName.get(name);
          if (!p) return null;
          return (
            <div key={name} className="hs-fixed">
              <span className="dm-cell-strong">{p.label}</span>
              {isChoice(p) ? (
                <select className="input" aria-label={p.label} value={value} onChange={(e) => set({ fixed: { ...mapping.fixed, [name]: e.target.value } })}>
                  <option value="">Choose…</option>
                  {(p.options ?? []).map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              ) : (
                <input className="input" aria-label={p.label} value={value} onChange={(e) => set({ fixed: { ...mapping.fixed, [name]: e.target.value } })} />
              )}
              <button
                type="button"
                className="btn-link btn-link-danger"
                onClick={() => {
                  const fixed = { ...mapping.fixed };
                  delete fixed[name];
                  set({ fixed });
                }}
              >
                Remove
              </button>
            </div>
          );
        })}
        <div className="hs-fixed hs-fixed-add">
          <PropertySelect properties={properties} value={fixedPick} label="Add a value every record gets" placeholder="Add a property…" onChange={setFixedPick} />
          <button
            type="button"
            className="btn btn-secondary"
            disabled={!fixedPick}
            onClick={() => {
              set({ fixed: { ...mapping.fixed, [fixedPick]: mapping.fixed[fixedPick] ?? "" } });
              setFixedPick("");
            }}
          >
            Add
          </button>
        </div>
        <span className="t-caption">For example a deal&apos;s pipeline and stage, or a task&apos;s type.</span>
      </div>

      {(linked.length > 0 || source.linkable.length > 0) && (
        <div className="stack" style={{ gap: 6 }}>
          <h4 className="t-card-title">Link to</h4>
          {source.linkable.map((id) => {
            const target = linked.find((t) => t.sourceId === id);
            return (
              <div key={id} className="row">
                {target ? (
                  <Checkbox
                    checked={mapping.associate.includes(id)}
                    onChange={(on) => set({ associate: on ? [...mapping.associate, id] : mapping.associate.filter((a) => a !== id) })}
                  >
                    {target.label}
                  </Checkbox>
                ) : (
                  <span className="t-caption">The {id === "company" ? "client company" : "project deal"} once it&apos;s pushed.</span>
                )}
              </div>
            );
          })}
        </div>
      )}

      {matchOn && (
        <label className="field" style={{ maxWidth: 420 }}>
          <span className="field-label">Update records that already exist, matched on</span>
          <select className="input" value={mapping.idProperty} onChange={(e) => set({ idProperty: e.target.value })}>
            <option value="">Nothing: always create new records</option>
            {unique.map((p) => (
              <option key={p.name} value={p.name}>
                {p.label}
              </option>
            ))}
          </select>
          <span className="t-caption">
            {unique.length ? "Rows with the same value update that record instead of creating a duplicate." : "This object has no unique property to match on."}
          </span>
        </label>
      )}

      <div className="stack" style={{ gap: 8 }}>
        <h4 className="t-card-title">
          Preview{" "}
          <span className="t-caption">
            {prepared.length} {prepared.length === 1 ? "record" : "records"}
            {Object.keys(ids).length > 0 && !mapping.idProperty ? ` · ${prepared.filter((r) => r.id).length} already in HubSpot will be updated` : ""}
          </span>
        </h4>
        {withProblems.length > 0 && (
          <Callout tone="warning" title={`${withProblems.length} ${withProblems.length === 1 ? "record has" : "records have"} something HubSpot won't accept`}>
            <ul className="hs-problems">
              {withProblems.slice(0, 6).map((r) => (
                <li key={r.ref}>
                  <b>{r.label}</b>: {r.problems.join("; ")}
                </li>
              ))}
              {withProblems.length > 6 && <li>…and {withProblems.length - 6} more</li>}
            </ul>
            Those values are left out; a record missing a required property is refused and listed after the push.
          </Callout>
        )}
        <DataTable
          label="What will be sent"
          empty="Map at least one field."
          columns={[
            { key: "record", label: "Record", width: "minmax(160px, 1fr)" },
            { key: "props", label: "Properties sent", width: "minmax(280px, 2.4fr)" },
            { key: "state", label: "", width: "110px" },
          ]}
          rows={prepared.slice(0, 5).map((r) => ({
            record: <span className="dm-cell-strong">{r.label}</span>,
            props: (
              <span className="hs-props">
                {Object.entries(r.properties).map(([k, v]) => (
                  <span key={k}>
                    <b>{byName.get(k)?.label ?? k}</b> {v.length > 80 ? `${v.slice(0, 80)}…` : v}
                  </span>
                ))}
              </span>
            ),
            state: <span className={`pill ${r.id ? "pill-stage" : "pill-ok"}`}>{r.id ? "Update" : "New"}</span>,
          }))}
        />
      </div>

      <div className="row" style={{ flexWrap: "wrap", alignItems: "center" }}>
        <button type="button" className="btn btn-primary" disabled={!canPush} onClick={() => void push()}>
          {pushing ? `Pushing ${pushing.done} of ${pushing.total}…` : `Push ${prepared.length} ${prepared.length === 1 ? source.objectLabel.toLowerCase() : pluralOf(source.objectLabel.toLowerCase())} to HubSpot`}
        </button>
        {!connection?.connected && <span className="t-caption">Add a push token above to push.</span>}
        {connection?.connected && !connection.ok && <span className="t-caption">HubSpot didn&apos;t accept the push token: check it above.</span>}
      </div>

      {pushError && <Callout tone="error" title="The push stopped">{pushError}</Callout>}
      {sum && (
        <Callout tone={sum.failed ? "warning" : "success"} title={`${sum.created} created · ${sum.updated} updated · ${sum.failed} failed`}>
          {failures.length > 0 && (
            <ul className="hs-problems">
              {failures.slice(0, 20).map((f) => (
                <li key={f.ref}>
                  <b>{labelOf.get(f.ref) ?? f.ref}</b>: {f.error}
                </li>
              ))}
              {failures.length > 20 && <li>…and {failures.length - 20} more</li>}
            </ul>
          )}
          {linkErrors.length > 0 && <p>Some links weren&apos;t made: {linkErrors.join(" ")}</p>}
          {(() => {
            const first = (results ?? []).flatMap((r) => r.results).find((x) => x.id && x.action !== "failed");
            const url = first?.id ? recordUrl(connection?.ui_domain ?? "", connection?.portal_id, source.objectType, first.id) : null;
            return url ? (
              <a className="btn-link" href={url} target="_blank" rel="noreferrer">
                Open {labelOf.get(first!.ref) ?? "the record"} in HubSpot
              </a>
            ) : null;
          })()}
        </Callout>
      )}
    </div>
  );
}
