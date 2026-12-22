(() => {
  const board = document.querySelector('.orchard canvas');
  if (!board) return;
  const pen = board.getContext('2d');
  const play = document.querySelector('#play');
  const status = document.querySelector('.orchard output');
  const lanes = [996, 420, 1120, 660, 860, 310, 1040, 520, 760];
  let bagX = 56;
  let points = 0;
  let lives = 3;
  let running = false;
  let elapsed = 0;
  let last = 0;
  let drops = [];
  let next = 0;

  const scoreText = () => String(points).padStart(4, '0');

  function drawBridge() {
    pen.fillStyle = '#f08e8d';
    const deckY = 534;
    const baseY = 578;
    const towers = [78, 232, 386, 540];
    // Left approach deck & catenary from left edge to first tower
    pen.beginPath();
    pen.moveTo(0, 524);
    pen.quadraticCurveTo(44, 514, towers[0], 456);
    pen.lineTo(towers[0] + 10, 456);
    pen.lineTo(towers[0] + 10, deckY);
    pen.lineTo(0, deckY);
    pen.closePath();
    pen.fill();
    // Three suspension spans between towers
    for (let i = 0; i < towers.length - 1; i++) {
      const x1 = towers[i];
      const x2 = towers[i + 1];
      const mid = (x1 + x2) / 2;
      pen.beginPath();
      pen.moveTo(x1, 456);
      pen.quadraticCurveTo(mid, 548, x2, 456);
      pen.lineTo(x2, deckY);
      pen.lineTo(x1, deckY);
      pen.closePath();
      pen.fill();
    }
    // Right ramp after last tower
    pen.beginPath();
    pen.moveTo(towers[3], 456);
    pen.quadraticCurveTo(576, 524, 620, deckY);
    pen.lineTo(towers[3], deckY);
    pen.closePath();
    pen.fill();
    // Horizontal roadway deck bar
    pen.fillRect(0, deckY - 6, 620, 12);
    // Vertical pillars down to ground
    for (const tx of towers) {
      pen.fillRect(tx - 6, deckY, 12, baseY - deckY);
    }
  }

  function drawBag(x) {
    const y = 516;
    const w = 112;
    const h = 150;
    // Paper bag handles
    pen.strokeStyle = '#e7bb89';
    pen.lineWidth = 7;
    pen.beginPath();
    pen.arc(x + w * 0.38, y + 6, 17, Math.PI, 0);
    pen.stroke();
    pen.beginPath();
    pen.arc(x + w * 0.62, y + 6, 17, Math.PI, 0);
    pen.stroke();
    // Bag body
    pen.fillStyle = '#f2cea2';
    pen.fillRect(x, y + 6, w, h);
    // Top rim highlight
    pen.fillStyle = '#e8bf8d';
    pen.fillRect(x, y + 6, w, 12);
    // Uber Eats green square sticker
    pen.fillStyle = '#4fb348';
    pen.fillRect(x + 34, y + 58, 44, 44);
  }

  function drawPizza(cx, cy, r) {
    pen.save();
    pen.translate(cx, cy);
    // Outer golden crust
    pen.beginPath();
    pen.arc(0, 0, r, 0, Math.PI * 2);
    pen.fillStyle = '#f2942c';
    pen.fill();
    // Inner cheese disc
    pen.beginPath();
    pen.arc(0, 0, r * 0.78, 0, Math.PI * 2);
    pen.fillStyle = '#fde281';
    pen.fill();
    // Pepperoni & toppings
    const peps = [
      [-0.36, -0.22, 0.16, '#da4f42'],
      [0.28, -0.30, 0.15, '#da4f42'],
      [-0.08, 0.24, 0.16, '#da4f42'],
      [0.34, 0.18, 0.14, '#7d4b3a'],
      [-0.32, 0.30, 0.10, '#7d4b3a'],
      [0.04, -0.10, 0.09, '#7d4b3a'],
    ];
    for (const [dx, dy, tr, col] of peps) {
      pen.beginPath();
      pen.arc(dx * r, dy * r, tr * r, 0, Math.PI * 2);
      pen.fillStyle = col;
      pen.fill();
    }
    pen.restore();
  }

  function paint() {
    // Pale pistachio background sky
    pen.fillStyle = '#e8f1d4';
    pen.fillRect(0, 0, 1360, 578);
    // Right-side light gray rounded platform pill
    pen.fillStyle = '#e3e6e8';
    pen.beginPath();
    pen.arc(1204, 548, 30, Math.PI * 0.5, Math.PI * 1.5);
    pen.lineTo(1360, 518);
    pen.lineTo(1360, 578);
    pen.closePath();
    pen.fill();
    // Coral-pink bridge silhouette on the left
    drawBridge();
    // Soft sage green ground bar
    pen.fillStyle = '#bed69c';
    pen.fillRect(0, 578, 1360, 172);
    // Player Uber Eats delivery bag
    drawBag(bagX);
    // Top-left serif score
    pen.fillStyle = '#111111';
    pen.textAlign = 'left';
    pen.font = '400 32px Georgia, "Times New Roman", serif';
    pen.fillText(scoreText(), 10, 38);
    // Top-right 3 round pizza life icons
    for (let i = 0; i < 3; i++) {
      const lx = 1252 + i * 40;
      if (i < lives) {
        drawPizza(lx, 31, 16);
      } else {
        pen.beginPath();
        pen.arc(lx, 31, 15, 0, Math.PI * 2);
        pen.strokeStyle = '#c4cfa8';
        pen.lineWidth = 2;
        pen.stroke();
      }
    }
    // Active falling food items (or iconic idle round pizza figure)
    for (const drop of drops) {
      drawPizza(drop.x, drop.y, 37);
    }
    if (!running && lives) {
      drawPizza(1002, 268, 37);
    }
    if (!lives) {
      pen.fillStyle = '#183c32';
      pen.textAlign = 'center';
      pen.font = '700 44px UberMove, sans-serif';
      pen.fillText('Game over', 680, 290);
    }
  }

  function announce() {
    status.value = `${scoreText()} · ${lives} ${lives === 1 ? 'life' : 'lives'}`;
  }

  function start() {
    if (running) return;
    points = 0;
    next = 0;
    elapsed = 0;
    lives = 3;
    drops = [];
    running = true;
    announce();
    play.hidden = true;
    board.focus({ preventScroll: true });
  }

  function frame(now) {
    const dt = last ? Math.min(60, now - last) : 16;
    last = now;
    if (running) {
      elapsed += dt;
      if (elapsed >= next * 1150) {
        drops.push({ x: lanes[next % lanes.length], y: -40 });
        next++;
      }
      for (const drop of drops) {
        drop.y += dt * (0.32 + Math.min(0.2, points / 5000));
      }
      const bagCenter = bagX + 56;
      while (drops.length && drops[0].y >= 540) {
        const drop = drops.shift();
        if (Math.abs(drop.x - bagCenter) < 92) {
          points += 10;
        } else {
          lives--;
        }
        announce();
        if (!lives) {
          running = false;
          play.hidden = false;
          play.textContent = 'Play again';
        }
      }
    }
    paint();
    requestAnimationFrame(frame);
  }

  const move = x => {
    bagX = Math.min(1248, Math.max(0, x));
  };
  play.onclick = start;
  board.onkeydown = event => {
    if (!['ArrowLeft', 'ArrowRight', 'Enter', ' '].includes(event.key)) return;
    event.preventDefault();
    if (!running) start();
    if (event.key.startsWith('Arrow')) {
      move(bagX + (event.key === 'ArrowRight' ? 68 : -68));
    }
  };
  board.onpointerdown = event => {
    start();
    board.setPointerCapture(event.pointerId);
  };
  board.onpointermove = event => {
    if (running) move(event.offsetX * board.width / board.clientWidth - 56);
  };
  requestAnimationFrame(frame);
})();
