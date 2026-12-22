(() => {
  const select = selector => document.querySelector(selector);
  const application = select('#wb-apply');
  const address = select('#wb-address');
  if (address) address.oninput = () => select('#wb-next').disabled = !address.value.trim();
  const features = [...document.querySelectorAll('.wb-feature')];
  let current = 0;
  document.querySelectorAll('[data-story]').forEach(button => button.onclick = () => {
    current += Number(button.dataset.story);
    features.forEach((article,index) => article.hidden = index !== current);
    select('#wb-current').textContent = `${current+1}/${features.length}`;
    select('[data-story="-1"]').disabled = !current;
    select('[data-story="1"]').disabled = current === features.length-1;
  });
  const list = select('.wb-kinds');
  if (list) {
    const update = () => {
      select('[data-scroll="-1"]').disabled = list.scrollLeft < 2;
      select('[data-scroll="1"]').disabled = list.scrollLeft + list.clientWidth >= list.scrollWidth - 2;
    };
    list.onscroll = update;
    new ResizeObserver(update).observe(list);
    document.querySelectorAll('[data-scroll]').forEach(button => button.onclick = () => {
      const step = list.children[1].offsetLeft - list.children[0].offsetLeft;
      const count = Math.max(1, Math.round(list.clientWidth / step));
      const index = Math.round(list.scrollLeft / step) + Number(button.dataset.scroll) * count;
      list.scrollTo({left: index * step, behavior:'smooth'});
    });
  }
  if (application) {
    document.querySelectorAll('[data-open="wb-apply"]').forEach(button => {
      button.addEventListener('click', () => {
        const name = application.querySelector('[name=store]');
        if (!name.value || select('#wb-search').value) name.value = select('#wb-search').value;
        if (button.dataset.business) application.querySelector('select').value = button.dataset.business;
      });
    });
    select('#wb-search').onkeydown = event => {
      if (event.key === 'Enter') {
        event.preventDefault();
        select('.wb-estimate .action').click();
      }
    };
    document.addEventListener('click',event => {
      document.querySelectorAll('.wb-bar details,.wb-ownership').forEach(panel => {
        if (!panel.querySelector('summary').contains(event.target)) panel.open = false;
      });
    });
  }
  const dismiss = select('#wb-dismiss');
  if (dismiss) dismiss.onclick = () => dismiss.parentElement.remove();
  const create = select('#wb-create');
  if (create) {
    const form = create.querySelector('form');
    const stages = [...form.querySelectorAll('section')];
    const progress = form.querySelectorAll('i');
    const [next, back] = form.querySelectorAll('button');
    let index = 0;
    const update = () => {
      stages.forEach((stage, number) => {
        stage.hidden = number !== index;
        stage.querySelector('input').required = index === number && number < 2;
        progress[number].classList.toggle('active', number === index);
      });
      back.hidden = !index;
      next.textContent = index === 2 ? 'Create a meal plan' : 'Next';
      const input = stages[index].querySelector('input');
      input.focus();
      input.oninput = () => next.disabled = index !== 2 && !input.value.trim();
      input.oninput();
    };
    form.onsubmit = event => {
      if (index === 2) return;
      event.preventDefault();
      index++;
      update();
    };
    back.onclick = () => { index--; update(); };
    create.onclose = () => location.replace('/meal-plan');
    create.showModal();
    update();
  }
  const modes = select('#wb-modes');
  if (modes) {
    const prompt = select('#wb-location');
    if (new URLSearchParams(location.search).get('mod') === 'pickupLocationRequest') prompt.showModal();
    prompt.onclose = () => history.replaceState(null,'',location.pathname);
    select('#wb-manual').onclick = () => {
      prompt.close();
      select('#ue-address').showModal();
    };
    select('#wb-allow').onclick = () => {
      prompt.close();
      select('#wb-denied').showModal();
    };
    select('.ue-address').before(modes);
    const changeMode = async mode => {
      const response = await fetch('/api/preferences', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode})});
      if (response.ok) document.querySelectorAll('[data-mode]').forEach(option => option.classList.toggle('dark',option.dataset.mode === mode));
    };
    modes.querySelector('a').onclick = async event => {
      event.preventDefault();
      await changeMode('Delivery');
      location.assign(modes.querySelector('a').href);
    };
    const cards = [...document.querySelectorAll('.wb-results a')];
    const results=select('.wb-results'), entries=Array.from(results.children), best=select('#best');
    let price=0,sort=0;
    function filter(){
      const key=card=>[+card.dataset.position,-Number(card.dataset.rating),parseFloat(card.dataset.eta),parseFloat(card.dataset.eta.split('•')[1])][sort];
      const visible=entries.filter(card=>(!price||+card.dataset.price===price)&&(best.ariaPressed!=='true'||+card.dataset.rating>=4.5));
      results.replaceChildren(...visible.sort((left,right)=>key(left)-key(right)));
      select('#wb-empty').hidden=visible.length>0;
    }
    best.onclick=()=>{best.ariaPressed=String(best.ariaPressed!=='true');filter()};
    const menus=document.querySelectorAll('.pickup-choice');
    function closeMenus(){menus.forEach(menu=>{menu.lastElementChild.hidden=true;menu.firstElementChild.ariaExpanded='false'})}
    menus.forEach(menu=>{
      const trigger=menu.firstElementChild,panel=menu.lastElementChild;
      trigger.onclick=()=>{const open=panel.hidden;closeMenus();panel.hidden=!open;trigger.ariaExpanded=String(open)};
      panel.querySelectorAll('button').forEach(option=>option.onclick=()=>{
        const index=+option.dataset.choice;
        if(panel.id==='options-Price')price=index;else sort=index;
        trigger.classList.toggle('active',index!==0);
        for(const child of panel.children)child.ariaPressed=String(option===child);
        closeMenus();filter();trigger.focus();
      });
    });
    document.addEventListener('click',event=>{if(!event.target.closest('.pickup-choice'))closeMenus()});
    document.addEventListener('keydown',event=>{if(event.key==='Escape')closeMenus()});
    for(const entry of entries){
      const heart=entry.querySelector('.pickup-heart');
      heart.onclick=async()=>{
        heart.disabled=true;
        try{
          const response=await fetch('/api/pickup/favorite',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path:entry.querySelector('a').getAttribute('href'),saved:heart.ariaPressed!=='true'})});
          if(response.status===401){
            const payload=await response.json().catch(()=>({}));
            location.assign(payload.signin||'/signin?next=%2Fpickup%2Fnear-me');
            return;
          }
          if(response.ok)heart.ariaPressed=String((await response.json()).saved);
        }finally{heart.disabled=false}
      };
    }
    const pane=select('.pickup-map'),world=select('.pickup-world'),toggle=select('.map-toggle');
    let zoom=1,offsetX=0,offsetY=0,drag=null;
    function move(){
      world.style.transform=`translate(${offsetX}px,${offsetY}px) scale(${zoom})`;
      pane.setAttribute('aria-label',`Pickup map, ${Math.round(zoom*100)}%`);
      select('.map-zoom button:first-child').disabled=zoom>=2;
      select('.map-zoom button:last-child').disabled=zoom<=.5;
    }
    toggle.onclick=()=>{
      const collapsed=pane.parentNode.classList.toggle('collapsed');
      toggle.ariaExpanded=String(!collapsed);toggle.ariaLabel=collapsed?'Expand map':'Collapse map';
    };
    select('.map-locate').onclick=()=>{offsetX=offsetY=0;zoom=1;move();select('.pickup-center').animate([{transform:'scale(1.45)'},{transform:'scale(1)'}],400)};
    select('.map-zoom button:first-child').onclick=()=>{zoom+=.25;move()};
    select('.map-zoom button:last-child').onclick=()=>{zoom-=.25;move()};
    world.onpointerdown=event=>{drag=[event.clientX-offsetX,event.clientY-offsetY];world.setPointerCapture(event.pointerId)};
    world.onpointermove=event=>{if(drag){offsetX=event.clientX-drag[0];offsetY=event.clientY-drag[1];move()}};
    world.onpointerup=world.onpointercancel=()=>{drag=null};
    cards.forEach(card => card.onclick = async event => {
      event.preventDefault();
      await changeMode('Pickup');
      location.assign(card.href);
    });
    select('#ue-address [data-mode="Delivery"]').addEventListener('click', () => modes.querySelector('a').click());
    select('#ue-address input').placeholder = 'Enter pickup address';
    document.querySelectorAll('[data-mode]').forEach(option => option.classList.toggle('dark', option.dataset.mode === 'Pickup'));
  }
})();
