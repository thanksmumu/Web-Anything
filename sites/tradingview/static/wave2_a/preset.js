(() => {
  const field=document.querySelector('#ua-coin-category');
  const form=field.form;
  const presets=document.querySelector('.wc-presets');
  const selected=[...presets.querySelectorAll('[data-coin-group]')].find(button=>button.dataset.coinGroup===field.value);
  presets.addEventListener('click',event=>{
    const button=event.target.closest('button');
    if (button) field.value=button.dataset.coinGroup || '';
  });
  document.querySelectorAll('[data-reset]').forEach(button=>button.addEventListener('click',()=>field.value=''));
  if (selected) {
    const saved=[...form.elements].filter(input=>input.name && input!==field).map(input=>[input,input.value,input.checked]);
    selected.click();
    for (const [input,value,checked] of saved) {input.value=value;input.checked=checked;}
    form.dispatchEvent(new Event('input',{bubbles:true}));
  }
  const screen=form.closest('.wc-screen');
  const tools=screen.querySelector('.ua-coin-tools');
  const views=screen.querySelector('.ua-coin-views');
  const title=screen.querySelector('.wc-screen-title');
  title.append(tools);
  views.append(screen.querySelector('.ua-view-controls'));
  const undo=tools.querySelector('[title="Undo last action"]');
  const redo=tools.querySelector('[title="Redo last action"]');
  const historyFields=[...form.elements].filter(input=>input.name && !['preset','delete'].includes(input.name));
  const snapshot=()=>JSON.stringify(historyFields.map(input=>input.type==='checkbox'?input.checked:input.value));
  let previous=snapshot(),restoring=false;
  const past=[],future=[];
  function buttons(){undo.disabled=!past.length;redo.disabled=!future.length;}
  function remember(){
    if (restoring) return;
    const next=snapshot();
    if (next===previous) return;
    past.push(previous);future.length=0;previous=next;buttons();
  }
  function restore(from,to){
    if (!from.length) return;
    restoring=true;
    to.push(previous);previous=from.pop();
    const values=JSON.parse(previous);
    const category=values[historyFields.indexOf(field)];
    const choice=[...presets.querySelectorAll('[data-coin-group]')].find(item=>item.dataset.coinGroup===category);
    (choice||presets.querySelector('[data-pick=all]')).click();
    historyFields.forEach((input,index)=>{
      if (input.type==='checkbox') input.checked=values[index];
      else input.value=values[index];
    });
    form.dispatchEvent(new Event('input',{bubbles:true}));
    restoring=false;buttons();
  }
  undo.onclick=()=>restore(past,future);redo.onclick=()=>restore(future,past);
  form.addEventListener('input',remember);
  screen.addEventListener('click',event=>{
    if (event.target.closest('[data-pick],[data-coin-group],[data-reset],[data-sort]')) queueMicrotask(remember);
  });
  tools.querySelector('[data-density]').onchange=event=>screen.classList.toggle('ua-compact',event.target.checked);
  tools.querySelector('[data-logos]').onchange=event=>screen.classList.toggle('ua-hide-icons',!event.target.checked);
  const maximize=views.querySelector('[title=Maximize]');
  function expand(active){
    screen.classList.toggle('ua-maximized',active);
    maximize.setAttribute('aria-pressed',String(active));
    maximize.title=active?'Restore':'Maximize';
  }
  maximize.onclick=()=>expand(!screen.classList.contains('ua-maximized'));
  document.addEventListener('keydown',event=>{if (event.key==='Escape') expand(false);});
  views.querySelector('[title=Refresh]').onclick=event=>{
    form.dispatchEvent(new Event('input',{bubbles:true}));
    event.currentTarget.querySelector('svg')?.animate([{transform:'rotate(0)'},{transform:'rotate(360deg)'}],{duration:450});
  };
  const table=screen.querySelector('.wc-table');
  function chartBars(){
    if (!table.classList.contains('ua-coins-chart')) return;
    for (const row of table.tBodies[0].rows) {
      const change=Number(JSON.parse(row.dataset.row).change);
      row.style.setProperty('--coin-width',Math.min(100,Math.abs(change)*5)+'%');
      row.style.setProperty('--coin-tint',change<0?'#f236451f':'#0899811f');
    }
  }
  new MutationObserver(chartBars).observe(table.tBodies[0],{childList:true});
  for (const button of views.querySelectorAll('[data-layout]')) button.onclick=()=>{
    const menu=button.closest('details');menu.open=false;
    menu.querySelector('summary').textContent=button.dataset.layout;
    table.classList.toggle('ua-coins-chart',button.dataset.layout==='Chart');
    if (!table.tBodies[0].rows.length) form.dispatchEvent(new Event('input',{bubbles:true}));
    chartBars();
  };
})();
