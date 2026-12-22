(() => {
  const one = selector => document.querySelector(selector);
  const byId = name => document.getElementById(name);
  const open = name => {
    const previous = one('dialog[open]');
    if (previous) previous.close();
    byId(name).showModal();
  };
  const details = new URL(location.href);
  const product = byId('product-'+details.searchParams.get('product'));
  if (product?.matches('dialog.wc-product-info')) {
    product.showModal();
    product.addEventListener('close',()=>{
      details.searchParams.delete('product');
      history.replaceState(null,'',details);
    },{once:true});
  }
  async function post(data, endpoint='action') {
    const response = await fetch('/api/workplace/'+endpoint, {method:'POST',body:data});
    const result = await response.json().catch(()=>({}));
    if (!response.ok) throw new Error(result.error || '操作失败，请重试');
    return result;
  }
  const act = (action,id) => post(new URLSearchParams({action,id}));
  function showError(host,message) {
    let element=host.querySelector('.wc-error');
    if (!element) {
      element=document.createElement('p');element.className='wc-error';element.role='alert';host.append(element);
    }
    element.textContent=message;
  }
  document.querySelectorAll('form[data-workplace]').forEach(form=>{
    form.onsubmit=async event=>{
      event.preventDefault();
      try {
        const result=await post(new FormData(form),form.dataset.endpoint);
        if (form.dataset.next==='item') location.assign('?item='+result.id);
        else if (form.classList.contains('wc-editor')) location.assign(location.pathname);
        else location.reload();
      } catch (error) {showError(form,error.message);}
    };
  });
  for (const input of document.querySelectorAll('[data-filter]')) {
    input.oninput=()=>document.querySelectorAll(input.dataset.filter).forEach(row=>{
      row.hidden=!row.textContent.toLowerCase().includes(input.value.trim().toLowerCase());
    });
  }
  const composer=one('.wc-composer textarea');
  if(composer){
    composer.oninput=()=>{
      one('.wc-composer .primary').hidden=!composer.value.trim();
      one('[data-dialog="voice"]').hidden=!!composer.value.trim();
    };
    composer.onkeydown=event=>{
      if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing&&composer.value.trim()){
        event.preventDefault();composer.form.requestSubmit();
      }
    };
    if(new URLSearchParams(location.search).has('automation'))open('automation');
  }
  const table=one('.wc-table');
  if(table){
    table.onchange=event=>{
      const boxes=[...table.querySelectorAll('input:not([data-all])')];
      if(event.target.hasAttribute('data-all')) boxes.forEach(box=>box.checked=event.target.checked);
      one('[data-all]').checked=boxes.length>0&&boxes.every(box=>box.checked);
      one('[data-bulk]').hidden=!boxes.some(box=>box.checked);
    };
  }
  document.addEventListener('click',async event=>{
    if(event.target.closest('[data-detail] a'))return;
    const target=event.target.closest('button,[data-detail]');
    if(!target)return;
    const data=target.dataset;
    try {
      if('wclose' in data)target.closest('dialog').close();
      else if(data.dialog||data.detail)open(data.dialog||data.detail);
      else if(data.toggle){const panel=byId(data.toggle);panel.hidden=!panel.hidden;target.setAttribute('aria-expanded',!panel.hidden);}
      else if('collapse' in data)one('.wc-app').classList.toggle('collapsed');
      else if(data.act){await act(data.act,data.id);if(data.return)location.assign(data.return);else location.reload();}
      else if(data.dismiss){await act('dismiss',data.dismiss);target.closest('.wc-cookies,.wc-learn,.wc-promo,.wc-quota').remove();}
      else if(data.bulk){for(const box of table.querySelectorAll('input:checked:not([data-all])'))await act(data.bulk,box.value);location.reload();}
      else if(data.copy){const field=byId(data.copy);field.select();await navigator.clipboard.writeText(field.value);target.textContent='已复制';}
      else if(data.prompt){
        composer.value=data.prompt;composer.oninput();composer.focus();byId('moreScenes').hidden=true;
        const topics={'创建工作表':['个性化工作跟踪表','分析电子表格，提取洞察和趋势','我的时间耗费在哪些事情上？','清理电子表格'],'创建幻灯片':['本周团队状态报告','构建一份产品推介幻灯片组','根据上次会议创建演示文稿']};
        if(topics[data.prompt]){
          const panel=byId('suggestions');panel.replaceChildren();
          for(const title of topics[data.prompt]){const button=document.createElement('button');button.dataset.prompt=title;button.textContent=title;panel.append(button);}
        }
      } else if('rotate' in data){
        const list=byId('suggestions'),extra=byId('suggestExtras');
        for(let index=0;index<3;index++){extra.append(list.firstElementChild);list.append(extra.firstElementChild);}
      } else if(data.move){
        const cards=one('.wc-cards'),step=cards.firstElementChild.offsetWidth+8;
        const next=cards.scrollLeft+step*Number(data.move);
        cards.scrollLeft=next<0?cards.scrollWidth:next>cards.scrollWidth-cards.clientWidth+2?0:next;
      } else if(data.category){
        document.querySelectorAll('[data-category]').forEach(button=>button.classList.toggle('active',target===button));
        byId('templateEmpty').textContent=data.category==='已加星标'?'没有已加星标的模板':data.category==='我的模板'?'暂无个人模板':'没有可用的模板';
      } else if('promo' in data){
        const banner=one('.wc-promo');const first=banner.querySelector('h2').textContent==='Whiteboard';
        banner.querySelector('img').src='/static/wave2_c/'+(first?'promo':'whiteboard')+'.png';
        banner.querySelector('h2').textContent=first?'快速设置':'Whiteboard';
        banner.querySelector('h3').textContent=first?'快速完成专属配置':'为侧重可视化协作的团队提供不限量白板与高级模板。';
        banner.querySelector('p').textContent=first?'您只需回答几个简短问题，我们就能为您定制专属使用体验，全程仅需 15 秒。':'$5.83/月/用户，按年付费 · 最高可省 16%';
        banner.querySelector('a').textContent=first?'个性化':'升级';banner.querySelector('a').href=first?'/profile/setting?tab=白板':'/billing';
      }
    }catch(error){showError(target.closest('dialog,section,main')||document.body,error.message);}
  });
})();
