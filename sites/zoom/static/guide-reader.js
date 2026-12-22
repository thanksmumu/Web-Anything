(() => {
  const reader = document.querySelector('.guide-reader');
  const copy = async (button, text) => {
    const previous = button.textContent;
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = 'Copied';
    } catch {
      const preview = document.createElement('textarea');
      preview.value = text;
      button.after(preview);
      preview.select();
      preview.onblur = () => preview.remove();
      button.textContent = 'Select and copy';
    }
    setTimeout(() => button.textContent = previous, 1600);
  };
  reader.querySelectorAll('[data-copy-example]').forEach(button => {
    button.onclick = () => copy(button,button.previousElementSibling.textContent);
  });
  reader.querySelectorAll('[data-copy-command]').forEach(button => {
    button.onclick = () => copy(button.querySelector('span'), button.querySelector('code').textContent);
  });
  const operations = JSON.parse(document.querySelector('#operation-index').textContent);
  if (!operations.length) {
    const button = reader.querySelector('[data-copy-guide]');
    button.onclick = async () => copy(button,await (await fetch('?format=markdown')).text());
    const targets = new Map([['Zoom RTMS (Real-time media streams)',121], ['client view',133], ['component view',134], ['Android',124], ['iOS',125], ['SDK minimum version policy',140], ['Meeting APIs',1], ['Zoom Meetings',141], ['Zoom Webinars',142]]);
    for (const paragraph of reader.querySelectorAll('article p')) {
      for (const [term,id] of targets) {
        for (const node of Array.from(paragraph.childNodes)) {
          if (node.nodeType !== Node.TEXT_NODE) continue;
          const start = node.data.indexOf(term);
          if (start < 0) continue;
          const match = node.splitText(start);
          match.splitText(term.length);
          const link = document.createElement('a');
          link.href = '/developers/reference/' + id;
          link.textContent = term;
          match.replaceWith(link);
        }
      }
    }
    return;
  }
  const filter = reader.querySelector('input[type=search]');
  const pane = reader.querySelector('.example-pane');
  const language = pane.querySelector('select');
  function showExample() {
    const operation = operations.find(item => location.hash === '#section-'+item.section) || operations[0];
    const url = pane.querySelector('p').textContent.replace(/\/$/,'') + '/' + operation.path.replace(/^\//,'');
    const method = operation.method;
    pane.querySelector('pre').textContent = {
      Shell: `curl --request ${method} \\\n  --url '${url}'`,
      Python: `import requests\n\nresponse = requests.request('${method}', '${url}')`,
      JavaScript: `fetch('${url}', { method: '${method}' })`
    }[language.value];
    reader.querySelectorAll('[data-operation]').forEach(link => link.classList.toggle('selected-guide',link.dataset.operation === String(operation.section)));
  }
  filter.oninput = () => {
    const query = filter.value.trim().toLowerCase();
    let matches = 0;
    for (const operation of operations) {
      const link = reader.querySelector(`[data-operation="${operation.section}"]`);
      link.hidden = ![operation.title,operation.method,operation.category,operation.path].join(' ').toLowerCase().includes(query);
      if (!link.hidden) matches++;
    }
    for (const group of reader.querySelectorAll('nav details')) {
      group.hidden = !group.querySelector('a:not([hidden])');
      if (query) group.open = true;
    }
    reader.querySelector('#no-operations').hidden = !!matches;
  };
  language.onchange = showExample;
  window.addEventListener('hashchange',showExample);
  showExample();
})();
