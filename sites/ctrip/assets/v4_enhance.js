/* CSP-safe local interactive enhancer for v4 official 1:1 Ctrip Web templates */
(function () {
  "use strict";

  function showToast(msg) {
    var old = document.getElementById("ct-v4-toast");
    if (old) old.remove();
    var el = document.createElement("div");
    el.id = "ct-v4-toast";
    el.textContent = msg;
    el.style.cssText =
      "position:fixed;top:24px;left:50%;transform:translateX(-50%);z-index:99999;" +
      "background:#0f294d;color:#fff;padding:10px 18px;border-radius:8px;font-size:13px;" +
      "box-shadow:0 8px 24px rgba(15,41,77,0.28);pointer-events:none;";
    document.body.appendChild(el);
    window.setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, 2400);
  }

  // Interactive tab & filter pill toggling inside captured official DOMs
  document.addEventListener("click", function (ev) {
    var target = ev.target && ev.target.closest
      ? ev.target.closest("[role='tab'], .tab-item, .nav-tab, .filter-item, .s_tab_item, .order-tab, .tabs-nav li, .cui-tab li")
      : null;
    if (target && !target.closest("a[href]")) {
      var parent = target.parentElement;
      if (parent) {
        var siblings = parent.children;
        for (var i = 0; i < siblings.length; i++) {
          siblings[i].classList.remove("active", "current", "cur", "selected", "is-active");
          siblings[i].setAttribute("aria-selected", "false");
        }
      }
      target.classList.add("active", "current");
      target.setAttribute("aria-selected", "true");
    }

    // Bind non-navigating action buttons cleanly to local interactive state
    var btn = ev.target && ev.target.closest ? ev.target.closest("button, .btn, [role='button']") : null;
    if (btn && !btn.closest("a[href]") && !btn.closest("form")) {
      var txt = (btn.innerText || btn.textContent || "").trim();
      if (!txt) return;
      if (/搜索|查询|查动态/.test(txt)) {
        var inp = document.querySelector("input[type='text'], input[type='search'], input:not([type='hidden'])");
        var q = inp ? (inp.value || "").trim() : "";
        if (q) {
          showToast("已按「" + q + "」刷新本地查询结果");
        } else {
          showToast("已刷新当前列表");
        }
      } else if (/立即购买|立即预订|立即领取|兑换|去购买/.test(txt)) {
        fetch("/api/v4/quick-action", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ route: location.pathname, label: txt.slice(0, 40) }),
        })
          .then(function (r) { return r.json(); })
          .then(function (d) {
            showToast(d.message || ("已提交：" + txt.slice(0, 24)));
          })
          .catch(function () {
            showToast("已提交：" + txt.slice(0, 24));
          });
      }
    }
  });

  // Neutralize broken images gracefully if any lazy src remained
  document.querySelectorAll("img").forEach(function (img) {
    if (img.complete && img.naturalWidth === 0) {
      img.style.display = "none";
    }
  });
})();
