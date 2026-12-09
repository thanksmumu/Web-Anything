'use strict';

(function () {
  function showToast(msg) {
    let el = document.getElementById('pv-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'pv-toast';
      el.className = 'pv-toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add('is-show');
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove('is-show'), 2200);
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // ── 1. Community: Like / Follow / Comment / Gallery / TripAsk / Buddy ──
  document.addEventListener('click', async (e) => {
    const likeBtn = e.target.closest('[data-pc-like]');
    if (likeBtn) {
      e.preventDefault();
      e.stopPropagation();
      const slug = likeBtn.getAttribute('data-pc-like');
      try {
        const res = await fetch('/api/mobile/community/' + encodeURIComponent(slug) + '/like', { method: 'POST' });
        const data = await res.json();
        if (!data.ok) return;
        document.querySelectorAll('[data-pc-like="' + slug + '"]').forEach((btn) => {
          btn.classList.toggle('pv-btn--liked', !!data.liked);
          btn.classList.toggle('pv-btn--ghost', !data.liked);
          const lbl = btn.querySelector('[data-pc-like-label]');
          if (lbl) lbl.textContent = data.liked ? '已点赞' : '点赞';
          const cnt = btn.querySelector('[data-pc-like-count]');
          if (cnt) cnt.textContent = String(data.likes_count);
        });
        showToast(data.liked ? '点赞成功（已同步至手机端）' : '已取消点赞');
      } catch (err) {
        showToast('点赞失败，请重试');
      }
      return;
    }

    const followBtn = e.target.closest('[data-pc-follow]');
    if (followBtn) {
      e.preventDefault();
      e.stopPropagation();
      const author = followBtn.getAttribute('data-pc-follow');
      try {
        const res = await fetch('/api/mobile/community/follow', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ author }),
        });
        const data = await res.json();
        if (!data.ok) return;
        document.querySelectorAll('[data-pc-follow]').forEach((btn) => {
          if (btn.getAttribute('data-pc-follow') !== author) return;
          btn.textContent = data.followed ? '已关注 ✓' : '+ 关注';
          btn.classList.toggle('pv-btn--blue', !!data.followed);
          btn.classList.toggle('pv-btn--ghost', !data.followed);
        });
        showToast(data.followed ? '已关注 ' + author : '已取消关注');
      } catch (err) {
        showToast('关注操作失败');
      }
      return;
    }

    const thumbBtn = e.target.closest('[data-pc-gallery-thumb]');
    if (thumbBtn) {
      const url = thumbBtn.getAttribute('data-pc-gallery-thumb');
      const hero = document.getElementById('pc-comm-detail-hero');
      if (hero && url) hero.src = url;
      document.querySelectorAll('[data-pc-gallery-thumb]').forEach((b) => {
        b.classList.toggle('is-active', b === thumbBtn);
      });
      return;
    }

    const buddyBtn = e.target.closest('[data-pc-buddy]');
    if (buddyBtn) {
      const name = buddyBtn.getAttribute('data-pc-buddy');
      buddyBtn.textContent = '已打招呼 ✓';
      buddyBtn.disabled = true;
      showToast('已向 ' + name + ' 发送结伴邀请！');
      return;
    }

    // Favorite toggle on attractions
    const favBtn = e.target.closest('[data-pc-fav-ticket]');
    if (favBtn) {
      e.preventDefault();
      const payload = {
        item_type: 'ticket',
        item_id: favBtn.getAttribute('data-pc-fav-ticket'),
        title: favBtn.getAttribute('data-title') || '',
        city: favBtn.getAttribute('data-city') || '',
        price: Number(favBtn.getAttribute('data-price') || 0),
        score: Number(favBtn.getAttribute('data-score') || 4.8),
        image: favBtn.getAttribute('data-image') || '',
        url: '/attractions/ticket/' + favBtn.getAttribute('data-pc-fav-ticket'),
      };
      try {
        const res = await fetch('/api/favorites/toggle', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        const saved = !!(data.favorited ?? data.saved ?? data.active);
        favBtn.classList.toggle('pv-btn--liked', saved);
        favBtn.classList.toggle('pv-btn--ghost', !saved);
        favBtn.textContent = saved ? '♥ 已收藏' : '♡ 收藏景点';
        showToast(saved ? '已加入我的收藏' : '已取消收藏');
      } catch (err) {
        showToast('收藏失败，请重试');
      }
      return;
    }

    // Car instant booking modal
    const bookCarBtn = e.target.closest('[data-pc-book-car]');
    if (bookCarBtn) {
      const modal = document.getElementById('pc-car-modal');
      if (!modal) return;
      const carId = bookCarBtn.getAttribute('data-pc-book-car');
      const name = bookCarBtn.getAttribute('data-name') || '';
      const pickup = bookCarBtn.getAttribute('data-pickup') || '';
      const price = Number(bookCarBtn.getAttribute('data-price') || 0);
      const mode = bookCarBtn.getAttribute('data-mode') || 'rental';
      document.getElementById('pc-car-modal-id').value = carId;
      document.getElementById('pc-car-modal-title').textContent = '预订 · ' + name;
      document.getElementById('pc-car-modal-sub').textContent = '取车/上车点：' + pickup + ' · 单价 ¥' + price;
      modal.dataset.unitPrice = String(price);
      modal.dataset.mode = mode;
      const daysWrap = document.getElementById('pc-car-days-wrap');
      if (daysWrap) daysWrap.style.display = mode === 'transfer' ? 'none' : '';
      updateCarTotal();
      modal.classList.add('is-open');
      return;
    }

    // Bus/Ferry instant booking modal
    const bookRouteBtn = e.target.closest('[data-pc-book-route]');
    if (bookRouteBtn) {
      const modal = document.getElementById('pc-bf-modal');
      if (!modal) return;
      const rid = bookRouteBtn.getAttribute('data-pc-book-route');
      const label = bookRouteBtn.getAttribute('data-label') || '';
      const sub = bookRouteBtn.getAttribute('data-sub') || '';
      const price = Number(bookRouteBtn.getAttribute('data-price') || 0);
      document.getElementById('pc-bf-modal-id').value = rid;
      document.getElementById('pc-bf-modal-title').textContent = '预订 · ' + label;
      document.getElementById('pc-bf-modal-sub').textContent = sub;
      modal.dataset.unitPrice = String(price);
      updateBfTotal();
      modal.classList.add('is-open');
      return;
    }

    // Close modals
    if (e.target.closest('[data-pv-close-modal]') || e.target.classList.contains('pv-modal-backdrop')) {
      document.querySelectorAll('.pv-modal-backdrop.is-open').forEach((m) => m.classList.remove('is-open'));
      return;
    }

    // Wallet Top-Up quick buttons
    const topupBtn = e.target.closest('[data-pc-topup]');
    if (topupBtn) {
      const amount = Number(topupBtn.getAttribute('data-pc-topup') || 0);
      if (amount > 0) await doTopup(amount);
      return;
    }

    // Daily Sign-in on Finance page
    const signinBtn = e.target.closest('#pc-daily-signin');
    if (signinBtn) {
      try {
        const res = await fetch('/api/mobile/daily-signin', { method: 'POST' });
        const data = await res.json();
        if (data.ok) {
          document.querySelectorAll('[data-wallet-points]').forEach((el) => {
            el.textContent = String(data.points);
          });
          signinBtn.textContent = '今日已签到 (+20积分)';
          signinBtn.disabled = true;
          showToast(data.already ? '今日已签到过啦～' : '签到成功！积分 +20（PC与手机端同步）');
        }
      } catch (err) {
        showToast('签到失败');
      }
      return;
    }

    // Claim Coupon
    const couponBtn = e.target.closest('[data-pc-claim-coupon]');
    if (couponBtn) {
      const name = couponBtn.getAttribute('data-pc-claim-coupon');
      try {
        const res = await fetch('/api/wallet/coupon-claim', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name }),
        });
        const data = await res.json();
        if (data.ok) {
          document.querySelectorAll('[data-wallet-coupons]').forEach((el) => {
            el.textContent = String(data.coupons_count);
          });
          couponBtn.textContent = '已领取 ✓';
          couponBtn.disabled = true;
          showToast('领券成功：' + name);
        }
      } catch (err) {
        showToast('领券失败');
      }
      return;
    }

    // Swap origin & destination on Bus/Ferry
    if (e.target.closest('#pc-bf-swap')) {
      const o = document.getElementById('pc-bf-origin');
      const d = document.getElementById('pc-bf-dest');
      if (o && d) {
        const tmp = o.value;
        o.value = d.value;
        d.value = tmp;
      }
      return;
    }
  });

  // ── 2. Community Detail Comment Submit & TripAsk Submit ──
  const detailForm = document.getElementById('pc-comm-comment-form');
  if (detailForm) {
    detailForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const slug = detailForm.getAttribute('data-slug');
      const input = detailForm.querySelector('input[name="content"]');
      const content = (input && input.value || '').trim();
      if (!content) {
        showToast('请输入评论内容');
        return;
      }
      try {
        const res = await fetch('/api/mobile/community/' + encodeURIComponent(slug) + '/comment', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content }),
        });
        const data = await res.json();
        if (!data.ok) {
          showToast(data.error || '发送失败');
          return;
        }
        input.value = '';
        const list = document.getElementById('pc-comm-comments-list');
        const empty = document.getElementById('pc-comm-empty');
        if (empty) empty.remove();
        if (list && data.comment) {
          const c = data.comment;
          const div = document.createElement('div');
          div.style.cssText = 'padding:12px 14px;background:#f8fafc;border-radius:10px;border:1px solid #e5ecf5;';
          div.innerHTML =
            '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">' +
              '<div style="display:flex;align-items:center;gap:8px;">' +
                '<img src="' + escapeHtml(c.avatar) + '" alt="" style="width:24px;height:24px;border-radius:50%;object-fit:cover;">' +
                '<strong style="font-size:13px;color:#0f294d;">' + escapeHtml(c.author) + '</strong>' +
              '</div>' +
              '<span style="font-size:11.5px;color:#94a3b8;">' + escapeHtml(c.created_at) + '</span>' +
            '</div>' +
            '<div style="font-size:13px;color:#334155;line-height:1.6;">' + escapeHtml(c.content) + '</div>';
          list.prepend(div);
        }
        document.querySelectorAll('[data-pc-comment-count]').forEach((el) => {
          el.textContent = String(data.comment_count);
        });
        showToast('评论发表成功（已同步至手机端）');
      } catch (err) {
        showToast('评论发送失败');
      }
    });
  }

  const tripAskForm = document.getElementById('pc-trip-ask-form');
  if (tripAskForm) {
    tripAskForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const input = tripAskForm.querySelector('input[name="question"]');
      const question = (input && input.value || '').trim();
      if (question.length < 2) {
        showToast('请输入至少 2 个字的旅行求助问题');
        return;
      }
      try {
        const res = await fetch('/api/mobile/community/trip-ask', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question }),
        });
        const data = await res.json();
        if (!data.ok) {
          showToast(data.error || '发布失败');
          return;
        }
        input.value = '';
        const list = document.getElementById('pc-trip-ask-list');
        if (list && data.item) {
          const a = data.item;
          const card = document.createElement('div');
          card.style.cssText = 'padding:10px 12px;background:#ffffff;border-radius:9px;border:1px solid #dbeafe;';
          card.innerHTML =
            '<div style="font-size:13px;font-weight:700;color:#0f294d;">' + escapeHtml(a.question) + '</div>' +
            '<div style="font-size:12px;color:#475569;margin-top:4px;">' + escapeHtml(a.answer) + '</div>' +
            '<div style="font-size:11px;color:#94a3b8;margin-top:3px;">' + escapeHtml(a.author) + ' · ' + escapeHtml(a.created_at) + '</div>';
          list.prepend(card);
        }
        showToast('求助已发布，同路人已秒回！');
      } catch (err) {
        showToast('求助发布失败');
      }
    });
  }

  // ── 3. Attractions L2 Live Price Calculator ──
  const ticketForm = document.getElementById('pc-ticket-book-form');
  if (ticketForm) {
    const updateTicketPrice = () => {
      const selected = ticketForm.querySelector('input[name="sku_idx"]:checked');
      const qtyInput = ticketForm.querySelector('input[name="quantity"]');
      const totalEl = document.getElementById('pc-ticket-total');
      if (!selected || !qtyInput || !totalEl) return;
      const unit = Number(selected.getAttribute('data-price') || 0);
      const qty = Math.max(1, Number(qtyInput.value || 1));
      totalEl.textContent = '¥' + Math.round(unit * qty);
      ticketForm.querySelectorAll('.pv-sku-item').forEach((row) => {
        const radio = row.querySelector('input[type="radio"]');
        row.classList.toggle('is-selected', !!(radio && radio.checked));
      });
    };
    ticketForm.addEventListener('change', updateTicketPrice);
    ticketForm.addEventListener('input', updateTicketPrice);
    updateTicketPrice();
  }

  // ── 4. Car & Bus/Ferry Modal Live Total Calculators ──
  function updateCarTotal() {
    const modal = document.getElementById('pc-car-modal');
    if (!modal) return;
    const unit = Number(modal.dataset.unitPrice || 0);
    const mode = modal.dataset.mode || 'rental';
    const daysEl = document.getElementById('pc-car-days');
    const days = mode === 'transfer' ? 1 : Math.max(1, Number((daysEl && daysEl.value) || 1));
    const totalEl = document.getElementById('pc-car-modal-total');
    if (totalEl) totalEl.textContent = '¥' + Math.round(unit * days);
  }
  const carDaysInput = document.getElementById('pc-car-days');
  if (carDaysInput) carDaysInput.addEventListener('input', updateCarTotal);

  function updateBfTotal() {
    const modal = document.getElementById('pc-bf-modal');
    if (!modal) return;
    const unit = Number(modal.dataset.unitPrice || 0);
    const qtyEl = document.getElementById('pc-bf-qty');
    const qty = Math.max(1, Number((qtyEl && qtyEl.value) || 1));
    const totalEl = document.getElementById('pc-bf-modal-total');
    if (totalEl) totalEl.textContent = '¥' + Math.round(unit * qty);
  }
  const bfQtyInput = document.getElementById('pc-bf-qty');
  if (bfQtyInput) bfQtyInput.addEventListener('input', updateBfTotal);

  // ── 5. Finance Custom Top-up Form ──
  async function doTopup(amount) {
    try {
      const res = await fetch('/api/wallet/topup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ amount }),
      });
      const data = await res.json();
      if (!data.ok) {
        showToast(data.error || '充值失败');
        return;
      }
      document.querySelectorAll('[data-wallet-balance]').forEach((el) => {
        el.textContent = '¥' + Number(data.wallet_balance).toFixed(2).replace(/\.00$/, '');
      });
      showToast('充值成功 +¥' + amount + '（PC 与手机端余额实时同步）');
    } catch (err) {
      showToast('充值请求失败');
    }
  }
  const topupForm = document.getElementById('pc-topup-form');
  if (topupForm) {
    topupForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const input = topupForm.querySelector('input[name="amount"]');
      const amount = Number((input && input.value) || 0);
      if (amount <= 0) {
        showToast('请输入有效充值金额');
        return;
      }
      await doTopup(amount);
      if (input) input.value = '';
    });
  }
})();
