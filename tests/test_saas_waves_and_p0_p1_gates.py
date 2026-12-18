"""Unit & integration tests for generic SaaS boundary scoping, real Fork-Join parallel waves,
controller preflight recovery, and P0/P1 tiered Verifier gates.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools" / "coupled-pipeline"
SRC_DIR = REPO_ROOT / "src"

for p in (str(SRC_DIR), str(TOOLS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from capture_scope import classify_route_scope, is_boundary_route, is_non_c_end_family, summarize_route_scopes  # noqa: E402
import validate_verifier_artifacts as vva  # noqa: E402
import wave_planner as wp  # noqa: E402


def _node_bin() -> str:
    for cand in (
        os.environ.get("WEBANYTHING_NODE"),
        "/Users/xietianci/Documents/Codex/2026-11-12/ge-mi/work/runtime/node-v24.22.3-darwin-arm64/bin/node",
        "/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node",
    ):
        if cand and Path(cand).is_file():
            return cand
    return "node"


def test_route_scope_classifies_core_vs_saas_and_consumer_boundaries() -> None:
    # Core product routes stay P0 core
    for r in ("/", "/project/123", "/models", "/datasets", "/issues/42", "/drive/my-drive", "/zh-cn/product/docs", "/search"):
        info = classify_route_scope(r)
        assert info["tier"] == "core", (r, info)
        assert info["gate_priority"] == "P0"

    # Generic SaaS marketing / sales / legal / external OAuth become P1 boundaries (including locale-prefixed!)
    expected = {
        "/pricing": "marketing_sales",
        "/zh-cn/pricing": "marketing_sales",
        "/zh-cn/enterprise": "marketing_sales",
        "/contact-sales": "marketing_sales",
        "/webinars/2026": "marketing_sales",
        "/for/universities": "marketing_sales",
        "/security": "marketing_sales",
        "/legal/terms": "legal_help",
        "/en/privacy-policy": "legal_help",
        "/help/getting-started": "legal_help",
        "/support": "legal_help",
        "/auth/google": "external_auth",
        "/login/oauth/authorize": "external_auth",
        "/users/auth/orcid": "external_auth",
        "/huahuo/campaign": "non_c_end",
    }
    for route, cat in expected.items():
        info = classify_route_scope(route)
        assert info["tier"] == "boundary", (route, info)
        assert info["category"] == cat, (route, info)
        assert info["gate_priority"] == "P1"
        assert is_boundary_route(route) is True

    # Host-based rules
    assert classify_route_scope("/", "https://help.example.com/article/1")["category"] == "legal_help"
    assert classify_route_scope("/", "https://blog.example.com/launch")["category"] == "marketing_sales"
    assert is_non_c_end_family("/feed", "https://ir.example.com/feed") is True

    summary = summarize_route_scopes(["/", "/project/1", "/pricing", "/legal", "/auth/orcid"])
    assert summary["core_count"] == 2
    assert summary["boundary_count"] == 3


def test_wave_planner_strips_locale_prefixes_and_separates_p1_boundaries(tmp_path: Path) -> None:
    gdir = tmp_path / "web_graph"
    gdir.mkdir()
    graph = {
        "app_id": "saas_demo",
        "templates": [
            {"template_id": "t0", "activity": "/", "title_hint": "Home", "page_archetype": "interactive_app", "in_page_states": []},
            {"template_id": "t1", "activity": "/zh-cn/workspace", "title_hint": "Workspace", "page_archetype": "interactive_app", "in_page_states": [{"state_id": "s1"}]},
            {"template_id": "t2", "activity": "/zh-cn/docs", "title_hint": "Docs", "page_archetype": "interactive_app", "in_page_states": [{"state_id": "s2"}]},
            {"template_id": "t3", "activity": "/zh-cn/templates", "title_hint": "Templates", "page_archetype": "interactive_app", "in_page_states": []},
            {"template_id": "t4", "activity": "/zh-cn/pricing", "title_hint": "Pricing", "page_archetype": "editorial", "in_page_states": []},
            {"template_id": "t5", "activity": "/zh-cn/enterprise", "title_hint": "Enterprise", "page_archetype": "editorial", "in_page_states": []},
            {"template_id": "t6", "activity": "/zh-cn/legal", "title_hint": "Legal", "page_archetype": "editorial", "in_page_states": []},
            {"template_id": "t7", "activity": "/auth/google", "title_hint": "Google SSO", "page_archetype": "auth_wall", "in_page_states": []},
        ],
    }
    (gdir / "graph.json").write_text(json.dumps(graph), encoding="utf-8")

    plan = wp.plan_waves_from_prescan(gdir, max_shards=3)
    assert plan["disjoint_check"]["passed"] is True
    w2_fams = {f for s in plan["wave2_parallel"]["shards"] for f in s["owned_families"]}
    assert w2_fams == {"workspace", "docs", "templates"}
    assert "zh_cn" not in w2_fams

    bnd_ids = {b["id"] for b in plan["boundary_families"]}
    assert bnd_ids == {"pricing", "enterprise", "legal", "auth"}
    assert all(b["target_depth_tier"] == "boundary_shell" and b["gate_priority"] == "P1" for b in plan["boundary_families"])


def test_validator_assigns_p0_vs_p1_priority_and_sorts_blockers_first(tmp_path: Path) -> None:
    vdir = tmp_path / "verifier-v1"
    vdir.mkdir()
    (vdir / "verifier-result.json").write_text(
        json.dumps({"schema_version": 2, "site_id": "overleaf", "status": "failed", "gates": {"workflows": {"status": "failed"}}}),
        encoding="utf-8",
    )
    (vdir / "repair-package.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "site_id": "overleaf",
                "failures": [
                    {
                        "id": "F-P1-OAUTH",
                        "gate": "workflows",
                        "severity": "major",
                        "routing_action": "local_repair",
                        "route": "/auth/orcid",
                        "expected": "ORCID login completes",
                        "observed": "Provider ORCID unavailable offline",
                    },
                    {
                        "id": "F-P1-PRICING",
                        "gate": "visual_source",
                        "severity": "minor",
                        "routing_action": "local_repair",
                        "route": "/pricing",
                        "expected": "Pricing card matches",
                        "observed": "Below fold spacing differs",
                    },
                    {
                        "id": "F-P0-EDITOR",
                        "gate": "workflows",
                        "severity": "critical",
                        "routing_action": "local_repair",
                        "route": "/project/abc",
                        "expected": "Save persists LaTeX edit across reload",
                        "observed": "Reload reverted tex body",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    summary = vva.validate_and_normalize(vdir, write_files=True)
    assert summary["status"] == "valid"
    assert summary["p0_p1_summary"] == {"p0_blockers": 1, "p1_warnings": 2}
    rp = json.loads((vdir / "repair-package.json").read_text(encoding="utf-8"))
    assert [f["id"] for f in rp["failures"]] == ["F-P0-EDITOR", "F-P1-OAUTH", "F-P1-PRICING"]
    assert rp["p0_failures"][0]["id"] == "F-P0-EDITOR"
    assert {f["id"] for f in rp["p1_warnings"]} == {"F-P1-OAUTH", "F-P1-PRICING"}


def test_validator_downgrades_passed_when_preflight_reset_failed(tmp_path: Path) -> None:
    vdir = tmp_path / "verifier-v2"
    vdir.mkdir()
    (vdir / "verifier-result.json").write_text(
        json.dumps({"schema_version": 2, "site_id": "demo", "status": "passed", "gates": {}}),
        encoding="utf-8",
    )
    (vdir / "preflight-reset.json").write_text(
        json.dumps({"status": "failed", "warnings": ["db mismatch after /_reset"]}),
        encoding="utf-8",
    )
    summary = vva.validate_and_normalize(vdir, write_files=True)
    assert summary["downgraded_from_passed"] is True
    assert summary["verifier_status"] == "failed"


def test_builder_prompt_supports_fork_join_waves_and_soft_budget(tmp_path: Path) -> None:
    plan_path = tmp_path / "wave-plan.json"
    plan = {
        "site_id": "demo",
        "wave1_base": {"owned_families": ["home"], "owned_routes": ["/"]},
        "boundary_families": [{"id": "pricing", "scope_category": "marketing_sales"}],
        "wave2_parallel": {
            "shards": [
                {
                    "shard_id": "wave2_a",
                    "owned_families": ["workspace"],
                    "owned_routes": ["/workspace"],
                    "owned_files": ["modules/wave2_a.py", "seeds/10_wave2_a.py"],
                    "forbidden_shared_files": ["app.py", "db.py"],
                    "exports": {
                        "route_installer": "modules/wave2_a.py::install(app, get_conn)",
                        "seed_fragment": "seeds/10_wave2_a.py::apply_seed(conn)",
                    },
                },
                {
                    "shard_id": "wave2_b",
                    "owned_families": ["docs"],
                    "owned_routes": ["/docs"],
                    "owned_files": ["modules/wave2_b.py", "seeds/20_wave2_b.py"],
                    "forbidden_shared_files": ["app.py", "db.py"],
                },
            ]
        },
        "disjoint_check": {"passed": True},
    }
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    builder_js = (TOOLS_DIR / "run_coupled_builder.mjs").as_uri()
    script = f"""
import {{ buildPrompt }} from {json.dumps(builder_js)};
const base = {{
  workspace: {json.dumps(str(tmp_path))},
  output: {json.dumps(str(tmp_path / "out"))},
  sourceUrl: "https://example.com/",
  siteId: "demo",
  storageState: {json.dumps(str(tmp_path / "state.json"))},
  timeoutMinutes: 45,
  browserBackend: "direct",
  resume: false,
  wavePlan: {json.dumps(str(plan_path))},
}};
const w1 = buildPrompt({{ ...base, wave: "wave1" }}, "Build demo");
const w2 = buildPrompt({{ ...base, wave: "wave2", shard: "wave2_a" }}, "Build demo");
const w3 = buildPrompt({{ ...base, wave: "wave3", resume: true }}, "Build demo");
console.log(JSON.stringify({{ w1, w2, w3 }}));
"""
    res = subprocess.run([_node_bin(), "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    out = json.loads(res.stdout)
    assert "FORK-JOIN WAVE 1" in out["w1"]
    assert "pricing" in out["w1"]
    assert "FORK-JOIN WAVE 2 PARALLEL DISJOINT SHARD (wave2_a)" in out["w2"]
    assert "STRICTLY FORBIDDEN SHARED FILES" in out["w2"]
    assert "shard-result.json" in out["w2"]
    assert "FORK-JOIN WAVE 3 (SERIAL INTEGRATOR" in out["w3"]
    assert "Soft pacing discipline" in out["w1"]


def test_run_site_to_completion_dispatches_parallel_wave2_shards_and_passes(tmp_path: Path) -> None:
    """End-to-end orchestration test with a mock node stub verifying real Fork-Join Wave 1 -> parallel Wave 2 -> Wave 3 -> Verifier."""
    run_root = tmp_path / "run_demo"
    ws = run_root / "workspace"
    ev = ws / "evidence" / "web_graph"
    ev.mkdir(parents=True)
    (ws / "sites").mkdir(parents=True)
    (run_root / ".session").mkdir(parents=True)
    (run_root / ".session" / "browser-state.json").write_text('{"cookies":[],"origins":[]}\n', encoding="utf-8")
    (run_root / "requirements.md").write_text("# Full mode demo\n", encoding="utf-8")

    # Write a 2-shard disjoint wave-plan.json
    plan = wp.plan_waves_from_families(
        "demo",
        [
            {"id": "home", "routes": ["/"], "source_archetype": "interactive_app"},
            {"id": "workspace", "routes": ["/workspace"], "source_archetype": "interactive_app"},
            {"id": "docs", "routes": ["/docs"], "source_archetype": "interactive_app"},
        ],
        max_shards=2,
    )
    assert plan["disjoint_check"]["passed"] is True
    (ev / "wave-plan.json").write_text(json.dumps(plan), encoding="utf-8")

    trace_file = run_root / "dispatch-trace.jsonl"
    fake_node = tmp_path / "fake_node.py"
    fake_node.write_text(
        f"""#!/usr/bin/env python3
import json, pathlib, sys, time
args = sys.argv[1:]
script = pathlib.Path(args[0]).name
def flag(name, default=""):
    return args[args.index(name) + 1] if name in args else default

out = pathlib.Path(flag("--output"))
ws = pathlib.Path(flag("--workspace"))
site = flag("--site-id")
wave = flag("--wave")
shard = flag("--shard")
out.mkdir(parents=True, exist_ok=True)
cand = ws / "sites" / site
cand.mkdir(parents=True, exist_ok=True)

t_start = time.time()
if wave == "wave2":
    time.sleep(0.35)  # Prove Wave 2 shards overlap in wall-clock time!
t_end = time.time()

with open({str(trace_file)!r}, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({{"script": script, "wave": wave, "shard": shard, "t_start": t_start, "t_end": t_end}}) + "\\n")

if script == "run_coupled_builder.mjs":
    if wave == "wave1":
        (cand / "app.py").write_text("from flask import Flask\\napp = Flask(__name__)\\n", encoding="utf-8")
    elif wave == "wave2":
        (cand / f"mod_{{shard}}.py").write_text("# shard\\n", encoding="utf-8")
        (out / "shard-result.json").write_text(json.dumps({{"site_id": site, "wave": wave, "shard_id": shard, "status": "passed"}}), encoding="utf-8")
    elif wave == "wave3":
        # Intentionally use hyphenated preflight keys to also verify _chk_passed hyphen compatibility!
        (out / "build-result.json").write_text(json.dumps({{"site_id": site, "status": "partial", "checks": {{"preflight-reset": "passed", "preflight-browser": "passed"}}}}), encoding="utf-8")
    (out / "sdk-run.json").write_text(json.dumps({{"site_id": site, "turn_status": "completed"}}), encoding="utf-8")
elif script == "run_independent_verifier.mjs":
    (out / "verifier-result.json").write_text(json.dumps({{"site_id": site, "status": "passed", "gates": {{"core": {{"status": "passed", "priority": "P0"}}}}, "p1_warnings": []}}), encoding="utf-8")
    (out / "repair-package.json").write_text(json.dumps({{"schema_version": 2, "site_id": site, "failures": []}}), encoding="utf-8")
    (out / "sdk-run.json").write_text(json.dumps({{"site_id": site, "turn_status": "completed", "candidate_unchanged": True}}), encoding="utf-8")
""",
        encoding="utf-8",
    )
    fake_node.chmod(fake_node.stat().st_mode | stat.S_IXUSR)

    env = os.environ.copy()
    env.update(
        {
            "WEBANYTHING_NODE": str(fake_node),
            "WEBANYTHING_PROVIDER_PREFLIGHT": "0",
            "WEBANYTHING_FULL_PRESCAN": "0",
            "WEBANYTHING_PARALLEL_WAVES": "1",
            "WEBANYTHING_WAVE_CONCURRENCY": "2",
            "WEBANYTHING_RESPONSES_BASE_URL": "http://127.0.0.1:1",
            "WEBANYTHING_RESPONSES_API_KEY": "test-dummy",
            "WEBANYTHING_COUPLED_TIMEOUT_MINUTES": "30",
        }
    )
    runner = TOOLS_DIR / "run_site_to_completion.sh"
    proc = subprocess.run(
        [str(runner), "demo", "https://example.com/", str(run_root), "2"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"

    events = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    waves_seen = [(e["script"], e["wave"], e["shard"]) for e in events]
    assert ("run_coupled_builder.mjs", "wave1", "") in waves_seen
    assert ("run_coupled_builder.mjs", "wave2", "wave2_a") in waves_seen
    assert ("run_coupled_builder.mjs", "wave2", "wave2_b") in waves_seen
    assert ("run_coupled_builder.mjs", "wave3", "") in waves_seen
    assert ("run_independent_verifier.mjs", "", "") in waves_seen

    # Verify true wall-clock overlap between wave2_a and wave2_b!
    w2 = [e for e in events if e["wave"] == "wave2"]
    assert len(w2) == 2
    assert max(w2[0]["t_start"], w2[1]["t_start"]) < min(w2[0]["t_end"], w2[1]["t_end"]), (
        f"Expected Wave 2 shards to execute concurrently, got {w2}"
    )


def test_route_scope_blocks_dev_docs_merch_and_checkout_boundaries() -> None:
    for url in (
        "https://developers.zoom.us/docs/meeting-sdk/auth/jwt/",
        "https://developers.reddit.com/docs",
        "https://www.tradingview.com/widget-docs/widgets/charts/advanced-chart",
        "https://us05web.zoom.us/shophappy",
        "https://us05web.zoom.us/opc/buy/config?plan=pro",
        "https://www.kaggle.com/certification/badges/user1/101",
    ):
        info = classify_route_scope(url, url)
        assert info["tier"] == "boundary", (url, info)
        assert info["gate_priority"] == "P1"

    for core_url in (
        "https://www.tradingview.com/crypto-screener/",
        "https://www.tradingview.com/markets/stocks-usa/",
        "https://www.reddit.com/r/LocalLLaMA/",
        "https://www.kaggle.com/competitions",
        "https://us05web.zoom.us/myhome",
    ):
        info = classify_route_scope(core_url, core_url)
        assert info["tier"] == "core", (core_url, info)


def test_fidelity_ledger_caps_converged_entity_families_and_filters_boundary_recapture(tmp_path: Path) -> None:
    import fidelity_ledger as fl

    cand = tmp_path / "sites" / "demo"
    cand.mkdir(parents=True)
    ev = tmp_path / "evidence"
    routes_dir = ev / "authorized-browser-export" / "routes"
    graph_dir = ev / "web_graph"
    routes_dir.mkdir(parents=True)
    graph_dir.mkdir(parents=True)

    # Seed 2 already-captured clean samples for /r/{entity} and 1 dev-doc boundary page with missing state shot
    for idx, sub in enumerate(("LocalLLaMA", "MachineLearning")):
        stem = f"sub_{idx}"
        (routes_dir / f"{stem}.source-visible.png").write_bytes(b"png")
        (routes_dir / f"{stem}.json").write_text(
            json.dumps(
                {
                    "source_url": f"https://www.reddit.com/r/{sub}/",
                    "canonical_local_route": f"/r/{sub}",
                    "title": f"r/{sub}",
                    "visible_text": f"Welcome to r/{sub} community feed with posts and comments",
                }
            ),
            encoding="utf-8",
        )
    (routes_dir / "devdoc.source-visible.png").write_bytes(b"png")
    (routes_dir / "devdoc.json").write_text(
        json.dumps(
            {
                "source_url": "https://developers.reddit.com/docs",
                "canonical_local_route": "/developers/docs",
                "title": "Dev Docs",
                "visible_text": "Developer documentation",
                "in_page_states": [{"state_id": "s_doc", "trigger_label": "Menu"}],
            }
        ),
        encoding="utf-8",
    )

    # coverage_report suggests unbounded sibling subreddits, boundary dev docs, AND 1 genuine missing core route!
    (graph_dir / "coverage_report.json").write_text(
        json.dumps(
            {
                "suggested_recapture": [
                    {"url": "https://www.reddit.com/r/sexandthecity/", "route_family": "/r/sexandthecity", "action": "Continue incremental capture"},
                    {"url": "https://www.reddit.com/r/GossipGirl/", "route_family": "/r/GossipGirl", "action": "Continue incremental capture"},
                    {"url": "https://developers.zoom.us/docs/api/meetings/", "route_family": "/docs/api/meetings", "action": "Continue incremental capture"},
                    {"url": "https://www.reddit.com/explore/", "route_family": "/explore", "action": "Continue incremental capture"},
                ]
            }
        ),
        encoding="utf-8",
    )

    out = fl.build_fidelity_ledger(candidate_root=cand, evidence_dir=ev)
    bundle = out["recapture_bundle"]
    urls = [r["url"] for r in bundle["requests"]]
    assert urls == ["https://www.reddit.com/explore/"], f"Expected only genuinely missing core route, got {urls}"
    assert bundle["action_paths"] == [], f"Boundary dev-doc action_path must be skipped, got {bundle['action_paths']}"
    assert bundle["filter_stats"]["family_converged_skipped"] == 2
    assert bundle["filter_stats"]["boundary_skipped"] == 1
    assert bundle["filter_stats"]["action_boundary_skipped"] == 1


def test_frozen_scope_never_deadlocks_p0_in_evidence_gap(tmp_path: Path) -> None:
    """Under frozen_source_evidence=True, zero P0s may remain routing_action='evidence_gap'
    (nor escalate from local_repair -> evidence_gap), preventing Builder paralysis."""
    prev_dir = tmp_path / "v1"
    prev_dir.mkdir()
    prev_repair = prev_dir / "repair-package.json"
    prev_repair.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "site_id": "demo",
                "failures": [
                    {
                        "id": "F-404",
                        "gate": "runtime_hygiene",
                        "severity": "critical",
                        "routing_action": "local_repair",
                        "route": "/de/test",
                        "expected": "HTTP 200",
                        "observed": "HTTP 404 Flask Not Found",
                        "consecutive_cycles": 2,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    vdir = tmp_path / "v2"
    vdir.mkdir()
    (vdir / "verifier-result.json").write_text(
        json.dumps({"schema_version": 2, "site_id": "demo", "status": "failed", "gates": {}}),
        encoding="utf-8",
    )
    (vdir / "repair-package.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "site_id": "demo",
                "failures": [
                    {
                        "id": "F-404",
                        "gate": "runtime_hygiene",
                        "severity": "critical",
                        "routing_action": "evidence_gap",
                        "route": "/de/test",
                        "expected": "HTTP 200 test page",
                        "observed": "HTTP 404 Flask Not Found; no controls",
                    },
                    {
                        "id": "F-SHELF",
                        "gate": "cross_route_integrity",
                        "severity": "major",
                        "routing_action": "evidence_gap",
                        "route": "/store/gopuff/deli",
                        "expected": "Stocked deli items",
                        "observed": "Deli returned No items found and zero cards",
                    },
                    {
                        "id": "F-AUTH",
                        "gate": "account_isolation",
                        "severity": "critical",
                        "routing_action": "evidence_gap",
                        "route": "/scheduler/me/welcome",
                        "expected": "Avatar logout menu",
                        "observed": "Signed-in header renders avatar anchor; no Logout in response",
                    },
                    {
                        "id": "F-BOUNDARY-200",
                        "gate": "cross_route_integrity",
                        "severity": "major",
                        "routing_action": "evidence_gap",
                        "route": "/opc/buy/config?plan=pro",
                        "expected": "Checkout stepper",
                        "observed": "HTTP 200 Your products portal without seats stepper",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    summary = vva.validate_and_normalize(
        vdir,
        previous_repair_path=prev_repair,
        escalate_after_cycles=2,
        frozen_source_evidence=True,
        write_files=True,
    )
    assert summary["repair_consumed"]["escalated_to_evidence_gap"] == []
    rp = json.loads((vdir / "repair-package.json").read_text(encoding="utf-8"))
    by_id = {f["id"]: f for f in rp["failures"]}
    # Zero P0s may be deadlocked in evidence_gap!
    for f in rp["p0_failures"]:
        assert f["routing_action"] == "local_repair", f"Deadlocked P0 found: {f}"
    assert by_id["F-404"]["priority"] == "P0" and by_id["F-404"]["routing_action"] == "local_repair"
    assert by_id["F-SHELF"]["priority"] == "P0" and by_id["F-SHELF"]["routing_action"] == "local_repair"
    assert by_id["F-AUTH"]["priority"] == "P0" and by_id["F-AUTH"]["routing_action"] == "local_repair"
    # Non-broken boundary cross_route_integrity demotes cleanly to P1
    assert by_id["F-BOUNDARY-200"]["priority"] == "P1"


def test_fidelity_ledger_audits_and_clusters_source_linked_404_families(tmp_path: Path) -> None:
    """0-LLM url_map sweep clusters missing locale and parameterized routes upfront without mutating DB."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("fl_404_audit", TOOLS_DIR / "fidelity_ledger.py")
    assert spec and spec.loader
    fl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fl)

    cand = tmp_path / "cand"
    cand.mkdir()
    (cand / "app.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.get('/')\ndef home(): return 'ok'\n"
        "@app.get('/chart/')\ndef chart(): return 'ok'\n",
        encoding="utf-8",
    )
    ev = tmp_path / "ev"
    routes_dir = ev / "authorized-browser-export" / "routes"
    graph_dir = ev / "web_graph"
    routes_dir.mkdir(parents=True)
    graph_dir.mkdir(parents=True)
    (graph_dir / "static_prior.json").write_text(
        json.dumps({"seed_url": "https://example.com/"}), encoding="utf-8"
    )
    (routes_dir / "home.source-visible.png").write_bytes(b"png")
    (routes_dir / "home.json").write_text(
        json.dumps(
            {
                "source_url": "https://example.com/",
                "canonical_local_route": "/",
                "title": "Home",
                "visible_text": "Home page content",
            }
        ),
        encoding="utf-8",
    )
    (routes_dir / "home.dom.html").write_text(
        "<a href='/chart'>Chart</a>"
        "<a href='/de/test'>DE</a><a href='/es/test'>ES</a><a href='/zh-tw/test'>ZHTW</a>"
        "<a href='/competitions/name-that-llm/discussion/762971'>D1</a>"
        "<a href='/competitions/santa-2026/discussion/769275'>D2</a>"
        "<a href='https://example.com/app/wc/87475583050/join'>Join</a>"
        "<a href='/pricing'>Pricing</a>",
        encoding="utf-8",
    )

    out = fl.build_fidelity_ledger(candidate_root=cand, evidence_dir=ev)
    audit = out["source_link_404_audit"]
    core_by_pat = {f["pattern"]: f for f in audit["core_404_families"]}
    assert "/<lang>/test" in core_by_pat and core_by_pat["/<lang>/test"]["count"] == 3
    assert "/competitions/<slug>/discussion/<id>" in core_by_pat and core_by_pat["/competitions/<slug>/discussion/<id>"]["count"] == 2
    assert "/app/wc/<id>/join" in core_by_pat and core_by_pat["/app/wc/<id>/join"]["count"] == 1
    # Trailing-slash /chart -> /chart/ RequestRedirect must NOT be reported as 404!
    assert all("/chart" not in ex for fam in audit["core_404_families"] for ex in fam["examples"])
    # /pricing belongs to boundary_404_families, not core_404_families
    assert any(f["pattern"] == "/pricing" for f in audit["boundary_404_families"])


def test_builder_prompt_includes_frozen_scope_and_404_audit_rules(tmp_path: Path) -> None:
    builder_js = (TOOLS_DIR / "run_coupled_builder.mjs").as_uri()
    script = f"""
import {{ buildPrompt }} from {json.dumps(builder_js)};
const prompt = buildPrompt({{
  workspace: {json.dumps(str(tmp_path))},
  output: {json.dumps(str(tmp_path / "out"))},
  sourceUrl: "https://example.com/",
  siteId: "demo",
  storageState: {json.dumps(str(tmp_path / "state.json"))},
  timeoutMinutes: 35,
  browserBackend: "local-worker",
  resume: true,
}}, "Repair demo");
console.log(prompt);
"""
    env = os.environ.copy()
    env["WEBANYTHING_ALLOW_FROZEN_SOURCE_EVIDENCE"] = "1"
    env["WEBANYTHING_AUTO_RECAPTURE"] = "0"
    res = subprocess.run([_node_bin(), "--input-type=module", "-e", script], env=env, capture_output=True, text=True, check=True)
    assert "FROZEN SOURCE SCOPE ACTIVE" in res.stdout
    assert "source_link_404_audit.json" in res.stdout
    assert "browser_worker_client.py" in res.stdout


def test_boundary_scope_overrides_llm_explicit_p0_on_non_hard_gate(tmp_path: Path) -> None:
    """Deterministic boundary classification must demote LLM-assigned P0 visual findings on /developers/docs/*."""
    vdir = tmp_path / "v_zoom_like"
    vdir.mkdir()
    (vdir / "verifier-result.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "site_id": "demo",
                "status": "failed",
                "gates": {
                    "candidate_integrity": {"status": "passed"},
                    "runtime_hygiene": {"status": "passed"},
                    "sqlite_persistence_reset": {"status": "passed"},
                    "account_isolation": {"status": "passed"},
                    "cross_route_integrity": {"status": "failed"},
                    "core_visual_fidelity": {"status": "failed"},
                },
            }
        ),
        encoding="utf-8",
    )
    (vdir / "preflight-diff.json").write_text(
        json.dumps({"mean_ssim": 0.9062, "routes": [{"route": "/", "ssim": 0.9062}]}),
        encoding="utf-8",
    )
    (vdir / "repair-package.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "site_id": "demo",
                "failures": [
                    {
                        "id": "DEV-DOC-VIS",
                        "gate": "core_visual_fidelity",
                        "priority": "P0",
                        "severity": "major",
                        "routing_action": "local_repair",
                        "route": "/developers/docs/rtms",
                        "expected": "Rich docs table",
                        "observed": "Shorter rail and dense text; SSIM 0.54",
                    },
                    {
                        "id": "OPC-BUY",
                        "gate": "cross_route_integrity",
                        "priority": "P0",
                        "severity": "major",
                        "routing_action": "local_repair",
                        "route": "/opc/buy/config?plan=pro",
                        "expected": "Checkout stepper",
                        "observed": "HTTP 200 portal without seats stepper",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    summary = vva.validate_and_normalize(vdir, frozen_source_evidence=True, write_files=True)
    assert summary["p0_p1_summary"]["p0_blockers"] == 0
    assert summary["p0_p1_summary"]["p1_warnings"] == 2
    assert summary["promoted_by_policy_engine"] is True
    assert summary["verifier_status"] == "passed"


def test_validator_dedups_visual_diff_and_surfaces_low_ssim_drags(tmp_path: Path) -> None:
    """Query-dropped modal diffs & compact duplicates must not distort core_p0_mean_ssim,
    and genuine <0.72 visual drags must be surfaced into p0_failures as VD-SSIM-* local_repair items."""
    vdir = tmp_path / "v_ssim"
    vdir.mkdir()
    (vdir / "verifier-result.json").write_text(
        json.dumps({"schema_version": 2, "site_id": "demo", "status": "failed", "gates": {}}),
        encoding="utf-8",
    )
    (vdir / "repair-package.json").write_text(
        json.dumps({"schema_version": 2, "site_id": "demo", "failures": []}),
        encoding="utf-8",
    )
    (vdir / "preflight-diff-deals.png").write_bytes(b"png")
    (vdir / "preflight-diff.json").write_text(
        json.dumps(
            {
                "routes": [
                    # Primary desktop store page = 0.90
                    {"route": "/store/a", "source_route": "/store/a", "stem": "store_a", "visual": {"ssim": 0.90}},
                    # Query-dropped quickView modal of same store = 0.15 -> MUST be ignored in favor of exact primary!
                    {"route": "/store/a", "source_route": "/store/a?mod=quickView", "stem": "store_a_2", "visual": {"ssim": 0.15}},
                    # Duplicate compact stem of /scripts = 0.18 -> MUST be ignored in favor of 0.96 primary!
                    {"route": "/scripts", "source_route": "/scripts", "stem": "scripts", "visual": {"ssim": 0.96}},
                    {"route": "/scripts", "source_route": "/scripts", "stem": "scripts-compact", "visual": {"ssim": 0.18}},
                    # Genuine low-SSIM core drag route -> MUST be auto-surfaced as VD-SSIM-01!
                    {
                        "route": "/deals",
                        "source_route": "/deals",
                        "stem": "deals",
                        "visual": {"ssim": 0.22, "active_palette_cosine": 0.12, "annotated_diff_png": "preflight-diff-deals.png"},
                        "text_f1": {"f1": 0.10, "top_missing_tokens": ["offer", "promo"]},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    summary = vva.validate_and_normalize(vdir, frozen_source_evidence=True, write_files=True)
    # Deduped mean = (0.90 + 0.96 + 0.22) / 3 = 0.6933 (NOT dragged by 0.15 or 0.18!)
    assert abs(summary["core_p0_mean_ssim"] - 0.6933) < 0.001
    rp = json.loads((vdir / "repair-package.json").read_text(encoding="utf-8"))
    vd = [f for f in rp["p0_failures"] if f["id"].startswith("VD-SSIM-")]
    assert len(vd) == 1
    assert vd[0]["route"] == "/deals"
    assert vd[0]["routing_action"] == "local_repair"
    assert "theme inversion" in vd[0]["observed"]
    assert "preflight-diff-deals.png" in vd[0]["evidence_paths"]


def test_frozen_unrecoverable_source_payload_on_working_cross_route_demotes_p1(tmp_path: Path) -> None:
    """When Verifier confirms local behavior/persistence works and explicitly states the frozen source
    capture lacks the rendered payload (separate recapture required), Policy Engine must not deadlock."""
    vdir = tmp_path / "v_kag_like"
    vdir.mkdir()
    (vdir / "verifier-result.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "site_id": "demo",
                "status": "failed",
                "gates": {
                    "candidate_integrity": {"status": "passed"},
                    "runtime_hygiene": {"status": "passed"},
                    "sqlite_persistence_reset": {"status": "passed"},
                    "account_isolation": {"status": "passed"},
                    "core_visual_fidelity": {"status": "passed"},
                    "cross_route_integrity": {"status": "failed"},
                },
            }
        ),
        encoding="utf-8",
    )
    (vdir / "preflight-diff.json").write_text(
        json.dumps({"mean_ssim": 0.8682, "routes": [{"route": "/", "ssim": 0.8682}]}),
        encoding="utf-8",
    )
    (vdir / "repair-package.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "site_id": "demo",
                "failures": [
                    {
                        "id": "W2A-NOTEBOOK-BODIES",
                        "gate": "cross_route_integrity",
                        "priority": "P0",
                        "severity": "critical",
                        "routing_action": "local_repair",
                        "route": "/code/demo/study",
                        "expected": "Match exact original 1251-line public notebook payload",
                        "observed": "25 cells, Copy & Edit and Save Version persist cleanly. The source capture contains the shell and run metadata, not the rendered cell payload. Separate recapture required for the exact cell payload.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    summary = vva.validate_and_normalize(vdir, frozen_source_evidence=True, write_files=True)
    assert summary["p0_p1_summary"]["p0_blockers"] == 0
    assert summary["p0_p1_summary"]["p1_warnings"] == 1
    assert summary["promoted_by_policy_engine"] is True
    assert summary["verifier_status"] == "passed"


def test_validator_excludes_antibot_modal_unloaded_skeleton_and_scrolled_worker_stems(tmp_path: Path) -> None:
    """Clean local pages must never be penalized by active reCAPTCHA dimmed source captures,
    unloaded blank-canvas/skeleton source PNGs, or scrolled non-official browser-worker stems."""
    from PIL import Image

    ev = tmp_path / "evidence"
    rdir = ev / "authorized-browser-export" / "routes"
    rdir.mkdir(parents=True)

    # 1) Normal clean source capture (colorful chart/page -> NOT unloaded skeleton)
    clean_im = Image.new("RGB", (300, 200), (255, 255, 255))
    for x in range(40, 260):
        for y in range(50, 170):
            clean_im.putpixel((x, y), (30, 120, 210) if (x + y) % 2 == 0 else (230, 70, 60))
    clean_im.save(rdir / "home.source-visible.png")
    (rdir / "home.dom.html").write_text("<html><body><h1>Home</h1></body></html>", encoding="utf-8")

    # 2) Corrupted anti-bot security-modal source capture ("One more step / automated security check")
    clean_im.save(rdir / "near_me_grocery.source-visible.png")
    (rdir / "near_me_grocery.dom.html").write_text(
        "<html><body><h1>One more step</h1><p>Please wait while we complete an automated security check.</p></body></html>",
        encoding="utf-8",
    )

    # 3) Unloaded blank-canvas / skeleton source PNG (flat #f2f4f8 body)
    skel_im = Image.new("RGB", (300, 200), (242, 244, 248))
    skel_im.save(rdir / "script_1ruxlln5.source-visible.png")
    (rdir / "script_1ruxlln5.dom.html").write_text("<html><body><h1>Script</h1></body></html>", encoding="utf-8")

    vdir = tmp_path / "v_clean"
    vdir.mkdir()
    (vdir / "verifier-result.json").write_text(
        json.dumps({"schema_version": 2, "site_id": "demo", "status": "failed", "gates": {}}),
        encoding="utf-8",
    )
    (vdir / "repair-package.json").write_text(
        json.dumps({"schema_version": 2, "site_id": "demo", "failures": []}),
        encoding="utf-8",
    )
    (vdir / "preflight-diff.json").write_text(
        json.dumps(
            {
                "routes": [
                    {"route": "/", "source_route": "/", "stem": "home", "visual": {"ssim": 0.91}},
                    {"route": "/near-me/grocery", "source_route": "/near-me/grocery", "stem": "near_me_grocery", "visual": {"ssim": 0.30}},
                    {"route": "/script/1RUxLln5", "source_route": "/script/1RUxLln5", "stem": "script_1ruxlln5", "visual": {"ssim": 0.22}},
                    # Non-official scrolled browser-worker stem (not in authorized-browser-export/routes)
                    {"route": "/symbols/SPX/", "source_route": "/symbols/SPX/", "stem": "symbols-SPX-News", "visual": {"ssim": 0.31}},
                ]
            }
        ),
        encoding="utf-8",
    )
    summary = vva.validate_and_normalize(vdir, workspace_evidence_dir=ev, frozen_source_evidence=True, write_files=True)
    assert abs(summary["core_p0_mean_ssim"] - 0.91) < 0.001
    assert summary["hard_kernel_blockers"] == []
