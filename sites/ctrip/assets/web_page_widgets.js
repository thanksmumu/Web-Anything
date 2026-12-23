(function () {
  "use strict";

  function initShellToggle() {
    document.querySelectorAll("[data-toggle-rail-compact]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        document.body.classList.toggle("ctrip-rail-compact");
      });
    });
    document.querySelectorAll("[data-action-print]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        window.print();
      });
    });
  }

  function initHotelsHome() {
    var tabs = document.querySelectorAll(".hh-tab");
    var cards = document.querySelectorAll("#hh-hotel-grid .hh-card");
    var destInput = document.getElementById("hh-dest");
    if (!tabs.length || !cards.length) return;
    tabs.forEach(function (btn) {
      btn.addEventListener("click", function () {
        tabs.forEach(function (t) {
          t.classList.remove("active");
        });
        btn.classList.add("active");
        var city = btn.dataset.city;
        if (destInput) destInput.value = city;
        var matched = 0;
        cards.forEach(function (c) {
          if (c.dataset.hotelCity === city) matched++;
        });
        cards.forEach(function (c, idx) {
          if (matched > 0) {
            c.style.display = c.dataset.hotelCity === city ? "" : "none";
          } else {
            c.style.display = idx < 8 ? "" : "none";
          }
        });
      });
    });
  }

  function initAccountFavorites() {
    var tabs = document.querySelectorAll("#mf-tabs .mf-tab");
    var dropCb = document.getElementById("mf-drop-cb");
    var dropChip = document.getElementById("mf-drop-chip");
    var batchBtn = document.getElementById("mf-batch-btn");
    var cards = document.querySelectorAll("#mf-grid .mf-card");
    var cnt = document.getElementById("mf-count");
    if (!tabs.length && !dropCb && !batchBtn) return;
    var curType = "all";

    function applyFilter() {
      var shown = 0;
      var onlyDrop = Boolean(dropCb && dropCb.checked);
      if (dropChip) dropChip.classList.toggle("active", onlyDrop);
      cards.forEach(function (c) {
        var okType = curType === "all" || c.dataset.ftype === curType;
        var okDrop = !onlyDrop || c.dataset.drop === "1";
        var vis = okType && okDrop;
        c.style.display = vis ? "" : "none";
        if (vis) shown++;
      });
      if (cnt) cnt.textContent = String(shown);
    }

    tabs.forEach(function (t) {
      t.addEventListener("click", function () {
        tabs.forEach(function (x) {
          x.classList.remove("active");
        });
        t.classList.add("active");
        curType = t.dataset.ftype || "all";
        applyFilter();
      });
    });
    if (dropCb) dropCb.addEventListener("change", applyFilter);
    if (batchBtn) {
      batchBtn.addEventListener("click", function () {
        batchBtn.classList.toggle("active");
        batchBtn.textContent = batchBtn.classList.contains("active") ? "完成管理" : "批量管理";
      });
    }
  }

  function initAccountHome() {
    var tabs = document.querySelectorAll("#mh-order-tabs .mh-tab");
    var rows = document.querySelectorAll("#mh-order-list .mh-ord-row");
    if (!tabs.length) return;
    tabs.forEach(function (t) {
      t.addEventListener("click", function () {
        tabs.forEach(function (x) {
          x.classList.remove("active");
        });
        t.classList.add("active");
        var st = t.dataset.ostatus;
        rows.forEach(function (r) {
          r.style.display = st === "all" || r.dataset.status === st ? "" : "none";
        });
      });
    });
  }

  function initAccountPassengers() {
    var q = document.getElementById("pax-search-q");
    var btn = document.getElementById("pax-search-btn");
    var allCb = document.getElementById("pax-check-all");
    if (!q && !btn && !allCb) return;

    function doFilter() {
      var term = ((q && q.value) || "").trim().toLowerCase();
      document.querySelectorAll("#pax-table .pax-row").forEach(function (r) {
        r.style.display =
          !term || (r.dataset.name || "").toLowerCase().includes(term) ? "" : "none";
      });
    }

    if (btn) btn.addEventListener("click", doFilter);
    if (q) {
      q.addEventListener("keydown", function (e) {
        if (e.key === "Enter") doFilter();
      });
    }
    if (allCb) {
      allCb.addEventListener("change", function () {
        document.querySelectorAll(".pax-cb").forEach(function (c) {
          c.checked = allCb.checked;
        });
      });
    }
  }

  function initForexCalculator() {
    var cny = document.getElementById("fx-cny");
    var cur = document.getElementById("fx-cur");
    var out = document.getElementById("fx-out");
    if (!cny || !cur || !out) return;

    function calc() {
      var v = parseFloat(cny.value || "0") || 0;
      var r = parseFloat(cur.value || "1") || 1;
      out.textContent = (v / r).toFixed(2);
    }

    cny.addEventListener("input", calc);
    cur.addEventListener("change", calc);
    calc();
  }

  function initServiceChat() {
    var box = document.getElementById("sc-messages");
    var inp = document.getElementById("sc-input");
    var form = document.getElementById("sc-form");
    if (!box || !inp || !form) return;

    function appendUser(txt) {
      var d = document.createElement("div");
      d.className = "sc-msg user";
      d.innerHTML = '<div class="sc-bubble"></div>';
      d.querySelector(".sc-bubble").textContent = txt;
      box.appendChild(d);
      box.scrollTop = box.scrollHeight;
    }

    function appendAgent(txt) {
      var d = document.createElement("div");
      d.className = "sc-msg";
      d.innerHTML =
        '<span class="sc-avatar" style="width:28px;height:28px;font-size:13px;flex-shrink:0;">🎧</span><div class="sc-bubble"></div>';
      d.querySelector(".sc-bubble").textContent = txt;
      box.appendChild(d);
      box.scrollTop = box.scrollHeight;
    }

    function replyFor(txt) {
      if (txt.includes("人工"))
        return "已为您优先接入黄金贵宾人工专席（工号 8026，预计等待 < 15 秒），您也可直接拨打 95010 贵宾专线。";
      if (txt.includes("发票"))
        return "您可以在「我的携程 → 发票抬头」维护抬头信息，并在对应订单详情页点击「申请开票」，电子发票将在 24 小时内发送至您的邮箱。";
      if (txt.includes("机票") || txt.includes("退票") || txt.includes("改签"))
        return "国内机票退改签费按航司舱位规则执行；您可以前往「全部订单 → 订单详情」点击「申请退款/改签」，系统将实时试算可退金额。";
      if (txt.includes("酒店") || txt.includes("取消") || txt.includes("入住"))
        return "标注「免费取消」的酒店订单在入住当日 18:00 前均可全额无损取消，支持在订单详情页一键操作退款或修改入住日期。";
      if (txt.includes("订单"))
        return "已收到您的订单卡片！经核实该订单保障正常生效中，如需办理改期、退单或发票开具，请直接告诉我您的具体诉求。";
      return (
        "已收到您的咨询：「" +
        txt +
        "」。建议您可前往对应订单详情页自助办理，或点击「转人工」由专属客服为您一对一处理。"
      );
    }

    function sendText(txt) {
      var clean = (txt || "").trim();
      if (!clean) return;
      appendUser(clean);
      setTimeout(function () {
        appendAgent(replyFor(clean));
      }, 260);
    }

    document.querySelectorAll("[data-sc-send]").forEach(function (el) {
      el.addEventListener("click", function () {
        sendText(el.getAttribute("data-sc-send") || "");
      });
    });
    document.querySelectorAll("[data-sc-agent-msg]").forEach(function (el) {
      el.addEventListener("click", function () {
        appendAgent(el.getAttribute("data-sc-agent-msg") || "");
      });
    });

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      sendText(inp.value);
      inp.value = "";
    });
    inp.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendText(inp.value);
        inp.value = "";
      }
    });
  }

  function boot() {
    initShellToggle();
    initHotelsHome();
    initAccountFavorites();
    initAccountHome();
    initAccountPassengers();
    initForexCalculator();
    initServiceChat();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
