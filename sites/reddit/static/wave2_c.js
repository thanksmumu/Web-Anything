(() => {
  const find = selector => document.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  async function send(url, body) {
    const response = await fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if (!response.ok) throw new Error('请检查输入内容，然后重试。');
    return response.json();
  }
  function notify(message) {
    const toast = find('#shell-toast');
    toast.textContent = message;
    toast.hidden = false;
    setTimeout(() => toast.hidden = true, 2400);
  }
  const settings = find('#account-settings');
  const agreement = find('.wc-terms [name=agreement]');
  if (agreement) agreement.onchange = () => find('.wc-terms button').disabled = !agreement.checked;
  const sorting = find('.wc-catalog-head select');
  if (sorting) sorting.onchange = () => sorting.form.requestSubmit();
  const docsSearch = find('.wc-portal header input');
  if (docsSearch) {
    docsSearch.oninput = () => {
      const query = docsSearch.value.toLowerCase().trim();
      for (const link of all('.wc-reading aside>a,.wc-reading aside details')) {
        link.hidden = !link.textContent.toLowerCase().includes(query);
        if (link.tagName==='DETAILS') link.open = !!query && !link.hidden;
      }
    };
    docsSearch.value = new URLSearchParams(location.search).get('q') || '';
    if (docsSearch.value) docsSearch.oninput();
    document.addEventListener('keydown',event=>{
      if ((event.metaKey||event.ctrlKey) && event.key.toLowerCase()==='k') {
        event.preventDefault();docsSearch.focus();
      }
    });
  }
  find('[data-sign-out]')?.addEventListener('click', async () => {
    await send('/api/chat/session/logout', {});
    location.replace('/login/');
  });
  for (const more of all('.ds-explore button.ds-more')) {
    more.onclick = () => {
      const grid = document.getElementById(more.getAttribute('aria-controls'));
      const extra = grid.querySelector('template');
      const fragment = extra.content;
      for (const button of fragment.querySelectorAll('[data-discover]')) {
        const existing = find(`.ds-explore [data-discover="${CSS.escape(button.dataset.discover)}"]`);
        if (existing) {
          button.textContent = existing.textContent;
          button.setAttribute('aria-pressed', existing.getAttribute('aria-pressed'));
        }
      }
      const first = fragment.querySelector('a');
      extra.replaceWith(fragment);
      more.remove();
      first?.focus({preventScroll:true});
    };
  }
  const directory = find('.ds-explore');
  if (directory) {
    directory.addEventListener('click', async event => {
      const button = event.target.closest('[data-discover]');
      if (!button || button.disabled) return;
      event.stopImmediatePropagation();
      if (!settings) return location.assign('/login/');
      button.disabled = true;
      try {
        const {joined} = await send('/api/explore/membership', {name:button.dataset.discover});
        for (const item of all('[data-discover]')) if (item.dataset.discover === button.dataset.discover) {
          item.setAttribute('aria-pressed',String(joined));
          item.textContent = joined ? '已加入' : '加入';
        }
      } catch (error) { notify(error.message); }
      finally { button.disabled = false; }
    },true);
  }
  all('[data-menu="wc-app-list"]').forEach(button => button.onclick = () => {
    all('#wc-app-list a').forEach(link => link.hidden = !!button.dataset.appTag &&
      !link.dataset.tags.split(' ').includes(button.dataset.appTag));
  });
  const mail = find('.wc-mail form');
  all('[data-copy-value]').forEach(button => button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copyValue);
      notify('Copied');
    } catch {
      window.getSelection().selectAllChildren(button.querySelector('span'));
    }
  });
  if (mail) {
    const fields = all('.wc-mail input,.wc-mail textarea');
    const validate = () => {
      for (const field of fields) {
        if (field.maxLength > 0) field.parentElement.nextElementSibling.textContent = `${field.value.length}/${field.maxLength}`;
      }
      find('.wc-mail [type=submit]').disabled = !fields.every(field => field.value.trim() && field.validity.valid);
    };
    mail.addEventListener('input', validate);
    validate();
  }
  const search = find('.wc-mod input');
  if (search) {
    const filter = () => {
      const term = search.value.trim().toLowerCase().replace(/^u\//, '');
      all('[data-member]').forEach(row => row.hidden = !row.dataset.member.toLowerCase().includes(term));
      find('.wc-mod p').hidden = !!find('[data-member]:not([hidden])');
    };
    search.addEventListener('input', filter);
    search.addEventListener('keydown', event => {
      if (event.key === 'Enter') find('[data-member]:not([hidden]) a')?.click();
    });
  }

  const chat = find('.wc-chat');
  if (chat) {
    const url = `/api/chat/${chat.dataset.contact}`;
    const input = find('#wc-message textarea');
    const log = find('.wc-log');
    const quote = find('#wc-quote');
    const submit = find('#wc-message button');
    const picker = find('#wc-new-chat');
    const rooms = all('.wc-chat aside .wc-room');
    if (log) log.scrollTop = log.scrollHeight;
    let replyTo = null;
    find('[data-show-rooms]')?.addEventListener('click', () => chat.classList.toggle('show-rooms'));
    find('.wc-conversation').addEventListener('click', event => {
      if (!event.target.closest('[data-show-rooms]')) chat.classList.remove('show-rooms');
    });
    find('.wc-threads').onclick = event => {
      const threads = find('#wc-threads');
      threads.hidden = !threads.hidden;
      event.currentTarget.setAttribute('aria-expanded', !threads.hidden);
    };
    function filterRooms(unread) {
      rooms.forEach(room => room.hidden = unread && !Number(room.dataset.unread));
      find('#wc-chat-empty').hidden = !unread || rooms.some(room => !room.hidden);
    }
    all('[data-filter]').forEach(button => button.onclick = () => filterRooms(button.dataset.filter === 'unread'));
    find('[data-read]').onclick = async () => {
      if (!rooms.some(room => Number(room.dataset.unread) > 0)) {
        notify('没有未读聊天');
        return;
      }
      await send(url, {action:'read',all:true});
      rooms.forEach(room => {room.dataset.unread = '0'; room.querySelector('b')?.remove();});
      filterRooms(false);
      notify('已将所有聊天标为已读');
    };
    if (picker) {
      const term = picker.querySelector('input');
      const userName = () => term.value.trim().replace(/^u\//i,'');
      const options = all('#wc-new-chat .wc-room');
      term.oninput = () => {
        find('.wc-find-user>div').hidden = !userName();
        options.forEach(room => room.hidden = !room.textContent.toLowerCase().includes(userName().toLowerCase()));
        picker.querySelector('button').disabled = !/^[a-zA-Z0-9_-]{1,40}$/.test(userName());
      };
      picker.onsubmit = event => {
        event.preventDefault();
        const exact = options.find(room => room.textContent.trim().toLowerCase() === userName().toLowerCase());
        if (/^[a-zA-Z0-9_-]{1,40}$/.test(userName())) location.assign(exact?.href || '/chat/user/' + userName());
      };
    }
    if (!input) return;
    all('[data-reply-to]').forEach(button => button.onclick = () => {
      replyTo = Number(button.dataset.replyTo);
      quote.hidden = false;
      quote.querySelector('span').textContent = '回复：' + button.closest('article').querySelector('p').textContent.slice(0,120);
      input.focus();
    });
    quote.querySelector('button').onclick = () => {quote.hidden = true; replyTo = null; input.focus();};
    input.oninput = () => {
      input.style.height = 'auto';
      input.style.height = `${input.scrollHeight}px`;
      submit.disabled = !input.value.trim();
    };
    input.onkeydown = event => {
      if (event.key === 'Enter' && !event.isComposing && !event.shiftKey) {
        event.preventDefault();
        if (!submit.disabled) input.form.requestSubmit();
      }
    };
    input.form.onsubmit = async event => {
      event.preventDefault();
      if (submit.disabled) return;
      submit.disabled = true;
      try {
        await send(url, {body:input.value,reply_to:replyTo});
        location.replace(`/chat/user/${chat.dataset.contact}`);
      } catch (error) {notify(error.message); submit.disabled = false;}
    };
  }

  const submitted = find('.wc-submitted');
  if (submitted) {
    submitted.addEventListener('click', async event => {
      event.stopPropagation();
      const button = event.target.closest('[data-choice]');
      if (button) {
        await send(`/api/submit/${submitted.dataset.submitId}/vote`, {choice:Number(button.dataset.choice)});
        location.reload();
      }
    });
  }

  const editor = find('.wc-editor');
  if (!editor) return;
  const title = find('.wc-title textarea');
  const body = find('.wc-body');
  const link = find('#wc-link input');
  const file = find('.wc-media [type=file]');
  const picker = find('#wc-communities');
  const choose = find('.wc-choose');
  const filter = picker.querySelector('input');
  const tag = find('#wc-flair');
  const tags = find('.wc-tag .wc-menu');
  const tablist = find('.wc-editor [role=tablist]');
  const status = find('.wc-end [role=status]');
  let current = find('[data-community][aria-selected=true]');
  let flair = tag.querySelector('span').textContent === '添加标记' ? '' : tag.querySelector('span').textContent;
  let media = editor.dataset.media || '';
  editor.removeAttribute('data-media');
  const options = () => all('#wc-poll input:not([hidden])').map(input => input.value.trim()).filter(Boolean);
  const validLink = () => /^https?:\/\/[^\s/]+/i.test(link.value.trim()) || /^\/(?!\/)/.test(link.value.trim());
  function validate() {
    const mode = editor.dataset.mode;
    const ready = {text:true,media:!!media,link:validLink(),poll:new Set(options()).size > 1};
    find('.wc-title small').textContent = `${title.value.length}/300`;
    find('[data-save=draft]').disabled = !title.value.trim();
    find('[data-save=publish]').disabled = !current || !title.value.trim() || !ready[mode];
    find('#wc-poll button').hidden = !find('#wc-poll input[hidden]');
    tag.disabled = !current;
  }
  function mode(kind) {
    editor.dataset.mode = kind;
    all('[data-type]').forEach(button => button.setAttribute('aria-selected',button.dataset.type === kind));
    find('#wc-media-home').hidden = kind !== 'text';
    find('#wc-upload').hidden = kind !== 'media';
    find('#wc-link').hidden = kind !== 'link';
    find('#wc-poll').hidden = kind !== 'poll';
    validate();
  }
  function closeMenus() {
    picker.hidden = tags.hidden = true;
    choose.setAttribute('aria-expanded',false);
  }
  function filterCommunities() {
    const term = filter.value.toLowerCase().trim().replace(/^r\//,'');
    all('#wc-communities [data-community]').forEach(button => button.hidden = !button.dataset.community.toLowerCase().includes(term));
    picker.querySelector('p').hidden = !!find('#wc-communities [data-community]:not([hidden])');
  }
  choose.onclick = () => {
    const opening = picker.hidden;
    closeMenus();
    if (opening) {
      picker.hidden = false;
      filter.value = '';
      filterCommunities();
      choose.setAttribute('aria-expanded',true);
      filter.focus();
    }
  };
  filter.oninput = filterCommunities;
  filter.onkeydown = event => {
    if (event.key === 'Enter') find('#wc-communities [data-community]:not([hidden])')?.click();
  };
  function setFlair(value) {
    flair = value;
    tag.querySelector('span').textContent = value || '添加标记';
    closeMenus();
  }
  all('#wc-communities [data-community]').forEach(button => button.onclick = () => {
    current?.setAttribute('aria-selected',false);
    current = button;
    button.setAttribute('aria-selected',true);
    choose.querySelector('span').textContent = button.textContent;
    tablist.hidden = false;
    setFlair('');
    title.focus();
    validate();
  });
  tag.onclick = () => {
    const opening = tags.hidden;
    closeMenus();
    if (!opening) return;
    tags.replaceChildren();
    const labels = new Set([...JSON.parse(current.dataset.flairs),'剧透','成人内容','']);
    labels.forEach(value => {
      const option = document.createElement('button');
      option.textContent = value || '清除标记';
      option.setAttribute('aria-selected',value === flair);
      option.onclick = () => setFlair(value);
      tags.append(option);
    });
    tags.hidden = false;
  };
  document.addEventListener('click', event => {
    if (!event.target.closest('.wc-menu,.wc-choose,#wc-flair')) closeMenus();
  });
  document.addEventListener('keydown', event => {if (event.key === 'Escape') closeMenus();});
  all('[data-type]').forEach(button => button.onclick = () => mode(button.dataset.type));
  find('[data-link]').onclick = () => {mode('link'); link.focus();};
  find('#wc-poll button').onclick = () => {
    const next = find('#wc-poll input[hidden]');
    next.hidden = false;
    next.focus();
    validate();
  };
  function preview() {
    const container = find('#wc-preview');
    container.replaceChildren();
    if (!media) return;
    const video = media.startsWith('data:video/');
    const node = document.createElement(video ? 'video' : 'img');
    if (video) node.controls = true;
    else node.alt = '';
    node.src = media;
    container.append(node);
  }
  all('[data-clear-media]').forEach(button => button.onclick = () => {
    link.value = media = file.value = '';
    preview();
    mode('text');
  });
  all('[data-upload]').forEach(button => button.onclick = () => file.click());
  function upload(item) {
    if (!item) return;
    if (!file.accept.split(',').includes(item.type) || item.size > 20 * 1024 * 1024) {
      notify('请选择不超过 20 MB 的图片或视频');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {media = reader.result; preview(); mode('media');};
    reader.readAsDataURL(item);
  }
  file.onchange = () => upload(file.files[0]);
  find('.wc-media').ondragover = event => event.preventDefault();
  find('.wc-media').ondrop = event => {event.preventDefault(); upload(event.dataTransfer.files[0]);};
  const markdown = find('#wc-markdown');
  const rich = document.createElement('div');
  rich.contentEditable='true';rich.className='wc-body wc-rich';rich.role='textbox';rich.setAttribute('aria-label','正文文本（可选）');rich.dataset.placeholder=body.placeholder;
  function restoreRich() {
    const marks = {'**':'strong','*':'em','~~':'strike','`':'code','^':'sup'};
    const tokens = /(\*\*|~~|`|\^|\*)([^\n]+?)\1/g;
    rich.replaceChildren();
    let cursor = 0;
    for (const token of body.value.matchAll(tokens)) {
      const element = document.createElement(marks[token[1]]);
      element.textContent = token[2];
      rich.append(body.value.slice(cursor,token.index),element);
      cursor = token.index + token[0].length;
    }
    if (cursor < body.value.length) rich.append(body.value.slice(cursor));
  }
  restoreRich();body.before(rich);body.hidden=true;
  const serialize=node=>{
    if(node.nodeType===3)return node.nodeValue;
    const content=Array.from(node.childNodes,serialize).join('');
    const marks={B:'**',STRONG:'**',I:'*',EM:'*',STRIKE:'~~',SUP:'^',CODE:'`'};
    if(marks[node.tagName])return marks[node.tagName]+content+marks[node.tagName];
    return node.tagName==='BR'?'\n':content+(node!==rich&&['DIV','P','LI'].includes(node.tagName)?'\n':'');
  };
  rich.oninput=()=>{body.value=serialize(rich).slice(0,40000);};
  rich.onpaste=event=>{event.preventDefault();document.execCommand('insertText',false,event.clipboardData.getData('text/plain'));};
  const mdRow=find('#wc-markdown-row');
  body.before(mdRow);
  const tools=markdown.parentElement;
  markdown.onclick = () => {
    const enabled = markdown.getAttribute('aria-pressed') !== 'true';
    markdown.setAttribute('aria-pressed',enabled);
    markdown.textContent = enabled ? '切换到富文本编辑器' : '切换到 Markdown';
    find('.wc-tools>div').hidden = enabled;
    body.style.fontFamily = enabled ? 'monospace' : '';
    rich.hidden=enabled;body.hidden=!enabled;mdRow.hidden=!enabled;tools.hidden=enabled;
    if(enabled){rich.oninput();mdRow.append(markdown);body.focus();}
    else{tools.append(markdown);restoreRich();rich.focus();}
  };
  const formats = {
    bold:['**','**'],italic:['*','*'],strikethrough:['~~','~~'],superscript:['^(',')'],
    'text-size':['## ',''],link:['[','](https://)'],'list-bulleted':['- ',''],'list-numbered':['1. ',''],
    caution:['>!','!<'],'quote-start':['> ',''],'code-inline':['`','`'],'code-block':['```\n','\n```'],
    table:['| 列 1 | 列 2 |\n|---|---|\n| ',' |  |']
  };
  all('[data-format]').forEach(button => button.onclick = () => {
    if(!rich.hidden){
      rich.focus();
      const kind=button.dataset.format;
      const commands={bold:'bold',italic:'italic',strikethrough:'strikeThrough',superscript:'superscript','list-bulleted':'insertUnorderedList','list-numbered':'insertOrderedList'};
      if(commands[kind])document.execCommand(commands[kind]);
      else if(kind==='image'||kind==='video')file.click();
      else if(kind==='link')mode('link');
      else if(kind==='table')document.execCommand('insertHTML',false,'<table border="1"><tbody><tr><td>列 1</td><td>列 2</td></tr><tr><td><br></td><td><br></td></tr></tbody></table>');
      else document.execCommand('formatBlock',false,({'quote-start':'blockquote','text-size':'h2','code-block':'pre','code-inline':'pre',caution:'blockquote'})[kind]||'p');
      rich.oninput();return;
    }
    const format = formats[button.dataset.format];
    if (!format) {file.click(); return;}
    const start = body.selectionStart;
    const value = body.value.slice(start,body.selectionEnd);
    body.setRangeText(format[0] + value + format[1]);
    body.focus();
    body.setSelectionRange(start+format[0].length,start+format[0].length+value.length);
  });
  editor.addEventListener('input', () => {status.textContent = ''; validate();});
  all('[data-save]').forEach(button => button.onclick = async () => {
    all('[data-save]').forEach(control => control.disabled = true);
    try {
      const result = await send('/api/submit', {action:button.dataset.save,community:current?.dataset.community || '',
        source_id:editor.dataset.source,title:title.value,body:body.value,mode:editor.dataset.mode,flair,link:link.value,options:options(),media});
      if (result.url) {location.assign(result.url); return;}
      status.textContent = '已保存草稿';
    } catch (error) {status.textContent = error.message;}
    validate();
  });
  find('#wc-discard')?.addEventListener('click',async () => {
    await send('/api/submit',{action:'discard'});
    location.assign('/submit');
  });
  mode(editor.dataset.mode);
  preview();
})();
