(() => {
  const one = (selector, parent=document) => parent.querySelector(selector);
  const all = (selector, parent=document) => [...parent.querySelectorAll(selector)];
  const root = one('#wa');
  if (!root) {
    const hero=one('.wa-hero[data-place]');
    if(hero) one('input',hero).value=hero.dataset.place;
    return;
  }
  const {shop, address, title, modal, detail, path} = root.dataset;
  const money = cents => `$${(cents / 100).toFixed(2)}`;
  const show = name => one(`#wa-${name}`).showModal();
  one('#wa-address input').placeholder='Search for an address';
  all('[data-expand-review]').forEach(button=>button.addEventListener('click',()=>{
    const expanded=button.getAttribute('aria-expanded')==='true';
    button.setAttribute('aria-expanded',String(!expanded));
    button.textContent=expanded?'Show more':'Show less';
  }));
  one('#wa-copy')?.addEventListener('click', async event => {
    const button = event.currentTarget;
    const label = one('span',button);
    const addressText = label.textContent;
    try {
      await navigator.clipboard.writeText(addressText);
      label.textContent='Copied';
      button.disabled=true;
      setTimeout(()=>{label.textContent=addressText;button.disabled=false},1400);
    } catch {
      const range=document.createRange();
      range.selectNodeContents(label);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
    }
  });
  one('.wa-hint button')?.addEventListener('click',async()=>{await post({action:'notice'});one('.wa-hint').remove()});
  const post = async (data,url=`/api/store/${shop}/update`) => {
    const response = await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    if (!response.ok) throw new Error('Could not update your order');
    return response.json();
  };
  all('[data-rail]').forEach(rail=>{
    const track = one('.wa-track',rail);
    const arrows = all('[data-step]',rail);
    function refresh(){
      arrows.forEach(button=>button.disabled = button.dataset.step<0 ? track.scrollLeft<2 : track.scrollLeft+track.clientWidth>=track.scrollWidth-2);
    }
    arrows.forEach(button=>button.onclick=()=>track.scrollBy({left:button.dataset.step*track.clientWidth,behavior:'smooth'}));
    track.onscroll=refresh;
    window.addEventListener('resize',refresh);
    refresh();
  });
  const save = one('#wa-save');
  save.onclick=async()=>{
    const saved = save.getAttribute('aria-pressed')!=='true';
    const response = await fetch(`/api/store/${shop}/update`,{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action:'favorite',saved,return_path:location.pathname+location.search})
    });
    if (response.status === 401) {
      const payload = await response.json().catch(()=>({}));
      location.assign(payload.signin || `/signin?next=${encodeURIComponent(location.pathname+location.search)}`);
      return;
    }
    if (!response.ok) return;
    save.setAttribute('aria-pressed',String(saved));
    save.setAttribute('aria-label',saved?'Remove from favorites':'Add to favorites');
  };
  one('#wa-dismiss')?.addEventListener('click',async()=>{
    await post({action:'notice'});
    one('.wa-notice')?.remove();
  });
  all('[data-time]').forEach(button=>button.onclick=async()=>{
    await post({action:'scheduled',value:button.textContent});
    one('#wa-time').textContent=button.textContent;
    one('#wa-review p').textContent=button.textContent;
    one('#wa-schedule').close();
  });
  one('#wa-list form').onsubmit=async event=>{
    event.preventDefault();
    await post({action:'list',value:one('#wa-list textarea').value});
    event.target.submit();
  };
  const sort=one('#wa-sort');
  if(sort){
    const grid=one('.wa-grid'), cards=all('article',grid);
    const orders=['Sort by','Price: low to high','Price: high to low','Name: A to Z'];
    let index=0;
    sort.onclick=()=>{
      index=(index+1)%orders.length;
      sort.textContent=orders[index];
      const ordered=[...cards];
      if(index) ordered.sort((first,second)=>index===3?first.dataset.name.localeCompare(second.dataset.name):(first.dataset.cents-second.dataset.cents)*(index===1?1:-1));
      grid.append(...ordered);
    };
  }
  all('[data-offer]').forEach(button=>button.onclick=()=>{
    const kind=button.dataset.offer;
    if(['snap','fees'].includes(kind))return show(kind);
    const dialog=one('#wa-offer');
    one('h2',dialog).textContent=one('strong',button).textContent;
    const choices={
      one:['Try free for 4 weeks','Uber One',root.dataset.one],
      member:[one('span',button).textContent,'Sign in','/continue?to=/signin'],
      return:['Go to any Target customer service desk and show the return barcode.','Orders','/orders'],
      alcohol:['Shop Alcohol','Shop Alcohol',path+'?category=Alcohol'],
      sale:[one('span',button).textContent,'Shop deals',path+'?category=Deals']
    };
    const [copy,label,href]=choices[kind];
    one('p',dialog).textContent=copy;
    one('a',dialog).textContent=label;
    one('a',dialog).href=href;
    dialog.showModal();
  });
  const lines=one('#wa-lines');
  let basket=JSON.parse(lines.dataset.basket), tip=0;
  function renderCart(next){
    basket=next;
    one('#wa-count').hidden=!basket.count;
    one('#wa-count').textContent=`Cart • ${basket.count}`;
    one('#wa-checkout').hidden=!basket.count;
    one('#wa-checkout').textContent=`Go to checkout • ${money(basket.total)}`;
    lines.replaceChildren();
    if(!basket.count)lines.textContent='Your cart is empty';
    for(const item of basket.lines){
      const row=document.createElement('div');row.className='wa-line';
      if(item.image){const image=new Image();image.alt='';image.src='/static/wave2_a/'+item.image;row.append(image)}
      const link=document.createElement('a');link.href=item.path;link.textContent=item.item;
      const details=document.createElement('small');details.textContent=money(item.cents*item.quantity)+' '+item.instructions;link.append(details);row.append(link);
      for(const delta of [-1,1]){
        const button=document.createElement('button');button.textContent=delta<0?'−':'+';
        button.setAttribute('aria-label',(delta<0?'Decrease ':'Increase ')+item.item);
        button.disabled=delta===1 && item.quantity>=99;
        button.onclick=async()=>renderCart(await post({action:'set',product:item.product,instructions:item.instructions,quantity:item.quantity+delta}));
        row.append(button);
        if(delta<0)row.append(String(item.quantity));
      }
      lines.append(row);
    }
  }
  renderCart(basket);
  async function add(product,quantity,instructions){
    if(!address)return show('address');
    renderCart(await post({action:'add',product,quantity,instructions}));
    one('.wa-notice')?.remove();
    one('#wa-preview').close();
    show('cart');
  }
  all('[data-add]').forEach(button=>button.onclick=()=>add(button.dataset.add,1));
  function bindItem(panel){
    const item=one('[data-item]',panel);
    if(!item)return;
    all('.wa-gallery button',panel).forEach(button=>button.onclick=()=>{
      one('#wa-large',panel).src=one('img',button).src;
      all('.wa-gallery button',panel).forEach(other=>other.setAttribute('aria-pressed',String(other===button)));
    });
    all('[data-size]',panel).forEach(button=>button.onclick=()=>{
      if(button.getAttribute('aria-pressed')!=='true')location.assign(button.dataset.size);
    });
    const read=one('#wa-read',panel);
    if(read)read.onclick=()=>read.textContent=one('.wa-description',panel).classList.toggle('open')?'Show less':'Show more';
    let quantity=1, instructions='';
    const submit=one('#wa-add-item',panel);
    all('[data-qty]',panel).forEach(button=>button.onclick=()=>{
      quantity=Math.max(1,Math.min(99,quantity+Number(button.dataset.qty)));
      one('output',panel).textContent=quantity;
      submit.textContent=`Add to cart • ${money(quantity*item.dataset.cents)}`;
    });
    all('[data-open]',item).forEach(button=>button.onclick=()=>{
      if(button.dataset.open==='wa-note'){
        const form=one('#wa-note form');
        form.onsubmit=()=>{
          instructions=[one('textarea',form).value,one(':checked',form).value].filter(Boolean).join(' • ');
          one('#wa-note-text',panel).textContent=instructions;
        };
      }
      one('#'+button.dataset.open).showModal();
    });
    if(submit)submit.onclick=()=>{
      const portion=one('[name=portion]',item);
      if(portion&&!portion.reportValidity())return;
      add(item.dataset.item,quantity,[one('[name=portion]:checked',item)?.value,one('[name=utensils]:checked',item)?.value,one('.menu-note',item)?.value,instructions].filter(Boolean).join(' • '));
    };
  }
  bindItem(root);
  all('[data-preview]').forEach(button=>button.onclick=async()=>{
    const dialog=one('#wa-preview');
    const html=await (await fetch(button.dataset.preview)).text();
    const fragment=new DOMParser().parseFromString(html,'text/html');
    const item=one('.wa-item',fragment);
    if(!item)return location.assign(button.dataset.preview);
    one('div',dialog).replaceChildren(item);
    bindItem(dialog);dialog.showModal();
  });
  const fees=()=>basket.total>6000?405:655;
  const gratuity=()=>Math.round(basket.total*tip/100);
  function totals(){
    one('#wa-totals').textContent=`Subtotal ${money(basket.total)} • Service fee ${money(fees())} • Tip ${money(gratuity())}`;
    one('#wa-order').textContent=`Place order • ${money(basket.total+fees()+gratuity())}`;
  }
  one('#wa-checkout').onclick=()=>location.assign('/checkout?shop='+encodeURIComponent(shop));
  if(modal==='cart')show('cart');
  all('[data-tip]').forEach(button=>button.onclick=()=>{
    tip=Number(button.dataset.tip);
    all('[data-tip]').forEach(other=>other.classList.toggle('dark',button===other));totals();
  });
  one('#wa-order').onclick=async event=>{
    event.target.disabled=true;
    const items=basket.lines.map(line=>({...line,instructions:[line.instructions,one('#wa-review textarea').value].filter(Boolean).join(' • ')}));
    const result=await post({store:title,items,fees:fees(),tip:gratuity()},'/api/orders');
    await post({action:'clear'});location.assign(result.url);
  };
  const panels = {serviceFeePolicy:'#wa-fees', paymentsAddProfile:'#wa-snap', storeInfo:'#wa-info'};
  if(Object.hasOwn(panels,modal)){
    const dialog=one(panels[modal]);
    dialog.showModal();dialog.onclose=()=>history.replaceState(null,'',location.pathname);
  }
})();
