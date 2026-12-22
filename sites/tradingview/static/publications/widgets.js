(() => {
  const find = selector => document.querySelector(selector);
  const lookup = find('#lookup');
  find('[data-tool="search"]').onclick = () => {lookup.showModal(); lookup.querySelector('input').focus();};
  lookup.querySelector('input').oninput = event => lookup.querySelectorAll('a').forEach(link => link.hidden = !link.textContent.toLowerCase().includes(event.target.value.toLowerCase()));
  find('[data-tool="theme"]').onclick = () => {
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
  };
  const form = find('#configuration');
  if (!form) return;
  const fields = form.elements, assets = JSON.parse(form.dataset.assets), preview = find('#preview'), live = find('#live');
  const periods = {'1D':'1 minute','1M':'30 minutes','3M':'1 hour','1Y':'1 day','5Y':'1 week','All':'1 month'};
  function button(text, handler) {
    const control = document.createElement('button');
    control.type = 'button'; control.textContent = text; control.onclick = handler;
    return control;
  }
  function row(group, entries, initial) {
    const parent = find('#'+group), wrapper = document.createElement('div'), choice = document.createElement('select');
    choice.setAttribute('aria-label', group==='symbols'?'Symbol':'Date range');
    for (const [key,text] of entries) choice.add(new Option(key+'   '+text,key,false,key===initial));
    const remove = button('×', () => {if(parent.children.length>1)wrapper.remove();else choice.focus();});
    choice.onchange = () => remove.setAttribute('aria-label','Remove '+choice.value);
    choice.onchange(); wrapper.append(choice,remove); parent.append(wrapper); return choice;
  }
  const options = assets.map(asset=>[asset.code,asset.name]);
  function defaults() {
    find('#symbols').replaceChildren();find('#ranges').replaceChildren();
    options.slice(0,3).forEach(([key])=>row('symbols',options,key));
    Object.keys(periods).forEach(key=>row('ranges',Object.entries(periods),key));
    live.hidden=true;preview.removeAttribute('style');
  }
  defaults();
  function size(width='',height='') {
    fields.width.value=width;fields.height.value=height;fields.auto.checked=!width;
    preview.style.width=width?width+'px':'';preview.style.height=height?height+'px':'';
  }
  function draw() {
    live.hidden=false;
    const nav = live.querySelector('nav'), canvas=live.querySelector('canvas');nav.replaceChildren();
    const selected = Array.from(form.querySelectorAll('#symbols select'),item=>assets.find(asset=>asset.code===item.value));
    const ranges = Array.from(form.querySelectorAll('#ranges select'),item=>item.value);
    let current = selected[0], period = ranges[0];
    function plot() {
      const values=current.bars.slice(-[12,24,36,52,75,90][Object.keys(periods).indexOf(period)]);
      const dark=fields.theme.value==='Dark';
      preview.style.background = fields.transparent.checked?'transparent':dark?'#131722':fields.background.value;
      preview.style.color = dark?'white':'#171717';nav.hidden=!fields.header.checked;
      nav.replaceChildren(...selected.map(asset=>button(asset.code,()=>{current=asset;plot();})),new Intl.NumberFormat(fields.locale.value).format(values.at(-1)));
      nav.querySelectorAll('button').forEach(item=>item.classList.toggle('selected',item.textContent===current.code));
      live.querySelector('footer')?.remove();
      if(fields.dates.checked){const footer=document.createElement('footer');ranges.forEach(key=>{const item=button(key,()=>{period=key;plot();});item.classList.toggle('selected',period===key);footer.append(item);});live.append(footer);}
      const width=canvas.width=canvas.clientWidth*2,height=canvas.height=canvas.clientHeight*2;
      const context=canvas.getContext('2d'),minimum=Math.min(...values),spread=Math.max(...values)-minimum||1;
      function line(series,color){context.beginPath();series.forEach((value,index)=>context.lineTo(index*width/(series.length-1),height*(.95-.9*(value-minimum)/spread)));context.strokeStyle=color;context.lineWidth=3;context.stroke();}
      line(values,fields.color.value);
      if(fields.type.value==='Area'){context.lineTo(width,height);context.lineTo(0,height);context.fillStyle=fields.color.value+'22';context.fill();}
      if(fields.average.checked)line(values.map((value,index)=>{const sample=values.slice(Math.max(0,index-6),index+1);return sample.reduce((sum,price)=>sum+price,0)/sample.length;}),'#f58b25');
      const credit=preview.querySelector('.credit');credit.replaceChildren();selected.forEach(asset=>{const link=document.createElement('a');link.href='/symbols/'+asset.slug+'/';link.textContent=asset.name;credit.append(link,' ');});credit.append('stock price by TradingView');
    }
    plot();
  }
  const actions={desktop:()=>size(), tablet:()=>size(768,480),mobile:()=>size(375,480),size:()=>size(),fullscreen:()=>document.fullscreenElement?document.exitFullscreen():find('.workbench').requestFullscreen(),join:()=>find('#join').showModal(),add:()=>row('symbols',options,options[3][0]).focus(),range:()=>row('ranges',Object.entries(periods),'1D').focus()};
  form.querySelectorAll('[data-tool]').forEach(control=>control.onclick=actions[control.dataset.tool]);
  fields.width.onchange=fields.height.onchange=()=>size(fields.width.value,fields.height.value);
  fields.auto.onchange=()=>fields.auto.checked?size():size(preview.clientWidth,preview.clientHeight);
  fields.zoom.onchange=()=>preview.style.transform=`scale(${parseInt(fields.zoom.value)/100})`;
  form.onsubmit=event=>{event.preventDefault();draw();find('.workbench').scrollIntoView({block:'center'});};
  form.onreset=()=>setTimeout(defaults,0);
})();
