(() => {
  const find = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const reader=find('.nb-viewer[data-study]:not([data-study=""])');
  if(reader){
    const study=reader.dataset.study;
    const outline=find('.book-outline nav');
    const subsections=['Join the competition!', 'The challenge', 'The data', 'The Notebook',
      'Your first lines of code', 'Load the data', 'Explore a pattern', 'Your first machine learning model'];
    const sections=[];
    const prose=[...reader.querySelectorAll('.book-prose > *')];
    for(let element of prose){
      const text=element.textContent.trim();
      if(study==='titanic' && /^(have experience with handling|if it's a "1")/.test(text)){
        const list=document.createElement('ul');
        for(const line of text.split('\n')){
          const entry=document.createElement('li');entry.textContent=line;list.append(entry);
        }
        element.replaceWith(list);continue;
      }
      const child=study==='titanic' && subsections.includes(text);
      if(child || (study==='iris' && (element===prose[0] || text==='Wrapping Up')) ||
         (study==='fork' && text.startsWith('Fork of '))){
        const heading=document.createElement(child?'h3':'h2');
        heading.textContent=text;element.replaceWith(heading);element=heading;
      }
      if(!outline || !element.matches('h2,h3'))continue;
      element.id=text.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/-$/,'');
      const link=document.createElement('a');link.href='#'+element.id;
      link.textContent=text;link.title=text;link.classList.toggle('subheading',child);
      outline.append(link);sections.push([element,link]);
    }
    if(sections.length){
      outline.parentElement.hidden=false;
      const track=()=>{
        let current=sections[0];
        for(const entry of sections)if(entry[0].getBoundingClientRect().top<=130)current=entry;
        for(const entry of sections){
          if(entry===current)entry[1].setAttribute('aria-current','location');
          else entry[1].removeAttribute('aria-current');
        }
      };
      window.addEventListener('scroll',track,{passive:true});track();
    }
    const inputs=[...reader.querySelectorAll('.nb-cell[data-kind=code] > pre:not(.nb-result)')];
    const tokens=/(#[^\n]*|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|\b(?:import|from|as|def|for|if|else|elif|in|return|and|or|not|True|False|None|with|class|try|except|while|break|continue|yield|raise|lambda)\b)/g;
    inputs.forEach((input,index)=>{
      const cell=input.closest('article');cell.id='input-'+(index+1);
      const prompt=document.createElement('span');prompt.className='book-prompt';
      prompt.textContent='In ['+(index+1)+']:';cell.querySelector('.nb-cell-tools').prepend(prompt);
      const pieces=input.textContent.split(tokens),fragment=document.createDocumentFragment();
      pieces.forEach((piece,number)=>{
        if(number%2===0){fragment.append(piece);return;}
        const token=document.createElement('span');
        token.className=piece.startsWith('#')?'py-comment':/^["']/.test(piece)?'py-string':'py-word';
        token.textContent=piece;fragment.append(token);
      });
      input.replaceChildren(fragment);
    });
    const refs=study==='iris'?{
      'kaggle/python docker image':'/docs/notebooks','pandas':'#input-1','matplotlib':'#input-3','seaborn':'#input-4'
    }:study==='fork'?{
      'Kydyrbek Kozykorpesh’s V51':'#dual-family','my V59':'#offline-execution',
      'Qwen3.8-27B GSQ3 reader and cached features':'#qwen-reader','Kaliden Aiarys’ V3':'#pair-handoff',
      'Vladislav Lavrentev (lightningv08)':null,'0.741':null,'reuse the existing Kimi probe':null
    }:{};
    if(study==='fork'){
      const credit=reader.querySelector('article:last-child .book-prose');
      if(credit){
        const lines=credit.innerText.split('\n').filter(Boolean);
        credit.replaceChildren();
        for(const [index,line] of lines.entries()){
          const paragraph=document.createElement(index===0?'h2':'p');paragraph.textContent=line;
          if(line.includes('kozykappa'))paragraph.id='dual-family';
          else if(line.includes('my V59'))paragraph.id='offline-execution';
          else if(/Kaliden|kalidenaiarys/.test(line))paragraph.id='pair-handoff';
          else if(/Qwen|GSQ3/.test(line))paragraph.id='qwen-reader';
          credit.append(paragraph);
        }
      }
      for(const [id,pattern] of [['qwen-reader',/GSQ3|Qwen3/i],['pair-handoff',/ATLAS.*PAIR|PAIR.*ATLAS/i],['offline-execution',/NOTEBOOK_STARTED/],['dual-family',/gemini/i]]){
        if(!document.getElementById(id)){
          const input=inputs.find(node=>pattern.test(node.textContent));
          if(input)input.id=id;
        }
      }
    }
    for(const paragraph of reader.querySelectorAll('article:nth-child(-n+2) .book-prose p')){
      for(const [label,url] of Object.entries(refs)){
        if(url?.startsWith('#') && !document.getElementById(url.slice(1)))continue;
        const node=[...paragraph.childNodes].find(child=>child.nodeType===3 && child.data.includes(label));
        if(!node)continue;
        const selected=node.splitText(node.data.indexOf(label));selected.splitText(label.length);
        const replacement=document.createElement(url?'a':'strong');
        if(url)replacement.href=url;replacement.textContent=label;selected.replaceWith(replacement);
      }
    }
    if(location.hash)document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }
  if(location.pathname==='/learn'){
    find('#kg-more').hidden=false;
    find('[data-group="more"]').setAttribute('aria-expanded','true');
    find('#kg-more a[href="/learn"]').setAttribute('aria-current','page');
  }
  const steps=find('.wb-steps');
  if(steps){
    document.addEventListener('click',event=>{if(!steps.contains(event.target))steps.open=false});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&steps.open){steps.open=false;steps.querySelector('summary').focus()}});
  }
  if(find('#hackathons[data-guest="1"],.nb[data-guest="1"],.wb-profile[data-guest="1"]')){
    document.addEventListener('click',event=>{
      const button=event.target.closest('button');
      if(!button)return;
      if(button.matches('[data-read],[data-action],[data-respond],[data-open="reaction"]') ||
         (find('#hackathons') && button.textContent.trim()==='Bookmark')){
        event.preventDefault();event.stopImmediatePropagation();location.assign('/account/login');
      }
    },true);
  }
  const composer=find('.nb-comment textarea');
  if(composer){
    const formats={Heading:['## ',''],Bold:['**','**'],Italic:['_','_'],Strikethrough:['~~','~~'],Link:['[','](url)'],Quote:['> ',''],Code:['`','`'],'Numbered list':['1. ',''],'Bulleted list':['- ',''],Table:['| Column | Value |\n| --- | --- |\n| ',' | |']};
    const preview=find('.compose-preview');
    formats['Insert Image']=['![','](url)'];
    formats['Embed YouTube Video']=['[YouTube](',')'];
    formats['Insert Emoticon']=[':)', ''];
    all('[data-format]').forEach(button=>button.onclick=()=>{
      const action=button.dataset.format;
      if(action==='Preview'){
        find('#markdown-help').hidePopover();
        preview.textContent=composer.value;preview.hidden=!preview.hidden;composer.hidden=!preview.hidden;
        button.setAttribute('aria-pressed',String(!preview.hidden));return;
      }
      preview.hidden=true;composer.hidden=false;composer.focus();
      if(action==='Undo'||action==='Redo'){document.execCommand(action.toLowerCase());return;}
      const [left,right]=formats[action],start=composer.selectionStart,end=composer.selectionEnd;
      document.execCommand('insertText',false,left+composer.value.slice(start,end)+right);
      composer.setSelectionRange(start+left.length,end+left.length);
    });
  }
  if (find('.nb') && location.pathname==='/code') {
    const hub = find('#kg-hub');
    if (hub) hub.hidden = false;
    find('[data-group="hub"]')?.setAttribute('aria-expanded','true');
    find('.kg-sidebar a[href="/code"]')?.setAttribute('aria-current','page');
  }
  function showInfo(title,content) {
    const dialog=document.createElement('dialog');dialog.className='nb-dialog read-dialog';
    const heading=document.createElement('h2');heading.textContent=title;
    const text=document.createElement('p');text.textContent=content;
    const close=document.createElement('button');close.className='wc-btn nb-btn';close.textContent='Close';
    close.onclick=()=>dialog.close();dialog.onclose=()=>dialog.remove();
    dialog.append(heading,text,close);document.body.append(dialog);dialog.showModal();
  }
  all('[data-total]').forEach(button=>button.onclick=()=>{
    const active=button.previousElementSibling.getAttribute('aria-pressed')==='true';
    showInfo(button.textContent+' votes',active?'Jordan Chen':(button.closest('.read-post')?.querySelector('p')||find('.wc-post h1'))?.textContent||'');
  });
  all('.read-votes [data-action]').forEach(button=>button.onclick=async event=>{
    event.stopPropagation();button.disabled=true;
    try {
      const response=await fetch('/api/community/'+button.dataset.action,{method:'POST'});
      if (!response.ok) {if(response.status===401)location.assign('/account/login');return;}
      const active=button.getAttribute('aria-pressed')!=='true';button.setAttribute('aria-pressed',String(active));
      const count=button.nextElementSibling;count.textContent=Number(count.textContent)+(active?1:-1);count.setAttribute('aria-label',count.textContent+' votes');
    } finally {button.disabled=false;}
  });
  all('[data-read]').forEach(button=>button.onclick=()=>{
    const form=document.createElement('form');form.method='post';form.action='/api/wave2-b/reading';
    for(const [name,value] of Object.entries({scope:location.pathname,action:button.dataset.read,target:button.dataset.target||0})){
      const field=document.createElement('input');field.type='hidden';field.name=name;field.value=value;form.append(field);
    }
    document.body.append(form);form.submit();
  });
  all('[data-respond]').forEach(button=>button.onclick=()=>{
    const form=button.parentNode.querySelector('form');form.hidden=!form.hidden;if(!form.hidden)form.querySelector('textarea').focus();
  });
  const thread=find('#read-thread');
  if(thread){
    const groups=[];
    for(const post of all('#read-thread article')){
      if(Number(post.dataset.depth)<=11||!groups.length||post.id==='comment-2'&&location.pathname.includes('/benhamner/')){
        const group=document.createElement('section');groups.push(group);group.append(post);thread.append(group);
      }else groups.at(-1).append(post);
    }
    for(const group of groups){
      const children=[...group.children].slice(1);if(!children.length)continue;
      const toggle=document.createElement('button');toggle.className='nb-link read-expand';group.firstChild.after(toggle);
      const display=open=>{children.forEach(post=>post.hidden=!open);toggle.textContent=open?'Hide replies':`View ${children.length} more ${children.length===1?'reply':'replies'}`;toggle.setAttribute('aria-expanded',String(open))};
      toggle.onclick=()=>display(children[0].hidden);display(children.some(post=>'#'+post.id===location.hash));
    }
    const age=group=>{const text=group.firstChild.dataset.age;return (parseInt(text)||1)*(/year/.test(text)?365:/month/.test(text)?30:/week/.test(text)?7:1)};
    const appreciation=find('#appreciation');
    if(appreciation)appreciation.onclick=event=>{
      event.preventDefault();
      const enabled=appreciation.dataset.active!=='true';
      appreciation.dataset.active=String(enabled);
      appreciation.textContent=enabled?'Show all comments':'44 appreciation comments';
      groups.forEach(group=>{
        const body=group.firstChild.querySelector('p')?.textContent||'';
        group.hidden=enabled&&!/thank|great|excellent|helpful|awesome|wonderful|fantastic|appreciate/i.test(body);
      });
      thread.scrollIntoView({block:'start'});
    };
    find('#thread-order').onchange=event=>{
      const sort=event.target.value;const sorted=groups.slice();
      if(sort==='Most Votes')sorted.sort((left,right)=>right.firstChild.dataset.votes-left.firstChild.dataset.votes);
      if(sort==='Newest'||sort==='Oldest')sorted.sort((left,right)=>(age(left)-age(right))*(sort==='Newest'?1:-1));
      thread.append(...sorted);
    };
  }
  const table=find('.iris-table');
  if(table){
    const schema=document.createElement('details');schema.className='iris-schema';schema.hidden=true;table.before(schema);
    const label=document.createElement('summary');label.textContent='Iris';schema.append(label);
    const columns=all('.iris-table th');columns.forEach((col,index)=>{const field=document.createElement('p');field.textContent=col.textContent+' · '+(index===0?'INTEGER':index===5?'TEXT':'REAL');schema.append(field)});
    const controls=document.createElement('div');controls.className='nb-row iris-modes';table.before(controls);
    for(const mode of ['Detail','Compact','Column']){
      const button=document.createElement('button');button.className='nb-chip';button.textContent=mode;controls.append(button);
      button.onclick=()=>{table.dataset.mode=mode;[...controls.children].forEach(child=>child.setAttribute('aria-pressed',String(child===button)));};
    }
    const detail=document.createElement('section');detail.className='iris-about';
    detail.innerHTML='<strong>About this file</strong><p>SQLite database containing the same data as Iris.csv</p>';
    table.before(detail);
    const metadata=document.createElement('span');metadata.className='nb-end';metadata.textContent='6 of 6 columns';controls.append(metadata);
    const size=document.createElement('small');size.textContent='(5.11 kB)';find('#input-name').after(size);
    find('[data-filename="Iris.csv"]').setAttribute('aria-pressed','true');
    const header=find('#input-name').parentElement;
    const panel=document.createElement('div');panel.className='wb-file-panel';header.before(panel);
    panel.append(header,schema,controls,detail,table);
    const collapse=document.createElement('button');collapse.className='kg-round';collapse.setAttribute('aria-label','Toggle file explorer');
    collapse.innerHTML='<span class="google-symbols">chevron_right</span>';header.append(collapse);
    collapse.onclick=()=>{const container=panel.closest('.nb-columns');const folded=container.classList.toggle('wb-no-tree');container.querySelector('.nb-info').hidden=folded;collapse.firstChild.textContent=folded?'chevron_left':'chevron_right';collapse.setAttribute('aria-expanded',String(!folded))};
    const rows=all('.iris-table tbody tr');
    columns.forEach((column,index)=>{
      const description=document.createElement('p');description.textContent=['Identifier','Length of the sepal (in cm)','Width of the sepal (in cm)','Length of the petal (in cm)','Width of the petal (in cm)','Iris species'][index];column.append(description);
      const values=rows.map(row=>row.cells[index].textContent);
      const graph=document.createElement('div');graph.className='iris-chart';column.append(graph);
      const numbers=values.map(Number),min=Math.min(...numbers),max=Math.max(...numbers);
      const bins=index===5?[...new Set(values)].map(value=>values.filter(v=>v===value).length):Array(15).fill(0);
      if(index!==5)numbers.forEach(value=>bins[Math.min(14,Math.floor(15*(value-min)/(max-min||1)))]++);
      bins.forEach((count,i)=>{const bar=document.createElement('i');bar.style.height=(100*count/Math.max(...bins))+'%';bar.title=count+' rows';graph.append(bar)});
      const range=document.createElement('small');range.textContent=index===5?bins.length+' species':min+' – '+max;column.append(range);
    });
    controls.addEventListener('click',()=>detail.hidden=table.dataset.mode!=='Detail');
    controls.firstChild.click();
    all('[data-filename]').forEach(button=>button.addEventListener('click',()=>{
      const database=button.dataset.filename==='database.sqlite';schema.hidden=!database;table.hidden=controls.hidden=database;
      detail.hidden=database||table.dataset.mode!=='Detail';size.textContent=database?'(10.24 kB)':'(5.11 kB)';
      all('[data-filename]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));
      schema.open=database;button.setAttribute('aria-expanded',String(database));
      all('[data-filename]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));
    }));
  }
  all('[data-comment-link]').forEach(button=>button.onclick=async()=>{
    await navigator.clipboard.writeText(location.origin+location.pathname+'#'+button.dataset.commentLink);
    button.closest('details').open=false;
  });
  const editor=find('.nb-editor');if(!editor)return;
  const sessionState=find('#session-state');
  const startSession=()=>{sessionState.textContent='Draft Session · Active'};
  editor.addEventListener('click',event=>{
    if(event.target.closest('[data-run],[data-all]'))startSession();
  });
  document.body.classList.add('kg-rail');
  const picker=find('#editor-picker');let selected=find('.nb-cell textarea');
  const buildIndex=()=>{
    const index=find('#editor-toc');index.replaceChildren();
    all('.nb-cells [data-kind="markdown"] textarea').forEach(area=>{
      for(const match of area.value.matchAll(/^(#{1,6})\s+(.+)$/gm)){
        const link=document.createElement('button');link.textContent=match[2];
        link.dataset.heading='true';link.style.paddingLeft=match[1].length*8+'px';
        link.onclick=()=>{area.focus();area.setSelectionRange(match.index,match.index);area.scrollIntoView({block:'center'})};
        index.append(link);
      }
    });
  };
  buildIndex();new MutationObserver(buildIndex).observe(find('.nb-cells'),{childList:true});
  editor.addEventListener('focusin',event=>{if(event.target.matches('.nb-cell textarea'))selected=event.target});
  editor.addEventListener('input',buildIndex);
  const addInput=name=>{const row=document.createElement('p');row.textContent=name;find('#editor-inputs').append(row)};
  find('#editor-upload').onchange=event=>[...event.target.files].forEach(file=>addInput(file.name));
  picker.querySelector('input').oninput=event=>all('[data-source]').forEach(row=>row.hidden=!row.textContent.toLowerCase().includes(event.target.value.toLowerCase()));
  all('[data-source]').forEach(button=>button.onclick=()=>{addInput(button.textContent);picker.close()});
  all('.editor-menus details').forEach(item=>item.ontoggle=()=>{if(item.open)all('.editor-menus details').forEach(other=>{if(other!==item)other.open=false})});
  all('[data-tool]').forEach(button=>button.onclick=()=>{
    const action=button.dataset.tool;all('.editor-menus details').forEach(item=>item.open=false);
    switch(action){
      case 'Power':sessionState.textContent=sessionState.textContent.includes('Active')?'Draft Session · Stopped':'Draft Session · Active';break;
      case 'Restart':all('.nb-cells output,.nb-cells .nb-result').forEach(output=>output.textContent='');startSession();break;
      case 'Copy':case 'Cut':case 'Paste':{
        if(!selected)break;
        const area=selected;area.focus();
        if(action==='Paste')navigator.clipboard.readText().then(text=>{area.setRangeText(text,area.selectionStart,area.selectionEnd,'end');area.dispatchEvent(new Event('input',{bubbles:true}))}).catch(()=>showInfo('Paste','Use the keyboard shortcut to paste.'));
        else document.execCommand(action.toLowerCase());
        break;
      }
      case 'Save Version':find('[data-save]').click();break;
      case 'Import Notebook':find('.nb-tools input[type=file]').click();break;
      case 'Upload':find('#editor-upload').click();break;
      case 'Add Input':picker.showModal();break;
      case 'Share':showInfo('Share',editor.dataset.path?location.origin+editor.dataset.path:'Save a version to share your notebook.');break;
      case 'Documentation':location.assign('/docs/notebooks');break;
      case 'Run All':find('[data-all]').click();break;
      case 'Run cell':selected?.closest('.nb-cell').querySelector('[data-run]')?.click();break;
      case 'Notebook':find('.editor-panel').hidden=!find('.editor-panel').hidden;break;
      case 'Table of Contents':find('.editor-panel').hidden=false;find('#editor-toc').parentElement.open=true;find('#editor-toc button')?.focus();break;
      case 'Show output':case 'Hide output':all('.nb-cells .nb-result').forEach(output=>output.hidden=action==='Hide output'||!output.textContent);break;
      case 'Select All':selected?.select();break;
      case 'Undo':case 'Redo':selected?.focus();document.execCommand(action.toLowerCase());break;
    }
  });
})();
