'use strict';
(() => {
  const one = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const query = new URLSearchParams(location.search);
  const escHtml = str => String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  const go = values => {
    const parameters = new URLSearchParams(values);
    for (const name of ['validation', 'days', 'month', 'start', 'end', 'destination', 'origin']) {
      if ((values.state !== 'selected' || name === 'validation') && !parameters.has(name) && query.has(name)) {
        parameters.set(name, query.get(name));
      }
    }
    const destInput = one('#ai-destination');
    if (destInput && destInput.value.trim() && !parameters.has('destination')) {
      parameters.set('destination', destInput.value.trim());
    }
    location.assign('/ai-planner' + (parameters.size ? '?' + parameters : ''));
  };

  function bind(selector, id, callback) {
    const element = one(selector);
    if (!element) return;
    element.id = id;
    element.setAttribute('role', 'button');
    element.tabIndex = 0;
    element.addEventListener('click', callback);
    element.addEventListener('keydown', event => {
      if (event.target === element && ['Enter', ' '].includes(event.key)) {
        event.preventDefault();
        element.click();
      }
    });
  }

  // 1. Inject concise Ctrip main-site top navigation bar into #hp_top_layer
  const topLayer = one('#hp_top_layer');
  if (topLayer && !one('.ai-topbar-inner', topLayer)) {
    topLayer.classList.add('ai-top-nav-host');
    topLayer.innerHTML =
      '<div class="ai-topbar-inner">' +
        '<div class="ai-topbar-left">' +
          '<a class="ai-topbar-logo" href="/" title="返回携程首页">' +
            '<img src="/assets/hotels/8e2712826cfdee9cd83a859e.png" alt="携程旅行网">' +
            '<span class="ai-topbar-badge">AI行程助手</span>' +
          '</a>' +
          '<nav class="ai-topbar-links" aria-label="携程主站导航">' +
            '<a href="/">首页</a>' +
            '<a href="/hotels">酒店</a>' +
            '<a href="/flights">机票</a>' +
            '<a href="/trains">火车票</a>' +
            '<a href="/vacations">旅游</a>' +
            '<a href="/guides/community">攻略</a>' +
            '<a href="/orders">我的订单</a>' +
          '</nav>' +
        '</div>' +
        '<div class="ai-topbar-right">' +
          '<a class="ai-topbar-home-btn" href="/">返回携程主站</a>' +
        '</div>' +
      '</div>';
  }

  // 2. Sync Departure city display & departure selector popup
  let currentOrigin = query.get('origin') || one('.StartModule_startFromCity__Olv_u')?.textContent.trim() || '不限';
  const originDisplay = one('.StartModule_startFromCity__Olv_u');
  if (originDisplay && currentOrigin) originDisplay.textContent = currentOrigin;

  const originPop = one('#searchCity-pop-wrap');
  if (originPop) {
    const cityHost = one('.Recommended_locationCity__J7kEq', originPop);
    if (cityHost) {
      const originCities = ['不限', '上海', '北京', '广州', '深圳', '杭州', '成都', '西安', '南京', '厦门'];
      cityHost.innerHTML = '<div class="ai-origin-grid">' + originCities.map(city =>
        '<button type="button" class="ai-origin-chip' + (city === currentOrigin ? ' active' : '') + '" data-origin="' + escHtml(city) + '">' + escHtml(city) + '</button>'
      ).join('') + '</div>';
      all('.ai-origin-chip', cityHost).forEach(btn => {
        btn.addEventListener('click', async () => {
          const chosen = btn.dataset.origin || '不限';
          await fetch('/api/ai-planner/origin', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ origin: chosen }),
          }).catch(() => {});
          go({ origin: chosen });
        });
      });
    }
    const originSearchInput = one('input', originPop);
    if (originSearchInput) {
      originSearchInput.addEventListener('keydown', async event => {
        if (event.key === 'Enter' && originSearchInput.value.trim()) {
          event.preventDefault();
          const chosen = originSearchInput.value.trim();
          await fetch('/api/ai-planner/origin', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ origin: chosen }),
          }).catch(() => {});
          go({ origin: chosen });
        }
      });
    }
  }

  bind('.StartModule_startFromBox__Fpv3R', 'ai-departure', () => go({ panel: 'departure' }));
  bind('.SelectDayBox_headingToRightBox__gJUAO', 'ai-dates', () => go({ panel: query.has('start') ? 'calendar' : 'dates' }));
  bind('.PreferencesBox_preferencesBox__xOtKR', 'ai-preferences', () => go({ panel: 'preferences' }));
  bind('.StartModule_loginBtnBox__qsACp', 'ai-signin', () => location.assign('/signin'));
  bind('.StartModule_create__2HQiw', 'ai-manual-create', () => {
    const dest = one('#ai-destination');
    if (dest && !dest.value.trim()) {
      dest.value = '上海';
    }
    one('#ai-plan')?.click();
  });

  // 3. Date label helper & sync
  function dateText(value) {
    const date = new Date(value + 'T00:00:00Z');
    return (date.getUTCMonth() + 1) + '月' + date.getUTCDate() + '日 周' + '日一二三四五六'[date.getUTCDay()];
  }

  const chosenDate = one('.SelectDayBox_dayNumber__yMOAH');
  if (chosenDate && (query.has('start') || query.has('days') || query.has('month'))) {
    const days = query.get('days');
    const month = query.get('month');
    if (query.has('start') && query.has('end')) {
      const count = Math.round((new Date(query.get('end')) - new Date(query.get('start'))) / 86400000) + 1;
      chosenDate.textContent = dateText(query.get('start')) + ' - ' + dateText(query.get('end')) + ' (' + count + ' 天)';
    } else {
      chosenDate.textContent = month ? month + '月的任意日期' + (days ? '(' + days + ' 天）' : '') : (days || '3') + ' 天';
    }
    chosenDate.style.color = 'rgb(17,17,17)';
  }

  // 4. Destination input & real live autocomplete suggestions (NEVER clears destination.value!)
  const destination = one('#ai-destination');
  if (query.get('state') === 'validation') query.set('validation', '1');
  if (destination && query.get('state') !== 'empty') {
    const validation = query.get('validation') === '1' && !destination.value.trim();
    destination.placeholder = validation ? '请输入一个目的地' : '国家 / 城市 / 地标';
    destination.classList.toggle('input_placeholder_error', validation);
    const wrap = destination.closest('.SearchBarBox_searchBarWrap__jNS6Z');
    if (wrap) wrap.style.borderColor = validation ? 'rgb(245,25,10)' : 'rgb(229,229,229)';
  }

  // Add quick popular destination chips right inside StartModule_startBoxContent
  const startBoxContent = one('.StartModule_startBoxContent__JGeEA');
  if (startBoxContent && destination && !one('.ai-quick-dests', startBoxContent)) {
    const chips = document.createElement('div');
    chips.className = 'ai-quick-dests';
    chips.innerHTML = '<span>热门目的地：</span>' + ['上海', '北京', '三亚', '杭州', '成都', '西安', '厦门', '日本东京'].map(c =>
      '<button type="button" class="ai-quick-dest-chip" data-quick-dest="' + c + '">' + c + '</button>'
    ).join('');
    startBoxContent.append(chips);
    all('.ai-quick-dest-chip', chips).forEach(btn => {
      btn.addEventListener('click', () => {
        destination.value = btn.dataset.quickDest || '';
        destination.classList.remove('input_placeholder_error');
        const wrap = destination.closest('.SearchBarBox_searchBarWrap__jNS6Z');
        if (wrap) wrap.style.borderColor = 'rgb(229,229,229)';
        one('#ai-live-suggestions')?.remove();
        one('#ai-empty-suggestions')?.remove();
      });
    });
  }

  let lookupVersion = 0;
  function closeSuggestions() {
    one('#ai-live-suggestions')?.remove();
    one('#ai-empty-suggestions')?.remove();
  }

  async function fetchDestinationSuggestions(keyword) {
    if (!destination) return;
    const version = ++lookupVersion;
    try {
      const response = await fetch('/api/ai-planner/suggestions?format=json&destination=' + encodeURIComponent(keyword));
      if (!response.ok) return;
      const data = await response.json();
      if (version !== lookupVersion || destination.value.trim() !== keyword.trim()) return;
      closeSuggestions();
      const wrap = destination.closest('.SearchBarBox_searchBarWrap__jNS6Z');
      if (!wrap) return;
      const pop = document.createElement('div');
      pop.id = 'ai-live-suggestions';
      pop.className = 'SearchBarBox_searchPop__rGLzg ai-suggest-pop';
      const list = data.suggestions || [];
      if (!list.length) {
        pop.innerHTML =
          '<div class="ai-suggest-list">' +
            '<div style="padding:14px 12px;font-size:13px;color:#6b7c93;">未找到匹配的热门预设，您仍可直接点击「AI规划旅程」为「' + escHtml(keyword) + '」生成定制行程。</div>' +
          '</div>';
      } else {
        pop.innerHTML = '<div class="ai-suggest-list">' + list.map(item =>
          '<button type="button" class="ai-suggest-item" data-dest="' + escHtml(item.name) + '">' +
            '<div class="ai-suggest-main"><strong>' + escHtml(item.name) + '</strong>' +
            '<span class="ai-suggest-region">' + escHtml(item.region) + '</span></div>' +
            '<div class="ai-suggest-sub">' + escHtml(item.tag) + ' · 建议 ' + escHtml(item.rec_days) + '</div>' +
          '</button>'
        ).join('') + '</div>';
      }
      wrap.append(pop);
      all('.ai-suggest-item', pop).forEach(btn => {
        btn.addEventListener('click', () => {
          destination.value = btn.dataset.dest || '';
          destination.classList.remove('input_placeholder_error');
          wrap.style.borderColor = 'rgb(229,229,229)';
          closeSuggestions();
        });
      });
    } catch (_) {}
  }

  if (destination) {
    destination.addEventListener('input', () => {
      const keyword = destination.value.trim();
      query.delete('validation');
      destination.classList.remove('input_placeholder_error');
      destination.placeholder = '国家 / 城市 / 地标';
      const wrap = destination.closest('.SearchBarBox_searchBarWrap__jNS6Z');
      if (wrap) wrap.style.borderColor = 'rgb(229,229,229)';
      if (!keyword) {
        closeSuggestions();
        return;
      }
      fetchDestinationSuggestions(keyword);
    });
    destination.addEventListener('focus', () => {
      fetchDestinationSuggestions(destination.value.trim());
    });
    document.addEventListener('click', event => {
      const wrap = destination.closest('.SearchBarBox_searchBarWrap__jNS6Z');
      if (wrap && !wrap.contains(event.target)) closeSuggestions();
    });
  }

  // 5. Preferences textarea placeholder overlap FIX
  const preferenceInput = one('#ai-preferences-input');
  const syncPreferencePlaceholder = () => {
    if (!preferenceInput) return;
    const counter = one('.TextArea_count___0Tap');
    if (counter) counter.textContent = preferenceInput.value.length + '/1000';
    const ph = one('.taro-textarea__placeholder') || one('.Preferences_placeholder__V8sVu');
    if (ph) {
      ph.style.display = preferenceInput.value.length > 0 ? 'none' : 'block';
    }
  };
  if (preferenceInput) {
    preferenceInput.addEventListener('input', syncPreferencePlaceholder);
    preferenceInput.addEventListener('compositionend', syncPreferencePlaceholder);
    preferenceInput.addEventListener('focus', syncPreferencePlaceholder);
    preferenceInput.addEventListener('blur', syncPreferencePlaceholder);
    syncPreferencePlaceholder();
  }
  bind('.Preferences_clearBtn__lcZTp', 'ai-preferences-clear', () => {
    if (!preferenceInput) return;
    preferenceInput.value = '';
    syncPreferencePlaceholder();
  });
  bind('.Preferences_doneBtn__uzbRf', 'ai-preferences-done', async () => {
    if (!preferenceInput) return;
    const response = await fetch('/api/ai-planner/preferences', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: preferenceInput.value }),
    });
    if (response.ok) go({});
  });

  // 6. Flexible days / month / calendar panels (preserve full interaction)
  let selectedDays = query.get('days') || '';
  let selectedMonth = query.get('month') || '';
  const dayItems = all('.SelectDayBox_dateItem__oIglL').filter(element => !element.closest('.SelectDayBox_monthListBox__VNVd0'));
  const monthItems = all('.SelectDayBox_monthListBox__VNVd0 .SelectDayBox_dateItem__oIglL');
  const customDays = one('.DayInput_inputContainer__JHV_h input');

  function flexibleLabel() {
    const days = selectedDays ? selectedDays + ' 天' : '任意天数';
    return selectedMonth ? selectedMonth + '月的任意日期' + (selectedDays ? '(' + days + '）' : '') : selectedDays ? days : '';
  }
  function updateFlexible() {
    [...dayItems, ...monthItems].forEach(element => {
      const selected = dayItems.includes(element) ? element.textContent.trim() === selectedDays + ' 天' : element.textContent.trim() === selectedMonth + '月';
      element.parentElement.style.borderColor = selected ? 'rgb(0,111,246)' : 'rgb(229,229,229)';
      element.parentElement.style.backgroundColor = selected ? 'rgba(0,111,246,0.08)' : '';
      const span = element.querySelector('span');
      if (span) span.style.color = selected ? 'rgb(0,111,246)' : 'rgb(17,17,17)';
      element.setAttribute('aria-pressed', String(selected));
    });
    const submitBtn = one('.Duration_button__3wLz4');
    if (submitBtn) {
      const enabled = Boolean(selectedDays || selectedMonth);
      submitBtn.disabled = !enabled;
      submitBtn.setAttribute('aria-disabled', String(!enabled));
      submitBtn.classList.toggle('atom__button_primary_disabled', !enabled);
      submitBtn.querySelector('span')?.classList.toggle('atom__button_primary_disabled_text', !enabled);
    }
    const dateTextEl = one('.Duration_DateText__0RSs1');
    if (dateTextEl) dateTextEl.textContent = flexibleLabel();
    all('.DayInput_iconBox__XZAnu span').forEach((icon, index) => {
      const enabled = index ? Number(selectedDays || 0) < 90 : Number(selectedDays || 0) > 1;
      icon.style.color = enabled ? 'rgb(0,111,246)' : 'rgb(229,229,229)';
    });
    const placeholder = one('.DayInput_placeholderTextWrap__gC_aE');
    if (placeholder) placeholder.style.display = customDays?.value ? 'none' : '';
  }
  dayItems.forEach((element, index) => {
    element.id = 'ai-day-' + (index + 1);
    element.setAttribute('role', 'button');
    element.tabIndex = 0;
    element.addEventListener('click', () => {
      selectedDays = selectedDays === String(index + 1) ? '' : String(index + 1);
      if (customDays) customDays.value = '';
      updateFlexible();
    });
    element.addEventListener('keydown', event => { if (['Enter', ' '].includes(event.key)) { event.preventDefault(); element.click(); } });
  });
  monthItems.forEach(element => {
    const month = element.textContent.trim().replace('月', '');
    element.id = 'ai-month-' + month;
    element.setAttribute('role', 'button');
    element.tabIndex = 0;
    element.addEventListener('click', () => {
      selectedMonth = selectedMonth === month ? '' : month;
      updateFlexible();
    });
    element.addEventListener('keydown', event => { if (['Enter', ' '].includes(event.key)) { event.preventDefault(); element.click(); } });
  });
  function changeCustomDays(value) {
    one('.DayInput_tips__Zxw28')?.remove();
    if (value === '') { selectedDays = ''; updateFlexible(); return; }
    if (!/^\d+$/.test(value) || Number(value) < 1) return;
    if (Number(value) > 90) {
      const tip = document.createElement('span');
      tip.className = 'taro-text xt-text_no_highlight DayInput_tips__Zxw28';
      tip.style.color = 'rgb(245,25,10)';
      tip.textContent = '输入时间超过最大天数限制';
      one('.DayInput_dayInputContent__G956Z')?.prepend(tip);
      return;
    }
    selectedDays = String(Number(value));
    updateFlexible();
  }
  if (customDays) {
    customDays.id = 'ai-custom-days';
    customDays.setAttribute('aria-label', '天数');
    customDays.addEventListener('input', () => changeCustomDays(customDays.value));
    all('.DayInput_iconBox__XZAnu').forEach((element, index) => {
      element.id = index ? 'ai-days-increase' : 'ai-days-decrease';
      element.setAttribute('role', 'button');
      element.setAttribute('aria-label', index ? '增加天数' : '减少天数');
      element.tabIndex = 0;
      element.addEventListener('click', () => {
        const count = Number(selectedDays || 0) + (index ? 1 : -1);
        if (count < 1 || count > 90) return;
        customDays.value = String(count);
        changeCustomDays(customDays.value);
      });
      element.addEventListener('keydown', event => { if (event.key === 'Enter') element.click(); });
    });
    if (selectedDays || selectedMonth) updateFlexible();
  }
  bind('.Duration_button__3wLz4', 'ai-days-done', () => {
    if (selectedDays || selectedMonth) go({ state: 'selected', days: selectedDays || '3', ...(selectedMonth ? { month: selectedMonth } : {}) });
  });
  all('.Header_item__06W6V').forEach((element, index) => {
    element.id = index ? 'ai-flexible-tab' : 'ai-calendar-tab';
    element.setAttribute('role', 'tab');
    element.tabIndex = 0;
    element.addEventListener('click', () => {
      all('.Header_item__06W6V').forEach((tab, position) => {
        tab.style.color = position === index ? 'rgb(255,255,255)' : 'rgb(17,17,17)';
        tab.style.backgroundColor = position === index ? 'rgb(0,111,246)' : 'rgb(245,247,250)';
        tab.setAttribute('aria-selected', String(position === index));
      });
      const modules = [...(one('.SelectDatePop_selectDataPop__RW2A_')?.children || [])].slice(1);
      modules.forEach((module, position) => {
        module.classList.toggle('SelectDatePop_moduleShow__wVQ_8', position === index);
        module.classList.toggle('SelectDatePop_moduleHide__iSZR_', position !== index);
      });
    });
    element.addEventListener('keydown', event => { if (event.key === 'Enter') element.click(); });
  });

  let calendarStart = query.get('start') || '';
  let calendarEnd = query.get('end') || '';
  let calendarMonth = 10;
  let calendarYear = 2026;
  const calendarMonths = all('.c-calendar-month');
  const cellTemplate = one('.c-calendar-month td[data-d]')?.cloneNode(true);
  function updateCalendar() {
    all('.c-calendar-month td[data-d]').forEach(cell => {
      const value = cell.dataset.d.slice(0, 10);
      const first = value === calendarStart;
      const last = value === calendarEnd;
      const between = calendarStart && calendarEnd && value > calendarStart && value < calendarEnd;
      cell.className = [first || last ? 'is-selected' : '', between ? 'is-in-range' : '', calendarEnd ? 'in-range' : '', first ? 'is-selected-first' : '', last ? 'is-selected-last' : '', 'is-allow-hover'].filter(Boolean).join(' ');
      cell.setAttribute('aria-selected', String(first || last));
      cell.setAttribute('aria-current', String(first || last));
      cell.querySelector('[role="checkbox"]')?.setAttribute('aria-checked', String(first || last));
      cell.style.color = between ? 'rgb(17,54,166)' : [0, 6].includes(new Date(value + 'T00:00:00Z').getUTCDay()) ? 'rgb(17,54,166)' : '';
    });
    const footer = one('.footer_calendarFooterText__kad9S');
    one('.footer_calendarToast__V0P19')?.remove();
    if (calendarStart && !calendarEnd) {
      const prompt = document.createElement('span');
      prompt.className = 'taro-text xt-text_no_highlight footer_calendarToast__V0P19';
      prompt.style.fontSize = '12px';
      prompt.style.fontWeight = '400';
      prompt.textContent = '请选择返程日期';
      one('.footer_footerContent___Lqef')?.append(prompt);
    }
    const days = calendarEnd ? Math.round((new Date(calendarEnd) - new Date(calendarStart)) / 86400000) + 1 : 0;
    if (footer) footer.textContent = (calendarStart ? dateText(calendarStart) : '请选择') + ' - ' + (calendarEnd ? dateText(calendarEnd) + ' (' + days + ' 天)' : '请选择');
    const button = one('.calendarWrap button');
    if (button) {
      button.disabled = !calendarEnd;
      button.setAttribute('aria-disabled', String(!calendarEnd));
      button.classList.toggle('atom__button_primary_disabled', !calendarEnd);
      button.querySelector('span')?.classList.toggle('atom__button_primary_disabled_text', !calendarEnd);
    }
  }
  function bindCalendarCells() {
    all('.c-calendar-month td[data-d] [role="checkbox"]').forEach(element => {
      element.tabIndex = 0;
      element.onclick = () => {
        const value = element.closest('td').dataset.d.slice(0, 10);
        if (!calendarStart || calendarEnd || value < calendarStart) { calendarStart = value; calendarEnd = ''; }
        else calendarEnd = value;
        updateCalendar();
      };
      element.onkeydown = event => { if (['Enter', ' '].includes(event.key)) { event.preventDefault(); element.click(); } };
    });
  }
  function renderMonths() {
    calendarMonths.forEach((module, offset) => {
      const start = new Date(Date.UTC(calendarYear, calendarMonth + offset, 1));
      const year = start.getUTCFullYear();
      const month = start.getUTCMonth();
      const title = year + '年' + (month + 1) + '月';
      module.querySelector('h2').textContent = title;
      module.querySelector('header').setAttribute('aria-label', title);
      module.querySelector('table').setAttribute('aria-label', title);
      const body = module.querySelector('tbody');
      body.replaceChildren();
      const count = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
      const weekday = start.getUTCDay();
      for (let row = 0; row < Math.ceil((weekday + count) / 7); row++) {
        const line = document.createElement('tr');
        line.className = 'c-calendar-month__week';
        line.setAttribute('role', 'row');
        for (let column = 0; column < 7; column++) {
          const day = row * 7 + column - weekday + 1;
          const cell = day > 0 && day <= count ? cellTemplate.cloneNode(true) : document.createElement('td');
          cell.setAttribute('role', 'gridcell');
          cell.setAttribute('aria-rowindex', String(row + 1));
          cell.setAttribute('aria-colindex', String(column + 1));
          cell.removeAttribute('data-focused');
          cell.removeAttribute('data-fixedfocusable');
          if (day > 0 && day <= count) {
            const d = new Date(Date.UTC(year, month, day));
            cell.dataset.d = d.toISOString();
            cell.querySelector('.day').textContent = String(day);
            const checkbox = cell.querySelector('[role="checkbox"]');
            checkbox.setAttribute('aria-label', year + '年' + (month + 1) + '月' + day + '日(星期' + '日一二三四五六'[column] + '), ');
            checkbox.removeAttribute('aria-describedby');
          } else {
            cell.setAttribute('aria-hidden', 'true');
            cell.setAttribute('aria-disabled', 'true');
          }
          line.append(cell);
        }
        body.append(line);
      }
    });
    bindCalendarCells();
    updateCalendar();
  }
  if (cellTemplate) {
    bindCalendarCells();
    if (calendarStart) updateCalendar();
    bind('.c-calendar-icon-prev-mon', 'ai-calendar-previous', () => { calendarMonth--; renderMonths(); });
    bind('.c-calendar-icon-next-mon', 'ai-calendar-next', () => { calendarMonth++; renderMonths(); });
    bind('.calendarWrap button', 'ai-calendar-done', () => { if (calendarEnd) go({ state: 'selected', start: calendarStart, end: calendarEnd }); });
  }

  // 7. Right-Hand Result Stage & Saved Itineraries ("我的已生成行程")
  let activeItineraryId = Number(query.get('itinerary_id') || 0) || null;
  let savedItineraries = [];

  function ensureResultStage() {
    const rightBox = one('.PageRoot_rightBox__W_6_g');
    if (!rightBox) return null;
    const mapPlaceholder = one('#travel-online-map-id', rightBox);
    if (mapPlaceholder) mapPlaceholder.style.display = 'none';
    const sideTools = one('#travel-map-right-card', rightBox);
    if (sideTools) sideTools.style.display = 'none';
    let stage = one('#ai-result-stage', rightBox);
    if (!stage) {
      stage = document.createElement('div');
      stage.id = 'ai-result-stage';
      stage.className = 'ai-result-stage';
      rightBox.append(stage);
    }
    return stage;
  }

  function renderWelcomeStage() {
    const stage = ensureResultStage();
    if (!stage) return;
    const samples = [
      { dest: '上海', days: 3, title: '上海经典3日游', sub: '外滩夜景 · 迪士尼 · 梧桐街区', img: '/assets/guides/cd1373ec159c294d3bcdd35f.jpg' },
      { dest: '北京', days: 4, title: '北京古都4日游', sub: '故宫中轴线 · 长城 · 颐和园', img: '/assets/hotels/08624dbe1f5648b693bcc002.jpg' },
      { dest: '三亚', days: 4, title: '三亚海岛4日躺平游', sub: '蜈支洲岛 · 亚龙湾 · 免税城', img: '/assets/hotels/7ebdb53629de60a4e5538c99.jpg' },
      { dest: '西安', days: 3, title: '西安盛唐3日文化游', sub: '兵马俑 · 大唐不夜城 · 明城墙', img: '/assets/guides/999261a7be13c150eef13e53.jpg' },
    ];
    stage.innerHTML =
      '<div class="ai-stage-welcome">' +
        '<h2>AI智能行程规划 · 一键生成逐日路线与预算</h2>' +
        '<p>在左侧输入目的地（如上海、北京、三亚、杭州、成都、西安、厦门、日本东京）、出行天数与偏好，点击「AI规划旅程」即可生成含早/中/晚景点、交通建议、预算明细及酒店/机票直达入口的专属行程。</p>' +
        '<div class="ai-template-grid">' +
          samples.map(s =>
            '<button type="button" class="ai-template-card" data-sample-dest="' + escHtml(s.dest) + '" data-sample-days="' + s.days + '">' +
              '<img src="' + escHtml(s.img) + '" alt="' + escHtml(s.title) + '">' +
              '<div class="ai-template-card-body"><strong>' + escHtml(s.title) + '</strong><span>' + escHtml(s.sub) + '</span></div>' +
            '</button>'
          ).join('') +
        '</div>' +
      '</div>';
    all('.ai-template-card', stage).forEach(card => {
      card.addEventListener('click', () => {
        if (destination) destination.value = card.dataset.sampleDest || '上海';
        generateItinerary(card.dataset.sampleDest || '上海', Number(card.dataset.sampleDays || 3));
      });
    });
  }

  function renderItinerary(item) {
    const stage = ensureResultStage();
    if (!stage || !item) return;
    activeItineraryId = item.id;
    const plan = item.plan || {};
    const budget = plan.budget || { transport: 800, hotel: 1100, dining_tickets: 700, total: item.budget_estimate || 2600 };
    const tags = plan.tags || [item.days + '日行程'];
    const links = item.links || {};
    const daysHtml = (plan.days || []).map(day =>
      '<div class="ai-day-item">' +
        '<div class="ai-day-head">' +
          '<h3><span class="ai-day-badge">Day ' + escHtml(day.day) + '</span>' + escHtml(day.theme) + '</h3>' +
          '<span class="ai-day-cost">预估 ¥' + escHtml(day.est_cost) + '/人</span>' +
        '</div>' +
        '<div class="ai-slot-list">' +
          '<div><span class="ai-slot-label">上午</span>' + escHtml(day.morning) + '</div>' +
          '<div><span class="ai-slot-label">中午</span>' + escHtml(day.noon) + '</div>' +
          '<div><span class="ai-slot-label">下午</span>' + escHtml(day.afternoon) + '</div>' +
          '<div><span class="ai-slot-label">晚上</span>' + escHtml(day.evening) + '</div>' +
        '</div>' +
        '<div class="ai-day-transit">交通建议：' + escHtml(day.transit) + '</div>' +
      '</div>'
    ).join('');

    stage.innerHTML =
      '<div class="ai-plan-card" id="ai-generated-plan">' +
        '<div class="ai-plan-header">' +
          '<div>' +
            '<h2>' + escHtml(item.title) + '</h2>' +
            '<div class="ai-plan-tags">' +
              '<span class="ai-plan-tag">出发地：' + escHtml(item.origin) + '</span>' +
              '<span class="ai-plan-tag">行程：' + escHtml(item.date_label) + '</span>' +
              tags.map(t => '<span class="ai-plan-tag">' + escHtml(t) + '</span>').join('') +
            '</div>' +
            '<p class="ai-plan-summary">' + escHtml(plan.summary || '') + '</p>' +
          '</div>' +
          '<a class="ai-saved-btn" href="/ai-planner/itinerary/' + escHtml(item.id) + '" target="_blank">独立全屏视图</a>' +
        '</div>' +
        '<div class="ai-booking-bar">' +
          '<a class="ai-book-cta" href="' + escHtml(links.hotels_url || '/hotels') + '">预订' + escHtml(item.destination) + '酒店</a>' +
          '<a class="ai-book-cta orange" href="' + escHtml(links.flights_url || '/flights') + '">查询往返' + escHtml(item.destination) + '机票</a>' +
          '<a class="ai-book-cta outline" href="' + escHtml(links.trains_url || '/trains') + '">查高铁火车票</a>' +
          '<a class="ai-book-cta outline" href="' + escHtml(links.vacations_url || '/vacations') + '">看当地跟团/自由行</a>' +
          '<a class="ai-book-cta outline" href="' + escHtml(links.guide_url || '/guides/community') + '">城市旅游攻略</a>' +
        '</div>' +
        '<div class="ai-budget-grid">' +
          '<div class="ai-budget-box"><span>大交通预估</span><strong>¥' + escHtml(budget.transport) + '</strong></div>' +
          '<div class="ai-budget-box"><span>住宿预估</span><strong>¥' + escHtml(budget.hotel) + '</strong></div>' +
          '<div class="ai-budget-box"><span>餐饮与门票</span><strong>¥' + escHtml(budget.dining_tickets) + '</strong></div>' +
          '<div class="ai-budget-box total"><span>人均预算合计</span><strong>¥' + escHtml(budget.total) + '</strong></div>' +
        '</div>' +
        '<div class="ai-days-list">' + daysHtml + '</div>' +
      '</div>';

    renderSavedList();
  }

  function renderSavedList() {
    const container = one('.StartModule_myItineraries__avplN');
    if (!container) return;
    const headText = one('.StartModule_myItinerariesHeadText__FdlET', container);
    if (headText) headText.textContent = '我的已生成行程 (' + savedItineraries.length + ')';

    // Hide the static login-required empty prompt once we manage real saved itineraries
    const emptyBox = one('.EmptyModule_emptyBox__mtcHU', container);
    const loginBtn = one('.StartModule_loginBtnBox__qsACp', container);
    let listEl = one('#ai-saved-itineraries', container);
    if (!listEl) {
      listEl = document.createElement('div');
      listEl.id = 'ai-saved-itineraries';
      listEl.className = 'ai-saved-list';
      container.append(listEl);
    }
    if (!savedItineraries.length) {
      if (emptyBox) {
        emptyBox.style.display = '';
        const t = one('.EmptyModule_title__JE3mQ', emptyBox);
        if (t) t.textContent = '暂无已保存行程，快在上方输入目的地一键生成吧';
      }
      if (loginBtn) loginBtn.style.display = 'none';
      listEl.innerHTML = '';
      return;
    }
    if (emptyBox) emptyBox.style.display = 'none';
    if (loginBtn) loginBtn.style.display = 'none';

    listEl.innerHTML = savedItineraries.map(item =>
      '<div class="ai-saved-card' + (item.id === activeItineraryId ? ' is-active' : '') + '" data-itinerary-id="' + escHtml(item.id) + '">' +
        '<div class="ai-saved-info">' +
          '<div class="ai-saved-title">' + escHtml(item.title) + '</div>' +
          '<div class="ai-saved-meta">' + escHtml(item.origin) + ' → ' + escHtml(item.destination) + ' · ' + escHtml(item.date_label) + ' · 预估 ¥' + escHtml(item.budget_estimate) + '</div>' +
        '</div>' +
        '<div class="ai-saved-actions">' +
          '<button type="button" class="ai-saved-btn" data-view-id="' + escHtml(item.id) + '">查看</button>' +
          '<button type="button" class="ai-saved-del" data-del-id="' + escHtml(item.id) + '">删除</button>' +
        '</div>' +
      '</div>'
    ).join('');

    all('.ai-saved-card', listEl).forEach(card => {
      const id = Number(card.dataset.itineraryId);
      card.addEventListener('click', ev => {
        if (ev.target.closest('.ai-saved-del')) return;
        const found = savedItineraries.find(x => x.id === id);
        if (found) renderItinerary(found);
      });
    });
    all('.ai-saved-del', listEl).forEach(btn => {
      btn.addEventListener('click', async ev => {
        ev.stopPropagation();
        const id = Number(btn.dataset.delId);
        const resp = await fetch('/api/ai-planner/itineraries/' + id, { method: 'DELETE' });
        if (resp.ok) {
          savedItineraries = savedItineraries.filter(x => x.id !== id);
          if (activeItineraryId === id) {
            activeItineraryId = null;
            if (savedItineraries.length) renderItinerary(savedItineraries[0]);
            else renderWelcomeStage();
          }
          renderSavedList();
        }
      });
    });
  }

  async function loadSavedItineraries() {
    try {
      const resp = await fetch('/api/ai-planner/itineraries');
      if (!resp.ok) return;
      const data = await resp.json();
      savedItineraries = data.itineraries || [];
      renderSavedList();
      if (activeItineraryId) {
        const match = savedItineraries.find(x => x.id === activeItineraryId);
        if (match) { renderItinerary(match); return; }
      }
      renderWelcomeStage();
    } catch (_) {
      renderWelcomeStage();
    }
  }

  async function generateItinerary(destOverride, daysOverride) {
    const destVal = (destOverride ?? destination?.value ?? '').trim();
    closeSuggestions();
    if (!destVal) {
      if (destination) {
        destination.placeholder = '请输入一个目的地';
        destination.classList.add('input_placeholder_error');
        const wrap = destination.closest('.SearchBarBox_searchBarWrap__jNS6Z');
        if (wrap) wrap.style.borderColor = 'rgb(245,25,10)';
        destination.focus();
      }
      return;
    }
    let daysNum = daysOverride || Number(query.get('days') || 0);
    if (!daysNum && query.has('start') && query.has('end')) {
      daysNum = Math.round((new Date(query.get('end')) - new Date(query.get('start'))) / 86400000) + 1;
    }
    if (!daysNum || daysNum < 1) daysNum = 3;

    const dateLabelText = chosenDate && chosenDate.textContent.trim() !== '请选择'
      ? chosenDate.textContent.trim()
      : (daysNum + ' 天');

    const planBtnText = one('.StartModule_planAIText__C_JNb');
    if (planBtnText) planBtnText.textContent = '正在规划中…';

    try {
      const resp = await fetch('/api/ai-planner/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          origin: currentOrigin || '不限',
          destination: destVal,
          days: daysNum,
          date_label: dateLabelText,
          preferences: preferenceInput?.value || '',
        }),
      });
      const data = await resp.json();
      if (resp.ok && data.itinerary) {
        savedItineraries = [data.itinerary, ...savedItineraries.filter(x => x.id !== data.itinerary.id)];
        renderItinerary(data.itinerary);
      }
    } finally {
      if (planBtnText) planBtnText.textContent = 'AI规划旅程';
    }
  }

  // Bind 「AI规划旅程」 button to real deterministic itinerary generator!
  bind('.StartModule_planAI__S_98b', 'ai-plan', () => {
    generateItinerary();
  });

  // Load persisted itineraries on page init
  loadSavedItineraries();

  window.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      if (one('#ai-live-suggestions')) { closeSuggestions(); return; }
      if (query.has('panel')) go({});
    }
    if (event.altKey && event.key === 'ArrowLeft') { event.preventDefault(); history.back(); }
    if (event.altKey && event.key === 'ArrowRight') { event.preventDefault(); history.forward(); }
  });

  function audit() {
    const images = [...document.images];
    fetch('/api/runtime-audit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        route: location.pathname + location.search,
        width: innerWidth,
        height: innerHeight,
        scroll_width: document.documentElement.scrollWidth,
        overflow: document.documentElement.scrollWidth > innerWidth,
        broken_images: images.filter(image => !image.complete || image.naturalWidth === 0).length,
        broken_image_sources: images.filter(image => !image.complete || image.naturalWidth === 0).map(image => image.src),
      }),
    }).catch(() => {});
  }
  window.addEventListener('load', () => setTimeout(audit, 300));
})();
