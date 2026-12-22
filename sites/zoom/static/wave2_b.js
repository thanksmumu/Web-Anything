(() => {
  const one = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const savePref = (name, value) => fetch('/api/wave2-b/preference', {method:'POST', body:new URLSearchParams({name,value})});
  const schedule = one('.b-schedule');
  if (schedule) {
    const fields = schedule.elements;
    for (const output of all('[data-selection]')) {
      const dialog = one('#attach-'+output.dataset.selection);
      const update = () => {
        const checked = dialog.querySelector('input:checked');
        output.textContent = checked?.value ? checked.parentElement.textContent.trim() : '';
      };
      dialog.addEventListener('change', update);
      update();
    }
    fields.recurring.onchange = () => fields.repeat.hidden = !fields.recurring.checked;
    one('[data-reveal]').onclick = event => {
      event.currentTarget.hidden = true;
      fields.description.hidden = false;
      fields.description.focus();
    };
    one('#template').onchange = event => {
      if (event.target.value) location.href = '/meeting/schedule?template='+event.target.value;
    };
    for (const field of [fields.hours,fields.minutes]) field.onchange = () => {
      fields.minutes.setCustomValidity(+fields.hours.value || +fields.minutes.value ? '' : '请选择持续时间');
    };
  }
  const results = one('#b-results');
  function filterRows() {
    const start = one('[data-date=start]')?.value || '';
    const end = one('[data-date=end]')?.value || '';
    const term = one('#b-search')?.value.toLowerCase() || '';
    for (const row of all('#b-results .b-row')) {
      const {title,day} = row.dataset;
      row.hidden = !title.toLowerCase().includes(term) || (start && start>day) || (end && end<day);
    }
    if (one('#b-no-results')) one('#b-no-results').hidden = !!one('#b-results .b-row:not([hidden])');
  }
  for (const input of all('[data-date]')) {
    input.onfocus = () => {input.type='date'; try {input.showPicker()} catch {}};
    input.onblur = () => {if(!input.value) input.type='text'};
    input.onchange = filterRows;
  }
  one('#b-search')?.addEventListener('input',filterRows);
  one('#b-sort')?.addEventListener('change',event => {
    const key = event.target.selectedIndex ? 'title' : 'day';
    results.append(...all('#b-results .b-row').sort((left,right)=>left.dataset[key].localeCompare(right.dataset[key])));
  });
  const intro = one('#b-intro');
  for (const dialog of all('dialog[data-show]')) {
    dialog.showModal();
    if (dialog.hasAttribute('data-detail')) dialog.onclose = () => {
      const url = new URL(location.href); url.searchParams.delete('id'); history.replaceState(null,'',url);
    };
  }
  if (intro) {
    const video = one('#b-intro video');
    const play = one('#b-play');
    const volume = one('#b-volume');
    const seek = one('.b-controls input');
    const [elapsed,total] = all('.b-controls time');
    const timeLabel = value => [Math.floor(value/60), Math.floor(value%60)].map(number=>String(number).padStart(2,'0')).join(':');
    play.onclick = video.onclick = () => video.paused ? video.play() : video.pause();
    video.onplay = () => {play.classList.add('playing');play.setAttribute('aria-label','暂停')};
    video.onpause = () => {play.classList.remove('playing');play.setAttribute('aria-label','播放')};
    volume.onclick = () => {
      video.muted = !video.muted;
      volume.classList.toggle('audible',!video.muted);
      volume.setAttribute('aria-label',video.muted?'解除静音':'静音');
    };
    one('#b-full').onclick = () => document.fullscreenElement ? document.exitFullscreen() : video.parentElement.requestFullscreen();
    video.ontimeupdate = () => {
      if (!video.duration) return;
      elapsed.textContent = timeLabel(video.currentTime);
      total.textContent = timeLabel(video.duration);
      seek.value = Math.round(video.currentTime/video.duration*1000);
      seek.style.setProperty('--played',seek.value/10+'%');
    };
    seek.oninput = () => {if (video.duration) video.currentTime = video.duration*seek.value/1000};
    intro.onclose = () => {one('#b-intro video').pause();savePref('slides_intro',0)};
    for (const button of all('[data-dismiss-intro]')) button.onclick = () => intro.close();
    one('#b-next').onclick = () => {
      one('#b-intro video').pause(); one('#b-intro-start').hidden=true; one('#b-tour').hidden=false;
    };
  }
  function editItem(id='',title='',content='') {
    const dialog = one('#b-editor');
    const fields = dialog.querySelector('form').elements;
    fields.namedItem('id').value=id;
    fields.namedItem('title').value=title;
    fields.namedItem('content').value=content;
    dialog.showModal();
  }
  for (const button of all('[data-edit-item]')) button.onclick = () => editItem(button.dataset.editItem,button.dataset.title,button.dataset.body);
  for (const button of all('[data-layout]')) button.onclick = () => results.classList.toggle('grid',button.dataset.layout==='grid');
  one('#all-themes')?.addEventListener('click',event => {
    const expanded=one('.b-themes').classList.toggle('expanded');
    event.target.textContent=expanded?'收起':'所有模板';
    event.target.setAttribute('aria-expanded',String(expanded));
  });
  one('.b-slide-top #b-search')?.addEventListener('input',event=>{
    const query=event.target.value.trim().toLowerCase();
    for(const theme of all('.b-themes [data-title]')) theme.hidden=!theme.dataset.title.toLowerCase().includes(query);
    one('.b-themes').scrollLeft=0;
  });
  one('#b-import')?.addEventListener('click',()=>one('#b-file').click());
  one('#b-file')?.addEventListener('change',async event=>{
    const file=event.target.files[0];if(file)editItem('',file.name,await file.slice(0,50000).text());
  });
  for (const button of all('[data-retry]')) button.onclick=()=>{
    const panel=one('.b-clips-error');
    panel.classList.add('busy');panel.querySelector('h4').textContent='加载中…';
    setTimeout(()=>location.replace(location.pathname+location.search),480);
  };
  for (const button of all('[data-more]')) button.onclick=()=>{
    const expand=button.textContent==='View more';
    [...button.parentElement.querySelectorAll('a')].slice(6).forEach(link=>link.hidden=!expand);
    button.textContent=expand?'View less':'View more';
  };
  for (const toggle of all('[data-pref="market_experience"]')) toggle.onchange=async()=>{
    await savePref(toggle.dataset.pref,+toggle.checked);location.reload();
  };
  const promos=one('.b-promos');
  if(promos){
    let position=0;
    const move=index=>{
      position=index%promos.children.length;
      promos.scrollLeft=position*(promos.firstElementChild.offsetWidth+24);
      all('[data-index]').forEach((button,num)=>button.style.background=num===position?'#888f9a':'white');
    };
    one('[data-forward]').onclick=()=>move(position+1);
    for(const button of all('[data-index]'))button.onclick=()=>move(+button.dataset.index);
  }
  for(const rail of all('.b-courses')){
    if(rail.closest('.catalog-detail'))continue;
    const header=rail.previousElementSibling;
    const [previous,next]=header.querySelectorAll('[data-step]');
    let index=0;
    const move=step=>{
      const width=rail.firstElementChild.offsetWidth+24;
      const size=Math.max(1,Math.round((rail.clientWidth+24)/width));
      const pages=Math.ceil(rail.children.length/size);
      index=Math.min(pages-1,Math.max(0,index+step));
      previous.disabled=!index; next.disabled=index>=pages-1;
      header.querySelector('[data-count]').textContent=`${index+1}/${pages}`;
      rail.scrollLeft=index*size*width;
    };
    previous.onclick=()=>move(-1); next.onclick=()=>move(1);move(0);
  }
  document.addEventListener('keydown',event=>{
    if((event.metaKey||event.ctrlKey)&&event.key==='/')one('.b-discover input')?.focus();
  });
})();
