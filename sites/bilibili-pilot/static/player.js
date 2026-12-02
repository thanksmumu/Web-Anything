/* Bilibili Pilot interactive script: carousel, card keyframe hover preview, 5-10s keyframe video player, danmaku, 三连 & comments */
(function () {
  function fmtTime(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const m = Math.floor(s / 60);
    const r = s % 60;
    const h = Math.floor(m / 60);
    const mm = m % 60;
    if (h > 0) return `${h}:${String(mm).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
    return `${String(mm).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  }

  // 1. Homepage Carousel
  const carousel = document.getElementById('bili-carousel');
  if (carousel) {
    const slides = [...carousel.querySelectorAll('.bili-slide')];
    const dots = [...carousel.querySelectorAll('.bili-dot')];
    let idx = 0;
    function show(n) {
      if (!slides.length) return;
      idx = (n + slides.length) % slides.length;
      slides.forEach((s, i) => s.classList.toggle('active', i === idx));
      dots.forEach((d, i) => d.classList.toggle('active', i === idx));
    }
    dots.forEach((d, i) => d.addEventListener('click', () => show(i)));
    const prev = carousel.querySelector('[data-carousel-prev]');
    const next = carousel.querySelector('[data-carousel-next]');
    if (prev) prev.addEventListener('click', () => show(idx - 1));
    if (next) next.addEventListener('click', () => show(idx + 1));
  }

  // 2. Video Card Hover Keyframe Preview (cycles real sampled keyframes on hover!)
  document.querySelectorAll('.bili-card[data-preview-frames]').forEach((card) => {
    let frames = [];
    try { frames = JSON.parse(card.getAttribute('data-preview-frames') || '[]'); } catch (_) {}
    const img = card.querySelector('.bili-thumb-wrap img');
    if (!img || frames.length < 2) return;
    const origSrc = img.getAttribute('src');
    let timer = null;
    let frameIdx = 0;
    card.addEventListener('mouseenter', () => {
      card.classList.add('previewing');
      frameIdx = 0;
      timer = setInterval(() => {
        frameIdx = (frameIdx + 1) % frames.length;
        img.src = frames[frameIdx];
      }, 650);
    });
    card.addEventListener('mouseleave', () => {
      card.classList.remove('previewing');
      if (timer) clearInterval(timer);
      timer = null;
      img.src = origSrc;
    });
  });

  // 3. Video Watch Page — 5-10s Keyframe Player + Danmaku + 三连 + Comments
  const playerRoot = document.getElementById('bili-player');
  if (!playerRoot) return;

  const bvid = playerRoot.dataset.bvid;
  const duration = Math.max(10, Number(playerRoot.dataset.duration || 60));
  const frames = JSON.parse(document.getElementById('frames-data').textContent || '[]');
  let danmakuList = JSON.parse(document.getElementById('danmaku-data').textContent || '[]');

  const stage = document.getElementById('player-stage');
  const frameImg = document.getElementById('player-frame-img');
  const centerBtn = document.getElementById('player-center-btn');
  const playBtn = document.getElementById('player-play-btn');
  const scrubber = document.getElementById('player-scrubber');
  const scrubPreview = document.getElementById('scrub-preview');
  const scrubPreviewImg = document.getElementById('scrub-preview-img');
  const scrubPreviewTime = document.getElementById('scrub-preview-time');
  const timeLabel = document.getElementById('player-time-label');
  const speedSelect = document.getElementById('player-speed');
  const dmToggle = document.getElementById('player-dm-toggle');
  const dmLayer = document.getElementById('danmaku-layer');

  let currentSec = Math.min(duration, Math.max(0, Number(playerRoot.dataset.resumeSec || 0)));
  let playing = false;
  let speed = 1;
  let danmakuEnabled = true;
  let tickTimer = null;
  let firedDanmaku = new Set();

  function frameIndexFor(sec) {
    if (!frames.length) return -1;
    let best = 0;
    for (let i = 0; i < frames.length; i += 1) {
      if (frames[i].time_sec <= sec) best = i;
      else break;
    }
    return best;
  }

  function spawnDanmaku(item) {
    if (!danmakuEnabled || !dmLayer) return;
    const el = document.createElement('div');
    el.className = 'dm-item';
    el.textContent = item.text;
    el.style.color = item.color || '#ffffff';
    const lane = Math.floor(Math.random() * 6);
    el.style.top = `${14 + lane * 30}px`;
    el.style.left = '100%';
    dmLayer.appendChild(el);
    const width = stage.clientWidth || 800;
    const travel = width + el.offsetWidth + 80;
    const anim = el.animate(
      [{ transform: 'translateX(0px)' }, { transform: `translateX(-${travel}px)` }],
      { duration: Math.max(4500, 7500 / speed), easing: 'linear' }
    );
    anim.onfinish = () => el.remove();
  }

  function renderAt(sec, { triggerDanmaku = false } = {}) {
    currentSec = Math.max(0, Math.min(duration, Math.floor(sec)));
    scrubber.value = String(currentSec);
    timeLabel.textContent = `${fmtTime(currentSec)} / ${fmtTime(duration)}`;
    const fIdx = frameIndexFor(currentSec);
    if (fIdx >= 0 && frames[fIdx]) {
      if (frameImg.getAttribute('src') !== frames[fIdx].src) {
        frameImg.src = frames[fIdx].src;
      }
    }
    if (triggerDanmaku) {
      for (const dm of danmakuList) {
        const key = `${dm.id}:${dm.time_sec}`;
        if (!firedDanmaku.has(key) && Math.abs(dm.time_sec - currentSec) <= 2) {
          firedDanmaku.add(key);
          spawnDanmaku(dm);
        }
      }
    }
  }

  function persistProgress() {
    fetch(`/api/video/${encodeURIComponent(bvid)}/progress`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ time_sec: currentSec }),
    }).catch(() => {});
  }

  function setPlaying(nextState) {
    playing = nextState;
    stage.classList.toggle('playing', playing);
    playBtn.textContent = playing ? '⏸ 暂停' : '▶ 播放';
    centerBtn.textContent = playing ? '⏸' : '▶';
    if (tickTimer) {
      clearInterval(tickTimer);
      tickTimer = null;
    }
    if (playing) {
      tickTimer = setInterval(() => {
        if (currentSec + 1 >= duration) {
          renderAt(duration, { triggerDanmaku: true });
          setPlaying(false);
          persistProgress();
          return;
        }
        renderAt(currentSec + 1, { triggerDanmaku: true });
      }, Math.max(250, Math.round(1000 / speed)));
    } else {
      persistProgress();
    }
  }

  playBtn.addEventListener('click', () => setPlaying(!playing));
  centerBtn.addEventListener('click', (e) => { e.stopPropagation(); setPlaying(!playing); });
  stage.addEventListener('click', () => setPlaying(!playing));
  scrubber.addEventListener('input', () => {
    firedDanmaku.clear();
    renderAt(Number(scrubber.value), { triggerDanmaku: true });
  });
  scrubber.addEventListener('change', persistProgress);
  if (scrubPreview && scrubPreviewImg && scrubPreviewTime) {
    scrubber.addEventListener('mousemove', (e) => {
      const rect = scrubber.getBoundingClientRect();
      if (rect.width <= 0) return;
      const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      const hoverSec = Math.round(ratio * duration);
      const fIdx = frameIndexFor(hoverSec);
      if (fIdx >= 0 && frames[fIdx]) {
        scrubPreviewImg.src = frames[fIdx].src;
      }
      scrubPreviewTime.textContent = fmtTime(hoverSec);
      const clampedPx = Math.max(84, Math.min(rect.width - 84, ratio * rect.width));
      scrubPreview.style.left = `${clampedPx}px`;
      scrubPreview.classList.add('visible');
    });
    scrubber.addEventListener('mouseleave', () => {
      scrubPreview.classList.remove('visible');
    });
  }
  speedSelect.addEventListener('change', () => {
    speed = Number(speedSelect.value || 1);
    if (playing) setPlaying(true);
  });
  dmToggle.addEventListener('click', () => {
    danmakuEnabled = !danmakuEnabled;
    dmToggle.classList.toggle('active', danmakuEnabled);
    dmToggle.textContent = danmakuEnabled ? '弹幕 开' : '弹幕 关';
    if (!danmakuEnabled) dmLayer.innerHTML = '';
  });

  document.querySelectorAll('.dm-row[data-time-sec]').forEach((row) => {
    row.addEventListener('click', () => {
      firedDanmaku.clear();
      renderAt(Number(row.dataset.timeSec || 0), { triggerDanmaku: true });
    });
  });

  renderAt(currentSec);

  // Send Danmaku
  const dmForm = document.getElementById('danmaku-form');
  const dmListBox = document.getElementById('dm-table-wrap');
  if (dmForm) {
    dmForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const input = dmForm.querySelector('input[name="text"]');
      const color = dmForm.querySelector('select[name="color"]').value;
      const text = (input.value || '').trim();
      if (!text) return;
      const res = await fetch(`/api/video/${encodeURIComponent(bvid)}/danmaku`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, color, time_sec: currentSec }),
      });
      const data = await res.json();
      if (data.ok) {
        input.value = '';
        danmakuList.push(data.danmaku);
        spawnDanmaku(data.danmaku);
        const cntEl = document.getElementById('dm-count-label');
        if (cntEl) cntEl.textContent = `${data.danmaku_count} 条弹幕`;
        if (dmListBox) {
          const row = document.createElement('div');
          row.className = 'dm-row';
          row.dataset.timeSec = String(data.danmaku.time_sec);
          row.innerHTML = `<span class="t">${fmtTime(data.danmaku.time_sec)}</span><span class="txt"></span>`;
          row.querySelector('.txt').textContent = data.danmaku.text;
          row.addEventListener('click', () => renderAt(data.danmaku.time_sec, { triggerDanmaku: true }));
          dmListBox.prepend(row);
        }
      }
    });
  }

  // 三连 & Follow Actions
  const toastEl = document.getElementById('action-toast');
  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    setTimeout(() => { if (toastEl.textContent === msg) toastEl.textContent = ''; }, 2800);
  }
  document.querySelectorAll('[data-video-action]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const action = btn.dataset.videoAction;
      const res = await fetch(`/api/video/${encodeURIComponent(bvid)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      });
      const data = await res.json();
      if (!data.ok) { showToast(data.error || '操作失败'); return; }
      const v = data.video;
      const syncBtn = (act, active, countText) => {
        const el = document.querySelector(`[data-video-action="${act}"]`);
        if (!el) return;
        el.classList.toggle('active', Boolean(active));
        const span = el.querySelector('.cnt');
        if (span && countText !== undefined) span.textContent = String(countText);
      };
      syncBtn('like', v.is_liked, v.likes);
      syncBtn('coin', v.is_coined, v.coins);
      syncBtn('favorite', v.is_favorited, v.favorites);
      syncBtn('watch_later', v.is_watch_later);
      syncBtn('share', false, v.shares);
      const followBtn = document.querySelector('[data-video-action="follow"]');
      if (followBtn) {
        followBtn.classList.toggle('active', Boolean(v.is_followed));
        followBtn.textContent = v.is_followed ? '已关注' : '+ 关注';
      }
      const coinPill = document.getElementById('nav-coin-count');
      if (coinPill && data.coins_left !== undefined) coinPill.textContent = String(data.coins_left);
      const labels = { like: v.is_liked ? '已点赞' : '已取消点赞', coin: data.already_coined ? '已经投过币啦' : '投币 +1 成功（硬币 -1）', favorite: v.is_favorited ? '已加入收藏夹' : '已移出收藏夹', watch_later: v.is_watch_later ? '已加入稍后再看' : '已移出稍后再看', share: '已复制本地视频链接', follow: v.is_followed ? '关注成功' : '已取消关注' };
      showToast(labels[action] || '操作成功');
    });
  });

  // Post Comment
  const commentForm = document.getElementById('comment-form');
  const commentList = document.getElementById('comment-list');
  if (commentForm && commentList) {
    commentForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const ta = commentForm.querySelector('textarea[name="content"]');
      const content = (ta.value || '').trim();
      if (!content) return;
      const res = await fetch(`/api/video/${encodeURIComponent(bvid)}/comments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
      });
      const data = await res.json();
      if (data.ok) {
        ta.value = '';
        const c = data.comment;
        const item = document.createElement('article');
        item.className = 'comment-item';
        item.innerHTML = `<div class="comment-author"></div><p class="comment-body"></p><div class="comment-foot"><span>${c.created_str}</span><button type="button" class="comment-like-btn" data-comment-like="${c.id}">👍 <span class="cnt">0</span></button></div>`;
        item.querySelector('.comment-author').textContent = c.author;
        item.querySelector('.comment-body').textContent = c.content;
        item.querySelector('[data-comment-like]').addEventListener('click', handleCommentLike);
        commentList.prepend(item);
        const totalEl = document.getElementById('comment-total');
        if (totalEl) totalEl.textContent = String(Number(totalEl.textContent || 0) + 1);
      }
    });
  }

  async function handleCommentLike(e) {
    const btn = e.currentTarget;
    const cid = btn.dataset.commentLike;
    const res = await fetch(`/api/comments/${encodeURIComponent(cid)}/like`, { method: 'POST' });
    const data = await res.json();
    if (data.ok) {
      btn.classList.toggle('active', Boolean(data.comment.is_liked));
      btn.querySelector('.cnt').textContent = String(data.comment.likes);
    }
  }
  document.querySelectorAll('[data-comment-like]').forEach((b) => b.addEventListener('click', handleCommentLike));
})();
