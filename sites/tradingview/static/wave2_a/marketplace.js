document.querySelectorAll('.ua-carousel').forEach(carousel=>{
  const track=carousel.firstElementChild;
  const update=()=>carousel.querySelectorAll('button').forEach(button=>{
    button.hidden=Number(button.dataset.move)<0 ? track.scrollLeft<1 : track.scrollLeft+track.clientWidth>=track.scrollWidth-1;
  });
  new ResizeObserver(update).observe(track);
  track.addEventListener('scroll',update);
  update();
  carousel.querySelectorAll('button').forEach(button=>button.onclick=()=>{
    const gap=parseFloat(getComputedStyle(track).columnGap)||0;
    track.scrollBy({left:Number(button.dataset.move)*(track.firstElementChild.offsetWidth+gap),behavior:'smooth'});
  });
});
