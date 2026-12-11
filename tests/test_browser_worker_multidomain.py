"""Unit & browser tests for multi-subdomain routing, target=_blank tabs, and auth-redirect detection."""

from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading

import pytest

from webanything.browser_worker import (
    BrowserWorker,
    _same_site,
    canonical_local_route,
    is_auth_redirect,
    subdomain_info,
)

ROOT = Path(__file__).resolve().parents[1]
VD_SPEC = importlib.util.spec_from_file_location(
    "preflight_vd_md", ROOT / "tools/coupled-pipeline/preflight_visual_diff.py"
)
preflight_vd = importlib.util.module_from_spec(VD_SPEC)
VD_SPEC.loader.exec_module(preflight_vd)

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def test_canonical_local_route_multi_subdomain_mapping() -> None:
    seed = "https://www.bilibili.com/"
    assert canonical_local_route("https://www.bilibili.com/", seed_url=seed) == "/"
    assert canonical_local_route("https://www.bilibili.com/v/popular/all", seed_url=seed) == "/v/popular/all"
    assert canonical_local_route("https://search.bilibili.com/all?keyword=libai", seed_url=seed) == "/search?keyword=libai"
    assert canonical_local_route("https://space.bilibili.com/532741557", seed_url=seed) == "/space/532741557"
    assert canonical_local_route("https://space.bilibili.com/532741557/favlist", seed_url=seed) == "/space/532741557/favlist"
    assert canonical_local_route("https://t.bilibili.com/", seed_url=seed) == "/t"
    assert canonical_local_route("https://message.bilibili.com/#/whisper", seed_url=seed) == "/message"
    assert canonical_local_route("https://member.bilibili.com/platform/home", seed_url=seed) == "/member/platform/home"
    # Strips sensitive query params like token
    assert canonical_local_route("https://search.bilibili.com/all?keyword=test&access_token=secret", seed_url=seed) == "/search?keyword=test"

    info = subdomain_info("https://space.bilibili.com/532741557", seed_url=seed)
    assert info["is_subdomain"] is True
    assert info["subdomain_label"] == "space"


def test_extra_allowed_hosts_and_auth_redirect_detection() -> None:
    assert _same_site("https://www.bilibili.com/", "https://search.bilibili.com/all") is True
    assert _same_site("https://www.taobao.com/", "https://detail.tmall.com/item.htm") is False
    assert _same_site(
        "https://www.taobao.com/",
        "https://detail.tmall.com/item.htm",
        extra_allowed_hosts=("*.tmall.com",),
    ) is True

    assert is_auth_redirect(
        "https://passport.bilibili.com/login?gourl=https://message.bilibili.com/",
        requested_url="https://message.bilibili.com/",
    ) is True
    assert is_auth_redirect(
        "https://passport.bilibili.com/login",
        requested_url="https://passport.bilibili.com/login",
    ) is False
    assert is_auth_redirect(
        "https://www.bilibili.com/v/popular/all",
        requested_url="https://www.bilibili.com/v/popular/all",
    ) is False


def test_visual_diff_discovery_uses_canonical_route_and_skips_auth_redirects(tmp_path: Path) -> None:
    routes_dir = tmp_path / "authorized-browser-export" / "routes"
    routes_dir.mkdir(parents=True)

    # Valid subdomain capture
    (routes_dir / "search.json").write_text(
        json.dumps(
            {
                "source_url": "https://search.bilibili.com/all?keyword=libai",
                "canonical_local_route": "/search?keyword=libai",
                "auth_redirect_detected": False,
            }
        ),
        encoding="utf-8",
    )
    (routes_dir / "search.source-visible.png").write_bytes(TINY_PNG)

    # Auth-redirected capture that must be skipped
    (routes_dir / "message.json").write_text(
        json.dumps(
            {
                "source_url": "https://passport.bilibili.com/login",
                "canonical_local_route": "/passport/login",
                "auth_redirect_detected": True,
            }
        ),
        encoding="utf-8",
    )
    (routes_dir / "message.source-visible.png").write_bytes(TINY_PNG)

    captures = preflight_vd._discover_source_captures(tmp_path)
    assert len(captures) == 1
    assert captures[0]["route"] == "/search?keyword=libai"


def test_browser_worker_follows_target_blank_and_manages_tabs(tmp_path: Path) -> None:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):  # noqa: N802
            if self.path == "/":
                body = b"""<!doctype html><html><head><title>Home</title></head><body>
                <a id="open-sub" href="/subpage" target="_blank">Open Subpage</a>
                </body></html>"""
            else:
                body = b"""<!doctype html><html><head><title>Subpage</title></head><body>
                <h1>Subpage Loaded</h1></body></html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()

    state_file = tmp_path / "storage.json"
    state_file.write_text('{"cookies":[],"origins":[]}', encoding="utf-8")
    worker = BrowserWorker(
        source_url=f"http://127.0.0.1:{port}/",
        storage_state=state_file,
        artifact_root=tmp_path / "artifacts",
        headless=True,
    )
    try:
        opened = worker.open_session(kind="candidate", url=f"http://127.0.0.1:{port}/", width=1280, height=800)
        sid = opened["session_id"]
        assert opened["tab_count"] == 1

        snap = worker.snapshot(sid)
        link = next(a for a in snap["actions"] if a["label"] == "Open Subpage")
        assert link["target"] == "_blank"

        res = worker.action(sid, action="click", selector=link["selector"])
        assert res["opened_new_tab"] is True
        assert res["tab_count"] == 2
        assert res["active_tab_index"] == 1
        assert res["url"].endswith("/subpage")

        tabs = worker.list_tabs(sid)
        assert len(tabs["tabs"]) == 2
        assert tabs["tabs"][1]["active"] is True

        back_home = worker.switch_tab(sid, 0)
        assert back_home["active_tab_index"] == 0
        assert back_home["title"] == "Home"

        closed = worker.close_tab(sid, 1)
        assert closed["tab_count"] == 1
        assert closed["active_tab_index"] == 0
    finally:
        worker.close()
        srv.shutdown()


@pytest.mark.parametrize('path', ['/video/BV123', '/opus/123', '/manga/detail/123'])
@pytest.mark.parametrize('fail', [False, True])
def test_detail_comment_scroll_restores_viewport(path, fail):
    from types import SimpleNamespace
    class Page:
        url = 'https://www.bilibili.com' + path
        def __init__(self):
            self.calls = []
            self.waits = []
        def evaluate(self, script, arg=None):
            self.calls.append((script, arg))
            if 'scrollX' in script:
                return {'x': 7, 'y': 42}
            if fail and 'querySelector' in script:
                raise RuntimeError('navigation during scroll')
        def wait_for_timeout(self, delay):
            self.waits.append(delay)
    page = Page()
    BrowserWorker.scroll_for_lazy_comments(None, SimpleNamespace(page=page))
    assert page.calls[-1][1] == {'x': 7, 'y': 42}
    assert len(page.waits) <= 6
    if not fail:
        assert sum('document.documentElement.scrollHeight' in call[0] for call in page.calls) == 6


def test_comment_scroll_skips_listing_routes():
    from types import SimpleNamespace
    page = SimpleNamespace(url='https://www.bilibili.com/?next=/video/BV123')
    BrowserWorker.scroll_for_lazy_comments(None, SimpleNamespace(page=page))
