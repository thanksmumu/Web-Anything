(() => {
  const all = selector => document.querySelectorAll(selector);
  const id = name => document.getElementById(name);
  const save = async (name,value) => {
    const response = await fetch('/api/portal/preference', {method:'POST',body:new URLSearchParams({name,value})});
    if (!response.ok) throw new Error('保存失败');
  };
  function closeMenus(except) {
    for (const panel of all('.popover')) if(panel !== except) panel.hidden=true;
    for (const trigger of all('[data-menu]')) trigger.setAttribute('aria-expanded',String(!id(trigger.dataset.menu).hidden));
  }
  function showMenu(button) {
    const panel=id(button.dataset.menu);
    panel.hidden=false;
    closeMenus(panel);
    const box=button.getBoundingClientRect();
    panel.style.left=Math.max(8,Math.min(innerWidth-panel.offsetWidth-12,box.left-18))+'px';
    panel.style.top=(box.bottom+8)+'px';
    panel.querySelector('input')?.focus();
  }
  for (const button of all('.mast [data-menu]')) button.onmouseenter=()=>showMenu(button);
  document.querySelector('.portal-header')?.addEventListener('mouseleave', () => {
    if(!document.activeElement.closest('.popover')) closeMenus();
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape')closeMenus()});
  document.addEventListener('click', async event => {
    const button=event.target.closest('button');
    if(!event.target.closest('.popover')) closeMenus();
    if(!button)return;
    const data=button.dataset;
    if(data.menu)showMenu(button);
    if(data.open)id(data.open).showModal();
    if('close' in data)button.closest('dialog').close();
    if(data.edit){
      const form=id('edit-'+data.edit);
      form.previousElementSibling.hidden=true;
      form.hidden=false;
      form.querySelector('input,select').focus();
    }
    if('cancel' in data){
      button.form.reset();button.form.hidden=true;
      button.form.previousElementSibling.hidden=false;
    }
    if(data.dismiss){await save(data.dismiss,0);button.closest('.notice').remove()}
    if(data.switch){
      const checked=button.getAttribute('aria-checked')!=='true';
      button.disabled=true;
      try {
        await save(data.switch,Number(checked));
        button.setAttribute('aria-checked',checked);
        const children=button.parentElement.querySelector('.child-options');
        if(children)children.hidden=!checked;
      } finally {button.disabled=false}
    }
  });
  for(const input of all('[data-pref]'))input.onchange=async()=>{
    await save(input.dataset.pref,input.type==='checkbox'?Number(input.checked):input.value);
    if(input.dataset.pref==='language' && /^\/(zh-cn\/)?(join|test)$/.test(location.pathname)){
      const slug=location.pathname.split('/').pop();
      if(['English','简体中文'].includes(input.value))location.assign((input.value==='English'?'/':'/zh-cn/')+slug+location.search);
    }
  };
  for(const form of all('[data-profile]'))form.onsubmit=async event=>{
    event.preventDefault();
    const response=await fetch('/api/portal/profile',{method:'POST',body:new FormData(form)});
    if(response.ok)location.reload();else alert((await response.json()).error);
  };
  const tabs=document.querySelector('.tabs');
  if(tabs){
    const update=()=>{
      tabs.previousElementSibling.hidden=tabs.scrollLeft<2;
      tabs.nextElementSibling.hidden=tabs.scrollWidth-tabs.scrollLeft-tabs.clientWidth<3;
    };
    for(const button of all('[data-scroll]'))button.onclick=()=>tabs.scrollBy({left:Number(button.dataset.scroll)*tabs.clientWidth*.8,behavior:'smooth'});
    tabs.addEventListener('scroll',update);
    tabs.querySelector('[aria-selected=true]')?.scrollIntoView({block:'nearest',inline:'nearest'});
    update();
    const search=document.querySelector('.search-settings input');
    search.onsearch=()=>{if(!search.value)location.assign('/profile/setting')};
  }
})();
