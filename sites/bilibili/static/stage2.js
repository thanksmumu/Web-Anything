/* All mutation controls wait for server success and show persisted state on reload. */
async function stage2Post(url, data) {
  const response = await fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  const result = await response.json().catch(()=>({error:'请求失败，请登录后重试'}));
  if (!response.ok || !result.ok) throw new Error(result.error || '操作失败');
  return result;
}
document.querySelectorAll('form[data-s2-post]').forEach(form=>form.addEventListener('submit',async event=>{
  event.preventDefault(); const status=form.querySelector('[role=status]');
  try { await stage2Post(form.dataset.s2Post,Object.fromEntries(new FormData(form))); location.reload(); }
  catch(error){if(status)status.textContent=error.message;else alert(error.message);}
}));
document.querySelectorAll('[data-s2-action]').forEach(button=>button.addEventListener('click',async()=>{
  button.disabled=true;
  try { await stage2Post(button.dataset.s2Action,JSON.parse(button.dataset.payload||'{}'));location.reload(); }
  catch(error){alert(error.message);button.disabled=false;}
}));
document.querySelectorAll('[data-lightbox]').forEach(button=>button.addEventListener('click',()=>{
  const dialog=document.getElementById('art-lightbox'); const image=dialog.querySelector('img');
  image.src=button.dataset.lightbox; image.alt=button.dataset.title; dialog.querySelector('h2').textContent=button.dataset.title;dialog.showModal();
}));
const opusLike=document.getElementById('opus-like-btn');
if(opusLike)opusLike.addEventListener('click',async()=>{
  try{const result=await stage2Post(opusLike.dataset.url,{});document.getElementById('opus-like-cnt').textContent=result.likes;opusLike.setAttribute('aria-pressed',String(result.liked));}
  catch(error){alert(error.message);}
});
