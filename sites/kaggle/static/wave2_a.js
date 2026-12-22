(() => {
  const hosting=document.querySelector('.ca-host-page');
  const standings=document.querySelector('.ca-standings');
  if(standings){
    const teams=[...standings.querySelectorAll('tbody tr')];
    standings.querySelector('input').addEventListener('input',event=>{
      const search=event.target.value.trim().toLowerCase();
      teams.forEach(team=>team.hidden=!team.cells[1].textContent.toLowerCase().includes(search));
      standings.querySelector('.ca-no-teams').hidden=teams.some(team=>!team.hidden);
    });
    standings.querySelector('[data-rank-download]').addEventListener('click',()=>{
      const records=[...standings.querySelectorAll('table tr')].map(row=>[...row.cells].map(cell=>'"'+cell.textContent.replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"').join(','));
      const link=document.createElement('a');
      link.href=URL.createObjectURL(new Blob([records.join('\r\n')],{type:'text/csv'}));
      link.download='leaderboard.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    });
  }
  if(hosting){
    const slides=[...hosting.querySelectorAll('.ca-showcase img')];
    hosting.addEventListener('click',event=>{
      const button=event.target.closest('button');
      if(!button)return;
      if(button.dataset.step){
        const index=(slides.findIndex(slide=>!slide.hidden)+Number(button.dataset.step)+slides.length)%slides.length;
        slides.forEach((slide,position)=>slide.hidden=position!==index);
      }else if(button.dataset.kind){
        const panels=hosting.querySelectorAll('article');
        hosting.querySelectorAll('[data-kind]').forEach((choice,position)=>{
          choice.setAttribute('aria-pressed',String(choice===button));panels[position].hidden=choice!==button;
        });
      }
    });
  }
  const profile=document.querySelector('.ca-public-profile');
  if(!profile)return;
  const dialog=profile.querySelector('dialog');
  const share=dialog.querySelector('[data-ca-share]');
  profile.addEventListener('click',async event=>{
    const button=event.target.closest('button');
    if(!button)return;
    if(button===share){
      const profileUrl=profile.querySelector('nav a').href;
      try{await navigator.clipboard.writeText(profileUrl);share.textContent='Copied';}
      catch{dialog.querySelector('p').textContent=profileUrl;}
    }else if(button.dataset.history||button.hasAttribute('data-ca-more')){
      share.hidden=!!button.dataset.history;
      dialog.querySelector('h2').textContent=button.dataset.history?button.dataset.history+' rankings history':profile.querySelector('h1').textContent;
      dialog.querySelector('p').textContent=button.dataset.history?[button.querySelector('strong:last-of-type').innerText,button.querySelector('small').innerText].join(' · '):'';
      dialog.showModal();
    }
  });
})();
(() => {
  const toolbar=document.getElementById('ca-results');
  if(!toolbar)return;
  const root=toolbar.closest('.wc');
  const input=root.querySelector('[data-search]');
  const pills=root.querySelector('.wc-pills');
  const cards=[...root.querySelectorAll('.wc-card[data-item]')];
  const results=document.createElement('div');
  results.className='wc-grid wc-results ca-bench-grid';
  results.hidden=true;
  toolbar.after(results);
  const homes=cards.map(card=>card.parentElement);
  function update() {
    const active=!!(input.value.trim()||pills.querySelector('[aria-pressed=true]'));
    const visible=cards.filter(card=>!card.hidden);
    toolbar.querySelector('h2').textContent=visible.length+' Results';
    if(active===!toolbar.hidden)return;
    toolbar.hidden=results.hidden=!active;
    if(active)results.append(...cards);
    else {
      cards.forEach((card,index)=>homes[index].append(card));
      toolbar.querySelector('[data-sort]').firstChild.textContent='Hotness ';
    }
    for(const group of root.querySelectorAll('.wc-group'))group.hidden=active||!group.querySelector('[data-item]:not([hidden])');
  }
  new MutationObserver(update).observe(pills,{attributes:true,subtree:true,attributeFilter:['aria-pressed']});
  input.addEventListener('input',()=>queueMicrotask(update));
  toolbar.addEventListener('click',event=>{
    const button=event.target.closest('button');
    if(!button)return;
    if(button.hasAttribute('data-clear-results')){
      input.value='';
      pills.querySelector('[data-filter=""]').click();
      update();
    }else if(button.dataset.layout){
      results.classList.toggle('ca-list',button.dataset.layout==='list');
      for(const choice of toolbar.querySelectorAll('[data-layout]'))choice.setAttribute('aria-pressed',String(choice===button));
    }
  });
})();
(() => {
  const root = document.querySelector('.wb-competitions');
  if (!root) return;
  const find = selector => root.querySelector(selector);
  const all = selector => [...root.querySelectorAll(selector)];
  const params = new URLSearchParams(location.search);
  const age = row => {
    const parts=row.dataset.age.match(/(\d+|an?)\s*(minute|hour|day|week|month|year|min|mo|[mhdwy])s?\s+ago/i);
    if(!parts) return 0;
    const units={minute:1,min:1,m:1,hour:60,h:60,day:1440,d:1440,week:10080,w:10080,month:43200,mo:43200,year:525600,y:525600};
    return (Number(parts[1])||1)*units[parts[2].toLowerCase()];
  };
  const popup = (dialog, trigger, alignRight=false) => {
    const rect = trigger.getBoundingClientRect();
    dialog.showModal();
    dialog.style.left = Math.max(8, Math.min(innerWidth-dialog.offsetWidth-12,alignRight ? rect.right-dialog.offsetWidth : rect.left))+'px';
    dialog.style.top = Math.max(8, Math.min(rect.bottom,innerHeight-dialog.offsetHeight-16))+'px';
  };
  const filters = find('#ca-filters');
  if (filters) {
    const form = filters.querySelector('form');
    const search = find('.wb-search input');
    const results = find('#wb-results');
    const list = results.querySelector('.wb-results-list');
    const sorter = results.querySelector('select');
    const entries = [...list.children];
    const metadata = JSON.parse(find('#ca-metadata').textContent);
    const features = row => metadata[row.querySelector('a').pathname] || {};
    entries.forEach(row=>{
      row.dataset.search+=' '+(features(row).tags||[]).join(' ');
      const meta=row.querySelector('a small:last-child').textContent;
      const closing=meta.split(' · ').pop();
      if (/ (ago|to go)$/i.test(closing)) row.dataset.time=closing.toLowerCase();
    });
    const first = ['petfinder-ai-fur-good','5-day-ai-evaluation-intensive-course-with-google','playground-series-s6e12','generalist-gaming-agent','santa-2026'];
    const numbers = value => parseInt(value.replace(/[^0-9]/g,'')) || 0;
    const segments = {1:'Featured',2:'Research',5:'Getting Started',8:'Playground',10:'Community'};
    const orders = JSON.parse(find('#ca-order').textContent);
    let category = segments[params.get('hostSegmentIdFilter')] || params.get('category') || params.get('filter') || '';
    let selected = new FormData();
    const choose = label => {
      form.reset();
      for (const input of form.querySelectorAll('input[type=checkbox]')) input.checked = input.value===label;
      selected = new FormData(form);
      category = label;
    };
    choose(category);
    const matches = (value, row) => {
      const data = row.dataset;
      const ended = data.time.includes('ago');
      const info=features(row);
      const community = info.segment===10 || data.section.includes('Community');
      const choices = {'Active':!ended, 'Entered':data.joined==='1', 'Completed':ended,'Spotlight':data.section.includes('Introducing'),
        'Monetary':data.prize.startsWith('$'),'Medals':!!info.medals, 'Other':!data.prize.startsWith('$'), 'Featured':info.segment===1||!!+data.featured,
        'Research':info.segment===2,'Getting Started':info.segment===5||data.section==='Getting Started','Playground':info.segment===8,
        'Hackathons':data.type==='Hackathon','Community':community,'Open to Everyone':data.created==='0','Invitation Only':data.created==='1',
        'Your Competitions':data.created==='1','Cloneable Competitions':!!info.cloneable, 'Simulations':!!info.simulation};
      if (orders[value]?.includes(row.querySelector('a').pathname)) return true;
      return choices[value] ?? data.search.toLowerCase().includes(value.toLowerCase());
    };
    function refresh() {
      const terms = [search.value,selected.get('tag')].filter(Boolean).join(' ').toLowerCase().split(/\s+/);
      const groups = [...new Set(selected.keys())].filter(key=>key!=='tag');
      const labels = [...selected.values()].filter(Boolean);
      const filtering = !!(category || labels.length || search.value);
      find('.wb-sections').hidden = find('.wb-strip').hidden = filtering;
      find('.wb-actions')?.toggleAttribute('hidden',filtering);
      results.hidden = !filtering;
      if (!filtering) return;
      results.querySelector('b').textContent = labels.join(' · ') || category || search.value;
      const visible = entries.filter(row => {
        row.hidden = !terms.every(word=>row.dataset.search.toLowerCase().includes(word)) || !groups.every(key=>selected.getAll(key).some(value=>matches(value,row))) || (!groups.length && !!category && !category.startsWith('All ') && !matches(category,row));
        return !row.hidden;
      });
      function weight(row) {
        const data = row.dataset;
        const unit = {hour:1/24,day:1,week:7,month:30,year:365};
        const days = (numbers(data.time)||1) * (unit[data.time.match(/hour|day|week|month|year/)?.[0]]||1);
        switch(sorter.value) {
          case 'Closing Soon':return data.time.includes('to go') ? days : 10000;
          case 'Recently Completed':return data.time.includes('ago') ? days : 10000;
          case 'Reward':return -numbers(data.prize);
          case 'Hotness':case 'Total Teams':return -(features(row).teams??numbers(data.teams));
        }
        const ordered = labels.find(label => orders[label]);
        if (ordered) {
          const position = orders[ordered].indexOf(row.querySelector('a').pathname);
          return position < 0 ? 1000 + Number(data.index) : position;
        }
        const rank = first.indexOf(row.querySelector('a').pathname.split('/').pop());
        return rank<0 ? 100 + +data.index : rank;
      }
      visible.sort((left,right)=>weight(left)-weight(right)).forEach(row=>list.append(row));
      find('.wb-empty').hidden = !!visible.length;
    }
    search.oninput=sorter.onchange=refresh;
    form.onsubmit=event=>{event.preventDefault();selected=new FormData(form);category='';filters.close();refresh();};
    root.addEventListener('click',event=>{
      const button=event.target.closest('button');
      if(!button) return;
      const attrs=button.dataset;
      if(attrs.open==='wb-filters') popup(filters,button,true);
      else if(attrs.open==='wb-create' && !attrs.kindChoice) popup(find('#ca-type'),button);
      else if(attrs.filter || 'clear' in attrs){
        if (attrs.filter==='Featured') return;
        if ('clear' in attrs) {location.assign('/competitions');return;}
        choose(attrs.filter);refresh();search.scrollIntoView({block:'center'});
      } else return;
      event.stopImmediatePropagation();
    },true);
    refresh();
  }
  root.addEventListener('click',async event=>{
    const button=event.target.closest('button,a,dialog');
    if (!button) return;
    const data=button.dataset;
    if (button.matches('dialog') && event.target===button) {
      const rect=button.getBoundingClientRect();
      if(event.clientX<rect.left || event.clientX>rect.right || event.clientY<rect.top || event.clientY>rect.bottom) button.close();
    }
    if(data.menu){
      event.stopImmediatePropagation();
      const menu=find('#ca-options');
      menu.querySelector('[data-act]').dataset.href=data.menu;
      menu.querySelector('[data-act] span:last-child').textContent=[...document.querySelectorAll('#kg-saved a')].some(link=>link.pathname===data.menu)?'Remove bookmark':'Bookmark';
      find('#ca-collection input').value=data.menu;popup(menu,button,true);
    }
    if(data.kindChoice){
      find('#wb-create h2').textContent=data.kindChoice;
      const form=find('#wb-create form');
      form.dataset.action='create-competition';
      const mode=form.querySelector('input[type=hidden]');
      mode.name='format';mode.value=data.kindChoice;
      form.elements.title.parentElement.firstChild.textContent=(data.kindChoice==='Hackathon'?'Hackathon':'Competition')+' title';
    }
    if(data.open==='ca-collection') find('#ca-options').close();
    if(data.open==='ca-persona') find('#ca-identity').close();
    if(data.fileChoice){
      all('[data-file]').forEach(panel=>panel.hidden=panel.dataset.file!==data.fileChoice);
      all('[data-file-choice]').forEach(control=>control.setAttribute('aria-pressed',control===button));
    }
    if(data.open==='ca-download'){event.stopImmediatePropagation();popup(find('#ca-download'),button,true);}
    if(data.modelMenu) popup(find('#'+data.modelMenu),button,true);
    if(data.modelDownload){button.closest('dialog').close();find('#'+data.modelDownload).showModal();}
    if('maximize' in data){
      const expanded=find('.ca-files').classList.toggle('ca-expanded');
      button.setAttribute('aria-label',expanded?'Restore view':'Maximize view');
      button.firstElementChild.textContent=expanded?'fullscreen_exit':'fullscreen';
    }
    if(data.view){
      const panel=button.closest('[data-file]');
      panel.dataset.mode=data.view;
      panel.querySelectorAll('[data-view]').forEach(control=>control.setAttribute('aria-pressed',control===button));
    }
    if(data.resource){event.preventDefault();find('#'+data.resource).showModal();}
    if('collapse' in data){const open=!!find('details[open]');all('details').forEach(panel=>panel.open=!open);button.title=open?'Expand all':'Collapse all';}
    if(data.profile){const modal=find('#ca-person');modal.querySelector('h2').textContent=button.textContent;modal.querySelector('p').textContent=data.profile+' · '+button.parentElement.innerText.replace(button.innerText,'').replace(/^\s*·?\s*/,'');modal.showModal();}
    if('commentMenu' in data){find('#ca-comment-menu [data-anchor]').dataset.anchor='comment-'+data.commentMenu;find('#ca-comment-menu').showModal();}
    if('comment' in data){
      const response=await fetch('/api/competitions/comment-vote',{method:'POST',body:new URLSearchParams({href:location.pathname,position:data.comment})});
      if(response.ok){const {active}=await response.json();button.setAttribute('aria-pressed',active);button.lastElementChild.textContent=Number(data.count)+Number(active);find('.ca-thread select').dispatchEvent(new Event('change'));}
    }
    if('reaction' in data){
      const response=await fetch('/api/competitions/reaction',{method:'POST',body:new URLSearchParams({href:location.pathname,choice:data.reaction})});
      if(!response.ok)return;
      const {choice}=await response.json();
      all('[data-reaction]').forEach(chip=>{
        const picked=choice===Number(chip.dataset.reaction);
        chip.setAttribute('aria-pressed',chip.dataset.count===undefined?choice>=0:picked);
        if(chip.dataset.count!==undefined)chip.lastElementChild.textContent=Number(chip.dataset.count)+Number(picked);
      });
    }
    if(data.notebook||data.saveResource){
      const response=await fetch('/api/competitions/resource/'+(data.notebook?'vote':'bookmark'),{method:'POST',body:new URLSearchParams({href:data.notebook||data.saveResource})});
      if(!response.ok)return;
      const result=await response.json();
      if(data.notebook){button.setAttribute('aria-pressed',result.active);button.lastElementChild.textContent=result.count;}
      else {button.textContent=result.active?'Remove bookmark':'Bookmark';button.closest('article').dataset.saved=Number(result.active);button.closest('dialog').close();}
      find('.ca-related select').dispatchEvent(new Event('change'));
    }
  },true);
  all('[data-column-index]').forEach(input=>input.onchange=()=>{
    const panel=input.closest('[data-file]');
    const count=panel.querySelectorAll('[data-column-index]:checked').length;
    if(!count){input.checked=true;return;}
    panel.querySelectorAll('td:nth-child('+input.dataset.columnIndex+')').forEach(cell=>cell.hidden=!input.checked);
    panel.querySelector('nav [data-open]').firstChild.textContent=count+' of '+panel.querySelectorAll('[data-column-index]').length+' columns ';
  });
  const comments=find('#ca-comments');
  if(comments){
    const order=[...comments.children];
    find('.ca-thread select').onchange=event=>{
      const rows=[...order];
      if(event.target.value==='Most Votes') rows.sort((left,right)=>Number(right.querySelector('.wb-vote span:last-child').textContent)-Number(left.querySelector('.wb-vote span:last-child').textContent));
      if(event.target.value==='Newest') rows.sort((left,right)=>age(left)-age(right));
      rows.forEach(row=>comments.append(row));
    };
  }
  const related=find('.ca-related');
  if(related?.querySelector('select') && related.querySelector('input')){
    const rows=all('.ca-related article');
    const search=related.querySelector('input');
    const sort=related.querySelector('select');
    function update(){
      const current=related.querySelector('[aria-current]').textContent;
      const filtered=rows.filter(row=>!(row.hidden=(current!=='All' && !(current==='Bookmarks' && row.dataset.saved==='1'))||!row.querySelector('a').textContent.toLowerCase().includes(search?.value.toLowerCase()||'')||(find('[data-scored]')?.checked&&!row.dataset.score.startsWith('Score:'))||(find('[data-medals]')?.checked&&row.dataset.pinned!=='1')));
      related.querySelector(':scope>p').hidden=!!filtered.length;
      const score=row=>Number(row.textContent.match(/score: ([\d.]+)/i)?.[1]||0);
      if(sort.selectedIndex===1)filtered.sort((left,right)=>score(right)-score(left));
      if(sort.value==='Most Votes')filtered.sort((left,right)=>Number(right.querySelector('.wb-vote span:last-child').textContent)-Number(left.querySelector('.wb-vote span:last-child').textContent));
      if(sort.value==='Recently Updated')filtered.sort((left,right)=>age(left)-age(right));
      all('.ca-group').forEach(label=>label.remove());
      if(search)filtered.sort((left,right)=>right.dataset.pinned-left.dataset.pinned);
      let last;
      filtered.forEach(row=>{
        if(search&&last!==row.dataset.pinned){
          last=row.dataset.pinned;
          const heading=document.createElement('small');heading.className='ca-group';heading.textContent=last==='1'?'Pinned notebooks':'Unpinned notebooks';row.parentElement.append(heading);
        }
        row.parentElement.append(row);
      });
      rows.filter(row=>row.hidden).forEach(row=>row.parentElement.append(row));
    }
    if(search)search.oninput=update;
    sort.onchange=update;
    all('#ca-code-filter input').forEach(input=>input.onchange=update);
    update();
    if(/^#resource-\d+$/.test(location.hash))find(location.hash)?.showModal();
    related.querySelectorAll('nav button').forEach(button=>button.onclick=()=>{related.querySelector('[aria-current]').removeAttribute('aria-current');button.setAttribute('aria-current','page');update();});
  }
  const detail=find('.wb-detail');
  if(detail?.hasAttribute('data-guest')){
    detail.addEventListener('click',event=>{
      if(!event.target.closest('[data-act],[data-comment],[data-reaction],[data-notebook],[data-save-resource],[data-open="wb-topic"]'))return;
      event.preventDefault();
      event.stopPropagation();
      location.assign('/account/login');
    },true);
  }
  if(detail && !detail.dataset.item.endsWith('/titanic') && location.pathname.includes('/overview/')){
    const normalize=text=>text.toLowerCase().replace(/[^a-z0-9]/g,'');
    const slug=normalize(location.pathname.split('/').pop());
    const section=all('[id]').find(node=>normalize(node.id)===slug);
    if(section)document.fonts.ready.then(()=>section.scrollIntoView());
  }
  if(detail?.dataset.item==='/competitions/titanic'){
    if(!location.pathname.endsWith('/data') && !location.pathname.endsWith('/overview/evaluation') && !location.pathname.endsWith('/leaderboard')){
      for(const group of ['hub','more'])document.querySelector(`[data-group="${group}"][aria-expanded="false"]`)?.click();
    }
    const bar=find('.wb-detail>.wb-byline');
    const compact=()=>detail.classList.toggle('ca-compact',window.scrollY>246);
    bar.dataset.heading=find('.wb-title h1').textContent;
    window.addEventListener('scroll',compact,{passive:true});
    if(location.pathname.includes('/titanic/overview/')) document.fonts.ready.then(()=>{
      const section=document.getElementById(location.pathname.split('/').pop());
      const format=section?.id==='evaluation' && all('#description h2').find(heading=>heading.textContent.trim().startsWith('Submission File Format'));
      const target=format||section;
      if(target){
        const align=()=>window.scrollBy(0,target.getBoundingClientRect().top-(format?241:166));
        align();compact();requestAnimationFrame(align);
        if(format)detail.classList.add('ca-evaluation');
      }
    });
  }
  if(location.pathname.endsWith('/overview/fa-qs'))find('#faqs')?.scrollIntoView();
})();

(() => {
  const root = document.querySelector('.nb');
  if (!root) return;
  const get = (selector, parent=root) => parent.querySelector(selector);
  const all = (selector, parent=root) => Array.from(parent.querySelectorAll(selector));
  const path = root.dataset.path;
  const course = root.dataset.course;
  const params = new URLSearchParams(location.search);
  const post = async (route, data) => {
    const result = await fetch('/api/'+route, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
    if (!result.ok) throw new Error('Unable to save changes. Please try again.');
    return result.json();
  };
  const more = document.getElementById('kg-more');
  if (more && !more.hidden !== (root.dataset.more==='1')) {
    more.hidden = root.dataset.more!=='1';
    document.querySelector('[data-group="more"]').setAttribute('aria-expanded',String(!more.hidden));
  }

  if (root.id==='nb-catalog') {
    const search = get('.nb-search input');
    const dialog = get('#nb-filters');
    const results = get('.nb-results');
    const sections = all('.nb-category');
    const books = all('[data-notebook]').map(card => ({card, group:card.closest('section'), preview:!card.hidden}));
    const matchTag = (card, tag) => {
      const tags = card.dataset.tags.toLowerCase().split('|');
      switch(tag) {
        case 'All notebooks': return true;
        case 'Your Work': return tags.includes('your work');
        case 'Bookmarks': return card.dataset.saved==='1';
        case 'Recently Viewed': return Number(card.dataset.viewed)>0;
        case 'GPU': case 'TPU': return tags.some(value => value.includes(tag.toLowerCase()));
        case 'NLP': return tags.some(value => ['nltk','nlp','natural language processing'].includes(value)) || /llm/i.test(card.dataset.notebook);
        default: return tags.includes(tag.toLowerCase());
      }
    };
    const render = () => {
      const query = search.value.trim().toLowerCase();
      const filters = params.getAll('filter');
      const active = !!(query || filters.length);
      all('.nb-chip').forEach(button => button.setAttribute('aria-pressed',String(filters.includes(button.dataset.filter))));
      sections.forEach(section => section.hidden=active || !get('.nb-heading button',section).textContent);
      results.hidden=!active;
      const matches = [];
      for (const record of books) {
        const {card,group,preview} = record;
        const text = [card.dataset.tags,card.dataset.notebook,card.textContent].join(' ').toLowerCase();
        const fits = query.split(/\s+/).every(word => text.includes(word)) && filters.every(tag => matchTag(card,tag));
        card.hidden = active ? !fits : !preview;
        if (active && fits) matches.push(card);
        else get('.nb-grid',group).append(card);
      }
      if (filters.includes('Recently Viewed')) matches.sort((left,right)=>Number(right.dataset.viewed)-Number(left.dataset.viewed));
      get('.nb-grid',results).replaceChildren(...matches);
      get('h2',results).textContent = matches.length ? `${filters.join(', ') || 'Notebooks'} (${matches.length})` : 'No notebooks found';
      history.replaceState(null,'',location.pathname+(params.size ? '?'+params : ''));
    };
    search.value = params.get('q') || params.get('search') || '';
    search.oninput = () => {
      if (search.value) params.set('q', search.value); else params.delete('q');
      params.delete('search');
      render();
    };
    all('[data-filter]').forEach(button => button.onclick=()=>{
      const tag=button.dataset.filter;
      const remove=params.get('filter')===tag;
      params.delete('filter');
      if (!tag || tag==='All notebooks') { search.value=''; params.delete('q'); params.delete('search'); }
      if (tag && !remove) params.set('filter',tag);
      render();
      if (button.classList.contains('nb-end')) search.scrollIntoView({block:'center'});
    });
    get('[data-filters]').onclick=()=>{
      all('input',dialog).forEach(input=>input.checked=params.getAll('filter').includes(input.value));
      dialog.returnValue=''; dialog.showModal();
    };
    dialog.onclose=()=>{
      if(dialog.returnValue!=='apply') return;
      params.delete('filter');
      all('input:checked',dialog).forEach(input=>params.append('filter',input.value));
      render();
    };
    render();
  }

  const closeMenus = () => all('.nb-pop').forEach(menu=>menu.hidden=true);
  document.addEventListener('click', event=>{if(!event.target.closest('.nb-options')) closeMenus()});
  document.addEventListener('keydown', event=>{if(event.key==='Escape') closeMenus()});
  const variables = new Map();
  function valueOf(expression) {
    expression=expression.trim();
    if (variables.has(expression)) return variables.get(expression);
    if (/^(['"]).*\1$/.test(expression)) return expression.slice(1,-1);
    if (/^-?\d+(\.\d+)?$/.test(expression)) return Number(expression);
    const match=expression.match(/^([\w.]+)\s*(\*\*|[+*/%-])\s*(.+)$/);
    if (!match || expression.length>300) return expression;
    const left=valueOf(match[1]);
    const right=valueOf(match[3]);
    if (typeof left!=='number' || typeof right!=='number') return expression;
    return ({'+':left+right,'-':left-right,'*':left*right,'/':left/right,'**':left**right,'%':left%right})[match[2]];
  }
  function run(cell) {
    const code=get('textarea',cell)?.value ?? get('pre',cell).textContent;
    const output=get('.nb-result',cell);
    const lines=[];
    for(const raw of code.split('\n')) {
      const line=raw.trim();
      if(!line || /^(#|import |from |for )/.test(line)) continue;
      const assignment=line.match(/^(\w+)\s*=\s*(.+)$/);
      if(assignment) { variables.set(assignment[1],valueOf(assignment[2])); continue; }
      if(line==='print(files)') lines.push(root.dataset.path?.includes('titanic') ? "['train.csv', 'test.csv', 'gender_submission.csv']" : '[]');
      else if(line==='train_data.head()') lines.push('   PassengerId  Survived  Pclass     Sex   Age\n0            1         0       3    male    22\n1            2         1       1  female    38\n2            3         1       3  female    26\n3            4         1       1  female    35\n4            5         0       3    male    35');
      else if(line==='iris.head()') lines.push('   SepalLengthCm  SepalWidthCm  PetalLengthCm  PetalWidthCm      Species\n1            5.1           3.5            1.4           0.2  Iris-setosa\n2            4.9           3.0            1.4           0.2  Iris-setosa');
      else lines.push(valueOf(line.match(/^print\((.*)\)$/)?.[1] ?? line));
    }
    output.hidden=false; output.textContent=lines.join('\n') || 'Execution completed';
  }
  const editor = get('.nb-cells');
  function addCell(kind,text='') {
    const fragment=get('#nb-'+kind).content.cloneNode(true);
    const input=get('textarea',fragment);
    input.value=text;
    input.rows=Math.min(30,Math.max(3,text.split('\n').length+1));
    editor.append(fragment);input.focus();
  }
  if(editor) {
    const dialog=get('dialog');
    get('[data-save]').onclick=()=>{dialog.returnValue='';dialog.showModal()};
    dialog.onclose=async()=>{
      if(dialog.returnValue!=='save')return;
      const cells=all('.nb-cell',editor).map(cell=>({kind:cell.dataset.kind,text:get('textarea',cell).value,output:get('.nb-result',cell).textContent}));
      const saved=await post('code/save',{path,parent:root.dataset.parent,title:get('.nb-title').value,note:get('input',dialog).value,cells});
      location.assign(saved.path);
    };
    const upload=get('input[type=file]');
    upload.onchange=async()=>{
      const file=upload.files[0];if(!file)return;
      try {
        const data=await file.text();
        const cells=file.name.endsWith('.py') ? [{cell_type:'code',source:data}] : JSON.parse(data).cells;
        if (!cells?.length || cells.length>200) throw new Error();
        editor.replaceChildren();
        cells.forEach(item=>addCell(item.cell_type==='markdown'?'markdown':'code',Array.isArray(item.source)?item.source.join(''):item.source));
        get('.nb-title').value=file.name.replace(/\.(ipynb|py)$/,'');
      } catch { window.alert('Please select a valid notebook or Python file.'); }
    };
    if(params.has('import')) upload.parentElement.style.background='#fbf7ef';
  }
  root.addEventListener('keydown',event=>{
    if(event.shiftKey && event.key==='Enter' && event.target.closest('[data-kind="code"]')) {
      event.preventDefault();run(event.target.closest('.nb-cell'));
    }
  });
  const comment=get('.nb-comment');
  if(comment) comment.onsubmit=async event=>{
    event.preventDefault();const body=get('textarea',comment).value.trim();if(!body)return;
    await post('code/comment',{path,body});location.reload();
  };
  root.addEventListener('click',async event=>{
    const button=event.target.closest('button');if(!button)return;
    const data=button.dataset;
    const section=button.closest('.nb-learning');
    if('menu' in data) {
      const menu=button.nextElementSibling;const open=menu.hidden;closeMenus();menu.hidden=!open;
    } else if(data.vote) {
      const update=await post('code/vote',{path:data.vote});
      button.lastElementChild.textContent=update.votes;button.setAttribute('aria-pressed',String(!!update.voted));
    } else if(data.bookmark) {
      const update=await post('code/bookmark',{path:data.bookmark});
      button.lastElementChild.textContent=update.saved?'Remove Bookmark':'Bookmark';
      const card=button.closest('.nb-card');if(card)card.dataset.saved=update.saved;
      closeMenus();
    } else if(data.copy) {
      await navigator.clipboard.writeText(location.origin+data.copy);button.lastChild.textContent='Link copied';
    } else if('collapse' in data) {
      const folded=get('.nb-columns').classList.toggle('nb-fold');button.setAttribute('aria-label',folded?'Expand sidebar':'Collapse sidebar');
    } else if(data.delete) {
      await post('code/delete-comment',{path,id:data.delete});location.reload();
    } else if('run' in data) run(button.closest('.nb-cell'));
    else if('all' in data) all('[data-kind="code"]').forEach(run);
    else if(data.add) addCell(data.add);
    else if('remove' in data) {button.closest('.nb-cell').remove();if(!editor.children.length)addCell('code')}
    else if('about' in data) get('dialog',section).showModal();
    else if(data.layout) {
      get('.nb-grid',section).className='nb-grid nb-'+data.layout;
      all('[data-layout]',section).forEach(item=>item.setAttribute('aria-pressed',String(item===button)));
      if(!document.querySelector('[data-learn-guest]'))await post('learn/layout',{section:section.dataset.section,layout:data.layout});
    } else if(data.start) {
      if(button.closest('[data-learn-guest]'))return location.assign('/account/login');
      await post('learn/start',{course});location.assign(data.tutorial||course+'?lesson='+data.start);
    } else if(data.complete) {
      if(button.closest('[data-learn-guest]'))return location.assign('/account/login');
      await post('learn/'+data.complete,{course,position:Number(get('[data-position]').dataset.position)});location.assign(course);
    }
  });
})();
