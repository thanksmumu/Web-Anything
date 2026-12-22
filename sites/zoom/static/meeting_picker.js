(() => {
  const today = document.currentScript.dataset.today;
  const single = document.querySelector('#day');
  const start = single || document.querySelector('[data-date=start]');
  if (!start) return;
  const end = document.querySelector('[data-date=end]');
  const layer = document.createElement('section');
  layer.className = 'meeting-picker';
  layer.hidden = true;
  document.body.append(layer);
  const iso = date => date.toISOString().slice(0,10);
  const normalize = value => value.replaceAll('/', '-');
  let cursor, pending;
  function button(text, label, handler) {
    const node = document.createElement('button');
    node.type = 'button';
    node.textContent = text;
    node.ariaLabel = label;
    node.onclick = handler;
    return node;
  }
  function choose(value) {
    if (single) {
      single.value = value.replaceAll('-', '/');
      single.setCustomValidity('');
    } else if (!pending) {
      pending = value;
      render();
      return;
    } else {
      [start.value, end.value] = [pending,value].sort();
      end.dispatchEvent(new Event('change'));
    }
    layer.hidden = true;
  }
  function render() {
    layer.replaceChildren();
    for (let offset=0; offset<(end ? 2 : 1); offset++) {
      const month = new Date(Date.UTC(cursor.getUTCFullYear(),cursor.getUTCMonth()+offset,1));
      const panel = document.createElement('div');
      const header = document.createElement('header');
      const nav = (count,text,label) => button(text,label,()=>{
        cursor.setUTCMonth(cursor.getUTCMonth()+count);
        render();
      });
      header.append(nav(-12,'«','上一年'),nav(-1,'‹','上个月'),`${month.getUTCFullYear()}年 ${month.getUTCMonth()+1}月`,nav(1,'›','下个月'),nav(12,'»','下一年'));
      panel.append(header);
      for (const title of '日一二三四五六') {
        const day = document.createElement('span');
        day.textContent=title;
        panel.append(day);
      }
      for (let index=0; index<42; index++) {
        const date = new Date(month);
        date.setUTCDate(index+1-month.getUTCDay());
        const value = iso(date);
        const day = button(date.getUTCDate(), value, ()=>choose(value));
        day.disabled = date.getUTCMonth() !== month.getUTCMonth() || !!single && value < today;
        const first = pending || normalize(start.value);
        day.ariaPressed = String(value === first || (!pending && value === end?.value));
        if (!pending && value > first && value < end?.value) day.className='between';
        panel.append(day);
      }
      layer.append(panel);
    }
    layer.hidden=false;
    const rect=start.getBoundingClientRect();
    layer.style.left=Math.max(8,Math.min(rect.left,innerWidth-layer.offsetWidth-12))+'px';
    layer.style.top=(scrollY+(rect.bottom+layer.offsetHeight>innerHeight && rect.top>layer.offsetHeight ? rect.top-layer.offsetHeight-4 : rect.bottom+4))+'px';
  }
  for (const field of [start,end].filter(Boolean)) {
    field.onblur=null;
    field.onfocus=field.onclick=()=>{
      pending=null;
      const source = normalize(start.value);
      cursor = new Date((/^\d{4}-\d{2}-\d{2}$/.test(source) ? source : today).slice(0,7)+'-01T00:00:00Z');
      if (isNaN(cursor)) cursor = new Date(today.slice(0,7)+'-01T00:00:00Z');
      if (end && end.value && end.value.slice(0,7)===source.slice(0,7)) cursor.setUTCMonth(cursor.getUTCMonth()-1);
      render();
    };
  }
  if (single) {
    single.oninput=()=>{
      const value=normalize(single.value);
      const date=new Date(value+'T00:00:00Z');
      single.setCustomValidity(!isNaN(date) && iso(date)===value && value>=today ? '' : '请选择有效的开始日期');
      layer.hidden=true;
    };
    single.onblur=()=>single.value=single.value.replaceAll('-','/');
    const period=document.querySelector('#period-button');
    const options=document.querySelector('#period-list');
    period.onclick=()=>{options.hidden=!options.hidden;period.ariaExpanded=String(!options.hidden)};
    for (const option of options.children) option.onclick=()=>{
      period.textContent=document.querySelector('[name=period]').value=option.textContent;
      for (const other of options.children) other.ariaSelected=String(other===option);
      options.hidden=true;
      period.ariaExpanded='false';
    };
  }
  function close(event) {
    if (!layer.contains(event.target) && !event.target.closest('.meeting-picker,#day,[data-date]')) layer.hidden=true;
    if (single && !event.target.closest('.period-select')) document.querySelector('#period-list').hidden=true;
  }
  document.addEventListener('pointerdown',close);
  document.addEventListener('focusin',close);
  document.addEventListener('keydown',event=>{if(event.key==='Escape'){layer.hidden=true; document.querySelector('#period-list')?.setAttribute('hidden','')}});
})();
