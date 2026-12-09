'use strict';

(() => {
  if (document.body.dataset.capture !== 'finance-home') return;

  const parameters = new URLSearchParams(location.search);
  const wrapper = document.querySelector('.swiper-wrapper');
  const slides = wrapper ? [...wrapper.children] : [];
  const bullets = [...document.querySelectorAll('.swiper-pagination-bullet')];
  const initial = Math.max(0, slides.findIndex(slide => slide.classList.contains('swiper-slide-active')) - 1);
  let current = parameters.has('slide') ? Math.max(0, Math.min(2, Number(parameters.get('slide')) || 0)) : initial;

  function viewportWidth() {
    return document.documentElement.clientWidth || window.innerWidth;
  }

  function selectSlide(index, updateHistory = true) {
    if (!wrapper || !slides.length) return;
    current = (index + 3) % 3;
    const width = viewportWidth();
    slides.forEach((slide, position) => {
      slide.style.width = width + 'px';
      slide.classList.toggle('swiper-slide-active', position === current + 1);
      slide.classList.toggle('swiper-slide-prev', position === current);
      slide.classList.toggle('swiper-slide-next', position === current + 2);
    });
    wrapper.style.transform = 'translate3d(' + (-(current + 1) * width) + 'px, 0px, 0px)';
    bullets.forEach((bullet, position) => {
      bullet.classList.toggle('swiper-pagination-bullet-active', position === current);
      bullet.setAttribute('aria-current', String(position === current));
    });
    if (updateHistory) {
      parameters.set('slide', String(current));
      history.replaceState(null, '', location.pathname + '?' + parameters);
    }
  }

  function activate(element, id, callback) {
    if (!element) return;
    if (id) element.id = id;
    element.tabIndex = 0;
    if (!['A', 'BUTTON'].includes(element.tagName)) {
      element.setAttribute('role', 'button');
    }
    element.addEventListener('click', callback);
    element.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        element.click();
      }
    });
  }

  bullets.forEach((bullet, position) => activate(bullet, 'finance-slide-' + position, () => selectSlide(position)));
  activate(document.querySelector('.swiper-button-next'), 'finance-slide-next', () => selectSlide(current + 1));
  activate(document.querySelector('.swiper-button-prev'), 'finance-slide-previous', () => selectSlide(current - 1));

  // Personal Finance Tabs
  const tabs = [...document.querySelectorAll('.personal-finance-tab-item .nav')];
  const panels = [...document.querySelectorAll('.personal-finance-slide')];
  const indicator = document.querySelector('.personal-finance-tab-line');

  function selectTab(index, updateHistory = true) {
    if (!tabs.length || !panels.length) return;
    const safeIdx = Math.max(0, Math.min(tabs.length - 1, index));
    tabs.forEach((tab, position) => {
      tab.classList.toggle('personal-finance-tab-active', position === safeIdx);
      tab.setAttribute('aria-selected', String(position === safeIdx));
      if (panels[position]) {
        panels[position].classList.toggle('personal-finance-slide-active', position === safeIdx);
      }
    });
    if (indicator && tabs[safeIdx]?.parentElement) {
      tabs[safeIdx].parentElement.append(indicator);
    }
    if (updateHistory) {
      parameters.set('tab', String(safeIdx));
      history.replaceState(null, '', location.pathname + '?' + parameters);
    }
  }

  tabs.forEach((tab, index) => activate(tab, 'finance-personal-' + index, () => selectTab(index)));
  selectTab(Math.max(0, Math.min(2, Number(parameters.get('tab')) || 0)), false);

  // Sticky Top Nav Scroll Styling
  const topNav = document.querySelector('#finance-top-nav');
  function syncNavScroll() {
    if (!topNav) return;
    topNav.classList.toggle('is-scrolled', window.scrollY > 40);
  }
  window.addEventListener('scroll', syncNavScroll, { passive: true });
  syncNavScroll();

  // About Us Year Timeline Switcher (2017 - 2023)
  const yearItems = [...document.querySelectorAll('.about-us-year-item')];
  const monthItems = [...document.querySelectorAll('.about-us-month-item')];
  function selectYear(yearText) {
    yearItems.forEach(item => {
      const label = item.querySelector('.about-us-year-text')?.textContent.trim();
      item.classList.toggle('about-us-year-active', label === yearText);
    });
    let firstMatch = null;
    monthItems.forEach(card => {
      const isMatch = card.classList.contains('about-us-month-' + yearText);
      // In original finance CSS, active blue card does NOT have .about-us-month-active
      card.classList.toggle('about-us-month-active', !isMatch);
      if (isMatch && !firstMatch) firstMatch = card;
    });
    if (firstMatch) {
      firstMatch.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
    }
  }
  yearItems.forEach((item, idx) => {
    const yearText = item.querySelector('.about-us-year-text')?.textContent.trim() || '';
    activate(item, 'finance-year-' + (yearText || idx), () => selectYear(yearText));
  });

  // Product Detail Modal
  const PRODUCT_DETAILS = {
    'credit-loan': {
      category: '个人金融 · 信贷服务',
      title: '信用贷（借去花）',
      subtitle: '携程金融联合持牌金融机构提供的个人信用消费借款服务',
      specs: [
        ['最高授信额度', '200,000 元'],
        ['审批与放款', '全流程线上申请，实时授信评估'],
        ['还款方式', '支持按期等额本息或提前结清，灵活借还'],
        ['适用人群', '22-55 周岁具有稳定收入的实名认证会员'],
      ],
      summary: '面向有旅行及日常合规资金周转需求的个人用户，依托携程金融实时风控体系与多家持牌银行合作，息费透明展示、按日计息。',
      primaryAction: { label: '前往我的钱包查看额度', href: '/my/home#wallet' },
    },
    'naquhua': {
      category: '个人金融 · 信用消费',
      title: '拿去花 | 信用购',
      subtitle: '先消费、后还款，全面覆盖机票、酒店、火车票及度假场景',
      specs: [
        ['免息期', '最长享 40 天消费免息'],
        ['支持场景', '机票、酒店、火车票、门票、旅游度假全品类'],
        ['分期方案', '支持 3 / 6 / 12 期灵活分期，活动享免息礼遇'],
        ['还款渠道', '支持程支付、储蓄卡自动扣款及钱包余额还款'],
      ],
      summary: '专为携程旅行场景打造的个人信用消费工具，预订行程一键授信立减，账单明细与订单中心实时联动，旅行规划更从容。',
      primaryAction: { label: '前往我的订单与账单', href: '/orders' },
    },
    'cobrand-card': {
      category: '个人金融 · 银行联名卡',
      title: '携程金融联名信用卡',
      subtitle: '联合多家全国性商业银行发行，享贵宾厅、延误险与积分加倍',
      specs: [
        ['核心权益', '全球机场贵宾厅、航班延误保障、酒店专享折扣'],
        ['积分回馈', '日常消费与携程旅行订单享高倍积分累积'],
        ['合作发卡行', '工商银行、建设银行、平安银行、宁波银行等'],
        ['管理入口', '可绑定至携程个人中心“我的钱包”统一管理'],
      ],
      summary: '整合多维平台旅行权益与银行金融服务，覆盖商旅高频出行与品质生活消费场景，持卡人可享携程贵宾礼遇升级通道。',
      primaryAction: { label: '查看我的钱包与卡包', href: '/my/home#wallet' },
    },
    'micro-loan': {
      category: '小微金融 · 普惠经营',
      title: '生意人贷 · 小微经营融资',
      subtitle: '为小微企业主与个体工商户量身定制的纯信用经营周转资金',
      specs: [
        ['目标客群', '酒旅上下游门店、餐饮零售及小微企业主'],
        ['担保方式', '无需抵押物，线上核验经营流水即可申请'],
        ['用款方式', '随借随还，按实际用款天数计费'],
        ['服务保障', '专属企业金融客服与风控合规护航'],
      ],
      summary: '依托大数据经营信用评估模型，精准匹配小微商家淡旺季备货、门店升级与日常周转需求，助力实体小微企业稳健成长。',
      primaryAction: { label: '咨询金融客服顾问', href: '/customer-service' },
    },
    'yiqizhuang': {
      category: '产业金融 · 酒店赋能',
      title: '驿启装 · 酒店装修改造专项贷',
      subtitle: '聚焦酒店新建、翻新改造与智能化升级的大额中长期融资方案',
      specs: [
        ['服务对象', '连锁及中高端精品酒店投资人与加盟商'],
        ['资金用途', '客房翻新、大堂升级、智慧客控与低碳改造'],
        ['审批特色', '结合携程酒店经营数据综合授信，审批更高效'],
        ['还款周期', '匹配酒店经营现金流，支持分期灵活还本'],
      ],
      summary: '携程金融首款深耕住宿产业链的专项金融产品，联动携程酒店生态助力合作伙伴提升房型品质与 RevPAR 收益表现。',
      primaryAction: { label: '前往酒店合作渠道', href: '/hotels' },
    },
    'hotel-ops': {
      category: '产业金融 · 经营周转',
      title: '酒店经营贷',
      subtitle: '面向合作酒店商户的日常运营、旺季备货与人员薪酬周转资金',
      specs: [
        ['申请流程', '全线上提交营业执照与门店信息，快速初审'],
        ['额度循环', '授信有效期内额度循环使用，随借随还'],
        ['专属支持', '配备产业金融客户经理全程一对一陪伴'],
        ['合作场景', '支持门店扩张、淡季维稳及旺季采购周转'],
      ],
      summary: '针对酒店业季节性资金波动痛点，基于合作酒店历史履约与口碑评分提供高效信贷支持，助力酒旅商户稳健经营。',
      primaryAction: { label: '了解企业商旅合作', href: '/corporate' },
    },
    'chengxinlian': {
      category: '产业金融 · 供应链金融',
      title: '程信链 · 供应链应收账款融资',
      subtitle: '面向携程生态旅行社、票代与景区供应商的线上化应收款盘活工具',
      specs: [
        ['业务模式', '依托平台真实结算应收账款在线确权与融资'],
        ['操作体验', '纯线上签约与放款，最快当日到账'],
        ['结算协同', '与平台账期自动联动清分，资金周转更高效'],
        ['风控保障', '基于真实交易链路与实时风控引擎多重核验'],
      ],
      summary: '帮助旅游产业链上下游供应商加速资金回笼、缓解账期压力，让优质供应商聚焦产品打磨与服务升级。',
      primaryAction: { label: '联系供应链金融客服', href: '/customer-service' },
    },
    'overseas-card': {
      category: '海外金融 · TripLink',
      title: 'TripLink 国际发卡与全球收单',
      subtitle: '持牌国际卡组织 Principal Member 资质，赋能跨境酒旅支付结算',
      specs: [
        ['国际资质', '万事达、Visa、银联国际亚太区主成员发卡资质'],
        ['核心产品', '虚拟商业卡（VCC）、多币种收单与全球清结算'],
        ['覆盖范围', '支持全球主要货币实时清算与汇兑优化'],
        ['环保实践', '海洋回收塑料实体信用卡践行绿色金融理念'],
      ],
      summary: '面向全球旅行企业与出海商户提供安全合规的虚拟卡发卡、跨境收单与低成本汇兑方案，显著提升跨国支付成功率。',
      primaryAction: { label: '了解出海企业商旅', href: '/corporate' },
    },
    'overseas-fx': {
      category: '海外金融 · 跨境结算',
      title: '跨境汇款与多币种资金管理',
      subtitle: '依托新加坡大型支付机构牌照，提供高效透明的跨境资金清算',
      specs: [
        ['监管牌照', '持有新加坡金融管理局（MAS）大型支付机构牌照'],
        ['支持币种', '覆盖美元、欧元、港币、新元、日元等主流币种'],
        ['风控合规', '全链路反洗钱与智能交易监测，保障资金安全'],
        ['适用对象', '跨国酒店集团、航司伙伴与出境游供应商'],
      ],
      summary: '打通海内外旅行生态资金清结算壁垒，提供极具竞争力的汇率报价与可视化资金对账能力。',
      primaryAction: { label: '查看携程礼品卡与钱包', href: '/gifts' },
    },
    'overseas-ins': {
      category: '海外金融 · 保险科技',
      title: '全球旅行保障与保险科技',
      subtitle: '覆盖 13 个海外站点 20 个客源国的航空延误、医疗与取消保障',
      specs: [
        ['保障品类', '行程取消险、航空延误险、境外医疗与行李保障'],
        ['理赔体验', '航班延误数据直连触发智能核赔，极速到账'],
        ['多语种服务', '提供 7×24 小时全球多语种理赔咨询与救援指引'],
        ['生态融合', '预订机票、酒店与度假产品时可一键同步加购'],
      ],
      summary: '结合携程全球出行大数据与智能精算定价，为海内外旅客量身定制高性价比、理赔透明便捷的旅途保障产品。',
      primaryAction: { label: '前往客服与保障中心', href: '/customer-service' },
    },
  };

  const modal = document.querySelector('#finance-product-modal');
  const mCat = document.querySelector('#fin-modal-cat');
  const mTitle = document.querySelector('#fin-modal-title');
  const mSub = document.querySelector('#fin-modal-sub');
  const mSpecs = document.querySelector('#fin-modal-specs');
  const mSummary = document.querySelector('#fin-modal-summary');
  const mPrimary = document.querySelector('#fin-modal-primary');

  function openProductModal(key) {
    const info = PRODUCT_DETAILS[key];
    if (!modal || !info) return;
    if (mCat) mCat.textContent = info.category;
    if (mTitle) mTitle.textContent = info.title;
    if (mSub) mSub.textContent = info.subtitle;
    if (mSummary) mSummary.textContent = info.summary;
    if (mSpecs) {
      mSpecs.innerHTML = info.specs
        .map(([k, v]) => '<div class="fin-spec-row"><span>' + k + '</span><strong>' + v + '</strong></div>')
        .join('');
    }
    if (mPrimary && info.primaryAction) {
      mPrimary.textContent = info.primaryAction.label;
      mPrimary.href = info.primaryAction.href;
    }
    modal.showModal();
  }

  document.querySelectorAll('[data-finance-product]').forEach(el => {
    const key = el.dataset.financeProduct;
    activate(el, el.id || '', event => {
      if (event.target.closest('a')) return;
      openProductModal(key);
    });
  });

  document.querySelectorAll('[data-fin-modal-close]').forEach(btn => {
    btn.addEventListener('click', () => modal?.close());
  });
  if (modal) {
    modal.addEventListener('click', event => {
      if (event.target === modal) modal.close();
    });
  }

  function resize() {
    document.documentElement.style.fontSize = (viewportWidth() / 3.75) + 'px';
    selectSlide(current, false);
  }
  window.addEventListener('resize', resize);
  resize();
})();
