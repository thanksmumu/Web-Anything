(() => {
  const table = document.querySelector('[data-page="china-stock-list"] table');
  if (!table) return;
  const body = table.tBodies[0], rows = Array.from(body.rows);
  const rankings = [...document.querySelectorAll('#china-rankings button')];
  const views = [...document.querySelectorAll('#china-columns button')];
  const columns = [null,[0,1,2,3,4,5,10],[0,1,2,3,4,11],[0,1,5,6,7,8,10],[0,1,5,7,9,10],[0,1,5,6,7,8,10,11],[0,1,5,7,8,10],[0,1,5,6,10],[0,1,3,7,9,10]];
  const orders = [[0,1],[2,-1],[2,1],[5,-1],[5,1],[14,-1],[9,-1],[12,-1],[15,-1],[16,-1],[17,-1],[3,-1],[4,-1],[13,-1],[18,-1],[19,-1],[20,-1],[1,-1],[1,1],[21,-1],[21,1],[22,-1],[23,1],[24,-1],[25,1]];
  let sortColumn = 0, direction = 1;
  function value(row, index) {
    if(index>=12)return Number(JSON.parse(row.dataset.metrics)[index-12]);
    const text = row.cells[index].textContent.trim().replace(/−/g,'-').replace(/,/g,'');
    if (index === 0 || index >= 10) return text;
    const unit = text.match(/\d\s*([KMBT])\b/);
    return parseFloat(text) * (unit ? {K:1e3,M:1e6,B:1e9,T:1e12}[unit[1]] : 1);
  }
  function sort(index, order) {
    sortColumn = index;
    direction = order;
    const sorted = [...rows].sort((left,right) => {
      const a = value(left,index), b = value(right,index);
      if (typeof a === 'string') return order*a.localeCompare(b);
      if (Number.isNaN(a) || Number.isNaN(b)) return Number(Number.isNaN(a))-Number(Number.isNaN(b));
      return order*(a-b);
    });
    body.append(...sorted);
    for (const header of table.tHead.rows[0].cells) header.setAttribute('aria-sort', header.cellIndex === index ? (order === 1 ? 'ascending' : 'descending') : 'none');
  }
  function active(controls, selected) {
    controls.forEach(button => {
      button.classList.toggle('is-on',button === selected);
      button.setAttribute('aria-pressed',String(button === selected));
    });
  }
  rankings.forEach((button,index) => button.addEventListener('click', () => {
    active(rankings,button);
    rows.forEach(row => {
      const change = value(row,2);
      row.hidden = (index === 1 && !(change > 0)) || (index === 2 && !(change < 0)) || (index === 18 && !(value(row,1) < 5)) || (index===19 && value(row,21)<70) || (index===20 && value(row,21)>30);
    });
    sort(...orders[index]);
    const count = rows.filter(row => !row.hidden).length;
    const total = table.querySelector('small');
    total.textContent = index === 0 ? total.dataset.universe : count;
    document.getElementById('china-none').hidden = count !== 0;
    document.querySelector('.wc-intro h1').textContent = index ? button.textContent : 'All Chinese stocks';
    document.querySelector('.wc-intro p').hidden = index !== 0;
  }));
  const initialRanking = document.querySelector('.wc-quotehead[data-ranking]')?.dataset.ranking;
  const rankingIndex = {gainers:1, losers:2, active:11}[initialRanking];
  if (rankingIndex !== undefined) rankings[rankingIndex].click();
  views.forEach((button,index) => button.addEventListener('click', () => {
    active(views,button);
    for (const row of table.rows) for (const cell of row.cells) cell.hidden = !!columns[index] && !columns[index].includes(cell.cellIndex);
  }));
  table.querySelectorAll('[data-china-sort]').forEach(button => button.addEventListener('click', () => {
    const index = Number(button.dataset.chinaSort);
    sort(index,index === sortColumn ? -direction : 1);
  }));
})();
