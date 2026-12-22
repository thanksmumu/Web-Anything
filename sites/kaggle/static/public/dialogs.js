document.addEventListener('click', event => {
  const button = event.target.closest('[data-public-dialog]');
  if (button) document.getElementById(button.dataset.publicDialog).showModal();
  if (event.target.closest('[data-public-cancel]')) event.target.closest('dialog').close();
});
document.querySelectorAll('[data-rank-filter]').forEach(input => {
  const field = input.dataset.rankFilter;
  const form = input.form;
  const values = [...new Set(Array.from(document.querySelectorAll('tr[data-item]'), row => row.dataset[field]).filter(Boolean))];
  const list = form.querySelector('div');
  function render() {
    const query = input.value.trim().toLowerCase();
    const matches = values.filter(value => value.toLowerCase().includes(query));
    list.replaceChildren();
    form.querySelector('p').hidden = matches.length > 0 || !query;
    for (const value of matches) {
      const button = document.createElement('button');
      button.textContent = value;
      button.addEventListener('click', () => {
        document.querySelectorAll('tr[data-item]').forEach(row => row.hidden = row.dataset[field] !== value);
      });
      list.append(button);
    }
  }
  input.addEventListener('input', render);
  render();
});
