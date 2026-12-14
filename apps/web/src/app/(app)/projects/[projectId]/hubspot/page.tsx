"use client";

/**
 * HubSpot: connect the client's portal for pushing, then push the project's
 * work into it — the client company, the project as a deal, its tasks and
 * its meetings — each mapped field by field onto the portal's own
 * properties and dropdown options. Mappings and the HubSpot ids of pushed
 * records are saved with the project (module "hubspot"), so pushing again
 * updates records instead of duplicating them.
 *
 * Pushing uses its own token (a private app with write scopes). The audit
 * pages keep the read-only token, so they still can't change anything.
 */

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAppSession } from "@/components/AppSession";
import { PushPanel, type LinkTarget } from "@/components/hubspot/PushPanel";
import { NavIcon } from "@/components/NavIcons";
import { ProjectHeader } from "@/components/project/ProjectHeader";
import { SaveBanner } from "@/components/project/SaveBanner";
import { Callout } from "@/components/ui";
import {
  ApiError,
  deleteSecret,
  getHubSpotConnection,
  getModuleState,
  listMembers,
  setSecret,
  type HubSpotConnection,
  type Member,
} from "@/lib/api";
import { normalizeState as normalizeDiscovery, type DiscoveryState } from "@/lib/discovery-state";
import {
  companySource,
  dealSource,
  mappingFor,
  meetingsSource,
  normalizeHubSpot,
  pluralOf,
  pushedIds,
  tasksSource,
  type HubSpotState,
  type PushSource,
} from "@/lib/hubspot";
import { useModuleState } from "@/lib/module-state";
import { normalizeSchedule, type ScheduleState } from "@/lib/schedule-state";
import { normalizeTasks, type TasksState } from "@/lib/tasks-state";

const PUSH_TOKEN = "hubspot_push_token";

const SCOPES = [
  ["crm.objects.companies.read / .write", "the client company"],
  ["crm.objects.deals.read / .write", "the project deal"],
  ["crm.objects.contacts.read / .write", "contacts, and the tasks and meetings HubSpot files with them"],
  ["crm.objects.owners.read", "assigning owners by email"],
  ["tickets", "tickets, if you import them"],
] as const;

type Sources = { discovery: DiscoveryState | null; tasks: TasksState | null; schedule: ScheduleState | null; members: Member[] };

async function loadSources(projectId: string): Promise<Sources> {
  const read = async <T,>(module: string, normalize: (raw: unknown) => T) => {
    try {
      const saved = await getModuleState(projectId, module);
      return saved.data && Object.keys(saved.data).length ? normalize(saved.data) : null;
    } catch {
      return null;
    }
  };
  const [discovery, tasks, schedule, members] = await Promise.all([
    read("discovery", (raw) => normalizeDiscovery(raw)),
    read("tasks", normalizeTasks),
    read("schedule", normalizeSchedule),
    listMembers().catch(() => [] as Member[]),
  ]);
  return { discovery, tasks, schedule, members };
}

// ---- Connection ---------------------------------------------------------------------------

function ConnectCard({ connection, onChange }: { connection: HubSpotConnection | null; onChange: () => void }) {
  const { me } = useAppSession();
  const [token, setToken] = useState("");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await setSecret(PUSH_TOKEN, token);
      setToken("");
      setEditing(false);
      onChange();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't save the token.");
    }
    setBusy(false);
  };

  const status = !connection
    ? null
    : !connection.connected
      ? { tone: "badge-neutral", text: "Not connected" }
      : connection.ok
        ? { tone: "badge-success", text: "Connected" }
        : { tone: "badge-review", text: "Token not accepted" };

  return (
    <section className="card stack" style={{ gap: 14 }} aria-labelledby="hs-connect">
      <div className="heading-row" style={{ flexWrap: "wrap" }}>
        <h2 id="hs-connect" className="t-section">
          1 · Connect the client&apos;s portal
        </h2>
        {status && <span className={`badge ${status.tone}`}>{status.text}</span>}
      </div>

      {connection === null ? (
        <div className="skeleton" style={{ height: 60 }} aria-busy="true" />
      ) : (
        <>
          {connection.connected && connection.ok && (
            <dl className="hs-portal">
              <div>
                <dt>Portal</dt>
                <dd>{connection.portal_id}</dd>
              </div>
              <div>
                <dt>Account</dt>
                <dd>{connection.account_type || "—"}</dd>
              </div>
              <div>
                <dt>Time zone</dt>
                <dd>{connection.time_zone || "—"}</dd>
              </div>
              <div>
                <dt>Push token</dt>
                <dd>…{connection.hint}</dd>
              </div>
            </dl>
          )}
          {connection.connected && !connection.ok && (
            <Callout tone="error" title="HubSpot didn't accept the push token">
              {connection.error || "It may have been revoked or rotated. Replace it with the private app's current token."}
            </Callout>
          )}
          {!connection.connected && (
            <p className="t-description">
              Pushing needs a token with write access, kept apart from the read-only token the audit pages use (
              {connection.read_connected ? "that one is connected, so the mappings below can already read the portal" : "not set yet either"}).
            </p>
          )}

          <details className="dm-auto" open={!connection.connected}>
            <summary>How to get a push token</summary>
            <ol className="hs-steps">
              <li>
                In the client&apos;s HubSpot portal, open <b>Settings</b> and search for <b>Private apps</b> (a super admin can create one).
              </li>
              <li>
                Create an app named, for example, <i>The Hub Zone push</i>, and on its <b>Scopes</b> tab tick:
                <ul>
                  {SCOPES.map(([scope, why]) => (
                    <li key={scope}>
                      <code>{scope}</code>: {why}
                    </li>
                  ))}
                </ul>
              </li>
              <li>Create the app, copy its access token (it starts with <code>pat-</code>) and paste it below.</li>
            </ol>
            <p className="t-caption">If a push needs a scope you didn&apos;t tick, HubSpot names it in the error, and you can add it to the same app.</p>
          </details>

          {!me.is_admin ? (
            <p className="t-caption">Only workspace owners and admins can add or replace the token.</p>
          ) : connection.connected && !editing ? (
            <div className="row">
              <button type="button" className="btn btn-secondary" onClick={onChange}>
                Check again
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setEditing(true)}>
                Replace token
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={async () => {
                  setError(null);
                  try {
                    await deleteSecret(PUSH_TOKEN);
                    onChange();
                  } catch (e) {
                    setError(e instanceof ApiError ? e.message : "Couldn't remove the token.");
                  }
                }}
              >
                Disconnect
              </button>
            </div>
          ) : (
            <form
              className="inline-form"
              onSubmit={(e) => {
                e.preventDefault();
                void save();
              }}
            >
              <label className="field">
                <span className="field-label">{connection.connected ? "New push token" : "Push token"}</span>
                <input
                  className="input"
                  type="password"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="pat-na1-…"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
              </label>
              <button type="submit" className="btn btn-primary" disabled={busy || token.trim().length < 8}>
                {busy ? "Connecting…" : "Connect"}
              </button>
              {connection.connected && (
                <button type="button" className="btn-link" onClick={() => setEditing(false)}>
                  Cancel
                </button>
              )}
            </form>
          )}
          {error && <Callout tone="error" title="Something went wrong">{error}</Callout>}
        </>
      )}
    </section>
  );
}

// ---- One thing to push --------------------------------------------------------------------

function when(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function SourceCard({
  source,
  state,
  open,
  onToggle,
  connection,
  linkTargets,
  change,
}: {
  source: PushSource;
  state: HubSpotState;
  open: boolean;
  onToggle: () => void;
  connection: HubSpotConnection | null;
  linkTargets: LinkTarget[];
  change: (updater: (s: HubSpotState) => HubSpotState) => void;
}) {
  const { me } = useAppSession();
  const log = state.pushed[source.id];
  const ids = pushedIds(state, source.id, connection?.portal_id);
  const inHubSpot = source.records.filter((r) => ids[r.ref]).length;
  const count = source.records.length;

  return (
    <li className="hs-source" data-open={open}>
      <button type="button" className="hs-source-head" aria-expanded={open} onClick={onToggle}>
        <span className="hs-source-title">
          <b>{source.title}</b>
          <span className="t-caption">
            → HubSpot {pluralOf(source.objectLabel.toLowerCase())} · {source.description}
          </span>
        </span>
        <span className="hs-source-meta">
          <span className="pill pill-idle">
            {count} {count === 1 ? "record" : "records"}
          </span>
          {inHubSpot > 0 && <span className="pill pill-ok">{inHubSpot} in HubSpot</span>}
          {log && <span className="t-caption">Last pushed {when(log.at)}{log.failed ? ` · ${log.failed} failed` : ""}</span>}
          <span className="btn btn-secondary">{open ? "Close" : "Map & push"}</span>
        </span>
      </button>
      {open && (
        <div className="hs-source-body">
          {count === 0 ? (
            <p className="t-caption">{source.empty}</p>
          ) : (
            <PushPanel
              source={source}
              mapping={mappingFor(state, source)}
              onMapping={(m) => change((s) => ({ ...s, mappings: { ...s.mappings, [source.id]: m } }))}
              connection={connection}
              ids={ids}
              linkTargets={linkTargets}
              onPushed={(r) =>
                change((s) => ({
                  ...s,
                  pushed: {
                    ...s.pushed,
                    [source.id]: { portalId: connection?.portal_id ?? null, at: new Date().toISOString(), by: me.name || me.email, ...r },
                  },
                }))
              }
            />
          )}
        </div>
      )}
    </li>
  );
}

// ---- Page ---------------------------------------------------------------------------------

export default function HubSpotPage() {
  const { project } = useAppSession();
  const projectId = project?.id ?? "";
  const store = useModuleState<HubSpotState>(projectId, "hubspot", normalizeHubSpot);
  const [connection, setConnection] = useState<HubSpotConnection | null>(null);
  const [connError, setConnError] = useState<string | null>(null);
  const [sources, setSources] = useState<Sources | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const refresh = useCallback(() => {
    setConnError(null);
    getHubSpotConnection()
      .then(setConnection)
      .catch((e: unknown) => setConnError(e instanceof ApiError ? e.message : "Couldn't check the HubSpot connection."));
  }, []);

  useEffect(refresh, [refresh]);
  useEffect(() => {
    if (projectId) void loadSources(projectId).then(setSources);
  }, [projectId]);

  const list = useMemo(() => {
    if (!project || !sources) return [];
    return [
      companySource(project, sources.discovery),
      dealSource(project, sources.schedule),
      tasksSource(sources.tasks, sources.members),
      meetingsSource(sources.schedule),
    ];
  }, [project, sources]);

  // The client company and deal, once pushed to this portal, can be linked from the others.
  const linkTargets: LinkTarget[] = list
    .filter((s) => s.id === "company" || s.id === "deal")
    .flatMap((s) => {
      const id = pushedIds(store.state, s.id, connection?.portal_id)[s.id];
      return id ? [{ sourceId: s.id, label: `${s.title}: ${s.records[0]?.label ?? ""}`, objectType: s.objectType, id }] : [];
    });

  if (!project) return null;
  return (
    <>
      <ProjectHeader
        eyebrow="HUBSPOT / CONNECT & PUSH"
        title="HubSpot"
        description="Connect the client's portal and push this project's company, deal, tasks and meetings into it, mapped to the portal's own properties."
      />
      <div className="page-content">
        {connError && <Callout tone="error" title="Couldn't reach HubSpot">{connError}</Callout>}
        <ConnectCard connection={connection} onChange={refresh} />

        <section className="card stack" style={{ gap: 14 }} aria-labelledby="hs-push">
          <div className="heading-row" style={{ flexWrap: "wrap" }}>
            <h2 id="hs-push" className="t-section">
              2 · Push to HubSpot
            </h2>
            <span className="t-caption">Push the company and deal first so tasks and meetings can be linked to them.</span>
          </div>
          {store.loaded && <SaveBanner store={store} />}
          {!store.loaded || !sources ? (
            <div className="skeleton" style={{ height: 220 }} aria-busy="true" />
          ) : (
            <ul className="hs-sources">
              {list.map((source) => (
                <SourceCard
                  key={source.id}
                  source={source}
                  state={store.state}
                  open={open === source.id}
                  onToggle={() => setOpen(open === source.id ? null : source.id)}
                  connection={connection}
                  linkTargets={linkTargets}
                  change={store.change}
                />
              ))}
              <li className="hs-source">
                <Link className="hs-source-head" href="/tools/data-migration">
                  <span className="hs-source-title">
                    <b>A client&apos;s data file</b>
                    <span className="t-caption">
                      → HubSpot contacts, companies, deals or tickets · Clean a CSV or Excel export in Data Migration, then push it from
                      its last step.
                    </span>
                  </span>
                  <span className="hs-source-meta">
                    <span className="btn btn-secondary">
                      <NavIcon name="upload" size={16} /> Open Data Migration
                    </span>
                  </span>
                </Link>
              </li>
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
