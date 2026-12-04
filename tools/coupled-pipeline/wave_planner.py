#!/usr/bin/env python3
"""Fork-Join Wave Planner, 3-Tier Coverage Contract Validator, and Split Verifier Scheduler.

Codifies the empirically validated multi-agent Full-mode build strategy:
  - Wave 1 (Serial Base Layer): shared shell, single baseline clock, auth/session,
    unified SQLite schema, and primary transactional exemplar.
  - Wave 2 (Parallel Disjoint Shards): contract-isolated feature shards owning
    exclusive `modules/<shard>.py`, `seeds/<idx>_<shard>.py`, `templates/<family>_*`,
    and `static/<shard>.*` without touching shared hotspots (`app.py`, `seed.db`, etc.).
  - Wave 3 (Serial Integrator + Deterministic Preflight): merges declarative seed
    fragments via `tools/build_seed.py`, validates 3-tier `coverage-manifest.json`,
    and runs `preflight_reset.py` + `preflight_browser.py`.
  - Wave 4 (Split Independent Verifier): runs Read-Only visual/navigation/search
    batches concurrently while isolating Stateful write + `/_reset` checks into a
    single serial batch to prevent SQLite race conditions.

Subcommands:
  plan               Build `wave-plan.json` from `evidence/web_graph/` or `coverage-manifest.json`.
  check-disjoint     Verify zero write-set collisions across Wave 2 parallel shards.
  validate-manifest  Validate 3-tier depth contract (`boundary_shell` | `interactive_read` |
                     `stateful_closed_loop`) on a `coverage-manifest.json`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any


VALID_DEPTH_TIERS = ("boundary_shell", "interactive_read", "stateful_closed_loop")
VALID_BOUNDARY_ARCHETYPES = {"qr_only_boundary", "auth_wall", "external_boundary"}

BASE_FAMILY_RE = re.compile(
    r"(^/$|home|shell|auth|login|signin|account|order|notification|profile|myinfo|core|nav)",
    re.IGNORECASE,
)

TRANSACTIONAL_FAMILY_RE = re.compile(
    r"(hotel|flight|train|vacation|tour|order|account|cart|checkout|gift|book|commerce|payment|shop|ticket|wallet)",
    re.IGNORECASE,
)

BOUNDARY_FAMILY_RE = re.compile(
    r"(bus|ferry|car|rental|transfer|charter|boundary|qr|app[-_]?download)",
    re.IGNORECASE,
)

SHARED_HOTSPOT_FILES: tuple[str, ...] = (
    "app.py",
    "db.py",
    "site_config.json",
    "instance_seed/seed.db",
    "instance/app.db",
    "seed.db",
    "instance.db",
    "coverage-manifest.json",
    "templates/base.html",
    "templates/_header.html",
    "templates/_sidebar.html",
    "templates/_footer.html",
    "static/shell.js",
    "assets/mirror.js",
)


def _slug(raw: str, fallback: str = "family") -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", str(raw or "")).strip("_").lower()
    return (s or fallback)[:32]


def infer_required_depth_tier(family: dict[str, Any]) -> str:
    """Infer the expected 3-tier coverage depth for a route family."""
    explicit = str(family.get("depth_tier") or family.get("recommended_depth_tier") or "").strip()
    if explicit in VALID_DEPTH_TIERS:
        return explicit
    archetype = str(family.get("source_archetype") or family.get("page_archetype") or "").strip().lower()
    if archetype in VALID_BOUNDARY_ARCHETYPES:
        return "boundary_shell"
    blob = " ".join(
        str(family.get(k) or "")
        for k in ("id", "name", "route", "canonical_family_name", "activity", "title_hint")
    )
    if family.get("risk_gate_count", 0) > 0 or TRANSACTIONAL_FAMILY_RE.search(blob):
        return "stateful_closed_loop"
    if archetype == "editorial":
        return "interactive_read"
    return "interactive_read"


def _families_from_prescan(graph_dir: Path) -> tuple[str, list[dict[str, Any]]]:
    graph_path = graph_dir / "graph.json"
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    site_id = str(graph.get("app_id") or graph.get("site_id") or graph_dir.name)
    risk_path = graph_dir / "risk_gates.json"
    risk_by_route: dict[str, int] = {}
    if risk_path.is_file():
        try:
            rg = json.loads(risk_path.read_text(encoding="utf-8"))
            for item in rg.get("risk_gates") or []:
                r = str(item.get("route") or "/")
                risk_by_route[r] = risk_by_route.get(r, 0) + 1
        except Exception:
            pass

    grouped: dict[str, dict[str, Any]] = {}
    for tpl in graph.get("templates") or []:
        route = str(tpl.get("activity") or tpl.get("canonical_family_name") or "/")
        seg = route.strip("/").split("/", 1)[0] if route.strip("/") else "home"
        fam_id = _slug(seg, fallback="home")
        archetype = str(tpl.get("page_archetype") or ("auth_wall" if tpl.get("auth_redirect_detected") else "interactive_app"))
        entry = grouped.setdefault(
            fam_id,
            {
                "id": fam_id,
                "routes": [],
                "source_archetype": archetype,
                "risk_gate_count": 0,
                "title_hints": [],
                "seo_noise_detected": False,
            },
        )
        if route not in entry["routes"]:
            entry["routes"].append(route)
        entry["risk_gate_count"] += risk_by_route.get(route, 0)
        if tpl.get("title_hint"):
            entry["title_hints"].append(str(tpl["title_hint"])[:60])
        if tpl.get("seo_noise", {}).get("seo_noise_detected"):
            entry["seo_noise_detected"] = True
        if archetype == "interactive_app":
            entry["source_archetype"] = "interactive_app"

    families: list[dict[str, Any]] = []
    for fam in grouped.values():
        fam["recommended_depth_tier"] = infer_required_depth_tier(fam)
        families.append(fam)
    return site_id, families


def plan_waves_from_families(
    site_id: str,
    families: list[dict[str, Any]],
    *,
    max_shards: int = 3,
    readonly_verifier_batches: int = 2,
) -> dict[str, Any]:
    """Generate a deterministic Fork-Join Wave Plan with disjoint write-set ownership."""
    max_shards = max(1, min(6, int(max_shards)))
    readonly_verifier_batches = max(1, min(4, int(readonly_verifier_batches)))

    wave1_families: list[dict[str, Any]] = []
    shardable_families: list[dict[str, Any]] = []

    for fam in families:
        fid = str(fam.get("id") or fam.get("name") or "family")
        routes = list(fam.get("routes") or [])
        tier = infer_required_depth_tier(fam)
        enriched = {
            "id": fid,
            "routes": routes,
            "source_archetype": fam.get("source_archetype") or fam.get("page_archetype") or "interactive_app",
            "target_depth_tier": tier,
            "seo_noise_detected": bool(fam.get("seo_noise_detected")),
        }
        is_base = (
            "/" in routes
            or bool(BASE_FAMILY_RE.search(fid))
            or any(r in {"/", "/signin", "/login", "/orders", "/my/home"} for r in routes)
        )
        if is_base:
            wave1_families.append(enriched)
        else:
            shardable_families.append(enriched)

    # Sort shardable families so heavier stateful modules spread evenly across shards
    tier_weight = {"stateful_closed_loop": 3, "interactive_read": 2, "boundary_shell": 1}
    shardable_families.sort(key=lambda f: (-tier_weight.get(f["target_depth_tier"], 1), f["id"]))

    num_shards = min(max_shards, len(shardable_families)) if shardable_families else 0
    buckets: list[list[dict[str, Any]]] = [[] for _ in range(num_shards)]
    bucket_loads = [0 for _ in range(num_shards)]
    for fam in shardable_families:
        target_idx = min(range(num_shards), key=lambda i: (bucket_loads[i], i))
        buckets[target_idx].append(fam)
        bucket_loads[target_idx] += tier_weight.get(fam["target_depth_tier"], 1)

    wave2_shards: list[dict[str, Any]] = []
    for idx, fams in enumerate(buckets):
        letter = chr(ord("a") + idx)
        shard_id = f"wave2_{letter}"
        seed_prefix = f"{10 + idx * 10:02d}"
        owned_files: list[str] = [
            f"modules/{shard_id}.py",
            f"seeds/{seed_prefix}_{shard_id}.py",
            f"static/{shard_id}.css",
            f"static/{shard_id}.js",
        ]
        for fam in fams:
            fslug = _slug(fam["id"])
            owned_files.append(f"templates/{fslug}_*.html")
        wave2_shards.append(
            {
                "shard_id": shard_id,
                "families": fams,
                "owned_files": owned_files,
                "forbidden_shared_files": list(SHARED_HOTSPOT_FILES),
                "exports": {
                    "route_installer": f"modules/{shard_id}.py::install(app, get_conn)",
                    "seed_fragment": f"seeds/{seed_prefix}_{shard_id}.py::apply_seed(conn)",
                },
            }
        )

    # Build Wave 4 Split Independent Verifier plan (Parallel Read-Only + Serial Stateful)
    all_families = wave1_families + shardable_families
    readonly_targets = [
        f for f in all_families if f["target_depth_tier"] in {"boundary_shell", "interactive_read"}
    ]
    stateful_targets = [
        f for f in all_families if f["target_depth_tier"] == "stateful_closed_loop"
    ]
    # Also include nav/shell read-only smoke checks even if all families are stateful
    if not readonly_targets and all_families:
        readonly_targets = [{"id": "global-nav-and-visual-shell", "routes": ["/"], "target_depth_tier": "interactive_read"}]

    ro_batch_count = min(readonly_verifier_batches, max(1, len(readonly_targets)))
    ro_batches: list[dict[str, Any]] = [
        {"batch_id": f"verify_readonly_{i + 1}", "mode": "read_only_parallel", "families": []}
        for i in range(ro_batch_count)
    ]
    for idx, fam in enumerate(readonly_targets):
        ro_batches[idx % ro_batch_count]["families"].append(fam["id"])

    verifier_plan = {
        "parallel_readonly_batches": ro_batches,
        "serial_stateful_batch": {
            "batch_id": "verify_stateful_serial",
            "mode": "stateful_serial_with_reset",
            "families": [f["id"] for f in stateful_targets],
            "required_assertions": [
                "sql_write_persists_across_reload",
                "zero_unintended_table_wipes",
                "post_reset_byte_identical",
            ],
        },
    }

    plan = {
        "schema_version": 1,
        "site_id": site_id,
        "architecture": "fork_join_wave_v1",
        "wave1_base": {
            "execution": "serial",
            "families": wave1_families,
            "owned_shared_files": list(SHARED_HOTSPOT_FILES),
            "exit_gates": ["preflight_reset.py", "preflight_browser.py"],
        },
        "wave2_parallel": {
            "execution": "parallel_disjoint" if len(wave2_shards) > 1 else "serial",
            "shard_count": len(wave2_shards),
            "shards": wave2_shards,
        },
        "wave3_integrate": {
            "execution": "serial",
            "steps": [
                "python3 -B tools/build_seed.py",
                "validate 3-tier coverage-manifest.json",
                "preflight_reset.py",
                "preflight_browser.py (including Dead CTA, Dead Link, Collapsed Media, Text Overlap probes)",
            ],
        },
        "wave4_verifier": verifier_plan,
    }
    plan["disjoint_check"] = verify_disjoint_shards(plan)
    return plan


def plan_waves_from_prescan(
    graph_dir: Path,
    *,
    max_shards: int = 3,
    readonly_verifier_batches: int = 2,
) -> dict[str, Any]:
    site_id, families = _families_from_prescan(graph_dir)
    return plan_waves_from_families(
        site_id,
        families,
        max_shards=max_shards,
        readonly_verifier_batches=readonly_verifier_batches,
    )


def verify_disjoint_shards(wave_plan: dict[str, Any]) -> dict[str, Any]:
    """Confirm Wave 2 parallel shards have zero overlapping owned files and zero hotspot collisions."""
    shards = (wave_plan.get("wave2_parallel") or {}).get("shards") or []
    owner_map: dict[str, str] = {}
    collisions: list[dict[str, str]] = []
    hotspot_violations: list[dict[str, str]] = []
    hotspots = set(SHARED_HOTSPOT_FILES)

    for shard in shards:
        sid = str(shard.get("shard_id") or "unknown")
        for fpath in shard.get("owned_files") or []:
            norm = str(fpath).strip().lstrip("./")
            if norm in hotspots:
                hotspot_violations.append({"shard_id": sid, "file": norm})
            if norm in owner_map and owner_map[norm] != sid:
                collisions.append({"file": norm, "shard_a": owner_map[norm], "shard_b": sid})
            else:
                owner_map[norm] = sid

    return {
        "passed": not collisions and not hotspot_violations,
        "collisions": collisions,
        "hotspot_violations": hotspot_violations,
    }


def validate_coverage_manifest(manifest: dict[str, Any], *, strict: bool = True) -> dict[str, Any]:
    """Validate the 3-Tier Coverage Depth Contract on a site's `coverage-manifest.json`."""
    families = manifest.get("families") or []
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    tier_counts: dict[str, int] = {t: 0 for t in VALID_DEPTH_TIERS}
    untyped_count = 0

    for fam in families:
        if not isinstance(fam, dict):
            continue
        fid = str(fam.get("id") or fam.get("name") or "unknown")
        status = str(fam.get("status") or "pending").lower()
        tier = str(fam.get("depth_tier") or "").strip()
        archetype = str(fam.get("source_archetype") or "").strip().lower()

        if status not in {"implemented", "verified", "passed"}:
            if strict:
                violations.append({"family": fid, "code": "FAMILY_INCOMPLETE", "detail": f"status={status!r}"})
            continue

        if tier not in VALID_DEPTH_TIERS:
            untyped_count += 1
            msg = {
                "family": fid,
                "code": "MISSING_DEPTH_TIER",
                "detail": "Implemented family must declare depth_tier in {boundary_shell, interactive_read, stateful_closed_loop}",
            }
            if strict:
                violations.append(msg)
            else:
                warnings.append(msg)
            continue

        tier_counts[tier] += 1

        if tier == "boundary_shell":
            if archetype not in VALID_BOUNDARY_ARCHETYPES:
                violations.append(
                    {
                        "family": fid,
                        "code": "UNJUSTIFIED_BOUNDARY_SHELL",
                        "detail": f"boundary_shell requires source_archetype in {sorted(VALID_BOUNDARY_ARCHETYPES)}, got {archetype!r}",
                    }
                )
        elif tier == "interactive_read":
            if TRANSACTIONAL_FAMILY_RE.search(fid) and archetype not in VALID_BOUNDARY_ARCHETYPES and not BOUNDARY_FAMILY_RE.search(fid):
                violations.append(
                    {
                        "family": fid,
                        "code": "SHALLOW_TRANSACTIONAL_FAMILY",
                        "detail": f"Transactional family {fid!r} is only interactive_read; expected stateful_closed_loop",
                    }
                )
        elif tier == "stateful_closed_loop":
            write_routes = fam.get("write_routes") or []
            tables = fam.get("tables") or []
            if not write_routes or not tables:
                violations.append(
                    {
                        "family": fid,
                        "code": "MISSING_STATEFUL_EVIDENCE",
                        "detail": "stateful_closed_loop requires non-empty write_routes and tables",
                    }
                )

    return {
        "schema_version": 1,
        "passed": len(violations) == 0,
        "families_total": len(families),
        "tier_counts": tier_counts,
        "untyped_implemented_count": untyped_count,
        "violations": violations,
        "warnings": warnings,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WebAnything Fork-Join Wave Planner & 3-Tier Coverage Validator")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="Generate wave-plan.json from web_graph dir or coverage-manifest.json")
    p_plan.add_argument("--graph-dir", type=Path, default=None, help="Path to evidence/web_graph directory")
    p_plan.add_argument("--manifest", type=Path, default=None, help="Path to coverage-manifest.json")
    p_plan.add_argument("--out", type=Path, required=True, help="Output wave-plan.json path")
    p_plan.add_argument("--max-shards", type=int, default=3)
    p_plan.add_argument("--readonly-batches", type=int, default=2)

    p_disjoint = sub.add_parser("check-disjoint", help="Verify Wave 2 shards have zero write collisions")
    p_disjoint.add_argument("wave_plan", type=Path)

    p_val = sub.add_parser("validate-manifest", help="Validate 3-tier depth contract on coverage-manifest.json")
    p_val.add_argument("manifest", type=Path)
    p_val.add_argument("--non-strict", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "plan":
        if args.graph_dir is not None and (args.graph_dir / "graph.json").is_file():
            plan = plan_waves_from_prescan(
                args.graph_dir.resolve(),
                max_shards=args.max_shards,
                readonly_verifier_batches=args.readonly_batches,
            )
        elif args.manifest is not None and args.manifest.is_file():
            data = json.loads(args.manifest.read_text(encoding="utf-8"))
            plan = plan_waves_from_families(
                str(data.get("site_id") or args.manifest.parent.name),
                list(data.get("families") or []),
                max_shards=args.max_shards,
                readonly_verifier_batches=args.readonly_batches,
            )
        else:
            print("error: provide --graph-dir (with graph.json) or --manifest", file=sys.stderr)
            return 2
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "ok", "out": str(args.out), "shards": plan["wave2_parallel"]["shard_count"], "disjoint": plan["disjoint_check"]["passed"]}, ensure_ascii=False))
        return 0 if plan["disjoint_check"]["passed"] else 2

    if args.cmd == "check-disjoint":
        plan = json.loads(args.wave_plan.read_text(encoding="utf-8"))
        res = verify_disjoint_shards(plan)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["passed"] else 2

    if args.cmd == "validate-manifest":
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
        res = validate_coverage_manifest(data, strict=not args.non_strict)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["passed"] else 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
