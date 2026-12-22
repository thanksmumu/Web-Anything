(() => {
  const get = selector => document.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  all('.nb a[href*="/download"],.nb a[href*="/files/"]').forEach(link=>link.download='');
  if(get('.nb')?.dataset.guest==='1'){
    document.addEventListener('click',event=>{
      if(!event.target.closest('[data-vote],[data-bookmark],[data-delete],.nb-comment button'))return;
      event.preventDefault();event.stopImmediatePropagation();location.assign('/account/login');
    },true);
  }
  const menu = get('#task-menu');
  if (menu) {
    const button = get('.wc-banner [data-open]');
    button.removeAttribute('data-open');
    button.onclick = () => {
      const box = button.getBoundingClientRect();
      menu.style.left = box.left+'px';
      menu.style.top = box.bottom+6+'px';
      menu.hidden = !menu.hidden;
    };
    document.addEventListener('click',event => { if (!button.contains(event.target)) menu.hidden=true; });
    document.addEventListener('keydown',event=>{if(event.key==='Escape'){menu.hidden=true;button.focus()}});
  }
  if(get('#task-results')){
    const container=get('#task-results');
    const records=all('.task-record');
    const picker=get('#task-models');
    const toggle=get('#task-model-button');
    const search=get('.wc-search input');
    const order=get('#task-sort');
    let models=[];
    const age=record=>{
      const text=record.querySelector('small').textContent;
      if(text.includes('year'))return 12;
      return Number(text.match(/(\d+) months?/)?.[1]||0);
    };
    function showTasks(){
      const term=search.value.trim().toLowerCase();
      records.sort((a,b)=>order.selectedIndex ? age(a)-age(b) : b.dataset.votes-a.dataset.votes);
      for(const record of records){
        record.hidden=!record.textContent.toLowerCase().includes(term)||
          (models.length>0&&!models.some(name=>record.textContent.includes(name)));
        container.append(record);
      }
      const count=records.filter(record=>!record.hidden).length;
      get('#task-count').textContent=count;
      container.hidden=!count;
      get('.wc-empty').hidden=!!count;
    }
    const setOpen=open=>{picker.hidden=!open;toggle.setAttribute('aria-expanded',String(open))};
    toggle.onclick=()=>setOpen(picker.hidden);
    picker.oninput=()=>all('#task-models label').forEach(label=>label.hidden=!label.textContent.toLowerCase().includes(picker.querySelector('[type=search]').value.toLowerCase()));
    picker.onsubmit=event=>{
      event.preventDefault();models=all('#task-models :checked').map(box=>box.value);
      toggle.setAttribute('aria-pressed',String(models.length>0));setOpen(false);showTasks();
    };
    picker.onreset=()=>{models=[];toggle.setAttribute('aria-pressed','false');all('#task-models label').forEach(label=>label.hidden=false);showTasks()};
    document.addEventListener('click',event=>{if(!event.target.closest('.task-facets'))setOpen(false)});
    document.addEventListener('keydown',event=>{if(event.key==='Escape')setOpen(false)});
    search.addEventListener('input',showTasks);order.onchange=showTasks;
  }
  if (get('#book-list')) {
    const search = get('.nb-search input');
    const form = get('#nb-filters');
    const results = get('.nb-results');
    const grid = get('.nb-results .nb-grid');
    const sort = get('.nb-results select');
    const applied = get('#nb-applied');
    const cards = all('[data-notebook]').map(card => ({card,parent:card.parentNode,hidden:card.hidden}));
    const groups = all('.nb-category').filter(section => !section.hidden);
    let params = new URLSearchParams(location.search);
    const names = {recentlyViewed:'Recently Viewed',Visualization:'Visualizations',all:'All notebooks'};
    const match = (card,label) => {
      const tags = card.dataset.tags.toLowerCase();
      switch(label) {
        case 'All notebooks':return true;
        case 'Recently Viewed':return Number(card.dataset.viewed)>0;
        case 'Bookmarks':return card.dataset.saved==='1';
        case 'Visualizations':return /visualization|eda|plot/i.test(tags+card.dataset.notebook);
        case 'Data':return /dataset|data|csv/i.test(card.textContent);
        case 'NLP':return /nlp|llm|natural language/i.test(tags+card.dataset.notebook);
        case 'TPU':case 'GPU':return tags.includes(label.toLowerCase());
        default:return tags.split('|').includes(label.toLowerCase());
      }
    };
    function refresh() {
      const query = search.value.trim().toLowerCase();
      const filters = [...params].filter(([key])=>['tab','filter','language','outputs','accelerator','tag'].includes(key));
      const active = !!query || !!filters.length;
      groups.forEach(group=>group.hidden=active);
      results.hidden=!active;
      applied.replaceChildren();
      const facets = new Map();
      for (const [key,value] of filters) {
        const label=names[value]||value;
        const chip=document.createElement('button');
        chip.className='nb-chip';chip.textContent=label+' ×';
        chip.onclick=()=>{params.delete(key,value);refresh()};
        applied.append(chip);
        if(!facets.has(key))facets.set(key,[]);
        facets.get(key).push(label);
      }
      const matches=[];
      for(const {card,parent,hidden} of cards){
        const text=(card.textContent+' '+card.dataset.tags+' '+card.dataset.notebook).toLowerCase();
        if(active && query.split(/\s+/).every(word=>text.includes(word)) && [...facets.values()].every(choices=>choices.some(label=>match(card,label)))){
          matches.push(card);card.hidden=false;
        }else {parent.append(card);card.hidden=hidden;}
      }
      if(sort.value==='Most Votes')matches.sort((left,right)=>+right.querySelector('[data-voters]').textContent-Number(left.querySelector('[data-voters]').textContent));
      else if(sort.value==='Recently Viewed'||params.get('tab')==='recentlyViewed')matches.sort((left,right)=>right.dataset.viewed-left.dataset.viewed);
      grid.replaceChildren(...matches);
      get('.nb-results > p').hidden=!!matches.length;
      all('[data-filter]').forEach(button=>button.setAttribute('aria-pressed',String(filters.some(([,value])=>(names[value]||value)===button.dataset.filter))));
      history.replaceState(null,'',location.pathname+(params.size?'?'+params:''));
    }
    search.value=params.get('q')||params.get('search')||'';
    search.oninput=()=>{params.delete('search');if(search.value)params.set('q',search.value);else params.delete('q');refresh()};
    sort.onchange=refresh;
    all('[data-filter]').forEach(button=>button.onclick=()=>{
      params=new URLSearchParams();search.value='';
      if(button.getAttribute('aria-pressed')!=='true'){
        const label=button.dataset.filter;
        if(label==='Recently Viewed')params.set('tab','recentlyViewed');
        else if(label==='All notebooks')params.set('tab','all');
        else params.set('filter',label);
      }
      refresh();
      if(button.classList.contains('nb-end'))results.scrollIntoView({block:'start'});
    });
    all('[data-view]').forEach(button=>button.onclick=()=>grid.classList.toggle('book-list-view',button.dataset.view==='list'));
    const toggle=get('[data-filters]');
    toggle.onclick=()=>{
      const box=toggle.getBoundingClientRect();
      form.style.right=Math.max(12,innerWidth-box.right)+'px';
      form.style.top=Math.max(12,Math.min(innerHeight-490,box.bottom+4))+'px';
      form.hidden=!form.hidden;
      for(const input of form.querySelectorAll('input')){
        if(input.type==='checkbox')input.checked=params.getAll(input.name).includes(input.value);
        else input.value=params.get(input.name)||'';
      }
    };
    form.onsubmit=event=>{
      event.preventDefault();params=new URLSearchParams();
      for(const [key,value] of new FormData(form))if(value)params.append(key,value);
      if(search.value)params.set('q',search.value);
      form.hidden=true;refresh();
    };
    document.addEventListener('click',event=>{if(!form.contains(event.target)&&!toggle.contains(event.target))form.hidden=true});
    document.addEventListener('keydown',event=>{if(event.key==='Escape')form.hidden=true});
    refresh();
  }
  if(get('[data-history]'))get('[data-history]').onclick=()=>get('.history-panel').showModal();
  if(get('[data-copies]'))get('[data-copies]').onclick=()=>get('#nb-copies').showModal();
  all('[data-filename]').forEach(button=>button.onclick=()=>{
    get('#input-name').textContent=button.dataset.filename;
    get('#input-download').href=get('.nb-detail').dataset.path+'/files/'+button.dataset.filename;
  });
  all('[data-voters]').forEach(button=>{
    const count=button.previousElementSibling.lastElementChild;
    new MutationObserver(()=>button.textContent=count.textContent).observe(count,{childList:true});
    button.onclick=async()=>{
      const dialog=document.createElement('dialog');dialog.className='nb-dialog';
      const title=document.createElement('h2');title.textContent=button.textContent+' Votes';dialog.append(title);
      const voters=await (await fetch('/api/wave2-b/voters?path='+encodeURIComponent(button.dataset.voters))).json();
      for(const name of voters){const row=document.createElement('p');row.textContent=name;dialog.append(row)}
      const close=document.createElement('button');close.textContent='Close';close.className='nb-btn';close.onclick=()=>dialog.close();
      dialog.append(close);document.body.append(dialog);dialog.onclose=()=>dialog.remove();dialog.showModal();
    };
  });
  const variables=new Map();
  function arithmetic(text){
    if(text.length>500)throw Error();
    const tokens=text.match(/\*\*|\/\/|\d+(?:\.\d*)?|[a-zA-Z_]\w*|[^\s]/g)||[];
    let index=0;
    const precedence={'+':1,'-':1,'*':2,'/':2,'//':2,'%':2,'**':4};
    function expression(minimum){
      const token=tokens[index++];let value;
      if(token==='('){value=expression(1);if(tokens[index++]!==')')throw Error()}
      else if(token==='-'||token==='+')value=(token==='-'?-1:1)*expression(3);
      else if(variables.has(token))value=variables.get(token);
      else if(Number.isFinite(Number(token)))value=Number(token);
      else throw Error();
      while(precedence[tokens[index]]>=minimum){
        const op=tokens[index++];const right=expression(precedence[op]+(op==='**'?0:1));
        switch(op){case '+':value+=right;break;case '-':value-=right;break;case '*':value*=right;break;case '/':value/=right;break;case '//':value=Math.floor(value/right);break;case '%':value-=Math.floor(value/right)*right;break;case '**':value**=right;break;}
      }
      return value;
    }
    const result=expression(1);if(index!==tokens.length)throw Error();return result;
  }
  function calculate(cell){
    const code=cell.querySelector('textarea')?.value??cell.querySelector('pre').textContent;
    const output=[];
    try {
      for(const raw of code.split('\n')){
        const line=raw.trim();if(!line||line.startsWith('#'))continue;
        const assignment=line.match(/^(\w+)\s*=\s*(.*)$/);
        if(assignment)variables.set(assignment[1],arithmetic(assignment[2]));
        else output.push(arithmetic(line.match(/^print\((.*)\)$/)?.[1]??line));
      }
      if(output.length){const result=cell.querySelector('.nb-result');result.hidden=false;result.textContent=output.join('\n')}
    }catch{return}
  }
  document.addEventListener('click',event=>{
    if(event.target.closest('[data-run]'))calculate(event.target.closest('.nb-cell'));
    else if(event.target.closest('[data-all]'))all('.nb-cell[data-kind="code"]').forEach(calculate);
  });
  document.addEventListener('keydown',event=>{if(event.shiftKey&&event.key==='Enter'&&event.target.closest('.nb-cell'))calculate(event.target.closest('.nb-cell'))});
})();
