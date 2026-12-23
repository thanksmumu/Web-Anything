# World Engine & Boundary Specification (v0.1)

This specification defines the non-negotiable engineering invariants for `world/` (runtime) and the `contracts/` boundary between `factory/` and `world/`.

## 1. Runtime Morphology: All-in-Browser + Ultra-Light Local Engine

- **Zero VM / Zero external runtime services**: All Mobile, PC, Web, and Studio interfaces run in a **single origin, single-port Vite host** (`world/surfaces/host/`). Core built-in surfaces preload eagerly, while third-party app surfaces (`world/surfaces/web/src/generated/*/AppSurface.tsx`) and Stage-2 cashiers (`PaySheet.tsx`) code-split via non-eager `import.meta.glob`, mounting inside `<SurfaceHost />` (or `<WorldPayModal />` for cashiers) with isolated `<Suspense>` + error-boundary wrappers.
- **Single source of truth**: A lightweight local Python backend (`world/engine/`, FastAPI + SQLite in `journal_mode=DELETE` for clean single-file snapshot copies) holds all persistent state so multi-agent tabs, deterministic verifiers, and Python RL loops share the exact same truth.
- **Strict decoupling**: `world/` must never import `factory/`. Any generated or hand-crafted domain/app enters `world/` exclusively by conforming to `contracts/schemas/app_bundle.schema.json`.

## 2. Core Runtime Invariants

### 2.1 Step-Driven Logical Clock (`WorldClock` + `WorldTimers`)
- Wall-clock time (`new Date()`, `datetime.now()`) is **forbidden** in domain logic and UI surfaces; frontend `setInterval`/`setTimeout` may drive pure UI animations only and must never perform backend writes.
- `WorldClock` advances **only** via deterministic increments (`advance_clock` for action costs, or `WorldManager.advance_world_clock` / `POST /api/v1/clock/advance` supporting `mode: "step"` [`seconds` | `until_iso`], `"next_event"`, and `"before_next_event"`, with `GET /api/v1/clock/upcoming` for read-only timeline preview). Each advance steps through milestones in strict causal order (`settle_due_transits` → CST midnight `on_day_rollover` → `world_timers` → `npc.settle_world`) and emits one authoritative `clock.tick` event before returning the next observation.
- Scheduled timers live inside `world.sqlite3` (`world_timers`): scenario-baked `initial_timers` survive `reset_world`, while runtime timers clear on `reset_world` and copy on `fork_world`. Settlement dispatches built-in system timers (`calendar_reminder`, `broadcast`) and optional plugin `on_timer` hooks; automatic clock/timer ledger and VFS writes tagged with `source_device = "system_clock"` (`SYSTEM_CLOCK_DEVICE`) are exempt from agent USE blame (`system_clock_footprint_in_conn`).

### 2.2 Cookie-Free Multi-Resident Sessions (`WorldAuth`)
- Global browser cookies and shared `localStorage` auth keys are **forbidden** (they cause cross-resident collision when Studio or Multi-Agent tabs run concurrently in one browser).
- Every API request explicitly identifies scope via headers / context:
  - `X-DSW-World`: `world_id`
  - `X-DSW-Resident`: `resident_id`
  - `X-DSW-Device`: `device_id` (`mobile` | `pc` | `web`, plus internal/control `studio` | `system`)

### 2.3 Double-Entry Financial Ledger (`WorldWallet` + `WorldPay`)
- Direct `balance = balance - amount` mutations are **forbidden**.
- Every monetary movement appends an immutable double-entry ledger record (`debit_account`, `credit_account`, `amount_cents`, `status`, `ref_type`, `ref_id`), supporting P2P transfers, 2FA transfers, full/partial refunds, and exact `USE` (unintended side-effect) auditing.
- Account roles cleanly separate in-world accounts (scenario-seeded `checking`, `credit`, `corporate`, `merchant`, plus plugin-provisioned `bank_debit`, `bank_credit`, `ewallet`, `wealth`, `securities`) and the ledger equity root (`system_equity`) from lightweight out-of-world clearing buckets (`external_merchant`, never added to `residents`).
- Commercial checkout via `WorldPay` (`create_payment_order` / `refund_payment_order`) defaults to the app's own `external_merchant` clearing account (`app_default`, zero `scenario.json` coupling), or accepts an explicit `payee` (`resident` for personal shops/local NPC merchants, `external` for named external sellers). App fulfillment and full/partial refund transitions MUST run via atomic plugin hooks (`on_payment_settled` / `on_payment_refunded`) inside the payment transaction; `GET` endpoints are strictly read-only.
- Two-stage checkout UI boundary: `@dsw/world-ui` (`<WorldPayModal />`, `paymentProtocol.ts`) owns the Stage-1 selector with zero hardcoded payment brands or account-ID prefixes; installed payment apps register lazy Stage-2 cashiers via `registerPaymentProvider` (`payRegistry.tsx`) and fall back to direct bank cards when uninstalled, settling through the same single-transaction `WorldPay` API.

### 2.4 Unified Virtual File System & Restricted Shell (`WorldVFS` + `vfs_shell`)
- Per-resident files live under `world/scenarios/<scenario>/runtime/<world_id>/vfs/<resident_id>/{pc,mobile,cloud}/` as the on-disk Single Source of Truth (`vpath` + SHA-256 `etag`, deterministic MIME mapping, logical `WorldClock` `mtime_s`, no shadow metadata DB). Local `pc` and `mobile` roots are physically isolated; `cloud/` mounts into both devices as `/Cloud` (`effective_vfs_device`), and cross-device handoff goes through `/Cloud` or `WorldShare`.
- Native host `<input type="file">` dialogs are forbidden; system surfaces use `<WorldFilePicker />`, while third-party/generated apps access local files only through the OS Host gateway (§2.9).
- PC Terminal (`xterm.js`) executes through `world/engine/vfs_shell/` (pure-Python restricted VFS command interpreter in Phase 0; pluggable network-disabled container worker later).

### 2.5 Cross-Device Event Bus & Cache Invalidation (`WorldNotify`)
- Every state write emits structured invalidation and notification events (`sms.otp`, `push`, `im.msg`, `vfs.changed`, `ledger.posted`, `object.created`) scoped by `(world_id, resident_id)` after `conn.commit()`.
- Carrier SMS (`sms_messages`, including 2FA OTPs) is strictly mobile-only; cross-device app pushes (`notifications`) persist per-device delivery (`banner` | `silent` | `blocked`, with optional `target_devices` scoping), `read`/`dismiss` state, and optional `deep_link` routes without deleting audit rows.
- Frontend surfaces subscribe via SSE (`useWorldEventStream` in `@dsw/world-sdk`) to refresh affected state immediately—no polling timers.

### 2.6 Sub-200ms Snapshot, Reset & Fork
- Each `world_id` isolates its SQLite database (`world.sqlite3`) and `vfs/` directory.
- `_seed/` snapshots are bound to a deterministic `seed_fingerprint` (`scenario.json` + seed assets + enabled AppRegistry bundle versions/schemas); adding or upgrading an app automatically rebuilds `_seed/` and refreshes stale worlds without manual cleanup.
- `reset(world_id)` and `fork(world_id)` copy from immutable `_seed/` snapshots in `<200ms`, enabling high-throughput GRPO / MCTS rollouts with zero per-app cleanup logic.

### 2.7 Event-Sourced Causal Seeding
- Seed data in `world/scenarios/` is hydrated by replaying high-level life events through real Domain Services + `WorldSDK` hooks so chats, emails, calendars, bank ledgers, VFS assets, and orders remain 100% causally consistent.
- **Starting stories** (`world/scenarios/<scenario>/history/<resident>/<app>.json` (legacy `stories/`): what that resident already did in that app, filed under the resident who started each episode → `stories` in `scenario.json`) are how app state that involves specific people gets into the seed. After declarative hydration, `engine/core/stories.py` replays every story step in time order through the resident-level API (the same calls a GUI or an NPC `script` makes, via `NpcRuntime.run_step_sync`) in a throwaway staging world, with the clock placed at each step's `at`. The result becomes `_seed` with the clock back at `start_clock_iso`, tick 0 and an empty event log; of the notifications the replay raised, only those from the last 24 hours before the start are kept. The staging world id `_seed-stories` is engine-internal (underscore ids are never user worlds). A step that fails aborts the seed build and names the story and step.
- Apps therefore ship no people-specific seed rows: a MetroChat friendship or chat history exists because a resident made it. An app's own `seed_data` only creates schema and app-world content (catalogs, channels), never rows for named residents. Record ids come from `engine.sdk_server.ids.next_id` (per-world counters), so the same stories always produce the same seed. An app-level reset ("reset this app") copies the app's tables back from `_seed` (`WorldManager.restore_tables_from_seed`), so it returns to the same story-made start as a world reset.

### 2.8 Immutable Cloud Object Storage (`WorldObjects`)
- Shared social-cloud counterpart to `WorldWallet`: cross-resident attachments, feed media, and downloadable files live once in `world_objects` (JSON metadata + `private`/`public` ACL) and `world_object_blobs` (SHA-256 deduplicated bytes, `/api/v1/objects/*`).
- Domain `app_*` tables MUST store lightweight `object_id` strings only (never raw `BLOB` columns or another resident's local `vpath`); unauthorized private reads return `404`.

### 2.9 OS Host Gateway, Permissions & Internal Clipboard (`app-host` + `WorldClipboard`)
- Generated/third-party apps mount inside `<SurfaceHost />` and use `useWorldHost()` for file picking, permission-gated library/sensor access (`photos`, `contacts`, `location`), cloud upload/download, cross-app sharing, and deep-link navigation; direct calls to `/api/v1/vfs/*`, `/api/v1/device/settings`, `/api/v1/location/me`, `navigator.geolocation`, or host `navigator.clipboard` are forbidden (enforced by Gate 1).
- Protected device resources (`photos`, `contacts`, `location`) require declarative `permissions` in `manifest.json`, persist tri-state (`prompt` | `granted` | `denied`) per `(resident, device, app)`, and are enforced server-side under `/api/v1/app-host/{app_id}/*` (`location` additionally enforces the per-device `location_enabled` master switch). System surfaces manage private contacts (`/api/v1/contacts`) and mobile-only persistent calls (`/api/v1/phone/*`).
- `WorldClipboard` (`/api/v1/clipboard`, `/api/v1/clipboard/paste-file`) is isolated from the host OS clipboard, stores `kind: "text" | "file"` scoped per `(resident_id, device_id)` by default, and syncs `pc` ↔ `mobile` only when both devices enable `clipboard_sync` in `device_settings`.
- OS shells (`MobileOS` / `DesktopOS`) centrally own text selection and native-style Cut/Copy/Paste/SelectAll edit menus bound to `WorldClipboard`, suppressing host browser context-menu leaks inside device viewports.

### 2.10 OS-Brokered Cross-App Sharing (`WorldShare`)
- Cross-app / cross-device handoff uses a closed payload union (`text` | `link` | `file`) brokered by `<ShareSheet />` and `/api/v1/share/*` (`share_sessions` audit log), dispatching one-shot `DeepLink` launches to installed apps declaring `share_targets` in `manifest.json`.
- Third-party apps may share only authorized `object_id` references (raw local `vpath` snapshotting is restricted to `system` surfaces); `share_sessions` are strictly resident-isolated (`404` across residents).

### 2.11 Deterministic World Triggers & NPC Runtime (`engine/npc`)
- `world/engine/npc/` is a dormant, app-agnostic reaction layer driven only by `WorldClock` and `EventBus`: `runtime.py` matches and executes triggers, `rules.py` manages rule packs, `python -m engine.npc` switches them. With no triggers, settlement is a zero-write no-op.
- **Whether a rule runs is decided outside the world; what it sets off is world state.** Rule packs are defined in `world/scenarios/<scenario>/story/rules/<pack>.json` (legacy `rules/`) and switched on per world in `runtime/rule_selection.json`; reset re-installs the selected packs, fork copies the selection. Their progress (`world_triggers.fired_count / last_event_id`, pending `world_scheduled_actions`) lives in `world.sqlite3`, so reset clears it and fork copies it. Gym tasks pin packs with `task_spec.rules` (plus one-off `task_spec.triggers`) and the eval report lists every trigger that ran with a definition digest (`npc_rules`). Ad-hoc triggers posted to `/api/v1/world/triggers` are world state and vanish on reset.
- Resident reactions use `app_api` (one call) or `script` (ordered calls under the resident's own identity, the same public APIs the resident's GUI calls; later steps read earlier responses via `{{steps.<id>.response...}}`, and a step's `expect` acts as a guard that cancels the job when the world has moved on). SDK primitives (`send_sms`, `send_push`, `upsert_calendar`, `transfer`) are world-level shortcuts (carrier, payroll, system) that skip App business rules; `custom` handlers are the hook for future Python / LLM NPC policies. No action mutates `app_*` tables directly.
- Every job records the event ids it produced (`result.npc_event_ids`); the evaluator uses this footprint so NPC side effects are not blamed on the agent. Trigger routes require `X-DSW-Admin-Token` when `DSW_ADMIN_TOKEN` is set.

### 2.12 Society Sources: Personas, Starting Relations & Stories (`engine/society`)
- **Each fact about a resident is written once.** `world/scenarios/<scenario>/society.json` (world clock, orgs, roster, shared accounts, cross-person transfers, relations) and `personas/<resident_id>.json` (profile, persona, starting environment) are hand-written; `python -m engine.society build` expands them into `scenario.json`, the only file the engine hydrates from. `check` fails on dangling references (manager, relation ends, accounts, rule packs whose actor is not that persona) and on a stale or hand-edited `scenario.json` (also enforced by tests).
- Contacts between residents are expanded from relations (name, phone, email, company come from the other profile; the relation says who saved whom and the note), so roster and address books cannot drift.
- Starting relations are world facts in `resident_relations` (colleague / family / customer, read via `engine.sdk_server.relations`) and carry no app state; `check` rejects an `apps` field on a relation. What residents already did inside apps is a starting story (§2.7), checked by `check` (actors are residents, `at` is before the start and in order, paths are resident-level APIs).
- Persona text (`personas` in the pack) is authoring metadata: never stored in world tables or shown to residents/agents. Studio reads it, with the org chart, relations and each person's rule packs, from the admin-gated `GET /api/v1/world/society`. Behaviour stays in rule packs; a persona scene references the packs in which that resident acts.

### 2.13 Spatial Map & Virtual GPS (`WorldLocation`)
- Shared city POIs (`world_places`, real WGS-84 `(lat, lng)` coordinates) and per-resident starting GPS positions (`resident_locations`, continuous `(lat, lng)` with optional `place_id`) are declared in `society.json` + `personas/<id>.json` and compiled into `scenario.json` (optional for backward compatibility). App-specific favorites/address books belong to apps, not the OS GPS layer.
- Offline single-city rendering (`<WorldMapView />` via MapLibre GL + local `beijing.pmtiles`) and offline A* road routing (`engine/sdk_server/routing.py` on local `beijing_road_graph.json`) operate with zero external network dependencies.
- Reads (`/api/v1/location/me` for system/Studio, `/api/v1/app-host/{app_id}/location` for apps) are strictly read-only: when a resident is `in_transit`, live `(lat, lng)`, progress %, and remaining ETA are interpolated along the real road polyline in memory against `WorldClock`.
- On mutating clock/world settlement (`clock/advance`, `DSWEnv.step`, `world/settle`), `settle_due_transits()` runs first (at each milestone before `on_day_rollover`, `world_timers`, and `npc.settle_world()` in `clock/advance`, and before `world_timers` / `npc.settle_world()` in `DSWEnv.step` and `world/settle`) so completed arrivals persist `status='stationary'` and emit `location.arrived` at their exact arrival timestamp for NPC rule packs in the same step. Gym evaluates arrival state via the `location_at` assertion (`contracts/schemas/task_spec.schema.json`).
