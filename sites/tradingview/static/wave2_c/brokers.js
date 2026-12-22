(() => {
  const categories={stock:'Stocks',crypto:'Crypto',forex:'Forex',futures:'Futures',etf:'ETFs',options:'Options'};
  function filter(){
    const params=new URLSearchParams(location.search);
    const asset=categories[params.get('type')]||params.get('asset')||'All brokers';
    document.querySelectorAll('[data-asset]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.asset===asset)));
    document.querySelectorAll('[data-assets]').forEach(row=>row.hidden=asset!=='All brokers'&&!row.dataset.assets.split(', ').includes(asset));
  }
  document.querySelectorAll('[data-asset]').forEach(button=>button.onclick=()=>{
    const url=new URL(location.href);url.searchParams.delete('asset');
    const type=Object.keys(categories).find(key=>categories[key]===button.dataset.asset);
    if(type)url.searchParams.set('type',type);else url.searchParams.delete('type');
    history.pushState(null,'',url);filter();
  });
  document.querySelectorAll('[data-order]').forEach(button=>button.addEventListener('click',filter));
  addEventListener('popstate',filter);filter();
  document.querySelectorAll('[data-provider]').forEach(button=>button.addEventListener('click',()=>{
    const modal=document.querySelector('#ua-info');
    const link=document.createElement('a');link.href=button.dataset.provider;link.textContent='Learn more';
    modal.querySelector('p').append(document.createElement('br'),link);
  }));
})();
