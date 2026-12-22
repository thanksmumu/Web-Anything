(() => {
  const root = document.querySelector('.wc');
  if (!root) return;
  const one = (selector, parent=root) => parent.querySelector(selector);
  const all = (selector, parent=root) => [...parent.querySelectorAll(selector)];
  const bind = (selector, run) => all(selector).forEach(button => button.addEventListener('click', event => run(button,event)));
  const select = button => {
    all(':scope > .is-on', button.parentElement).forEach(item => item.classList.remove('is-on'));
    button.classList.add('is-on');
  };
  const slug = root.dataset.page;
  const dialog = one('#wc-dialog'), content = one('.wc-content');
  function modal(title) {
    one('h2',dialog).textContent=title;
    content.replaceChildren();
    if (!dialog.open) dialog.showModal();
  }
  const element = (tag,text,parent=content,cls='') => {
    const node=document.createElement(tag);
    node.textContent=text; node.className=cls; parent.append(node);return node;
  };
  function options(title,items,run) {
    modal(title);
    const list=element('div','',content,'wc-links');
    items.forEach(item=>{element('button',item,list).onclick=()=>{dialog.close();run(item)}});
  }
  function entry(title,placeholder,callback,value='') {
    modal(title);
    const form=element('form','');
    const input=element('input','',form);input.placeholder=placeholder;input.value=value;input.required=true;
    element('button','Apply',form,'wc-black');input.focus();
    form.onsubmit=event=>{event.preventDefault();if(input.value.trim()){dialog.close();callback(input.value.trim())}};
  }
  bind('.wc-close',()=>dialog.close());
  dialog.addEventListener('click',event=>{if(event.target===dialog && (event.clientX<dialog.getBoundingClientRect().left || event.clientX>dialog.getBoundingClientRect().right))dialog.close()});
  bind('[data-menu]',button=>{modal(button.textContent);content.append(one('#wc-markets').content.cloneNode(true))});
  async function write(action,values={}) {
    const params=new URLSearchParams({action});
    for (const [key,value] of Object.entries(values)) for (const item of [].concat(value))params.append(key,item);
    const response=await fetch('/api/wave2-c/'+encodeURIComponent(slug),{method:'POST',body:params});
    if(!response.ok)throw new Error('Unable to save');
    return response.json();
  }
  bind('[data-action]',async button=>{
    const action=button.dataset.action;button.disabled=true;
    try {
      const state=await write(action);button.setAttribute('aria-pressed',state[action]);
      if(action==='favorite')one('span',button).textContent=state.favorite?'Remove from favorites':'Add to favorites';
      if(action==='following')button.textContent=state.following?'Following':'Follow';
      if(action==='boosted' && /^\d+$/.test(button.dataset.count))one('span',button).textContent=Number(button.dataset.count)+state.boosted;
    } finally {button.disabled=false}
  });
  bind('.wc-next',button=>{
    const film=button.previousElementSibling;
    film.scrollTo({left:film.scrollLeft+film.clientWidth>=film.scrollWidth-2?0:film.scrollLeft+film.firstElementChild.offsetWidth+32,behavior:'smooth'});
  });
  bind('[data-share],[data-widget]',button=>{
    if(button.hasAttribute('data-widget')){
      modal('Symbol Overview');
      const symbol=button.closest('.wc-group').querySelector('.wc-tick.is-on [data-symbol]').dataset.symbol;
      element('p','Symbol Overview Widget');
      const preview=element('a',symbol+' · View chart',content,'wc-link');preview.href='/chart/?symbol='+encodeURIComponent(symbol);
      const docs=element('input','');docs.readOnly=true;docs.value='https://www.tradingview.com/widget-docs/widgets/charts/symbol-overview/';
      const copy=element('button','Copy documentation link',content,'wc-black');copy.onclick=async()=>{await navigator.clipboard.writeText(docs.value);copy.textContent='Copied'};
      return;
    }
    modal(button.hasAttribute('data-widget')?'Get widget':'Share');
    const field=element('input','');field.readOnly=true;field.value=button.closest('.wc-graph')?.querySelector('a').href || location.href;
    const copy=element('button','Copy link',content,'wc-black');copy.onclick=async()=>{field.select();try{await navigator.clipboard.writeText(field.value)}catch{document.execCommand('copy')}copy.textContent='Copied'};
  });
  const pine=one('[data-pine]');
  if(pine){
    const chart=one('.wc-stage'),source=one('.wc-source');
    const codeTab=one('.wc-pills [data-code]'),chartTab=one('.wc-pills [data-chart]');
    const colorize=()=>{
      if(pine.dataset.highlighted)return;
      const code=pine.textContent,fragment=document.createDocumentFragment();
      const pattern=/(\/\/[^\n]*)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(\b(?:const|var|varip|series|simple|int|bool|string|float|color|if|else|for|while|switch|type|method|import|export|return)\b)|(\b(?:true|false|na|\d+(?:\.\d+)?)\b|#[\da-fA-F]{6,8})|(\b[\w.]+(?=\s*\())|(:?=|=>|\+|-|\*|\/|\b(?:and|or|not)\b)/g;
      let offset=0;
      for(const token of code.matchAll(pattern)){
        fragment.append(code.slice(offset,token.index));
        const span=document.createElement('span');span.className='pine-'+token.findIndex((value,index)=>index>0&&value!==undefined);span.textContent=token[0];fragment.append(span);offset=token.index+token[0].length;
      }
      fragment.append(code.slice(offset));pine.replaceChildren(fragment);pine.dataset.highlighted='true';
    };
    function showSource(enabled){
      if(enabled)colorize();
      source.hidden=!enabled;chart.hidden=enabled;
      for(const tab of [chartTab,codeTab]){
        const active=tab===(enabled?codeTab:chartTab);tab.classList.toggle('is-on',active);tab.setAttribute('aria-pressed',String(active));
      }
    }
    bind('[data-code],[data-chart]',button=>{
      const enabled=button.hasAttribute('data-code');showSource(enabled);
      const url=new URL(location.href);url.searchParams.delete('tab');url.hash=enabled?'source-code':'';
      if(url.href!==location.href)window.history.pushState(null,'',url);
    });
    const restore=()=>showSource(['#source-code','#code'].includes(location.hash)||new URLSearchParams(location.search).get('tab')==='source');
    window.addEventListener('popstate',restore);restore();
  }
  const cover=one('.wc-stage img');
  if(cover){
    one('.wc-loading')?.addEventListener('click',()=>cover.parentElement.classList.remove('wc-loading'),{once:true});
    bind('[data-legend]',button=>{
      const indicator=one('[data-indicator]');indicator.hidden=!indicator.hidden;
      button.setAttribute('aria-expanded',String(!indicator.hidden));button.ariaLabel=indicator.hidden?'Show indicator legend':'Hide indicator legend';
    });
    bind('[data-copy-code]',async button=>{
      try{await navigator.clipboard.writeText(pine.textContent);button.title='Copied'}
      catch{const range=document.createRange();range.selectNodeContents(pine);getSelection().removeAllRanges();getSelection().addRange(range);button.title='Select and copy'}
      button.setAttribute('aria-label',button.title);setTimeout(()=>{button.title='Copy source code';button.setAttribute('aria-label',button.title)},1800);
    });
    bind('[data-editor]',()=>{modal('Pine Editor');const editor=element('textarea','');editor.value=one('[data-pine]').textContent;editor.rows=24;editor.spellcheck=false;editor.focus()});
    let scale=1,offsetX=0,offsetY=0;
    function transform(){cover.style.transform=`translate(${offsetX}px,${offsetY}px) scale(${scale})`}
    bind('[data-zoom]',button=>{const zoom=button.dataset.zoom;
      if(zoom==='14'){scale=1;offsetX=offsetY=0}else scale=Math.min(3,Math.max(.7,scale+(zoom==='13'?.15:-.15)));transform()});
    cover.ondragstart=()=>false;
    cover.onpointerdown=event=>cover.setPointerCapture(event.pointerId);
    cover.onpointermove=event=>{if(cover.hasPointerCapture(event.pointerId)){offsetX+=event.movementX;offsetY+=event.movementY;transform()}};
    one('#wc-post').onsubmit=async event=>{event.preventDefault();const body=one('textarea').value.trim();if(body){await write('comment',{body});location.hash='comments';location.reload()}};
    bind('[data-reply]',button=>{const field=one('textarea');field.value='@'+button.dataset.reply+' ';field.focus()});
    bind('[data-comment]',async button=>{await write('reply-boost',{id:button.dataset.comment});button.setAttribute('aria-pressed',button.getAttribute('aria-pressed')==='1'?'0':'1')});
  }
  bind('[data-reviews],[data-overview]',button=>{
    const expanded=button.hasAttribute('data-reviews');select(one(expanded?'.wc-tabs [data-reviews]':'[data-overview]'));
    one('.wc-broker-info').hidden=expanded;
    one('.wc-reviews').classList.toggle('wc-all',expanded);one('.wc-broker .wc-link').hidden=expanded;
    if(expanded)one('.wc-tabs').scrollIntoView({behavior:'smooth'});
  });
  bind('.wc-review',button=>{modal(one('small',button).innerText);content.append(one('.wc-stars',button).cloneNode(true));all('p',button).forEach(item=>element('p',item.textContent))});
  function graph(canvas,series,candles=false) {
    canvas.hidden=false;canvas.width=canvas.clientWidth*2;canvas.height=canvas.clientHeight*2;
    const ctx=canvas.getContext('2d'),height=canvas.height,width=canvas.width;
    series.forEach(({points,color})=>{
      const low=Math.min(...points.flat()),high=Math.max(...points.flat()),step=width/points.length;
      const y=value=>height-36-(height-72)*(value-low)/(high-low||1);
      ctx.lineWidth=3;ctx.strokeStyle=color;ctx.beginPath();
      points.forEach((bar,index)=>{const x=step*(index+.5);
        if(candles){ctx.fillStyle=bar[3]>=bar[0]?'#089981':'#f23645';ctx.fillRect(x,y(bar[1]),2,y(bar[2])-y(bar[1]));ctx.fillRect(x-step*.32,y(bar[3]),step*.64,y(bar[0])-y(bar[3])||2)}
        else ctx.lineTo(x,y(bar[3]));
      });ctx.stroke();
    });
  }
  function series(symbol) {
    let seed=[...symbol].reduce((sum,ch)=>sum*31+ch.charCodeAt(0),1)>>>0;
    const next=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
    let price=100;
    return Array.from({length:130},()=>{const start=price;price+=next()-.49;return [start,Math.max(price,start)+next()*.3,Math.min(price,start)-next()*.3,price]});
  }
  all('[data-quote]').forEach(async canvas=>{
    const values=await (await fetch('/api/wave2-b/bars/'+encodeURIComponent(canvas.dataset.quote))).json();
    if(values.length)graph(canvas,[{points:values.slice(-140),color:'#999'}]);
  });
  bind('.wc-tick button,[data-style]',async button=>{
    const group=button.closest('.wc-group');if(button.dataset.style)select(button);else select(button.parentNode);
    const symbol=one('.wc-tick.is-on button',group).dataset.symbol;
    one('.wc-graph a',group).href='/chart/?symbol='+encodeURIComponent(symbol);
    const values=await (await fetch('/api/wave2-b/bars/'+encodeURIComponent(symbol))).json();
    graph(one('canvas',group),[{points:values.length?values.slice(-130):series(symbol),color:'#2962ff'}],one('[data-style].is-on',group).dataset.style==='candles');
  });
  bind('.wc-coins button',button=>{button.setAttribute('aria-pressed',button.getAttribute('aria-pressed')!=='true');
    graph(one('.wc-dominance'),all('.wc-coins [aria-pressed=true]').map(item=>({points:series(item.textContent),color:item.style.getPropertyValue('--accent')})))});
  const table=one('.wc-table');
  if(table){
    const body=table.tBodies[0],rows=[...body.rows],crypto=slug==='prices-all',bonds=slug==='rates-investment-grade';
    const metric=(row,index)=>{const text=row.cells[index]?.textContent.trim()||'';const num=parseFloat(text.replaceAll(',','').replace('−','-'));return Number.isNaN(num)?text:num*(/\sT\b/.test(text)?1e12:/\sB\b/.test(text)?1e9:/\sM\b/.test(text)?1e6:1)};
    let column=-1,ascending=true;
    function sort(index,asc){column=index;ascending=asc;const order=[...rows].sort((left,right)=>{const first=metric(left,index),second=metric(right,index);return (asc?1:-1)*(typeof first==='number' && typeof second==='number'?first-second:String(first).localeCompare(String(second)))});body.append(...order);
      all('th').forEach((item,pos)=>item.setAttribute('aria-sort',pos===index?(asc?'ascending':'descending'):'none'))}
    bind('[data-col]',button=>{const index=+button.dataset.col;sort(index,column===index?!ascending:true)});
    bind('tr[data-link]',(row,event)=>{if(!event.target.closest('a'))location.assign(row.dataset.link)});
    rows.forEach(row=>row.onkeydown=event=>{if(event.key==='Enter')row.click()});
    bind('#wc-columns button',button=>{
      body.hidden=false;
      select(button);
      const columns={Performance:crypto?[0,2,3,4,5,7]:[0,1,2,3,4,5],Technicals:crypto?[0,2,3,5,10]:[0,1,2,6,8],Valuation:[0,1,2,4,6],Derivatives:[0,2,3,5,7],Addresses:[0,1,6,9],Transactions:[0,2,5,7],Sentiment:[0,3,8,10]}[button.textContent];
      [...table.rows].forEach(row=>[...row.cells].forEach((cell,index)=>cell.hidden=!!columns&&!columns.includes(index)));
      one('.wc-none').hidden=rows.some(row=>!row.hidden);
    });
    bind('#wc-filters button',button=>{
      one('#wc-columns button')?.click();
      select(button);const choice=button.textContent;
      const url=new URL(location.href);url.searchParams.set('list',choice);history.replaceState(null,'',url);
      const patterns={'US indices':/SPX|DJI|IXIC|VIX|NDX|RUT/,'S&P sectors':/S&P/,'Currency indices':/Dollar|DXY|Currency/,Americas:/SPX|DJI|IXIC|VIX|TSX|IBOV|MEX|MERVAL/,Europe:/DAX|UKX|CAC|FTSE|SMI|AEX|IBEX|STOXX|MOEX|OMX/,Asia:/NIFTY|SENSEX|KOSPI|Shanghai|Nikkei|China|Hang Seng|Taiwan|Indonesia|IDX/,Pacific:/ASX|NZX|Australia|New Zealand/,'Middle East':/Saudi|Dubai|Tel Aviv/,Africa:/South Africa|Egypt/,Energy:/Oil|Gas|Fuel|Diesel|Brent|Coal/,Agricultural:/Wheat|Sugar|Corn|Cotton|Soy|Cocoa|Coffee|Rice|Cattle|Hogs/,Currencies:/Dollar|Euro|Peso|Franc|Yen|Pound/,Metals:/Copper|Gold|Silver|Platinum|Zinc|Aluminium|Palladium/,'Interest rates':/Treasury|Yield|Bond|Interest|SOFR|T-Bill/,'World indices':/Index|S&P|Dow|Nasdaq|Nikkei|Russell/,'DeFi coins':/DeFi|Decentralized|DEX/};
      rows.forEach(row=>{const change=metric(row,3);
        row.hidden=patterns[choice]?!patterns[choice].test(row.textContent):choice==='Gainers'?change<=0:choice==='Losers'?change>=0:choice==='Large-cap'?metric(row,4)<1e10:choice==='Small-cap'?metric(row,4)>=1e10:choice==='Long-term'?metric(row,6)<2036:choice==='Short-term'?metric(row,6)>=2036:choice==='Zero-coupon'?metric(row,5)!==0:choice==='Floating-rate'?!/FRN|Floating/i.test(row.textContent):false;
      });
      if(crypto){const index=/supply/.test(choice)?6:/expensive|high|low/i.test(choice)?2:/Gainers|Losers|volatile|funding/i.test(choice)?3:/volume|traded|transactions|interest|liquidations/i.test(choice)?5:/addresses/.test(choice)?8:/cap|locked/.test(choice)?4:1;sort(index,index===1||/Losers|Lowest|low|Small/.test(choice))}
      one('.wc-none').hidden=rows.some(row=>!row.hidden);one('th small').textContent=rows.filter(row=>!row.hidden).length;
      one('.wc-intro h1').textContent=choice;
    });
    const initial=new URLSearchParams(location.search).get('list');
    all('#wc-filters button').find(button=>button.textContent===initial)?.click();
  }
  function retry(button){if(!button)return;button.disabled=true;button.textContent='Loading…';setTimeout(()=>{button.disabled=false;button.textContent='Retry'},750)}
  bind('[data-retry]',retry);
  bind('#wc-types button',button=>location.assign('/'+({Economic:'economic',Earnings:'earnings',Dividends:'dividend',IPOs:'ipo'}[button.textContent])+'-calendar/'));
  bind('.wc-cal .wc-switch button',button=>{select(button);retry(all('[data-retry]')[1])});
  bind('[data-country],[data-zone]',button=>{const zone=button.hasAttribute('data-zone');options(zone?'Time zone':'Countries',zone?Array.from({length:27},(_,index)=>'UTC'+(index>12?'+':'')+(index-12)):['Entire world','United States','United Kingdom','Canada','Australia','China','France','Germany','India','Japan','Singapore','South Korea','Switzerland'],choice=>{one('span',button).textContent=choice;retry(all('[data-retry]')[1])})});
  const screen=one('.wc-screen');
  if(!screen)return;
  const screens=JSON.parse(screen.dataset.screens),bonds=JSON.parse(screen.dataset.bonds);
  const base=['Symbol','ISIN','Composite rating','Price %','Chg %','YTW %','Z-spread in bps','Bid-ask spread %','Mod. Duration','Coupon %','Maturity date','Issue currency','Outstanding amt','Bond structure','Credit quality'];
  const views={'Security info':['Symbol','ISIN','Issuer country','Bond structure','Maturity date','Issue currency'],'Interest rate risk':['Symbol','YTW %','Mod. Duration','Convexity','Maturity date'],Spreads:['Symbol','Z-spread in bps','Bid-ask spread %','YTW %'],Amounts:['Symbol','Outstanding amt','Face value','Min denom amt'],'Bond terms':['Symbol','ISIN','Maturity date','Bond structure'],Coupon:['Symbol','Coupon %','Coupon type','Maturity date'],Issuer:['Symbol','Issuer country','Issue currency'],Ratings:['Symbol','Composite rating','Credit quality'],Overview:base};
  const indexByName={'Price %':2,'YTW %':0,'Issuer country':1,'Coupon %':4,'Maturity date':5,'Outstanding amt':6,'Face value':7,'Min denom amt':8};
  let filters=[],history=[],future=[],fields=[...base],order='Composite rating',reverse=true;
  function draw(){
    const title=one('[data-control=saved] span');
    if(!screens[title.textContent] || JSON.stringify(screens[title.textContent])!==JSON.stringify(filters))title.textContent=filters.find(name=>all('[data-preset]').some(button=>button.dataset.preset===name))||'All bonds';
    const fieldRow=one('.wc-fields>div');fieldRow.replaceChildren();
    fields.forEach(field=>{const button=element('button',field+(order===field?(reverse?' ↓':' ↑'):''),fieldRow,order===field?'is-on':'');button.onclick=()=>{reverse=order===field?!reverse:false;order=field;draw()}});
    all('[data-remove]').forEach(node=>node.remove());
    filters.forEach((filter,index)=>{const button=element('button',filter+' ×',one('.wc-filters'),'wc-box');button.dataset.remove=index;button.onclick=()=>change(filters.filter((_,pos)=>pos!==index))});
    one('[data-control=undo]').disabled=!history.length;one('[data-control=redo]').disabled=!future.length;one('[data-control=save]').hidden=!filters.length;
    all('[data-preset]').forEach(button=>button.classList.toggle('is-on',filters.includes(button.dataset.preset)));
    const results=one('#wc-results');results.replaceChildren();
    const rows=filters.length?bonds.filter(row=>filters.every(filter=>{
      if(filter==='IG Corporates')return true;
      const [name,value]=filter.split(': ');if(!value)return false;
      const field=row.metrics[indexByName[name]]||row.ticker+' '+row.label;
      if(/^[<>]/.test(value))return value.startsWith('>')?parseFloat(field)>parseFloat(value.slice(1)):parseFloat(field)<parseFloat(value.slice(1));
      return field.toLowerCase().includes(value.toLowerCase());
    })):bonds;
    const get=(row,field)=>field==='Symbol'||field==='ISIN'?row.ticker:row.metrics[indexByName[field]]||'—';
    rows.sort((a,b)=>get(a,order).localeCompare(get(b,order),undefined,{numeric:true})*(reverse?-1:1));
    rows.forEach(row=>{const line=element('a','',results,'wc-result');line.href=row.link;fields.forEach(field=>element(field==='Symbol'?'b':'span',get(row,field),line))});
    one('.wc-empty').hidden=!!rows.length;
  }
  function change(next){history.push(filters);filters=next;future=[];draw()}
  bind('[data-preset]',button=>{one('[data-control=saved] span').textContent=button.textContent;change([button.dataset.preset])});
  bind('#wc-views button',button=>{select(button);fields=[...views[button.textContent]];draw()});
  bind('[data-control]',button=>{
    switch(button.dataset.control){
      case 'undo':future.push(filters);filters=history.pop();draw();break;
      case 'redo':history.push(filters);filters=future.pop();draw();break;
      case 'saved':options('Screens',['All bonds','Save screen as…',...Object.keys(screens)],name=>{if(name==='Save screen as…')return one('[data-control=save]').click();one('[data-control=saved] span').textContent=name;change(screens[name]||[])});break;
      case 'save':entry('Save screen as…','Screen name',async name=>{await write('save',{name,filters});screens[name]=[...filters];one('[data-control=saved] span').textContent=name});break;
      case 'filter':options('Add filter',[...new Set([...base,...Object.keys(indexByName)])],name=>entry(name,'Value',value=>change([...filters,name+': '+value])));break;
      case 'columns':options('Columns',[...new Set([...base,...Object.keys(indexByName)])],name=>{fields=fields.includes(name)?fields.filter(field=>field!==name):[...fields,name];draw()});break;
      case 'search':entry('Search','Symbol or ISIN',value=>change([...filters,'Symbol: '+value]));break;
      case 'refresh':button.animate([{transform:'rotate(0deg)'},{transform:'rotate(360deg)'}],500);draw();break;
      case 'maximize':screen.classList.toggle('wc-max');break;
      case 'tools':modal('Screeners');element('a','Corporate bonds').href='/markets/corporate-bonds/rates-investment-grade/';break;
      case 'settings':options('Screener settings',['Reset filters','Reset columns','Save screen as…',...Object.keys(screens).map(name=>'Delete '+name)],async item=>{if(item==='Reset filters')change([]);else if(item==='Reset columns'){fields=[...base];draw()}else if(item.startsWith('Delete ')){const name=item.slice(7);await write('delete',{name});delete screens[name]}else one('[data-control=save]').click()});break;
      case 'watchlist':options('Watchlist',['All bonds','Watchlist'],name=>change(name==='Watchlist'?[name]:[]));break;
      case 'ai':entry('AI','Describe the bonds you’re looking for',value=>change([/corporate/i.test(value)?'IG Corporates':'Symbol: '+value]));break;
    }
  });
  draw();
})();
