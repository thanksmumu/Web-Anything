(() => {
  const select = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const signed = select('[data-wb-signed]')?.dataset.wbSigned === '1';
  const panel = select('.cc-panel');
  if (panel) {
    const show = name => {
      const routes = {Ideas:'/ideas/', Indicators:'/scripts/', Contests:'/community-competitions/'};
      if (routes[name]) return location.assign(routes[name]);
      panel.hidden = false;
      panel.classList.remove('collapsed');
      all('[data-channel]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.channel === name)));
      const view = ['Recommended','Notifications','Following','Discussions'].includes(name) ? name : 'login';
      all('[data-channel-view]').forEach(content => content.hidden = content.dataset.channelView !== view);
      select('[data-channel-view="login"] b').textContent = name;
    };
    select('[data-tool="Community"]').onclick = () => show('Recommended');
    select('[data-tool="Notifications"]').onclick = () => show('Notifications');
    all('[data-channel]').forEach(button => button.onclick = () => show(button.dataset.channel));
    select('[data-dismiss]').onclick = () => panel.hidden = true;
    select('[data-collapse]').onclick = () => panel.classList.toggle('collapsed');
    select('[data-split]').onclick = () => panel.classList.toggle('split');
    select('[data-chart-type]').onclick = () => {
      select('#cc-data-types').hidePopover();
      select('[data-tool="type"]').click();
    };
    all('[data-order]').forEach(button => button.onclick = () => {
      if (!signed) return select('[data-tool="trade"]').click();
      const dialog = select('#wb-dialog');
      const title = document.createElement('h2');
      title.textContent = button.dataset.order + ' ' + select('.wb-ticker').textContent;
      const brokers = document.createElement('a');
      brokers.href = '/brokers/';
      brokers.textContent = 'Connect broker';
      select('#wb-dialog-body').replaceChildren(title,brokers);
      dialog.showModal();
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !select('dialog[open]')) panel.hidden = true;
    });
  }

  const tools = select('.cc-tools');
  if (tools) {
    const search = tools.querySelector('input[type=search]');
    const filters = tools.querySelector('details');
    const cards = all('.wb-contest-grid details');
    const patterns = {Crypto:/crypto|bitcoin|btc|ethusd/i, Forex:/forex|currenc|eurusd/i, Stocks:/stock|equit/i, Futures:/futures/i};
    function filter() {
      const status = tools.querySelector('input[name=status]:checked').value;
      const assets = all('.cc-tools input[type=checkbox]:checked').map(input => input.value);
      for (const card of cards) {
        const text = card.textContent;
        card.hidden = (status !== 'All' && card.dataset.status !== status) ||
          !text.toLowerCase().includes(search.value.trim().toLowerCase()) ||
          (assets.length && !text.includes('All symbols') && !assets.some(asset => patterns[asset].test(text)));
      }
      select('[data-contest-empty]').hidden = cards.some(card => !card.hidden);
    }
    select('[data-contest-search]').onclick = () => {
      search.hidden = !search.hidden;
      if (search.hidden) search.value = ''; else search.focus();
      filter();
    };
    tools.oninput = filter;
    document.addEventListener('click', event => { if (!filters.contains(event.target)) filters.open = false; });
  }

  const thread = select('.cc-thread');
  if (!thread) return;
  const key = select('[data-reply]').dataset.reply;
  const groups = [];
  for (const reply of thread.children) {
    if (!reply.classList.contains('nested') || !groups.length) groups.push([]);
    groups.at(-1).push(reply);
  }
  let limit = 10;
  const more = select('[data-more-replies]');
  function render() {
    const rows = groups.flat();
    rows.forEach((reply, index) => reply.hidden = index >= limit);
    thread.replaceChildren(...rows);
    if (more) {
      more.hidden = limit >= rows.length;
      more.textContent = Math.max(0,rows.length-limit) + ' more replies';
    }
  }
  if (more) more.onclick = () => { limit += 10; render(); };
  all('[data-sort-replies]').forEach(button => button.onclick = () => {
    all('[data-sort-replies]').forEach(option => option.setAttribute('aria-pressed', String(option === button)));
    groups.sort((first,second) => button.dataset.sortReplies === 'Popular' ?
      second[0].dataset.score - first[0].dataset.score : first[0].dataset.rank - second[0].dataset.rank);
    render();
  });
  all('[data-react]').forEach(button => button.onclick = async () => {
    if (!signed) return;
    const result = await fetch(`/api/wave2-c/replies/${key}/${button.dataset.react}/boost`,{method:'POST'});
    if (!result.ok) return;
    const {boosted} = await result.json();
    button.setAttribute('aria-pressed', String(boosted));
    const row = button.closest('article');
    button.querySelector('span').textContent = Number(row.dataset.score) + Number(boosted);
  });
  all('[data-reply-link]').forEach(button => button.onclick = async () => {
    const link = new URL(location.href);
    link.hash = button.dataset.replyLink;
    try { await navigator.clipboard.writeText(link.href); button.textContent = 'Copied'; }
    catch { location.hash = link.hash; }
  });
  if (location.hash.startsWith('#reply-')) {
    limit = Math.max(limit, Number(location.hash.slice(7)) || 10);
    render();
    document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }
  all('[data-social],[data-topic]').forEach(button => button.onclick = async () => {
    const dialog = select('#wb-dialog');
    const body = select('#wb-dialog-body');
    const title = document.createElement('h2');
    title.textContent = button.dataset.social || button.dataset.topic;
    body.replaceChildren(title);
    dialog.showModal();
    if (button.dataset.social) {
      body.append('This link opens an external website.');
      return;
    }
    const result = await fetch('/api/wave2-c/topics?tag='+encodeURIComponent(button.dataset.topic));
    for (const post of await result.json()) {
      const link = document.createElement('a');
      link.className = 'wb-list';
      link.href = post.href;
      link.textContent = post.title;
      body.append(link);
    }
  });
})();
