(() => {
  const gallery=document.querySelector('.wc-pack');
  if(gallery){
    const pictures=gallery.querySelectorAll('button');
    pictures.forEach(button=>button.onclick=()=>{
      gallery.querySelector('img').src=button.querySelector('img').src;
      pictures.forEach(other=>other.setAttribute('aria-pressed',String(other===button)));
    });
  }
  const review=document.getElementById('wc-offer');
  if(review){review.onclose=()=>location.replace(review.querySelector('a').href);review.showModal()}
  document.querySelectorAll('[data-shift]').forEach(button=>{
    const track=button.parentElement.nextElementSibling;
    const update=()=>button.disabled=button.dataset.shift==='1'?track.scrollLeft+track.clientWidth>=track.scrollWidth-1:track.scrollLeft<1;
    button.onclick=()=>track.scrollBy({left:track.clientWidth*Number(button.dataset.shift),behavior:'smooth'});
    track.addEventListener('scroll',update);window.addEventListener('resize',update);update();
  });
  for (const heart of document.querySelectorAll('.local-stores button')) {
    heart.onclick=async()=>{
      const signin=heart.closest('.local-stores').dataset.signin;
      if(signin){location.assign(signin);return}
      heart.disabled=true;
      try {
        const path=heart.previousElementSibling.getAttribute('href');
        const response=await fetch('/api/pickup/favorite',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path,saved:heart.ariaPressed!=='true'})});
        if(response.status===401)location.assign((await response.json()).signin);
        else if(response.ok)heart.ariaPressed=String((await response.json()).saved);
      } finally { heart.disabled=false; }
    };
  }
  const panel = document.getElementById('ue-address');
  document.querySelectorAll('[data-place]').forEach(button => {
    button.addEventListener('click', () => {
      panel.showModal();
      const input = panel.querySelector('input');
      input.value = button.dataset.place;
      input.focus();
      input.dispatchEvent(new Event('input'));
    });
  });

  const selection = document.querySelector('.wc-hero .address-form');
  if (selection) {
    selection.addEventListener('submit', async event => {
      const address = selection.querySelector('input').value.trim();
      if (address.length < 2) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      const response = await fetch('/api/preferences', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({address, mode: 'Delivery'})
      });
      if (response.ok) location.assign(location.pathname + '#stores');
    }, true);
  }
})();
