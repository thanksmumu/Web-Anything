for (const row of document.querySelectorAll('[data-section="writeups"] .dir-row')) {
  const card = document.getElementById(`writeup-${row.dataset.entry}`);
  if (card) row.querySelector('a').replaceChildren(card.content.cloneNode(true));
}
