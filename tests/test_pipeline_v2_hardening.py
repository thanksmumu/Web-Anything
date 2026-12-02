"""End-to-end verification tests for WebAnything Pipeline v2 hardening."""

from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import sqlite3
import threading

import pytest

from webanything.browser_worker import BrowserWorker


ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT_SPEC = importlib.util.spec_from_file_location(
    "preflight_v2", ROOT / "tools/coupled-pipeline/preflight_reset.py"
)
preflight = importlib.util.module_from_spec(PREFLIGHT_SPEC)
PREFLIGHT_SPEC.loader.exec_module(preflight)

# Valid 1x1 PNG bytes
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def _write_site(root: Path, app_code: str, *, seed_sql: list[str] | None = None, static_files: dict[str, bytes] | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    if seed_sql is not None:
        seed = root / "seed.db"
        con = sqlite3.connect(seed)
        for stmt in seed_sql:
            con.execute(stmt)
        con.commit()
        con.close()
        (root / "runtime.db").write_bytes(seed.read_bytes())
    if static_files:
        for rel, content in static_files.items():
            target = root / "static" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    (root / "app.py").write_text(app_code, encoding="utf-8")
    return root


def test_preflight_blocks_hardcoded_tmp_paths(tmp_path: Path) -> None:
    site = _write_site(
        tmp_path / "ghost_like",
        """from flask import Flask, jsonify
from pathlib import Path
import shutil
app = Flask(__name__)
EXPORT = Path('/tmp/wa/run/workspace/evidence/export')
BASE = Path(__file__).parent
@app.get('/')
def home(): return '<h1>ghost</h1>'
@app.post('/_reset')
def reset():
    shutil.copyfile(BASE / 'seed.db', BASE / 'runtime.db')
    return jsonify(ok=True)
""",
        seed_sql=["CREATE TABLE posts (id INTEGER PRIMARY KEY, title TEXT)", "INSERT INTO posts VALUES (1, 'hello')"],
    )
    with pytest.raises(ValueError, match="Hardcoded host/sandbox absolute path"):
        preflight.reset_candidate(site)


def test_preflight_blocks_dummy_state_table(tmp_path: Path) -> None:
    site = _write_site(
        tmp_path / "mastodon_like",
        """from flask import Flask, jsonify
from pathlib import Path
import shutil
app = Flask(__name__)
BASE = Path(__file__).parent
@app.get('/')
def home(): return '<h1>Hardcoded Catalog</h1><ul><li>Item A</li></ul>'
@app.post('/_reset')
def reset():
    shutil.copyfile(BASE / 'seed.db', BASE / 'runtime.db')
    return jsonify(ok=True)
""",
        seed_sql=["CREATE TABLE state (key TEXT PRIMARY KEY, value TEXT)", "INSERT INTO state VALUES ('version', '1')"],
    )
    report = preflight.reset_candidate(site)
    assert report["status"] == "failed"
    assert report["db_grounding"]["is_dummy_db"] is True
    assert report["db_grounding"]["sentinel_reflected"] is False


def test_preflight_blocks_noop_reset_after_real_mutation(tmp_path: Path) -> None:
    site = _write_site(
        tmp_path / "noop_reset",
        """from flask import Flask, jsonify
from pathlib import Path
import sqlite3
app = Flask(__name__)
BASE = Path(__file__).parent
@app.get('/')
def home():
    con = sqlite3.connect(BASE / 'runtime.db')
    row = con.execute('SELECT title FROM items LIMIT 1').fetchone()[0]
    con.close()
    return f'<h1>{row}</h1>'
@app.post('/_reset')
def reset():
    return jsonify(ok=True)
""",
        seed_sql=["CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT)", "INSERT INTO items VALUES (1, 'Widget')"],
    )
    with pytest.raises(ValueError, match="Reset after live DB mutation"):
        preflight.reset_candidate(site)


def test_preflight_blocks_external_resource_and_broken_local_asset(tmp_path: Path) -> None:
    site = _write_site(
        tmp_path / "broken_assets",
        """from flask import Flask, jsonify
from pathlib import Path
import shutil, sqlite3
app = Flask(__name__)
BASE = Path(__file__).parent
@app.get('/')
def home():
    con = sqlite3.connect(BASE / 'runtime.db')
    row = con.execute('SELECT title FROM items LIMIT 1').fetchone()[0]
    con.close()
    return f'<h1>{row}</h1><img src="https://cdn.example.com/leak.png"><img src="/static/missing.png">'
@app.post('/_reset')
def reset():
    shutil.copyfile(BASE / 'seed.db', BASE / 'runtime.db')
    return jsonify(ok=True)
""",
        seed_sql=["CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT)", "INSERT INTO items VALUES (1, 'Widget')"],
    )
    report = preflight.reset_candidate(site)
    assert report["status"] == "failed"
    ra = report["route_and_asset_audit"]
    assert len(ra["external_resource_leaks"]) == 1
    assert len(ra["broken_local_assets"]) == 1


def test_preflight_passes_db_grounded_site_with_active_reset(tmp_path: Path) -> None:
    site = _write_site(
        tmp_path / "good_site",
        """from flask import Flask, jsonify
from pathlib import Path
import shutil, sqlite3
app = Flask(__name__)
BASE = Path(__file__).parent
@app.get('/')
def home():
    con = sqlite3.connect(BASE / 'runtime.db')
    rows = con.execute('SELECT title FROM items ORDER BY id').fetchall()
    con.close()
    body = ''.join(f'<li>{r[0]}</li>' for r in rows)
    return f'<img src="/static/logo.png"><ul>{body}</ul>'
@app.post('/_reset')
def reset():
    shutil.copyfile(BASE / 'seed.db', BASE / 'runtime.db')
    return jsonify(ok=True)
""",
        seed_sql=[
            "CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT)",
            "INSERT INTO items VALUES (1, 'Bilibili Pilot Video')",
            "INSERT INTO items VALUES (2, 'Second Video')",
        ],
        static_files={"logo.png": TINY_PNG},
    )
    report = preflight.reset_candidate(site)
    assert report["status"] == "passed"
    assert report["active_mutation_reset_verified"] is True
    assert report["db_grounding"]["sentinel_reflected"] is True
    assert report["db_grounding"]["reflected_route"] == "/"
    assert report["route_and_asset_audit"]["local_assets_checked"] == 1
    assert report["route_and_asset_audit"]["broken_local_assets"] == []


def test_browser_worker_caches_referer_gated_assets_lazy_images_and_sanitized_xhr(tmp_path: Path) -> None:
    """Real Playwright test verifying in-flight asset caching, lazy scroll, and XHR JSON capture."""
    referer_hits = {"ok": 0, "denied": 0}

    class FixtureHandler(BaseHTTPRequestHandler):
        def log_message(self, _fmt: str, *_args: object) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/":
                html = """<!doctype html><html><head><meta charset="utf-8"><title>Mock Bili</title>
<link rel="stylesheet" href="/style.css">
</head><body>
<h1>Featured Feed</h1>
<img id="hero" src="/img/referer-protected.png" width="80" height="80">
<div id="feed">loading...</div>
<div style="height:2200px"></div>
<img id="lazy" loading="lazy" src="/img/lazy-cover.png" width="80" height="80">
<button id="bottom-btn">Load More</button>
<script>
fetch('/api/feed.json').then(r => r.json()).then(d => {
  document.getElementById('feed').textContent = d.items.map(x => x.title).join(', ');
});
</script>
</body></html>""".encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html)
            elif self.path == "/style.css":
                css = b"body { background-image: url('/img/css-bg.png'); margin: 0; }\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/css")
                self.end_headers()
                self.wfile.write(css)
            elif self.path == "/img/referer-protected.png":
                # Simulate strict CDN Referer anti-hotlink check (like hdslb.com)
                ref = self.headers.get("Referer", "")
                if not ref:
                    referer_hits["denied"] += 1
                    self.send_response(403)
                    self.end_headers()
                    return
                referer_hits["ok"] += 1
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(TINY_PNG)
            elif self.path in {"/img/lazy-cover.png", "/img/css-bg.png"}:
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(TINY_PNG)
            elif self.path == "/api/feed.json":
                payload = json.dumps(
                    {
                        "code": 0,
                        "access_token": "should-be-redacted-123",
                        "user_email": "alice@example.com",
                        "bio": "contact bob@example.org for collab",
                        "items": [
                            {"bvid": "BV1xx", "title": "Real Structured Video 1", "views": 12345},
                            {"bvid": "BV1yy", "title": "Real Structured Video 2", "views": 67890},
                        ],
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)
            else:
                self.send_response(404)
                self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    storage = tmp_path / "state.json"
    storage.write_text('{"cookies":[],"origins":[]}\n', encoding="utf-8")
    worker = BrowserWorker(
        source_url=f"http://127.0.0.1:{port}/",
        storage_state=storage,
        artifact_root=tmp_path / "artifacts",
        headless=True,
    )
    try:
        opened = worker.open_session(kind="source", url=f"http://127.0.0.1:{port}/", width=1280, height=800)
        sid = opened["session_id"]

        # Verify viewport-only vs include_offscreen snapshot
        snap_vp = worker.snapshot(sid, include_offscreen=False)
        snap_all = worker.snapshot(sid, include_offscreen=True)
        assert not any("Load More" in a["label"] for a in snap_vp["actions"])
        assert any("Load More" in a["label"] for a in snap_all["actions"])

        # Capture with lazy scroll enabled
        cap = worker.capture(sid, route_id="home", scroll_lazy=True)
        assert cap["asset_cache_hits"] >= 4  # css + referer-protected + css-bg + lazy-cover!
        assert cap["asset_fallback_fetches"] == 0  # loopback rejected by _public_asset_url -> proves 100% browser cache!
        assert cap["xhr_count"] == 1
        assert referer_hits["ok"] >= 1 and referer_hits["denied"] == 0

        assets_doc = json.loads(Path(cap["asset_bundle_path"]).read_text(encoding="utf-8"))
        asset_urls = {a["url"] for a in assets_doc["assets"]}
        assert f"http://127.0.0.1:{port}/img/referer-protected.png" in asset_urls
        assert f"http://127.0.0.1:{port}/img/lazy-cover.png" in asset_urls
        assert f"http://127.0.0.1:{port}/img/css-bg.png" in asset_urls
        assert f"http://127.0.0.1:{port}/style.css" in asset_urls

        xhr_doc = json.loads(Path(cap["xhr_bundle_path"]).read_text(encoding="utf-8"))
        assert len(xhr_doc["responses"]) == 1
        data = xhr_doc["responses"][0]["data"]
        assert data["access_token"] == "<redacted>"
        assert data["user_email"] == "<redacted>"
        assert data["bio"] == "contact <redacted-email> for collab"
        assert len(data["items"]) == 2
        assert data["items"][0]["title"] == "Real Structured Video 1"

        summary_doc = json.loads(Path(cap["xhr_summary_path"]).read_text(encoding="utf-8"))
        assert summary_doc["entity_collection_count"] == 1
        col0 = summary_doc["collections"][0]
        assert col0["json_path"] == "items"
        assert col0["item_count"] == 2
        assert col0["schema"]["bvid"] == "str"
        assert col0["schema"]["views"] == "int"
    finally:
        worker.close()
        server.shutdown()
        server.server_close()


def test_scaffold_from_xhr_passes_both_reset_and_chromium_preflight(tmp_path: Path) -> None:
    """Captured XHR JSON -> scaffold_site.py -> passes preflight_reset + preflight_browser."""
    scaffold_spec = importlib.util.spec_from_file_location("scaffold_site", ROOT / "scripts/scaffold_site.py")
    scaffold_mod = importlib.util.module_from_spec(scaffold_spec)
    scaffold_spec.loader.exec_module(scaffold_mod)

    browser_pf_spec = importlib.util.spec_from_file_location(
        "preflight_browser", ROOT / "tools/coupled-pipeline/preflight_browser.py"
    )
    browser_pf = importlib.util.module_from_spec(browser_pf_spec)
    browser_pf_spec.loader.exec_module(browser_pf)

    xhr_bundle = tmp_path / "home.xhr.json"
    xhr_bundle.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "responses": [
                    {
                        "url": "https://api.example.com/videos",
                        "data": {
                            "code": 0,
                            "videos": [
                                {"bvid": "BV100", "title": "Intro to Agents", "owner": {"name": "Alice"}},
                                {"bvid": "BV200", "title": "World Gym RL", "owner": {"name": "Bob"}},
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    site_dir = tmp_path / "scaffolded_bili"
    created = scaffold_mod.scaffold_site(site_dir, site_id="bili_pilot", xhr_bundle=xhr_bundle)
    assert created["primary_table"] == "videos"
    assert created["seeded_tables"] == {"videos": 2}

    pf_reset = preflight.reset_candidate(site_dir)
    assert pf_reset["status"] == "passed"
    assert pf_reset["active_mutation_reset_verified"] is True
    assert pf_reset["db_grounding"]["sentinel_reflected"] is True

    pf_browser = browser_pf.run_browser_preflight(site_dir)
    assert pf_browser["status"] == "passed", pf_browser
    assert pf_browser["total_broken_imgs"] == 0
    assert pf_browser["max_overflow_px"] == 0
    assert pf_browser["external_requests_blocked"] == []
    assert pf_browser["console_errors"] == []
    assert pf_browser["page_errors"] == []


def test_preflight_browser_catches_js_error_broken_img_overflow_and_dynamic_fetch(tmp_path: Path) -> None:
    browser_pf_spec = importlib.util.spec_from_file_location(
        "preflight_browser2", ROOT / "tools/coupled-pipeline/preflight_browser.py"
    )
    browser_pf = importlib.util.module_from_spec(browser_pf_spec)
    browser_pf_spec.loader.exec_module(browser_pf)

    bad_site = _write_site(
        tmp_path / "bad_runtime",
        """from flask import Flask, jsonify
from pathlib import Path
import shutil
app = Flask(__name__)
BASE = Path(__file__).parent
@app.get('/')
def home():
    return '''<!doctype html><html><body>
      <div style="width:2600px">Wide Overflow</div>
      <img src="/static/corrupt.png">
      <script>
        fetch('https://tracker.example.net/ping').catch(() => {});
        console.error('synthetic console failure');
        setTimeout(() => { throw new Error('uncaught boom'); }, 10);
      </script>
    </body></html>'''
@app.post('/_reset')
def reset():
    shutil.copyfile(BASE / 'seed.db', BASE / 'runtime.db')
    return jsonify(ok=True)
""",
        seed_sql=["CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT)", "INSERT INTO items VALUES (1, 'A')"],
        static_files={"corrupt.png": b"not-a-valid-png"},
    )
    report = browser_pf.run_browser_preflight(bad_site)
    assert report["status"] == "failed"
    assert report["total_broken_imgs"] == 1
    assert report["max_overflow_px"] > 500
    assert len(report["external_requests_blocked"]) >= 1
    assert len(report["console_errors"]) >= 1
    assert len(report["page_errors"]) >= 1

