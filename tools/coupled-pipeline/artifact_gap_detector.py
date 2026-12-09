#!/usr/bin/env python3
"""Cross-Surface Artifact Gap Detector & Targeted Recapture Orchestrator.

Implements the unified Web-First + Multi-Surface Screenshot Grounding Pipeline rule:
1. Web is crawled to natural convergence -> replicated 1:1 -> its captured real media/data
   artifacts (hotel photos, scenic photos, videos, avatars, brand SVGs) form the shared
   cross-surface asset pool.
2. Mobile & Desktop extensions reuse Web's real media/data artifacts, while every surface-specific
   or L2 screen MUST be grounded in an actual captured screenshot (zero blind UI invention).
3. Given the current project artifacts (Web evidence dir, Mobile PNG+XML capture dirs, generated
   frontend source dir, and optional `preflight-browser.json`), this tool automatically:
   - Inventories reusable real Web media assets (`shared_web_media_assets`);
   - Parses captured Mobile uiautomator XMLs & Web snapshots to find unclicked L1->L2 entries
     that lack a target screenshot;
   - Audits generated frontend subpages against `source_evidence_map.json` to catch ungrounded
     hand-synthesized pages (`ungrounded_frontend_subpages`);
   - Emits `gap_report.json`, `web_recapture_requests.json` (for `web_prescan.py recapture`),
     and `mobile_recapture_requests.json` (for `recapture-mobile` / DSW `targeted_recapture.py`);
   - Drives incremental Web & ADB Mobile supplemental capture without restarting from scratch.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_DIR = _REPO_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")
PUA_RE = re.compile(r"[\ue000-\uf8ff\U000f0000-\U0010ffff]+")

# Pure numeric counters, marketing sub-captions, or decorative badges inside composite tiles
BADGE_OR_SUBTITLE_RE = re.compile(
    r"^(?:"
    r"\d[\d,.\+万家倍%张分元起]*|"
    r"价值[¥￥]\s*\d[\d,.]*|"
    r"[¥￥]\s*\d[\d,.]*起?|"
    r"最高(?:可借|额度)|持续更新|查额度|专属兑换|免费升房|积分加速|"
    r"用脚步丈量世界|帮长辈解锁福利|诚邀共创双赢|精选话题.*|立即参与|"
    r"登录/注册|手机查单|立即登录|"
    r"粉丝|关注|获赞|赞过|已签到|签到|更多|返回|关闭|取消|确定"
    r")$",
    re.IGNORECASE,
)

HARD_SAFETY_LOCK_RE = re.compile(
    r"(?:确认支付|立即支付|立即付款|免密支付|开通免密|退出登录|切换账号|注销账号|删除账号|永久删除|"
    r"confirm\s*pay|delete\s*account|sign\s*out|log\s*out)",
    re.IGNORECASE,
)

# Canonical feature taxonomy mapping visible L1 trigger labels -> canonical feature_key,
# surface_scope ("web_and_mobile" vs "mobile_exclusive"), and optional relative Web/H5 path hints
# per known domain (used only when matching host family; generic Web crawler also discovers dynamically).
FEATURE_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "feature_key": "user_home",
        "aliases": ("主页", "个人主页"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myinfo/home", "https://m.ctrip.com/webapp/myctrip/"),
    },
    {
        "feature_key": "vip_center",
        "aliases": ("会员中心", "携程积多分", "积分", "YOYO会员系列", "房型升级", "积分加速"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://m.ctrip.com/webapp/vipcenter/", "https://sinfo.ctrip.com/MyInfo/AccountCenter/UserInfoUpdate.aspx"),
    },
    {
        "feature_key": "favorites",
        "aliases": ("收藏", "我的收藏", "收藏夹"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/favorite/myfav",),
    },
    {
        "feature_key": "history",
        "aliases": ("浏览历史", "浏览足迹", "最近浏览"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://m.ctrip.com/webapp/myctrip/",),
    },
    {
        "feature_key": "coupons",
        "aliases": ("优惠券", "可用优惠券", "领券中心"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myinfo/coupon",),
    },
    {
        "feature_key": "passengers",
        "aliases": ("常用信息", "常用出行人", "常用旅客"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myinfo/passenger",),
    },
    {
        "feature_key": "vouchers",
        "aliases": ("报销凭证", "电子发票", "发票中心"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myinfo/invoice",),
    },
    {
        "feature_key": "gift_cards",
        "aliases": ("礼品卡", "任我行", "礼品卡商城"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://lipin.ctrip.com/",),
    },
    {
        "feature_key": "checklist",
        "aliases": ("出行清单", "出行检查清单"),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "cart",
        "aliases": ("购物车", "旅行购物车"),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "wallet",
        "aliases": ("我的钱包", "现金 · 返现 · 礼品卡"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myinfo/wallet",),
    },
    {
        "feature_key": "wallet_biz_loan",
        "aliases": ("生意人贷",),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "wallet_naquhua",
        "aliases": ("拿去花",),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "wallet_credit_loan",
        "aliases": ("信用贷",),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "wallet_bank_promo",
        "aliases": ("银行优惠",),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "footprints",
        "aliases": ("旅行足迹",),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "elder_card",
        "aliases": ("老友亲情卡",),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "corp_travel",
        "aliases": ("加盟合作", "商旅合作", "携程商旅"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://ct.ctrip.com/",),
    },
    {
        "feature_key": "reviews",
        "aliases": ("待点评", "我的点评"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myorder/all",),
    },
    {
        "feature_key": "orders_unpaid",
        "aliases": ("待付款",),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myorder/all",),
    },
    {
        "feature_key": "orders_upcoming",
        "aliases": ("待出行",),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myorder/all",),
    },
    {
        "feature_key": "orders_refund",
        "aliases": ("退款/售后",),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myorder/all",),
    },
    {
        "feature_key": "orders_all",
        "aliases": ("全部订单",),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://my.ctrip.com/myorder/all",),
    },
    {
        "feature_key": "scan_verify",
        "aliases": ("扫一扫",),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "support",
        "aliases": ("客服", "在线客服", "我的客服"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://kefu.ctrip.com/", "https://help.ctrip.com/"),
    },
    {
        "feature_key": "settings",
        "aliases": ("设置", "偏好设置"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": ("https://sinfo.ctrip.com/MyInfo/AccountCenter/UserInfoUpdate.aspx",),
    },
    {
        "feature_key": "ai_planner",
        "aliases": ("AI行程助手", "AI行程规划", "携程问道"),
        "surface_scope": "web_and_mobile",
        "ctrip_web_urls": (),
    },
    {
        "feature_key": "creator_tasks",
        "aliases": ("有奖任务", "新手福利", "创作中心"),
        "surface_scope": "mobile_exclusive",
        "ctrip_web_urls": (),
    },
)

BOTTOM_TAB_LABELS: frozenset[str] = frozenset({"首页", "消息", "社区", "行程", "我的"})


def _parse_bounds(raw: str) -> tuple[int, int, int, int] | None:
    m = BOUNDS_RE.match(raw or "")
    if not m:
        return None
    x0, y0, x1, y1 = map(int, m.groups())
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def _clean_label(raw: str) -> str:
    txt = PUA_RE.sub("", raw or "").strip()
    txt = re.sub(r"\s+", " ", txt)
    txt = re.sub(r"[›>»→]+$", "", txt).strip()
    return txt


def _classify_label(label: str) -> dict[str, Any] | None:
    clean = _clean_label(label)
    if not clean:
        return None
    for spec in FEATURE_CATALOG:
        for alias in spec["aliases"]:
            if clean == alias or clean.startswith(alias + " "):
                return spec
    return None


def _infer_entry_tab_from_xml_name(xml_path: Path, root: ET.Element) -> str:
    stem = xml_path.stem.lower()
    if re.search(r"(?:^|[_-])(?:my|me|profile)(?:$|[_-])|after_login", stem):
        return "我的"
    if re.search(r"(?:^|[_-])(?:messages?|msg)(?:$|[_-])", stem):
        return "消息"
    if re.search(r"(?:^|[_-])community(?:$|[_-])", stem):
        return "社区"
    if re.search(r"(?:^|[_-])(?:trips?|orders?)(?:$|[_-])", stem):
        return "行程"
    # Fallback: check selected bottom tab in XML
    for el in root.iter("node"):
        if el.attrib.get("selected") == "true":
            desc = _clean_label(el.attrib.get("content-desc") or el.attrib.get("text") or "")
            if desc in BOTTOM_TAB_LABELS:
                return desc
    return "首页"


def extract_clickable_entries_from_xml(xml_path: Path) -> list[dict[str, Any]]:
    """Extract distinct actionable business entries (both native clickable & CRN navigation tiles) from Android XML."""
    try:
        root = ET.parse(xml_path).getroot()
    except Exception:
        return []

    entry_tab = _infer_entry_tab_from_xml_name(xml_path, root)
    entries: list[dict[str, Any]] = []
    seen_labels: set[str] = set()

    def _collect_texts(node: ET.Element) -> list[str]:
        out: list[str] = []
        t = _clean_label(node.attrib.get("text") or "")
        if t:
            out.append(t)
        for child in node:
            out.extend(_collect_texts(child))
        return out

    def _has_actionable_child(node: ET.Element) -> bool:
        for child in node:
            is_act = child.attrib.get("clickable") == "true" or "navigation_show" in (
                child.attrib.get("resource-id") or ""
            )
            if is_act and _collect_texts(child):
                return True
            if _has_actionable_child(child):
                return True
        return False

    for el in root.iter("node"):
        if el.attrib.get("package") == "com.android.systemui":
            continue
        rid = el.attrib.get("resource-id") or ""
        is_clickable = el.attrib.get("clickable") == "true" or "navigation_show" in rid
        if not is_clickable:
            continue
        b = _parse_bounds(el.attrib.get("bounds") or "")
        if not b:
            continue
        x0, y0, x1, y1 = b
        w, h = x1 - x0, y1 - y0
        # Skip huge full-screen wrapper layouts that merely wrap smaller clickable tiles
        if (w > 900 and h > 320) or _has_actionable_child(el):
            continue
        # Skip bottom tab bar itself (y0 >= 2180 on 1080x2400)
        if y0 >= 2180:
            continue

        texts = _collect_texts(el)
        desc = _clean_label(el.attrib.get("content-desc") or "")
        if desc and desc not in texts and not desc.startswith("o_uc_"):
            texts.insert(0, desc)

        meaningful = [t for t in texts if t and not BADGE_OR_SUBTITLE_RE.match(t) and len(t) <= 18]
        if not meaningful:
            continue
        primary = meaningful[0]
        if primary in BOTTOM_TAB_LABELS or primary in {"尊敬的会员"}:
            continue
        if HARD_SAFETY_LOCK_RE.search(primary):
            continue
        if primary in seen_labels:
            continue
        seen_labels.add(primary)

        spec = _classify_label(primary)
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        entries.append(
            {
                "label": primary,
                "all_texts": texts[:4],
                "feature_key": spec["feature_key"] if spec else f"custom_{re.sub(r'\\W+', '_', primary).strip('_')}",
                "surface_scope": spec["surface_scope"] if spec else "mobile_exclusive",
                "ctrip_web_urls": list(spec["ctrip_web_urls"]) if spec else [],
                "entry_tab": entry_tab,
                "bounds": [x0, y0, x1, y1],
                "center": [cx, cy],
                "source_xml": str(xml_path),
            }
        )
    return entries


def inventory_web_assets_and_routes(web_dirs: list[Path]) -> dict[str, Any]:
    """Inventory captured Web routes, auth-gated recapture hints, and real media assets for cross-surface reuse."""
    captured_routes: set[str] = set()
    captured_urls: set[str] = set()
    auth_gated_urls: list[str] = []
    uncaptured_nav_urls: list[str] = []
    media_by_category: dict[str, list[str]] = {
        "hotels": [],
        "attractions": [],
        "guides": [],
        "vacations": [],
        "official": [],
        "videos": [],
        "other": [],
    }
    total_media = 0
    media_exts = {".jpg", ".jpeg", ".png", ".webp", ".svg", ".mp4", ".webm"}

    for wdir in web_dirs:
        if not wdir.exists():
            continue
        # 1. Check coverage_report.json / graph.json if present
        for cov_candidate in (wdir / "coverage_report.json", wdir / "web_graph" / "coverage_report.json"):
            if cov_candidate.is_file():
                try:
                    cov = json.loads(cov_candidate.read_text(encoding="utf-8"))
                    for ag in cov.get("auth_gated_routes") or []:
                        u = str(ag.get("requested_url") or "").strip()
                        if u and u not in auth_gated_urls:
                            auth_gated_urls.append(u)
                    for un in cov.get("uncaptured_nav_families") or []:
                        u = str(un.get("url") or "").strip()
                        if u and u not in uncaptured_nav_urls:
                            uncaptured_nav_urls.append(u)
                except Exception:
                    pass

        for graph_candidate in (wdir / "graph.json", wdir / "web_graph" / "graph.json"):
            if graph_candidate.is_file():
                try:
                    g = json.loads(graph_candidate.read_text(encoding="utf-8"))
                    for t in g.get("templates") or []:
                        act = str(t.get("activity") or "").strip()
                        if act:
                            captured_routes.add(act)
                        su = str(t.get("source_url") or "").strip()
                        if su:
                            captured_urls.add(su)
                except Exception:
                    pass

        # 2. Check WebAnything authorized-browser-export/routes/*.json
        for rjson in sorted(wdir.glob("**/authorized-browser-export/routes/*.json"))[:300]:
            try:
                rdata = json.loads(rjson.read_text(encoding="utf-8"))
                loc = str(rdata.get("canonical_local_route") or "").strip()
                if loc:
                    captured_routes.add(loc)
                su = str(rdata.get("source_url") or "").strip()
                if su:
                    captured_urls.add(su)
            except Exception:
                pass

        # 3. Inventory real captured media assets (assets/**)
        for asset_dir_name in ("assets", "shared_assets", "public/ctrip"):
            adir = wdir / asset_dir_name
            if not adir.is_dir():
                continue
            for fp in sorted(adir.rglob("*")):
                if not fp.is_file() or fp.suffix.lower() not in media_exts:
                    continue
                total_media += 1
                rel = fp.relative_to(wdir).as_posix()
                parts_lower = rel.lower()
                if fp.suffix.lower() in {".mp4", ".webm"} or "video" in parts_lower:
                    cat = "videos"
                elif "hotel" in parts_lower:
                    cat = "hotels"
                elif "attraction" in parts_lower or "scenic" in parts_lower or "ticket" in parts_lower:
                    cat = "attractions"
                elif "guide" in parts_lower or "comm" in parts_lower:
                    cat = "guides"
                elif "vacation" in parts_lower:
                    cat = "vacations"
                elif "official" in parts_lower or "logo" in parts_lower or "icon" in parts_lower:
                    cat = "official"
                else:
                    cat = "other"
                if len(media_by_category[cat]) < 12:
                    media_by_category[cat].append(str(fp))

    return {
        "captured_routes_count": len(captured_routes),
        "captured_routes_sample": sorted(captured_routes)[:50],
        "captured_urls_count": len(captured_urls),
        "captured_urls": sorted(captured_urls),
        "auth_gated_urls": auth_gated_urls,
        "uncaptured_nav_urls": uncaptured_nav_urls,
        "shared_web_media_total": total_media,
        "shared_web_media_samples": media_by_category,
    }


def inventory_captured_mobile_screens(mobile_dirs: list[Path]) -> dict[str, Any]:
    """Scan existing mobile capture dirs (PNG + XML + captured_manifest.json + graph.json) to know what is already captured."""
    captured_features: dict[str, str] = {}
    png_files: list[str] = []
    xml_files: list[Path] = []

    stem_to_feature_hints: tuple[tuple[str, str], ...] = (
        ("user_home", "user_home"),
        ("vip_center", "vip_center"),
        ("favorites", "favorites"),
        ("history", "history"),
        ("coupons", "coupons"),
        ("passengers", "passengers"),
        ("vouchers", "vouchers"),
        ("gift_cards", "gift_cards"),
        ("checklist", "checklist"),
        ("cart", "cart"),
        ("wallet_biz_loan", "wallet_biz_loan"),
        ("wallet_naquhua", "wallet_naquhua"),
        ("wallet_credit_loan", "wallet_credit_loan"),
        ("wallet_bank_promo", "wallet_bank_promo"),
        ("wallet", "wallet"),
        ("footprints", "footprints"),
        ("elder_card", "elder_card"),
        ("corp_travel", "corp_travel"),
        ("reviews", "reviews"),
        ("orders_unpaid", "orders_unpaid"),
        ("orders_upcoming", "orders_upcoming"),
        ("orders_refund", "orders_refund"),
        ("orders_all", "orders_all"),
        ("scan_verify", "scan_verify"),
        ("support", "support"),
        ("settings", "settings"),
        ("ai_planner", "ai_planner"),
        ("creator_tasks", "creator_tasks"),
    )

    for mdir in mobile_dirs:
        if not mdir.exists():
            continue
        manifest_p = mdir / "captured_manifest.json"
        if manifest_p.is_file():
            try:
                mdata = json.loads(manifest_p.read_text(encoding="utf-8"))
                for item in mdata.get("captures") or []:
                    fk = str(item.get("feature_key") or "").strip()
                    sp = str(item.get("screenshot") or "").strip()
                    if fk and sp and Path(sp).is_file():
                        captured_features[fk] = sp
            except Exception:
                pass

        gpath = mdir / "graph.json"
        if gpath.is_file():
            try:
                g = json.loads(gpath.read_text(encoding="utf-8"))
                tmap = {str(t.get("template_id") or ""): t for t in (g.get("templates") or [])}
                for e in g.get("edges") or []:
                    lbl = _clean_label(str(e.get("element_label") or ""))
                    dst = tmap.get(str(e.get("to_template_id") or ""))
                    if lbl and dst and dst.get("sample_screenshot"):
                        shot_p = mdir / str(dst["sample_screenshot"])
                        spec = _classify_label(lbl)
                        if spec and shot_p.is_file():
                            captured_features[spec["feature_key"]] = str(shot_p)
            except Exception:
                pass

        for png in sorted(mdir.rglob("*.png")):
            if "verifier_diff" in png.parts or ".apk_viewport_cache" in png.parts:
                continue
            png_files.append(str(png))
            stem_low = png.stem.lower()
            for needle, fk in stem_to_feature_hints:
                if f"l2_{needle}" in stem_low or stem_low == needle:
                    captured_features.setdefault(fk, str(png))

        for xp in sorted(mdir.rglob("*.xml")):
            xml_files.append(xp)

    return {
        "png_count": len(png_files),
        "png_files": png_files,
        "xml_files": xml_files,
        "captured_l2_features": captured_features,
    }


def inspect_frontend_subpage_grounding(
    frontend_dirs: list[Path],
    captured_l2_features: dict[str, str],
) -> dict[str, Any]:
    """Detect declared frontend subpages (e.g. L2_SUBPAGE_TITLES in *Subpages.tsx) lacking a real source screenshot."""
    declared_subpages: dict[str, str] = {}
    evidence_map: dict[str, str] = {}

    title_entry_re = re.compile(r"^\s*([a-z][a-z0-9_]*)\s*:\s*[\"']([^\"']+)[\"']\s*,?\s*$")

    for fdir in frontend_dirs:
        if not fdir.exists():
            continue
        emap_path = fdir / "source_evidence_map.json"
        if emap_path.is_file():
            try:
                raw_map = json.loads(emap_path.read_text(encoding="utf-8"))
                for k, v in (raw_map.get("subpages") or raw_map).items():
                    shot = v.get("source_screenshot") if isinstance(v, dict) else v
                    if isinstance(shot, str) and shot and Path(shot).is_file():
                        evidence_map[str(k)] = shot
            except Exception:
                pass

        for tsx in sorted(fdir.glob("*Subpages.tsx")):
            text = tsx.read_text(encoding="utf-8", errors="ignore")
            in_block = False
            for line in text.splitlines():
                if "L2_SUBPAGE_TITLES" in line and "=" in line:
                    in_block = True
                    continue
                if in_block:
                    if line.strip().startswith("};"):
                        in_block = False
                        continue
                    m = title_entry_re.match(line)
                    if m:
                        declared_subpages[m.group(1)] = m.group(2)

    grounded: list[dict[str, str]] = []
    ungrounded: list[dict[str, str]] = []
    for sub_key, title in sorted(declared_subpages.items()):
        shot = evidence_map.get(sub_key) or captured_l2_features.get(sub_key)
        if shot:
            grounded.append({"subpage": sub_key, "title": title, "source_screenshot": shot})
        else:
            ungrounded.append(
                {
                    "subpage": sub_key,
                    "title": title,
                    "reason": "missing_real_source_screenshot",
                }
            )

    return {
        "declared_subpages_count": len(declared_subpages),
        "grounded_subpages_count": len(grounded),
        "ungrounded_subpages_count": len(ungrounded),
        "grounded_subpages": grounded,
        "ungrounded_subpages": ungrounded,
    }


def scan_artifact_gaps(
    *,
    app_id: str,
    seed_url: str,
    web_dirs: list[Path],
    mobile_dirs: list[Path],
    frontend_dirs: list[Path],
    preflight_report_path: Path | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Run unified cross-surface artifact gap discovery and emit Web + Mobile targeted recapture queues."""
    now_iso = datetime.now(timezone.utc).isoformat()
    is_ctrip = "ctrip" in app_id.lower() or "ctrip.com" in seed_url.lower()

    web_inv = inventory_web_assets_and_routes(web_dirs)
    mob_inv = inventory_captured_mobile_screens(mobile_dirs)
    captured_l2 = dict(mob_inv["captured_l2_features"])
    fe_audit = inspect_frontend_subpage_grounding(frontend_dirs, captured_l2)

    # 1. Extract clickable business entries across captured Mobile XMLs (prioritizing logged-in hub XMLs over guest XMLs)
    has_logged_in_xml = any("after_login" in p.stem.lower() for p in mob_inv["xml_files"])
    xml_files: list[Path] = sorted(
        [
            p
            for p in mob_inv["xml_files"]
            if not (
                has_logged_in_xml
                and (
                    "guest" in p.stem.lower()
                    or (p.stem.lower().endswith("_login") and "after_login" not in p.stem.lower())
                )
            )
        ],
        key=lambda p: (
            0 if "after_login" in p.stem.lower() else (1 if re.search(r"(?:^|[_-])(?:my|me|profile)(?:$|[_-])", p.stem.lower()) else 2),
            p.name,
        ),
    )
    discovered_mobile_entries: dict[str, dict[str, Any]] = {}
    for xp in xml_files:
        # Focus hub L1->L2 gap extraction on primary tab screens, skipping already-deep L2 subpage XML dumps
        if xp.stem.lower().startswith("l2_"):
            continue
        for ent in extract_clickable_entries_from_xml(xp):
            fk = ent["feature_key"]
            # Skip core L1 booking channels that already have dedicated L1/channel APK captures
            if ent["label"] in {"酒店", "机票", "火车票", "旅游", "门票/玩乐", "门票·活动", "租车", "接送机"}:
                continue
            # focus hub L1->L2 gap discovery on personal center (`我的`) + explicit catalogued L2 features
            if ent["entry_tab"] != "我的" and fk.startswith("custom_"):
                continue
            discovered_mobile_entries.setdefault(fk, ent)

    # 2. Merge ungrounded frontend subpages so even features not visible in current XML viewport are queued
    catalog_by_key = {spec["feature_key"]: spec for spec in FEATURE_CATALOG}
    for ug in fe_audit["ungrounded_subpages"]:
        sk = ug["subpage"]
        if sk not in discovered_mobile_entries and sk not in captured_l2:
            spec = catalog_by_key.get(sk)
            aliases = spec["aliases"] if spec else (ug["title"].split("·")[0].strip(),)
            discovered_mobile_entries[sk] = {
                "label": aliases[0],
                "all_texts": list(aliases[:3]),
                "feature_key": sk,
                "surface_scope": spec["surface_scope"] if spec else "mobile_exclusive",
                "ctrip_web_urls": list(spec["ctrip_web_urls"]) if spec else [],
                "entry_tab": "我的",
                "bounds": None,
                "center": None,
                "source_xml": "frontend_subpage_audit",
            }

    # 3. Also ingest preflight-browser.json failures (`fake_panel_audit`) if provided
    preflight_gaps: list[dict[str, Any]] = []
    if preflight_report_path and preflight_report_path.is_file():
        try:
            pdata = json.loads(preflight_report_path.read_text(encoding="utf-8"))
            fpa = ((pdata.get("interaction_and_layout_audit") or {}).get("fake_panel_audit")) or {}
            for sm in fpa.get("semantic_destination_mismatches") or []:
                preflight_gaps.append(sm)
            for sp in fpa.get("shared_fake_panels") or []:
                preflight_gaps.append(sp)
        except Exception:
            pass

    captured_web_url_set = {u.rstrip("/") for u in web_inv["captured_urls"]}
    missing_entries: list[dict[str, Any]] = []
    web_recapture_items: list[dict[str, Any]] = []
    seen_web_urls: set[str] = set()
    mobile_recapture_requests: list[dict[str, Any]] = []

    # Queue auth-gated & uncaptured nav URLs from Web coverage_report.json first
    for u in web_inv["auth_gated_urls"] + web_inv["uncaptured_nav_urls"]:
        norm_u = u.rstrip("/")
        if norm_u and norm_u not in seen_web_urls and norm_u not in captured_web_url_set:
            seen_web_urls.add(norm_u)
            web_recapture_items.append(
                {
                    "kind": "web_coverage_gap",
                    "feature_key": "web_frontier",
                    "url": u,
                    "reason": "auth_gated_or_uncaptured_nav",
                }
            )

    for idx, (fk, ent) in enumerate(discovered_mobile_entries.items(), start=1):
        if fk in captured_l2:
            continue
        scope = ent["surface_scope"]
        cand_web_urls: list[str] = list(ent.get("ctrip_web_urls") or []) if is_ctrip else []
        missing_web_urls = [u for u in cand_web_urls if u.rstrip("/") not in captured_web_url_set]

        for wu in missing_web_urls:
            norm_wu = wu.rstrip("/")
            if norm_wu not in seen_web_urls:
                seen_web_urls.add(norm_wu)
                web_recapture_items.append(
                    {
                        "kind": "authenticated_personal_center_l2",
                        "feature_key": fk,
                        "label": ent["label"],
                        "url": wu,
                        "reason": "missing_authenticated_web_l2_capture",
                    }
                )

        req_id = f"recap_req_{len(mobile_recapture_requests) + 1:03d}"
        mob_req = {
            "request_id": req_id,
            "source_skill": "artifact_gap_detector",
            "template_id": "",
            "feature_key": fk,
            "reason": "missing_real_l2_screenshot",
            "missing_state": f"{ent['entry_tab']} -> {ent['label']}",
            "entry_tab": ent["entry_tab"],
            "suggested_clicks": [ent["label"]],
            "priority": "high" if scope == "mobile_exclusive" else "medium",
            "status": "pending",
            "surface_scope": scope,
            "created_at": now_iso,
            "details": {
                "bounds": ent["bounds"],
                "center": ent["center"],
                "source_xml": ent["source_xml"],
                "asset_reuse_policy": (
                    "reuse_web_captured_media_with_mobile_layout_screenshot"
                    if scope == "web_and_mobile"
                    else "replicate_1to1_from_mobile_screenshot"
                ),
            },
        }
        mobile_recapture_requests.append(mob_req)
        missing_entries.append(
            {
                "index": idx,
                "feature_key": fk,
                "label": ent["label"],
                "entry_tab": ent["entry_tab"],
                "surface_scope": scope,
                "web_urls_to_capture": missing_web_urls,
                "mobile_tap_center": ent["center"],
                "mobile_bounds": ent["bounds"],
            }
        )

    is_complete = len(missing_entries) == 0 and fe_audit["ungrounded_subpages_count"] == 0

    report: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": now_iso,
        "app_id": app_id,
        "seed_url": seed_url,
        "is_evidence_complete": is_complete,
        "summary": {
            "missing_l2_entries_count": len(missing_entries),
            "mobile_exclusive_missing_count": sum(
                1 for m in missing_entries if m["surface_scope"] == "mobile_exclusive"
            ),
            "shared_web_mobile_missing_count": sum(
                1 for m in missing_entries if m["surface_scope"] == "web_and_mobile"
            ),
            "web_recapture_urls_count": len(web_recapture_items),
            "mobile_recapture_requests_count": len(mobile_recapture_requests),
            "ungrounded_frontend_subpages_count": fe_audit["ungrounded_subpages_count"],
            "reusable_web_media_assets_count": web_inv["shared_web_media_total"],
            "already_captured_mobile_l2_count": len(captured_l2),
        },
        "web_inventory": web_inv,
        "frontend_grounding_audit": fe_audit,
        "already_captured_mobile_l2": captured_l2,
        "preflight_detected_gaps": preflight_gaps,
        "missing_entries": missing_entries,
    }

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "gap_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (out_dir / "web_recapture_requests.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "app_id": app_id,
                    "updated_at": now_iso,
                    "suggested_recapture": web_recapture_items,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (out_dir / "mobile_recapture_requests.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "app_id": app_id,
                    "updated_at": now_iso,
                    "requests": mobile_recapture_requests,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    return report


# ---------------------------------------------------------------------------
# Live ADB Targeted Mobile L2 Supplemental Capture Driver
# ---------------------------------------------------------------------------
class _AdbRunner:
    def __init__(self, serial: str, package_name: str, adb_bin: str = "") -> None:
        self.serial = serial
        self.package_name = package_name
        self.adb_bin = adb_bin or self._find_adb()

    @staticmethod
    def _find_adb() -> str:
        candidates = [
            Path("/Users/xietianci/Library/Android/sdk/platform-tools/adb"),
            Path.home() / "Library/Android/sdk/platform-tools/adb",
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
        return "adb"

    def run(self, args: list[str], *, timeout: float = 12.0) -> subprocess.CompletedProcess[bytes]:
        cmd = [self.adb_bin]
        if self.serial:
            cmd.extend(["-s", self.serial])
        cmd.extend(args)
        return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)

    def screencap(self, out_png: Path) -> bool:
        out_png.parent.mkdir(parents=True, exist_ok=True)
        res = self.run(["exec-out", "screencap", "-p"], timeout=10.0)
        if res.returncode == 0 and res.stdout.startswith(b"\x89PNG"):
            out_png.write_bytes(res.stdout)
            return True
        return False

    def dump_xml(self, out_xml: Path) -> ET.Element | None:
        out_xml.parent.mkdir(parents=True, exist_ok=True)
        remote = "/sdcard/wa_gap_uidump.xml"
        # `--compressed` dramatically reduces idle wait on animated CRN/hybrid screens
        res = self.run(["shell", "uiautomator", "dump", "--compressed", remote], timeout=8.0)
        if res.returncode != 0:
            self.run(["shell", "uiautomator", "dump", remote], timeout=8.0)
        cat = self.run(["exec-out", "cat", remote], timeout=6.0)
        raw = cat.stdout.decode("utf-8", errors="ignore").strip()
        idx = raw.find("<?xml")
        if idx < 0:
            return None
        xml_text = raw[idx:]
        out_xml.write_text(xml_text, encoding="utf-8")
        try:
            return ET.fromstring(xml_text)
        except Exception:
            return None

    def tap(self, x: int, y: int) -> None:
        self.run(["shell", "input", "tap", str(int(x)), str(int(y))], timeout=5.0)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 360) -> None:
        self.run(
            ["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms)],
            timeout=6.0,
        )

    def back(self) -> None:
        self.run(["shell", "input", "keyevent", "4"], timeout=5.0)

    def bring_to_front(self) -> None:
        self.run(
            ["shell", "monkey", "-p", self.package_name, "-c", "android.intent.category.LAUNCHER", "1"],
            timeout=8.0,
        )


def _find_tap_center_in_xml(
    root: ET.Element | None,
    target_label: str,
    *,
    bottom_tab_only: bool = False,
) -> tuple[int, int] | None:
    if root is None:
        return None
    want = _clean_label(target_label)
    if not want:
        return None

    best: tuple[int, int, int] | None = None  # (area, cx, cy)
    for el in root.iter("node"):
        b = _parse_bounds(el.attrib.get("bounds") or "")
        if not b:
            continue
        x0, y0, x1, y1 = b
        if bottom_tab_only and y0 < 2050:
            continue
        if not bottom_tab_only and y0 >= 2180:
            continue
        txt = _clean_label(el.attrib.get("text") or "")
        desc = _clean_label(el.attrib.get("content-desc") or "")
        matched = (txt == want or desc == want) or (
            not bottom_tab_only and len(want) >= 2 and (txt.startswith(want) or desc.startswith(want))
        )
        if not matched:
            continue
        area = max(1, (x1 - x0) * (y1 - y0))
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        if best is None or area < best[0]:
            best = (area, cx, cy)
    return (best[1], best[2]) if best else None


def _has_bottom_tabs(root: ET.Element | None) -> bool:
    if root is None:
        return False
    found = 0
    for lbl in ("首页", "行程", "我的"):
        if _find_tap_center_in_xml(root, lbl, bottom_tab_only=True) is not None:
            found += 1
    return found >= 2


def run_mobile_adb_recapture(
    *,
    serial: str,
    package_name: str,
    requests_path: Path,
    out_dir: Path,
    settle_seconds: float = 2.0,
    max_items: int = 30,
    evidence_map_out: Path | None = None,
) -> dict[str, Any]:
    """Execute targeted L1->L2 Mobile App screenshot + XML recapture on a live logged-in ADB device."""
    adb = _AdbRunner(serial=serial, package_name=package_name)
    raw = json.loads(requests_path.read_text(encoding="utf-8"))
    requests = raw.get("requests") if isinstance(raw, dict) else raw
    pending = [r for r in (requests or []) if isinstance(r, dict) and r.get("status", "pending") == "pending"]

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "captured_manifest.json"
    existing_captures: list[dict[str, Any]] = []
    if manifest_path.is_file():
        try:
            existing_captures = list(json.loads(manifest_path.read_text(encoding="utf-8")).get("captures") or [])
        except Exception:
            existing_captures = []
    already_done = {str(c.get("feature_key") or "") for c in existing_captures if c.get("screenshot")}

    adb.bring_to_front()
    time.sleep(max(1.2, settle_seconds))

    captured_now: list[dict[str, Any]] = []
    skipped_now: list[dict[str, Any]] = []
    tmp_hub_xml = out_dir / "_hub_live.xml"

    for req in pending[:max_items]:
        fk = str(req.get("feature_key") or req.get("request_id") or "item").strip()
        if fk in already_done:
            continue
        clicks = [str(c).strip() for c in (req.get("suggested_clicks") or []) if str(c).strip()]
        if not clicks:
            skipped_now.append({"feature_key": fk, "reason": "empty_suggested_clicks"})
            continue
        target_lbl = clicks[0]
        if HARD_SAFETY_LOCK_RE.search(target_lbl):
            skipped_now.append({"feature_key": fk, "label": target_lbl, "reason": "hard_safety_locked"})
            continue

        entry_tab = str(req.get("entry_tab") or "我的").strip()

        # Step A: Ensure we are on the top-level bottom tab bar and tap `entry_tab`
        hub_root = adb.dump_xml(tmp_hub_xml)
        for _ in range(3):
            if _has_bottom_tabs(hub_root):
                break
            adb.back()
            time.sleep(0.9)
            hub_root = adb.dump_xml(tmp_hub_xml)
        if not _has_bottom_tabs(hub_root):
            adb.bring_to_front()
            time.sleep(1.5)
            hub_root = adb.dump_xml(tmp_hub_xml)

        tab_pt = _find_tap_center_in_xml(hub_root, entry_tab, bottom_tab_only=True)
        if tab_pt is not None:
            adb.tap(*tab_pt)
            time.sleep(1.0)
            # Scroll back to top of the hub tab so coordinates are consistent
            adb.swipe(540, 620, 540, 1680, 260)
            time.sleep(0.7)
            hub_root = adb.dump_xml(tmp_hub_xml)

        # Step B: Locate target label on live hub screen (scrolling down up to 3 times if below fold)
        tap_pt = _find_tap_center_in_xml(hub_root, target_lbl, bottom_tab_only=False)
        scroll_attempt = 0
        while tap_pt is None and scroll_attempt < 3:
            scroll_attempt += 1
            adb.swipe(540, 1720, 540, 760, 380)
            time.sleep(0.9)
            hub_root = adb.dump_xml(tmp_hub_xml)
            tap_pt = _find_tap_center_in_xml(hub_root, target_lbl, bottom_tab_only=False)

        if tap_pt is None and scroll_attempt == 0:
            # Fallback to static XML coordinates if live XML hid a CRN node
            fallback_center = (req.get("details") or {}).get("center")
            if isinstance(fallback_center, list) and len(fallback_center) == 2:
                tap_pt = (int(fallback_center[0]), int(fallback_center[1]))

        if tap_pt is None:
            skipped_now.append({"feature_key": fk, "label": target_lbl, "reason": "control_not_found_on_hub"})
            continue

        # Step C: Tap into L2 subpage, wait for render, and capture PNG + XML
        adb.tap(*tap_pt)
        time.sleep(settle_seconds)

        out_png = out_dir / f"l2_{fk}.png"
        out_xml = out_dir / f"l2_{fk}.xml"
        png_ok = adb.screencap(out_png)
        adb.dump_xml(out_xml)

        if png_ok:
            rec = {
                "feature_key": fk,
                "label": target_lbl,
                "entry_tab": entry_tab,
                "surface_scope": req.get("surface_scope", "mobile_exclusive"),
                "screenshot": str(out_png.resolve()),
                "xml": str(out_xml.resolve()) if out_xml.is_file() else "",
                "captured_at": datetime.now(timezone.utc).isoformat(),
            }
            existing_captures.append(rec)
            captured_now.append(rec)
            already_done.add(fk)
            req["status"] = "completed"
        else:
            skipped_now.append({"feature_key": fk, "label": target_lbl, "reason": "screencap_failed"})

        # Step D: Return cleanly from L2 subpage back to L1 hub
        adb.back()
        time.sleep(0.9)

    manifest_payload = {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "captures": existing_captures,
    }
    manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    requests_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if evidence_map_out is not None:
        emap: dict[str, Any] = {"schema_version": 1, "subpages": {}}
        if evidence_map_out.is_file():
            try:
                emap = json.loads(evidence_map_out.read_text(encoding="utf-8"))
                emap.setdefault("subpages", {})
            except Exception:
                emap = {"schema_version": 1, "subpages": {}}
        for c in existing_captures:
            emap["subpages"][c["feature_key"]] = {
                "label": c["label"],
                "source_screenshot": c["screenshot"],
                "source_xml": c.get("xml", ""),
                "surface_scope": c.get("surface_scope", ""),
            }
        evidence_map_out.parent.mkdir(parents=True, exist_ok=True)
        evidence_map_out.write_text(json.dumps(emap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "captured_now_count": len(captured_now),
        "total_captured_count": len(existing_captures),
        "skipped_count": len(skipped_now),
        "captured_now": captured_now,
        "skipped": skipped_now,
        "manifest_path": str(manifest_path),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="artifact_gap_detector.py",
        description="Cross-Surface Artifact Gap Scanner & Incremental Web/Mobile Recapture Orchestrator",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan current Web/Mobile/Frontend artifacts and emit recapture queues")
    p_scan.add_argument("--app-id", required=True, help="Application slug (e.g. ctrip)")
    p_scan.add_argument("--seed-url", required=True, help="Canonical Web seed URL (e.g. https://www.ctrip.com/)")
    p_scan.add_argument("--web-dir", action="append", default=[], help="Web evidence or site dir (repeatable)")
    p_scan.add_argument("--mobile-dir", action="append", default=[], help="Mobile PNG/XML or AppGraph dir (repeatable)")
    p_scan.add_argument("--frontend-dir", action="append", default=[], help="Generated frontend dir (repeatable)")
    p_scan.add_argument("--preflight-report", default="", help="Optional preflight-browser.json path")
    p_scan.add_argument("--out-dir", required=True, help="Output directory for gap_report.json & recapture queues")

    p_mob = sub.add_parser("recapture-mobile", help="Run targeted ADB screenshot + XML recapture for missing Mobile L2 screens")
    p_mob.add_argument("--serial", default="", help="ADB device serial (auto-uses single connected device if omitted)")
    p_mob.add_argument("--package", required=True, help="Android package name (e.g. ctrip.android.view)")
    p_mob.add_argument("--requests", required=True, help="Path to mobile_recapture_requests.json")
    p_mob.add_argument("--out-dir", required=True, help="Directory to write captured L2 PNGs + XMLs")
    p_mob.add_argument("--settle", type=float, default=2.2, help="Settle wait seconds after tapping L2 entry")
    p_mob.add_argument("--max-items", type=int, default=30, help="Max pending items to capture in this batch")
    p_mob.add_argument("--update-evidence-map", default="", help="Optional source_evidence_map.json path to update")

    p_web = sub.add_parser("recapture-web", help="Run incremental Web recapture from web_recapture_requests.json")
    p_web.add_argument("--site-id", required=True, help="Site slug")
    p_web.add_argument("--url", required=True, help="Seed URL")
    p_web.add_argument("--evidence-dir", required=True, help="Target WebAnything evidence dir")
    p_web.add_argument("--requests", required=True, help="Path to web_recapture_requests.json")
    p_web.add_argument("--storage-state", default="", help="Authenticated Playwright storage_state JSON")
    p_web.add_argument("--allow-host", action="append", default=[], help="Extra allowed sibling host")
    p_web.add_argument("--converge", action="store_true", help="Crawl newly unlocked authenticated child routes to convergence")
    p_web.add_argument("--max-pages", type=int, default=80)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "scan":
        report = scan_artifact_gaps(
            app_id=args.app_id,
            seed_url=args.seed_url,
            web_dirs=[Path(p).resolve() for p in args.web_dir],
            mobile_dirs=[Path(p).resolve() for p in args.mobile_dir],
            frontend_dirs=[Path(p).resolve() for p in args.frontend_dir],
            preflight_report_path=Path(args.preflight_report).resolve() if args.preflight_report else None,
            out_dir=Path(args.out_dir).resolve(),
        )
        print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "recapture-mobile":
        res = run_mobile_adb_recapture(
            serial=args.serial,
            package_name=args.package,
            requests_path=Path(args.requests).resolve(),
            out_dir=Path(args.out_dir).resolve(),
            settle_seconds=float(args.settle),
            max_items=int(args.max_items),
            evidence_map_out=Path(args.update_evidence_map).resolve() if args.update_evidence_map else None,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "recapture-web":
        import importlib.util

        prescan_path = Path(__file__).resolve().parent / "web_prescan.py"
        spec = importlib.util.spec_from_file_location("_wa_web_prescan_cli", prescan_path)
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        cli_argv = [
            "recapture",
            "--site-id",
            args.site_id,
            "--url",
            args.url,
            "--evidence-dir",
            str(Path(args.evidence_dir).resolve()),
            "--requests",
            str(Path(args.requests).resolve()),
            "--max-pages",
            str(args.max_pages),
        ]
        if args.storage_state:
            cli_argv.extend(["--storage-state", str(Path(args.storage_state).resolve())])
        for h in args.allow_host or []:
            cli_argv.extend(["--allow-host", h])
        if args.converge:
            cli_argv.append("--converge")
        return int(mod.main(cli_argv))

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
