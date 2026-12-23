/* Luckin Coffee Mobile-Only Interactive Runtime */
(function () {
  function showToast(msg) {
    let el = document.getElementById("lk-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "lk-toast";
      el.className = "lk-toast";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(window.__lkToastTimer);
    window.__lkToastTimer = setTimeout(() => el.classList.remove("show"), 2000);
  }

  async function postJson(url, body) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body || {}),
    });
    return resp.json();
  }

  // 1. Home hero carousel
  const slides = document.getElementById("lk-hero-slides");
  const dots = document.querySelectorAll(".lk-hero-dot");
  if (slides && dots.length) {
    let idx = 0;
    function setSlide(i) {
      idx = i % dots.length;
      slides.style.transform = `translateX(-${idx * 100}%)`;
      dots.forEach((d, k) => d.classList.toggle("active", k === idx));
    }
    dots.forEach((d, k) => d.addEventListener("click", () => setSlide(k)));
    setInterval(() => setSlide(idx + 1), 4500);
  }

  // 2. Menu mode switch (自提 / 外送)
  document.querySelectorAll("[data-set-mode]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const mode = btn.getAttribute("data-set-mode");
      await postJson("/api/mode", { mode });
      window.location.href = `/menu?mode=${encodeURIComponent(mode)}`;
    });
  });

  // 3. Menu coupon quick toggle
  const couponStrip = document.getElementById("lk-menu-coupon");
  if (couponStrip) {
    couponStrip.addEventListener("click", async () => {
      const applied = couponStrip.classList.contains("applied");
      const res = await postJson("/api/coupons/select", { coupon_id: applied ? 0 : 1 });
      if (res.ok) {
        showToast(applied ? "已取消兑换券" : "已启用 9.9元 兑换券优惠");
        window.location.reload();
      }
    });
  }

  // 4. Cart drawer open / close / mutate
  const drawer = document.getElementById("lk-cart-drawer");
  const backdrop = document.getElementById("lk-drawer-backdrop");
  function toggleDrawer(open) {
    if (!drawer || !backdrop) return;
    drawer.hidden = !open;
    backdrop.hidden = !open;
  }
  document.querySelectorAll("[data-toggle-drawer]").forEach((el) => {
    el.addEventListener("click", () => toggleDrawer(drawer ? drawer.hidden : false));
  });
  if (backdrop) backdrop.addEventListener("click", () => toggleDrawer(false));

  document.querySelectorAll("[data-cart-step]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.getAttribute("data-item-id"));
      const delta = Number(btn.getAttribute("data-cart-step"));
      const res = await postJson("/api/cart/update", { id, delta });
      if (res.ok) window.location.reload();
    });
  });

  const clearBtn = document.getElementById("lk-cart-clear");
  if (clearBtn) {
    clearBtn.addEventListener("click", async () => {
      const res = await postJson("/api/cart/clear", {});
      if (res.ok) {
        showToast("已清空购物车");
        window.location.reload();
      }
    });
  }

  // 5. Quick add from Jixiang retail
  document.querySelectorAll("[data-quick-add]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.preventDefault();
      const slug = btn.getAttribute("data-quick-add");
      const res = await postJson("/api/cart/add", { slug, qty: 1 });
      if (res.ok) {
        showToast("已加入购物袋");
        setTimeout(() => window.location.reload(), 350);
      }
    });
  });

  // 6. SKU Configurator real-time pricing formula + Add to Cart / Buy Now
  const skuRoot = document.getElementById("lk-sku-root");
  if (skuRoot) {
    const slug = skuRoot.dataset.slug;
    const baseName = skuRoot.dataset.name;
    const basePromo = parseFloat(skuRoot.dataset.promo || "9.9");
    const baseOrig = parseFloat(skuRoot.dataset.orig || "20");
    let qty = 1;

    function getSelections() {
      const specs = {};
      let delta = 0;
      const formulaParts = [`${baseName}¥${basePromo}`];
      skuRoot.querySelectorAll(".lk-sku-group").forEach((grp) => {
        const gname = grp.dataset.group;
        const sel = grp.querySelector(".lk-sku-opt.selected");
        if (sel) {
          const label = sel.dataset.label;
          const d = parseFloat(sel.dataset.delta || "0");
          specs[gname] = label;
          delta += d;
          formulaParts.push(`${label.replace(/\+¥\d+/, "")}¥${d}`);
        }
      });
      return { specs, delta, formula: formulaParts.join("+") };
    }

    function updateSkuUI() {
      const { delta, formula } = getSelections();
      const unitNow = (basePromo + delta) * qty;
      const unitOrig = (baseOrig + delta) * qty;
      const nowEl = document.getElementById("lk-sku-now");
      const origEl = document.getElementById("lk-sku-orig");
      const formEl = document.getElementById("lk-sku-formula");
      const qtyEl = document.getElementById("lk-sku-qty");
      if (nowEl) nowEl.textContent = unitNow.toFixed(1).replace(/\.0$/, "");
      if (origEl) origEl.textContent = `¥${unitOrig.toFixed(1).replace(/\.0$/, "")}`;
      if (formEl) formEl.textContent = formula;
      if (qtyEl) qtyEl.textContent = String(qty);
    }

    skuRoot.querySelectorAll(".lk-sku-opt").forEach((opt) => {
      opt.addEventListener("click", () => {
        const grp = opt.closest(".lk-sku-group");
        grp.querySelectorAll(".lk-sku-opt").forEach((o) => o.classList.remove("selected"));
        opt.classList.add("selected");
        updateSkuUI();
      });
    });

    const minusBtn = document.getElementById("lk-sku-minus");
    const plusBtn = document.getElementById("lk-sku-plus");
    if (minusBtn) minusBtn.addEventListener("click", () => { qty = Math.max(1, qty - 1); updateSkuUI(); });
    if (plusBtn) plusBtn.addEventListener("click", () => { qty = Math.min(20, qty + 1); updateSkuUI(); });

    const favBtn = document.getElementById("lk-fav-btn");
    if (favBtn) {
      favBtn.addEventListener("click", async () => {
        const res = await postJson(`/api/product/${encodeURIComponent(slug)}/favorite`, {});
        if (res.ok) {
          favBtn.classList.toggle("active", res.is_favorited);
          showToast(res.is_favorited ? "已保存为常点口味" : "已取消保存口味");
        }
      });
    }

    const addCartBtn = document.getElementById("lk-add-cart");
    if (addCartBtn) {
      addCartBtn.addEventListener("click", async () => {
        const { specs, delta } = getSelections();
        const res = await postJson("/api/cart/add", { slug, qty, specs, extra_delta: delta });
        if (res.ok) {
          showToast("已加入购物车");
          setTimeout(() => { window.location.href = "/menu"; }, 300);
        }
      });
    }

    const buyNowBtn = document.getElementById("lk-buy-now");
    if (buyNowBtn) {
      buyNowBtn.addEventListener("click", async () => {
        const { specs, delta } = getSelections();
        const res = await postJson("/api/cart/add", { slug, qty, specs, extra_delta: delta });
        if (res.ok) window.location.href = "/checkout";
      });
    }

    updateSkuUI();
  }

  // 7. Store selection
  document.querySelectorAll("[data-select-store]").forEach((card) => {
    card.addEventListener("click", async () => {
      const sid = Number(card.getAttribute("data-select-store"));
      const res = await postJson("/api/store/select", { store_id: sid });
      if (res.ok) {
        showToast(`已切换至 ${res.store.name}`);
        setTimeout(() => { window.location.href = "/menu"; }, 280);
      }
    });
  });

  // 8. Checkout: coupon selection + submit simulated order
  const checkoutCoupon = document.getElementById("lk-checkout-coupon");
  if (checkoutCoupon) {
    checkoutCoupon.addEventListener("change", async () => {
      const res = await postJson("/api/coupons/select", { coupon_id: Number(checkoutCoupon.value || 0) });
      if (res.ok) window.location.reload();
    });
  }
  const submitOrderBtn = document.getElementById("lk-submit-order");
  if (submitOrderBtn) {
    submitOrderBtn.addEventListener("click", async () => {
      const payEl = document.querySelector('input[name="pay_method"]:checked');
      const payment_method = payEl ? payEl.value : "瑞幸余额";
      const res = await postJson("/api/orders/create", { payment_method });
      if (res.ok) {
        showToast(`下单成功！取餐码 ${res.order.pickup_code}`);
        setTimeout(() => { window.location.href = "/orders"; }, 400);
      } else {
        showToast(res.error || "下单失败");
      }
    });
  }

  // 9. Advance order status on /orders
  document.querySelectorAll("[data-advance-order]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const oid = Number(btn.getAttribute("data-advance-order"));
      const res = await postJson(`/api/orders/${oid}/advance`, {});
      if (res.ok) window.location.reload();
    });
  });

  // 10. VIP plan selection & activation
  const vipPlanCards = document.querySelectorAll("[data-vip-plan]");
  const vipBtn = document.getElementById("lk-vip-activate");
  let chosenPlan = "连续包月 ¥9.90";
  vipPlanCards.forEach((c) => {
    c.addEventListener("click", () => {
      vipPlanCards.forEach((x) => x.classList.remove("selected"));
      c.classList.add("selected");
      chosenPlan = c.getAttribute("data-vip-plan");
      if (vipBtn) vipBtn.textContent = `开通${chosenPlan}`;
    });
  });
  if (vipBtn) {
    vipBtn.addEventListener("click", async () => {
      const agree = document.getElementById("lk-vip-agree");
      if (agree && !agree.checked) {
        showToast("请先勾选同意会员服务协议");
        return;
      }
      const res = await postJson("/api/vip/activate", { plan: chosenPlan });
      if (res.ok) {
        showToast("瑞王卡已开通，9.9元兑换券已到账！");
        setTimeout(() => window.location.reload(), 450);
      }
    });
  }

  // 11. Coupons unlock & use
  document.querySelectorAll("[data-unlock-coupon]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const cid = Number(btn.getAttribute("data-unlock-coupon"));
      const res = await postJson("/api/coupons/unlock", { coupon_id: cid });
      if (res.ok) {
        showToast("已解锁 9.9元 饮品兑换券！");
        setTimeout(() => window.location.reload(), 350);
      }
    });
  });
  document.querySelectorAll("[data-use-coupon]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const cid = Number(btn.getAttribute("data-use-coupon"));
      await postJson("/api/coupons/select", { coupon_id: cid });
      window.location.href = "/menu";
    });
  });

  // 12. Redeem modal on Mine & Search modal on Menu
  document.querySelectorAll("[data-open-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const el = document.getElementById(btn.getAttribute("data-open-modal"));
      if (el) el.hidden = false;
    });
  });
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const bg = btn.closest(".lk-modal-bg");
      if (bg) bg.hidden = true;
    });
  });
  const redeemForm = document.getElementById("lk-redeem-form");
  if (redeemForm) {
    redeemForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = redeemForm.querySelector('input[name="code"]');
      const res = await postJson("/api/coupons/redeem", { code: input ? input.value : "" });
      if (res.ok) {
        showToast(res.message);
        setTimeout(() => { window.location.href = "/coupons"; }, 450);
      } else {
        showToast(res.error || "兑换失败");
      }
    });
  }
})();
