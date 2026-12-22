(() => {
  const dialog=document.querySelector('#tv-login');
  if (!dialog || dialog.querySelector('.ua-pause')) return;
  const art=dialog.querySelector('.access-art');
  const providers=dialog.querySelector('.access-main');
  const pause=document.createElement('button');
  pause.className='ua-pause';
  pause.setAttribute('aria-label','Pause');
  pause.onclick=()=>{
    const stopped=art.classList.toggle('ua-paused');
    pause.setAttribute('aria-label',stopped?'Play':'Pause');
  };
  art.append(pause);
  dialog.querySelector('[data-signup]').addEventListener('click',()=>{
    dialog.querySelector('.ua-email')?.remove();
    providers.hidden=false;
  });
  const email=dialog.querySelector('[data-method="Email"]');
  email.addEventListener('click',()=>{
    const form=dialog.querySelector('.ua-email');
    if (!form || form.querySelector('.ua-visibility')) return;
    const field=form.elements.password;
    const eye=document.createElement('button');
    eye.type='button';
    eye.className='ua-visibility';
    eye.setAttribute('aria-label','Show password');
    eye.onclick=()=>{
      field.type=field.type==='password'?'text':'password';
      eye.setAttribute('aria-label',field.type==='password'?'Show password':'Hide password');
      field.focus();
    };
    field.parentElement.append(eye);
    form.querySelector('[data-recovery]').onclick=()=>{
      const lookup=document.querySelector('#ua-find-account').content.firstElementChild.cloneNode(true);
      form.reset();
      form.replaceWith(lookup);
      lookup.elements.account.focus();
      lookup.querySelector('[data-access-back]').onclick=()=>{lookup.remove();email.click()};
      lookup.onsubmit=event=>{
        event.preventDefault();
        const match=lookup.elements.account.value.trim()==='demo_trader';
        lookup.reset();
        lookup.querySelector('[role=status]').textContent=match?'Account verification required.':'Account not found';
      };
    };
  });
})();
