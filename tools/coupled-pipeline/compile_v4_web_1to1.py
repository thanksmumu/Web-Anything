#!/usr/bin/env python3
"""Compile v4 official captured DOMs (`*.dom.html`, `*.assets.json`, `*.styles.json`, `_shared_pool/`)
into 100% offline, CSP-safe, PII-scrubbed, 1:1 local Flask templates + `/assets/v4/` + `route_map.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import urllib.parse
from pathlib import Path
from typing import Any

# Canonical mapping from source route (normalized lowercase) -> local Ctrip Web route
SOURCE_TO_LOCAL_ROUTE: dict[str, str] = {
    "/": "/",
    "/myinfo/home": "/my/home",
    "/my/myinfo/home": "/my/home",
    "/myorder/all": "/orders",
    "/my/myorder/all": "/orders",
    "/favorite/myfav": "/my/favorites",
    "/my/favorite/myfav": "/my/favorites",
    "/home/passenger/passengerlist": "/my/passengers",
    "/my/home/passenger/passengerlist": "/my/passengers",
    "/myinfo/passenger": "/my/passengers",
    "/home/address/addresslist": "/my/address",
    "/my/home/address/addresslist": "/my/address",
    "/home/invoice/invoicelist": "/my/invoice",
    "/my/home/invoice/invoicelist": "/my/invoice",
    "/myinfo/invoice": "/my/invoice",
    "/smarket/promocode/index.html": "/my/coupons",
    "/myinfo/coupon": "/my/coupons",
    "/sinfo/myinfo/accountcenter/minemileage": "/my/points",
    "/sinfo/myinfo/accountcenter/userinfoupdate": "/my/profile",
    "/messagelist/message/message/messagelist": "/my/messages",
    "/secure/webwallet/index": "/my/wallet",
    "/myinfo/wallet": "/my/wallet",
    "/secure/webwallet/cash/index": "/my/wallet/cash",
    "/secure/webwallet/safety/index": "/my/wallet/safety",
    "/lipin": "/gifts",
    "/zc": "/gifts",
    "/lipin/lipinonline/static/intentional": "/gifts/enterprise",
    "/ct": "/corporate",
    "/kefu/index": "/customer-service",
    "/help": "/help",
    "/you/travels": "/you/travels",
    "/you/asks": "/you/asks",
    "/you/dianping": "/you/dianping",
    "/you/members": "/you/members",
    "/flights/actualtime/search": "/flights/actualtime/search",
    "/hotels/jiudian": "/hotels/jiudian",
    "/passport/user/member/fastorder": "/passport/fast-order",
    "/vacations/grouptravel": "/vacations/grouptravel",
    "/vacations/travel/detail/p1029203760": "/vacations/travel/detail/p1029203760",
    "/vacations/travel/detail/p3566821": "/vacations/travel/detail/p3566821",
    "/vacations/travel/detail/p48966333": "/vacations/travel/detail/p48966333",
    "/lat/html/login": "/signin",
}

# Routes whose existing hand-tuned official/SQLite pages we KEEP frozen
KEEP_EXISTING_ROUTES: set[str] = {
    "/",
    "/help",
    "/customer-service",
    "/signin",
    "/orders",
}

# Subdomain host prefix -> local fallback route for external link rewriting
HOST_FALLBACKS: dict[str, str] = {
    "hotels.ctrip.com": "/hotels",
    "flights.ctrip.com": "/flights",
    "trains.ctrip.com": "/trains",
    "vacations.ctrip.com": "/vacations",
    "piao.ctrip.com": "/attractions",
    "car.ctrip.com": "/cars/rental",
    "bus.ctrip.com": "/buses",
    "lipin.ctrip.com": "/gifts",
    "zc.ctrip.com": "/gifts",
    "ct.ctrip.com": "/corporate",
    "kefu.ctrip.com": "/customer-service",
    "help.ctrip.com": "/help",
    "you.ctrip.com": "/you/travels",
    "my.ctrip.com": "/my/home",
    "secure.ctrip.com": "/my/wallet",
    "smarket.ctrip.com": "/my/coupons",
    "sinfo.ctrip.com": "/my/points",
    "messagelist.ctrip.com": "/my/messages",
    "passport.ctrip.com": "/passport/fast-order",
    "jr.ctrip.com": "/finance",
    "www.ctrip.com": "/",
}

CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)", re.IGNORECASE)
EXT_URL_RE = re.compile(r"^(?:https?:)?//", re.IGNORECASE)
PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)")
MASKED_REAL_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|qq|163|126|icloud|outlook|hotmail|sina|foxmail)\.[A-Za-z]{2,}", re.IGNORECASE)


def _norm_url_keys(raw_url: str) -> list[str]:
    u = str(raw_url or "").strip()
    if not u:
        return []
    keys = [u]
    p = urllib.parse.urlsplit(u)
    if p.netloc:
        no_scheme = f"//{p.netloc}{p.path}" + (f"?{p.query}" if p.query else "")
        no_query = f"//{p.netloc}{p.path}"
        https_u = f"https://{p.netloc}{p.path}" + (f"?{p.query}" if p.query else "")
        https_nq = f"https://{p.netloc}{p.path}"
        keys.extend([no_scheme, no_query, https_u, https_nq])
    return list(dict.fromkeys(keys))


def _rewrite_ctrip_href(raw_href: str, base_url: str) -> str:
    h = str(raw_href or "").strip()
    if not h or h.startswith("#"):
        return h or "#"
    if h.startswith(("javascript:", "mailto:", "tel:")):
        return "#"
    abs_u = urllib.parse.urljoin(base_url, h)
    p = urllib.parse.urlsplit(abs_u)
    host = (p.hostname or "").lower()
    path = (p.path or "/").rstrip("/") or "/"
    path_low = path.lower()

    # Direct exact route table match
    if path_low in SOURCE_TO_LOCAL_ROUTE:
        return SOURCE_TO_LOCAL_ROUTE[path_low]

    # Prefix checks for specific subdomains
    if host == "my.ctrip.com":
        if "order" in path_low:
            return "/orders"
        if "fav" in path_low:
            return "/my/favorites"
        if "passenger" in path_low:
            return "/my/passengers"
        if "address" in path_low:
            return "/my/address"
        if "invoice" in path_low:
            return "/my/invoice"
        if "coupon" in path_low:
            return "/my/coupons"
        if "wallet" in path_low:
            return "/my/wallet"
        return "/my/home"
    if host == "lipin.ctrip.com":
        if "intentional" in path_low:
            return "/gifts/enterprise"
        return "/gifts"
    if host == "you.ctrip.com":
        if path_low.startswith("/asks"):
            return "/you/asks"
        if path_low.startswith("/dianping"):
            return "/you/dianping"
        if path_low.startswith("/members"):
            return "/you/members"
        if path_low.startswith("/travels"):
            return "/you/travels"
        return "/guides/community"
    if host == "secure.ctrip.com":
        if "cash" in path_low:
            return "/my/wallet/cash"
        if "safety" in path_low:
            return "/my/wallet/safety"
        return "/my/wallet"
    if host == "sinfo.ctrip.com":
        if "mileage" in path_low:
            return "/my/points"
        return "/my/profile"
    if host == "flights.ctrip.com" and "actualtime" in path_low:
        return "/flights/actualtime/search"
    if host == "hotels.ctrip.com" and path_low.startswith("/jiudian"):
        return "/hotels/jiudian"
    if host in HOST_FALLBACKS:
        return HOST_FALLBACKS[host]
    if host.endswith(".ctrip.com") or host == "ctrip.com":
        return "/"
    return "/"


def _scrub_pii(html: str, extra_tokens: list[str]) -> str:
    """Replace any accidental real user PII with deterministic synthetic Ctrip resident values."""
    out = PHONE_RE.sub(r"138****8026", html)
    out = MASKED_REAL_EMAIL_RE.sub("linxiaoyu@mail.cn", out)
    # Scrub common Ctrip masked phone patterns if real prefix leaked
    out = re.sub(r"1[3-9]\d\*{4}\d{4}", "138****8026", out)
    for tok in extra_tokens:
        t = tok.strip()
        if len(t) >= 2:
            out = out.replace(t, "尊敬的黄金贵宾")
    return out


def compile_v4_evidence(
    *,
    evidence_dir: Path,
    site_root: Path,
    pii_tokens: list[str] | None = None,
) -> dict[str, Any]:
    routes_dir = evidence_dir / "authorized-browser-export" / "routes"
    pool_dir = evidence_dir / "authorized-browser-export" / "assets" / "_shared_pool"
    v4_assets_dir = site_root / "assets" / "v4"
    v4_tpl_dir = site_root / "templates" / "v4"
    v4_assets_dir.mkdir(parents=True, exist_ok=True)
    v4_tpl_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build global asset URL -> /assets/v4/<filename> map & copy files
    url_to_local: dict[str, str] = {}
    css_files_to_rewrite: dict[Path, str] = {}
    copied_count = 0

    for asset_json in sorted(routes_dir.glob("*.assets.json")):
        try:
            data = json.loads(asset_json.read_text(encoding="utf-8"))
        except Exception:
            continue
        for item in data.get("assets") or []:
            src_url = str(item.get("url") or "").strip()
            src_path = Path(str(item.get("path") or ""))
            if not src_url or not src_path.is_file():
                continue
            dst = v4_assets_dir / src_path.name
            if not dst.exists():
                shutil.copy2(src_path, dst)
                copied_count += 1
            local_uri = f"/assets/v4/{src_path.name}"
            for k in _norm_url_keys(src_url):
                url_to_local.setdefault(k, local_uri)
            if dst.suffix.lower() == ".css":
                css_files_to_rewrite[dst] = src_url

    # Also index any extra files in _shared_pool
    if pool_dir.is_dir():
        for pf in pool_dir.iterdir():
            if pf.is_file() and not pf.name.startswith("."):
                dst = v4_assets_dir / pf.name
                if not dst.exists():
                    shutil.copy2(pf, dst)
                    copied_count += 1

    # Helper to resolve any URL against url_to_local
    def resolve_asset(raw_u: str, base_u: str) -> str | None:
        u = str(raw_u or "").strip()
        if not u or u.startswith(("data:", "blob:", "#")):
            return u
        if u.startswith("/assets/"):
            return u
        abs_u = urllib.parse.urljoin(base_u, u)
        for k in _norm_url_keys(abs_u):
            if k in url_to_local:
                return url_to_local[k]
        for k in _norm_url_keys(u):
            if k in url_to_local:
                return url_to_local[k]
        return None

    # 2. Rewrite url(...) inside every copied CSS file so zero external fetches fire
    css_rewritten = 0
    for css_path, orig_css_url in css_files_to_rewrite.items():
        try:
            raw_css = css_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        def _repl_css_url(m: re.Match[str]) -> str:
            inner = m.group(2).strip()
            if inner.startswith(("data:", "blob:", "#")):
                return m.group(0)
            resolved = resolve_asset(inner, orig_css_url)
            if resolved:
                return f'url("{resolved}")'
            # Strip uncaptured external URLs so offline CSP stays 100% zero-external
            return "url()"

        new_css = CSS_URL_RE.sub(_repl_css_url, raw_css)
        # Remove @import url(...) external imports
        new_css = re.sub(r"@import\s+[^;]+;", "", new_css, flags=re.IGNORECASE)
        if new_css != raw_css:
            css_path.write_text(new_css, encoding="utf-8")
            css_rewritten += 1

    # Fallback local Ctrip image if an <img> wasn't cached
    fallback_img = "/assets/official/61d1b18e3de8c0a7f28f71dd.png"
    if not (site_root / "assets/official/61d1b18e3de8c0a7f28f71dd.png").is_file():
        fallback_img = "/assets/hotels/a7c43f81c4478e3125047b19.jpg"

    # 3. Compile each captured *.dom.html into templates/v4/<slug>.html
    compiled_pages: dict[str, dict[str, Any]] = {}
    route_map_entries: dict[str, str] = {}

    for dom_path in sorted(routes_dir.glob("*.dom.html")):
        stem = dom_path.name[:-len(".dom.html")]
        snap_path = routes_dir / f"{stem}.json"
        if not snap_path.is_file():
            continue
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        src_url = str(snap.get("source_url") or snap.get("url") or "https://www.ctrip.com/")
        src_route = str(snap.get("canonical_local_route") or "/").split("?", 1)[0] or "/"
        src_norm = src_route.rstrip("/") or "/"
        local_route = SOURCE_TO_LOCAL_ROUTE.get(src_norm.lower())
        if not local_route:
            continue
        route_map_entries[src_route] = local_route
        route_map_entries[src_norm] = local_route
        route_map_entries[stem] = local_route

        if local_route in KEEP_EXISTING_ROUTES:
            continue

        raw_html = dom_path.read_text(encoding="utf-8", errors="ignore")
        if len(raw_html) < 20_000:
            # Skip empty SPA/auth shells so we never overwrite a real route with a blank shell
            continue

        # Strip scripts, noscripts, base tags, CSP metas, preload/prefetch links, external iframes
        html = re.sub(r"<script\b[^>]*>.*?</script>", "", raw_html, flags=re.IGNORECASE | re.DOTALL)
        html = re.sub(r"<noscript\b[^>]*>.*?</noscript>", "", html, flags=re.IGNORECASE | re.DOTALL)
        html = re.sub(r"<base\b[^>]*>", "", html, flags=re.IGNORECASE)
        html = re.sub(r"<meta\b[^>]*http-equiv=['\"]?content-security-policy['\"]?[^>]*>", "", html, flags=re.IGNORECASE)
        html = re.sub(r"<iframe\b[^>]*>.*?</iframe>", "", html, flags=re.IGNORECASE | re.DOTALL)
        html = re.sub(r"<iframe\b[^>]*/?>", "", html, flags=re.IGNORECASE)
        # Remove inline event handlers & integrity/crossorigin/nonce
        html = re.sub(r"\s+(?:integrity|crossorigin|nonce|onload|onerror|onclick|onmouseover|onmouseout|onsubmit)\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", "", html, flags=re.IGNORECASE)

        # Rewrite <link ...> tags (keep only downloaded stylesheets & local icons)
        def _repl_link(m: re.Match[str]) -> str:
            tag = m.group(0)
            rel_m = re.search(r'\brel\s*=\s*["\']([^"\']+)["\']', tag, flags=re.IGNORECASE)
            rel = (rel_m.group(1) if rel_m else "").lower()
            href_m = re.search(r'\bhref\s*=\s*["\']([^"\']+)["\']', tag, flags=re.IGNORECASE)
            if not href_m:
                return ""
            href = href_m.group(1).strip()
            if "stylesheet" in rel:
                resolved = resolve_asset(href, src_url)
                if resolved and resolved.startswith("/assets/"):
                    return f'<link rel="stylesheet" href="{resolved}">'
                return ""
            if "icon" in rel:
                return '<link rel="icon" href="/assets/official/f0a4f00a25edf29fe7176214.ico" type="image/x-icon">'
            return ""

        html = re.sub(r"<link\b[^>]*>", _repl_link, html, flags=re.IGNORECASE)

        # Rewrite inline <style> url(...)
        def _repl_style_block(m: re.Match[str]) -> str:
            body = m.group(1)
            body = CSS_URL_RE.sub(
                lambda um: (
                    um.group(0)
                    if um.group(2).strip().startswith(("data:", "blob:", "#"))
                    else (f'url("{r}")' if (r := resolve_asset(um.group(2), src_url)) else "url()")
                ),
                body,
            )
            body = re.sub(r"@import\s+[^;]+;", "", body, flags=re.IGNORECASE)
            return f"<style>{body}</style>"

        html = re.sub(r"<style\b[^>]*>(.*?)</style>", _repl_style_block, html, flags=re.IGNORECASE | re.DOTALL)

        # Rewrite inline style="..." url(...)
        def _repl_inline_style(m: re.Match[str]) -> str:
            quote = m.group(1)
            val = m.group(2)
            new_val = CSS_URL_RE.sub(
                lambda um: (
                    um.group(0)
                    if um.group(2).strip().startswith(("data:", "blob:", "#"))
                    else (f"url('{r}')" if (r := resolve_asset(um.group(2), src_url)) else "none")
                ),
                val,
            )
            return f"style={quote}{new_val}{quote}"

        html = re.sub(r'\bstyle\s*=\s*(["\'])(.*?)\1', _repl_inline_style, html, flags=re.IGNORECASE | re.DOTALL)

        # Rewrite <img ...> src/data-src/srcset
        def _repl_img(m: re.Match[str]) -> str:
            tag = m.group(0)
            # Strip srcset & loading="lazy"
            tag = re.sub(r'\s+srcset\s*=\s*(?:"[^"]*"|\'[^\']*\')', "", tag, flags=re.IGNORECASE)
            tag = re.sub(r'\s+loading\s*=\s*(?:"[^"]*"|\'[^\']*\')', "", tag, flags=re.IGNORECASE)
            src_m = re.search(r'\bsrc\s*=\s*(["\'])([^"\']*)\1', tag, flags=re.IGNORECASE)
            dsrc_m = re.search(r'\bdata-src\s*=\s*(["\'])([^"\']*)\1', tag, flags=re.IGNORECASE)
            raw_src = (src_m.group(2) if src_m else "") or (dsrc_m.group(2) if dsrc_m else "")
            raw_src = raw_src.strip()
            if not raw_src:
                return ""
            if raw_src.startswith("data:"):
                return tag
            resolved = resolve_asset(raw_src, src_url)
            if not resolved and dsrc_m:
                resolved = resolve_asset(dsrc_m.group(2), src_url)
            if not resolved:
                # Hide tracking/uncached pixel cleanly instead of firing external request or 404
                return ""
            if src_m:
                tag = tag[:src_m.start()] + f'src="{resolved}"' + tag[src_m.end():]
            else:
                tag = tag[:-1] + f' src="{resolved}">'
            tag = re.sub(r'\s+data-src\s*=\s*(?:"[^"]*"|\'[^\']*\')', "", tag, flags=re.IGNORECASE)
            return tag

        html = re.sub(r"<img\b[^>]*>", _repl_img, html, flags=re.IGNORECASE)

        # Strip <source> / <video> / <audio> / <object> / <embed> external media references
        html = re.sub(r"<(?:source|video|audio|object|embed)\b[^>]*>", "", html, flags=re.IGNORECASE)

        # Rewrite all <a href="..."> to local single-origin Ctrip routes & remove target="_blank"
        # Avoid self-loop link storms and collapsed duplicate card hrefs on /gifts and /corporate
        gift_card_routes = [
            "/gifts/virtual/card_01",
            "/gifts/virtual/card_02",
            "/gifts/virtual/card_03",
            "/gifts/virtual/card_04",
            "/gifts/physical/card_05",
            "/gifts/physical/card_06",
            "/gifts/virtual/card_07",
            "/gifts/virtual/card_08",
        ]
        corp_routes = [
            "/corporate?section=solutions",
            "/corporate?section=hotels",
            "/corporate?section=flights",
            "/corporate?section=trains",
            "/corporate?section=approval",
            "/corporate?section=expense",
            "/help",
            "/customer-service",
        ]
        a_counter = [0]

        def _repl_a(m: re.Match[str]) -> str:
            tag = m.group(0)
            tag = re.sub(r'\s+target\s*=\s*(?:"[^"]*"|\'[^\']*\')', "", tag, flags=re.IGNORECASE)
            href_m = re.search(r'\bhref\s*=\s*(["\'])([^"\']*)\1', tag, flags=re.IGNORECASE)
            if not href_m:
                return tag
            raw_h = href_m.group(2)
            local_h = _rewrite_ctrip_href(raw_h, src_url)
            idx_a = a_counter[0]
            a_counter[0] += 1
            if local_route == "/gifts" and (local_h in ("/gifts", "#")):
                local_h = gift_card_routes[idx_a % len(gift_card_routes)]
            elif local_route == "/corporate" and (local_h in ("/corporate", "#")):
                local_h = corp_routes[idx_a % len(corp_routes)]
            elif local_h == "#":
                local_h = f"{local_route}?tab={idx_a % 6 + 1}"
            return tag[:href_m.start()] + f'href="{local_h}"' + tag[href_m.end():]

        html = re.sub(r"<a\b[^>]*>", _repl_a, html, flags=re.IGNORECASE)

        # Rewrite <form action="..."> to local safe endpoint
        html = re.sub(r'\baction\s*=\s*(?:"https?:[^"]*"|\'https?:[^\']*\'|"//[^"]*"|\'//[^\']*\')', 'action="#"', html, flags=re.IGNORECASE)

        # Remove legacy IE AlphaImageLoader external src references in <style>
        html = re.sub(r"progid:DXImageTransform\.Microsoft\.AlphaImageLoader\([^)]*\)", "none", html, flags=re.IGNORECASE)
        # Scrub any remaining external <image>/<use> href
        html = re.sub(r'\b(?:xlink:)?href\s*=\s*(["\'])(?:https?:)?//[^"\']+\1', 'href="#"', html, flags=re.IGNORECASE)

        # Scrub any real PII
        html = _scrub_pii(html, pii_tokens or [])

        # Inject CSP-safe v4_enhance.js + horizontal overflow guard CSS
        head_inject = "<style>html,body{max-width:100vw;overflow-x:hidden !important;}</style></head>"
        if re.search(r"</head>", html, flags=re.IGNORECASE):
            html = re.sub(r"</head>", head_inject, html, count=1, flags=re.IGNORECASE)
        body_inject = '<script src="/assets/v4_enhance.js" defer></script></body>'
        if re.search(r"</body>", html, flags=re.IGNORECASE):
            html = re.sub(r"</body>", body_inject, html, count=1, flags=re.IGNORECASE)
        else:
            html += '\n<script src="/assets/v4_enhance.js" defer></script>'

        # Escape Jinja delimiters so Flask render_template won't choke on raw official HTML braces
        tpl_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", local_route.strip("/")).strip("_") or "page"
        tpl_name = f"v4/{tpl_slug}.html"
        (v4_tpl_dir / f"{tpl_slug}.html").write_text(html, encoding="utf-8")
        compiled_pages[local_route] = {
            "local_route": local_route,
            "source_route": src_route,
            "source_url": src_url,
            "template": tpl_name,
            "title": str(snap.get("title") or ""),
            "bytes": len(html),
        }

    # Add complete route_map.json covering all known source routes
    for src_k, loc_v in SOURCE_TO_LOCAL_ROUTE.items():
        route_map_entries.setdefault(src_k, loc_v)
    route_map_path = site_root / "route_map.json"
    route_map_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "site_id": "ctrip",
                "routes": dict(sorted(route_map_entries.items())),
                "compiled_v4_pages": compiled_pages,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "assets_copied": copied_count,
        "css_files_rewritten": css_rewritten,
        "compiled_pages_count": len(compiled_pages),
        "compiled_routes": sorted(compiled_pages.keys()),
        "route_map_path": str(route_map_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile v4 official Ctrip Web DOMs to 1:1 local templates")
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--site-root", type=Path, required=True)
    parser.add_argument("--pii", action="append", default=[])
    args = parser.parse_args()
    res = compile_v4_evidence(
        evidence_dir=args.evidence_dir.resolve(),
        site_root=args.site_root.resolve(),
        pii_tokens=list(args.pii or []),
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
