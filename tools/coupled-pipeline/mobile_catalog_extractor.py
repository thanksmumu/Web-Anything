#!/usr/bin/env python3
"""Mobile-Only Structured Catalog & Media Extractor (0-Web-XHR).

Ingests a mobile capture directory (`deep_capture/*.xml` + `*.png` + optional `capture_index.json`
or `ui_trees/*.xml` + `screenshots/*.png`) and deterministically reconstructs a structured
`mobile_contract.json` + clean square cropped product thumbnails (`assets/cropped/*.png`) directly
from Android `uiautomator` XML trees and screenshots:
  - Stores (`name`, `store_code`, `distance`, `address`, `hours`, `tags`, `is_selected`)
  - Categories (left-rail `tv_menu_name` / sidebar tabs + optional promo badges)
  - Products (`name`, `category`, `promo_price`, `original_price`, `badge`, `tags`, `desc`,
    `image_bounds`, `has_overlay_badge`, `cropped_asset`)
  - Multi-group SKU matrices from React Native / custom-engine `content-desc` / `text`
    (`杯型`, `温度`, `咖啡豆`, `咖啡浓度`, `糖度`, price deltas `+¥3`, pricing formula string)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any
import xml.etree.ElementTree as ET

from PIL import Image


BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")
PRICE_DELTA_RE = re.compile(r"[+＋]\s*[¥￥$£€]?\s*(\d+(?:\.\d+)?)")
PRICE_NUM_RE = re.compile(r"[¥￥$£€]?\s*(\d+(?:\.\d+)?)")
HOURS_RE = re.compile(r"\b(\d{1,2}:\d{2}\s*[-~～]\s*\d{1,2}:\d{2})\b")
DISTANCE_RE = re.compile(r"(?:距您\s*)?(\d+(?:\.\d+)?\s*(?:km|m|公里|米))", re.IGNORECASE)
STORE_CODE_RE = re.compile(r"\((No\.\s*\d+)\)", re.IGNORECASE)
VOLUME_RE = re.compile(r"(约\s*\d+\s*m[lL]|\d+\s*m[lL])")

SKU_GROUP_NAMES = (
    "杯型",
    "温度",
    "咖啡豆",
    "咖啡浓度",
    "糖度",
    "甜度",
    "冰度",
    "奶基底",
    "奶类",
    "奶油",
    "加料",
    "小料",
    "份量",
    "规格",
    "口味",
    "配料",
    "Size",
    "Temp",
    "Temperature",
    "Beans",
    "Strength",
    "Sweetness",
    "Sugar",
    "Milk",
    "Toppings",
)
SKU_GROUP_PREFIX_RE = re.compile(
    r"^(?:(?P<sel>当前选择|已选中|未选中|Selected)\s+)?(?P<group>"
    + "|".join(re.escape(g) for g in SKU_GROUP_NAMES)
    + r")\s+(?P<option>.+)$",
    re.IGNORECASE,
)
PRICE_FORMULA_RE = re.compile(r"(?:价格明细\s*)?(?P<title>[^¥￥$£€+\n]{2,40})[¥￥$£€]\s*\d+(?:\.\d+)?\s*\+")
BADGE_LABEL_RE = re.compile(
    r"(首杯价|一口价|特惠|预估到手|新人专享价|限时价|会员价|秒杀价|直降|折扣价|优惠价|爆款价|立减)",
    re.IGNORECASE,
)


def _parse_bounds(raw: str) -> list[int] | None:
    m = BOUNDS_RE.match(raw or "")
    if not m:
        return None
    x1, y1, x2, y2 = map(int, m.groups())
    if x2 <= x1 or y2 <= y1:
        return None
    return [x1, y1, x2, y2]


def _bounds_overlap(a: list[int], b: list[int]) -> bool:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    return ix2 > ix1 and iy2 > iy1


def _to_float(raw: str | None) -> float | None:
    if not raw:
        return None
    m = PRICE_NUM_RE.search(str(raw))
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def _safe_slug(name: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "_", (name or "").strip()).strip("_")
    h = hashlib.sha1((name or "item").encode("utf-8")).hexdigest()[:8]
    ascii_part = re.sub(r"[^0-9A-Za-z]+", "_", cleaned).strip("_").lower()
    return f"{ascii_part[:24]}_{h}" if ascii_part else f"item_{h}"


def _clean_text(s: str | None) -> str:
    return re.sub(r"[\u200b\u200c\u200d\ufeff]+", "", (s or "")).strip()


# ---------------------------------------------------------------------------
# 1. Stores Extraction
# ---------------------------------------------------------------------------

def extract_stores_from_xml(root: ET.Element, *, source_slug: str = "") -> list[dict[str, Any]]:
    """Extract structured store records from Android XML (RN store cards + header store bar)."""
    stores: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    # Pass A: Rich React Native store cards (e.g. store_selector.xml ViewGroup content-desc)
    for node in root.iter("node"):
        desc = _clean_text(node.attrib.get("content-desc"))
        if not desc or len(desc) < 12:
            continue
        if not (DISTANCE_RE.search(desc) and (HOURS_RE.search(desc) or STORE_CODE_RE.search(desc) or "店" in desc)):
            continue
        bounds = _parse_bounds(node.attrib.get("bounds", ""))
        parts = [p.strip() for p in re.split(r"[，,]", desc) if p.strip()]
        if not parts:
            continue
        raw_name = parts[0]
        code_m = STORE_CODE_RE.search(raw_name)
        store_code = code_m.group(1) if code_m else ""
        clean_name = STORE_CODE_RE.sub("", raw_name).strip()
        is_selected = any("当前选择" in p or "已选中" in p for p in parts)
        hours_m = HOURS_RE.search(desc)
        hours = hours_m.group(1).replace(" ", "") if hours_m else ""
        dist_m = DISTANCE_RE.search(desc)
        distance = dist_m.group(1).replace(" ", "") if dist_m else ""

        # Address is typically the segment right after distance or containing street/building markers
        address = ""
        for idx, p in enumerate(parts[1:], 1):
            if DISTANCE_RE.search(p):
                if idx + 1 < len(parts) and not HOURS_RE.search(parts[idx + 1]):
                    address = parts[idx + 1]
                break
        if not address:
            for p in parts[1:]:
                if any(k in p for k in ("路", "街", "号", "区", "大厦", "广场", "层", "室", "底商", "St", "Ave", "Rd")):
                    address = p
                    break

        # Extract child pill tags inside the store card (e.g. '100%冷链鲜奶', '鲜果每日鲜切', 'Luckin Lab')
        tags: list[str] = []
        for sub in node.iter("node"):
            if sub is node:
                continue
            st = _clean_text(sub.attrib.get("text"))
            if not st or st == raw_name or st == clean_name or st == "当前选择" or st == hours:
                continue
            if DISTANCE_RE.search(st) or "|" in st or (address and address in st):
                continue
            if 2 <= len(st) <= 18 and st not in tags:
                tags.append(st)

        norm_key = clean_name.lower()
        if clean_name and norm_key not in seen_names:
            seen_names.add(norm_key)
            stores.append(
                {
                    "name": clean_name,
                    "full_name": raw_name,
                    "store_code": store_code,
                    "distance": distance,
                    "address": address,
                    "hours": hours,
                    "tags": tags,
                    "is_selected": is_selected,
                    "bounds": bounds,
                    "source_screen": source_slug,
                }
            )

    # Pass B: Header store bar fallback (e.g. menu_main.xml tv_store_detail_store_name + store_distance)
    hdr_name = ""
    hdr_dist = ""
    for node in root.iter("node"):
        rid = (node.attrib.get("resource-id") or "").split("/")[-1].lower()
        txt = _clean_text(node.attrib.get("text"))
        if not txt:
            continue
        if any(k in rid for k in ("store_name", "shop_name")) and not hdr_name:
            hdr_name = txt
        elif "store_distance" in rid or ("distance" in rid and DISTANCE_RE.search(txt)):
            dm = DISTANCE_RE.search(txt)
            hdr_dist = dm.group(1).replace(" ", "") if dm else txt.replace(">", "").strip()
    if hdr_name and hdr_name.lower() not in seen_names:
        stores.append(
            {
                "name": hdr_name,
                "full_name": hdr_name,
                "store_code": "",
                "distance": hdr_dist,
                "address": "",
                "hours": "",
                "tags": [],
                "is_selected": True,
                "bounds": None,
                "source_screen": source_slug,
            }
        )

    return stores


# ---------------------------------------------------------------------------
# 2. Categories Extraction (Left-Rail Sidebar)
# ---------------------------------------------------------------------------

def extract_categories_from_xml(root: ET.Element, *, screen_w: int = 1080) -> list[dict[str, Any]]:
    """Extract ordered left-rail menu categories (e.g. `tv_menu_name` + optional promo badge)."""
    categories: list[dict[str, Any]] = []
    seen: set[str] = set()

    # Pass A: Structured menu rail items (`cl_menu` / `tv_menu_name`)
    for node in root.iter("node"):
        rid = (node.attrib.get("resource-id") or "").split("/")[-1]
        if rid == "cl_menu":
            name = ""
            badge = ""
            selected = False
            bounds = _parse_bounds(node.attrib.get("bounds", ""))
            for sub in node.iter("node"):
                srid = (sub.attrib.get("resource-id") or "").split("/")[-1]
                stxt = _clean_text(sub.attrib.get("text"))
                if srid == "tv_menu_name" and stxt:
                    name = stxt
                elif srid == "tv_menu_icon" and stxt:
                    badge = stxt
                elif srid == "iv_menu_indicator":
                    selected = True
                if sub.attrib.get("selected") == "true":
                    selected = True
            if name and name not in seen:
                seen.add(name)
                categories.append(
                    {
                        "name": name,
                        "badge": badge,
                        "selected": selected,
                        "bounds": bounds,
                    }
                )

    # Pass B: Direct `tv_menu_name` nodes if not wrapped in `cl_menu`
    if not categories:
        for node in root.iter("node"):
            rid = (node.attrib.get("resource-id") or "").split("/")[-1].lower()
            txt = _clean_text(node.attrib.get("text"))
            if not txt:
                continue
            bounds = _parse_bounds(node.attrib.get("bounds", ""))
            if "menu_name" in rid or "category_name" in rid:
                if txt not in seen:
                    seen.add(txt)
                    categories.append(
                        {
                            "name": txt,
                            "badge": "",
                            "selected": node.attrib.get("selected") == "true",
                            "bounds": bounds,
                        }
                    )

    # Pass C: Generic narrow left-rail fallback (requires an actual left-rail RecyclerView/ScrollView
    # container occupying <= 30% width and >= 35% height, so non-menu screens never false-trigger)
    if not categories:
        rail_cands: list[tuple[int, str, list[int], bool]] = []
        for container in root.iter("node"):
            c_cls = (container.attrib.get("class") or "").split(".")[-1]
            if not any(k in c_cls for k in ("RecyclerView", "ListView", "ScrollView")):
                continue
            cb = _parse_bounds(container.attrib.get("bounds", ""))
            if not cb:
                continue
            cw, ch = cb[2] - cb[0], cb[3] - cb[1]
            if cb[2] > int(screen_w * 0.32) or ch < 700 or cw < 100:
                continue
            for node in container.iter("node"):
                cls = (node.attrib.get("class") or "").split(".")[-1]
                if "TextView" not in cls:
                    continue
                txt = _clean_text(node.attrib.get("text"))
                bounds = _parse_bounds(node.attrib.get("bounds", ""))
                if not txt or not bounds or not (2 <= len(txt) <= 12):
                    continue
                if txt not in seen and not PRICE_NUM_RE.fullmatch(txt) and not HOURS_RE.search(txt):
                    seen.add(txt)
                    rail_cands.append((bounds[1], txt, bounds, node.attrib.get("selected") == "true"))
        if len(rail_cands) >= 3:
            rail_cands.sort(key=lambda x: x[0])
            for _, txt, bounds, sel in rail_cands:
                categories.append({"name": txt, "badge": "", "selected": sel, "bounds": bounds})

    return categories


# ---------------------------------------------------------------------------
# 3. Products Extraction & Overlay Badge Detection
# ---------------------------------------------------------------------------

def _parse_product_card(card: ET.Element, *, active_category: str, source_slug: str) -> dict[str, Any] | None:
    name = ""
    desc = ""
    promo_price = ""
    original_price = ""
    badge = ""
    tags: list[str] = []
    image_bounds: list[int] | None = None
    overlay_badge_bounds: list[int] | None = None
    has_overlay_badge = False

    # First locate product name & primary thumbnail ImageView
    price_tokens: list[tuple[int, int, str, str, str]] = []  # (y1, x1, rid, text, desc)
    tag_layout_ids: set[int] = set()
    for sub in card.iter("node"):
        srid = (sub.attrib.get("resource-id") or "").split("/")[-1]
        if srid == "name_tag_layout":
            for tnode in sub.iter("node"):
                if tnode is not sub:
                    tag_layout_ids.add(id(tnode))

    for sub in card.iter("node"):
        srid = (sub.attrib.get("resource-id") or "").split("/")[-1]
        srid_l = srid.lower()
        cls = (sub.attrib.get("class") or "").split(".")[-1]
        stxt = _clean_text(sub.attrib.get("text"))
        sdesc = _clean_text(sub.attrib.get("content-desc"))
        b = _parse_bounds(sub.attrib.get("bounds", ""))

        if srid in ("tv_product_name", "package_name") or (not name and "product_name" in srid_l and stxt):
            name = stxt
        elif srid in ("desc", "tvSecondKillDesc", "package_desc") and stxt:
            if not desc:
                desc = stxt
        elif srid == "tv_second_kind_package" and stxt:
            if stxt not in tags:
                tags.append(stxt)
        elif id(sub) in tag_layout_ids and stxt:
            if stxt not in tags:
                tags.append(stxt)
        elif srid == "icon_image" and b:
            image_bounds = b
        elif ("righttoptag" in srid_l or "top_tag" in srid_l or "corner_tag" in srid_l) and b:
            overlay_badge_bounds = b
            has_overlay_badge = True
        elif srid == "package_price" and stxt:
            pm = PRICE_NUM_RE.search(stxt)
            if pm:
                promo_price = pm.group(1)
            bm = BADGE_LABEL_RE.search(stxt)
            if bm:
                badge = bm.group(0)
        elif "TextView" in cls and stxt and b:
            price_tokens.append((b[1], b[0], srid, stxt, sdesc))

    if not name:
        return None

    # Detect fallback ImageView if `icon_image` resource-id wasn't present (generic app support)
    if image_bounds is None:
        best_img: tuple[int, list[int]] | None = None
        for sub in card.iter("node"):
            cls = (sub.attrib.get("class") or "").split(".")[-1]
            srid_l = (sub.attrib.get("resource-id") or "").split("/")[-1].lower()
            if "ImageView" not in cls or "shade" in srid_l or "tag" in srid_l:
                continue
            b = _parse_bounds(sub.attrib.get("bounds", ""))
            if not b:
                continue
            w, h = b[2] - b[0], b[3] - b[1]
            if w >= 96 and h >= 96:
                area = w * h
                if best_img is None or area > best_img[0]:
                    best_img = (area, b)
        if best_img is not None:
            image_bounds = best_img[1]

    # Check if any small promo badge overlaps the product image bounds (even without rightTopTag rid)
    if image_bounds and not has_overlay_badge:
        img_w = image_bounds[2] - image_bounds[0]
        img_h = image_bounds[3] - image_bounds[1]
        for sub in card.iter("node"):
            srid_l = (sub.attrib.get("resource-id") or "").split("/")[-1].lower()
            if srid_l in ("icon_image", "icon_shade") or not srid_l:
                continue
            if not any(k in srid_l for k in ("tag", "badge", "ribbon", "label", "mark")):
                continue
            b = _parse_bounds(sub.attrib.get("bounds", ""))
            if not b:
                continue
            bw, bh = b[2] - b[0], b[3] - b[1]
            if bw < img_w * 0.7 and bh < img_h * 0.5 and _bounds_overlap(image_bounds, b):
                overlay_badge_bounds = b
                has_overlay_badge = True
                break

    # Extract promo_price, badge, original_price from bottom-area TextViews (ignoring far-right cart qty steppers)
    name_y = 0
    for y1, _x1, srid, stxt, _sdesc in price_tokens:
        if stxt == name:
            name_y = y1
            break
    price_tokens.sort(key=lambda t: (t[0] // 24, t[1]))
    currency_rows: set[int] = {
        y1 // 24 for y1, _x1, _srid, stxt, _sdesc in price_tokens if stxt in ("¥", "￥", "$", "£", "€")
    }
    # Pass 1: high-confidence explicit price nodes (`content-desc` ending in 元, or ¥-prefixed, or right next to ¥)
    for y1, x1, srid, stxt, sdesc in price_tokens:
        if y1 < name_y or stxt == name or stxt == desc or stxt in tags:
            continue
        if stxt in ("¥", "￥", "$", "£", "€"):
            continue
        if sdesc.endswith("元") and re.fullmatch(r"\d+(?:\.\d+)?", stxt):
            promo_price = stxt
            continue
        if BADGE_LABEL_RE.search(stxt) and len(stxt) <= 12:
            if not badge:
                badge = stxt
            continue
        m_yuan = re.fullmatch(r"[¥￥$£€]\s*(\d+(?:\.\d+)?)", stxt)
        if m_yuan:
            val = m_yuan.group(1)
            if not promo_price:
                promo_price = val
            elif not original_price and val != promo_price:
                original_price = val
            continue
    # Pass 2: bare numeric tokens on the currency row (excluding far-right qty stepper x1 >= 800 & qty resource-ids)
    for y1, x1, srid, stxt, sdesc in price_tokens:
        if y1 < name_y or stxt == name or stxt == desc or stxt in tags:
            continue
        if x1 >= 800 or any(k in srid.lower() for k in ("count", "num", "qty", "cart")):
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", stxt) and ((y1 // 24) in currency_rows or not currency_rows):
            if not promo_price:
                promo_price = stxt
            elif not original_price and stxt != promo_price:
                original_price = stxt

    # Ensure promo_price <= original_price when both exist
    p_num = _to_float(promo_price)
    o_num = _to_float(original_price)
    if p_num is not None and o_num is not None and p_num > o_num:
        promo_price, original_price = original_price, promo_price
        p_num, o_num = o_num, p_num

    return {
        "name": name,
        "category": active_category,
        "promo_price": promo_price,
        "promo_price_num": p_num,
        "original_price": original_price,
        "original_price_num": o_num,
        "badge": badge,
        "tags": tags,
        "desc": desc,
        "image_bounds": image_bounds,
        "overlay_badge_bounds": overlay_badge_bounds,
        "has_overlay_badge": has_overlay_badge,
        "source_screen": source_slug,
    }


def extract_products_from_xml(root: ET.Element, *, source_slug: str = "") -> list[dict[str, Any]]:
    """Extract structured product cards from vertical catalog RecyclerViews/lists."""
    products: list[dict[str, Any]] = []
    active_category = ""

    # Locate active category from selected sidebar item if present
    for cat in extract_categories_from_xml(root):
        if cat.get("selected"):
            active_category = cat["name"]
            break

    # Pass A: Structured `rv_goods` RecyclerView children
    rv_goods_nodes = [
        n for n in root.iter("node")
        if (n.attrib.get("resource-id") or "").split("/")[-1] in ("rv_goods", "rv_products", "product_list")
    ]
    for rv in rv_goods_nodes:
        for child in list(rv):
            if child.tag != "node":
                continue
            # Check if this child is a category header (`kind_name`)
            hdr = None
            for sub in child.iter("node"):
                if (sub.attrib.get("resource-id") or "").split("/")[-1] == "kind_name":
                    t = _clean_text(sub.attrib.get("text"))
                    if t:
                        hdr = t
                        break
            if hdr:
                active_category = hdr
                continue
            prod = _parse_product_card(child, active_category=active_category, source_slug=source_slug)
            if prod:
                products.append(prod)

    # Pass B: Fallback for generic XMLs where product cards are not inside `rv_goods`
    if not products:
        parent_map = {c: p for p in root.iter("node") for c in list(p)}
        seen_cards: set[int] = set()
        for node in root.iter("node"):
            rid = (node.attrib.get("resource-id") or "").split("/")[-1]
            if rid in ("tv_product_name", "package_name"):
                card = parent_map.get(node)
                if card is not None and id(card) not in seen_cards:
                    seen_cards.add(id(card))
                    prod = _parse_product_card(card, active_category=active_category, source_slug=source_slug)
                    if prod:
                        products.append(prod)

    return products


# ---------------------------------------------------------------------------
# 4. Multi-Group SKU Matrix Extraction (React Native `content-desc` / `text`)
# ---------------------------------------------------------------------------

def extract_sku_matrix_from_xml(root: ET.Element, *, source_slug: str = "") -> dict[str, Any] | None:
    """Extract multi-group SKU options, price deltas (`+¥3`), and pricing formula from RN XML."""
    sku_groups: dict[str, list[dict[str, Any]]] = {}
    seen_opt: dict[str, set[str]] = {}
    pricing_formula = ""
    title = ""
    promo_price = ""
    original_price = ""
    summary_price_desc = ""

    for node in root.iter("node"):
        desc = _clean_text(node.attrib.get("content-desc"))
        txt = _clean_text(node.attrib.get("text"))
        bounds = _parse_bounds(node.attrib.get("bounds", ""))

        # Pricing formula line: `价格明细 生椰拿铁（原创）¥20+大杯¥0+...`
        for cand in (desc, txt):
            if "价格明细" in cand or ("+" in cand and "¥" in cand and len(cand) >= 18):
                if not pricing_formula or (cand.startswith("价格明细") and not pricing_formula.startswith("价格明细")):
                    pricing_formula = cand
                fm = PRICE_FORMULA_RE.search(cand)
                if fm and not title:
                    title = fm.group("title").strip()

        # Summary promo price line (`首杯价 ¥9.9`)
        if desc and BADGE_LABEL_RE.search(desc) and PRICE_NUM_RE.search(desc):
            summary_price_desc = desc
            pm = PRICE_NUM_RE.search(desc)
            if pm:
                promo_price = pm.group(1)

        # Multi-group SKU option chips in RN `content-desc`
        if desc:
            m = SKU_GROUP_PREFIX_RE.match(desc)
            if m:
                sel_tok = (m.group("sel") or "").strip()
                selected = sel_tok in ("当前选择", "已选中", "Selected") or node.attrib.get("selected") == "true"
                group = m.group("group").strip()
                raw_opt = m.group("option").strip()
                delta_m = PRICE_DELTA_RE.search(raw_opt)
                price_delta = float(delta_m.group(1)) if delta_m else 0.0
                vol_m = VOLUME_RE.search(raw_opt)
                volume = vol_m.group(1).replace(" ", "") if vol_m else ""
                # Concise primary label (first token before volume/flavor note)
                primary_lbl = raw_opt.split(" ", 1)[0].strip()

                g_seen = seen_opt.setdefault(group, set())
                if raw_opt not in g_seen:
                    g_seen.add(raw_opt)
                    sku_groups.setdefault(group, []).append(
                        {
                            "option": raw_opt,
                            "label": primary_lbl,
                            "selected": selected,
                            "price_delta": price_delta,
                            "volume": volume,
                            "bounds": bounds,
                        }
                    )

    if not sku_groups and not pricing_formula:
        return None

    # Extract title fallback from upper-mid TextView (y in 450..800) if formula omitted it
    if not title:
        for node in root.iter("node"):
            cls = (node.attrib.get("class") or "").split(".")[-1]
            txt = _clean_text(node.attrib.get("text"))
            b = _parse_bounds(node.attrib.get("bounds", ""))
            if "TextView" in cls and txt and b and 450 <= b[1] <= 820 and (b[3] - b[1]) >= 55 and len(txt) <= 24:
                title = txt
                break

    # Extract original price from bottom summary bar (y >= 1950)
    for node in root.iter("node"):
        txt = _clean_text(node.attrib.get("text"))
        b = _parse_bounds(node.attrib.get("bounds", ""))
        if not txt or not b or b[1] < 1950:
            continue
        m_orig = re.fullmatch(r"[¥￥$£€]\s*(\d+(?:\.\d+)?)", txt)
        if m_orig and m_orig.group(1) != promo_price:
            original_price = m_orig.group(1)
            break

    # Compute total extra delta from currently selected options
    selected_delta = round(
        sum(
            float(opt.get("price_delta") or 0.0)
            for opts in sku_groups.values()
            for opt in opts
            if opt.get("selected")
        ),
        2,
    )

    return {
        "product_name": title,
        "source_screen": source_slug,
        "pricing_formula": pricing_formula,
        "summary_price_desc": summary_price_desc,
        "promo_price": promo_price,
        "promo_price_num": _to_float(promo_price),
        "original_price": original_price,
        "original_price_num": _to_float(original_price),
        "selected_delta": selected_delta,
        "group_count": len(sku_groups),
        "option_count": sum(len(v) for v in sku_groups.values()),
        "groups": sku_groups,
    }


# ---------------------------------------------------------------------------
# 5. Clean Square Product Thumbnail Cropper
# ---------------------------------------------------------------------------

def crop_product_thumbnail(
    png_path: Path,
    bounds: list[int] | None,
    out_path: Path,
    *,
    force_square: bool = True,
) -> dict[str, Any] | None:
    """Crop a clean square product thumbnail from `png_path` using XML `ImageView` bounds."""
    if not png_path or not png_path.is_file() or not bounds or len(bounds) != 4:
        return None
    x1, y1, x2, y2 = [int(v) for v in bounds]
    with Image.open(png_path).convert("RGB") as im:
        iw, ih = im.size
        cx1 = max(0, min(iw - 1, x1))
        cy1 = max(0, min(ih - 1, y1))
        cx2 = max(cx1 + 1, min(iw, x2))
        cy2 = max(cy1 + 1, min(ih, y2))
        cw, ch = cx2 - cx1, cy2 - cy1
        if cw < 48 or ch < 48:
            return None
        if force_square and cw != ch:
            side = min(cw, ch)
            # For wide combo banner cards (cw > ch * 1.4), take the left-aligned product visual square;
            # otherwise center-crop to exact square.
            if cw > ch * 1.4:
                sq_x1 = cx1
                sq_y1 = cy1
            else:
                sq_x1 = cx1 + (cw - side) // 2
                sq_y1 = cy1 + (ch - side) // 2
            cx1, cy1, cx2, cy2 = sq_x1, sq_y1, sq_x1 + side, sq_y1 + side
        cropped = im.crop((cx1, cy1, cx2, cy2))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(out_path, format="PNG")
        return {
            "path": str(out_path),
            "width": cropped.width,
            "height": cropped.height,
            "crop_bounds": [cx1, cy1, cx2, cy2],
        }


# ---------------------------------------------------------------------------
# 6. Directory Orchestrator -> `mobile_contract.json`
# ---------------------------------------------------------------------------

def _discover_xml_png_pairs(capture_dir: Path) -> list[dict[str, Any]]:
    """Discover `(slug, xml_path, png_path, activity)` pairs from `capture_index.json` or raw XML/PNG files."""
    pairs: list[dict[str, Any]] = []
    seen_xml: set[Path] = set()

    # Source 1: capture_index.json (e.g. deep_capture/capture_index.json)
    for idx_path in (capture_dir / "capture_index.json", capture_dir / "deep_capture" / "capture_index.json"):
        if not idx_path.is_file():
            continue
        try:
            idx = json.loads(idx_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for item in idx.get("screens") or []:
            if not isinstance(item, dict):
                continue
            slug = str(item.get("slug") or "").strip()
            xml_raw = str(item.get("xml") or "").strip()
            png_raw = str(item.get("png") or "").strip()
            xml_p = Path(xml_raw) if (xml_raw and Path(xml_raw).is_absolute()) else (idx_path.parent / xml_raw if xml_raw else None)
            if xml_p and not xml_p.is_file():
                alt = idx_path.parent / xml_p.name
                xml_p = alt if alt.is_file() else None
            png_p = Path(png_raw) if (png_raw and Path(png_raw).is_absolute()) else (idx_path.parent / png_raw if png_raw else None)
            if png_p and not png_p.is_file():
                alt_p = idx_path.parent / png_p.name
                png_p = alt_p if alt_p.is_file() else None
            if xml_p and xml_p.is_file() and xml_p.resolve() not in seen_xml:
                seen_xml.add(xml_p.resolve())
                pairs.append({
                    "slug": slug or xml_p.stem,
                    "xml": xml_p.resolve(),
                    "png": png_p.resolve() if (png_p and png_p.is_file()) else None,
                    "activity": str(item.get("activity") or ""),
                })

    # Source 2: flat XMLs or ui_trees/*.xml fallback
    for scan_dir in (capture_dir, capture_dir / "deep_capture", capture_dir / "ui_trees"):
        if not scan_dir.is_dir():
            continue
        for xml_p in sorted(scan_dir.glob("*.xml")):
            if xml_p.resolve() in seen_xml:
                continue
            seen_xml.add(xml_p.resolve())
            png_p = xml_p.with_suffix(".png")
            if not png_p.is_file():
                alt = capture_dir / "screenshots" / f"{xml_p.stem}.png"
                png_p = alt if alt.is_file() else None
            act_file = xml_p.with_suffix(".activity.txt")
            act = act_file.read_text(encoding="utf-8", errors="ignore").strip() if act_file.is_file() else ""
            pairs.append({
                "slug": xml_p.stem,
                "xml": xml_p.resolve(),
                "png": png_p.resolve() if (png_p and png_p.is_file()) else None,
                "activity": act,
            })

    return pairs


def extract_mobile_catalog(
    capture_dir: Path,
    out_dir: Path,
    *,
    site_id: str = "",
    crop_assets: bool = True,
) -> dict[str, Any]:
    """Parse all Android XML/PNG captures in `capture_dir` and emit `mobile_contract.json` + cropped thumbnails."""
    capture_dir = capture_dir.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cropped_dir = out_dir / "assets" / "cropped"

    pairs = _discover_xml_png_pairs(capture_dir)

    stores_by_name: dict[str, dict[str, Any]] = {}
    categories_by_name: dict[str, dict[str, Any]] = {}
    products_by_name: dict[str, dict[str, Any]] = {}
    sku_matrices_by_product: dict[str, dict[str, Any]] = {}
    sku_observations: list[dict[str, Any]] = []
    screen_summaries: list[dict[str, Any]] = []
    cropped_records: list[dict[str, Any]] = []

    for pair in pairs:
        slug = pair["slug"]
        xml_path: Path = pair["xml"]
        png_path: Path | None = pair["png"]
        try:
            root = ET.parse(xml_path).getroot()
        except Exception:
            continue

        s_stores = extract_stores_from_xml(root, source_slug=slug)
        for st in s_stores:
            key = st["name"].lower()
            prev = stores_by_name.get(key)
            # Prefer richer store record (with address/hours/tags from store_selector over header bar)
            if prev is None or (
                (1 if st.get("address") else 0) + (1 if st.get("hours") else 0) + len(st.get("tags") or [])
                > (1 if prev.get("address") else 0) + (1 if prev.get("hours") else 0) + len(prev.get("tags") or [])
            ):
                stores_by_name[key] = st

        s_cats = extract_categories_from_xml(root)
        for cat in s_cats:
            cname = cat["name"]
            if cname not in categories_by_name:
                categories_by_name[cname] = cat
            elif not categories_by_name[cname].get("badge") and cat.get("badge"):
                categories_by_name[cname]["badge"] = cat["badge"]

        s_prods = extract_products_from_xml(root, source_slug=slug)
        for prod in s_prods:
            pname = prod["name"]
            prev_p = products_by_name.get(pname)
            # Attach source png for cropping
            prod_with_png = {**prod, "_png_path": png_path}
            if prev_p is None:
                products_by_name[pname] = prod_with_png
            else:
                # Merge categories and prefer a cleaner un-badged square thumbnail if available
                prev_cats = prev_p.setdefault("categories", [prev_p["category"]] if prev_p.get("category") else [])
                if prod.get("category") and prod["category"] not in prev_cats:
                    prev_cats.append(prod["category"])
                prev_b = prev_p.get("image_bounds")
                cur_b = prod.get("image_bounds")
                prev_sq = bool(prev_b and abs((prev_b[2] - prev_b[0]) - (prev_b[3] - prev_b[1])) <= 8)
                cur_sq = bool(cur_b and abs((cur_b[2] - cur_b[0]) - (cur_b[3] - cur_b[1])) <= 8)
                if (cur_sq and not prev_sq) or (cur_sq == prev_sq and prev_p.get("has_overlay_badge") and not prod.get("has_overlay_badge")):
                    merged_cats = prev_cats
                    products_by_name[pname] = {**prod_with_png, "categories": merged_cats}
                if not prev_p.get("desc") and prod.get("desc"):
                    products_by_name[pname]["desc"] = prod["desc"]
                if not prev_p.get("original_price") and prod.get("original_price"):
                    products_by_name[pname]["original_price"] = prod["original_price"]
                    products_by_name[pname]["original_price_num"] = prod["original_price_num"]

        s_sku = extract_sku_matrix_from_xml(root, source_slug=slug)
        if s_sku:
            sku_observations.append(s_sku)
            sku_key = s_sku.get("product_name") or slug
            prev_sku = sku_matrices_by_product.get(sku_key)
            if prev_sku is None or s_sku["option_count"] > prev_sku["option_count"]:
                sku_matrices_by_product[sku_key] = s_sku

        screen_summaries.append({
            "slug": slug,
            "activity": pair["activity"],
            "xml": str(xml_path),
            "png": str(png_path) if png_path else None,
            "stores_found": len(s_stores),
            "categories_found": len(s_cats),
            "products_found": len(s_prods),
            "has_sku_matrix": bool(s_sku),
        })

    # Crop clean square product thumbnails into <out_dir>/assets/cropped/
    final_products: list[dict[str, Any]] = []
    for pname, pdata in products_by_name.items():
        png_p: Path | None = pdata.pop("_png_path", None)
        cats = pdata.pop("categories", None)
        if not cats:
            cats = [pdata["category"]] if pdata.get("category") else []
        pdata["categories"] = cats
        pdata["slug"] = _safe_slug(pname)
        pdata["cropped_asset"] = None
        pdata["cropped_size"] = None

        if crop_assets and png_p and pdata.get("image_bounds"):
            out_img = cropped_dir / f"{pdata['slug']}.png"
            crop_meta = crop_product_thumbnail(png_p, pdata["image_bounds"], out_img, force_square=True)
            if crop_meta:
                rel_asset = f"assets/cropped/{out_img.name}"
                pdata["cropped_asset"] = rel_asset
                pdata["cropped_size"] = [crop_meta["width"], crop_meta["height"]]
                cropped_records.append({
                    "product_name": pname,
                    "asset": rel_asset,
                    "width": crop_meta["width"],
                    "height": crop_meta["height"],
                    "has_overlay_badge": bool(pdata.get("has_overlay_badge")),
                    "source_screen": pdata.get("source_screen"),
                })

        # Link reconstructed SKU matrix if available for this product
        if pname in sku_matrices_by_product:
            pdata["sku_matrix_key"] = pname
        final_products.append(pdata)

    contract: dict[str, Any] = {
        "schema": "webanything-mobile-contract-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "site_id": site_id or capture_dir.name,
        "capture_dir": str(capture_dir),
        "zero_web_xhr": True,
        "summary": {
            "screens_parsed": len(screen_summaries),
            "stores_count": len(stores_by_name),
            "categories_count": len(categories_by_name),
            "products_count": len(final_products),
            "products_with_overlay_badge": sum(1 for p in final_products if p.get("has_overlay_badge")),
            "sku_matrices_count": len(sku_matrices_by_product),
            "sku_observations_count": len(sku_observations),
            "cropped_thumbnails_count": len(cropped_records),
        },
        "stores": list(stores_by_name.values()),
        "categories": list(categories_by_name.values()),
        "products": final_products,
        "sku_matrices": sku_matrices_by_product,
        "sku_observations": sku_observations,
        "assets_cropped": cropped_records,
        "screens": screen_summaries,
    }

    contract_path = out_dir / "mobile_contract.json"
    contract_path.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return contract


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mobile-Only Structured Catalog & Media Extractor (0-Web-XHR)"
    )
    parser.add_argument("--capture-dir", type=Path, required=True, help="Mobile capture directory (XML + PNG)")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for mobile_contract.json and assets/cropped/")
    parser.add_argument("--site-id", type=str, default="", help="Optional site_id slug")
    parser.add_argument("--no-crop", action="store_true", help="Skip cropping product thumbnail PNGs")
    args = parser.parse_args(argv)

    contract = extract_mobile_catalog(
        args.capture_dir,
        args.out,
        site_id=args.site_id,
        crop_assets=not args.no_crop,
    )
    print(json.dumps(contract["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
