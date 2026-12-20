"""Unit tests for Web-Anything V3 pipeline improvements:

1. Bad-capture detection & anti-SSIM reward-hacking filter (`capture_quality.py`,
   `validate_verifier_artifacts.py`).
2. Front-loaded privacy anonymizer & capture locale resolver (`privacy_sanitizer.py`).
3. Targeted regression shard planning & old-cycle bulky artifact pruning (`verifier_shards.py`).
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
PIPE = REPO / "tools" / "coupled-pipeline"
for p in (str(SRC), str(PIPE)):
    if p not in sys.path:
        sys.path.insert(0, p)

from webanything.capture_quality import (
    EXCLUDED_FROM_VISUAL_MEAN_STATUSES,
    classify_degraded_source_state_text,
    classify_source_snapshot_quality,
)
from webanything.privacy_sanitizer import (
    extract_privacy_terms_from_storage_state,
    resolve_capture_locale,
    sanitize_evidence_dir,
)
import validate_verifier_artifacts as vva
import verifier_shards as vs


# ---------------------------------------------------------------------------
# 1. Anti-SSIM reward-hacking: degraded error / empty-table source detection
# ---------------------------------------------------------------------------


def test_classify_degraded_source_state_catches_session_error_and_empty_screener():
    hit, kind, reason = classify_degraded_source_state_text(
        "<div class='dialog'><h2>Chart data is unavailable</h2>"
        "<p>The server does not accept the session saved in this browser, so the chart gets no data.</p></div>"
    )
    assert hit is True
    assert kind == "session_error_source"
    assert "Chart data is unavailable" in reason

    hit2, kind2, _ = classify_degraded_source_state_text(
        "Stock Screener All stocks Watchlist No symbols match your filters Adjust the filters or reset them to see results."
    )
    assert hit2 is True
    assert kind2 == "empty_data_source"

    hit3, kind3, _ = classify_degraded_source_state_text(
        "Oops, something went wrong. We're working on it, though. Come back later."
    )
    assert hit3 is True
    assert kind3 == "session_error_source"

    # Rich content page must NOT falsely trip
    long_article = "Market overview " + ("stocks rallied broadly on earnings news. " * 120)
    hit4, kind4, _ = classify_degraded_source_state_text(long_article)
    assert hit4 is False
    assert kind4 == ""


def test_classify_source_snapshot_quality_flags_degraded_even_when_headed():
    res = classify_source_snapshot_quality(
        {"visible_text": "AAPL 1D Chart data is unavailable. The server does not accept the session saved in this browser."},
        url="https://www.tradingview.com/chart/",
        captured_headed=True,
    )
    assert res["quality"] == "session_error_source"
    assert res["is_degraded_source_state"] is True
    assert res["is_headless_degraded"] is True
    assert "session_error_source" in EXCLUDED_FROM_VISUAL_MEAN_STATUSES
    assert "empty_data_source" in EXCLUDED_FROM_VISUAL_MEAN_STATUSES


def test_validator_exempts_degraded_source_captures_from_core_ssim(tmp_path: Path):
    ev = tmp_path / "evidence"
    routes_dir = ev / "authorized-browser-export" / "routes"
    routes_dir.mkdir(parents=True)

    # Normal healthy home route
    (routes_dir / "home.source-visible.png").write_bytes(b"png")
    (routes_dir / "home.dom.html").write_text("<html><body><h1>Welcome to Markets</h1><p>Live quotes</p></body></html>", encoding="utf-8")

    # Broken chart source capture (session error dialog)
    (routes_dir / "chart.source-visible.png").write_bytes(b"png")
    (routes_dir / "chart.dom.html").write_text(
        "<html><body><div>Chart data is unavailable. The server does not accept the session.</div></body></html>",
        encoding="utf-8",
    )

    # Screener explicitly flagged by preflight-diff
    (routes_dir / "screener.source-visible.png").write_bytes(b"png")
    (routes_dir / "screener.dom.html").write_text(
        "<html><body>No symbols match your filters</body></html>",
        encoding="utf-8",
    )

    pf_diff = {
        "routes": [
            {"route": "/", "source_route": "/", "stem": "home", "visual": {"ssim": 0.91}},
            {"route": "/chart", "source_route": "/chart", "stem": "chart", "visual": {"ssim": 0.55}},
            {
                "route": "/screener/",
                "source_route": "/screener/",
                "stem": "screener",
                "degraded_source_state": True,
                "visual": {"ssim": 0.45},
            },
        ]
    }
    _by_r, mean_core = vva._extract_visual_diff_stats(pf_diff, workspace_evidence_dir=ev)
    assert mean_core == pytest.approx(0.91, abs=1e-4)


# ---------------------------------------------------------------------------
# 2. Front-loaded privacy anonymizer & capture locale resolver
# ---------------------------------------------------------------------------


def test_resolve_capture_locale_defaults_and_overrides(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("WEBANYTHING_CAPTURE_LOCALE", raising=False)
    assert resolve_capture_locale("https://www.reddit.com/") == "en-US"
    assert resolve_capture_locale("https://www.tradingview.com/chart/") == "en-US"
    assert resolve_capture_locale("https://www.bilibili.com/") == "zh-CN"
    assert resolve_capture_locale("https://docs.feishu.cn/drive/") == "zh-CN"
    assert resolve_capture_locale("https://www.ubereats.com/", explicit_locale="en-GB") == "en-GB"
    assert resolve_capture_locale("https://www.ubereats.com/", explicit_locale="inherit") is None

    monkeypatch.setenv("WEBANYTHING_CAPTURE_LOCALE", "fr-FR")
    assert resolve_capture_locale("https://www.reddit.com/") == "fr-FR"


def test_privacy_sanitizer_extracts_from_storage_state_and_scrubs_evidence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("WEBANYTHING_PRIVACY_DENYLIST", raising=False)
    jwt_hdr = base64.urlsafe_b64encode(b'{"alg":"HS256"}').decode().rstrip("=")
    jwt_pay = base64.urlsafe_b64encode(
        json.dumps({"email": "alice.wang99@corp.example", "preferred_username": "alicew99", "name": "Alice Wang"}).encode()
    ).decode().rstrip("=")
    fake_jwt = f"{jwt_hdr}.{jwt_pay}.signaturetoken12345"

    ss_path = tmp_path / "storage_state.json"
    ss_path.write_text(
        json.dumps(
            {
                "cookies": [
                    {"name": "session_jwt", "value": fake_jwt},
                    {"name": "csrf_token", "value": "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"},
                ],
                "origins": [
                    {
                        "origin": "https://www.kaggle.com",
                        "localStorage": [
                            {"name": "user_profile", "value": json.dumps({"handle": "realuser_handle", "display_name": "Real Person"})},
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    terms = extract_privacy_terms_from_storage_state(ss_path)
    low_terms = {t.lower() for t in terms}
    assert "alice.wang99@corp.example" in low_terms
    assert "alice.wang99" in low_terms
    assert "alicew99" in low_terms
    assert "realuser_handle" in low_terms
    assert "real person" in low_terms
    # Raw hex csrf token must NOT be treated as human PII
    assert "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6" not in low_terms

    ev_dir = tmp_path / "evidence"
    routes_dir = ev_dir / "authorized-browser-export" / "routes"
    routes_dir.mkdir(parents=True)
    dom_file = routes_dir / "profile.dom.html"
    dom_file.write_text(
        "<h1>Welcome Alice Wang (@realuser_handle)</h1><p>Email: alice.wang99@corp.example</p>",
        encoding="utf-8",
    )

    report = sanitize_evidence_dir(ev_dir, site_id="kaggle", storage_state_path=ss_path)
    assert report["status"] == "sanitized"
    assert report["files_redacted"] == 1
    assert report["replacements_total"] >= 3

    scrubbed = dom_file.read_text(encoding="utf-8")
    assert "Alice Wang" not in scrubbed
    assert "realuser_handle" not in scrubbed
    assert "alice.wang99@corp.example" not in scrubbed
    assert "demo_kaggle" in scrubbed
    assert "demo.kaggle@example.local" in scrubbed

    # privacy_denylist.json must be preserved intact for preflight_reset.py
    denylist = json.loads((ev_dir / "privacy_denylist.json").read_text(encoding="utf-8"))
    assert "realuser_handle" in denylist["terms"]


# ---------------------------------------------------------------------------
# 3. Targeted regression shard planning & old-cycle bulky artifact pruning
# ---------------------------------------------------------------------------


def test_targeted_regression_keeps_unaffected_passed_shards_locked(tmp_path: Path):
    cand = tmp_path / "candidate"
    (cand / "modules").mkdir(parents=True)
    (cand / "app.py").write_text("# v1\n", encoding="utf-8")
    (cand / "modules" / "wave2_a.py").write_text("# shard a v1\n", encoding="utf-8")
    (cand / "modules" / "wave2_b.py").write_text("# shard b v1\n", encoding="utf-8")
    (cand / "modules" / "wave2_c.py").write_text("# shard c v1\n", encoding="utf-8")

    wave_plan = tmp_path / "wave-plan.json"
    wave_plan.write_text(
        json.dumps(
            {
                "site_id": "ubereats",
                "wave2_parallel": {
                    "shards": [
                        {"shard_id": "wave2_a", "owned_files": ["modules/wave2_a.py"], "owned_routes": ["/store"]},
                        {"shard_id": "wave2_b", "owned_files": ["modules/wave2_b.py"], "owned_routes": ["/pickup"]},
                        {"shard_id": "wave2_c", "owned_files": ["modules/wave2_c.py"], "owned_routes": ["/feeds"]},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    h1 = vs.compute_shard_hashes(cand, json.loads(wave_plan.read_text()))
    verified_shards = tmp_path / "verified-shards.json"
    verified_shards.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "shards": {
                    "wave2_a": {"status": "failed", "base_hash": h1["base_hash"], "module_hash": h1["shard_hashes"]["wave2_a"]},
                    "wave2_b": {"status": "passed", "base_hash": h1["base_hash"], "module_hash": h1["shard_hashes"]["wave2_b"]},
                    "wave2_c": {"status": "passed", "base_hash": h1["base_hash"], "module_hash": h1["shard_hashes"]["wave2_c"]},
                },
            }
        ),
        encoding="utf-8",
    )

    # Simulate small repair touching shared app.py + wave2_a.py only
    (cand / "app.py").write_text("# v2 small shared tweak\n", encoding="utf-8")
    (cand / "modules" / "wave2_a.py").write_text("# shard a v2 fix\n", encoding="utf-8")

    prev_repair = tmp_path / "repair-package.json"
    prev_repair.write_text(
        json.dumps(
            {
                "p0_failures": [
                    {"id": "WA-STORE-GUEST-FAVORITE", "route": "/store/gopuff/123", "priority": "P0"}
                ]
            }
        ),
        encoding="utf-8",
    )

    out_shards = tmp_path / "out_shards"
    plan = vs.plan_verifier_shards(
        cand,
        wave_plan,
        verified_shards,
        out_shards,
        previous_repair_path=prev_repair,
        targeted_regression=True,
        max_targeted_p0=8,
    )
    assert plan["targeted_regression_active"] is True
    assert plan["shards_to_run"] == ["wave2_a"]
    assert set(plan["shards_cached"]) == {"wave2_b", "wave2_c"}
    assert (out_shards / "shard-verify-wave2_b.json").is_file()

    # Safety: an unmapped global P0 must NOT allow skipping shards
    prev_repair.write_text(
        json.dumps({"p0_failures": [{"id": "GLOBAL-AUTH-01", "route": "/unknown-global", "priority": "P0"}]}),
        encoding="utf-8",
    )
    plan_global = vs.plan_verifier_shards(
        cand,
        wave_plan,
        verified_shards,
        tmp_path / "out_shards_global",
        previous_repair_path=prev_repair,
        targeted_regression=True,
    )
    assert plan_global["targeted_regression_active"] is False
    assert set(plan_global["shards_to_run"]) == {"wave2_a", "wave2_b", "wave2_c"}


def test_prune_old_cycle_artifacts_preserves_recent_passed_and_json_logs(tmp_path: Path):
    run_root = tmp_path / "run"
    run_root.mkdir()

    dirs = []
    for i in range(4):
        d = run_root / f"verifier-output-auto-v1-1000{i}"
        d.mkdir()
        (d / "preflight-diff-home.png").write_bytes(b"X" * 4096)
        (d / "verifier-result.json").write_text(
            json.dumps({"status": "passed" if i == 0 else "failed"}), encoding="utf-8"
        )
        # Ensure deterministic increasing mtimes
        ts = time.time() - (100 - i * 10)
        os.utime(d, (ts, ts))
        dirs.append(d)

    # dirs[0] = oldest BUT status=passed (must be preserved!)
    # dirs[1] = 2nd oldest, failed (must have PNG pruned, JSON kept!)
    # dirs[2], dirs[3] = newest 2 (must be kept intact!)
    res = vs.prune_old_cycle_artifacts(run_root, keep_recent=2)
    assert res["pruned_dirs"] == 1
    assert res["files_removed"] == 1
    assert res["bytes_reclaimed"] == 4096
    assert (dirs[0] / "preflight-diff-home.png").is_file()
    assert not (dirs[1] / "preflight-diff-home.png").exists()
    assert (dirs[1] / "verifier-result.json").is_file()
    assert (dirs[2] / "preflight-diff-home.png").is_file()
    assert (dirs[3] / "preflight-diff-home.png").is_file()
