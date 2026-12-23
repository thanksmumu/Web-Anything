"""Comprehensive offline test suite for Mobile-Only Pipeline v4 systemic fixes (Fixes 1–6).

100% offline/local — NEVER touches ADB, emulators, or live network.
Reads real Luckin Coffee captures strictly read-only (copying into `tmp_path` whenever mutating).
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
import pytest

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "tools" / "coupled-pipeline"
SRC_DIR = ROOT / "src"
for p in (str(PIPELINE_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import kakashi_device_hub as kh  # noqa: E402
import mobile_catalog_extractor as mce  # noqa: E402
import mobile_verifier as mv  # noqa: E402
import preflight_apk_diff as pad  # noqa: E402
import preflight_browser as pb  # noqa: E402
import preflight_reset as pr  # noqa: E402
import surface_lite_crawler as slc  # noqa: E402
from webanything.privacy_sanitizer import sanitize_mobile_capture_dir  # noqa: E402

LUCKIN_DEEP_CAPTURE = Path("/Users/xietianci/.gemini/antigravity/scratch/webanything_runs/luckin_mobile_pilot/deep_capture")


def _png_bytes(rgb: tuple[int, int, int] = (245, 246, 248), size: tuple[int, int] = (108, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, rgb).save(buf, format="PNG")
    return buf.getvalue()


def _dir_sha256_snapshot(directory: Path) -> dict[str, str]:
    snap: dict[str, str] = {}
    for f in sorted(directory.rglob("*")):
        if f.is_file():
            snap[f.relative_to(directory).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return snap


# ---------------------------------------------------------------------------
# Fix 1: Fail-Closed Real-Account Transaction Risk Gate (Web-Anything)
# ---------------------------------------------------------------------------

def test_fix1_fail_closed_transaction_gate_wa() -> None:
    blocked_labels = [
        "去结算", "立即购买", "提交订单", "确认订单", "立即下单", "去下单", "下单",
        "去支付", "立即支付", "确认支付", "立即付款", "免密支付", "微信支付", "支付宝",
        "余额支付", "充值", "开通", "呼叫", "确认用车", "确认转账", "退出登录", "注销",
        "删除账号", "解绑",
        "Checkout", "Place Order", "Confirm Order", "Submit Order", "Buy Now",
        "Pay Now", "Confirm Payment", "Send Money", "Confirm Transfer",
        "Request Ride", "Reserve", "Reserve Surprise Bag · £4.99",
        "Log Out", "Sign Out", "Delete Account",
        "去支付 ¥9.90 (已优惠¥19.10)",
    ]
    for lbl in blocked_labels:
        assert slc.is_safe_tile_label(lbl) is False, f"surface_lite_crawler failed to block: {lbl}"
        assert kh.is_safe_control(lbl) is False, f"kakashi_device_hub failed to block: {lbl}"

    # Safe navigation / browsing / SKU controls remain allowed
    for safe_lbl in ("首页", "菜单", "我的", "我的订单", "优惠券", "选规格", "加入购物车", "设置", "历史记录"):
        assert slc.is_safe_tile_label(safe_lbl) is True, f"should allow safe label: {safe_lbl}"
        assert kh.is_safe_control(safe_lbl) is True, f"should allow safe control: {safe_lbl}"

    # DETAIL_CTA_RE must NOT contain purchase/order-confirm triggers
    for removed in ("确认订单", "立即预定", "立即抢购", "立即购买"):
        assert not kh.DETAIL_CTA_RE.search(removed), f"DETAIL_CTA_RE must not match {removed}"

    # Unlabeled controls are fail-closed by default (allow_unlabeled=False) and ALWAYS blocked on checkout contexts
    assert kh.is_safe_control("") is False
    assert slc.is_safe_tile_label("") is False
    assert kh.is_safe_control("", allow_unlabeled=True) is True
    assert kh.is_safe_control("", allow_unlabeled=True, screen_context="确认订单 实付 ¥15.9 去支付") is False
    assert kh.is_safe_control("", allow_unlabeled=True, resource_id="com.app:id/tv_cart_rail_pay") is False

    # select_subpage_targets returns 0 targets on checkout/cashier screens
    checkout_ctrls = [
        {"label": "确认订单", "rid": "hdr", "bucket": "top_tab", "cx": 540, "cy": 140, "w": 200, "h": 60, "source": "uiautomator"},
        {"label": "", "rid": "icon_help", "bucket": "top_tab", "cx": 960, "cy": 140, "w": 80, "h": 80, "source": "uiautomator"},
        {"label": "微信支付", "rid": "wx", "bucket": "action", "cx": 540, "cy": 900, "w": 600, "h": 90, "source": "uiautomator"},
        {"label": "去支付 ¥15.9", "rid": "btn_pay", "bucket": "bottom_tab", "cx": 860, "cy": 2280, "w": 260, "h": 110, "source": "uiautomator"},
    ]
    assert kh.select_subpage_targets(checkout_ctrls, depth=1) == []


def test_fix1_checkout_circuit_breaker_and_recapture_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checkout_xml = (
        '<hierarchy><node package="com.demo.app" bounds="[0,0][1080,2400]">'
        '<node class="android.widget.TextView" text="确认订单" bounds="[420,100][660,170]"/>'
        '<node class="android.widget.TextView" text="实付 ¥15.9" bounds="[80,2180][420,2260]"/>'
        '<node class="android.widget.Button" text="去支付" clickable="true" bounds="[700,2180][1040,2300]"/>'
        "</node></hierarchy>"
    )
    cashier_xml = (
        '<hierarchy><node package="com.demo.app" bounds="[0,0][1080,2400]">'
        '<node class="android.widget.TextView" text="收银台" bounds="[440,100][640,170]"/>'
        "</node></hierarchy>"
    )
    assert slc.is_checkout_or_cashier_screen(checkout_xml) is True
    assert slc.is_checkout_or_cashier_screen(cashier_xml) is True
    assert slc.is_checkout_or_cashier_screen("", activity="com.demo.OrderConfirmActivity") is True

    # Real Luckin menu / SKU / mine screens must NOT false-trigger checkout circuit-breaker
    if LUCKIN_DEEP_CAPTURE.is_dir():
        for safe_xml_name in ("menu_main.xml", "sku_modal_1.xml", "mine_tab.xml", "store_selector.xml"):
            xml_txt = (LUCKIN_DEEP_CAPTURE / safe_xml_name).read_text(encoding="utf-8")
            assert slc.is_checkout_or_cashier_screen(xml_txt) is False, f"false positive on {safe_xml_name}"

    # Verify run_mobile_auto_recapture blocks unsafe target & sub-step AND presses Back with 0 child taps on checkout
    class FakeAdb:
        width = 1080
        height = 2400

        def __init__(self, serial=None) -> None:
            self.screen = "mine"
            self.taps: list[tuple[float, float]] = []
            self.keys: list[str] = []

        def launch_package(self, _pkg: str) -> None:
            self.screen = "mine"

        def get_status(self) -> dict[str, str]:
            return {"foreground_activity": "OrderConfirmActivity" if self.screen == "checkout" else "MainActivity"}

        def dump_xml(self) -> str:
            if self.screen == "checkout":
                return checkout_xml
            return (
                '<hierarchy><node package="com.demo.app" bounds="[0,0][1080,2400]">'
                '<node class="android.widget.TextView" text="查看账单" clickable="true" bounds="[40,600][300,720]"/>'
                '<node class="android.widget.LinearLayout" text="我的" clickable="true" bounds="[800,2200][1060,2360]"/>'
                "</node></hierarchy>"
            )

        def screenshot_png(self) -> bytes:
            return _png_bytes((20, 40, 80) if self.screen == "checkout" else (245, 245, 245))

        def tap_norm(self, nx: float, ny: float) -> dict[str, Any]:
            self.taps.append((nx, ny))
            if self.screen == "mine" and ny < 0.85:
                self.screen = "checkout"
            return {"ok": True}

        def swipe_norm(self, *args, **kwargs) -> dict[str, Any]:
            return {"ok": True}

        def key(self, k: str) -> dict[str, Any]:
            self.keys.append(k)
            if k == "back" and self.screen == "checkout":
                self.screen = "mine"
            return {"ok": True}

    created_adbs: list[FakeAdb] = []

    def _make_adb(serial=None):
        a = FakeAdb(serial=serial)
        created_adbs.append(a)
        return a

    class FakeOcr:
        def recognize_png(self, _b):
            return []

    monkeypatch.setattr(kh, "HeadlessAdbBridge", _make_adb)
    monkeypatch.setattr(kh, "MacVisionOCR", FakeOcr)
    monkeypatch.setattr(slc.time, "sleep", lambda *_: None)

    req_file = tmp_path / "reqs.json"
    req_file.write_text(
        json.dumps(
            {
                "requests": [
                    {"root_tab": "我的", "target_label": "去结算"},  # MUST be blocked before tap!
                    {"root_tab": "我的", "target_label": "查看账单", "path": ["去支付", "立即付款"]},  # lands on checkout -> 0 child taps + Back!
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    res = slc.run_mobile_auto_recapture(package="com.demo.app", out_dir=tmp_path, requests_path=req_file)
    assert any("去结算" in b for b in res["blocked_unsafe"])
    assert len(created_adbs) == 1
    adb = created_adbs[0]
    # Must have backed out immediately from checkout with ZERO child taps on `去支付`
    assert "back" in adb.keys
    # Only 2 taps: tab "我的" and "查看账单" — ZERO taps inside checkout screen!
    assert len(adb.taps) == 2


# ---------------------------------------------------------------------------
# Fix 2: Startup-Modal Tab Re-Discovery & React Native `clickable="false"` Discovery
# ---------------------------------------------------------------------------

def test_fix2_startup_modal_tab_rediscovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tabs_xml = (
        '<hierarchy><node package="com.lucky.app" bounds="[0,0][1080,2400]">'
        '<node class="android.widget.TextView" text="欢迎光临" bounds="[40,300][400,380]"/>'
        '<node class="android.widget.LinearLayout" clickable="true" bounds="[32,2174][235,2321]">'
        '<node class="android.widget.TextView" resource-id="com.lucky.app:id/tv_tab_text" text="首页" bounds="[107,2263][159,2300]"/>'
        "</node>"
        '<node class="android.widget.LinearLayout" clickable="true" bounds="[235,2174][438,2321]">'
        '<node class="android.widget.TextView" resource-id="com.lucky.app:id/tv_tab_text" text="菜单" bounds="[310,2263][362,2300]"/>'
        "</node>"
        '<node class="android.widget.LinearLayout" clickable="true" bounds="[438,2174][641,2321]">'
        '<node class="android.widget.TextView" resource-id="com.lucky.app:id/tv_tab_subscript" text="特惠" bounds="[544,2187][575,2208]"/>'
        '<node class="android.widget.TextView" resource-id="com.lucky.app:id/tv_tab_text" text="即享" bounds="[513,2263][565,2300]"/>'
        "</node>"
        '<node class="android.widget.LinearLayout" clickable="true" bounds="[641,2174][844,2321]">'
        '<node class="android.widget.TextView" resource-id="com.lucky.app:id/tv_tab_text" text="会员卡" bounds="[703,2263][781,2300]"/>'
        "</node>"
        '<node class="android.widget.LinearLayout" clickable="true" bounds="[844,2174][1047,2321]">'
        '<node class="android.widget.TextView" resource-id="com.lucky.app:id/tv_tab_text" text="我的" bounds="[919,2263][971,2300]"/>'
        "</node>"
        "</node></hierarchy>"
    )
    splash_xml = (
        '<hierarchy><node package="com.lucky.app" bounds="[0,0][1080,2400]">'
        '<node class="android.widget.TextView" text="luckin coffee" bounds="[300,900][780,1020]"/>'
        "</node></hierarchy>"
    )

    class SplashThenTabsADB:
        width = 1080
        height = 2400

        def __init__(self, serial=None) -> None:
            self.phase = "splash"
            self.gps_calls: list[tuple[float, float]] = []
            self.launch_order: list[str] = []
            self.tapped_x: list[int] = []

        def set_mock_location(self, lat: float, lon: float) -> dict[str, Any]:
            self.gps_calls.append((lat, lon))
            self.launch_order.append("mock_gps")
            return {"ok": True}

        def launch_package(self, _pkg: str) -> None:
            self.launch_order.append("launch")
            self.phase = "splash"

        def get_status(self) -> dict[str, str]:
            return {"foreground_activity": "com.lucky.MainActivity"}

        def dump_xml(self) -> str:
            return splash_xml if self.phase == "splash" else tabs_xml

        def screenshot_png(self) -> bytes:
            return _png_bytes((20, 40, 120) if self.phase == "splash" else (245, 246, 248))

        def tap_norm(self, nx: float, ny: float) -> dict[str, Any]:
            x = int(nx * self.width)
            self.tapped_x.append(x)
            # First fallback tap on 首页 clears the splash and reveals all 5 bottom tabs!
            self.phase = f"tab_{x}"
            return {"ok": True}

        def swipe_norm(self, *args, **kwargs) -> dict[str, Any]:
            return {"ok": True}

        def key(self, _k: str) -> dict[str, Any]:
            return {"ok": True}

    adbs: list[SplashThenTabsADB] = []

    def _mk(serial=None):
        a = SplashThenTabsADB(serial=serial)
        adbs.append(a)
        return a

    class FakeOcr:
        def recognize_png(self, _b):
            return []

    monkeypatch.setattr(kh, "HeadlessAdbBridge", _mk)
    monkeypatch.setattr(kh, "MacVisionOCR", FakeOcr)
    monkeypatch.setattr(slc.time, "sleep", lambda *_: None)

    slc.run_mobile_lite_sweep(
        package="com.lucky.app",
        out_dir=tmp_path,
        resume=False,
        mock_gps=(31.2354, 121.5059),
    )
    ckpt = json.loads((tmp_path / "checkpoint.json").read_text(encoding="utf-8"))
    # ALL 5 tabs must be dynamically re-discovered and swept (NOT stuck on hardcoded '首页')!
    assert set(ckpt["completed_tabs"]) == {"首页", "菜单", "即享", "会员卡", "我的"}
    # Mock GPS must have been injected BEFORE app launch!
    assert adbs[0].gps_calls == [(31.2354, 121.5059)]
    assert adbs[0].launch_order == ["mock_gps", "launch"]


@pytest.mark.skipif(not LUCKIN_DEEP_CAPTURE.is_dir(), reason="Luckin capture directory unavailable")
def test_fix2_rn_clickable_false_and_commerce_detectors_on_real_luckin_xml() -> None:
    sku_xml = (LUCKIN_DEEP_CAPTURE / "sku_modal_1.xml").read_text(encoding="utf-8")
    sku_ctrls = slc.extract_interactive_controls(sku_xml)
    rn_ctrls = [c for c in sku_ctrls if c.get("rn_accessible")]
    assert len(rn_ctrls) >= 12
    rn_descs = " | ".join(c.get("content_desc") or "" for c in rn_ctrls)
    assert "超大杯+¥3" in rn_descs
    assert "加单份浓缩+¥3" in rn_descs
    assert "不另外加糖" in rn_descs
    # Ensure no full-screen static wrapper leaked in
    assert all(not (c["w"] >= 1060 and c["h"] >= 1560) for c in sku_ctrls)

    store_xml = (LUCKIN_DEEP_CAPTURE / "store_selector.xml").read_text(encoding="utf-8")
    store_ctrls = slc.extract_interactive_controls(store_xml)
    store_descs = " | ".join(c.get("content_desc") or "" for c in store_ctrls)
    assert "上海金茂大厦3F店" in store_descs
    assert "金茂大厦B1F店" in store_descs

    menu_xml = (LUCKIN_DEEP_CAPTURE / "menu_main.xml").read_text(encoding="utf-8")
    menu_ctrls = slc.extract_interactive_controls(menu_xml)
    sidebar = slc.detect_category_sidebar(menu_ctrls)
    assert len(sidebar) >= 10
    assert "人气Top" in [c["label"] for c in sidebar]
    products = slc.detect_product_list_items(menu_ctrls)
    assert len(products) >= 4
    sku_trigs = slc.detect_safe_sku_modal_triggers(menu_ctrls)
    assert len(sku_trigs) >= 3


# ---------------------------------------------------------------------------
# Fix 3: Site-Agnostic Mobile Manifest, Root-Mounted Mobile Verifier & Map Mask
# ---------------------------------------------------------------------------

def test_fix3_site_agnostic_manifest_prefix_stripping_and_root_mounted_routes(tmp_path: Path) -> None:
    # 1. nav_graph.json with "tab:" and "tile:" edge prefixes -> strips prefixes & maps to root-mounted Mobile-Only routes!
    (tmp_path / "screenshots").mkdir()
    for name in ("n_home", "n_menu", "n_mine", "n_coupons", "n_orders"):
        Image.new("RGB", (108, 240), (245, 245, 248)).save(tmp_path / "screenshots" / f"{name}.png")
    nav = {
        "nodes": [
            {"id": "n_home", "screenshot": "screenshots/n_home.png", "root_tab": "首页"},
            {"id": "n_menu", "screenshot": "screenshots/n_menu.png", "root_tab": "菜单"},
            {"id": "n_mine", "screenshot": "screenshots/n_mine.png", "root_tab": "我的"},
            {"id": "n_coupons", "screenshot": "screenshots/n_coupons.png", "root_tab": "我的"},
            {"id": "n_orders", "screenshot": "screenshots/n_orders.png", "root_tab": "我的"},
        ],
        "edges": [
            {"from": "root", "to": "n_home", "label": "tab:首页"},
            {"from": "root", "to": "n_menu", "label": "tab:菜单"},
            {"from": "root", "to": "n_mine", "label": "tab:我的"},
            {"from": "n_mine", "to": "n_coupons", "label": "tile:优惠券"},
            {"from": "n_mine", "to": "n_orders", "label": "tile:我的订单"},
        ],
    }
    (tmp_path / "nav_graph.json").write_text(json.dumps(nav, ensure_ascii=False), encoding="utf-8")

    # Root-mounted Mobile-Only app (NO /m/* prefix!)
    root_routes = {"/", "/menu", "/mine", "/coupons", "/orders", "/stores", "/cart", "/vip", "/shop"}
    man = slc.build_apk_diff_manifest(tmp_path, available_routes=root_routes)
    matched = {r["stem"]: r["route"] for r in man["routes"]}
    assert matched == {
        "home": "/",
        "menu": "/menu",
        "mine": "/mine",
        "coupons": "/coupons",
        "orders": "/orders",
    }

    # 2. capture_index.json (e.g. Luckin deep_capture copied read-only into tmp_path) + route_map.json
    if LUCKIN_DEEP_CAPTURE.is_dir():
        cap_copy = tmp_path / "luckin_cap"
        shutil.copytree(LUCKIN_DEEP_CAPTURE, cap_copy)
        # Re-point capture_index.json paths to cap_copy
        idx_p = cap_copy / "capture_index.json"
        idx_data = json.loads(idx_p.read_text(encoding="utf-8"))
        for sc in idx_data["screens"]:
            sc["png"] = str(cap_copy / Path(sc["png"]).name)
            sc["xml"] = str(cap_copy / Path(sc["xml"]).name)
        idx_p.write_text(json.dumps(idx_data, ensure_ascii=False), encoding="utf-8")

        man_luckin = slc.build_apk_diff_manifest(cap_copy, available_routes=root_routes)
        luckin_map = {r["stem"]: r["route"] for r in man_luckin["routes"]}
        assert luckin_map["home"] == "/"
        assert luckin_map["menu"] == "/menu"
        assert luckin_map["stores"] == "/stores"
        assert luckin_map["mine"] == "/mine"
        assert luckin_map["coupons"] == "/coupons"
        assert luckin_map["orders"] == "/orders"
        assert luckin_map["cart"] == "/cart"
        assert luckin_map["vip"] == "/vip"
        assert luckin_map["shop"] == "/shop"


def test_fix3_mobile_verifier_root_mounted_discovery_and_map_mask(tmp_path: Path) -> None:
    from flask import Flask

    mob_app = Flask("mobile_only_demo")
    mob_app.add_url_rule("/", "home", lambda: "home")
    mob_app.add_url_rule("/menu", "menu", lambda: "menu")
    mob_app.add_url_rule("/mine", "mine", lambda: "mine")
    mob_app.add_url_rule("/api/cart", "api_cart", lambda: "{}")
    mob_app.add_url_rule("/_reset", "reset", lambda: "ok", methods=["POST"])

    routes, is_mob_only = mv._discover_candidate_mobile_routes(mob_app)
    assert is_mob_only is True
    assert routes == {"/", "/menu", "/mine"}

    hub_cands = mv._select_hub_probe_candidates(routes, {"routes": [{"route": "/menu"}, {"route": "/"}]})
    assert "/mine" in hub_cands and "/menu" in hub_cands and "/" in hub_cands

    # Dynamic map canvas detection + masking in preflight_apk_diff
    map_xml = tmp_path / "store_map.xml"
    map_xml.write_text(
        '<hierarchy><node package="com.demo.app" bounds="[0,0][1080,2400]">'
        '<node class="com.amap.api.maps.TextureMapView" resource-id="com.demo.app:id/map_view" bounds="[0,240][1080,1200]"/>'
        "</node></hierarchy>",
        encoding="utf-8",
    )
    regions = pad.detect_map_canvas_regions(map_xml, img_width=1080, img_height=2400, crop_top_px=108, crop_bottom_px=2340)
    assert len(regions) == 1
    x0, y0, x1, y1 = regions[0]
    assert x0 == 0.0 and x1 == 1.0 and 0.04 <= y0 <= 0.08 and 0.45 <= y1 <= 0.52

    # Masking mismatched map canvas turns low SSIM into ~1.0 SSIM!
    apk_im = Image.new("RGB", (200, 400), (248, 249, 251))
    cand_im = Image.new("RGB", (200, 400), (248, 249, 251))
    ImageDraw.Draw(apk_im).rectangle([0, 20, 200, 200], fill=(20, 20, 20))  # blank SwiftShader map
    ImageDraw.Draw(cand_im).rectangle([0, 20, 200, 200], fill=(140, 210, 160))  # stylized local map
    p_apk, p_cand = tmp_path / "a.png", tmp_path / "c.png"
    apk_im.save(p_apk)
    cand_im.save(p_cand)
    raw_vis = pad.compare_screenshots(p_apk, p_cand, annotated_out=None)
    m_apk = pad.apply_dynamic_mask_regions(p_apk, tmp_path / "a_m.png", regions)
    m_cand = pad.apply_dynamic_mask_regions(p_cand, tmp_path / "c_m.png", regions)
    masked_vis = pad.compare_screenshots(m_apk, m_cand, annotated_out=None)
    assert masked_vis["ssim"] > raw_vis["ssim"] + 0.15


# ---------------------------------------------------------------------------
# Fix 4: Mobile-Only Structured Catalog & Media Extractor on Real Luckin Captures
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not LUCKIN_DEEP_CAPTURE.is_dir(), reason="Luckin capture directory unavailable")
def test_fix4_mobile_catalog_extractor_on_real_luckin_captures(tmp_path: Path) -> None:
    before_orig = _dir_sha256_snapshot(LUCKIN_DEEP_CAPTURE)

    # Copy captures into tmp_path so input isolation is airtight
    cap_copy = tmp_path / "deep_capture"
    shutil.copytree(LUCKIN_DEEP_CAPTURE, cap_copy)
    idx_p = cap_copy / "capture_index.json"
    idx_data = json.loads(idx_p.read_text(encoding="utf-8"))
    for sc in idx_data["screens"]:
        sc["png"] = str(cap_copy / Path(sc["png"]).name)
        sc["xml"] = str(cap_copy / Path(sc["xml"]).name)
    idx_p.write_text(json.dumps(idx_data, ensure_ascii=False), encoding="utf-8")

    out_dir = tmp_path / "extracted_catalog"
    contract = mce.extract_mobile_catalog(cap_copy, out_dir, site_id="luckin", crop_assets=True)

    assert (out_dir / "mobile_contract.json").is_file()
    assert contract["zero_web_xhr"] is True
    summary = contract["summary"]
    assert summary["screens_parsed"] == 17
    assert summary["stores_count"] == 3
    assert summary["categories_count"] == 17
    assert summary["products_count"] >= 9
    assert summary["sku_matrices_count"] == 2
    assert summary["cropped_thumbnails_count"] >= 9

    # Verify stores structure
    store_by_name = {s["name"]: s for s in contract["stores"]}
    assert "上海金茂大厦3F店" in store_by_name
    st0 = store_by_name["上海金茂大厦3F店"]
    assert st0["distance"] == "282m"
    assert "金茂大厦" in st0["address"]
    assert st0["hours"] == "08:00-17:00"
    assert "100%冷链鲜奶" in st0["tags"]

    # Verify products + overlay badge flag + clean square cropped thumbnails on disk
    prod_by_name = {p["name"]: p for p in contract["products"]}
    coconut = prod_by_name["生椰拿铁（原创）"]
    assert coconut["promo_price"] == "9.9"
    assert coconut["original_price"] == "20"
    assert coconut["badge"] == "首杯价"
    assert coconut["has_overlay_badge"] is False
    assert coconut["cropped_asset"] and (out_dir / coconut["cropped_asset"]).is_file()
    with Image.open(out_dir / coconut["cropped_asset"]) as im:
        assert im.width == im.height == 254

    wuyang = prod_by_name["冬至五养拿铁"]
    assert wuyang["promo_price"] == "12.9"
    assert wuyang["original_price"] == "20"
    assert wuyang["has_overlay_badge"] is True

    # Verify multi-group SKU matrices + price deltas + pricing formula
    sku_c = contract["sku_matrices"]["生椰拿铁（原创）"]
    assert set(sku_c["groups"].keys()) == {"杯型", "温度", "咖啡豆", "咖啡浓度", "糖度"}
    assert any(opt["price_delta"] == 3.0 for opt in sku_c["groups"]["杯型"])
    assert any(opt["price_delta"] == 3.0 for opt in sku_c["groups"]["咖啡浓度"])
    assert "价格明细 生椰拿铁（原创）¥20+" in sku_c["pricing_formula"]

    price_chg = [o for o in contract["sku_observations"] if o["source_screen"] == "sku_modal_2_price_change"]
    assert len(price_chg) == 1 and price_chg[0]["selected_delta"] == 3.0

    # Original luckin_mobile_pilot/deep_capture/ MUST be 100% untouched!
    assert _dir_sha256_snapshot(LUCKIN_DEEP_CAPTURE) == before_orig


# ---------------------------------------------------------------------------
# Fix 5: `--surface-mode mobile-only` Support Across WA Main Pipeline
# ---------------------------------------------------------------------------

def test_fix5_surface_mode_mobile_only_cli_builder_verifier_and_preflights(tmp_path: Path) -> None:
    run_root = tmp_path / "run_luckin"
    ws = run_root / "workspace"
    site_dir = ws / "sites" / "luckin"
    mob_cap = ws / "evidence" / "deep_capture"
    (site_dir / "instance_seed").mkdir(parents=True)
    mob_cap.mkdir(parents=True)
    (run_root / "requirements.md").write_text("# Build Luckin Mobile-Only\n", encoding="utf-8")
    Image.new("RGB", (390, 844), (245, 246, 248)).save(mob_cap / "home_logged_in.png")
    Image.new("RGB", (390, 844), (245, 246, 248)).save(mob_cap / "menu_main.png")

    # 1. run_site_to_completion.sh in mobile-only mode accepts missing source_url & missing storage_state (exit 0, NOT 66!)
    proc_mob = subprocess.run(
        [
            "bash",
            str(PIPELINE_DIR / "run_site_to_completion.sh"),
            "--surface-mode", "mobile-only",
            "--mobile-capture-dir", str(mob_cap),
            "--dry-run-parse",
            "luckin",
            str(run_root),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_mob.returncode == 0, proc_mob.stderr
    parsed_sh = json.loads(proc_mob.stdout)
    assert parsed_sh["surface_mode"] == "mobile-only"
    assert parsed_sh["site_id"] == "luckin"
    assert parsed_sh["mobile_capture_dir"] == str(mob_cap.resolve())

    # Default web mode STILL enforces storage_state (exits 66 when missing)
    proc_web = subprocess.run(
        [
            "bash",
            str(PIPELINE_DIR / "run_site_to_completion.sh"),
            "luckin",
            "https://example.com",
            str(run_root),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_web.returncode == 66

    # 2. run_coupled_builder.mjs: mobile-only --print-prompt + collectReferenceImages
    builder_js_check = subprocess.run(
        [
            "node",
            str(PIPELINE_DIR / "run_coupled_builder.mjs"),
            "--workspace", str(ws),
            "--output", str(run_root / "b_out"),
            "--requirements", str(run_root / "requirements.md"),
            "--site-id", "luckin",
            "--surface-mode", "mobile-only",
            "--mobile-capture-dir", str(mob_cap),
            "--print-prompt",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert builder_js_check.returncode == 0, builder_js_check.stderr
    assert "390x844" in builder_js_check.stdout
    assert "MOBILE-ONLY" in builder_js_check.stdout

    ref_img_check = subprocess.run(
        [
            "node",
            "-e",
            (
                f"import {{ collectReferenceImages }} from {json.dumps(str(PIPELINE_DIR / 'run_coupled_builder.mjs'))};"
                f"const imgs = collectReferenceImages({json.dumps(str(ws))}, {json.dumps(str(run_root))}, false, 6, {{ mobileCaptureDir: {json.dumps(str(mob_cap))} }});"
                "console.log(JSON.stringify(imgs));"
            ),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    ref_imgs = json.loads(ref_img_check.stdout)
    assert any(p.endswith("home_logged_in.png") for p in ref_imgs)
    assert any(p.endswith("menu_main.png") for p in ref_imgs)

    # 3. run_independent_verifier.mjs: mobile-only --print-prompt works without --source-url / --storage-state
    (run_root / "b_out").mkdir(exist_ok=True)
    verifier_prompt = subprocess.run(
        [
            "node",
            str(PIPELINE_DIR / "run_independent_verifier.mjs"),
            "--workspace", str(ws),
            "--output", str(run_root / "v_out"),
            "--builder-output", str(run_root / "b_out"),
            "--site-id", "luckin",
            "--surface-mode", "mobile-only",
            "--mobile-capture-dir", str(mob_cap),
            "--print-prompt",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert verifier_prompt.returncode == 0, verifier_prompt.stderr
    assert "390x844" in verifier_prompt.stdout
    assert "BLOCKING P0" in verifier_prompt.stdout

    # 4. Minimal root-mounted Mobile-Only Flask app passes preflight_reset --surface-mode mobile-only
    #    AND preflight_browser --mobile-only at 390x844 (without desktop 1440x1000 checks!)
    seed_db = site_dir / "instance_seed" / "seed.db"
    con = sqlite3.connect(seed_db)
    con.execute("CREATE TABLE drinks (id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("INSERT INTO drinks (name) VALUES ('生椰拿铁')")
    con.commit()
    con.close()
    (site_dir / "app.py").write_text(
        """from pathlib import Path
import shutil, sqlite3
from flask import Flask, jsonify

app = Flask(__name__)
ROOT = Path(__file__).resolve().parent
SEED = ROOT / "instance_seed" / "seed.db"
RUNTIME = ROOT / "instance" / "app.db"

def _ensure_db():
    RUNTIME.parent.mkdir(parents=True, exist_ok=True)
    if not RUNTIME.exists():
        shutil.copyfile(SEED, RUNTIME)

@app.route("/_reset", methods=["POST", "GET"])
def reset():
    RUNTIME.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SEED, RUNTIME)
    return jsonify({"ok": True})

@app.route("/")
def home():
    _ensure_db()
    con = sqlite3.connect(RUNTIME)
    rows = [r[0] for r in con.execute("SELECT name FROM drinks").fetchall()]
    con.close()
    return (
        "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<style>body{margin:0;max-width:390px;font-family:sans-serif}</style></head>"
        f"<body><main><h1>Coffee</h1><p>{', '.join(rows)}</p><a href='/menu'>菜单</a></main></body></html>"
    )

@app.route("/menu")
def menu():
    return "<!doctype html><html><body style='margin:0;max-width:390px'><h2>菜单</h2><a href='/'>首页</a></body></html>"
""",
        encoding="utf-8",
    )

    reset_out = run_root / "preflight-reset.json"
    rc_reset = pr.main([str(site_dir), str(reset_out), "--surface-mode", "mobile-only", "--mobile-capture-dir", str(mob_cap)])
    assert rc_reset == 0
    reset_data = json.loads(reset_out.read_text(encoding="utf-8"))
    assert reset_data["status"] == "passed"
    assert reset_data["surface_mode"] == "mobile-only"

    browser_out = run_root / "preflight-browser.json"
    rc_browser = pb.main([str(site_dir), str(browser_out), "--mobile-only", "--no-mutation-probe", "--no-cta-probe"])
    assert rc_browser == 0
    browser_data = json.loads(browser_out.read_text(encoding="utf-8"))
    assert browser_data["status"] == "passed"
    assert browser_data["surface_mode"] == "mobile-only"
    assert browser_data["mobile_only"] is True
    assert browser_data["viewport"] == {"width": 390, "height": 844}
    assert all(c["width"] == 360 for c in browser_data["responsive_checks"])


# ---------------------------------------------------------------------------
# Fix 6: Mobile PII Auto-Sanitizer (XML + JSON + PNG Bounding-Box Redaction) + Mock GPS
# ---------------------------------------------------------------------------

def test_fix6_mobile_pii_xml_json_and_png_bbox_redaction(tmp_path: Path) -> None:
    cap_dir = tmp_path / "mobile_pii_cap"
    cap_dir.mkdir()

    # Create a distinct dark-red PNG so we can verify exact RGB pixel redaction inside PII bounds
    png_path = cap_dir / "profile.png"
    img = Image.new("RGB", (1080, 2400), (180, 20, 20))
    img.save(png_path, format="PNG")

    xml_path = cap_dir / "profile.xml"
    xml_path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<hierarchy rotation="0"><node package="com.demo.app" bounds="[0,0][1080,2400]">'
        '<node class="android.widget.TextView" text="lucky_992817" bounds="[200,200][520,260]"/>'
        '<node class="android.widget.TextView" text="13912345678" bounds="[200,300][560,360]"/>'
        '<node class="android.widget.TextView" text="138****9988" bounds="[200,400][560,460]"/>'
        '<node class="android.widget.TextView" text="alice.real@corp.cn" bounds="[200,500][640,560]"/>'
        '<node class="android.widget.TextView" text="订单号 202612229988776655" bounds="[200,600][760,660]"/>'
        '<node class="android.widget.TextView" text="余额 ¥388.50" bounds="[200,700][540,760]"/>'
        '<node class="android.widget.TextView" text="SecretOfficeHQ" bounds="[200,800][540,860]"/>'
        '<node class="android.widget.LinearLayout" bounds="[50,900][300,1040]">'
        '  <node class="android.widget.TextView" text="7" bounds="[100,910][160,960]"/>'
        '  <node class="android.widget.TextView" text="张" bounds="[165,920][200,960]"/>'
        '  <node class="android.widget.TextView" text="优惠券" bounds="[90,970][210,1020]"/>'
        "</node>"
        '<node class="android.widget.TextView" text="经典拿铁" bounds="[200,1200][500,1260]"/>'
        "</node></hierarchy>",
        encoding="utf-8",
    )
    json_path = cap_dir / "meta.json"
    json_path.write_text(
        json.dumps(
            {
                "nickname": "user_real99",
                "phone": "13912345678",
                "masked": "138****9988",
                "email": "alice.real@corp.cn",
                "order_id": "202612229988776655",
                "note": "手机用户8821 at SecretOfficeHQ",
                "png": str(png_path),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rep = sanitize_mobile_capture_dir(
        cap_dir,
        redact_images=True,
        extra_terms=["SecretOfficeHQ"],
        synthetic_user="Demo User",
    )
    assert rep["status"] == "sanitized"
    assert rep["xml_files_redacted"] == 1
    assert rep["json_files_redacted"] == 1
    assert rep["png_files_redacted"] == 1
    assert rep["total_image_boxes_redacted"] >= 8

    # Verify XML & JSON are completely scrubbed while preserving safe menu copy
    redacted_xml = xml_path.read_text(encoding="utf-8")
    for leaked in ("lucky_992817", "13912345678", "138****9988", "alice.real@corp.cn", "202612229988776655", "388.50", "SecretOfficeHQ"):
        assert leaked not in redacted_xml, f"PII leaked in XML: {leaked}"
    assert "Demo User" in redacted_xml
    assert "经典拿铁" in redacted_xml
    assert 'text="0"' in redacted_xml  # sibling coupon count '7' scrubbed to '0'

    redacted_json = json_path.read_text(encoding="utf-8")
    for leaked in ("user_real99", "13912345678", "138****9988", "alice.real@corp.cn", "202612229988776655", "手机用户8821", "SecretOfficeHQ"):
        assert leaked not in redacted_json, f"PII leaked in JSON: {leaked}"

    # Verify pixel-level PNG redaction inside exact XML PII bounding boxes & untouched outside
    with Image.open(png_path).convert("RGB") as out_im:
        # Center of lucky_992817 box [200,200][520,260] -> neutral redaction fill (238, 240, 244)
        assert out_im.getpixel((360, 230)) == (238, 240, 244)
        # Center of 13912345678 box [200,300][560,360] -> redacted
        assert out_im.getpixel((380, 330)) == (238, 240, 244)
        # Center of sibling coupon balance '7' box [100,910][160,960] -> redacted
        assert out_im.getpixel((130, 935)) == (238, 240, 244)
        # Safe non-PII area (经典拿铁 [200,1200][500,1260]) -> original color untouched!
        assert out_im.getpixel((350, 1230)) == (180, 20, 20)

    # Also test on a copy of real Luckin mine_tab.xml + mine_tab.png (zero mutation of original!)
    if LUCKIN_DEEP_CAPTURE.is_dir():
        before_orig = _dir_sha256_snapshot(LUCKIN_DEEP_CAPTURE)
        luckin_tmp = tmp_path / "luckin_mine_pii"
        luckin_tmp.mkdir()
        shutil.copy2(LUCKIN_DEEP_CAPTURE / "mine_tab.xml", luckin_tmp / "mine_tab.xml")
        shutil.copy2(LUCKIN_DEEP_CAPTURE / "mine_tab.png", luckin_tmp / "mine_tab.png")
        r_luckin = sanitize_mobile_capture_dir(luckin_tmp, redact_images=True, synthetic_user="Demo User")
        assert r_luckin["xml_files_redacted"] == 1
        assert r_luckin["png_files_redacted"] == 1
        assert "vawy951740" not in (luckin_tmp / "mine_tab.xml").read_text(encoding="utf-8")
        with Image.open(luckin_tmp / "mine_tab.png").convert("RGB") as lim:
            # Original nickname box [260,283][517,339] painted cleanly!
            assert lim.getpixel((380, 310)) == (238, 240, 244)
        assert _dir_sha256_snapshot(LUCKIN_DEEP_CAPTURE) == before_orig


def test_fix6_mock_gps_offline_adb_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(kh.subprocess, "run", fake_run)
    adb = kh.HeadlessAdbBridge(serial="emulator-5554")
    res = adb.set_mock_location(31.2354, 121.5059)
    assert res["ok"] is True
    # Emulator `geo fix` takes <lon> <lat> order!
    assert any(c[-4:] == ["emu", "geo", "fix", "121.505900"] or ("geo" in c and "121.505900" in c and "31.235400" in c) for c in calls)
    assert any("set-test-provider-location" in c and "31.235400,121.505900" in c for c in calls)
    assert slc.parse_mock_gps("31.2354,121.5059") == (31.2354, 121.5059)
