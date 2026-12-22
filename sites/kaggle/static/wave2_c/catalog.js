(() => {
  const root=document.querySelector('.wb-datasets');
  if(!root)return;
  root.querySelector('[data-guest-create]')?.addEventListener('click',()=>location.assign('/account/login'));
  const list=root.querySelector('.wb-results-list');
  const toggle=root.querySelector('[data-layout]');
  if(toggle && list){
    const buttons=['Grid','List'].map((label,index)=>{
      const control=toggle.cloneNode(true);
      control.removeAttribute('data-layout');control.setAttribute('aria-label',label+' view');
      control.querySelector('*').textContent=index?'view_list':'grid_view';
      control.onclick=()=>{list.classList.toggle('grid',!index);sync()};
      toggle.before(control);return control;
    });
    function sync(){buttons.forEach((control,index)=>control.setAttribute('aria-pressed',String(list.classList.contains('grid')===!index)))}
    toggle.remove();sync();
  }
  for(const card of root.querySelectorAll('.wb-card')){
    const link=card.querySelector('a[href]'),info=card.querySelector('.wb-info');
    if(!info||!link)continue;
    const owner=info.querySelector('u'),score=info.querySelectorAll('small')[1];
    if(!owner||!score)continue;
    const handle=link.pathname.split('/')[2];
    const wrapper=document.createElement('div');wrapper.className=info.className;
    const title=document.createElement('a');title.href=link.href;title.append(info.querySelector('strong'));
    wrapper.append(title,...info.children);info.remove();link.after(wrapper);
    const profile=document.createElement('a');profile.className='owner-link';profile.href='/'+handle;profile.textContent=owner.textContent;owner.replaceWith(profile);
    const rating=document.createElement('button');rating.className='score-info';const [value,...rest]=score.textContent.split(' · ');rating.textContent=value;
    rating.onclick=()=>{const dialog=document.createElement('dialog');const title=document.createElement('h2');title.textContent=value;const close=document.createElement('button');close.textContent='Close';close.className='wb-btn';close.onclick=()=>dialog.close();dialog.append(title,document.createTextNode('Documentation, completeness and credibility'),close);root.append(dialog);dialog.onclose=()=>dialog.remove();dialog.showModal()};
    score.replaceChildren(rating,' · '+rest.join(' · '));
  }
})();
