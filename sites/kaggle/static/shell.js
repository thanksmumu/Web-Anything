(() => {
  const byId = id => document.getElementById(id);
  const body = document.body;
  const query = byId('kg-query');
  const search = byId('kg-search');
  const trigger = byId('kg-search-trigger');
  let popup;
  let requestIndex = 0;

  async function post(endpoint, data) {
    const response = await fetch(`/api/home/${endpoint}`, {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
    });
    if (!response.ok) throw new Error(response.statusText);
    return response.json();
  }

  function preference(name, value) {
    return post('preferences', {name, value});
  }

  function closePopup() {
    if (!popup) return;
    byId(popup.dataset.popup).hidden = true;
    popup.setAttribute('aria-expanded', 'false');
    popup = null;
  }

  function setRail(value) {
    body.classList.toggle('kg-rail',value);
    body.classList.toggle('kg-open',!value);
    if (innerWidth > 1100) preference('rail',value);
  }

  async function results() {
    const index = ++requestIndex;
    const term = query.value.trim();
    const output = byId('kg-results');
    byId('kg-suggestions').hidden = !!term;
    output.replaceChildren();
    if (!term) return;
    const response = await fetch('/api/home/search?q=' + encodeURIComponent(term));
    const rows = await response.json();
    if (index !== requestIndex) return;
    const heading = document.createElement('h3');
    heading.textContent = rows.length ? 'Search results' : 'No results found';
    output.append(heading);
    for (const row of rows) {
      const link = document.createElement('a');
      link.className = 'kg-result';
      link.href = row.href;
      link.textContent = row.title;
      const category = document.createElement('small');
      category.textContent = row.href.split('/')[1].replace(/^c$/,'competitions');
      link.append(category);
      output.append(link);
    }
  }

  function openSearch() {
    closePopup();
    search.hidden = false;
    query.value = trigger.value;
    trigger.value = '';
    query.focus();
    results();
  }
  trigger.addEventListener('focus',openSearch);
  trigger.addEventListener('input',openSearch);
  query.addEventListener('input',results);
  byId('kg-search-form').addEventListener('submit',event => {
    event.preventDefault();
    results();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      closePopup();
      search.hidden = true;
      if (innerWidth < 840) body.classList.remove('kg-open');
    }
    if (event.key === '/' && !event.target.closest('input, textarea, [contenteditable]')) {
      event.preventDefault();
      openSearch();
    }
  });

  document.addEventListener('click', async event => {
    const button = event.target.closest('button');
    const previous = popup;
    if (!event.target.closest('.kg-popup')) closePopup();
    if (innerWidth < 840 && !event.target.closest('.kg-sidebar,[data-nav]')) body.classList.remove('kg-open');
    if (!button) return;
    const data = button.dataset;
    if (data.popup && previous !== button) {
      popup = button;
      byId(data.popup).hidden = false;
      button.setAttribute('aria-expanded','true');
    } else if (data.group) {
      if (body.classList.contains('kg-rail') || innerWidth <= 1100) setRail(false);
      const panel = byId(`kg-${data.group}`);
      panel.hidden = !panel.hidden;
      button.setAttribute('aria-expanded', String(!panel.hidden));
      if (data.group === 'work') button.setAttribute('aria-label', `${panel.hidden ? 'Expand' : 'Collapse'} Your Work`);
    } else if (data.nav !== undefined) {
      setRail(innerWidth <= 1100 ? body.classList.contains('kg-open') : !body.classList.contains('kg-rail'));
    } else if (data.boundary) {
      closePopup();
      const dialog = byId('kg-boundary');
      dialog.querySelector('h2').textContent = data.boundary;
      const destinations = {
        'Benchmarks Application Form': 'Google Forms · docs.google.com/forms · Kaggle Benchmarks Resource Grant Program',
        'Competitions Application Form': 'Google Forms · services.google.com/fb/forms/kaggle-research-grants-application/ · Kaggle Competitions Research Grant Program'
      };
      dialog.querySelector('p').textContent = destinations[data.boundary] || 'This service requires a connection to Kaggle.';
      dialog.showModal();
    } else if (data.exitSearch !== undefined) {
      search.hidden = true;
    } else if (data.query) {
      query.value = data.query;
      query.focus();
      results();
    } else if (button.id === 'kg-consent') {
      await preference('cookies',false);
      byId('kg-cookies').remove();
    } else if (button.id === 'kg-stats-toggle') {
      const stats = byId('kg-stats');
      await preference('stats',stats.hidden);
      stats.hidden = !stats.hidden;
      button.textContent = stats.hidden ? 'Show stats' : 'Hide stats';
    } else if (button.id === 'kg-dismiss') {
      await preference('focus',false);
      byId('kg-focus').remove();
    } else if (data.save) {
      const result = await post('bookmarks',{href:data.save});
      const saved = byId('kg-saved');
      saved.querySelector('p')?.remove();
      if (result.saved) {
        const article = button.closest('article');
        const link = document.createElement('a');
        link.className = 'kg-recent';
        link.href = data.save;
        const label = document.createElement('span');
        label.textContent = article.querySelector('h3').textContent;
        const image = document.createElement('img');
        image.src = article.querySelector('.host').src;
        image.width = image.height = 20;
        link.append(image,label);
        saved.prepend(link);
      } else {
        saved.querySelector(`a[href="${data.save}"]`)?.remove();
        if (!saved.children.length) {
          const empty = document.createElement('p');
          empty.textContent = 'No bookmarks yet';
          saved.append(empty);
        }
      }
      button.lastChild.textContent = result.saved ? 'Remove bookmark' : 'Bookmark';
      closePopup();
    } else if (data.copy) {
      await navigator.clipboard.writeText(new URL(data.copy,location.origin).href);
      button.lastChild.textContent = 'Link copied';
      setTimeout(() => {button.lastChild.textContent = 'Copy link';closePopup();},800);
    }
  });
})();
