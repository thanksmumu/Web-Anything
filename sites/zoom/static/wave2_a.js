(() => {
  const one = (selector, root = document) => root.querySelector(selector);
  const all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const post = async (url, fields) => {
    const response = await fetch(url, { method: 'POST', body: fields instanceof FormData ? fields : new URLSearchParams(fields) });
    if (!response.ok) throw new Error('保存失败');
    return response.json();
  };
  const preference = (name, value) => post('/api/workplace/choice', { name, value });
  const create = (tag, text) => {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
  };
  for (const dialog of all('dialog:not(#welcome)')) {
    dialog.addEventListener('click', event => {
      if (event.target === dialog) {
        const rect = dialog.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
      }
    });
  }
  for (const trigger of all('[data-dialog]')) trigger.onclick = () => {
    trigger.closest('dialog')?.close();
    one('#' + trigger.dataset.dialog).showModal();
  };
  if (one('#join-form')) {
    const quick = one('.quick');
    const support = create('button', '支持');
    support.dataset.open = 'support';
    quick.prepend(support);
    const form = one('#join-form');
    const field = form.elements.confno;
    const clean = value => value.trim().replace(/[ -]/g, '');
    field.oninput = () => {
      const number = clean(field.value);
      one('.join-submit').disabled = !/^(?:\d{9,11}|[A-Za-z][A-Za-z0-9._-]{4,39})$/.test(number);
    };
    field.oninput();
    form.elements.browser.onchange = event => preference('browser', Number(event.target.checked));
    for (const joinForm of [form, one('#sip-form')]) joinForm.onsubmit = event => {
      event.preventDefault();
      const code = joinForm.elements.confno.value.trim();
      location.assign('/wc/meeting/' + encodeURIComponent(/^\d/.test(code) ? clean(code) : code) + '?preview=1');
    };
  }
  if (one('#test-join')) {
    one('#test-join').onclick = event => {
      one('#test-error').hidden = false;
      event.target.disabled = true;
      setTimeout(() => { event.target.disabled = false; }, 1300);
    };
    const form = one('#feedback-form');
    form.oninput = () => {
      one('output', form).textContent = form.elements.feedback.value.length;
      one('.primary', form).disabled = !form.elements.rating.value;
    };
    form.onsubmit = async event => {
      event.preventDefault();
      await post('/api/join/feedback', new FormData(form));
      form.reset();
      one('#feedback').close();
    };
  }
  if (one('#launch-app')) {
    one('#launch-app').onclick = () => one('#launch-prompt').showModal();
    one('#launch-language').onchange = async event => {
      await preference(event.target.dataset.choice, event.target.value);
      location.reload();
    };
  }
  if (one('.wa-stage')) {
    const api = '/api/join/session/' + document.body.dataset.code;
    const panels = all('.wa-stage aside');
    const showPanel = panel => {
      for (const item of panels) item.hidden = item !== panel || !item.hidden;
    };
    one('#leave-room').onclick = () => one('#leave-choice').showModal();
    for (const control of all('[data-act]')) control.onclick = async () => {
      const action = control.dataset.act;
      const panel = panels.find(item => item.id === action);
      if (panel) {
        showPanel(panel);
        if (action === 'messages') one('#messages input').focus();
        return;
      }
      const result = await post(api, { action });
      if (['end','leave'].includes(action)) return location.assign('/meeting');
      if (action === 'summary') {
        one('#companion p').textContent = result.summary;
        return;
      }
      control.setAttribute('aria-pressed', String(Boolean(result[action])));
      one('span:last-child', control).textContent = result[action] ? control.dataset.on : control.dataset.off;
      const status = one('#' + action);
      if (status) status.hidden = !result[action];
    };
    one('#messages form').onsubmit = async event => {
      event.preventDefault();
      const input = event.target.elements.message;
      const message = input.value.trim();
      if (!message) return;
      await post(api, {action:'send', message});
      const history = one('#messages section');
      history.append(create('b', one('#people p').textContent.replace('（我）','')), create('p', message));
      history.scrollTop = history.scrollHeight;
      input.value = '';
    };
  }
  if (one('.workspace')) {
    const product = document.body.dataset.product;
    const intro = one('#welcome');
    if (intro) {
      intro.showModal();
      if (product !== 'docs') one('.primary', intro).focus();
      const dismiss = async () => {
        await preference(product, 0);
        intro.close();
        const promo = one('.trial-pop');
        if (promo) promo.hidden = false;
      };
      intro.oncancel = event => { event.preventDefault(); dismiss(); };
      for (const close of all('[data-welcome]')) close.onclick = dismiss;
    }
    for (const button of all('[data-dismiss-wa]')) button.onclick = async () => {
      await preference(button.dataset.dismissWa, 0);
      button.closest('section').hidden = true;
    };
    if (one('#trial-toggle')) one('#trial-toggle').onclick = () => {
      one('.trial-pop').hidden = !one('.trial-pop').hidden;
    };
    if (one('#fold-nav')) one('#fold-nav').onclick = () => document.body.classList.toggle('folded');
    const search = one('.file-search');
    const kind = one('#file-kind');
    let filter = document.body.dataset.view || 'recent';
    if (product==='docs') {
      const gallery = one('#create');
      const term = one('input',gallery);
      let category='all';
      function filterTemplates(){
        for(const tile of all('[data-template]',gallery))tile.hidden=(category!=='all' && tile.dataset.new!==category)||!tile.textContent.toLowerCase().includes(term.value.toLowerCase());
        for(const button of all('[data-gallery]',gallery))button.ariaPressed=String(category===button.dataset.gallery);
        one('p',gallery).hidden=!!one('[data-template]:not([hidden])',gallery);
      }
      term.oninput=filterTemplates;
      for(const button of all('[data-gallery]',gallery))button.onclick=()=>{category=button.dataset.gallery;filterTemplates()};
      for(const button of all('[data-dialog=templates]'))button.onclick=()=>gallery.showModal();
      filterTemplates();
      if(location.hash==='#templates'&&!intro)gallery.showModal();
    }
    const refreshFiles = () => {
      let count = 0;
      for (const row of all('#file-list article')) {
        const data = row.dataset;
        const show = (filter === 'trash') === (data.trash === '1') &&
          (filter !== 'starred' || data.starred === '1') && !['shared','notices'].includes(filter) &&
          (!kind?.value || kind.value === data.kind) && one('a',row).textContent.toLowerCase().includes(search.value.toLowerCase());
        row.hidden = !show;
        if (show) count++;
      }
      one('.file-empty').hidden = count > 0;
      one('.file-empty h4').textContent = filter === 'notices' ? '暂无通知' : search.value ? '未找到匹配的文件' : '此处尚无文件';
      for (const button of all('[data-list]')) button.classList.toggle('chosen', button.dataset.list === filter);
    };
    refreshFiles();
    search.oninput = refreshFiles;
    if (kind) kind.onchange = refreshFiles;
    for (const button of all('[data-list]')) button.onclick = () => {
      button.closest('dialog')?.close();
      const name = button.dataset.list;
      const path={recent:'recent',starred:'starred',mine:'space/my-docs',trash:'trash',shared:'spaces',meetings:'meetings'}[name];
      if(product==='docs' && path)return location.assign('/docs/'+path);
      if (name === 'mcp') return location.assign('/developers/docs/mcp');
      if (name === 'search') {
        search.hidden = false;
        search.focus();
        return;
      }
      filter = name;
      search.value = '';
      if (one('.file-home h1')) one('.file-home h1').textContent = ({recent:'最近',shared:'已与我共享',starred:'已加星标',mine:'我的文档',trash:'废纸篓',notices:'通知'})[name];
      refreshFiles();
    };
    for (const button of all('[data-change]')) button.onclick = async () => {
      const data = button.closest('article').dataset;
      const action = button.dataset.change;
      await post('/docs/file/' + data.id, {action});
      const field = action === 'trashed' ? 'trash' : 'starred';
      data[field] = data[field] === '1' ? '0' : '1';
      button.textContent = field === 'trash' ? (data.trash === '1' ? '恢复' : '移至废纸篓') : (data.starred === '1' ? '取消星标' : '加星标');
      refreshFiles();
    };
    const form = one('#new-document');
    for (const button of all('[data-new]')) button.onclick = () => {
      const type = button.dataset.new;
      form.elements.product.value = type;
      form.elements.template.value = button.dataset.template || '';
      form.submit();
    };
    if (one('#upload')) {
      one('#import-file').onclick = () => one('#upload').click();
      one('#upload').onchange = async event => {
        const file = event.target.files[0];
        if (!file) return;
        form.elements.product.value = product;
        form.elements.title.value = file.name;
        const value = await file.text();
        form.elements.body.value = file.name.endsWith('.csv') ? value.replaceAll(',', '\t') : value;
        form.submit();
      };
      one('.next-template').onclick = () => {
        const strip = one('.scroll-templates');
        strip.scrollLeft = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth-2 ? 0 : strip.scrollLeft+420;
      };
    }
  }
  if (one('#editor')) {
    const form = one('#editor');
    let timer;
    const saveDocument = async () => {
      clearTimeout(timer);
      const data = new FormData(form);
      if (one('.spreadsheet')) data.set('body', all('tbody tr').map(row => all('td',row).map(cell => cell.innerText).join('\t').trimEnd()).join('\n').trimEnd());
      await post(location.pathname, data);
      one('output').textContent = '已保存';
    };
    form.oninput = () => {
      one('output').textContent = '正在保存…';
      clearTimeout(timer);
      timer = setTimeout(saveDocument, 450);
    };
    form.onsubmit = event => { event.preventDefault(); saveDocument(); };
    for (const link of all('header a')) link.onclick = async event => {
      event.preventDefault();
      await saveDocument();
      location.assign(link.href);
    };
  }
  if (one('.scheduler')) {
    const today = new Date(one('.slots').dataset.date+'T12:00:00');
    const month = new Date(today.getFullYear(),today.getMonth(),1);
    const showMonth = () => {
      one('.month').firstChild.textContent = month.toLocaleString('en-US',{month:'long',year:'numeric'});
      const grid = one('#month-days');
      grid.replaceChildren();
      for (const letter of 'SMTWTFS') grid.append(create('span',letter));
      for (let index=0; index<month.getDay(); index++) grid.append(create('span',''));
      const date = new Date(month);
      while (date.getMonth() === month.getMonth()) {
        const cell = create('span',date.getDate());
        if (date >= today && date.getDay() > 0 && date.getDay() < 6) cell.className = 'available';
        if (date.getTime() === today.getTime()) cell.className = 'today';
        grid.append(cell);
        date.setDate(date.getDate()+1);
      }
    };
    showMonth();
    for (const button of all('[data-month]')) button.onclick = () => {
      month.setMonth(month.getMonth()+Number(button.dataset.month));
      showMonth();
    };
    for (const button of all('[data-day]')) button.onclick = () => {
      const form = one('#new-booking form');
      form.elements.day.value = button.dataset.day;
      form.elements.start.value = button.textContent;
      one('#new-booking').showModal();
    };
  }
  if (!one('.developer-page')) return;
  const searchBox = one('#doc-search');
  const query = one('input', searchBox);
  const results = one('section', searchBox);
  const showSearch = () => { searchBox.showModal(); query.focus(); };
  const menu = one('#doc-menu');
  const header = one('[data-site-header]');
  const syncHeader = () => document.documentElement.style.setProperty('--header-height',header.offsetHeight + 'px');
  const dismiss = one('[aria-label="Dismiss announcement"]');
  if (dismiss) {
    const banner = dismiss.closest('.border-b');
    if (document.body.dataset.announcement === '0') banner.hidden = true;
    dismiss.onclick = () => {
      banner.hidden = true;
      preference('announcement', 0);
      syncHeader();
    };
  }
  syncHeader();
  window.addEventListener('resize', syncHeader);
  for (const button of all('button')) {
    const label = button.getAttribute('aria-label') || button.textContent.trim();
    if (label.startsWith('Search')) button.onclick = showSearch;
    if (label.startsWith('Switch between')) button.onclick = async () => {
      const theme = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
      document.documentElement.dataset.theme = theme;
      for (const part of all('.prism-light,.prism-dark')) {
        part.classList.remove('prism-light','prism-dark');
        part.classList.add('prism-'+theme);
      }
      await preference('theme',theme);
    };
    if (['Docs','Open menu','Open navigation menu'].includes(label)) button.onclick = () => {
      const bounds = button.getBoundingClientRect();
      menu.style.left = bounds.left + 'px';
      menu.style.top = bounds.bottom + 'px';
      menu.hidden = !menu.hidden;
    };
    if (label === 'Copy for LLM') button.onclick = async () => {
      const text = one('main').innerText;
      try { await navigator.clipboard.writeText(text); }
      catch { return location.assign('/developers/markdown/' + document.body.dataset.section); }
      const original = button.innerHTML;
      button.textContent = 'Copied';
      setTimeout(() => { button.innerHTML = original; }, 1500);
    };
  }
  for (const expand of all('main button[aria-label^="Expand "]')) {
    const name = expand.getAttribute('aria-label').slice(7);
    const content = one(`[data-branch="${name}"]`,one('#branch-data').content);
    if (!content) continue;
    const row = expand.parentElement;
    const branch = content.cloneNode(true);
    branch.hidden = true;
    branch.className = 'dev-branch';
    row.after(branch);
    for (const trigger of all('button',row)) trigger.onclick = () => {
      branch.hidden = !branch.hidden;
      expand.setAttribute('aria-label',(branch.hidden?'Expand ':'Collapse ')+name);
      expand.setAttribute('aria-expanded',String(!branch.hidden));
      expand.style.transform = branch.hidden?'':'rotate(90deg)';
    };
  }
  for (const tile of all('.api-tile')) tile.onclick = event => {
    if (!event.target.closest('a')) location.assign(one('a',tile).href);
  };
  one('button',searchBox).onclick = () => searchBox.close();
  let selected = 0;
  query.oninput = async () => {
    const value = query.value.trim();
    results.replaceChildren();
    if (!value) return;
    const response = await fetch('/developers/search?q='+encodeURIComponent(value));
    const records = await response.json();
    if (query.value.trim() !== value) return;
    if (/meeting sdk/i.test(value)) records.unshift({title:'Zoom Meeting SDK',url:'/developers/docs/meeting-sdk'});
    if (/api/i.test(value)) records.unshift({title:'API Reference',url:'/developers/docs/api'});
    selected = 0;
    for (const record of records) {
      const link = create('a',record.title);
      link.href = record.url;
      if (record.description) link.append(create('small',record.description));
      results.append(link);
    }
    if (!records.length) results.append(create('p','No results for “'+value+'”'));
    else results.firstChild.className = 'selected';
  };
  one('form',searchBox).onsubmit = event => { event.preventDefault(); all('a',results)[selected]?.click(); };
  document.addEventListener('click',event => {
    if (!event.target.closest('#doc-menu,button')) menu.hidden = true;
  });
  document.addEventListener('keydown',event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); showSearch(); }
    if (event.key === 'Escape') menu.hidden = true;
    const links = all('a',results);
    if (!searchBox.open || !links.length || !['ArrowUp','ArrowDown'].includes(event.key)) return;
    event.preventDefault();
    links[selected].className = '';
    selected = (selected + (event.key==='ArrowDown'?1:-1) + links.length) % links.length;
    links[selected].className = 'selected';
    links[selected].scrollIntoView({block:'nearest'});
  });
  const slides = all('.prism-Carousel-item').slice(1,-1);
  for (const title of all('.prism-Accordion-title')) {
    title.onclick = () => {
      const details = one('.prism-Collapse-root',title.closest('.prism-Accordion-root'));
      if (!details) return;
      const hidden = details.classList.toggle('prism-Collapse-hidden');
      details.style.height = hidden ? '0' : 'auto';
      title.setAttribute('aria-expanded', String(!hidden));
    };
  }
  for (const chip of all('.prism-Chip-root')) {
    chip.onclick = () => {
      const name = chip.textContent.trim();
      const target = all('main a').find(link => link.textContent.trim() === name || link.textContent.trim().startsWith(name+' '));
      if (target) target.click();
      else { showSearch(); query.value = name; query.oninput(); }
    };
    chip.onkeydown = event => { if (event.key === 'Enter') chip.click(); };
  }
  const dots = all('.prism-Carousel-indicator');
  let current = 0;
  function showSlide(index) {
    current = (index + slides.length) % slides.length;
    slides.forEach((slide, number) => {
      slide.setAttribute('aria-hidden',String(number !== current));
      dots[number].setAttribute('aria-selected',String(number === current));
      dots[number].firstElementChild.classList.toggle('prism-Carousel-indicatorActive',number === current);
    });
  }
  dots.forEach((dot,index) => { dot.onclick = () => showSlide(index); });
  if (slides.length) {
    const viewport = one('.prism-Carousel-viewport');
    viewport.onclick = event => showSlide(current + (event.clientX < viewport.getBoundingClientRect().left+viewport.offsetWidth/2 ? -1 : 1));
    viewport.onkeydown = event => {
      if (event.key === 'ArrowRight') showSlide(current+1);
      if (event.key === 'ArrowLeft') showSlide(current-1);
    };
  }
})();
