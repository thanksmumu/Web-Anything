#!/usr/bin/env python3
"""WebAnything Multi-Dimensional Quality Scorecard Engine (v1).

Synthesizes deterministic preflight evidence (Web or Android APK), interactive/reset verification,
and an independent blind VLM Craft Rubric (`craft-rubric.json`) into a transparent, non-inflatable
5-dimension quality scorecard (`quality-scorecard.json` + `quality-scorecard.md`):

  1. functional_reliability      (0-100): HTTP 200, runtime hygiene, click pass rate, stateful reset
  2. route_and_grounding_coverage(0-100): primary-nav coverage, XML/DOM grounding, route breadth
  3. layout_and_content_fidelity (0-100): coarse layout corr, dilated edge F1, SSIM, Text F1, controls
  4. visual_perception_and_craft (0-100): active-ink pixel sim (no white-bg inflation!), active palette,
                                          worst-zone penalty, SVG/upscale craft hygiene
  5. vlm_craft_rubric            (0-100): independent blind 5-axis craft rating (1-5 -> 0-100 via
                                          (score-1)/4*100) with deterministic anti-inflation caps

Zero external dependencies beyond Python stdlib.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CRAFT_AXES = (
    "icon_and_asset_craft",
    "typography_and_density",
    "chrome_and_native_feel",
    "layout_and_ia_match",
    "content_authenticity",
)


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, val))


def _score_functional_reliability(
    pf_diff: dict[str, Any] | None,
    pf_browser: dict[str, Any] | None,
    pf_reset: dict[str, Any] | None,
    click_cov: dict[str, Any] | None,
    verifier_res: dict[str, Any] | None,
) -> dict[str, Any]:
    score = 100.0
    deductions: list[str] = []

    routes = (pf_diff or {}).get("routes") or []
    http_fail = sum(1 for r in routes if int(r.get("http_status") or 0) >= 400)
    broken_imgs = sum(len((r.get("runtime_hygiene") or {}).get("broken_images") or []) for r in routes)
    js_errs = sum(
        len((r.get("runtime_hygiene") or {}).get("console_errors") or [])
        + len((r.get("runtime_hygiene") or {}).get("page_errors") or [])
        for r in routes
    )
    overflow_routes = sum(1 for r in routes if int((r.get("runtime_hygiene") or {}).get("overflow_px") or 0) > 0)
    svg_text = sum(int((r.get("runtime_hygiene") or {}).get("svg_text_nodes") or 0) for r in routes)
    meta_leaks = sum(len(r.get("meta_copy_leaks") or []) for r in routes)

    if http_fail:
        p = min(40.0, http_fail * 15.0)
        score -= p
        deductions.append(f"HTTP>=400 on {http_fail} route(s) (-{p:.1f})")
    if broken_imgs:
        p = min(25.0, broken_imgs * 5.0)
        score -= p
        deductions.append(f"{broken_imgs} broken image(s) (-{p:.1f})")
    if js_errs:
        p = min(25.0, js_errs * 8.0)
        score -= p
        deductions.append(f"{js_errs} JS console/page error(s) (-{p:.1f})")
    if overflow_routes:
        p = min(20.0, overflow_routes * 6.0)
        score -= p
        deductions.append(f"horizontal overflow on {overflow_routes} route(s) (-{p:.1f})")
    if svg_text:
        p = min(10.0, svg_text * 3.0)
        score -= p
        deductions.append(f"{svg_text} synthetic <svg><text> node(s) (-{p:.1f})")
    if meta_leaks:
        p = min(15.0, meta_leaks * 4.0)
        score -= p
        deductions.append(f"{meta_leaks} simulation meta-copy leak(s) (-{p:.1f})")

    if isinstance(pf_browser, dict) and pf_browser.get("critical_failures"):
        p = min(30.0, len(pf_browser["critical_failures"]) * 10.0)
        score -= p
        deductions.append(f"preflight-browser critical failures (-{p:.1f})")

    if isinstance(pf_reset, dict) and pf_reset.get("status") not in (None, "passed"):
        score -= 25.0
        deductions.append("preflight-reset failed (-25.0)")

    # Click coverage & stateful reset verification
    click_pass_rate = None
    if isinstance(click_cov, dict):
        checks = click_cov.get("checks") or click_cov.get("interactions") or click_cov.get("controls") or []
        if isinstance(checks, list) and checks:
            passed = sum(
                1 for c in checks
                if isinstance(c, dict) and (c.get("passed") is True or str(c.get("status") or "").lower() == "passed")
            )
            click_pass_rate = round(passed / len(checks), 4)
            if click_pass_rate < 1.0:
                p = round((1.0 - click_pass_rate) * 30.0, 1)
                score -= p
                deductions.append(f"interactive pass rate {passed}/{len(checks)} (-{p:.1f})")

    reset_gate = ((verifier_res or {}).get("gates") or {}).get("reset_determinism")
    if isinstance(reset_gate, dict) and str(reset_gate.get("status") or "").lower() not in ("", "passed"):
        score -= 25.0
        deductions.append("reset_determinism gate failed (-25.0)")

    return {
        "score": round(_clamp(score), 1),
        "http_failures": http_fail,
        "broken_images": broken_imgs,
        "js_errors": js_errs,
        "overflow_routes": overflow_routes,
        "meta_copy_leaks": meta_leaks,
        "click_pass_rate": click_pass_rate,
        "deductions": deductions,
    }


def _score_coverage(pf_diff: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(pf_diff, dict):
        return {"score": 0.0, "primary_nav_ratio": 0.0, "grounding_ratio": 0.0, "routes_compared": 0}
    routes = pf_diff.get("routes") or []
    n_routes = len(routes)

    # Primary nav coverage (APK primary_nav_coverage or Web subpage_coverage)
    pnav = pf_diff.get("primary_nav_coverage")
    subcov = pf_diff.get("subpage_coverage")
    missing_tabs: list[str] = []
    if isinstance(pnav, dict) and pnav.get("coverage_ratio") is not None:
        nav_ratio = float(pnav["coverage_ratio"])
        missing_tabs = list(pnav.get("missing_primary_tabs") or [])
    elif isinstance(subcov, dict) and subcov.get("candidate_nav_families"):
        total_fams = len(subcov["candidate_nav_families"])
        uncap = len(subcov.get("uncaptured_nav_families") or [])
        nav_ratio = max(0.0, (total_fams - uncap) / max(1, total_fams))
        missing_tabs = list(subcov.get("uncaptured_nav_families") or [])
    else:
        nav_ratio = 1.0 if n_routes > 0 else 0.0

    # XML / DOM text grounding ratio
    grounded = sum(
        1 for r in routes
        if r.get("xml_available") is True or (isinstance(r.get("text_f1"), dict) and r["text_f1"].get("source_tokens", 0) > 0)
    )
    grounding_ratio = grounded / max(1, n_routes) if n_routes else 0.0

    # Breadth factor: 8+ distinct routes = full breadth credit
    breadth_ratio = min(1.0, n_routes / 8.0)

    score = 100.0 * (0.50 * nav_ratio + 0.30 * grounding_ratio + 0.20 * breadth_ratio)
    return {
        "score": round(_clamp(score), 1),
        "routes_compared": n_routes,
        "grounded_routes": grounded,
        "primary_nav_ratio": round(nav_ratio, 4),
        "grounding_ratio": round(grounding_ratio, 4),
        "breadth_ratio": round(breadth_ratio, 4),
        "missing_primary_tabs": missing_tabs,
    }


def _score_route_layout_and_perception(route_entry: dict[str, Any]) -> dict[str, Any]:
    vis = route_entry.get("visual") or {}
    ssim = float(vis.get("ssim") or 0.0)
    pix = float(vis.get("pixel_similarity") or 0.0)
    # Fall back gracefully if older preflight-diff.json lacks new perceptual keys
    active_pix = float(vis.get("active_pixel_similarity", pix))
    active_pal = float(vis.get("active_palette_cosine", 0.85))
    edge_f1 = float(vis.get("dilated_edge_f1", ssim))
    coarse_corr = float(vis.get("coarse_layout_corr", ssim))

    top_regs = vis.get("top_mismatch_regions") or []
    top3_diff = (
        sum(float(r.get("diff_score") or 0.0) for r in top_regs[:3]) / len(top_regs[:3])
        if top_regs
        else 0.0
    )
    top1_diff = float(top_regs[0].get("diff_score") or 0.0) if top_regs else 0.0

    tf_dict = route_entry.get("text_f1")
    text_f1 = float(tf_dict["f1"]) if isinstance(tf_dict, dict) and tf_dict.get("f1") is not None else None

    # Layout & Content score (0-100)
    if text_f1 is not None:
        layout_raw = 0.35 * coarse_corr + 0.30 * edge_f1 + 0.15 * ssim + 0.20 * text_f1
    else:
        layout_raw = 0.44 * coarse_corr + 0.36 * edge_f1 + 0.20 * ssim

    # Control parity penalty
    src_ctrl = route_entry.get("source_visible_controls")
    cand_ctrl = route_entry.get("candidate_visible_controls")
    ctrl_penalty = 0.0
    if isinstance(src_ctrl, int) and isinstance(cand_ctrl, int) and max(src_ctrl, cand_ctrl) > 0:
        rel_delta = abs(cand_ctrl - src_ctrl) / max(src_ctrl, cand_ctrl)
        if rel_delta > 0.35:
            ctrl_penalty = min(12.0, (rel_delta - 0.35) * 20.0)
    if route_entry.get("control_bloat_detected"):
        ctrl_penalty += 8.0
    layout_score = _clamp(layout_raw * 100.0 - ctrl_penalty)

    # Visual Perception & Craft score (0-100)
    craft = route_entry.get("craft_signals") or {}
    prim_ratio = float(craft.get("primitive_svg_ratio") or 0.0)
    upscaled_cnt = len((route_entry.get("runtime_hygiene") or {}).get("upscaled_images") or [])
    asset_craft = max(0.0, 1.0 - 0.45 * prim_ratio - min(0.5, upscaled_cnt * 0.15))

    perc_raw = (
        0.40 * active_pix
        + 0.25 * active_pal
        + 0.25 * max(0.0, 1.0 - top3_diff)
        + 0.10 * asset_craft
    )
    perception_score = _clamp(perc_raw * 100.0)

    return {
        "stem": route_entry.get("stem"),
        "route": route_entry.get("route"),
        "layout_score": round(layout_score, 1),
        "perception_score": round(perception_score, 1),
        "ssim": round(ssim, 4),
        "pixel_similarity": round(pix, 4),
        "active_pixel_similarity": round(active_pix, 4),
        "active_palette_cosine": round(active_pal, 4),
        "dilated_edge_f1": round(edge_f1, 4),
        "coarse_layout_corr": round(coarse_corr, 4),
        "text_f1": round(text_f1, 4) if text_f1 is not None else None,
        "top1_diff_score": round(top1_diff, 4),
        "primitive_svg_ratio": round(prim_ratio, 4),
    }


def _score_vlm_craft_rubric(
    rubric: dict[str, Any] | None,
    det_by_stem: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(rubric, dict) or not isinstance(rubric.get("routes"), list) or not rubric["routes"]:
        return {
            "status": "unscored",
            "score": None,
            "mean_rating_5": None,
            "axis_means_5": {},
            "anti_inflation_adjustments": [],
            "route_scores": [],
        }

    adjustments: list[dict[str, Any]] = []
    axis_totals = {ax: [] for ax in CRAFT_AXES}
    route_scores: list[dict[str, Any]] = []

    for item in rubric["routes"]:
        if not isinstance(item, dict):
            continue
        stem = str(item.get("stem") or item.get("route") or "")
        raw_scores = item.get("scores") or {}
        flaws = [str(f).strip() for f in (item.get("observed_flaws") or []) if str(f).strip()]
        det = det_by_stem.get(stem) or {}

        cleaned: dict[str, float] = {}
        for ax in CRAFT_AXES:
            v = float(raw_scores.get(ax, 1.0))
            cleaned[ax] = max(1.0, min(5.0, v))

        raw_mean = sum(cleaned.values()) / len(CRAFT_AXES)

        # Anti-Inflation Guard 1: Mandatory flaw evidence for any non-perfect route (< 4.8)
        if raw_mean < 4.8 and len(flaws) == 0:
            for ax in CRAFT_AXES:
                cleaned[ax] = min(cleaned[ax], 3.0)
            adjustments.append({
                "stem": stem,
                "reason": "missing_observed_flaws_citation",
                "detail": "Capped route axes at 3.0/5 because observed_flaws was empty",
            })

        # Anti-Inflation Guard 2: Cross-check against deterministic active-ink & worst-zone diff
        active_pix = det.get("active_pixel_similarity")
        top1_diff = det.get("top1_diff_score")
        if (isinstance(active_pix, (int, float)) and active_pix < 0.72) or (
            isinstance(top1_diff, (int, float)) and top1_diff >= 0.62
        ):
            for ax in ("layout_and_ia_match", "chrome_and_native_feel"):
                if cleaned[ax] > 3.5:
                    old_v = cleaned[ax]
                    cleaned[ax] = 3.5
                    adjustments.append({
                        "stem": stem,
                        "axis": ax,
                        "reason": "deterministic_visual_disagreement",
                        "detail": f"Capped {ax} {old_v:.1f}->3.5 (active_pix={active_pix}, top1_diff={top1_diff})",
                    })

        # Anti-Inflation Guard 3: High crude-SVG ratio cannot claim 4.0+ icon craft
        prim_ratio = det.get("primitive_svg_ratio")
        if isinstance(prim_ratio, (int, float)) and prim_ratio >= 0.75 and cleaned["icon_and_asset_craft"] > 3.5:
            old_v = cleaned["icon_and_asset_craft"]
            cleaned["icon_and_asset_craft"] = 3.5
            adjustments.append({
                "stem": stem,
                "axis": "icon_and_asset_craft",
                "reason": "high_primitive_svg_ratio",
                "detail": f"Capped icon_and_asset_craft {old_v:.1f}->3.5 (primitive_svg_ratio={prim_ratio:.2f})",
            })

        adj_mean = sum(cleaned.values()) / len(CRAFT_AXES)
        # Honest mapping: 1.0 -> 0, 3.0 -> 50, 4.0 -> 75, 5.0 -> 100
        pct = round(_clamp((adj_mean - 1.0) / 4.0 * 100.0), 1)
        for ax in CRAFT_AXES:
            axis_totals[ax].append(cleaned[ax])

        route_scores.append({
            "stem": stem,
            "route": item.get("route") or det.get("route"),
            "rating_5": round(adj_mean, 2),
            "score_100": pct,
            "axes": {k: round(v, 2) for k, v in cleaned.items()},
            "observed_flaws": flaws,
            "human_distinguishable_in_seconds": item.get("human_distinguishable_in_seconds"),
        })

    if not route_scores:
        return {"status": "unscored", "score": None, "mean_rating_5": None, "axis_means_5": {}, "anti_inflation_adjustments": [], "route_scores": []}

    mean_5 = sum(r["rating_5"] for r in route_scores) / len(route_scores)
    overall_100 = round(_clamp((mean_5 - 1.0) / 4.0 * 100.0), 1)
    axis_means = {ax: round(sum(vals) / len(vals), 2) for ax, vals in axis_totals.items() if vals}

    return {
        "status": "scored",
        "judge_role": rubric.get("judge_role", "independent_blind_vlm_craft_judge"),
        "routes_scored": len(route_scores),
        "mean_rating_5": round(mean_5, 2),
        "score": overall_100,
        "axis_means_5": axis_means,
        "anti_inflation_adjustments": adjustments,
        "route_scores": route_scores,
    }


def _assign_tier(
    overall: float,
    func_s: float,
    cov_s: float,
    vlm_s: float | None,
    release_gate: str,
) -> str:
    if overall >= 90.0 and func_s >= 95.0 and cov_s >= 90.0 and (vlm_s is not None and vlm_s >= 85.0) and release_gate == "passed":
        return "S (Production Indistinguishable)"
    if overall >= 80.0 and func_s >= 90.0 and (vlm_s is None or vlm_s >= 75.0):
        return "A (High-Fidelity Ready)"
    if overall >= 68.0 and func_s >= 80.0:
        return "B (Usable Simulation, Craft Gaps)"
    if overall >= 52.0 and func_s >= 60.0:
        return "C (Functional Skeleton, Clear Visual Gaps)"
    return "D (Early Draft / Runtime Defective)"


def compute_scorecard(verifier_dir: Path) -> dict[str, Any]:
    vdir = verifier_dir.resolve()
    pf_diff = _read_json(vdir / "preflight-diff.json")
    pf_browser = _read_json(vdir / "preflight-browser.json")
    pf_reset = _read_json(vdir / "preflight-reset.json")
    click_cov = _read_json(vdir / "click-coverage.json")
    verifier_res = _read_json(vdir / "verifier-result.json")
    repair_pkg = _read_json(vdir / "repair-package.json")
    craft_rubric = _read_json(vdir / "craft-rubric.json")

    func = _score_functional_reliability(pf_diff, pf_browser, pf_reset, click_cov, verifier_res)
    cov = _score_coverage(pf_diff)

    routes = (pf_diff or {}).get("routes") or []
    det_routes = [_score_route_layout_and_perception(r) for r in routes]
    det_by_stem = {str(r["stem"]): r for r in det_routes}

    layout_mean = round(sum(r["layout_score"] for r in det_routes) / max(1, len(det_routes)), 1) if det_routes else 0.0
    perc_mean = round(sum(r["perception_score"] for r in det_routes) / max(1, len(det_routes)), 1) if det_routes else 0.0

    vlm = _score_vlm_craft_rubric(craft_rubric, det_by_stem)
    vlm_score = vlm["score"]

    if vlm_score is not None:
        overall = round(
            0.25 * func["score"]
            + 0.15 * cov["score"]
            + 0.20 * layout_mean
            + 0.15 * perc_mean
            + 0.25 * vlm_score,
            1,
        )
        scoring_mode = "full_5d_deterministic_plus_blind_vlm"
    else:
        overall = round(
            0.33 * func["score"]
            + 0.20 * cov["score"]
            + 0.27 * layout_mean
            + 0.20 * perc_mean,
            1,
        )
        scoring_mode = "partial_4d_deterministic_only_no_vlm"

    release_gate = str((verifier_res or {}).get("status") or "unknown").lower()
    tier = _assign_tier(overall, func["score"], cov["score"], vlm_score, release_gate)

    # Identify top bottlenecks
    dims = [
        ("functional_reliability", func["score"]),
        ("route_and_grounding_coverage", cov["score"]),
        ("layout_and_content_fidelity", layout_mean),
        ("visual_perception_and_craft", perc_mean),
    ]
    if vlm_score is not None:
        dims.append(("vlm_craft_rubric", vlm_score))
    dims.sort(key=lambda kv: kv[1])

    # Merge VLM per-route score into per-route breakdown
    vlm_by_stem = {r["stem"]: r for r in vlm.get("route_scores") or []}
    per_route: list[dict[str, Any]] = []
    for dr in det_routes:
        vr = vlm_by_stem.get(str(dr["stem"]))
        per_route.append({
            **dr,
            "vlm_rating_5": vr["rating_5"] if vr else None,
            "vlm_score_100": vr["score_100"] if vr else None,
            "vlm_axes": vr["axes"] if vr else None,
            "vlm_flaws": vr["observed_flaws"] if vr else [],
        })

    return {
        "schema_version": 1,
        "site_id": (verifier_res or {}).get("site_id") or (craft_rubric or {}).get("site_id") or "unknown",
        "scoring_mode": scoring_mode,
        "release_gate_status": release_gate,
        "overall_score": overall,
        "quality_tier": tier,
        "weakest_dimensions": [{"dimension": k, "score": v} for k, v in dims[:3]],
        "dimensions": {
            "functional_reliability": func,
            "route_and_grounding_coverage": cov,
            "layout_and_content_fidelity": {"score": layout_mean},
            "visual_perception_and_craft": {"score": perc_mean},
            "vlm_craft_rubric": vlm,
        },
        "repair_summary": (repair_pkg or {}).get("routing_summary"),
        "per_route": per_route,
    }


def render_markdown(card: dict[str, Any]) -> str:
    dims = card["dimensions"]
    vlm = dims["vlm_craft_rubric"]
    if vlm["score"] is not None:
        vlm_evidence = (
            f"mean={vlm['mean_rating_5']}/5.0 across {vlm['routes_scored']} routes; "
            f"anti_inflation_caps={len(vlm['anti_inflation_adjustments'])}"
        )
    else:
        vlm_evidence = "craft-rubric.json absent (never fabricated)"
    lines = [
        f"# WebAnything 5-Dimension Quality Scorecard — `{card['site_id']}`",
        "",
        f"- **Scoring Mode**: `{card['scoring_mode']}`",
        f"- **Engineering Release Gate**: `{card['release_gate_status'].upper()}`",
        f"- **Overall Score**: **`{card['overall_score']} / 100`** — **{card['quality_tier']}**",
        "",
        "## 1. Five-Dimension Breakdown",
        "",
        "| Dimension | Weight | Score (0–100) | Key Evidence |",
        "| :--- | :---: | :---: | :--- |",
        f"| **1. Functional Reliability** | 25% | **{dims['functional_reliability']['score']}** | HTTP fails={dims['functional_reliability']['http_failures']}, broken_imgs={dims['functional_reliability']['broken_images']}, leaks={dims['functional_reliability']['meta_copy_leaks']}, click_pass={dims['functional_reliability']['click_pass_rate']} |",
        f"| **2. Route & Grounding Coverage** | 15% | **{dims['route_and_grounding_coverage']['score']}** | routes={dims['route_and_grounding_coverage']['routes_compared']}, primary_nav={dims['route_and_grounding_coverage']['primary_nav_ratio']:.0%}, grounded={dims['route_and_grounding_coverage']['grounded_routes']}/{dims['route_and_grounding_coverage']['routes_compared']}, missing_tabs={dims['route_and_grounding_coverage']['missing_primary_tabs']} |",
        f"| **3. Layout & Content Fidelity** | 20% | **{dims['layout_and_content_fidelity']['score']}** | Macro layout corr + dilated ±2px Edge F1 + SSIM + XML/DOM Text F1 |",
        f"| **4. Visual Perception & Craft** | 15% | **{dims['visual_perception_and_craft']['score']}** | Active-ink PixelSim (non-white only) + Active Palette + Top-3 Zone Penalty + SVG craft |",
        f"| **5. Independent VLM Craft Rubric** | 25% | **{vlm['score'] if vlm['score'] is not None else 'UNSCORED'}** | {vlm_evidence} |",
        "",
    ]
    if vlm.get("axis_means_5"):
        lines.extend([
            "### VLM Craft Sub-Axes (1.0–5.0 Blind Rating)",
            "",
            "| Icon & Asset Craft | Typography & Density | Chrome & Native Feel | Layout & IA Match | Content Authenticity |",
            "| :---: | :---: | :---: | :---: | :---: |",
            "| " + " | ".join(f"**{vlm['axis_means_5'].get(ax, '—')}**" for ax in CRAFT_AXES) + " |",
            "",
        ])

    lines.extend([
        "## 2. Per-Route Quality Matrix",
        "",
        "| Route | Layout | Perception | ActivePix | CoarseCorr | EdgeF1 | SSIM | TextF1 | VLM (/5) | Top Craft Flaw |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])
    for r in card["per_route"]:
        tf = f"{r['text_f1']:.3f}" if r["text_f1"] is not None else "—"
        vr = f"**{r['vlm_rating_5']:.2f}**" if r["vlm_rating_5"] is not None else "—"
        flaw = (r["vlm_flaws"][0][:68] + "…") if r["vlm_flaws"] and len(r["vlm_flaws"][0]) > 68 else (r["vlm_flaws"][0] if r["vlm_flaws"] else "—")
        lines.append(
            f"| `{r['stem']}` | {r['layout_score']} | {r['perception_score']} | {r['active_pixel_similarity']:.3f} | "
            f"{r['coarse_layout_corr']:.3f} | {r['dilated_edge_f1']:.3f} | {r['ssim']:.3f} | {tf} | {vr} | {flaw} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute WebAnything 5-Dimension Quality Scorecard")
    parser.add_argument("verifier_dir", type=Path)
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args()

    vdir = args.verifier_dir.resolve()
    card = compute_scorecard(vdir)
    out_json = (args.output_json or (vdir / "quality-scorecard.json")).resolve()
    out_md = (args.output_md or (vdir / "quality-scorecard.md")).resolve()
    out_json.write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    out_md.write_text(render_markdown(card), encoding="utf-8")
    print(
        f"SCORECARD_DONE site={card['site_id']} overall={card['overall_score']} tier={card['quality_tier']!r} "
        f"func={card['dimensions']['functional_reliability']['score']} "
        f"cov={card['dimensions']['route_and_grounding_coverage']['score']} "
        f"layout={card['dimensions']['layout_and_content_fidelity']['score']} "
        f"perc={card['dimensions']['visual_perception_and_craft']['score']} "
        f"vlm={card['dimensions']['vlm_craft_rubric']['score']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
