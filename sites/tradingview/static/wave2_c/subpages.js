(() => {
  const all = selector => [...document.querySelectorAll(selector)];
  const one = selector => document.querySelector(selector);
  const select = (selector,button) => all(selector).forEach(item => {
    item.classList.toggle('selected',item===button);
    item.setAttribute('aria-pressed',String(item===button));
  });
  for (const button of all('[data-provider]')) button.onclick=()=>{
    select('[data-provider]',button);
    all('.wc-headline').forEach(row=>row.hidden=!!button.dataset.provider && row.dataset.source!==button.dataset.provider);
  };
  const grid=one('[data-community-grid] .wb-grid');
  if (grid) {
    const cards=[...grid.querySelectorAll('.wb-card')];
    const empty=one('[data-community-empty]');
    const videos=one('[data-community-video]');
    const render=()=>{
      const minds=one('[data-community-view=minds]').classList.contains('selected');
      const only=videos.getAttribute('aria-pressed')==='true';
      const popular=one('[data-community-sort=popular]').classList.contains('selected');
      const sorted=cards.slice();
      if(!popular) sorted.sort((first,second)=>Date.parse(second.querySelector('time').textContent+' 2026')-Date.parse(first.querySelector('time').textContent+' 2026'));
      for(const card of sorted){card.hidden=minds || (only && !card.querySelector('.wb-play'));grid.append(card)}
      empty.hidden=cards.some(card=>!card.hidden);
      empty.textContent=minds?'No minds yet':only?'No video ideas found':'No ideas found';
    };
    for(const selector of ['[data-community-view]','[data-community-sort]']) for(const button of all(selector)) button.onclick=()=>{select(selector,button);render()};
    videos.onclick=()=>{videos.setAttribute('aria-pressed',String(videos.getAttribute('aria-pressed')!=='true'));render()};
  }
  const ratings=one('[data-default-ratings]');
  if(ratings){
    const original=JSON.parse(ratings.dataset.defaultRatings);
    const prices=JSON.parse(one('[data-current]').dataset.current).bars.map(row=>row[3]);
    function evaluate(period){
      if(period===7)return original;
      const windowSize=[1,2,3,4,5,6,7,8,12,16][period];
      const samples=prices.filter((value,index)=>(prices.length-index-1)%windowSize===0);
      const last=samples.at(-1);
      const classify=level=>Math.abs(last-level)<Math.abs(last)*.001?1:last>level?2:0;
      const oscillators=Array.from({length:11},(_,index)=>classify(samples.at(-Math.min(samples.length,index+2))));
      const averages=[5,10,20,30,50,100,200].flatMap(length=>{
        const series=samples.slice(-length);
        const mean=series.reduce((sum,value)=>sum+value,0)/series.length;
        const ema=series.reduce((value,price)=>value+(price-value)*2/(length+1));
        return [classify(mean),classify(ema)];
      });
      averages.push(classify((Math.max(...samples.slice(-26))+Math.min(...samples.slice(-26)))/2));
      return [oscillators,oscillators.concat(averages),averages].map(votes=>{
        const count=[0,1,2].map(choice=>votes.filter(value=>value===choice).length);
        const score=(count[2]-count[0])/votes.length;
        return [score<-.5?'Strong sell':score<-.1?'Sell':score>.5?'Strong buy':score>.1?'Buy':'Neutral',...count];
      });
    }
    for(const button of all('[data-summary-period]'))button.onclick=()=>{
      select('[data-summary-period]',button);
      const period=Number(button.dataset.summaryPeriod);
      one('.wc-tech-tables').hidden=period!==7;
      evaluate(period).forEach(([signal,...counts],index)=>{
        const panel=ratings.children[index];
        panel.querySelector('strong').textContent=signal;
        panel.querySelector('.wb-meter').style.setProperty('--turn',({'Strong sell':-162,'Sell':-126,'Buy':-54,'Strong buy':-18}[signal]||-90)+'deg');
        panel.querySelectorAll('b').forEach((node,position)=>node.textContent=counts[position]);
      });
    };
  }
  const copy=one('[data-wire-copy]');
  if(copy)copy.onclick=async()=>{try{await navigator.clipboard.writeText(location.href);copy.querySelector('span').textContent='Copied'}catch{copy.querySelector('span').textContent=location.pathname}};
})();
