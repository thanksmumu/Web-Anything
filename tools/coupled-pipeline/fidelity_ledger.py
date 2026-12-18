#!/usr/bin/env python3
"""Deterministic Web 1:1 Fidelity Ledger, Auto-Recapture Queue & Affected-Shard Repair Planner.

Combines:
- Source Web graph & evidence (`evidence/web_graph/graph.json`, `coverage_report.json`,
  `authorized-browser-export/routes/*.json`)
- Candidate Flask app & optional `route_map.json`
- Optional deterministic preflight reports (`preflight-browser.json`, `preflight-diff.json`)
- Optional Verifier `repair-package.json`

Emits three machine-readable artifacts under `--out-dir`:
1. `fidelity_ledger.json`: Per-route & per-in-page-state 1:1 closure ledger classifying every
   non-SEO route/state into:
   - `missing_evidence` (uncaptured nav family, auth wall, blank/error capture, missing full-page/DOM
     artifact, or Verifier `routing_action == "evidence_gap"`)
   - `missing_impl` (captured source route returns 404 or is unmapped on candidate)
   - `interaction_broken` (browser preflight failure: JS error, broken img, overflow, dead CTA/control,
     fake panel, semantic mismatch, or mobile escape on that route)
   - `visual_mismatch` (above-fold SSIM < threshold, below-fold SSIM < threshold, low Text F1, or
     missing official CSS/font/asset grounding)
   - `verified_1to1` (evidence complete + HTTP 200 + browser clean + visual diff passed)
2. `web_recapture_requests.json`: Unified URL + `action_path` recapture queue consumable directly by
   `web_prescan.py recapture --requests ...`.
3. `affected_shards.json`: Targeted repair scope listing ONLY affected route families while freezing
   already `verified_1to1` routes so incremental repair cycles never regress passing pages.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
import sys
import urllib.parse
from typing import Any

_PIPELINE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _PIPELINE_DIR.parents[1]
_SRC_DIR = _REPO_ROOT / "src"
for _p in (str(_SRC_DIR), str(_PIPELINE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from webanything.capture_quality import classify_source_snapshot_quality  # noqa: E402
from webanything.web_graph_explorer import (  # noqa: E402
    is_low_value_seo_url,
    normalize_route_family,
)


def _load_visual_diff_helpers() -> tuple[Any, Any]:
    spec = importlib.util.spec_from_file_location(
        "_wa_pvd_helpers", _PIPELINE_DIR / "preflight_visual_diff.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.load_route_map, mod.resolve_candidate_route


def _load_candidate_flask_app(candidate_root: Path) -> tuple[Any | None, set[str]]:
    """Introspect Flask app & GET url_map safely without mutating runtime state."""
    app_py = candidate_root / "app.py"
    if not app_py.is_file():
        return None, set()
    prev_cwd = Path.cwd()
    inserted = False
    try:
        import os

        os.chdir(candidate_root)
        if str(candidate_root) not in sys.path:
            sys.path.insert(0, str(candidate_root))
            inserted = True
        for mod_name in list(sys.modules):
            if mod_name in {"modules", "seeds", "db", "models"} or mod_name.startswith(("modules.", "seeds.")):
                sys.modules.pop(mod_name, None)
        for pyf in candidate_root.glob("*.py"):
            if pyf.stem not in {"app", "__init__"}:
                sys.modules.pop(pyf.stem, None)
        spec = importlib.util.spec_from_file_location("_wa_ledger_app", app_py)
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        app = getattr(mod, "app", None)
        if app is None or not hasattr(app, "url_map"):
            return None, set()
        routes = {
            r.rule
            for r in app.url_map.iter_rules()
            if "GET" in (r.methods or set())
            and not r.rule.startswith(("/static/", "/assets/", "/api/", "/_"))
        }
        return app, routes
    except Exception:
        return None, set()
    finally:
        import os

        os.chdir(prev_cwd)
        if inserted and str(candidate_root) in sys.path:
            sys.path.remove(str(candidate_root))


def _discover_registered_flask_get_routes(candidate_root: Path) -> set[str]:
    """Introspect Flask url_map safely without mutating the candidate."""
    _app, routes = _load_candidate_flask_app(candidate_root)
    return routes


_LOCALE_SEGMENT_CODES: frozenset[str] = frozenset(
    {
        "ar", "bg", "cs", "da", "de", "el", "en", "es", "et", "fi", "fr", "he",
        "hi", "hr", "hu", "id", "it", "ja", "ko", "lt", "lv", "ms", "nb", "nl",
        "no", "pl", "pt", "ro", "ru", "sk", "sl", "sr", "sv", "th", "tr", "uk",
        "vi", "zh", "zh-cn", "zh-tw", "zh-hk", "pt-br", "en-us", "en-gb", "es-es", "fr-ca",
    }
)
_ASSET_EXT_SKIP_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|avif|svg|ico|css|js|mjs|cjs|map|woff2?|ttf|otf|eot|"
    r"mp4|webm|mp3|wav|pdf|zip|gz|tar|dmg|exe|msi|apk|ipa|xml|rss|atom|json|txt)$",
    re.IGNORECASE,
)
_HREF_ATTR_RE = re.compile(r"""href\s*=\s*["']([^"'<>]+)["']""", re.IGNORECASE)
_ID_SEG_RE = re.compile(r"^(?:\d+|[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{12,})$", re.IGNORECASE)


def _audit_404_family_pattern(path: str) -> str:
    """Cluster unrouted 404 paths into actionable Flask parameterized route patterns."""
    clean = (path or "/").split("?", 1)[0].rstrip("/") or "/"
    parts = [p for p in clean.split("/") if p]
    if not parts:
        return "/"
    if len(parts) >= 2 and parts[0].lower() in _LOCALE_SEGMENT_CODES:
        tail = ["<id>" if _ID_SEG_RE.match(seg) else seg for seg in parts[1:]]
        return "/<lang>/" + "/".join(tail)
    p0 = parts[0].lower()
    if p0 in _DYNAMIC_ENTITY_PREFIXES:
        if len(parts) == 2:
            return f"/{p0}/<slug>"
        if len(parts) == 3:
            p2 = parts[2].lower()
            return f"/{p0}/<slug>/{p2}" if p2 in _STRUCTURAL_SUBTABS else f"/{p0}/<slug>/<item>"
        if len(parts) >= 4:
            p2 = parts[2].lower()
            if p2 in _STRUCTURAL_SUBTABS:
                return f"/{p0}/<slug>/{p2}/<id>"
            return f"/{p0}/<slug>/<item>/<subitem>"
    if any(_ID_SEG_RE.match(seg) for seg in parts):
        return "/" + "/".join("<id>" if _ID_SEG_RE.match(seg) else seg for seg in parts)
    return _template_family_key(clean)


def _extract_same_origin_target(raw_href: str, seed_hosts: set[str], apex_suffix: str, seed_url: str = "") -> tuple[str, str] | None:
    href = (raw_href or "").strip()
    if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:", "blob:")):
        return None
    if href.startswith("//"):
        href = "https:" + href
    full_url = ""
    if href.startswith(("http://", "https://")):
        pu = urllib.parse.urlsplit(href)
        host = (pu.netloc or "").lower().split(":", 1)[0]
        if not host:
            return None
        same_site = host in seed_hosts or (apex_suffix and (host == apex_suffix or host.endswith("." + apex_suffix)))
        if not same_site:
            return None
        path = pu.path or "/"
        full_url = href
    elif href.startswith("/"):
        path = urllib.parse.urlsplit(href).path or "/"
        full_url = urllib.parse.urljoin(seed_url, path) if seed_url else path
    else:
        return None
    path = urllib.parse.unquote(path)
    if not path.startswith("/"):
        return None
    if path.startswith(("/static/", "/assets/", "/api/", "/_", "/cdn-cgi/")):
        return None
    if _ASSET_EXT_SKIP_RE.search(path):
        return None
    if len(path) > 180 or any(ch in path for ch in ("\n", "\r", "\t", " ")):
        return None
    return path, full_url


def _audit_source_linked_404s(
    app: Any | None,
    routes_dir: Path,
    graph: dict[str, Any],
    seed_url: str,
    classify_scope: Any | None,
    *,
    max_unique_paths: int = 1000,
) -> dict[str, Any]:
    """0-LLM deterministic sweep of same-origin links in captured source pages against Flask url_map.

    Uses `app.url_map.bind(...).match(...)` (read-only, zero DB mutation, <15ms for 1000 links) so
    clustered missing dynamic routes (e.g. `/<lang>/test`, `/competitions/<slug>/discussion/<id>`)
    are reported upfront to Builder instead of discovered piece-by-piece by Verifier.
    """
    if app is None or not hasattr(app, "url_map"):
        return {
            "schema_version": 1,
            "probed_paths_count": 0,
            "core_404_count": 0,
            "boundary_404_count": 0,
            "core_404_families": [],
            "boundary_404_families": [],
        }

    seed_hosts: set[str] = set()
    apex_suffix = ""
    if seed_url:
        sh = (urllib.parse.urlsplit(seed_url).netloc or "").lower().split(":", 1)[0]
        if sh:
            seed_hosts.add(sh)
            parts = sh.split(".")
            if len(parts) >= 2:
                apex_suffix = ".".join(parts[-2:])

    # Collect unique paths, prioritizing homepage / primary snapshots first.
    ordered_paths: list[str] = []
    seen_paths: set[str] = set()
    path_sources: dict[str, str] = {}
    path_full_urls: dict[str, str] = {}

    def _add(raw: str, source_tag: str, page_url: str = "") -> None:
        if len(ordered_paths) >= max_unique_paths:
            return
        extracted = _extract_same_origin_target(raw, seed_hosts, apex_suffix, page_url or seed_url)
        if not extracted:
            return
        p, full_u = extracted
        norm_p = p.rstrip("/") or "/"
        if norm_p in seen_paths:
            return
        if is_low_value_seo_url(norm_p, ""):
            return
        seen_paths.add(norm_p)
        ordered_paths.append(norm_p)
        path_sources[norm_p] = source_tag
        path_full_urls[norm_p] = full_u

    if routes_dir.is_dir():
        loaded_snaps: list[tuple[int, Path, dict[str, Any]]] = []
        for jf in sorted(routes_dir.glob("*.json")):
            snap = _read_json(jf)
            c_rt = str(snap.get("canonical_local_route") or "").rstrip("/") or "/"
            prio = 0 if (c_rt == "/" or jf.stem in {"home", "index", "root", "myhome"}) else 1
            loaded_snaps.append((prio, jf, snap))
        loaded_snaps.sort(key=lambda x: (x[0], x[1].name))
        for _prio, jf, snap in loaded_snaps:
            src_u = str(snap.get("source_url") or "")
            if src_u:
                su_host = (urllib.parse.urlsplit(src_u).netloc or "").lower().split(":", 1)[0]
                if su_host:
                    seed_hosts.add(su_host)
            if snap.get("canonical_local_route"):
                _add(str(snap["canonical_local_route"]), f"snapshot:{jf.stem}", src_u)
            for lk in snap.get("links") or []:
                href = lk.get("href") if isinstance(lk, dict) else (lk if isinstance(lk, str) else "")
                if href:
                    _add(str(href), f"links:{jf.stem}", src_u)
            dom_f = routes_dir / f"{jf.stem}.dom.html"
            if dom_f.is_file() and len(ordered_paths) < max_unique_paths:
                try:
                    dom_txt = dom_f.read_text(encoding="utf-8", errors="ignore")[:300_000]
                except Exception:
                    dom_txt = ""
                for m in _HREF_ATTR_RE.finditer(dom_txt):
                    _add(m.group(1), f"dom:{jf.stem}", src_u)

    for node in graph.get("nodes") or []:
        if isinstance(node, dict):
            rt = node.get("canonical_local_route") or node.get("url") or ""
            if rt:
                _add(str(rt), "graph:node", str(node.get("url") or seed_url))
    for edge in graph.get("edges") or []:
        if isinstance(edge, dict):
            rt = edge.get("to") or edge.get("target") or edge.get("url") or ""
            if rt:
                _add(str(rt), "graph:edge", str(edge.get("url") or seed_url))

    adapter = app.url_map.bind("localhost")
    try:
        from werkzeug.exceptions import HTTPException
        from werkzeug.routing import RequestRedirect
    except Exception:
        HTTPException = Exception  # type: ignore[misc,assignment]
        RequestRedirect = None  # type: ignore[misc,assignment]

    core_groups: dict[str, list[dict[str, str]]] = {}
    boundary_groups: dict[str, list[dict[str, str]]] = {}
    core_total = 0
    boundary_total = 0

    for p in ordered_paths:
        matched = False
        for candidate_p in (p, p + "/" if not p.endswith("/") else p.rstrip("/") or "/"):
            try:
                adapter.match(candidate_p, method="GET")
                matched = True
                break
            except Exception as exc:
                if RequestRedirect is not None and isinstance(exc, RequestRedirect):
                    matched = True
                    break
                if HTTPException is not Exception and isinstance(exc, HTTPException):
                    continue
        if matched:
            continue
        pattern = _audit_404_family_pattern(p)
        tier = "core"
        if classify_scope is not None:
            full_u = path_full_urls.get(p) or (urllib.parse.urljoin(seed_url, p) if seed_url else "")
            tier = str(classify_scope(p, full_u).get("tier") or "core")
            # Also check locale-stripped tail for boundary prefixes (e.g. /zh-cn/contactsales, /de/acceptable-use-guidelines)
            if tier == "core":
                p_parts = [seg for seg in p.split("/") if seg]
                if len(p_parts) >= 2 and p_parts[0].lower() in _LOCALE_SEGMENT_CODES:
                    tail_p = "/" + "/".join(p_parts[1:])
                    tier = str(classify_scope(tail_p, "").get("tier") or "core")
        rec = {"path": p, "referenced_in": path_sources.get(p, "")}
        if tier == "boundary":
            boundary_total += 1
            boundary_groups.setdefault(pattern, []).append(rec)
        else:
            core_total += 1
            core_groups.setdefault(pattern, []).append(rec)

    def _pack(groups: dict[str, list[dict[str, str]]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for pat, items in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            out.append(
                {
                    "pattern": pat,
                    "count": len(items),
                    "examples": [x["path"] for x in items[:8]],
                    "referenced_in": sorted({x["referenced_in"] for x in items if x["referenced_in"]})[:5],
                    "suggested_fix": (
                        f"Register one parameterized Flask GET route matching '{pat}' "
                        f"(resolves {len(items)} unrouted source link(s) at once)."
                        if ("<" in pat or "{" in pat)
                        else f"Register a clean Flask GET handler for '{pat}'."
                    ),
                }
            )
        return out

    return {
        "schema_version": 1,
        "probed_paths_count": len(ordered_paths),
        "core_404_count": core_total,
        "boundary_404_count": boundary_total,
        "core_404_families": _pack(core_groups)[:40],
        "boundary_404_families": _pack(boundary_groups)[:25],
    }


def _family_bucket(route: str) -> str:
    clean = (route or "/").split("?", 1)[0].strip("/")
    if not clean:
        return "home"
    seg = clean.split("/", 1)[0]
    if seg == "m" and "/" in clean:
        seg = "mobile_" + clean.split("/", 2)[1]
    return re.sub(r"[^a-zA-Z0-9]+", "_", seg).strip("_").lower() or "home"


_DYNAMIC_ENTITY_PREFIXES: frozenset[str] = frozenset(
    {
        "r",
        "u",
        "user",
        "users",
        "profile",
        "profiles",
        "member",
        "members",
        "chart",
        "charts",
        "script",
        "scripts",
        "symbol",
        "symbols",
        "broker",
        "brokers",
        "code",
        "notebook",
        "notebooks",
        "dataset",
        "datasets",
        "model",
        "models",
        "competition",
        "competitions",
        "organization",
        "organizations",
        "c",
        "store",
        "stores",
        "restaurant",
        "restaurants",
        "item",
        "items",
        "product",
        "products",
        "explore",
        "topic",
        "topics",
        "category",
        "categories",
        "tag",
        "tags",
        "idea",
        "ideas",
        "discussion",
        "discussions",
        "post",
        "posts",
        "thread",
        "threads",
        "video",
        "videos",
        "channel",
        "channels",
        "space",
        "spaces",
    }
)

_STRUCTURAL_SUBTABS: frozenset[str] = frozenset(
    {
        "comments",
        "wiki",
        "about",
        "settings",
        "competitions",
        "datasets",
        "models",
        "code",
        "discussion",
        "discussions",
        "leaderboard",
        "rules",
        "overview",
        "data",
        "edit",
        "saved",
        "upvoted",
        "downvoted",
        "hidden",
        "following",
        "followers",
        "publications-scripts",
        "reviews",
        "ideas",
    }
)

_ROOT_SECTIONS: frozenset[str] = frozenset(
    {
        "home",
        "search",
        "settings",
        "account",
        "accounts",
        "profile",
        "markets",
        "screener",
        "crypto-screener",
        "trading",
        "news",
        "learn",
        "benchmarks",
        "meeting",
        "meetings",
        "wc",
        "recordings",
        "chat",
        "contacts",
        "scheduler",
        "checkout",
        "orders",
        "favorites",
        "pickup",
        "feed",
        "notifications",
        "submit",
        "login",
        "signin",
        "signup",
    }
)


def _template_family_key(route_or_path: str) -> str:
    """Collapse unbounded entity URLs into canonical template families for recapture convergence."""
    norm = normalize_route_family(route_or_path).split("?", 1)[0].rstrip("/") or "/"
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return "/"
    p0 = parts[0].lower()
    if p0 in _DYNAMIC_ENTITY_PREFIXES:
        if len(parts) == 1:
            return f"/{p0}"
        if len(parts) == 2:
            return f"/{p0}/{{entity}}"
        p2 = parts[2].lower()
        sub = p2 if p2 in _STRUCTURAL_SUBTABS else "{item}"
        return f"/{p0}/{{entity}}/{sub}"
    # Root-level /<username>/<profile_tab> (e.g. Kaggle /kishor1123/datasets, /deeplumiere/following)
    if len(parts) == 2 and p0 not in _ROOT_SECTIONS and parts[1].lower() in _STRUCTURAL_SUBTABS:
        return f"/{{entity}}/{parts[1].lower()}"
    if len(parts) >= 3:
        return "/" + "/".join(parts[:2])
    return norm


def _read_json(path: Path | None) -> dict[str, Any]:
    if path is None or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def build_fidelity_ledger(
    *,
    candidate_root: Path,
    evidence_dir: Path,
    browser_report_path: Path | None = None,
    visual_report_path: Path | None = None,
    repair_package_path: Path | None = None,
    route_map_path: Path | None = None,
    ssim_threshold: float = 0.55,
    below_fold_ssim_threshold: float = 0.42,
    text_f1_threshold: float = 0.35,
    require_full_page_evidence: bool = False,
    recapture_attempts_path: Path | None = None,
    max_recapture_per_family: int = 2,
    max_captured_samples_per_family: int = 2,
    max_recapture_total: int = 16,
    max_action_paths_total: int = 12,
) -> dict[str, Any]:
    """Build the unified Web 1:1 Fidelity Ledger, Recapture Queue, and Affected-Shard Repair Plan."""
    candidate_root = candidate_root.resolve()
    evidence_dir = evidence_dir.resolve()
    load_route_map, resolve_candidate_route = _load_visual_diff_helpers()

    route_map = load_route_map(candidate_root, route_map_path)
    flask_app, registered_routes = _load_candidate_flask_app(candidate_root)
    static_registered = {r for r in registered_routes if "<" not in r}

    graph_dir = evidence_dir / "web_graph"
    routes_dir = evidence_dir / "authorized-browser-export" / "routes"
    graph = _read_json(graph_dir / "graph.json")
    coverage = _read_json(graph_dir / "coverage_report.json")
    browser_rep = _read_json(browser_report_path)
    visual_rep = _read_json(visual_report_path)
    repair_pkg = _read_json(repair_package_path)

    # Index preflight-browser results by route
    browser_by_route: dict[str, dict[str, Any]] = {}
    for rr in browser_rep.get("routes") or []:
        if isinstance(rr, dict) and rr.get("route"):
            browser_by_route[str(rr["route"]).split("?", 1)[0]] = rr

    # Collect interaction/engine/fake-panel defects keyed by route
    interaction_issues_by_route: dict[str, list[str]] = {}

    def _add_int_issue(rt: str, msg: str) -> None:
        key = (rt or "/").split("?", 1)[0] or "/"
        interaction_issues_by_route.setdefault(key, [])
        if msg not in interaction_issues_by_route[key]:
            interaction_issues_by_route[key].append(msg)

    for rr in browser_rep.get("routes") or []:
        if not isinstance(rr, dict):
            continue
        rt = str(rr.get("route") or "/")
        if int(rr.get("status") or 200) >= 400:
            _add_int_issue(rt, f"http_{rr.get('status')}")
        if rr.get("broken_imgs"):
            _add_int_issue(rt, f"broken_imgs:{len(rr['broken_imgs'])}")
        if int(rr.get("overflow_px") or 0) > 4:
            _add_int_issue(rt, f"overflow_px:{rr['overflow_px']}")

    il = browser_rep.get("interaction_and_layout_audit") or {}
    for dc in il.get("dead_ctas") or []:
        _add_int_issue(str(dc.get("route") or "/"), f"dead_cta:{dc.get('label', '')[:30]}")
    ec = il.get("engine_closure") or {}
    for ctrl in ec.get("dead_engine_controls") or []:
        _add_int_issue(str(ctrl.get("route") or "/"), f"dead_engine_ctrl:{ctrl.get('label', '')[:30]}")
    for dup in ec.get("duplicate_card_hrefs") or []:
        _add_int_issue(str(dup.get("route") or "/"), "duplicate_card_hrefs")
    for esc in ec.get("mobile_route_escapes") or []:
        _add_int_issue(str(esc.get("route") or "/"), f"mobile_route_escapes:{esc.get('count', 1)}")
    for esc in ec.get("desktop_route_escapes") or []:
        _add_int_issue(str(esc.get("route") or "/"), f"desktop_route_escapes:{esc.get('count', 1)}")
    for mvd in ec.get("multi_viewport_defects") or []:
        _add_int_issue(str(mvd.get("route") or "/"), f"multi_viewport:{mvd.get('viewport', '')}:{(mvd.get('issues') or [''])[0][:36]}")
    fpa = il.get("fake_panel_audit") or {}
    for fp in fpa.get("shared_fake_panels") or []:
        _add_int_issue(str(fp.get("route") or "/"), f"shared_fake_panel:{fp.get('shared_destination', '')}")
    for sm in fpa.get("semantic_destination_mismatches") or []:
        _add_int_issue(str(sm.get("route") or "/"), f"semantic_mismatch:{sm.get('label', '')[:24]}")
    for cel in il.get("capture_error_leaks") or []:
        _add_int_issue(str(cel.get("route") or "/"), f"capture_error_leak:{str(cel.get('match') or '')[:24]}")
    for es in il.get("empty_src_img_routes") or []:
        _add_int_issue(str(es.get("route") or "/"), f"empty_src_imgs:{es.get('count', 1)}")
    for hc in il.get("hidden_overflow_clips") or []:
        _add_int_issue(str(hc.get("route") or "/"), f"hidden_overflow_clip:{hc.get('clipped_count', 1)}")
    for bl in il.get("broken_internal_links") or []:
        _add_int_issue(str(bl.get("source_route") or "/"), f"broken_internal_link:{bl.get('href', '')[:32]}:{bl.get('status', 404)}")

    # Index visual diff entries by source_route & local route
    visual_by_source: dict[str, dict[str, Any]] = {}
    visual_by_local: dict[str, dict[str, Any]] = {}
    for vr in visual_rep.get("routes") or []:
        if not isinstance(vr, dict):
            continue
        sr = str(vr.get("source_route") or vr.get("route") or "/").split("?", 1)[0]
        lr = str(vr.get("route") or "/").split("?", 1)[0]
        visual_by_source[sr] = vr
        visual_by_local[lr] = vr

    # Index Verifier repair-package failures by route & routing_action
    evidence_gap_routes: dict[str, list[dict[str, Any]]] = {}
    local_repair_routes: dict[str, list[dict[str, Any]]] = {}
    for f in repair_pkg.get("failures") or []:
        if not isinstance(f, dict):
            continue
        rt = str(f.get("route") or "/").split("?", 1)[0] or "/"
        if str(f.get("routing_action") or "") == "evidence_gap":
            evidence_gap_routes.setdefault(rt, []).append(f)
        else:
            local_repair_routes.setdefault(rt, []).append(f)

    # Discover all non-SEO source route entries from captured route snapshots
    route_entries: list[dict[str, Any]] = []
    recapture_requests: list[dict[str, Any]] = []
    action_path_requests: list[dict[str, Any]] = []
    seen_recap_urls: set[str] = set()
    seen_action_keys: set[str] = set()
    recap_family_counts: dict[str, int] = {}
    action_family_counts: dict[str, int] = {}
    captured_family_counts: dict[str, int] = {}
    recap_filter_stats: dict[str, int] = {
        "boundary_skipped": 0,
        "family_converged_skipped": 0,
        "attempted_skipped": 0,
        "action_boundary_skipped": 0,
        "action_cap_skipped": 0,
    }
    matched_local_routes: set[str] = set()

    # Load previously attempted recapture URLs/paths so we never recapture the same target twice
    attempted_recap_keys: set[str] = set()
    attempts_file = recapture_attempts_path or (evidence_dir / "fidelity_ledger" / "recapture-attempts.json")
    attempts_doc = _read_json(attempts_file) if attempts_file and attempts_file.is_file() else {}
    for akey in ("attempted_routes", "failed_routes", "routes"):
        for raw_u in attempts_doc.get(akey) or []:
            su = str(raw_u or "").strip()
            if not su:
                continue
            attempted_recap_keys.add(su)
            pu = urllib.parse.urlsplit(su)
            if pu.path:
                clean_p = pu.path.rstrip("/") or "/"
                attempted_recap_keys.add(pu.path)
                attempted_recap_keys.add(clean_p)
                if pu.query:
                    attempted_recap_keys.add(f"{pu.path}?{pu.query}")

    try:
        from webanything.route_scope import classify_route_scope as _classify_scope
    except Exception:
        _classify_scope = None

    def _enqueue_url(
        url: str,
        *,
        kind: str,
        route_family: str,
        reason: str,
        requires_headed: bool = False,
        is_existing_broken_snapshot: bool = False,
    ) -> None:
        u = str(url or "").strip()
        if not u or u in seen_recap_urls or is_low_value_seo_url(u):
            return
        if max_recapture_total > 0 and len(recapture_requests) >= max_recapture_total:
            return
        pu = urllib.parse.urlsplit(u)
        u_path = (pu.path or "/").rstrip("/") or "/"
        u_pq = f"{pu.path or '/'}?{pu.query}" if pu.query else u_path
        if u in attempted_recap_keys or u_path in attempted_recap_keys or u_pq in attempted_recap_keys:
            recap_filter_stats["attempted_skipped"] += 1
            return
        if _classify_scope is not None and _classify_scope(u_path, u).get("tier") == "boundary":
            recap_filter_stats["boundary_skipped"] += 1
            return
        fam_key = _template_family_key(u_path)
        already_captured = captured_family_counts.get(fam_key, 0)
        enqueued_here = recap_family_counts.get(fam_key, 0)
        # Template-family convergence cap: if this dynamic template family already has >= N
        # clean captured samples, do NOT keep pulling in unbounded sibling entity URLs!
        if (
            not is_existing_broken_snapshot
            and max_captured_samples_per_family > 0
            and already_captured >= max_captured_samples_per_family
            and ("{entity}" in fam_key or "{item}" in fam_key or "{id}" in fam_key or "{slug}" in fam_key)
        ):
            recap_filter_stats["family_converged_skipped"] += 1
            return
        if max_recapture_per_family > 0 and enqueued_here >= max_recapture_per_family:
            recap_filter_stats["family_converged_skipped"] += 1
            return
        seen_recap_urls.add(u)
        recap_family_counts[fam_key] = enqueued_here + 1
        item = {
            "kind": kind,
            "url": u,
            "route_family": fam_key,
            "reason": reason,
        }
        if requires_headed:
            item["requires_headed"] = True
        recapture_requests.append(item)

    # 1. Process captured route snapshots
    route_jsons = (
        sorted(
            p
            for p in routes_dir.glob("*.json")
            if not any(
                p.name.endswith(suf)
                for suf in (".assets.json", ".svgs.json", ".xhr.json", ".xhr-summary.json", ".styles.json", ".in-page.json")
            )
        )
        if routes_dir.is_dir()
        else []
    )
    # Pre-count already-captured clean samples per canonical template family so dynamic entity
    # families (e.g. /r/{entity}, /code/{entity}/{item}, /chart/{entity}/{item}) converge cleanly.
    for _rpath in route_jsons:
        try:
            _snap = json.loads(_rpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        _rt = str(_snap.get("canonical_local_route") or "/").split("?", 1)[0] or "/"
        _u = str(_snap.get("source_url") or _snap.get("url") or "")
        if _classify_scope is not None and _classify_scope(_rt, _u).get("tier") == "boundary":
            continue
        if (routes_dir / f"{_rpath.stem}.source-visible.png").is_file() and not _snap.get("auth_redirect_detected"):
            _fk = _template_family_key(_rt)
            captured_family_counts[_fk] = captured_family_counts.get(_fk, 0) + 1
    seen_source_routes: set[str] = set()
    for rpath in route_jsons:
        stem = rpath.stem
        try:
            snap = json.loads(rpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        src_url = str(snap.get("source_url") or snap.get("url") or "")
        src_route = str(snap.get("canonical_local_route") or "/").split("?", 1)[0] or "/"
        title = str(snap.get("title") or "")
        if is_low_value_seo_url(src_url, title) or is_low_value_seo_url(src_route, title):
            continue
        if src_route in seen_source_routes:
            continue
        seen_source_routes.add(src_route)

        has_vis_png = (routes_dir / f"{stem}.source-visible.png").is_file()
        has_full_png = (routes_dir / f"{stem}.source-full.png").is_file()
        has_dom_html = (routes_dir / f"{stem}.dom.html").is_file()
        has_styles = (routes_dir / f"{stem}.styles.json").is_file()
        auth_wall = bool(snap.get("auth_redirect_detected"))
        cq = classify_source_snapshot_quality(snap, url=src_url)
        text_len = max(
            len(str(snap.get("visible_text") or "").strip()),
            len(str(snap.get("body_text") or "").strip()),
            len(str(snap.get("text") or "").strip()),
        )
        is_blank = (not cq["is_qr_boundary"]) and text_len < 3 and len(title.strip()) < 2 and len(snap.get("actions") or []) == 0

        local_route, resolution = resolve_candidate_route(
            src_route,
            stem=stem,
            registered_rules=static_registered,
            route_map=route_map,
        )
        local_exists = bool(static_registered) and (local_route in static_registered)
        if local_exists:
            matched_local_routes.add(local_route)

        vis_entry = visual_by_source.get(src_route) or visual_by_local.get(local_route)
        vis_http = int(vis_entry.get("http_status") or 0) if vis_entry else (200 if local_exists else 404)
        vis_ssim = float((vis_entry.get("visual") or {}).get("ssim")) if (vis_entry and vis_entry.get("visual")) else None
        bf_ssim = (
            float((vis_entry.get("full_page_visual") or {}).get("below_fold_mean_ssim"))
            if (vis_entry and isinstance(vis_entry.get("full_page_visual"), dict) and vis_entry["full_page_visual"].get("below_fold_mean_ssim") is not None)
            else None
        )
        text_f1 = (
            float((vis_entry.get("text_f1") or {}).get("f1"))
            if (vis_entry and isinstance(vis_entry.get("text_f1"), dict) and vis_entry["text_f1"].get("f1") is not None)
            else None
        )
        is_qr_boundary = bool(cq["is_qr_boundary"] or (vis_entry and vis_entry.get("qr_boundary_upgraded")))
        is_risk_blocked = bool(cq.get("is_risk_blocked") or (vis_entry and vis_entry.get("risk_blocked")))
        is_headless_degraded = bool((cq["is_headless_degraded"] or (vis_entry and vis_entry.get("headless_degraded"))) and not is_qr_boundary and not auth_wall and not is_risk_blocked)
        int_issues = list(interaction_issues_by_route.get(local_route) or [])
        ev_gaps = list(evidence_gap_routes.get(src_route) or []) + list(evidence_gap_routes.get(local_route) or [])
        loc_repairs = list(local_repair_routes.get(src_route) or []) + list(local_repair_routes.get(local_route) or [])

        reasons: list[str] = []
        status = "verified_1to1"

        if is_risk_blocked:
            status = "risk_blocked"
            reasons.append("risk_control_or_captcha_capture")
            if local_exists:
                reasons.append("fabricated_over_blocked_evidence")
            _enqueue_url(
                src_url,
                kind="risk_blocked_human_recapture",
                route_family=normalize_route_family(src_route),
                reason=cq["reason"] or "Source hit anti-bot/CAPTCHA/412 risk control; require human-visible verification & recapture, DO NOT fabricate.",
                requires_headed=True,
                is_existing_broken_snapshot=True,
            )
        elif is_headless_degraded:
            status = "headless_degraded"
            reasons.append("headless_degraded_capture")
            if local_exists:
                reasons.append("fabricated_over_blocked_evidence")
            _enqueue_url(
                src_url,
                kind="headless_degraded_visible_recapture",
                route_family=normalize_route_family(src_route),
                reason=cq["reason"] or "Headless source capture degraded; recapture with `web_prescan.py recapture --headed`",
                requires_headed=True,
                is_existing_broken_snapshot=True,
            )
        elif auth_wall or is_blank or not has_vis_png or ev_gaps or (require_full_page_evidence and (not has_full_png or not has_dom_html)):
            status = "missing_evidence"
            if auth_wall:
                reasons.append("auth_wall_capture")
            if is_blank:
                reasons.append("blank_or_low_content_capture")
            if not has_vis_png:
                reasons.append("missing_source_visible_png")
            if require_full_page_evidence and not has_full_png:
                reasons.append("missing_source_full_png")
            if require_full_page_evidence and not has_dom_html:
                reasons.append("missing_source_dom_html")
            if ev_gaps:
                reasons.append(f"verifier_evidence_gap:{len(ev_gaps)}")
            _enqueue_url(
                src_url,
                kind="evidence_gap",
                route_family=normalize_route_family(src_route),
                reason="; ".join(reasons),
                is_existing_broken_snapshot=bool(auth_wall or is_blank or not has_vis_png),
            )
        elif not local_exists or vis_http >= 400:
            status = "missing_impl"
            reasons.append(f"candidate_route_missing_or_http_{vis_http}")
        elif int_issues:
            status = "interaction_broken"
            reasons.extend(int_issues)
        elif is_qr_boundary:
            status = "upgraded_from_qr"
            reasons.append("source_pc_qr_boundary_upgraded_to_interactive")
        else:
            vis_bad = False
            if vis_ssim is not None and vis_ssim < ssim_threshold:
                vis_bad = True
                reasons.append(f"low_ssim:{vis_ssim:.3f}<{ssim_threshold}")
            if bf_ssim is not None and bf_ssim < below_fold_ssim_threshold:
                vis_bad = True
                reasons.append(f"low_below_fold_ssim:{bf_ssim:.3f}<{below_fold_ssim_threshold}")
            if text_f1 is not None and text_f1 < text_f1_threshold:
                vis_bad = True
                reasons.append(f"low_text_f1:{text_f1:.3f}<{text_f1_threshold}")
            if loc_repairs:
                vis_bad = True
                reasons.append(f"verifier_local_repair:{len(loc_repairs)}")
            if vis_bad:
                status = "visual_mismatch"

        # Check in-page states on this route that lack screenshots -> enqueue action_path recapture!
        in_page_summary: list[dict[str, Any]] = []
        for st in snap.get("in_page_states") or []:
            if not isinstance(st, dict):
                continue
            has_shot = bool(st.get("screenshot_path") or st.get("screenshot"))
            sid = str(st.get("state_id") or "")
            in_page_summary.append(
                {
                    "state_id": sid,
                    "trigger_label": str(st.get("trigger_label") or "")[:60],
                    "has_screenshot": has_shot,
                }
            )
            if not has_shot and src_url and st.get("transition_kind") != "js_navigation":
                if _classify_scope is not None and _classify_scope(src_route, src_url).get("tier") == "boundary":
                    recap_filter_stats["action_boundary_skipped"] += 1
                    continue
                act_fam = _template_family_key(src_route)
                act_key = f"{src_route}::{sid or stem}"
                if act_key in seen_action_keys or src_url in attempted_recap_keys or src_route in attempted_recap_keys:
                    recap_filter_stats["attempted_skipped"] += 1
                    continue
                if (max_action_paths_total > 0 and len(action_path_requests) >= max_action_paths_total) or (
                    action_family_counts.get(act_fam, 0) >= 2
                ):
                    recap_filter_stats["action_cap_skipped"] += 1
                    continue
                seen_action_keys.add(act_key)
                action_family_counts[act_fam] = action_family_counts.get(act_fam, 0) + 1
                steps = st.get("action_path") or [
                    {
                        "action": "click",
                        "selector": str(st.get("trigger_selector") or ""),
                        "label": str(st.get("trigger_label") or ""),
                    }
                ]
                action_path_requests.append(
                    {
                        "kind": "missing_in_page_state_screenshot",
                        "url": src_url,
                        "state_id": sid or f"{stem}_state",
                        "steps": steps,
                    }
                )

        route_entries.append(
            {
                "route_id": stem,
                "source_route": src_route,
                "source_url": src_url,
                "local_route": local_route if local_exists else None,
                "route_resolution": resolution,
                "family": _family_bucket(local_route if local_exists else src_route),
                "status": status,
                "reasons": reasons,
                "evidence": {
                    "visible_png": has_vis_png,
                    "full_png": has_full_png,
                    "dom_html": has_dom_html,
                    "styles_json": has_styles,
                    "in_page_states_count": len(in_page_summary),
                },
                "metrics": {
                    "http_status": vis_http,
                    "ssim": vis_ssim,
                    "below_fold_ssim": bf_ssim,
                    "text_f1": text_f1,
                    "browser_checked": local_route in browser_by_route,
                },
            }
        )

    # 2. Add uncaptured nav families & suggested recaptures from coverage_report.json
    for nav in coverage.get("uncaptured_nav_families") or []:
        u = str(nav.get("url") or "")
        rt = str(nav.get("canonical_local_route") or nav.get("route_family") or "/")
        if is_low_value_seo_url(u, str(nav.get("label") or "")) or rt in seen_source_routes:
            continue
        seen_source_routes.add(rt)
        route_entries.append(
            {
                "route_id": "",
                "source_route": rt,
                "source_url": u,
                "local_route": None,
                "route_resolution": "unmapped",
                "family": _family_bucket(rt),
                "status": "missing_evidence",
                "reasons": ["uncaptured_nav_family"],
                "evidence": {"visible_png": False, "full_png": False, "dom_html": False, "styles_json": False, "in_page_states_count": 0},
                "metrics": {"http_status": 0, "ssim": None, "below_fold_ssim": None, "text_f1": None, "browser_checked": False},
            }
        )
        _enqueue_url(u, kind="uncaptured_nav_family", route_family=normalize_route_family(rt), reason="Primary nav family not yet captured")

    for rec in coverage.get("suggested_recapture") or []:
        if isinstance(rec, dict) and rec.get("url"):
            _enqueue_url(
                str(rec["url"]),
                kind=str(rec.get("kind") or "suggested_recapture"),
                route_family=str(rec.get("route_family") or "/"),
                reason=str(rec.get("action") or "Suggested by coverage_report.json"),
            )

    # 3. Also check Verifier evidence_gap failures that reference routes not yet in recapture queue
    seed_url = str((_read_json(graph_dir / "static_prior.json")).get("seed_url") or "")
    for rt, gaps in evidence_gap_routes.items():
        if seed_url and rt.startswith("/"):
            _enqueue_url(
                urllib.parse.urljoin(seed_url, rt),
                kind="verifier_evidence_gap",
                route_family=normalize_route_family(rt),
                reason=str(gaps[0].get("observed") or "Verifier requested evidence_gap recapture")[:160],
            )

    # 4. Identify ungrounded candidate routes (local static GET routes with zero source capture match)
    ignore_local = {"/_reset", "/_health", "/favicon.ico", "/signin", "/signout", "/logout", "/dual", "/multi", "/triple"}
    ungrounded_candidate_routes = sorted(
        r
        for r in static_registered
        if r not in matched_local_routes
        and r not in ignore_local
        and not r.startswith(("/m/", "/desktop"))
        and r != "/m"
    )

    # 5. Aggregate counts & Affected-Shard Repair Plan
    counts: dict[str, int] = {
        "verified_1to1": 0,
        "upgraded_from_qr": 0,
        "risk_blocked": 0,
        "headless_degraded": 0,
        "missing_evidence": 0,
        "missing_impl": 0,
        "visual_mismatch": 0,
        "interaction_broken": 0,
    }
    do_not_fabricate_routes: list[str] = []
    fabricated_over_blocked: list[str] = []
    for entry in route_entries:
        st = entry["status"]
        counts[st] = counts.get(st, 0) + 1
        if st in ("risk_blocked", "headless_degraded"):
            do_not_fabricate_routes.append(entry["source_route"])
            if "fabricated_over_blocked_evidence" in (entry.get("reasons") or []):
                fabricated_over_blocked.append(entry["local_route"] or entry["source_route"])

    total_entries = len(route_entries)
    good_entries = counts["verified_1to1"] + counts["upgraded_from_qr"]
    verified_pct = round(good_entries * 100.0 / max(1, total_entries), 1)

    shards_map: dict[str, dict[str, Any]] = {}
    frozen_verified_routes: list[str] = []
    for entry in route_entries:
        fam = entry["family"]
        if entry["status"] in ("verified_1to1", "upgraded_from_qr"):
            if entry["local_route"]:
                frozen_verified_routes.append(entry["local_route"])
            continue
        shard = shards_map.setdefault(
            fam,
            {
                "family": fam,
                "needs_recapture": False,
                "needs_local_repair": False,
                "routes": [],
            },
        )
        if entry["status"] in ("missing_evidence", "headless_degraded", "risk_blocked"):
            shard["needs_recapture"] = True
        else:
            shard["needs_local_repair"] = True
        shard["routes"].append(
            {
                "source_route": entry["source_route"],
                "local_route": entry["local_route"],
                "status": entry["status"],
                "reasons": entry["reasons"],
            }
        )

    # Include interaction-broken mobile/local routes not in source_entries into affected shards
    for rt, issues in interaction_issues_by_route.items():
        if rt not in matched_local_routes:
            fam = _family_bucket(rt)
            shard = shards_map.setdefault(
                fam,
                {"family": fam, "needs_recapture": False, "needs_local_repair": True, "routes": []},
            )
            shard["needs_local_repair"] = True
            shard["routes"].append(
                {"source_route": rt, "local_route": rt, "status": "interaction_broken", "reasons": issues}
            )

    is_fully_1to1 = (
        total_entries > 0
        and counts["missing_evidence"] == 0
        and counts["risk_blocked"] == 0
        and counts["headless_degraded"] == 0
        and counts["missing_impl"] == 0
        and counts["visual_mismatch"] == 0
        and counts["interaction_broken"] == 0
        and len(interaction_issues_by_route) == 0
    )

    visible_recapture_requests = [r for r in recapture_requests if r.get("requires_headed")]

    source_link_404_audit = _audit_source_linked_404s(
        flask_app,
        routes_dir,
        graph,
        seed_url,
        _classify_scope,
    )

    ledger = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "candidate_root": str(candidate_root),
        "evidence_dir": str(evidence_dir),
        "is_fully_1to1": is_fully_1to1,
        "overall_1to1_pct": verified_pct,
        "total_source_routes": total_entries,
        "counts": counts,
        "ungrounded_candidate_routes_count": len(ungrounded_candidate_routes),
        "ungrounded_candidate_routes": ungrounded_candidate_routes[:40],
        "do_not_fabricate_routes": sorted(set(do_not_fabricate_routes)),
        "fabricated_over_blocked_routes": sorted(set(fabricated_over_blocked)),
        "recapture_url_count": len(recapture_requests),
        "visible_recapture_url_count": len(visible_recapture_requests),
        "recapture_action_path_count": len(action_path_requests),
        "source_link_404_core_count": source_link_404_audit["core_404_count"],
        "source_link_404_core_families_count": len(source_link_404_audit["core_404_families"]),
        "source_link_404_core_families": source_link_404_audit["core_404_families"][:15],
        "affected_shards_count": len(shards_map),
        "entries": route_entries,
    }
    recapture_bundle = {
        "schema_version": 1,
        "generated_at": ledger["generated_at"],
        "requests": recapture_requests,
        "visible_recapture_requests": visible_recapture_requests,
        "action_paths": action_path_requests,
        "filter_stats": recap_filter_stats,
    }
    affected_shards = {
        "schema_version": 1,
        "generated_at": ledger["generated_at"],
        "is_fully_1to1": is_fully_1to1,
        "frozen_verified_routes": sorted(set(frozen_verified_routes)),
        "affected_shards": sorted(shards_map.values(), key=lambda s: (-len(s["routes"]), s["family"])),
    }
    return {
        "ledger": ledger,
        "recapture_bundle": recapture_bundle,
        "affected_shards": affected_shards,
        "source_link_404_audit": source_link_404_audit,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Web 1:1 Fidelity Ledger, Auto-Recapture Queue & Affected Shards")
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--browser-report", type=Path, default=None)
    parser.add_argument("--visual-report", type=Path, default=None)
    parser.add_argument("--repair-package", type=Path, default=None)
    parser.add_argument("--route-map", type=Path, default=None)
    parser.add_argument("--ssim-threshold", type=float, default=0.55)
    parser.add_argument("--below-fold-ssim-threshold", type=float, default=0.42)
    parser.add_argument("--text-f1-threshold", type=float, default=0.35)
    parser.add_argument("--require-full-page-evidence", action="store_true")
    parser.add_argument("--recapture-attempts", type=Path, default=None)
    args = parser.parse_args(argv)

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    result = build_fidelity_ledger(
        candidate_root=args.candidate,
        evidence_dir=args.evidence_dir,
        browser_report_path=args.browser_report,
        visual_report_path=args.visual_report,
        repair_package_path=args.repair_package,
        route_map_path=args.route_map,
        ssim_threshold=args.ssim_threshold,
        below_fold_ssim_threshold=args.below_fold_ssim_threshold,
        text_f1_threshold=args.text_f1_threshold,
        require_full_page_evidence=bool(args.require_full_page_evidence),
        recapture_attempts_path=args.recapture_attempts or (out_dir / "recapture-attempts.json"),
    )
    (out_dir / "fidelity_ledger.json").write_text(
        json.dumps(result["ledger"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "web_recapture_requests.json").write_text(
        json.dumps(result["recapture_bundle"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "affected_shards.json").write_text(
        json.dumps(result["affected_shards"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "source_link_404_audit.json").write_text(
        json.dumps(result["source_link_404_audit"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    summary = {k: v for k, v in result["ledger"].items() if k != "entries"}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
