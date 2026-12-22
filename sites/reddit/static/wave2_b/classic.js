document.addEventListener('click', async event => {
  const button=event.target.closest('[data-share],[data-social],[data-account],[data-feed]');
  if (!button) return;
  const row=button.closest('[data-id]');
  if (button.hasAttribute('data-share') || button.dataset.social) {
    const panel=row.querySelector('.pc-share');
    const field=panel.querySelector('input');
    const link=new URL(field.defaultValue,location.origin).href;
    if (!button.dataset.social) panel.hidden=!panel.hidden;
    const embed=button.dataset.social==='embed' && field.value===link;
    field.value=embed?`<a href="${link}">${row.querySelector('.pc-title a:last-of-type').innerHTML}</a>`:link;
    panel.querySelector('label span').textContent=embed?'Embed:':'Link:';
    if (button.dataset.social && button.dataset.social!=='embed') {
      const dialog=document.getElementById('pc-handoff');
      dialog.querySelector('strong').textContent=button.title;
      dialog.querySelector('p').textContent=link;
      dialog.showModal();
      return;
    }
    field.select();
    return;
  }
  const action=button.dataset.account||button.dataset.feed;
  const reason=action==='report'?prompt('Report reason'):null;
  if (action==='report'&&!reason) return;
  const response=await fetch(button.dataset.account?'/api/old/account':'/api/feed',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,id:row?.dataset.id,reason})
  });
  if (response.ok) location.reload();
});
