'use strict';
(() => {
  const capture = document.body.dataset.capture || '';
  if (!capture.startsWith('hotel-') && capture !== 'home') return;
  if (capture === 'hotel-book' || capture === 'hotel-dynamic') return;

  const frozenToday = '2026-11-04';
  const supportedCities = ['上海', '北京', '三亚', '杭州', '成都', '广州'];
  const dateValue = value => /^\d{4}-\d{2}-\d{2}$/.test(value || '') && !Number.isNaN(Date.parse(value)) && new Date(value + 'T00:00:00Z').toISOString().slice(0, 10) === value;
  const dateObject = value => new Date(value + 'T00:00:00Z');
  const nextDate = value => new Date(dateObject(value).getTime() + 86400000).toISOString().slice(0, 10);
  const nightsBetween = (start, end) => Math.round((dateObject(end) - dateObject(start)) / 86400000);

  let checkin = dateValue(query.get('checkin')) && query.get('checkin') >= frozenToday ? query.get('checkin') : frozenToday;
  let checkout = dateValue(query.get('checkout')) ? query.get('checkout') : nextDate(checkin);
  if (checkout <= checkin || nightsBetween(checkin, checkout) > 31) checkout = nextDate(checkin);

  const integer = (value, fallback) => Number.isSafeInteger(Number(value)) && Number(value) >= 0 ? Number(value) : fallback;
  const rooms = Math.max(1, Math.min(10, integer(query.get('rooms') ?? 1, 1)));
  const counts = [rooms, Math.max(rooms, integer(query.get('adults') ?? 1, rooms)), integer(query.get('children') ?? 0, 0)];
  const childAges = (query.get('childages') || '').split(',').filter(age => /^(<1|[1-9]|1[0-7])$/.test(age));
  const selectedStars = new Set((query.get('starlist') || '').split(',').filter(value => /^[2-5]$/.test(value)).map(Number));
  const starValues = () => [...selectedStars].sort((left, right) => left - right);

  let dateTarget = 'checkin';
  let calendarMonth = null;
  let calendarPanel = null;
  let calendarLoading = null;
  let hoverDate = null;
  let calendarError = false;
  let validateDestination = () => true;
  let synchronizeGuests = () => {};

  function bind(element, ident, handler) {
    if (!element) return;
    action(element, ident, event => { event.preventDefault(); handler(event); });
  }

  function stayParams() {
    const params = new URLSearchParams({
      checkin,
      checkout,
      rooms: String(counts[0]),
      adults: String(counts[1]),
      children: String(counts[2]),
    });
    if (counts[2]) params.set('childages', childAges.slice(0, counts[2]).join(','));
    return params;
  }

  function search() {
    if (!validateDestination()) return;
    const destination = one('#hotels-destination') || one('input[aria-label="目的地"]');
    const keyword = one('#keyword') || one('input[placeholder*="品牌"]');
    const values = new URLSearchParams({
      destination: (destination?.value || '').trim() || '上海',
      keyword: (keyword?.value || '').trim(),
      checkin,
      checkout,
      rooms: String(counts[0]),
      adults: String(counts[1]),
      children: String(counts[2]),
    });
    if (counts[2]) values.set('childages', childAges.slice(0, counts[2]).join(','));
    if (selectedStars.size) values.set('starlist', starValues().join(','));
    location.assign('/hotels/results?' + values);
  }

  function formatDate(value, relative = false) {
    const date = dateObject(value);
    const weekday = '周' + '日一二三四五六'[date.getUTCDay()];
    const suffix = relative && value === frozenToday ? '今天' : relative && value === nextDate(frozenToday) ? '明天' : weekday;
    return { day: (date.getUTCMonth() + 1) + '月' + date.getUTCDate() + '日', suffix: '(' + suffix + ')' };
  }

  function updateDates() {
    const start = one('#hotel-checkin');
    const end = one('#hotel-checkout');
    [[start, checkin], [end, checkout]].forEach(([element, value]) => {
      if (!element) return;
      const formatted = formatDate(value, true);
      if (element.firstChild) element.firstChild.textContent = formatted.day;
      const week = one('[class*="hs_week_"]', element);
      if (week) week.textContent = formatted.suffix;
    });
    const nights = one('[class*="hs_nights_"] > div');
    if (nights) nights.textContent = nightsBetween(checkin, checkout) + '晚';

    if (capture !== 'hotel-results') return;
    [['#checkInInput', checkin], ['#checkOutInput', checkout]].forEach(([selector, value]) => {
      const input = one(selector);
      if (!input) return;
      const formatted = formatDate(value);
      input.value = value;
      const text = one('.M3Udk8nl4HqRSKshrIcg', input.parentElement);
      if (text) text.textContent = formatted.day + formatted.suffix;
    });
    const resultNights = one('.i8cwzmBOI8WPZt4pxoZZ > span');
    if (resultNights) resultNights.textContent = nightsBetween(checkin, checkout) + '晚';
  }

  function calendarFocus(target) {
    all('[class*="hs_bottom-line_J2UC-"]').forEach(line => line.remove());
    const input = one(target === 'checkin' ? '#hotel-checkin' : '#hotel-checkout');
    if (input) {
      const line = document.createElement('div');
      line.className = 'hs_bottom-line_J2UC-';
      input.parentElement.append(line);
    }
  }

  function closeCalendar() {
    if (!calendarPanel) return;
    calendarPanel.hidden = true;
    all('[class*="hs_bottom-line_J2UC-"]').forEach(line => line.remove());
    all('#hotel-checkin, #hotel-checkout').forEach(input => input.classList.remove('focused'));
    hoverDate = null;
    calendarError = false;
  }

  function paintCalendar() {
    if (!calendarPanel) return;
    const rangeEnd = hoverDate || checkout;
    all('[data-hotel-date]', calendarPanel).forEach(day => {
      const value = day.dataset.hotelDate;
      const disabled = value < (dateTarget === 'checkout' ? checkin : frozenToday);
      const selected = value === checkin || value === checkout;
      day.className = disabled ? 'is-disable' : (selected ? 'is-selected ' : value > checkin && value <= rangeEnd && (hoverDate || value < checkout) ? 'is-in-range ' : '') + 'is-allow-hover';
      day.setAttribute('aria-disabled', String(disabled));
      day.setAttribute('aria-selected', String(selected));
      day.tabIndex = disabled ? -1 : 0;
    });
    const message = one('.c-calendar__message', calendarPanel);
    if (message) {
      message.className = 'c-calendar__message ' + (calendarError ? 'is-error' : 'is-info');
      if (calendarError) {
        message.textContent = '房间只可预定最多31晚';
      } else {
        const start = formatDate(checkin);
        const end = formatDate(rangeEnd);
        message.replaceChildren();
        const first = document.createElement('span');
        first.className = 'c-calendar__desc-date';
        first.textContent = start.day + start.suffix;
        const second = first.cloneNode();
        second.textContent = end.day + end.suffix;
        const nights = document.createElement('span');
        nights.className = 'c-calendar__desc-nights';
        nights.textContent = '(' + nightsBetween(checkin, rangeEnd) + ' 晚)';
        message.append(first, ' – ', second, nights);
      }
    }
    const previous = one('.c-calendar-icon-prev', calendarPanel);
    if (previous) {
      const minimum = dateObject(frozenToday).getUTCFullYear() * 12 + dateObject(frozenToday).getUTCMonth();
      previous.classList.toggle('is-disable', calendarMonth <= minimum);
      previous.setAttribute('aria-disabled', String(calendarMonth <= minimum));
    }
  }

  function renderCalendar() {
    all('.c-calendar-month', calendarPanel).forEach((month, index) => {
      const first = new Date(Date.UTC(Math.floor((calendarMonth + index) / 12), (calendarMonth + index) % 12, 1));
      const year = first.getUTCFullYear();
      const number = first.getUTCMonth();
      one('.c-calendar-month__title', month).textContent = year + '年' + (number + 1) + '月';
      const grid = one('.c-calendar-month__days', month);
      grid.replaceChildren();
      const offset = first.getUTCDay();
      const total = new Date(Date.UTC(year, number + 1, 0)).getUTCDate();
      let week;
      for (let slot = 0; slot < Math.ceil((offset + total) / 7) * 7; slot++) {
        if (slot % 7 === 0) {
          week = document.createElement('ul');
          week.className = 'c-calendar-month__week';
          grid.append(week);
        }
        const day = document.createElement('li');
        week.append(day);
        const dateNumber = slot - offset + 1;
        if (dateNumber < 1 || dateNumber > total) continue;
        const value = new Date(Date.UTC(year, number, dateNumber)).toISOString().slice(0, 10);
        day.dataset.hotelDate = value;
        const text = document.createElement('span');
        text.className = 'day';
        text.textContent = dateNumber;
        day.append(text);
        if (slot % 7 === 0 || slot % 7 === 6) day.style.color = 'rgb(17, 54, 166)';
        bind(day, 'hotel-date-' + value, () => {
          if (value < (dateTarget === 'checkout' ? checkin : frozenToday)) return;
          if (dateTarget === 'checkin') {
            checkin = value;
            if (checkout <= checkin || nightsBetween(checkin, checkout) > 31) checkout = nextDate(checkin);
            dateTarget = 'checkout';
            calendarFocus('checkout');
          } else {
            if (value === checkin) return;
            if (nightsBetween(checkin, value) > 31) {
              calendarError = true;
              hoverDate = value;
              paintCalendar();
              return;
            }
            checkout = value;
            closeCalendar();
          }
          hoverDate = null;
          calendarError = false;
          updateDates();
          paintCalendar();
        });
        day.addEventListener('mouseenter', () => {
          if (dateTarget !== 'checkout' || value <= checkin) return;
          calendarError = nightsBetween(checkin, value) > 31;
          hoverDate = value;
          paintCalendar();
        });
      }
    });
    paintCalendar();
  }

  async function calendar(target) {
    if (!calendarPanel) {
      calendarLoading ||= fetch('/api/hotels/fragments/calendar').then(response => response.text());
      const content = await calendarLoading;
      if (calendarPanel) return calendar(target);
      const holder = document.createElement('div');
      holder.innerHTML = content;
      calendarPanel = holder.firstElementChild;
      calendarPanel.id = 'hotel-calendar';
      calendarPanel.hidden = true;
      calendarPanel.setAttribute('role', 'group');
      calendarPanel.setAttribute('aria-label', '入住和退房日期');
      const container = one('[class*="hs_li-item-calendar_"]');
      if (!container) return;
      container.append(calendarPanel);
      [['prev', -1], ['next', 1]].forEach(([direction, offset]) => bind(one('.c-calendar-icon-' + direction, calendarPanel), 'hotel-calendar-' + direction, () => {
        const minimum = dateObject(frozenToday).getUTCFullYear() * 12 + dateObject(frozenToday).getUTCMonth();
        calendarMonth = Math.max(minimum, calendarMonth + offset);
        hoverDate = null;
        calendarError = false;
        renderCalendar();
      }));
      calendarPanel.addEventListener('mouseleave', () => {
        hoverDate = null;
        calendarError = false;
        paintCalendar();
      });
    }
    if (calendarPanel.hidden) {
      dateTarget = 'checkin';
      const start = dateObject(checkin);
      calendarMonth = start.getUTCFullYear() * 12 + start.getUTCMonth();
      hoverDate = null;
      calendarError = false;
    }
    calendarPanel.hidden = false;
    calendarFocus(target);
    all('#hotel-checkin, #hotel-checkout').forEach(input => input.classList.add('focused'));
    renderCalendar();
  }

  // Destination input on home / /hotels
  const destination = one('#hotels-destination');
  if (destination) {
    destination.value = query.get('destination') || '上海';
    destination.setAttribute('autocomplete', 'off');
    const container = destination.closest('[class*="hs_destination-container_"]');
    const field = destination.parentElement;
    const host = document.createElement('div');
    host.hidden = true;
    [...container.children].filter(child => child !== field).forEach(child => child.remove());
    container.append(host);
    let citiesPanel;
    let errorPanel;
    let activeRows = [];
    let selectedRow = 0;

    const close = () => {
      host.hidden = true;
      destination.setAttribute('aria-expanded', 'false');
      if (!destination.hasAttribute('aria-invalid')) one('[class*="hs_bottom-line_J9Byn"]', field)?.remove();
    };
    const underline = color => {
      let line = one('[class*="hs_bottom-line_J9Byn"]', field);
      if (!line) {
        line = document.createElement('div');
        line.className = 'hs_bottom-line_J9Byn';
        field.append(line);
      }
      line.style.backgroundColor = color;
    };
    const clearError = () => {
      errorPanel?.remove();
      const lbl = one('label', field);
      if (lbl) lbl.style.color = '';
      destination.removeAttribute('aria-invalid');
    };
    const choose = label => {
      destination.value = label;
      clearError();
      close();
    };

    const ready = Promise.all(['cities', 'error'].map(async name => {
      const response = await fetch('/api/hotels/fragments/destination-' + name);
      if (!response.ok) throw new Error('Destination fragment unavailable');
      const template = document.createElement('template');
      template.innerHTML = await response.text();
      return template.content.firstElementChild;
    })).then(panels => {
      [citiesPanel, errorPanel] = panels;
      citiesPanel.style.display = 'block';
      all('li', citiesPanel).forEach((row, index) => bind(row, 'hotel-city-' + index, () => choose(row.textContent.trim())));
      bind(one('[class*="hs_clearRecentData_"]', citiesPanel), 'hotel-history-clear', () => one('[class*="hs_recent-search-container_"]', citiesPanel)?.remove());
      all('[class*="hs_recent-search_"]', citiesPanel).forEach((row, index) => bind(row, 'hotel-history-' + index, () => {
        const ranges = [['2026-11-05', '2026-11-07'], ['2026-11-06', '2026-11-07'], ['2026-11-04', '2026-11-05']];
        [checkin, checkout] = ranges[index % ranges.length];
        updateDates();
        synchronizeGuests();
        choose(one('h4', row)?.textContent.trim() || '上海');
      }));
    });

    const paintSelection = () => activeRows.forEach((row, index) => {
      row.classList.toggle('hs_hover_l7Rtp', index === selectedRow);
      row.setAttribute('aria-selected', String(index === selectedRow));
    });

    const buildDynamicSuggestions = async val => {
      const box = document.createElement('div');
      box.className = 'ct-hotel-suggest-box';
      const matches = supportedCities.filter(c => c.includes(val) || val.includes(c));
      const rows = [];
      matches.forEach(city => {
        const item = document.createElement('div');
        item.className = 'ct-hotel-suggest-item';
        item.innerHTML = '<strong>' + city + '</strong><span>热门城市 · 中国</span>';
        item.addEventListener('click', () => choose(city));
        box.append(item);
        rows.push(item);
      });
      try {
        const res = await fetch('/api/hotels/search?keyword=' + encodeURIComponent(val));
        if (res.ok) {
          const data = await res.json();
          (data.hotels || []).slice(0, 5).forEach(h => {
            const item = document.createElement('div');
            item.className = 'ct-hotel-suggest-item';
            item.innerHTML = '<strong>' + h.name + '</strong><span>' + h.city + ' · ' + h.district + ' · ¥' + h.price + '起</span>';
            item.addEventListener('click', () => {
              choose(h.city);
              const kwInput = one('#keyword');
              if (kwInput) kwInput.value = h.name;
            });
            box.append(item);
            rows.push(item);
          });
        }
      } catch (_) {}
      if (!rows.length) {
        const empty = document.createElement('div');
        empty.className = 'ct-hotel-suggest-empty';
        empty.textContent = '未找到与“' + val + '”直接匹配的酒店，可选择热门城市：上海、北京、三亚、杭州、成都、广州';
        box.append(empty);
      }
      return { box, rows };
    };

    const open = async () => {
      await ready;
      clearError();
      const value = destination.value.trim();
      if (!value) {
        host.replaceChildren(citiesPanel);
        activeRows = [];
      } else {
        const { box, rows } = await buildDynamicSuggestions(value);
        host.replaceChildren(box);
        activeRows = rows;
      }
      selectedRow = 0;
      paintSelection();
      host.hidden = false;
      destination.setAttribute('aria-expanded', 'true');
      underline('#0086f6');
    };

    destination.setAttribute('aria-expanded', 'false');
    destination.addEventListener('focus', open);
    destination.addEventListener('click', open);
    destination.addEventListener('input', open);
    destination.addEventListener('keydown', event => {
      if (event.key === 'Tab') close();
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (host.hidden) open();
        else if (activeRows.length) {
          selectedRow = (selectedRow + (event.key === 'ArrowDown' ? 1 : -1) + activeRows.length) % activeRows.length;
          paintSelection();
        }
      }
      if (event.key === 'Enter') {
        event.preventDefault();
        if (!host.hidden && activeRows.length) activeRows[selectedRow].click();
        else search();
      }
    });
    document.addEventListener('click', event => { if (!container.contains(event.target)) close(); });
    validateDestination = () => {
      if (destination.value.trim()) return true;
      close();
      ready.then(() => {
        container.prepend(errorPanel);
        const lbl = one('label', field);
        if (lbl) lbl.style.color = '#f5190a';
        destination.setAttribute('aria-invalid', 'true');
        underline('#f5190a');
      });
      return false;
    };
  }

  const keyword = one('#keyword');
  if (keyword) {
    keyword.value = query.get('keyword') || '';
    keyword.addEventListener('keydown', event => {
      if (event.key === 'Enter') { event.preventDefault(); search(); }
    });
  }

  bind(one('[class*="hs_search-btn-container_"]'), 'hotel-search', search);
  bind(one('#checkIn'), 'hotel-checkin', () => calendar('checkin'));
  bind(one('#checkOut'), 'hotel-checkout', () => calendar('checkout'));
  updateDates();
  document.addEventListener('click', event => {
    if (calendarPanel && !calendarPanel.hidden && !event.target.closest('[class*="hs_li-item-calendar_"]')) closeCalendar();
  });

  // Guest stepper (fixed event bubbling & disabled states!)
  const guests = one('[class*="hs_guest-box_"]');
  const guestTrigger = one('[class*="hs_room-guest-normal_"]');
  const guestArrow = guestTrigger && one('svg', guestTrigger);
  const guestClosedPath = guestArrow && one('path', guestArrow)?.getAttribute('d');
  const setGuestOpen = open => {
    if (!guests || !guestTrigger) return;
    guests.style.display = open ? 'block' : 'none';
    guestTrigger.setAttribute('aria-expanded', String(open));
    if (guestArrow && one('path', guestArrow)) {
      one('path', guestArrow).setAttribute('d', open ? 'm136.147 88.577 48.436 57.314a5.333 5.333 0 0 0-4.073 8.776H75.49a5.333 5.333 0 0 0-4.073-8.776l48.436-57.315a10.668 10.668 0 0 0 16.294 0z' : guestClosedPath);
      one('path', guestArrow).setAttribute('fill', open ? '#0086f6' : '#333');
    }
    let underline = one('[class*="hs_bottom-line_"]', guestTrigger);
    if (open && !underline) {
      underline = document.createElement('div');
      underline.className = 'hs_bottom-line_EzI6o';
      guestTrigger.append(underline);
    }
    if (!open) underline?.remove();
  };
  if (guestTrigger && guests) {
    bind(guestTrigger, 'hotel-guests', event => {
      event.stopPropagation();
      setGuestOpen(guests.style.display === 'none');
    });
    guests.addEventListener('click', event => event.stopPropagation());
    document.addEventListener('click', event => {
      if (guests.style.display !== 'none' && !guests.contains(event.target) && !guestTrigger.contains(event.target)) {
        setGuestOpen(false);
      }
    });

    const guestRows = all('[class*="hs_child-kid_"]', guests).slice(0, 3);
    let agePanel;
    const ageTemplate = fetch('/api/hotels/fragments/guest-ages').then(response => response.text()).catch(() => '');
    const updateGuests = async () => {
      const infoEl = one('[class*="hs_info_"]', guestTrigger);
      if (infoEl) infoEl.textContent = counts[0] + '间, ' + (counts[1] + counts[2]) + '位';
      guestRows.forEach((row, index) => {
        const countEl = one('[class*="hs_count_"]', row);
        if (countEl) countEl.textContent = String(counts[index]);
        all('[class*="hs_icon-btn_"]', row).forEach((button, position) => {
          const disabled = position === 0
            ? counts[index] <= (index === 2 ? 0 : index === 1 ? counts[0] : 1)
            : (index === 0 ? counts[0] >= 10 : counts[index] >= 12);
          button.setAttribute('aria-disabled', String(disabled));
          button.style.cssText = disabled
            ? 'background-color: rgb(238, 238, 238); border-color: rgb(238, 238, 238); color: rgb(255, 255, 255); cursor: not-allowed;'
            : 'cursor: pointer;';
        });
      });
      childAges.length = counts[2];
      for (let index = 0; index < counts[2]; index++) childAges[index] ||= '<1';
      const markup = await ageTemplate;
      if (markup) {
        if (!agePanel) {
          const holder = document.createElement('div');
          holder.innerHTML = markup;
          agePanel = holder.firstElementChild;
          if (agePanel) {
            agePanel.id = 'hotel-child-ages';
            one('[class*="hs_guest-select_"]', guests)?.append(agePanel);
          }
        }
        if (agePanel) {
          agePanel.hidden = counts[2] === 0;
          const container = one('[class*="hs_age-select_"]', agePanel);
          const prototype = container && one('select', container)?.cloneNode(true);
          if (container && prototype) {
            container.replaceChildren();
            childAges.forEach((age, index) => {
              const select = prototype.cloneNode(true);
              select.id = 'hotel-child-age-' + index;
              select.setAttribute('aria-label', '儿童' + (index + 1) + '年龄');
              select.value = age;
              select.addEventListener('change', () => { childAges[index] = select.value; });
              container.append(select);
            });
            if (!container.children.length) container.append(prototype);
          }
        }
      }
    };
    guestRows.forEach((row, index) => {
      const buttons = all('[class*="hs_icon-btn_"]', row);
      buttons.forEach((button, position) => bind(button, 'hotel-guest-' + index + '-' + (position ? 'plus' : 'minus'), event => {
        event.stopPropagation();
        if (button.getAttribute('aria-disabled') === 'true') return;
        counts[index] += position ? 1 : -1;
        counts[1] = Math.max(counts[0], counts[1]);
        updateGuests();
      }));
    });
    synchronizeGuests = updateGuests;
    updateGuests();
    bind(one('[class*="hs_done-span_"]', guests), 'hotel-guests-done', event => {
      event.stopPropagation();
      setGuestOpen(false);
    });
  }

  // Star selector on home / /hotels
  const stars = one('.hotel-search-box-star-choice');
  if (stars) {
    const trigger = one('[class*="hs_star-rate-normal_"]');
    const arrow = trigger && one('svg', trigger);
    const closedArrow = arrow?.cloneNode(true);
    const options = all('[class*="hs_child-kid_"]', stars);
    const labels = options.map(option => option.textContent.trim());
    const paintStars = () => {
      options.forEach((option, index) => {
        const selected = selectedStars.has(index + 2);
        option.setAttribute('role', 'checkbox');
        option.setAttribute('aria-checked', String(selected));
        all('svg', option).forEach(icon => icon.remove());
        if (selected) {
          const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
          icon.setAttribute('viewBox', '0 0 256 256');
          icon.setAttribute('width', '16');
          icon.setAttribute('height', '16');
          icon.setAttribute('fill', '#0086f6');
          icon.setAttribute('aria-hidden', 'true');
          const path = document.createElementNS(icon.namespaceURI, 'path');
          path.setAttribute('d', 'M33.895 124.516a7.948 7.948 0 0 0 .973-11.263c3.405-2.843 8.49-2.41 11.357.966l62.887 60.846c.956 1.126 2.948 1.126 4.076 0L220.44 56.178c2.868-3.377 7.952-3.809 11.357-.965a7.948 7.948 0 0 0 .974 11.262c-72.447 80.303-108.943 120.683-109.49 121.14-7.945 6.635-19.81 5.627-26.5-2.252l-62.887-60.847z');
          icon.append(path);
          option.append(icon);
        }
      });
      const info = trigger && one('[class*="hs_info_"]', trigger);
      if (info) info.textContent = starValues().map(value => labels[value - 2]).join('、') || '不限';
    };
    const setStarsOpen = open => {
      stars.style.display = open ? 'block' : 'none';
      trigger?.setAttribute('aria-expanded', String(open));
      if (trigger) one('.hs_bottom-line_q1ge-', trigger)?.remove();
      if (arrow && closedArrow) {
        arrow.replaceChildren(...[...closedArrow.childNodes].map(node => node.cloneNode(true)));
        arrow.removeAttribute('fill');
        if (open) {
          arrow.setAttribute('fill', '#0086f6');
          const path = one('path', arrow);
          if (path) {
            path.setAttribute('d', 'm136.147 88.577 48.436 57.314a5.333 5.333 0 0 0-4.073 8.776H75.49a5.333 5.333 0 0 0-4.073-8.776l48.436-57.315a10.668 10.668 0 0 0 16.294 0z');
            path.removeAttribute('fill');
          }
        }
      }
    };
    bind(trigger, 'hotel-stars', () => setStarsOpen(stars.style.display === 'none'));
    options.forEach((option, index) => bind(option, 'hotel-stars-' + (index + 2), () => {
      const value = index + 2;
      if (selectedStars.has(value)) selectedStars.delete(value);
      else selectedStars.add(value);
      paintStars();
    }));
    bind(one('[class*="hs_done-span_"]', stars), 'hotel-stars-done', () => setStarsOpen(false));
    bind(one('[class*="hs_reset-span_"]', stars), 'hotel-stars-reset', () => { selectedStars.clear(); paintStars(); });
    document.addEventListener('click', event => { if (trigger && !trigger.parentElement.contains(event.target)) setStarsOpen(false); });
    paintStars();
  }

  // Wire all hotel recommendation links on /hotels
  all('a[data-source-href*="hotels.ctrip.com/hotels/"]').forEach(link => {
    const match = (link.dataset.sourceHref || '').match(/\/hotels\/(\d+)\.html/);
    if (match) {
      const known = new Set(['15330994', '6245432', '131955233', '126754829', '439892', '441585', '1563694', '2301055', '96662327', '5982069', '133905807', '4537223', '54667317', '128902177']);
      link.href = known.has(match[1]) ? '/hotels/' + match[1] : '/hotels/6245432';
      delete link.dataset.outOfScope;
    }
  });

  // === HOTEL RESULTS PAGE (/hotels/results) ===
  if (capture === 'hotel-results') {
    const guestSummary = one('.Pc63Ptvp_pxmiHwDEpx8');
    if (guestSummary) guestSummary.textContent = counts[0] + '间, ' + counts[1] + '成人, ' + counts[2] + '儿童';

    // Wire top search bar (handle duplicate #destinationInput cleanly!)
    const destInputs = all('input[id="destinationInput"]');
    const resDestInput = destInputs[0];
    const resKwInput = destInputs[1];
    const destDisplay = one('.mQ3Gz5qB_CfJh77rZH0r');
    const currentDest = query.get('destination') || destDisplay?.textContent.trim() || '上海';
    if (resDestInput) {
      resDestInput.value = currentDest;
      if (destDisplay) destDisplay.textContent = currentDest;
      resDestInput.addEventListener('input', () => {
        if (destDisplay) destDisplay.textContent = resDestInput.value;
      });
    }
    if (resKwInput) {
      resKwInput.id = 'resultsKeywordInput';
      resKwInput.value = query.get('keyword') || '';
    }
    const clearDestBtn = one('.Glo7xWr8LsfK2Ip6SrRr');
    if (clearDestBtn && resDestInput) {
      clearDestBtn.addEventListener('click', () => {
        resDestInput.value = '';
        if (destDisplay) destDisplay.textContent = '';
        resDestInput.focus();
      });
    }

    const submitResultsSearch = () => {
      const destVal = (resDestInput?.value || destDisplay?.textContent || '').trim() || '上海';
      const kwVal = (resKwInput?.value || '').trim();
      const params = new URLSearchParams({
        destination: destVal,
        keyword: kwVal,
        checkin,
        checkout,
        rooms: String(counts[0]),
        adults: String(counts[1]),
        children: String(counts[2]),
      });
      if (selectedStars.size) params.set('starlist', starValues().join(','));
      location.assign('/hotels/results?' + params);
    };

    all('.tripui-online-btn').forEach(btn => {
      if (btn.textContent.trim() === '搜索') {
        btn.addEventListener('click', event => {
          event.preventDefault();
          submitResultsSearch();
        });
      }
    });
    [resDestInput, resKwInput].forEach(inp => inp?.addEventListener('keydown', event => {
      if (event.key === 'Enter') { event.preventDefault(); submitResultsSearch(); }
    }));

    // Multi-dimensional client filtering over rendered SQLite cards
    const cards = all('.hotel-card');
    const listContainer = one('.hotel-list') || cards[0]?.parentElement?.parentElement;
    const records = cards.map((card, index) => ({
      card,
      wrapper: card.parentElement,
      index,
      price: Number(card.dataset.price || one('.sale', card)?.textContent.replace(/[^\d.]/g, '') || 0),
      score: Number(card.dataset.score || one('.score', card)?.textContent || 0),
      star: Number(card.dataset.star || one('.hotelStar', card)?.getAttribute('aria-label')?.match(/^\d+/)?.[0] || 2),
      reviews: Number(card.dataset.reviews || 0),
      breakfast: card.dataset.breakfast === '1',
      freeCancel: card.dataset.freeCancel === '1',
      brand: (card.dataset.brand || '').toLowerCase(),
      district: (card.dataset.district || '').toLowerCase(),
      facilities: (card.dataset.facilities || '').toLowerCase(),
      tags: (card.dataset.tags || '').toLowerCase(),
      badge: (card.dataset.badge || '').toLowerCase(),
      text: card.textContent.toLowerCase(),
    }));

    const filterHeading = one('.hotel-count-tip');
    const starLabels = ['2钻/星及以下|经济', '3钻/星|舒适', '4钻/星|高档', '5钻/星|豪华'];
    const starControls = all('[role="checkbox"][aria-label$="out of 5 diamonds"]');
    let activePriceRange = null; // {label, min, max}
    const activeTags = new Set(); // e.g., '上榜酒店', '全季', '亚朵', etc.
    let currentFiltersEl = null;

    const parsePriceRange = text => {
      const cleaned = text.replace(/,/g, '').trim();
      const m = cleaned.match(/¥\s*(\d+)\s*[-–~]\s*¥?\s*(\d+)/);
      if (m) return { label: text.trim(), min: Number(m[1]), max: Number(m[2]) };
      const below = cleaned.match(/¥\s*(\d+)\s*以下/);
      if (below) return { label: text.trim(), min: 0, max: Number(below[1]) };
      const above = cleaned.match(/¥\s*(\d+)\s*(?:\+|以上)/);
      if (above) return { label: text.trim(), min: Number(above[1]), max: 999999 };
      return null;
    };

    // Price range items in left filter panel (including .price-quick-choose-btn.button-item)
    const priceItems = all('.price-quick-choose-btn, .price-content .button-item, .price-content .btn-item, .price-content .price-item, .price-content [role="button"], .price-content li').filter(el => /¥\s*\d+/.test(el.textContent));
    priceItems.forEach((el, idx) => {
      const range = parsePriceRange(el.textContent);
      if (!range) return;
      el.style.cursor = 'pointer';
      bind(el, 'hotel-price-range-' + idx, () => {
        if (activePriceRange && activePriceRange.label === range.label) activePriceRange = null;
        else activePriceRange = range;
        priceItems.forEach(item => item.classList.toggle('active', activePriceRange && item.textContent.trim() === activePriceRange.label));
        applyFilters();
      });
    });

    // Hot / brand / facility chip buttons
    const hotBtns = all('.btn-style-item-content .btn-item, .btn-style-item-content [role="checkbox"]:not([aria-label$="out of 5 diamonds"])');
    hotBtns.forEach((btn, idx) => {
      const lbl = btn.textContent.trim();
      if (!lbl || lbl === '更多') return;
      btn.style.cursor = 'pointer';
      bind(btn, 'hotel-hot-chip-' + idx, () => {
        if (activeTags.has(lbl)) activeTags.delete(lbl);
        else activeTags.add(lbl);
        btn.classList.toggle('active', activeTags.has(lbl));
        btn.setAttribute('aria-checked', String(activeTags.has(lbl)));
        applyFilters();
      });
    });

    const emptyNotice = document.createElement('div');
    emptyNotice.id = 'hotel-filter-empty';
    emptyNotice.hidden = true;
    emptyNotice.style.cssText = 'background:#fff;border-radius:8px;padding:36px 20px;text-align:center;color:#5c6b7e;margin:12px 0;';
    emptyNotice.innerHTML = '<p style="margin:0 0 10px;font-size:15px;">当前筛选条件下暂无匹配酒店</p><button type="button" id="hotel-filter-reset-inline" style="background:#0086f6;color:#fff;border:0;padding:7px 18px;border-radius:5px;cursor:pointer;">清除全部筛选</button>';
    listContainer?.append(emptyNotice);

    const clearAllFilters = () => {
      selectedStars.clear();
      activePriceRange = null;
      activeTags.clear();
      priceItems.forEach(item => item.classList.remove('active'));
      hotBtns.forEach(btn => { btn.classList.remove('active'); btn.setAttribute('aria-checked', 'false'); });
      all('.checkbox-item input:checked').forEach(cb => { cb.checked = false; });
      applyFilters();
    };
    emptyNotice.querySelector('#hotel-filter-reset-inline')?.addEventListener('click', clearAllFilters);

    const applyFilters = () => {
      const checkedLabels = all('.checkbox-item input:checked').map(cb => cb.closest('.checkbox-item')?.textContent.trim() || '').filter(Boolean);
      const minScoreFilter = checkedLabels.some(l => l.includes('4.7')) ? 4.7
        : checkedLabels.some(l => l.includes('4.5')) ? 4.5
        : checkedLabels.some(l => l.includes('4.0')) ? 4.0 : 0;
      const minReviewFilter = checkedLabels.some(l => l.includes('500')) ? 500
        : checkedLabels.some(l => l.includes('200')) ? 200
        : checkedLabels.some(l => l.includes('100')) ? 100 : 0;
      const needBreakfast = checkedLabels.some(l => l.includes('含早') || l.includes('早餐'));
      const needFreeCancel = checkedLabels.some(l => l.includes('免费取消'));
      const extraKeywords = [
        ...activeTags,
        ...checkedLabels.filter(l => !/(4\.7|4\.5|4\.0|500条|200条|100条|含早|早餐|免费取消)/.test(l)),
      ];

      let visibleCount = 0;
      records.forEach(rec => {
        let ok = true;
        if (selectedStars.size > 0 && !selectedStars.has(Math.max(2, rec.star))) ok = false;
        if (ok && activePriceRange && (rec.price < activePriceRange.min || rec.price > activePriceRange.max)) ok = false;
        if (ok && minScoreFilter && rec.score < minScoreFilter) ok = false;
        if (ok && minReviewFilter && rec.reviews < minReviewFilter) ok = false;
        if (ok && needBreakfast && !rec.breakfast) ok = false;
        if (ok && needFreeCancel && !rec.freeCancel) ok = false;
        if (ok && extraKeywords.length) {
          for (const kw of extraKeywords) {
            const k = kw.replace(/\s+/g, '').toLowerCase();
            if (!rec.text.includes(k) && !rec.facilities.includes(k) && !rec.tags.includes(k) && !rec.brand.includes(k) && !rec.district.includes(k) && !rec.badge.includes(k)) {
              ok = false;
              break;
            }
          }
        }
        rec.wrapper.hidden = !ok;
        if (ok) visibleCount += 1;
      });

      starControls.forEach(control => {
        const value = Number(control.getAttribute('aria-label')[0]);
        const selected = selectedStars.has(value);
        control.setAttribute('aria-checked', String(selected));
        control.classList.toggle('active', selected);
        const icon = one('.radio-icon', control);
        if (icon) {
          icon.classList.toggle('active', selected);
          icon.classList.toggle('ic_checkboxselected', selected);
          icon.classList.toggle('ic_unselect', !selected);
        }
      });

      currentFiltersEl?.remove();
      currentFiltersEl = null;
      const chipSpecs = [];
      starValues().forEach(v => chipSpecs.push({ label: starLabels[v - 2], onRemove: () => changeStars(v) }));
      if (activePriceRange) chipSpecs.push({ label: activePriceRange.label, onRemove: () => { activePriceRange = null; priceItems.forEach(i => i.classList.remove('active')); applyFilters(); } });
      activeTags.forEach(t => chipSpecs.push({ label: t, onRemove: () => { activeTags.delete(t); hotBtns.forEach(b => { if (b.textContent.trim() === t) { b.classList.remove('active'); b.setAttribute('aria-checked', 'false'); } }); applyFilters(); } }));

      if (chipSpecs.length && one('.filter-labels-wrap')) {
        currentFiltersEl = document.createElement('div');
        currentFiltersEl.className = 'filter-current';
        chipSpecs.forEach((spec, i) => {
          const chip = document.createElement('div');
          chip.className = 'choosen-item choosen-item-vb';
          chip.innerHTML = '<span class="choosen-name"></span><i class="hotel_desktop_ctrip- ic ic_close close-icon" aria-hidden="true"></i>';
          chip.querySelector('.choosen-name').textContent = spec.label;
          bind(chip, 'hotel-chip-rm-' + i, spec.onRemove);
          currentFiltersEl.append(chip);
        });
        const clear = document.createElement('div');
        clear.className = 'clear-all';
        clear.innerHTML = '<i class="hotel_desktop_ctrip- ic ic_trash clearall-icon" aria-hidden="true"></i><span class="clear-all-txt">清除</span>';
        bind(clear, 'hotel-stars-clear', clearAllFilters);
        currentFiltersEl.append(clear);
        one('.filter-labels-wrap').append(currentFiltersEl);
      }

      if (filterHeading) {
        filterHeading.textContent = '找到' + visibleCount + '家酒店';
        filterHeading.setAttribute('aria-label', filterHeading.textContent);
      }
      emptyNotice.hidden = visibleCount > 0 || records.length === 0;
    };

    const changeStars = value => {
      if (value === undefined) selectedStars.clear();
      else if (selectedStars.has(value)) selectedStars.delete(value);
      else selectedStars.add(value);
      const values = new URLSearchParams(location.search);
      if (selectedStars.size) values.set('starlist', starValues().join(','));
      else values.delete('starlist');
      history.pushState(null, '', location.pathname + '?' + values);
      applyFilters();
    };
    starControls.forEach(control => bind(control, 'hotel-star-filter-' + control.getAttribute('aria-label')[0], () => changeStars(Number(control.getAttribute('aria-label')[0]))));
    all('.checkbox-item input').forEach(input => input.addEventListener('change', applyFilters));
    window.addEventListener('popstate', () => {
      selectedStars.clear();
      (new URLSearchParams(location.search).get('starlist') || '').split(',').filter(value => /^[2-5]$/.test(value)).forEach(value => selectedStars.add(Number(value)));
      applyFilters();
    });
    applyFilters();

    // Sort dropdown
    const sort = one('.dropdown-selector');
    const options = sort && one('.dropdown-selector-option-list', sort);
    if (sort && options) {
      bind(sort, 'hotel-sort', () => {
        const expanded = sort.getAttribute('aria-expanded') !== 'true';
        sort.setAttribute('aria-expanded', String(expanded));
        options.style.display = expanded ? 'block' : 'none';
      });
      const sortOptions = all('[role="option"]', options);
      const applySort = index => {
        const sorted = [...records].sort((l, r) => {
          if (index === 1) return r.score - l.score;
          if (index === 2) return l.price - r.price;
          if (index === 4) return r.star - l.star || r.score - l.score;
          if (index === 5) return r.price - l.price;
          return l.index - r.index;
        });
        sorted.forEach(rec => listContainer?.insertBefore(rec.wrapper, emptyNotice));
        const option = sortOptions[index];
        if (option) one('.dropdown-selector-title', sort).textContent = option.textContent.trim();
        sortOptions.forEach(item => item.setAttribute('aria-selected', String(item === option)));
        options.style.display = 'none';
        sort.setAttribute('aria-expanded', 'false');
      };
      sortOptions.forEach((option, index) => bind(option, 'hotel-sort-' + index, event => {
        event.stopPropagation();
        applySort(index);
        const values = new URLSearchParams(location.search);
        values.set('sort', String(index));
        history.replaceState(null, '', location.pathname + '?' + values);
      }));
      applySort(Number(query.get('sort') || 0));
    }

    // Bind card gallery arrows & ensure ENTIRE hotel card + title + book-btn navigates to /hotels/<id>
    const stayQs = stayParams().toString();
    cards.forEach(card => {
      const hid = card.id;
      const detailUrl = '/hotels/' + hid + '?' + stayQs;
      card.style.cursor = 'pointer';
      card.addEventListener('click', event => {
        if (event.target.closest('a, button, .operate-btn, input, select')) return;
        location.assign(detailUrl);
      });
      const titleEl = one('.hotelName', card);
      if (titleEl && titleEl.tagName !== 'A') {
        titleEl.style.cursor = 'pointer';
        bind(titleEl, 'hotel-title-' + hid, () => location.assign(detailUrl));
      }
      const bookBtn = one('.book-btn', card);
      if (bookBtn && bookBtn.tagName !== 'A') {
        bind(bookBtn, 'hotel-detail-' + hid, () => location.assign(detailUrl));
      }
      const images = one('.multi-images', card);
      let image = 1;
      const maxSlide = Math.max(1, all('.multi-images-item', card).length - 2);
      ['left', 'right'].forEach(direction => bind(one('.operate-btn-' + direction, card), 'hotel-photo-' + hid + '-' + direction, event => {
        event.stopPropagation();
        image = Math.max(1, Math.min(maxSlide, image + (direction === 'left' ? -1 : 1)));
        if (images) images.style.transform = 'translateX(-' + image * 236 + 'px)';
      }));
    });
  }

  // === HOME & HOTEL-ENTRY: LIVE CITY RECOMMENDATION TAB ENGINE (上海/北京/广州/三亚) ===
  if (capture === 'home' || capture === 'hotel-entry') {
    const cityBtns = all('.pas_btn_XmTzE');
    const recList = one('.pas_hotel_8EyaF');
    if (cityBtns.length && recList) {
      const loadCityRecs = async (city, activeBtn) => {
        cityBtns.forEach(b => b.classList.toggle('pas_active_BaFwc', b === activeBtn));
        try {
          const resp = await fetch('/api/hotels/search?destination=' + encodeURIComponent(city));
          if (!resp.ok) return;
          const data = await resp.json();
          const list = (data.hotels || []).slice(0, 6);
          if (!list.length) return;
          const items = all('li.pas_item_7-Jyt', recList);
          items.forEach((li, idx) => {
            const h = list[idx];
            if (!h) {
              li.style.display = 'none';
              return;
            }
            li.style.display = '';
            const a = one('a.pas_link_kOrNP', li);
            if (a) {
              a.setAttribute('href', '/hotels/' + h.id + '?' + stayParams());
              a.removeAttribute('target');
            }
            const img = one('img', li);
            if (img && h.image) img.src = h.image;
            const nameEl = one('[class*="pas_name_"]', li);
            if (nameEl) nameEl.textContent = h.name;
            const scoreEl = one('[class*="pas_score_"]', li);
            if (scoreEl) scoreEl.textContent = String(h.score);
            const descEl = one('[class*="pas_desc_"]', li);
            if (descEl) descEl.textContent = h.score_label || '超棒';
            const cntEl = one('[class*="pas_count_"]', li);
            if (cntEl) cntEl.textContent = h.review_count + '条点评';
            const priceEl = one('[class*="pas_price_"]', li);
            if (priceEl) priceEl.textContent = '¥' + h.price;
          });
        } catch (_) {}
      };
      cityBtns.forEach(btn => {
        const city = (btn.textContent || '').trim();
        if (!city) return;
        btn.addEventListener('click', event => {
          event.preventDefault();
          loadCityRecs(city, btn);
        });
      });
    }
  }

  // === CAPTURED HOTEL DETAIL PAGES (15330994, 6245432, 131955233, 126754829) ===
  if (['hotel-15330994', 'hotel-6245432', 'hotel-131955233', 'hotel-126754829'].includes(capture)) {
    const hotelId = capture.replace('hotel-', '');
    const navigation = one('[class*="components_tabNavgationPinned__"]');
    const header = one('[class*="page_hotelHeaderModuleBE__"]');
    const roomList = one('#hotelRoomList');
    const scrollRooms = () => roomList && window.scrollTo({ top: roomList.getBoundingClientRect().top + window.scrollY - 54, behavior: 'instant' });

    // Bind EVERY 预订 / 领券订 button on all 4 captured detail pages -> /hotels/<id>/book!
    let hotelInfoPromise = fetch('/api/hotels/' + hotelId + '/info').then(r => r.ok ? r.json() : null).catch(() => null);

    const bindBookButtons = () => {
      const bookBtns = all('button').filter(btn => /^(预订|领券订)$/.test(btn.textContent.trim()));
      bookBtns.forEach((btn, idx) => {
        if (btn.dataset.bookBound) return;
        btn.dataset.bookBound = '1';
        btn.addEventListener('click', event => {
          event.preventDefault();
          event.stopPropagation();
          // Extract nearest room title and price from enclosing room row
          let row = btn.closest('[class*="saleRoomItemBox__"], [class*="commonRoomCard__"], [class*="commonRoomCardHidden__"]') || btn.parentElement?.parentElement?.parentElement;
          let card = btn.closest('[class*="commonRoomCard__"], [class*="commonRoomCardHidden__"]') || row;
          const titleNode = card && one('[class*="baseRoom-title"], [class*="roomName"], [class*="baseRoom-name"]', card);
          const roomName = (titleNode?.textContent || '').trim().slice(0, 36);
          const priceMatch = (row?.textContent || '').match(/¥\s*(\d{2,5})/);
          const params = stayParams();
          if (roomName) params.set('room', roomName);
          if (priceMatch) params.set('price', priceMatch[1]);
          location.assign('/hotels/' + hotelId + '/book?' + params);
        });
        btn.id ||= 'hotel-book-btn-' + idx;
      });
    };
    bindBookButtons();

    // Inject live favorite button synced with SQLite
    hotelInfoPromise.then(info => {
      if (!info || !info.hotel) return;
      const titleBox = one('[class*="headInit_headInit-title_"], [class*="detail-headline"], h1')?.parentElement;
      if (titleBox && !one('#hotel-favorite-btn')) {
        const favBtn = document.createElement('button');
        favBtn.type = 'button';
        favBtn.id = 'hotel-favorite-btn';
        favBtn.dataset.action = 'favorite';
        favBtn.setAttribute('aria-pressed', String(info.favorited));
        favBtn.style.cssText = 'margin-left:12px;padding:5px 14px;border-radius:6px;border:1px solid #cfd8e3;background:#fff;color:#0f294d;font-size:13px;cursor:pointer;vertical-align:middle;';
        const paintFav = on => {
          favBtn.textContent = on ? '已收藏' : '收藏酒店';
          favBtn.style.borderColor = on ? '#ff6b6b' : '#cfd8e3';
          favBtn.style.color = on ? '#d63031' : '#0f294d';
          favBtn.style.background = on ? '#fff5f5' : '#fff';
          favBtn.setAttribute('aria-pressed', String(on));
        };
        paintFav(info.favorited);
        favBtn.addEventListener('click', async () => {
          const resp = await fetch('/api/favorites/toggle', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              item_type: 'hotel',
              item_id: String(info.hotel.id),
              title: info.hotel.name,
              city: info.hotel.city,
              price: info.hotel.price,
              score: info.hotel.score,
              image: info.hotel.image,
              url: '/hotels/' + info.hotel.id,
            }),
          });
          if (resp.ok) {
            const data = await resp.json();
            paintFav(data.favorited);
          }
        });
        titleBox.append(favBtn);
      }
    });

    // Enable tab navigation, drawer, expand rooms across ALL 4 captured hotels
    if (navigation && header && roomList) {
      const navigationPrice = one('[class*="components_tabNavgation-right__"]', navigation);
      const backToTop = one('[aria-label="back to top"]');
      const updateNavigation = () => {
        navigation.classList.toggle('components_tabNavgationHidden__ThqdG', header.getBoundingClientRect().top > 0);
        const roomsVisible = roomList.getBoundingClientRect().top <= 54;
        if (navigationPrice) {
          navigationPrice.classList.toggle('components_priceHide__brnak', !roomsVisible);
          navigationPrice.classList.toggle('components_priceShow__MZvHQ', roomsVisible);
        }
        if (backToTop) backToTop.hidden = window.scrollY < 800;
      };
      window.addEventListener('scroll', updateNavigation, { passive: true });
      updateNavigation();
      bind(backToTop, 'hotel-back-top', () => window.scrollTo({ top: 0, behavior: 'instant' }));

      const sections = ['overview', 'rooms', 'reviews', 'facilities', 'policy', 'location'];
      let drawer = null;
      let drawerTrigger = null;
      let reviewSort = 0;
      let reviewTag = -1;
      const closeDrawer = () => {
        drawer?.remove();
        drawer = null;
        document.body.style.overflow = '';
        drawerTrigger?.focus({ preventScroll: true });
      };
      const openDrawer = async section => {
        if (capture === 'hotel-126754829') {
          const fragment = section === 'reviews' && reviewTag >= 0 ? section + '-s' + reviewSort + '-t' + reviewTag : section;
          const response = await fetch('/api/hotels/fragments/126754829-' + fragment);
          const holder = document.createElement('div');
          holder.innerHTML = await response.text();
          drawer?.remove();
          drawer = holder.firstElementChild;
          drawer.id = 'hotel-info-drawer';
          drawer.tabIndex = -1;
          drawer.setAttribute('role', 'dialog');
          drawer.setAttribute('aria-modal', 'true');
          drawer.setAttribute('aria-label', { reviews: '点评', facilities: '服务及设施', policy: '政策', location: '地点' }[section] || '酒店信息');
          document.body.append(drawer);
          document.body.style.overflow = 'hidden';
          all('[class*="drawerContainer-tabA"] > div', drawer).forEach((tab, index) => bind(tab, 'hotel-drawer-' + sections[index + 2], () => openDrawer(sections[index + 2])));
          const closeControl = one('[class*="drawerContainer-icon__"]', drawer);
          if (closeControl) {
            closeControl.setAttribute('aria-label', '关闭');
            bind(closeControl, 'hotel-drawer-close', closeDrawer);
          }
          drawer.addEventListener('click', event => { if (event.target === drawer) closeDrawer(); });
          drawer.addEventListener('keydown', event => { if (event.key === 'Escape') closeDrawer(); });
          if (section === 'reviews') {
            all('button.Y6jbaTqhIt3qdU3xFKfj', drawer).forEach((tag, index) => bind(tag, 'hotel-review-tag-' + index, () => {
              reviewTag = index;
              if (index === 0) reviewSort = 0;
              openDrawer('reviews');
            }));
          }
          drawer.focus({ preventScroll: true });
        } else {
          const info = await hotelInfoPromise;
          if (!info || !info.hotel) return;
          const h = info.hotel;
          const labels = { reviews: '住客点评', facilities: '服务及设施', policy: '酒店政策', location: '酒店位置' };
          const bodyMap = {
            reviews: h.score + '分（' + h.score_label + '）· 共 ' + h.review_count + ' 条住客真实点评。位置便利、服务热情周到、房间干净整洁。',
            facilities: '酒店配套设施：' + h.facilities,
            policy: '入住时间：14:00 后；退房时间：12:00 前。入住当天 18:00 前可免费取消，所有入住人需携带有效身份证件。',
            location: h.address + '（商圈：' + h.district + '）',
          };
          dialog(labels[section] || h.name, bodyMap[section] || h.description);
        }
      };

      const navigationTabs = all('[role="tab"], [class*="components_tabNavgation_item__"]', navigation);
      navigationTabs.forEach((tab, index) => {
        tab.style.cursor = 'pointer';
        bind(tab, 'hotel-section-' + (sections[index] || index), () => {
          if (index < 2) navigationTabs.forEach((item, itemIndex) => {
            item.setAttribute('aria-selected', String(itemIndex === index));
            item.classList.toggle('components_tabNavgation_item_selected__zY50C', itemIndex === index);
            item.classList.toggle('components_tabNavgationCtrip_item_selected__fy_jM', itemIndex === index);
          });
          if (index === 0) window.scrollTo({ top: 0, behavior: 'instant' });
          else if (index === 1) scrollRooms();
          else { drawerTrigger = tab; openDrawer(sections[index]); }
        });
      });
      bind(one('button', navigation), 'hotel-section-select-room', scrollRooms);
      bind(one('[class*="hotelReview"] [role="button"]') || all('[role="button"]').find(element => element.textContent.includes('显示所有') && element.textContent.includes('点评')), 'hotel-overview-reviews', event => {
        drawerTrigger = event.currentTarget;
        openDrawer('reviews');
      });

      const expandedRooms = all('[class*="commonRoomCardHidden__"]', roomList);
      const expandControl = one('[class*="compensateRoomList-foldButtonA__"]', roomList);
      let expanded = false;
      if (expandControl) {
        bind(expandControl, 'hotel-expand-rooms', () => {
          expanded = !expanded;
          expandedRooms.forEach(card => {
            card.classList.toggle('commonRoomCardHidden__FDJUX', !expanded);
            card.classList.toggle('commonRoomCard__BpNjl', expanded);
          });
          const sp = one('span', expandControl);
          if (sp) sp.textContent = expanded ? '收起' : '查看其他房型';
          expandControl.setAttribute('aria-expanded', String(expanded));
          bindBookButtons();
        });
      }
    }

    const roomControls = all('[data-test-id="baseRoom-roomAmenities"]');
    roomControls.forEach((roomControl, index) => bind(roomControl, index === 0 ? 'hotel-room-details' : 'hotel-room-details-' + index, async () => {
      if (['hotel-15330994', 'hotel-126754829'].includes(capture)) {
        const roomId = capture === 'hotel-126754829' ? (roomControl.parentElement.closest('[id]')?.id || '') : '';
        let panel = one('#hotel-room-dialog');
        if (panel && panel.dataset.roomId !== roomId) { panel.remove(); panel = null; }
        if (!panel) {
          const holder = document.createElement('div');
          const fragment = capture === 'hotel-126754829' ? '126754829-room' + (index === 0 || !roomId ? '' : '-' + roomId) : 'room-dialog';
          const resp = await fetch('/api/hotels/fragments/' + fragment);
          if (resp.ok) {
            holder.innerHTML = await resp.text();
            panel = holder.firstElementChild;
            panel.id = 'hotel-room-dialog';
            panel.dataset.roomId = roomId;
            panel.tabIndex = -1;
            document.body.append(panel);
            const close = () => { panel.hidden = true; document.body.style.overflow = ''; roomControl.focus({ preventScroll: true }); };
            bind(one('[class*="galleryModal-close_"]', panel), 'hotel-room-close', close);
            bind(all('button', panel).find(button => button.textContent.trim() === '选择房间'), 'hotel-room-select', close);
            panel.addEventListener('keydown', event => { if (event.key === 'Escape') close(); });
          }
        }
        if (panel) {
          panel.hidden = false;
          document.body.style.overflow = 'hidden';
          panel.focus();
          return;
        }
      }
      const info = await hotelInfoPromise;
      const r = info?.rooms?.[index] || info?.rooms?.[0];
      if (r) dialog(r.name, r.bed_type + ' · ' + r.area + ' · ' + r.floor + ' · ' + r.window_info + ' · ' + r.breakfast + ' · ' + r.amenities);
    }));

    // Live Room-Filter Engine for ALL captured hotel detail pages (含早餐/免费取消/大床房/双床房/立即确认/在线付款/到店付款/优惠券)
    if (roomList) {
      const filterChips = all('[class*="filterCondition-filterItem__"]');
      const activeRoomFilters = new Set();
      let filterStatusEl = null;

      const matchText = (text, label) => {
        if (label.includes('含早餐')) return /含早|双早|单早|1份早餐|2份早餐|自助早|有早餐/.test(text);
        if (label.includes('免费取消')) return /免费取消/.test(text);
        if (label.includes('大床')) return /大床/.test(text);
        if (label.includes('双床')) return /双床|两张|2张/.test(text);
        if (label.includes('到店付')) return /到店付/.test(text);
        if (label.includes('在线付')) return /在线付|预订|领券订/.test(text);
        if (label.includes('优惠券')) return /券|立减|优惠/.test(text);
        if (label.includes('立即确认')) return /立即确认|预订|领券订/.test(text);
        return true;
      };
      const isRateLevelFilter = label => /含早餐|免费取消|到店付|在线付|优惠券|立即确认/.test(label);

      const applyRoomFilters = () => {
        const allRoomCards = all('[class*="commonRoomCard__"], [class*="commonRoomCardHidden__"]', roomList);
        const filters = [...activeRoomFilters];
        const baseFilters = filters.filter(l => !isRateLevelFilter(l));
        const rateFilters = filters.filter(l => isRateLevelFilter(l));
        let visibleRooms = 0;
        let visibleRates = 0;
        allRoomCards.forEach(card => {
          if (filters.length > 0 && card.className.includes('commonRoomCardHidden__')) {
            card.classList.remove('commonRoomCardHidden__FDJUX');
            card.classList.add('commonRoomCard__BpNjl');
          }
          const cardText = (card.textContent || '').replace(/\s+/g, ' ');
          const baseOk = baseFilters.every(lbl => matchText(cardText, lbl));
          const subRows = all('[class*="saleRoomItemBox__"]', card);
          let cardHasVisibleRate = true;
          if (subRows.length > 0) {
            let matchedSub = 0;
            subRows.forEach(row => {
              const rowText = (row.textContent || '').replace(/\s+/g, ' ');
              const rowOk = baseOk && rateFilters.every(lbl => matchText(rowText, lbl));
              row.style.display = rowOk ? '' : 'none';
              if (rowOk) matchedSub += 1;
            });
            cardHasVisibleRate = matchedSub > 0;
            if (baseOk && cardHasVisibleRate) visibleRates += matchedSub;
          } else {
            cardHasVisibleRate = rateFilters.every(lbl => matchText(cardText, lbl));
            if (baseOk && cardHasVisibleRate) visibleRates += 1;
          }
          const ok = baseOk && cardHasVisibleRate;
          card.style.display = ok ? '' : 'none';
          if (ok) visibleRooms += 1;
        });

        filterChips.forEach(chip => {
          const lbl = (chip.textContent || '').trim();
          const on = activeRoomFilters.has(lbl);
          chip.setAttribute('aria-pressed', String(on));
          chip.style.background = on ? '#e8f3ff' : '';
          chip.style.color = on ? '#0086f6' : '';
          chip.style.borderColor = on ? '#0086f6' : '';
          chip.style.fontWeight = on ? '700' : '';
        });

        if (!filterStatusEl) {
          filterStatusEl = document.createElement('div');
          filterStatusEl.id = 'hotel-room-filter-status';
          filterStatusEl.style.cssText = 'margin:8px 0 10px;padding:8px 12px;border-radius:6px;background:#eef6ff;color:#0f294d;font-size:13px;display:none;align-items:center;justify-content:space-between;';
          roomList.prepend(filterStatusEl);
        }
        if (activeRoomFilters.size > 0) {
          filterStatusEl.style.display = 'flex';
          filterStatusEl.innerHTML =
            '<span>已按「<strong>' + [...activeRoomFilters].join(' + ') + '</strong>」筛选，共找到 <strong>' + visibleRooms + '</strong> 个房型（<strong>' + visibleRates + '</strong> 个报价）</span>' +
            '<button type="button" id="hotel-room-filter-clear" style="border:1px solid #0086f6;background:#fff;color:#0086f6;border-radius:4px;padding:3px 10px;font-size:12px;cursor:pointer;">清除筛选</button>';
          one('#hotel-room-filter-clear', filterStatusEl)?.addEventListener('click', () => {
            activeRoomFilters.clear();
            applyRoomFilters();
          });
        } else {
          filterStatusEl.style.display = 'none';
        }
        bindBookButtons();
      };

      filterChips.forEach((chip, idx) => {
        const lbl = (chip.textContent || '').trim();
        if (!lbl) return;
        chip.style.cursor = 'pointer';
        bind(chip, 'hotel-room-filter-' + idx, () => {
          if (activeRoomFilters.has(lbl)) activeRoomFilters.delete(lbl);
          else activeRoomFilters.add(lbl);
          applyRoomFilters();
        });
      });
    }

    const more = all('button').find(button => button.textContent.trim() === '查看更多选项');
    bind(more, 'hotel-room-options', () => scrollRooms());
  }
})();
