'use strict';
(() => {
  const qs = (sel, root = document) => root.querySelector(sel);
  const qsa = (sel, root = document) => [...root.querySelectorAll(sel)];

  // 1. Dynamic Hotel Detail: room filters + favorite toggle + date form sync
  const favBtn = qs('#hotel-favorite-btn');
  if (favBtn) {
    favBtn.addEventListener('click', async () => {
      const payload = {
        item_type: 'hotel',
        item_id: favBtn.dataset.hotelId,
        title: favBtn.dataset.hotelName,
        city: favBtn.dataset.hotelCity,
        price: Number(favBtn.dataset.hotelPrice || 0),
        score: Number(favBtn.dataset.hotelScore || 4.7),
        image: favBtn.dataset.hotelImage,
        url: '/hotels/' + favBtn.dataset.hotelId,
      };
      try {
        const resp = await fetch('/api/favorites/toggle', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (resp.ok) {
          const data = await resp.json();
          favBtn.classList.toggle('favorited', data.favorited);
          favBtn.setAttribute('aria-pressed', String(data.favorited));
          const txt = qs('.hd-fav-text', favBtn);
          if (txt) txt.textContent = data.favorited ? '已收藏' : '收藏酒店';
        }
      } catch (_) {}
    });
  }

  const filterPills = qsa('.hd-filter-pill');
  const roomCards = qsa('.hd-room-card');
  if (filterPills.length && roomCards.length) {
    filterPills.forEach(pill => {
      pill.addEventListener('click', () => {
        filterPills.forEach(p => p.classList.remove('active'));
        pill.classList.add('active');
        const mode = pill.dataset.filter;
        roomCards.forEach(card => {
          let show = true;
          if (mode === 'breakfast') show = card.dataset.hasBreakfast === '1';
          else if (mode === 'free_cancel') show = card.dataset.freeCancel === '1';
          else if (mode === 'king') show = (card.dataset.bed || '').includes('大床');
          else if (mode === 'twin') show = (card.dataset.bed || '').includes('双') || (card.dataset.bed || '').includes('2张');
          card.hidden = !show;
        });
      });
    });
  }

  // 2. Hotel Booking Form (/hotels/<id>/book)
  const bookForm = qs('#hotel-booking-form');
  if (!bookForm) return;

  const checkinInput = qs('#hb-checkin');
  const checkoutInput = qs('#hb-checkout');
  const roomsInput = qs('#hb-rooms-val');
  const roomsDisplay = qs('#hb-rooms-display');
  const nightsDisplay = qs('#hb-nights-display');
  const subtotalDisplay = qs('#hb-subtotal-display');
  const couponDisplay = qs('#hb-coupon-display');
  const totalDisplay = qs('#hb-total-display');
  const totalBarDisplay = qs('#hb-bar-total');
  const unitPrice = Number(bookForm.dataset.unitPrice || 0);

  const recalc = () => {
    const ci = new Date(checkinInput.value + 'T00:00:00Z');
    let co = new Date(checkoutInput.value + 'T00:00:00Z');
    if (Number.isNaN(ci.getTime()) || Number.isNaN(co.getTime()) || co <= ci) {
      co = new Date(ci.getTime() + 86400000);
      checkoutInput.value = co.toISOString().slice(0, 10);
    }
    let nights = Math.round((co - ci) / 86400000);
    if (nights > 31) {
      nights = 31;
      checkoutInput.value = new Date(ci.getTime() + 31 * 86400000).toISOString().slice(0, 10);
    }
    const rooms = Math.max(1, Math.min(10, Number(roomsInput.value || 1)));
    roomsInput.value = String(rooms);
    if (roomsDisplay) roomsDisplay.textContent = rooms + '间';
    if (nightsDisplay) nightsDisplay.textContent = nights + '晚';

    const subtotal = unitPrice * rooms * nights;
    const coupon = subtotal >= 300 ? 30 : subtotal >= 150 ? 15 : 0;
    const total = Math.max(1, subtotal - coupon);
    if (subtotalDisplay) subtotalDisplay.textContent = '¥' + subtotal;
    if (couponDisplay) couponDisplay.textContent = coupon > 0 ? '-¥' + coupon : '¥0';
    if (totalDisplay) totalDisplay.textContent = '¥' + total;
    if (totalBarDisplay) totalBarDisplay.textContent = '¥' + total;
  };

  checkinInput?.addEventListener('change', recalc);
  checkoutInput?.addEventListener('change', recalc);
  qs('#hb-rooms-minus')?.addEventListener('click', () => {
    roomsInput.value = String(Math.max(1, Number(roomsInput.value || 1) - 1));
    recalc();
  });
  qs('#hb-rooms-plus')?.addEventListener('click', () => {
    roomsInput.value = String(Math.min(10, Number(roomsInput.value || 1) + 1));
    recalc();
  });

  // Frequent passenger quick-fill chips
  const guestNameInput = qs('#hb-guest-name');
  const phoneInput = qs('#hb-phone');
  qsa('.hb-pax-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      qsa('.hb-pax-chip').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      if (guestNameInput) guestNameInput.value = chip.dataset.name || '';
      if (phoneInput && chip.dataset.phone) phoneInput.value = chip.dataset.phone;
    });
  });

  // Dynamic + 新增住客
  const extraContainer = qs('#hb-extra-guests');
  const addGuestBtn = qs('#hb-add-guest');
  if (addGuestBtn && extraContainer) {
    addGuestBtn.addEventListener('click', () => {
      const idx = extraContainer.children.length + 2;
      if (idx > 6) return;
      const row = document.createElement('div');
      row.className = 'hb-field';
      row.style.marginTop = '10px';
      row.innerHTML =
        '<label>同住人 ' + idx + ' 姓名</label>' +
        '<div style="display:flex;gap:8px;">' +
        '<input type="text" name="extra_guest" class="hb-input" placeholder="请填写同住人姓名">' +
        '<button type="button" class="hb-remove-guest" style="border:1px solid #cfd8e3;background:#fff;border-radius:6px;padding:0 12px;cursor:pointer;color:#666;">移除</button>' +
        '</div>';
      row.querySelector('.hb-remove-guest').addEventListener('click', () => row.remove());
      extraContainer.append(row);
    });
  }

  // Client validation feedback
  const errBox = qs('#hotel-book-error');
  bookForm.addEventListener('submit', event => {
    const name = (guestNameInput?.value || '').trim();
    const phone = (phoneInput?.value || '').trim();
    if (name.length < 2) {
      event.preventDefault();
      if (errBox) { errBox.textContent = '请填写有效的住客姓名（至少2个字符）'; errBox.hidden = false; }
      guestNameInput?.focus();
      return;
    }
    if (!/^1\d{10}$/.test(phone)) {
      event.preventDefault();
      if (errBox) { errBox.textContent = '请填写有效的11位中国大陆手机号码'; errBox.hidden = false; }
      phoneInput?.focus();
      return;
    }
    if (errBox) errBox.hidden = true;
  });

  recalc();
})();
