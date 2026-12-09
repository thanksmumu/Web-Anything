'use strict';

(() => {
  const state = document.body.dataset.capture || '';
  if (!state.startsWith('gift-')) return;

  /* =========================================================
     1. Gift Home (/gifts)
     ========================================================= */
  if (state === 'gift-home') {
    // Collapsible Enterprise Dock (never obstructs 3rd card)
    const dockToggle = document.getElementById('gf-float-toggle');
    const dockPopover = document.getElementById('gf-float-popover');
    const dockClose = document.getElementById('gf-float-close');
    if (dockToggle && dockPopover) {
      const setOpen = open => {
        dockPopover.hidden = !open;
        dockToggle.setAttribute('aria-expanded', String(open));
      };
      dockToggle.addEventListener('click', () => setOpen(dockPopover.hidden));
      dockClose?.addEventListener('click', () => setOpen(false));
    }

    // Category tabs instant client-side filter + URL sync (only when all cards present, else normal nav)
    const tabContainer = document.getElementById('gift-category-tabs');
    const grid = document.getElementById('gift-card-grid');
    const countEl = document.getElementById('gf-visible-count');
    if (tabContainer && grid) {
      const allCards = [...grid.querySelectorAll('.gf-card')];
      const isFullListLoaded = !new URLSearchParams(location.search).get('category');

      tabContainer.querySelectorAll('.gf-tab').forEach(tab => {
        tab.addEventListener('click', event => {
          if (!isFullListLoaded) return; // Let server render the newly selected category cleanly
          event.preventDefault();
          const cat = tab.dataset.giftCat || '';
          tabContainer.querySelectorAll('.gf-tab').forEach(t => {
            const active = (t.dataset.giftCat || '') === cat;
            t.classList.toggle('active', active);
            t.setAttribute('aria-selected', String(active));
          });
          let shown = 0;
          allCards.forEach(card => {
            const match = !cat || card.dataset.cardCategory === cat;
            card.style.display = match ? '' : 'none';
            if (match) shown += 1;
          });
          if (countEl) countEl.textContent = String(shown);
          const nextUrl = cat ? '/gifts?category=' + encodeURIComponent(cat) : '/gifts';
          history.replaceState(null, '', nextUrl);
        });
      });
    }
    return;
  }

  /* =========================================================
     2. Gift Error Page Recovery (if visited explicitly)
     ========================================================= */
  if (state === 'gift-error') {
    const close = document.getElementById('okBtn');
    if (close) {
      close.setAttribute('role', 'button');
      close.tabIndex = 0;
      close.addEventListener('click', event => {
        event.preventDefault();
        const params = new URLSearchParams(location.search);
        params.delete('state');
        location.href = location.pathname + (params.toString() ? '?' + params.toString() : '');
      });
    }
    return;
  }

  /* =========================================================
     3. Gift Detail & Purchase (/gifts/virtual/<card_id>)
     ========================================================= */
  const form = document.getElementById('gift-order-form');
  const list = document.getElementById('constants');
  if (!form || !list) return;

  const parameters = new URLSearchParams(location.search);
  const amounts = document.getElementById('amounts');
  const totalEl = document.getElementById('totalAmount');
  const buyBtn = document.getElementById('goBooking');
  const buyHint = document.getElementById('goBookingHint');
  const itemsHidden = document.getElementById('gift-items-json');
  const deliveryInput = document.getElementById('gift-delivery-input');
  const addressWrap = document.getElementById('gift-address-wrap');
  const addressInput = document.getElementById('gift-shipping-address');
  const customInput = document.getElementById('gift-custom-amount');
  const customBtn = document.getElementById('addCustom');
  const customErr = document.getElementById('customErrorHint');
  const recipientNameInput = document.getElementById('gift-recipient-name');
  const recipientPhoneInput = document.getElementById('gift-recipient-phone');
  const blessingInput = document.getElementById('gift-blessing');

  const cardTitle = form.dataset.cardTitle || '携程礼品卡';
  const cardScope = form.dataset.cardScope || '任我行';
  const cardType = form.dataset.cardType || '电子卡';
  const customMin = Number(form.dataset.customMin) || 100;
  const customMax = Number(form.dataset.customMax) || 1000;
  let presetFaces = [200, 500, 800, 1000];
  try {
    presetFaces = JSON.parse(form.dataset.presetFaces || '[200,500,800,1000]');
  } catch (_) {
    presetFaces = [200, 500, 800, 1000];
  }

  const rows = new Map();
  let restoring = true;

  // Delivery mode switching
  document.querySelectorAll('.gfd-delivery-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      const mode = btn.dataset.delivery || '电子卡-获取券密';
      document.querySelectorAll('.gfd-delivery-pill').forEach(b => {
        b.classList.toggle('current', b === btn);
      });
      if (deliveryInput) deliveryInput.value = mode;
      const isPhysical = mode.includes('实体');
      if (addressWrap) addressWrap.hidden = !isPhysical;
    });
  });

  // Quick-fill recipient buttons & blessing chips
  const selfBtn = document.getElementById('gf-fill-self');
  selfBtn?.addEventListener('click', () => {
    if (recipientNameInput) recipientNameInput.value = selfBtn.dataset.selfName || '林小雨';
    if (recipientPhoneInput) recipientPhoneInput.value = selfBtn.dataset.selfPhone || '13800138026';
  });
  document.getElementById('gf-clear-recipient')?.addEventListener('click', () => {
    if (recipientNameInput) {
      recipientNameInput.value = '';
      recipientNameInput.focus();
    }
    if (recipientPhoneInput) recipientPhoneInput.value = '';
  });
  document.querySelectorAll('.gf-bless-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      if (blessingInput) blessingInput.value = chip.dataset.text || '';
    });
  });

  const showCustomError = msg => {
    if (!customErr) return;
    if (msg) {
      customErr.textContent = msg;
      customErr.hidden = false;
    } else {
      customErr.textContent = '';
      customErr.hidden = true;
    }
  };

  const update = () => {
    let sum = 0;
    const selectedItems = [];

    if (amounts) {
      amounts.querySelectorAll('li:not(.total)').forEach(el => el.remove());
    }

    [...list.children].forEach(row => {
      const face = Number(row.dataset.faceValue);
      const input = row.querySelector('input');
      const count = Math.min(999, Math.max(0, Number(input?.value) || 0));
      const minus = row.querySelector('.cm-icon-minus');
      const plus = row.querySelector('.cm-icon-plus');

      row.classList.toggle('has-qty', count > 0);
      minus?.classList.toggle('cm-can-minus', count > 0);
      plus?.classList.toggle('cm-can-plus', count < 999);
      minus?.setAttribute('aria-disabled', String(count === 0));
      plus?.setAttribute('aria-disabled', String(count === 999));

      if (count > 0) {
        sum += face * count;
        selectedItems.push({ face, qty: count });
        parameters.set('q' + face, String(count));
        if (amounts) {
          const li = document.createElement('li');
          const left = document.createElement('span');
          left.textContent = `${cardTitle}（${cardScope} ${cardType}）`;
          const right = document.createElement('strong');
          right.textContent = `¥${face} × ${count}张 = ¥${face * count}`;
          li.append(left, right);
          amounts.insertBefore(li, amounts.querySelector('.total'));
        }
      } else {
        parameters.delete('q' + face);
      }
    });

    const customList = [...list.children]
      .map(r => Number(r.dataset.faceValue))
      .filter(f => !presetFaces.includes(f));
    if (customList.length) parameters.set('custom', customList.join(','));
    else parameters.delete('custom');

    if (totalEl) totalEl.textContent = '共：¥' + sum;
    if (itemsHidden) itemsHidden.value = JSON.stringify(selectedItems);

    if (buyBtn) {
      buyBtn.classList.toggle('btn-disabled', sum === 0);
      buyBtn.setAttribute('aria-disabled', String(sum === 0));
    }
    if (sum > 0 && buyHint && !buyHint.hidden && buyHint.textContent.includes('面额')) {
      buyHint.hidden = true;
    }

    if (!restoring) {
      const qs = parameters.toString();
      history.replaceState(null, '', location.pathname + (qs ? '?' + qs : ''));
    }
  };

  const installRow = (row, face, initialCount) => {
    rows.set(face, row);
    row.dataset.faceValue = String(face);
    const input = row.querySelector('input');
    const minus = row.querySelector('.cm-icon-minus');
    const plus = row.querySelector('.cm-icon-plus');
    if (input) {
      input.id = 'gift-quantity-' + face;
      input.value = initialCount > 0 ? String(initialCount) : '';
      input.addEventListener('input', () => {
        input.value = input.value.replace(/[^0-9]/g, '').slice(0, 3);
        update();
      });
    }
    if (minus) {
      minus.id = 'gift-minus-' + face;
      minus.addEventListener('click', () => {
        const next = Math.max(0, (Number(input?.value) || 0) - 1);
        if (input) input.value = next > 0 ? String(next) : '';
        update();
      });
    }
    if (plus) {
      plus.id = 'gift-plus-' + face;
      plus.addEventListener('click', () => {
        const next = Math.min(999, (Number(input?.value) || 0) + 1);
        if (input) input.value = String(next);
        update();
      });
    }
  };

  const addCustomRow = (face, initialCount) => {
    if (rows.has(face)) return;
    const li = document.createElement('li');
    li.className = 'gfd-denom-row';
    li.dataset.faceValue = String(face);

    const money = document.createElement('div');
    money.className = 'gfd-money';
    const valSpan = document.createElement('span');
    valSpan.className = 'txt-orange';
    valSpan.textContent = '¥' + face;
    const tag = document.createElement('span');
    tag.className = 'gfd-custom-tag';
    tag.textContent = '自定义';
    money.append(valSpan, tag);

    const wrap = document.createElement('div');
    wrap.className = 'gfd-stepper-wrap';
    const stepper = document.createElement('div');
    stepper.className = 'gfd-stepper';

    const minusBtn = document.createElement('button');
    minusBtn.type = 'button';
    minusBtn.className = 'gfd-step-btn cm-icon-minus';
    minusBtn.setAttribute('aria-label', face + '元减少一张');
    minusBtn.textContent = '−';

    const qtyInput = document.createElement('input');
    qtyInput.type = 'text';
    qtyInput.className = 'gfd-qty-input';
    qtyInput.inputMode = 'numeric';
    qtyInput.maxLength = 3;
    qtyInput.autocomplete = 'off';
    qtyInput.setAttribute('aria-label', face + '元礼品卡张数');

    const plusBtn = document.createElement('button');
    plusBtn.type = 'button';
    plusBtn.className = 'gfd-step-btn cm-icon-plus cm-can-plus';
    plusBtn.setAttribute('aria-label', face + '元增加一张');
    plusBtn.textContent = '+';

    stepper.append(minusBtn, qtyInput, plusBtn);

    const unit = document.createElement('span');
    unit.style.fontSize = '12px';
    unit.style.color = '#5c6b7e';
    unit.textContent = '张';

    const rmBtn = document.createElement('button');
    rmBtn.type = 'button';
    rmBtn.id = 'gift-remove-' + face;
    rmBtn.className = 'gfd-remove-btn';
    rmBtn.textContent = '删除';
    rmBtn.addEventListener('click', () => {
      parameters.delete('q' + face);
      rows.delete(face);
      li.remove();
      showCustomError('');
      update();
    });

    wrap.append(stepper, unit, rmBtn);
    li.append(money, wrap);
    list.prepend(li);
    installRow(li, face, initialCount);
  };

  // Hydrate preset rows (URL params take precedence over default qty=1)
  const hasQueryQty = [...parameters.keys()].some(k => k.startsWith('q') || k === 'custom');
  [...list.children].forEach(row => {
    const face = Number(row.dataset.faceValue);
    const input = row.querySelector('input');
    const initial = hasQueryQty
      ? Math.min(999, Math.max(0, Number(parameters.get('q' + face)) || 0))
      : Math.min(999, Math.max(0, Number(input?.value) || 0));
    installRow(row, face, initial);
  });

  // Restore any custom rows from query string
  (parameters.get('custom') || '')
    .split(',')
    .filter(Boolean)
    .reverse()
    .forEach(raw => {
      const face = Number(raw);
      if (Number.isInteger(face) && face >= customMin && face <= customMax && rows.size < 9) {
        const qty = Math.min(999, Math.max(0, Number(parameters.get('q' + face)) || 1));
        addCustomRow(face, qty);
      }
    });

  restoring = false;
  update();

  // Custom denomination validation & clear inline Chinese hints
  const validateCustom = rawStr => {
    const trimmed = (rawStr || '').trim();
    if (!trimmed) return { ok: false, reason: '' };
    if (!/^\d+$/.test(trimmed)) {
      return { ok: false, reason: `请输入 ${customMin}–${customMax} 之间的纯整数面额` };
    }
    const face = Number(trimmed);
    if (face < customMin || face > customMax) {
      return { ok: false, reason: `自定义面额需为 ${customMin} 元至 ${customMax} 元之间的整数` };
    }
    if (rows.has(face)) {
      return { ok: false, reason: `面额 ¥${face} 已存在，请直接在下方列表中调整张数` };
    }
    if (rows.size >= 9) {
      return { ok: false, reason: '最多可同时添加 5 种自定义面额，请先删除不需要的面额' };
    }
    return { ok: true, face, reason: '' };
  };

  if (customInput && customBtn) {
    const syncCustomBtn = (showErrOnInvalid = false) => {
      const res = validateCustom(customInput.value);
      customBtn.classList.toggle('btn-disabled', !res.ok);
      customBtn.setAttribute('aria-disabled', String(!res.ok));
      if (showErrOnInvalid && customInput.value.trim() && !res.ok) {
        showCustomError(res.reason);
      } else if (res.ok || !customInput.value.trim()) {
        showCustomError('');
      }
    };

    customInput.addEventListener('input', () => {
      syncCustomBtn(true);
    });
    customInput.addEventListener('blur', () => {
      syncCustomBtn(true);
    });
    customInput.addEventListener('keydown', event => {
      if (event.key === 'Enter') {
        event.preventDefault();
        customBtn.click();
      }
    });
    customBtn.addEventListener('click', () => {
      const res = validateCustom(customInput.value);
      if (!res.ok) {
        showCustomError(res.reason || `请输入 ${customMin}–${customMax} 之间的整数面额`);
        customInput.focus();
        return;
      }
      addCustomRow(res.face, 1);
      customInput.value = '';
      showCustomError('');
      customBtn.classList.add('btn-disabled');
      customBtn.setAttribute('aria-disabled', 'true');
      update();
    });
  }

  // Real form submission -> POST /gifts/create-order (NEVER redirects to ?state=error)
  form.addEventListener('submit', event => {
    const showBuyError = msg => {
      event.preventDefault();
      if (buyHint) {
        buyHint.textContent = msg;
        buyHint.hidden = false;
        buyHint.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    };

    let items = [];
    try {
      items = JSON.parse(itemsHidden?.value || '[]');
    } catch (_) {
      items = [];
    }
    if (!items.length) {
      return showBuyError('请至少选择 1 张礼品卡面额后再点击立即购买');
    }
    const rName = recipientNameInput?.value.trim() || '';
    const rPhone = recipientPhoneInput?.value.trim() || '';
    const dMode = deliveryInput?.value || '';
    const addr = addressInput?.value.trim() || '';

    if (rName.length < 2) {
      return showBuyError('请填写有效的收件人姓名（不少于2个字符）');
    }
    if (!/^1\d{10}$/.test(rPhone)) {
      return showBuyError('请输入有效的 11 位中国大陆接收手机号');
    }
    if (dMode.includes('实体') && addr.length < 4) {
      return showBuyError('选择实体卡顺丰配送时，请填写完整的收货地址');
    }
    if (buyHint) buyHint.hidden = true;
  });
})();
