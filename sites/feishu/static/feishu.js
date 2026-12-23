/* Feishu Shared Interactive JS — Zero-Reload Incremental Live Sync, IM Hover Actions, WYSIWYG Block Docs */
(() => {
  const SURFACE = document.documentElement.dataset.surface || 'web';
  const syncChan = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('feishu-triple-sync') : null;

  function initTheme() {
    const p = new URLSearchParams(location.search);
    const forced = p.get('theme');
    const key = `feishu_theme_${SURFACE}`;
    const theme = forced || localStorage.getItem(key) || 'light';
    if (theme === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
  }

  function toggleTheme() {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const next = isDark ? 'light' : 'dark';
    const key = `feishu_theme_${SURFACE}`;
    if (next === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    localStorage.setItem(key, next);
    showToast(next === 'dark' ? '已切换至深色模式' : '已切换至浅色模式');
  }

  function showToast(msg) {
    let el = document.getElementById('fs-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'fs-toast';
      el.className = 'fs-toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove('show'), 2200);
  }

  function escHtml(s) {
    return String(s || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  function broadcast(module, action, detail, payload = {}) {
    if (syncChan) syncChan.postMessage({ source: SURFACE, module, action, detail, payload, ts: Date.now() });
  }

  async function postJSON(url, body = {}) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Feishu-Surface': SURFACE },
      body: JSON.stringify({ ...body, surface: SURFACE }),
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok && data.ok, data };
  }

  function avatarMarkup(m, size, fontSize) {
    const inner = m.avatar_url
      ? `<img src="${escHtml(m.avatar_url)}" alt="" style="width:100%;height:100%;border-radius:50%;object-fit:cover;display:block">`
      : escHtml(m.avatar_text || '林');
    return `<span class="fs-avatar" style="width:${size}px;height:${size}px;background:${escHtml(m.avatar_bg || '#3370ff')};font-size:${fontSize}px">${inner}</span>`;
  }

  // ---- Zero-Reload Live DOM Builders for IM & Docs & Approvals ----
  function renderMsgNode(m, isMine) {
    const isMobile = SURFACE === 'mobile';
    const div = document.createElement('div');
    if (isMobile) {
      div.className = `fm-msg ${isMine ? 'mine' : ''} fs-live-new`;
      div.dataset.msgId = m.id;
      div.dataset.msgAuthor = m.sender_name || '';
      div.dataset.msgContent = m.content || '';
      div.dataset.msgTime = m.time_str || '';
      div.dataset.msgMine = isMine ? '1' : '0';
      div.dataset.msgReplies = '[]';
      const quoteHtml = m.reply_preview ? `<div class="im-reply-quote" style="font-size:11.5px;margin-bottom:4px">回复 ${escHtml(m.reply_preview.sender_name)}：${escHtml(m.reply_preview.content)}</div>` : '';
      let bodyHtml = m.msg_type === 'recalled'
        ? `<div class="im-recalled">${escHtml(m.content)}</div>`
        : `<div class="fm-bubble" data-tap-msg-bubble="${m.id}"><div>${escHtml(m.content)}</div><div class="fm-inbubble-reacts" data-react-row="${m.id}"></div></div>`;
      if (m.msg_type === 'doc_card' && m.card) {
        bodyHtml = `<a href="/m/docs/${escHtml(m.card.doc_id)}" class="im-card" style="width:274px">
          <div class="im-card-head" style="padding:8px 11px;font-size:12.5px;justify-content:flex-start"><span>${escHtml(m.card.title)}</span></div>
          <div class="im-card-body" style="padding:9px 11px;font-size:12px">${escHtml(m.card.summary)}</div>
          <div class="im-card-foot" style="padding:7px 11px;font-size:12px;color:#3370ff;font-weight:600;justify-content:space-between"><span>云文档</span><span>打开文档 ›</span></div></a>
          <div class="fm-inbubble-reacts" data-react-row="${m.id}" style="margin-top:5px"></div>`;
      }
      div.innerHTML = `${avatarMarkup(m, 36, 12)}
        <div class="fm-msg-col">
          <div class="fm-msg-sender"><span>${escHtml(m.sender_name)}</span></div>
          ${quoteHtml}${bodyHtml}
          <div data-thread-pill-wrap="${m.id}"></div>
        </div>`;
      return div;
    }

    const convId = document.getElementById('im-send-form')?.dataset.convId || '1';
    div.className = `im-msg-row ${isMine ? 'mine' : ''} fs-live-new`;
    div.dataset.msgId = m.id;
    const quoteHtml = m.reply_preview ? `<div class="im-reply-quote">回复 ${escHtml(m.reply_preview.sender_name)}：${escHtml(m.reply_preview.content)}</div>` : '';
    let bodyHtml = m.msg_type === 'recalled'
      ? `<div class="im-recalled">${escHtml(m.content)}</div>`
      : `<div class="im-bubble">${escHtml(m.content)}</div>`;
    if (m.msg_type === 'doc_card' && m.card) {
      const openHref = SURFACE === 'desktop'
        ? `/desktop/?chat=${convId}&split_doc=${encodeURIComponent(m.card.doc_id)}`
        : `/docs/${encodeURIComponent(m.card.doc_id)}`;
      bodyHtml = `<div class="im-card"><div class="im-card-head"><span>${escHtml(m.card.title)}</span><span style="font-size:11px;opacity:.9">云文档</span></div>
        <div class="im-card-body">${escHtml(m.card.summary)}</div>
        <div class="im-card-foot"><a class="fs-btn sm primary" href="${openHref}">${SURFACE === 'desktop' ? '右侧分屏打开' : '打开云文档协作 ›'}</a></div></div>`;
    }
    div.innerHTML = `
      ${avatarMarkup(m, SURFACE === 'desktop' ? 32 : 36, 12)}
      <div class="im-msg-content">
        <div class="im-msg-meta">
          <strong>${escHtml(m.sender_name)}</strong>
          <span>${escHtml(m.time_str || '')}</span>
          ${isMine ? '<span class="im-read-meta">✓ 已读</span>' : ''}
        </div>
        ${quoteHtml}${bodyHtml}
        <div class="im-react-row" data-react-row="${m.id}">
          <button type="button" class="im-react-pill im-react-add" data-react-msg="${m.id}" data-emoji="👍">+ 👍</button>
        </div>
        <div data-thread-pill-wrap="${m.id}"></div>
      </div>
      <div class="im-hover-bar">
        <button type="button" class="im-hb-btn" data-react-msg="${m.id}" data-emoji="👍" title="赞">👍</button>
        <button type="button" class="im-hb-btn" data-react-msg="${m.id}" data-emoji="❤️" title="赞赏">❤️</button>
        <button type="button" class="im-hb-btn" data-open-thread="${m.id}" data-thread-author="${escHtml(m.sender_name)}" data-thread-content="${escHtml(m.content)}" data-thread-time="${escHtml(m.time_str || '')}" data-thread-replies="[]">话题</button>
        <button type="button" class="im-hb-btn" data-reply-msg="${m.id}" data-reply-author="${escHtml(m.sender_name)}" data-reply-text="${escHtml(m.content)}" title="引用回复">引用</button>
        <button type="button" class="im-hb-btn" data-pin-msg="${m.id}" title="置顶消息">置顶</button>
        ${isMine ? `<button type="button" class="im-hb-btn" data-recall-msg="${m.id}" title="撤回">撤回</button>` : ''}
      </div>`;
    return div;
  }

  function appendMessageInPlace(m, myUid) {
    const stream = document.getElementById('im-msg-stream');
    if (!stream) return false;
    if (stream.querySelector(`[data-msg-id="${m.id}"]`)) return true;
    const isMine = myUid ? Number(m.sender_uid) === Number(myUid) : false;
    stream.appendChild(renderMsgNode(m, isMine));
    stream.scrollTop = stream.scrollHeight;
    // Update conversation list preview in place if present
    const row = document.querySelector(`.im-conv-row[href*="chat=${m.conversation_id}"], .fm-conv[href="/m/chat/${m.conversation_id}"]`);
    if (row) {
      const prev = row.querySelector('.im-conv-prev, .fm-conv-prev');
      if (prev) prev.textContent = `${m.sender_name}: ${m.content}`;
      const tm = row.querySelector('.im-conv-time, .fm-conv-time');
      if (tm && m.time_str) tm.textContent = m.time_str;
    }
    return true;
  }

  function updateApprovalCardsInPlace(aid, status) {
    const cards = document.querySelectorAll(`[data-approval-card="${aid}"]`);
    if (!cards.length) return false;
    cards.forEach((card) => {
      card.classList.add('fs-live-new');
      const badge = card.querySelector('[data-approval-badge]');
      if (badge) badge.textContent = status === 'approved' ? '已通过' : '已驳回';
      const actions = card.querySelector('[data-approval-actions]');
      if (actions) {
        actions.innerHTML = `<span class="fs-tag ${status === 'approved' ? 'green' : 'red'}" style="padding:3px 10px">${status === 'approved' ? '✓ 已审批通过' : '✕ 已驳回'}</span>`;
      }
    });
    return true;
  }

  async function syncDocInPlace(docId) {
    const edForm = document.getElementById('doc-save-form');
    const btRoot = document.getElementById('bitable-root');
    const curId = edForm?.dataset.docId || btRoot?.dataset.docId;
    if (!curId || curId !== docId) return false;
    const res = await fetch(`/api/docs/${encodeURIComponent(docId)}/json`).catch(() => null);
    if (!res || !res.ok) return false;
    const d = await res.json();
    if (!d.ok) return false;
    const active = document.activeElement;
    if (edForm) {
      const titleInp = edForm.querySelector('[name="title"]');
      if (titleInp && active !== titleInp) titleInp.value = d.doc.title;
      const wys = document.getElementById('doc-wysiwyg');
      if (wys && active !== wys) wys.innerHTML = d.doc.rendered_html;
      const rawTa = edForm.querySelector('textarea[name="content"]');
      if (rawTa && active !== rawTa) rawTa.value = d.doc.content;
    }
    if (btRoot && Array.isArray(d.doc.bitable_rows) && !btRoot.contains(active)) {
      const tbody = document.getElementById('bitable-tbody');
      if (tbody) {
        d.doc.bitable_rows.forEach((r) => {
          const rowEl = tbody.querySelector(`[data-bt-row="${r.id}"]`);
          if (rowEl) {
            rowEl.dataset.btStatus = r.status;
            const stSel = rowEl.querySelector('[data-bt-field="status"]');
            if (stSel) {
              stSel.value = r.status;
              stSel.className = `bt-status-sel ${r.status === '已完成' ? 'done' : r.status === '风险中' ? 'risk' : 'doing'}`;
            }
            const prInp = rowEl.querySelector('[data-bt-field="progress"]');
            if (prInp) prInp.value = r.progress;
            const prBar = rowEl.querySelector('.bt-prog-bar span');
            if (prBar) prBar.style.width = `${r.progress}%`;
            const krInp = rowEl.querySelector('[data-bt-field="kr"]');
            if (krInp) krInp.value = r.kr;
            rowEl.classList.add('fs-live-new');
          }
        });
      }
    }
    const cmtList = document.getElementById('doc-cmt-list');
    if (cmtList) {
      cmtList.innerHTML = d.comments.map((c) => `
        <div class="fs-live-new" data-cmt-card-quote="${escHtml(c.quote || '')}" style="background:var(--fs-card-bg);border:1px solid var(--fs-border);border-radius:8px;padding:10px 12px;opacity:${c.is_resolved ? 0.55 : 1};margin-bottom:8px">
          <div style="display:flex;align-items:center;gap:6px;margin-bottom:5px">
            ${avatarMarkup(c, 22, 10)}
            <strong style="font-size:12.5px">${escHtml(c.author_name)}</strong>
            <span style="margin-left:auto;font-size:11px;color:var(--fs-text-3)">${escHtml(c.created_str)}</span>
          </div>
          ${c.quote ? `<div style="font-size:11.5px;color:var(--fs-text-3);border-left:2px solid #f59e0b;padding-left:6px;margin-bottom:5px">${escHtml(c.quote)}</div>` : ''}
          <div style="font-size:13px;line-height:1.5;margin-bottom:6px">${escHtml(c.content)}</div>
          <button type="button" class="fs-btn sm" data-resolve-cmt="${c.id}" style="height:24px;font-size:11px">${c.is_resolved ? '已解决（重开）' : '✓ 标记解决'}</button>
        </div>`).join('');
      const cnt = document.getElementById('doc-cmt-count');
      if (cnt) cnt.textContent = String(d.comments.length);
    }
    return true;
  }

  // ---- Zero-Reload BroadcastChannel Listener ----
  if (syncChan) {
    syncChan.onmessage = async (ev) => {
      const d = ev.data || {};
      if (!d.source || d.source === SURFACE) return;
      if (d.action === 'reset' || d.module === 'auth') {
        location.reload();
        return;
      }
      const srcName = d.source === 'desktop' ? '桌面端' : d.source === 'mobile' ? '手机端' : 'Web端';
      showToast(`无刷新同步 ← ${srcName}：${d.detail || d.action}`);

      const p = d.payload || {};
      // 1. Live IM message append without page flash!
      if (d.action === 'send_msg' && p.message) {
        const curConv = document.getElementById('im-send-form')?.dataset.convId;
        if (curConv && String(curConv) === String(p.message.conversation_id)) {
          const myUid = document.body.dataset.currentUid;
          appendMessageInPlace(p.message, myUid);
          return;
        }
        // Update sidebar preview in place on Mobile Home / other conv
        const row = document.querySelector(`.im-conv-row[href*="chat=${p.message.conversation_id}"], .fm-conv[href="/m/chat/${p.message.conversation_id}"]`);
        if (row) {
          row.classList.add('fs-live-new');
          const prev = row.querySelector('.im-conv-prev, .fm-conv-prev');
          if (prev) prev.textContent = `${p.message.sender_name}: ${p.message.content}`;
          return;
        }
      }
      // 1b. Live Thread Reply Pill update without reload!
      if (d.action === 'thread_reply' && p.parent_id && p.message) {
        const wrap = document.querySelector(`[data-thread-pill-wrap="${p.parent_id}"]`);
        if (wrap) {
          const pBtn = wrap.querySelector('[data-open-thread]');
          if (pBtn) {
            const sp = pBtn.querySelector('span');
            const n = (parseInt(sp?.textContent || '0', 10) || 0) + 1;
            if (sp) sp.textContent = `${n} 条话题回复`;
            pBtn.classList.add('fs-live-new');
          } else {
            wrap.innerHTML = `<button type="button" class="im-thread-pill fs-live-new" data-open-thread="${p.parent_id}" data-thread-author="" data-thread-content="" data-thread-time="" data-thread-replies="[]"><span>1 条话题回复</span><span style="opacity:.6">›</span></button>`;
          }
          return;
        }
      }
      // 2. Live Emoji Reaction update in place!
      if (d.action === 'react' && p.msg_id && p.reactions) {
        const rrow = document.querySelector(`[data-react-row="${p.msg_id}"]`);
        if (rrow) {
          if (SURFACE === 'mobile') {
            rrow.innerHTML = Object.entries(p.reactions).map(([e, c]) =>
              `<button type="button" class="fm-ib-pill fs-live-new" data-react-msg="${p.msg_id}" data-emoji="${escHtml(e)}">${escHtml(e)} <span>${c}</span></button>`
            ).join('');
          } else {
            const addBtn = `<button type="button" class="im-react-pill im-react-add" data-react-msg="${p.msg_id}" data-emoji="👍">+ 👍</button>`;
            rrow.innerHTML = Object.entries(p.reactions).map(([e, c]) =>
              `<button type="button" class="im-react-pill fs-live-new" data-react-msg="${p.msg_id}" data-emoji="${escHtml(e)}">${escHtml(e)} ${c}</button>`
            ).join('') + addBtn;
          }
        }
        return;
      }
      // 3. Live Recall in place!
      if (d.action === 'recall_msg' && p.msg_id) {
        const node = document.querySelector(`[data-msg-id="${p.msg_id}"]`);
        if (node) {
          const b = node.querySelector('.im-bubble, .fm-bubble, .im-card');
          if (b) b.outerHTML = `<div class="im-recalled fs-live-new">${escHtml(p.content || '消息已撤回')}</div>`;
        }
        return;
      }
      // 4. Live Approval Card flip in place!
      if (d.module === 'approvals' && p.approval_id && p.status) {
        if (updateApprovalCardsInPlace(p.approval_id, p.status)) return;
      }
      // 5. Live Cloud Doc & Comment update in place!
      if (d.module === 'docs' && p.doc_id) {
        if (await syncDocInPlace(p.doc_id)) return;
      }
      // Fallback for structural pages (calendar/tasks/new approval) when idle
      const activeTag = (document.activeElement?.tagName || '').toLowerCase();
      if (activeTag !== 'textarea' && activeTag !== 'input' && !document.activeElement?.isContentEditable) {
        setTimeout(() => location.reload(), 500);
      }
    };
  }

  // Convert WYSIWYG HTML cleanly back to Markdown for canonical SQLite storage
  function htmlToMarkdown(root) {
    const lines = [];
    root.childNodes.forEach((node) => {
      if (node.nodeType === Node.TEXT_NODE) {
        const t = node.textContent.trim();
        if (t) lines.push(t);
        return;
      }
      if (node.nodeType !== Node.ELEMENT_NODE) return;
      const tag = node.tagName.toLowerCase();
      if (tag === 'h2') lines.push(`## ${node.innerText.trim()}`);
      else if (tag === 'h3') lines.push(`### ${node.innerText.trim()}`);
      else if (node.classList.contains('fs-callout')) lines.push(`> ${node.innerText.trim()}`);
      else if (node.classList.contains('fs-todo-line')) {
        const chk = node.classList.contains('checked') ? 'x' : ' ';
        const txt = (node.querySelector('span:last-child')?.innerText || node.innerText).trim();
        lines.push(`- [${chk}] ${txt}`);
      } else if (tag === 'ul' || tag === 'ol') {
        node.querySelectorAll('li').forEach((li) => lines.push(`- ${li.innerText.trim()}`));
      } else {
        const t = node.innerText.trim();
        if (t) lines.push(t);
      }
    });
    return lines.join('\n\n');
  }

  window.FeishuApp = { postJSON, broadcast, showToast, toggleTheme, SURFACE };

  document.addEventListener('DOMContentLoaded', () => {
    initTheme();

    document.querySelectorAll('[data-theme-toggle]').forEach((b) => b.addEventListener('click', toggleTheme));

    // Modals open/close
    document.querySelectorAll('[data-open-modal]').forEach((b) => {
      b.addEventListener('click', () => {
        document.getElementById('fm-left-drawer-bg')?.classList.remove('open');
        document.getElementById('fm-plus-backdrop')?.classList.remove('open');
        const m = document.getElementById(b.dataset.openModal);
        if (m) m.classList.add('open');
      });
    });
    document.querySelectorAll('.fs-modal-bg').forEach((bg) => {
      bg.addEventListener('click', (e) => {
        if (e.target === bg || e.target.closest('[data-close-modal]')) bg.classList.remove('open');
      });
    });

    // Global Command-K search
    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        const m = document.getElementById('cmdk-modal');
        if (m) { m.classList.add('open'); m.querySelector('input')?.focus(); }
      }
    });
    const cmdkInput = document.getElementById('cmdk-input');
    const cmdkResults = document.getElementById('cmdk-results');
    if (cmdkInput && cmdkResults) {
      cmdkInput.addEventListener('input', async () => {
        const q = cmdkInput.value.trim();
        if (!q) { cmdkResults.innerHTML = '<div style="color:var(--fs-text-3);font-size:12px;padding:10px">输入关键词搜索消息、云文档、任务或成员…</div>'; return; }
        const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
        const d = await res.json();
        const prefix = SURFACE === 'desktop' ? '/desktop' : SURFACE === 'mobile' ? '/m' : '';
        let html = '';
        if (d.docs?.length) {
          html += '<div style="font-size:11px;color:var(--fs-text-3);margin:6px 0 4px">云文档</div>';
          html += d.docs.map((x) => `<a href="${prefix}/docs/${x.id}" style="display:block;padding:6px 8px;border-radius:6px;font-size:13px">${escHtml(x.title)}</a>`).join('');
        }
        if (d.messages?.length) {
          html += '<div style="font-size:11px;color:var(--fs-text-3);margin:8px 0 4px">聊天记录</div>';
          html += d.messages.map((x) => `<a href="${prefix === '/m' ? `/m/chat/${x.conversation_id}` : `${prefix}/?chat=${x.conversation_id}`}" style="display:block;padding:6px 8px;border-radius:6px;font-size:13px">[${escHtml(x.conv_name)}] ${escHtml(x.content.slice(0, 36))}</a>`).join('');
        }
        if (d.tasks?.length) {
          html += '<div style="font-size:11px;color:var(--fs-text-3);margin:8px 0 4px">任务</div>';
          html += d.tasks.map((x) => `<a href="${prefix === '/m' ? '/m/workplace' : `${prefix}/tasks`}" style="display:block;padding:6px 8px;border-radius:6px;font-size:13px">${escHtml(x.title)}</a>`).join('');
        }
        cmdkResults.innerHTML = html || '<div style="color:var(--fs-text-3);font-size:12px;padding:10px">未找到匹配结果</div>';
      });
    }

    // Account Popover (Web/Desktop) & Left Personal Drawer (Mobile)
    const avBtn = document.getElementById('fs-avatar-btn');
    const pop = document.getElementById('fs-user-pop');
    const leftDrawerBg = document.getElementById('fm-left-drawer-bg');
    if (avBtn && leftDrawerBg) {
      avBtn.addEventListener('click', (e) => { e.stopPropagation(); leftDrawerBg.classList.add('open'); });
      leftDrawerBg.addEventListener('click', (e) => { if (e.target === leftDrawerBg) leftDrawerBg.classList.remove('open'); });
      const stCycle = document.getElementById('fm-status-cycle-btn');
      const stGrid = document.getElementById('fm-status-grid');
      if (stCycle && stGrid) {
        stCycle.addEventListener('click', () => {
          stGrid.style.display = stGrid.style.display === 'grid' ? 'none' : 'grid';
        });
      }
    } else if (avBtn && pop) {
      avBtn.addEventListener('click', (e) => { e.stopPropagation(); pop.classList.toggle('open'); });
      document.addEventListener('click', (e) => { if (!pop.contains(e.target) && e.target !== avBtn) pop.classList.remove('open'); });
    }
    document.querySelectorAll('[data-switch-user]').forEach((b) => {
      b.addEventListener('click', async () => {
        const { ok, data } = await postJSON('/api/auth/switch', { username: b.dataset.switchUser });
        if (ok) { broadcast('auth', 'switch', `切换账号为 ${data.user?.name}`); location.reload(); }
      });
    });
    document.querySelectorAll('[data-set-status]').forEach((b) => {
      b.addEventListener('click', async () => {
        const { ok, data } = await postJSON('/api/user/status', { status: b.dataset.setStatus });
        if (ok) { broadcast('user', 'status', `状态变更为 ${data.status_text}`); location.reload(); }
      });
    });

    // Right Chat Info Drawer toggle (群成员 & 群文档)
    document.querySelectorAll('[data-toggle-drawer]').forEach((b) => {
      b.addEventListener('click', () => {
        const dr = document.getElementById(b.dataset.toggleDrawer);
        if (dr) dr.classList.toggle('open');
      });
    });

    // Composer inline Doc Picker popover
    const docPopBtn = document.getElementById('im-doc-pop-btn');
    const docPopMenu = document.getElementById('im-doc-pop-menu');
    if (docPopBtn && docPopMenu) {
      docPopBtn.addEventListener('click', (e) => { e.stopPropagation(); docPopMenu.classList.toggle('open'); });
      document.addEventListener('click', (e) => { if (!docPopMenu.contains(e.target) && e.target !== docPopBtn) docPopMenu.classList.remove('open'); });
      docPopMenu.querySelectorAll('[data-insert-doc]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const docId = btn.dataset.insertDoc;
          const convId = document.getElementById('im-send-form')?.dataset.convId || '1';
          const { ok } = await postJSON(`/api/docs/${docId}/share`, { conversation_id: Number(convId) });
          if (ok) {
            docPopMenu.classList.remove('open');
            showToast('已发送云文档卡片到群聊');
            broadcast('messenger', 'share_doc', '发送云文档卡片');
            location.reload();
          }
        });
      });
    }

    // Active reply state
    let replyToId = null;
    const replyChip = document.getElementById('im-reply-chip');
    const replyChipTxt = document.getElementById('im-reply-chip-txt');
    const replyClear = document.getElementById('im-reply-clear');
    if (replyClear) {
      replyClear.addEventListener('click', () => {
        replyToId = null;
        if (replyChip) replyChip.classList.remove('open');
      });
    }

    // Event delegation for IM hover bar (React / Reply / Pin / Recall) & Doc Comment Resolve
    document.addEventListener('click', async (e) => {
      const reactBtn = e.target.closest('[data-react-msg]');
      if (reactBtn) {
        const mid = reactBtn.dataset.reactMsg;
        const emoji = reactBtn.dataset.emoji || '👍';
        const { ok, data } = await postJSON(`/api/messages/${mid}/react`, { emoji });
        if (ok && data.reactions) {
          const rrow = document.querySelector(`[data-react-row="${mid}"]`);
          if (rrow) {
            if (SURFACE === 'mobile') {
              rrow.innerHTML = Object.entries(data.reactions).map(([em, cnt]) =>
                `<button type="button" class="fm-ib-pill" data-react-msg="${mid}" data-emoji="${escHtml(em)}">${escHtml(em)} <span>${cnt}</span></button>`
              ).join('');
            } else {
              const addBtn = `<button type="button" class="im-react-pill im-react-add" data-react-msg="${mid}" data-emoji="👍">+ 👍</button>`;
              rrow.innerHTML = Object.entries(data.reactions).map(([em, cnt]) =>
                `<button type="button" class="im-react-pill" style="font-size:11px;padding:1px 7px" data-react-msg="${mid}" data-emoji="${escHtml(em)}">${escHtml(em)} ${cnt}</button>`
              ).join('') + addBtn;
            }
          }
          broadcast('messenger', 'react', `回应 ${emoji}`, { msg_id: mid, reactions: data.reactions });
        }
        return;
      }

      const replyBtn = e.target.closest('[data-reply-msg]');
      if (replyBtn) {
        replyToId = replyBtn.dataset.replyMsg;
        if (replyChip && replyChipTxt) {
          replyChipTxt.textContent = `回复 ${replyBtn.dataset.replyAuthor}：${(replyBtn.dataset.replyText || '').slice(0, 48)}`;
          replyChip.classList.add('open');
        }
        document.querySelector('#im-send-form textarea, #im-send-form input[name="content"]')?.focus();
        return;
      }

      const pinBtn = e.target.closest('[data-pin-msg]');
      if (pinBtn) {
        const mid = pinBtn.dataset.pinMsg;
        const { ok, data } = await postJSON(`/api/messages/${mid}/pin`);
        if (ok) {
          showToast(data.is_pinned ? '已置顶到群公告栏' : '已取消置顶');
          broadcast('messenger', 'pin_msg', data.is_pinned ? '置顶消息' : '取消置顶');
          location.reload();
        }
        return;
      }

      const recallBtn = e.target.closest('[data-recall-msg]');
      if (recallBtn) {
        const mid = recallBtn.dataset.recallMsg;
        const { ok, data } = await postJSON(`/api/messages/${mid}/recall`);
        if (ok) {
          const node = document.querySelector(`[data-msg-id="${mid}"]`);
          const b = node?.querySelector('.im-bubble, .fm-bubble, .im-card');
          if (b) b.outerHTML = `<div class="im-recalled">${escHtml(data.content)}</div>`;
          showToast('消息已撤回');
          broadcast('messenger', 'recall_msg', '撤回消息', { msg_id: mid, content: data.content });
        }
        return;
      }

      const resBtn = e.target.closest('[data-resolve-cmt]');
      if (resBtn) {
        const { ok } = await postJSON(`/api/doc-comments/${resBtn.dataset.resolveCmt}/resolve`);
        if (ok) {
          const docId = document.getElementById('doc-save-form')?.dataset.docId;
          broadcast('docs', 'resolve_comment', '更新批注状态', { doc_id: docId });
          if (docId) await syncDocInPlace(docId);
          else location.reload();
        }
        return;
      }

      const appBtn = e.target.closest('[data-approval-decide]');
      if (appBtn) {
        const aid = appBtn.dataset.approvalId;
        const decision = appBtn.dataset.approvalDecide;
        const { ok } = await postJSON(`/api/approvals/${aid}/decide`, { decision });
        if (ok) {
          showToast(decision === 'approved' ? '审批已通过并三端同步' : '审批已驳回');
          updateApprovalCardsInPlace(aid, decision);
          broadcast('approvals', decision, decision === 'approved' ? '审批通过' : '审批驳回', { approval_id: aid, status: decision });
        }
      }
    });

    // Send Message Form — ZERO-RELOAD in-place append + live broadcast!
    const msgForm = document.getElementById('im-send-form');
    if (msgForm) {
      const convId = msgForm.dataset.convId;
      if (convId) fetch(`/api/conversations/${convId}/read`, { method: 'POST' }).catch(() => {});
      const stream = document.getElementById('im-msg-stream');
      if (stream) stream.scrollTop = stream.scrollHeight;

      const ta = msgForm.querySelector('textarea[name="content"], input[name="content"]');
      if (ta && ta.tagName === 'TEXTAREA') {
        ta.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); msgForm.requestSubmit(); }
        });
      }
      msgForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const content = (ta.value || '').trim();
        if (!content) return;
        const { ok, data } = await postJSON(`/api/conversations/${convId}/messages`, { content, reply_to_id: replyToId });
        if (ok && data.message) {
          ta.value = '';
          replyToId = null;
          if (replyChip) replyChip.classList.remove('open');
          appendMessageInPlace(data.message, data.message.sender_uid);
          broadcast('messenger', 'send_msg', `发消息：${content.slice(0, 14)}`, { message: data.message });
        }
      });
    }

    // Create Group / DM
    const newChatForm = document.getElementById('new-chat-form');
    if (newChatForm) {
      newChatForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const name = newChatForm.querySelector('input[name="name"]').value.trim();
        if (!name) return;
        const { ok, data } = await postJSON('/api/conversations', { name, kind: 'group' });
        if (ok) {
          broadcast('messenger', 'create_chat', `创建群聊「${name}」`);
          const prefix = SURFACE === 'desktop' ? '/desktop' : '';
          location.href = SURFACE === 'mobile' ? `/m/chat/${data.conversation_id}` : `${prefix}/?chat=${data.conversation_id}`;
        }
      });
    }
    document.querySelectorAll('[data-start-dm]').forEach((b) => {
      b.addEventListener('click', async () => {
        const { ok, data } = await postJSON('/api/conversations', { kind: 'dm', target_uid: Number(b.dataset.startDm) });
        if (ok) {
          const prefix = SURFACE === 'desktop' ? '/desktop' : '';
          location.href = SURFACE === 'mobile' ? `/m/chat/${data.conversation_id}` : `${prefix}/?chat=${data.conversation_id}`;
        }
      });
    });

    // Cloud Doc Create & WYSIWYG Block Editor + Text Selection Comment!
    const newDocForm = document.getElementById('new-doc-form');
    if (newDocForm) {
      newDocForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(newDocForm);
        const { ok, data } = await postJSON('/api/docs', { title: fd.get('title'), doc_type: fd.get('doc_type') || 'doc', content: fd.get('content') || '' });
        if (ok) {
          broadcast('docs', 'create_doc', `新建云文档《${data.title}》`);
          const prefix = SURFACE === 'desktop' ? '/desktop' : SURFACE === 'mobile' ? '/m' : '';
          location.href = `${prefix}/docs/${data.doc_id}`;
        }
      });
    }

    const wys = document.getElementById('doc-wysiwyg');
    const docSaveForm = document.getElementById('doc-save-form');
    if (wys) {
      // Interactive todo checkboxes inside WYSIWYG doc
      wys.addEventListener('click', (e) => {
        const todo = e.target.closest('.fs-todo-line');
        if (todo && e.target.closest('.fs-todo-box')) {
          todo.classList.toggle('checked');
          const box = todo.querySelector('.fs-todo-box');
          if (box) box.textContent = todo.classList.contains('checked') ? '✓' : '';
        }
      });
      // Block insertion toolbar
      document.querySelectorAll('[data-doc-insert]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const kind = btn.dataset.docInsert;
          const node = document.createElement(kind === 'h2' ? 'h2' : kind === 'h3' ? 'h3' : 'div');
          if (kind === 'h2') node.textContent = '新章节标题';
          else if (kind === 'h3') node.textContent = '小节标题';
          else if (kind === 'callout') { node.className = 'fs-callout'; node.textContent = '重要提示：在此填写高亮结论或风险提醒…'; }
          else if (kind === 'todo') { node.className = 'fs-todo-line'; node.innerHTML = '<span class="fs-todo-box"></span><span>待办事项：补充具体行动项</span>'; }
          wys.appendChild(node);
          node.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        });
      });
      // Text selection floating inline-comment popover (Feishu Docs signature!)
      const selPop = document.getElementById('doc-sel-pop');
      let selectedQuote = '';
      if (selPop) {
        document.addEventListener('mouseup', () => {
          const sel = window.getSelection();
          const txt = (sel?.toString() || '').trim();
          if (txt.length >= 2 && wys.contains(sel.anchorNode)) {
            selectedQuote = txt.slice(0, 80);
            const rect = sel.getRangeAt(0).getBoundingClientRect();
            selPop.style.left = `${Math.max(12, Math.min(window.innerWidth - 180, rect.left + rect.width / 2 - 60))}px`;
            selPop.style.top = `${Math.max(12, rect.top - 40)}px`;
            selPop.classList.add('open');
          } else {
            setTimeout(() => selPop.classList.remove('open'), 150);
          }
        });
        selPop.querySelector('button')?.addEventListener('mousedown', (e) => {
          e.preventDefault();
          selPop.classList.remove('open');
          const qInp = document.getElementById('doc-cmt-quote');
          const qPreview = document.getElementById('doc-cmt-quote-preview');
          if (qInp) qInp.value = selectedQuote;
          if (qPreview) { qPreview.textContent = `引用：「${selectedQuote}」`; qPreview.style.display = 'block'; }
          document.querySelector('#doc-cmt-form input[name="content"]')?.focus();
        });
      }
    }

    if (docSaveForm) {
      docSaveForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const docId = docSaveForm.dataset.docId;
        const title = docSaveForm.querySelector('[name="title"]').value.trim();
        const content = wys ? htmlToMarkdown(wys) : (docSaveForm.querySelector('[name="content"]')?.value || '');
        const { ok, data } = await postJSON(`/api/docs/${docId}`, { title, content });
        if (ok) {
          showToast('云文档已保存并无刷新同步至三端');
          const st = document.getElementById('doc-save-status');
          if (st) st.textContent = `已保存 ${data.updated_str} · 三端同步`;
          broadcast('docs', 'edit_doc', `更新《${title.slice(0, 14)}》`, { doc_id: docId });
        }
      });
    }

    document.querySelectorAll('[data-doc-star]').forEach((b) => {
      b.addEventListener('click', async () => {
        const next = b.dataset.starred === '1' ? 0 : 1;
        const { ok } = await postJSON(`/api/docs/${b.dataset.docStar}`, { is_starred: next });
        if (ok) { broadcast('docs', 'star', next ? '收藏文档' : '取消收藏'); location.reload(); }
      });
    });

    const shareDocForm = document.getElementById('share-doc-form');
    if (shareDocForm) {
      shareDocForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const docId = shareDocForm.dataset.docId;
        const convId = Number(shareDocForm.querySelector('select[name="conversation_id"]').value);
        const { ok } = await postJSON(`/api/docs/${docId}/share`, { conversation_id: convId });
        if (ok) {
          showToast('已发送文档卡片到群聊');
          broadcast('docs', 'share_doc', '分享文档到群聊');
          shareDocForm.closest('.fs-modal-bg')?.classList.remove('open');
        }
      });
    }

    // Add Doc Comment — ZERO-RELOAD in-place sync!
    const docCmtForm = document.getElementById('doc-cmt-form');
    if (docCmtForm) {
      docCmtForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const docId = docCmtForm.dataset.docId;
        const inp = docCmtForm.querySelector('[name="content"]');
        const qInp = document.getElementById('doc-cmt-quote');
        const content = (inp.value || '').trim();
        if (!content) return;
        const { ok } = await postJSON(`/api/docs/${docId}/comments`, { content, quote: qInp ? qInp.value : '' });
        if (ok) {
          inp.value = '';
          if (qInp) qInp.value = '';
          const qp = document.getElementById('doc-cmt-quote-preview');
          if (qp) qp.style.display = 'none';
          await syncDocInPlace(docId);
          broadcast('docs', 'doc_comment', `文档批注：${content.slice(0, 14)}`, { doc_id: docId });
        }
      });
    }

    // Calendar & Tasks & New Approval forms
    const calForm = document.getElementById('cal-event-form');
    if (calForm) {
      calForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(calForm);
        const { ok } = await postJSON('/api/calendar/events', {
          title: fd.get('title'), day_str: fd.get('day_str'), start_hour: Number(fd.get('start_hour')),
          end_hour: Number(fd.get('end_hour')), location: fd.get('location'), color: fd.get('color') || '#3370FF', description: fd.get('description') || '',
        });
        if (ok) { broadcast('calendar', 'create_event', `新建日程「${fd.get('title')}」`); location.reload(); }
      });
    }
    document.querySelectorAll('[data-ev-rsvp]').forEach((b) => {
      b.addEventListener('click', async () => {
        const { ok } = await postJSON(`/api/calendar/events/${b.dataset.evId}/rsvp`, { rsvp_status: b.dataset.evRsvp });
        if (ok) { broadcast('calendar', 'rsvp', '更新日程回复'); location.reload(); }
      });
    });

    const taskForm = document.getElementById('new-task-form');
    if (taskForm) {
      taskForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(taskForm);
        const { ok } = await postJSON('/api/tasks', {
          title: fd.get('title'), list_name: fd.get('list_name') || 'Q4 重点专项',
          priority: fd.get('priority') || 'P1', due_date: fd.get('due_date') || '2026-12-12', assignee_uid: Number(fd.get('assignee_uid') || 0),
        });
        if (ok) { broadcast('tasks', 'create_task', `新建任务「${fd.get('title')}」`); location.reload(); }
      });
    }
    document.querySelectorAll('[data-task-status]').forEach((b) => {
      b.addEventListener('click', async () => {
        const { ok } = await postJSON(`/api/tasks/${b.dataset.taskId}/status`, { status: b.dataset.taskStatus || '' });
        if (ok) { broadcast('tasks', 'task_status', '更新任务状态'); location.reload(); }
      });
    });

    const appForm = document.getElementById('new-approval-form');
    if (appForm) {
      appForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(appForm);
        const { ok } = await postJSON('/api/approvals', {
          category: fd.get('category'), title: fd.get('title'), amount: fd.get('amount'), detail: fd.get('detail'),
        });
        if (ok) { broadcast('approvals', 'create_approval', `发起审批「${fd.get('title')}」`); location.reload(); }
      });
    }

    // ---- V3 Engine 1: Feishu Right-Side Thread Drawer (话题回复) ----
    const threadDrawer = document.getElementById('im-thread-drawer');
    const threadParentBox = document.getElementById('im-thread-parent');
    const threadList = document.getElementById('im-thread-list');
    const threadForm = document.getElementById('im-thread-form');
    const threadParentIdInp = document.getElementById('im-thread-parent-id');
    const threadStore = new Map();

    function renderThreadList(pid) {
      const items = threadStore.get(String(pid)) || [];
      if (!threadList) return;
      if (!items.length) {
        threadList.innerHTML = '<div style="font-size:12px;color:var(--fs-text-3);text-align:center;padding:24px 0">暂无话题回复，输入下方回复开启话题讨论</div>';
        return;
      }
      threadList.innerHTML = items.map((r) => `
        <div class="fs-live-new" style="display:flex;gap:8px;align-items:flex-start">
          ${avatarMarkup(r, 28, 10)}
          <div style="flex:1;min-width:0">
            <div style="font-size:12px;margin-bottom:2px"><strong>${escHtml(r.sender_name)}</strong> <span style="color:var(--fs-text-3);font-size:11px">${escHtml(r.time_str || '')}</span></div>
            <div style="font-size:13px;line-height:1.5;color:var(--fs-text-1)">${escHtml(r.content)}</div>
          </div>
        </div>`).join('');
      threadList.scrollTop = threadList.scrollHeight;
    }

    document.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-open-thread]');
      if (!btn || !threadDrawer) return;
      const pid = btn.dataset.openThread;
      if (!threadStore.has(pid)) {
        try { threadStore.set(pid, JSON.parse(btn.dataset.threadReplies || '[]')); } catch (_) { threadStore.set(pid, []); }
      }
      if (threadParentIdInp) threadParentIdInp.value = pid;
      if (threadParentBox) {
        threadParentBox.innerHTML = `<div style="font-size:11.5px;color:var(--fs-text-3);margin-bottom:4px"><strong>${escHtml(btn.dataset.threadAuthor)}</strong> · ${escHtml(btn.dataset.threadTime)}</div>
          <div style="line-height:1.5">${escHtml(btn.dataset.threadContent)}</div>`;
      }
      document.getElementById('im-info-drawer')?.classList.remove('open');
      threadDrawer.classList.add('open');
      renderThreadList(pid);
      threadForm?.querySelector('input[name="content"]')?.focus();
    });
    document.getElementById('im-thread-close')?.addEventListener('click', () => threadDrawer?.classList.remove('open'));

    if (threadForm) {
      threadForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const convId = threadForm.dataset.convId;
        const pid = threadParentIdInp?.value;
        const inp = threadForm.querySelector('input[name="content"]');
        const content = (inp.value || '').trim();
        if (!content || !pid) return;
        const { ok, data } = await postJSON(`/api/conversations/${convId}/messages`, { content, reply_to_id: Number(pid) });
        if (ok && data.message) {
          inp.value = '';
          const arr = threadStore.get(String(pid)) || [];
          arr.push(data.message);
          threadStore.set(String(pid), arr);
          renderThreadList(pid);
          const wrap = document.querySelector(`[data-thread-pill-wrap="${pid}"]`);
          if (wrap) {
            const pBtn = wrap.querySelector('[data-open-thread]');
            if (pBtn) {
              const sp = pBtn.querySelector('span');
              if (sp) sp.textContent = SURFACE === 'mobile' ? `${arr.length} 条话题回复 ›` : `${arr.length} 条话题回复`;
            } else {
              const cls = SURFACE === 'mobile' ? 'fm-thread-link fs-live-new' : 'im-thread-pill fs-live-new';
              const lbl = SURFACE === 'mobile' ? `<span>${arr.length} 条话题回复 ›</span>` : `<span>${arr.length} 条话题回复</span><span style="opacity:.6">›</span>`;
              wrap.innerHTML = `<button type="button" class="${cls}" data-open-thread="${pid}" data-thread-author="" data-thread-content="" data-thread-time="" data-thread-replies="[]">${lbl}</button>`;
            }
          }
          showToast('话题回复已发送并同步三端');
          broadcast('messenger', 'thread_reply', `回复话题：${content.slice(0, 14)}`, { parent_id: pid, message: data.message });
        }
      });
    }

    // ---- V3 Engine 2: Cloud Docs Auto-Outline + Slash `/` Menu + Persistent Yellow Comment Highlight Anchors ----
    const wysEl = document.getElementById('doc-wysiwyg');
    if (wysEl) {
      const outlineList = document.getElementById('doc-outline-list');
      function rebuildOutline() {
        if (!outlineList) return;
        const headings = [...wysEl.querySelectorAll('h2, h3')];
        outlineList.innerHTML = headings.map((h, i) => {
          h.id = `doc-h-${i}`;
          return `<a class="doc-outline-item ${h.tagName.toLowerCase()}" href="#doc-h-${i}">${escHtml(h.innerText)}</a>`;
        }).join('') || '<div style="font-size:12px;color:var(--fs-text-3);padding:4px 8px">添加 H2/H3 标题自动生成目录</div>';
      }
      function applyCommentHighlights() {
        let quotes = [];
        try { quotes = JSON.parse(wysEl.dataset.commentQuotes || '[]'); } catch (_) {}
        quotes.forEach((q) => {
          const clean = String(q || '').trim();
          if (clean.length < 3 || wysEl.innerHTML.includes(`data-cmt-quote="${escHtml(clean)}"`)) return;
          const idx = wysEl.innerHTML.indexOf(clean);
          if (idx > -1) {
            wysEl.innerHTML = wysEl.innerHTML.slice(0, idx)
              + `<mark class="doc-cmt-mark" data-cmt-quote="${escHtml(clean)}">${clean}</mark>`
              + wysEl.innerHTML.slice(idx + clean.length);
          }
        });
      }
      applyCommentHighlights();
      rebuildOutline();

      wysEl.addEventListener('click', (e) => {
        const mk = e.target.closest('mark.doc-cmt-mark');
        if (mk) {
          const q = mk.dataset.cmtQuote;
          const card = document.querySelector(`[data-cmt-card-quote="${CSS.escape(q)}"]`);
          if (card) {
            card.scrollIntoView({ behavior: 'smooth', block: 'center' });
            card.classList.add('fs-live-new');
            setTimeout(() => card.classList.remove('fs-live-new'), 1400);
          }
        }
      });

      const slashMenu = document.getElementById('doc-slash-menu');
      if (slashMenu) {
        wysEl.addEventListener('keyup', (e) => {
          if (e.key === '/') {
            const sel = window.getSelection();
            const r = sel && sel.rangeCount ? sel.getRangeAt(0).getBoundingClientRect() : wysEl.getBoundingClientRect();
            slashMenu.style.left = `${Math.max(16, Math.min(window.innerWidth - 240, r.left || 360))}px`;
            slashMenu.style.top = `${Math.max(60, Math.min(window.innerHeight - 220, (r.bottom || 260) + 6))}px`;
            slashMenu.classList.add('open');
          } else if (e.key === 'Escape') {
            slashMenu.classList.remove('open');
          }
          rebuildOutline();
        });
        document.addEventListener('click', (e) => {
          if (!slashMenu.contains(e.target) && e.target !== wysEl) slashMenu.classList.remove('open');
        });
        slashMenu.querySelectorAll('[data-slash-insert]').forEach((opt) => {
          opt.addEventListener('mousedown', (e) => {
            e.preventDefault();
            slashMenu.classList.remove('open');
            const kind = opt.dataset.slashInsert;
            const node = document.createElement(kind === 'h2' ? 'h2' : kind === 'h3' ? 'h3' : kind === 'hr' ? 'hr' : 'div');
            if (kind === 'h2') node.textContent = '新章节标题';
            else if (kind === 'h3') node.textContent = '小节标题';
            else if (kind === 'callout') { node.className = 'fs-callout'; node.textContent = '高亮提示：通过 / 斜杠命令插入的核心结论…'; }
            else if (kind === 'todo') { node.className = 'fs-todo-line'; node.innerHTML = '<span class="fs-todo-box"></span><span>待办事项：补充行动项</span>'; }
            wysEl.appendChild(node);
            rebuildOutline();
            node.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
          });
        });
      }
    }

    // ---- V3 Engine 3: Interactive Feishu Bitable (多维表格) ----
    const btRoot = document.getElementById('bitable-root');
    if (btRoot) {
      const docId = btRoot.dataset.docId;
      const docTitle = btRoot.dataset.docTitle;
      const tbody = document.getElementById('bitable-tbody');

      function collectBitableRows() {
        const rows = [];
        tbody?.querySelectorAll('[data-bt-row]').forEach((tr) => {
          rows.push({
            id: tr.dataset.btRow,
            objective: tr.querySelector('[data-bt-field="objective"]')?.value || '',
            kr: tr.querySelector('[data-bt-field="kr"]')?.value || '',
            owner: tr.querySelector('[data-bt-field="owner"]')?.value || '林知夏',
            status: tr.querySelector('[data-bt-field="status"]')?.value || '进行中',
            priority: tr.querySelector('[data-bt-priority]')?.textContent?.trim() || 'P1',
            progress: Math.max(0, Math.min(100, Number(tr.querySelector('[data-bt-field="progress"]')?.value || 0))),
            due: tr.querySelector('[data-bt-field="due"]')?.value || '2026-12-15',
          });
        });
        return rows;
      }

      async function saveBitable() {
        const rows = collectBitableRows();
        const payload = JSON.stringify({ kind: 'bitable', rows });
        const { ok, data } = await postJSON(`/api/docs/${docId}`, { title: docTitle, content: payload });
        if (ok) {
          showToast('多维表格已保存并无刷新同步三端');
          const st = document.getElementById('doc-save-status');
          if (st) st.textContent = `已保存 ${data.updated_str} · 三端实时同步`;
          broadcast('docs', 'edit_doc', `更新多维表格《${docTitle.slice(0, 12)}》`, { doc_id: docId });
        }
      }

      btRoot.addEventListener('change', (e) => {
        const sel = e.target.closest('.bt-status-sel');
        if (sel) {
          const val = sel.value;
          sel.className = `bt-status-sel ${val === '已完成' ? 'done' : val === '风险中' ? 'risk' : 'doing'}`;
          const row = sel.closest('[data-bt-row]');
          if (row) row.dataset.btStatus = val;
          saveBitable();
        }
        const pr = e.target.closest('[data-bt-field="progress"]');
        if (pr) {
          const bar = pr.closest('td, div')?.querySelector('.bt-prog-bar span');
          if (bar) bar.style.width = `${Math.max(0, Math.min(100, Number(pr.value || 0)))}%`;
          saveBitable();
        }
      });

      document.getElementById('bt-save-btn')?.addEventListener('click', saveBitable);
      document.getElementById('bt-add-row')?.addEventListener('click', () => {
        if (!tbody) return;
        const rid = `okr-${Date.now().toString(36)}`;
        const tr = document.createElement('tr');
        tr.dataset.btRow = rid;
        tr.dataset.btStatus = '进行中';
        tr.className = 'fs-live-new';
        tr.innerHTML = `
          <td><input class="bt-cell-inp" data-bt-field="objective" value="O3 · 新增重点目标"></td>
          <td><input class="bt-cell-inp" data-bt-field="kr" value="新增关键结果（点击直接编辑）"></td>
          <td><input class="bt-cell-inp" data-bt-field="owner" value="林知夏"></td>
          <td><select class="bt-status-sel doing" data-bt-field="status"><option value="进行中" selected>进行中</option><option value="已完成">已完成</option><option value="风险中">风险中</option></select></td>
          <td><span class="fs-tag orange" data-bt-priority>P1</span></td>
          <td style="white-space:nowrap"><div class="bt-prog-cell"><span class="bt-prog-bar"><span style="width:20%"></span></span><input type="number" min="0" max="100" class="bt-cell-inp" data-bt-field="progress" value="20" style="width:38px;padding:1px 2px;text-align:right"><span>%</span></div></td>
          <td><input class="bt-cell-inp" data-bt-field="due" value="2026-12-18" style="font-size:12px;color:var(--fs-text-3)"></td>`;
        tbody.appendChild(tr);
        saveBitable();
      });

      btRoot.querySelectorAll('[data-bt-filter]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const want = btn.dataset.btFilter;
          btRoot.querySelectorAll('[data-bt-filter]').forEach((b) => b.classList.toggle('primary', b === btn));
          tbody?.querySelectorAll('[data-bt-row]').forEach((r) => {
            r.style.display = (want === '全部' || r.dataset.btStatus === want) ? '' : 'none';
          });
        });
      });
    }

    // ---- V3 Engine 4: Docs Home New Dropdown + List/Grid View Toggle ----
    const newDropBtn = document.getElementById('docs-new-drop-btn');
    const newDropMenu = document.getElementById('docs-new-drop-menu');
    if (newDropBtn && newDropMenu) {
      newDropBtn.addEventListener('click', (e) => { e.stopPropagation(); newDropMenu.classList.toggle('open'); });
      document.addEventListener('click', (e) => { if (!newDropMenu.contains(e.target) && e.target !== newDropBtn) newDropMenu.classList.remove('open'); });
    }
    document.querySelectorAll('[data-new-doc-type]').forEach((btn) => {
      btn.addEventListener('click', () => {
        newDropMenu?.classList.remove('open');
        const sel = document.getElementById('new-doc-type-sel');
        if (sel) sel.value = btn.dataset.newDocType;
        document.getElementById('new-doc-modal')?.classList.add('open');
      });
    });
    const listBtn = document.getElementById('docs-view-list-btn');
    const gridBtn = document.getElementById('docs-view-grid-btn');
    const listView = document.getElementById('docs-list-view');
    const gridView = document.getElementById('docs-grid-view');
    if (listBtn && gridBtn && listView && gridView) {
      listBtn.addEventListener('click', () => { listView.style.display = ''; gridView.style.display = 'none'; listBtn.classList.add('primary'); gridBtn.classList.remove('primary'); });
      gridBtn.addEventListener('click', () => { listView.style.display = 'none'; gridView.style.display = 'grid'; gridBtn.classList.add('primary'); listBtn.classList.remove('primary'); });
    }

    // ---- V3 Engine 5: Calendar Split-View Busy/Free Timeline Preview ----
    const calModal = document.getElementById('cal-create-modal');
    if (calModal && calModal.dataset.allEvents) {
      let allEvs = [];
      try { allEvs = JSON.parse(calModal.dataset.allEvents || '[]'); } catch (_) {}
      const daySel = document.getElementById('cal-new-day');
      const startInp = document.getElementById('cal-new-start');
      const endInp = document.getElementById('cal-new-end');
      const existBox = document.getElementById('cal-busy-existing');
      const prevBox = document.getElementById('cal-busy-preview');
      const titleBox = document.getElementById('cal-busy-day-title');
      const conflictTag = document.getElementById('cal-conflict-tag');

      function updateBusyPreview() {
        if (!daySel || !startInp || !endInp || !existBox || !prevBox) return;
        const day = daySel.value;
        const sh = Number(startInp.value || 13);
        const eh = Math.max(sh + 0.5, Number(endInp.value || sh + 1));
        if (titleBox) titleBox.textContent = `${day} 忙闲时间轴`;
        const dayEvs = allEvs.filter((ev) => ev.day_str === day);
        existBox.innerHTML = dayEvs.map((ev) => {
          const top = Math.max(0, (ev.start_hour - 8) * 28);
          const h = Math.max(20, (ev.end_hour - ev.start_hour) * 28 - 2);
          return `<div class="cal-busy-ev" style="top:${top}px;height:${h}px;background:${ev.color}">${escHtml(ev.title)}</div>`;
        }).join('');
        const pTop = Math.max(0, (sh - 8) * 28);
        const pH = Math.max(22, (eh - sh) * 28 - 2);
        prevBox.style.top = `${pTop}px`;
        prevBox.style.height = `${pH}px`;
        const conflict = dayEvs.some((ev) => sh < ev.end_hour && eh > ev.start_hour);
        if (conflictTag) {
          conflictTag.className = `fs-tag ${conflict ? 'red' : 'green'}`;
          conflictTag.textContent = conflict ? '存在时间冲突' : '无冲突 · 可预约';
        }
      }
      [daySel, startInp, endInp].forEach((el) => el?.addEventListener('input', updateBusyPreview));
      daySel?.addEventListener('change', updateBusyPreview);
      updateBusyPreview();
    }

    // ---- V3 Engine 6: Task Right Detail Drawer ----
    const tdDrawer = document.getElementById('task-detail-drawer');
    const tdForm = document.getElementById('task-detail-form');
    if (tdDrawer && tdForm) {
      document.querySelectorAll('[data-open-task-detail]').forEach((row) => {
        row.addEventListener('click', () => {
          try {
            const t = JSON.parse(row.dataset.openTaskDetail || '{}');
            document.getElementById('td-id').value = t.id || '';
            document.getElementById('td-title').value = t.title || '';
            document.getElementById('td-priority').value = t.priority || 'P1';
            document.getElementById('td-status').value = t.status || 'todo';
            document.getElementById('td-due').value = t.due_date || '2026-12-12';
            document.getElementById('td-desc').value = t.description || '';
            tdDrawer.classList.add('open');
          } catch (_) {}
        });
      });
      document.getElementById('task-detail-close')?.addEventListener('click', () => tdDrawer.classList.remove('open'));
      tdForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(tdForm);
        const tid = fd.get('id');
        const { ok } = await postJSON(`/api/tasks/${tid}`, {
          title: fd.get('title'), priority: fd.get('priority'),
          status: fd.get('status'), due_date: fd.get('due_date'), description: fd.get('description'),
        });
        if (ok) { broadcast('tasks', 'edit_task', `更新任务「${fd.get('title')}」`); location.reload(); }
      });
    }

    // ---- V3 Engine 7: Video Meetings & Feishu Mail & Mobile Universe Design Sheets ----
    // Top-right + dropdown menu on Mobile & Bottom 6th Tab "更多" Sheet
    const moreTabBtn = document.getElementById('fm-more-tab-btn');
    const moreSheetBg = document.getElementById('fm-more-sheet-bg');
    if (moreTabBtn && moreSheetBg) {
      const wasMoreActive = moreTabBtn.classList.contains('active');
      const bnav = moreTabBtn.closest('.fm-bnav');
      moreTabBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        const open = moreSheetBg.classList.toggle('open');
        moreTabBtn.classList.toggle('active', open || wasMoreActive);
        bnav?.classList.toggle('more-open', open);
      });
      moreSheetBg.addEventListener('click', (e) => {
        if (e.target === moreSheetBg) {
          moreSheetBg.classList.remove('open');
          bnav?.classList.remove('more-open');
          if (!wasMoreActive) moreTabBtn.classList.remove('active');
        }
      });
    }

    // Mobile Message Bubble Tap Action Sheet (#fm-msg-action-sheet)
    const msgActionSheet = document.getElementById('fm-msg-action-sheet');
    let tappedMsgEl = null;
    if (msgActionSheet) {
      document.addEventListener('click', (e) => {
        if (e.target.closest('[data-react-msg], [data-open-thread], a, button:not([data-tap-msg-bubble])')) return;
        const bub = e.target.closest('[data-tap-msg-bubble]');
        if (!bub) return;
        const msgRow = bub.closest('.fm-msg');
        if (!msgRow) return;
        tappedMsgEl = msgRow;
        const prev = document.getElementById('fm-ma-preview');
        if (prev) prev.textContent = `${msgRow.dataset.msgAuthor || ''}：${msgRow.dataset.msgContent || ''}`;
        const recBtn = document.getElementById('fm-ma-recall-btn');
        if (recBtn) recBtn.style.display = msgRow.dataset.msgMine === '1' ? '' : 'none';
        msgActionSheet.classList.add('open');
      });
      msgActionSheet.querySelectorAll('[data-ma-emoji]').forEach((eb) => {
        eb.addEventListener('click', async () => {
          if (!tappedMsgEl) return;
          const mid = tappedMsgEl.dataset.msgId;
          const emoji = eb.dataset.maEmoji;
          msgActionSheet.classList.remove('open');
          const { ok, data } = await postJSON(`/api/messages/${mid}/react`, { emoji });
          if (ok && data.reactions) {
            const rrow = document.querySelector(`[data-react-row="${mid}"]`);
            if (rrow) {
              rrow.innerHTML = Object.entries(data.reactions).map(([em, cnt]) =>
                `<button type="button" class="fm-ib-pill" data-react-msg="${mid}" data-emoji="${escHtml(em)}">${escHtml(em)} <span>${cnt}</span></button>`
              ).join('');
            }
            broadcast('messenger', 'react', `回应 ${emoji}`, { msg_id: mid, reactions: data.reactions });
          }
        });
      });
      document.getElementById('fm-ma-thread-btn')?.addEventListener('click', () => {
        if (!tappedMsgEl || !threadDrawer) return;
        msgActionSheet.classList.remove('open');
        const pid = tappedMsgEl.dataset.msgId;
        if (!threadStore.has(pid)) {
          try { threadStore.set(pid, JSON.parse(tappedMsgEl.dataset.msgReplies || '[]')); } catch (_) { threadStore.set(pid, []); }
        }
        if (threadParentIdInp) threadParentIdInp.value = pid;
        if (threadParentBox) {
          threadParentBox.innerHTML = `<div style="font-size:11.5px;color:var(--fs-text-3);margin-bottom:4px"><strong>${escHtml(tappedMsgEl.dataset.msgAuthor)}</strong> · ${escHtml(tappedMsgEl.dataset.msgTime)}</div>
            <div style="line-height:1.5">${escHtml(tappedMsgEl.dataset.msgContent)}</div>`;
        }
        threadDrawer.classList.add('open');
        renderThreadList(pid);
        threadForm?.querySelector('input[name="content"]')?.focus();
      });
      document.getElementById('fm-ma-reply-btn')?.addEventListener('click', () => {
        if (!tappedMsgEl) return;
        msgActionSheet.classList.remove('open');
        replyToId = tappedMsgEl.dataset.msgId;
        if (replyChip && replyChipTxt) {
          replyChipTxt.textContent = `回复 ${tappedMsgEl.dataset.msgAuthor}：${(tappedMsgEl.dataset.msgContent || '').slice(0, 48)}`;
          replyChip.classList.add('open');
        }
        document.getElementById('fm-chat-input')?.focus();
      });
      document.getElementById('fm-ma-pin-btn')?.addEventListener('click', async () => {
        if (!tappedMsgEl) return;
        msgActionSheet.classList.remove('open');
        const mid = tappedMsgEl.dataset.msgId;
        const { ok, data } = await postJSON(`/api/messages/${mid}/pin`);
        if (ok) {
          showToast(data.is_pinned ? '已置顶到群公告栏' : '已取消置顶');
          broadcast('messenger', 'pin_msg', data.is_pinned ? '置顶消息' : '取消置顶');
          location.reload();
        }
      });
      document.getElementById('fm-ma-recall-btn')?.addEventListener('click', async () => {
        if (!tappedMsgEl) return;
        msgActionSheet.classList.remove('open');
        const mid = tappedMsgEl.dataset.msgId;
        const { ok, data } = await postJSON(`/api/messages/${mid}/recall`);
        if (ok) {
          const b = tappedMsgEl.querySelector('.fm-bubble, .im-card');
          if (b) b.outerHTML = `<div class="im-recalled">${escHtml(data.content)}</div>`;
          showToast('消息已撤回');
          broadcast('messenger', 'recall_msg', '撤回消息', { msg_id: mid, content: data.content });
        }
      });
    }

    document.getElementById('fm-expand-input-btn')?.addEventListener('click', () => {
      const inp = document.getElementById('fm-chat-input');
      if (inp) { inp.focus(); showToast('已聚焦全宽编辑，支持 @提及 与富文本'); }
    });

    // Doubao Work AI Assistant (/m/doubao)
    const doubaoForm = document.getElementById('fm-doubao-form');
    const doubaoInput = document.getElementById('fm-doubao-input');
    const doubaoLive = document.getElementById('fm-doubao-live');
    const doubaoPrompts = document.getElementById('fm-doubao-prompts');
    async function sendDoubaoPrompt(promptText) {
      const txt = String(promptText || '').trim();
      if (!txt || !doubaoLive) return;
      if (doubaoPrompts) doubaoPrompts.style.display = 'none';
      const { ok, data } = await postJSON('/api/doubao/ask', { prompt: txt });
      if (ok && data.user_message && data.ai_message) {
        [data.user_message, data.ai_message].forEach((m) => {
          const node = document.createElement('div');
          node.className = 'fm-msg fs-live-new';
          node.innerHTML = `${avatarMarkup(m, 34, 12)}
            <div class="fm-msg-col">
              <div class="fm-msg-sender"><span>${escHtml(m.sender_name)}</span></div>
              <div class="fm-bubble">${escHtml(m.content)}</div>
            </div>`;
          doubaoLive.appendChild(node);
        });
        const stream = document.getElementById('fm-doubao-stream');
        if (stream) stream.scrollTop = stream.scrollHeight;
      }
    }
    if (doubaoForm && doubaoInput) {
      doubaoForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const val = doubaoInput.value.trim();
        if (!val) {
          if (doubaoPrompts) doubaoPrompts.style.display = doubaoPrompts.style.display === 'none' ? 'flex' : 'none';
          return;
        }
        doubaoInput.value = '';
        await sendDoubaoPrompt(val);
      });
      document.querySelectorAll('[data-doubao-prompt]').forEach((b) => {
        b.addEventListener('click', () => sendDoubaoPrompt(b.dataset.doubaoPrompt));
      });
      document.querySelectorAll('[data-doubao-toggle-prompts]').forEach((b) => {
        b.addEventListener('click', () => {
          if (doubaoPrompts) doubaoPrompts.style.display = doubaoPrompts.style.display === 'none' ? 'flex' : 'none';
        });
      });
      document.querySelectorAll('[data-doubao-mode-cycle]').forEach((b) => {
        b.addEventListener('click', () => {
          const lbl = document.getElementById('fm-db-confirm-lbl');
          if (!lbl) return;
          lbl.textContent = lbl.textContent === '按需确认' ? '自动执行' : '按需确认';
          showToast(`已切换为「${lbl.textContent}」模式`);
        });
      });
      document.querySelectorAll('[data-pick-doubao-proj]').forEach((b) => {
        b.addEventListener('click', () => {
          const title = b.dataset.pickDoubaoProj || '';
          const lbl = document.getElementById('fm-db-proj-lbl');
          if (lbl) lbl.textContent = title.slice(0, 7) + '…';
          document.getElementById('fm-doubao-proj-sheet')?.classList.remove('open');
          showToast(`已关联项目文档《${title.slice(0, 12)}》`);
        });
      });
      document.getElementById('fm-doubao-new-btn')?.addEventListener('click', () => {
        if (doubaoLive) doubaoLive.innerHTML = '';
        if (doubaoPrompts) doubaoPrompts.style.display = 'flex';
        doubaoInput.focus();
      });
      document.getElementById('fm-doubao-mute-btn')?.addEventListener('click', () => {
        showToast('已切换豆包工作语音播报状态');
      });
    }

    // Bitable Hero Collapse Toggle (/m/bitable)
    const btHeroToggle = document.getElementById('fm-bt-hero-toggle');
    const btHeroBody = document.getElementById('fm-bt-hero-body');
    if (btHeroToggle && btHeroBody) {
      btHeroToggle.addEventListener('click', () => {
        const hidden = btHeroBody.style.display === 'none';
        btHeroBody.style.display = hidden ? '' : 'none';
        btHeroToggle.style.transform = hidden ? '' : 'rotate(180deg)';
      });
    }

    const plusBtn = document.getElementById('fm-plus-btn');
    const plusBg = document.getElementById('fm-plus-backdrop');
    if (plusBtn && plusBg) {
      plusBtn.addEventListener('click', (e) => { e.stopPropagation(); plusBg.classList.toggle('open'); });
      plusBg.addEventListener('click', (e) => {
        if (e.target === plusBg || e.target.closest('[data-open-modal]')) plusBg.classList.remove('open');
      });
    }
    document.querySelectorAll('[data-create-bitable-quick]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        plusBg?.classList.remove('open');
        const { ok, data } = await postJSON('/api/docs', { title: '星辰专项协同多维表格', doc_type: 'sheet' });
        if (ok && data.doc_id) location.href = `/m/docs/${data.doc_id}`;
      });
    });

    // Generic Mobile Bottom Sheets (.fm-sheet-bg)
    document.addEventListener('click', (e) => {
      const openSheetBtn = e.target.closest('[data-open-sheet]');
      if (openSheetBtn) {
        document.getElementById('fm-left-drawer-bg')?.classList.remove('open');
        document.getElementById('fm-plus-backdrop')?.classList.remove('open');
        const sh = document.getElementById(openSheetBtn.dataset.openSheet);
        if (sh) sh.classList.add('open');
        return;
      }
      if (e.target.classList?.contains('fm-sheet-bg') || e.target.closest('[data-close-sheet]')) {
        const bg = e.target.classList?.contains('fm-sheet-bg') ? e.target : e.target.closest('.fm-sheet-bg');
        bg?.classList.remove('open');
      }
    });

    // Mobile Full-Screen Search Page (/m/search)
    const mSearchInput = document.getElementById('fm-page-search-input');
    const mSearchResults = document.getElementById('fm-page-search-results');
    const mSearchDefault = document.getElementById('fm-search-default-pane');
    let mSearchScope = 'all';
    async function runMobilePageSearch() {
      if (!mSearchInput || !mSearchResults) return;
      const q = mSearchInput.value.trim();
      if (!q) {
        mSearchResults.style.display = 'none';
        if (mSearchDefault) mSearchDefault.style.display = '';
        return;
      }
      const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
      const d = await res.json();
      let html = '';
      if ((mSearchScope === 'all' || mSearchScope === 'docs') && d.docs?.length) {
        html += '<div style="font-size:11.5px;color:#8f959e;margin:4px 0 6px;font-weight:600">云文档</div>';
        html += d.docs.map((x) => `<a href="/m/docs/${escHtml(x.id)}" style="display:block;padding:8px 6px;border-bottom:1px solid #eff0f1;font-size:14px">${escHtml(x.title)} <span style="font-size:11.5px;color:#8f959e">· ${escHtml(x.folder)}</span></a>`).join('');
      }
      if ((mSearchScope === 'all' || mSearchScope === 'messages') && d.messages?.length) {
        html += '<div style="font-size:11.5px;color:#8f959e;margin:10px 0 6px;font-weight:600">消息记录</div>';
        html += d.messages.map((x) => `<a href="/m/chat/${x.conversation_id}" style="display:block;padding:8px 6px;border-bottom:1px solid #eff0f1;font-size:13.5px"><strong>${escHtml(x.conv_name)}</strong>：${escHtml(x.content.slice(0, 46))}</a>`).join('');
      }
      if ((mSearchScope === 'all' || mSearchScope === 'tasks') && d.tasks?.length) {
        html += '<div style="font-size:11.5px;color:#8f959e;margin:10px 0 6px;font-weight:600">任务</div>';
        html += d.tasks.map((x) => `<a href="/m/tasks" style="display:block;padding:8px 6px;border-bottom:1px solid #eff0f1;font-size:13.5px">${escHtml(x.title)}</a>`).join('');
      }
      if ((mSearchScope === 'all' || mSearchScope === 'users') && d.users?.length) {
        html += '<div style="font-size:11.5px;color:#8f959e;margin:10px 0 6px;font-weight:600">联系人</div>';
        html += d.users.map((x) => `<a href="/m/contacts" style="display:block;padding:8px 6px;font-size:13.5px">${escHtml(x.name)} · <span style="color:#8f959e">${escHtml(x.department)}</span></a>`).join('');
      }
      mSearchResults.innerHTML = html || '<div style="padding:18px;text-align:center;color:#8f959e;font-size:13px">未找到相关结果</div>';
      mSearchResults.style.display = 'block';
    }
    if (mSearchInput) {
      mSearchInput.addEventListener('input', runMobilePageSearch);
      document.querySelectorAll('[data-quick-kw]').forEach((chip) => {
        chip.addEventListener('click', () => { mSearchInput.value = chip.dataset.quickKw; runMobilePageSearch(); });
      });
      document.querySelectorAll('[data-search-scope]').forEach((pill) => {
        pill.addEventListener('click', () => {
          document.querySelectorAll('[data-search-scope]').forEach((p) => p.classList.toggle('active', p === pill));
          mSearchScope = pill.dataset.searchScope || 'all';
          runMobilePageSearch();
        });
      });
      if (mSearchInput.value.trim()) runMobilePageSearch();
    }

    // Mobile Chat Composer Two-Row Toolbar & + Panel
    const fmChatInp = document.getElementById('fm-chat-input');
    const fmSendBtn = document.getElementById('fm-send-btn');
    const fmPlusToggle = document.getElementById('fm-chat-plus-toggle');
    const fmPlusPanel = document.getElementById('fm-chat-plus-panel');
    if (fmChatInp && fmSendBtn) {
      const syncSendReady = () => fmSendBtn.classList.toggle('ready', fmChatInp.value.trim().length > 0);
      fmChatInp.addEventListener('input', syncSendReady);
      msgForm?.addEventListener('submit', () => setTimeout(syncSendReady, 30));
    }
    if (fmPlusToggle && fmPlusPanel) {
      fmPlusToggle.addEventListener('click', () => {
        const open = fmPlusPanel.classList.toggle('open');
        fmPlusToggle.classList.toggle('active', open);
      });
    }
    document.querySelectorAll('[data-insert-chat-text]').forEach((b) => {
      b.addEventListener('click', () => {
        if (!fmChatInp) return;
        fmChatInp.value += b.dataset.insertChatText;
        fmChatInp.dispatchEvent(new Event('input'));
        fmChatInp.focus();
      });
    });
    document.querySelectorAll('[data-voice-hint]').forEach((b) => {
      b.addEventListener('click', () => showToast('语音输入已就绪，点击输入框可直接转文字'));
    });
    document.querySelectorAll('[data-share-doc-mobile]').forEach((b) => {
      b.addEventListener('click', async () => {
        const { ok } = await postJSON(`/api/docs/${b.dataset.shareDocMobile}/share`, { conversation_id: Number(b.dataset.shareConv || 1) });
        if (ok) {
          showToast('已发送云文档卡片');
          broadcast('docs', 'share_doc', '分享云文档到会话');
          location.reload();
        }
      });
    });

    // Mobile Calendar Event Detail & RSVP Sheet
    document.querySelectorAll('[data-open-ev-sheet]').forEach((blk) => {
      blk.addEventListener('click', () => {
        try {
          const ev = JSON.parse(blk.dataset.openEvSheet || '{}');
          document.getElementById('fm-ev-title').textContent = ev.title || '';
          document.getElementById('fm-ev-meta').textContent = `${ev.time || ''} · ${ev.location || ''} · 组织者：${ev.organizer || ''}`;
          document.getElementById('fm-ev-desc').textContent = ev.desc || '请确认参会状态，变更将同步至全端日历。';
          ['fm-rsvp-accept', 'fm-rsvp-tentative', 'fm-rsvp-decline'].forEach((id) => {
            const btn = document.getElementById(id);
            if (btn) btn.dataset.evId = ev.id;
          });
          document.getElementById('fm-ev-detail-sheet')?.classList.add('open');
        } catch (_) {}
      });
    });

    // Mobile Contacts Colleague Profile Sheet
    document.querySelectorAll('[data-open-profile]').forEach((row) => {
      row.addEventListener('click', () => {
        try {
          const u = JSON.parse(row.dataset.openProfile || '{}');
          document.getElementById('fp-avatar').innerHTML = avatarMarkup(u, 56, 18);
          document.getElementById('fp-name').textContent = u.name || '';
          document.getElementById('fp-status').textContent = u.status_text || '在线';
          document.getElementById('fp-en').textContent = u.en_name || '';
          document.getElementById('fp-dept').textContent = `星辰研究院 · ${u.dept || ''}`;
          document.getElementById('fp-title').textContent = u.title || '';
          document.getElementById('fp-email').textContent = u.email || '';
          const dmBtn = document.getElementById('fp-dm-btn');
          if (dmBtn) {
            dmBtn.style.display = u.is_self ? 'none' : '';
            dmBtn.onclick = async () => {
              const { ok, data } = await postJSON('/api/conversations', { kind: 'dm', target_uid: Number(u.uid) });
              if (ok) location.href = `/m/chat/${data.conversation_id}`;
            };
          }
          document.getElementById('fm-profile-sheet')?.classList.add('open');
        } catch (_) {}
      });
    });

    // Video Meetings: Create + Join + Live Control Room Overlay
    const liveRoom = document.getElementById('fm-live-room');
    let vcTimerInt = null;
    let vcNeedsReload = false;
    function openLiveMeetingRoom(m, createdFresh = false) {
      if (!liveRoom) { location.reload(); return; }
      if (createdFresh) vcNeedsReload = true;
      liveRoom.dataset.activeMeetingId = m.id || m.meeting_id || '';
      document.getElementById('vc-room-title').textContent = m.title || '视频会议';
      document.getElementById('vc-room-code').textContent = m.code || '';
      document.querySelectorAll('.fs-modal-bg.open').forEach((el) => el.classList.remove('open'));
      liveRoom.classList.add('open');
      let sec = 8;
      clearInterval(vcTimerInt);
      vcTimerInt = setInterval(() => {
        sec += 1;
        const tEl = document.getElementById('vc-room-timer');
        if (tEl) tEl.textContent = `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;
      }, 1000);
    }
    const meetForm = document.getElementById('new-meeting-form');
    if (meetForm) {
      meetForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const title = meetForm.querySelector('[name="title"]').value.trim();
        const { ok, data } = await postJSON('/api/meetings', { title });
        if (ok) {
          showToast(`已发起视频会议 ${data.code}`);
          broadcast('meetings', 'create_meeting', `发起会议 ${data.code}`);
          if (SURFACE === 'mobile' && liveRoom) {
            openLiveMeetingRoom({ id: data.meeting_id, code: data.code, title: data.title || title }, true);
          } else {
            location.reload();
          }
        }
      });
    }
    const joinMeetForm = document.getElementById('join-meeting-form');
    if (joinMeetForm) {
      joinMeetForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const code = joinMeetForm.querySelector('[name="code"]').value.trim();
        const { ok, data } = await postJSON('/api/meetings/join', { code });
        if (ok && data.meeting) openLiveMeetingRoom(data.meeting, true);
        else showToast(data?.error || '会议号不存在');
      });
    }
    document.querySelectorAll('[data-join-meeting-id]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const { ok, data } = await postJSON('/api/meetings/join', { meeting_id: Number(btn.dataset.joinMeetingId) });
        if (ok && data.meeting) openLiveMeetingRoom(data.meeting, false);
      });
    });
    if (liveRoom) {
      let micOn = true;
      let camOn = false;
      let shareOn = false;
      document.getElementById('vc-toggle-mic')?.addEventListener('click', (e) => {
        micOn = !micOn;
        e.currentTarget.textContent = micOn ? '静音' : '取消静音';
        e.currentTarget.style.background = micOn ? '#2a2e37' : '#f54a45';
        const st = document.getElementById('vc-my-state');
        if (st) { st.textContent = micOn ? '麦克风已开启' : '已静音'; st.style.color = micOn ? '#34c724' : '#f54a45'; }
      });
      document.getElementById('vc-toggle-cam')?.addEventListener('click', (e) => {
        camOn = !camOn;
        e.currentTarget.textContent = camOn ? '关闭视频' : '开启视频';
        e.currentTarget.style.background = camOn ? '#3370ff' : '#2a2e37';
      });
      document.getElementById('vc-toggle-share')?.addEventListener('click', (e) => {
        shareOn = !shareOn;
        e.currentTarget.textContent = shareOn ? '停止共享' : '共享屏幕';
        e.currentTarget.style.background = shareOn ? '#1d4ed8' : '#2a2e37';
        const sb = document.getElementById('vc-share-banner');
        if (sb) sb.style.display = shareOn ? 'block' : 'none';
      });
      document.getElementById('vc-room-minimize')?.addEventListener('click', () => {
        clearInterval(vcTimerInt);
        liveRoom.classList.remove('open');
        if (vcNeedsReload) location.reload();
      });
      document.getElementById('vc-end-btn')?.addEventListener('click', async () => {
        clearInterval(vcTimerInt);
        const mid = liveRoom.dataset.activeMeetingId;
        if (mid) await postJSON(`/api/meetings/${mid}/end`);
        showToast('会议已结束');
        location.reload();
      });
    }

    // Feishu Mail: Compose + Reader Sheet + Star + Read/Unread Toggle + Quick Reply
    const mailForm = document.getElementById('compose-mail-form');
    if (mailForm) {
      mailForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(mailForm);
        const { ok } = await postJSON('/api/mail/send', {
          recipient: fd.get('recipient'), subject: fd.get('subject'), body: fd.get('body'),
        });
        if (ok) {
          showToast('邮件已发送');
          broadcast('mail', 'send_mail', `发送邮件「${fd.get('subject')}」`);
          const prefix = SURFACE === 'desktop' ? '/desktop' : SURFACE === 'mobile' ? '/m' : '';
          location.href = `${prefix}/mail?folder=sent`;
        }
      });
    }
    document.querySelectorAll('[data-read-mail]').forEach((a) => {
      a.addEventListener('click', () => fetch(`/api/mail/${a.dataset.readMail}/read`, { method: 'POST' }).catch(() => {}));
    });

    let activeMailObj = null;
    function setMailRowUnreadUI(mid, isUnread, unreadTotal) {
      const dot = document.querySelector(`[data-mail-dot="${mid}"]`);
      if (dot) dot.style.display = isUnread ? 'inline-block' : 'none';
      const subj = document.querySelector(`[data-mail-subj="${mid}"]`);
      if (subj) subj.style.fontWeight = isUnread ? '600' : '500';
      const cnt = document.getElementById('fm-mail-unread-cnt');
      if (cnt && typeof unreadTotal === 'number') cnt.textContent = unreadTotal > 0 ? `(${unreadTotal})` : '';
    }
    document.querySelectorAll('[data-mail-row]').forEach((row) => {
      row.addEventListener('click', async () => {
        try {
          const m = JSON.parse(row.dataset.mailPayload || '{}');
          activeMailObj = m;
          document.getElementById('mr-subject').textContent = m.subject || '';
          document.getElementById('mr-sender').textContent = `${m.sender_name || ''} <${m.sender_email || ''}>`;
          document.getElementById('mr-recipient').textContent = m.recipient_email || '';
          document.getElementById('mr-time').textContent = m.time_str || '';
          document.getElementById('mr-body').textContent = m.body || '';
          if (m.is_unread) {
            const { ok, data } = await postJSON(`/api/mail/${m.id}/read`, { is_unread: false });
            if (ok) {
              m.is_unread = 0;
              row.dataset.mailPayload = JSON.stringify(m);
              setMailRowUnreadUI(m.id, false, data.unread_mails);
            }
          }
          const tBtn = document.getElementById('mr-toggle-unread-btn');
          if (tBtn) tBtn.textContent = m.is_unread ? '标为已读' : '标为未读';
          const sBtn = document.getElementById('mr-star-btn');
          if (sBtn) sBtn.textContent = m.is_starred ? '★ 已星标' : '☆ 星标';
          document.getElementById('fm-mail-reader-sheet')?.classList.add('open');
        } catch (_) {}
      });
    });
    document.getElementById('mr-toggle-unread-btn')?.addEventListener('click', async (e) => {
      if (!activeMailObj) return;
      const { ok, data } = await postJSON(`/api/mail/${activeMailObj.id}/read`, { toggle: true });
      if (ok) {
        activeMailObj.is_unread = data.is_unread ? 1 : 0;
        const row = document.querySelector(`[data-mail-row="${activeMailObj.id}"]`);
        if (row) row.dataset.mailPayload = JSON.stringify(activeMailObj);
        setMailRowUnreadUI(activeMailObj.id, data.is_unread, data.unread_mails);
        e.currentTarget.textContent = data.is_unread ? '标为已读' : '标为未读';
        showToast(data.is_unread ? '已标为未读' : '已标为已读');
      }
    });
    async function toggleStarMail(mid) {
      const { ok, data } = await postJSON(`/api/mail/${mid}/star`);
      if (ok) {
        showToast(data.is_starred ? '已添加星标' : '已取消星标');
        const btn = document.querySelector(`[data-star-mail="${mid}"]`);
        if (btn) {
          btn.dataset.starred = data.is_starred ? '1' : '0';
          const path = btn.querySelector('path');
          if (path) {
            path.setAttribute('fill', data.is_starred ? '#FFAA00' : 'none');
            path.setAttribute('stroke', data.is_starred ? '#FFAA00' : 'currentColor');
          }
        }
        if (activeMailObj && Number(activeMailObj.id) === Number(mid)) {
          activeMailObj.is_starred = data.is_starred ? 1 : 0;
          const sBtn = document.getElementById('mr-star-btn');
          if (sBtn) sBtn.textContent = data.is_starred ? '★ 已星标' : '☆ 星标';
        }
      }
    }
    document.querySelectorAll('[data-star-mail]').forEach((b) => {
      b.addEventListener('click', (e) => { e.stopPropagation(); toggleStarMail(b.dataset.starMail); });
    });
    document.getElementById('mr-star-btn')?.addEventListener('click', () => {
      if (activeMailObj) toggleStarMail(activeMailObj.id);
    });
    document.getElementById('mr-reply-btn')?.addEventListener('click', () => {
      if (!activeMailObj) return;
      document.getElementById('fm-mail-reader-sheet')?.classList.remove('open');
      const rec = document.getElementById('mc-recipient');
      const sub = document.getElementById('mc-subject');
      if (rec) rec.value = activeMailObj.sender_email || 'zhoumingyuan@starlab.ai';
      if (sub) sub.value = activeMailObj.subject?.startsWith('Re:') ? activeMailObj.subject : `Re: ${activeMailObj.subject || ''}`;
      document.getElementById('m-mail-modal')?.classList.add('open');
      document.getElementById('mc-body')?.focus();
    });
  });
})();
