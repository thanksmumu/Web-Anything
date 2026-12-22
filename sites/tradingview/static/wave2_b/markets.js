(() => {
  const select = selector => document.querySelector(selector);
  const search = select('.wb-support input');
  if (search) {
    const topics = [...document.querySelectorAll('.wb-support aside a[href^="#"]')];
    search.oninput = () => topics.forEach(topic => {
      topic.hidden = !topic.textContent.toLowerCase().includes(search.value.toLowerCase().trim());
    });
    search.onkeydown = event => {
      if (event.key === 'Enter') topics.find(topic => !topic.hidden)?.click();
    };
  }
  select('[data-clear-country]')?.addEventListener('click', () => {
    select('[data-country] span').textContent = 'Entire world';
    select('[data-country] svg').style.display = 'none';
  });
  document.querySelectorAll('[data-period]').forEach(button => {
    button.onclick = () => {
      const group = button.closest('article');
      group.querySelectorAll('[data-period]').forEach(tab => tab.classList.toggle('is-on', tab === button));
      group.querySelectorAll('[data-period-list]').forEach((list,index) => list.hidden = index !== Number(button.dataset.period));
    };
  });
  document.querySelectorAll('[data-spark]').forEach(async canvas => {
    const response = await fetch('/api/wave2-b/bars/' + encodeURIComponent(canvas.dataset.spark));
    const bars = await response.json();
    const values = bars.slice(canvas.dataset.spark === 'USDTUSD' ? -30 : -230).map(bar => bar[3]);
    if (!values.length) return;
    const low = Math.min(...values), high = Math.max(...values);
    new ResizeObserver(() => {
      const width = canvas.clientWidth, height = canvas.clientHeight;
      canvas.width = width * devicePixelRatio;
      canvas.height = height * devicePixelRatio;
      const context = canvas.getContext('2d');
      context.scale(devicePixelRatio, devicePixelRatio);
      context.strokeStyle = '#888';
      context.beginPath();
      values.forEach((price,index) => context.lineTo(index * width / (values.length - 1), 6 + (high-price) * (height-12) / (high-low || 1)));
      context.stroke();
    }).observe(canvas);
  });
})();
