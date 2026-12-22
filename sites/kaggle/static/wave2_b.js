(() => {
  const root = document.querySelector('.wb');
  if (!root) return;
  const find = selector => root.querySelector(selector);
  const all = selector => [...root.querySelectorAll(selector)];
  const kind = root.dataset.kind;
  const params = new URLSearchParams(location.search);
  const detail = find('.wb-detail');
  const topics = find('.topic-browser');
  if (topics) {
    const results = topics.querySelector('.topic-results');
    const rows = [...results.children];
    const order = topics.querySelector('select');
    let scope = 'All';
    const update = () => {
      const query = topics.querySelector('input[type=search]').value.toLowerCase().trim();
      const pinned = topics.querySelector('[name=pinned]').checked;
      const answered = topics.querySelector('[name=answered]').checked;
      const score = row => [ -row.dataset.order, Number(row.querySelector('.wb-vote span:last-child').textContent), Number(row.dataset.comments), Number(row.dataset.owned)*10000+Number(row.dataset.order) ][order.selectedIndex];
      rows.sort((first,second)=>score(second)-score(first));
      for (const row of rows) {
        row.hidden = !row.textContent.toLowerCase().includes(query) || (pinned && !Number(row.dataset.pinned)) || (answered && !Number(row.dataset.comments)) || (scope==='Owned' && !Number(row.dataset.owned)) || (scope==='Bookmarks' && !Number(row.dataset.saved));
        results.append(row);
      }
      topics.querySelector('[data-no-topics]').hidden=rows.some(row=>!row.hidden);
    };
    topics.addEventListener('input',update);
    topics.addEventListener('click',event=>{
      if (topics.dataset.guest==='1' && event.target.closest('[data-act],[data-open="wb-topic"]')) {
        event.stopPropagation();location.assign('/account/login');return;
      }
      const button = event.target.closest('[data-scope]');
      if (!button) return;
      scope=button.dataset.scope;
      topics.querySelectorAll('[data-scope]').forEach(tab=>tab.removeAttribute('aria-current'));
      button.setAttribute('aria-current','page');update();
    });
  }
  const menu = find('#wb-menu');
  const saved = new Set([...document.querySelectorAll('#kg-saved a')].map(link => link.pathname));
  if (detail?.dataset.saved === '1') saved.add(detail.dataset.item);
  const expand = name => {
    const button = document.querySelector(`[data-group="${name}"]`);
    if (button && button.getAttribute('aria-expanded') === 'false') button.click();
  };
  if (kind === 'competitions' && !detail) {
    expand('work');
    if (params.has('hostSegmentIdFilter')) expand('hub');
  }
  if (kind === 'competitions' && detail && detail.dataset.item !== '/competitions/titanic') expand('more');
  if (detail && ['datasets','models'].includes(kind)) expand('work');
  const notify = message => {
    const toast = find('.wb-toast');
    toast.hidden = false;
    toast.textContent = message;
    clearTimeout(notify.timer);
    notify.timer = setTimeout(() => toast.hidden = true, 2400);
  };
  async function send(action, data) {
    const response = await fetch('/api/wave2-b/' + action, {method:'POST', body:data});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Try again later.');
    return result;
  }
  root.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.dataset.action) return;
    event.preventDefault();
    form.querySelector('button').disabled = true;
    try {
      const data = new FormData(form);
      if (form.dataset.action === 'submit' && data.get('href') === '/competitions/titanic') {
        const upload = data.get('file');
        const csv = upload?.name ? await upload.text() : data.get('csv');
        const rows = csv.replace(/^\uFEFF/, '').split(/\r\n?|\n/).filter(Boolean)
          .map(line => line.split(',').map(value => value.trim().replace(/^"(.*)"$/, '$1')));
        const header = rows.shift();
        const ids = new Set(rows.map(row => row[0]));
        if (header?.join(',') !== 'PassengerId,Survived' || rows.length !== 418 || ids.size !== 418 ||
            rows.some(row => row.length !== 2 || !/^\d{3,4}$/.test(row[0]) || String(Number(row[0])) !== row[0] ||
              Number(row[0]) < 892 || Number(row[0]) > 1309 || !/^[01]$/.test(row[1]))) {
          throw new Error('Expected 418 rows with unique PassengerId values 892–1309 and binary Survived predictions.');
        }
      }
      const result = await send(form.dataset.action, data);
      if (result.url) location.assign(result.url);
      else location.reload();
    } catch (error) {
      let message = form.querySelector('[role=alert]');
      if (!message) {
        message = document.createElement('p');
        message.setAttribute('role','alert');
        form.append(message);
      }
      message.textContent = error.message;
      form.querySelector('button').disabled = false;
    }
  });
  const search = find('.wb-search input');
  const results = find('#wb-results');
  const list = find('.wb-results-list');
  const sorter = find('.wb-result-head select');
  let facets = [];
  if(kind==='models' && search){
    const filters=find('#wb-filters');
    filters.replaceChildren(find('#model-facets').content.cloneNode(true));
    const selection=find('#model-selection');
    selection.onsubmit=event=>{
      event.preventDefault();
      const data=new FormData(selection);
      facets=[...new Set(data.keys())].map(key=>data.getAll(key));
      filter=facets.flat().join(' · ');filters.close();refresh();
    };
    const create=find('#wb-create');
    const form=create.querySelector('form');
    form.querySelector('[name=kind]').after(find('#model-fields').content.cloneNode(true));
    form.onchange=()=>{
      const mode=form.elements.mode.value;
      find('#model-upload').hidden=mode!=='File';
      find('#model-source').hidden=mode==='File';
      find('#model-source span').textContent=mode;
      form.elements.file.disabled=mode!=='File';
      form.elements.source.disabled=mode==='File';
    };
    create.onclose=()=>history.replaceState(null,'','/models');
    if(params.get('new')==='true')create.showModal();
  }
  if(kind==='datasets' && detail){
    const download=find('.wb-byline a[href$="/download"]');
    const panel=find('#dataset-download');
    download?.addEventListener('click',event=>{event.preventDefault();panel.showModal();});
    if(params.has('download'))panel.showModal();
    all('.wb-explorer a[title="Download"]').forEach(link=>link.download='');
  }
  if(kind==='models' && detail){
    all('.wb-byline a[href*="/download"]').forEach(link=>link.download='');
    const clone=selector=>find(selector).content.cloneNode(true);
    const kimi=find('#model-activity');
    if(kimi){
      find('.wb-tabs a:last-child').textContent='Competitions (1)';
      if(location.pathname.endsWith('/competitions'))find('.wb-detail .wb-link')?.replaceWith(clone('#model-associated'));
      if(find('.wb-columns .wb-prose')){
        find('.wb-columns aside').replaceChildren(clone('#model-activity'));
        find('.wb-columns .wb-prose').append(clone('#model-license'));
      }
    }
    const choice=find('#wb-variation');
    if(choice){
      choice.nextElementSibling.replaceWith(clone('#variation-info'));
      find('[data-snippet]').after(clone('#model-files'));
      const updatePart=()=>{
        if(find('#part-index')) find('#part-index').textContent=choice.selectedIndex+1;
        all('[data-model-download],.wb-byline a[href*="/download"]').forEach(link=>{
          link.download='';
          const manifest=link.closest('.wb-explorer')&&link.textContent.includes('manifest.json');
          link.href=detail.dataset.item+'/download?variation='+encodeURIComponent(choice.value)+(manifest?'&file=manifest.json':'');
        });
        all('[data-snippet]').forEach(code=>code.textContent=code.textContent.replace(/\/[^/]+"\)$/,`/${choice.value}")`));
      };
      choice.addEventListener('change',updatePart);
      find('#wb-framework').onchange=()=>{ choice.selectedIndex=0; updatePart(); };
      updatePart();
    }
  }
  let filter = {'1':'Featured','8':'Playground'}[params.get('hostSegmentIdFilter')] || params.get('filter') || '';
  let datasetOptions;
  const datasetForm=find('#dataset-facets');
  if(datasetForm) datasetForm.onsubmit=event=>{
    event.preventDefault();
    datasetOptions=new FormData(datasetForm);
    filter='All datasets';
    find('#wb-filters').close();refresh();
  };
  function matchesDataset(row){
    if(!datasetOptions)return true;
    const units={B:1,KB:1e3,MB:1e6,GB:1e9,TB:1e12};
    const size=row.dataset.search.match(/([\d.]+)\s*([KMGT]?B)\b/i);
    const bytes=size?Number(size[1])*units[size[2].toUpperCase()]:0;
    const bound=name=>Number(datasetOptions.get(name))*units[datasetOptions.get(name+'Unit')];
    const extensions=datasetOptions.getAll('extension');
    return (!extensions.length||extensions.some(ext=>row.dataset.search.toUpperCase().includes(ext.toUpperCase()))) &&
      (!bound('Min')||bytes>=bound('Min')) && (!bound('Max')||bytes<=bound('Max')) &&
      (!Number(datasetOptions.get('usability'))||parseFloat(row.dataset.usability)>=Number(datasetOptions.get('usability')));
  }
  const rows = all('.wb-results-list article');
  const aliases = {'Education':'Standardized Testing','NLP':'llm|language|text','Computer Vision':'image|vision|video|detection','Data Visualization':'business|charts|data visual','Pre-Trained Model':'model|llm|prediction','Hackathons':'hackathon','Research':'research|generalist|petfinder','Playground':'playground','Classification':'classification|llm'};
  function refresh() {
    const term = search.value.trim().toLowerCase();
    const filtering = Boolean(term || filter);
    find('.wb-sections').hidden = filtering;
    find('.wb-strip').hidden = filtering;
    results.hidden = !filtering;
    if (!filtering) return;
    results.querySelector('b').textContent = filter || search.value;
    const matches = (aliases[filter] || filter).toLowerCase().split('|');
    const show = rows.filter(row => {
      const text = row.dataset.search.toLowerCase();
      const traits={'Text':/llm|text|gemma|kimi|qwen|glm|gpt|llama|gemini/,'Text Generation':/llm|gemma|kimi|qwen|glm|gpt|llama|gemini/,'Image':/image|vision|multimodal|diffus|wan2/,'Video':/video|wan2/,'Audio':/speech|audio|tts|chatterbox/,'Text-to-Speech':/tts|chatterbox/,'Image-to-Video':/wan2/,'Multilingual':/multilingual|qwen/,'Other (specified in description)':/kimi-k3-int3/};
      const category = facets.length ? facets.every(group=>group.some(label=>traits[label]?.test(text)??text.includes(label.toLowerCase()))) : !filter || filter.startsWith('All ') || (filter === 'Featured' ? +row.dataset.featured > 0 : matches.some(word => text.includes(word)));
      row.hidden = !category || !matchesDataset(row) || !term.split(/\s+/).every(word => text.includes(word));
      return !row.hidden;
    });
    show.sort((first,second) => {
      if (sorter.value === 'Title') return first.innerText.localeCompare(second.innerText);
      if (sorter.value === 'Most Votes') return second.dataset.votes-first.dataset.votes;
      const order = filter === 'Featured' ? 'featured' : 'index';
      return first.dataset[order]-second.dataset[order];
    });
    show.forEach(row => list.append(row));
    find('.wb-empty').hidden = !!show.length;
  }
  if (search) {
    refresh();
    search.oninput = refresh;
    sorter.onchange = refresh;
    if (location.pathname.endsWith('/new') || params.has('create') || (kind==='datasets' && params.get('new')==='true')) find('#wb-create').showModal();
  }
  root.addEventListener('click', async event => {
    const button = event.target.closest('button');
    if (!button) return;
    const attrs = button.dataset;
    if ('dismiss' in attrs) button.closest('dialog').close();
    if (attrs.open) {
      const dialog = find('#'+attrs.open);
      if(kind==='models' && attrs.open==='wb-create')history.replaceState(null,'','/models?new=true');
      if(kind==='models' && attrs.open==='wb-filters')all('[data-facet]').forEach(group=>group.hidden=!!attrs.field&&attrs.field!=='All Filters'&&attrs.field!==group.dataset.facet);
      if (attrs.field) {
        dialog.querySelector('h2').textContent = attrs.field;
        const subsets = {'Framework':['PyTorch','TensorFlow','Keras','API'],'Publisher':['Google','Keras','OpenAI'],'Task':['Image Classification','Audio Classification','Text-To-Text Generation'],'Language':['Text-To-Text Generation'],'Data Type':['Image Classification','Audio Classification'],'License':['Hugging Face Models','Keras']};
        dialog.querySelectorAll('[data-filter]').forEach(chip => chip.hidden = !!subsets[attrs.field] && !subsets[attrs.field].includes(chip.dataset.filter));
      }
      dialog.showModal();
    }
    if (attrs.filter || 'clear' in attrs) {
      if(kind==='models'){facets=[];find('#model-selection')?.reset()}
      button.closest('dialog')?.close();
      if (attrs.filter === 'Featured') return location.assign('/competitions?hostSegmentIdFilter=1');
      if (!attrs.filter && (params.has('hostSegmentIdFilter') || params.has('q'))) return location.assign('/'+kind);
      filter = attrs.filter || '';
      datasetOptions=null;
      datasetForm?.reset();
      if (!filter) search.value = '';
      refresh();
      if (button.closest('.wb-group')) search.scrollIntoView({block:'center'});
    }
    if ('layout' in attrs) list.classList.toggle('grid');
    if (button.matches('.wb-next')) {
      const chips = find('.wb-chips');
      const atEnd = chips.scrollWidth-chips.clientWidth-chips.scrollLeft < 3;
      chips.scrollTo({left:atEnd ? 0 : chips.scrollWidth});
      button.firstElementChild.textContent = atEnd ? 'chevron_right' : 'chevron_left';
    }
    if (attrs.arena) {
      const prompt=find('.wb-prompt');
      prompt.querySelector('span').textContent=JSON.parse(prompt.dataset.prompts)[attrs.arena];
      all('[data-arena]').forEach(tab => tab.setAttribute('aria-pressed',tab===button));
      const match = find('.wb-match');
      match.setAttribute('aria-label',attrs.arena);
      match.setAttribute('aria-busy','true');
      match.querySelector('h3').textContent='Loading…';
      match.querySelector('p').hidden=true;
      clearTimeout(match.pending);
      match.pending=setTimeout(()=>{
        match.removeAttribute('aria-busy');
        match.querySelector('h3').textContent="Couldn't load a matchup";
        match.querySelector('p').hidden=false;
      },400);
    }
    if (attrs.menu) {
      menu.dataset.href = attrs.menu;
      menu.querySelector('[data-act] span:last-child').textContent = saved.has(attrs.menu) ? 'Remove bookmark' : 'Bookmark';
      menu.showModal();
    }
    if ('copy' in attrs || attrs.anchor || 'copyCode' in attrs) {
      event.preventDefault();
      const text = attrs.anchor ? location.href.split('#')[0]+'#'+attrs.anchor : 'copyCode' in attrs ? button.previousElementSibling.textContent : location.origin+menu.dataset.href;
      await navigator.clipboard.writeText(text);
      button.closest('dialog')?.close();
      notify('Copied to clipboard');
    }
    if (attrs.act) {
      const href = attrs.href || menu.dataset.href;
      const data = new FormData();
      data.set('href',href);
      button.disabled = true;
      try {
        const result = await send(attrs.act,data);
        if (attrs.act === 'bookmark') {
          menu.close();
          location.reload();
        } else {
          button.setAttribute('aria-pressed',result.active);
          if (attrs.act === 'upvote') button.lastElementChild.textContent = result.count;
          if (attrs.act === 'watch') button.querySelector('span:not([class])').textContent=result.active?'Following':'Follow';
        }
      } catch (error) { notify(error.message); }
      finally { button.disabled = false; }
    }
  });
})();
