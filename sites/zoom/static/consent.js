(() => {
  const dialog = document.querySelector('#cookie-options');
  const form = dialog.querySelector('form');
  const choices = [...form.querySelectorAll('input')];
  async function save(value) {
    const response = await fetch('/api/portal/preference', {
      method: 'POST', body: new URLSearchParams({name: 'cookies', value})
    });
    if (!response.ok) return;
    choices.forEach((choice, index) => choice.defaultChecked = value[index] === '1');
    dialog.close();
    document.querySelector('.cookies')?.remove();
  }
  dialog.addEventListener('close', () => form.reset());
  document.querySelector('[data-decline]')?.addEventListener('click', () => save('000'));
  form.addEventListener('submit', event => {
    event.preventDefault();
    save(event.submitter.value === 'all' ? '111' : choices.map(choice => Number(choice.checked)).join(''));
  });
})();
