'use strict';
(() => {
  const qs = (sel, root = document) => root.querySelector(sel);
  const qsa = (sel, root = document) => [...root.querySelectorAll(sel)];

  // 1. Orders: expandable more filters
  const toggleMore = qs('#toggle-more-filters');
  const morePanel = qs('#more-filters-panel');
  if (toggleMore && morePanel) {
    toggleMore.addEventListener('click', () => {
      const hidden = morePanel.hidden;
      morePanel.hidden = !hidden;
      toggleMore.setAttribute('aria-expanded', String(hidden));
      toggleMore.textContent = hidden ? '收起筛选条件' : '更多筛选条件';
    });
  }

  // 2. Orders: select-all & batch export
  const orderSelectAll = qs('#orders-select-all');
  const orderChecks = qsa('.order-row-check');
  if (orderSelectAll && orderChecks.length) {
    orderSelectAll.addEventListener('change', () => {
      orderChecks.forEach(cb => { cb.checked = orderSelectAll.checked; });
    });
    orderChecks.forEach(cb => cb.addEventListener('change', () => {
      orderSelectAll.checked = orderChecks.every(item => item.checked);
    }));
  }
  const batchDownload = qs('#orders-batch-download');
  if (batchDownload) {
    batchDownload.addEventListener('click', () => {
      const ids = orderChecks.filter(cb => cb.checked).map(cb => cb.value);
      const url = ids.length ? '/orders/export?format=csv&ids=' + encodeURIComponent(ids.join(',')) : '/orders/export?format=csv';
      location.assign(url);
    });
  }

  // 3. Messages: click subject to expand + mark read via SQLite API
  const updateUnreadUI = count => {
    const summaryUnread = qs('#msg-unread-count');
    if (summaryUnread) summaryUnread.textContent = String(count);
    qsa('.ct-acc-menu-badge, .tl_notification_count_gVIWt').forEach(badge => {
      if (count > 0) {
        badge.textContent = String(count);
        badge.style.display = '';
      } else {
        badge.style.display = 'none';
      }
    });
  };

  qsa('.ct-msg-subject-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const id = btn.dataset.msgId;
      const detailRow = qs('#msg-detail-' + id);
      if (detailRow) detailRow.hidden = !detailRow.hidden;
      if (btn.classList.contains('unread')) {
        btn.classList.remove('unread');
        const dot = btn.parentElement.querySelector('.ct-msg-unread-dot');
        if (dot) dot.remove();
        try {
          const resp = await fetch('/api/messages/' + encodeURIComponent(id) + '/read', { method: 'POST' });
          if (resp.ok) {
            const data = await resp.json();
            updateUnreadUI(data.unread_count);
          }
        } catch (_) {}
      }
    });
  });

  // Messages: select-all
  const msgSelectAll = qs('#msg-select-all');
  const msgChecks = qsa('.msg-row-check');
  if (msgSelectAll && msgChecks.length) {
    msgSelectAll.addEventListener('change', () => {
      msgChecks.forEach(cb => { cb.checked = msgSelectAll.checked; });
    });
  }

  // 4. Profile: toggle view / edit mode
  const profileEditBtn = qs('#profile-edit-toggle');
  const profileCancelBtn = qs('#profile-edit-cancel');
  const profileView = qs('#profile-view-panel');
  const profileForm = qs('#profile-edit-form');
  if (profileEditBtn && profileView && profileForm) {
    profileEditBtn.addEventListener('click', () => {
      profileView.hidden = true;
      profileForm.hidden = false;
      profileEditBtn.hidden = true;
    });
    profileCancelBtn?.addEventListener('click', () => {
      profileView.hidden = false;
      profileForm.hidden = true;
      profileEditBtn.hidden = false;
    });
  }

  // 5. Frequent passengers: toggle add & inline edit forms
  const addToggle = qs('#passenger-add-toggle');
  const addForm = qs('#passenger-add-form');
  const addCancel = qs('#passenger-add-cancel');
  if (addToggle && addForm) {
    addToggle.addEventListener('click', () => {
      addForm.hidden = !addForm.hidden;
    });
    addCancel?.addEventListener('click', () => { addForm.hidden = true; });
  }
  qsa('.passenger-edit-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const row = qs('#passenger-edit-row-' + btn.dataset.pid);
      if (row) row.hidden = !row.hidden;
    });
  });
})();
