(() => {
  const root=document.querySelector('.wb-pine'), pop=root.querySelector('.wb-pop');
  const stocks=JSON.parse(root.querySelector('#wb-universe').textContent), body=root.querySelector('tbody');
  const initial=()=>({short:9,long:21,period:1,cross:'Any',universe:'S&P 500',limits:{}});
  let state=initial(), direction=1;
  function scan(){
    body.replaceChildren();pop.hidden=true;
    for(const stock of stocks){
      if(state.universe!=='S&P 500' && stock.code!==state.universe) continue;
      const prices=stock.prices.filter((_,index,array)=>(array.length-1-index)%state.period===0);
      if(prices.length<=Math.max(state.short,state.long)) continue;
      const mean=(n,offset=0)=>prices.slice(-n-offset,offset?-offset:undefined).reduce((a,b)=>a+b,0)/n;
      const short=mean(state.short), long=mean(state.long), previous=mean(state.short,1)-mean(state.long,1);
      const cross=short>long&&previous<=0?'Crossing up':short<long&&previous>=0?'Crossing down':'—';
      if(state.cross!=='Any' && state.cross!==cross)continue;
      if(Object.entries(state.limits).some(([key,rule])=>{const value=key==='Short MA'?short:long;return rule.above?value<=rule.value:value>=rule.value}))continue;
      const row=body.insertRow(), link=document.createElement('a');link.href='/symbols/'+encodeURIComponent(stock.slug)+'/';link.textContent=stock.code;
      row.insertCell().append(link,'  '+stock.name);for(const value of [short.toFixed(2),long.toFixed(2),cross])row.insertCell().textContent=value;
    }
    root.querySelector('.wb-empty').hidden=!!body.rows.length;
  }
  const option=(label,action)=>{const button=document.createElement('button');button.textContent=label;button.onclick=action;pop.append(button)};
  function field(label,value,min,max){const el=document.createElement('label'),input=document.createElement('input');input.type='number';input.value=value;input.min=min;input.max=max;input.required=true;el.append(label,input);pop.append(el);return input}
  function open(anchor,key){
    pop.replaceChildren();pop.hidden=false;pop.style.top=anchor.offsetTop+anchor.offsetHeight+5+'px';pop.style.left=Math.min(anchor.offsetLeft,root.clientWidth-280)+'px';
    if(key==='indicator'||key==='settings'){
      const short=field('Short MA',state.short,1,250),long=field('Long MA',state.long,1,250);
      option('Apply',()=>{if(short.reportValidity()&&long.reportValidity()){state.short=+short.value;state.long=+long.value;scan()}});
    }else if(key==='time')for(const [label,step] of [['1D',1],['1W',5],['1M',21]])option(label,()=>{state.period=step;anchor.textContent=label;scan()});
    else if(key==='universe')for(const name of ['S&P 500',...stocks.map(s=>s.code)])option(name,()=>{state.universe=name;anchor.querySelector('span').textContent=name;scan()});
    else if(key==='add')for(const label of ['Short MA','Long MA','Cross'])option(label,()=>open(root.querySelector(`[data-panel="${label}"]`),label));
    else if(key==='Cross')for(const label of ['Any','Crossing up','Crossing down'])option(label,()=>{state.cross=label;anchor.firstChild.textContent=label==='Any'?'Cross ':label+' ';scan()});
    else {
      const input=field(key,state.limits[key]?.value||0,0,1000000);input.step='any';
      for(const label of ['Above','Below','Remove filter'])option(label,()=>{if(!input.reportValidity())return;if(label==='Remove filter')delete state.limits[key];else state.limits[key]={above:label==='Above',value:+input.value};anchor.firstChild.textContent=key+(state.limits[key]?` ${label} ${input.value} `:' ');scan()});
    }
  }
  root.querySelectorAll('[data-panel]').forEach(button=>button.onclick=()=>open(button,button.dataset.panel));
  root.querySelectorAll('[data-reset]').forEach(button=>button.onclick=()=>{state=initial();root.querySelector('[data-panel=time]').textContent='1D';root.querySelector('[data-panel=universe] span').textContent=state.universe;for(const label of ['Short MA','Long MA','Cross'])root.querySelector(`[data-panel="${label}"]`).firstChild.textContent=label+' ';scan()});
  root.querySelector('[data-scan]').onclick=scan;
  root.querySelectorAll('[data-sort]').forEach(button=>button.onclick=()=>{direction*=-1;const col=+button.dataset.sort;body.append(...[...body.rows].sort((a,b)=>direction*a.cells[col].textContent.localeCompare(b.cells[col].textContent,'en',{numeric:true})))});
  document.addEventListener('pointerdown',event=>{if(!pop.contains(event.target))pop.hidden=true});document.addEventListener('keydown',event=>{if(event.key==='Escape')pop.hidden=true});
})();
