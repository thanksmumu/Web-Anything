#!/usr/bin/env python3
"""Site-agnostic Capture Utilization Auditor & Zero-Waste Catalog Compiler.

Turns raw ``authorized-browser-export/`` + ``web_graph/`` capture bundles into:
1. ``audit``: Exact utilization metrics comparing captured C-end route families,
   deduplicated XHR endpoints, ``_shared_pool`` native assets, and ``in-page``
   interactive sub-states against a target ``sites/<site>/`` mirror.
2. ``compile-catalog``: Deterministic, 0-LLM ingestion of real XHR payloads +
   rendered DOM cards + PIL-verified ``_shared_pool`` HD images into
   ``sites/<site>/captured_catalog.json`` and ``sites/<site>/static/captured/``.

Designed to be reusable across any site explored by Web-Anything's hybrid
browser explorer (Bilibili, Ctrip, Feishu, etc.).
"""

from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict
from typing import Any
from urllib.parse import urlparse

from PIL import Image

try:  # Enable AVIF decoding when pillow-avif-plugin is installed
    import pillow_avif  # noqa: F401
except Exception:
    pass


if str(pathlib.Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from capture_scope import DEFAULT_NON_C_END_PREFIXES, DEFAULT_NON_C_END_HOSTS, is_non_c_end_family


IMAGE_FIELD_CANDIDATES = (
    "cover",
    "pic",
    "vertical_cover",
    "horizontal_cover",
    "poster",
    "user_cover",
    "system_cover",
    "keyframe",
    "img",
    "image",
    "icon",
    "banner",
    "face",
    "avatar",
    "thumb",
    "cover_url",
    "pic_url",
    "square_cover",
)

TITLE_FIELD_CANDIDATES = (
    "title",
    "name",
    "long_title",
    "season_title",
    "goods_name",
    "items_name",
    "game_name",
    "song_name",
    "music_title",
    "uname",
    "desc",
)

SUBTITLE_FIELD_CANDIDATES = (
    "subtitle",
    "sub_title",
    "evaluate",
    "index_show",
    "badge",
    "area_v2_name",
    "area_name",
    "author",
    "uname",
    "owner_name",
    "developer_name",
    "desc",
    "rcmd_reason",
    "new_ep",
)

NOISE_TEXT_PATTERNS = re.compile(
    r"^(登录|注册|下载客户端|下载APP|营业执照|公益|新浪微博|官方微博|官方微信|大会员|消息|动态|收藏|历史|创作中心|投稿|首页|番剧|直播|游戏中心|会员购|漫画|赛事|更多|查看全部|换一换|展开|收起|立即开通|返回顶部|客服|关于我们|联系我们|加入我们|友情链接|隐私政策|用户协议|帮助中心|头像|B站\s*b站|\[[a-zA-Z0-9_\u4e00-\u9fff]+\]|\d+:\d+|\d+(?:\.\d+)?[万亿分]?|\s*)$"
)

SCORE_ONLY_RE = re.compile(r"^(?:\d+(?:\.\d+)?[分万亿]?|\d+(?:\.\d+)?万?播放.*)$")
HTML_FRAGMENT_RE = re.compile(r"(?:<|>|data-v-|class=|style=|href=|xmlns=|fill-rule=|clip-rule=)")

GENERIC_NAV_SLUGS = (
    "javascript:",
    "#",
    "passport.",
    "ir.",
    "huahuo.",
    "mcn.",
    "beian.miit",
    "12377.cn",
)


def normalize_asset_url(url: str) -> list[str]:
    """Produce normalized lookup keys for matching DOM/XHR URLs to _shared_pool."""
    if not url:
        return []
    u = html.unescape(url.strip())
    if u.startswith("//"):
        u = "https:" + u
    elif u.startswith("http://"):
        u = "https://" + u[7:]
    if not u.startswith("https://"):
        return []
    keys = [u]
    no_query = u.split("?", 1)[0]
    if no_query != u:
        keys.append(no_query)
    # Strip CDN resize suffix like @672w_378h_1c.avif or !webp
    at_stripped = re.sub(r"@[^/]+$", "", no_query)
    if at_stripped != no_query:
        keys.append(at_stripped)
    # Also path-only (host-agnostic across i0/i1/i2 CDN mirrors)
    pu = urlparse(at_stripped)
    if pu.path and len(pu.path) > 8:
        keys.append(pu.path)
        no_ext = re.sub(r"\.(avif|webp|jpg|jpeg|png|gif)$", "", pu.path, flags=re.I)
        if no_ext != pu.path:
            keys.append(no_ext)
    return keys


def build_asset_index(routes_dir: pathlib.Path) -> tuple[dict[str, dict[str, Any]], int]:
    """Index every captured image in routes/*.assets.json -> _shared_pool record."""
    index: dict[str, dict[str, Any]] = {}
    unique_paths: set[str] = set()
    for af in sorted(routes_dir.glob("*.assets.json")):
        try:
            data = json.loads(af.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        items = data.get("assets", []) if isinstance(data, dict) else []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            kind = (entry.get("kind") or "").lower()
            ctype = (entry.get("contentType") or "").lower()
            if kind != "image" and not ctype.startswith("image/"):
                continue
            local_path = entry.get("path") or ""
            if not local_path or not pathlib.Path(local_path).exists():
                continue
            unique_paths.add(local_path)
            size_b = int(entry.get("bytes") or 0)
            for key in normalize_asset_url(entry.get("url") or ""):
                prev = index.get(key)
                if prev is None or size_b > int(prev.get("bytes") or 0):
                    index[key] = entry
    return index, len(unique_paths)


def resolve_asset_entry(url: str, asset_index: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    for key in normalize_asset_url(url):
        hit = asset_index.get(key)
        if hit is not None:
            return hit
    return None


def materialize_image(
    src_path: pathlib.Path,
    out_dir: pathlib.Path,
    *,
    max_width: int = 672,
    quality: int = 84,
    min_dim: int = 80,
) -> tuple[str | None, tuple[int, int]]:
    """Decode a _shared_pool asset via PIL and save a bounded web-ready JPEG."""
    if not src_path.exists():
        return None, (0, 0)
    try:
        raw = src_path.read_bytes()
        if len(raw) < 1200:
            return None, (0, 0)
        with Image.open(io.BytesIO(raw)) as im:
            w, h = im.size
            if min(w, h) < min_dim:
                return None, (w, h)
            # Reject extreme thin decorative stripes/dividers
            ratio = max(w, h) / max(1, min(w, h))
            if ratio > 6.0:
                return None, (w, h)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                converted = im.convert("RGBA")
                bg.paste(converted, mask=converted.split()[-1])
                rgb = bg
            else:
                rgb = im.convert("RGB")
            if rgb.width > max_width:
                nh = max(1, int(round(rgb.height * (max_width / rgb.width))))
                rgb = rgb.resize((max_width, nh), Image.Resampling.LANCZOS)
            digest = hashlib.sha256(raw).hexdigest()[:14]
            out_dir.mkdir(parents=True, exist_ok=True)
            out_file = out_dir / f"{digest}.jpg"
            # Recompile from the original when bounds/quality change; content hashes alone
            # do not identify the encoding parameters. Video covers have a separate skip policy.
            rgb.save(out_file, format="JPEG", quality=quality, optimize=True)
            return out_file.name, (rgb.width, rgb.height)
    except Exception:
        return None, (0, 0)


def route_family_from_url(url: str) -> str:
    """Collapse a captured URL into a canonical route family path."""
    pu = urlparse(url or "")
    parts = [p for p in pu.path.strip("/").split("/") if p]
    if not parts:
        return "/"
    two_seg_roots = {
        "c", "v", "account", "bangumi", "blackroom", "game", "manga", "match", "read",
    }
    if parts[0] in two_seg_roots and len(parts) >= 2:
        seg2 = parts[1]
        # Collapse numeric/item IDs to template token
        if re.fullmatch(r"(mc\d+|ep\d+|md\d+|ss\d+|\d+)", seg2, flags=re.I):
            return f"/{parts[0]}/<id>"
        return f"/{parts[0]}/{seg2}"
    return f"/{parts[0]}"


def discover_site_routes(site_dir: pathlib.Path) -> set[str]:
    """Scan Python/Flask route decorators (including Blueprint url_prefix) in site_dir."""
    routes: set[str] = set()
    route_re = re.compile(r'@(\w+)\.(?:route|get|post|put|delete)\(\s*["\']([^"\']+)["\']')
    bp_re = re.compile(r'(\w+)\s*=\s*Blueprint\([^)]*url_prefix\s*=\s*["\']([^"\']+)["\']')
    for pyf in site_dir.glob("*.py"):
        try:
            text = pyf.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        prefixes = {m.group(1): m.group(2).rstrip("/") for m in bp_re.finditer(text)}
        for m in route_re.finditer(text):
            obj, r = m.group(1), m.group(2).strip()
            pref = prefixes.get(obj, "")
            full = (pref + r) if pref and r.startswith("/") else (pref or r)
            if not full.startswith("/api/") and not full.startswith("/_"):
                routes.add(full)
    return routes


def family_is_covered(family: str, site_routes: set[str], aliases: dict[str, list[str]] | None = None) -> bool:
    """Check whether a captured route family has a matching local mirror route."""
    norm_routes = {r.rstrip("/") or "/" for r in site_routes}
    fam = family.rstrip("/") or "/"
    if fam in norm_routes:
        return True
    # Check wildcard/parameterized routes like /channel/<channel_name> or /space/<int:uid>
    fam_root = "/" + fam.strip("/").split("/")[0] if fam != "/" else "/"
    for nr in norm_routes:
        if "<" in nr:
            prefix = nr.split("<", 1)[0].rstrip("/") or "/"
            if fam == prefix or fam.startswith(prefix + "/"):
                return True
    # Check explicit site aliases
    if aliases:
        for mapped in aliases.get(fam, []) + aliases.get(fam_root, []):
            m = mapped.rstrip("/") or "/"
            if m in norm_routes:
                return True
            for nr in norm_routes:
                if "<" in nr and m.startswith(nr.split("<", 1)[0].rstrip("/")):
                    return True
    return False


DEFAULT_SITE_ROUTE_ALIASES: dict[str, dict[str, list[str]]] = {
    "bilibili": {
        "/c": ["/channel/"],
        "/v/popular": ["/popular", "/v/popular/all"],
        "/v/topic": ["/topic"],
        "/v/customer-service": ["/customer-service"],
        "/v/game": ["/match"],
        "/blackboard": ["/activity"],
        "/show": ["/mall"],
        "/t": ["/dynamic"],
        "/account/big": ["/vip"],
        "/member": ["/creator"],
        "/match/home": ["/match"],
        "/game/platform": ["/game"],
        "/manga/<id>": ["/manga/detail/"],
        "/bangumi/play": ["/bangumi/play/"],
        "/bangumi/media": ["/bangumi/media/"],
        "/space": ["/space/"],
        "/video": ["/video/"],
        "/opus": ["/opus/"],
        "/list": ["/list/"],
        "/live": ["/live", "/live/"],
    }
}


def audit_capture_utilization(
    capture_dir: pathlib.Path,
    site_dir: pathlib.Path,
    *,
    site_id: str = "",
) -> dict[str, Any]:
    """Audit how much of capture_dir has been consumed by site_dir."""
    wg_dir = capture_dir / "web_graph"
    exp_dir = capture_dir / "authorized-browser-export"
    routes_dir = exp_dir / "routes"

    graph = json.loads((wg_dir / "graph.json").read_text(encoding="utf-8"))
    templates = graph.get("templates", [])
    if isinstance(templates, dict):
        templates = list(templates.values())

    detected_site = site_id or site_dir.name
    site_routes = discover_site_routes(site_dir)
    aliases = DEFAULT_SITE_ROUTE_ALIASES.get(detected_site, {})

    c_end_families: dict[str, dict[str, Any]] = {}
    non_c_end_families: Counter[str] = Counter()
    for tpl in templates:
        u = tpl.get("activity") or tpl.get("url") or ""
        fam = route_family_from_url(u)
        if is_non_c_end_family(fam, u):
            non_c_end_families[fam] += 1
            continue
        rec = c_end_families.setdefault(
            fam,
            {
                "family": fam,
                "template_count": 0,
                "sample_url": u,
                "sample_title": (tpl.get("title_hint") or "")[:60],
                "sample_screenshot": tpl.get("sample_screenshot") or "",
            },
        )
        rec["template_count"] += 1

    implemented = []
    missing = []
    for fam, info in sorted(c_end_families.items(), key=lambda kv: (-kv[1]["template_count"], kv[0])):
        if family_is_covered(fam, site_routes, aliases):
            implemented.append(info)
        else:
            missing.append(info)

    # Deduplicated XHR endpoints across all routes
    xhr_endpoints: dict[tuple[str, str], int] = {}
    xhr_routes_total = 0
    for sf in routes_dir.glob("*.xhr-summary.json"):
        xhr_routes_total += 1
        try:
            d = json.loads(sf.read_text(encoding="utf-8"))
        except Exception:
            continue
        for c in d.get("collections", []):
            su = c.get("source_url") or ""
            pu = urlparse(su)
            key = (f"{pu.netloc}{pu.path}", c.get("json_path") or "")
            cnt = int(c.get("item_count") or 0)
            if cnt > xhr_endpoints.get(key, 0):
                xhr_endpoints[key] = cnt

    # Shared pool images vs site static images
    pool_dir = exp_dir / "assets" / "_shared_pool"
    pool_images = (
        sum(
            1
            for p in pool_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in {".webp", ".avif", ".png", ".jpg", ".jpeg", ".gif"}
        )
        if pool_dir.exists()
        else 0
    )
    static_dir = site_dir / "static"
    site_images = (
        sum(
            1
            for p in static_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in {".webp", ".avif", ".png", ".jpg", ".jpeg", ".gif"}
        )
        if static_dir.exists()
        else 0
    )
    captured_static_dir = static_dir / "captured"
    ingested_captured_images = (
        sum(1 for p in captured_static_dir.rglob("*") if p.is_file())
        if captured_static_dir.exists()
        else 0
    )

    # In-page states
    in_page_by_route: dict[str, list[str]] = defaultdict(list)
    in_page_files = list(routes_dir.glob("*.in-page.json"))
    for ipf in in_page_files:
        try:
            d = json.loads(ipf.read_text(encoding="utf-8"))
        except Exception:
            continue
        parent = d.get("parent_route_id") or ipf.name.split("_p", 1)[0]
        lbl = (d.get("trigger_label") or "").strip()
        if lbl and lbl not in in_page_by_route[parent]:
            in_page_by_route[parent].append(lbl)

    # Check compiled captured_catalog.json if present
    catalog_path = site_dir / "captured_catalog.json"
    ingested_verticals: dict[str, int] = {}
    if catalog_path.exists():
        try:
            cat = json.loads(catalog_path.read_text(encoding="utf-8"))
            for vname, vlist in (cat.get("verticals") or {}).items():
                if isinstance(vlist, list):
                    ingested_verticals[vname] = len(vlist)
        except Exception:
            pass

    c_end_total = len(c_end_families)
    c_end_impl = len(implemented)
    c_end_pct = round(100.0 * c_end_impl / max(1, c_end_total), 1)
    asset_pct = round(100.0 * min(site_images, pool_images) / max(1, pool_images), 1) if pool_images else 0.0

    return {
        "schema_version": 1,
        "site_id": detected_site,
        "capture_dir": str(capture_dir),
        "site_dir": str(site_dir),
        "templates_total": len(templates),
        "c_end_route_families_total": c_end_total,
        "c_end_route_families_implemented": c_end_impl,
        "c_end_route_coverage_pct": c_end_pct,
        "non_c_end_families_excluded": len(non_c_end_families),
        "missing_c_end_families": missing,
        "implemented_c_end_families": [x["family"] for x in implemented],
        "site_registered_routes_count": len(site_routes),
        "xhr_routes_total": xhr_routes_total,
        "xhr_unique_collections_total": len(xhr_endpoints),
        "shared_pool_images_total": pool_images,
        "site_static_images_total": site_images,
        "ingested_captured_images_total": ingested_captured_images,
        "asset_surface_ratio_pct": asset_pct,
        "in_page_substate_files_total": len(in_page_files),
        "in_page_routes_with_triggers": len(in_page_by_route),
        "ingested_catalog_verticals": ingested_verticals,
        "ingested_catalog_entities_total": sum(ingested_verticals.values()),
    }


def _clean_text(raw: str) -> str:
    # Remove complete tags AND any truncated unclosed tag fragments at start/end
    txt = re.sub(r"<script[\s\S]*?</script>", " ", raw or "", flags=re.I)
    txt = re.sub(r"<style[\s\S]*?</style>", " ", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"<[^>]*$", " ", txt)
    txt = re.sub(r"^[^<]*>", " ", txt)
    txt = html.unescape(txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    if HTML_FRAGMENT_RE.search(txt):
        return ""
    return txt


def _extract_dom_cards(
    dom_html: str,
    route_slug: str,
    asset_index: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Site-agnostic extraction of (title, href, image_url, subtitle) cards from DOM."""
    cards: list[dict[str, Any]] = []
    seen_imgs: set[str] = set()

    # Strip header/footer/popover chrome to avoid capturing logged-in user avatar / QR code
    body_html = re.sub(r"<(?:script|style|svg)\b[\s\S]*?</(?:script|style|svg)>", " ", dom_html, flags=re.I)

    a_block_re = re.compile(r"<a\b([^>]*)>([\s\S]{0,2400}?)</a>", re.I)
    img_re = re.compile(r"<img\b([^>]*)>", re.I)
    attr_re = re.compile(r'([a-zA-Z0-9_-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')

    def parse_attrs(attr_str: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for m in attr_re.finditer(attr_str):
            out[m.group(1).lower()] = html.unescape(m.group(2) if m.group(2) is not None else m.group(3))
        return out

    def is_valid_title(s: str) -> bool:
        s = (s or "").strip()
        if len(s) < 2 or len(s) > 90:
            return False
        if HTML_FRAGMENT_RE.search(s):
            return False
        if NOISE_TEXT_PATTERNS.match(s) or SCORE_ONLY_RE.match(s):
            return False
        return True

    def is_chrome_asset(img_url: str, href: str) -> bool:
        lu = (img_url or "").lower()
        lh = (href or "").lower()
        if any(k in lu for k in ("face/", "avatar", "qrcode", "bili_logo", "noface", "garb/item", "header")):
            return True
        if any(k in lh for k in ("space.bilibili.com", "account.bilibili.com", "passport.bilibili.com", "message.bilibili.com")):
            return True
        return False

    for am in a_block_re.finditer(body_html):
        a_attrs = parse_attrs(am.group(1))
        href = (a_attrs.get("href") or "").strip()
        if any(g in href.lower() for g in GENERIC_NAV_SLUGS):
            continue
        inner = am.group(2)
        im = img_re.search(inner)
        if not im:
            continue
        img_attrs = parse_attrs(im.group(1))
        img_url = img_attrs.get("src") or img_attrs.get("data-src") or ""
        if not img_url or img_url.startswith("data:") or is_chrome_asset(img_url, href):
            continue
        entry = resolve_asset_entry(img_url, asset_index)
        if not entry or int(entry.get("bytes") or 0) < 2800:
            continue
        sha = entry.get("sha256") or entry.get("path")
        if sha in seen_imgs:
            continue

        candidates: list[str] = []
        score_hint = ""
        for raw_c in (a_attrs.get("title") or "", img_attrs.get("alt") or ""):
            c = _clean_text(raw_c)
            if SCORE_ONLY_RE.match(c):
                score_hint = c
            elif is_valid_title(c):
                candidates.append(c)

        for seg in re.split(r"</(?:div|span|p|h[1-6]|strong|em)>", inner):
            c = _clean_text(seg)
            if SCORE_ONLY_RE.match(c) and not score_hint:
                score_hint = c
            elif is_valid_title(c):
                candidates.append(c)

        tail = body_html[am.end() : am.end() + 700]
        for tm in re.finditer(r"<(?:a|div|span|p|h[1-6])\b[^>]*>([^<]{2,120})</(?:a|div|span|p|h[1-6])>", tail, re.I):
            c = _clean_text(tm.group(1))
            if SCORE_ONLY_RE.match(c) and not score_hint:
                score_hint = c
            elif is_valid_title(c):
                candidates.append(c)
            if len(candidates) >= 4:
                break

        title = ""
        subtitle = ""
        for cand in candidates:
            if not title:
                title = cand[:80]
            elif cand != title and not subtitle and len(cand) <= 60:
                subtitle = cand[:60]
        if not title:
            continue

        seen_imgs.add(sha)
        extra = {"score": score_hint} if score_hint else {}
        cards.append(
            {
                "title": title,
                "subtitle": subtitle,
                "href": href,
                "asset_entry": entry,
                "extra": extra,
                "source_route": route_slug,
                "source_type": "dom",
            }
        )

    for im in img_re.finditer(body_html):
        img_attrs = parse_attrs(im.group(1))
        img_url = img_attrs.get("src") or img_attrs.get("data-src") or ""
        if not img_url or img_url.startswith("data:") or is_chrome_asset(img_url, ""):
            continue
        entry = resolve_asset_entry(img_url, asset_index)
        if not entry or int(entry.get("bytes") or 0) < 3500:
            continue
        sha = entry.get("sha256") or entry.get("path")
        if sha in seen_imgs:
            continue
        alt = _clean_text(img_attrs.get("alt") or "")
        tail = body_html[im.end() : im.end() + 500]
        tail_segs = []
        for tm in re.finditer(r">([^<]{2,120})<", tail):
            c = _clean_text(tm.group(1))
            if is_valid_title(c):
                tail_segs.append(c)
            if len(tail_segs) >= 3:
                break
        title = alt if is_valid_title(alt) else (tail_segs[0] if tail_segs else "")
        if not title:
            continue
        subtitle = tail_segs[1] if len(tail_segs) > 1 and tail_segs[1] != title else ""
        href_m = re.search(r'href\s*=\s*"([^"]+)"', body_html[max(0, im.start() - 250) : im.end() + 250])
        href = html.unescape(href_m.group(1)) if href_m else ""
        seen_imgs.add(sha)
        cards.append(
            {
                "title": title[:80],
                "subtitle": subtitle[:60],
                "href": href,
                "asset_entry": entry,
                "extra": {},
                "source_route": route_slug,
                "source_type": "dom_img",
            }
        )

    return cards


def _walk_xhr_entities(obj: Any, found: list[dict[str, Any]], depth: int = 0) -> None:
    """Recursively locate content-entity lists inside an XHR JSON payload."""
    if isinstance(obj, list):
        if len(obj) >= 2 and isinstance(obj[0], dict):
            sample_keys = set(obj[0].keys())
            has_title = bool(sample_keys & set(TITLE_FIELD_CANDIDATES))
            has_img = bool(sample_keys & set(IMAGE_FIELD_CANDIDATES))
            if has_title and has_img:
                for row in obj:
                    if isinstance(row, dict):
                        found.append(row)
                return
        for item in obj:
            _walk_xhr_entities(item, found, depth + 1)
    elif isinstance(obj, dict):
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _walk_xhr_entities(v, found, depth + 1)


def _extract_xhr_cards(
    routes_dir: pathlib.Path,
    asset_index: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Extract deduplicated rich entities from all *.xhr.json files, bucketed by API domain/path."""
    seen_resp_urls: set[str] = set()
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_entity_keys: set[str] = set()

    for xf in sorted(routes_dir.glob("*.xhr.json")):
        route_slug = xf.name.removesuffix(".xhr.json")
        try:
            data = json.loads(xf.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        responses = data.get("responses", []) if isinstance(data, dict) else []
        for resp in responses:
            if not isinstance(resp, dict):
                continue
            rurl = resp.get("url") or ""
            if not rurl or "huasheng" in rurl or "model_new" in rurl:
                continue
            rkey = rurl.split("?", 1)[0] + "?" + "&".join(
                sorted(p for p in (urlparse(rurl).query or "").split("&") if not p.startswith(("w_rid=", "wts=", "t=", "csrf=")))
            )
            if rkey in seen_resp_urls:
                continue
            seen_resp_urls.add(rkey)
            body = resp.get("data") if resp.get("data") is not None else resp.get("body")
            if isinstance(body, str):
                try:
                    body = json.loads(body)
                except Exception:
                    continue
            if not isinstance(body, (dict, list)):
                continue

            entities: list[dict[str, Any]] = []
            _walk_xhr_entities(body, entities)
            if not entities:
                continue

            # Classify XHR bucket generically by URL
            lower_u = rurl.lower()
            if "live.bilibili.com" in lower_u or "/xlive/" in lower_u:
                bucket = "live"
            elif "game.bilibili.com" in lower_u or "/game/" in lower_u:
                bucket = "game"
            elif "/ogv/" in lower_u or "/pgc/" in lower_u:
                bucket = "ogv"
            elif "manga" in lower_u:
                bucket = "manga"
            elif "mall" in lower_u or "show.bilibili" in lower_u:
                bucket = "mall"
            elif "cheese" in lower_u or "pugv" in lower_u:
                bucket = "cheese"
            elif "member.bilibili.com" in lower_u:
                bucket = "creator"
            else:
                bucket = "feed"

            for row in entities:
                title = ""
                for tf in TITLE_FIELD_CANDIDATES:
                    val = row.get(tf)
                    if isinstance(val, str) and len(val.strip()) >= 2:
                        title = val.strip()[:90]
                        break
                if not title or NOISE_TEXT_PATTERNS.match(title):
                    continue

                img_entry = None
                for imf in IMAGE_FIELD_CANDIDATES:
                    val = row.get(imf)
                    if isinstance(val, str) and val.strip():
                        hit = resolve_asset_entry(val, asset_index)
                        if hit and int(hit.get("bytes") or 0) >= 2000:
                            img_entry = hit
                            break
                if not img_entry:
                    continue

                dedup_key = f"{bucket}:{title}"
                if dedup_key in seen_entity_keys:
                    continue
                seen_entity_keys.add(dedup_key)

                subtitle = ""
                for sf in SUBTITLE_FIELD_CANDIDATES:
                    val = row.get(sf)
                    if isinstance(val, str) and val.strip() and val.strip() != title:
                        subtitle = val.strip()[:70]
                        break
                    if isinstance(val, dict):
                        s2 = val.get("index_show") or val.get("content") or val.get("name") or ""
                        if isinstance(s2, str) and s2.strip():
                            subtitle = s2.strip()[:70]
                            break

                extra: dict[str, Any] = {}
                for ek in ("roomid", "bvid", "season_id", "epid", "id", "uname", "author", "area_v2_name", "area_v2_parent_name", "online", "watched_show", "score", "developer_name", "badge", "price", "duration", "uri", "link", "url", "act_url"):
                    v = row.get(ek)
                    if isinstance(v, (str, int, float, bool)) and v != "":
                        extra[ek] = v
                    elif isinstance(v, dict) and ek == "watched_show" and v.get("text_large"):
                        extra["watched_text"] = v.get("text_large")
                if isinstance(row.get("owner"), dict) and row["owner"].get("name"):
                    extra["author"] = row["owner"]["name"]

                buckets[bucket].append(
                    {
                        "title": title,
                        "subtitle": subtitle,
                        "href": str(extra.get("link") or extra.get("url") or extra.get("uri") or extra.get("act_url") or ""),
                        "asset_entry": img_entry,
                        "extra": extra,
                        "source_route": route_slug,
                        "source_type": "xhr",
                    }
                )
    return buckets


BILIBILI_VERTICAL_ROUTE_MAP: dict[str, list[str]] = {
    "anime": ["anime", "anime_2", "anime_3"],
    "guochuang": ["guochuang", "guochuang_2", "guochuang_index"],
    "movie": ["movie", "movie_2", "movie_3"],
    "tv": ["tv", "tv_2", "tv_3"],
    "documentary": ["documentary", "documentary_2", "documentary_3"],
    "variety": ["variety", "variety_2", "variety_3"],
    "manga": ["manga", "manga_2", "manga_classify", "manga_ranking", "manga_updates"],
    "live": ["live", "live_2", "live_3"],
    "mall": ["bmall", "show", "show_platform_home"],
    "cheese": ["cheese", "cheese_2", "cheese_category"],
    "game": ["game", "game_2", "game_platform", "game_platform_ranks"],
    "match": ["match_home", "match_home_2", "v_game_match_home"],
    "music": ["music_h5_rank", "music_pc_music_center", "c_music"],
    "opus": ["opus_1131342502318571528", "opus_1131342502318571528_2"],
    "activity": ["blackboard_x_act_list", "blackboard_x_act_list_2"],
    "popular": ["v_popular_all", "v_popular_rank_all"],
}


def compile_catalog(
    capture_dir: pathlib.Path,
    site_dir: pathlib.Path,
    *,
    site_id: str = "",
    max_per_vertical: int = 24,
    max_width: int = 672,
    quality: int = 84,
    vertical_map: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Compile deduplicated XHR + DOM entities and HD local images into site_dir."""
    if max_per_vertical < 0:
        raise ValueError("max_per_vertical must be non-negative (0 means unbounded)")
    routes_dir = capture_dir / "authorized-browser-export" / "routes"
    if not routes_dir.exists():
        raise FileNotFoundError(f"Missing routes dir: {routes_dir}")

    detected_site = site_id or site_dir.name
    vmap = vertical_map
    if vmap is None and detected_site == "bilibili":
        vmap = BILIBILI_VERTICAL_ROUTE_MAP

    asset_index, pool_unique_count = build_asset_index(routes_dir)
    xhr_buckets = _extract_xhr_cards(routes_dir, asset_index)

    # Auto-discover vertical buckets from route files when no explicit map is provided
    if vmap is None:
        auto_map: dict[str, list[str]] = defaultdict(list)
        for df in sorted(routes_dir.glob("*.dom.html")):
            slug = df.name.removesuffix(".dom.html")
            bucket = slug.split("_", 1)[0] or "home"
            if max_per_vertical == 0 or len(auto_map[bucket]) < 3:
                auto_map[bucket].append(slug)
        vmap = dict(auto_map)

    out_static_root = site_dir / "static" / "captured"
    verticals_out: dict[str, list[dict[str, Any]]] = {}
    materialized_files: set[str] = set()

    # Combine XHR + DOM candidates per vertical
    all_verticals = list(vmap.keys())
    for xb in xhr_buckets:
        if xb not in all_verticals and xb in ("live", "game", "ogv", "manga", "mall", "cheese", "creator"):
            all_verticals.append(xb)

    for vname in all_verticals:
        candidates: list[dict[str, Any]] = []
        # 1. Prefer rich structured XHR entities first when available
        if vname in xhr_buckets:
            candidates.extend(xhr_buckets[vname])
        if vname == "anime" and "ogv" in xhr_buckets:
            candidates.extend(xhr_buckets["ogv"])

        # 2. Extract route-scoped DOM cards
        slugs = list(vmap.get(vname, []))
        # Also include prefix matches if exact slugs don't exist
        existing_slugs: list[str] = []
        for s in slugs:
            if (routes_dir / f"{s}.dom.html").exists():
                existing_slugs.append(s)
        if not existing_slugs:
            for p in sorted(routes_dir.glob(f"*{vname}*.dom.html"))[:None if max_per_vertical == 0 else 3]:
                existing_slugs.append(p.name.removesuffix(".dom.html"))

        if max_per_vertical == 0:
            for path in sorted(routes_dir.glob("*.dom.html")):
                slug = path.name.removesuffix(".dom.html")
                if any(slug == prefix or slug.startswith(prefix + "_") for prefix in slugs) and slug not in existing_slugs:
                    existing_slugs.append(slug)

        for slug in existing_slugs:
            dom_path = routes_dir / f"{slug}.dom.html"
            if not dom_path.exists():
                continue
            dom_html = dom_path.read_text(encoding="utf-8", errors="ignore")
            candidates.extend(_extract_dom_cards(dom_html, slug, asset_index))

        # 3. Deduplicate, materialize images, and cap at max_per_vertical
        items_out: list[dict[str, Any]] = []
        seen_titles: set[str] = set()
        seen_shas: set[str] = set()
        v_dir = out_static_root / vname

        for cand in candidates:
            if max_per_vertical and len(items_out) >= max_per_vertical:
                break
            title_norm = re.sub(r"\s+", "", cand["title"]).lower()
            if not title_norm or title_norm in seen_titles:
                continue
            entry = cand["asset_entry"]
            sha = entry.get("sha256") or entry.get("path")
            if sha in seen_shas:
                continue
            fname, dims = materialize_image(
                pathlib.Path(entry["path"]),
                v_dir,
                max_width=max_width,
                quality=quality,
            )
            if not fname:
                continue
            seen_titles.add(title_norm)
            seen_shas.add(sha)
            rel_cover = f"/static/captured/{vname}/{fname}"
            materialized_files.add(rel_cover)
            item_id = hashlib.sha1(f"{vname}:{title_norm}".encode("utf-8")).hexdigest()[:10]
            items_out.append(
                {
                    "id": item_id,
                    "title": cand["title"],
                    "subtitle": cand.get("subtitle") or "",
                    "href": cand.get("href") or "",
                    "cover": rel_cover,
                    "width": dims[0],
                    "height": dims[1],
                    "extra": cand.get("extra") or {},
                    "source_route": cand.get("source_route") or "",
                    "source_type": cand.get("source_type") or "dom",
                }
            )
        if items_out:
            verticals_out[vname] = items_out

    # Summarize captured in-page interactive triggers per route
    in_page_triggers: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ipf in sorted(routes_dir.glob("*.in-page.json")):
        try:
            d = json.loads(ipf.read_text(encoding="utf-8"))
        except Exception:
            continue
        parent = d.get("parent_route_id") or ipf.name.split("_p", 1)[0]
        lbl = (d.get("trigger_label") or "").strip()
        if not lbl:
            continue
        if any(x["trigger_label"] == lbl for x in in_page_triggers[parent]):
            continue
        in_page_triggers[parent].append(
            {
                "trigger_label": lbl[:48],
                "new_labels": [str(x)[:32] for x in (d.get("new_labels") or [])[:8]],
            }
        )

    catalog = {
        "schema_version": 1,
        "site_id": detected_site,
        "stats": {
            "pool_unique_images_indexed": pool_unique_count,
            "verticals_compiled": len(verticals_out),
            "entities_compiled": sum(len(v) for v in verticals_out.values()),
            "unique_assets_materialized": len(materialized_files),
            "in_page_trigger_routes": len(in_page_triggers),
            "per_vertical_counts": {k: len(v) for k, v in verticals_out.items()},
        },
        "verticals": verticals_out,
        "in_page_triggers": dict(in_page_triggers),
    }

    if detected_site == "bilibili":
        from bilibili_capture_catalog import enrich_manga_catalog
        enrich_manga_catalog(routes_dir, catalog["verticals"].get("manga", []))

    out_json = site_dir / "captured_catalog.json"
    out_json.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Web-Anything Capture Utilization Auditor & Catalog Compiler")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_audit = sub.add_parser("audit", help="Audit capture utilization against a target site mirror")
    p_audit.add_argument("--capture-dir", required=True, type=pathlib.Path)
    p_audit.add_argument("--site-dir", required=True, type=pathlib.Path)
    p_audit.add_argument("--site-id", default="")
    p_audit.add_argument("--json-out", type=pathlib.Path, default=None)

    p_comp = sub.add_parser("compile-catalog", help="Compile XHR + DOM + _shared_pool HD assets into captured_catalog.json")
    p_comp.add_argument("--capture-dir", required=True, type=pathlib.Path)
    p_comp.add_argument("--site-dir", required=True, type=pathlib.Path)
    p_comp.add_argument("--site-id", default="")
    p_comp.add_argument("--max-per-vertical", type=int, default=24, help="Entity limit per vertical; 0 includes all candidates")
    p_comp.add_argument("--max-width", type=int, default=672)
    p_comp.add_argument("--quality", type=int, default=84)

    p_video = sub.add_parser("compile-videos", help="Append all captured Bilibili BVIDs and real UP avatars")
    p_video.add_argument("--capture-dir", required=True, type=pathlib.Path)
    p_video.add_argument("--site-dir", required=True, type=pathlib.Path)

    args = parser.parse_args(argv)
    if args.cmd == "compile-videos":
        from bilibili_capture_catalog import compile_videos
        print(json.dumps(compile_videos(args.capture_dir, args.site_dir), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "audit":
        report = audit_capture_utilization(args.capture_dir, args.site_dir, site_id=args.site_id)
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "compile-catalog":
        catalog = compile_catalog(
            args.capture_dir,
            args.site_dir,
            site_id=args.site_id,
            max_per_vertical=args.max_per_vertical,
            max_width=args.max_width,
            quality=args.quality,
        )
        print(json.dumps(catalog["stats"], ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
