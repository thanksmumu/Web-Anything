#!/usr/bin/env python3
"""CLI for WebAnything's 0-LLM DSW-Hybrid Web Breadth Pre-Scanner & Login Bridge.

Subcommands:
  scan              Run 0-LLM bounded BFS breadth pre-scan (Full mode accelerator) and emit
                    WebAnything evidence + DSW-compatible `graph.json`, `risk_gates.json`,
                    `coverage_report.json`, and `checkpoint.json`.
  login-bridge      Open a headed browser window for manual sign-in and persist Playwright
                    storage_state (zero secret printing) before `scan --resume`.
  export-dsw-graph  Convert any existing WebAnything `evidence/` directory offline into a
                    DSW Inspector Dashboard-compatible AppGraph v2 bundle.
  audit             Compute and print the 4-class Web coverage report from an evidence dir.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_DIR = _REPO_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from webanything.web_graph_explorer import (  # noqa: E402
    WebGraphExplorer,
    WebPrescanConfig,
    export_evidence_dir_to_dsw_graph,
    run_login_bridge,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="web_prescan.py",
        description="WebAnything 0-LLM DSW-Hybrid Web Pre-Scanner, Login Bridge & DSW Graph Exporter",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Run 0-LLM deterministic breadth pre-scan (Full mode)")
    p_scan.add_argument("--site-id", required=True, help="Site slug (e.g. bilibili)")
    p_scan.add_argument("--name", default="", help="Display name (defaults to --site-id)")
    p_scan.add_argument("--url", required=True, help="Entry source URL (e.g. https://www.bilibili.com/)")
    p_scan.add_argument("--evidence-dir", required=True, help="Target WebAnything evidence directory")
    p_scan.add_argument("--storage-state", default="", help="Optional Playwright storage_state JSON path")
    p_scan.add_argument("--allow-host", action="append", default=[], help="Extra allowed sibling/CDN host")
    p_scan.add_argument("--max-pages", type=int, default=16, help="Max total pages to capture (default: 16)")
    p_scan.add_argument("--max-depth", type=int, default=2, help="Max BFS link depth from entry (default: 2)")
    p_scan.add_argument(
        "--max-family-deep",
        type=int,
        default=2,
        help="Max captured instances per parameterized route family (default: 2)",
    )
    p_scan.add_argument("--width", type=int, default=1440)
    p_scan.add_argument("--height", type=int, default=1000)
    p_scan.add_argument("--resume", action="store_true", help="Resume from checkpoint.json and re-probe auth-gated routes")
    p_scan.add_argument("--dsw-graph-out", default="", help="Optional extra export directory for DSW Inspector Dashboard")

    p_login = sub.add_parser("login-bridge", help="Open headed Chromium to log in manually and save storage_state")
    p_login.add_argument("--url", required=True, help="Entry or login URL")
    p_login.add_argument("--storage-state", required=True, help="Path to save Playwright storage_state JSON")
    p_login.add_argument("--width", type=int, default=1440)
    p_login.add_argument("--height", type=int, default=1000)

    p_exp = sub.add_parser("export-dsw-graph", help="Convert existing WebAnything evidence/ dir into DSW AppGraph v2")
    p_exp.add_argument("--evidence-dir", required=True, help="Existing WebAnything evidence directory")
    p_exp.add_argument("--out-dir", required=True, help="Target DSW graph directory")
    p_exp.add_argument("--site-id", required=True, help="Site slug")
    p_exp.add_argument("--name", default="", help="Display name")
    p_exp.add_argument("--url", required=True, help="Seed source URL")

    p_aud = sub.add_parser("audit", help="Run offline 4-class coverage audit on an existing evidence directory")
    p_aud.add_argument("--evidence-dir", required=True, help="Existing WebAnything evidence directory")
    p_aud.add_argument("--site-id", required=True, help="Site slug")
    p_aud.add_argument("--url", required=True, help="Seed source URL")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "scan":
        cfg = WebPrescanConfig(
            site_id=args.site_id,
            display_name=args.name or args.site_id,
            seed_url=args.url,
            evidence_dir=Path(args.evidence_dir).resolve(),
            storage_state_path=Path(args.storage_state).resolve() if args.storage_state else None,
            extra_allowed_hosts=tuple(args.allow_host or ()),
            max_pages=args.max_pages,
            max_depth=args.max_depth,
            max_family_deep=args.max_family_deep,
            viewport_width=args.width,
            viewport_height=args.height,
            resume=bool(args.resume),
            dsw_graph_out=Path(args.dsw_graph_out).resolve() if args.dsw_graph_out else None,
        )
        summary = WebGraphExplorer(cfg).scan()
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "login-bridge":
        res = run_login_bridge(
            url=args.url,
            storage_state_path=Path(args.storage_state).resolve(),
            viewport_width=args.width,
            viewport_height=args.height,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "export-dsw-graph":
        res = export_evidence_dir_to_dsw_graph(
            Path(args.evidence_dir).resolve(),
            Path(args.out_dir).resolve(),
            site_id=args.site_id,
            display_name=args.name or args.site_id,
            seed_url=args.url,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "audit":
        ev_dir = Path(args.evidence_dir).resolve()
        res = export_evidence_dir_to_dsw_graph(
            ev_dir,
            ev_dir / "web_graph",
            site_id=args.site_id,
            display_name=args.site_id,
            seed_url=args.url,
        )
        print(json.dumps(res["coverage"], ensure_ascii=False, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
