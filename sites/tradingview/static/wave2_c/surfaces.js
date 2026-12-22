(() => {
  const root = document.querySelector('.wb[data-current]');
  if (!root) return;
  const current = JSON.parse(root.dataset.current);
  const bars = current.bars || [];
  const products = root.querySelector('[data-tool=products]');
  if (products) products.addEventListener('click', () => {
    const row = [...document.querySelectorAll('a.wb-list')].find(link => link.textContent.trim() === 'SPX · SP');
    if (!row) return;
    const popup = row.parentElement.parentElement;
    popup.classList.add('wc-product-popover');
    const header = popup.querySelector('small');
    if (header) {
      const source = document.createElement('span');
      source.textContent = 'Source';
      header.replaceChildren('Symbol',source);
    }
    function format() {
      for (const link of popup.querySelectorAll('a.wb-list')) {
        if (!link.textContent.includes(' · ')) continue;
        const [code,market] = link.textContent.split(' · ');
        const source = document.createElement('span');
        source.textContent = market;
        link.replaceChildren(code,source);
        if (code === current.code) {
          link.setAttribute('aria-current','page');
          const logo = document.createElement('img');
          logo.src = current.logo;
          logo.alt = '';
          link.prepend(logo);
        }
      }
    }
    popup.querySelectorAll('.wb-row button').forEach(button => button.addEventListener('click',format));
    format();
  });
  for (const section of root.querySelectorAll('.wc-index-gauges section')) {
    const graph = section.querySelector('svg');
    const list = section.querySelector('.wc-index-key');
    const dial = section.querySelector('.wc-index-dial>div');
    const original = [list.innerHTML,dial.innerHTML];
    const buttons = [...section.querySelectorAll('[data-index-period]')];
    buttons.forEach((button,index) => button.onclick = () => {
      buttons.forEach(item => item.classList.toggle('selected',item === button));
      graph.style.visibility=index?'hidden':'visible';
      if (!index) {list.innerHTML=original[0];dial.innerHTML=original[1];return;}
      list.textContent = current.code + ' · ' + button.textContent;
      dial.querySelector('b').textContent = '—';
      dial.querySelector('span').textContent = 'No data';
    });
  }
  const canvas = root.querySelector('#wb-season');
  if (!canvas) return;
  const originalBars = bars.slice();
  const controls = [...root.querySelectorAll('[data-year],[data-year-mode]')];
  controls.forEach(button => button.onclick = () => {
    controls.forEach(control => control.setAttribute('aria-pressed',String(control===button)));
    const years = Number(button.dataset.yearMode) || Math.max(1,2026-Number(button.dataset.year));
    const count = Math.max(2,Math.round(originalBars.length*years/10));
    const values = originalBars.slice(-count).map(bar => bar[3]);
    const low = Math.min(...values),high = Math.max(...values);
    const context = canvas.getContext('2d');
    context.save();context.setTransform(1,0,0,1,0,0);context.clearRect(0,0,canvas.width,canvas.height);
    context.strokeStyle = '#2962ff';context.lineWidth=2;context.beginPath();
    values.forEach((value,index)=>context.lineTo(12+index*(canvas.width-42)/(values.length-1),canvas.height-40-(value-low)*(canvas.height-70)/(high-low||1)));
    context.stroke();context.fillStyle='#777';context.font='14px sans-serif';
    context.fillText(String(2026-years),12,canvas.height-12);context.fillText('2026',canvas.width-50,canvas.height-12);context.restore();
  });
})();
