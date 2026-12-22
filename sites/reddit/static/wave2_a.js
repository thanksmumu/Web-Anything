(() => {
  const area = document.querySelector('.r-area');
  const name = area.dataset.sub;
  const tree = area.querySelector('.r-tree');
  if (tree?.querySelector('details')) tree.scrollTop = tree.querySelector('details').offsetTop - tree.clientHeight + 80;
  const report = text => {
    const node = document.querySelector('#shell-toast');
    node.textContent = text;
    node.hidden = false;
    setTimeout(() => node.hidden = true, 2400);
  };
  async function send(endpoint, data) {
    const response = await fetch('/api/r/' + endpoint, {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name, ...data})
    });
    if (!response.ok) throw new Error('无法完成操作，请重试');
    return response.json();
  }
  async function copy(path) {
    await navigator.clipboard.writeText(location.origin + path);
    report('链接已复制');
  }
  const publisher = area.querySelector('#r-publish');
  const request = area.querySelector('#request');
  if (request) {
    request.showModal();
    request.addEventListener('cancel', () => location.assign('/'));
    request.querySelector('textarea')?.addEventListener('input', event => {
      request.querySelector('button').disabled = !event.target.value.trim();
    });
  }
  const previewSlot = area.querySelector('#r-preview-slot');
  const controls = publisher?.elements;
  const post = area.querySelector('[data-post]')?.dataset.post;
  const zoom = area.querySelector('.r-zoom');
  const refresh = () => {
    const missing = !controls.title.value.trim();
    const required = publisher.dataset.required === 'true';
    const flair = controls.flair.value;
    publisher.querySelector('[value="draft"]').disabled = missing;
    publisher.querySelector('[value="publish"]').disabled = missing || !controls.link.validity.valid ||
      (required && !controls.body.value.trim()) || ((required || name==='GamesOnReddit') && (!flair || ['剧透','成人内容'].includes(flair)));
  };
  area.querySelectorAll('#r-application textarea').forEach(field => field.addEventListener('input', () => {
    field.nextElementSibling.textContent = `${field.value.length}/2000`;
  }));
  const carousel = area.querySelector('.r-carousel');
  if (carousel && area.querySelector('[data-scroll]')) carousel.addEventListener('scroll', () => {
    area.querySelector('[data-scroll="1"]').hidden = carousel.scrollLeft + carousel.clientWidth >= carousel.scrollWidth - 1;
    area.querySelector('[data-scroll="-1"]').hidden = carousel.scrollLeft < 2;
  });
  area.addEventListener('click', async event => {
    const control = event.target.closest('button,a');
    if (event.target.closest('.r-full') && !control) event.stopPropagation();
    if (event.target.matches('.r-full .picture,.r-ad .r-media:has([data-slide]) .picture')) {
      const image = zoom.querySelector('img') || zoom.appendChild(new Image());
      image.src = event.target.src;
      image.style.maxWidth = `min(90vw,${event.target.naturalWidth*2}px)`;
      zoom.showModal();
    }
    if (event.target === zoom) zoom.close();
    if (!control) return;
    const data = control.dataset;
    const item = control.closest('[data-comment]');
    const id = item?.dataset.comment || '';
    try {
      if ('play' in data || 'pause' in data) {
        const frame = control.parentElement;
        const video = frame.querySelector('video');
        const progress = frame.querySelector('progress');
        const sync = () => {
          frame.querySelector('[data-play]').hidden = !video.paused;
          frame.querySelector('[data-pause]').hidden = progress.hidden = video.paused;
        };
        video.onpause = video.onplay = sync;
        video.ontimeupdate = () => progress.value = video.currentTime / (video.duration || 1);
        progress.onclick = event => video.currentTime = event.offsetX / progress.clientWidth * video.duration;
        if (video.paused) await video.play(); else video.pause();
      } else if ('hideRecruit' in data) {
        control.closest('.r-mod').remove();
      } else if ('copyReference' in data) {
        const field = area.querySelector('.r-reference input');
        field.select();
        await navigator.clipboard.writeText(field.value);
        report('链接已复制');
      } else if ('copyPage' in data) {
        await copy(location.pathname);
      } else if (data.scroll) {
        carousel.scrollBy({left: Number(data.scroll)*360, behavior:'smooth'});
      } else if (data.enlarge) {
        const image = zoom.querySelector('img') || zoom.appendChild(new Image());
        image.src = data.enlarge;
        zoom.showModal();
      } else if ('back' in data && document.referrer.startsWith(location.origin + '/')) {
        event.preventDefault();
        history.back();
      } else if ('slide' in data) {
        const stage = control.closest('.r-media');
        const slides = JSON.parse(stage.dataset.gallery);
        const index = (Number(stage.dataset.index || 0) + Number(data.slide) + slides.length) % slides.length;
        stage.dataset.index = index;
        stage.querySelectorAll('img').forEach(image => image.src = slides[index]);
      } else if (data.communityAction) {
        const action = data.communityAction;
        if (action === 'share') return await copy(`/r/${name}/`);
        const result = await send('community', {action,body:area.querySelector('#request textarea')?.value});
        if (action === 'join') {
          control.textContent = result.joined ? '已加入' : '加入';
          control.setAttribute('aria-pressed', String(result.joined));
          report(`${result.joined ? '已加入' : '已退出'} r/${name}`);
        } else location.reload();
      } else if ('collapse' in data) {
        const collapsed = item.classList.toggle('collapsed');
        item.querySelector('[data-collapse]').setAttribute('aria-label', collapsed ? '展开评论' : '折叠评论');
      } else if ('reply' in data) {
        const editor = item ? item.querySelector(':scope > .r-branch > form') : area.querySelector('#comments > form');
        editor.hidden = false;
        editor.dataset.action = 'edit' in data ? 'edit' : 'reply';
        if (!item) control.hidden = true;
        const field = editor.elements.body;
        field.value = 'edit' in data ? item.querySelector('.r-comment-body').innerText : '';
        field.focus();
      } else if ('cancel' in data) {
        control.form.hidden = true;
        if (!item) area.querySelector('.r-start').hidden = false;
      } else if (data.commentAction) {
        const action = data.commentAction;
        if (action === 'share') return await copy(`/r/${name}/comments/${post}/comment/${id}/`);
        const state = await send('comment', {id, action});
        if (action === 'delete') location.reload();
        else if (action === 'saved') {
          control.textContent = state.saved ? '取消保存' : '保存';
          report(state.saved ? '已保存评论' : '已取消保存');
        } else if (action === 'awarded') {
          control.setAttribute('aria-pressed', String(!!state.awarded));
          report(state.awarded ? '已奖励' : '已撤销奖励');
        } else {
          const votes = control.closest('.r-cvote');
          votes.dataset.vote = state.vote;
          votes.querySelector('span').textContent = state.vote + state.score;
        }
      } else if ('addLink' in data) {
        const panel = area.querySelector('#r-link-panel');
        panel.hidden = !panel.hidden;
        controls.link.required = !panel.hidden;
        area.querySelector('#r-media-picker').hidden = !panel.hidden;
        if (!panel.hidden) {
          area.querySelector('[data-clear-media]').click();
          controls.link.focus();
        } else controls.link.value = '';
        refresh();
      } else if ('clearMedia' in data) {
        controls.image.value = '';
        publisher.querySelector('[type=file]').value = '';
        control.hidden = true;
        previewSlot.replaceChildren();
      } else if ('flair' in data) {
        controls.flair.value = data.flair;
        publisher.querySelector('.r-tag span').textContent = data.flair || (publisher.dataset.required==='true'||name==='GamesOnReddit'?'添加标识和标记*':'添加标记');
        refresh();
      } else if ('format' in data) {
        const field = controls.body;
        if (data.format === 'link') return publisher.querySelector('[data-add-link]').click();
        if (['video','image'].includes(data.format)) return publisher.querySelector('[type=file]').click();
        const selected = field.value.substring(field.selectionStart, field.selectionEnd);
        if (!data.format) {
          field.setRangeText(selected.replace(/[~*^`]/g,''));
          field.focus();
          return refresh();
        }
        const suffix = data.format === '>!' ? '!<' : data.format.endsWith(' ') ? '' : data.format;
        const start = field.selectionStart + data.format.length;
        field.setRangeText(data.format + selected + suffix);
        field.focus();
        field.setSelectionRange(start, start + selected.length);
        refresh();
      } else if ('markdown' in data) {
        const active = publisher.classList.toggle('markdown');
        control.textContent = active ? '切换到富文本编辑器' : '切换到 Markdown';
        publisher.querySelectorAll('[data-format]').forEach(button => button.hidden = active);
      }
    } catch (error) { report(error.message); }
  });
  area.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.matches('.r-editor,#r-application,#r-publish')) return;
    event.preventDefault();
    const fields = new FormData(form);
    event.submitter.disabled = true;
    try {
      if (form === publisher) {
        const result = await send('community', {...Object.fromEntries(fields), action:event.submitter.value});
        if (result.url) location.assign(result.url);
        else report('草稿已保存');
      } else if (form.id === 'r-application') {
        await send('community', {action:'apply',answers:fields.getAll('answer')});
        location.reload();
      } else {
        const result = await send('comment', {post, action:form.dataset.action, id:form.dataset.parent, body:fields.get('body')});
        const url = new URL(location.href);
        url.searchParams.delete('comment_search');
        url.hash = 'comment-' + result.id;
        if (url.pathname + url.search === location.pathname + location.search) {
          history.replaceState(null, '', url);
          location.reload();
        } else location.assign(url);
      }
    } catch (error) { report(error.message); }
    finally { event.submitter.disabled = false; if (publisher) refresh(); }
  });
  if (publisher) {
    publisher.addEventListener('input',refresh);
    refresh();
    publisher.querySelector('[type=file]').addEventListener('change', event => {
      const file = event.target.files[0];
      if (!file) return;
      if (file.size > 11900000) return report('文件太大，请选择较小的文件');
      const reader = new FileReader();
      reader.onload = () => {
        controls.image.value = reader.result;
        previewSlot.replaceChildren();
        if (file.type.startsWith('image/')) {
          const preview = new Image();
          preview.id = 'r-preview-image';
          preview.alt = file.name;
          preview.src = reader.result;
          previewSlot.append(preview);
        }
        const clear = publisher.querySelector('[data-clear-media]');
        clear.hidden = false;
        clear.textContent = `${file.name} · 移除媒体`;
      };
      reader.readAsDataURL(file);
    });
  }
})();
