/* Bilibili Shared 60fps Ken-Burns Crossfade Motion Video Engine + Cross-Surface Progress Handoff Pill */
(() => {
  class BiliMotionStage {
    constructor(canvas, frames, durationSec) {
      this.canvas = canvas;
      this.ctx = canvas ? canvas.getContext('2d') : null;
      this.frames = Array.isArray(frames) ? frames : [];
      this.duration = Math.max(10, Number(durationSec || 180));
      this.imgs = new Array(this.frames.length).fill(null);
      this.ready = false;
      this.lastTime = 0;

      if (this.canvas && this.ctx && this.frames.length) {
        this._preload();
      }
    }

    _preload() {
      this.frames.forEach((f, idx) => {
        const im = new Image();
        im.onload = () => {
          this.imgs[idx] = im;
          if (!this.ready) {
            this.ready = true;
            this.draw(this.lastTime);
          }
        };
        im.src = f.src;
      });
    }

    _drawCover(im, scale, panX, panY, alpha) {
      const { canvas, ctx } = this;
      const cw = canvas.width;
      const ch = canvas.height;
      const iw = im.naturalWidth || 1280;
      const ih = im.naturalHeight || 720;
      const baseScale = Math.max(cw / iw, ch / ih) * scale;
      const dw = iw * baseScale;
      const dh = ih * baseScale;
      const dx = (cw - dw) * 0.5 + panX * cw * 0.02;
      const dy = (ch - dh) * 0.5 + panY * ch * 0.02;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.drawImage(im, dx, dy, dw, dh);
      ctx.restore();
    }

    draw(timeSec) {
      this.lastTime = timeSec;
      if (!this.canvas || !this.ctx || !this.frames.length) return;
      const rect = this.canvas.getBoundingClientRect();
      const targetW = Math.max(320, Math.round(rect.width * Math.min(window.devicePixelRatio || 1, 1.5)));
      const targetH = Math.max(180, Math.round(rect.height * Math.min(window.devicePixelRatio || 1, 1.5)));
      if (this.canvas.width !== targetW || this.canvas.height !== targetH) {
        this.canvas.width = targetW;
        this.canvas.height = targetH;
      }

      const n = this.frames.length;
      const pos = Math.max(0, Math.min(n - 0.001, (timeSec / this.duration) * n));
      const idxA = Math.floor(pos);
      const idxB = Math.min(n - 1, idxA + 1);
      const frac = pos - idxA;

      const imA = this.imgs[idxA] || this.imgs.find(Boolean);
      if (!imA) return;
      const imB = this.imgs[idxB] || imA;

      this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
      const dir = idxA % 2 === 0 ? 1 : -1;
      const scaleA = 1.0 + frac * 0.048;
      this._drawCover(imA, scaleA, dir * (frac - 0.5), (frac - 0.5) * 0.4, 1);

      // Silky cross-dissolve during final 28% of each keyframe segment
      if (idxB !== idxA && frac > 0.72) {
        const blend = (frac - 0.72) / 0.28;
        const smooth = blend * blend * (3 - 2 * blend);
        this._drawCover(imB, 1.0, -dir * 0.4 * (1 - smooth), 0, smooth);
      }
    }
  }

  function showHandoffPill(container, srcName, timeSec, onJump) {
    if (!container) return;
    let pill = container.querySelector('.bili-handoff-pill');
    if (!pill) {
      pill = document.createElement('div');
      pill.className = 'bili-handoff-pill';
      container.appendChild(pill);
    }
    const s = Math.max(0, Math.floor(timeSec || 0));
    const tStr = `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
    pill.innerHTML = `<span>检测到 ${srcName} 观看到 <strong>${tStr}</strong></span>
      <button type="button" class="bili-ho-btn">立即接力续播</button>
      <button type="button" class="bili-ho-x" aria-label="关闭">×</button>`;
    pill.classList.add('open');
    pill.querySelector('.bili-ho-btn').onclick = (e) => {
      e.stopPropagation();
      pill.classList.remove('open');
      if (onJump) onJump(s);
    };
    pill.querySelector('.bili-ho-x').onclick = (e) => {
      e.stopPropagation();
      pill.classList.remove('open');
    };
    clearTimeout(pill._t);
    pill._t = setTimeout(() => pill.classList.remove('open'), 7500);
  }

  window.BiliMotionStage = BiliMotionStage;
  window.BiliShowHandoff = showHandoffPill;
})();
