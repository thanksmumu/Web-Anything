"""Unit tests for the site-agnostic capture utilization auditor & catalog compiler."""

from __future__ import annotations

import hashlib
import io
import json
import pathlib
import sys

from PIL import Image

PIPELINE_DIR = pathlib.Path(__file__).resolve().parents[1] / "tools" / "coupled-pipeline"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import capture_ingestor as ci  # noqa: E402


def _make_png_bytes(color: tuple[int, int, int], size: tuple[int, int] = (320, 200)) -> bytes:
    buf = io.BytesIO()
    im = Image.new("RGB", size, color)
    # Add non-uniform pixels so compressed size > 2800 bytes
    px = im.load()
    for y in range(0, size[1], 3):
        for x in range(0, size[0], 3):
            px[x, y] = ((color[0] + x * 5) % 255, (color[1] + y * 7) % 255, (color[2] + x + y) % 255)
    im.save(buf, format="PNG")
    return buf.getvalue()


def _create_synthetic_capture(root: pathlib.Path) -> pathlib.Path:
    wg = root / "web_graph"
    routes = root / "authorized-browser-export" / "routes"
    pool = root / "authorized-browser-export" / "assets" / "_shared_pool"
    wg.mkdir(parents=True, exist_ok=True)
    routes.mkdir(parents=True, exist_ok=True)
    pool.mkdir(parents=True, exist_ok=True)

    img1 = _make_png_bytes((40, 120, 220))
    img2 = _make_png_bytes((220, 80, 140))
    sha1 = hashlib.sha256(img1).hexdigest()
    sha2 = hashlib.sha256(img2).hexdigest()
    p1 = pool / f"{sha1[:24]}.png"
    p2 = pool / f"{sha2[:24]}.png"
    p1.write_bytes(img1)
    p2.write_bytes(img2)

    (wg / "graph.json").write_text(
        json.dumps(
            {
                "templates": [
                    {"template_id": "t1", "activity": "https://example.com/", "title_hint": "Home"},
                    {"template_id": "t2", "activity": "https://example.com/movie", "title_hint": "Movies"},
                    {"template_id": "t3", "activity": "https://example.com/pay", "title_hint": "Wallet"},
                    {"template_id": "t4", "activity": "https://ir.example.com/ir/home", "title_hint": "Investor B2B"},
                ]
            }
        ),
        encoding="utf-8",
    )

    (routes / "movie.assets.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "assets": [
                    {"url": "https://cdn.example.com/posters/p1.png@460w.avif", "path": str(p1), "kind": "image", "contentType": "image/png", "sha256": sha1, "bytes": len(img1)},
                    {"url": "https://cdn.example.com/live/p2.png", "path": str(p2), "kind": "image", "contentType": "image/png", "sha256": sha2, "bytes": len(img2)},
                ],
            }
        ),
        encoding="utf-8",
    )

    (routes / "movie.dom.html").write_text(
        '<main><a href="/movie/101" title="星际漫游记"><img src="https://cdn.example.com/posters/p1.png" alt="星际漫游记"><span>9.6</span><span>科幻冒险巨制</span></a></main>',
        encoding="utf-8",
    )

    (routes / "movie.xhr.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "responses": [
                    {
                        "url": "https://api.live.bilibili.com/xlive/web-interface/v1/index/getListV2?page=1",
                        "data": {
                            "code": 0,
                            "data": {
                                "list": [
                                    {"roomid": 8899, "title": "高能音乐现场直播", "uname": "测试主播", "cover": "https://cdn.example.com/live/p2.png", "area_v2_name": "唱见", "online": 4200},
                                    {"roomid": 8900, "title": "深夜电台聊天室", "uname": "电台君", "cover": "https://cdn.example.com/live/p2.png", "area_v2_name": "电台", "online": 1800},
                                ]
                            },
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (routes / "movie.xhr-summary.json").write_text(
        json.dumps({"schema_version": 1, "xhr_response_count": 1, "entity_collection_count": 1, "collections": [{"source_url": "https://api.live.bilibili.com/xlive/web-interface/v1/index/getListV2", "json_path": "data.list", "item_count": 2}]}),
        encoding="utf-8",
    )
    (routes / "movie_p1.in-page.json").write_text(
        json.dumps({"schema_version": 1, "parent_route_id": "movie", "trigger_label": "高分排序", "new_labels": ["9.9分"]}),
        encoding="utf-8",
    )
    return root


def test_capture_ingestor_audit_and_compile_roundtrip(tmp_path: pathlib.Path) -> None:
    cap_dir = _create_synthetic_capture(tmp_path / "capture")
    site_dir = tmp_path / "site"
    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / "app.py").write_text(
        '@app.route("/")\ndef home(): pass\n@app.route("/movie")\ndef movie(): pass\n',
        encoding="utf-8",
    )

    # 1. Audit should exclude B2B /ir and flag /pay as missing (2/3 = 66.7%)
    report = ci.audit_capture_utilization(cap_dir, site_dir, site_id="demo")
    assert report["non_c_end_families_excluded"] == 1
    assert report["c_end_route_families_total"] == 3
    assert report["c_end_route_families_implemented"] == 2
    assert report["c_end_route_coverage_pct"] == 66.7
    assert [m["family"] for m in report["missing_c_end_families"]] == ["/pay"]
    assert report["in_page_routes_with_triggers"] == 1

    # 2. Compile catalog should extract both DOM movie card and XHR live card with PIL-verified JPEGs
    catalog = ci.compile_catalog(cap_dir, site_dir, site_id="demo", max_per_vertical=10)
    assert "movie" in catalog["verticals"]
    assert catalog["verticals"]["movie"][0]["title"] == "星际漫游记"
    assert catalog["verticals"]["movie"][0]["extra"].get("score") == "9.6"
    assert "live" in catalog["verticals"]
    assert catalog["verticals"]["live"][0]["title"] == "高能音乐现场直播"
    assert catalog["verticals"]["live"][0]["extra"]["roomid"] == 8899
    assert (site_dir / "captured_catalog.json").is_file()
    for v_items in catalog["verticals"].values():
        for it in v_items:
            rel = it["cover"].lstrip("/")
            assert (site_dir / rel).is_file()
    assert "movie" in catalog["in_page_triggers"]


def test_bilibili_captured_catalog_integrity() -> None:
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    bili_dir = repo_root / "sites" / "bilibili"
    cat_path = bili_dir / "captured_catalog.json"
    assert cat_path.is_file()
    cat = json.loads(cat_path.read_text(encoding="utf-8"))
    assert cat["stats"]["verticals_compiled"] >= 12
    assert cat["stats"]["entities_compiled"] >= 200
    for vname, items in cat["verticals"].items():
        for it in items:
            assert "<" not in it["title"] and "data-v-" not in it["title"], f"HTML leak in {vname}: {it['title']}"
            cover_path = bili_dir / it["cover"].lstrip("/")
            assert cover_path.is_file(), f"Missing materialized cover {cover_path}"
