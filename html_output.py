"""Generate a self-contained interactive HTML crossword page."""

import json
from grid import Grid
from numbering import NumberedClue


def generate_html(grid: Grid, clues: list[NumberedClue],
                  cell_numbers: dict[tuple[int, int], int],
                  definitions: dict[str, str]) -> str:
    """Return a complete HTML string for an interactive crossword."""

    N = grid.size

    # Build data structures for JS
    black = [[grid.black[r][c] for c in range(N)] for r in range(N)]
    solution = [[grid.letters[r][c] if not grid.black[r][c] else ''
                 for c in range(N)] for r in range(N)]
    numbers = {f'{r},{c}': n for (r, c), n in cell_numbers.items()}

    h_clues = [c for c in clues if c.direction == 'H']
    v_clues = [c for c in clues if c.direction == 'V']

    def clue_to_dict(c: NumberedClue) -> dict:
        return {
            'number': c.number,
            'word': c.word,
            'definition': definitions.get(c.word, '(pas de définition)'),
        }

    defs_data = {
        'horizontal': [clue_to_dict(c) for c in h_clues],
        'vertical': [clue_to_dict(c) for c in v_clues],
    }

    js_data = (
        f'const SIZE = {N};\n'
        f'const BLACK = {json.dumps(black)};\n'
        f'const SOLUTION = {json.dumps(solution)};\n'
        f'const NUMBERS = {json.dumps(numbers)};\n'
        f'const DEFS = {json.dumps(defs_data, ensure_ascii=False)};\n'
    )

    return HTML_TEMPLATE.replace('/* __JS_DATA__ */', js_data)


HTML_TEMPLATE = r'''<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Mots Croisés</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: #f5f0eb;
    color: #2c2c2c;
    padding: 20px;
    display: flex;
    flex-direction: column;
    align-items: center;
  }
  h1 {
    font-size: 1.6em;
    margin-bottom: 20px;
    letter-spacing: 0.05em;
  }
  .grid-container { margin-bottom: 24px; }
  table.grid {
    border-collapse: collapse;
    border: 2.5px solid #1a1a1a;
  }
  table.grid td {
    width: 44px;
    height: 44px;
    border: 1px solid #555;
    position: relative;
    padding: 0;
  }
  table.grid td.black {
    background: #1a1a1a;
  }
  table.grid td .clue-num {
    position: absolute;
    top: 1px;
    left: 2px;
    font-size: 10px;
    font-weight: 700;
    color: #444;
    pointer-events: none;
    z-index: 1;
  }
  table.grid td input {
    width: 100%;
    height: 100%;
    border: none;
    background: transparent;
    text-align: center;
    font-size: 22px;
    font-weight: 600;
    text-transform: uppercase;
    outline: none;
    caret-color: #b44;
  }
  table.grid td input:focus {
    background: #e8e0f8;
  }

  .controls {
    margin-bottom: 24px;
  }
  .controls button {
    background: #3a3a8a;
    color: #fff;
    border: none;
    padding: 10px 22px;
    border-radius: 6px;
    font-size: 0.95em;
    cursor: pointer;
    user-select: none;
    -webkit-user-select: none;
  }
  .controls button:hover { background: #4e4ea8; }
  .controls button:active { background: #6464c0; }

  .definitions {
    display: flex;
    gap: 40px;
    max-width: 900px;
    width: 100%;
    flex-wrap: wrap;
  }
  .def-column {
    flex: 1;
    min-width: 280px;
  }
  .def-column h2 {
    font-size: 1.1em;
    margin-bottom: 12px;
    border-bottom: 2px solid #3a3a8a;
    padding-bottom: 4px;
  }
  .clue-row {
    margin-bottom: 10px;
    line-height: 1.5;
  }
  .clue-row .num {
    font-weight: 700;
    color: #3a3a8a;
    margin-right: 4px;
  }
  .clue-row .answer {
    display: none;
    font-weight: 700;
    color: #2a7a2a;
    margin-left: 6px;
  }
  .clue-row .answer.visible {
    display: inline;
  }
  .clue-row button.reveal {
    background: #eee;
    border: 1px solid #bbb;
    padding: 2px 10px;
    border-radius: 4px;
    font-size: 0.82em;
    cursor: pointer;
    margin-left: 6px;
  }
  .clue-row button.reveal:hover { background: #ddd; }
  .clue-row button.reveal.active { background: #c4e8c4; border-color: #6a6; }

  @media (max-width: 600px) {
    table.grid td { width: 34px; height: 34px; }
    table.grid td input { font-size: 17px; }
    table.grid td .clue-num { font-size: 8px; }
    .definitions { flex-direction: column; gap: 20px; }
  }
</style>
</head>
<body>

<h1>Mots Croisés</h1>

<div class="grid-container">
  <table class="grid" id="grid"></table>
</div>

<div class="controls">
  <button id="show-btn">Maintenir pour voir la solution</button>
</div>

<div class="definitions">
  <div class="def-column" id="def-h">
    <h2>Horizontalement →</h2>
  </div>
  <div class="def-column" id="def-v">
    <h2>Verticalement ↓</h2>
  </div>
</div>

<script>
/* __JS_DATA__ */

// Build grid
const table = document.getElementById('grid');
const inputs = [];

for (let r = 0; r < SIZE; r++) {
  const tr = document.createElement('tr');
  inputs[r] = [];
  for (let c = 0; c < SIZE; c++) {
    const td = document.createElement('td');
    if (BLACK[r][c]) {
      td.className = 'black';
      inputs[r][c] = null;
    } else {
      const num = NUMBERS[r + ',' + c];
      if (num !== undefined) {
        const span = document.createElement('span');
        span.className = 'clue-num';
        span.textContent = num;
        td.appendChild(span);
      }
      const inp = document.createElement('input');
      inp.type = 'text';
      inp.maxLength = 1;
      inp.autocomplete = 'off';
      inp.setAttribute('autocorrect', 'off');
      inp.setAttribute('spellcheck', 'false');
      // Replace existing letter on new input
      inp.addEventListener('keydown', function(e) {
        if (e.key.length === 1 && /[a-zA-Z]/.test(e.key)) {
          this.value = '';  // clear so input event writes the new letter
        }
        // Arrow key navigation
        if (e.key === 'ArrowRight') { e.preventDefault(); moveFocus(r, c, 0, 1); }
        if (e.key === 'ArrowLeft')  { e.preventDefault(); moveFocus(r, c, 0, -1); }
        if (e.key === 'ArrowDown')  { e.preventDefault(); moveFocus(r, c, 1, 0); }
        if (e.key === 'ArrowUp')    { e.preventDefault(); moveFocus(r, c, -1, 0); }
        // Backspace: clear current or retreat
        if (e.key === 'Backspace') {
          if (this.value) {
            this.value = '';
            e.preventDefault();
            checkGrid();
          } else {
            e.preventDefault();
            retreatFocus(r, c);
          }
        }
      });
      inp.addEventListener('input', function() {
        this.value = this.value.toUpperCase().replace(/[^A-Z]/g, '');
        if (this.value) {
          advanceFocus(r, c);
          checkGrid();
        }
      });
      td.appendChild(inp);
      inputs[r][c] = inp;
    }
    tr.appendChild(td);
  }
  table.appendChild(tr);
}

// Arrow key movement: skip black cells, wrap at edges
function moveFocus(r, c, dr, dc) {
  let nr = r + dr, nc = c + dc;
  while (nr >= 0 && nr < SIZE && nc >= 0 && nc < SIZE) {
    if (inputs[nr][nc]) { inputs[nr][nc].focus(); return; }
    nr += dr;
    nc += dc;
  }
}

function advanceFocus(r, c) {
  // Try right first, then down
  for (let nc = c + 1; nc < SIZE; nc++) {
    if (inputs[r][nc]) { inputs[r][nc].focus(); return; }
    if (BLACK[r][nc]) break;
  }
  // Next row
  for (let nr = r + 1; nr < SIZE; nr++) {
    for (let nc = 0; nc < SIZE; nc++) {
      if (inputs[nr][nc] && !inputs[nr][nc].value) { inputs[nr][nc].focus(); return; }
    }
  }
}

function retreatFocus(r, c) {
  for (let nc = c - 1; nc >= 0; nc--) {
    if (inputs[r][nc]) { inputs[r][nc].focus(); return; }
    if (BLACK[r][nc]) break;
  }
}

// Show solution while pressed
const btn = document.getElementById('show-btn');
let saved = null;

function showSolution() {
  saved = [];
  for (let r = 0; r < SIZE; r++) {
    saved[r] = [];
    for (let c = 0; c < SIZE; c++) {
      if (inputs[r][c]) {
        saved[r][c] = inputs[r][c].value;
        inputs[r][c].value = SOLUTION[r][c];
        inputs[r][c].style.color = '#3a3a8a';
        inputs[r][c].readOnly = true;
      }
    }
  }
}

function hideSolution() {
  if (!saved) return;
  for (let r = 0; r < SIZE; r++) {
    for (let c = 0; c < SIZE; c++) {
      if (inputs[r][c]) {
        inputs[r][c].value = saved[r][c];
        inputs[r][c].style.color = '';
        inputs[r][c].readOnly = false;
      }
    }
  }
  saved = null;
}

btn.addEventListener('mousedown', showSolution);
btn.addEventListener('mouseup', hideSolution);
btn.addEventListener('mouseleave', hideSolution);
btn.addEventListener('touchstart', function(e) { e.preventDefault(); showSolution(); });
btn.addEventListener('touchend', hideSolution);
btn.addEventListener('touchcancel', hideSolution);

// Build definitions
function buildDefs(containerId, clueList) {
  const container = document.getElementById(containerId);
  for (const clue of clueList) {
    const div = document.createElement('div');
    div.className = 'clue-row';

    const numSpan = document.createElement('span');
    numSpan.className = 'num';
    numSpan.textContent = clue.number + '.';
    div.appendChild(numSpan);

    const defText = document.createTextNode(' ' + clue.definition + ' ');
    div.appendChild(defText);

    const answer = document.createElement('span');
    answer.className = 'answer';
    answer.textContent = clue.word;

    const revealBtn = document.createElement('button');
    revealBtn.className = 'reveal';
    revealBtn.textContent = 'Révéler';
    revealBtn.addEventListener('click', function() {
      const visible = answer.classList.toggle('visible');
      this.textContent = visible ? 'Masquer' : 'Révéler';
      this.classList.toggle('active', visible);
    });

    div.appendChild(revealBtn);
    div.appendChild(answer);
    container.appendChild(div);
  }
}

buildDefs('def-h', DEFS.horizontal);
buildDefs('def-v', DEFS.vertical);

// ── Grid completion check & confetti ────────────────────────
let won = false;

function checkGrid() {
  if (won) return;
  for (let r = 0; r < SIZE; r++) {
    for (let c = 0; c < SIZE; c++) {
      if (!BLACK[r][c] && (!inputs[r][c].value || inputs[r][c].value !== SOLUTION[r][c])) {
        return;
      }
    }
  }
  // All correct!
  won = true;
  // Lock inputs and color them green
  for (let r = 0; r < SIZE; r++) {
    for (let c = 0; c < SIZE; c++) {
      if (inputs[r][c]) {
        inputs[r][c].readOnly = true;
        inputs[r][c].style.color = '#2a7a2a';
        inputs[r][c].style.background = '#d4f5d4';
      }
    }
  }
  launchConfetti();
}

function launchConfetti() {
  const canvas = document.createElement('canvas');
  canvas.id = 'confetti-canvas';
  canvas.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;pointer-events:none;z-index:9999';
  document.body.appendChild(canvas);
  const ctx = canvas.getContext('2d');
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;

  const colors = ['#ff6b6b','#ffd93d','#6bcb77','#4d96ff','#ff6eb4','#a66cff','#ff9a3c'];
  const pieces = [];
  for (let i = 0; i < 200; i++) {
    pieces.push({
      x: Math.random() * canvas.width,
      y: Math.random() * canvas.height - canvas.height,
      w: Math.random() * 10 + 5,
      h: Math.random() * 6 + 3,
      color: colors[Math.floor(Math.random() * colors.length)],
      vx: (Math.random() - 0.5) * 4,
      vy: Math.random() * 3 + 2,
      rot: Math.random() * Math.PI * 2,
      vr: (Math.random() - 0.5) * 0.2,
      opacity: 1,
    });
  }

  let frame = 0;
  const maxFrames = 300;

  function animate() {
    frame++;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (const p of pieces) {
      p.x += p.vx;
      p.y += p.vy;
      p.vy += 0.04; // gravity
      p.rot += p.vr;
      if (frame > maxFrames * 0.7) {
        p.opacity = Math.max(0, p.opacity - 0.015);
      }
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.globalAlpha = p.opacity;
      ctx.fillStyle = p.color;
      ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
      ctx.restore();
    }
    if (frame < maxFrames) {
      requestAnimationFrame(animate);
    } else {
      canvas.remove();
    }
  }
  requestAnimationFrame(animate);
}
</script>
</body>
</html>
'''
