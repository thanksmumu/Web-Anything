'use strict';

(() => {
  const qs = (sel, root = document) => root.querySelector(sel);
  const qsa = (sel, root = document) => [...root.querySelectorAll(sel)];

  // 1. Promo Banner Dismiss (/corporate)
  const promoClose = qs('#biz-promo-close');
  const promoBar = qs('#biz-promo-bar');
  if (promoClose && promoBar) {
    promoClose.addEventListener('click', () => {
      promoBar.hidden = true;
    });
  }

  // 2. Pain Points 5-Tab Interactive Switcher (/corporate)
  const painTabs = qsa('[data-pain-tab]');
  const painPanels = qsa('[data-pain-panel]');
  const painSelect = qs('#consult-pain-point');

  function activatePain(index) {
    if (!painTabs.length) return;
    const clamped = (index + painTabs.length) % painTabs.length;
    painTabs.forEach((tab, i) => {
      const active = i === clamped;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
    });
    painPanels.forEach((panel, i) => {
      panel.hidden = i !== clamped;
    });
    const selectedLabel = painTabs[clamped]?.dataset.painLabel;
    if (painSelect && selectedLabel) {
      const match = [...painSelect.options].find(opt => opt.value === selectedLabel);
      if (match) painSelect.value = selectedLabel;
    }
  }

  painTabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activatePain(index));
    tab.addEventListener('keydown', event => {
      if (event.key === 'ArrowDown' || event.key === 'ArrowRight') {
        event.preventDefault();
        activatePain(index + 1);
        painTabs[(index + 1) % painTabs.length]?.focus();
      } else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') {
        event.preventDefault();
        activatePain(index - 1);
        painTabs[(index - 1 + painTabs.length) % painTabs.length]?.focus();
      }
    });
  });

  // 3. Smooth scroll shortcuts for whitepaper CTA & right floating bar
  const focusConsult = () => {
    const target = qs('#consult-form');
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      const firstInput = qs('#consult-company');
      if (firstInput) setTimeout(() => firstInput.focus({ preventScroll: true }), 350);
    }
  };

  qsa('[data-scroll-consult]').forEach(btn => {
    btn.addEventListener('click', event => {
      event.preventDefault();
      focusConsult();
    });
  });

  const backTopBtn = qs('#biz-back-top');
  if (backTopBtn) {
    backTopBtn.addEventListener('click', () => {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }

  // 4. Corporate Inquiry Form -> POST /api/corporate/inquire (server-persisted)
  const form = qs('#corporate-inquire-form');
  const feedback = qs('#consult-feedback');
  const recentList = qs('#recent-inquiry-list');
  const recentCount = qs('#recent-inquiry-count');
  const submitBtn = qs('#consult-submit-btn');

  function showFeedback(kind, message) {
    if (!feedback) return;
    feedback.hidden = false;
    feedback.className = 'consult-feedback ' + (kind === 'success' ? 'is-success' : 'is-error');
    feedback.textContent = message;
  }

  function escapeHtml(text) {
    return String(text || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function prependInquiryCard(item) {
    if (!recentList || !item) return;
    const card = document.createElement('article');
    card.className = 'recent-inquiry-item';
    card.innerHTML =
      '<div class="recent-inquiry-top">' +
        '<span class="recent-inquiry-ref">' + escapeHtml(item.ref_no) + '</span>' +
        '<span class="recent-inquiry-time">' + escapeHtml(item.created_at) + '</span>' +
      '</div>' +
      '<div class="recent-inquiry-company">' + escapeHtml(item.company_name) + '</div>' +
      '<div class="recent-inquiry-meta">' +
        '<span>联系人：' + escapeHtml(item.contact_name) + '（' + escapeHtml(item.masked_phone) + '）</span>' +
        '<span>规模：' + escapeHtml(item.scale) + '</span>' +
        '<span>诉求：' + escapeHtml(item.pain_point) + '</span>' +
      '</div>';
    recentList.prepend(card);
    if (recentCount) {
      const total = recentList.querySelectorAll('.recent-inquiry-item').length;
      recentCount.textContent = '共 ' + total + ' 条预约';
    }
  }

  if (form) {
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const company_name = (qs('#consult-company')?.value || '').trim();
      const contact_name = (qs('#consult-contact')?.value || '').trim();
      const phone = (qs('#consult-phone')?.value || '').trim();
      const scale = (qs('#consult-scale')?.value || '').trim();
      const pain_point = (qs('#consult-pain-point')?.value || '').trim();

      if (company_name.length < 2) {
        showFeedback('error', '请输入完整的企业名称（至少2个字）');
        qs('#consult-company')?.focus();
        return;
      }
      if (!contact_name) {
        showFeedback('error', '请输入联系人姓名');
        qs('#consult-contact')?.focus();
        return;
      }
      if (!/^(1\d{10}|0\d{2,3}-?\d{7,8}|400-?\d{3}-?\d{4})$/.test(phone)) {
        showFeedback('error', '请输入有效的11位手机号或座机号');
        qs('#consult-phone')?.focus();
        return;
      }

      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = '提交中...';
      }

      try {
        const res = await fetch('/api/corporate/inquire', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Accept: 'application/json',
          },
          body: JSON.stringify({ company_name, contact_name, phone, scale, pain_point }),
        });
        const data = await res.json();
        if (!res.ok || data.status !== 'ok') {
          showFeedback('error', data.message || '提交失败，请检查表单信息后重试');
        } else {
          showFeedback('success', data.message || ('已提交企业商旅顾问，预约单号 ' + data.ref_no));
          prependInquiryCard(data.inquiry);
          form.reset();
        }
      } catch (_err) {
        showFeedback('error', '网络请求异常，请稍后重试');
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = '立即免费预约演示';
        }
      }
    });
  }

  // 5. Article / News / Jobs Modal Reader (shared by /corporate and /about)
  const modal = qs('#ct-article-modal');
  const modalMeta = qs('#ct-modal-meta');
  const modalTitle = qs('#ct-modal-title');
  const modalBody = qs('#ct-modal-body');
  const modalCloseButtons = qsa('[data-close-modal]');

  function openArticleModal(trigger) {
    if (!modal || !modalTitle || !modalBody) return;
    const title = trigger.dataset.articleTitle || '';
    const meta = trigger.dataset.articleMeta || '';
    const image = trigger.dataset.articleImage || '';
    const contentId = trigger.dataset.articleSource || '';
    const srcEl = contentId ? qs('#' + contentId) : null;

    if (modalMeta) modalMeta.textContent = meta;
    modalTitle.textContent = title;
    modalBody.innerHTML = '';
    if (image) {
      const img = document.createElement('img');
      img.src = image;
      img.alt = title;
      modalBody.append(img);
    }
    if (srcEl) {
      modalBody.insertAdjacentHTML('beforeend', srcEl.innerHTML);
    }
    modal.showModal();
  }

  qsa('[data-open-article]').forEach(btn => {
    btn.addEventListener('click', () => openArticleModal(btn));
  });

  modalCloseButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const parentDialog = btn.closest('dialog');
      if (parentDialog) parentDialog.close();
    });
  });

  qsa('dialog.ct-modal').forEach(dlg => {
    dlg.addEventListener('click', event => {
      if (event.target === dlg) dlg.close();
    });
  });

  // Jobs modal on /about
  const jobsTrigger = qs('#about-open-jobs');
  const jobsModal = qs('#about-jobs-modal');
  if (jobsTrigger && jobsModal) {
    jobsTrigger.addEventListener('click', () => jobsModal.showModal());
  }

  // 6. Sticky Anchor TOC Scroll-Spy & Smooth Scroll (/about)
  const tocLinks = qsa('[data-toc-target]');
  if (tocLinks.length) {
    const sections = tocLinks
      .map(link => qs('#' + link.dataset.tocTarget))
      .filter(Boolean);

    const setActiveToc = id => {
      tocLinks.forEach(link => {
        link.classList.toggle('is-active', link.dataset.tocTarget === id);
      });
    };

    tocLinks.forEach(link => {
      link.addEventListener('click', event => {
        const target = qs('#' + link.dataset.tocTarget);
        if (!target) return;
        event.preventDefault();
        setActiveToc(link.dataset.tocTarget);
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        history.replaceState(null, '', '#' + link.dataset.tocTarget);
      });
    });

    if ('IntersectionObserver' in window && sections.length) {
      const observer = new IntersectionObserver(
        entries => {
          const visible = entries
            .filter(entry => entry.isIntersecting)
            .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
          if (visible.length) {
            setActiveToc(visible[0].target.id);
          }
        },
        { rootMargin: '-90px 0px -60% 0px', threshold: 0.05 }
      );
      sections.forEach(sec => observer.observe(sec));
    }
  }
})();
