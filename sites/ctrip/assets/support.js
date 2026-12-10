'use strict';
(() => {
  const escHtml = str => String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  // 1. Bulletin & New User links
  const bulletin = document.querySelector('.bulletin');
  if (bulletin) {
    const more = bulletin.querySelector('.more');
    const latest = bulletin.querySelector(':scope > a:not(.more)');
    [[more, 'help-notices-more', '/notice'], [latest, 'help-notice-latest', '/notice/1']].forEach(([link, id, href]) => {
      if (!link) return;
      link.id = id;
      link.href = href;
      link.removeAttribute('aria-disabled');
    });
    if (latest) latest.textContent = '携程帮助中心全新改版上线啦~';
  }
  document.querySelectorAll('.search_tab_head a').forEach(link => {
    if (link.textContent.trim() !== '新手上路') return;
    link.id = 'help-new-user';
    link.href = '/help/tutorial?leId=7';
    link.removeAttribute('aria-disabled');
  });

  // 2. Search input & visible submit button (submits to /help/search?key=...)
  const field = document.getElementById('m_keyword');
  const submit = document.getElementById('kefu.Service_searchBtn') || document.querySelector('.m_search .submit');
  const categorySelect = document.getElementById('ddlDirectory');

  const runSearch = () => {
    if (!field) return;
    const keyword = field.value.trim();
    const params = new URLSearchParams();
    params.set('key', keyword);
    if (categorySelect && categorySelect.value && categorySelect.value !== '0') {
      params.set('category', categorySelect.value);
    }
    location.assign('/help/search?' + params.toString());
  };

  if (submit) {
    if (submit.classList.contains('submit')) {
      submit.value = '搜索帮助';
      submit.style.cssText = 'float:none!important;flex-shrink:0!important;background:#0086f6!important;color:#fff!important;font-size:14px!important;line-height:32px!important;height:100%!important;text-indent:0!important;border:0!important;padding:0 16px!important;width:100px!important;font-weight:600!important;cursor:pointer!important;';
    }
    if (submit.classList.contains('s-btn') && !submit.value) {
      submit.value = '搜索';
    }
    submit.setAttribute('aria-label', '搜索帮助');
    submit.addEventListener('click', event => {
      event.preventDefault();
      runSearch();
    });
  }
  if (field) {
    field.addEventListener('keydown', event => {
      if (event.key === 'Enter') {
        event.preventDefault();
        runSearch();
      }
    });
  }
  if (categorySelect) {
    categorySelect.addEventListener('change', () => {
      runSearch();
    });
  }

  // Hot search keywords
  document.querySelectorAll('.hot_search a, .hot-search a, .hot_keywords a, .hot_search_word a').forEach(link => {
    const word = link.textContent.trim();
    if (!word) return;
    link.href = '/help/search?key=' + encodeURIComponent(word);
    link.removeAttribute('aria-disabled');
  });

  // 3. Help Center Home: 6 Hot Question Tabs (#userUlTab) loading real FAQs
  const hotListUl = document.querySelector('#tabWrap .question_tab_con ul');
  async function renderHotTab(tabId) {
    if (!hotListUl) return;
    try {
      const resp = await fetch('/api/help/faqs?tab=' + encodeURIComponent(tabId) + '&limit=8');
      if (!resp.ok) return;
      const data = await resp.json();
      const faqs = data.faqs || [];
      if (!faqs.length) return;
      hotListUl.innerHTML = faqs.map(faq =>
        '<li><a href="' + escHtml(faq.url) + '" title="' + escHtml(faq.title) + '">' + escHtml(faq.title) + '</a></li>'
      ).join('');
    } catch (_) {}
  }

  document.querySelectorAll('#userUlTab li').forEach(tab => {
    const link = tab.querySelector('a');
    if (!link) return;
    link.href = '/help?tab=' + encodeURIComponent(tab.id);
    link.addEventListener('click', event => {
      event.preventDefault();
      document.querySelectorAll('#userUlTab li').forEach(item => item.classList.toggle('current', item === tab));
      try { history.replaceState(null, '', '/help?tab=' + encodeURIComponent(tab.id)); } catch (_) {}
      renderHotTab(tab.id);
    });
  });

  // 4. Help Center Home: Question Panel, Left Tree & Fast Guidance (NO replaceChildren() emptying!)
  const questionPanel = document.querySelectorAll('.col_main')[1];
  if (questionPanel) {
    questionPanel.id = 'help-question-panel';
    const home = questionPanel.querySelector('.crumb > a');
    if (home) home.id = 'help-question-home';
  }

  async function loadTopicQuestions(category, topic, menuId) {
    const panels = document.querySelectorAll('.col_main');
    if (panels.length < 2) return;
    panels.forEach((panel, index) => {
      panel.style.display = index === 1 ? '' : 'none';
    });
    const panel = panels[1];
    const crumb = panel.querySelector('.crumb');
    if (crumb) {
      crumb.innerHTML =
        '<a href="/help" id="help-question-home">帮助中心</a>' +
        ' &gt; <a href="/help?menuId=' + encodeURIComponent(menuId || '1') + '">' + escHtml(category || '全部问题') + '</a>' +
        ' &gt; <span>' + escHtml(topic || '常见问题') + '</span>';
    }
    const heading = panel.querySelector('h3.title');
    if (heading) {
      heading.textContent = (category ? category + ' · ' : '') + (topic || '常见问题');
    }
    const listEl = panel.querySelector('.question_list');
    if (!listEl) return;
    listEl.innerHTML = '<li><div class="help-q-main">正在加载帮助问题…</div></li>';
    try {
      const qs = new URLSearchParams();
      if (menuId) qs.set('menu_id', menuId);
      else if (category) qs.set('category', category);
      if (topic) qs.set('topic', topic);
      qs.set('limit', '12');
      const resp = await fetch('/api/help/faqs?' + qs.toString());
      if (!resp.ok) return;
      const data = await resp.json();
      const faqs = data.faqs || [];
      if (!faqs.length) {
        listEl.innerHTML =
          '<li><div class="help-q-main">暂未找到该主题下的问题，您可以尝试 <a href="/help/search?key=' +
          encodeURIComponent(topic || category || '') + '">全站帮助搜索</a> 或拨打 95010 / 400-830-6666。</div></li>';
        return;
      }
      listEl.innerHTML = faqs.map(faq =>
        '<li>' +
          '<div class="help-q-main">' +
            '<a class="help-q-title" href="' + escHtml(faq.url) + '">' + escHtml(faq.title) + '</a>' +
            '<p class="help-q-summary">' + escHtml(faq.summary) + '</p>' +
          '</div>' +
          '<span class="help-q-tag">' + escHtml(faq.sub_topic || faq.category) + '</span>' +
        '</li>'
      ).join('');
    } catch (_) {}
  }

  // Bind all left-nav secondary topic links
  const topicIndex = new Map();
  document.querySelectorAll('#main_nav .second_list a').forEach(link => {
    const topic = link.textContent.trim();
    const section = link.closest('section');
    const category = section?.querySelector(':scope > a')?.textContent.trim() || '';
    const ulId = section?.querySelector(':scope > .second_list')?.id || '';
    const menuId = ulId.replace(/^ul_/, '');
    link.removeAttribute('aria-disabled');
    link.href = '#topic-' + encodeURIComponent(menuId + '-' + topic);
    topicIndex.set(category + '|' + topic, link);

    if (category === '国内机票' && topic === '预订步骤') link.id = 'help-topic-flight-booking';
    if (category === '国内机票' && topic === '预订须知') link.id = 'help-topic-flight-notice';
    if (category === '国内机票' && topic === '配送方式') link.id = 'help-topic-flight-delivery';
    if (category === '国内机票' && topic === '乘机注意事项') link.id = 'help-topic-flight-precautions';
    if (category === '旅游度假' && topic === '预订步骤') link.id = 'help-topic-vacation-booking';
    if (category === '门票' && topic === '预订') link.id = 'help-topic-tickets-booking';
    if (category === '团购特卖' && topic === '团购介绍') link.id = 'help-topic-group-introduction';
    if (category === '支付帮助' && topic === '信用卡相关问题') link.id = 'help-topic-payment-help-credit-card';
    if (category === '火车票' && topic === '预订流程') link.id = 'help-topic-train-booking';
    if (category === '国内酒店' && topic === '查找酒店') link.id = 'help-topic-hotel-search';
    if (category === '国内酒店' && topic === '酒店介绍') link.id = 'help-topic-hotel-introduction';
    if (category === '国内酒店' && topic === '闪住') link.id = 'help-topic-hotel-flash';
    if (category === '国内酒店' && topic === '订单填写') link.id = 'help-topic-hotel-order';
    if (category === '会员服务' && topic === '密码查询') link.id = 'help-topic-password';
    if (category === '会员服务' && topic === '会员注册') link.id = 'help-topic-member-registration';

    link.addEventListener('click', event => {
      event.preventDefault();
      document.querySelectorAll('#main_nav section').forEach(item => {
        const heading = item.querySelector(':scope > a');
        const children = item.querySelector(':scope > .second_list');
        const selected = item === section;
        if (children) children.style.display = selected ? '' : 'none';
        heading?.classList.toggle('off', selected);
        heading?.classList.toggle('over', selected);
        heading?.setAttribute('aria-expanded', String(selected));
        item.querySelectorAll('.second_list a').forEach(child => child.classList.toggle('hover', child === link));
      });
      loadTopicQuestions(category, topic, menuId);
    });
  });

  // Bind all fast_guidance links cleanly (zero aria-disabled dead links!)
  const fgIdMap = {
    '国内酒店|查找酒店': 'help-guide-find-hotel',
    '国内酒店|酒店介绍': 'help-guide-hotel-introduction',
    '国内酒店|订单填写': 'help-guide-hotel-order',
    '会员服务|密码查询': 'help-guide-password',
    '会员服务|会员注册': 'help-guide-member-registration',
    '国内机票|预订步骤': 'help-guide-flight-booking',
    '国内机票|预订须知': 'help-guide-flight-notice',
    '国内机票|配送方式': 'help-guide-flight-delivery',
    '国内机票|乘机注意事项': 'help-guide-flight-precautions',
  };
  const categoryMenuIdMap = {
    '会员服务': '1',
    '外币兑换': '1',
    '国内酒店': '4',
    '海外酒店': '4',
    '国内机票': '2',
    '国际及港澳台机票': '2',
    '旅游度假': '6',
    '机+酒': '6',
    '火车票': '8',
    '门票': '166',
  };
  document.querySelectorAll('.fast_guidance a').forEach(link => {
    const category = link.closest('.fast_guidance_list')?.querySelector('h4')?.textContent.trim() || '';
    const topic = link.textContent.trim();
    const key = category + '|' + topic;
    if (fgIdMap[key]) link.id = fgIdMap[key];
    link.removeAttribute('aria-disabled');
    link.href = '#guide-' + encodeURIComponent(topic);
    link.addEventListener('click', event => {
      event.preventDefault();
      const targetTopicLink = topicIndex.get(key);
      if (targetTopicLink) {
        targetTopicLink.click();
      } else {
        loadTopicQuestions(category, topic, categoryMenuIdMap[category] || '');
      }
    });
  });

  // Bind left-nav top section expand/collapse
  document.querySelectorAll('#main_nav section > a').forEach(link => {
    const section = link.parentElement;
    const children = section.querySelector('.second_list');
    link.href = '#';
    if (!children) return;
    link.setAttribute('aria-expanded', String(children.style.display !== 'none'));
    link.addEventListener('click', event => {
      event.preventDefault();
      const opened = children.style.display === 'none';
      document.querySelectorAll('#main_nav section').forEach(item => {
        const heading = item.querySelector(':scope > a');
        const childList = item.querySelector(':scope > .second_list');
        const selected = item === section && opened;
        if (childList) childList.style.display = selected ? '' : 'none';
        heading?.classList.toggle('off', selected);
        heading?.classList.toggle('over', selected);
        heading?.setAttribute('aria-expanded', String(selected));
      });
    });
  });

  // Activate right sidebar self-service links on /help
  const selfServiceRoutes = {
    '忘记密码': '/help/search?key=%E5%BF%98%E8%AE%B0%E5%AF%86%E7%A0%81',
    '会员升级': '/my/home',
    '手机绑定': '/my/profile',
    '积分查询': '/my/home#points',
    '修改邮箱': '/my/profile',
    '修改手机': '/my/profile',
  };
  document.querySelectorAll('.self_service a').forEach(link => {
    const label = link.textContent.trim();
    if (selfServiceRoutes[label]) {
      link.href = selfServiceRoutes[label];
      link.removeAttribute('aria-disabled');
    }
  });
  document.querySelectorAll('.col_sub .more').forEach(link => {
    link.href = '/my/home';
    link.removeAttribute('aria-disabled');
  });

  // Activate bottom SEO quick links on /help & /help/search
  document.querySelectorAll('.seo-link .link-list a').forEach(link => {
    const txt = link.textContent.trim();
    if (txt.endsWith('酒店')) {
      const city = txt.replace('更多国内酒店', '').replace('酒店', '').trim();
      link.href = city ? '/hotels/results?destination=' + encodeURIComponent(city) : '/hotels';
      link.removeAttribute('aria-disabled');
    } else if (txt.endsWith('机票')) {
      const city = txt.replace('机票', '').trim();
      link.href = '/flights/results?origin=%E4%B8%8A%E6%B5%B7&destination=' + encodeURIComponent(city) + '&date=2026-11-04&trip=oneway';
      link.removeAttribute('aria-disabled');
    } else if (txt.includes('到')) {
      const [o, d] = txt.split('到');
      if (o && d) {
        link.href = '/flights/results?origin=' + encodeURIComponent(o.trim()) + '&destination=' + encodeURIComponent(d.trim()) + '&date=2026-11-04&trip=oneway';
        link.removeAttribute('aria-disabled');
      }
    }
  });

  // Auto-open menuId or tab query param on /help
  const urlParams = new URLSearchParams(location.search);
  const menuParam = urlParams.get('menuId');
  const menuDefaultTopic = {
    '1': 'help-topic-member-registration',
    '2': 'help-topic-flight-booking',
    '4': 'help-topic-hotel-flash',
    '6': 'help-topic-vacation-booking',
    '8': 'help-topic-train-booking',
    '166': 'help-topic-tickets-booking',
    '127': 'help-topic-group-introduction',
    '148': 'help-topic-payment-help-credit-card',
  };
  if (menuParam && menuDefaultTopic[menuParam]) {
    document.getElementById(menuDefaultTopic[menuParam])?.click();
  } else if (urlParams.get('tab') && document.getElementById(urlParams.get('tab'))) {
    document.getElementById(urlParams.get('tab')).querySelector('a')?.click();
  }

  // 5. Customer Service Center (/customer-service): 13 Online Channels + 8-Category FAQ Tabs
  const channelPanel = document.getElementById('cs-channel-panel');
  const channelLinks = [...document.querySelectorAll('.business-list a[data-channel-key]')];
  if (channelPanel && channelLinks.length) {
    const titleEl = document.getElementById('cs-ch-title');
    const descEl = document.getElementById('cs-ch-desc');
    const hotlineEl = document.getElementById('cs-ch-hotline');
    const faqListEl = document.getElementById('cs-ch-faq-list');
    const orderLinkEl = document.getElementById('cs-ch-order-link');
    const bookLinkEl = document.getElementById('cs-ch-book-link');
    const moreLinkEl = document.getElementById('cs-ch-more-link');
    const hiddenChannelInput = document.getElementById('cs-consult-channel');
    const consultFeedback = document.getElementById('cs-consult-feedback');

    const openChannel = async link => {
      channelLinks.forEach(a => a.classList.toggle('cs-channel-active', a === link));
      const name = link.dataset.channelName || link.textContent.trim();
      const desc = link.dataset.channelDesc || '';
      const hotline = link.dataset.channelHotline || '95010 / 400-830-6666';
      const menuId = link.dataset.menuId || '1';
      if (titleEl) titleEl.textContent = name + ' · 在线咨询与快捷帮助';
      if (descEl) descEl.textContent = desc;
      if (hotlineEl) hotlineEl.textContent = '专属热线：' + hotline;
      if (orderLinkEl) {
        orderLinkEl.href = link.dataset.orderUrl || '/orders';
        orderLinkEl.textContent = link.dataset.orderLabel || '查看相关订单';
      }
      if (bookLinkEl) {
        bookLinkEl.href = link.dataset.bookUrl || '/';
        bookLinkEl.textContent = link.dataset.bookLabel || '前往频道';
      }
      if (moreLinkEl) {
        moreLinkEl.href = '/help?menuId=' + encodeURIComponent(menuId);
      }
      if (hiddenChannelInput) hiddenChannelInput.value = name;
      if (consultFeedback) consultFeedback.textContent = '';
      channelPanel.classList.add('is-open');

      if (faqListEl) {
        faqListEl.innerHTML = '<li>正在加载常见问题…</li>';
        try {
          const resp = await fetch('/api/help/faqs?menu_id=' + encodeURIComponent(menuId) + '&limit=5');
          if (resp.ok) {
            const data = await resp.json();
            const faqs = data.faqs || [];
            faqListEl.innerHTML = faqs.map(f =>
              '<li><a href="' + escHtml(f.url) + '">' + escHtml(f.title) + '</a></li>'
            ).join('');
          }
        } catch (_) {}
      }
    };

    channelLinks.forEach(link => {
      link.addEventListener('click', event => {
        event.preventDefault();
        openChannel(link);
      });
    });

    document.getElementById('cs-panel-close')?.addEventListener('click', () => {
      channelPanel.classList.remove('is-open');
      channelLinks.forEach(a => a.classList.remove('cs-channel-active'));
    });

    const consultForm = document.getElementById('cs-consult-form');
    if (consultForm) {
      consultForm.addEventListener('submit', async event => {
        event.preventDefault();
        const channel = hiddenChannelInput?.value || '综合客服';
        const order_no = document.getElementById('cs-consult-order')?.value.trim() || '';
        const contact = document.getElementById('cs-consult-contact')?.value.trim() || '';
        const content = document.getElementById('cs-consult-content')?.value.trim() || '';
        if (!content) {
          if (consultFeedback) {
            consultFeedback.style.color = '#d02c2a';
            consultFeedback.textContent = '请先简述您遇到的问题，方便客服专席为您快速处理。';
          }
          return;
        }
        try {
          const resp = await fetch('/api/customer-service/consult', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ channel, order_no, contact, content }),
          });
          const data = await resp.json();
          if (resp.ok && data.ticket) {
            if (consultFeedback) {
              consultFeedback.style.color = '#0a7a4b';
              consultFeedback.textContent = '咨询工单 ' + data.ticket.id + ' 已提交（' + data.ticket.channel + '），专席客服将尽快与您联系！';
            }
            const ta = document.getElementById('cs-consult-content');
            if (ta) ta.value = '';
            const ticketsBox = document.getElementById('cs-recent-tickets');
            if (ticketsBox) {
              ticketsBox.style.display = 'block';
              const row = document.createElement('div');
              row.textContent = '[' + data.ticket.id + '] ' + data.ticket.channel + '：' + data.ticket.content + '（' + data.ticket.status + '）';
              ticketsBox.append(row);
            }
          }
        } catch (_) {}
      });
    }
  }

  // 8-Category FAQ inline tab switching on /customer-service
  const csCatLinks = [...document.querySelectorAll('.question_type .type-list a[data-menu-id]')];
  const csCatPreview = document.getElementById('cs-cat-preview');
  const csCatTitle = document.getElementById('cs-cat-preview-title');
  const csCatMore = document.getElementById('cs-cat-preview-more');
  const csCatList = document.getElementById('cs-cat-preview-list');
  if (csCatLinks.length && csCatPreview && csCatList) {
    const selectCsCategory = async link => {
      csCatLinks.forEach(a => a.classList.toggle('cs-cat-active', a === link));
      const menuId = link.dataset.menuId;
      const label = link.dataset.catLabel || link.textContent.trim();
      if (csCatTitle) csCatTitle.textContent = label + ' · 精选常见问题';
      if (csCatMore) csCatMore.href = '/help?menuId=' + encodeURIComponent(menuId);
      try {
        const resp = await fetch('/api/help/faqs?menu_id=' + encodeURIComponent(menuId) + '&limit=6');
        if (!resp.ok) return;
        const data = await resp.json();
        csCatList.innerHTML = (data.faqs || []).map(f =>
          '<li><a href="' + escHtml(f.url) + '">' + escHtml(f.title) + '</a></li>'
        ).join('');
      } catch (_) {}
    };
    csCatLinks.forEach(link => {
      link.addEventListener('click', event => {
        event.preventDefault();
        selectCsCategory(link);
      });
    });
  }

  // 6. FAQ Detail page (/help/question/<id>) Helpful / Unhelpful feedback
  document.querySelectorAll('.help-fb-btn[data-faq-id]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const faqId = Number(btn.dataset.faqId);
      const helpful = btn.dataset.helpful === 'true';
      const statusEl = document.getElementById('help-fb-status');
      try {
        const resp = await fetch('/api/help/feedback', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ faq_id: faqId, helpful }),
        });
        const data = await resp.json();
        const yesCount = document.getElementById('help-fb-yes-count');
        const noCount = document.getElementById('help-fb-no-count');
        if (yesCount && typeof data.helpful_yes === 'number') yesCount.textContent = String(data.helpful_yes);
        if (noCount && typeof data.helpful_no === 'number') noCount.textContent = String(data.helpful_no);
        document.querySelectorAll('.help-fb-btn[data-faq-id]').forEach(b => b.classList.remove('is-voted'));
        btn.classList.add('is-voted');
        if (statusEl) {
          statusEl.textContent = data.status === 'already_voted'
            ? '您已评价过该帮助内容，感谢您的反馈！'
            : (helpful ? '感谢您的肯定！很高兴为您解决了问题。' : '感谢反馈！如需进一步协助，请前往客服中心或致电 95010 / 400-830-6666。');
        }
      } catch (_) {}
    });
  });

  // 7. Beginner Tutorial step tabs (/help/tutorial)
  const stepTabs = [...document.querySelectorAll('.tutorial-step-tab')];
  const stepCards = [...document.querySelectorAll('.tutorial-step-card')];
  if (stepTabs.length && stepCards.length) {
    stepTabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => {
        stepTabs.forEach((t, i) => t.classList.toggle('active', i === idx));
        stepCards.forEach((c, i) => c.classList.toggle('is-highlight', i === idx));
        stepCards[idx]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    });
  }
})();
