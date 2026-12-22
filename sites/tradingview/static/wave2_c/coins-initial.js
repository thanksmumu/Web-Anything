(() => {
  const form = document.querySelector('#filters[data-initial="empty"]');
  if (!form) return;
  const changed = () => { form.dataset.edited = 'true'; };
  form.addEventListener('input', changed, {once:true});
  document.querySelector('.wc-screen').addEventListener('click', event => {
    if (event.target.closest('[data-pick],[data-coin-group],[data-sort],[data-mode],[data-reset]')) changed();
  });
})();
