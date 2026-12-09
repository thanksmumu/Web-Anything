(function () {
  'use strict';

  function qs(sel) {
    return document.querySelector(sel);
  }

  function qsa(sel) {
    return Array.prototype.slice.call(document.querySelectorAll(sel));
  }

  var desktopFrame = qs('#dual-desktop-frame');
  var desktopViewport = qs('#dual-desktop-viewport');
  var mobileFrame = qs('#dual-mobile-frame');

  function fitDesktopFrame() {
    if (!desktopFrame || !desktopViewport) return;
    var availW = desktopViewport.clientWidth;
    var availH = desktopViewport.clientHeight;
    if (!availW || !availH) return;
    var targetW = 1280;
    if (availW < targetW) {
      var scale = availW / targetW;
      desktopFrame.style.width = targetW + 'px';
      desktopFrame.style.height = Math.ceil(availH / scale) + 'px';
      desktopFrame.style.transform = 'scale(' + scale.toFixed(4) + ')';
    } else {
      desktopFrame.style.width = '100%';
      desktopFrame.style.height = '100%';
      desktopFrame.style.transform = 'none';
    }
  }

  window.addEventListener('resize', fitDesktopFrame);
  fitDesktopFrame();
  var desktopUrlEl = qs('#dual-desktop-url');
  var mobileUrlEl = qs('#dual-mobile-url');
  var telemetryEl = qs('#dual-telemetry');
  var tipTextEl = qs('#dual-tip-text');
  var toastEl = qs('#dual-toast');

  var lastSnapshotKey = '';
  var toastTimer = null;

  function showDualToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('is-show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toastEl.classList.remove('is-show');
    }, 2400);
  }

  function setTip(msg) {
    if (tipTextEl) tipTextEl.textContent = msg;
  }

  function navDesktop(path) {
    if (!desktopFrame) return;
    desktopFrame.src = path;
    if (desktopUrlEl) desktopUrlEl.textContent = '桌面端 Web · ' + path;
  }

  function navMobile(path) {
    if (!mobileFrame) return;
    mobileFrame.src = path;
    if (mobileUrlEl) mobileUrlEl.textContent = 'App · ' + path;
  }

  function reloadBoth() {
    try {
      if (desktopFrame && desktopFrame.contentWindow) desktopFrame.contentWindow.location.reload();
    } catch (e) {
      if (desktopFrame) desktopFrame.src = desktopFrame.src;
    }
    try {
      if (mobileFrame && mobileFrame.contentWindow) mobileFrame.contentWindow.location.reload();
    } catch (e) {
      if (mobileFrame) mobileFrame.src = mobileFrame.src;
    }
    fetchSyncStatus(true);
  }

  function updateTelemetryDom(data) {
    var map = {
      '#dual-stat-orders': data.orders_count,
      '#dual-stat-upcoming': data.upcoming_count,
      '#dual-stat-unread': data.unread_count,
      '#dual-stat-points': data.points,
      '#dual-stat-favs': data.favorites_count
    };
    Object.keys(map).forEach(function (sel) {
      var el = qs(sel);
      if (el && map[sel] !== undefined) el.textContent = String(map[sel]);
    });

    var key = [
      data.orders_count,
      data.upcoming_count,
      data.unread_count,
      data.points,
      data.favorites_count,
      data.latest_order ? data.latest_order.id : ''
    ].join('|');

    if (lastSnapshotKey && key !== lastSnapshotKey && telemetryEl) {
      telemetryEl.classList.add('is-pulse');
      setTimeout(function () {
        telemetryEl.classList.remove('is-pulse');
      }, 900);
      lastSnapshotKey = key;
      return true;
    }
    lastSnapshotKey = key;
    return false;
  }

  function fetchSyncStatus(forcePulse, sourceFrame) {
    fetch('/api/mobile/sync-status', { headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data) return;
        var changed = updateTelemetryDom(data);
        if (forcePulse && telemetryEl) {
          telemetryEl.classList.add('is-pulse');
          setTimeout(function () { telemetryEl.classList.remove('is-pulse'); }, 600);
        }
        if (changed && sourceFrame === 'desktop') {
          try {
            if (mobileFrame && mobileFrame.contentWindow) {
              var mp = mobileFrame.contentWindow.location.pathname;
              if (mp === '/m' || mp.indexOf('/m/trips') === 0 || mp.indexOf('/m/messages') === 0 || mp.indexOf('/m/my') === 0) {
                mobileFrame.contentWindow.location.reload();
                showDualToast('桌面端状态变更，右侧 App 已实时同步');
              }
            }
          } catch (e) {}
        }
      })
      .catch(function () {});
  }

  function syncUrlLabels() {
    try {
      if (desktopFrame && desktopFrame.contentWindow && desktopFrame.contentWindow.location) {
        var dp = desktopFrame.contentWindow.location.pathname + desktopFrame.contentWindow.location.search;
        if (desktopUrlEl && dp) desktopUrlEl.textContent = '桌面端 Web · ' + dp;
      }
    } catch (e) {}
    try {
      if (mobileFrame && mobileFrame.contentWindow && mobileFrame.contentWindow.location) {
        var mp = mobileFrame.contentWindow.location.pathname + mobileFrame.contentWindow.location.search;
        if (mobileUrlEl && mp) mobileUrlEl.textContent = 'App · ' + mp;
      }
    } catch (e) {}
  }

  if (desktopFrame) {
    desktopFrame.addEventListener('load', function () {
      syncUrlLabels();
      fetchSyncStatus(false, 'desktop');
    });
  }
  if (mobileFrame) {
    mobileFrame.addEventListener('load', function () {
      syncUrlLabels();
      fetchSyncStatus(false, 'mobile');
    });
  }

  // Listen to Mobile Frame Mutation Events for Immediate Sync
  window.addEventListener('message', function (ev) {
    if (ev.origin !== window.location.origin) return;
    var msg = ev.data;
    if (!msg || msg.type !== 'ctrip-sync') return;
    if (msg.event === 'mobile-navigate') {
      if (mobileUrlEl && msg.detail && msg.detail.path) {
        mobileUrlEl.textContent = 'App · ' + msg.detail.path;
      }
      return;
    }
    fetchSyncStatus(true);
    if (msg.event === 'order-created') {
      showDualToast('手机端已落单，正在刷新左侧电脑端订单状态');
      try {
        if (desktopFrame && desktopFrame.contentWindow) {
          var p = desktopFrame.contentWindow.location.pathname;
          if (p.indexOf('/orders') === 0 || p.indexOf('/my/') === 0) {
            desktopFrame.contentWindow.location.reload();
          }
        }
      } catch (e) {}
    } else if (msg.event === 'daily-signin' || msg.event === 'message-read' || msg.event === 'message-read-all' || msg.event === 'favorite-toggle' || msg.event === 'order-cancelled') {
      try {
        if (desktopFrame && desktopFrame.contentWindow) {
          desktopFrame.contentWindow.location.reload();
        }
      } catch (e) {}
    }
  });

  // Quick-nav buttons
  qsa('[data-nav-desktop]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      navDesktop(btn.getAttribute('data-nav-desktop'));
    });
  });

  qsa('[data-nav-mobile]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      navMobile(btn.getAttribute('data-nav-mobile'));
    });
  });

  // 3 Guided Cross-Surface Demo Flows
  var demo1 = qs('#dual-demo-1');
  if (demo1) {
    demo1.addEventListener('click', function () {
      navDesktop('/hotels/results?destination=%E4%B8%8A%E6%B5%B7');
      navMobile('/m/trips');
      setTip('演示 1：在左侧桌面端选一家酒店下单 → 点击“同步刷新双端”即可在右侧 App“行程”立即看到新订单与入住电子凭证');
      showDualToast('已切换至：Web 订酒店 + App 行程同步');
    });
  }

  var demo2 = qs('#dual-demo-2');
  if (demo2) {
    demo2.addEventListener('click', function () {
      navMobile('/m/tickets/tk_sh_disney');
      navDesktop('/orders');
      setTip('演示 2：在右侧 App 预订上海迪士尼门票或接送机专车 → 左侧桌面端“订单中心”将实时呈现手机端新订单');
      showDualToast('已切换至：App 订门票 + Web 查订单');
    });
  }

  var demo3 = qs('#dual-demo-3');
  if (demo3) {
    demo3.addEventListener('click', function () {
      navMobile('/m');
      navDesktop('/my/home');
      setTip('演示 3：点击右侧 App 右下角“每日签到”或在“消息”页标已读 → 左侧电脑端顶栏未读红点与会员积分实时同步');
      showDualToast('已切换至：App 签到/读消息 + Web 顶栏同步');
    });
  }

  var syncBtn = qs('#dual-sync-refresh');
  if (syncBtn) {
    syncBtn.addEventListener('click', function () {
      reloadBoth();
      showDualToast('已同步刷新双端视口与共享状态');
    });
  }

  var resetBtn = qs('#dual-reset-btn');
  if (resetBtn) {
    resetBtn.addEventListener('click', function () {
      resetBtn.disabled = true;
      fetch('/api/reset', {
        method: 'POST',
        headers: { 'Accept': 'application/json' }
      })
        .then(function () {
          resetBtn.disabled = false;
          navDesktop('/');
          navMobile('/m');
          fetchSyncStatus(true);
          setTip('环境已恢复初始种子状态，可重新体验任意双端联动流程');
          showDualToast('已重置共享数据并恢复双端初始态');
        })
        .catch(function () {
          resetBtn.disabled = false;
          showDualToast('重置请求异常，请稍后重试');
        });
    });
  }

  fetchSyncStatus(false);
  setInterval(function () {
    fetchSyncStatus(false);
    syncUrlLabels();
  }, 2500);
})();
