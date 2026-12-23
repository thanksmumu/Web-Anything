"""Unit tests for DSW World-Readiness standard docs, multi-resident scaffold, and preflight_dsw_readiness.py."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
PIPELINE_DIR = ROOT / "tools" / "coupled-pipeline"


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_dsw_standard_docs_present_and_schema_valid() -> None:
    dsw_dir = ROOT / "docs" / "dsw-standards"
    for fn in (
        "REFERENCE_DEMO_STANDARD.md",
        "app_bundle.schema.json",
        "WORLD_ENGINE_SPEC.md",
        "SHARED_DATA_AND_WORLD_STATE.md",
        "WEBANYTHING_DSW_CONTRACT.md",
    ):
        p = dsw_dir / fn
        assert p.is_file() and p.stat().st_size > 200, f"missing or empty doc: {p}"
    schema = json.loads((dsw_dir / "app_bundle.schema.json").read_text(encoding="utf-8"))
    assert "bundle_id" in schema["required"]
    assert "world_sdk_hooks" in schema["required"]


def test_scaffold_site_passes_strict_dsw_readiness_and_reset(tmp_path: Path) -> None:
    sc = _load("scaffold_site_dsw", "scripts/scaffold_site.py")
    dsw_gate = _load("preflight_dsw_readiness", "tools/coupled-pipeline/preflight_dsw_readiness.py")
    reset_gate = _load("preflight_reset_mod", "tools/coupled-pipeline/preflight_reset.py")

    site_dir = tmp_path / "demo_coffee"
    created = sc.scaffold_site(site_dir, site_id="demo_coffee")
    assert Path(created["dsw_manifest"]).is_file()

    # Strict DSW readiness gate must pass with 0 P0 blockers and 0 advisory warnings!
    rep = dsw_gate.run_dsw_readiness_preflight(site_dir, strict=True)
    assert rep["status"] == "passed", f"Expected strict pass, got: {json.dumps(rep, ensure_ascii=False, indent=2)}"
    assert rep["summary"]["p0_blocker_count"] == 0
    assert rep["summary"]["advisory_warning_count"] == 0
    assert rep["summary"]["reads_dsw_resident_header"] is True
    assert rep["summary"]["honors_dsw_instance_env"] is True
    assert rep["summary"]["manifest_status"] == "passed"
    assert rep["summary"]["readonly_get_ok"] is True
    assert rep["checks"]["live_http_probe"]["api_me_distinguishes_residents"] is True
    assert rep["checks"]["live_http_probe"]["pref_isolation"]["passed"] is True
    assert rep["checks"]["live_http_probe"]["pref_isolation"]["cleared_after_reset"] is True

    # Standard preflight_reset.py must also still pass cleanly
    reset_out = tmp_path / "preflight-reset.json"
    proc = subprocess.run(
        [sys.executable, "-B", str(PIPELINE_DIR / "preflight_reset.py"), str(site_dir), str(reset_out)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"preflight_reset failed: {proc.stdout}\n{proc.stderr}"


def test_preflight_dsw_readiness_catches_common_antipatterns(tmp_path: Path) -> None:
    dsw_gate = _load("preflight_dsw_readiness_neg", "tools/coupled-pipeline/preflight_dsw_readiness.py")

    bad_site = tmp_path / "bad_app"
    (bad_site / "instance_seed").mkdir(parents=True)
    (bad_site / "templates").mkdir(parents=True)
    (bad_site / "static").mkdir(parents=True)

    # Seed DB containing a forbidden BLOB column
    import sqlite3
    con = sqlite3.connect(bad_site / "instance_seed" / "seed.db")
    con.execute("CREATE TABLE bad_files (id INTEGER PRIMARY KEY, raw_data BLOB)")
    con.commit()
    con.close()

    # Invalid dsw_manifest.json (bad bundle_id + unknown sdk hook)
    (bad_site / "dsw_manifest.json").write_text(
        json.dumps({
            "bundle_id": "BAD ID!",
            "name": "Bad App",
            "version": "1.0.0",
            "domain": "demo",
            "surfaces": ["vr"],
            "world_sdk_hooks": ["magic_hook"],
            "schema_file": "schema.py",
            "api_contract_file": "app.py",
        }),
        encoding="utf-8",
    )

    # App with forced login wall redirect, module global user, and uuid4()
    (bad_site / "app.py").write_text(
        "import uuid\n"
        "from flask import Flask, redirect, session\n"
        "CURRENT_USER = {'name': 'alice'}\n"
        "app = Flask(__name__)\n"
        "app.secret_key = 'x'\n"
        "@app.route('/')\n"
        "def home():\n"
        "    return redirect('/login')\n"
        "@app.route('/login')\n"
        "def login():\n"
        "    session['user'] = str(uuid.uuid4())\n"
        "    return '<form><input type=\"password\"></form>'\n",
        encoding="utf-8",
    )
    (bad_site / "static" / "app.css").write_text("body { user-select: none; }\n", encoding="utf-8")
    (bad_site / "static" / "app.js").write_text(
        "localStorage.setItem('auth_token', '123');\n"
        "setInterval(() => { fetch('/api/ping', { method: 'POST' }); }, 1000);\n",
        encoding="utf-8",
    )
    (bad_site / "templates" / "home.html").write_text(
        "<div>Powered by WorldVFS</div><button><svg><path d='M0 0'/></svg></button>\n",
        encoding="utf-8",
    )

    rep = dsw_gate.run_dsw_readiness_preflight(bad_site, strict=True)
    assert rep["status"] == "failed"
    ids = {rc["id"] for rc in rep["repair_candidates"]}
    for expected_id in (
        "DSW-02-login-wall",
        "DSW-06-no-resident-header",
        "DSW-07-no-instance-env",
        "DSW-08-manifest-invalid",
        "DSW-09-blob-column",
        "DSW-10-nondeterministic-uuid4",
        "DSW-11-global-user-state",
        "DSW-12-client-storage-bleed",
        "DSW-14-timer-backend-write",
        "DSW-15-user-select-none",
        "DSW-16-engine-jargon",
        "DSW-17-unlabeled-icon-buttons",
    ):
        assert expected_id in ids, f"Expected gate finding {expected_id}, got: {sorted(ids)}"


def test_builder_prompt_includes_dsw_standards_contract(tmp_path: Path) -> None:
    req = tmp_path / "req.md"
    req.write_text("# Build sample site\n", encoding="utf-8")
    mob = tmp_path / "mob"
    mob.mkdir()
    # Find node binary on PATH or Codex runtime fallback
    import shutil
    node_bin = shutil.which("node") or "/Users/xietianci/Library/Application Support/Codex/artifact-sessions/runtime-generations/generation-T2IK0B/runtime/bin/node"
    if not Path(node_bin).is_file():
        return
    proc = subprocess.run(
        [
            node_bin,
            str(PIPELINE_DIR / "run_coupled_builder.mjs"),
            "--workspace", str(ROOT),
            "--output", str(tmp_path / "out"),
            "--requirements", str(req),
            "--site-id", "sample_app",
            "--surface-mode", "mobile-only",
            "--mobile-capture-dir", str(mob),
            "--print-prompt",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "DSW WORLD-READY, DEFAULT LOGGED-IN & MULTI-RESIDENT ISOLATION CONTRACT" in proc.stdout
    assert "X-DSW-Resident" in proc.stdout
    assert "dsw_manifest.json" in proc.stdout
    assert "preflight_dsw_readiness.py" in proc.stdout
