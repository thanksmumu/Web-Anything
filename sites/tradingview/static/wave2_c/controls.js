(() => {
  const login=document.querySelector('#tv-login');
  const signed=document.querySelector('[data-signed="1"],[data-wb-signed="1"]');
  if(!login || signed)return;
  if(!login.textContent.includes('Email')){
    const logo=login.querySelector('.tv-logo');
    login.classList.add('wc-login');
    login.querySelector('p')?.remove();login.querySelector('.tv-confirm')?.remove();
    const side=document.createElement('aside');side.textContent='Look first / Then leap.';login.prepend(side);
    const methods=document.createElement('section');
    methods.innerHTML='<h2>Log in</h2><button data-provider>Continue with Google</button><button data-expand>Show more options</button><div hidden><button data-provider>Apple</button><button data-provider>Facebook</button></div><p>or</p><button data-provider>Email</button><footer>Do not have an account? <button data-provider>Sign up</button></footer>';
    login.querySelector('h2').remove();methods.prepend(logo);login.append(methods);
    methods.querySelector('[data-expand]').onclick=event=>{event.target.nextElementSibling.hidden=!event.target.nextElementSibling.hidden;event.target.textContent=event.target.nextElementSibling.hidden?'Show more options':'Show fewer options'};
    methods.querySelectorAll('[data-provider]').forEach(button=>button.onclick=()=>{methods.querySelector('h2').textContent=button.textContent==='Email'?'Log in with email':button.textContent});
    login.addEventListener('close',()=>{methods.querySelector('h2').textContent='Log in'});
  }
  const block=event=>{event.preventDefault();event.stopImmediatePropagation();if(!login.open)login.showModal()};
  document.addEventListener('click',event=>{if(event.target.closest('.wc-publication [data-action],[data-comment],.wc-publication [data-reply],#wc-post button,[data-login]'))block(event)},true);
  document.querySelector('#wc-post')?.addEventListener('submit',block,true);
})();
