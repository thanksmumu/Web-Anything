(() => {
  const root=document.querySelector('.directory-browser');
  if (!root) return;
  const find=selector=>root.querySelector(selector);
  const list=find('.dir-list');
  const entries=[...list.querySelectorAll('.dir-row')];
  const search=find('.dir-search input');
  const order=find('select');
  const filters=find('#dir-filter');
  const form=filters.querySelector('form');
  const guest=root.dataset.guest==='1';
  const original=search?.defaultValue || '';
  let scope='All',kind='',criteria=[];
  function refresh(){
    const query=search?.value.trim().toLowerCase() || '';
    const sort=order?.value;
    entries.sort((first,second)=>{
      if(sort==='Title')return first.querySelector('strong').textContent.localeCompare(second.querySelector('strong').textContent);
      if(sort==='Most Votes')return Number(second.dataset.votes)-Number(first.dataset.votes);
      if(sort==='Newest')return Number(second.dataset.entry)-Number(first.dataset.entry);
      return Number(first.dataset.position)-Number(second.dataset.position);
    });
    for(const entry of entries){
      const data=entry.dataset;
      const meta=JSON.parse(data.attributes);
      const text=(entry.textContent+' '+data.attributes).toLowerCase();
      const dismiss=(scope==='Bookmarks' && data.saved!=='1') || (['Owned','Your Work'].includes(scope) && data.mine!=='1') || scope==='Shared With You';
      const mismatch=criteria.some(([label,options])=>!options.some(option=>String(meta[label]||text).toLowerCase().includes(option.toLowerCase())));
      const publisher=String(meta.Owner||'').toLowerCase();
      const organization=['qwen-lm','keras','google','meta','deepseek-ai','mistral-ai','tensorflow','stabilityai','nvidia'].includes(publisher);
      const wrongKind=kind==='Organization'? !organization : kind==='Community'?organization:kind&&!text.includes(kind.toLowerCase());
      entry.hidden=Boolean(dismiss || mismatch || wrongKind || (query!==original && !text.includes(query)));
      list.append(entry);
    }
    find('.dir-none').hidden=entries.some(entry=>!entry.hidden);
  }
  search?.addEventListener('input',refresh);
  order?.addEventListener('change',refresh);
  form.addEventListener('submit',()=>{
    const data=new FormData(form);
    criteria=[...new Set(data.keys())].map(key=>[key,data.getAll(key).filter(Boolean)]).filter(([,values])=>values.length);
    refresh();
  });
  form.addEventListener('reset',()=>{criteria=[];refresh()});
  root.addEventListener('click',async event=>{
    const button=event.target.closest('button');
    if(!button)return;
    const data=button.dataset;
    if(data.filter){
      filters.querySelector('h3').textContent=data.filter==='all'?'All Filters':data.filter;
      form.querySelectorAll('fieldset').forEach(group=>group.hidden=data.filter!=='all'&&group.dataset.label!==data.filter);
      filters.showModal();
    }
    if(data.scope){scope=data.scope;root.querySelectorAll('[data-scope]').forEach(tab=>tab.setAttribute('aria-pressed',String(tab===button)));refresh()}
    if(data.kind){kind=kind===data.kind?'':data.kind;root.querySelectorAll('[data-kind]').forEach(tab=>tab.setAttribute('aria-pressed',String(tab.dataset.kind===kind)));refresh()}
    if('view' in data){list.classList.toggle('dir-grid');button.setAttribute('aria-label',list.classList.contains('dir-grid')?'List view':'Grid view')}
    if('cancel' in data)button.closest('dialog').close();
    if('copyEntry' in data){await navigator.clipboard.writeText(button.closest('article').querySelector('a').href);button.closest('details').open=false}
    if(!data.directoryAction && !('topic' in data))return;
    if(guest){location.assign('/account/login');return}
    if('topic' in data){find('#dir-topic').showModal();return}
    const row=button.closest('[data-entry]');
    const body=new FormData();if(row)body.set('id',row.dataset.entry);
    button.disabled=true;
    try{
      const response=await fetch('/api/directory/'+data.directoryAction,{method:'POST',body});
      if(!response.ok)return;
      const {active}=await response.json();
      if(data.directoryAction==='vote'){
        button.setAttribute('aria-pressed',String(active));
        const count=Number(button.lastElementChild.textContent)+(active?1:-1);
        button.lastElementChild.textContent=count;row.dataset.votes=count;
      }else if(data.directoryAction==='follow')button.lastElementChild.textContent=active?'Following':'Follow';
      else{row.dataset.saved=active?'1':'0';button.textContent=active?'Remove bookmark':'Bookmark';button.closest('details').open=false;refresh()}
    }finally{button.disabled=false}
  });
})();
