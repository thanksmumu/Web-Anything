(() => {
  const [earth, intro] = document.querySelectorAll('.tv-earth video');
  const beginLoop = async () => {
    try {
      await earth.play();
      intro.hidden = true;
    } catch {
      earth.addEventListener('canplay', beginLoop, {once: true});
    }
  };
  intro.addEventListener('ended', beginLoop, {once: true});
  intro.addEventListener('error', beginLoop, {once: true});
  if (intro.ended || intro.error) beginLoop();
})();
