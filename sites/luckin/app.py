"""Flask Mobile-Only App for Luckin Coffee (瑞幸咖啡) calibrated 1:1 to Android captures."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from flask import Flask, jsonify, redirect, render_template, request, url_for

from db import ensure_seed_db, get_db, reset_db, row_to_dict

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["JSON_AS_ASCII"] = False


def _load_common_state(conn) -> dict[str, Any]:
    profile = row_to_dict(conn.execute("SELECT * FROM user_profile WHERE id = 1").fetchone())
    store = row_to_dict(
        conn.execute("SELECT * FROM stores WHERE id = ?", (profile["selected_store_id"],)).fetchone()
    )
    if store:
        store["tags"] = json.loads(store.get("tags_json") or "[]")
    cart_rows = [row_to_dict(r) for r in conn.execute("SELECT * FROM cart_items ORDER BY id ASC").fetchall()]
    cart_qty = sum(int(r["qty"]) for r in cart_rows)
    cart_subtotal = round(sum(float(r["unit_price"]) * int(r["qty"]) for r in cart_rows), 2)
    cart_orig_total = round(sum(float(r["original_unit_price"]) * int(r["qty"]) for r in cart_rows), 2)

    active_coupon = None
    coupon_discount = 0.0
    if profile.get("active_coupon_id"):
        c_row = conn.execute(
            "SELECT * FROM coupons WHERE id = ? AND status = 'available' AND locked = 0",
            (profile["active_coupon_id"],),
        ).fetchone()
        if c_row:
            active_coupon = row_to_dict(c_row)
            if cart_subtotal > 0:
                coupon_discount = min(float(active_coupon["discount_value"]), max(0.0, cart_subtotal - 0.1))

    final_total = round(max(0.0, cart_subtotal - coupon_discount), 2)
    saved_total = round(max(0.0, cart_orig_total - final_total), 2)
    avail_coupons = conn.execute(
        "SELECT COUNT(*) FROM coupons WHERE status = 'available' AND locked = 0"
    ).fetchone()[0]
    order_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]

    return {
        "profile": profile,
        "store": store,
        "cart_items": cart_rows,
        "cart_qty": cart_qty,
        "cart_subtotal": cart_subtotal,
        "cart_orig_total": cart_orig_total,
        "active_coupon": active_coupon,
        "coupon_discount": round(coupon_discount, 2),
        "final_total": final_total,
        "saved_total": saved_total,
        "avail_coupons": avail_coupons,
        "order_count": order_count,
    }


def _hydrate_product(row) -> dict[str, Any]:
    d = row_to_dict(row)
    d["tags"] = json.loads(d.get("tags_json") or "[]")
    d["sku_groups"] = json.loads(d.get("sku_groups_json") or "[]")
    return d


# ==================== PAGE ROUTES (Mounted at BOTH / and /m/*) ====================

@app.route("/")
@app.route("/m")
@app.route("/m/")
@app.route("/home")
@app.route("/m/home")
def page_home():
    conn = get_db()
    try:
        state = _load_common_state(conn)
        featured = [
            _hydrate_product(r)
            for r in conn.execute("SELECT * FROM products WHERE is_retail = 0 ORDER BY id ASC LIMIT 6").fetchall()
        ]
        return render_template("home.html", active_tab="home", featured=featured, **state)
    finally:
        conn.close()


@app.route("/menu")
@app.route("/m/menu")
def page_menu():
    conn = get_db()
    try:
        mode = request.args.get("mode")
        if mode in ("pickup", "delivery"):
            conn.execute("UPDATE user_profile SET delivery_mode = ? WHERE id = 1", (mode,))
            conn.commit()
        cat_slug = request.args.get("cat") or "top"
        search_q = (request.args.get("q") or "").strip()

        state = _load_common_state(conn)
        categories = [row_to_dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()]
        if search_q:
            like = f"%{search_q}%"
            prod_rows = conn.execute(
                "SELECT * FROM products WHERE is_retail = 0 AND (name LIKE ? OR desc LIKE ? OR tags_json LIKE ?) ORDER BY id ASC",
                (like, like, like),
            ).fetchall()
            active_cat = {"slug": "search", "name": f"搜索“{search_q}”", "subtitle": f"共找到 {len(prod_rows)} 款饮品"}
        else:
            prod_rows = conn.execute(
                "SELECT * FROM products WHERE is_retail = 0 AND category_slug = ? ORDER BY id ASC",
                (cat_slug,),
            ).fetchall()
            active_cat = next((c for c in categories if c["slug"] == cat_slug), categories[0])

        products = [_hydrate_product(r) for r in prod_rows]
        cart_qty_by_slug: dict[str, int] = {}
        for ci in state["cart_items"]:
            cart_qty_by_slug[ci["product_slug"]] = cart_qty_by_slug.get(ci["product_slug"], 0) + int(ci["qty"])

        return render_template(
            "menu.html",
            active_tab="menu",
            categories=categories,
            active_cat=active_cat,
            products=products,
            search_q=search_q,
            cart_qty_by_slug=cart_qty_by_slug,
            **state,
        )
    finally:
        conn.close()


@app.route("/sku")
@app.route("/m/sku")
@app.route("/sku/<slug>")
@app.route("/m/sku/<slug>")
def page_sku(slug: str = "shengye-latte"):
    conn = get_db()
    try:
        state = _load_common_state(conn)
        row = conn.execute("SELECT * FROM products WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            row = conn.execute("SELECT * FROM products WHERE is_retail = 0 ORDER BY id ASC LIMIT 1").fetchone()
        product = _hydrate_product(row)
        return render_template("sku.html", active_tab="menu", product=product, hide_bnav=True, **state)
    finally:
        conn.close()


@app.route("/stores")
@app.route("/m/stores")
def page_stores():
    conn = get_db()
    try:
        q = (request.args.get("q") or "").strip()
        mode = request.args.get("mode")
        if mode in ("pickup", "delivery"):
            conn.execute("UPDATE user_profile SET delivery_mode = ? WHERE id = 1", (mode,))
            conn.commit()
        state = _load_common_state(conn)
        if q:
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT * FROM stores WHERE name LIKE ? OR address LIKE ? ORDER BY distance_m ASC",
                (like, like),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM stores ORDER BY distance_m ASC").fetchall()
        stores = []
        for r in rows:
            d = row_to_dict(r)
            d["tags"] = json.loads(d.get("tags_json") or "[]")
            stores.append(d)
        return render_template("stores.html", active_tab="menu", stores=stores, q=q, hide_bnav=True, **state)
    finally:
        conn.close()


@app.route("/checkout")
@app.route("/m/checkout")
def page_checkout():
    conn = get_db()
    try:
        state = _load_common_state(conn)
        coupons = [
            row_to_dict(r)
            for r in conn.execute("SELECT * FROM coupons WHERE status = 'available' AND locked = 0 ORDER BY id ASC").fetchall()
        ]
        return render_template("checkout.html", active_tab="menu", coupons=coupons, hide_bnav=True, **state)
    finally:
        conn.close()


@app.route("/jixiang")
@app.route("/m/jixiang")
def page_jixiang():
    conn = get_db()
    try:
        rcat = (request.args.get("cat") or "all").strip()
        state = _load_common_state(conn)
        if rcat and rcat != "all":
            rows = conn.execute(
                "SELECT * FROM products WHERE is_retail = 1 AND retail_cat = ? ORDER BY id ASC",
                (rcat,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM products WHERE is_retail = 1 ORDER BY id ASC").fetchall()
        items = [_hydrate_product(r) for r in rows]
        return render_template("jixiang.html", active_tab="jixiang", items=items, rcat=rcat, **state)
    finally:
        conn.close()


@app.route("/vip")
@app.route("/m/vip")
def page_vip():
    conn = get_db()
    try:
        state = _load_common_state(conn)
        vip_drinks = [
            {"slug": "standard-americano", "name": "标准美式", "price": "9.9", "img": "/static/img/drink_meishi.png"},
            {"slug": "fresh-milk-latte", "name": "鲜奶拿铁", "price": "9.9", "img": "/static/img/drink_xiannai.png"},
            {"slug": "shengye-latte", "name": "生椰拿铁（原创）", "price": "10.9", "img": "/static/img/drink_shengye.png"},
        ]
        return render_template("vip.html", active_tab="vip", vip_drinks=vip_drinks, **state)
    finally:
        conn.close()


@app.route("/mine")
@app.route("/m/mine")
def page_mine():
    conn = get_db()
    try:
        state = _load_common_state(conn)
        latest_order = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 1").fetchone()
        latest_order_dict = row_to_dict(latest_order) if latest_order else None
        if latest_order_dict:
            latest_order_dict["items"] = json.loads(latest_order_dict["items_json"])
        return render_template("mine.html", active_tab="mine", latest_order=latest_order_dict, **state)
    finally:
        conn.close()


@app.route("/orders")
@app.route("/m/orders")
def page_orders():
    conn = get_db()
    try:
        tab = request.args.get("tab") or "all"
        state = _load_common_state(conn)
        if tab == "store":
            rows = conn.execute("SELECT * FROM orders WHERE order_type = 'store' ORDER BY id DESC").fetchall()
        elif tab == "jixiang":
            rows = conn.execute("SELECT * FROM orders WHERE order_type = 'jixiang' ORDER BY id DESC").fetchall()
        elif tab == "voucher":
            rows = conn.execute("SELECT * FROM orders WHERE order_type = 'voucher' ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
        orders = []
        for r in rows:
            d = row_to_dict(r)
            d["items"] = json.loads(d["items_json"])
            orders.append(d)
        return render_template("orders.html", active_tab="mine", orders=orders, tab=tab, hide_bnav=True, **state)
    finally:
        conn.close()


@app.route("/coupons")
@app.route("/m/coupons")
def page_coupons():
    conn = get_db()
    try:
        tab = request.args.get("tab") or "drink"
        state = _load_common_state(conn)
        rows = conn.execute(
            "SELECT * FROM coupons WHERE tab = ? ORDER BY locked ASC, id ASC", (tab,)
        ).fetchall()
        coupons = [row_to_dict(r) for r in rows]
        return render_template("coupons.html", active_tab="mine", coupons=coupons, tab=tab, hide_bnav=True, **state)
    finally:
        conn.close()


@app.route("/giftcards")
@app.route("/m/giftcards")
def page_giftcards():
    conn = get_db()
    try:
        state = _load_common_state(conn)
        return render_template("giftcards.html", active_tab="mine", hide_bnav=True, **state)
    finally:
        conn.close()


# ==================== JSON STATE MUTATION APIs ====================

@app.route("/api/state", methods=["GET"])
def api_state():
    conn = get_db()
    try:
        return jsonify({"ok": True, **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/mode", methods=["POST"])
def api_set_mode():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "pickup")
    if mode not in ("pickup", "delivery"):
        return jsonify({"ok": False, "error": "invalid mode"}), 400
    conn = get_db()
    try:
        conn.execute("UPDATE user_profile SET delivery_mode = ? WHERE id = 1", (mode,))
        conn.commit()
        return jsonify({"ok": True, "mode": mode})
    finally:
        conn.close()


@app.route("/api/store/select", methods=["POST"])
def api_select_store():
    data = request.get_json(silent=True) or {}
    store_id = int(data.get("store_id") or 1)
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM stores WHERE id = ?", (store_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "store not found"}), 404
        conn.execute("UPDATE user_profile SET selected_store_id = ? WHERE id = 1", (store_id,))
        conn.commit()
        return jsonify({"ok": True, "store": row_to_dict(row)})
    finally:
        conn.close()


@app.route("/api/product/<slug>/favorite", methods=["POST"])
def api_toggle_favorite(slug: str):
    conn = get_db()
    try:
        row = conn.execute("SELECT id, is_favorited FROM products WHERE slug = ?", (slug,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "product not found"}), 404
        new_val = 0 if row["is_favorited"] else 1
        conn.execute("UPDATE products SET is_favorited = ? WHERE id = ?", (new_val, row["id"]))
        conn.commit()
        return jsonify({"ok": True, "is_favorited": bool(new_val)})
    finally:
        conn.close()


@app.route("/api/cart/add", methods=["POST"])
def api_cart_add():
    data = request.get_json(silent=True) or {}
    slug = (data.get("slug") or "").strip()
    qty = max(1, int(data.get("qty") or 1))
    specs = data.get("specs") or {}
    extra_delta = float(data.get("extra_delta") or 0.0)

    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM products WHERE slug = ?", (slug,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "product not found"}), 404
        prod = _hydrate_product(row)

        if not specs and prod["sku_groups"]:
            for grp in prod["sku_groups"]:
                default_opt = next((o for o in grp["options"] if o.get("default")), grp["options"][0])
                specs[grp["name"]] = default_opt["label"]
                extra_delta += float(default_opt.get("delta") or 0)

        specs_summary = "/".join(str(v) for v in specs.values()) if specs else "标准装"
        specs_key = f"{slug}::{specs_summary}"
        unit_price = round(float(prod["promo_price"]) + extra_delta, 2)
        orig_price = round(float(prod["original_price"]) + extra_delta, 2)

        existing = conn.execute("SELECT * FROM cart_items WHERE specs_key = ?", (specs_key,)).fetchone()
        if existing:
            conn.execute("UPDATE cart_items SET qty = qty + ? WHERE id = ?", (qty, existing["id"]))
        else:
            conn.execute(
                """
                INSERT INTO cart_items (
                    product_id, product_slug, product_name, image_url,
                    specs_key, specs_summary, specs_json, unit_price, original_unit_price, qty
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    prod["id"], prod["slug"], prod["name"], prod["image_url"],
                    specs_key, specs_summary, json.dumps(specs, ensure_ascii=False),
                    unit_price, orig_price, qty,
                ),
            )
        conn.commit()
        return jsonify({"ok": True, **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/cart/update", methods=["POST"])
def api_cart_update():
    data = request.get_json(silent=True) or {}
    item_id = int(data.get("id") or 0)
    delta = int(data.get("delta") or 0)
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM cart_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "cart item not found"}), 404
        new_qty = int(row["qty"]) + delta
        if new_qty <= 0:
            conn.execute("DELETE FROM cart_items WHERE id = ?", (item_id,))
        else:
            conn.execute("UPDATE cart_items SET qty = ? WHERE id = ?", (new_qty, item_id))
        conn.commit()
        return jsonify({"ok": True, **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/cart/clear", methods=["POST"])
def api_cart_clear():
    conn = get_db()
    try:
        conn.execute("DELETE FROM cart_items")
        conn.commit()
        return jsonify({"ok": True, **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/coupons/select", methods=["POST"])
def api_select_coupon():
    data = request.get_json(silent=True) or {}
    cid = data.get("coupon_id")
    conn = get_db()
    try:
        if cid is None or cid == "" or int(cid) == 0:
            conn.execute("UPDATE user_profile SET active_coupon_id = NULL WHERE id = 1")
        else:
            row = conn.execute(
                "SELECT id FROM coupons WHERE id = ? AND status = 'available' AND locked = 0",
                (int(cid),),
            ).fetchone()
            if not row:
                return jsonify({"ok": False, "error": "coupon unavailable"}), 400
            conn.execute("UPDATE user_profile SET active_coupon_id = ? WHERE id = 1", (int(cid),))
        conn.commit()
        return jsonify({"ok": True, **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/coupons/unlock", methods=["POST"])
def api_unlock_coupon():
    data = request.get_json(silent=True) or {}
    cid = int(data.get("coupon_id") or 2)
    conn = get_db()
    try:
        conn.execute(
            "UPDATE coupons SET locked = 0, status = 'available', badge = '已解锁' WHERE id = ?",
            (cid,),
        )
        conn.commit()
        return jsonify({"ok": True, **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/coupons/redeem", methods=["POST"])
def api_redeem_code():
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip().upper()
    if not code:
        return jsonify({"ok": False, "error": "请输入口令或兑换码"}), 400
    conn = get_db()
    try:
        next_id = int(conn.execute("SELECT COALESCE(MAX(id), 10) + 1 FROM coupons").fetchone()[0])
        conn.execute(
            """
            INSERT INTO coupons (
                id, tab, title, tag, badge, amount_label, unit_label,
                discount_value, fixed_price, expires_at, store_note, status, locked
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                next_id, "drink", f"口令福利券 ({code})", "兑换券", "刚领取",
                "9.9", "元", 4.0, 9.9, "2027-02-01",
                "全场自提/外送饮品立减", "available", 0,
            ),
        )
        conn.commit()
        return jsonify({"ok": True, "message": f"兑换成功！已发放「口令福利券 ({code})」", **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/vip/activate", methods=["POST"])
def api_vip_activate():
    data = request.get_json(silent=True) or {}
    plan = data.get("plan") or "连续包月 ¥9.90"
    conn = get_db()
    try:
        conn.execute("UPDATE user_profile SET vip_active = 1, vip_plan = ? WHERE id = 1", (plan,))
        # Grant 1 VIP 9.9 voucher if not already granted
        exists = conn.execute("SELECT id FROM coupons WHERE title LIKE '瑞王卡专享%'").fetchone()
        if not exists:
            next_id = int(conn.execute("SELECT COALESCE(MAX(id), 10) + 1 FROM coupons").fetchone()[0])
            conn.execute(
                """
                INSERT INTO coupons (
                    id, tab, title, tag, badge, amount_label, unit_label,
                    discount_value, fixed_price, expires_at, store_note, status, locked
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    next_id, "drink", "瑞王卡专享 9.9元兑换券", "瑞王卡", "会员专享",
                    "9.9", "元", 5.0, 9.9, "2027-01-30",
                    "全场饮品 9.9 元大杯可用", "available", 0,
                ),
            )
        conn.commit()
        return jsonify({"ok": True, "plan": plan, **_load_common_state(conn)})
    finally:
        conn.close()


@app.route("/api/orders/create", methods=["POST"])
def api_create_order():
    data = request.get_json(silent=True) or {}
    payment_method = data.get("payment_method") or "瑞幸余额"
    conn = get_db()
    try:
        state = _load_common_state(conn)
        if not state["cart_items"]:
            return jsonify({"ok": False, "error": "购物车为空，请先选购饮品"}), 400
        count = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        pickup_code = f"A{108 + count}"
        order_no = f"LK{datetime.now().strftime('%Y%m%d%H%M')}{100 + count}"
        is_all_retail = all(ci["product_slug"].startswith("jx-") for ci in state["cart_items"])
        order_type = "jixiang" if is_all_retail else "store"

        conn.execute(
            """
            INSERT INTO orders (
                order_no, pickup_code, order_type, delivery_mode, store_name,
                items_json, subtotal, discount, total_paid, payment_method, status
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                order_no, pickup_code, order_type, state["profile"]["delivery_mode"],
                state["store"]["name"], json.dumps(state["cart_items"], ensure_ascii=False),
                state["cart_subtotal"], state["coupon_discount"], state["final_total"],
                payment_method, "preparing",
            ),
        )
        # Consume active coupon if applied
        if state["active_coupon"]:
            conn.execute("UPDATE coupons SET status = 'used' WHERE id = ?", (state["active_coupon"]["id"],))
            conn.execute("UPDATE user_profile SET active_coupon_id = NULL WHERE id = 1")
        # Deduct balance if using balance
        if "余额" in payment_method:
            deduct = int(round(state["final_total"] * 100))
            conn.execute(
                "UPDATE user_profile SET balance_cents = MAX(0, balance_cents - ?), coffee_beans = coffee_beans + 5 WHERE id = 1",
                (deduct,),
            )
        else:
            conn.execute("UPDATE user_profile SET coffee_beans = coffee_beans + 5 WHERE id = 1")
        conn.execute("DELETE FROM cart_items")
        conn.commit()
        order = row_to_dict(conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone())
        order["items"] = json.loads(order["items_json"])
        return jsonify({"ok": True, "order": order})
    finally:
        conn.close()


@app.route("/api/orders/<int:order_id>/advance", methods=["POST"])
def api_advance_order(order_id: int):
    conn = get_db()
    try:
        row = conn.execute("SELECT id, status FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "order not found"}), 404
        nxt = {"preparing": "ready", "ready": "picked_up", "picked_up": "picked_up"}.get(row["status"], "ready")
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (nxt, order_id))
        conn.commit()
        return jsonify({"ok": True, "status": nxt})
    finally:
        conn.close()


@app.route("/_reset", methods=["POST", "GET"])
def reset_site():
    reset_db()
    return jsonify({"ok": True, "site": "luckin", "reset": True})


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"ok": True, "site": "luckin", "surface": "mobile-only"})


ensure_seed_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5219"))
    app.run(host="127.0.0.1", port=port, debug=False)
