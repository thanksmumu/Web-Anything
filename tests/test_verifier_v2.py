from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

from PIL import Image, ImageDraw
import pytest

from scripts.validate_task_gate import validate as validate_task_gate


REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools" / "coupled-pipeline"


def _load_tool(name: str):
    spec = importlib.util.spec_from_file_location(f"_test_{name}", TOOLS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_stateful_site(root: Path, *, fake_action: bool = False, compact_overflow: bool = False, broken_img: bool = False) -> Path:
    site = root / "demo_site"
    (site / "instance_seed").mkdir(parents=True)
    (site / "instance").mkdir(parents=True)
    (site / "static").mkdir(parents=True)

    # Create a tiny valid PNG asset
    img = Image.new("RGB", (64, 48), (0, 174, 236))
    img.save(site / "static" / "logo.png")

    seed_db = site / "instance_seed" / "seed.db"
    conn = sqlite3.connect(seed_db)
    conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL)")
    conn.execute("INSERT INTO notes(body) VALUES ('Initial real seeded note')")
    conn.execute("INSERT INTO notes(body) VALUES ('Second real seeded note')")
    conn.commit()
    conn.close()
    shutil.copy2(seed_db, site / "instance" / "app.db")

    overflow_css = ".wide { width: 1350px; height: 20px; }" if compact_overflow else ""
    broken_tag = '<img src="/static/does-not-exist.png" alt="broken">' if broken_img else '<img src="/static/logo.png" alt="logo">'

    if fake_action:
        form_handler = """
@app.route('/notes', methods=['POST'])
def add_note():
    return redirect('/?added=1')
"""
        extra_banner = '<p>Checkout is not connected in this preview.</p>'
    else:
        form_handler = """
@app.route('/notes', methods=['POST'])
def add_note():
    body = (request.form.get('body') or '').strip()
    if body:
        conn = sqlite3.connect(RUNTIME_DB)
        conn.execute('INSERT INTO notes(body) VALUES (?)', (body,))
        conn.commit()
        conn.close()
    return redirect('/')
"""
        extra_banner = ""

    app_py = """
from pathlib import Path
import shutil, sqlite3
from flask import Flask, jsonify, redirect, request

ROOT = Path(__file__).resolve().parent
SEED_DB = ROOT / "instance_seed" / "seed.db"
RUNTIME_DB = ROOT / "instance" / "app.db"
app = Flask(__name__, static_folder=str(ROOT / "static"))

@app.route("/")
def home():
    conn = sqlite3.connect(RUNTIME_DB)
    rows = [r[0] for r in conn.execute("SELECT body FROM notes ORDER BY id DESC").fetchall()]
    conn.close()
    items = "".join(f"<li>{r}</li>" for r in rows)
    return (
        '<!doctype html><html><head><title>Demo Notes</title>'
        '<style>body { margin:0; font-family: sans-serif; } __OVERFLOW_CSS__</style></head>'
        '<body><h1>Demo Notes Board</h1>__BROKEN_TAG__<div class="wide"></div>__EXTRA_BANNER__'
        '<a href="/detail/1">Item 1</a>'
        '<form id="note-form" method="post" action="/notes">'
        '<input name="body" type="text" placeholder="Add note">'
        '<button type="submit">Post Note</button></form>'
        + f"<ul>{items}</ul></body></html>"
    )

@app.route("/detail/<int:item_id>")
def detail(item_id: int):
    return f"<!doctype html><html><body><h2>Item {item_id}</h2><a href='/'>Back</a></body></html>"

__FORM_HANDLER__

@app.route("/_reset", methods=["POST", "GET"])
def reset():
    shutil.copy2(SEED_DB, RUNTIME_DB)
    return jsonify({"ok": True})
"""
    app_py = (
        app_py.replace("__OVERFLOW_CSS__", overflow_css)
        .replace("__BROKEN_TAG__", broken_tag)
        .replace("__EXTRA_BANNER__", extra_banner)
        .replace("__FORM_HANDLER__", form_handler)
    )
    (site / "app.py").write_text(app_py, encoding="utf-8")
    return site


def test_preflight_browser_verifies_real_mutation_reload_persistence_and_reset(tmp_path: Path):
    pb = _load_tool("preflight_browser")
    site = _make_stateful_site(tmp_path, fake_action=False)
    report = pb.run_browser_preflight(site, width=1440, height=1000, extra_viewports=((1280, 800),), probe_mutations=True)
    assert report["status"] == "passed"
    assert report["max_overflow_px"] == 0
    assert report["max_responsive_overflow_px"] == 0
    assert report["mutation_probe"]["status"] == "passed"
    assert report["mutation_probe"]["verified_reload_persistence"] is True
    assert report["mutation_probe"]["post_reset_byte_identical"] is True
    assert report["repair_candidates"] == []


def test_preflight_browser_catches_fake_action_and_compact_overflow(tmp_path: Path):
    pb = _load_tool("preflight_browser")
    site = _make_stateful_site(tmp_path, fake_action=True, compact_overflow=True)
    report = pb.run_browser_preflight(site, width=1440, height=1000, extra_viewports=((1280, 800),), probe_mutations=True)
    assert report["status"] == "failed"
    # 1350px fits in 1440px desktop, but overflows 1280px compact viewport!
    assert report["max_overflow_px"] == 0
    assert report["max_responsive_overflow_px"] > 50
    assert report["mutation_probe"]["status"] == "failed"
    assert len(report["mutation_probe"]["fake_mutations"]) >= 1
    gates = {item["gate"] for item in report["repair_candidates"]}
    assert "responsive_overflow" in gates
    assert "stateful_mutation" in gates


def test_preflight_visual_diff_localizes_mismatch_and_audits_assets(tmp_path: Path):
    vd = _load_tool("preflight_visual_diff")

    # 1. Pure-Pillow localization test: identical vs localized red rectangle in footer-right
    src_png = tmp_path / "src.png"
    cand_same = tmp_path / "cand_same.png"
    cand_diff = tmp_path / "cand_diff.png"
    base = Image.new("RGB", (640, 400), (245, 247, 250))
    draw_base = ImageDraw.Draw(base)
    draw_base.rectangle([0, 0, 640, 60], fill=(20, 80, 160))
    base.save(src_png)
    base.save(cand_same)

    diff_im = base.copy()
    ImageDraw.Draw(diff_im).rectangle([490, 310, 635, 395], fill=(220, 30, 30))
    diff_im.save(cand_diff)

    same_res = vd.compare_screenshots(src_png, cand_same)
    assert same_res["ssim"] == 1.0
    assert same_res["top_mismatch_regions"] == []

    annotated = tmp_path / "annotated.png"
    diff_res = vd.compare_screenshots(src_png, cand_diff, annotated_out=annotated)
    assert diff_res["ssim"] < 0.98
    assert diff_res["top_mismatch_regions"][0]["zone"] == "footer-right"
    assert annotated.is_file()

    # 2. Mixed English + CJK Text F1
    f1 = vd.compute_text_f1("Bilibili 首页 推荐 视频 播放量 弹幕", "Bilibili 首页 视频")
    assert 0.5 < f1["f1"] < 0.9
    assert "弹" in f1["top_missing_tokens"] or "幕" in f1["top_missing_tokens"]

    # 3. End-to-end preflight_visual_diff against authorized-browser-export layout
    site = _make_stateful_site(tmp_path)
    ev = tmp_path / "evidence" / "browser-worker" / "authorized-browser-export"
    (ev / "routes").mkdir(parents=True)
    (ev / "assets" / "home").mkdir(parents=True)
    shutil.copy2(site / "static" / "logo.png", ev / "assets" / "home" / "logo.png")
    # Also drop 4 unused official PNGs to test asset utilization warning
    for i in range(4):
        Image.new("RGB", (20, 20), (i * 40, 100, 150)).save(ev / "assets" / "home" / f"unused_{i}.png")
    Image.new("RGB", (640, 400), (30, 30, 30)).save(ev / "routes" / "home.source-visible.png")
    (ev / "routes" / "home.json").write_text(
        json.dumps({"source_url": "https://example.test/", "html": "<h1>Demo Notes Board</h1><p>Alpha Beta Gamma</p>", "visible_action_count": 5}),
        encoding="utf-8",
    )

    out_dir = tmp_path / "vd_out"
    report = vd.run_visual_diff_preflight(site, tmp_path / "evidence", out_dir)
    assert report["routes_compared"] == 1
    assert report["asset_utilization"]["captured_assets"] == 5
    assert report["asset_utilization"]["reused_assets"] == 1
    assert report["asset_utilization"]["status"] == "warning"
    assert (out_dir / "preflight-diff-home.png").is_file()


def test_validate_verifier_artifacts_fallback_antihallucination_and_escalation(tmp_path: Path):
    va = _load_tool("validate_verifier_artifacts")

    # Case 1: Hallucinated pass downgraded + fallback synthesis from preflight-browser.json
    v1 = tmp_path / "v1"
    v1.mkdir()
    (v1 / "verifier-result.json").write_text(json.dumps({"site_id": "demo", "status": "passed", "gates": {}}), encoding="utf-8")
    (v1 / "preflight-browser.json").write_text(
        json.dumps(
            {
                "status": "failed",
                "critical_failures": ["broken_imgs: 2"],
                "repair_candidates": [
                    {
                        "id": "PB-01-broken_images",
                        "gate": "broken_images",
                        "severity": "critical",
                        "routing_action": "local_repair",
                        "route": "/",
                        "expected": "All images load",
                        "observed": "2 broken images",
                        "evidence_paths": ["preflight-browser.json"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    summary1 = va.validate_and_normalize(v1)
    assert summary1["status"] == "valid"
    assert summary1["downgraded_from_passed"] is True
    assert summary1["synthesized_fallback"] is True
    updated_res = json.loads((v1 / "verifier-result.json").read_text(encoding="utf-8"))
    assert updated_res["status"] == "failed"
    rep1 = json.loads((v1 / "repair-package.json").read_text(encoding="utf-8"))
    assert rep1["routing_summary"]["local_repair"] == 1
    assert rep1["failures"][0]["id"] == "PB-01-broken_images"

    # Case 2: Cycle 2 repeats the same unresolved local_repair -> auto-escalates to evidence_gap!
    v2 = tmp_path / "v2"
    v2.mkdir()
    (v2 / "verifier-result.json").write_text(json.dumps({"site_id": "demo", "status": "failed", "gates": {}}), encoding="utf-8")
    (v2 / "repair-package.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "site_id": "demo",
                "failures": [
                    {
                        "id": "PB-01-broken_images",
                        "gate": "broken_images",
                        "route": "/",
                        "observed": "Still 2 broken images",
                    },
                    {
                        "gate": "missing_route",
                        "route": "/discover",
                        "observed": "E0 lacks captured source DOM for /discover",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    summary2 = va.validate_and_normalize(v2, previous_repair_path=v1 / "repair-package.json", escalate_after_cycles=2)
    assert summary2["repair_consumed"]["has_previous_cycle"] is True
    assert "PB-01-broken_images" in summary2["repair_consumed"]["escalated_to_evidence_gap"]
    rep2 = json.loads((v2 / "repair-package.json").read_text(encoding="utf-8"))
    by_id = {f["id"]: f for f in rep2["failures"]}
    assert by_id["PB-01-broken_images"]["routing_action"] == "evidence_gap"
    assert by_id["PB-01-broken_images"]["consecutive_cycles"] == 2
    # Second failure inferred evidence_gap from observed text automatically!
    other = [f for f in rep2["failures"] if f["id"] != "PB-01-broken_images"][0]
    assert other["routing_action"] == "evidence_gap"


def test_task_gate_check_strength_negative_probes(tmp_path: Path):
    request = tmp_path / "task-request.json"
    builder = tmp_path / "builder"
    verifier = tmp_path / "verifier"
    builder.mkdir()
    verifier.mkdir()
    request.write_text(json.dumps({"query_sha256": "xyz"}), encoding="utf-8")
    (builder / "task-contract.json").write_text(
        json.dumps(
            {
                "site_id": "demo",
                "task_query_sha256": "xyz",
                "steps": [
                    {"id": "s1", "source_route": "/", "local_route": "/", "action": "submit", "target": "form", "expected_state": "saved"}
                ],
                "terminal_expected_state": "note persisted",
            }
        ),
        encoding="utf-8",
    )
    (verifier / "verifier-result.json").write_text(
        json.dumps({"site_id": "demo", "status": "passed", "gates": {"task_workflow": {"status": "passed"}}}),
        encoding="utf-8",
    )
    (verifier / "proof.json").write_text("{}", encoding="utf-8")
    base_cov = {
        "site_id": "demo",
        "task_query_sha256": "xyz",
        "status": "passed",
        "steps": [{"id": "s1", "status": "passed", "action": "submit", "assertion": "saved", "evidence_paths": ["proof.json"]}],
        "terminal_assertion": {"status": "passed", "expected": "saved", "observed": "saved", "evidence_paths": ["proof.json"]},
    }
    (verifier / "task-coverage.json").write_text(json.dumps(base_cov), encoding="utf-8")

    # Backward compatible when require_check_strength=False
    assert validate_task_gate(request, builder, verifier, require_check_strength=False) == []
    # Fails when require_check_strength=True and missing
    assert any("check_strength" in msg for msg in validate_task_gate(request, builder, verifier, require_check_strength=True))

    # Fails if a negative probe wrongly returned observed_pass=True
    bad_cov = dict(base_cov)
    bad_cov["check_strength"] = {
        "initial_seed_rejected": True,
        "partial_or_wrong_state_rejected": True,
        "negative_probes": [
            {"kind": "initial_seed", "expected_pass": False, "observed_pass": True, "evidence_paths": ["proof.json"]},
            {"kind": "partial_or_wrong", "expected_pass": False, "observed_pass": False, "evidence_paths": ["proof.json"]},
        ],
    }
    (verifier / "task-coverage.json").write_text(json.dumps(bad_cov), encoding="utf-8")
    assert any("did not reject negative state" in msg for msg in validate_task_gate(request, builder, verifier, require_check_strength=False))

    # Passes when both negative probes cleanly reject with persisted evidence
    good_cov = dict(base_cov)
    good_cov["check_strength"] = {
        "initial_seed_rejected": True,
        "partial_or_wrong_state_rejected": True,
        "negative_probes": [
            {"kind": "initial_seed", "expected_pass": False, "observed_pass": False, "evidence_paths": ["proof.json"]},
            {"kind": "partial_or_wrong", "expected_pass": False, "observed_pass": False, "evidence_paths": ["proof.json"]},
        ],
    }
    (verifier / "task-coverage.json").write_text(json.dumps(good_cov), encoding="utf-8")
    assert validate_task_gate(request, builder, verifier, require_check_strength=True) == []


def test_run_independent_verifier_short_circuits_on_critical_browser_failure(tmp_path: Path):
    node_bin = shutil.which("node") or "/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node"
    if not Path(node_bin).is_file():
        pytest.skip("node executable unavailable")

    workspace = tmp_path / "workspace"
    site = _make_stateful_site(workspace / "sites", broken_img=True)
    # Rename site dir to site_id "demo"
    target_site = workspace / "sites" / "demo"
    site.rename(target_site)
    # Fix preflight_reset by making sure /static/does-not-exist.png isn't caught by preflight_reset first?
    # Better: trigger an uncaught JS runtime error (invisible to Flask test_client, caught ONLY by Chromium preflight_browser!)
    app_file = target_site / "app.py"
    txt = app_file.read_text(encoding="utf-8").replace(
        '<img src="/static/does-not-exist.png" alt="broken">',
        '<img src="/static/logo.png" alt="logo"><script>throw new Error("WA_TEST_RUNTIME_CRASH");</script>',
    )
    app_file.write_text(txt, encoding="utf-8")

    builder_out = tmp_path / "builder_out"
    builder_out.mkdir()
    (builder_out / "build-result.json").write_text(json.dumps({"site_id": "demo", "status": "passed"}), encoding="utf-8")
    storage_state = tmp_path / "state.json"
    storage_state.write_text("{}", encoding="utf-8")
    ver_out = tmp_path / "verifier_out"

    env = dict(os.environ)
    env["WEBANYTHING_PYTHON"] = sys.executable
    env["WEBANYTHING_RESPONSES_API_KEY"] = "dummy-never-called"
    env["WEBANYTHING_RESPONSES_BASE_URL"] = "http://127.0.0.1:9"
    env["WEBANYTHING_PREFLIGHT_BROWSER_STRICT"] = "1"

    proc = subprocess.run(
        [
            node_bin,
            str(TOOLS_DIR / "run_independent_verifier.mjs"),
            "--workspace", str(workspace),
            "--output", str(ver_out),
            "--builder-output", str(builder_out),
            "--source-url", "https://example.test/",
            "--site-id", "demo",
            "--storage-state", str(storage_state),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 2, f"stderr={proc.stderr}\nstdout={proc.stdout}"
    sdk_run = json.loads((ver_out / "sdk-run.json").read_text(encoding="utf-8"))
    assert sdk_run["turn_status"] == "preflight_failed"
    assert sdk_run["short_circuited_by"] == "preflight_browser"
    repair = json.loads((ver_out / "repair-package.json").read_text(encoding="utf-8"))
    assert repair["schema_version"] == 2
    assert any(f["gate"] == "js_runtime" and f["routing_action"] == "local_repair" for f in repair["failures"])


def test_meta_copy_leak_whitelist_subtraction_and_hallucinated_ui_detection(tmp_path: Path):
    pb = _load_tool("preflight_browser")
    vd = _load_tool("preflight_visual_diff")

    # Site with invented keyframe strip (25 extra buttons) + Chinese/English meta copy in DOM & placeholder
    site = _make_stateful_site(tmp_path)
    app_file = site / "app.py"
    extra_strip = (
        '<div>视频关键帧胶片条 · 零大体积 MP4 · 离线可播放</div>'
        '<textarea placeholder="发评论（写入本地 SQLite 刷新不丢）"></textarea>'
        + "".join(f'<button type="button">帧{i}</button>' for i in range(25))
    )
    app_file.write_text(
        app_file.read_text(encoding="utf-8").replace("<div class=\"wide\"></div>", extra_strip),
        encoding="utf-8",
    )

    # 1. Without source evidence: flags BOTH 胶片条/零大体积/离线可播放 AND 写入本地 SQLite (from placeholder!)
    r_no_ev = pb.run_browser_preflight(site, probe_mutations=False, extra_viewports=())
    assert r_no_ev["status"] == "failed"
    leaked_all = {t for item in r_no_ev["meta_copy_leaks"] for t in item["matches"]}
    assert any("胶片条" in t for t in leaked_all)
    assert any("SQLite" in t for t in leaked_all)
    assert any(c["gate"] == "meta_copy_leak" and c["routing_action"] == "local_repair" for c in r_no_ev["repair_candidates"])

    # 2. With source evidence that legitimately talks about "写入本地 SQLite" (e.g. a tutorial video):
    # whitelist subtraction exempts "写入本地 SQLite" while STILL catching non-source "视频关键帧胶片条" + control bloat!
    ev = tmp_path / "evidence" / "browser-worker" / "authorized-browser-export"
    (ev / "routes").mkdir(parents=True)
    Image.new("RGB", (640, 400), (240, 240, 240)).save(ev / "routes" / "home.source-visible.png")
    (ev / "routes" / "home.json").write_text(
        json.dumps(
            {
                "source_url": "https://example.test/",
                "html": "<h1>Demo Notes Board</h1><p>教程：如何写入本地 SQLite 数据库</p>",
                "visible_action_count": 5,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    r_with_ev = pb.run_browser_preflight(site, probe_mutations=False, extra_viewports=(), evidence_dir=tmp_path / "evidence")
    leaked_sub = {t.lower() for item in r_with_ev["meta_copy_leaks"] for t in item["matches"]}
    assert not any("sqlite" in t for t in leaked_sub)
    assert any("胶片条" in t for t in leaked_sub)

    # 3. preflight_visual_diff catches BOTH source-subtracted meta_copy_leak AND control bloat (hallucinated_ui) + extra tokens!
    vd_res = vd.run_visual_diff_preflight(site, tmp_path / "evidence", tmp_path / "vd_out")
    route_entry = vd_res["routes"][0]
    assert route_entry["control_bloat_detected"] is True
    assert any("胶片条" in t for t in route_entry["meta_copy_leaks"])
    assert not any("sqlite" in t.lower() for t in route_entry["meta_copy_leaks"])
    assert len(route_entry["text_f1"]["top_extra_candidate_tokens"]) > 0
    vd_gates = {c["gate"] for c in vd_res["repair_candidates"]}
    assert "meta_copy_leak" in vd_gates
    assert "hallucinated_ui" in vd_gates

