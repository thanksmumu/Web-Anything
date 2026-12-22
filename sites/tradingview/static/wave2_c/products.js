(() => {
  const select=selector=>document.querySelector(selector);
  const all=selector=>[...document.querySelectorAll(selector)];
  const picker=select('.wc-broker-picks details');
  if(picker){
    const search=picker.querySelector('input');
    picker.ontoggle=()=>{if(picker.open)search.focus()};
    search.oninput=()=>picker.querySelectorAll('a').forEach(item=>item.hidden=!item.textContent.toLowerCase().includes(search.value.toLowerCase()));
    document.addEventListener('click',event=>{if(!picker.contains(event.target))picker.open=false});
    document.addEventListener('keydown',event=>{if(event.key==='Escape')picker.open=false});
  }
  if(select('.wc-dividends')){
    const reloadCalendar = select('[data-reload-calendar]');
    if (reloadCalendar) reloadCalendar.onclick=()=>location.reload();
    const country = select('.wc-dividends [data-country] span');
    const reset = select('.wc-dividends [data-reset-country]');
    const countries = {us:'United States', gb:'United Kingdom', ca:'Canada', au:'Australia', cn:'China', fr:'France', de:'Germany', in:'India', jp:'Japan', sg:'Singapore', kr:'South Korea', br:'Brazil', it:'Italy', es:'Spain', ch:'Switzerland', mx:'Mexico', nl:'Netherlands', se:'Sweden', hk:'Hong Kong', tw:'Taiwan'};
    function syncCountry() {
      const code = new URL(location.href).searchParams.get('countries');
      const label = code === 'us' ? 'US' : countries[code] || 'Top 20 Economies';
      if (country.textContent !== label) country.textContent = label;
      reset.hidden = !code;
      reset.style.display = code ? '' : 'none';
    }
    if (reset && country) {
      syncCountry();
      new MutationObserver(() => {
      const code = Object.keys(countries).find(key => countries[key] === country.textContent.trim());
      if (!code && country.textContent !== 'Entire world') return;
      const url = new URL(location.href);
      if (code) url.searchParams.set('countries', code);
      else url.searchParams.delete('countries');
      if (url.href !== location.href) history.pushState(null, '', url);
      syncCountry();
      }).observe(country, {childList:true,subtree:true,characterData:true});
      window.addEventListener('popstate', syncCountry);
    }
    const input=select('.wc-dividends input'),day=86400000;
    const today=Date.parse(document.body.dataset.baselineClock.slice(0,10)+'T00:00:00Z');
    let current=today;
    function show(stamp){
      current=stamp;const start=stamp-((new Date(stamp).getUTCDay()+6)%7)*day;
      const format=stamp=>new Date(stamp).toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'});
      select('[data-week-label]').textContent=format(start)+' — '+format(start+6*day)+', '+new Date(start+6*day).getUTCFullYear();input.value=new Date(stamp).toISOString().slice(0,10);
    }
    select('[data-today]').onclick=()=>show(today);
    select('[data-pick-date]').onclick=()=>{input.hidden=!input.hidden;if(!input.hidden)input.showPicker()};
    input.onchange=()=>{if(input.value)show(input.valueAsNumber);input.hidden=true};
    all('[data-offset]').forEach(button=>button.onclick=()=>show(current+7*day*Number(button.dataset.offset)));show(today);
  }
})();
