"use client";

/**
 * Users: add people and manage them in every workspace. Only for the app's
 * user administrators (ARCHSCOPE_USER_ADMINS on the API); the API refuses
 * everyone else too. A new user gets a temporary password, shown once with
 * a message ready to send them; they change it on their Account page.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import { useAppSession } from "@/components/AppSession";
import { PageHeader } from "@/components/PageHeader";
import { Callout, Checkbox } from "@/components/ui";
import {
  addUser,
  ApiError,
  getAuthConfig,
  listAllWorkspaces,
  listUsers,
  removeUserWorkspace,
  resetUserPassword,
  setUserWorkspace,
  updateUser,
  type ManagedUser,
  type Role,
  type WorkspaceSummary,
} from "@/lib/api";

const ROLES: { id: Role; label: string; hint: string }[] = [
  { id: "member", label: "Member", hint: "Works on projects." },
  { id: "admin", label: "Admin", hint: "Also manages keys, Hubzy answers and the clause library." },
  { id: "owner", label: "Owner", hint: "Everything an admin can, and owns the workspace." },
];
const NEW = "__new__";

const message = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

function when(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "Never";
}

/** The password, with a copy button and a message ready to send. */
function Credentials({ email, name, password, onClose }: { email: string; name: string; password: string; onClose: () => void }) {
  const [copied, setCopied] = useState<"password" | "message" | null>(null);
  const signIn = typeof window === "undefined" ? "/login" : `${window.location.origin}/login`;
  const text = `Hi ${name.split(" ")[0] || "there"},\n\nYour account on The Hub Zone is ready.\n\nSign in at ${signIn}\nEmail: ${email}\nTemporary password: ${password}\n\nPlease change the password after you sign in (your name, top right → Account).`;
  const copy = async (what: "password" | "message") => {
    await navigator.clipboard.writeText(what === "password" ? password : text);
    setCopied(what);
  };
  return (
    <Callout tone="success" title={`Temporary password for ${email}`}>
      <p>
        <code className="users-password">{password}</code>
      </p>
      <p className="t-caption">It&apos;s shown only now. Send it to them; they change it after signing in.</p>
      <pre className="users-message">{text}</pre>
      <div className="row" style={{ flexWrap: "wrap" }}>
        <button type="button" className="btn btn-secondary" onClick={() => void copy("password")}>
          {copied === "password" ? "Copied" : "Copy password"}
        </button>
        <button type="button" className="btn btn-secondary" onClick={() => void copy("message")}>
          {copied === "message" ? "Copied" : "Copy message"}
        </button>
        <button type="button" className="btn-link" onClick={onClose}>
          Done
        </button>
      </div>
    </Callout>
  );
}

function AddUser({
  workspaces,
  google,
  defaultWorkspace,
  onAdded,
}: {
  workspaces: WorkspaceSummary[];
  google: boolean;
  defaultWorkspace: string;
  onAdded: (user: ManagedUser, password: string | null) => void;
}) {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [workspace, setWorkspace] = useState(defaultWorkspace);
  const [newWorkspace, setNewWorkspace] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [googleOnly, setGoogleOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await addUser({
        email,
        name,
        role,
        workspace_id: workspace === NEW ? null : workspace,
        new_workspace: workspace === NEW ? newWorkspace : "",
        google_only: googleOnly,
      });
      onAdded(created.user, created.temporary_password ?? null);
      setEmail("");
      setName("");
      setNewWorkspace("");
      setRole("member");
      setGoogleOnly(false);
      if (workspace === NEW) setWorkspace(created.user.memberships[0]?.workspace_id ?? defaultWorkspace);
    } catch (e) {
      setError(message(e, "The user wasn't added."));
    }
    setBusy(false);
  };

  return (
    <section className="card stack" style={{ gap: 14 }} aria-labelledby="users-add">
      <h2 id="users-add" className="t-section">
        Add a user
      </h2>
      <form
        className="users-form"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <label className="field">
          <span className="field-label">Email</span>
          <input className="input" type="email" required autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          <span className="field-label">Name</span>
          <input className="input" autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="field">
          <span className="field-label">Workspace</span>
          <select className="input" value={workspace} onChange={(e) => setWorkspace(e.target.value)}>
            {workspaces.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name} ({w.members})
              </option>
            ))}
            <option value={NEW}>New workspace…</option>
          </select>
        </label>
        {workspace === NEW && (
          <label className="field">
            <span className="field-label">New workspace name</span>
            <input className="input" required value={newWorkspace} onChange={(e) => setNewWorkspace(e.target.value)} />
          </label>
        )}
        <label className="field">
          <span className="field-label">Role</span>
          <select className="input" value={role} onChange={(e) => setRole(e.target.value as Role)}>
            {ROLES.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))}
          </select>
          <span className="t-caption">{ROLES.find((r) => r.id === role)?.hint}</span>
        </label>
        {google && (
          <div className="field" style={{ justifyContent: "end" }}>
            <Checkbox checked={googleOnly} onChange={setGoogleOnly}>
              Signs in with Google (no password)
            </Checkbox>
          </div>
        )}
        <div className="field" style={{ justifyContent: "end" }}>
          <button type="submit" className="btn btn-primary" disabled={busy || !email.includes("@") || (workspace === NEW && !newWorkspace.trim())}>
            {busy ? "Adding…" : "Add user"}
          </button>
        </div>
      </form>
      {error && <Callout tone="error" title="Couldn't add the user">{error}</Callout>}
    </section>
  );
}

function UserRow({
  user,
  isMe,
  workspaces,
  onChange,
  onPassword,
}: {
  user: ManagedUser;
  isMe: boolean;
  workspaces: WorkspaceSummary[];
  onChange: (user: ManagedUser) => void;
  onPassword: (user: ManagedUser, password: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [addTo, setAddTo] = useState("");
  const others = workspaces.filter((w) => !user.memberships.some((m) => m.workspace_id === w.id));

  const run = async (action: () => Promise<void>, fallback: string) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(message(e, fallback));
    }
    setBusy(false);
  };

  return (
    <li className="users-row" data-off={!user.is_active || undefined} aria-busy={busy}>
      <div className="users-who">
        <b>{user.name || user.email}</b>
        <span className="t-caption">
          {user.email}
          {isMe ? " · you" : ""}
        </span>
        <span className="t-caption">
          Last sign-in: {when(user.last_login_at)} · added {when(user.created_at)}
          {!user.has_password ? " · Google sign-in" : ""}
        </span>
      </div>

      <div className="users-memberships">
        {user.memberships.map((m) => (
          <div key={m.workspace_id} className="users-membership">
            <span>{m.workspace_name}</span>
            <select
              className="input"
              aria-label={`Role in ${m.workspace_name}`}
              value={m.role}
              disabled={busy}
              onChange={(e) => void run(async () => onChange(await setUserWorkspace(user.id, m.workspace_id, e.target.value as Role)), "The role wasn't changed.")}
            >
              {ROLES.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
            {user.memberships.length > 1 && (
              <button
                type="button"
                className="btn-link btn-link-danger"
                disabled={busy}
                onClick={() => void run(async () => onChange(await removeUserWorkspace(user.id, m.workspace_id)), "They weren't removed.")}
              >
                Remove
              </button>
            )}
          </div>
        ))}
        {others.length > 0 && (
          <div className="users-membership">
            <select className="input" aria-label="Add to another workspace" value={addTo} onChange={(e) => setAddTo(e.target.value)}>
              <option value="">Add to workspace…</option>
              {others.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={!addTo || busy}
              onClick={() =>
                void run(async () => {
                  onChange(await setUserWorkspace(user.id, addTo, "member"));
                  setAddTo("");
                }, "They weren't added.")
              }
            >
              Add
            </button>
          </div>
        )}
      </div>

      <div className="users-actions">
        <span className={`pill ${user.is_active ? "pill-ok" : "pill-idle"}`}>{user.is_active ? "Active" : "Off"}</span>
        {!isMe && (
          <>
            {user.has_password && (
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy}
                onClick={() => {
                  if (!window.confirm(`Give ${user.email} a new temporary password? Their current one stops working and they're signed out.`)) return;
                  void run(async () => onPassword(user, (await resetUserPassword(user.id)).temporary_password), "The password wasn't reset.");
                }}
              >
                Reset password
              </button>
            )}
            <button
              type="button"
              className={`btn ${user.is_active ? "btn-danger" : "btn-secondary"}`}
              disabled={busy}
              onClick={() => {
                if (user.is_active && !window.confirm(`Turn off ${user.email}? They're signed out and can't sign in until you turn it back on. Their work stays.`)) return;
                void run(async () => onChange(await updateUser(user.id, { is_active: !user.is_active })), "The account wasn't changed.");
              }}
            >
              {user.is_active ? "Turn off" : "Turn on"}
            </button>
          </>
        )}
      </div>
      {error && (
        <div className="users-error">
          <Callout tone="error" title="That didn't work">
            {error}
          </Callout>
        </div>
      )}
    </li>
  );
}

export default function UsersPage() {
  const { me } = useAppSession();
  const [users, setUsers] = useState<ManagedUser[] | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [google, setGoogle] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shown, setShown] = useState<{ email: string; name: string; password: string } | null>(null);
  const [query, setQuery] = useState("");
  const [inWorkspace, setInWorkspace] = useState("");

  const load = useCallback(async () => {
    try {
      const [u, w] = await Promise.all([listUsers(), listAllWorkspaces()]);
      setUsers(u);
      setWorkspaces(w);
    } catch (e) {
      setError(message(e, "Couldn't load the users."));
    }
  }, []);

  useEffect(() => {
    if (!me.can_manage_users) return;
    void load();
    getAuthConfig().then((c) => setGoogle(c.google), () => setGoogle(false));
  }, [me.can_manage_users, load]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (users ?? []).filter(
      (u) =>
        (!q || u.email.includes(q) || u.name.toLowerCase().includes(q)) &&
        (!inWorkspace || u.memberships.some((m) => m.workspace_id === inWorkspace)),
    );
  }, [users, query, inWorkspace]);

  const replace = (user: ManagedUser) => {
    setUsers((all) => (all ?? []).map((u) => (u.id === user.id ? user : u)));
    void listAllWorkspaces().then(setWorkspaces, () => undefined);
  };

  return (
    <>
      <PageHeader eyebrow="HELP / USERS" breadcrumb={`${me.workspace_name}  /  ${me.name || me.email}`} title="Users" />
      <div className="page-content">
        {!me.can_manage_users ? (
          <Callout tone="info" title="This page is for the app's user administrators">
            Ask one of them to add someone or change their access.
          </Callout>
        ) : (
          <>
            {error && <Callout tone="error" title="Something went wrong">{error}</Callout>}
            {shown && <Credentials {...shown} onClose={() => setShown(null)} />}
            {users === null ? (
              <div className="skeleton" style={{ height: 240 }} aria-busy="true" />
            ) : (
              <>
                <AddUser
                  workspaces={workspaces}
                  google={google}
                  defaultWorkspace={me.workspace_id}
                  onAdded={(user, password) => {
                    setUsers((all) => [...(all ?? []), user]);
                    void listAllWorkspaces().then(setWorkspaces, () => undefined);
                    if (password) setShown({ email: user.email, name: user.name, password });
                  }}
                />
                <section className="card stack" style={{ gap: 14 }} aria-labelledby="users-list">
                  <div className="heading-row" style={{ flexWrap: "wrap" }}>
                    <h2 id="users-list" className="t-section">
                      Everyone <span className="t-caption">({users.length})</span>
                    </h2>
                    <div className="row" style={{ flexWrap: "wrap" }}>
                      <input className="input" placeholder="Search name or email" aria-label="Search users" value={query} onChange={(e) => setQuery(e.target.value)} />
                      <select className="input" aria-label="Workspace" value={inWorkspace} onChange={(e) => setInWorkspace(e.target.value)}>
                        <option value="">All workspaces</option>
                        {workspaces.map((w) => (
                          <option key={w.id} value={w.id}>
                            {w.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  {visible.length === 0 ? (
                    <p className="t-caption">Nobody matches.</p>
                  ) : (
                    <ul className="users-list">
                      {visible.map((u) => (
                        <UserRow
                          key={u.id}
                          user={u}
                          isMe={u.id === me.user_id}
                          workspaces={workspaces}
                          onChange={replace}
                          onPassword={(user, password) => setShown({ email: user.email, name: user.name, password })}
                        />
                      ))}
                    </ul>
                  )}
                </section>
              </>
            )}
          </>
        )}
      </div>
    </>
  );
}
