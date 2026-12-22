(() => {
  const signed = document.body.dataset.signed === '1' || document.querySelector('[data-wb-signed]')?.dataset.wbSigned === '1';
  const login = () => {
    const modal = document.querySelector('#tv-login');
    if (!modal) return;
    if (modal.parentNode !== document.body) document.body.append(modal);
    if (!modal.querySelector('[data-method]') && !modal.textContent.includes('Email')) {
      modal.querySelector('p')?.remove();
      modal.querySelector('.tv-confirm')?.remove();
      const actions = document.createElement('div');
      actions.className='wb-methods';
      for (const method of ['Email','More options','Sign up']) {
        const option=document.createElement('button');option.dataset.method=method;option.textContent=method;
        option.onclick=()=>{
          if(method==='More options') {
            const providers=document.createElement('div');providers.textContent='Google · Apple · Facebook';option.replaceWith(providers);
          } else {modal.querySelector('h2').textContent=method==='Email'?'Log in with email':method;actions.hidden=true;}
        };actions.append(option);
      }
      modal.addEventListener('close',()=>{actions.hidden=false;modal.querySelector('h2').textContent='Log in';});modal.append(actions);
    }
    if (!modal.open) modal.showModal();
  };
  document.addEventListener('click',event=>{
    if (!signed && event.target.closest('[data-login],[data-act],[data-publish],[data-action="following"],[data-mention],[data-reply] button,[href$="?saved=1"]')) {
      event.preventDefault();event.stopImmediatePropagation();login();
    }
  },true);
  const broker = document.querySelector('.wc:has(.wc-identity)');
  if (broker) {
    const popup=document.querySelector('#wc-dialog');
    broker.addEventListener('click',event=>{
      const button=event.target.closest('[data-rating],[data-awards],[data-metric]');
      if (!button)return;
      const rating=button.hasAttribute('data-rating'),awards=button.hasAttribute('data-awards');
      popup.querySelector('h2').textContent=rating?'Genuine rating by TradingView':awards?'Broker Awards':button.dataset.metric;
      const content=popup.querySelector('.wc-content');
      content.textContent=rating?'Only traders with a connected broker account can leave a review.':awards?'':button.innerText;
      if(awards){
        for(const award of ['2025 · Best Forex and CFD Broker in Australia','2024 · Best Forex/CFD Broker in EMEA']){
          const row=document.createElement('p');row.textContent=award;content.append(row);
        }
      }
      if(rating||awards){const link=document.createElement('a');link.className='wc-link';link.textContent='Learn more';link.href=rating?'/broker/'+broker.dataset.page+'/reviews/':'/broker-awards/';content.append(link);}
      popup.showModal();
    });
  }
  const root = document.querySelector('.wb');
  if (!root) return;
  const find = selector => root.querySelector(selector);
  const all = selector => Array.from(root.querySelectorAll(selector));
  const dialog = find('#wb-dialog');
  const body = find('#wb-dialog-body');
  const cardSizes = new ResizeObserver(entries => {
    for (const entry of entries) entry.target.parentElement.style.setProperty('--title-height',entry.contentRect.height+'px');
  });
  all('.wb-card-title').forEach(title => cardSizes.observe(title));
  const create = (tag, text, className) => {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  };
  function open(title) {
    body.replaceChildren(create('h2', title));
    if (!dialog.open) dialog.showModal();
  }
  function choices(title, options, callback) {
    open(title);
    for (const option of options) {
      const button = create('button', option, 'wb-list');
      button.onclick = () => { dialog.close(); callback(option); };
      body.append(button);
    }
  }
  let toastTimeout;
  function toast(message) {
    clearTimeout(toastTimeout);
    const node = find('#wb-toast');
    node.textContent = message;
    node.hidden = false;
    toastTimeout = setTimeout(() => node.hidden = true, 2200);
  }
  function download(url, name) {
    const anchor = create('a');
    anchor.href = url;
    anchor.download = name;
    anchor.click();
  }
  async function copyLink() {
    await navigator.clipboard.writeText(location.href);
    toast('Link copied');
  }
  document.addEventListener('click', event => {
    const target = event.target.closest('[data-toggle]');
    all('.wb-menu').forEach(menu => menu.hidden = target?.dataset.toggle === menu.id ? !menu.hidden : true);
  });
  all('[data-copy]').forEach(button => button.onclick = copyLink);
  all('.wb-card').forEach(card => card.addEventListener('click',event => {
    if (!event.target.closest('a,button,input') && !window.getSelection().toString()) card.querySelector('.wb-card-title').click();
  }));
  all('[data-publish]').forEach(button => button.onclick = () => find('#wb-publish').showModal());
  all('[data-filter]').forEach(button => button.onclick = () => {
    const url = new URL(location.href);
    const {filter, value} = button.dataset;
    if (value) url.searchParams.set(filter, value); else url.searchParams.delete(filter);
    location.assign(url);
  });
  all('[data-act]').forEach(button => button.onclick = async () => {
    const {act, post} = button.dataset;
    const response = await fetch('/api/wave2-b/posts/' + post, {method:'POST', body:new URLSearchParams({action:act})});
    if (!response.ok) return;
    const row = await response.json();
    all(`[data-act="${act}"]`).filter(match => match.dataset.post === post).forEach(match => {
      match.setAttribute('aria-pressed', String(!!row[act]));
      if (act === 'boosted') match.querySelector('span').textContent = row.boosts + row.boosted;
      if (act === 'saved') match.textContent = row.saved ? 'Remove bookmark' : 'Bookmark';
      if (act === 'following') match.textContent = row.following ? 'Following' : 'Follow';
    });
  });
  all('[data-mention]').forEach(button => button.onclick = () => {
    const field = find('#comments textarea');
    field.value = '@' + button.dataset.mention + ' ';
    field.focus();
  });
  all('[data-reply]').forEach(form => form.onsubmit = async event => {
    event.preventDefault();
    const fields = new FormData(form);
    fields.set('action','comment');
    const response = await fetch('/api/wave2-b/posts/'+form.dataset.reply,{method:'POST',body:fields});
    if (response.ok) { location.hash = 'comments'; location.reload(); }
  });
  find('#wb-publish-form').onsubmit = async event => {
    event.preventDefault();
    const result = await (await fetch('/api/wave2-b/publish',{method:'POST',body:new FormData(event.target)})).json();
    if (result.href) location.assign(result.href); else find('#wb-publish-form output').textContent = result.error;
  };
  const video = find('video');
  if (video) {
    const frame = find('.wb-video');
    const controls = find('.wb-player');
    const seek = controls.querySelector('input');
    const play = find('[data-video=play]');
    find('.wb-video .wb-play').onclick = () => video.play();
    video.onclick = play.onclick = () => video.paused ? video.play() : video.pause();
    video.onplay = () => {
      controls.hidden = false;
      find('.wb-video .wb-play').hidden = true;
      play.textContent = 'Pause';
    };
    video.onpause = () => {
      play.textContent = 'Play';
      find('.wb-video .wb-play').hidden = false;
    };
    video.ontimeupdate = () => {
      seek.max = video.duration || 236;
      seek.value = video.currentTime;
      seek.style.setProperty('--elapsed', (100*video.currentTime/seek.max)+'%');
      controls.querySelector('span').textContent = Math.floor(video.currentTime/60)+':'+String(Math.floor(video.currentTime%60)).padStart(2,'0');
    };
    seek.oninput = () => video.currentTime = Number(seek.value);
    find('[data-video=mute]').onclick = event => {
      video.muted = !video.muted;
      event.currentTarget.textContent = video.muted ? 'Unmute' : 'Mute';
    };
    find('[data-video=speed]').onclick = event => {
      video.playbackRate = video.playbackRate >= 2 ? .5 : video.playbackRate+.5;
      event.currentTarget.textContent = video.playbackRate+'x';
    };
    find('[data-video=full]').onclick = () => document.fullscreenElement ? document.exitFullscreen() : frame.requestFullscreen();
  }
  const stage = find('.wb-stage');
  if (stage) {
    let scale = 1;
    let offset = 0;
    const update = () => find('.wb-plate').style.transform = `translateX(${offset}px) scale(${scale})`;
    all('[data-zoom]').forEach(button => button.onclick = () => {
      const direction = Number(button.dataset.zoom);
      scale = direction === 3 ? 1 : Math.min(4, Math.max(.65,scale + (direction === 2 ? .2 : -.2)));
      offset = 0;
      update();
    });
    stage.onpointermove = event => {
      if (event.buttons === 1 && scale > 1) {
        offset += event.movementX;
        update();
      }
    };
    if (find('[data-legend]')) {
      find('[data-legend]').onclick = event => {
        event.currentTarget.setAttribute('aria-label',stage.classList.toggle('folded') ? 'Show indicator legend' : 'Hide indicator legend');
      };
      find('.wb-load').onclick = () => {
        const replay = find('.wb-load');
        replay.hidden = true;
        const layer=create('canvas',undefined,'wb-bars');stage.append(layer);
        const context=layer.getContext('2d');layer.width=stage.clientWidth;layer.height=stage.clientHeight;
        const bars=current.bars.slice(-12),prices=bars.flatMap(bar=>bar.slice(1,3));
        const low=Math.min(...prices),high=Math.max(...prices);
        const ordinate=value=>layer.height*(.68-.14*(value-low)/(high-low||1));
        let index=0;
        const timer=setInterval(()=>{
          const [start,peak,trough,end]=bars[index];const x=layer.width*(.77+index*.012);
          context.fillStyle=end>=start?'#2962ff':'#15181f';context.fillRect(x,ordinate(peak),1,ordinate(trough)-ordinate(peak));
          context.fillRect(x-2,ordinate(start),5,ordinate(end)-ordinate(start)||1);
          if(++index===bars.length)clearInterval(timer);
        },160);
        find('[data-zoom="3"]').addEventListener('click',()=>{clearInterval(timer);layer.remove();replay.hidden=false;},{once:true});
      };
    }
  }
  const current = JSON.parse(root.dataset.current || 'null');
  let symbols = JSON.parse(root.dataset.symbols || '[]');
  let objects = JSON.parse(root.dataset.objects || '[]');
  const work = find('.wb-work');
  const canvas = find('#wb-plot');
  const settings = {period:'1D', type:work?'Candles':'Line', studies:[], ...current?.settings};
  let drawer = 'Watchlist';
  let tool = 'Cross';
  let hidden = false;
  let locked = false;
  let keep = false;
  let magnet = false;
  let pointer;
  let drawing;
  let replay = 0;
  let comparison;
  const history = [];
  const future = [];
  const number = value => Number(value).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:4});
  function fit(target) {
    const width = target.clientWidth;
    const height = target.clientHeight;
    const ratio = window.devicePixelRatio || 1;
    if (target.width !== Math.round(width*ratio) || target.height !== Math.round(height*ratio)) {
      target.width = Math.round(width*ratio);
      target.height = Math.round(height*ratio);
    }
    const context = target.getContext('2d');
    context.setTransform(ratio,0,0,ratio,0,0);
    context.clearRect(0,0,width,height);
    return {width,height,context};
  }
  function stroke(context, points, color, weight=1.5) {
    context.beginPath();
    context.lineWidth = weight;
    context.strokeStyle = color;
    for (const point of points) context.lineTo(...point);
    context.stroke();
  }
  function draw() {
    if (!canvas || !current || work?.classList.contains('wb-pending')) return;
    const {width,height,context} = fit(canvas);
    const count = {'1D':78,'5D':94,'1W':108,'1M':125,'3M':145,'6M':166,'YTD':181,'1Y':208,'5Y':230,'10Y':250,All:260}[settings.period] || 78;
    const bars = current.bars.slice(-count-replay,replay ? -replay : undefined);
    const upper = Math.max(...bars.map(row=>row[1]));
    const lower = Math.min(...bars.map(row=>row[2]));
    const gap = (width-82) / bars.length;
    const top = work ? 100 : 44;
    const bottom = height - (settings.studies.includes('RSI') ? 135 : 56);
    const priceY = value => top + (upper-value)/(upper-lower)*(bottom-top);
    const barX = index => (index+.5)*gap;
    const labels = getComputedStyle(root).getPropertyValue('--muted');
    const line = getComputedStyle(root).getPropertyValue('--line');
    context.font = '12px -apple-system,Arial';
    context.fillStyle = labels;
    for (let index=0;index<=7;index++) {
      const value = upper-(upper-lower)*index/7;
      const level = priceY(value);
      stroke(context,[[0,level],[width-76,level]],line,.7);
      context.fillText(number(value),width-72,level+4);
    }
    const clock = Date.parse(document.body.dataset.baselineClock);
    const days = {'1D':1,'1W':7,'5D':5,'1M':30,'3M':90,'6M':180,YTD:350,'1Y':365,'5Y':1825,'10Y':3650,All:4200}[settings.period] || 1;
    for (let index=0;index<bars.length;index+=Math.ceil(bars.length/7)) {
      const date = new Date(clock-(bars.length-index)*86400000*days/bars.length);
      const label = days===1 ? date.toISOString().slice(11,16) : date.toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'});
      stroke(context,[[barX(index),0],[barX(index),height-22]],line,.7);
      context.fillText(label,barX(index),height-6);
    }
    const closes = bars.map(row=>row[3]);
    const maxVol = Math.max(1, ...bars.map(row=>row[4] || 0));
    const lineValues = (values,color,position=priceY) => stroke(context,values.map((value,index)=>[barX(index),position(value)]),color,1.7);
    bars.forEach(([opening,high,low,close,volume],index)=>{
      const color = close>=opening ? '#089981' : '#f23645';
      const center = barX(index);
      if (settings.type==='Candles') {
        stroke(context,[[center,priceY(high)],[center,priceY(low)]],color,1);
        context.fillStyle=color;
        context.fillRect(center-gap*.34,Math.min(priceY(opening),priceY(close)),gap*.68,Math.max(1,Math.abs(priceY(opening)-priceY(close))));
      }
      context.fillStyle=color+'55';
      context.fillRect(center-gap*.35,bottom+28,gap*.7,-Math.max(2,(volume||0)/maxVol*60));
    });
    if (settings.type!=='Candles') lineValues(closes,'#2962ff');
    if (comparison) lineValues(comparison.slice(-bars.length).map(row=>closes[0]*row[3]/comparison.at(-bars.length)[3]),'#7b61ff');
    if (settings.studies.includes('SMA')) lineValues(closes.map((value,index)=>{
      const windowValues=closes.slice(Math.max(0,index-19),index+1);
      return windowValues.reduce((sum,next)=>sum+next,0)/windowValues.length;
    }),'#f39c12');
    if (settings.studies.includes('EMA')) {
      let average=closes[0];
      lineValues(closes.map(value=>average+=(value-average)*2/10),'#9c27b0');
    }
    if (settings.studies.includes('RSI')) {
      const changes=closes.map((value,index)=>index?value-closes[index-1]:0);
      context.fillStyle='#7b61ff11';context.fillRect(0,height-98,width-76,70);
      lineValues(changes.map((value,index)=>{
        const values=changes.slice(Math.max(0,index-13),index+1);
        const gains=values.reduce((sum,item)=>sum+Math.max(0,item),0);
        const range=values.reduce((sum,item)=>sum+Math.abs(item),0);
        return range ? gains/range : .5;
      }),'#7954b3',value=>height-28-value*70);
    }
    if (!hidden) {
      const drawings = objects.filter(row=>row.kind==='drawing' && row.code===current.code).map(row=>JSON.parse(row.value));
      if (drawing) drawings.push(drawing);
      for (const item of drawings) {
        const points=item.points.map(point=>[point[0]*width,point[1]*height]);
        stroke(context,points,'#2962ff',2);
        const start=points[0], end=points.at(-1);
        if (item.type==='Fib retracement') for(const ratio of [0,.236,.382,.5,.618,1]) {
          const level=start[1]+(end[1]-start[1])*ratio;
          stroke(context,[[start[0],level],[end[0],level]],'#2962ff',1);
          context.fillStyle='#2962ff';context.fillText(String(ratio),start[0],level-3);
        }
        if (item.type==='Measure') {
          context.fillStyle='#2962ff';context.fillText(number((start[1]-end[1])/(bottom-top)*(upper-lower)),end[0],end[1]);
        }
      }
    }
    if (pointer) {
      context.setLineDash([4,4]);
      stroke(context,[[pointer[0],0],[pointer[0],height]],labels,1);
      stroke(context,[[0,pointer[1]],[width,pointer[1]]],labels,1);
      context.setLineDash([]);
    }
    const selected=bars[Math.floor(pointer?.[0]/gap)] || bars.at(-1);
    if (find('#wb-prices')) find('#wb-prices').textContent=selected.map((value,index)=>['O','H','L','C','Vol'][index]+' '+number(value)).join('  ');
    if (find('#wb-period')) find('#wb-period').textContent=settings.period;
    const labelsBox = find('#wb-indicator-labels');
    if (labelsBox) {
      labelsBox.replaceChildren();
      settings.studies.forEach(name=>{
        const control = document.createElement('button');
        control.textContent = name;
        control.title = 'Remove '+name;
        control.onclick = () => change({studies:settings.studies.filter(item=>item!==name)});
        labelsBox.append(control);
      });
    }
    all('[data-period]').forEach(button=>button.classList.toggle('active',button.dataset.period===settings.period));
  }
  function change(patch) {
    history.push({...settings}); future.length=0;
    Object.assign(settings,patch); draw();
  }
  async function mutate(action,value,code=current.code) {
    if(!signed) return login();
    const response=await fetch('/api/wave2-b/workspace',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code,action,value})});
    if (!response.ok) return;
    const result=await response.json();
    symbols=result.symbols; objects=result.objects;
    renderDrawer();draw();
    return result;
  }
  function renderDrawer() {
    const watched=symbols.find(row=>row.code===current.code)?.watched;
    all('[data-tool=watch]').forEach(button=>button.textContent=watched?'Remove from watchlist':'Add to watchlist');
    if (!work) return;
    const target=find('#wb-rows');
    target.replaceChildren();
    find('#wb-drawer-title').firstChild.textContent=drawer+' ';
    if(drawer==='Watchlist') {
      const labels=create('div',undefined,'wb-columns');
      ['Symbol','Last','Chg','Chg%'].forEach(label=>labels.append(create('span',label)));
      target.append(labels);
      const personal = symbols.filter(item=>item.watched);
      const showcaseCodes = ['AAPL','NVDA','MSFT','TSLA','SPX','NDX','BTCUSD','EURUSD','AMZN','GOOGL','META','DXY'];
      const displayRows = personal.length ? personal : [
        ...showcaseCodes.map(c=>symbols.find(s=>s.code===c)).filter(Boolean),
        ...symbols.filter(s=>!showcaseCodes.includes(s.code)).slice(0, Math.max(0, 10 - showcaseCodes.length))
      ].slice(0, 12);
      for(const row of displayRows) {
        const link=create('a',undefined,'wb-watchrow' + (row.code===current.code ? ' is-current' : ''));
        link.href='/chart/?symbol='+encodeURIComponent(row.slug);
        const price = Number(row.price || 0);
        const prev = Number(row.prev || price || 1);
        const diff = price - prev;
        const pct = prev ? (diff / prev) * 100 : 0;
        const tone = diff >= 0 ? 'wb-up' : 'wb-down';
        link.append(
          create('b', row.code),
          create('span', number(price)),
          create('span', (diff>=0?'+':'') + diff.toFixed(2), tone),
          create('span', (pct>=0?'+':'') + pct.toFixed(2) + '%', tone)
        );
        target.append(link);
      }
    } else {
      const add=create('button',drawer==='Alerts'?'Create alert':'Add note','wb-list');
      add.onclick=()=>act(drawer==='Alerts'?'alert':'note');target.append(add);
      objects.filter(row=>drawer==='Alerts'?row.kind==='alert':row.kind!=='alert').forEach(row=>{
        const item=create('div',row.code+' · '+(row.kind==='drawing'?JSON.parse(row.value).type:row.value),'wb-list');
        const remove=create('button','×');remove.title='Delete';remove.onclick=()=>mutate('delete',row.id);item.append(remove);target.append(item);
      });
    }
    const notes=find('#wb-notes');notes.replaceChildren();
    objects.filter(row=>row.kind==='note' && row.code===current.code).forEach(row=>notes.append(create('p',row.value)));
  }
  function search(mode) {
    open(mode==='add'?'Add symbol':mode==='compare'?'Compare symbol':'Symbol Search');
    const field=create('input'); field.placeholder='Search';
    const list=create('div');body.append(field,list);
    field.oninput=()=>{
      list.replaceChildren();
      symbols.filter(row=>(row.code+' '+row.name).toLowerCase().includes(field.value.toLowerCase())).slice(0,40).forEach(row=>{
        const item=create('button',undefined,'wb-list');
        item.append(create('b',row.code),create('span',row.name));
        if (mode==='add' && row.watched) item.append(create('small','Added'));
        item.onclick=async()=>{
          dialog.close();
          if(mode==='add') {drawer='Watchlist';await mutate('watch',null,row.code);}
          else if(mode==='compare') {comparison=(await (await fetch('/api/wave2-b/bars/'+encodeURIComponent(row.code))).json());draw();}
          else location.assign(work?'/chart/?symbol='+encodeURIComponent(row.slug):'/symbols/'+encodeURIComponent(row.slug)+'/');
        };
        list.append(item);
      });
    };
    field.onkeydown=event=>{if(event.key==='Enter')list.firstChild?.click();};field.oninput();field.focus();
  }
  function addObject(kind) {
    const alert=kind==='alert';
    open((alert?'Create alert on ':'Add note · ')+current.code);
    const form=create('form');
    const field=create(alert?'input':'textarea');field.required=true;
    const condition=create('select');
    if(alert) {
      ['Crossing','Crossing up','Crossing down','Greater than','Less than'].forEach(label=>condition.append(create('option',label)));
      form.append(create('span','Condition'),condition,create('span','Value'));
      field.type='number';field.step='any';field.value=current.bars.at(-1)[3];field.setAttribute('aria-label','Value');
    } else {field.rows=5;field.placeholder='Write a note';}
    const message=create('input');message.placeholder='Message';
    form.append(field);if(alert)form.append(message);
    form.append(create('button',alert?'Create':'Save','wb-dark'));body.append(form);field.focus();
    form.onsubmit=async event=>{
      event.preventDefault();drawer=alert?'Alerts':'Object tree';
      await mutate(kind,alert?[condition.value,field.value,message.value].join(' '):field.value);
      dialog.close();toast(alert?'Alert created':'Note saved');
    };
  }
  function activate() {
    if (!work?.classList.contains('wb-pending')) return;
    work.classList.remove('wb-pending'); find('.wb-boundary')?.remove();renderDrawer();draw();
  }
  function openPanel(name) {
    const side=find('.wb-side'),tabs=side.querySelector('.wb-tabs'),panel=side.querySelector('.wb-side-content');
    side.hidden=false;side.querySelector('b').textContent=name;tabs.hidden=name!=='Community';
    side.querySelector('[data-collapse]').onclick=()=>side.hidden=true;
    side.querySelector('[data-split]').onclick=()=>side.classList.toggle('split');
    const select=option=>{
      panel.replaceChildren();
      for(const tab of tabs.children)tab.classList.toggle('selected',tab.textContent===option);
      if(option==='Ideas') {
        const link=create('a','Community ideas','wb-list');link.href='/ideas/';panel.append(link);
        const symbolLink=create('a',current.name,'wb-list');symbolLink.href='/symbols/'+current.slug+'/community/';panel.append(symbolLink);
      } else {
        const signIn=create('button','Log in','wb-dark');signIn.onclick=login;panel.append(signIn);
      }
    };
    for(const tab of tabs.children)tab.onclick=()=>select(tab.textContent);
    select('Following');
  }
  function act(action,button) {
    if(['Community','Notifications'].includes(action))return openPanel(action);
    if(!signed && ['add','watch','save','note','alert','publish','Text','trade'].includes(action))return login();
    if(action==='zone')return choices('Timezone',['UTC','UTC+8','UTC−5','Exchange'],zone=>button.textContent=zone);
    if(action==='goto'){
      open('Go to');const date=create('input');date.type='date';date.value='2026-12-17';
      const submit=create('button','Go to','wb-dark');submit.onclick=()=>{const days=Math.abs(Date.parse('2026-12-17')-date.valueAsNumber)/86400000;change({period:days<=7?'1W':days<=31?'1M':days<=365?'1Y':'All'});dialog.close();};body.append(date,submit);return;
    }
    activate();
    const destinations={Screeners:'/screener/','Pine Screener':'/scripts/',Calendars:'/markets/world-economy/',Products:'/',trade:'/brokers/',details:current?'/symbols/'+encodeURIComponent(current.slug)+'/':''};
    if(destinations[action]) return location.assign(destinations[action]);
    switch(action) {
      case 'continue':break;
      case 'menu':choices('Chart layout',['Save','Publish idea','Symbol details','TradingView'],choice=>act({'Save':'save','Publish idea':'publish','Symbol details':'details',TradingView:'Products'}[choice]));break;
      case 'interval':choices('Time interval',['1D','1W','1M','3M','6M','1Y'],period=>change({period}));break;
      case 'type':choices('Chart type',['Candles','Line'],type=>change({type}));break;
      case 'indicators':choices('Indicators, metrics, and strategies',['SMA · Simple Moving Average','EMA · Exponential Moving Average','RSI · Relative Strength Index'],choice=>{
        const study=choice.slice(0,3);
        change({studies:settings.studies.includes(study)?settings.studies.filter(item=>item!==study):[...settings.studies,study]});
      });break;
      case 'Undo':case 'undo':if(history.length){future.push({...settings});Object.assign(settings,history.pop());draw();}else toast('Nothing to undo');break;
      case 'redo':if(future.length){history.push({...settings});Object.assign(settings,future.pop());draw();}else toast('Nothing to redo');break;
      case 'replay':replay=replay?0:24;button.classList.toggle('active',!!replay);draw();break;
      case 'save':mutate('save',settings).then(()=>toast('Chart layout saved'));break;
      case 'watch':mutate('watch');break;
      case 'alert':case 'note':addObject(action);break;
      case 'Text':addObject('note');break;
      case 'publish':find('#wb-publish').showModal();break;
      case 'search':case 'compare':case 'add':search(action);break;
      case 'layout':work.classList.toggle('wide');break;
      case 'snapshot':download(canvas.toDataURL(),current.code+'.png');break;
      case 'drawerMenu':choices('Lists',['Watchlist','Alerts','Object tree'],act);break;
      case 'Watchlist':case 'Alerts':case 'Object tree':
        work.classList.remove('wide');work.classList.toggle('drawer-open',drawer!==action || !work.classList.contains('drawer-open'));drawer=action;renderDrawer();break;
      case 'Remove objects':mutate('clear');break;
      case 'Hide all drawings':hidden=!hidden;button.classList.toggle('active',hidden);draw();break;
      case 'Lock drawings':locked=!locked;button.classList.toggle('active',locked);break;
      case 'Keep drawing':keep=!keep;button.classList.toggle('active',keep);break;
      case 'Magnet mode':magnet=!magnet;button.classList.toggle('active',magnet);break;
      case 'Zoom in':change({period:'1D'});break;
      case 'Pine Editor':location.assign('/scripts/');break;
      case 'Help':choices('Help',['Symbol Search','Indicators','Create alert','Add note'],choice=>act({'Symbol Search':'search',Indicators:'indicators','Create alert':'alert','Add note':'note'}[choice]));break;
      case 'AI Copilot':case 'Notifications':case 'Chats':document.querySelector('#tv-login').showModal();break;
      default:tool=action;all('.wb-left button').forEach(item=>item.classList.toggle('active',item===button));
    }
  }
  all('[data-tool]').forEach(button=>button.onclick=()=>act(button.dataset.tool,button));
  all('[data-period]').forEach(button=>button.onclick=()=>change({period:button.dataset.period}));
  if (current) renderDrawer();
  if (canvas) {
    const point=event=>[event.offsetX/canvas.clientWidth,event.offsetY/canvas.clientHeight].map(value=>magnet?Math.round(value*100)/100:value);
    canvas.onpointerdown=event=>{
      activate();
      if (!locked && tool!=='Cross') {
        canvas.setPointerCapture(event.pointerId);
        drawing={type:tool,points:[point(event)]};
      }
    };
    canvas.onpointermove=event=>{
      pointer=[event.offsetX,event.offsetY];
      if(drawing) {
        if(tool==='Brush')drawing.points.push(point(event));else drawing.points[1]=point(event);
      }
      draw();
    };
    canvas.onpointerup=event=>{
      if (!drawing) return;
      drawing.points.push(point(event));
      mutate('drawing',JSON.stringify(drawing));drawing=null;
      if(!keep)act('Cross',find('[data-tool=Cross]'));
    };
    canvas.onpointerleave=()=>{pointer=null;draw();};
    find('.wb-overview')?.addEventListener('mouseenter',event=>event.currentTarget.classList.add('revealed'));
    new ResizeObserver(draw).observe(canvas);draw();
  }
  all('canvas[data-preview]').forEach(async preview=>{
    const bars=await (await fetch('/api/wave2-b/bars/'+encodeURIComponent(preview.dataset.preview))).json();
    const {width,height,context}=fit(preview);
    const closes=bars.map(row=>row[3]);const low=Math.min(...closes);const high=Math.max(...closes);
    stroke(context,closes.map((value,index)=>[width*index/closes.length,height-20-(value-low)/(high-low)*(height-40)]),'#2962ff');
  });
  let popover;
  function anchored(anchor,title) {
    popover?.remove();popover=create('div',undefined,'wb-anchor');
    if(title)popover.append(create('strong',title));
    root.append(popover);
    const rect=anchor.getBoundingClientRect();
    popover.style.left=Math.max(6,Math.min(innerWidth-popover.offsetWidth-10,rect.left))+'px';
    popover.style.top=Math.min(innerHeight-240,rect.bottom+6)+'px';
    return popover;
  }
  document.addEventListener('pointerdown',event=>{if(!popover?.contains(event.target))popover?.remove();});
  document.addEventListener('keydown',event=>{if(event.key==='Escape')popover?.remove();});
  const products=find('[data-tool=products]');
  if(products)products.onclick=()=>{
    const menu=anchored(products,'Products');const tabs=create('div',undefined,'wb-row'),list=create('div');
    menu.append(tabs,create('small','Symbol                                      Source'),list);
    const groups={'Futures 10':[['ES1!','CME'],['MES1!','CME']],'Indices 1':[['SPX','SP']],'CFDs 46':[['SPX500','OANDA'],['US500','FOREXCOM']]};
    for(const [label,rows] of Object.entries(groups)){
      const tab=create('button',label);tabs.append(tab);tab.onclick=()=>{
        for(const item of tabs.children)item.classList.toggle('selected',item===tab);
        list.replaceChildren();for(const [code,exchange] of rows){
          const link=create('a',code+' · '+exchange,'wb-list');link.href=code==='SPX'?'/symbols/SPX/?exchange=SP':'/search/?q='+encodeURIComponent(exchange+':'+code);list.append(link);
        }
      };
    }
    tabs.children[1].click();
  };
  all('[data-peer]').forEach(button=>button.onclick=async()=>{
    const bars=await (await fetch('/api/wave2-b/bars/'+encodeURIComponent(button.dataset.peer))).json();
    if(!bars.length){search('compare');const input=body.querySelector('input');if(input){input.value=button.dataset.peer;input.dispatchEvent(new Event('input'));}return;}
    const selected=!button.classList.contains('selected');all('[data-peer]').forEach(item=>item.classList.remove('selected'));
    button.classList.toggle('selected',selected);comparison=selected?bars:null;draw();
  });
  all('[data-breadth]').forEach(button=>button.onclick=()=>{
    const menu=anchored(button,'');for(const [period,count] of [['1 day',1],['1 week',5],['1 month',21],['3 months',63]]){
      const option=create('button',period);menu.append(option);option.onclick=()=>{
        const panel=button.parentElement,chart=panel.querySelector('.wb-dial');
        const measured=current.bars.slice(-count);const ratio=Math.round(measured.filter(row=>row[3]>=row[0]).length/count*100);
        chart.style.setProperty('--pct',count===1?parseFloat(chart.ariaLabel.match(/\d+/)[0]):ratio);
        let index=0;panel.querySelector('p').textContent=count===1?chart.ariaLabel:chart.ariaLabel.replace(/\d+%/g,()=>`${index++?100-ratio:ratio}%`);
        button.firstChild.textContent=period+' ';menu.remove();
      };
    }
  });
  let week=0;
  all('[data-week]').forEach(button=>button.onclick=()=>{
    week+=Number(button.dataset.week);const start=new Date(Date.UTC(2026,11,14+7*week)),end=new Date(+start+518400000);
    const fmt=date=>date.toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'});
    find('#wb-week').textContent=fmt(start)+' — '+fmt(end)+', '+end.getUTCFullYear();
  });
  all('[data-region]').forEach(button=>button.onclick=()=>choices('Countries',['Top 20 Economies','USA','United Kingdom','Japan','China'],label=>button.textContent=label));
  all('[data-option]').forEach(button=>button.onclick=()=>{
    all('[data-option]').forEach(item=>item.classList.toggle('selected',item===button));
    find('#wb-option-title').textContent=button.textContent==='Chain'?'Call and put options data':button.textContent;
  });
  all('[data-option-filter]').forEach(button=>button.onclick=()=>button.classList.toggle('selected'));
  all('[data-copy-snippet]').forEach(button=>button.onclick=async()=>{
    const snippet=button.closest('section').querySelector('code');
    try {
      await navigator.clipboard.writeText(snippet.textContent);
      button.title='Copied';
      setTimeout(()=>button.title='Copy source code',1500);
    } catch {
      const selection=window.getSelection();
      selection.selectAllChildren(snippet);
    }
  });
  const seasonal=find('#wb-season');
  if(seasonal){
    const startYear=find('#wb-from'),endYear=find('#wb-to');
    const floor=Number(startYear.min),span=Number(endYear.max)-floor;
    const renderSeason=()=>{
      const {context,width,height}=fit(seasonal);const percent=find('[data-season=percent]').classList.contains('selected');
      const start=(startYear.valueAsNumber-floor)/span,end=(endYear.valueAsNumber-floor)/span;
      const track=startYear.parentElement;
      track.style.setProperty('--from',`${start*100}%`);
      track.style.setProperty('--to',`${end*100}%`);
      const values=current.bars.slice(Math.floor(start*current.bars.length),Math.ceil(end*current.bars.length)).map(row=>row[3]);const minimum=Math.min(...values),range=Math.max(...values)-minimum||1;
      context.font='13px sans-serif';context.fillStyle='#777';
      for(let month=0;month<12;month++)context.fillText('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[month],month*(width-50)/12+10,height-10);
      for(let index=0;index<5;index++){
        const level=minimum+index*range/4;context.fillText(percent?((level/values[0]-1)*100).toFixed(1)+'%':level.toFixed(1),width-55,height-36-index*(height-65)/4);
      }
      context.beginPath();context.strokeStyle='#2962ff';context.lineWidth=2;
      values.forEach((value,index)=>{const window=values.slice(Math.max(0,index-20),index+1);const level=find('[data-season=average]').classList.contains('selected')?window.reduce((a,b)=>a+b,0)/window.length:value;context.lineTo(10+index*(width-82)/values.length,height-36-(level-minimum)/range*(height-65));});context.stroke();
    };
    startYear.oninput=()=>{startYear.value=Math.min(startYear.valueAsNumber,endYear.valueAsNumber-1);renderSeason();};
    endYear.oninput=()=>{endYear.value=Math.max(endYear.valueAsNumber,startYear.valueAsNumber+1);renderSeason();};
    new ResizeObserver(renderSeason).observe(seasonal);all('[data-season]').forEach(button=>button.onclick=()=>{button.classList.toggle('selected');renderSeason();});
  }
  const yields=find('.wb-yields');
  if (!yields) return;
  const source=JSON.parse(yields.dataset.curves);
  const curves=source.map(row=>({...row}));
  const colors=['#2962ff','#75c97a','#ffc66e','#9c55cc','#ef5350'];
  const tenors=['1M','3M','6M','1Y','2Y','3Y','5Y','7Y','10Y','20Y','30Y'];
  const positions=[1/12,.25,.5,1,2,3,5,7,10,20,30];
  let linear=false, heat=true, keyOnly=false, legend=true, map=false;
  const chart=find('#wb-ycanvas');
  function plotYields() {
    const {context,width,height}=fit(chart);
    const left=58, bottom=height-40;
    context.font='13px -apple-system,Arial';context.fillStyle='#444';
    if(map) {
      curves.forEach((row,index)=>{
        if(row.hidden)return;
        row.rates.forEach((rate,column)=>{
          const cell=(width-80)/11;
          context.globalAlpha=(rate-3)/3;context.fillStyle=colors[index%5];context.fillRect(left+cell*column,110+index*68,cell-2,66);
          context.globalAlpha=1;context.fillStyle='#222';context.fillText(tenors[column]+' '+rate.toFixed(3)+'%',left+cell*column+5,146+index*68);
        });
      });return;
    }
    const horizontal=index=>left+(width-left-10)*(linear?index/10:positions[index]/30);
    const vertical=rate=>bottom-(rate-3.1)/2.7*(bottom-6);
    for(let index=32;index<=56;index+=2)context.fillText((index/10).toFixed(1)+'%',0,vertical(index/10)+4);
    context.setLineDash([2,3]);
    tenors.forEach((tenor,index)=>{
      const position=horizontal(index);
      stroke(context,[[position,0],[position,bottom]],'#ececec',1);
      if(linear || [0,4,6,7,8,9,10].includes(index))context.fillText(tenor,position-9,height-10);
    });
    context.setLineDash([]);
    curves.forEach((row,index)=>{
      if(row.hidden)return;
      const color=colors[index%5];
      const points=row.rates.map((rate,column)=>[horizontal(column),vertical(rate)]).filter((point,column)=>!keyOnly || [0,4,6,7,8,9,10].includes(column));
      stroke(context,points,color,index===0?2:1);
      points.forEach(point=>{
        context.beginPath();context.arc(...point,4,0,Math.PI*2);context.fillStyle=index===0?color:'white';context.fill();context.stroke();
      });
    });
  }
  function renderYields() {
    const tbody=find('#wb-ytable tbody');tbody.replaceChildren();
    const labels=find('#wb-ylabels');labels.replaceChildren();
    curves.forEach((row,index)=>{
      const color=colors[index%5];
      const item=find('#wb-yrow').content.firstElementChild.cloneNode(true);
      const checkbox=item.querySelector('input');checkbox.checked=!row.hidden;checkbox.style.accentColor=color;
      checkbox.onchange=()=>{row.hidden=!checkbox.checked;renderYields();};
      item.querySelector('[data-yield=date]').textContent=row.label;
      item.dataset.index=index;
      row.rates.forEach((value,column)=>{
        const cell=create('td');const button=create('button',value.toFixed(3)+'%');
        if(heat)cell.style.background=color+Math.round(36+(value-3.4)*86).toString(16).padStart(2,'0');
        button.onclick=()=>{open('USA · '+tenors[column]);curves.forEach(curve=>body.append(create('p',curve.label+' · '+curve.rates[column].toFixed(3)+'%')));};
        cell.append(button);item.insertBefore(cell,item.children[item.children.length-2]);
      });tbody.append(item);
      if(legend && !row.hidden) {
        const label=create('div','USA  ∙  '+row.label.split(':')[0]);const dot=create('b');dot.style.background=color;label.prepend(dot);labels.append(label);
      }
    });
    const fold=create('button',legend?'':String(curves.length),'wb-btn');fold.setAttribute('aria-label',legend?'Collapse legend':'Expand legend');
    if (legend) {
      const arrow=find('[data-yield=collapse] svg').cloneNode(true);
      arrow.style.transform='rotate(180deg)';fold.append(arrow);
    }
    fold.onclick=()=>{legend=!legend;renderYields();};labels.append(fold);plotYields();
  }
  yields.onclick=event=>{
    const target=event.target.closest('[data-yield]');if(!target)return;
    const action=target.dataset.yield;const index=Number(target.closest('tr')?.dataset.index);
    switch(action) {
      case 'Settings':{
        const menu=anchored(target,'');const refresh=()=>{
          menu.replaceChildren();for(const [option,checked,toggle] of [['Key tenors',keyOnly,true],['Tenor scale',!linear,false],['Linear scale',linear,false],['Heatmap mode',heat,true]]){
            const item=create('button',option);item.setAttribute('role',toggle?'switch':'menuitemradio');item.setAttribute('aria-checked',checked);menu.append(item);
            item.onclick=()=>{if(option==='Key tenors')keyOnly=!keyOnly;else if(option==='Heatmap mode')heat=!heat;else linear=option==='Linear scale';renderYields();refresh();};
          }
        };refresh();break;
      }
      case 'Download and share':{
        const menu=anchored(target,'Snapshot');
        for(const choice of ['Download image','Copy image','Copy link','Open in new tab','Post image','Download as CSV file']){
        if(choice.startsWith('Download as'))menu.append(create('strong','Table'));
        const item=create('button',choice);menu.append(item);item.onclick=async()=>{
        menu.remove();if(choice==='Post image')login();
        if(choice==='Copy link')copyLink();
        if(choice==='Download image')download(chart.toDataURL(),'yield-curves.png');
        if(choice==='Open in new tab')window.open(location.href,'_blank','noopener');
        if(choice==='Copy image')chart.toBlob(blob=>navigator.clipboard.write([new ClipboardItem({'image/png':blob})]));
        if(choice==='Download as CSV file')download('data:text/csv;charset=utf-8,'+encodeURIComponent(['Country,On date,'+tenors.join(','),...curves.map(row=>'USA,"'+row.label+'",'+row.rates.join(','))].join('\n')),'yield-curves.csv');
        };}break;}
      case 'Fullscreen mode':target.setAttribute('aria-label',yields.classList.toggle('full')?'Exit fullscreen mode':'Fullscreen mode');break;
      case 'Chart':case 'Map':map=action==='Map';all('.wb-ybar button').forEach(button=>button.classList.toggle('selected',button===target));break;
      case 'collapse':find('#wb-ytable').hidden=!find('#wb-ytable').hidden;target.setAttribute('aria-label',find('#wb-ytable').hidden?'Expand table':'Collapse table');break;
      case 'maximize':find('.wb-yplot').hidden=!find('.wb-yplot').hidden;break;
      case 'clone':curves.push({...curves[index]});break;
      case 'remove':curves.splice(index,1);break;
      case 'date':case 'add':choices('On date',source.map(row=>row.label),label=>{
        const row=source.find(item=>item.label===label);curves[action==='add'?curves.length:index]={...row};renderYields();
      });break;
    }
    renderYields();
  };
  document.addEventListener('keydown',event=>{if(event.key==='Escape')yields.classList.remove('full');});
  new ResizeObserver(plotYields).observe(chart);renderYields();
})();
