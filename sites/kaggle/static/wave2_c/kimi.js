(() => {
  const modal=document.querySelector('#wc-kimi');
  document.addEventListener('click',event=>{
    const link=event.target.closest('.wb-byline a[href*="/download"],a[data-model-download]');
    if(!link||link.closest('.wb-explorer'))return;
    event.preventDefault();
    const variation=document.querySelector('#wb-variation')?.value || 'int3-t4-p0';
    modal.querySelector('pre').textContent=`import kagglehub\n\npath = kagglehub.model_download("andy2709/kimi-k3-int3-t4/pyTorch/${variation}")`;
    modal.querySelector('[data-copy-part]').textContent='Copy';
    const code=modal.querySelector('pre'),snippet=code.textContent,method=modal.querySelector('select');
    method.selectedIndex=0;
    method.onchange=()=>{code.textContent=method.selectedIndex?`kaggle models instances versions download andy2709/kimi-k3-int3-t4/pyTorch/${variation}/1`:snippet;modal.querySelector('code').textContent=method.selectedIndex?'pip install kaggle':'pip install kagglehub'};
    modal.querySelector('[data-tar]').href=`/models/andy2709/kimi-k3-int3-t4/download?format=tar.gz&variation=${variation}`;
    const bounds=link.getBoundingClientRect();
    modal.showModal();
    modal.style.left=Math.max(10,Math.min(bounds.right-modal.offsetWidth,innerWidth-modal.offsetWidth-12))+'px';
    modal.style.top=Math.max(10,Math.min(bounds.bottom+6,innerHeight-modal.offsetHeight-12))+'px';
  });
  document.addEventListener('keydown',event=>{if(event.key==='Escape')modal.close()});
  modal.addEventListener('click',event=>{
    const rect=modal.getBoundingClientRect();
    if(event.target===modal && (event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom))modal.close();
  });
  modal.querySelector('[data-copy-part]').onclick=async event=>{
    try{await navigator.clipboard.writeText(modal.querySelector('pre').textContent);event.target.textContent='Copied'}
    catch{getSelection().selectAllChildren(modal.querySelector('pre'));event.target.textContent='Select and copy'}
  };
})();
