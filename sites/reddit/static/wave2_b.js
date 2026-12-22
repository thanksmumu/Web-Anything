(() => {
  const find = selector => document.querySelector(selector);
  const page = find('.u-page');
  if (!page) return;
  const name = page.dataset.username;
  const scope = find('#u-scope');
  const form = find('.rd-search');
  if (scope && form) {
    const input = form.querySelector('input[type=search]');
    input.before(scope.content.cloneNode(true));
    input.placeholder = `在 u/${name} 中搜索`;
    input.value = page.dataset.query;
    form.addEventListener('submit', () => {
      if (form.querySelector('.rd-scope')) form.action = `/user/${name}/`;
    });
  }
  async function send(data) {
    const response = await fetch('/api/user/action', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
    if (!response.ok) throw Error('操作失败');
    return response.json();
  }
  function toast(text) {
    const node = find('#shell-toast');
    node.textContent = text;
    node.hidden = false;
    setTimeout(() => node.hidden = true, 2000);
  }
  const composer = find('#u-compose');
  find('#u-report form')?.addEventListener('submit',async event=>{
    event.preventDefault();
    await send({action:'report',id:name,reason:new FormData(event.target).get('reason')});
    find('#u-report').close();toast('举报已提交');
  });
  const field = composer.querySelector('textarea');
  let reply;
  composer.querySelector('form').addEventListener('submit', async event => {
    event.preventDefault();
    if (!field.value.trim()) return;
    const result = await send({...reply, body:field.value});
    if (find('#comments')) {
      history.replaceState(null,'',`#comment-${result.id}`);
      location.reload();
    } else {
      composer.close();
      toast('已发布评论');
    }
  });
  page.addEventListener('click', async event => {
    const target = event.target;
    const comment = target.closest('.u-comment');
    const button = target.closest('button,a,[data-zoom]');
    if (target.closest('.u-detail') && (!button || target.closest('[data-zoom]'))) event.stopPropagation();
    if (!button) {
      if (comment) comment.querySelector('.u-actions>a')?.click();
      return;
    }
    const data = button.dataset;
    try {
      if ('searchComments' in data) {
        button.hidden=true;
        button.nextElementSibling.hidden=false;
        button.nextElementSibling.focus();
      } else if (data.media) {
        const player=button.closest('.u-video');
        const action=data.media;
        if(action==='full') {
          if(document.fullscreenElement) await document.exitFullscreen(); else await player.requestFullscreen();
        } else if(action==='settings') {
          const menu=player.querySelector('.u-settings');menu.hidden=!menu.hidden;
        } else if(action==='speed') {
          const speeds=['1×','1.25×','1.5×','2×','0.5×'];button.textContent=speeds[(speeds.indexOf(button.textContent)+1)%speeds.length];
        } else if(action==='volume'||action==='cc') {
          const active=button.getAttribute('aria-pressed')!=='true';
          button.setAttribute('aria-pressed',String(active));
          button.querySelector('use').setAttribute('href','#reddit-'+(action==='cc'?(active?'closed-caption-fill':'closed-caption'):(active?'volume-on-fill':'volume-off-fill')));
          if(action==='volume') button.setAttribute('aria-label',active?'静音':'取消静音');
        } else {
          player.querySelector('[role=status]').animate([{opacity:0},{opacity:1}],{duration:400});
          toast('无法播放此视频。');
        }
      } else if (data.user) {
        const result = await send({id:name,action:data.user});
        if (data.user==='blocked') return location.reload();
        const label = data.user==='member'?'加入':'关注';
        button.textContent = result.value ? (data.user==='member'?'已加入':'正在关注') : label;
        button.setAttribute('aria-pressed',String(!!result.value));
      } else if (data.comment) {
        const result = await send({id:comment.dataset.cid,shared:comment.dataset.shared==='1',action:data.comment});
        if (data.comment==='saved') {
          button.textContent = result.value?'取消保存':'保存';
          toast(result.value?'已保存':'已取消保存');
        } else {
          const vote = button.closest('.rd-vote');
          vote.dataset.vote = result.vote;
          vote.querySelector('span').textContent = result.score;
          vote.querySelectorAll('button').forEach((node,index) => node.setAttribute('aria-pressed',String(result.vote===(index?-1:1))));
        }
      } else if ('reply' in data) {
        reply = {action:'reply',id:button.closest('[data-pid]').dataset.pid,parent:comment?.dataset.cid||'',shared:comment?.dataset.shared==='1'};
        field.value = '';
        composer.showModal();
        field.focus();
      } else if (button.matches('.u-collapse')) {
        const collapsed = comment.classList.toggle('u-folded');
        button.setAttribute('aria-expanded',String(!collapsed));
        button.querySelector('use').setAttribute('href',collapsed?'#reddit-add-circle':'#reddit-subtract-circle');
      } else if (data.url) {
        await navigator.clipboard.writeText(new URL(data.url,location.origin).href);
        toast('链接已复制');
      } else if ('out' in data) {
        event.preventDefault();
        find('#u-away h2').textContent = button.textContent;
        const address=find('#u-away p')||find('#u-away').appendChild(document.createElement('p'));
        address.textContent=data.out;
        find('#u-away').showModal();
      } else if ('zoom' in data) {
        const photo = find('#u-zoom img') || find('#u-zoom').appendChild(new Image());
        photo.src = button.src;
        photo.alt = button.alt;
        find('#u-zoom').showModal();
      } else if (data.slide || 'page' in data) {
        const gallery = button.closest('.u-gallery');
        const slides = [...gallery.querySelectorAll('img')];
        const index = slides.findIndex(img => !img.hidden);
        const next = 'page' in data ? Number(data.page) : (index+Number(data.slide)+slides.length)%slides.length;
        slides.forEach((image,number) => image.hidden = number !== next);
        gallery.querySelectorAll('.u-dots button').forEach((dot,number) => {
          dot.classList.toggle('current',number===next);
          dot.setAttribute('aria-pressed',String(number===next));
        });
      } else if (button.matches('.u-back') && document.referrer.startsWith(location.origin+'/') && history.length>1) {
        event.preventDefault();history.back();
      }
    } catch {toast('操作失败，请重试');}
  });
})();
