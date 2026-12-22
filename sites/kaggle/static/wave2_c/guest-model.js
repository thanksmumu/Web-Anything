document.querySelectorAll('.wb-vote[aria-label="Upvote"]').forEach(button => {
  const login = document.createElement('a');
  login.href = '/account/login';
  login.className = button.className;
  login.setAttribute('aria-label','Upvote');
  login.setAttribute('role','button');
  login.setAttribute('aria-pressed','false');
  login.append(...button.childNodes);
  button.replaceWith(login);
});
