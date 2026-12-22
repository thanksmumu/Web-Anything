(() => {
  const find = selector => document.querySelector(selector);
  const form = find('#filters');
  const fields = form.elements;
  const rows = Array.from(document.querySelectorAll('[data-row]'), node => ({node, data:JSON.parse(node.dataset.row)}));
  const criteria = find('#criteria');
  const metrics = {relative:'Rel vol',cap:'Mkt cap',pe:'P/E',eps:'EPS dil TTM',growth:'EPS dil growth TTM YoY',dividend:'Div yield % TTM',income:'Net income',cash:'Cash',efficiency:'ROE %',target:'Price target',extended:'Extended price',flow:'Cash flow',equity:'Total equity',sma:'SMA 20',margin:'Net margin %',revenue:'Revenue',book:'Book value per share'};
  const views={overview:'code price change volume relative cap pe eps growth dividend',performance:'code price change volume high low turnover relative',technicals:'code price change sma high low relative','extended hours':'code price extended volume turnover',forecasts:'code price target growth eps',valuation:'code price cap pe eps book',dividends:'code price dividend eps growth',profitability:'code price margin efficiency income','income statement':'code revenue income growth eps','balance sheet':'code equity cash book','cash flow':'code cash flow income','per share':'code price eps book dividend'};
  const stocks=!!find('[data-pick="cap"]');
  const compact=new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:2});
  if(stocks) for(const [key,label] of Object.entries(metrics)){
    const th=document.createElement('th'),button=document.createElement('button');
    button.dataset.sort=key;button.textContent=label;th.append(button);find('thead tr').append(th);
    for(const {node,data} of rows){const cell=node.insertCell();cell.textContent=data[key]==null?'—':compact.format(data[key]);}
  }
  function columns(mode){
    const keys=Array.from(document.querySelectorAll('[data-sort]'),button=>button.dataset.sort);
    const allowed=stocks?views[mode].split(' '):null;
    const excluded={overview:[],performance:[4,5,6],price:[3,7]}[mode]||[];
    for(const row of [find('thead tr'),...rows.map(entry=>entry.node)])for(const cell of row.cells)cell.hidden=allowed?!allowed.includes(keys[cell.cellIndex]):excluded.includes(cell.cellIndex);
  }
  columns('overview');
  document.querySelectorAll('[data-jump-tab]').forEach(button=>button.onclick=()=>{button.closest('details').open=false;find(`[data-mode="${button.dataset.jumpTab}"]`).click()});
  function render(initial=false) {
    const field = fields.sort.value;
    const direction = Number(fields.order.value);
    let count = 0;
    rows.sort(({data:a},{data:b}) => direction * (field==='code' ? a.code.localeCompare(b.code) : ((a[field]??-Infinity)-(b[field]??-Infinity))));
    for (const {data,node} of rows) {
      node.hidden = initial===true || !`${data.code} ${data.name}`.toLowerCase().includes(fields.q.value.toLowerCase()) ||
        (fields.watch.checked && !data.watched) || (fields.low.value && data.price < +fields.low.value) ||
        (fields.high.value && data.price > +fields.high.value) || (fields.change.value && data.change < +fields.change.value) ||
        (fields.maxchange.value && data.change >= +fields.maxchange.value) || (fields.volume.value && data.volume < +fields.volume.value);
      if(field==='value' && !(data.price>=data.high*.93 && data.pe>0 && data.pe<25))node.hidden=true;
      if(field==='growth' && !(data.growth>0 && data.margin>0))node.hidden=true;
      if (node.hidden) node.remove();
      else { count++; find('tbody').append(node); }
    }
    find('.wc-empty').hidden = count>0;
    document.querySelectorAll('[data-sort]').forEach(button => button.parentElement.setAttribute('aria-sort',button.dataset.sort===field ? direction===1?'ascending':'descending':'none'));
  }
  function sort(key,order){fields.sort.value=key;fields.order.value=order;render()}
  for (const {node} of rows) node.onclick=event=>{if (!event.target.closest('a')) node.querySelector('a').click()};
  document.querySelectorAll('[data-sort]').forEach(button=>button.onclick=()=>sort(button.dataset.sort,fields.sort.value===button.dataset.sort?-fields.order.value:-1));
  document.querySelectorAll('[data-pick]').forEach(button=>button.onclick=()=>{
    const key = button.dataset.pick;
    document.querySelectorAll('[data-pick]').forEach(item=>item.classList.toggle('is-on',item===button));
    for (const input of criteria.querySelectorAll('input')) input.value='';
    fields.watch.checked=key==='watch'; fields.q.value='';
    if (key==='up') fields.change.value='0';
    if (key==='down') fields.maxchange.value='0';
    sort(['up','down'].includes(key)?'change':['watch','all'].includes(key)?'code':key,['down','all'].includes(key)?1:-1);
  });
  document.querySelectorAll('[data-mode]').forEach(button=>button.onclick=()=>{
    document.querySelectorAll('[data-mode]').forEach(item=>item.classList.toggle('is-on',item===button));
    columns(button.dataset.mode);
    render();
  });
  find('#add-filter').onclick=()=>criteria.hidden=!criteria.hidden;
  document.querySelectorAll('[data-save]').forEach(button=>button.onclick=()=>{document.querySelectorAll('details').forEach(el=>el.open=false);form.querySelector('dialog').showModal();fields.preset.focus()});
  find('#cancel').onclick=()=>form.querySelector('dialog').close();
  fields.q.onkeydown=event=>{if(event.key==='Enter')event.preventDefault()};
  form.oninput=render;
  criteria.hidden=![...criteria.querySelectorAll('input')].some(input=>input.value);
  const view=find('.wc-screen').dataset.view;
  document.querySelectorAll('[data-reset]').forEach(button=>button.onclick=()=>{
    document.querySelectorAll('details').forEach(menu=>menu.open=false);
    find('[data-pick=all]').click();
    criteria.hidden=true;
  });
  if(view) find(`[data-pick="${view.includes('gainer')?'up':view.includes('loser')?'down':'turnover'}"]`).click();else render(false);
})();
