(() => {
  const tabs = [...document.querySelectorAll('[data-crypto-view]')];
  const table = document.querySelector('.wc-table');
  const header = table.tHead.rows[0];
  const presets = document.querySelector('.wc-presets');
  const universe = presets.querySelector('[data-pick=all]');
  const controls = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = 'More';
  summary.className = 'wc-pill';
  controls.append(summary);
  const choices = document.createElement('nav');
  for (const choice of [...presets.querySelectorAll('button')]) {
    if (choice === universe) continue;
    choices.append(choice);
    choice.addEventListener('click', () => controls.open = false);
  }
  controls.append(choices);
  const categories = {'DeFi coins':['AAVE','UNI','MKR','CRV','COMP','SUSHI','SNX','CAKE','LDO','JUP','RAY','PENDLE','DYDX'],Stablecoins:['USDT','USDC','DAI','USDE','FDUSD','TUSD','USDD','USDS','PYUSD','USDP']};
  let category = null;
  const empty = document.querySelector('.wc-empty');
  function filterCategory() {
    if (!category) return;
    for (const row of table.tBodies[0].rows) {
      const code = JSON.parse(row.dataset.row).code.replace(/(USDT|USD)$/,'');
      row.hidden = !category.includes(code) && !category.includes(JSON.parse(row.dataset.row).code);
    }
    empty.hidden = !!table.tBodies[0].querySelector('tr:not([hidden])');
  }
  for (const choice of [universe,...choices.querySelectorAll('button')]) choice.addEventListener('click', () => {
    category = null;
    presets.querySelectorAll('[data-coin-group]').forEach(item => item.classList.remove('is-on'));
  });
  for (const [label,codes] of Object.entries(categories)) {
    const button = document.createElement('button');
    button.className = 'wc-pill';
    button.dataset.coinGroup = label;
    button.textContent = label;
    button.onclick = () => {
      universe.click();
      universe.classList.remove('is-on');
      button.classList.add('is-on');
      category = codes;
      filterCategory();
    };
    presets.append(button);
  }
  presets.append(controls);
  const labels = {
    Overview: ['Mkt cap','Circ supply','Vol / mkt cap','Social dom %','Category','Tech rating'], Performance: [], Technicals: ['Technical Rating', 'Moving Averages Rating', 'Oscillators Rating'],
    Valuation: ['Market cap', 'Fully diluted market cap'], Derivatives: ['Open interest', 'Funding rate'],
    Addresses: ['Active addresses', 'New addresses'], Transactions: ['Transactions', 'Transaction volume'],
    Sentiment: ['Social dominance', 'Social volume'], More: ['Circulating supply', 'Total supply']
  };
  function update(row, mode) {
    row.querySelectorAll('[data-extra-column]').forEach(cell => cell.remove());
    const remaining = mode === 'Performance' ? 4 : 3;
    [...row.cells].forEach(cell => cell.hidden = cell.cellIndex >= remaining && !(mode === 'Overview' && cell.cellIndex === 7));
    for (const label of labels[mode]) {
      const cell = document.createElement(row === header ? 'th' : 'td');
      cell.dataset.extraColumn = label;
      cell.textContent = row === header ? label : '—';
      if (label === 'Category' && row !== header) {
        const code = JSON.parse(row.dataset.row).code;
        cell.textContent = Object.keys(categories).find(name=>categories[name].includes(code)) || '—';
      }
      row.append(cell);
    }
  }
  let mode = 'Overview';
  update(header, mode);
  header.querySelector('[data-sort=change]').textContent = 'Chg % 24h';
  header.querySelector('[data-sort=turnover]').textContent = 'Vol in USD 24h';
  for (const row of table.tBodies[0].rows) update(row,mode);
  for (const tab of tabs) tab.onclick = () => {
    mode = tab.dataset.cryptoView;
    for (const item of tabs) {
      item.classList.toggle('is-on',item === tab);
      item.setAttribute('aria-selected',String(item === tab));
    }
    for (const row of table.rows) update(row, mode);
  };
  new MutationObserver(changes => {
    for (const change of changes) for (const row of change.addedNodes) {
      if (row.tagName === 'TR') update(row, mode);
    }
    filterCategory();
  }).observe(table.tBodies[0], {childList:true});
})();
