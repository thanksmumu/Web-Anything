document.addEventListener('click', event => {
  if (!event.target.closest('.wc [aria-label="Upvote"], .wc [data-action^="directory/"], .wc [data-action^="card/"]')) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  location.assign('/account/login');
}, true);
