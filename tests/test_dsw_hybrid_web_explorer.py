"""Tests for WebAnything's DSW-Hybrid 0-LLM Web Pre-Scanner, Risk Gates & DSW AppGraph v2 Exporter."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from flask import Flask, redirect, render_template_string
from werkzeug.serving import make_server

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from webanything.web_graph_explorer import (  # noqa: E402
    WebGraphExplorer,
    WebPrescanConfig,
    audit_web_coverage,
    classify_web_risk_control,
    compute_dom_structure_hash,
    export_evidence_dir_to_dsw_graph,
    extract_web_static_prior,
    fold_repeating_cards,
    normalize_route_family,
    select_in_page_probe_candidates,
)


def test_normalize_route_family_collapses_ids_and_queries() -> None:
    assert normalize_route_family("/video/BV1xx411c7mD") == "/video/{bvid}"
    assert normalize_route_family("/video/BV1ab999z8kQ") == "/video/{bvid}"
    assert normalize_route_family("/space/532741557/video") == "/space/{id}/video"
    assert normalize_route_family("/help/question/2") == "/help/question/{id}"
    assert normalize_route_family("/orders/ct260001") == "/orders/{id}"
    assert normalize_route_family("/vacations/detail/p28615681") == "/vacations/detail/{id}"
    assert normalize_route_family("/search?keyword=%E6%9D%8E%E7%99%BD&page=2") == "/search?keyword={q}&page={q}"
    assert normalize_route_family("/v/popular/rank/all") == "/v/popular/rank/all"
    assert normalize_route_family("/") == "/"


def test_dom_structure_hash_is_content_free_across_siblings() -> None:
    seed = "https://www.bilibili.com/"
    snap_a = {
        "source_url": "https://www.bilibili.com/video/BV1aa1111111",
        "canonical_local_route": "/video/BV1aa1111111",
        "title": "Video Alpha - Bilibili",
        "viewport": {"width": 1440, "height": 1000},
        "actions": [
            {"node_id": "n1", "tag": "a", "label": "首页", "href": "/", "bbox": {"x": 20, "y": 16, "width": 60, "height": 30}},
            {"node_id": "n2", "tag": "input", "label": "搜索", "bbox": {"x": 300, "y": 16, "width": 320, "height": 36}},
            {"node_id": "n3", "tag": "a", "label": "UP主A", "href": "https://space.bilibili.com/111111", "bbox": {"x": 1000, "y": 240, "width": 120, "height": 40}},
            {"node_id": "n4", "tag": "a", "label": "相关视频1", "href": "/video/BV1cc3333333", "bbox": {"x": 1000, "y": 360, "width": 260, "height": 80}},
        ],
    }
    snap_b = {
        "source_url": "https://www.bilibili.com/video/BV1bb2222222",
        "canonical_local_route": "/video/BV1bb2222222",
        "title": "Completely Different Video Title",
        "viewport": {"width": 1440, "height": 1000},
        "actions": [
            {"node_id": "m1", "tag": "a", "label": "首页", "href": "/", "bbox": {"x": 20, "y": 16, "width": 60, "height": 30}},
            {"node_id": "m2", "tag": "input", "label": "搜索", "bbox": {"x": 300, "y": 16, "width": 320, "height": 36}},
            {"node_id": "m3", "tag": "a", "label": "UP主B", "href": "https://space.bilibili.com/999999", "bbox": {"x": 1000, "y": 240, "width": 120, "height": 40}},
            {"node_id": "m4", "tag": "a", "label": "相关视频2", "href": "/video/BV1dd4444444", "bbox": {"x": 1000, "y": 360, "width": 260, "height": 80}},
        ],
    }
    snap_search = {
        "source_url": "https://search.bilibili.com/all?keyword=test",
        "canonical_local_route": "/search?keyword=test",
        "title": "Search",
        "viewport": {"width": 1440, "height": 1000},
        "actions": snap_a["actions"],
    }
    assert compute_dom_structure_hash(snap_a, seed_url=seed) == compute_dom_structure_hash(snap_b, seed_url=seed)
    assert compute_dom_structure_hash(snap_a, seed_url=seed) != compute_dom_structure_hash(snap_search, seed_url=seed)


def test_fold_repeating_cards_and_sandbox_bold_risk_gates() -> None:
    seed = "https://www.bilibili.com/"
    actions = [
        {"node_id": "nav_1", "tag": "a", "label": "热门", "href": "/v/popular/all", "bbox": {"x": 100, "y": 20, "width": 60, "height": 32}},
        {"node_id": "nav_2", "tag": "a", "label": "大会员", "href": "/vip", "bbox": {"x": 900, "y": 20, "width": 70, "height": 32}},
        {"node_id": "card_1", "tag": "a", "label": "视频1", "href": "/video/BV1aa1111111", "bbox": {"x": 40, "y": 260, "width": 240, "height": 180}},
        {"node_id": "card_2", "tag": "a", "label": "视频2", "href": "/video/BV1bb2222222", "bbox": {"x": 300, "y": 260, "width": 240, "height": 180}},
        {"node_id": "card_3", "tag": "a", "label": "视频3", "href": "/video/BV1cc3333333", "bbox": {"x": 560, "y": 260, "width": 240, "height": 180}},
        {"node_id": "btn_pay", "tag": "button", "label": "立即支付 ¥15", "bbox": {"x": 500, "y": 600, "width": 160, "height": 44}},
        {"node_id": "btn_logout", "tag": "button", "label": "退出登录", "bbox": {"x": 700, "y": 600, "width": 120, "height": 44}},
        {"node_id": "btn_post", "tag": "button", "label": "发布动态", "bbox": {"x": 850, "y": 600, "width": 120, "height": 44}},
    ]
    annotated, folded = fold_repeating_cards(actions, source_url=seed, seed_url=seed)
    assert folded == 2
    by_id = {item["element_id"]: item for item in annotated}
    assert by_id["card_1"]["folded"] is False
    assert by_id["card_2"]["folded"] is True
    assert by_id["card_2"]["group_representative_id"] == "card_1"
    assert by_id["card_3"]["folded"] is True
    assert by_id["nav_1"]["folded"] is False
    assert by_id["nav_2"]["safety_tag"] is None  # VIP entry is SAFE under sandbox_bold
    assert by_id["btn_pay"]["safety_tag"] == "payment"
    assert by_id["btn_logout"]["safety_tag"] == "logout_or_delete"
    assert by_id["btn_post"]["safety_tag"] == "public_submit"

    # Extra unit assertions on sandbox_bold boundaries
    assert classify_web_risk_control({"tag": "a", "label": "购物车"}) is None
    assert classify_web_risk_control({"tag": "a", "label": "我的订单"}) is None
    assert classify_web_risk_control({"tag": "button", "label": "Confirm Payment"}) == "payment"
    assert classify_web_risk_control({"tag": "button", "label": "+ 充值 ¥500"}) == "payment"
    assert classify_web_risk_control({"tag": "button", "label": "修改密码"}) == "account_security"
    # Long FAQ doc links & read-only filter resets must NOT be false-flagged as risk mutations
    assert classify_web_risk_control({"tag": "a", "label": "提交订单时输入姓名需注意哪些问题？", "href": "/help/question/2"}) is None
    assert classify_web_risk_control({"tag": "button", "label": "清空全部筛选"}) is None

    # Cross-page chrome deduplication & content-first probing priority
    probe_snap = {
        "url": "https://example.com/hotels",
        "viewport": {"width": 1440, "height": 1000},
        "actions": [
            {"selector": "[data-id=1]", "tag": "button", "label": "折叠或展开左侧导航栏", "rect": {"x": 16, "y": 24, "width": 36, "height": 36}},
            {"selector": "[data-id=2]", "tag": "button", "label": "酒店 按回车键打开菜单", "rect": {"x": 20, "y": 140, "width": 120, "height": 40}},
            {"selector": "[data-id=3]", "tag": "button", "label": "房型筛选", "rect": {"x": 420, "y": 260, "width": 100, "height": 36}},
            {"selector": "[data-id=4]", "tag": "button", "label": "+ 充值 ¥500", "rect": {"x": 600, "y": 260, "width": 120, "height": 36}},
        ],
    }
    first_page = select_in_page_probe_candidates(probe_snap, max_probes=3, seen_chrome_labels=set())
    # Content button comes first, top-up risk control is excluded, chrome controls come last
    assert [c["label"] for c in first_page] == ["房型筛选", "折叠或展开左侧导航栏", "酒店 按回车键打开菜单"]
    assert first_page[0]["is_chrome"] is False
    assert first_page[1]["is_chrome"] is True
    # Subsequent pages skip already-probed global chrome controls
    next_page = select_in_page_probe_candidates(
        probe_snap,
        max_probes=3,
        seen_chrome_labels={"折叠或展开左侧导航栏", "酒店 按回车键打开菜单"},
    )
    assert [c["label"] for c in next_page] == ["房型筛选"]


def test_offline_export_to_dsw_app_graph_v2_and_coverage_audit(tmp_path: Path) -> None:
    seed = "https://www.bilibili.com/"
    routes_dir = tmp_path / "evidence" / "authorized-browser-export" / "routes"
    routes_dir.mkdir(parents=True)

    # Create dummy screenshots & route snapshots
    (routes_dir / "home.source-visible.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (routes_dir / "video_1.source-visible.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (routes_dir / "video_2.source-visible.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (routes_dir / "member.source-visible.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    home_snap = {
        "source_url": "https://www.bilibili.com/",
        "canonical_local_route": "/",
        "title": "哔哩哔哩首页",
        "visible_text": "哔哩哔哩 热门 排行榜 动态 创作中心",
        "viewport": {"width": 1440, "height": 1000},
        "actions": [
            {"node_id": "n1", "tag": "a", "label": "热门", "href": "/v/popular/all", "bbox": {"x": 80, "y": 20, "width": 50, "height": 30}},
            {"node_id": "n2", "tag": "a", "label": "动态", "href": "https://t.bilibili.com/", "bbox": {"x": 150, "y": 20, "width": 50, "height": 30}},
            {"node_id": "n3", "tag": "a", "label": "创作中心", "href": "https://member.bilibili.com/platform/home", "bbox": {"x": 220, "y": 20, "width": 70, "height": 30}},
            {"node_id": "n4", "tag": "a", "label": "视频A", "href": "/video/BV1aa1111111", "bbox": {"x": 40, "y": 260, "width": 240, "height": 180}},
            {"node_id": "n5", "tag": "input", "label": "搜索", "bbox": {"x": 400, "y": 20, "width": 300, "height": 36}},
        ],
    }
    v1 = {
        "source_url": "https://www.bilibili.com/video/BV1aa1111111",
        "canonical_local_route": "/video/BV1aa1111111",
        "title": "视频A",
        "visible_text": "视频详情 弹幕 评论",
        "viewport": {"width": 1440, "height": 1000},
        "actions": [
            {"node_id": "v1", "tag": "button", "label": "发送弹幕", "bbox": {"x": 600, "y": 600, "width": 90, "height": 36}},
        ],
    }
    v2 = {
        "source_url": "https://www.bilibili.com/video/BV1bb2222222",
        "canonical_local_route": "/video/BV1bb2222222",
        "title": "视频B",
        "visible_text": "另一个视频详情",
        "viewport": {"width": 1440, "height": 1000},
        "actions": [
            {"node_id": "v1", "tag": "button", "label": "发送弹幕", "bbox": {"x": 600, "y": 600, "width": 90, "height": 36}},
        ],
    }
    member_auth = {
        "source_url": "https://passport.bilibili.com/login",
        "canonical_local_route": "/member/platform/home",
        "auth_redirect_detected": True,
        "title": "登录",
        "visible_text": "请先登录",
        "viewport": {"width": 1440, "height": 1000},
        "actions": [],
    }
    (routes_dir / "home.json").write_text(json.dumps(home_snap), encoding="utf-8")
    (routes_dir / "home.svgs.json").write_text(json.dumps({"svgs": [{"id": "s1"}, {"id": "s2"}]}), encoding="utf-8")
    (routes_dir / "video_1.json").write_text(json.dumps(v1), encoding="utf-8")
    (routes_dir / "video_2.json").write_text(json.dumps(v2), encoding="utf-8")
    (routes_dir / "member.json").write_text(json.dumps(member_auth), encoding="utf-8")

    out_dir = tmp_path / "dsw_graph"
    res = export_evidence_dir_to_dsw_graph(
        tmp_path / "evidence",
        out_dir,
        site_id="bilibili",
        display_name="哔哩哔哩 Web",
        seed_url=seed,
    )
    graph = json.loads((out_dir / "graph.json").read_text(encoding="utf-8"))
    risk = json.loads((out_dir / "risk_gates.json").read_text(encoding="utf-8"))
    cov = json.loads((out_dir / "coverage_report.json").read_text(encoding="utf-8"))

    assert graph["schema_version"] == "2.0.0"
    assert graph["platform"] == "web"
    # video_1 and video_2 deduplicated into 1 template with instance_count == 2
    assert res["templates_total"] == 3
    video_tpls = [t for t in graph["templates"] if t["canonical_family_name"] == "/video/{bvid}"]
    assert len(video_tpls) == 1
    assert video_tpls[0]["instance_count"] == 2
    assert len(video_tpls[0]["sample_variants"]) == 1
    assert risk["risk_gate_count"] == 1
    assert risk["risk_gates"][0]["category"] == "public_submit"
    assert cov["auth_gated_routes_count"] == 1
    # /v/popular/all and /t were in Step 0 nav prior but not captured
    uncaptured = {x["route_family"] for x in cov["uncaptured_nav_families"]}
    assert "/v/popular/all" in uncaptured
    assert "/t" in uncaptured


def test_live_0_llm_web_prescan_and_resume_against_local_server(tmp_path: Path) -> None:
    app = Flask(__name__)

    @app.get("/")
    def index():
        return render_template_string(
            """<!doctype html><html><head><title>Demo Bili</title></head><body>
            <header style="height:60px;display:flex;gap:16px">
              <a href="/">首页</a>
              <a href="/popular">热门</a>
              <a href="/member">创作中心</a>
              <input type="search" placeholder="搜索视频" />
              <svg width="24" height="24" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></svg>
            </header>
            <main style="margin-top:160px">
              <a href="/video/BV1aa1111111" style="display:block;height:40px">视频1</a>
              <a href="/video/BV1bb2222222" style="display:block;height:40px">视频2</a>
              <a href="/video/BV1cc3333333" style="display:block;height:40px">视频3</a>
              <a href="/video/BV1dd4444444" style="display:block;height:40px">视频4</a>
            </main></body></html>"""
        )

    @app.get("/popular")
    def popular():
        return render_template_string(
            """<!doctype html><html><head><title>热门榜</title></head><body>
            <header style="height:60px"><a href="/">首页</a></header>
            <main style="margin-top:160px"><h1>热门视频</h1><button>立即支付</button></main>
            </body></html>"""
        )

    @app.get("/video/<bvid>")
    def video(bvid: str):
        return render_template_string(
            f"""<!doctype html><html><head><title>播放 {bvid}</title></head><body>
            <header style="height:60px"><a href="/">首页</a></header>
            <main style="margin-top:160px"><h1>{bvid}</h1><button>发送弹幕</button></main>
            </body></html>"""
        )

    @app.get("/member")
    def member():
        return redirect("/passport/login")

    @app.get("/passport/login")
    def login():
        return "<!doctype html><html><head><title>登录</title></head><body><h1>请登录</h1></body></html>"

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    server = make_server("127.0.0.1", port, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{port}/"
        ev_dir = tmp_path / "evidence"
        cfg = WebPrescanConfig(
            site_id="demo_bili",
            display_name="Demo Bili",
            seed_url=base_url,
            evidence_dir=ev_dir,
            max_pages=10,
            max_depth=2,
            max_family_deep=2,
        )
        summary = WebGraphExplorer(cfg).scan()
        assert summary["pages_scanned_this_run"] >= 4
        # Max 2 videos captured out of 4 sibling video links due to max_family_deep=2
        ckpt = json.loads((ev_dir / "web_graph" / "checkpoint.json").read_text(encoding="utf-8"))
        assert ckpt["family_counts"].get("/video/{bvid}", 0) == 2
        assert any("/member" in u for u in ckpt["auth_gated_urls"])
        risk = json.loads((ev_dir / "web_graph" / "risk_gates.json").read_text(encoding="utf-8"))
        cats = {g["category"] for g in risk["risk_gates"]}
        assert "payment" in cats
        assert "public_submit" in cats
        # Resume run re-probes ONLY the auth-gated URL and skips already captured public pages
        cfg_resume = WebPrescanConfig(
            site_id="demo_bili",
            display_name="Demo Bili",
            seed_url=base_url,
            evidence_dir=ev_dir,
            max_pages=12,
            max_depth=2,
            max_family_deep=2,
            resume=True,
        )
        resumed = WebGraphExplorer(cfg_resume).scan()
        assert resumed["pages_scanned_this_run"] == 1
    finally:
        server.shutdown()
        thread.join(timeout=3)


def _find_node_binary() -> str:
    import shutil

    found = shutil.which("node")
    if found:
        return found
    try:
        import playwright

        pw_node = Path(playwright.__file__).resolve().parent / "driver" / "node"
        if pw_node.is_file():
            return str(pw_node)
    except Exception:
        pass
    pytest.skip("Node.js binary not available in test environment")
    return "node"


def test_coupled_builder_prompt_consumes_prescan_in_full_mode_only(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    graph_dir = ws / "evidence" / "web_graph"
    graph_dir.mkdir(parents=True)
    (graph_dir / "graph.json").write_text(
        json.dumps(
            {
                "schema_version": "2.0.0",
                "templates": [
                    {
                        "template_id": "tpl_001",
                        "activity": "/",
                        "title_hint": "Home",
                        "inline_svg_count": 12,
                        "sample_screenshot": "screenshots/home.png",
                    }
                ],
                "edges": [],
            }
        ),
        encoding="utf-8",
    )
    (graph_dir / "risk_gates.json").write_text(
        json.dumps(
            {
                "risk_gates": [
                    {"category": "payment", "route": "/vip", "label": "立即支付", "element_id": "btn_1"}
                ]
            }
        ),
        encoding="utf-8",
    )
    (graph_dir / "coverage_report.json").write_text(
        json.dumps(
            {
                "qr_only_boundaries": [{"route": "/piao"}],
                "headless_degraded_routes": [{"canonical_local_route": "/flights", "source_url": "https://flights.example.com/"}],
            }
        ),
        encoding="utf-8",
    )
    helper_js = (REPO_ROOT / "tools" / "coupled-pipeline" / "prescan_context.mjs").as_uri()
    builder_path = REPO_ROOT / "tools" / "coupled-pipeline" / "run_coupled_builder.mjs"
    verifier_path = REPO_ROOT / "tools" / "coupled-pipeline" / "run_independent_verifier.mjs"
    script = f"""
import {{ buildPrescanPromptSection }} from {json.dumps(helper_js)};
const evRoot = {json.dumps(str(ws / "evidence"))};
const fullSection = buildPrescanPromptSection(evRoot, {{ taskGrounded: false }});
const jitSection = buildPrescanPromptSection(evRoot, {{ taskGrounded: true }});
console.log(JSON.stringify({{
  fullHasPrescan: fullSection.includes("Pre-scanned 0-LLM Web Site Map & Risk Gates"),
  fullHasRiskGate: fullSection.includes("立即支付"),
  fullHasQrUpgrade: fullSection.includes("upgraded_from_qr"),
  fullHasHeadlessTriage: fullSection.includes("--headed"),
  jitIsEmpty: jitSection === "",
}}));
"""
    node_bin = _find_node_binary()
    subprocess.run([node_bin, "--check", str(builder_path)], check=True)
    subprocess.run([node_bin, "--check", str(verifier_path)], check=True)
    subprocess.run([node_bin, "--check", str(REPO_ROOT / "tools" / "coupled-pipeline" / "prescan_context.mjs")], check=True)
    proc = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout.strip())
    assert data["fullHasPrescan"] is True
    assert data["fullHasRiskGate"] is True
    assert data["fullHasQrUpgrade"] is True
    assert data["fullHasHeadlessTriage"] is True
    assert data["jitIsEmpty"] is True
    builder_src = builder_path.read_text(encoding="utf-8")
    assert "buildPrescanPromptSection(evidenceRoot, { taskGrounded })" in builder_src
    assert "SHELL GEOMETRY, ARCHETYPE CLUSTERING & CAPTURE-QUALITY TRIAGE RULE" in builder_src
    verifier_src = verifier_path.read_text(encoding="utf-8")
    assert "Capture-Quality Triage & Multi-Signal Fidelity Policy" in verifier_src


def test_natural_convergence_in_page_probing_and_session_safety(tmp_path: Path) -> None:
    from flask import request

    app = Flask(__name__)
    state = {"logout_clicked": False}

    @app.get("/static/shared.css")
    def shared_css():
        from flask import Response
        return Response("body{font-family:sans-serif;background:#fff;color:#111}", mimetype="text/css")

    @app.get("/")
    def index():
        return render_template_string(
            """<!doctype html><html><head><title>PreLogin Demo</title><link rel="stylesheet" href="/static/shared.css"></head><body>
            <header style="height:60px;display:flex;gap:16px">
              <a href="/">首页</a>
              <a href="/guides">攻略广场</a>
              <a href="/vip">会员中心</a>
              <button type="button" onclick="fetch('/api/logout')">退出登录</button>
            </header>
            <main style="margin-top:160px">
              <div role="tablist" style="display:flex;gap:12px">
                <button role="tab" type="button" id="tab-hot" onclick="document.getElementById('panel').innerHTML='<h3>热门实测推荐</h3><button type=button>展开更多筛选</button><a href=/events>限定活动</a>'">筛选热门</button>
              </div>
              <div id="panel"><p>默认广场内容</p></div>
              <button type="button" onclick="window.location.href='/guides/101'">查看攻略详情</button>
            </main></body></html>"""
        )

    @app.get("/guides")
    def guides():
        cards = "".join(
            f'<a href="/guides/{101 + i}" style="display:block;height:36px">攻略条目 {i + 1}</a>'
            for i in range(5)
        )
        slug_cards = "".join(
            f'<a href="/guides/city/{city}" style="display:block;height:36px">{city} 城市攻略</a>'
            for city in ("beijing", "shanghai", "chengdu", "hangzhou", "xian", "xiamen")
        )
        return render_template_string(
            f"""<!doctype html><html><head><title>攻略广场</title><link rel="stylesheet" href="/static/shared.css"></head><body>
            <header style="height:60px"><a href="/">首页</a></header>
            <main style="margin-top:160px">{cards}{slug_cards}</main></body></html>"""
        )

    @app.get("/guides/city/<slug>")
    def guide_city(slug: str):
        return render_template_string(
            f"""<!doctype html><html><head><title>{slug} 城市指南</title></head><body>
            <header style="height:60px"><a href="/">首页</a></header>
            <main style="margin-top:160px"><h1>{slug} 必玩景点</h1><button type="button">收藏城市</button></main>
            </body></html>"""
        )

    @app.get("/guides/<int:gid>")
    def guide_detail(gid: int):
        return render_template_string(
            f"""<!doctype html><html><head><title>攻略 {gid}</title></head><body>
            <header style="height:60px"><a href="/">首页</a></header>
            <main style="margin-top:160px"><h1>攻略详情 #{gid}</h1><button type="button">发表评论</button></main>
            </body></html>"""
        )

    @app.get("/events")
    def events():
        return render_template_string(
            """<!doctype html><html><head><title>限定活动</title></head><body>
            <header style="height:60px"><a href="/">首页</a></header>
            <main style="margin-top:160px"><h1>隐藏Tab揭示的活动页</h1></main></body></html>"""
        )

    @app.get("/vip")
    def vip():
        if request.cookies.get("demo_auth") != "logged_in_ok":
            return redirect("/passport/login")
        return render_template_string(
            """<!doctype html><html><head><title>会员中心</title></head><body>
            <header style="height:60px"><a href="/">首页</a></header>
            <main style="margin-top:160px"><h1>尊享会员权益</h1><button type="button">立即支付 ¥29</button></main>
            </body></html>"""
        )

    @app.get("/passport/login")
    def login():
        return "<!doctype html><html><head><title>登录</title></head><body><h1>请先登录</h1></body></html>"

    @app.get("/api/logout")
    def api_logout():
        state["logout_clicked"] = True
        return "logged_out"

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    server = make_server("127.0.0.1", port, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{port}/"
        # Pre-seed logged-in Playwright storage_state upfront (user logs in once before scan)
        storage_path = tmp_path / "storage_state.json"
        storage_path.write_text(
            json.dumps(
                {
                    "cookies": [
                        {
                            "name": "demo_auth",
                            "value": "logged_in_ok",
                            "domain": "127.0.0.1",
                            "path": "/",
                            "expires": -1,
                            "httpOnly": False,
                            "secure": False,
                            "sameSite": "Lax",
                        }
                    ],
                    "origins": [],
                }
            ),
            encoding="utf-8",
        )
        ev_dir = tmp_path / "evidence"
        # First run intentionally hits a small budget cap (max_pages=2) so we also verify
        # seamless --resume draining of checkpoint.json["pending_frontier"]!
        cfg_partial = WebPrescanConfig(
            site_id="prelogin_demo",
            display_name="PreLogin Demo",
            seed_url=base_url,
            evidence_dir=ev_dir,
            storage_state_path=storage_path,
            max_pages=2,
            max_depth=3,
            max_family_deep=2,
            converge=True,
            probe_in_page=True,
            max_in_page_probes_per_page=4,
        )
        partial = WebGraphExplorer(cfg_partial).scan()
        assert partial["convergence"]["stop_reason"] == "budget_cap_hit"
        assert partial["coverage"]["is_exploration_complete"] is False
        assert partial["convergence"]["remaining_frontier_count"] >= 1

        cfg = WebPrescanConfig(
            site_id="prelogin_demo",
            display_name="PreLogin Demo",
            seed_url=base_url,
            evidence_dir=ev_dir,
            storage_state_path=storage_path,
            max_pages=30,
            max_depth=3,
            max_family_deep=2,
            resume=True,
            converge=True,
            probe_in_page=True,
            max_in_page_probes_per_page=4,
        )
        summary = WebGraphExplorer(cfg).scan()
        assert summary["pages_scanned_this_run"] >= 4
        cov = summary["coverage"]
        conv = summary["convergence"]

        # 1. Pre-login unlocked /vip without hitting any auth wall
        assert cov["auth_gated_routes_count"] == 0
        # 2. Natural convergence drained the entire route-family frontier
        assert conv["stop_reason"] == "frontier_exhausted"
        assert cov["is_exploration_complete"] is True
        assert cov["uncaptured_nav_families_count"] == 0
        # 3. In-page L1 -> L2 probing discovered both DOM tab switch (+ screenshot!) + JS navigation + hidden /events route
        assert cov["in_page_states_total"] >= 1
        assert cov["in_page_screenshots_total"] >= 1
        assert cov["js_discovered_routes_total"] >= 1
        graph = json.loads((ev_dir / "web_graph" / "graph.json").read_text(encoding="utf-8"))
        assert graph["stats"]["in_page_screenshots_total"] >= 1
        in_page_shots = [
            st["screenshot"]
            for t in graph["templates"]
            for st in (t.get("in_page_states") or [])
            if st.get("screenshot")
        ]
        assert len(in_page_shots) >= 1
        assert all((ev_dir / "web_graph" / rel).is_file() for rel in in_page_shots)
        # 3b. Cross-route shared asset deduplication stored /static/shared.css ONCE in _shared_pool
        pool_dir = ev_dir / "authorized-browser-export" / "assets" / "_shared_pool"
        assert pool_dir.is_dir()
        pool_files = [p for p in pool_dir.iterdir() if p.is_file() and not p.name.startswith(".")]
        assert len(pool_files) == 1
        assert graph["stats"]["asset_pool_unique_files"] == 1
        captured_routes = {t["activity"] for t in graph["templates"]}
        assert "/vip" in captured_routes
        assert "/events" in captured_routes
        assert any(r.startswith("/guides/") for r in captured_routes)
        # 4. Sibling folding capped /guides/{id} to 2 out of 5 AND dynamically folded /guides/city/{slug} to 2 out of 6
        ckpt = json.loads((ev_dir / "web_graph" / "checkpoint.json").read_text(encoding="utf-8"))
        assert ckpt["family_counts"].get("/guides/{id}", 0) == 2
        assert "/guides/city" in conv["folded_slug_prefixes"]
        captured_city_slugs = [r for r in captured_routes if r.startswith("/guides/city/")]
        assert len(captured_city_slugs) == 2
        # 5. sandbox_bold NEVER clicked 退出登录 (session remained intact!)
        assert state["logout_clicked"] is False

        # 6. Targeted incremental recapture adds /guides/105 cleanly on top of checkpoint
        recap_cfg = WebPrescanConfig(
            site_id="prelogin_demo",
            display_name="PreLogin Demo",
            seed_url=base_url,
            evidence_dir=ev_dir,
            storage_state_path=storage_path,
            max_pages=40,
            max_depth=2,
            max_family_deep=2,
            resume=True,
            probe_in_page=False,
            recapture_urls=(f"{base_url}guides/105",),
        )
        recap_summary = WebGraphExplorer(recap_cfg).scan()
        assert recap_summary["pages_scanned_this_run"] == 1
        ckpt_after = json.loads((ev_dir / "web_graph" / "checkpoint.json").read_text(encoding="utf-8"))
        assert f"{base_url}guides/105" in ckpt_after["visited_urls"]
    finally:
        server.shutdown()
        thread.join(timeout=3)

