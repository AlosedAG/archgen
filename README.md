# ArchitectureScope

A HubSpot implementation toolkit for solutions architects: discovery,
portal audits, architecture design, proposals, and delivery documents,
loosely modeled on HubSpot's own solutions-architecture methodology
(Written Requirements Document → ERD → Test Case Document).

It runs as a **Next.js web app** ([`apps/web`](apps/web)) in front of a
**FastAPI service** ([`apps/api`](apps/api)), both hosted on **Render**,
with the database (accounts, projects, saved work, library files) on
**Neon PostgreSQL**. All business logic lives in one framework-free Python
package ([`packages/domain`](packages/domain)) that the API calls.

**Read-only against HubSpot.** Every HubSpot API call is a GET, or a POST
to one of HubSpot's own "batch read" / search endpoints (which don't change
data). Nothing in this codebase creates, updates, or deletes anything in a
connected portal.

## How the app is organized

Each client engagement is a **project**. Inside a project, the left rail
follows the order the work actually happens in:

| Step | Pages |
|---|---|
| **1 · Discover** | Discovery Call Assistant, Deal Stage Planner, Requirements Document, Joint Evaluation Plan |
| **2 · Assess current portal** | Portal Auditor, Property Audit, Documentation Generator, Executive Report |
| **3 · Design** | Architecture Generator, Architecture Diagram |
| **4 · Propose** | Proposal & SOW Builder |
| **5 · Deliver & test** | Test Case Document |
| **Library** | Project Library |

Outside a project: **Projects**, **Setup & API keys**, **User guide**,
settings and tools. Every page autosaves to the project as you go. The
in-app guide (each page's **Guide for this page** in the sidebar, and the
full **User guide** page) lives in
[`apps/web/src/lib/guide.ts`](apps/web/src/lib/guide.ts).

What each module does:

- **Discovery Call Assistant** — filled in live during a discovery call.
  Shorthand answers under Goals / Data / Processes / Solutions Design
  become (a) a structured business-analysis document and (b) a
  plain-language explainer of the HubSpot hubs the client needs, drafted by
  Claude (or Gemini, see below). Answers can reveal follow-up questions and
  add required tasks, and the confirmed scope exports as a checklist and a
  build order. Configured entirely in YAML — see
  [Discovery configuration](#discovery-configuration).
- **Deal Stage Planner** — a pre-call `.xlsx` template, plus an import of
  the client's filled-in copy into Discovery and the Architecture Generator.
- **Requirements Document**, **Joint Evaluation Plan**, **Test Case
  Document** — structured note-taking matching HubSpot's own templates.
  The Test Case Document can load its starting rows from the Requirements
  Document's customer requirements (a one-off copy, not a live link).
- **Portal Auditor** — checks a live portal against best practice:
  duplicate properties, unused properties, missing required fields,
  orphaned records, risky workflows, team/permission anomalies, naming
  drift.
- **Property Audit** — rates *every* property on *every* object Keep /
  Review / Remove candidate, and exports a color-matched `.xlsx` workbook
  and a PDF report of at most 10 pages.
- **Documentation Generator** — data dictionary, workflow inventory,
  association map, pipelines and stages, teams and owners, as Markdown and
  `.docx`.
- **Executive Report** — a plain-language client report and a full-detail
  internal report (`.docx`), built from the portal snapshot and audit.
- **Architecture Generator** — turns a project's requirements into a
  proposed HubSpot blueprint (custom objects, data dictionary, associations,
  pipelines, naming conventions, currency, suggested workflows).
- **Architecture Diagram** — an editable entity/association diagram from the
  blueprint or the live portal, with audit findings highlighted; exports to
  diagrams.net (`.drawio`), PNG, Graphviz and table data.
- **Proposal & SOW Builder** — a SonaMation-branded proposal and/or
  Statement of Work PDF (Technical, Management and Cost volumes, plus a
  "Scope at a Glance" page), importing from the Requirements Document and
  Joint Evaluation Plan.
- **Project Library** — every export can be filed here with **Save to
  Project Library**; files are stored in the database per project.

Most exports come as `.docx`, `.xlsx`, `.csv` and `.pdf`, so anything can
be corrected afterward in Word / Excel or Google Docs / Sheets.

## HubSpot and AI keys

An admin sets both once per workspace on the **Setup & API keys** page. They
are stored encrypted (`ARCHSCOPE_SECRET_KEY`) and never sent back to the
browser — the page only shows "connected" and the last 4 characters.

- **HubSpot private app token** (read-only scopes, below) — Portal Auditor,
  Property Audit, Documentation Generator. See
  [private apps](https://developers.hubspot.com/docs/api/private-apps).
- **AI key** — Discovery drafting. Anthropic (default model
  `claude-opus-5-5`; override with `ANTHROPIC_MODEL`) or Gemini. Call notes
  are sent to the AI provider only when a **Generate** button is clicked.

### Required private-app scopes

Exact scope names occasionally shift in HubSpot's scope picker — if a pull
fails with a scope error, the app reports the HTTP 403 and which area it
couldn't read, rather than failing outright.

| Feature | Scopes |
|---|---|
| Standard object schemas & properties | `crm.schemas.contacts.read`, `crm.schemas.companies.read`, `crm.schemas.deals.read`, `tickets` |
| Custom object schemas & properties | `crm.schemas.custom.read` |
| Record sampling (unused/required property checks, orphan checks) | `crm.objects.contacts.read`, `crm.objects.companies.read`, `crm.objects.deals.read`, `crm.objects.tickets.read`, `crm.objects.custom.read` |
| Pipelines | Covered by the object read scopes above |
| Workflows (legacy Automation API) | `automation` |
| Owners | `crm.objects.owners.read` |
| Teams | `settings.users.teams.read` |

A subset works too: pages report what they couldn't pull as a warning and
use whatever they could fetch.

## Module details

### Architecture Generator

All the logic is table-driven from
[`config/rules.yaml`](packages/domain/src/archscope_domain/config/rules.yaml),
loaded by [`rules.py`](packages/domain/src/archscope_domain/rules.py) — edit
the YAML to tune naming conventions, pipeline templates, integration
heuristics, or the overwrite-risk keyword list without touching code. Each
suggested workflow is flagged `Overwrite Risk: Yes/No` based on whether it
sets a property unconditionally. Exports as Markdown or JSON.

### Portal Auditor

Checks run against the pulled snapshot:

- Duplicate property definitions (same label, different internal name) and
  near-duplicate picklist options (string similarity)
- Unused properties (no value in a sample of records)
- Required properties (per the Architecture Generator's baseline rules)
  missing on a sample of records
- Orphaned / unassociated custom-object records (sampled)
- Workflows that set a property with no conditional branch, rated High when
  re-enrollment is on (every re-enrollment overwrites it again)
- Teams and owners: owners with no team, teams with no members
- Naming-convention drift, against the same rules the Architecture
  Generator uses

Record-level checks sample up to 100 records per object (configurable in
`rules.yaml`'s `audit_thresholds.record_sample_size`) and say so in each
finding.

### Property Audit

Two signals decide a **custom** property's rating (native HubSpot
properties are always Keep):

- **Fill %** — share of a sample of records (same `record_sample_size`)
  with a value set.
- **Uses** — number of this portal's workflows that reference the property
  by internal name anywhere in their actions, including actions and branch
  conditions nested inside if/then branches.

| Rating | Rule |
|---|---|
| Remove candidate | Custom, under 5% filled, referenced by no workflow. |
| Review | Custom, and either referenced by a workflow but under 25% filled, or 5%+ filled but referenced by no workflow. Also every custom property on an object whose records couldn't be sampled (Fill % unknown). |
| Keep | Native property (always), or custom with 25%+ fill and at least one workflow reference. |

The thresholds were reverse-engineered from
`examples/RPG_property_audit.xlsx` so the calls read the way a reviewer of
that workbook expects — see `_rate_property` in
[`property_audit.py`](packages/domain/src/archscope_domain/property_audit.py)
and the tests that pin each boundary. The workbook has four tabs (Summary,
Flagged for Action, All Properties, How to use); the PDF trims the
per-object breakdown first if a portal would push it past 10 pages.

### Documentation Generator

The `.docx` section order (Data Dictionary → Workflow Inventory →
Association Map → Pipelines & Stages → Roles & Permissions) is set in
`snapshot_to_docx` in
[`docgen.py`](packages/domain/src/archscope_domain/docgen.py).

### Executive Report

Reads the project's saved portal snapshot and audit findings; makes no
HubSpot calls of its own. The overall health rating (`Excellent` / `Good` /
`Fair` / `Needs Attention`) counts High and Medium findings only. The
**client** report caps examples at 3 per category ("…and N more like
this"); the **internal** report lists every finding, raw property groups
and association type IDs. Both come from the same `ReportContext`
([`report.py`](packages/domain/src/archscope_domain/report.py)), so their
numbers never disagree. Without an audit, the report still describes the
portal and says no audit was run instead of claiming an "all clear".

### Architecture Diagram

The objects and connections load into two editable tables — fix anything
the generator or audit got wrong before exporting. HubSpot's activity
objects (Task, Note, Email, Call, Meeting…) are left out by default (a
checkbox brings them back as dashed "Activity" nodes), duplicate
association definitions merge into one edge, **Focus on** narrows the
diagram to chosen objects, and connection labels can be turned off.

### Proposal & SOW Builder

[`proposal.py`](packages/domain/src/archscope_domain/proposal.py) (data
model, SonaMation defaults, pricing / scope / coverage logic,
Requirements Document and Joint Evaluation Plan import, JSON round-trip)
and [`proposal_pdf.py`](packages/domain/src/archscope_domain/proposal_pdf.py)
(branded PDF). Every scope item is *In Scope*, *Out of Scope*, *Optional
Add-on* or *Client Responsibility*, with a quantity limit, acceptance
criteria and the requirement IDs it covers; a coverage check flags any
requirement no In Scope item covers. Standard terms are pre-filled and
editable. Proposals can be saved as shared workspace templates, and
reusable SOW clauses live in the clause library under Settings.

## Discovery configuration

### Question bank

[`packages/domain/src/archscope_domain/config/discovery_options.yaml`](packages/domain/src/archscope_domain/config/discovery_options.yaml) is the
single source of truth for every question the Discovery Call Assistant
asks: its section (Goals, Data, Processes, Solutions Design), its label,
its input type, and its standard answer options. Edit it to standardize
options across the team, reword or reorder questions, or add new ones —
no code changes needed.

- **Input types:** `multiselect` (any number of options), `select`
  (one, as a dropdown), `radio` (one, shown inline — best for five
  options or fewer), or `text` (free text, no options).
- **"Other (specify)"** is appended to every option list automatically
  (rename it with the top-level `other_option:` key), along with a free-text
  box for it, a notes line, and a follow-up flag. Don't list those in the YAML.
- **Section intros:** the optional top-level `section_descriptions:` maps a
  section name to the one-line intro shown under its heading.
- **Ids** are snake_case and unique across all sections. Saved notes
  refer to questions by id, so rename the `label`, not the `id`, when
  rewording.
- **Editing safely:** changes are picked up on the next page refresh. If
  the file has a mistake, the page lists each bad entry instead of
  showing the form; `uv run pytest packages/domain/tests/test_discovery_config.py` checks the
  same thing. Removing an option doesn't lose answers that used it — they
  move into that question's "Other" text.

The file is loaded and validated by
[`packages/domain/src/archscope_domain/discovery_config.py`](packages/domain/src/archscope_domain/discovery_config.py). Answers are sent
to the AI as one readable line per question (selections, "Other" text,
then notes), and flagged questions are listed with the section's edge
cases, so the business-analysis prompt itself is unchanged.

### Discovery "gotcha" rules

[`packages/domain/src/archscope_domain/config/discovery_rules.yaml`](packages/domain/src/archscope_domain/config/discovery_rules.yaml)
holds the conditional follow-ups: when a specific answer is picked, the
page reveals extra questions inline under it (marked **↳ Follow-up**)
and adds required tasks to a **Required tasks** checklist above the
sections. Each rule is

```yaml
- trigger: {question_id: data_regions, value: "EU / UK"}   # value: one option, or a list (any of)
  reveals: [gdpr_lawful_basis, data_residency]              # ids under follow_ups:
  flags: [gdpr_consent_setup, gdpr_data_residency]          # ids under tasks:
```

with the follow-up questions (same format as the question bank) and the
tasks (`label`, optional `detail`) defined in the same file. Shipped
rules cover EU / UK contacts or GDPR (lawful basis, consent capture,
data residency) and more than one location (per-location ownership and
routing). A trigger can point at a follow-up, so rules chain — e.g.
multi-region → "What differs between regions?" → multiple currencies →
a multi-currency task.

Every reference is checked against the question bank on load: an
unknown id, or a trigger `value` that isn't exactly one of the
question's options, is listed on the page instead of the rule silently
never firing (`pytest packages/domain/tests/test_discovery_rules.py`
checks the same). Revealed follow-ups are sent to the AI right after the
question that revealed them — blank ones become gaps — and required
tasks are listed with the section's edge cases. Loaded by
[`packages/domain/src/archscope_domain/discovery_rules.py`](packages/domain/src/archscope_domain/discovery_rules.py).

### Discovery required-tasks checklist

The Discovery Call Assistant's **3 · Required-tasks checklist** tab turns
the call into a checklist with two parts: **Required tasks** (everything
the gotcha rules flagged) and **Scope items** (one row per option picked
on selected questions — each integration, must-have feature, automation,
custom data element). Every row has the task, why it's required (the
answer that triggered it), and an empty **Status / Notes** column. It
exports as `.docx`, `.xlsx`, `.csv`, and `.pdf`, and **Save to Project
Library** files it under the client as "Discovery Checklist".

Which questions produce scope items is set in
[`packages/domain/src/archscope_domain/config/discovery_checklist.yaml`](packages/domain/src/archscope_domain/config/discovery_checklist.yaml):

```yaml
scope_items:
  - question_id: integrations      # a choice question or follow-up id
    name: "Integration"            # optional item prefix -> "Integration: Salesforce"
  - question_id: custom_data
    name: "Custom data"
    exclude: [None identified]     # optional options that aren't scope
```

A picked "Other (specify)" becomes an item with the typed text. Like the
other discovery files it's validated on load (unknown ids, text
questions, and `exclude` options that don't match exactly are listed on
the page). Loaded by
[`packages/domain/src/archscope_domain/discovery_checklist.py`](packages/domain/src/archscope_domain/discovery_checklist.py).

### Deal Stage Planner (pre-call template + import)

The **Deal Stage Planner** page (Step 1) exports SonaMation's HubSpot Deal
Stage Planner as a pre-call template (.xlsx: Instructions + Planner tabs,
one column per stage) and imports a client's filled-out copy. The import is
parsed (`packages/domain/src/archscope_domain/stage_planner.py`), shown for
review and editing, and only applied on request — with a confirmation
before replacing earlier work — to:

- **Discovery** — Processes › "Sales pipeline stages" (stages in order with
  win %) and a `[Deal Stage Planner]` block in the Processes notes;
- **Architecture Generator** — the deal pipeline (stage order, Forecast % as
  stage probability, Entry / Exit criteria as stage descriptions), every
  "Field to Fill Out" as a deal property tagged with the stage(s) that
  require it, and one suggested workflow per Automations item;
- **Build order** — the pipeline, each new deal property, each automation
  and desired action, and the deal record page.

Parsing is defensive: rows are matched by their column-A label (with
aliases), not position; any number of stage columns and field rows;
blank, "Stage name" and "N/A" cells skipped; forecasts as 40, "40%" or 0.4;
everything skipped or guessed at is listed as a warning. Read-only against
HubSpot — nothing deploys. `POST /api/v1/stage-planner/import` and
`GET /api/v1/stage-planner/template` expose the same for the web app.

Everything about the format is in
[`packages/domain/src/archscope_domain/config/stage_planner.yaml`](packages/domain/src/archscope_domain/config/stage_planner.yaml):
`rows` (each row's `key`, template `label`, and `aliases` accepted on
import), `fields_section` (header label / aliases, `Field {n}` row label),
`placeholders` and `empty_markers` (cells read as blank), `item_separators`
(how Actions / Automations split into items), `template` (title,
instructions, the example stages written to the blank template), and
`mapping` (Closed Won / Lost detection, the Discovery question, property
types by keyword, labels mapped to HubSpot's own deal properties, and the
build-order item names). Edit it to change the template or what an import
produces — no code changes; it's validated on load.

### Discovery build order

The **4 · Build order** tab turns the confirmed scope into "[Client] —
[Project Type] — Build Order" for the implementation team: checkable
items grouped under configurable sections (shipped: Assets to be
created, Segments / Lists, Properties, Pipelines, Record-page updates),
each with its source (the required task, scope item, or answer it came
from) and a status. Items deployable from a reusable template (e.g. the
GDPR asset bundle) are tagged **♻ Template** and listed first in their
section; the rest are marked **Build from scratch**. It exports as
`.docx`, `.xlsx`, `.csv`, `.pdf`, and `.json`, and saves to the Project
Library under the client as "Discovery Build Order".

The `.json` is the build order as structured data
(`BuildOrder.to_dict()`, schema `archscope.build_order/v1`: sections →
items with id, name, sources, template, status, done), so it can later
be pushed to a task tool such as ClickUp. No such integration exists —
nothing is sent anywhere, and HubSpot stays read-only.

Everything is set in
[`packages/domain/src/archscope_domain/config/discovery_build_order.yaml`](packages/domain/src/archscope_domain/config/discovery_build_order.yaml):
`project_types` (for the title), `statuses` and `done_status`,
`sections` (`id` + header `title` — rename or reorder freely),
`templates` (`id: label`), and `items`:

```yaml
- id: gdpr_form_consent            # stable id (tick-marks and JSON use it)
  section: assets
  name: "Consent checkboxes on every form"
  template: gdpr_bundle            # optional: tag as a template item
  task: gdpr_consent_setup         # trigger: a discovery_rules.yaml task...
- id: integration_setup
  section: assets
  name: "Integration: {option}"    # ...or one item per scope item picked
  scope: integrations              #    (a discovery_checklist.yaml question)
- id: sales_pipeline
  section: pipelines
  name: "Sales deal pipeline and stages"
  answer: {question_id: priority_features, value: Deal pipelines}   # ...or an answer
```

Items with the same section and name merge into one listing every
source. The file is validated on load against the other discovery
files (unknown sections, templates, tasks, scope questions, or options
are listed on the page). Loaded by
[`packages/domain/src/archscope_domain/discovery_build_order.py`](packages/domain/src/archscope_domain/discovery_build_order.py).

## Project structure

```
archgen/
├── packages/
│   ├── domain/                       archscope_domain — pure business logic, no I/O, no frameworks
│   │   ├── src/archscope_domain/
│   │   │   ├── models.py             shared dataclasses (blueprint, portal snapshot, findings)
│   │   │   ├── ports.py              PortalReader: the read-only interface portals are read through
│   │   │   ├── rules.py              RulesEngine over config/rules.yaml
│   │   │   ├── blueprint.py          Architecture Generator + Markdown/JSON
│   │   │   ├── audit.py              Portal Auditor checks + CSV/Markdown
│   │   │   ├── property_audit.py     Property Audit rating + .xlsx/PDF matching examples/
│   │   │   ├── docgen.py             portal pull + documentation pack (Markdown/.docx)
│   │   │   ├── report.py             Executive Report figures + client/internal .docx
│   │   │   ├── diagram.py            Architecture Diagram node/edge model + DOT/.drawio/PNG
│   │   │   ├── proposal.py, proposal_pdf.py, sow_clauses.py   Proposal & SOW model, pricing/scope, branded PDF
│   │   │   ├── discovery*.py         Discovery payloads, prompts, question bank, rules, checklist, build order
│   │   │   ├── stage_planner.py      Deal Stage Planner template export + import / mapping
│   │   │   ├── exporters.py          sections/Markdown -> .docx/.xlsx/.csv/.pdf
│   │   │   ├── branding.py           brand palette shared by every renderer
│   │   │   └── config/               YAML for rules, discovery, stage planner, industry templates
│   │   └── tests/                    unit tests + golden/ parity fixtures
│   └── integrations/                 archscope_integrations — HubSpotClient (read-only PortalReader adapter)
├── apps/
│   ├── api/                          archscope_api — FastAPI service
│   │   ├── src/archscope_api/
│   │   │   ├── main.py               app factory, middleware, routers
│   │   │   ├── routers/              HTTP only (auth, health, v1/*)
│   │   │   ├── services/             use cases over the domain (never see HTTP schemas)
│   │   │   ├── schemas/              Pydantic v2 public contract + domain mappers
│   │   │   ├── persistence/          SQLAlchemy models, blob store, encryption
│   │   │   ├── migrations/           Alembic
│   │   │   └── problems.py           RFC 9457 problem+json errors
│   │   ├── openapi.json              committed API contract (CI fails if stale)
│   │   └── tests/
│   └── web/                          Next.js front end
│       ├── src/app/, src/components/ pages and shared UI
│       └── src/lib/                  typed API client (api-types.ts generated from openapi.json), guide text
├── deploy/                           RENDER.md (deployment guide); Cloud Run scripts
├── render.yaml                       Render Blueprint: API + web services
├── Dockerfile                        API image (apps/web/Dockerfile builds the web image)
├── sample_inputs/example_project.json   sample blueprint input (used by tests)
├── examples/                         reference audit workbook + PDF the exports are matched to
├── pyproject.toml, uv.lock           uv workspace, tooling config, architecture contracts
└── .github/workflows/                ci-python.yml, ci-web.yml, keep-alive.yml
```

## Local development

Python 3.11+ (production runs 3.12), [uv](https://docs.astral.sh/uv/), and
Node.js for the web app.

```bash
cp .env.example .env                            # optional: local API settings
uv sync --all-packages                          # workspace + dev tools, from uv.lock
uv run python -m archscope_api.cli migrate      # create / upgrade the database (var/archscope.db)
uv run python -m archscope_api.cli create-user --email you@company.com --name "You" --workspace SonaMation --role owner
uv run uvicorn archscope_api.main:app --reload  # API at http://localhost:8000/docs
cd apps/web && npm ci && npm run dev            # web app at http://localhost:3000 (sign in there)
```

**Checks** (exactly what CI runs):

```bash
uv run ruff check packages apps && uv run ruff format --check packages apps
uv run mypy                       # --strict on domain, integrations, api
uv run lint-imports               # architecture contracts (see pyproject.toml)
uv run pytest                     # domain + golden parity, integrations, API over ASGI
uv run python -m archscope_api.openapi   # regenerate the contract after API changes
cd apps/web && npm run check:api && npm run build   # web: contract types + build
```

All tests run with no network and no live portal: HubSpot reads go through
fakes of the `PortalReader` port, AI drafting through a fake client, and the
API tests use an isolated SQLite database per test.

**Golden parity.** `packages/domain/tests/golden/` pins every domain output
(structured results, and the extracted text of every .docx/.xlsx/.pdf) to
reviewed fixtures, and the API tests replay the same inputs over HTTP. If an
output change is intended, regenerate with
`GOLDEN_UPDATE=1 uv run pytest packages/domain/tests/golden` and review the
fixture diff like code.

**Architecture rules** (import-linter, enforced in CI): the domain may not
import any framework, HTTP or database library; integrations may not import
the API; API services may not import HTTP schemas.

### Web app

The browser only talks to the web app: `/api/*` is proxied to the API
(`API_URL` in `apps/web/.env.local`, default `http://localhost:8000`), so
the session cookie is first-party and no CORS is involved.

- **No rule logic in the browser.** Discovery renders from
  `GET /api/v1/discovery/config` and asks `POST /api/v1/discovery/evaluate`
  (debounced as you type) which follow-ups, required tasks, checklist rows
  and build-order items the notes trigger, so the YAML files stay the single
  source of truth. Exports go through `/api/v1/exports/*`.
- **Typed against the contract.** `src/lib/api-types.ts` is generated from
  `apps/api/openapi.json` (`npm run gen:api`); CI fails if it's stale
  (`npm run check:api`), then type-checks and builds.
- **Saved per project.** Each module autosaves
  (`PUT /api/v1/projects/{id}/state/{module}`) with a version number, so two
  people editing at once get a "changed elsewhere — reload" prompt instead of
  overwriting each other. The read-only HubSpot snapshot is pulled once per
  project (module `portal`) and shared by the Portal Auditor, Property Audit,
  Documentation Generator, Executive Report and the live-portal diagram;
  pulling a fresh snapshot clears the audit results computed from the old one.
- `next.config.ts` sends security headers on every page (no framing,
  `nosniff`, a same-origin Content-Security-Policy), lets uploads up to 26 MB
  through the `/api` proxy (the API's library limit is 25 MB), and waits up
  to 5 minutes for a slow API answer. Motion uses
  [Framer Motion](https://motion.dev) and honors the OS "reduce motion"
  setting.

## Accounts, data and configuration (API)

- **Sign-in:** email + password (PBKDF2, 600k iterations). The session is an
  HttpOnly, SameSite=Lax cookie (Secure outside local development); only a
  SHA-256 of its token is stored, and signing out kills it. Every `/api/v1`
  route requires a session. Admins can create accounts with
  `python -m archscope_api.cli create-user`; `set-password` resets one. After
  5 wrong passwords for one email within 15 minutes, sign-in for that email
  is refused (HTTP 429) until the window passes or the password is reset;
  unknown emails take as long to reject as known ones.
- **Self sign-up:** name, email and password (10+ characters), confirmed with
  a 6-digit emailed code (stored as an HMAC, 15-minute expiry, 5 attempts,
  re-sendable once a minute). "Forgot password?" uses the same flow.
  Responses never reveal whether an email has an account. A new user joins
  the workspace whose sign-up domains match their email
  (`python -m archscope_api.cli signup-domains --workspace "<name>" sonamation.com`),
  otherwise gets a workspace of their own. Turn sign-up off with
  `ARCHSCOPE_SIGNUP_ENABLED=false`, or limit it with
  `ARCHSCOPE_SIGNUP_ALLOWED_DOMAINS=sonamation.com` (comma-separated; empty =
  any domain).
- **Email:** `ARCHSCOPE_SMTP_HOST`, `_PORT` (587), `_USERNAME`, `_PASSWORD`,
  `ARCHSCOPE_SMTP_SECURITY` (`starttls` / `ssl` / `none`) and
  `ARCHSCOPE_MAIL_FROM` (`FEEDBACK_SMTP_*` / `FEEDBACK_FROM` names work too).
  For Gmail / Google Workspace use an
  [App Password](https://myaccount.google.com/apppasswords). Without SMTP,
  local and test environments write each email to `var/outbox/` (and log the
  code); staging and production turn sign-up off until SMTP is configured.
- **Feedback button:** every signed-in page has one (Bug / Idea / Question,
  with screenshots); it emails the report, with the sender, page and project,
  to `ARCHSCOPE_FEEDBACK_TO` over the SMTP settings above. Replies go straight
  to the sender.
- **Projects:** an optional folder (e.g. per client), a person in charge and
  the last editor. The person in charge, the creator and admins can delete a
  project (with its saved work and library files) after typing its name to
  confirm.
- **Tenancy:** users belong to workspaces with a role (owner / admin /
  member); projects, documents and credentials are scoped to the workspace.
- **Storage:** SQLAlchemy 2.0 + Alembic migrations
  (`python -m archscope_api.cli migrate`). SQLite locally and in tests,
  PostgreSQL (Neon) in production. Library file bytes go to a directory by
  default (`ARCHSCOPE_BLOB_DIR`), or into the database with
  `ARCHSCOPE_BLOB_STORE=database` — which production uses, since a Render
  container's disk is wiped on restart.
- **Environment** (prefix `ARCHSCOPE_`): `ENVIRONMENT`
  (`local` / `test` / `staging` / `production`; API docs are off in
  production), `DATABASE_URL` (`postgresql+psycopg://…?sslmode=require` in
  production), `SECRET_KEY` (required outside local/test —
  `python -m archscope_api.cli secret-key`; never change it once set, or
  saved credentials can't be decrypted), `BLOB_STORE`, `BLOB_DIR`,
  `SIGNUP_ALLOWED_DOMAINS`, `SESSION_DAYS`, `CORS_ORIGINS`, `LOG_LEVEL`. See
  [`.env.example`](.env.example).

**AI drafting.** A workspace key saved on the Setup page takes precedence
over `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` in the environment. When a
Gemini key is set (Setup page, or `GEMINI_API_KEY` / `GOOGLE_API_KEY`),
drafting uses Google Gemini instead — useful for testing on the free tier
(https://aistudio.google.com/apikey); remove the key to switch back. Models
are tried most accurate first (`gemini-3.8-flash`, `gemini-3-flash-preview`,
`gemini-3.6-flash`, then `gemini-3.1-flash-lite` and
`gemini-3.5-flash-lite`); one whose free quota is used up is skipped before
any text streams, so one document always comes from one model, and a busy
model (503) is retried once after 3 seconds. The model menu next to each
Generate button picks the first model to try; override the list with
`GEMINI_MODELS` (comma-separated).

HubSpot calls use the workspace's stored token; an `X-HubSpot-Token` request
header overrides it for scripts.

## Deployment (Render + Neon)

[`render.yaml`](render.yaml) is a Render Blueprint for both services:

- **archscope-api** — built from the root [`Dockerfile`](Dockerfile)
  (`pyproject.toml`, `uv.lock`, `packages/`, `apps/api/`). On start it runs
  migrations (retrying while a sleeping Neon database resumes), then uvicorn
  on `$PORT`, with `ARCHSCOPE_ENVIRONMENT=production` and
  `ARCHSCOPE_BLOB_STORE=database`. `ARCHSCOPE_DATABASE_URL` and
  `ARCHSCOPE_SECRET_KEY` are entered in the Render dashboard, never committed.
- **archscope-web** — built from
  [`apps/web/Dockerfile`](apps/web/Dockerfile) as a standalone Next.js
  server; `API_URL` (the API's public address) is baked in at build time.

Step-by-step setup, limits and troubleshooting:
[`deploy/RENDER.md`](deploy/RENDER.md).
[`.github/workflows/keep-alive.yml`](.github/workflows/keep-alive.yml)
pings both services every 10 minutes during working hours so the free API
service doesn't sleep.

`deploy/` also still holds the scripts for an earlier Google Cloud Run
setup (`setup-project.ps1`, `deploy-api.ps1`, `deploy-web.ps1`,
`cloudrun-api.env.yaml`, plus `.gcloudignore`); they aren't used by the
Render deployment.

## Known limitations

- Workflow inspection uses HubSpot's legacy v3 Automation API; newer
  "flows" and custom-coded actions aren't parsed.
- Record sampling reads the first page of records HubSpot returns (usually
  the oldest), not a random sample, so Fill % can understate properties that
  were added recently.
- The association map only reflects custom-object schema associations, not
  default standard-object associations (not exposed the same way by the API).
- The Property Audit's "Uses" counts workflow references only (forms, lists,
  reports and dashboards aren't pulled), so treat "Remove candidate" as a
  worklist to verify, not a delete list.
- Object-model and integration heuristics in `rules.yaml` are deliberately
  simple pattern-matches — extend the YAML for recurring project patterns.
