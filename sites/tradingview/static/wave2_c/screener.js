(() => {
  const root=document.querySelector('.wc-scan');
  const one=selector=>root.querySelector(selector),all=selector=>[...root.querySelectorAll(selector)];
  const product=JSON.parse(root.dataset.product),presets=product.presets.slice(1);
  const states=[[0,[]]];let cursor=0;
  function display(){
    const [index,filters]=states[cursor];
    one('h1').textContent=presets[index];
    all('[data-preset]').forEach(button=>button.classList.toggle('ax-current',Number(button.dataset.preset)===index));
    one('[data-undo]').disabled=cursor===0;one('[data-redo]').disabled=cursor===states.length-1;
    one('[data-applied]').replaceChildren(...filters.map(text=>{
      const button=document.createElement('button');button.className='ax-border';button.textContent=text+' ×';
      button.onclick=()=>change(index,filters.filter(name=>name!==text));return button;
    }));
  }
  function change(index,filters){states.splice(++cursor,Infinity,[index,filters]);display()}
  one('[data-undo]').onclick=()=>{cursor--;display()};one('[data-redo]').onclick=()=>{cursor++;display()};
  all('[data-preset]').forEach(button=>button.onclick=()=>{const index=Number(button.dataset.preset);change(index,index?product.filters[index]||[presets[index]]:[])});
  all('[data-filter]').forEach(button=>button.onclick=()=>change(states[cursor][0],[...new Set([...states[cursor][1],button.textContent])]));
  all('[data-choose]').forEach(button=>button.onclick=()=>{button.closest('details').querySelector('summary span').textContent=button.textContent;if(['Table','Chart'].includes(button.textContent))one('.ax-columns').hidden=button.textContent==='Chart'});
  const layouts={'Performance':['Perf % 1W','Perf % 1M','Perf % 3M','Perf % 6M','Perf % YTD','Perf % 1Y'],Technicals:['Tech rating','Moving averages','Oscillators','RSI'],'Extended hours':['Pre-market price','Post-market price'],'Fund flows':['Fund flows 1M','Fund flows 3M','Fund flows 1Y'],Dividends:['Div freq','Div yield % (indicated)','Div treat'],'NAV performance':['NAV total return 1M','NAV total return 3Y'],Holdings:['Holdings','Holdings region','Asset class','Focus'],Risk:['Volatility','Beta']};
  function column(text){
    const button=document.createElement('button');button.textContent=text;
    button.onclick=()=>{const desc=button.dataset.sort==='desc';all('[data-sort]').forEach(item=>delete item.dataset.sort);button.dataset.sort=desc?'asc':'desc'};
    one('[data-columns]').append(button);if(text==='AUM'||text.startsWith('Vol in USD'))button.dataset.sort='desc';
  }
  all('[data-tab]').forEach(tab=>tab.onclick=()=>{all('[data-tab]').forEach(other=>other.classList.toggle('ax-current',tab===other));one('[data-columns]').replaceChildren();(layouts[tab.textContent]?['Symbol','Price',...layouts[tab.textContent]]:product.columns.filter(Boolean)).forEach(column)});
  all('[data-column]').forEach(button=>button.onclick=()=>column(button.textContent));
  one('[data-find]').onclick=()=>{const input=one('input');input.hidden=!input.hidden;input.focus()};
  all('[data-reset]').forEach(button=>button.onclick=()=>{change(0,[]);one('[data-tab]').click();one('input').value=''});
  one('[data-refresh]').onclick=()=>location.reload();one('[data-full]').onclick=()=>root.classList.toggle('ax-full');
  if(one('[data-more]'))one('[data-more]').onclick=()=>one('h1').click();
  document.addEventListener('click',event=>all('details[open]').forEach(menu=>{if((!menu.contains(event.target)&&!event.target.closest('[data-more]'))||event.target.closest('.ax-menu button'))menu.open=false}));
  document.addEventListener('keydown',event=>{if(event.key==='Escape'){root.classList.remove('ax-full');all('details').forEach(menu=>menu.open=false)}});
  one('[data-tab]').click();display();
})();
