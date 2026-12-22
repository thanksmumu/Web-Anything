document.querySelectorAll('[data-select-example]').forEach(button => {
  button.addEventListener('click', () => {
    const selection = getSelection();
    const range = document.createRange();
    range.selectNodeContents(button.querySelector('code'));
    selection.removeAllRanges();
    selection.addRange(range);
  });
});
document.querySelectorAll('[data-copy-example]').forEach(button => {
  button.addEventListener('click',async () => {
    const code = button.parentElement.querySelector('code');
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.querySelector('span').textContent='Copied';
      setTimeout(()=>button.querySelector('span').textContent='Copy Pine Script®',2000);
    } catch {
      code.closest('button').click();
    }
  });
});
