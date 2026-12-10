# Source-coupled Explorer/Builder route

The source-coupled route preserves WebAnything's earlier high-fidelity production
method as an explicit compatibility mode. One SDK Builder owns an isolated
browser and workspace, explores the official source while building, checks the
local result, and returns to the source when concrete visual or interaction
evidence is missing. A separate SDK context then performs read-only final
verification against the frozen candidate.

This route is useful when a pre-frozen generic capture does not contain enough
information for a deep, multi-route site. It is intentionally opt-in: it costs
more browser/model time and the live source can still pause the run for login,
WAF, CAPTCHA, consent, or regional access.

```text
URL + site requirements + optional authorized browser state
                         |
                         v
isolated git workspace -> coupled Explorer/Builder
                         |
                         v
passed Builder report -> independent read-only Verifier
                         |                     |
                         | failed              | passed
                         v                     v
repair package -> same Builder checkpoint    complete
```

## Install

Install the normal WebAnything dependencies, including the Codex SDK package:

```bash
python -m pip install -e '.[builder,browser,visual,dev]'
npm --prefix tools/codex-mirror-trace ci
```

Export a Responses-compatible provider directly or keep it in an untracked
environment file:

```dotenv
WEBANYTHING_RESPONSES_API_KEY=your-provider-key
WEBANYTHING_RESPONSES_BASE_URL=https://your-provider.example/v1
```

## Run from a new URL

Write a small requirements file describing the expected route families and
workflows. Then start the complete bounded loop:

```bash
webanything coupled-pipeline https://www.example.com/ \
  --site example \
  --run-dir runs/example-coupled-r1 \
  --requirements-file examples/coupled-requirements.md \
  --env-file /private/path/webanything-provider.env \
  --model gpt-5.6-sol \
  --reasoning-effort xhigh
```

The command clones the current WebAnything revision into
`<run-dir>/workspace` once. Later invocations preserve that workspace and
resume the existing candidate/evidence instead of recreating it.

For a source page that needs a user-authorized browser session, pass its
private Playwright storage-state path:

```bash
webanything coupled-pipeline https://www.example.com/account \
  --site example \
  --run-dir runs/example-coupled-r1 \
  --requirements-file examples/coupled-requirements.md \
  --storage-state /private/path/example-storage-state.json \
  --env-file /private/path/webanything-provider.env
```

The path is injected at runtime. Its contents are not opened by the launcher,
copied into the workspace, written to the run manifest, or passed through the
prompt. The Builder and Verifier may only give the path to Playwright. Real
account writes, purchases, posts, likes, follows, CAPTCHA/MFA bypass, and login
submission remain prohibited. Released authentication and mutations must use
fictional deterministic local state.

## Completion and recovery

The supervisor defaults to 12 cycles and a 90-minute limit for each Builder or
Verifier turn. It preserves valid work across timeouts. Builder and Verifier
SDK thread IDs and session history are kept separately under the private
`<run-dir>/.session/` directory. A retry resumes the matching SDK thread;
Verifier retries within one supervisor run also reuse the same evidence
directory. Changing the source,
task, model, or frozen candidate invalidates the matching Verifier checkpoint.
Before accepting a resumed result, the Verifier must write a fresh report and
finish a completed SDK turn with an unchanged candidate. An incomplete Verifier
infrastructure turn is resumed without modifying the candidate. A completed
failed Verifier must write a machine-readable repair package, which is copied
into the workspace and returned to the same Builder. `source_blocked` and
`auth_required` pause only that site for user action.

Before model work, the supervisor sends a small HTTP/SSE Responses probe to
the configured provider. This catches HTTP 426, 503, and basic stream failures
early. The SDK configuration disables WebSocket transport for the provider.
The Verifier also checks task-contract structure and runs the deterministic
double reset before freezing the candidate. The model still performs the
independent browser replay and visual checks. Provider credentials and SDK
sessions stay in the private run directory and are excluded from the archive.
Set `WEBANYTHING_PROVIDER_PREFLIGHT=0` only for an offline or mocked run.

The authoritative status is `<run-dir>/auto-supervisor-status.json`:

- `builder_running` or `verifier_running`: active work;
- `complete`: independent Verifier passed and candidate hash was unchanged;
- `source_blocked` or `auth_required`: source access needs user action;
- `blocked_retry_limit`: the bounded automatic repair budget was exhausted.
- `provider_unavailable`: the provider transport probe failed before model work.

Process liveness, HTTP 200, screenshots, or a Builder self-test do not count as
completion. Release and E2B deployment remain separate existing WebAnything
gates and should run only after `complete`.

## Runtime options

The command accepts `--timeout-minutes`, `--max-cycles`, `--model`, and
`--reasoning-effort`. The shell runner also recognizes the corresponding
environment variables:

```text
WEBANYTHING_COUPLED_TIMEOUT_MINUTES
WEBANYTHING_COUPLED_MAX_CYCLES
WEBANYTHING_COUPLED_MODEL
WEBANYTHING_COUPLED_REASONING_EFFORT
```

Different run directories can be scheduled concurrently with `webanything
batch`. A per-run file lock prevents two Builders from modifying the same
candidate at once.

## E2B high-concurrency backend

`e2b-coupled-batch` moves complete site pipelines off the controller host. It
does not replace the high-fidelity method with a staged capture/build route:
each site gets one isolated E2B sandbox and runs the same coupled
Explorer/Builder, independent read-only Verifier, and bounded repair loop.

Create a batch spec using `schemas/e2b-coupled-batch-v1.schema.json` (see
`examples/e2b-coupled-batch.json`) and run:

```bash
webanything e2b-coupled-batch \
  --spec /private/jobs/e2b-coupled-batch.json \
  --env-file /path/to/private/provider.env \
  --state-dir /path/to/WebHarbor/generated/e2b-coupled-state
```

The batch limit controls concurrently active sandboxes, not concurrent writers
inside one site. Each worker must have a unique `run_dir`; duplicate writers
are rejected before an E2B call. The controller status is written atomically to
`<state-dir>/batch-summary.json`, with per-site status and logs under
`<state-dir>/workers/`.

The default `bootstrap: true` mode installs Node/npm when absent, then installs
WebAnything, the Codex SDK and Chromium inside each sandbox. It works with the
existing Python E2B preview template but has substantial startup cost. For
sustained batches, build a template with
these immutable paths and set `bootstrap: false`:

```text
/opt/nexgarden-runtime/venv/bin/python
/opt/nexgarden-runtime/node_modules/@openai/codex-sdk/dist/index.js
```

The controller uploads the current Git worktree without `.git`, `.venv`,
`node_modules`, ignored files, `.env`, PEM files, or keys. Existing run
checkpoints are uploaded before execution and downloaded afterward. The private
`.session` directory and Playwright storage state are never included in a
checkpoint or result archive. A supplied storage state is placed only in the
site sandbox, then the sandbox is destroyed unless
`keep_failed_sandboxes: true` is explicitly selected for diagnosis.

An E2B interruption or controller retry can continue from the downloaded
`run_dir`; it creates a new sandbox and restores that checkpoint. Because the
private `.session` directory is not exported, cross-sandbox continuation uses
the candidate and evidence checkpoint in a fresh SDK thread. A completed
site still means the existing independent Verifier returned `complete`, not
that the E2B command merely exited or returned HTTP 200. Deployment remains a
separate release-gated operation.

## V4 1:1 Fidelity Methodology (Distilled Production Rules)

Production runs on large multi-channel commercial sites distilled six general,
site-agnostic rules that are now enforced across capture (`web_graph_explorer.py`,
`web_prescan.py`), quality classification (`src/webanything/capture_quality.py`),
preflight & ledger (`preflight_visual_diff.py`, `fidelity_ledger.py`), side-by-side
debugging (`live_diff_workbench.py`), and Builder/Verifier prompts:

1. **Shell Geometry & Navigation Archetype First**: Before refining card interiors,
   match the exact source shell variant for each route family (expanded sidebar vs.
   compact icon rail vs. classic multi-row top-nav vs. bare no-sidebar) and align the
   exact content container width and horizontal origin. Systematic `50-100px` container
   width mismatches depress patch SSIM across dozens of pages simultaneously.
2. **Archetype-First Parameterized Template Clustering**: Never map dozens of deep
   L2-L5 search, city/country, or editorial/notice pages onto a single channel
   homepage. Cluster discovered routes by structural archetype (`Channel Home`,
   `Multi-Row Filter Search List`, `Parameterized City/Country Landing`,
   `Notice/Editorial Detail`, `Shared Account Sub-Layout`) and author one
   parameterized template per archetype.
3. **Four-Way Source Capture-Quality Triage (Compliant, Zero Anti-Bot Evasion)**:

   | Classification | Detection Signal (`capture_quality.py`) | Pipeline Action |
   |---|---|---|
   | `ok` | Full rendered DOM & substantive interactive controls | Standard visual/DOM/widget comparison & 1:1 ledger gating |
   | `qr_only_boundary` → `upgraded_from_qr` | Real PC page only shows a "scan QR to open App" redirect while replica provides a rich interactive transactional page | Excluded from PC SSIM penalty, frozen in `frozen_verified_routes`, no false `local_repair` or redundant headless recapture |
   | `headless_degraded` | Headless capture returns an empty shell or copyright-footer-only boilerplate (`substantive_actions == 0`) | Excluded from SSIM means; automatically falls back to rich cached evidence if available, otherwise routed to `evidence_gap` + `visible_recapture_requests` (`web_prescan.py recapture --headed` or visible-browser snapshot in `live_diff_workbench.py`) |
   | `b2b_out_of_scope` | Non-C-end B2B marketing subpages, recruitment, security response, or vendor portals | Isolated in a dedicated filter bucket so C-end fidelity metrics remain unpolluted |

4. **Multi-Signal Visual-Structural Fidelity Judgment**: Patch SSIM alone drops sharply
   when a real commercial site rotates promotional hero banners or uses different
   photograph palettes. Combine `viewport_ssim`, `below_fold_ssim`, `pixel_similarity`,
   `text_f1`, `widget_parity`, and Top-K mismatch red boxes to separate benign dynamic
   photo differences (`pixel_similarity >= 0.80` + `widget_parity >= 0.72`) from real
   shell, layout, or control gaps.
5. **Pre-Login Stratified L0→L5 Convergence & Frozen-Route Non-Regression**:
   Authenticate once upfront (`web_prescan.py login-bridge`), explore depth-stratified
   L0→L5 with SEO/friend-link pruning and sibling family folding (`max_family_deep`),
   and scope every repair wave strictly to `affected_shards.json` while freezing
   already passing `verified_1to1` and `upgraded_from_qr` routes.
6. **Web-First Cross-Surface Grounding & Reset Hygiene**: Build the Web surface 1:1
   with local verified assets and SQLite state first; Mobile (`/m/*`) and Desktop
   surfaces reuse Web's verified media and live database while grounding surface-exclusive
   features in real device/APK captures (`artifact_gap_detector.py`). Every stateful
   mutation must persist across reload and restore `seed.db == instance.db` via `/_reset`.
7. **Zero-Waste Capture-to-Site Compilation & Utilization Auditing (`capture_ingestor.py`)**:
   Full-traversal captures (`authorized-browser-export/` + `web_graph/`) routinely yield
   hundreds of route templates, thousands of `_shared_pool` native HD images, deduplicated
   XHR JSON entity lists, and hundreds of `in-page` interactive trigger states. Before
   hand-authoring synthetic catalogs or placeholder covers, run `capture_ingestor.py`:
   - `audit`: Measures exact C-end route-family coverage (auto-excluding B2B/investor noise,
     accounting for Flask Blueprint `url_prefix` routes), XHR endpoint volume, `_shared_pool`
     asset utilization, and `in-page` interactive trigger coverage, outputting the exact
     prioritized list of unconsumed C-end families.
   - `compile-catalog`: Deterministically (0 LLM tokens) fuses deduplicated XHR payloads
     (`*.xhr.json`), rendered DOM cards (`*.dom.html`), and URL-normalized `_shared_pool`
     images (`*.assets.json`, decoding AVIF/WebP/PNG via PIL into bounded web-ready JPEGs)
     into `sites/<site>/captured_catalog.json` + `sites/<site>/static/captured/<vertical>/`,
     so every vertical portal (Web, Desktop, and Mobile) consumes real captured titles,
     metadata, and native HD artwork instead of synthetic placeholders.

### Headed Recapture, Zero-Waste Ingestion & Live Workbench Commands

```bash
# 1. Recapture headless-degraded routes cleanly in a normal visible browser
python tools/coupled-pipeline/web_prescan.py recapture \
  --site-id <site> --url <origin> --evidence-dir <evidence_dir> \
  --storage-state <storage_state.json> --requests <web_recapture_requests.json> --headed

# 2. Audit capture utilization & compile XHR + DOM + _shared_pool HD assets into the site mirror
python tools/coupled-pipeline/capture_ingestor.py audit \
  --capture-dir <evidence_dir> --site-dir sites/<site> --site-id <site>
python tools/coupled-pipeline/capture_ingestor.py compile-catalog \
  --capture-dir <evidence_dir> --site-dir sites/<site> --site-id <site> --max-per-vertical 20

# 3. Launch the site-agnostic live side-by-side comparison & visible-snapshot workbench
python tools/coupled-pipeline/live_diff_workbench.py \
  --site-id <site> --local-url http://127.0.0.1:5189 --real-origin <origin> \
  --storage-state <storage_state.json> --evidence-dir <evidence_dir> \
  --work-dir <work_dir> --port 5201
```
