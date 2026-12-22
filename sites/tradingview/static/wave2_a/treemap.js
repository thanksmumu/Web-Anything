(() => {
  const map=document.querySelector('.ua-treemap');
  const instruments=JSON.parse(map.dataset.instruments);
  const panel=document.querySelector('.ua-map-status');
  const selection=key=>document.querySelector(`.ax-options [title="${key}"] span`)?.textContent || '';
  const equityIndices={
    'Dow Jones Industrial Average':'AAPL AMZN JNJ JPM MSFT NVDA PG V WMT',
    'Nasdaq 100':'AAPL AMD AMZN ASML AZN CTAS GOOGL MSFT MU NVDA PLTR SNDK TSLA WDC WMT',
    'S&P 500 Index':'AAPL ACN AMD AMZN CTAS FDS GIS GOOGL JBL JNJ JPM LEN MSFT MU NVDA PG PLTR PSX SNDK TSLA V WDC WMT'
  };
  const listings={'USA':'AMEX NASDAQ CBOE NYSE','Canada':'TSX TSXV','UK':'LSE','Japan':'TSE','Hong Kong, China':'HKEX','Germany':'XETR','Australia':'ASX','India':'NSE BSE','France':'EURONEXT','Italy':'MIL','Switzerland':'SIX'};
  const themes={
    'AI coins':'FET RENDER TAO NEAR ICP GRT AKT VIRTUAL',
    'Centralized exchange coins':'BNB OKB BGB LEO KCS CRO GT WBT',
    'Coins DeFi':'AAVE UNI SKY2 MORPHO LINK RAY JUPI HYPE CRV',
    'DePIN coins':'RENDER FIL HNT THETA ICP AKT',
    'Decentralized exchange coins':'UNI RAY JUPI HYPE CRV CAKE DYDX',
    'Gaming and metaverse coins':'AXS SAND MANA IMX GALA APE RON',
    'Layer 1 coins':'BTC ETH SOL XRP BNB SUI TRX ADA AVAX TON NEAR ICP LTC BCH DOGE XLM DOT APT HBAR',
    'Meme coins':'DOGE SHIB PEPE TRUMP BONK FLOKI WIF PUMPF MEMECORE',
    'Real-world assets coins':'PAXG XAUT ONDO LINK QNT',
    'Smart contract platform coins':'ETH SOL ADA TRX BNB SUI AVAX TON NEAR ICP DOT APT HBAR'
  };
  function eligible(item,source) {
    if(map.dataset.market==='stock') return (equityIndices[source]||'').split(' ').includes(item.code);
    if(map.dataset.market==='etf') return (listings[source]||'').split(' ').includes(item.slug.split('-')[0]);
    const asset=item.code.replace(/USD(T|C)?$/,'');
    if(['NZD','AUD','CAD','GBP','EUR','JPY','CHF','XAG','XAU'].includes(asset)||item.code.endsWith('.P'))return false;
    if(source==='Crypto coins')return true;
    if(source==='Crypto coins (Excluding Bitcoin)')return !['BTC','WBTC','CBBTC','BTCB'].includes(asset);
    if(source==='Crypto coins (Excluding Stablecoins)')return !/^(USDT|USDC|DAI|PYUSD|RLUSD|USDE|USD1|USDD|FDUSD|USDS|USDF|BUSD|TUSD|FRAX|GUSD|USDP)$/.test(asset);
    return (themes[source]||'').split(' ').includes(asset);
  }
  function period(label) {
    const [,amount,unit]=label.match(/(\d+)\s*([hHDWMY])/) || [];
    return Number(amount||1)*({h:1,H:1,D:1,W:5,M:21,Y:252}[unit]||1);
  }
  function score(item,label) {
    const series=/volume/i.test(label)?item.volumes:item.prices, days=period(label);
    if (/beta/i.test(label)) {
      const benchmark=instruments.find(row=>row.code==='SPY')||instruments[0];
      const count=Math.min(series.length,benchmark.prices.length,days+1);
      const returns=values=>values.slice(-count).map((value,index,array)=>index?value/array[index-1]-1:0).slice(1);
      const stock=returns(series),index=returns(benchmark.prices);
      const mean=index.reduce((sum,value)=>sum+value,0)/index.length;
      return stock.reduce((sum,value,pos)=>sum+value*(index[pos]-mean),0)/(index.reduce((sum,value)=>sum+(value-mean)**2,0)||1);
    }
    if (/volatility/i.test(label)) {
      const values=series.slice(-Math.max(2,days));return (Math.max(...values)/Math.min(...values)-1)*100;
    }
    return 100*(series.at(-1)/(series.at(-1-days)||series[0]||1)-1);
  }
  function partition(rows,left,top,width,height) {
    if (!rows.length) return;
    if (rows.length===1) {
      const {item,value}=rows[0];
      const tile=document.createElement('a');
      tile.href='/symbols/'+encodeURIComponent(item.slug)+'/';
      tile.style.cssText=`left:${left}px;top:${top}px;width:${width}px;height:${height}px;font-size:${Math.max(10,Math.min(32,width/(item.code.length*.7+1),height/3))}px`;
      const level=Math.min(3,Math.ceil(Math.abs(value)));
      tile.style.background=(value<0?['#414554','#813137','#c33540','#f23645']:['#414554','#126456','#098775','#089981'])[level];
      const metric=selection('Color by');
      const label=(value>0?'+':'')+value.toFixed(2)+(/beta/i.test(metric)?'':'%');
      tile.title=`${item.name} · ${item.prices.at(-1)} · ${metric}: ${label}`;
      tile.setAttribute('aria-label',tile.title);
      const symbol=document.createElement('strong');symbol.textContent=item.code;
      const detail=document.createElement('small');detail.textContent=label;
      if (height>65 && width>75 && item.logo) {const image=new Image(22,22);image.src=item.logo;image.alt='';tile.append(image);}
      tile.append(symbol);if (height>30 && width>42) tile.append(detail);
      tile.onfocus=tile.onmouseenter=()=>panel.textContent=tile.title;
      map.append(tile);return;
    }
    const total=rows.reduce((sum,row)=>sum+row.weight,0);
    let split=1,weight=rows[0].weight;
    while(split<rows.length-1 && weight+rows[split].weight/2<total/2) weight+=rows[split++].weight;
    const fraction=weight/total;
    if(width>=height){partition(rows.slice(0,split),left,top,width*fraction,height);partition(rows.slice(split),left+width*fraction,top,width*(1-fraction),height);}
    else {partition(rows.slice(0,split),left,top,width,height*fraction);partition(rows.slice(split),left,top+height*fraction,width,height*(1-fraction));}
  }
  function draw(){
    if(!map.clientWidth || !map.clientHeight)return;
    map.setAttribute('aria-busy','false');
    map.replaceChildren();
    const color=selection('Color by'),size=selection('Size by'),source=selection('Source'),group=selection('Group by');
    const flag=document.querySelector('.ax-options [title="Source"] img');
    if(flag && map.dataset.market==='etf'){
      const country={USA:'US',Canada:'CA',India:'IN'}[source];
      flag.hidden=!country;
      if(country)flag.src=`/static/shared/flag-${country}.svg`;
    }
    const records=instruments.filter(item=>eligible(item,source)).map((item,rank)=>{
      const weight=/Mono|Equal/i.test(size)?1:/Volume|Turnover/i.test(size)?Math.log1p(item.volumes.at(-1)*(/Turnover/.test(size)?item.prices.at(-1):1)):1/Math.pow(1+rank,.65);
      return {item,weight,value:score(item,color)};
    });
    if(group==='Issuer')records.sort((first,second)=>first.item.name.localeCompare(second.item.name));
    else records.sort((first,second)=>second.weight-first.weight);
    panel.textContent=`${source} · ${records.length} · ${color}`;
    if(records.length)partition(records,0,0,map.clientWidth,map.clientHeight);
    else {
      const message=document.createElement('p');
      message.textContent='No symbols match your filters';
      message.style.cssText='text-align:center;padding-top:20vh;font-size:18px;font-weight:600';
      map.append(message);
    }
  }
  document.querySelectorAll('.ax-map [data-select]').forEach(button=>button.addEventListener('click',()=>requestAnimationFrame(draw)));
  new ResizeObserver(draw).observe(map);
})();
