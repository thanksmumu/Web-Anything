'use strict';

(() => {
  const state = document.body.dataset.capture || '';

  /* =========================================================
     1. Error fallback page recovery
     ========================================================= */
  if (state === 'vacation-error') {
    const refresh = document.querySelector('.empty-button');
    refresh?.addEventListener('click', () => {
      location.href = '/vacations/detail/p3541461';
    });
    refresh?.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        refresh.click();
      }
    });
    return;
  }

  /* =========================================================
     2. Vacation Home (/vacations)
     ========================================================= */
  if (state === 'vacation-home') {
    const vacationHomeLink = document.querySelector(
      '.lsn_son_nav_wrap_TJFu2 a[data-source-href$="vacations.ctrip.com"]'
    );
    if (vacationHomeLink) {
      vacationHomeLink.href = '/vacations';
      vacationHomeLink.removeAttribute('data-out-of-scope');
    }

    // Coupon QR floater — responsive collapse on compact viewports + toggleable
    const compactViewport = matchMedia('(max-width: 1280px)');
    const coupon = document.querySelector('.revision_function_sub_qr');
    const couponButton = document.querySelector('.revision_function_btn');
    const menus = [...document.querySelectorAll('.lsn_son_nav_wrap_TJFu2')].map(element => ({
      element,
      display: element.style.display,
    }));
    const showCoupon = visible => {
      const couponIcon = couponButton?.querySelector('.revision_function_qr');
      if (couponIcon) {
        couponIcon.style.backgroundImage = visible
          ? ''
          : 'url("/assets/vacations/defac892a5778dedeb99a40d.png")';
      }
      if (coupon) coupon.style.display = visible ? 'block' : 'none';
      couponButton?.classList.toggle('revisionbtn_active', visible);
      couponButton?.setAttribute('aria-expanded', String(visible));
    };
    if (couponButton && coupon) {
      couponButton.setAttribute('role', 'button');
      couponButton.tabIndex = 0;
      couponButton.addEventListener('click', event => {
        event.preventDefault();
        showCoupon(coupon.style.display === 'none');
      });
    }
    const updateCoupon = () => {
      showCoupon(!compactViewport.matches);
      menus.forEach(({ element, display }) => {
        element.style.display = compactViewport.matches ? 'none' : display;
      });
    };
    compactViewport.addEventListener('change', updateCoupon);
    updateCoupon();

    // Back-to-top button
    const backToTop = document.getElementById('btnToTop');
    if (backToTop) {
      backToTop.removeAttribute('href');
      backToTop.setAttribute('role', 'button');
      backToTop.tabIndex = 0;
      const updateBackToTop = () => {
        backToTop.style.display = window.scrollY >= window.innerHeight ? 'block' : 'none';
      };
      backToTop.addEventListener('click', event => {
        event.preventDefault();
        window.scrollTo({ top: 0, behavior: 'instant' });
        updateBackToTop();
      });
      backToTop.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          backToTop.click();
        }
      });
      window.addEventListener('scroll', updateBackToTop, { passive: true });
      window.addEventListener('resize', updateBackToTop);
      updateBackToTop();
    }

    // Category dropdown — NEVER wipe .vacation_bd into a permanent skeleton screen!
    const catalog = document.querySelector('.catalog_list');
    const catalogButton = catalog?.querySelector('dt a');
    const catalogOptions = catalog?.querySelector('dd');
    if (catalogButton && catalogOptions) {
      let selectedId = '';
      let selectedLabel = catalogButton.textContent.trim();
      catalog.dataset.selectedId = selectedId;

      const setCatalogOpen = open => {
        catalogOptions.style.display = open ? 'block' : 'none';
        catalog.classList.toggle('catalog_icon_up', open);
        catalog.classList.toggle('catalog_icon_down', !open);
        catalogButton.setAttribute('aria-expanded', String(open));
      };
      const activateWithKeyboard = event => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          event.currentTarget.click();
        }
      };
      catalogButton.setAttribute('role', 'button');
      catalogButton.tabIndex = 0;
      catalogButton.setAttribute('aria-expanded', 'false');
      catalogButton.addEventListener('click', event => {
        event.preventDefault();
        setCatalogOpen(catalogButton.getAttribute('aria-expanded') !== 'true');
      });
      catalogButton.addEventListener('keydown', activateWithKeyboard);

      catalogOptions.querySelectorAll('a[data-id]').forEach(option => {
        option.setAttribute('role', 'button');
        option.tabIndex = 0;
        option.addEventListener('keydown', activateWithKeyboard);
        option.addEventListener('click', event => {
          event.preventDefault();
          const nextId = option.dataset.id || '';
          const nextLabel = option.textContent.trim();
          option.dataset.id = selectedId || '126';
          option.textContent = selectedLabel;
          selectedId = nextId === '126' ? '' : nextId;
          selectedLabel = nextLabel;
          catalog.dataset.selectedId = selectedId;
          if (catalogButton.firstChild) {
            catalogButton.firstChild.textContent = selectedLabel;
          } else {
            catalogButton.textContent = selectedLabel;
          }
          setCatalogOpen(false);
          catalogButton.focus({ preventScroll: true });
        });
      });

      catalog.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
          setCatalogOpen(false);
          catalogButton.focus({ preventScroll: true });
        }
      });
      document.addEventListener('click', event => {
        if (!catalog.contains(event.target)) setCatalogOpen(false);
      });
    }

    // Multi-city search (NEVER hardcode state=error!)
    const input = document.getElementById('online-search-input-box');
    const submit = document.querySelector('.main_search_btn');
    if (input && submit) {
      const search = event => {
        event?.preventDefault();
        const destination = input.value.trim();
        const category = document.querySelector('.catalog_list')?.dataset.selectedId || '';
        const params = new URLSearchParams();
        if (destination) params.set('destination', destination);
        if (category && category !== '126') params.set('category', category);
        location.href = '/vacations/results' + (params.toString() ? '?' + params.toString() : '');
      };
      submit.setAttribute('role', 'button');
      submit.tabIndex = 0;
      submit.addEventListener('click', search);
      submit.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          search();
        }
      });
      input.addEventListener('keydown', event => {
        if (event.key === 'Enter') {
          event.preventDefault();
          search();
        }
      });
    }

    // Make departure / destination / hot theme links in top section route cleanly
    document.querySelectorAll('.vacation_bd .index_top_wrap a, .vacation_bd .theme_box a').forEach(link => {
      const href = link.getAttribute('href') || '';
      if (href && href !== '/vacations' && !href.startsWith('#')) return;
      if (link.closest('.catalog_list')) return;
      if (link.closest('.city_wrap')) return;
      const text = link.textContent.trim();
      if (!text || text.length > 16) return;
      const params = new URLSearchParams();
      if (['跟团游', '私家团', '自由行', '一日游', '邮轮', '周边游', '定制旅游', '游学'].some(k => text.includes(k))) {
        params.set('category', text);
      } else {
        params.set('destination', text);
      }
      link.href = '/vacations/results?' + params.toString();
      link.removeAttribute('data-out-of-scope');
    });

    // City tabs inside each .index_product section — fetch matching packages dynamically
    const renderCards = (ul, pkgs) => {
      ul.innerHTML = '';
      pkgs.slice(0, 8).forEach(pkg => {
        const li = document.createElement('li');
        const pic = document.createElement('a');
        pic.className = 'product_pic';
        pic.href = pkg.url;
        const img = document.createElement('img');
        img.src = pkg.image;
        img.alt = pkg.title;
        img.style.opacity = '1';
        pic.append(img);

        const h3 = document.createElement('h3');
        const titleA = document.createElement('a');
        titleA.className = 'home-clamp-text';
        titleA.href = pkg.url;
        titleA.title = pkg.title + '·' + pkg.subtitle;
        titleA.textContent = pkg.title + '·' + pkg.subtitle;
        h3.append(titleA);

        const info = document.createElement('div');
        info.className = 'product_info';
        const priceSpan = document.createElement('span');
        priceSpan.className = 'product_price';
        priceSpan.innerHTML = `<dfn>¥</dfn><strong>${pkg.adult_price}</strong><em>起</em>`;
        const commentSpan = document.createElement('span');
        commentSpan.className = 'product_comment';
        commentSpan.textContent = `${Number(pkg.score).toFixed(1)}分 | 已售${pkg.sales}`;
        info.append(priceSpan, commentSpan);

        li.append(pic, h3, info);
        ul.append(li);
      });
    };

    const sectionRegionMap = {
      around_product: '周边',
      domestic_product: '境内',
      international_product: '出境',
      cruise_product: '邮轮',
    };

    document.querySelectorAll('.index_product').forEach(section => {
      const tabs = section.querySelectorAll('.tab_wrap li');
      const ul = section.querySelector('ul.product_list');
      if (!tabs.length || !ul) return;

      const secKey = Object.keys(sectionRegionMap).find(k => section.classList.contains(k));
      const defaultRegion = secKey ? sectionRegionMap[secKey] : '';

      tabs.forEach(tab => {
        tab.setAttribute('role', 'button');
        tab.tabIndex = 0;
        const activateTab = async () => {
          tabs.forEach(t => t.classList.remove('current'));
          tab.classList.add('current');
          const rawLabel = (tab.querySelector('span')?.textContent || tab.textContent || '').trim();
          const params = new URLSearchParams();
          if (rawLabel === '精选' || rawLabel === '精选航线') {
            if (defaultRegion) params.set('region', defaultRegion);
          } else if (rawLabel.includes('航线')) {
            params.set('category', '4');
          } else if (rawLabel === '普陀山风景区') {
            params.set('destination', '普陀山');
          } else if (rawLabel === '九寨沟') {
            params.set('destination', '九寨沟');
          } else if (rawLabel === '西双版纳') {
            params.set('destination', '云南');
          } else {
            params.set('destination', rawLabel);
          }
          try {
            const resp = await fetch('/api/vacations/search?' + params.toString());
            if (!resp.ok) return;
            const data = await resp.json();
            if (data.packages && data.packages.length > 0) {
              renderCards(ul, data.packages);
            } else {
              // Fallback to region packages so tab never renders empty
              const fb = await fetch('/api/vacations/search' + (defaultRegion ? '?region=' + encodeURIComponent(defaultRegion) : ''));
              const fbData = await fb.json();
              if (fbData.packages && fbData.packages.length > 0) {
                renderCards(ul, fbData.packages);
              }
            }
          } catch (_) {
            // Keep existing cards gracefully
          }
        };
        tab.addEventListener('click', activateTab);
        tab.addEventListener('keydown', event => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            activateTab();
          }
        });
      });
    });
    return;
  }

  /* =========================================================
     3. Vacation Results (/vacations/results)
     ========================================================= */
  if (state === 'vacation-results') {
    const form = document.getElementById('vr-search-form');
    const select = document.getElementById('vr-catalog-select');
    if (form && select) {
      select.addEventListener('change', () => form.submit());
    }
    return;
  }

  /* =========================================================
     4. Vacation Detail (/vacations/detail/<pkg_id>)
     ========================================================= */
  if (state === 'vacation-detail' || state === 'vacation-selected') {
    const dataEl = document.getElementById('vd-state-data');
    if (!dataEl) return;

    const pkgId = dataEl.dataset.pkgId || 'p3541461';
    const days = Number(dataEl.dataset.days) || 3;
    const baseOrig = Number(dataEl.dataset.baseOrig) || 1014;
    let datePrices = {};
    let routes = [];
    try {
      datePrices = JSON.parse(dataEl.dataset.datePrices || '{}');
      routes = JSON.parse(dataEl.dataset.routes || '[]');
    } catch (_) {
      datePrices = {};
      routes = [];
    }

    let selectedDate = dataEl.dataset.selectedDate || '2026-11-09';
    let selectedRoute = dataEl.dataset.selectedRoute || (routes[0]?.code || 'A');
    let adults = Math.max(1, Number(dataEl.dataset.adults) || 2);
    let children = Math.max(0, Number(dataEl.dataset.children) || 0);

    const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
    const formatRange = (iso, dCount) => {
      const parts = iso.split('-').map(Number);
      if (parts.length !== 3) return iso;
      const start = new Date(parts[0], parts[1] - 1, parts[2]);
      const end = new Date(start.getTime() + Math.max(0, dCount - 1) * 86400000);
      const sText = `${start.getFullYear()}年${start.getMonth() + 1}月${start.getDate()}日（${weekdays[start.getDay()]}）`;
      if (dCount <= 1) return sText + ' 当日往返';
      const eText = `${end.getFullYear()}年${end.getMonth() + 1}月${end.getDate()}日（${weekdays[end.getDay()]}）`;
      return `${sText} - ${eText}`;
    };

    const mainImg = document.getElementById('vd-main-img');
    document.querySelectorAll('.vd-thumb').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.vd-thumb').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        if (mainImg && btn.dataset.src) mainImg.src = btn.dataset.src;
      });
    });

    // Month tab switching
    document.querySelectorAll('.vd-cal-month-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.month;
        document.querySelectorAll('.vd-cal-month-btn').forEach(b => {
          const active = b.dataset.month === target;
          b.classList.toggle('active', active);
          b.setAttribute('aria-selected', String(active));
        });
        document.querySelectorAll('.vd-cal-grid').forEach(grid => {
          grid.hidden = grid.dataset.calMonth !== target;
        });
      });
    });

    // Detail bottom tabs
    document.querySelectorAll('.vd-tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.vdTab;
        document.querySelectorAll('.vd-tab-btn').forEach(b => {
          const active = b.dataset.vdTab === target;
          b.classList.toggle('active', active);
          b.setAttribute('aria-selected', String(active));
        });
        document.querySelectorAll('.vd-tab-panel').forEach(panel => {
          panel.hidden = panel.dataset.vdPanel !== target;
        });
      });
    });

    // Collapsible QR dock
    const qrToggle = document.getElementById('vd-qr-toggle');
    const qrPopover = document.getElementById('vd-qr-popover');
    const qrClose = document.getElementById('vd-qr-close');
    if (qrToggle && qrPopover) {
      const setQrOpen = open => {
        qrPopover.hidden = !open;
        qrToggle.setAttribute('aria-expanded', String(open));
      };
      qrToggle.addEventListener('click', () => setQrOpen(qrPopover.hidden));
      qrClose?.addEventListener('click', () => setQrOpen(false));
    }

    // Jump to booking bar
    const jumpBtn = document.getElementById('vd-jump-booking');
    jumpBtn?.addEventListener('click', () => {
      document.getElementById('vd-booking-section')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });

    const unitDateLabel = document.getElementById('vd-unit-date-label');
    const unitAdultPrice = document.getElementById('vd-unit-adult-price');
    const unitChildPrice = document.getElementById('vd-unit-child-price');
    const unitStock = document.getElementById('vd-unit-stock');
    const dateSummary = document.getElementById('vd-date-summary');
    const adultsVal = document.getElementById('vd-adults-val');
    const childrenVal = document.getElementById('vd-children-val');
    const roomsVal = document.getElementById('vd-rooms-val');
    const totalPriceEl = document.getElementById('vd-total-price');
    const savingsText = document.getElementById('vd-savings-text');
    const nextBtn = document.getElementById('vd-next-btn');
    const adultsMinus = document.getElementById('vd-adults-minus');
    const adultsPlus = document.getElementById('vd-adults-plus');
    const childrenMinus = document.getElementById('vd-children-minus');
    const childrenPlus = document.getElementById('vd-children-plus');
    const svcTransport = document.getElementById('vd-svc-transport');
    const svcHotel = document.getElementById('vd-svc-hotel');
    const svcGifts = document.getElementById('vd-svc-gifts');

    const syncDetail = (pushUrl = true) => {
      const info = datePrices[selectedDate] || {
        adult: Number(dataEl.dataset.baseAdult) || 899,
        child: Number(dataEl.dataset.baseChild) || 520,
        stock: 12,
      };
      const routeObj = routes.find(r => r.code === selectedRoute) || routes[0] || { code: 'A', delta: 0 };
      const delta = Number(routeObj.delta) || 0;
      const totalPax = adults + children;
      const netTotal = (Number(info.adult) * adults) + (Number(info.child) * children) + (delta * totalPax);
      const grossAdult = Math.max(Number(info.adult), baseOrig);
      const grossTotal = (grossAdult * adults) + (Number(info.child) * children) + (delta * totalPax);
      const savings = Math.max(0, grossTotal - netTotal);

      if (unitDateLabel) unitDateLabel.textContent = selectedDate;
      if (unitAdultPrice) unitAdultPrice.textContent = '¥' + (Number(info.adult) + delta);
      if (unitChildPrice) unitChildPrice.textContent = '¥' + (Number(info.child) + delta);
      if (unitStock) unitStock.textContent = String(info.stock);
      if (dateSummary) dateSummary.textContent = formatRange(selectedDate, days);
      if (adultsVal) adultsVal.textContent = String(adults);
      if (childrenVal) childrenVal.textContent = String(children);
      if (roomsVal) roomsVal.textContent = `${Math.max(1, Math.ceil(adults / 2))} 间双人房`;
      if (totalPriceEl) totalPriceEl.textContent = '¥' + netTotal;
      if (savingsText) savingsText.textContent = savings > 0 ? `已省 ¥${savings}` : '享携程自营底价保障';

      if (adultsMinus) adultsMinus.disabled = adults <= 1;
      if (adultsPlus) adultsPlus.disabled = adults >= 9;
      if (childrenMinus) childrenMinus.disabled = children <= 0;
      if (childrenPlus) childrenPlus.disabled = children >= 6;

      if (svcTransport && routeObj.transport) svcTransport.textContent = routeObj.transport;
      if (svcHotel && routeObj.hotel) svcHotel.textContent = routeObj.hotel;
      if (svcGifts && routeObj.gift) svcGifts.textContent = routeObj.gift;

      const qs = new URLSearchParams({
        pkg: pkgId,
        date: selectedDate,
        route: routeObj.code,
        adults: String(adults),
        children: String(children),
      });
      if (nextBtn) nextBtn.href = '/vacations/review?' + qs.toString();

      if (pushUrl) {
        const selfQs = new URLSearchParams({
          date: selectedDate,
          route: routeObj.code,
          adults: String(adults),
          children: String(children),
        });
        history.replaceState(null, '', location.pathname + '?' + selfQs.toString());
      }
    };

    // Calendar date clicks
    document.querySelectorAll('.vd-cal-cell.avail').forEach(cell => {
      cell.addEventListener('click', () => {
        selectedDate = cell.dataset.date;
        document.querySelectorAll('.vd-cal-cell.avail').forEach(c => {
          c.classList.toggle('selected', c.dataset.date === selectedDate);
        });
        syncDetail(true);
      });
    });

    // Route A/B clicks
    document.querySelectorAll('.vd-route-option').forEach(btn => {
      btn.addEventListener('click', () => {
        selectedRoute = btn.dataset.routeCode || 'A';
        document.querySelectorAll('.vd-route-option').forEach(b => {
          const active = b.dataset.routeCode === selectedRoute;
          b.classList.toggle('active', active);
          b.setAttribute('aria-pressed', String(active));
        });
        syncDetail(true);
      });
    });

    adultsMinus?.addEventListener('click', () => {
      if (adults > 1) {
        adults -= 1;
        syncDetail(true);
      }
    });
    adultsPlus?.addEventListener('click', () => {
      if (adults < 9) {
        adults += 1;
        syncDetail(true);
      }
    });
    childrenMinus?.addEventListener('click', () => {
      if (children > 0) {
        children -= 1;
        syncDetail(true);
      }
    });
    childrenPlus?.addEventListener('click', () => {
      if (children < 6) {
        children += 1;
        syncDetail(true);
      }
    });

    syncDetail(false);
    return;
  }

  /* =========================================================
     5. Vacation Review / Checkout (/vacations/review)
     ========================================================= */
  if (state === 'vacation-review') {
    const form = document.getElementById('vacation-order-form');
    if (!form) return;

    // Resource detail tabs
    document.querySelectorAll('.vrw-res-tab').forEach(tab => {
      tab.addEventListener('click', () => {
        const target = tab.dataset.resTab;
        document.querySelectorAll('.vrw-res-tab').forEach(t => {
          const active = t.dataset.resTab === target;
          t.classList.toggle('active', active);
          t.setAttribute('aria-selected', String(active));
        });
        document.querySelectorAll('.vrw-res-panel').forEach(p => {
          p.hidden = p.dataset.resPanel !== target;
        });
      });
    });

    // Frequent passengers quick-select chips
    const travelerBlocks = [...document.querySelectorAll('.vrw-traveler-block')];
    let nextSlotCursor = 0;
    const contactNameInput = document.getElementById('contact-name');
    const contactPhoneInput = document.getElementById('contact-phone');

    document.querySelectorAll('.vrw-pax-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        const name = chip.dataset.paxName || '';
        const idType = chip.dataset.paxIdType || '身份证';
        const idNumber = chip.dataset.paxIdNumber || '';
        const phone = chip.dataset.paxPhone || '';

        // Prefer first empty slot or one already matching this name, else round-robin
        let targetBlock = travelerBlocks.find(blk => {
          const nm = blk.querySelector('input[name="traveler_name"]')?.value.trim();
          return !nm;
        });
        if (!targetBlock) {
          targetBlock = travelerBlocks[nextSlotCursor % Math.max(1, travelerBlocks.length)];
          nextSlotCursor += 1;
        }
        if (targetBlock) {
          const nameInput = targetBlock.querySelector('input[name="traveler_name"]');
          const typeSel = targetBlock.querySelector('select[name="traveler_id_type"]');
          const numInput = targetBlock.querySelector('input[name="traveler_id_number"]');
          const phInput = targetBlock.querySelector('input[name="traveler_phone"]');
          if (nameInput) nameInput.value = name;
          if (typeSel) typeSel.value = idType;
          if (numInput) numInput.value = idNumber;
          if (phInput) phInput.value = phone;
        }
        if (contactNameInput && !contactNameInput.value.trim()) contactNameInput.value = name;
        if (contactPhoneInput && !contactPhoneInput.value.trim()) contactPhoneInput.value = phone;
        chip.classList.add('active');
      });
    });

    // Live Pricing Calculation (Base + Insurances - Bundle - Coupon - Promo)
    const adults = Number(form.dataset.adults) || 2;
    const children = Number(form.dataset.children) || 0;
    const totalPax = adults + children;
    const adultUnit = Number(form.dataset.adultUnit) || 1014;
    const childUnit = Number(form.dataset.childUnit) || 520;
    const routeDelta = Number(form.dataset.routeDelta) || 0;
    const bundleDiscount = Number(form.dataset.bundleDiscount) || 0;
    const travelInsUnit = Number(form.dataset.travelInsUnit) || 29;
    const cancelInsUnit = Number(form.dataset.cancelInsUnit) || 45;

    const grossSubtotal = (adultUnit * adults) + (childUnit * children) + (routeDelta * totalPax);
    const netSubtotal = Math.max(1, grossSubtotal - bundleDiscount);

    const insTravelBox = document.getElementById('ins-travel');
    const insCancelBox = document.getElementById('ins-cancel');
    const insTravelCard = document.getElementById('vrw-ins-travel-card');
    const insCancelCard = document.getElementById('vrw-ins-cancel-card');
    const promoInput = document.getElementById('vrw-promo-input');
    const promoBtn = document.getElementById('vrw-promo-apply');
    const promoMsg = document.getElementById('vrw-promo-msg');
    const promoHidden = document.getElementById('vrw-promo-code-hidden');

    const feeInsEl = document.getElementById('vrw-fee-ins');
    const feeInsDetailEl = document.getElementById('vrw-fee-ins-detail');
    const feeDiscountEl = document.getElementById('vrw-fee-discount');
    const feeCouponRow = document.getElementById('vrw-fee-coupon-row');
    const feeCouponLabel = document.getElementById('vrw-fee-coupon-label');
    const feeCouponVal = document.getElementById('vrw-fee-coupon-val');
    const feeTotalEl = document.getElementById('vrw-fee-total');
    const feeSavedEl = document.getElementById('vrw-fee-saved');
    const barTotalEl = document.getElementById('vrw-bar-total');

    const PROMO_MAP = { CTRIP100: 100, VACATION200: 200, VIP88: 88 };
    let appliedPromoDiscount = 0;

    const recalc = () => {
      const hasTravel = Boolean(insTravelBox?.checked);
      const hasCancel = Boolean(insCancelBox?.checked);
      insTravelCard?.classList.toggle('checked', hasTravel);
      insCancelCard?.classList.toggle('checked', hasCancel);

      const insTotal = (hasTravel ? travelInsUnit * totalPax : 0) + (hasCancel ? cancelInsUnit * totalPax : 0);
      const checkedCoupon = form.querySelector('input[name="coupon_amount"]:checked');
      const couponDiscount = Number(checkedCoupon?.value) || 0;

      document.querySelectorAll('.vrw-coupon-opt').forEach(opt => {
        const radio = opt.querySelector('input[type="radio"]');
        opt.classList.toggle('active', Boolean(radio?.checked));
      });

      const extraDiscount = couponDiscount + appliedPromoDiscount;
      const totalDiscount = bundleDiscount + extraDiscount;
      const finalTotal = Math.max(1, netSubtotal + insTotal - extraDiscount);

      if (feeInsEl) feeInsEl.textContent = '¥' + insTotal;
      if (feeInsDetailEl) {
        const parts = [];
        if (hasTravel) parts.push(`旅行险 ¥${travelInsUnit * totalPax}`);
        if (hasCancel) parts.push(`取消险 ¥${cancelInsUnit * totalPax}`);
        feeInsDetailEl.innerHTML = parts.length
          ? `<span>${parts.join(' + ')}</span><span>¥${insTotal}</span>`
          : '<span>未选择附加保险</span><span>¥0</span>';
      }
      if (feeDiscountEl) feeDiscountEl.textContent = '-¥' + totalDiscount;
      if (feeCouponRow) {
        feeCouponRow.hidden = extraDiscount <= 0;
        if (feeCouponLabel) {
          feeCouponLabel.textContent = appliedPromoDiscount > 0 && couponDiscount > 0
            ? '优惠券 + 优惠码抵扣'
            : (appliedPromoDiscount > 0 ? '优惠码立减' : '满减优惠券抵扣');
        }
        if (feeCouponVal) feeCouponVal.textContent = '-¥' + extraDiscount;
      }
      if (feeTotalEl) feeTotalEl.textContent = '¥' + finalTotal;
      if (barTotalEl) barTotalEl.textContent = '¥' + finalTotal;
      if (feeSavedEl) feeSavedEl.textContent = '已省 ¥' + totalDiscount;
    };

    insTravelBox?.addEventListener('change', recalc);
    insCancelBox?.addEventListener('change', recalc);
    form.querySelectorAll('input[name="coupon_amount"]').forEach(r => r.addEventListener('change', recalc));

    promoBtn?.addEventListener('click', () => {
      const code = (promoInput?.value || '').trim().toUpperCase();
      if (!code) {
        appliedPromoDiscount = 0;
        if (promoHidden) promoHidden.value = '';
        if (promoMsg) {
          promoMsg.textContent = '请输入优惠码（可试用 CTRIP100 / VACATION200 / VIP88）';
          promoMsg.style.color = '#cf1322';
        }
        recalc();
        return;
      }
      if (PROMO_MAP[code]) {
        appliedPromoDiscount = PROMO_MAP[code];
        if (promoHidden) promoHidden.value = code;
        if (promoMsg) {
          promoMsg.textContent = `优惠码 ${code} 兑换成功，已立减 ¥${appliedPromoDiscount}`;
          promoMsg.style.color = '#068953';
        }
      } else {
        appliedPromoDiscount = 0;
        if (promoHidden) promoHidden.value = '';
        if (promoMsg) {
          promoMsg.textContent = '优惠码无效或已过期，请核对后重试（可用 CTRIP100 / VIP88）';
          promoMsg.style.color = '#cf1322';
        }
      }
      recalc();
    });

    // Invoice fields toggle
    const invoiceFields = document.getElementById('vrw-invoice-fields');
    form.querySelectorAll('input[name="need_invoice"]').forEach(radio => {
      radio.addEventListener('change', () => {
        if (invoiceFields) invoiceFields.hidden = radio.value !== '1';
      });
    });

    // Client-side validation before submit
    const errBox = document.getElementById('vrw-client-error');
    form.addEventListener('submit', event => {
      const showError = msg => {
        event.preventDefault();
        if (errBox) {
          errBox.textContent = msg;
          errBox.hidden = false;
          errBox.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      };
      const firstName = form.querySelector('input[name="traveler_name"]')?.value.trim() || '';
      const firstDoc = form.querySelector('input[name="traveler_id_number"]')?.value.trim() || '';
      const cName = contactNameInput?.value.trim() || '';
      const cPhone = contactPhoneInput?.value.trim() || '';
      const agreed = document.getElementById('vrw-agree-terms')?.checked;

      if (firstName.length < 2) return showError('请填写首位旅客的真实中文姓名（不少于2个字符）');
      if (firstDoc.length < 6) return showError('请填写首位旅客有效的证件号码');
      if (cName.length < 2) return showError('请填写联系人姓名');
      if (!/^1\d{10}$/.test(cPhone)) return showError('请输入有效的11位中国大陆联系手机号');
      if (!agreed) return showError('请先勾选同意预订须知及旅游合同条款');
      if (errBox) errBox.hidden = true;
    });

    recalc();
  }
})();
