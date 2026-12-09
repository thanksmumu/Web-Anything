'use strict';
(() => {
  const capture = document.body.dataset.capture || '';
  if (!capture.startsWith('airport-guide') && !document.getElementById('airport-fallback-page')) return;

  // 1. Responsive left sidebar adjustment for captured airport pages
  if (capture.startsWith('airport-guide')) {
    const applyViewport = () => {
      const mini = window.innerWidth <= 1280;
      const sidebar = document.querySelector('.lsn_small_left_nav_container_KMgI-');
      sidebar?.classList.toggle('lsn_mini_left_nav_container_TASuN', mini);
      sidebar?.querySelector('.lsn_top_button_wrap_t3-TA')?.classList.toggle('lsn_icon_center_uNT-6', mini);
      sidebar?.querySelectorAll('.lsn_top_nav_qdgwe').forEach(control => control.classList.toggle('lsn_top_nav_show_none_content_pfZ8n', mini));
      sidebar?.querySelectorAll('.lsn_son_nav_wrap_TJFu2').forEach(menu => {
        menu.classList.toggle('lsn_son_hidden_vhA4D', mini);
        if (mini) menu.style.removeProperty('display');
      });
      const container = document.querySelector('#hp_container');
      if (container) {
        container.classList.toggle('left_is_mini', mini);
        container.style.paddingLeft = mini ? '76px' : '';
      }
    };
    applyViewport();
    window.addEventListener('resize', applyViewport);
  }

  // 2. Airport List page (/flights/airports): Domestic/Intl tab switcher + Search filter bar + link activation
  const allAirportBox = document.querySelector('.all_airport');
  if (allAirportBox) {
    // Activate any remaining non-Top-20 domestic or international airport links
    allAirportBox.querySelectorAll('a[data-source-href]').forEach(link => {
      if (link.getAttribute('href')) return;
      const src = link.getAttribute('data-source-href') || '';
      const domMatch = src.match(/\/booking\/airport-([a-zA-Z0-9]+)/i);
      const intlMatch = src.match(/\/international\/([a-zA-Z0-9]+)-/i);
      const code = (domMatch && domMatch[1]) || (intlMatch && intlMatch[1]);
      if (code) {
        link.href = '/flights/airports/' + code.toLowerCase();
        link.removeAttribute('aria-disabled');
      }
    });

    const panels = [...allAirportBox.querySelectorAll('.tab_box_bd > div')];
    const tabs = [...allAirportBox.querySelectorAll('.tab_box_hd li')];
    const selectTab = index => {
      tabs.forEach((item, selected) => {
        item.classList.toggle('selected', selected === index);
        item.querySelector('a')?.setAttribute('aria-selected', String(selected === index));
      });
      panels.forEach((panel, selected) => {
        panel.style.display = selected === index ? 'block' : 'none';
      });
    };
    tabs.forEach((tab, index) => {
      const control = tab.querySelector('a');
      if (!control) return;
      control.setAttribute('role', 'tab');
      control.tabIndex = 0;
      control.addEventListener('click', event => {
        event.preventDefault();
        selectTab(index);
      });
      control.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          selectTab(index);
        }
      });
    });

    // Inject live airport search/filter bar right above .tab_box_bd
    const tabBd = allAirportBox.querySelector('.tab_box_bd');
    if (tabBd && !document.getElementById('airport-filter-bar')) {
      const bar = document.createElement('div');
      bar.id = 'airport-filter-bar';
      bar.style.cssText = 'display:flex;align-items:center;gap:12px;padding:12px 16px;background:#f4f8ff;border-bottom:1px solid #d9e7f8;flex-wrap:wrap;';
      bar.innerHTML =
        '<label for="airport-filter-input" style="font-size:13px;font-weight:600;color:#0f294d;">快速查找机场：</label>' +
        '<input id="airport-filter-input" type="search" placeholder="输入城市、机场名或三字码（如 浦东 / PEK / 香港 / HKG / 东京）" ' +
        'style="flex:1;min-width:240px;max-width:440px;height:34px;padding:0 12px;border:1px solid #b9d4f2;border-radius:6px;font-size:13px;color:#222;background:#fff;">' +
        '<button type="button" id="airport-filter-clear" style="height:34px;padding:0 12px;border:1px solid #c9d9ec;border-radius:6px;background:#fff;color:#4a5e78;font-size:12px;cursor:pointer;">重置</button>' +
        '<span id="airport-filter-count" style="font-size:12px;color:#5b6f87;"></span>';
      tabBd.before(bar);

      const input = document.getElementById('airport-filter-input');
      const countEl = document.getElementById('airport-filter-count');
      const clearBtn = document.getElementById('airport-filter-clear');

      const applyFilter = () => {
        const kw = (input.value || '').trim().toLowerCase();
        const counts = panels.map(panel => {
          let hits = 0;
          const rows = [...panel.querySelectorAll('.row')];
          if (rows.length) {
            rows.forEach(row => {
              let rowHits = 0;
              row.querySelectorAll('li').forEach(li => {
                const a = li.querySelector('a');
                const href = a?.getAttribute('href') || '';
                const text = (li.textContent + ' ' + (a?.getAttribute('title') || '') + ' ' + href).toLowerCase();
                const matched = !kw || text.includes(kw);
                li.style.display = matched ? '' : 'none';
                if (matched) rowHits++;
              });
              row.style.display = rowHits > 0 ? '' : 'none';
              hits += rowHits;
            });
          } else {
            panel.querySelectorAll('li, a').forEach(item => {
              const text = (item.textContent + ' ' + (item.getAttribute('title') || '') + ' ' + (item.getAttribute('href') || '')).toLowerCase();
              const matched = !kw || text.includes(kw);
              item.style.display = matched ? '' : 'none';
              if (matched) hits++;
            });
          }
          return hits;
        });

        if (!kw) {
          countEl.textContent = '';
          return;
        }
        const total = counts.reduce((a, b) => a + b, 0);
        countEl.textContent = total > 0 ? ('共匹配 ' + total + ' 个机场') : '未找到对应机场，可尝试输入城市中文或三字码';
        // Auto-switch tab if active tab has 0 hits and another tab has hits
        const activeIdx = tabs.findIndex(t => t.classList.contains('selected'));
        if (activeIdx >= 0 && counts[activeIdx] === 0) {
          const bestIdx = counts.findIndex(c => c > 0);
          if (bestIdx >= 0) selectTab(bestIdx);
        }
      };

      input.addEventListener('input', applyFilter);
      clearBtn.addEventListener('click', () => {
        input.value = '';
        applyFilter();
        input.focus();
      });
    }
  }

  // 3. Airport Detail & Fallback pages: ensure #btn_research has value="搜索" and routes to /flights/results
  const btnSearch = document.getElementById('btn_research');
  if (btnSearch) {
    if (!btnSearch.value || !btnSearch.value.trim()) {
      btnSearch.value = '搜索';
    }
    btnSearch.setAttribute('aria-label', '搜索机票');

    // Infer current airport city from page heading or code
    const codeCityMap = {
      pek: '北京', pkx: '北京', sha: '上海', pvg: '上海', can: '广州', szx: '深圳',
      ctu: '成都', tfu: '成都', hgh: '杭州', wuh: '武汉', xiy: '西安', ckg: '重庆',
      tao: '青岛', csx: '长沙', nkg: '南京', xmn: '厦门', kmg: '昆明', dlc: '大连',
      tsn: '天津', cgo: '郑州', syx: '三亚', hak: '海口', foc: '福州', hrb: '哈尔滨',
    };
    const pathMatch = location.pathname.match(/\/flights\/airports\/([a-zA-Z0-9]+)/i);
    const currentCode = pathMatch ? pathMatch[1].toLowerCase() : '';
    const inferredCity = btnSearch.dataset.airportCity || codeCityMap[currentCode] || '北京';

    // Wire oneway/round radio buttons if present
    const onewayPanel = document.getElementById('oneway');
    const roundPanel = document.getElementById('round');
    document.querySelectorAll('input[name="flightway"], input[type="radio"]').forEach(radio => {
      radio.addEventListener('change', () => {
        if (!onewayPanel || !roundPanel) return;
        const isRound = radio.value === 'D' || radio.id.toLowerCase().includes('round');
        onewayPanel.style.display = isRound ? 'none' : '';
        roundPanel.style.display = isRound ? '' : 'none';
      });
    });

    const submitFlightSearch = event => {
      if (event) event.preventDefault();
      const isRound = roundPanel && roundPanel.style.display !== 'none';
      const origInput = document.getElementById(isRound ? 'roundTripDCity' : 'oneWayDCity') || document.getElementById('oneWayDCity');
      const destInput = document.getElementById(isRound ? 'roundTripACity' : 'oneWayACity') || document.getElementById('oneWayACity');
      const dateInput = (isRound ? roundPanel : onewayPanel)?.querySelector('.input_date') || document.querySelector('.input_date');

      let origin = (origInput?.value || '').trim();
      let destination = (destInput?.value || '').trim();
      if (!origin && !destination) {
        origin = inferredCity === '上海' ? '北京' : '上海';
        destination = inferredCity;
      } else if (!origin) {
        origin = destination === '上海' ? '北京' : '上海';
      } else if (!destination) {
        destination = origin === inferredCity ? (origin === '上海' ? '北京' : '上海') : inferredCity;
      }
      if (origin === destination) {
        destination = origin === '上海' ? '北京' : '上海';
      }

      const rawDate = (dateInput?.value || '').trim();
      const dateVal = /^\d{4}-\d{2}-\d{2}$/.test(rawDate) ? rawDate : '2026-11-04';
      const params = new URLSearchParams({
        origin,
        destination,
        date: dateVal,
        trip: isRound ? 'round' : 'oneway',
      });
      if (isRound) params.set('return_date', '2026-11-07');
      location.assign('/flights/results?' + params.toString());
    };

    btnSearch.addEventListener('click', submitFlightSearch);
    ['oneWayDCity', 'oneWayACity', 'roundTripDCity', 'roundTripACity'].forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('keydown', event => {
          if (event.key === 'Enter') submitFlightSearch(event);
        });
      }
    });
  }

  // 4. Runtime audit telemetry
  window.addEventListener('load', () => {
    const rect = selector => {
      const element = document.querySelector(selector);
      if (!element) return null;
      const bounds = element.getBoundingClientRect();
      return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
    };
    const report = {
      route: location.pathname,
      width: innerWidth,
      height: innerHeight,
      scroll_width: document.documentElement.scrollWidth,
      scroll_y: scrollY,
      heading: document.querySelector('h1')?.textContent.trim(),
      container: rect('#hp_container'),
      content: rect('#content'),
      heading_rect: rect('h1'),
      broken_images: [...document.images].filter(image => !image.complete || image.naturalWidth === 0).map(image => image.getAttribute('src')),
    };
    fetch('/api/runtime-audit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(report),
    }).catch(() => {});
  });
})();
