# Digital Society World — Reference Demo Standard (`metro-office-v1`)

This document defines the **Golden Reference Architecture** validated by `metro-office-v1`. Every future world dataset and synthesized App/Web bundle produced by `factory/` MUST conform to these contracts so it plugs into `world/` with zero engine code changes.

Companion contracts & references for App producers:
- Machine-readable manifest schema (required): `contracts/schemas/app_bundle.schema.json`
- Engine runtime invariants & SDK semantics (reference): `docs/WORLD_ENGINE_SPEC.md` (§2)
- Complex shared-catalog & multi-identity ownership patterns (reference): `docs/references/SHARED_DATA_AND_WORLD_STATE.md`

---

## 1. Declarative World Scenario Pack (`world_scenario.schema.json`)

Engine code (`world/engine/core/manager.py`) contains **zero hardcoded residents, accounts, or files**. `python -m engine.society build` compiles `society.json`, `personas/`, and optional scenario inputs into `scenario.json`. These inputs include `app_bindings/` for app-specific settings and `history/` for prior actions (legacy packs use `stories/`).

- Schema: `contracts/schemas/world_scenario.schema.json`
- Reference Pack: `world/scenarios/metro-office-v1/scenario.json`

Contents:
1. `start_clock_iso`: Deterministic logical world epoch (zero wall-clock dependencies).
2. `residents[]`: People (`person`), organizations (`company`), and merchants (`merchant`) with OS ecosystem preferences (`ios`/`android` + `macos`/`windows11`).
3. `accounts[]`: Multi-account monetary graph (`system_equity`, `checking`, `credit` with `credit_limit_cents`, `corporate`, `merchant`).
4. `initial_transfers[]`: Event-sourced double-entry ledger history replayed at seed time so initial balances are always provably balanced (`sum(debits) == sum(credits)`).
5. `initial_contacts[]`, `initial_sms[]`, `initial_calendar_events[]`, optional `initial_timers[]`, `places[]`/`initial_locations[]`, `relations[]`, `stories[]`, and 3-partitioned `initial_vfs{}` (`pc`/`mobile`/`cloud`, each with `dirs`/`files`/`assets`): Cross-device causal artifacts.

**Reset / Fork Guarantee**: `WorldManager` compiles `scenario.json` + all `AppRegistry` plugins into an immutable `_seed/` snapshot bound to a deterministic `seed_fingerprint` (auto-rebuilding when scenario or app schemas change); per-episode `reset` and `fork` complete in `<100ms`.

---

## 2. Published App / Web Bundle Contract (`AppRegistry`)

Every App or Web service lives as a self-contained plugin under `world/domains/<domain>/`:

```text
world/domains/<domain>/
├── manifest.json   # Metadata, bundle_id, web_domain, surfaces, world_sdk_hooks, permissions, routes, share_targets, icon
├── schema.py       # Optional: app_<domain>_* table DDL
├── seed.py         # Optional: resident-agnostic shared catalog seed data
└── plugin.py       # init_schema(conn), seed_data(conn, clock_iso), build_router(manager) (unprefixed APIRouter)
                    # Optional: seed_with_bindings(conn, clock_iso, bindings) for scenario customization
                    # Optional hooks: on_payment_settled, on_payment_refunded, on_timer, on_day_rollover

world/surfaces/web/src/generated/<slug>/   # <slug> ("_" -> "-") MUST match manifest.json bundle_id
├── AppSurface.tsx    # Default-exported lazy surface (DynamicSurfaceProps) mounted inside <SurfaceHost />
├── <app>Styles.css   # Scoped under an app-unique root class (no global element resets)
└── payProvider.ts + PaySheet.tsx   # Payment apps only: lightweight metadata + lazy Stage-2 cashier

world/surfaces/host/public/icons/<slug>.png # (or .svg, or public/<slug>/...; referenced by manifest.json "icon")
```

Eight reference bundles prove all surface, permission, storage, payment, timer, location, communication, and cross-resident combinations (the registry auto-discovers all bundles under `world/domains/` with zero engine edits):
| Bundle ID | Name | Surfaces | Virtual DNS | Tables Owned | World SDK Hooks / Permissions / Routes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `city-bank` | 城市银行 | `mobile`, `pc`, `web` | `ebank.citybank.local` | Core `accounts`, `ledger_entries` | `auth`, `clock`, `wallet`, `notify`, `vfs` |
| `star-coffee` | 青雀咖啡 | `mobile`, `web` | `coffee.metro.local` | `app_coffee_menu`, `app_coffee_orders` | `auth`, `clock`, `wallet` (`WorldPay`), `notify` |
| `mingyuan-oa` | 明远办公 | `web`, `mobile` | `oa.mingyuan.local` | `app_oa_notices`, `app_oa_approvals`, `app_oa_docs` | `auth`, `clock`, `notify`, `calendar`, `objects`, `share`; routes: `home`, `approval`, `share`; share_targets: `approval_attachment` |
| `wechat` | 微信 *(支付/定时参考样板)* | `mobile`, `web` | `wechat.metro.local` | `app_wechat_*` (0 BLOB) | `auth`, `clock` (`on_timer` 24h退回), `wallet` (可插拔 `PaySheet`), `objects`, `location`, `notify`, `share`; permissions: `photos`, `contacts`, `location`; routes: `home`, `chat`, `pay`, `share`; share_targets: `wechat_chat` |
| `metro-chat` | 微聊 *(综合验证样板)* | `mobile`, `web` | `chat.metro.local` | `app_metro_chat_*` (0 BLOB) | `auth`, `clock`, `objects`, `wallet`, `notify`, `share`; permissions: `photos`, `contacts`; routes: `chat`, `requests`, `post`, `profile`, `share`; share_targets: `friend` |
| `cloud-box` | 云匣协作 *(全原语验证样板)* | `mobile`, `web` | `box.metro.local` | `app_cloud_box_*` (0 BLOB) | `auth`, `clock`, `objects`, `wallet`, `notify`, `calendar`, `share`; permissions: `photos`, `contacts`; routes: `home`, `doc`, `workshop`, `share`; share_targets: `clip` |
| `pocket-mart` | 小集市 *(新支付参考样板)* | `mobile`, `web` | `mart.metro.local` | `app_pocket_mart_*` | `auth`, `clock`, `wallet` (`WorldPay`: `app_default`/`resident`/`external`, atomic hooks, partial refunds), `notify`, `share`; routes: `home`, `orders` |
| `metro-go` | 城际出行 *(定位出行参考样板)* | `mobile`, `web` | `go.metro.local` | `app_metro_go_trips` | `auth`, `clock`, `wallet` (`WorldPay` atomic transit hooks), `location`, `notify`, `share`; permissions: `location`; routes: `home`, `trips` |

### Strict Rules for All Future Synthesized Apps
1. **Zero Frontend Hardcoded Data**: All lists, cards, badges, approvals, menus, chats, and orders MUST come from SQLite via `WorldClient` against `/api/v1/apps/<bundle_id>/...` (`build_router(manager)` returns an unprefixed `APIRouter()`; `AppRegistry` mounts the prefix automatically).
2. **Table Namespace Prefix & JSON-Safe Rows**: Every app-owned SQLite table MUST start with `app_<domain>_` and use JSON-serializable columns only (no raw `BLOB` columns), so `verifier/diff.py` and Studio Data Explorer work automatically.
3. **Unified Money (`WorldWallet` / `WorldPay`), Pluggable Cashiers & Read-Only GETs**: Never mutate `accounts` or `ledger_entries` via raw SQL. P2P transfers use `WorldLedger` (`post_transfer`); commercial checkout and refunds use `WorldPay` (`create_payment_order` / `refund_payment_order` with `registry=manager.registry` + `<WorldPayModal />`) — defaulting to this app's `external_merchant` account, or an explicit `payee` (`resident` | `external`). Run fulfillment/refund state changes via `on_payment_settled` / `on_payment_refunded`; `GET` routes are strictly read-only. Payment apps plug into `<WorldPayModal />` by providing a lightweight, zero-CSS `payProvider.ts` exporting `PAY_PROVIDER_META` (defining `isExclusiveAccount` and required `filterAccounts` via `filterDirectBankAccounts` imported from `@dsw/world-ui`) and lazy default-exported `PaySheet.tsx` (`PaymentCashierProps`, optional `PaymentLaunchHud`/`BankCardBrandIcon`, and mobile `useOptionalWorldHostRuntime()?.setStatusBarBg(...)` restored to `null` on both close (`!open`) and unmount). In-app forms backed by `PaySheet` MUST NOT duplicate outer payment-channel picker rows (pass filtered `accounts` instead).
4. **Unified Cloud Objects (`WorldObjects`)**: Cross-resident files, attachments, and feed media declare `"objects"`, store only `object_id` references (never another resident's `vpath`), widen access via `grant_object_access`, and render via `useWorldBlobUrl`.
5. **OS Host Gate & Declarative Capabilities (`SurfaceHost` + `useWorldHost`)**: Mount inside `<SurfaceHost />` and use `useWorldHost()` for file picking, permission-gated `photos`/`contacts`/`location` access, downloads, cross-app sharing, and deep links—generated frontends never call `/api/v1/vfs/*`, `/api/v1/device/settings`, `/api/v1/location/me`, `<input type="file">`, `navigator.geolocation`, or `navigator.clipboard` directly (direct host-API bypasses are enforced by World Gate 1). Declare only actually used `permissions`, `routes`, and `share_targets` in `manifest.json` (following `contracts/schemas/app_bundle.schema.json`), and consume one-shot `launch` via `onLaunchConsumed()`.
6. **Resident Identity, Default Login State & Multi-Resident Isolation**
   - **Default `WorldAuth` session (no custom login wall)**: Every resident enters an app already authenticated via `WorldAuth` headers (`X-DSW-World`, `X-DSW-Resident`, `X-DSW-Device`, resolved server-side by `get_world_context`). Never gate core usage behind a separate password login flow, and never persist auth sessions or user preferences in browser cookies, `localStorage`, `sessionStorage`, or module-level globals.
   - **Strict `(world_id, resident_id)` isolation & instant identity switching**: Keep all private data (favorites, carts, drafts, orders, messages, prefs) isolated by world and resident, including under concurrent multi-resident tabs. On the frontend, whenever `worldId` or `residentId` props change, reload/reset resident-scoped UI state cleanly from the backend so identities never bleed across switches.
   - **No hardcoded residents & normal first-use defaults**: Never fall back to a shared demo account or hardcode resident IDs in code or `seed_data` (e.g. `approver_id="alice"`). Query the live roster dynamically from `residents` (`entity_type = 'person'`) when needed. Residents without scenario-specific setup must receive the app's normal first-use experience (e.g., browse the shared public catalog with empty personal favorites/orders).
   - **Shared seeding vs. scenario bindings (`app_bindings`)**: `seed_data(conn, clock_iso)` populates resident-agnostic shared content and defaults only. When a scenario declares `app_bindings` for this app (even an empty list `[]`), `AppRegistry` calls `seed_with_bindings(conn, clock_iso, bindings)` *instead of* `seed_data` before history replay — so `seed_with_bindings` must also seed shared public data, validate app-specific ownership/resource conflicts, apply configured bindings, and preserve normal defaults for unlisted residents (see `docs/references/SHARED_DATA_AND_WORLD_STATE.md` for complex shared-catalog & account-takeover patterns).
   - **Replayable resident APIs, deterministic IDs & clean reset**: Expose state-changing actions (placing orders, sending messages, publishing) via resident-level APIs so the engine can replay `world/scenarios/<scenario>/history/` when building `_seed`. Use deterministic IDs (`engine.sdk_server.ids.next_id` or an equivalent counter, never `uuid4()` or `COUNT(*) + 1`), and reset app tables via `manager.restore_tables_from_seed(conn, tables)`.
7. **Logical Timers, Day Rollover & Deterministic UI**: For delayed expirations, staged fulfillment, or daily settlements, schedule and cancel work via `engine.clock.timers` (`schedule_timer` / `cancel_timer`) and implement optional `on_timer(conn, timer, manager, world_id)` / `on_day_rollover(conn, date_str, manager, world_id)` hooks—never spawn background threads or mutate state inside `GET` endpoints. Emit explicit `ledger.posted` / `vfs.changed` events (via `manager.bus.emit`) and `send_push` calls from automatic clock/timer mutations with `source_device=SYSTEM_CLOCK_DEVICE` (`engine.clock.timers`, plus optional `target_devices` on `send_push`) so Gym USE auditing exempts them accurately. Frontend `setInterval`/`setTimeout` may drive pure UI animations only and MUST NEVER trigger backend write APIs; time-dependent views must refresh on `clock.tick` via `useWorldEventStream`.
8. **Device-Scoped VFS & Lazy Surface Contract**: Backend plugins reading or writing the current resident's VFS MUST pass `ctx.device_id` to `manager.get_vfs(ctx.world_id, ctx.resident_id, ctx.device_id)` (which auto-mounts `/Cloud`), stamp `mtime_s = int(clock["epoch_ms"]) / 1000.0`, tag `"device"` in `vfs.changed` events/responses via `effective_vfs_device(ctx.device_id, meta["path"])`, and never assume PC `/Downloads` exists on Mobile (use `/Cloud` or `WorldShare` for cross-device handoff). Generated frontends MUST place their entry at `world/surfaces/web/src/generated/<slug>/AppSurface.tsx` where `<slug>` (`_` → `-`) matches `manifest.json` `bundle_id`, scope all `.css` selectors under an app-unique root class, and keep `payProvider.ts` free of heavy UI or CSS imports.
9. **OS Shell Cooperation (Back Stack, Text Selection, Theme & Offline)**:
   - **Mobile Back Stack**: Register an in-app back handler via `DynamicSurfaceProps.onRegisterBackHandler` so Mobile OS Back closes modals/drawers or pops subpages (returning `true`) and exits to the Home screen only at root (returning `false`); clear it (`null`) on unmount.
   - **Text Selection & `WorldClipboard`**: Do not apply `user-select: none` to app root containers, message bubbles, or readable content, and do not re-implement private copy/paste popups — OS shells natively bind selection and Cut/Copy/Paste menus to `WorldClipboard`. Components with custom right-click or long-press menus yield cleanly via `e.preventDefault()` (`onContextMenu`) and `data-no-text-menu`.
   - **Theme & Offline States**: Respect `DynamicSurfaceProps.themeMode` (`"light" | "dark"`) where applicable so content stays readable in dark mode. Web sites opened inside PC/Mobile browsers are automatically intercepted by the browser shell when offline or in Airplane Mode; standalone native apps that require connectivity may optionally inspect `useOptionalWorldHostRuntime()?.networkOffline` and render `<OfflineNetworkView />` (`@dsw/world-ui`).
10. **Visual Craft, Responsive Layout & Observable Controls**:
    - **Zero Developer Jargon & Local Scroll**: Inside phone/PC viewports, never leak engine terminology (`WorldVFS`, `SQLite`, `Diff`, `SDK`). Use real commercial layouts, real imagery/icons, and local scroll containers (avoid `scrollIntoView()`).
    - **Multi-Viewport Responsiveness**: Layout cleanly across Mobile viewports (`~348–390px`) and non-maximized PC browser windows (`~760px` wide, e.g. with CSS `container-type: inline-size` / `@container`) without horizontal overflow or clipped primary controls.
    - **Accessible & Agent-Observable Controls**: Prefer native interactive elements (`<button>`, `<a>`, `<input>`, `<select>`) with visible labels; give icon-only controls a descriptive accessible name (`aria-label`); expose toggled, selected, expanded, and disabled states via native attributes or ARIA. Keep internal IDs, hidden answers, and debug data out of visible text and accessible labels.

---

## 3. Shared World Infrastructure (`World SDK`)

| Service | API Prefix | Purpose |
| :--- | :--- | :--- |
| `WorldClock` | `/api/v1/clock/advance`, `/api/v1/clock/upcoming` | Monotonic discrete-event logical clock, `world_timers` (`on_timer`, `on_day_rollover`) & timeline preview |
| `WorldLedger` | `/api/v1/bank/*` | Double-entry checking + credit card + P2P / merchant clearing |
| `WorldPay` | `/api/v1/pay/*` | Unified commercial checkout, pluggable Stage-2 cashiers & atomic refund across published apps |
| `WorldVFS` + Shell | `/api/v1/vfs/*`, `/api/v1/shell/exec` | Per-device (`pc`/`mobile`) isolated filesystem + shared `/Cloud` mount, Trash & POSIX command bridge |
| `WorldObjects` | `/api/v1/objects/*` | Immutable cross-resident cloud object storage (private ACL & public media) |
| `OS App-Host & Device Settings` | `/api/v1/app-host/*`, `/api/v1/device/settings` | Per-device persistent OS settings & manifest-declared tri-state permission gateway |
| `WorldClipboard` | `/api/v1/clipboard`, `/api/v1/clipboard/paste-file` | Device-scoped internal text/file clipboard with opt-in `clipboard_sync` (isolated from host OS clipboard) |
| `WorldShare` | `/api/v1/share/*` | OS-brokered one-shot cross-app/cross-device sharing (`text`/`link`/`file`) + audit sessions |
| `WorldNotify` | `/api/v1/notify/*` | Mobile-only SMS/OTP + per-device persisted Push (`banner`/`silent`/`blocked`, `deep_link`) + SSE |
| `WorldTelephony` | `/api/v1/contacts`, `/api/v1/phone/*`, `/api/v1/app-host/{app_id}/contacts` | Per-resident private address book (permission-gated for apps) & mobile-only persistent phone calls |
| `WorldLocation` | `/api/v1/location/*`, `/api/v1/app-host/{app_id}/location` | Offline WGS-84 city POI catalog & reverse geocoding, pure per-resident GPS, deterministic local road routing (`<WorldMapView />`), clock-settled transit (`location.arrived`) |
| `WorldCalendar` | `/api/v1/calendar/*` | Cross-device schedule synced between Phone Calendar & PC OA (with ownership guard) |
| `AppRegistry` & Data Explorer | `/api/v1/platform/*` | App Store install/uninstall, Virtual DNS, manifest permissions/routes, live SQLite table browser |

---

## 4. Unified Execution & Evaluation Protocol (`DSW-EEP v0.1`)

- Canonical action/observation/evaluation spec: `docs/EXECUTION_STANDARD.md`
- Gym environment & dialect adapters (`Qwen-VL`, `MobileGym`): `world/bench/gym/`
- Omniscient Verifier: `world/engine/verifier/diff.py` + `world/bench/gym/evaluator.py` (ledger conservation + VFS diff + generic `app_*` table diff + counterfactual USE probes).
