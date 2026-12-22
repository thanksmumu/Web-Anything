document.querySelector('.djn-meta button').addEventListener('click', async () => {
  const result = document.querySelector('.djn-meta span');
  try {
    await navigator.clipboard.writeText(location.href);
    result.textContent = 'Link copied';
  } catch {
    result.textContent = location.href;
  }
  setTimeout(() => { result.textContent = ''; }, 3500);
});
