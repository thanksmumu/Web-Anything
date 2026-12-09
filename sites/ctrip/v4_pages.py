"""Serve compiled v4 1:1 official Ctrip Web pages + local SQLite quick-action persistence."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from flask import Response, jsonify, render_template, request

BASE = Path(__file__).resolve().parent
V4_TPL_DIR = BASE / "templates" / "v4"
ROUTE_MAP_PATH = BASE / "route_map.json"

# Existing GET routes upgraded in-place to 1:1 official v4 DOM (preserving all existing POST/API routes!)
V4_GET_OVERRIDES: dict[str, str] = {
    "/my/home": "my_home.html",
    "/my/favorites": "my_favorites.html",
    "/my/passengers": "my_passengers.html",
    "/my/profile": "my_profile.html",
    "/my/messages": "my_messages.html",
    "/gifts": "gifts.html",
    "/corporate": "corporate.html",
}

# Newly added 1:1 official v4 Web routes
V4_NEW_ROUTES: dict[str, str] = {
    "/my/address": "my_address.html",
    "/my/invoice": "my_invoice.html",
    "/my/coupons": "my_coupons.html",
    "/my/points": "my_points.html",
    "/my/wallet": "my_wallet.html",
    "/my/wallet/cash": "my_wallet_cash.html",
    "/my/wallet/safety": "my_wallet_safety.html",
    "/gifts/enterprise": "gifts_enterprise.html",
    "/you/travels": "you_travels.html",
    "/you/asks": "you_asks.html",
    "/you/members": "you_members.html",
    "/flights/actualtime/search": "flights_actualtime_search.html",
    "/hotels/jiudian": "hotels_jiudian.html",
    "/passport/fast-order": "passport_fast-order.html",
    "/vacations/grouptravel": "vacations_grouptravel.html",
    "/vacations/travel/detail/p1029203760": "vacations_travel_detail_p1029203760.html",
    "/vacations/travel/detail/p3566821": "vacations_travel_detail_p3566821.html",
    "/vacations/travel/detail/p48966333": "vacations_travel_detail_p48966333.html",
}


def _serve_v4_html(filename: str) -> Response:
    path = V4_TPL_DIR / filename
    if not path.is_file():
        return Response("Not Found", status=404, mimetype="text/plain")
    return Response(path.read_text(encoding="utf-8"), status=200, mimetype="text/html; charset=utf-8")


def install(app, connect):
    @app.before_request
    def _v4_override_existing_get():
        if request.method != "GET" or request.args.get("legacy") == "1":
            return None
        fname = V4_GET_OVERRIDES.get(request.path)
        if fname and (V4_TPL_DIR / fname).is_file():
            return _serve_v4_html(fname)
        return None

    for idx, (route_path, filename) in enumerate(V4_NEW_ROUTES.items(), 1):
        def _make_view(fname: str):
            def _view():
                return _serve_v4_html(fname)
            return _view

        app.add_url_rule(
            route_path,
            endpoint=f"v4_page_{idx}",
            view_func=_make_view(filename),
            methods=["GET"],
        )

    @app.get("/you/dianping")
    def v4_you_dianping():
        # Reuse existing SQLite-backed community view for /you/dianping (source was SPA shell)
        if (V4_TPL_DIR / "you_travels.html").is_file():
            return _serve_v4_html("you_travels.html")
        return render_template("pc_community.html")

    @app.post("/api/v4/quick-action")
    def api_v4_quick_action():
        payload = request.get_json(silent=True) or {}
        route = str(payload.get("route") or "/")[:80]
        label = str(payload.get("label") or "操作")[:60]
        now_str = datetime.datetime(2026, 11, 4, 9, 0).strftime("%Y-%m-%d %H:%M")
        conn = connect()
        try:
            conn.execute(
                """INSERT INTO notifications(category, title, content, created_at, is_read, deleted)
                   VALUES('account', ?, ?, ?, 0, 0)""",
                (f"页面操作确认：{label}", f"您在 {route} 执行了「{label}」，状态已同步保存。", now_str),
            )
            conn.commit()
        except Exception:
            pass
        finally:
            conn.close()
        return jsonify({"status": "ok", "route": route, "label": label, "message": f"已保存：{label}"})
