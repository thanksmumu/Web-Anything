(() => {
  const find = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const info = find('#ua-info');
  const access = find('#tv-login');
  const email = find('#ua-access');
  const chat = find('.ua-chat');
  if (chat) {
    const form = chat.querySelector('form');
    const follow = find('[data-follow]');
    follow.onclick = async () => {
      follow.disabled = true;
      try {
        const action = follow.getAttribute('aria-pressed') === 'true' ? 'unfollow' : 'follow';
        const response = await fetch(form.getAttribute('action'), {method:'POST', body:new URLSearchParams({action})});
        if (!response.ok) return access.showModal();
        const {following} = await response.json();
        follow.setAttribute('aria-pressed', following);
        follow.textContent = following ? 'Following' : 'Follow';
      } finally { follow.disabled = false; }
    };
    find('[data-message]').onclick = () => { chat.showModal(); form.elements.body.focus(); };
    form.onsubmit = async event => {
      event.preventDefault();
      if (!form.elements.body.value.trim()) return;
      const response = await fetch(form.getAttribute('action'), {method:'POST', body:new FormData(form)});
      if (!response.ok) return;
      const message = document.createElement('p');
      message.textContent = (await response.json()).body;
      chat.querySelector('[aria-live]').append(message);
      form.reset();
      message.scrollIntoView({block:'nearest'});
    };
  }
  all('[data-copy-url]').forEach(button => button.onclick = async () => {
    try { await navigator.clipboard.writeText(location.href); button.title = 'Link copied'; }
    catch { showInfo('Copy link',location.href); }
  });
  const workspace = find('.ax-workspace');
  if (find('.ua-macro')) {
    const map=find('.ua-map-main svg');
    let zoom=1;
    all('[data-zoom-map]').forEach(button=>button.onclick=()=>{
      zoom=Math.max(1,Math.min(5,zoom+Number(button.dataset.zoomMap)*.5));
      map.setAttribute('viewBox',`${372.5-372.5/zoom} ${186-186/zoom} ${745/zoom} ${372/zoom}`);
    });
    const select = button => {
      const selected = !button.classList.contains('selected');
      all('.ua-macro .selected').forEach(node => node.classList.remove('selected'));
      if (selected) {
        button.classList.add('selected');
        find('#land-'+button.dataset.region)?.classList.add('selected');
      }
    };
    all('[data-region]').forEach(button=>{
      button.onclick=()=>select(button);
      const area=find('#land-'+button.dataset.region);
      if (!area) return;
      const title=document.createElementNS('http://www.w3.org/2000/svg','title');
      title.textContent=button.innerText.replaceAll('\n',' · ');
      area.append(title);
      area.style.cursor='pointer';
      area.onclick=()=>{select(button);button.scrollIntoView({block:'nearest'})};
    });
  }
  if (find('.ax-calendar')) {
    const base = Date.parse(document.body.dataset.baselineClock.slice(0,10)+'T00:00:00Z');
    const day=86400000;
    const monday=date=>date-((new Date(date).getUTCDay()+6)%7)*day;
    const dateField=find('.ac-date input');
    const format=(stamp,options={month:'short',day:'numeric'})=>new Date(stamp).toLocaleDateString('en-US',{...options,timeZone:'UTC'});
    let current=base,zone=8,high=false,kind='Economic',category='All categories',country='Top 20 Economies';
    function calendar() {
      const start=monday(current),end=start+6*day;
      find('[data-week-title]').textContent=format(start)+' — '+format(end,{month:'short',day:'numeric',year:'numeric'});
      dateField.value=new Date(current).toISOString().slice(0,10);
      let last='',nation='',visible=0,previousDay='';
      all('[data-next-day]').forEach(heading=>heading.remove());
      all('[data-event]').forEach(row=>{
        const item=row.dataset;
        const [hours,minutes]=(item.event||'12:00').split(':').map(Number);
        const local=base+Number(item.day||0)*day+((hours+zone-8)*60+minutes)*60000;
        row.hidden=kind!=='Economic'||local<start||local>=end+day||(country!=='Top 20 Economies'&&country!==item.nation)||(high&&item.level!=='3')||(category!=='All categories'&&item.type!==category);
        if (row.hidden) return;
        const time=item.event?new Date(local).toISOString().slice(11,16):'';
        const dayLabel=format(local,{weekday:'long',month:'long',day:'numeric'});
        if (previousDay!==dayLabel) {
          const header=find('.ac-head');
          const heading=visible ? header.cloneNode(true) : header;
          if (visible) {
            heading.classList.add('ac-later');
            heading.dataset.nextDay=String(Math.floor((local-base)/day));
            row.before(heading);
          }
          heading.hidden=false;
          heading.querySelector('b').textContent=dayLabel;
          previousDay=dayLabel;
          last='';nation='';
        }
        visible++;
        const detail=row.querySelector('.ac-detail');
        if (detail) detail.firstChild.textContent=`${item.nation} · ${row.querySelector('.ac-row span:nth-child(4)').textContent} · ${time} UTC${zone>=0?'+':''}${zone} · `;
        row.querySelector('time').textContent=time;
        row.querySelector('time').hidden=time===last;
        row.querySelector('.ac-row span:nth-child(2)').style.visibility=nation===item.nation&&last===time?'hidden':'visible';
        last=time;nation=item.nation;
      });
      find('.ac-empty').hidden=visible>0;
      find('.ac-empty').textContent='No '+kind.toLowerCase()+' events for this week';
      find('.ac-head').hidden=visible===0;
    }
    all('[data-week]').forEach(control=>control.onclick=()=>{current=Number(control.dataset.week)?current+Number(control.dataset.week)*7*day:base;calendar()});
    dateField.onchange=()=>{if (dateField.value) current=dateField.valueAsNumber;dateField.closest('details').open=false;calendar()};
    all('[data-calendar-tab]').forEach(tab=>tab.onclick=()=>{kind=tab.textContent;all('[data-calendar-tab]').forEach(other=>other.classList.toggle('ax-current',other===tab));calendar()});
    find('[data-importance]').onclick=event=>{high=!high;event.currentTarget.classList.toggle('ac-active',high);event.currentTarget.setAttribute('aria-pressed',high);calendar()};
    all('[data-country],[data-zone],[data-category]').forEach(button=>button.onclick=()=>{
      if (button.hasAttribute('data-country')) {
        country=button.textContent;
        const url=new URL(location.href);
        url.searchParams.delete('country');
        const code = Object.keys(countries).find(key => countries[key]===country);
        if (code) url.searchParams.set('countries',code);
        else url.searchParams.delete('countries');
        history.replaceState(null,'',url);
      }
      if (button.hasAttribute('data-zone')) zone=Number(button.dataset.zone);
      if (button.hasAttribute('data-category')) category=button.textContent;
      button.closest('details').querySelector('summary span').textContent=button.textContent;
      calendar();
    });
    const countries={us:'USA',ca:'Canada',ru:'Russia',eu:'European Union'};
    const params=new URLSearchParams(location.search);
    const initial=countries[(params.get('countries')||'').toLowerCase()] || params.get('country');
    all('[data-country]').find(button=>button.textContent===initial)?.click();
    calendar();
  }
  if (workspace) {
    document.addEventListener('click', event => all('.ax-workspace details[open]').forEach(menu => {
      if (!menu.contains(event.target) || event.target.closest('.ax-menu button')) menu.open = false;
    }));
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        workspace.classList.remove('ax-full');
        all('.ax-workspace details').forEach(menu => menu.open=false);
      }
    });
    all('[data-full]').forEach(button => button.onclick=()=>workspace.classList.toggle('ax-full'));
    all('[data-select]').forEach(button => button.onclick=()=> {
      button.closest('details').querySelector('summary span').textContent=button.textContent;
      if (button.textContent==='Mono size') workspace.classList.add('ax-mono');
      else if (button.closest('details').querySelector('summary').title==='Size by') workspace.classList.remove('ax-mono');
      if (workspace.classList.contains('ax-dex')) find('.ax-columns').hidden=button.textContent==='Chart';
    });
    find('[data-map-label]')?.addEventListener('change', event => workspace.classList.toggle('ax-hide-labels',!event.target.checked));
  }
  if (find('.ax-dex')) {
    const presets=all('.ax-presets button');
    const choices=Object.values(JSON.parse(workspace.dataset.options));
    const stacks=[[0,[]]];
    let cursor=0;
    function renderScreen() {
      const [index,filters]=stacks[cursor];
      find('.ax-dex h1').textContent=presets[index].textContent;
      presets.forEach((node,i)=>node.classList.toggle('ax-current',i===index));
      find('[data-undo]').disabled=cursor===0;
      find('[data-redo]').disabled=cursor===stacks.length-1;
      find('[data-applied]').replaceChildren(...filters.map((text,i)=>{
        const chip=document.createElement('button');
        chip.className='ax-border';chip.textContent=text+' ×';
        chip.onclick=()=>change(index,filters.filter((_,n)=>n!==i));
        return chip;
      }));
    }
    function change(index,filters) {
      stacks.splice(++cursor,Infinity,[index,filters]);renderScreen();
    }
    find('[data-undo]').onclick=()=>{cursor--;renderScreen()};
    find('[data-redo]').onclick=()=>{cursor++;renderScreen()};
    all('[data-preset]').forEach(button=>button.onclick=()=>{
      const index=Number(button.dataset.preset);
      const labels=choices[index] || [presets[index].textContent];
      change(index,index ? labels.filter(label=>/USD|%|Ethereum$|24h|Arbitrum|buyers|sellers|pools|Uniswap/.test(label) && !['Top liquidity pools','Most traded pairs on Ethereum'].includes(label)) : []);
    });
    all('[data-filter]').forEach(button=>button.onclick=()=>change(stacks[cursor][0],[...new Set([...stacks[cursor][1],button.textContent])]));
    const columns=['Price|Chg % 24h|Transactions 24h|Trading vol 24h|Traders 24h|Liquidity|FDV|Tech rating','Chg % 1h|Chg % 24h|Perf % 1W|Perf % 1M','Tech rating|Oscillators|Moving averages|RSI','Transactions 1h|Transactions 24h|Buys|Sells','Trading vol 1h|Trading vol 24h|Buy volume|Sell volume','Traders 24h|Unique buyers|Unique sellers'];
    const heading=find('[data-columns]');
    function addColumn(label) {
      const column=document.createElement('button');column.textContent=label;
      column.onclick=()=>{const desc=column.dataset.sort==='desc';all('[data-sort]').forEach(el=>delete el.dataset.sort);column.dataset.sort=desc?'asc':'desc'};
      heading.append(column);
    }
    all('[data-dex-tab]').forEach((tab,index)=>tab.onclick=()=>{
      all('[data-dex-tab]').forEach(other=>other.classList.toggle('ax-current',tab===other));
      heading.replaceChildren();['Symbol','Blockchain','Exchange',...columns[index].split('|')].forEach(addColumn);
      if (!index) heading.children[5].dataset.sort='desc';
    });
    find('[data-dex-tab]').click();
    all('[data-column]').forEach(button=>button.onclick=()=>addColumn(button.textContent));
    find('[data-find]').onclick=()=>{const input=find('.ax-columns input');input.hidden=!input.hidden;input.focus()};
    find('[data-refresh]').onclick=()=>location.reload();
    all('[data-reset-dex]').forEach(button=>button.onclick=()=>{change(0,[]);find('[data-dex-tab]').click();find('.ax-columns input').value=''});
  }
  function showInfo(title, description) {
    info.querySelector('h2').textContent = title;
    info.querySelector('p').textContent = description;
    info.showModal();
  }
  all('[data-info]').forEach(button => button.onclick = () => showInfo(button.dataset.info, button.dataset.text));
  all('[data-dismiss]').forEach(button => button.onclick = () => button.closest('dialog').close());
  if (find('.ua-tabs')) {
    const search = find('.ua-search input');
    const cards = all('.ua-card');
    const heading = find('.ua-heading');
    const locale = find('.ua-locales');
    const empty = find('.ua-empty');
    const tabs = all('.ua-tabs a');
    const language = find('.ua-language');
    let selected = 'en';
    function refresh() {
      const active = tabs.find(tab => tab.hash === location.hash) || tabs[0];
      const kind = active.dataset.tab;
      tabs.forEach(tab => tab.classList.toggle('active', tab === active));
      const term = search.value.toLowerCase().trim();
      const matches = cards.filter(card => card.dataset.kind === kind && card.dataset.locale === selected);
      cards.forEach(card => {
        card.hidden = !matches.includes(card) || !card.textContent.toLowerCase().includes(term);
      });
      const showLocale = Boolean(locale) && kind === 'Ideas' && !matches.length && !term;
      heading.hidden = !language && !matches.length && !showLocale && !term;
      heading.querySelector('h2').textContent = kind === 'Ideas' ? 'Market analysis and trading tutorials' : kind;
      if (locale) locale.hidden = !showLocale;
      empty.hidden = showLocale || cards.some(card => !card.hidden);
      empty.querySelector('h3').textContent = term ? 'No results found' : `No published ${kind.toLowerCase()} here, yet`;
      const link = empty.querySelector('a');
      link.textContent = kind === 'Scripts' ? 'See community scripts' : 'See community ideas';
      link.href = kind === 'Scripts' ? '/scripts/' : '/ideas/';
    }
    search.addEventListener('input', refresh);
    tabs.forEach(tab => tab.addEventListener('click', event => {
      event.preventDefault();
      if (location.hash !== tab.hash) history.pushState(null, '', tab.hash);
      search.value = '';
      refresh();
    }));
    window.addEventListener('hashchange', () => { search.value = ''; refresh(); });
    all('[data-jump]').forEach(button => button.onclick = () => {
      location.hash = tabs.find(tab => tab.dataset.tab === button.dataset.jump).hash;
      find('.ua-tabs').scrollIntoView({behavior:'smooth'});
    });
    if (language) {
      const picker = find('.ua-options');
      const toggle = open => {
        picker.hidden = !open;
        language.setAttribute('aria-expanded', open);
      };
      language.onclick = () => toggle(picker.hidden);
      all('[data-publication-lang]').forEach(choice => choice.onclick = () => {
        selected = choice.dataset.publicationLang;
        language.querySelector('span').textContent = choice.firstElementChild.textContent;
        language.querySelector('img').hidden = selected !== 'en';
        search.value = '';
        toggle(false);
        refresh();
      });
      document.addEventListener('click', e => { if (!e.target.closest('.ua-picker')) toggle(false); });
      document.addEventListener('keydown', e => { if (e.key === 'Escape') toggle(false); });
    }
    refresh();
    const drawer = find('.ua-drawer');
    function openNetwork(label) {
      all('[data-list]').forEach(button => button.classList.toggle('active', button.dataset.list === label));
      all('[data-side]').forEach(row => row.hidden = row.dataset.side !== label.toLowerCase());
      drawer.querySelector('p').hidden = Boolean(find('[data-side]:not([hidden])'));
      drawer.scrollTop = 0;
      if (!drawer.open) drawer.showModal();
    }
    all('[data-network],[data-list]').forEach(button => button.onclick = () => openNetwork(button.dataset.network || button.dataset.list));
    drawer.onclick = event => { if (event.clientX < drawer.getBoundingClientRect().left) drawer.close(); };
  }
  async function respond(id, body) {
    if (email && !find('#ua-signed-in') && body.get('action') !== 'save') {
      access.showModal();
      return null;
    }
    const result = await fetch(`/api/wave2-a/publications/${id}`, {method:'POST',body});
    if (result.status === 401) {
      access.showModal();
      return null;
    }
    if (!result.ok) throw Error('Publication update failed');
    return result.json();
  }
  all('.ua-react').forEach(button => button.onclick = async () => {
    const {action, id} = button.dataset;
    button.disabled = true;
    try {
      const row = await respond(id, new URLSearchParams({action}));
      if (!row) return;
      button.setAttribute('aria-pressed', Boolean(action === 'boost' ? row.boosted : row.saved));
      button.querySelector('span').textContent = action === 'boost' ? row.total : row.saved ? 'Saved' : 'Save';
    } finally { button.disabled = false; }
  });
  find('form[data-post]')?.addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.target;
    const body = new FormData(form);
    if (!body.get('body').trim()) return;
    body.set('action', 'comment');
    form.querySelector('button').disabled = true;
    try {
      if (await respond(form.dataset.post, body)) location.reload();
    } finally { form.querySelector('button').disabled = false; }
  });
  if (!find('.ua-list')) return;
  const sort = find('.ua-sort>button');
  const menu = find('.ua-sort>div');
  const brokers = all('.ua-broker');
  brokers.forEach(card=>card.addEventListener('click',event=>{
    if(!event.target.closest('button,a')&&!getSelection().toString())card.querySelector('.ua-brand a').click();
  }));
  const units = value => (parseFloat(value) || 0) * (value.endsWith('K') ? 1000 : value.endsWith('M') ? 1000000 : 1);
  function toggle(open) {
    menu.hidden = !open;
    sort.setAttribute('aria-expanded', open);
  }
  sort.onclick = () => toggle(menu.hidden);
  document.addEventListener('click', event => { if (!event.target.closest('.ua-sort')) toggle(false); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape') toggle(false); });
  function update() {
    const params = new URLSearchParams(location.search);
    const order = params.get('sort') || 'Best rated';
    const asset = params.get('asset') || 'All brokers';
    sort.querySelector('span').textContent = order;
    all('[data-order]').forEach(button => button.classList.toggle('active', button.dataset.order === order));
    all('[data-asset]').forEach(button => button.setAttribute('aria-pressed', button.dataset.asset === asset));
    const key = order === 'Most reviews' ? 'reviews' : order === 'Most users' ? 'accounts' : '';
    const list = find('.ua-list');
    brokers.sort((left, right) => {
      const rank = left.dataset.rank - right.dataset.rank;
      if (!key || left.classList.contains('featured') || right.classList.contains('featured')) return rank;
      return units(right.dataset[key]) - units(left.dataset[key]) || rank;
    }).forEach(card => {
      card.hidden = asset !== 'All brokers' && !card.dataset.assets.split(', ').includes(asset);
      list.append(card);
    });
    toggle(false);
  }
  all('[data-order],[data-asset]').forEach(button => button.onclick = () => {
    const url = new URL(location.href);
    url.searchParams.set(button.dataset.order ? 'sort' : 'asset', button.dataset.order || button.dataset.asset);
    history.pushState(null, '', url);
    update();
  });
  window.addEventListener('popstate', update);
  update();
})();
