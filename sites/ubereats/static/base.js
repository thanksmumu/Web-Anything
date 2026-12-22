(() => {
  const one=(selector,parent=document)=>parent.querySelector(selector);
  const all=(selector,parent=document)=>Array.from(parent.querySelectorAll(selector));
  async function post(data,url='/api/preferences') {
    const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    if(!response.ok) throw Error('Please try again');
    return response.json();
  }
  all('[data-open]').forEach(button=>button.onclick=()=>document.getElementById(button.dataset.open).showModal());
  all('[data-close]').forEach(button=>button.onclick=()=>button.closest('dialog').close());
  one('#availability[data-initial]')?.showModal();
  all('dialog').forEach(panel=>panel.addEventListener('click',event=>{
    const rect=panel.getBoundingClientRect();
    if(event.target===panel && (event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)) panel.close();
  }));
  const languages=one('#languages');
  if(languages && (languages.classList.contains('empty-language') || document.body.classList.contains('wb-signup'))){
    const syncLanguage=()=>{
      const requested=new URLSearchParams(location.search).get('mod')==='selectLanguage';
      if(requested && !languages.open)languages.showModal();
      if(!requested && languages.open)languages.close();
    };
    languages.onclose=()=>{
      const url=new URL(location.href);
      if(languages.open || url.searchParams.get('mod')!=='selectLanguage')return;
      url.searchParams.delete('mod');
      url.searchParams.delete('ps');
      history.replaceState(null,'',url);
    };
    all('[data-open=languages]').forEach(button=>button.addEventListener('click',()=>{
      const url=new URL(location.href);
      url.searchParams.set('mod','selectLanguage');
      url.searchParams.set('ps','1');
      history.pushState(null,'',url);
    }));
    window.addEventListener('popstate',syncLanguage);
    window.addEventListener('pageshow',syncLanguage);
    syncLanguage();
  }
  all('[data-language]').forEach(button=>button.onclick=async()=>{
    await post({language:button.dataset.language});
    const path=location.pathname.replace(/^\/us-es\//,'/');
    if(languages.classList.contains('empty-language'))location.assign(button.dataset.language==='Español'&&path.startsWith('/account')?'/us-es'+path+'?slr=1':path);
    else location.reload();
  });
  all('[data-mode]').forEach(button=>button.onclick=async()=>{
    await post({mode:button.dataset.mode});
    all('[data-mode]').forEach(item=>item.classList.toggle('dark',item===button));
    one('#ue-address input').placeholder='Enter '+button.dataset.mode.toLowerCase()+' address';
  });
  const savings=one('.savings button');
  if(savings)savings.onclick=async()=>{await post({savings:0});savings.parentNode.remove()};
  all('.address-form').forEach(form=>{
    const input=one('input',form),list=one('.suggestions',form),clear=one('.clear',form);
    let revision=0;
    function display(visible){list.hidden=!visible;input.setAttribute('aria-expanded',String(visible))}
    function message(text){revision++;const notice=document.createElement('p');notice.textContent=text;list.replaceChildren(notice);display(true)}
    async function lookup(){
      const current=++revision;
      clear.hidden=!input.value;
      const query=input.value.trim();
      if(!query && form.closest('dialog')){display(false);return}
      const options=await (await fetch('/api/addresses?q='+encodeURIComponent(query))).json();
      if(current!==revision)return;
      list.replaceChildren();
      if(!options.length&&query.length>=2)options.push(query);
      options.forEach(address=>{
        const button=document.createElement('button');button.type='button';button.role='option';button.textContent=address;
        button.onclick=()=>{input.value=address;clear.hidden=false;display(false);form.requestSubmit()};list.append(button);
      });display(options.length>0);
    }
    input.oninput=lookup;input.onfocus=lookup;
    input.onkeydown=event=>{if(event.key==='Escape'){revision++;display(false)}if(event.key==='ArrowDown')list.firstElementChild?.focus()};
    document.addEventListener('click',event=>{if(!form.contains(event.target)){revision++;display(false)}});
    clear.onclick=()=>{input.value='';input.focus();lookup()};
    const locate=one('.locate',form);
    if(locate)locate.onclick=()=>message('To use this feature, open your browser settings and allow location sharing on Uber Eats.');
    form.onsubmit=async event=>{
      event.preventDefault();const address=input.value.trim();
      if(address.length<2){input.focus();message('Enter your address to find local favorites');return}
      const result=await post({address});
      if(form.closest('dialog'))location.reload();else location.assign(result.next);
    };
  });
  const promo=one('#promos');
  if(promo){
    promo.showModal();promo.onclose=()=>location.replace('/');
    const details=one('#promo-details');
    const syncModal=()=>{
      if(new URLSearchParams(location.search).get('mod')==='savingDetails')details.showModal();
      else if(details.open)details.close();
    };
    one('#details').onclick=()=>{history.pushState(null,'','?mod=savingDetails&ps=1');syncModal()};
    details.onclose=()=>{if(location.search.includes('savingDetails'))history.replaceState(null,'','?mod=promos')};
    window.addEventListener('popstate',syncModal);syncModal();
    const code=one('#code input'),apply=one('#code button'),status=one('.promos [role=status]');
    code.oninput=()=>{apply.disabled=!code.value.trim();status.textContent=''};
    one('#code').onsubmit=async event=>{
      event.preventDefault();if(code.value.trim().toUpperCase()!=='DELIVERY'){status.textContent='This promo code is not valid.';return}
      await post({promo:'DELIVERY'});status.textContent='Promotion applied';apply.disabled=true;
    };
    const advance=one('.advance'),track=one('.offer-track');
    advance.onclick=()=>{
      const forward=track.scrollLeft<5;track.scrollLeft=forward?track.scrollWidth:0;
      advance.ariaLabel=forward?'Previous':'Next';advance.style.transform=forward?'rotate(180deg)':'';
    };
  }
  const stores=one('.store-row');
  if(stores){
    one('.store-section').id='stores';one('.popular').id='popular';
    const controls=all('[data-slide]');
    function update(){
      controls[0].disabled=stores.scrollLeft<2;
      controls[1].disabled=stores.scrollLeft+stores.clientWidth>=stores.scrollWidth-2;
      all('.pages i').forEach((dot,index)=>dot.classList.toggle('active',index===Number(!controls[0].disabled)));
    }
    controls.forEach(button=>button.onclick=()=>stores.scrollBy({left:button.dataset.slide*stores.clientWidth,behavior:'smooth'}));
    stores.onscroll=update;window.addEventListener('resize',update);update();
    const tabs=all('[data-section]'),more=one('#expand');
    tabs.forEach((tab,index)=>tab.onclick=()=>{
      tabs.forEach(item=>item.setAttribute('aria-selected',String(item===tab)));
      all('.popular [role=tabpanel]').forEach((panel,num)=>panel.hidden=index!==num);
      one('.popular').classList.remove('expanded');more.textContent='Load more '+tab.dataset.label;
    });
    more.onclick=()=>{more.textContent=(one('.popular').classList.toggle('expanded')?'Show fewer ':'Load more ')+one('[data-section][aria-selected=true]').dataset.label};
    if(location.search.includes('tab=cities'))tabs[2].click();
  }
  const again=one('#order-again');
  if(again)again.onclick=async()=>{again.disabled=true;location.assign((await post({reorder:true},'/api/orders')).url)};
})();
