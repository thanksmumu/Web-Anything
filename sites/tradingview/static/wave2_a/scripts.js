document.querySelectorAll('.wb-feed .wb-card').forEach((card,index)=>{
  card.id='script-'+(index+1);
  card.style.scrollMarginTop='80px';
});
if (/^#script-\d+$/.test(location.hash)) document.getElementById(location.hash.slice(1))?.scrollIntoView();
