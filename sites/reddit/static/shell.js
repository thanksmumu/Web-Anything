(() => {
  const find = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const send = async (path, body) => {
    const response = await fetch(`/api/${path}`, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body), keepalive: true
    });
    if (!response.ok) throw new Error(response.statusText);
    return response.json();
  };
  let timer;
  function toast(message) {
    const output = find('#shell-toast');
    output.hidden = false;
    output.textContent = message;
    clearTimeout(timer);
    timer = setTimeout(() => output.hidden = true, 2400);
  }
  function dismiss() {
    all('.rd-popup').forEach(menu => menu.hidden = true);
    all('[data-menu][aria-expanded=true]').forEach(button => button.setAttribute('aria-expanded', 'false'));
  }
  const search = find('.rd-search input[type=search]');
  if (document.body.hasAttribute('data-guest')) {
    document.addEventListener('click', event => {
      if (!event.target.closest('[data-pref],[data-action],[data-discover],[data-community-action],[data-comment],[data-reply],[data-choice],[data-dialog="custom-dialog"]')) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      location.assign('/login/');
    }, true);
  }
  const clearQuery = find('[data-clear-query]');
  if (clearQuery) {
    search.addEventListener('input', () => clearQuery.hidden = !search.value);
    clearQuery.onclick = () => {
      search.value = '';
      search.focus();
      search.dispatchEvent(new Event('input', {bubbles:true}));
    };
  }
  const topics = find('.ds-topic-strip .ds-tabs');
  if (topics) {
    const previous = find('[data-advance="-1"]');
    const next = find('[data-advance="1"]');
    const updateArrows = () => {
      previous.hidden = topics.scrollLeft < 2;
      next.hidden = topics.scrollLeft + topics.clientWidth >= topics.scrollWidth - 2;
    };
    for (const arrow of [previous, next]) arrow.onclick = () => topics.scrollBy({left:Number(arrow.dataset.advance) * (topics.clientWidth - 96), behavior:'smooth'});
    topics.addEventListener('scroll', updateArrows);
    window.addEventListener('resize', updateArrows);
    const selected = topics.querySelector('.selected');
    if (selected) topics.scrollLeft = selected.offsetLeft - topics.clientWidth / 2;
    updateArrows();
  }
  for (const field of all('.mail [maxlength]')) field.addEventListener('input',()=>field.nextElementSibling.textContent=`${field.value.length}/${field.maxLength}`);
  for (const button of all('[data-discover]')) button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      const {joined} = await send('r/community', {name:button.dataset.discover,action:'join'});
      for (const item of all('[data-discover]')) if (item.dataset.discover === button.dataset.discover) {
        item.textContent = joined ? '已加入' : '加入';
        item.setAttribute('aria-pressed', String(joined));
      }
    } finally {button.disabled = false;}
  });
  for (const image of all('.rd-media .picture')) {
    const size = () => {
      if (image.naturalWidth && image.naturalWidth < 385) {
        const stage = image.closest('.rd-media');
        stage.style.maxWidth = `${image.naturalWidth*1.8}px`;
        stage.style.maxHeight = `${image.naturalHeight*1.8}px`;
      }
    };
    if (image.complete) size(); else image.addEventListener('load', size);
  }
  if (location.hash === '#comments') {
    find('#comments, [data-comments], .comments, .comment-tree')?.scrollIntoView();
  }
  function suggest() {
    dismiss();
    const term = search.value.trim().toLowerCase();
    find('.rd-suggestions').hidden = false;
    all('.rd-suggestions [data-result]').forEach(result => result.hidden = !result.textContent.toLowerCase().includes(term));
    find('.rd-suggestions button span').textContent = term ? `搜索“${search.value.trim()}”` : '搜索 Reddit';
  }
  search?.addEventListener('focus', suggest);
  search?.addEventListener('input', suggest);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      dismiss();
      if (document.activeElement === search) search.blur();
    }
  });
  async function act(control, article) {
    const action = control.dataset.action;
    const result = await send('feed', {action, id:article.dataset.id});
    if (action === 'join') {
      all('.rd-post').filter(row => row.dataset.community === article.dataset.community).forEach(row => {
        const button = row.querySelector('.rd-join');
        button.textContent = result.joined ? '已加入' : '加入';
        button.setAttribute('aria-pressed', String(!!result.joined));
      });
      if (result.joined) {
        const inbox = find('.rd-actions [href="/notifications"]');
        const badge = inbox.querySelector('.rd-count') || inbox.appendChild(document.createElement('span'));
        badge.className = 'rd-count';
        badge.textContent = Number(badge.textContent) + 1;
      }
      toast(`${result.joined ? '已加入' : '已退出'} r/${article.dataset.community}`);
    } else if (['upvote','downvote'].includes(action)) {
      const group = control.closest('.rd-vote');
      group.dataset.vote = result.vote;
      const total = result.score + result.vote;
      group.querySelector('span').textContent = total >= 10000 ? (total / 10000).toFixed(1) + '万' : total || (article.classList.contains('promoted') ? '投票' : 0);
      group.querySelector('[data-action=upvote]').setAttribute('aria-pressed',result.vote === 1);
      group.querySelector('[data-action=downvote]').setAttribute('aria-pressed',result.vote === -1);
    } else if (action === 'hidden') {
      article.remove();
      toast(result.hidden ? '已隐藏帖子' : '已取消隐藏');
    } else {
      const labels = {saved:['保存','取消保存'],followed:['关注帖子','取消关注帖子'],awarded:['奖励','撤销奖励']};
      control.querySelector('span').textContent = labels[action][result[action]];
      toast(`已${labels[action][1-result[action]]}`);
    }
  }
  document.addEventListener('click', async event => {
    const target = event.target;
    const control = target.closest('a,button');
    const article = target.closest('.rd-post');
    if (target.closest('.rd-search') && !control?.hasAttribute('data-remove-scope')) return;
    const menu = control?.dataset.menu && document.getElementById(control.dataset.menu);
    const opening = menu?.hidden;
    dismiss();
    if (!control) {
      if (article && !target.closest('dialog')) article.querySelector('.rd-title').click();
      return;
    }
    const data = control.dataset;
    try {
      if ('logout' in data) {
        await send('chat/session/logout', {});
        location.replace('/');
      } else if (menu && opening) {
        menu.hidden = false;
        control.setAttribute('aria-expanded','true');
        if (menu.getBoundingClientRect().bottom > innerHeight) menu.scrollIntoView({block:'nearest'});
      } else if ('rail' in data) {
        const value = document.body.dataset.sidebar === 'collapsed' || (innerWidth <= 760 && document.body.dataset.sidebar !== 'expanded') ? 'expanded' : 'collapsed';
        document.body.dataset.sidebar = value;
        find('.rd-rail-toggle').setAttribute('aria-label', `${value==='collapsed'?'展开':'折叠'}“导航”`);
        if (!document.body.hasAttribute('data-guest')) await send('preferences',{name:'sidebar',value});
      } else if (data.pref) {
        await send('preferences', {name:data.pref, value:data.value});
        if (data.pref === 'theme') {
          document.documentElement.dataset.theme = data.value;
          for (const button of all('[data-pref=theme]')) button.dataset.value = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        } else {
          find('.rd-home').className = `rd-home ${data.value}`;
          find('[data-menu=view-menu] use').setAttribute('href', `#reddit-${data.value}`);
        }
      } else if ('removeScope' in data) {
        control.remove();
        find('.rd-search input[name=community]')?.remove();
        search.placeholder = '搜索 Reddit';
        search.focus();
      } else if (data.action && article) {
        await act(control,article);
      } else if ('clear' in data) {
        await send('feed',{action:'clear'});
        find('.rd-recent').remove();
      } else if ('copy' in data) {
        await navigator.clipboard.writeText(article.querySelector('.rd-title').href);
        toast('链接已复制');
      } else if (data.dialog) {
        const dialog = document.getElementById(data.dialog);
        if (article) dialog.dataset.id = article.dataset.id;
        dialog.showModal();
      } else if ('dismiss' in data) {
        control.closest('dialog').close();
      } else if (data.read) {
        event.preventDefault();
        await send('notifications/read',{id:data.read === 'all' ? null : data.read});
        if (control.href) location.assign(control.href);
        else location.reload();
      } else if (data.visit && !document.body.hasAttribute('data-guest') && !article?.classList.contains('promoted')) {
        await send('feed',{action:'recent',id:data.visit});
      }
    } catch {
      toast('操作失败，请重试');
    }
  });
  find('#custom-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const form = new FormData(event.target);
    const communities = form.getAll('community');
    const name = form.get('name').trim();
    if (!name || !communities.length) {
      const field = event.target.querySelector(name ? '[name=community]' : '[name=name]');
      field.setCustomValidity(name ? '请选择社区' : '请输入名称');
      field.reportValidity();
      field.setCustomValidity('');
      return;
    }
    const result = await send('custom-feeds',{name, communities});
    location.assign(`/?feed=${result.id}`);
  });
  find('#report-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const dialog = event.target.closest('dialog');
    const id = dialog.dataset.id;
    const reason = new FormData(event.target).get('reason');
    await send('feed',{action:'report', id, reason});
    all('.rd-post').find(row => row.dataset.id === id)?.remove();
    dialog.close();
    toast('举报已提交');
  });
})();
