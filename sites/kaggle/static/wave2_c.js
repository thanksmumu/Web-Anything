(() => {
  const submission=document.querySelector('#wb-submit form');
  if(submission) {
    if(new URLSearchParams(location.search).has('submit')) document.querySelector('[data-open="wb-submit"]')?.click();
    submission.addEventListener('submit',async event=>{
      if(submission.dataset.validated){delete submission.dataset.validated;return;}
      event.stopImmediatePropagation();event.preventDefault();
      const file=submission.elements.file.files[0];
      const csv=file?await file.slice(0,2000000).text():submission.elements.csv.value;
      const lines=csv.trim().split(/\r?\n/).filter(Boolean);
      const titanic=/^\/(c|competitions)\/titanic(?:\/|$)/.test(location.pathname);
      const headerOK=!titanic || lines[0]==='PassengerId,Survived';
      const valid=headerOK && lines.length>1 && lines.every(line=>line.split(',').length===2) && lines.slice(1).every(line=>/^\s*\d+\s*,\s*[01]\s*$/.test(line));
      if(valid){submission.dataset.validated='yes';setTimeout(()=>submission.requestSubmit(),0);return;}
      const message=submission.querySelector('[role=alert]')||document.createElement('p');
      message.setAttribute('role','alert');message.textContent=headerOK?'Include a CSV header and at least one prediction.':'Expected CSV columns: PassengerId,Survived';submission.append(message);
    });
  }
  const root = document.querySelector('.wc');
  if(!root)return;
  if(root.querySelector('.wc-work,.wc-org,.grant-page')){
    const expanded=['/work','/work/discussions','/organizations/nfl','/organizations/kaggle','/organizations/google-quantum-ai'].includes(location.pathname);
    const toggle=document.querySelector('[data-group=work]');
    if(toggle){toggle.setAttribute('aria-expanded',String(expanded));toggle.setAttribute('aria-label',(expanded?'Collapse':'Expand')+' Your Work');document.querySelector('#kg-work').hidden=!expanded;}
  }
  if (root.querySelector('.wc-doc,.wc-variation[data-more="true"]') || location.pathname==='/work') {
    const more=document.querySelector('[data-group=more]');
    if(more){more.setAttribute('aria-expanded','true');document.querySelector('#kg-more').hidden=false;}
    if(root.querySelector('.wc-doc')){
      document.querySelector('[data-group=hub]')?.setAttribute('aria-expanded','true');
      document.querySelector('#kg-hub').hidden=false;
      document.querySelector('#kg-more a[href="/docs/competitions"]')?.setAttribute('aria-current','page');
    }
  }
  const find = selector => root.querySelector(selector);
  const all = selector => [...root.querySelectorAll(selector)];
  const items = all('[data-item]');
  const variation=find('[data-version]');
  if(location.pathname==='/discussions'||location.pathname==='/discussions/general'){
    for(const group of ['more','work']){
      const button=document.querySelector(`[data-group="${group}"]`),panel=document.getElementById('kg-'+group);
      if(button&&panel){button.setAttribute('aria-expanded','false');panel.hidden=true;}
    }
  }
  if(variation){
    find('[data-expand-model]')?.addEventListener('click',event=>{
      const control=event.currentTarget;
      const expanded=control.parentElement.classList.toggle('expanded');
      control.setAttribute('aria-expanded',String(expanded));
      control.querySelector('span:last-child').textContent=expanded?'Read less':'Read more';
    });
    find('[data-file-tree]')?.addEventListener('click',()=>{const tree=find('.wc-file-layout aside');tree.hidden=!tree.hidden});
    variation.onchange=()=>location.assign(variation.value);
    all('[data-framework]').forEach(button=>button.onclick=()=>{
      if(button.getAttribute('aria-pressed')!=='true')location.assign(button.dataset.destination);
    });
    find('[data-part-copy]').onclick=async event=>{
      const code=find('#download-part pre');
      try{await navigator.clipboard.writeText(code.textContent);event.target.textContent='Copied'}catch{getSelection().selectAllChildren(code)}
    };
  }
  const directory=find('[data-directory]');
  function paginate(selected=1){
    if(!directory)return;
    const pages=find('.wc-pages');
    const matches=all('[data-directory] [data-item]').filter(item=>!item.hidden);
    const pageSize=directory.dataset.directory==='members'?40:20;
    const total=Math.ceil(matches.length/pageSize);
    matches.forEach((item,index)=>item.classList.toggle('off-page',Math.floor(index/pageSize)+1!==selected));
    pages.replaceChildren();
    if(total<2)return;
    for(let index=1;index<=total;index++){
      const control=document.createElement('button');control.textContent=index;
      control.setAttribute('aria-label','Go to page '+index);
      if(index===selected)control.setAttribute('aria-current','page');
      control.onclick=()=>{paginate(index);directory.scrollIntoView({block:'start'})};pages.append(control);
    }
  }
  paginate();
  const info = find('#wc-info');
  const search = find('[data-search]');
  find('[data-markdown]')?.addEventListener('click', async event=>{
    const contents=all('.wc-doc article :is(h2,h3,h4,h5,p,li)').map(node=>{
      const marker=node.parentElement.tagName==='OL' ? Array.from(node.parentElement.children).indexOf(node)+1+'. ' : '- ';
      const prefix=node.tagName==='LI'?marker:node.tagName==='P'?'':'#'.repeat(Number(node.tagName[1])-1)+' ';
      return prefix+node.innerText;
    }).join('\n\n');
    await navigator.clipboard.writeText(contents);event.currentTarget?.setAttribute('title','Copied');find('[data-markdown]').textContent='Copied';
  });
  let filter = '';
  let facets = {};
  root.querySelectorAll('[data-dataset-vote]').forEach(button=>button.onclick=async()=>{
    if(root.dataset.guest==='1'){location.assign('/account/login');return;}
    button.disabled=true;
    try{
      const data=new FormData();data.set('href',button.dataset.datasetVote);
      const response=await fetch('/api/wave2-b/upvote',{method:'POST',body:data});
      if(!response.ok)return;
      const result=await response.json();button.setAttribute('aria-pressed',String(result.active));
      button.lastElementChild.textContent=result.count;button.closest('[data-item]').dataset.votes=result.count;
    }finally{button.disabled=false;}
  });
  const signout=document.querySelector('[data-boundary="Sign Out"]');
  if (signout) signout.addEventListener('click', async event=>{
    event.stopPropagation();
    const response=await fetch('/work/signout',{method:'POST'});
    if (response.ok) location.replace('/account/login');
  });

  function show(dialog) {
    root.querySelector('dialog[open]')?.close();
    dialog.showModal();
  }

  function dropdown(dialog,button) {
    dialog.classList.add('wc-dropdown');
    dialog.style.visibility='hidden';
    show(dialog);
    const rect=button.getBoundingClientRect();
    dialog.style.left=Math.max(8,Math.min(rect.left,innerWidth-dialog.offsetWidth-12))+'px';
    dialog.style.top=Math.max(8,Math.min(rect.bottom+6,innerHeight-dialog.offsetHeight-54))+'px';
    dialog.style.visibility='';
    dialog.onclick=event=>{if(event.target===dialog && !dialog.matches(':hover')) dialog.close();};
    dialog.onclose=()=>{dialog.classList.remove('wc-dropdown');dialog.removeAttribute('style');};
  }

  function options(title, choices, choose) {
    info.querySelector('h2').textContent = title;
    const panel = info.querySelector('div');
    panel.replaceChildren();
    choices.forEach(choice => {
      const option = document.createElement('button');
      option.className = 'wc-option';
      option.textContent = choice;
      option.onclick = () => {info.close(); choose(choice)};
      panel.append(option);
    });
    show(info);
  }

  function refresh() {
    const term = search?.value.toLowerCase().trim() || '';
    for (const item of items) {
      const contents = (item.textContent+' '+Object.values(item.dataset).join(' ')).toLowerCase();
      item.hidden = !contents.includes(term) || !contents.includes(filter.toLowerCase()) ||
        Object.values(facets).some(values => values.length && !values.some(value=>contents.includes(value.toLowerCase())));
      if(item.hidden && item.querySelector('input[name=href]')) item.querySelector('input[name=href]').checked=false;
    }
    for (const group of all('.wc-group')) group.hidden = !group.querySelector('[data-item]:not([hidden])');
    if (find('.wc-empty')) find('.wc-empty').hidden = items.some(item => !item.hidden);
    if(find('#selection')) selection();
    paginate();
  }

  function select(button, value) {
    all('[aria-pressed].wc-option,.wc-pills [aria-pressed]').forEach(el => el.removeAttribute('aria-pressed'));
    filter = filter === value ? '' : value;
    button.setAttribute('aria-pressed', String(!!filter));
    refresh();
  }

  function selection() {
    const selected = all('#selection input:checked');
    find('.wc-selection span').textContent = selected.length+' selected';
    all('.wc-selection button').forEach(btn => btn.disabled = !selected.length);
    all('#collection input[type=hidden]').forEach(input => input.remove());
    selected.forEach(input => {
      const copy = document.createElement('input');
      copy.type='hidden'; copy.name='href'; copy.value=input.value;
      find('#collection form').append(copy);
    });
  }

  const work = {
    Project:['Project'],Solution:['Solution'],Hackathon:['Hackathon'],
    Tags:['Arts and Entertainment','Beginner','Business','Cancer','Classification','Competition Gateway','Computer Science','Computer Vision','Data Visualization','Docker Proxy','Earth and Nature','Education','GPU','Image','Matplotlib','NLP','NumPy','Personal Benchmark','Pre-Trained Model','Programming','Python','TPU','pandas'],
    Type:find('[data-tab="datasets"]')?['BigQuery','CSV','JSON','Parquet','SQLite']:['Notebooks','Datasets','Models','Competitions','Topics','Comments','Benchmarks','Benchmark Tasks'],
    Owner:['Created by you','Collaborations'],Privacy:['Private','Public'],Groups:[],Language:['Python','R'],
    Role:['Participant','Host','Judge'],Status:['Active','Completed','Unlaunched'],Profile_visibility:['Visible','Hidden'],
    Post_type:['Topics','Comments'],Size:['Small (<10MB)','Medium (10MB to 1GB)','Large (>1GB)'],License:['Creative commons','GPL','Open Database','Other']
  };
  if(directory){
    if(directory.dataset.directory==='benchmarks')work.Type=['Benchmark','Task'];
    if(directory.dataset.directory==='models'){
      work.Size=['1 Variation ','2 Variations','3 Variations','4 Variations'];
      work.Task=['Image','Text','Classification','Translation','Generation','Audio','Embedding','Vision'];
      work.Language=['English','Multilingual','Chinese','French','Japanese','Spanish'];
    }
  }
  function workMenu(button) {
    const dialog=find('#allfilters'), form=dialog.querySelector('form'), sections=form.querySelector('[data-sections]');
    const key=button.dataset.work, full=key==='all';
    const keys=full?all('[data-work]:not([data-work=all])').map(btn=>btn.dataset.work):[key];
    sections.replaceChildren();
    const apply=()=>{
      for(const name of keys){
        facets[name]=new FormData(form).getAll(name).filter(Boolean);
        find(`[data-work="${name}"]`).setAttribute('aria-pressed',String(facets[name].length>0));
      }
      find('[data-work=all]').setAttribute('aria-pressed',String(Object.values(facets).some(group=>group.length)));
      dialog.close(); refresh();
    };
    for(const name of keys){
      const section=document.createElement('details');section.open=true;
      const heading=document.createElement('summary');heading.textContent=name.replace('_',' ');section.append(heading);
      if(name==='Tags' || name==='Groups'){
        const search=document.createElement('input');search.type='search';search.placeholder='Search';search.setAttribute('aria-label','Search '+name);section.append(search);
        search.oninput=()=>section.querySelectorAll('label').forEach((label,index)=>label.hidden=search.value ? !label.textContent.toLowerCase().includes(search.value.toLowerCase()) : full && index>=5 && !label.querySelector('input').checked);
      }
      const choices=full || name==='Tags'?work[name]:['',...work[name]];
      for (const value of choices){
        const label=document.createElement('label'),input=document.createElement('input');
        input.type=full || name==='Tags'?'checkbox':'radio';input.name=name;input.value=value;
        input.checked=value?!!facets[name]?.includes(value):!facets[name]?.length;
        label.append(input,value||'Any');section.append(label);
        if(full && name==='Tags' && section.querySelectorAll('label').length>5 && !input.checked)label.hidden=true;
        if(input.type==='radio')input.onclick=apply;
      }
      sections.append(section);
    }
    form.onsubmit=event=>{event.preventDefault();apply()};
    form.onreset=event=>{event.preventDefault();sections.querySelectorAll('input').forEach(input=>{input.checked=false;if(input.type==='search'){input.value='';input.oninput();}})};
    form.lastElementChild.hidden=!full && key!=='Tags';
    if(full)show(dialog);else dropdown(dialog,button);
  }
  search?.addEventListener('input',refresh);
  find('[data-all]')?.addEventListener('change',event => {
    all('#selection [data-item]:not([hidden]) input').forEach(input => input.checked=event.target.checked);
    selection();
  });
  find('#selection')?.addEventListener('change',selection);
  root.addEventListener('click',async event => {
    const button = event.target.closest('button');
    if (!button) return;
    const data = button.dataset;
    if ('close' in data) button.closest('dialog').close();
    if (data.open==='create') dropdown(find('#create'),button);
    else if (data.open) show(document.getElementById(data.open));
    if ('filter' in data) select(button,data.filter);
    if ('quick' in data) {
      const activate=button.getAttribute('aria-pressed')!=='true';
      for(const chip of all('[data-quick]')){
        const chosen=activate && chip===button;
        chip.setAttribute('aria-pressed',String(chosen));
        facets[chip.dataset.work]=chosen?[chip.dataset.work]:[];
      }
      find('[data-work=all]').setAttribute('aria-pressed',String(Object.values(facets).some(values=>values.length)));
      refresh();
    } else if (data.work) workMenu(button);
    if(data.share) {
      const choices=['Copy link'];
      if(data.bookmark)choices.unshift(data.saved==='1'?'Remove Bookmark':'Bookmark');
      options('More options',choices,async label=>{
        if(label==='Copy link'){
          const link=new URL(data.share,location.origin).href;
          try {await navigator.clipboard.writeText(link);button.title='Link copied';}catch{window.prompt('Copy link',link)}
        }else{await fetch('/api/community/bookmark/'+data.bookmark,{method:'POST'});location.reload();}
      });
    }
    if (data.facet) {
      const field = {Models:'models',Creators:'creator',Task:'tags'}[data.facet];
      const values = new Set(items.flatMap(item=>(item.dataset[field]||'').split('|').map(v=>v.trim().replace(/^(Organization|Kaggler) /,''))).filter(Boolean));
      options(data.facet,['All',...values],label=>select(button,label==='All'?'':label));
    }
    if (data.sort) options('Sort by',data.sort.split(','),label => {
      button.firstChild.textContent=label+' ';
      const key = {'Most Votes':'votes','Most Comments':'comments','Newest':'id','Recently Created':'id','Recently Posted':'id','Hotness':'votes','Oldest':'id'}[label];
      const sorted = items.slice();
      if (key) sorted.sort((a,b)=>Number(b.dataset[key])-Number(a.dataset[key]));
      if (label==='Title') sorted.sort((a,b)=>a.innerText.localeCompare(b.innerText));
      if (label==='Oldest') sorted.reverse();
      for(const group of all('.wc-results')) group.append(...sorted.filter(item=>item.parentElement===group));
      paginate();
    });
    if (data.action) {
      if (button.closest('.wc[data-guest="1"]')) {
        window.location.assign('/account/login');
        return;
      }
      button.disabled=true;
      const response = await fetch('/api/community/'+data.action,{method:'POST'});
      button.disabled=false;
      if (!response.ok) return;
      const active = button.getAttribute('aria-pressed')!=='true';
      button.setAttribute('aria-pressed',String(active));
      if (data.action.startsWith('bookmark') || data.action.startsWith('follow')) location.reload();
      else {
        const count=button.querySelector('span:last-child');
        count.textContent=Number(count.textContent)+(active?1:-1);
        const parent=button.closest('[data-item]');
        if (parent) parent.dataset.votes=count.textContent;
      }
    }
    if ('scroll' in data) {
      const rail = find('.wc-carousel .wc-pills');
      rail.scrollBy({left:rail.scrollLeft+rail.clientWidth>=rail.scrollWidth-2 ? -rail.scrollWidth : rail.clientWidth*.75,behavior:'smooth'});
    }
    if ('column' in data) {
      const index=Number(data.column), direction=data.order==='desc'?1:-1;
      button.dataset.order=direction===1?'asc':'desc';
      const value=row=>row.cells[index].innerText.split('\n')[0];
      find('tbody').append(...all('tbody tr').sort((a,b)=>value(a).localeCompare(value(b),'en',{numeric:true})*direction));
    }
    if (data.badge) {
      info.querySelector('h2').textContent=data.badge;
      const image=button.querySelector('img').cloneNode(); image.width=140;
      const years=data.badge.match(/^(\d+) Years? on Kaggle/);
      const close=document.createElement('button');close.className='wc-btn dark';close.dataset.close='';close.textContent='Close';
      const message=document.createElement('p');message.className='wc-qualification';
      message.textContent=years?`Active on Kaggle for more than ${years[1]} year${years[1]==='1'?'':'s'}.`:button.classList.contains('earned')?'Achieved':'Not yet earned';
      info.querySelector('div').replaceChildren(image,message,close);
      show(info);
    }
    if ('copy' in data) {
      try {await navigator.clipboard.writeText(location.href); button.textContent='Link copied'}
      catch {button.textContent=location.href}
    }
    if ('remove' in data) options('Delete selected items?',['Cancel','Delete'], async choice => {
      if (choice==='Delete') {
        const contents = new FormData(find('#selection'));
        contents.set('tab',location.pathname.split('/')[2] || 'overview');
        const response=await fetch('/work/remove',{method:'POST',body:contents});
        if(!response.ok){options('Unable to delete selected items',['Close'],()=>{});return;}
        location.reload();
      }
    });
  });
  if (location.search.includes('create=task') && find('#task')) show(find('#task'));
  if (location.search.includes('new=true') && find('#writeup')) show(find('#writeup'));
  if (new URLSearchParams(location.search).get('create')==='true') {
    const modal=find('#benchmark,#topic'); if (modal) show(modal);
  }
  const active = find('.wc-carousel .selected');
  if (active) active.parentElement.scrollLeft = active.offsetLeft-active.parentElement.offsetLeft;
})();
