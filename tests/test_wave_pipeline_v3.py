"""Tests for WebAnything v3 Wave Pipeline & Anti-Fake-Green Upgrades:
1. preflight_browser.py: Dead CTA, Dead-Link/Self-Loop Storm, Collapsed Media,
   Text/Placeholder Overlap, and Stale JS/CSS Cache-Control probes.
2. scaffold_site.py: Fork-Join plugin `modules/` + declarative `seeds/` +
   `site_config.json` + Shared Shell partials + Cache-Control no-store +
   zero-collision Wave 2 drop-in shard merge.
3. wave_planner.py: Fork-Join DAG planning, disjoint write-set verification,
   3-tier coverage-manifest depth contract, and Split Verifier scheduling.
4. web_graph_explorer.py + prescan_context.mjs: page archetype classification
   (`qr_only_boundary` / `auth_wall` / `interactive_app` / `editorial`),
   SEO directory noise detection, and Full-mode Wave Plan prompt injection.
"""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from webanything.web_graph_explorer import (  # noqa: E402
    classify_page_archetype,
    detect_seo_directory_noise,
    export_evidence_dir_to_dsw_graph,
)


def _load_mod(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pb = _load_mod("preflight_browser_v3", "tools/coupled-pipeline/preflight_browser.py")
agd = _load_mod("artifact_gap_detector_v3", "tools/coupled-pipeline/artifact_gap_detector.py")
pr = _load_mod("preflight_reset_v3", "tools/coupled-pipeline/preflight_reset.py")
wp = _load_mod("wave_planner_v3", "tools/coupled-pipeline/wave_planner.py")
sc = _load_mod("scaffold_site_v3", "scripts/scaffold_site.py")


def _png_bytes(w: int, h: int, color: tuple[int, int, int] = (30, 110, 220)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def _find_node_bin() -> str | None:
    if shutil.which("node"):
        return "node"
    try:
        import playwright  # type: ignore

        driver_dir = Path(playwright.__file__).resolve().parent / "driver"
        for cand in (driver_dir / "node", driver_dir / "node.exe"):
            if cand.is_file():
                return str(cand)
    except Exception:
        pass
    return None


def test_preflight_browser_catches_dead_cta_collapsed_media_dead_links_overlaps_and_cache(tmp_path: Path) -> None:
    site = tmp_path / "fake_green_site"
    (site / "static").mkdir(parents=True)
    (site / "static" / "photo.png").write_bytes(_png_bytes(320, 240))
    (site / "static" / "noop.js").write_text("console.log('loaded');\n", encoding="utf-8")

    hrefless = "".join(f"<a>目录城市{i}</a>" for i in range(35))
    selfloops = "".join(f'<a href="/results">重复线路{i}</a>' for i in range(35))

    (site / "app.py").write_text(
        f"""from flask import Flask, make_response
app = Flask(__name__)

@app.after_request
def add_stale_cache(resp):
    if resp.mimetype == "application/javascript" or "noop.js" in str(resp.headers):
        resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp

@app.get("/")
def home():
    return '''<!doctype html><html><body style="margin:0;font-family:sans-serif">
    <main style="padding:20px">
      <div class="hero" style="position:relative;height:140px;width:500px">
        <h1 style="position:absolute;left:0;top:10px;width:300px;margin:0">安心自驾出游标题</h1>
        <p style="position:absolute;left:0;top:12px;width:300px;margin:0">重叠副标题压住主标题文字</p>
      </div>
      <div style="position:relative;width:240px;height:36px;margin:12px 0">
        <span class="taro-input_placeholder" style="position:absolute;left:6px;top:6px">搜索目的地</span>
        <input value="外滩" style="width:240px;height:36px">
      </div>
      <div class="hotel-card" style="width:300px;height:220px;border:1px solid #ddd">
        <div style="height:0;overflow:hidden"><img src="/static/photo.png" style="width:220px;height:0;display:block"></div>
        <button type="button" style="padding:8px 16px">预订</button>
      </div>
      <a href="/results">查看列表</a>
    </main>
    <script src="/static/noop.js"></script>
    </body></html>'''

@app.get("/results")
def results():
    return '''<!doctype html><html><body><main>{hrefless}{selfloops}</main></body></html>'''
""",
        encoding="utf-8",
    )

    rep = pb.run_browser_preflight(site, probe_mutations=False, probe_ctas=True, extra_viewports=())
    assert rep["status"] == "failed"
    il = rep["interaction_and_layout_audit"]
    assert il["status"] == "failed"
    assert len(il["dead_ctas"]) == 1
    assert il["dead_ctas"][0]["label"] == "预订"
    assert len(il["collapsed_media"]) == 1
    assert len(il["dead_link_storms"]) == 1
    assert len(il["text_overlaps"]) == 1
    assert len(il["stale_cache_headers"]) == 1

    gates = {rc["gate"] for rc in rep["repair_candidates"]}
    assert {"dead_cta", "collapsed_media", "dead_links", "text_overlap", "static_cache_hygiene"} <= gates


def test_scaffold_site_fork_join_shard_dropin_and_preflight_pass(tmp_path: Path) -> None:
    site_dir = tmp_path / "demo_travel"
    res = sc.scaffold_site(site_dir, site_id="demo_travel")
    assert res["architecture"] == "fork_join_v2"
    assert (site_dir / "site_config.json").is_file()
    assert (site_dir / "modules" / "core.py").is_file()
    assert (site_dir / "seeds" / "00_core.py").is_file()
    assert (site_dir / "tools" / "build_seed.py").is_file()
    assert (site_dir / "templates" / "_header.html").is_file()
    assert (site_dir / "templates" / "_sidebar.html").is_file()
    assert (site_dir / "templates" / "_footer.html").is_file()

    # Drop in a simulated parallel Wave 2 shard WITHOUT editing app.py or seed.db!
    (site_dir / "seeds" / "10_hotels.py").write_text(
        """import sqlite3
def apply_seed(conn: sqlite3.Connection) -> None:
    conn.execute('CREATE TABLE IF NOT EXISTS hotels (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, city TEXT, price INTEGER)')
    conn.execute('DELETE FROM hotels')
    conn.execute('INSERT INTO hotels (name, city, price) VALUES (?, ?, ?)', ('外滩悦景酒店', '上海', 688))
    conn.execute('INSERT INTO hotels (name, city, price) VALUES (?, ?, ?)', ('国贸商务酒店', '北京', 820))
""",
        encoding="utf-8",
    )
    (site_dir / "modules" / "hotels.py").write_text(
        """from flask import jsonify, render_template_string
def install(app, get_conn):
    @app.get('/hotels')
    def hotels_list():
        conn = get_conn()
        try:
            rows = [dict(r) for r in conn.execute('SELECT * FROM hotels').fetchall()]
        finally:
            conn.close()
        return render_template_string(
            '{% extends "base.html" %}{% block content %}<h1>Hotels</h1>'
            '{% for h in rows %}<div>{{ h.name }} - {{ h.city }} ¥{{ h.price }}</div>{% endfor %}{% endblock %}',
            rows=rows,
            active_nav='hotels',
        )
    @app.get('/api/hotels')
    def api_hotels():
        conn = get_conn()
        try:
            rows = [dict(r) for r in conn.execute('SELECT * FROM hotels').fetchall()]
        finally:
            conn.close()
        return jsonify({'hotels': rows})
""",
        encoding="utf-8",
    )

    # Run reproducible seed integrator script
    proc = subprocess.run(
        [sys.executable, "-B", str(site_dir / "tools" / "build_seed.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    built = json.loads(proc.stdout)
    assert built["ok"] is True
    assert built["tables"]["hotels"] == 2
    assert built["tables"]["items"] == 2
    assert (site_dir / "instance_seed" / "seed.db").read_bytes() == (site_dir / "instance" / "app.db").read_bytes()

    # Confirm auto-discovery + no-store CSS cache header + both preflight gates pass
    app = pb._load_flask_app(site_dir)
    client = app.test_client()
    r_hotels = client.get("/hotels")
    assert r_hotels.status_code == 200
    assert "外滩悦景酒店" in r_hotels.get_data(as_text=True)
    r_css = client.get("/static/style.css")
    assert r_css.status_code == 200
    assert "no-store" in (r_css.headers.get("Cache-Control") or "")

    browser_rep = pb.run_browser_preflight(site_dir, probe_mutations=False, extra_viewports=((1280, 800),))
    assert browser_rep["status"] == "passed", browser_rep["failures"]
    assert browser_rep["interaction_and_layout_audit"]["status"] == "passed"


def test_wave_planner_disjoint_shards_and_3_tier_coverage_contract(tmp_path: Path) -> None:
    families = [
        {"id": "home", "routes": ["/"], "source_archetype": "interactive_app"},
        {"id": "orders-account", "routes": ["/orders", "/my/home"], "source_archetype": "interactive_app"},
        {"id": "hotels", "routes": ["/hotels", "/hotels/results"], "source_archetype": "interactive_app"},
        {"id": "vacations", "routes": ["/vacations", "/vacations/results"], "source_archetype": "interactive_app"},
        {"id": "help-center", "routes": ["/help", "/help/search"], "source_archetype": "editorial"},
        {"id": "corporate", "routes": ["/corporate", "/about"], "source_archetype": "editorial"},
        {"id": "buses", "routes": ["/buses"], "source_archetype": "qr_only_boundary"},
        {"id": "cars", "routes": ["/cars/rental"], "source_archetype": "qr_only_boundary"},
    ]
    plan = wp.plan_waves_from_families("ctrip", families, max_shards=3, readonly_verifier_batches=2)
    assert plan["disjoint_check"]["passed"] is True
    assert plan["wave2_parallel"]["shard_count"] == 3
    w1_ids = {f["id"] for f in plan["wave1_base"]["families"]}
    assert {"home", "orders-account"} <= w1_ids
    assert len(plan["wave4_verifier"]["parallel_readonly_batches"]) == 2
    assert "hotels" in plan["wave4_verifier"]["serial_stateful_batch"]["families"]
    assert "vacations" in plan["wave4_verifier"]["serial_stateful_batch"]["families"]

    # Strict 3-tier coverage validation catches shallow fake-complete manifests
    bad_manifest = {
        "site_id": "ctrip",
        "families": [
            {"id": "hotels", "status": "implemented", "depth_tier": "interactive_read", "source_archetype": "interactive_app"},
            {"id": "vacations", "status": "implemented", "depth_tier": "boundary_shell", "source_archetype": "interactive_app"},
            {"id": "orders", "status": "implemented", "depth_tier": "stateful_closed_loop", "write_routes": [], "tables": []},
        ],
    }
    bad_res = wp.validate_coverage_manifest(bad_manifest, strict=True)
    assert bad_res["passed"] is False
    codes = {v["code"] for v in bad_res["violations"]}
    assert codes == {"SHALLOW_TRANSACTIONAL_FAMILY", "UNJUSTIFIED_BOUNDARY_SHELL", "MISSING_STATEFUL_EVIDENCE"}

    good_manifest = {
        "site_id": "ctrip",
        "families": [
            {
                "id": "hotels",
                "status": "implemented",
                "depth_tier": "stateful_closed_loop",
                "source_archetype": "interactive_app",
                "write_routes": ["/hotels/create-order"],
                "tables": ["hotels", "orders"],
            },
            {
                "id": "buses",
                "status": "implemented",
                "depth_tier": "boundary_shell",
                "source_archetype": "qr_only_boundary",
            },
            {
                "id": "help-center",
                "status": "implemented",
                "depth_tier": "interactive_read",
                "source_archetype": "editorial",
            },
        ],
    }
    good_res = wp.validate_coverage_manifest(good_manifest, strict=True)
    assert good_res["passed"] is True
    assert good_res["tier_counts"] == {"boundary_shell": 1, "interactive_read": 1, "stateful_closed_loop": 1}


def test_web_graph_archetype_seo_noise_and_prescan_wave_context(tmp_path: Path) -> None:
    qr_snap = {
        "title": "门票·当地活动",
        "visible_text": "携程旅行 客户端 让旅行更幸福 携程App扫码预订 微信小程序扫码预订",
        "actions": [{"tag": "a", "label": "首页", "href": "/", "bbox": {"x": 20, "y": 15, "width": 60, "height": 30}}],
    }
    assert classify_page_archetype(qr_snap) == ("qr_only_boundary", "boundary_shell")

    tx_snap = {
        "title": "上海酒店预订查询",
        "visible_text": "入住 离店 预订酒店",
        "actions": [
            {"tag": "input", "label": "目的地", "bbox": {"x": 100, "y": 240, "width": 200, "height": 40}},
            {"tag": "input", "label": "关键词", "bbox": {"x": 320, "y": 240, "width": 200, "height": 40}},
            {"tag": "button", "label": "立即支付", "bbox": {"x": 540, "y": 240, "width": 100, "height": 40}},
        ],
    }
    assert classify_page_archetype(tx_snap) == ("interactive_app", "stateful_closed_loop")

    seo_actions = [{"tag": "a", "label": f"城市{i}", "href": ""} for i in range(60)]
    seo = detect_seo_directory_noise(seo_actions)
    assert seo["seo_noise_detected"] is True
    assert seo["hrefless_anchors"] == 60

    # End-to-end export -> wave_planner -> prescan_context.mjs rendering
    routes_dir = tmp_path / "evidence" / "authorized-browser-export" / "routes"
    routes_dir.mkdir(parents=True)
    (routes_dir / "home.json").write_text(
        json.dumps({"source_url": "https://www.ctrip.com/", "canonical_local_route": "/", **tx_snap}),
        encoding="utf-8",
    )
    (routes_dir / "buses.json").write_text(
        json.dumps({"source_url": "https://bus.ctrip.com/", "canonical_local_route": "/bus", **qr_snap}),
        encoding="utf-8",
    )
    (routes_dir / "guides.json").write_text(
        json.dumps(
            {
                "source_url": "https://you.ctrip.com/",
                "canonical_local_route": "/you",
                "title": "攻略社区",
                "visible_text": "旅游攻略",
                "actions": seo_actions,
            }
        ),
        encoding="utf-8",
    )

    graph_dir = tmp_path / "evidence" / "web_graph"
    export_evidence_dir_to_dsw_graph(
        tmp_path / "evidence",
        graph_dir,
        site_id="ctrip",
        display_name="携程",
        seed_url="https://www.ctrip.com/",
    )
    cov = json.loads((graph_dir / "coverage_report.json").read_text(encoding="utf-8"))
    assert cov["qr_only_boundaries_count"] == 1
    assert cov["seo_noise_routes_count"] == 1

    plan = wp.plan_waves_from_prescan(graph_dir, max_shards=2)
    (graph_dir / "wave-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    node_bin = _find_node_bin()
    if node_bin:
        ctx_mjs = (ROOT / "tools" / "coupled-pipeline" / "prescan_context.mjs").as_uri()
        out = subprocess.check_output(
            [
                node_bin,
                "--input-type=module",
                "-e",
                f'import {{ buildPrescanPromptSection }} from "{ctx_mjs}";'
                f'console.log(JSON.stringify({{ full: buildPrescanPromptSection({json.dumps(str(tmp_path / "evidence"))}, {{ taskGrounded: false }}), '
                f'jit: buildPrescanPromptSection({json.dumps(str(tmp_path / "evidence"))}, {{ taskGrounded: true }}) }}));',
            ],
            text=True,
        )
        rendered = json.loads(out)
        assert rendered["jit"] == ""
        assert "qr_only_boundary->boundary_shell" in rendered["full"]
        assert "SEO_NOISE_PRUNE" in rendered["full"]
        assert "Fork-Join Wave Plan" in rendered["full"]


def test_wave_planner_4way_disjoint_subgraph_sharding_and_exploration_gate(tmp_path: Path) -> None:
    graph_dir = tmp_path / "web_graph"
    graph_dir.mkdir(parents=True)
    graph = {
        "schema_version": "2.0.0",
        "app_id": "ctrip_full",
        "templates": [
            {"template_id": "tpl_001", "activity": "/", "title_hint": "首页", "page_archetype": "interactive_app", "in_page_states": [{"state_id": "s1", "trigger_label": "精选"}]},
            {"template_id": "tpl_002", "activity": "/orders", "title_hint": "我的订单", "page_archetype": "interactive_app", "in_page_states": []},
            {"template_id": "tpl_003", "activity": "/hotels", "title_hint": "酒店列表", "page_archetype": "interactive_app", "in_page_states": [{"state_id": "h1", "trigger_label": "筛选星级"}, {"state_id": "h2", "trigger_label": "价格排序"}]},
            {"template_id": "tpl_004", "activity": "/hotels/101", "title_hint": "酒店详情", "page_archetype": "interactive_app", "in_page_states": [{"state_id": "h3", "trigger_label": "房型展开"}]},
            {"template_id": "tpl_005", "activity": "/flights", "title_hint": "机票查询", "page_archetype": "interactive_app", "in_page_states": [{"state_id": "f1", "trigger_label": "往返"}]},
            {"template_id": "tpl_006", "activity": "/trains", "title_hint": "火车票", "page_archetype": "interactive_app", "in_page_states": []},
            {"template_id": "tpl_007", "activity": "/guides/community", "title_hint": "旅拍社区", "page_archetype": "editorial", "in_page_states": [{"state_id": "g1", "trigger_label": "找搭子"}]},
            {"template_id": "tpl_008", "activity": "/attractions", "title_hint": "门票玩乐", "page_archetype": "interactive_app", "in_page_states": []},
            {"template_id": "tpl_009", "activity": "/buses", "title_hint": "汽车票", "page_archetype": "qr_only_boundary", "in_page_states": []},
        ],
        "edges": [],
    }
    risk_gates = {
        "schema_version": 1,
        "risk_gate_count": 3,
        "risk_gates": [
            {"gate_id": "rg_001", "route": "/hotels/101", "category": "payment", "label": "立即支付"},
            {"gate_id": "rg_002", "route": "/flights", "category": "payment", "label": "确认下单"},
            {"gate_id": "rg_003", "route": "/guides/community", "category": "public_submit", "label": "发表评论"},
        ],
    }
    coverage = {
        "schema_version": 1,
        "stop_reason": "frontier_exhausted",
        "is_exploration_complete": True,
        "nav_family_coverage_pct": 100.0,
        "uncaptured_nav_families_count": 0,
        "auth_gated_routes_count": 0,
        "remaining_frontier_count": 0,
        "in_page_states_total": 6,
        "js_discovered_routes_total": 2,
    }
    (graph_dir / "graph.json").write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    (graph_dir / "risk_gates.json").write_text(json.dumps(risk_gates, ensure_ascii=False), encoding="utf-8")
    (graph_dir / "coverage_report.json").write_text(json.dumps(coverage, ensure_ascii=False), encoding="utf-8")

    plan = wp.plan_waves_from_prescan(graph_dir, max_shards=3)
    assert plan["exploration_gate"]["is_exploration_complete"] is True
    dc = plan["disjoint_check"]
    assert dc["passed"] is True
    assert dc["collisions"] == []
    assert dc["hotspot_violations"] == []
    assert dc["family_collisions"] == []
    assert dc["route_collisions"] == []
    assert dc["risk_gate_collisions"] == []
    assert dc["partition_summary"]["total_routes"] == 9
    assert dc["partition_summary"]["total_risk_gates"] == 3
    assert plan["wave2_parallel"]["shard_count"] == 3

    # Verify strict pairwise disjointness + 100% route & risk-gate union across wave1 + wave2 shards
    all_units = [plan["wave1_base"]] + plan["wave2_parallel"]["shards"]
    seen_routes: set[str] = set()
    seen_gates: set[str] = set()
    for u in all_units:
        rset = set(u["owned_routes"])
        gset = set(u["owned_risk_gates"])
        assert seen_routes.isdisjoint(rset)
        assert seen_gates.isdisjoint(gset)
        seen_routes |= rset
        seen_gates |= gset
    assert seen_routes == {t["activity"] for t in graph["templates"]}
    assert seen_gates == {"rg_001", "rg_002", "rg_003"}

    # Inject a route collision and a risk-gate collision and prove verify_disjoint_shards catches both
    tampered = json.loads(json.dumps(plan))
    tampered["wave2_parallel"]["shards"][1]["owned_routes"].append(
        tampered["wave2_parallel"]["shards"][0]["owned_routes"][0]
    )
    tampered["wave2_parallel"]["shards"][1]["owned_risk_gates"].append("rg_001")
    tampered["wave2_parallel"]["shards"][0]["owned_risk_gates"] = list(
        dict.fromkeys(tampered["wave2_parallel"]["shards"][0]["owned_risk_gates"] + ["rg_001"])
    )
    bad = wp.verify_disjoint_shards(tampered)
    assert bad["passed"] is False
    assert len(bad["route_collisions"]) >= 1
    assert len(bad["risk_gate_collisions"]) >= 1

    # CLI --require-complete succeeds on complete graph and fails with exit code 3 on incomplete graph
    out_ok = tmp_path / "wave-plan-ok.json"
    rc_ok = wp.main(["plan", "--graph-dir", str(graph_dir), "--out", str(out_ok), "--require-complete"])
    assert rc_ok == 0

    coverage_incomplete = dict(coverage, stop_reason="budget_cap_hit", is_exploration_complete=False, remaining_frontier_count=5)
    (graph_dir / "coverage_report.json").write_text(json.dumps(coverage_incomplete, ensure_ascii=False), encoding="utf-8")
    out_bad = tmp_path / "wave-plan-bad.json"
    rc_bad = wp.main(["plan", "--graph-dir", str(graph_dir), "--out", str(out_bad), "--require-complete"])
    assert rc_bad == 3


def test_preflight_browser_catches_fake_shared_sheet_and_semantic_mismatch(tmp_path: Path) -> None:
    bad_site = tmp_path / "bad_fake_sheets"
    bad_site.mkdir(parents=True)
    (bad_site / "app.py").write_text(
        """from flask import Flask, jsonify
app = Flask(__name__)

@app.get("/")
def home():
    return '<html><body><h1>携程旅行首页</h1><a href="/m/my">进入手机端我的</a></body></html>'

@app.get("/m/hotels")
def m_hotels():
    return '<html><body><header><a href="/m/my">‹ 返回</a><h1>上海酒店预订</h1></header><p>精选商旅特惠酒店</p></body></html>'

@app.get("/m/favorites")
def m_favorites():
    return '<html><body><header><a href="/m/my">‹ 返回</a><h1>我的收藏</h1></header><p>外滩华尔道夫酒店</p></body></html>'

@app.get("/m/my")
def m_my():
    return '''<html><body>
      <h1>张爱丽 · 黄金贵宾</h1>
      <div>
        <a href="/m/favorites">1<br>收藏</a>
        <a href="/m/hotels">7<br>浏览历史</a>
        <button type="button" onclick="openFakeSheet()">3<br>优惠券</button>
        <button type="button" onclick="openFakeSheet()">礼品卡</button>
        <a href="/m/favorites">购物车</a>
      </div>
      <div id="fake-sheet" class="modal-sheet" style="display:none;width:320px;height:180px;">
        <strong>我的优惠券 (3)</strong>
        <p>商旅酒店满500减30 · 国内机票立减25</p>
      </div>
      <script>
        function openFakeSheet() {
          document.getElementById('fake-sheet').style.display = 'block';
        }
      </script>
    </body></html>'''

@app.post("/_reset")
def reset():
    return jsonify(ok=True)
""",
        encoding="utf-8",
    )

    bad_report = pb.run_browser_preflight(
        bad_site,
        extra_viewports=(),
        probe_mutations=False,
        probe_ctas=True,
    )
    assert bad_report["status"] == "failed"
    fpa = bad_report["interaction_and_layout_audit"]["fake_panel_audit"]
    assert fpa["status"] == "failed"
    assert len(fpa["shared_fake_panels"]) >= 1
    shared_buckets = fpa["shared_fake_panels"][0]["distinct_buckets"]
    assert "coupons" in shared_buckets and "gift_card" in shared_buckets

    mismatched_buckets = {m["bucket"] for m in fpa["semantic_destination_mismatches"]}
    assert {"gift_card", "history", "cart"}.issubset(mismatched_buckets)
    repair_gates = {r["gate"] for r in bad_report["repair_candidates"]}
    assert "fake_panel" in repair_gates
    assert "semantic_destination_mismatch" in repair_gates

    # Repaired site with dedicated full-page L2 subpages passes cleanly
    good_site = tmp_path / "good_dedicated_subpages"
    good_site.mkdir(parents=True)
    (good_site / "app.py").write_text(
        """from flask import Flask, jsonify
app = Flask(__name__)

@app.get("/")
def home():
    return '<html><body><h1>携程旅行首页</h1><a href="/m/my">进入手机端我的</a></body></html>'

@app.get("/m/my")
def m_my():
    return '''<html><body>
      <h1>张爱丽 · 黄金贵宾</h1>
      <div>
        <a href="/m/favorites">1<br>收藏</a>
        <a href="/m/history">7<br>浏览历史</a>
        <a href="/m/coupons">3<br>优惠券</a>
        <a href="/m/gift-cards">礼品卡</a>
        <a href="/m/cart">购物车</a>
      </div>
    </body></html>'''

@app.get("/m/favorites")
def m_favorites():
    return '<html><body><header><a href="/m/my">‹ 返回</a><h1>我的收藏</h1></header><p>已收藏1家酒店</p></body></html>'

@app.get("/m/history")
def m_history():
    return '<html><body><header><a href="/m/my">‹ 返回</a><h1>浏览历史</h1></header><p>最近浏览7条足迹</p></body></html>'

@app.get("/m/coupons")
def m_coupons():
    return '<html><body><header><a href="/m/my">‹ 返回</a><h1>优惠券与领券中心</h1></header><p>满500减30酒店券</p></body></html>'

@app.get("/m/gift-cards")
def m_gift_cards():
    return '<html><body><header><a href="/m/my">‹ 返回</a><h1>携程礼品卡 · 任我行</h1></header><p>购卡与卡密绑定</p></body></html>'

@app.get("/m/cart")
def m_cart():
    return '<html><body><header><a href="/m/my">‹ 返回</a><h1>旅行购物车</h1></header><p>待结算行程清单</p></body></html>'

@app.post("/_reset")
def reset():
    return jsonify(ok=True)
""",
        encoding="utf-8",
    )

    good_report = pb.run_browser_preflight(
        good_site,
        extra_viewports=(),
        probe_mutations=False,
        probe_ctas=True,
    )
    assert good_report["status"] == "passed", good_report["failures"]
    good_fpa = good_report["interaction_and_layout_audit"]["fake_panel_audit"]
    assert good_fpa["status"] == "passed"
    assert good_fpa["shared_fake_panels"] == []
    assert good_fpa["semantic_destination_mismatches"] == []


def test_artifact_gap_detector_discovers_missing_l2_and_closes_after_recapture(tmp_path: Path) -> None:
    web_dir = tmp_path / "web_site"
    (web_dir / "assets" / "hotels").mkdir(parents=True)
    Image.new("RGB", (64, 64), (20, 80, 160)).save(web_dir / "assets" / "hotels" / "real_hotel_01.png")
    (web_dir / "coverage_report.json").write_text(
        json.dumps(
            {
                "auth_gated_routes": [
                    {"requested_url": "https://my.ctrip.com/myinfo/home", "route_family": "/myinfo/home"}
                ],
                "uncaptured_nav_families": [],
            }
        ),
        encoding="utf-8",
    )

    mob_dir = tmp_path / "mobile_apk"
    mob_dir.mkdir(parents=True)
    Image.new("RGB", (108, 240), (245, 245, 245)).save(mob_dir / "apk_04_after_login.png")
    (mob_dir / "apk_04_after_login.xml").write_text(
        """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node class="android.widget.FrameLayout" package="ctrip.android.view" clickable="false" bounds="[0,0][1080,2400]">
    <node class="android.widget.RelativeLayout" package="ctrip.android.view" clickable="true" bounds="[438,1090][641,1234]">
      <node class="android.widget.TextView" text="礼品卡" package="ctrip.android.view" clickable="false" bounds="[491,1180][587,1218]" />
    </node>
    <node class="android.widget.FrameLayout" package="ctrip.android.view" clickable="true" bounds="[367,1589][713,1744]">
      <node class="android.widget.TextView" text="老友亲情卡" package="ctrip.android.view" clickable="false" bounds="[410,1625][595,1668]" />
      <node class="android.widget.TextView" text="帮长辈解锁福利" package="ctrip.android.view" clickable="false" bounds="[410,1669][634,1707]" />
    </node>
    <node resource-id="o_uc_ctriphome_navigation_show" class="android.view.ViewGroup" package="ctrip.android.view" clickable="false" bounds="[34,1855][356,1967]">
      <node class="android.widget.TextView" text="有奖任务" package="ctrip.android.view" clickable="false" bounds="[146,1884][306,1938]" />
    </node>
  </node>
</hierarchy>""",
        encoding="utf-8",
    )

    fe_dir = tmp_path / "frontend"
    fe_dir.mkdir(parents=True)
    (fe_dir / "CtripSubpages.tsx").write_text(
        """export const L2_SUBPAGE_TITLES: Record<string, string> = {
  gift_cards: "携程礼品卡 · 任我行",
  elder_card: "老友亲情卡 · 长辈关怀",
};
""",
        encoding="utf-8",
    )

    out_dir = tmp_path / "gap_out"
    rep = agd.scan_artifact_gaps(
        app_id="ctrip",
        seed_url="https://www.ctrip.com/",
        web_dirs=[web_dir],
        mobile_dirs=[mob_dir],
        frontend_dirs=[fe_dir],
        out_dir=out_dir,
    )
    assert rep["is_evidence_complete"] is False
    assert rep["summary"]["reusable_web_media_assets_count"] == 1
    assert rep["summary"]["ungrounded_frontend_subpages_count"] == 2
    by_fk = {m["feature_key"]: m for m in rep["missing_entries"]}
    assert set(by_fk.keys()) == {"gift_cards", "elder_card", "creator_tasks"}
    assert by_fk["gift_cards"]["surface_scope"] == "web_and_mobile"
    assert "https://lipin.ctrip.com/" in by_fk["gift_cards"]["web_urls_to_capture"]
    assert by_fk["elder_card"]["surface_scope"] == "mobile_exclusive"
    assert by_fk["creator_tasks"]["surface_scope"] == "mobile_exclusive"

    web_reqs = json.loads((out_dir / "web_recapture_requests.json").read_text(encoding="utf-8"))
    web_urls = {r["url"] for r in web_reqs["suggested_recapture"]}
    assert "https://my.ctrip.com/myinfo/home" in web_urls
    assert "https://lipin.ctrip.com/" in web_urls

    mob_reqs = json.loads((out_dir / "mobile_recapture_requests.json").read_text(encoding="utf-8"))
    assert len(mob_reqs["requests"]) == 3

    # Simulate completing Mobile L2 supplemental capture -> gap closes to is_evidence_complete=True
    for fk in ("gift_cards", "elder_card", "creator_tasks"):
        Image.new("RGB", (108, 240), (255, 255, 255)).save(mob_dir / f"l2_{fk}.png")
    rep_after = agd.scan_artifact_gaps(
        app_id="ctrip",
        seed_url="https://www.ctrip.com/",
        web_dirs=[web_dir],
        mobile_dirs=[mob_dir],
        frontend_dirs=[fe_dir],
        out_dir=out_dir,
    )
    assert rep_after["is_evidence_complete"] is True
    assert rep_after["summary"]["missing_l2_entries_count"] == 0
    assert rep_after["summary"]["ungrounded_frontend_subpages_count"] == 0


def test_seo_url_filter_and_action_path_recapture_loader(tmp_path: Path):
    from webanything.web_graph_explorer import is_low_value_seo_url

    assert is_low_value_seo_url("https://www.ctrip.com/pages/public/sitemap/sitemap.htm") is True
    assert is_low_value_seo_url("https://flights.ctrip.com/booking/hot-city-flights-sitemap.html") is True
    assert is_low_value_seo_url("https://www.ctrip.com/pages/public/link/ctrip_link.html") is True
    assert is_low_value_seo_url("https://www.ctrip.com/contents/emailunsubscribeonline/subscribe.aspx") is True
    assert is_low_value_seo_url("https://www.ctrip.com/anything", "友情链接") is True
    assert is_low_value_seo_url("https://lipin.ctrip.com/", "携程礼品卡") is False
    assert is_low_value_seo_url("https://my.ctrip.com/myinfo/home", "我的携程") is False

    wp = _load_mod("web_prescan_v4_test", "tools/coupled-pipeline/web_prescan.py")
    req_file = tmp_path / "recap.json"
    req_file.write_text(
        json.dumps(
            {
                "requests": [{"url": "https://my.ctrip.com/myinfo/coupon"}],
                "action_paths": [
                    {
                        "url": "https://www.ctrip.com/hotels",
                        "state_id": "hotels_price_filter",
                        "steps": [{"action": "click", "label": "价格星级"}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    urls, action_paths = wp._load_recapture_targets(str(req_file), ["https://lipin.ctrip.com/"])
    assert urls == ["https://lipin.ctrip.com/", "https://my.ctrip.com/myinfo/coupon"]
    assert len(action_paths) == 1
    assert action_paths[0]["state_id"] == "hotels_price_filter"


def test_audit_web_coverage_suggests_blank_and_frontier_excluding_seo():
    from webanything.web_graph_explorer import audit_web_coverage

    cov = audit_web_coverage(
        {"templates": [], "edges": [], "safety_blocked_events": []},
        {"seed_url": "https://www.ctrip.com/", "nav_route_families": [{"route_family": "/hotels", "url": "https://hotels.ctrip.com/"}]},
        captured_records=[
            {
                "route_id": "blank_page",
                "source_url": "https://m.ctrip.com/webapp/myctrip",
                "canonical_local_route": "/m/webapp/myctrip",
                "route_family": "/m/webapp/myctrip",
                "is_blank": True,
                "status": "ok",
            },
            {
                "route_id": "home",
                "source_url": "https://www.ctrip.com/",
                "canonical_local_route": "/",
                "route_family": "/",
                "is_blank": False,
                "has_full_screenshot": True,
                "has_dom_snapshot": True,
                "status": "ok",
            },
        ],
        convergence_meta={
            "stop_reason": "budget_cap_hit",
            "remaining_frontier_count": 2,
            "remaining_frontier_sample": [
                "https://www.ctrip.com/pages/public/sitemap/sitemap.htm",
                "https://flights.ctrip.com/online/channel/domestic",
            ],
        },
    )
    kinds = {item["kind"]: item["url"] for item in cov["suggested_recapture"]}
    assert kinds["uncaptured_nav_family"] == "https://hotels.ctrip.com/"
    assert kinds["blank_or_error_route"] == "https://m.ctrip.com/webapp/myctrip"
    assert kinds["frontier_high_priority"] == "https://flights.ctrip.com/online/channel/domestic"
    assert all("sitemap" not in item["url"] for item in cov["suggested_recapture"])
    assert cov["full_screenshot_coverage_pct"] == 50.0
    assert cov["dom_snapshot_coverage_pct"] == 50.0


def test_visual_diff_route_map_and_full_page_banded_comparison(tmp_path: Path):
    from PIL import Image, ImageDraw

    pvd = _load_mod("pvd_v4_test", "tools/coupled-pipeline/preflight_visual_diff.py")
    rm_path = tmp_path / "route_map.json"
    rm_path.write_text(json.dumps({"routes": {"/custom/src": "/local/custom"}}), encoding="utf-8")
    rmap = pvd.load_route_map(tmp_path, rm_path)

    reg = {"/", "/gifts", "/my/home", "/local/custom", "/help"}
    assert pvd.resolve_candidate_route("/custom/src", stem="custom", registered_rules=reg, route_map=rmap) == ("/local/custom", "route_map")
    assert pvd.resolve_candidate_route("/lipin", stem="lipin", registered_rules=reg, route_map=rmap) == ("/gifts", "semantic_alias")
    assert pvd.resolve_candidate_route("/myinfo/home", stem="myinfo", registered_rules=reg, route_map=rmap) == ("/my/home", "semantic_alias")
    assert pvd.resolve_candidate_route("/help.html", stem="help", registered_rules=reg, route_map=rmap) == ("/help", "normalized_alias")
    assert pvd.resolve_candidate_route("/does-not-exist", stem="x", registered_rules=reg, route_map=rmap) == ("/does-not-exist", "unmapped")

    # Identical top 1000px band, wildly different below-the-fold band (1000..2000)
    src_full = tmp_path / "src_full.png"
    cand_full = tmp_path / "cand_full.png"
    im_s = Image.new("RGB", (600, 2000), (240, 244, 248))
    im_c = Image.new("RGB", (600, 2000), (240, 244, 248))
    ds = ImageDraw.Draw(im_s)
    dc = ImageDraw.Draw(im_c)
    ds.rectangle([40, 1100, 560, 1900], fill=(20, 40, 80))
    dc.rectangle([40, 1100, 560, 1900], fill=(255, 255, 255))
    im_s.save(src_full)
    im_c.save(cand_full)

    fp = pvd.compare_full_page_screenshots(src_full, cand_full, band_height=1000)
    assert fp["bands_compared"] == 2
    assert fp["bands"][0]["ssim"] > 0.99
    assert fp["below_fold_mean_ssim"] < 0.70


def test_fidelity_ledger_and_targeted_repair_wave_planner(tmp_path: Path):
    from PIL import Image

    fl = _load_mod("fidelity_ledger_test", "tools/coupled-pipeline/fidelity_ledger.py")
    wp = _load_mod("wave_planner_v4_test", "tools/coupled-pipeline/wave_planner.py")

    cand = tmp_path / "cand"
    cand.mkdir()
    (cand / "app.py").write_text(
        """from flask import Flask
app = Flask(__name__)
@app.route("/")
def home(): return "ok"
@app.route("/gifts")
def gifts(): return "ok"
@app.route("/my/home")
def my_home(): return "ok"
""",
        encoding="utf-8",
    )

    ev = tmp_path / "evidence"
    rdir = ev / "authorized-browser-export" / "routes"
    gdir = ev / "web_graph"
    rdir.mkdir(parents=True)
    gdir.mkdir(parents=True)

    # 1. Verified homepage
    Image.new("RGB", (100, 100), (255, 255, 255)).save(rdir / "home.source-visible.png")
    (rdir / "home.json").write_text(
        json.dumps({"source_url": "https://www.ctrip.com/", "canonical_local_route": "/", "visible_text": "携程首页 酒店 机票"}),
        encoding="utf-8",
    )
    # 2. Semantic-aliased /lipin -> /gifts with visual mismatch + uncaptured in-page modal state
    Image.new("RGB", (100, 100), (255, 255, 255)).save(rdir / "lipin.source-visible.png")
    (rdir / "lipin.json").write_text(
        json.dumps(
            {
                "source_url": "https://lipin.ctrip.com/",
                "canonical_local_route": "/lipin",
                "visible_text": "携程礼品卡",
                "in_page_states": [{"state_id": "lipin_modal", "trigger_label": "查看卡面", "trigger_selector": ".card-btn"}],
            }
        ),
        encoding="utf-8",
    )
    # 3. Missing impl route (/myinfo/coupon not in cand)
    Image.new("RGB", (100, 100), (255, 255, 255)).save(rdir / "coupon.source-visible.png")
    (rdir / "coupon.json").write_text(
        json.dumps({"source_url": "https://my.ctrip.com/myinfo/coupon", "canonical_local_route": "/myinfo/coupon", "visible_text": "优惠券列表"}),
        encoding="utf-8",
    )
    # 4. SEO noise route (must be ignored by ledger!)
    (rdir / "sitemap.json").write_text(
        json.dumps({"source_url": "https://www.ctrip.com/pages/public/sitemap/sitemap.htm", "canonical_local_route": "/pages/public/sitemap/sitemap.htm", "visible_text": "网站地图"}),
        encoding="utf-8",
    )

    (gdir / "coverage_report.json").write_text(
        json.dumps({"uncaptured_nav_families": [{"label": "攻略", "url": "https://you.ctrip.com/", "canonical_local_route": "/you", "route_family": "/you"}]}),
        encoding="utf-8",
    )
    vis_rep = tmp_path / "preflight-diff.json"
    vis_rep.write_text(
        json.dumps(
            {
                "routes": [
                    {"source_route": "/", "route": "/", "http_status": 200, "visual": {"ssim": 0.88}, "text_f1": {"f1": 0.9}},
                    {"source_route": "/lipin", "route": "/gifts", "http_status": 200, "visual": {"ssim": 0.30}, "text_f1": {"f1": 0.5}},
                ]
            }
        ),
        encoding="utf-8",
    )
    br_rep = tmp_path / "preflight-browser.json"
    br_rep.write_text(json.dumps({"routes": [{"route": "/", "status": 200, "broken_imgs": [], "overflow_px": 0}]}), encoding="utf-8")

    res = fl.build_fidelity_ledger(
        candidate_root=cand,
        evidence_dir=ev,
        browser_report_path=br_rep,
        visual_report_path=vis_rep,
    )
    ledger = res["ledger"]
    assert ledger["is_fully_1to1"] is False
    assert ledger["counts"]["verified_1to1"] == 1
    assert ledger["counts"]["visual_mismatch"] == 1
    assert ledger["counts"]["missing_impl"] == 1
    assert ledger["counts"]["missing_evidence"] == 1
    assert res["recapture_bundle"]["requests"][0]["url"] == "https://you.ctrip.com/"
    assert len(res["recapture_bundle"]["action_paths"]) == 1
    assert res["recapture_bundle"]["action_paths"][0]["state_id"] == "lipin_modal"

    repair_plan = wp.plan_targeted_repair_waves(res["affected_shards"], site_id="ctrip")
    assert repair_plan["frozen_verified_routes"] == ["/"]
    assert repair_plan["affected_family_count"] == 2
    assert repair_plan["disjoint_check"]["passed"] is True


def test_preflight_browser_catches_dead_shell_leaks_and_404_links(tmp_path: Path) -> None:
    bad_site = tmp_path / "bad_dead_shell"
    bad_site.mkdir(parents=True)
    (bad_site / "app.py").write_text(
        """from flask import Flask, jsonify
app = Flask(__name__)

@app.get("/")
def home():
    return '''<html><head><style>
      body { margin: 0; overflow-x: hidden; }
      .wide-clip { width: 1800px; height: 40px; background: #eee; }
    </style></head><body>
      <h1>测试静态死壳页</h1>
      <p>对不起，加载超时，请刷新重试</p>
      <img src="" style="width:120px;height:80px;display:inline-block" alt="a" />
      <img src="" style="width:120px;height:80px;display:inline-block" alt="b" />
      <img src="" style="width:120px;height:80px;display:inline-block" alt="c" />
      <div class="wide-clip">被 overflow-x: hidden 裁切的宽容器</div>
      <button type="button" style="position:absolute;left:1520px;top:12px;width:120px;height:36px;">被裁切的提问按钮</button>
      <a href="/asks/broken-404-slug">进入失效链接</a>
    </body></html>'''

@app.post("/_reset")
def reset():
    return jsonify(ok=True)
""",
        encoding="utf-8",
    )

    bad_report = pb.run_browser_preflight(
        bad_site,
        extra_viewports=(),
        probe_mutations=False,
        probe_ctas=False,
    )
    assert bad_report["status"] == "failed"
    audit = bad_report["interaction_and_layout_audit"]
    assert len(audit["capture_error_leaks"]) >= 1
    assert len(audit["empty_src_img_routes"]) >= 1
    assert len(audit["hidden_overflow_clips"]) >= 1
    assert any(b["href"] == "/asks/broken-404-slug" and b["status"] == 404 for b in audit["broken_internal_links"])

    good_site = tmp_path / "good_live_shell"
    good_site.mkdir(parents=True)
    (good_site / "app.py").write_text(
        """from flask import Flask, jsonify
app = Flask(__name__)

@app.get("/")
def home():
    return '''<html><body style="margin:0;padding:16px;font-family:sans-serif">
      <h1>真实响应式页面</h1>
      <a href="/asks/valid-slug">进入有效问答</a>
    </body></html>'''

@app.get("/asks/<slug>")
def asks_slug(slug: str):
    return f"<html><body><h1>问答目的地 {slug}</h1></body></html>"

@app.post("/_reset")
def reset():
    return jsonify(ok=True)
""",
        encoding="utf-8",
    )

    good_report = pb.run_browser_preflight(
        good_site,
        extra_viewports=(),
        probe_mutations=False,
        probe_ctas=False,
    )
    assert good_report["status"] == "passed", good_report["failures"]
    ga = good_report["interaction_and_layout_audit"]
    assert ga["capture_error_leaks"] == []
    assert ga["empty_src_img_routes"] == []
    assert ga["hidden_overflow_clips"] == []
    assert ga["broken_internal_links"] == []


def test_live_diff_workbench_url_mapping_parity_and_api(tmp_path: Path) -> None:
    ldw = _load_mod("live_diff_workbench_test", "tools/coupled-pipeline/live_diff_workbench.py")

    # 1) URL mapping: known channels vs newly discovered missing routes
    lp, reason = ldw.map_real_url_to_local_path("https://hotels.ctrip.com/hotels/list?city=2", "https://www.ctrip.com")
    assert lp == "/hotels/results?destination=%E4%B8%8A%E6%B5%B7"
    assert reason == "mapped_list"

    lp2, reason2 = ldw.map_real_url_to_local_path("https://hotels.ctrip.com/brand/hilton", "https://www.ctrip.com")
    assert lp2 is None
    assert reason2 == "missing_route"

    lp3, _ = ldw.map_real_url_to_local_path("https://my.ctrip.com/Home/Passenger/PassengerList.aspx", "https://www.ctrip.com")
    assert lp3 == "/my/passengers"

    # 2) Widget parity + concrete missing tab/filter/heading detection
    real_t = {
        "counts": {"headings": 4, "tabs": 4, "buttons": 10, "inputs": 4, "filters": 6, "forms": 2},
        "tabs": ["酒店", "民宿", "钟点房", "特价精选"],
        "filters": ["免费取消", "双早", "泳池", "健身房"],
        "headings": ["上海酒店推荐", "口碑榜"],
        "scroll_height": 4000,
    }
    local_t = {
        "counts": {"headings": 2, "tabs": 2, "buttons": 5, "inputs": 2, "filters": 2, "forms": 1},
        "body_text": "上海酒店推荐 酒店 民宿 免费取消 双早",
        "scroll_height": 2000,
    }
    wp_res = ldw._compute_widget_parity(real_t, local_t)
    assert 0.45 <= wp_res["overall_score"] <= 0.55
    assert wp_res["height_ratio"] == 0.5
    assert "钟点房" in wp_res["missing_tabs"]
    assert "泳池" in wp_res["missing_filters"]
    assert "口碑榜" in wp_res["missing_headings"]

    # 3) Item classification + QR-boundary upgrade & headless-degraded detection
    assert ldw._classify_item({"auth_blocked": True}) == "auth_required"
    assert ldw._classify_item({"local_path": None}) == "missing_route"
    assert ldw._classify_item({"local_path": "/attractions", "qr_boundary_upgraded": True, "viewport_ssim": 0.2}) == "upgraded_from_qr"
    assert ldw._classify_item({"local_path": "/flights", "headless_degraded": True, "viewport_ssim": 0.3}) == "headless_degraded"
    assert ldw._classify_item({"local_path": "/", "viewport_ssim": 0.85, "widget_parity": {"overall_score": 0.8}}) == "aligned"
    assert ldw._classify_item({"local_path": "/x", "viewport_ssim": 0.30, "widget_parity": {"overall_score": 0.5}}) == "major_gap"
    assert ldw._classify_item({"local_path": "/y", "viewport_ssim": 0.60, "widget_parity": {"overall_score": 0.7}}) == "needs_polish"

    is_qr, is_deg, _ = ldw._detect_real_capture_quality(
        "https://car.ctrip.com/zuche/landing",
        {"body_text": "让旅行更幸福 扫码体验优质租车 用携程APP或微信扫一扫", "counts": {"headings": 3, "buttons": 2, "visible_links": 10, "forms": 0, "visible_imgs": 2}},
        {"scroll_height": 1800, "counts": {"headings": 8, "buttons": 12, "inputs": 4, "filters": 6, "forms": 1, "tabs": 3, "visible_links": 20}},
    )
    assert is_qr is True and is_deg is False

    is_qr2, is_deg2, _ = ldw._detect_real_capture_quality(
        "https://flights.ctrip.com/online/channel/domestic",
        {"body_text": "", "counts": {"headings": 0, "buttons": 0, "visible_links": 0, "forms": 0, "visible_imgs": 0}},
        {"scroll_height": 1800, "counts": {"headings": 6, "buttons": 20, "inputs": 4, "filters": 2, "forms": 1, "tabs": 3, "visible_links": 18}},
    )
    assert is_qr2 is False and is_deg2 is True

    # 4) Flask API state, SSIM mean exclusion, visible-snap endpoints & gap report
    st = ldw.DiffWorkbenchState(
        site_id="ctrip",
        local_url="http://127.0.0.1:5189",
        real_origin="https://www.ctrip.com",
        storage_state=tmp_path / "storage.json",
        evidence_dir=None,
        work_dir=tmp_path / "wb",
    )
    # Seed one real comparable page + one QR-upgraded + one headless-degraded; verify mean SSIM excludes the latter two
    st.items["home"].update({"viewport_ssim": 0.80, "widget_parity": {"overall_score": 0.90}, "status": "aligned"})
    st.items["attractions_home"].update({"viewport_ssim": 0.15, "qr_boundary_upgraded": True, "status": "upgraded_from_qr"})
    st.items["flights_home"].update({"viewport_ssim": 0.20, "headless_degraded": True, "status": "headless_degraded"})

    client = ldw.create_app(st).test_client()
    r_idx = client.get("/")
    assert r_idx.status_code == 200
    html = r_idx.get_data(as_text=True)
    assert "左右真假对比" in html
    assert "功能超越" in html
    assert "无头受限" in html
    assert "打开可见窗" in html
    assert "抓拍可见窗对比" in html

    r_st = client.get("/api/state")
    assert r_st.status_code == 200
    payload = r_st.get_json()
    assert len(payload["items"]) == len(ldw.CTRIP_SEED_PAIRS)
    assert payload["summary"]["total_items"] == len(ldw.CTRIP_SEED_PAIRS)
    assert payload["summary"]["comparable_count"] == 1
    assert payload["summary"]["mean_viewport_ssim"] == 0.8
    assert payload["summary"]["status_counts"]["upgraded_from_qr"] >= 1
    assert payload["summary"]["status_counts"]["headless_degraded"] >= 1
    worst_ids = {w["id"] for w in payload["summary"]["worst_gaps"]}
    assert "attractions_home" not in worst_ids
    assert "flights_home" not in worst_ids

    r_gap = client.get("/api/gap-report")
    assert r_gap.status_code == 200
    assert r_gap.get_json()["site_id"] == "ctrip"

    r_cap = client.post("/api/visible-snap/capture", json={"item_id": "flights_home"})
    assert r_cap.status_code == 400
    assert r_cap.get_json()["ok"] is False

    r_cls = client.post("/api/visible-snap/close")
    assert r_cls.status_code == 200
    assert r_cls.get_json()["closed"] is True


def test_general_pipeline_capture_quality_ledger_visual_diff_and_generic_workbench(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw
    from webanything.capture_quality import classify_source_snapshot_quality
    from webanything.web_graph_explorer import audit_web_coverage

    fl = _load_mod("fidelity_ledger_cq_test", "tools/coupled-pipeline/fidelity_ledger.py")
    pvd = _load_mod("pvd_cq_test", "tools/coupled-pipeline/preflight_visual_diff.py")
    wp_cli = _load_mod("web_prescan_cq_test", "tools/coupled-pipeline/web_prescan.py")
    ldw = _load_mod("ldw_generic_test", "tools/coupled-pipeline/live_diff_workbench.py")

    # 1) Site-agnostic QR boundary + headless-degraded classification
    qr_q = classify_source_snapshot_quality(
        {"visible_text": "Scan the QR code to open in the app for tickets", "action_count": 3},
        url="https://tickets.example.com/landing",
        site_id="example",
    )
    assert qr_q["quality"] == "qr_only_boundary"
    assert qr_q["is_qr_boundary"] is True

    deg_q = classify_source_snapshot_quality(
        {"visible_text": "", "title": "Example", "action_count": 2, "actions": [{"label": "Copyright©"}, {"label": "example.com"}]},
        url="https://flights.example.com/search",
        site_id="example",
    )
    assert deg_q["quality"] == "headless_degraded"
    assert deg_q["is_headless_degraded"] is True

    deg_q0 = classify_source_snapshot_quality(
        {"visible_text": "", "title": "Example", "action_count": 0},
        url="https://flights.example.com/search",
        site_id="example",
    )
    assert deg_q0["quality"] == "headless_degraded"

    headed_q = classify_source_snapshot_quality(
        {"visible_text": "", "title": "Example", "action_count": 0},
        url="https://flights.example.com/search",
        site_id="example",
        captured_headed=True,
    )
    assert headed_q["quality"] == "ok"

    # 2) web_prescan CLI supports --headed on both scan and recapture
    parser = wp_cli._build_parser()
    a_scan = parser.parse_args(["scan", "--site-id", "demo", "--url", "https://example.com/", "--evidence-dir", str(tmp_path), "--headed"])
    assert a_scan.headed is True
    a_recap = parser.parse_args(["recapture", "--site-id", "demo", "--url", "https://example.com/", "--evidence-dir", str(tmp_path), "--target-url", "https://example.com/a", "--headed"])
    assert a_recap.headed is True

    # 3) audit_web_coverage separates qr_only_boundary vs headless_degraded visible recapture
    cov = audit_web_coverage(
        {"templates": [], "edges": [], "safety_blocked_events": []},
        {"seed_url": "https://example.com/", "nav_route_families": []},
        captured_records=[
            {
                "route_id": "qr_p",
                "source_url": "https://example.com/qr",
                "canonical_local_route": "/qr",
                "route_family": "/qr",
                "capture_quality": "qr_only_boundary",
                "qr_only_boundary": True,
                "status": "ok",
            },
            {
                "route_id": "deg_p",
                "source_url": "https://example.com/live-list",
                "canonical_local_route": "/live-list",
                "route_family": "/live-list",
                "capture_quality": "headless_degraded",
                "headless_degraded": True,
                "status": "ok",
            },
        ],
    )
    assert cov["qr_only_boundaries_count"] == 1
    assert cov["headless_degraded_routes_count"] == 1
    assert cov["blank_or_error_routes_count"] == 0
    assert len(cov["visible_recapture_requests"]) == 1
    assert cov["visible_recapture_requests"][0]["kind"] == "headless_degraded_visible_recapture"
    assert cov["visible_recapture_requests"][0]["requires_headed"] is True

    # 4) Build tiny candidate + evidence with 1 normal, 1 QR boundary, 1 headless-degraded route
    cand = tmp_path / "demo_site"
    cand.mkdir()
    (cand / "app.py").write_text(
        """from flask import Flask, jsonify
app = Flask(__name__)

@app.get("/")
def home():
    return "<html><body style='margin:0;background:#ffffff;font-family:sans-serif'><h1>Example Home</h1><button>Explore</button></body></html>"

@app.get("/qr")
def qr_upgraded():
    return '''<html><body style="margin:0;background:#0b132b;color:#fff;font-family:sans-serif">
      <h1>Book Tickets Directly</h1>
      <form><input placeholder="City"><input placeholder="Date"><button>Search</button></form>
      <button>Filter A</button><button>Filter B</button><button>Filter C</button><button>Book Now</button>
    </body></html>'''

@app.get("/live-list")
def live_list():
    return "<html><body style='margin:0;background:#f5f7fa'><h1>Live Flights</h1><button>Book</button></body></html>"

@app.post("/_reset")
def reset():
    return jsonify(ok=True)
""",
        encoding="utf-8",
    )

    ev = tmp_path / "demo_ev"
    rdir = ev / "authorized-browser-export" / "routes"
    gdir = ev / "web_graph"
    rdir.mkdir(parents=True)
    gdir.mkdir(parents=True)

    # Normal white home screenshot + JSON
    Image.new("RGB", (600, 400), (255, 255, 255)).save(rdir / "home.source-visible.png")
    (rdir / "home.json").write_text(
        json.dumps({"source_url": "https://example.com/", "canonical_local_route": "/", "title": "Example Home", "visible_text": "Example Home Explore", "action_count": 10}),
        encoding="utf-8",
    )
    # QR boundary screenshot (bright white) vs dark interactive local page -> intentionally low SSIM, must NOT fail!
    qr_img = Image.new("RGB", (600, 400), (255, 255, 255))
    ImageDraw.Draw(qr_img).rectangle([200, 100, 400, 300], fill=(220, 220, 220))
    qr_img.save(rdir / "qr.source-visible.png")
    (rdir / "qr.json").write_text(
        json.dumps({"source_url": "https://example.com/qr", "canonical_local_route": "/qr", "title": "QR Promo", "visible_text": "Scan the QR code to open in the app", "action_count": 2}),
        encoding="utf-8",
    )
    # Headless-degraded empty shell screenshot
    Image.new("RGB", (600, 400), (255, 255, 255)).save(rdir / "live_list.source-visible.png")
    (rdir / "live_list.json").write_text(
        json.dumps({"source_url": "https://example.com/live-list", "canonical_local_route": "/live-list", "title": "Flights", "visible_text": "", "action_count": 0}),
        encoding="utf-8",
    )

    vd_rep = pvd.run_visual_diff_preflight(cand, ev, tmp_path / "vd_out")
    assert vd_rep["upgraded_from_qr_count"] == 1
    assert vd_rep["headless_degraded_count"] == 1
    assert vd_rep["routes_comparable"] == 1
    qr_leads = [c for c in vd_rep["repair_candidates"] if c.get("route") == "/qr"]
    assert qr_leads == [], f"QR-upgraded route must not emit false visual repair leads: {qr_leads}"
    deg_leads = [c for c in vd_rep["repair_candidates"] if c.get("route") == "/live-list"]
    assert len(deg_leads) == 1 and deg_leads[0]["routing_action"] == "evidence_gap"

    vd_path = tmp_path / "preflight-diff.json"
    vd_path.write_text(json.dumps(vd_rep, ensure_ascii=False), encoding="utf-8")
    led = fl.build_fidelity_ledger(candidate_root=cand, evidence_dir=ev, visual_report_path=vd_path)
    assert led["ledger"]["counts"]["upgraded_from_qr"] == 1
    assert led["ledger"]["counts"]["headless_degraded"] == 1
    assert led["ledger"]["counts"]["visual_mismatch"] == 0
    assert "/qr" in led["affected_shards"]["frozen_verified_routes"]
    assert len(led["recapture_bundle"]["visible_recapture_requests"]) == 1
    assert led["recapture_bundle"]["visible_recapture_requests"][0]["url"] == "https://example.com/live-list"

    # 5) Generic (non-Ctrip) Live Diff Workbench auto-seeds from evidence_dir without Ctrip seeds
    wb_st = ldw.DiffWorkbenchState(
        site_id="example",
        local_url="http://127.0.0.1:5999",
        real_origin="https://example.com",
        storage_state=tmp_path / "ex_storage.json",
        evidence_dir=ev,
        work_dir=tmp_path / "ex_wb",
    )
    assert "hotels_list_sh" not in wb_st.items
    assert "home" in wb_st.items
    assert "qr" in wb_st.items and wb_st.items["qr"]["local_path"] == "/qr"
    assert "live_list" in wb_st.items and wb_st.items["live_list"]["local_path"] == "/live-list"







