#!/usr/bin/env python3
"""Fast deterministic headless-Chromium preflight audit for a local candidate site.

Catches runtime browser defects that Flask test_client() cannot see:
- Uncaught JS exceptions (pageerror) & console.error messages
- Dynamic external network requests (JS fetch/XHR/fonts/CDN scripts)
- Corrupt/broken <img> elements (naturalWidth === 0)
- Desktop horizontal overflow (scrollWidth > innerWidth)
- Local HTTP 4xx/5xx responses across homepage and sampled internal routes

Starts the Flask app in-process on an ephemeral loopback port, runs headless
Playwright Chromium with strict offline blocking, resets the DB via /_reset,
and exits cleanly with zero orphan processes.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import ipaddress
import json
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any
from urllib.parse import urlsplit

from werkzeug.serving import make_server


def _is_loopback(hostname: str | None) -> bool:
    if not hostname:
        return False
    host = hostname.casefold().strip("[]")
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _load_flask_app(candidate_root: Path) -> Any:
    sys.path.insert(0, str(candidate_root))
    spec = importlib.util.spec_from_file_location("_webanything_browser_preflight_app", candidate_root / "app.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    app = getattr(module, "app", None)
    if app is None or not hasattr(app, "url_map"):
        raise ValueError("app.py must expose a Flask app")
    return app


def run_browser_preflight(
    candidate_root: Path,
    *,
    width: int = 1440,
    height: int = 1000,
    max_subroutes: int = 5,
    overflow_tolerance_px: int = 4,
) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    t0 = time.perf_counter()
    previous = Path.cwd()
    server = None
    server_thread = None
    try:
        os.chdir(candidate_root)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            app = _load_flask_app(candidate_root)

        rules = {r.rule: r for r in app.url_map.iter_rules()}
        reset_route = next((p for p in ["/_reset", "/api/reset", "/reset", "/reset/"] if p in rules), None)
        reset_method = "POST" if (reset_route and "POST" in rules[reset_route].methods) else "GET"

        server = make_server("127.0.0.1", 0, app, threaded=True)
        port = server.server_port
        base_url = f"http://127.0.0.1:{port}"
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()

        console_errors: list[dict[str, str]] = []
        page_errors: list[dict[str, str]] = []
        external_blocked: list[dict[str, str]] = []
        local_http_errors: list[dict[str, Any]] = []
        route_reports: list[dict[str, Any]] = []
        current_route = ["/"]

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": width, "height": height}, service_workers="block")
            page = context.new_page()

            def on_console(msg: Any) -> None:
                if msg.type == "error":
                    console_errors.append({"route": current_route[0], "text": str(msg.text)[:500]})

            def on_pageerror(err: Any) -> None:
                page_errors.append({"route": current_route[0], "text": str(err)[:500]})

            def on_response(resp: Any) -> None:
                parsed = urlsplit(resp.url)
                if _is_loopback(parsed.hostname) and resp.status >= 400 and not parsed.path.endswith("/favicon.ico"):
                    local_http_errors.append(
                        {"route": current_route[0], "url": parsed.path, "status": resp.status}
                    )

            def on_route(route_obj: Any, req: Any) -> None:
                parsed = urlsplit(req.url)
                if parsed.scheme in {"data", "blob", "about"} or _is_loopback(parsed.hostname):
                    route_obj.continue_()
                else:
                    external_blocked.append(
                        {
                            "route": current_route[0],
                            "method": req.method,
                            "resource_type": req.resource_type,
                            "url": req.url[:200],
                        }
                    )
                    route_obj.abort("blockedbyclient")

            page.on("console", on_console)
            page.on("pageerror", on_pageerror)
            page.on("response", on_response)
            page.route("**/*", on_route)

            def audit_one(path: str) -> dict[str, Any]:
                current_route[0] = path
                resp = page.goto(base_url + path, wait_until="domcontentloaded", timeout=15_000)
                try:
                    page.wait_for_load_state("networkidle", timeout=1_500)
                except Exception:
                    pass
                page.wait_for_timeout(150)
                metrics = page.evaluate(
                    r"""() => {
                      const brokenImgs = [];
                      for (const img of document.querySelectorAll('img')) {
                        const style = getComputedStyle(img);
                        if (style.display === 'none' || style.visibility === 'hidden') continue;
                        if (img.complete && img.naturalWidth === 0) {
                          brokenImgs.push(img.getAttribute('src') || '<empty-src>');
                        }
                      }
                      const overflowPx = Math.max(0, Math.round(document.documentElement.scrollWidth - window.innerWidth));
                      const selector = 'a[href],button,input:not([type=hidden]),select,textarea,[role=button]';
                      let visibleControls = 0;
                      for (const el of document.querySelectorAll(selector)) {
                        const r = el.getBoundingClientRect();
                        if (r.width > 1 && r.height > 1) visibleControls += 1;
                      }
                      const links = [];
                      for (const a of document.querySelectorAll('a[href]')) {
                        const raw = (a.getAttribute('href') || '').trim();
                        if (!raw || raw.startsWith('#') || raw.startsWith('javascript:') || raw.startsWith('mailto:')) continue;
                        try {
                          const u = new URL(raw, location.href);
                          if (u.origin === location.origin) links.push(u.pathname + u.search);
                        } catch (_) {}
                      }
                      return {
                        title: document.title || '',
                        text_len: (document.body ? document.body.innerText.trim().length : 0),
                        broken_imgs: brokenImgs.slice(0, 20),
                        overflow_px: overflowPx,
                        visible_controls: visibleControls,
                        internal_links: [...new Set(links)].slice(0, 40),
                      };
                    }"""
                )
                return {
                    "route": path,
                    "status": resp.status if resp else 0,
                    "title": metrics["title"][:200],
                    "text_len": metrics["text_len"],
                    "broken_imgs": metrics["broken_imgs"],
                    "overflow_px": metrics["overflow_px"],
                    "visible_controls": metrics["visible_controls"],
                    "internal_links": metrics["internal_links"],
                }

            home = audit_one("/")
            route_reports.append({k: v for k, v in home.items() if k != "internal_links"})

            visited = {"/", "/_reset", "/api/reset", "/reset", "/reset/", "/_health", "/favicon.ico"}
            to_visit: list[str] = []
            for link in home["internal_links"]:
                if link not in visited and not link.startswith(("/static/", "/asset/")):
                    visited.add(link)
                    to_visit.append(link)
            for sub in to_visit[:max_subroutes]:
                sub_res = audit_one(sub)
                route_reports.append({k: v for k, v in sub_res.items() if k != "internal_links"})

            context.close()
            browser.close()

        # Restore clean seed state after browser audit
        if reset_route:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                app.test_client().open(reset_route, method=reset_method, follow_redirects=True)

        total_broken_imgs = sum(len(r["broken_imgs"]) for r in route_reports)
        max_overflow_px = max((r["overflow_px"] for r in route_reports), default=0)
        failures: list[str] = []
        if home["status"] != 200 or home["text_len"] == 0:
            failures.append(f"homepage_failed: HTTP {home['status']}, text_len={home['text_len']}")
        if external_blocked:
            failures.append(f"external_requests_blocked: {len(external_blocked)}")
        if page_errors:
            failures.append(f"js_page_errors: {len(page_errors)}")
        if console_errors:
            failures.append(f"console_errors: {len(console_errors)}")
        if total_broken_imgs > 0:
            failures.append(f"broken_imgs: {total_broken_imgs}")
        if max_overflow_px > overflow_tolerance_px:
            failures.append(f"horizontal_overflow_px: {max_overflow_px} > {overflow_tolerance_px}")

        return {
            "schema_version": 1,
            "status": "failed" if failures else "passed",
            "viewport": {"width": width, "height": height},
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
            "routes_checked": len(route_reports),
            "routes": route_reports,
            "console_errors": console_errors[:30],
            "page_errors": page_errors[:30],
            "external_requests_blocked": external_blocked[:30],
            "local_http_errors": local_http_errors[:30],
            "total_broken_imgs": total_broken_imgs,
            "max_overflow_px": max_overflow_px,
            "failures": failures,
        }
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        if server_thread is not None:
            server_thread.join(timeout=2)
        os.chdir(previous)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run fast deterministic Chromium preflight audit")
    parser.add_argument("candidate_root", type=Path)
    parser.add_argument("output_json", type=Path)
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=1000)
    parser.add_argument("--max-subroutes", type=int, default=5)
    args = parser.parse_args()

    root = args.candidate_root.resolve()
    out = args.output_json.resolve()
    if out.is_relative_to(root):
        raise ValueError("Preflight browser output must be outside the candidate")
    try:
        report = run_browser_preflight(
            root, width=args.width, height=args.height, max_subroutes=args.max_subroutes
        )
    except Exception as exc:
        report = {"schema_version": 1, "status": "error", "error": f"{type(exc).__name__}: {exc}"}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if report.get("status") == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
