(() => {
  const find = selector => document.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  const search = find('#tv-search');
  const input = find('#tv-search input');
  const results = find('#tv-results');
  let sequence = 0;
  const help=find('.hub.help input');
  if (help) help.oninput=()=>all('.hub.help details').forEach(topic=>topic.hidden=!topic.textContent.toLowerCase().includes(help.value.toLowerCase()));
  const access = find('#tv-login');
  if (access) {
    document.body.append(access);
    const title=access.querySelector('h2');
    const signup=access.querySelector('[data-signup]');
    signup.onclick=()=>{
      title.textContent=signup.textContent;
      signup.textContent=title.textContent==='Log in'?'Sign up':'Log in';
      signup.previousSibling.textContent=title.textContent==='Log in'?'Do not have an account? ':'Already have an account? ';
    };
    access.querySelectorAll('[data-method]').forEach(button=>button.onclick=()=>{
      title.textContent=(signup.textContent==='Sign up'?'Log in':'Sign up')+' with '+button.dataset.method;
      access.querySelector('p').textContent='Sign in to continue.';
    });
    access.addEventListener('close',()=>{title.textContent='Log in';signup.textContent='Sign up';signup.previousSibling.textContent='Do not have an account? ';access.querySelector('p').textContent='or'});
  }
  const email = find('#ua-access');
  if (access && email) {
    const providers = access.querySelector('.access-main');
    const signedIn = find('#ua-signed-in');
    const accountButton = find('#tv-account [data-login]');
    if (signedIn && accountButton) {
      const logout = signedIn.content.firstElementChild.cloneNode(true);
      accountButton.replaceWith(logout);
      logout.onclick = async () => {
        await fetch('/api/wave2-a/logout',{method:'POST'});
        location.reload();
      };
    }
    function back() {
      access.querySelector('.ua-email')?.remove();
      providers.hidden = false;
    }
    access.addEventListener('close', back);
    access.querySelector('[data-method="Email"]').onclick = () => {
      const form = email.content.firstElementChild.cloneNode(true);
      providers.hidden = true;
      providers.after(form);
      form.querySelector('[data-access-back]').onclick = back;
      const visibility = form.querySelector('[data-visibility]');
      if (visibility) visibility.onclick = () => {
        const field = form.elements.password;
        const reveal = field.type === 'password';
        field.type = reveal ? 'text' : 'password';
        visibility.setAttribute('aria-pressed', String(reveal));
        visibility.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
      };
      form.querySelector('[data-recovery]').onclick = () => {
        form.querySelector('[role=alert]').textContent = 'Password recovery is unavailable offline.';
      };
      form.onsubmit = async event => {
        event.preventDefault();
        const alert = form.querySelector('[role=alert]');
        if (form.elements.username.value.trim() !== 'demo_trader') {
          form.elements.password.value = '';
          alert.textContent = 'Invalid username or password';
          return;
        }
        const response = await fetch(form.action,{method:'POST',body:new FormData(form)});
        form.elements.password.value = '';
        if (response.ok) location.reload();
        else alert.textContent = 'Invalid username or password';
      };
      form.elements.username.focus();
    };
  }
  if (access && location.pathname.startsWith('/accounts/signin') && document.body.dataset.signed!=='1') access.showModal();
  async function populate() {
    const current = ++sequence;
    const tab = find('.tv-tabs .chosen').textContent;
    const category = find('.tv-filters .chosen').textContent;
    find('.tv-filters').hidden = tab !== 'Symbols';
    const params = new URLSearchParams({q:input.value,tab:tab === 'More' ? 'News' : tab,category});
    const data = await (await fetch('/api/home/search?' + params)).json();
    if (current !== sequence) return;
    results.replaceChildren();
    for (const row of data) {
      const link = document.createElement('a');
      link.href = row.href;
      if (row.image) {
        const image = new Image();
        image.src = row.image;
        image.alt = '';
        link.append(image);
      }
      const title = document.createElement('b');
      title.textContent = row.title;
      const summary = document.createElement('span');
      summary.textContent = tab === 'Symbols' ? row.description : row.author;
      link.append(title, summary);
      results.append(link);
    }
    if (!data.length) {
      const empty = document.createElement('p');
      empty.textContent = 'No matches found';
      results.append(empty);
    }
    results.scrollTop = 0;
  }
  function openSearch() {
    search.showModal();
    input.focus();
    populate();
  }
  if (search) {
    all('.tv-find,[data-open-search]').forEach(button => button.onclick = openSearch);
    input.oninput = populate;
    input.onkeydown = event => {
      if (event.key === 'Enter') results.querySelector('a')?.click();
      if (event.key === 'ArrowDown') results.querySelector('a')?.focus();
    };
    search.querySelector('[data-clear]').onclick = () => {input.value = '';input.focus();populate()};
    search.onclick = event => {if (event.target === search) search.close()};
    all('.tv-tabs button,.tv-filters button').forEach(button => button.onclick = () => {
      button.parentElement.querySelector('.chosen').classList.remove('chosen');
      button.classList.add('chosen');
      populate();
    });
  }
  function toggleNav(button,open) {
    button.setAttribute('aria-expanded',String(open));
    button.nextElementSibling.hidden=!open;
    if (!open) button.nextElementSibling.querySelectorAll('[data-nav]').forEach(child=>toggleNav(child,false));
    if (open && button.closest('.tv-entry')) {
      const panel=button.nextElementSibling;
      panel.style.top='0';
      panel.style.top=Math.min(0,innerHeight-panel.getBoundingClientRect().bottom-12)+'px';
      panel.classList.toggle('tv-reverse',button.getBoundingClientRect().right+panel.offsetWidth>innerWidth);
    }
  }
  all('[data-nav]').forEach(button=>{
    const container=button.parentElement;
    const open=()=>{
      container.parentElement.querySelectorAll(':scope > * > [data-nav]').forEach(sibling=>toggleNav(sibling,sibling===button));
    };
    container.onmouseenter=open;
    container.onmouseleave=()=>{if(!container.contains(document.activeElement))toggleNav(button,false)};
    container.onfocusout=event=>{if(!container.contains(event.relatedTarget))toggleNav(button,false)};
    button.onclick=open;
    button.onkeydown=event=>{if(event.key==='ArrowDown'){event.preventDefault();open();button.nextElementSibling.querySelector('a,button')?.focus()}};
  });
  const closeMenus = () => {
    all('.tv-actions .tv-pop').forEach(menu => menu.hidden = true);
    all('.tv-navitem>[data-nav]').forEach(button=>toggleNav(button,false));
  };
  document.addEventListener('keydown', event => {
    if (search && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();openSearch();
    }
    if (event.key === 'Escape') closeMenus();
  });
  document.addEventListener('click', event => {
    if (!event.target.closest('.tv-actions,.tv-navitem')) closeMenus();
  });
  all('[data-popup]').forEach(button => button.onclick = () => {
    const menu = document.getElementById(button.dataset.popup);
    const shown = !menu.hidden;
    closeMenus();menu.hidden = shown;
  });
  all('[data-close]').forEach(button => button.onclick = () => button.closest('dialog').close());
  all('[data-login]').forEach(button => button.onclick = () => {closeMenus();find('#tv-login').showModal()});
  all('[data-back]').forEach(button => button.onclick = () => {
    if (document.referrer.startsWith(location.origin+'/')) history.back();else location.assign('/');
  });
  const save = async (name,value) => {
    await fetch('/api/home/preferences',{method:'POST',body:new URLSearchParams({name,value})});
    closeMenus();
  };
  all('[data-lang]').forEach(button => button.onclick = async () => {
    await save('language',button.dataset.lang);
    find('[data-popup=tv-languages] span').textContent = button.dataset.lang;
  });
  all('[data-footer-lang]').forEach(button=>button.onclick=event=>{
    event.stopPropagation();window.scrollTo(0,0);find('[data-popup=tv-languages]').click();
  });
  all('[data-theme-switch]').forEach(button => button.onclick = async () => {
    const root = document.documentElement;
    const theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    await save('theme',theme);root.dataset.theme = theme;
    button.querySelector('input').checked = theme === 'dark';
  });
  all('[data-boost]').forEach(button => button.onclick = async () => {
    if (document.body.dataset.signed!=='1') {access.showModal();return;}
    const id = button.dataset.boost;
    const row = await (await fetch('/api/home/boost/'+id,{method:'POST'})).json();
    all(`[data-boost="${id}"]`).forEach(match => {
      match.setAttribute('aria-pressed',String(!!row.boosted));
      match.querySelector('span').textContent = row.total;
    });
  });
  all('.tv-carousel').forEach(carousel => {
    const track = carousel.querySelector('.tv-cards');
    const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{
      entry.target.inert=!entry.isIntersecting;
      entry.target.style.visibility=entry.isIntersecting?'visible':'hidden';
    }),{root:track});
    Array.from(track.children).forEach(card=>observer.observe(card));
    const step = () => track.firstElementChild.offsetWidth + 48;
    const prev = carousel.firstElementChild, next = carousel.lastElementChild;
    next.onclick = () => track.scrollBy({left:step(),behavior:'smooth'});
    prev.onclick = () => track.scrollBy({left:-step(),behavior:'smooth'});
    track.onscroll = () => {
      prev.hidden = track.scrollLeft < 2;
      next.hidden = track.scrollLeft + track.clientWidth >= track.scrollWidth - 2;
    };
    carousel.parentElement.querySelectorAll('.tv-sort button').forEach((tab,index) => {
      tab.onclick = () => {
        tab.parentElement.querySelector('.chosen').classList.remove('chosen');
        tab.classList.add('chosen');
        [...track.children].sort((left,right) => index ? right.dataset.score-left.dataset.score : left.dataset.order-right.dataset.order).forEach(card=>track.append(card));
        track.scrollLeft = 0;
      };
    });
  });
  all('dialog[data-start]').forEach(dialog => dialog === search ? openSearch() : dialog.showModal());
})();
