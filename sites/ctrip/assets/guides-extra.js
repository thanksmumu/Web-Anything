'use strict';
(() => {
  const escHtml = str => String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  const CITY_ROUTES = {
    '上海': '/guides/shanghai',
    '北京': '/guides/beijing',
    '三亚': '/guides/sanya',
    '杭州': '/guides/hangzhou',
    '成都': '/guides/chengdu',
    '广州': '/guides/guangzhou',
    '西安': '/guides/xian',
    '厦门': '/guides/xiamen',
    '重庆': '/guides/chongqing',
    '南京': '/guides/nanjing',
    '苏州': '/guides/suzhou',
    '丽江': '/guides/lijiang',
    '大理': '/guides/yunnan',
    '云南': '/guides/yunnan',
    '青岛': '/guides/qingdao',
    '长沙': '/guides/changsha',
    '香港': '/guides/hongkong',
    '澳门': '/guides/macau',
    '巴厘岛': '/guides/bali',
    '东京': '/guides/tokyo',
    '日本': '/guides/tokyo',
  };

  const SLUG_ROUTES = {
    shanghai: '/guides/shanghai',
    beijing: '/guides/beijing',
    sanya: '/guides/sanya',
    hangzhou: '/guides/hangzhou',
    chengdu: '/guides/chengdu',
    guangzhou: '/guides/guangzhou',
    xian: '/guides/xian',
    xiamen: '/guides/xiamen',
    chongqing: '/guides/chongqing',
    nanjing: '/guides/nanjing',
    suzhou: '/guides/suzhou',
    lijiang: '/guides/lijiang',
    yunnan: '/guides/yunnan',
    qingdao: '/guides/qingdao',
    changsha: '/guides/changsha',
    hongkong: '/guides/hongkong',
    macau: '/guides/macau',
    bali: '/guides/bali',
    tokyo: '/guides/tokyo',
    hainan: '/guides/sanya',
  };

  function resolveCityHref(text, sourceHref) {
    const cleanText = (text || '').replace(/旅游攻略/g, '').trim();
    if (CITY_ROUTES[cleanText]) return CITY_ROUTES[cleanText];
    if (sourceHref) {
      const m = sourceHref.match(/\/(?:place|travels)\/([a-zA-Z]+)\d*/i);
      if (m) {
        const slug = m[1].toLowerCase();
        if (SLUG_ROUTES[slug]) return SLUG_ROUTES[slug];
      }
      if (/\/place\/1\.html/i.test(sourceHref)) return '/guides/beijing';
      if (/\/place\/2\.html/i.test(sourceHref)) return '/guides/shanghai';
      if (/\/place\/61\.html/i.test(sourceHref)) return '/guides/sanya';
      if (/\/place\/14\.html/i.test(sourceHref)) return '/guides/hangzhou';
      if (/\/place\/104\.html/i.test(sourceHref)) return '/guides/chengdu';
      if (/\/place\/152\.html/i.test(sourceHref)) return '/guides/guangzhou';
      if (/\/place\/7\.html/i.test(sourceHref)) return '/guides/xian';
      if (/\/place\/21\.html/i.test(sourceHref)) return '/guides/xiamen';
    }
    return null;
  }

  // 1. Activate Community / Dynamic Guide Search Bar (#_gsSearchKeyword, #gs_search_btn, #_gsSearchResult)
  const gsInput = document.getElementById('_gsSearchKeyword');
  const gsBtn = document.getElementById('gs_search_btn');
  const gsResult = document.getElementById('_gsSearchResult');
  if (gsInput && gsResult) {
    gsResult.classList.add('gd-live-search-dropdown');
    let searchVer = 0;
    const hideDropdown = () => { gsResult.style.display = 'none'; };

    const queryGuides = async kw => {
      const ver = ++searchVer;
      try {
        const resp = await fetch('/api/guides/search?q=' + encodeURIComponent(kw));
        if (!resp.ok) return [];
        const data = await resp.json();
        if (ver !== searchVer) return [];
        const items = data.results || [];
        if (!items.length) {
          gsResult.innerHTML =
            '<div style="padding:12px;font-size:13px;color:#5c6f85;">未找到「' + escHtml(kw) + '」对应攻略，试试搜索上海、北京、三亚、杭州、成都、西安、厦门，或 <a href="/hotels/results?keyword=' +
            encodeURIComponent(kw) + '" style="color:#0086f6;">直接搜索相关酒店</a>。</div>';
        } else {
          gsResult.innerHTML = items.map(item =>
            '<a class="gd-dd-item" href="' + escHtml(item.url) + '">' +
              '<img src="' + escHtml(item.image) + '" alt="">' +
              '<div class="gd-dd-info">' +
                '<div class="gd-dd-title">' + escHtml(item.title) + '</div>' +
                '<div class="gd-dd-sub">' + escHtml(item.subtitle) + '</div>' +
              '</div>' +
            '</a>'
          ).join('');
        }
        gsResult.style.display = 'block';
        return items;
      } catch (_) {
        return [];
      }
    };

    gsInput.addEventListener('input', () => {
      const kw = gsInput.value.trim();
      if (!kw) { hideDropdown(); return; }
      queryGuides(kw);
    });
    gsInput.addEventListener('focus', () => {
      queryGuides(gsInput.value.trim());
    });

    const submitGuideSearch = async event => {
      if (event) event.preventDefault();
      const kw = gsInput.value.trim();
      if (!kw) {
        queryGuides('');
        return;
      }
      if (CITY_ROUTES[kw]) {
        location.assign(CITY_ROUTES[kw]);
        return;
      }
      const items = await queryGuides(kw);
      if (items.length && items[0].url) {
        location.assign(items[0].url);
      }
    };

    if (gsBtn) {
      gsBtn.removeAttribute('aria-disabled');
      gsBtn.addEventListener('click', submitGuideSearch);
    }
    gsInput.addEventListener('keydown', event => {
      if (event.key === 'Enter') submitGuideSearch(event);
      if (event.key === 'Escape') hideDropdown();
    });
    document.addEventListener('click', event => {
      if (!gsInput.parentElement?.contains(event.target)) hideDropdown();
    });
  }

  // 2. Community Home (/guides/community): activate hot cities, carousel, homepage button, and headlines refresh
  const capture = document.body.dataset.capture || '';
  if (capture === 'community-home' || location.pathname === '/guides/community') {
    // Activate "我的主页" button
    const homeBtn = document.querySelector('.homepage-button');
    if (homeBtn) {
      homeBtn.style.cursor = 'pointer';
      homeBtn.setAttribute('role', 'button');
      homeBtn.tabIndex = 0;
      homeBtn.addEventListener('click', () => location.assign('/my/home'));
    }

    // Rewrite hot city links across city-selector, exhibition cards, and footer SEO
    document.querySelectorAll('a[data-source-href]').forEach(link => {
      const href = resolveCityHref(link.textContent, link.getAttribute('data-source-href'));
      if (href) {
        link.href = href;
        link.removeAttribute('data-local-status');
        link.removeAttribute('aria-disabled');
        link.removeAttribute('target');
      }
    });

    // Insert 8-City quick access ribbon right above .city-module if present
    const cityModule = document.querySelector('.city-module');
    if (cityModule && !document.getElementById('gd-hot-city-bar')) {
      const hotBar = document.createElement('div');
      hotBar.id = 'gd-hot-city-bar';
      hotBar.className = 'gd-hot-bar';
      hotBar.innerHTML =
        '<strong style="color:#0f294d;">热门城市攻略直达：</strong>' +
        [
          ['上海', '/guides/shanghai'],
          ['北京', '/guides/beijing'],
          ['三亚', '/guides/sanya'],
          ['杭州', '/guides/hangzhou'],
          ['成都', '/guides/chengdu'],
          ['广州', '/guides/guangzhou'],
          ['西安', '/guides/xian'],
          ['厦门', '/guides/xiamen'],
        ].map(([name, url]) => '<a href="' + url + '">' + name + '攻略</a>').join('') +
        '<a href="/ai-planner" style="background:#ff7d00;border-color:#ff7d00;color:#fff;">AI一键规划行程</a>';
      cityModule.before(hotBar);
    }

    // Wire exhibition showcase carousel left/right arrows & card clicks
    const boxWrap = document.querySelector('.city-exhibition-bottom-box');
    const leftArrow = document.querySelector('.city-exhibition-bottom-arrow.left');
    const rightArrow = document.querySelector('.city-exhibition-bottom-arrow.right');
    if (boxWrap && leftArrow && rightArrow) {
      const items = [...boxWrap.querySelectorAll('.city-exhibition-bottom-box-item')];
      let currentSlide = 0;
      const updateSlides = () => {
        items.forEach((el, idx) => { el.style.display = idx === currentSlide ? 'flex' : 'none'; });
        leftArrow.classList.toggle('is-closed', currentSlide === 0);
        rightArrow.classList.toggle('is-closed', currentSlide >= items.length - 1);
      };
      if (items.length > 1) {
        updateSlides();
        leftArrow.style.cursor = 'pointer';
        rightArrow.style.cursor = 'pointer';
        leftArrow.addEventListener('click', () => {
          currentSlide = (currentSlide - 1 + items.length) % items.length;
          updateSlides();
        });
        rightArrow.addEventListener('click', () => {
          currentSlide = (currentSlide + 1) % items.length;
          updateSlides();
        });
      }
      // Make every exhibition showcase card clickable to a real city guide
      boxWrap.querySelectorAll('a.city-exhibition-bottom-box-item-kid').forEach(card => {
        if (!card.getAttribute('href')) {
          const title = card.textContent || '';
          const src = card.getAttribute('data-source-href') || '';
          const mapped = resolveCityHref(title, src) ||
            (title.includes('成都') ? '/guides/chengdu'
              : title.includes('广州') ? '/guides/guangzhou'
              : title.includes('巴厘') ? '/guides/bali'
              : title.includes('三亚') ? '/guides/sanya'
              : '/guides/shanghai');
          card.href = mapped;
          card.removeAttribute('data-local-status');
        }
      });
    }

    // Replace broken ".travel-list-fail-container" with live Headlines + Refresh button!
    const travelList = document.getElementById('home-page-travel-list');
    if (travelList) {
      const filterBar = travelList.querySelector('.travel-list-header-filter');
      let currentPage = 1;
      let gridEl = document.getElementById('gd-headlines-grid');
      const failBox = travelList.querySelector('.travel-list-fail-container');
      if (!gridEl) {
        gridEl = document.createElement('div');
        gridEl.id = 'gd-headlines-grid';
        gridEl.className = 'gd-headline-grid';
        if (failBox) {
          failBox.replaceWith(gridEl);
        } else {
          travelList.append(gridEl);
        }
      }

      if (filterBar && !document.getElementById('guides-headlines-refresh')) {
        const refreshBtn = document.createElement('button');
        refreshBtn.type = 'button';
        refreshBtn.id = 'guides-headlines-refresh';
        refreshBtn.className = 'gd-headline-refresh-btn';
        refreshBtn.textContent = '换一批头条';
        filterBar.append(refreshBtn);
        refreshBtn.addEventListener('click', () => loadHeadlines(currentPage + 1));
      }

      async function loadHeadlines(pageNum) {
        try {
          const resp = await fetch('/api/guides/headlines?page=' + encodeURIComponent(pageNum));
          if (!resp.ok) return;
          const data = await resp.json();
          currentPage = data.page || 1;
          const list = data.headlines || [];
          gridEl.innerHTML = list.map(art =>
            '<a class="gd-headline-card" href="' + escHtml(art.url) + '">' +
              '<img src="' + escHtml(art.image) + '" alt="' + escHtml(art.title) + '">' +
              '<div class="gd-headline-body">' +
                '<h4>' + escHtml(art.title) + '</h4>' +
                '<p>' + escHtml(art.summary) + '</p>' +
                '<div class="gd-headline-meta">' +
                  '<span class="gd-headline-tag">' + escHtml(art.tag) + '</span>' +
                  '<span>' + escHtml(art.city) + '</span>' +
                  '<span>' + escHtml(art.author) + '</span>' +
                  '<span>阅读 ' + escHtml(art.views) + '</span>' +
                '</div>' +
              '</div>' +
            '</a>'
          ).join('');
        } catch (_) {}
      }

      loadHeadlines(1);
    }
  }

  // 3. Shanghai Guide (/guides/shanghai & /attractions/shanghai): activate all sight cards & travelogue refresh
  if (capture === 'shanghai-guide' || location.pathname === '/guides/shanghai' || location.pathname === '/attractions/shanghai') {
    const sightRoutes = {
      '迪士尼': '/attractions/shanghai/disneyland',
      '东方明珠': '/attractions/shanghai/oriental-pearl',
      '野生动物园': '/attractions/shanghai/wildlife-park',
      '动物园': '/attractions/shanghai/zoo',
      '豫园': '/vacations/results?destination=%E4%B8%8A%E6%B5%B7',
      '外滩': '/hotels/results?destination=%E4%B8%8A%E6%B5%B7&keyword=%E5%A4%96%E6%BB%A9',
      '上海中心大厦': '/attractions/shanghai/oriental-pearl',
      '海昌海洋公园': '/vacations/results?destination=%E4%B8%8A%E6%B5%B7',
    };

    document.querySelectorAll('.guide-main-item').forEach(card => {
      const title = (card.querySelector('.title')?.textContent || card.textContent || '').trim();
      for (const [kw, href] of Object.entries(sightRoutes)) {
        if (title.includes(kw)) {
          card.href = href;
          card.removeAttribute('aria-disabled');
          card.removeAttribute('data-local-status');
          break;
        }
      }
      if (!card.getAttribute('href')) {
        card.href = '/vacations/results?destination=%E4%B8%8A%E6%B5%B7';
      }
    });

    document.querySelectorAll('.guide-more a').forEach(link => {
      link.href = '/guides/community';
      link.removeAttribute('aria-disabled');
    });

    // Activate Shanghai Guide top search bar (input.taro-input_main + .DestinationHead_search_button__G0JtR)
    const shInput = document.querySelector('input.taro-input_main');
    if (shInput) {
      const shContent = shInput.closest('.taro-input_content') || shInput.parentElement;
      const shPlaceholder = shContent?.querySelector('.taro-input_placeholder') || document.querySelector('.taro-input_placeholder');
      const shBtn = document.querySelector('.DestinationHead_search_button__G0JtR');
      const syncPlaceholder = () => {
        if (shPlaceholder) shPlaceholder.style.display = (shInput.value || '').length > 0 ? 'none' : '';
      };
      const runShSearch = async event => {
        if (event) event.preventDefault();
        const kw = (shInput.value || '').trim();
        if (!kw) return;
        for (const [k, url] of Object.entries(sightRoutes)) {
          if (kw.includes(k)) { location.assign(url); return; }
        }
        if (CITY_ROUTES[kw]) { location.assign(CITY_ROUTES[kw]); return; }
        try {
          const resp = await fetch('/api/guides/search?q=' + encodeURIComponent(kw));
          if (resp.ok) {
            const data = await resp.json();
            if (data.results && data.results.length && data.results[0].url) {
              location.assign(data.results[0].url);
              return;
            }
          }
        } catch (_) {}
        location.assign('/hotels/results?destination=%E4%B8%8A%E6%B5%B7&keyword=' + encodeURIComponent(kw));
      };
      shInput.addEventListener('input', syncPlaceholder);
      shInput.addEventListener('change', syncPlaceholder);
      shInput.addEventListener('keyup', syncPlaceholder);
      shInput.addEventListener('keydown', e => {
        if (e.key === 'Enter') runShSearch(e);
      });
      if (shBtn) {
        shBtn.style.cursor = 'pointer';
        shBtn.setAttribute('role', 'button');
        shBtn.tabIndex = 0;
        shBtn.addEventListener('click', runShSearch);
      }
      const myHomeBtn = document.querySelector('.DestinationHead_my_homepage_button__XwRyQ');
      if (myHomeBtn) {
        myHomeBtn.style.cursor = 'pointer';
        myHomeBtn.addEventListener('click', () => location.assign('/my/home'));
      }
      syncPlaceholder();
    }

    // Wire 热门 / 最新 filter tabs & add refresh button on Shanghai travelogue list
    const shList = document.getElementById('home-page-travel-list');
    if (shList) {
      const filterItems = [...shList.querySelectorAll('.travel-list-header-filter-item')];
      const filterBar = shList.querySelector('.travel-list-header-filter');
      let shPage = 1;

      const renderShArticles = async (sortMode, pageNum) => {
        try {
          const resp = await fetch('/api/guides/headlines?city=%E4%B8%8A%E6%B5%B7&sort=' + encodeURIComponent(sortMode) + '&page=' + encodeURIComponent(pageNum));
          if (!resp.ok) return;
          const data = await resp.json();
          shPage = data.page || 1;
          let extra = document.getElementById('gd-sh-headlines');
          if (!extra) {
            extra = document.createElement('div');
            extra.id = 'gd-sh-headlines';
            extra.className = 'gd-headline-grid';
            shList.querySelector('.travel-list-header')?.after(extra);
          }
          extra.innerHTML = (data.headlines || []).map(art =>
            '<a class="gd-headline-card" href="' + escHtml(art.url) + '">' +
              '<img src="' + escHtml(art.image) + '" alt="' + escHtml(art.title) + '">' +
              '<div class="gd-headline-body">' +
                '<h4>' + escHtml(art.title) + '</h4>' +
                '<p>' + escHtml(art.summary) + '</p>' +
                '<div class="gd-headline-meta">' +
                  '<span class="gd-headline-tag">' + escHtml(art.tag) + '</span>' +
                  '<span>' + escHtml(art.author) + '</span>' +
                  '<span>' + escHtml(art.date) + '</span>' +
                '</div>' +
              '</div>' +
            '</a>'
          ).join('');
        } catch (_) {}
      };

      filterItems.forEach((item, idx) => {
        item.style.cursor = 'pointer';
        item.addEventListener('click', () => {
          filterItems.forEach(el => el.classList.toggle('active', el === item));
          renderShArticles(idx === 1 ? 'latest' : 'hot', 1);
        });
      });

      if (filterBar && !document.getElementById('guides-headlines-refresh')) {
        const refreshBtn = document.createElement('button');
        refreshBtn.type = 'button';
        refreshBtn.id = 'guides-headlines-refresh';
        refreshBtn.className = 'gd-headline-refresh-btn';
        refreshBtn.textContent = '刷新头条';
        filterBar.append(refreshBtn);
        refreshBtn.addEventListener('click', () => renderShArticles('hot', shPage + 1));
      }
    }
  }

  // 4. Eliminate remaining href-less directory <a> tags on community/shanghai guide pages
  if (
    capture === 'community-home' ||
    capture === 'shanghai-guide' ||
    location.pathname === '/guides/community' ||
    location.pathname === '/guides/shanghai' ||
    location.pathname === '/attractions/shanghai'
  ) {
    document.querySelectorAll('a:not([href])').forEach(link => {
      const text = (link.textContent || '').trim();
      const src = link.getAttribute('data-source-href') || '';
      const mapped = resolveCityHref(text, src);
      if (mapped) {
        link.href = mapped;
      } else if (text.includes('迪士尼')) {
        link.href = '/attractions/shanghai/disneyland';
      } else if (text.includes('野生动物园')) {
        link.href = '/attractions/shanghai/wildlife-park';
      } else if (text.includes('东方明珠')) {
        link.href = '/attractions/shanghai/oriental-pearl';
      } else if (text.includes('动物园')) {
        link.href = '/attractions/shanghai/zoo';
      } else if (text && text.length <= 16) {
        link.href = '/vacations/results?destination=' + encodeURIComponent(text.replace(/旅游攻略|景点|攻略/g, '').trim() || '上海');
      } else {
        link.href = '/guides/community';
      }
      link.removeAttribute('data-local-status');
      link.removeAttribute('aria-disabled');
      link.removeAttribute('target');
    });
  }
})();
