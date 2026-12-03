"""Tests for codified visual-fidelity pipeline upgrades:
1. BrowserWorker automatic inline <svg> extraction & <use href="#sym"> expansion (*.svgs.json)
2. preflight_browser visual_hygiene checks (severe upscaled blur, synthetic <svg><text> logos, emoji icons, media <select>)
3. preflight_visual_diff subpage_coverage (uncaptured nav families -> evidence_gap) & inline SVG reuse audit
4. Real sites/bilibili passes the new strict visual_hygiene gate cleanly.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
from pathlib import Path
import threading

from PIL import Image

from webanything.browser_worker import BrowserWorker

ROOT = Path(__file__).resolve().parents[1]


def _load_mod(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pb = _load_mod("preflight_browser_vf", "tools/coupled-pipeline/preflight_browser.py")
pvd = _load_mod("preflight_vd_vf", "tools/coupled-pipeline/preflight_visual_diff.py")


def _png_bytes(w: int, h: int, color: tuple[int, int, int] = (40, 120, 210)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def test_browser_worker_capture_extracts_deduped_inline_svgs_and_inlines_symbols(tmp_path: Path) -> None:
    html = b"""<!doctype html><html><head><title>SVG Test</title></head><body>
    <svg style="display:none"><symbol id="sym-bell" viewBox="0 0 24 24"><path d="M12 2a7 7 0 0 0-7 7v5l-2 2h18l-2-2V9a7 7 0 0 0-7-7z"/></symbol></svg>
    <header>
      <a href="/" aria-label="BrandLogo"><svg width="64" height="28" viewBox="0 0 64 28"><path d="M4 6h12v16H4V6zm20 0h12v16H24V6z"/></svg></a>
      <button aria-label="Alerts"><svg width="20" height="20"><use href="#sym-bell"></use></svg></button>
    </header>
    <main>
      <article class="card"><svg width="16" height="16" viewBox="0 0 16 16"><path d="M3 2l10 6-10 6V2z"/></svg></article>
      <article class="card"><svg width="16" height="16" viewBox="0 0 16 16"><path d="M3 2l10 6-10 6V2z"/></svg></article>
      <article class="card"><svg width="16" height="16" viewBox="0 0 16 16"><path d="M3 2l10 6-10 6V2z"/></svg></article>
    </main>
    </body></html>"""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    state_file = tmp_path / "state.json"
    state_file.write_text('{"cookies":[],"origins":[]}', encoding="utf-8")
    worker = BrowserWorker(
        source_url=f"http://127.0.0.1:{port}/",
        storage_state=state_file,
        artifact_root=tmp_path / "artifacts",
        headless=True,
    )
    try:
        opened = worker.open_session(kind="source", url=f"http://127.0.0.1:{port}/", width=1280, height=800)
        cap = worker.capture(opened["session_id"], route_id="home", scroll_lazy=False)
        svg_path = Path(cap["svg_bundle_path"])
        assert svg_path.is_file()
        bundle = json.loads(svg_path.read_text(encoding="utf-8"))
        assert bundle["svg_count"] == 3  # BrandLogo + resolved sym-bell + deduped card play
        by_label = {s["label"]: s for s in bundle["svgs"]}
        assert "BrandLogo" in by_label and by_label["BrandLogo"]["zone"] == "header"
        assert "Alerts" in by_label
        assert "M12 2a7 7 0" in by_label["Alerts"]["svg"]  # <use href="#sym-bell"> was inlined!
        card_svg = next(s for s in bundle["svgs"] if s["zone"] == "card")
        assert card_svg["occurrence_count"] == 3
    finally:
        worker.close()
        srv.shutdown()


def test_preflight_browser_detects_visual_hygiene_slop(tmp_path: Path) -> None:
    site = tmp_path / "sloppy_site"
    (site / "static").mkdir(parents=True)
    (site / "static" / "tiny.png").write_bytes(_png_bytes(100, 60))
    (site / "app.py").write_text(
        """from flask import Flask
app = Flask(__name__)
@app.get("/")
def home():
    return '''<!doctype html><html><body style="margin:0">
    <header style="display:flex;gap:16px;padding:12px">
      <a href="/"><svg width="100" height="30" viewBox="0 0 100 30"><text x="5" y="22">FakeBrand</text></svg></a>
      <a href="/hot">🔥 热门</a>
    </header>
    <main>
      <div class="player-shell">
        <img src="/static/tiny.png" style="width:640px;height:360px;display:block">
        <select><option>1080P</option></select>
      </div>
    </main></body></html>'''
@app.get("/hot")
def hot():
    return "<h1>Hot</h1>"
""",
        encoding="utf-8",
    )
    rep = pb.run_browser_preflight(site, probe_mutations=False, extra_viewports=())
    vh = rep["visual_hygiene"]
    assert rep["status"] == "failed"
    assert vh["status"] == "failed"
    assert len(vh["severe_upscaled_images"]) == 1
    assert vh["severe_upscaled_images"][0]["upscale_ratio"] >= 6.0
    assert len(vh["synthetic_svg_text_logos"]) == 1
    assert vh["synthetic_svg_text_logos"][0]["text"] == "FakeBrand"
    assert len(vh["emoji_icon_controls"]) == 1
    assert len(vh["native_selects_in_media"]) == 1
    gates = {rc["gate"] for rc in rep["repair_candidates"]}
    assert "visual_quality" in gates
    assert "visual_fidelity" in gates


def test_preflight_visual_diff_audits_subpage_coverage_and_inline_svg_reuse(tmp_path: Path) -> None:
    site = tmp_path / "cand_site"
    (site / "templates").mkdir(parents=True)
    (site / "static").mkdir(parents=True)
    (site / "templates" / "home.html").write_text(
        """<!doctype html><html><body>
        <header><nav>
          <a href="/">Home</a>
          <a href="/popular">Popular</a>
          <a href="/search">Search</a>
          <a href="/message">Message</a>
        </nav></header>
        <main><h1>Home Content</h1></main>
        </body></html>""",
        encoding="utf-8",
    )
    (site / "app.py").write_text(
        """from flask import Flask, render_template
app = Flask(__name__)
@app.get("/")
def home(): return render_template("home.html")
@app.get("/popular")
def popular(): return "<h1>Popular</h1>"
@app.get("/search")
def search(): return "<h1>Search</h1>"
@app.get("/message")
def message(): return "<h1>Message</h1>"
""",
        encoding="utf-8",
    )

    ev = tmp_path / "evidence"
    routes_dir = ev / "authorized-browser-export" / "routes"
    routes_dir.mkdir(parents=True)
    (routes_dir / "home.json").write_text(
        json.dumps({"source_url": "https://example.com/", "canonical_local_route": "/"}),
        encoding="utf-8",
    )
    (routes_dir / "home.source-visible.png").write_bytes(_png_bytes(1440, 1000, (255, 255, 255)))
    # 5 official inline SVGs captured on source, NONE reused by candidate
    (routes_dir / "home.svgs.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "svg_count": 5,
                "svgs": [
                    {"id": f"svg{i}", "path_prefixes": [f"M{i}0 10L{i}5 25Z"], "svg": f'<svg><path d="M{i}0 10L{i}5 25Z"/></svg>'}
                    for i in range(1, 6)
                ],
            }
        ),
        encoding="utf-8",
    )
    # /message was captured as auth-gated redirect -> must NOT be blamed as uncaptured!
    (routes_dir / "message.json").write_text(
        json.dumps(
            {
                "source_url": "https://passport.example.com/login",
                "canonical_local_route": "/message",
                "auth_redirect_detected": True,
            }
        ),
        encoding="utf-8",
    )
    (routes_dir / "message.source-visible.png").write_bytes(_png_bytes(1440, 1000, (255, 255, 255)))

    out_dir = tmp_path / "diff_out"
    report = pvd.run_visual_diff_preflight(site, ev, out_dir)
    sc = report["subpage_coverage"]
    assert sc["status"] == "warning"
    assert sc["uncaptured_nav_families"] == ["/popular", "/search"]
    assert sc["auth_gated_source_routes"] == ["/message"]
    assert report["asset_utilization"]["inline_svgs"]["status"] == "warning"
    assert report["asset_utilization"]["inline_svgs"]["reused_inline_svgs"] == 0
    rc_by_id = {r["id"]: r for r in report["repair_candidates"]}
    assert rc_by_id["VD-subpage-coverage"]["routing_action"] == "evidence_gap"
    assert rc_by_id["VD-inline-svgs-unused"]["routing_action"] == "local_repair"

    # In JIT task-focused mode, unrelated nav subpage coverage is skipped while inline SVG reuse stays active
    jit_report = pvd.run_visual_diff_preflight(site, ev, tmp_path / "diff_out_jit", jit_mode=True)
    assert jit_report["subpage_coverage"]["status"] == "skipped_jit_mode"
    jit_rc_ids = {r["id"] for r in jit_report["repair_candidates"]}
    assert "VD-subpage-coverage" not in jit_rc_ids
    assert "VD-inline-svgs-unused" in jit_rc_ids


def test_bilibili_site_passes_strict_visual_hygiene_gate() -> None:
    bili_root = ROOT / "sites" / "bilibili"
    if not bili_root.is_dir():
        return
    rep = pb.run_browser_preflight(bili_root, probe_mutations=False, extra_viewports=((1280, 800),))
    assert rep["status"] == "passed", f"Bilibili failed browser preflight: {rep['failures']}"
    vh = rep["visual_hygiene"]
    assert vh["status"] == "passed", f"Bilibili visual hygiene warnings/failures: {vh}"
    assert vh["severe_upscaled_images"] == []
    assert vh["synthetic_svg_text_logos"] == []
    assert vh["emoji_icon_controls"] == []
    assert vh["native_selects_in_media"] == []
