(() => {
  const actions = document.querySelector('#u-session-actions');
  const menu = document.querySelector('#account-menu');
  if (menu && actions && !menu.querySelector('[data-logout]')) {
    menu.append(actions.content.cloneNode(true));
    menu.querySelector('[data-logout]').addEventListener('click', async () => {
      const response = await fetch('/api/chat/session/logout', {method:'POST'});
      if (!response.ok) return;
      if (location.pathname.startsWith('/message/') || document.querySelector('.u-tabs [href$="/saved/"]')) {
        location.replace('/search/');
      } else location.reload();
    });
  }
  document.querySelector('[data-adjust-search]')?.addEventListener('click', () => {
    document.querySelector('.rd-search input[type=search]').select();
  });
  if (document.querySelector('.u-signed-out')) {
    document.addEventListener('click', event => {
      if (!event.target.closest('[data-user],[data-action],[data-comment],[data-discover],[data-reply],[data-pref]')) return;
      event.stopImmediatePropagation();
      document.querySelector('#u-signed-out').showModal();
    }, true);
  }
})();
