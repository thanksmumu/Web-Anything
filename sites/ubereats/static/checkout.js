const total = document.querySelector('#total');
document.querySelectorAll('[name=tip]').forEach(input => input.onchange = () => {
  const tip = Math.round(Number(total.dataset.subtotal)*Number(input.value)/100);
  document.querySelector('#tip').textContent = '$'+(tip/100).toFixed(2);
  total.textContent = '$'+((Number(total.dataset.base)+tip)/100).toFixed(2);
});
