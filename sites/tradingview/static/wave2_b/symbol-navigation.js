(() => {
  const strip = document.querySelector('.symbol-dock');
  const identity = document.querySelector('.wb-identity');
  if (!strip || !identity) return;
  const sync = () => { strip.hidden = identity.getBoundingClientRect().bottom > 64; };
  window.addEventListener('scroll', sync, {passive:true});
  window.addEventListener('resize', sync);
  sync();
})();
