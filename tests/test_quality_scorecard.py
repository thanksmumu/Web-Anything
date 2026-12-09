from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw


REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools" / "coupled-pipeline"


def _load_tool(name: str):
    if str(TOOLS_DIR) not in sys.path:
        sys.path.insert(0, str(TOOLS_DIR))
    spec = importlib.util.spec_from_file_location(f"_test_{name}", TOOLS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_active_pixel_similarity_prevents_white_canvas_inflation(tmp_path: Path):
    """A mostly-white screen with wrong UI ink gets high raw PixelSim, but low active_pixel_similarity."""
    vd = _load_tool("preflight_visual_diff")
    src = tmp_path / "src.png"
    cand = tmp_path / "cand.png"

    im1 = Image.new("RGB", (390, 844), (255, 255, 255))
    d1 = ImageDraw.Draw(im1)
    d1.rectangle([16, 40, 374, 140], fill=(20, 110, 245))
    d1.rectangle([16, 170, 190, 230], fill=(240, 120, 30))
    im1.save(src)

    # Same mostly-white background, but UI ink shifted/wrong colors
    im2 = Image.new("RGB", (390, 844), (255, 255, 255))
    d2 = ImageDraw.Draw(im2)
    d2.rectangle([16, 40, 374, 140], fill=(235, 60, 75))
    d2.rectangle([200, 300, 374, 360], fill=(40, 180, 110))
    im2.save(cand)

    res = vd.compare_screenshots(src, cand)
    assert res["pixel_similarity"] > 0.88
    assert res["active_pixel_similarity"] < 0.72
    assert res["active_palette_cosine"] < 0.25
    assert "dilated_edge_f1" in res
    assert "coarse_layout_corr" in res


def test_coarse_layout_corr_stays_high_for_aligned_layout_and_drops_for_inverted(tmp_path: Path):
    vd = _load_tool("preflight_visual_diff")
    src = tmp_path / "src.png"
    same_layout = tmp_path / "same_layout.png"
    inverted = tmp_path / "inverted.png"

    im1 = Image.new("RGB", (390, 844), (245, 247, 250))
    d1 = ImageDraw.Draw(im1)
    d1.rectangle([0, 0, 390, 110], fill=(22, 119, 255))
    d1.rectangle([12, 140, 130, 310], fill=(60, 90, 120))
    d1.rectangle([12, 340, 130, 510], fill=(70, 100, 130))
    im1.save(src)

    # Slightly different photo tint in same slot -> macro layout still correlates strongly
    im2 = Image.new("RGB", (390, 844), (245, 247, 250))
    d2 = ImageDraw.Draw(im2)
    d2.rectangle([0, 0, 390, 110], fill=(28, 125, 250))
    d2.rectangle([12, 140, 130, 310], fill=(95, 75, 115))
    d2.rectangle([12, 340, 130, 510], fill=(85, 85, 125))
    im2.save(same_layout)

    # Dark bottom block instead of top header -> poor macro layout correlation
    im3 = Image.new("RGB", (390, 844), (245, 247, 250))
    d3 = ImageDraw.Draw(im3)
    d3.rectangle([0, 650, 390, 844], fill=(20, 30, 45))
    im3.save(inverted)

    r_good = vd.compare_screenshots(src, same_layout)
    r_bad = vd.compare_screenshots(src, inverted)
    assert r_good["coarse_layout_corr"] > 0.90
    assert r_bad["coarse_layout_corr"] < 0.25


def test_quality_scorecard_anti_inflation_guard_and_missing_vlm_honesty(tmp_path: Path):
    qs = _load_tool("quality_scorecard")
    vdir = tmp_path / "verifier_run"
    vdir.mkdir()

    preflight_diff = {
        "schema_version": 2,
        "routes_compared": 2,
        "xml_grounded_routes": 1,
        "primary_nav_coverage": {
            "discovered_primary_tabs": ["/m", "/m/trips", "/m/my"],
            "covered_primary_tabs": ["/m", "/m/my"],
            "missing_primary_tabs": ["/m/trips"],
            "coverage_ratio": 0.6667,
            "status": "warning",
        },
        "routes": [
            {
                "stem": "01_home",
                "route": "/m",
                "xml_available": True,
                "http_status": 200,
                "visual": {
                    "ssim": 0.35,
                    "pixel_similarity": 0.85,
                    "active_pixel_similarity": 0.65,
                    "active_palette_cosine": 0.80,
                    "dilated_edge_f1": 0.55,
                    "coarse_layout_corr": 0.72,
                    "top_mismatch_regions": [{"zone": "lower-body-left", "diff_score": 0.66}],
                },
                "text_f1": {"f1": 0.68, "source_tokens": 120},
                "source_visible_controls": 40,
                "candidate_visible_controls": 40,
                "control_bloat_detected": False,
                "meta_copy_leaks": [],
                "runtime_hygiene": {
                    "broken_images": [],
                    "upscaled_images": [],
                    "svg_text_nodes": 0,
                    "overflow_px": 0,
                    "console_errors": [],
                    "page_errors": [],
                },
                "craft_signals": {"visible_svg_icons": 10, "primitive_svg_icons": 8, "primitive_svg_ratio": 0.80},
            },
            {
                "stem": "02_my",
                "route": "/m/my",
                "xml_available": False,
                "http_status": 200,
                "visual": {
                    "ssim": 0.52,
                    "pixel_similarity": 0.93,
                    "active_pixel_similarity": 0.84,
                    "active_palette_cosine": 0.92,
                    "dilated_edge_f1": 0.70,
                    "coarse_layout_corr": 0.85,
                    "top_mismatch_regions": [{"zone": "lower-body-left", "diff_score": 0.42}],
                },
                "text_f1": None,
                "source_visible_controls": None,
                "candidate_visible_controls": 30,
                "control_bloat_detected": False,
                "meta_copy_leaks": [],
                "runtime_hygiene": {
                    "broken_images": [],
                    "upscaled_images": [],
                    "svg_text_nodes": 0,
                    "overflow_px": 0,
                    "console_errors": [],
                    "page_errors": [],
                },
                "craft_signals": {"visible_svg_icons": 10, "primitive_svg_icons": 2, "primitive_svg_ratio": 0.20},
            },
        ],
    }
    (vdir / "preflight-diff.json").write_text(json.dumps(preflight_diff), encoding="utf-8")
    (vdir / "verifier-result.json").write_text(json.dumps({"site_id": "demo", "status": "failed"}), encoding="utf-8")

    # 1. Without craft-rubric.json -> vlm_craft_rubric MUST stay None (never fabricated)
    card_no_vlm = qs.compute_scorecard(vdir)
    assert card_no_vlm["dimensions"]["vlm_craft_rubric"]["score"] is None
    assert card_no_vlm["scoring_mode"] == "partial_4d_deterministic_only_no_vlm"
    assert "/m/trips" in card_no_vlm["dimensions"]["route_and_grounding_coverage"]["missing_primary_tabs"]

    # 2. With inflated craft-rubric.json -> anti-inflation guard MUST cap 01_home & flag missing flaws on 02_my
    inflated_rubric = {
        "schema_version": 1,
        "judge_role": "independent_blind_vlm_craft_judge",
        "site_id": "demo",
        "routes": [
            {
                "stem": "01_home",
                "route": "/m",
                "scores": {
                    "icon_and_asset_craft": 4.6,
                    "typography_and_density": 4.2,
                    "chrome_and_native_feel": 4.5,
                    "layout_and_ia_match": 4.6,
                    "content_authenticity": 4.1,
                },
                "observed_flaws": ["minor lower feed image swap"],
            },
            {
                "stem": "02_my",
                "route": "/m/my",
                "scores": {
                    "icon_and_asset_craft": 4.5,
                    "typography_and_density": 4.5,
                    "chrome_and_native_feel": 4.5,
                    "layout_and_ia_match": 4.5,
                    "content_authenticity": 4.5,
                },
                "observed_flaws": [],  # Missing required flaw citation!
            },
        ],
    }
    (vdir / "craft-rubric.json").write_text(json.dumps(inflated_rubric), encoding="utf-8")
    card = qs.compute_scorecard(vdir)
    vlm = card["dimensions"]["vlm_craft_rubric"]
    assert vlm["status"] == "scored"
    assert len(vlm["anti_inflation_adjustments"]) >= 3
    r_home = next(r for r in vlm["route_scores"] if r["stem"] == "01_home")
    assert r_home["axes"]["icon_and_asset_craft"] == 3.5
    assert r_home["axes"]["layout_and_ia_match"] == 3.5
    assert r_home["axes"]["chrome_and_native_feel"] == 3.5
    r_my = next(r for r in vlm["route_scores"] if r["stem"] == "02_my")
    assert r_my["rating_5"] == 3.0
    md = qs.render_markdown(card)
    assert "Five-Dimension Breakdown" in md
    assert "01_home" in md
