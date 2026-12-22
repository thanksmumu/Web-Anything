const annual=document.querySelector('#annual');
for(const button of document.querySelectorAll('[data-scroll]')){
  const plans=document.querySelector('.options');
  const direction=Number(button.dataset.scroll);
  const update=()=>{
    button.disabled=direction<0?plans.scrollLeft<1:plans.scrollLeft+plans.clientWidth>=plans.scrollWidth-1;
    button.querySelector('use').setAttribute('href','/static/showcase/products.svg#icon-arrow-'+button.dataset.side+(button.disabled?'':'-active'));
  };
  button.onclick=()=>plans.scrollBy({left:direction*plans.firstElementChild.offsetWidth,behavior:'smooth'});
  plans.addEventListener('scroll',update);
  window.addEventListener('resize',update);
  update();
}
for(const option of document.querySelectorAll('[data-language]')) option.onclick=async()=>{
  const response=await fetch('/api/portal/preference',{method:'POST',body:new URLSearchParams({name:'language',value:option.dataset.language})});
  if(!response.ok)return;
  for(const item of document.querySelectorAll('[data-language]'))item.setAttribute('aria-pressed',String(option===item));
  option.closest('details').open=false;
};
if(annual) annual.onchange=()=>{
  for(const rate of document.querySelectorAll('[data-year]')){
    rate.textContent=annual.checked?rate.dataset.year:rate.dataset.month;
    if(rate.nextElementSibling.textContent)rate.nextElementSibling.textContent=annual.checked?'/用户/月，按年计费':'/用户/月，按月计费';
  }
};
const row=document.querySelector('.carousel');
if(row){
  const dots=[...document.querySelectorAll('[data-slide]')];
  let active=3;
  function select(index){
    active=(index+dots.length)%dots.length;
    dots.forEach((dot,i)=>dot.classList.toggle('current',i===active));
    [...row.children].forEach((item,i)=>item.style.order=(i-active+18)%12);
  }
  dots.forEach((dot,i)=>dot.onclick=()=>select(i));
  document.querySelectorAll('[data-step]').forEach(button=>button.onclick=()=>select(active+Number(button.dataset.step)));
  select(active);
}
document.addEventListener('click',event=>document.querySelectorAll('details[open]').forEach(menu=>{if(!menu.contains(event.target))menu.open=false;}));
