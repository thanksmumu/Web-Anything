(() => {
  for (const trigger of document.querySelectorAll('[data-open-promo]')) {
    trigger.addEventListener('click', () => {
      const dialog = document.getElementById(trigger.dataset.openPromo);
      const photo = trigger.querySelector('img');
      if (photo) {
        dialog.querySelector('strong').textContent = photo.alt;
        dialog.querySelector('img').src = photo.src;
        dialog.querySelector('img').alt = photo.alt;
      }
      dialog.showModal();
    });
  }
  for (const dialog of document.querySelectorAll('.wc-promo dialog')) {
    dialog.addEventListener('click', event => {
      const bounds = dialog.getBoundingClientRect();
      if (event.target === dialog && (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom)) dialog.close();
    });
  }
  document.querySelector('[data-copy-hashtag]')?.addEventListener('click', async event => {
    const status = event.currentTarget.parentElement.querySelector('output');
    try {
      await navigator.clipboard.writeText('#TradingView');
      status.textContent = 'Copied';
    } catch {
      status.textContent = '#TradingView';
      const selection = getSelection();
      selection.selectAllChildren(status);
    }
  });
})();
