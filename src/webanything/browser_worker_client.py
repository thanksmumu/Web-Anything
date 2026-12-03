"""Command-line client used by sandboxed Builder and Verifier agents."""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from typing import Any, Sequence


def request(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    base_url = os.environ.get("WEBANYTHING_BROWSER_WORKER_URL", "").rstrip("/")
    token = os.environ.get("WEBANYTHING_BROWSER_WORKER_TOKEN", "")
    if not base_url or not token:
        raise SystemExit("external browser worker is not configured")
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    call = urllib.request.Request(
        base_url + path,
        data=encoded,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        # The worker is loopback-only. Never route its bearer token through an
        # ambient HTTP(S) proxy inherited by the sandboxed agent.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(call, timeout=90) as response:
            value = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("error")
        except Exception:
            detail = f"HTTP {exc.code}"
        raise SystemExit(f"browser worker request failed: {detail}") from None
    except (OSError, ValueError) as exc:
        raise SystemExit(f"browser worker request failed: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit("browser worker returned an invalid response")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Use the external WebAnything browser worker")
    subparsers = parser.add_subparsers(dest="command", required=True)
    open_parser = subparsers.add_parser("open")
    open_parser.add_argument("--kind", choices=("source", "candidate"), required=True)
    open_parser.add_argument("--url", required=True)
    open_parser.add_argument("--width", type=int, default=1920)
    open_parser.add_argument("--height", type=int, default=992)
    goto = subparsers.add_parser("goto")
    goto.add_argument("session_id")
    goto.add_argument("url")
    snapshot = subparsers.add_parser("snapshot")
    snapshot.add_argument("session_id")
    snapshot.add_argument("--max-actions", type=int, default=200)
    snapshot.add_argument("--include-offscreen", action="store_true")
    ask = subparsers.add_parser("ask")
    ask.add_argument("session_id")
    ask.add_argument("question")
    ask.add_argument("--max-actions", type=int, default=200)
    ask.add_argument("--max-matches", type=int, default=30)
    for name in ("click", "hover", "fill", "press", "select"):
        action = subparsers.add_parser(name)
        action.add_argument("session_id")
        action.add_argument("selector")
        if name not in {"click", "hover"}:
            action.add_argument("value")
    check = subparsers.add_parser("check")
    check.add_argument("session_id")
    check.add_argument("selector")
    check.add_argument("--unchecked", action="store_true")
    scroll = subparsers.add_parser("scroll")
    scroll.add_argument("session_id")
    scroll.add_argument("--pixels", type=int, required=True)
    for name in ("back", "reload"):
        command = subparsers.add_parser(name)
        command.add_argument("session_id")
    screenshot = subparsers.add_parser("screenshot")
    screenshot.add_argument("session_id")
    screenshot.add_argument("--name", required=True)
    screenshot.add_argument("--full-page", action="store_true")
    capture = subparsers.add_parser("capture")
    capture.add_argument("session_id")
    capture.add_argument("--route-id", required=True)
    capture.add_argument("--max-actions", type=int, default=200)
    capture.add_argument("--max-assets", type=int, default=250)
    capture.add_argument("--max-asset-bytes", type=int, default=8_000_000)
    capture.add_argument("--no-scroll-lazy", action="store_true")
    for name in ("tabs", "logs", "close"):
        command = subparsers.add_parser(name)
        command.add_argument("session_id")
    switch_tab = subparsers.add_parser("switch-tab")
    switch_tab.add_argument("session_id")
    switch_tab.add_argument("index", type=int)
    close_tab = subparsers.add_parser("close-tab")
    close_tab.add_argument("session_id")
    close_tab.add_argument("--index", type=int, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "open":
        result = request("/v1/open", {
            "kind": args.kind, "url": args.url, "width": args.width, "height": args.height,
        })
    elif args.command == "goto":
        result = request("/v1/goto", {"session_id": args.session_id, "url": args.url})
    elif args.command == "snapshot":
        result = request("/v1/snapshot", {
            "session_id": args.session_id,
            "max_actions": args.max_actions,
            "include_offscreen": args.include_offscreen,
        })
    elif args.command == "ask":
        result = request("/v1/ask", {
            "session_id": args.session_id, "question": args.question,
            "max_actions": args.max_actions, "max_matches": args.max_matches,
        })
    elif args.command in {"click", "hover", "fill", "press", "select"}:
        result = request("/v1/action", {
            "session_id": args.session_id,
            "action": args.command,
            "selector": args.selector,
            "value": getattr(args, "value", None),
        })
    elif args.command == "check":
        result = request("/v1/action", {
            "session_id": args.session_id, "action": "check", "selector": args.selector,
            "value": not args.unchecked,
        })
    elif args.command == "scroll":
        result = request("/v1/action", {
            "session_id": args.session_id, "action": "scroll", "selector": "",
            "value": args.pixels,
        })
    elif args.command in {"back", "reload"}:
        result = request("/v1/action", {
            "session_id": args.session_id, "action": args.command, "selector": "",
        })
    elif args.command == "screenshot":
        result = request("/v1/screenshot", {
            "session_id": args.session_id, "name": args.name, "full_page": args.full_page,
        })
    elif args.command == "capture":
        result = request("/v1/capture", {
            "session_id": args.session_id, "route_id": args.route_id,
            "max_actions": args.max_actions, "max_assets": args.max_assets,
            "max_asset_bytes": args.max_asset_bytes,
            "scroll_lazy": not args.no_scroll_lazy,
        })
    elif args.command == "tabs":
        result = request("/v1/tabs", {"session_id": args.session_id})
    elif args.command == "switch-tab":
        result = request("/v1/switch-tab", {"session_id": args.session_id, "index": args.index})
    elif args.command == "close-tab":
        payload: dict[str, Any] = {"session_id": args.session_id}
        if args.index is not None:
            payload["index"] = args.index
        result = request("/v1/close-tab", payload)
    elif args.command == "logs":
        result = request("/v1/logs", {"session_id": args.session_id})
    else:
        result = request("/v1/close", {"session_id": args.session_id})
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
