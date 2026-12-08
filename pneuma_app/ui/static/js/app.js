// Entry point: top bar, pipeline stepper, tools, status bar, keyboard shortcuts.
import { S, on, emit, cmd, refresh, select, toast, fmt } from './state.js';
import { render as render2d, fitView, finishAirbeam, cancelTool, hasDraft } from './view2d.js';
import { frameAll } from './view3d.js';
import './panels.js';

const $ = id => document.getElementById(id);

// ---------------------------------------------------------------- tools
const TOOLS = [
  ['select', '↖', 'Select', 'V'], ['airbeam', '⌒', 'Airbeam', 'B'], ['flap', '▦', 'Flap', 'F'],
  ['valve', '⧓', 'Valve', 'L'], ['pump', '⊕', 'Pump', 'P'],
];
function renderTools() {
  $('tools').replaceChildren(...TOOLS.map(([id, ico, name, key]) => {
    const b = document.createElement('button');
    b.className = S.tool === id ? 'on' : ''; b.title = `${name} (${key})`; b.dataset.tool = id;
    b.innerHTML = `<span class="ico">${ico}</span>${name}<span class="key">${key}</span>`;
    b.onclick = () => setTool(id);
    return b;
  }));
  $('st-tool').textContent = `tool: ${S.tool}`;
}
function setTool(t) {
  S.tool = t;
  if (t !== 'select' && S.tab2d !== 'plan') { S.tab2d = 'plan'; emit('tab2d'); }
  renderTools(); emit('tool');
}

// ---------------------------------------------------------------- pipeline stepper
const STEPS = [['design', 'Design'], ['inflate', 'Inflate'], ['analyze', 'Analyze'], ['pattern', 'Pattern'], ['export', 'Export']];
const hasErrors = () => S.issues.some(i => i.severity === 'error');
function renderStepper() {
  $('stepper').replaceChildren(...STEPS.map(([id, name], i) => {
    const b = document.createElement('button');
    const blocked = id !== 'design' && hasErrors();
    b.className = (S.step === id ? 'on' : '') + (blocked ? ' blocked' : '');
    b.innerHTML = `<span class="n">${i + 1}</span>${name}`;
    b.title = blocked ? 'Fix the errors in the design first (see the issues button, bottom right)' : '';
    b.onclick = () => goStep(id);
    return b;
  }));
}
async function goStep(id) {
  if (id !== 'design' && hasErrors()) { toast('The design has errors: fix them before moving on'); showIssues(true); return; }
  S.step = id;
  if (id === 'design') { await simAction('pause'); S.map = 'fabric'; S.tab2d = 'plan'; }
  if (id === 'inflate') { await simAction('run'); S.map = 'fill'; S.tab2d = 'plan'; }
  if (id === 'analyze') { if (!S.running) await simAction('inflate_all'); S.map = 'tension'; }
  if (id === 'pattern') { S.tab2d = 'pattern'; fitView(); }
  if (id === 'export') showExport();
  if (id !== 'design' && S.tool !== 'select') setTool('select');
  emit('map'); emit('tab2d'); renderStepper();
}

// ---------------------------------------------------------------- simulation controls
async function simAction(action, extra = {}) {
  const r = await cmd('sim', { action, ...extra });
  if (r) S.running = r.running;
  renderSimButtons();
}
function renderSimButtons() {
  $('sim-run').textContent = S.running ? '❚❚ Pause' : '▶ Inflate';
  $('sim-run').classList.toggle('on', S.running);
}
$('sim-run').onclick = () => simAction(S.running ? 'pause' : 'run');
$('sim-eq').onclick = () => simAction('inflate_all');
$('sim-tier').onchange = e => simAction('tier', { tier: e.target.value });
$('sim-step').onclick = () => simAction('step');
$('sim-reset').onclick = () => simAction('reset');

// ---------------------------------------------------------------- menus
$('menu-new').replaceChildren(...['empty', ...S.templates.length ? S.templates : ['balloon', 'multi_chamber_arch', 'drop_stitch_raft', 'curved_canopy']].map(t => {
  const b = document.createElement('button');
  b.textContent = { empty: 'Empty design', balloon: 'Balloon', multi_chamber_arch: 'Multi-chamber arch (3 beams + 2 flaps)',
                    drop_stitch_raft: 'Drop-stitch raft (4 cells)', curved_canopy: 'Curved canopy (advanced shapes)' }[t] ?? t;
  b.onclick = async () => { await cmd('new', { template: t }); await simAction('reset'); select(null); fitView(); render2d(); setTimeout(frameAll, 300); };
  return b;
}));
$('btn-undo').onclick = () => cmd('undo');
$('btn-redo').onclick = () => cmd('redo');
$('btn-save').onclick = saveDesign;
$('btn-open').onclick = () => $('file-open').click();
$('file-open').onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  try { await cmd('load_design', { design: JSON.parse(await f.text()) }); fitView(); render2d(); toast(`Opened ${f.name}`, true); }
  catch { toast('Not a valid JSON file'); }
  e.target.value = '';
};
function download(name, text, type) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function saveDesign() { download('design.pneuma.json', JSON.stringify(S.design, null, 2), 'application/json'); }

function modal(html) { $('modal-body').innerHTML = html; $('modal').hidden = false; }
$('modal').addEventListener('click', e => { if (e.target.id === 'modal' || e.target.dataset.close !== undefined) $('modal').hidden = true; });

function showExport() {
  modal(`<h3>Export</h3>
    <p class="note">P0 export of the prototype. Mesh export (OBJ/glTF with strain and pressure) comes with the app core (A09.9).</p>
    <div class="btnrow">
      <button id="ex-design">Design (.json)</button>
      <button id="ex-pattern">Pattern sheet (.svg, 1 unit = 1 m)</button>
      <button disabled title="A09.9">Inflated mesh (.obj)</button>
      <button data-close>Close</button>
    </div>`);
  $('ex-design').onclick = saveDesign;
  $('ex-pattern').onclick = () => {
    const prev = S.tab2d; S.tab2d = 'pattern'; render2d();
    const svg = $('svg2d').cloneNode(true); svg.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    const css = `<style>.piece{fill:none;stroke:#000;stroke-width:.002}.seamline{fill:none;stroke:#555;stroke-width:.0015;stroke-dasharray:.01 .005}
      .grain,.notch{stroke:#000;stroke-width:.0015}.label,.dim{fill:#000;font-family:sans-serif}line[class^=grid],line[class^=axis]{display:none}</style>`;
    svg.insertAdjacentHTML('afterbegin', css);
    download('pattern.svg', svg.outerHTML, 'image/svg+xml');
    S.tab2d = prev; render2d();
  };
}

function renderAdvanced() { $('btn-advanced').classList.toggle('on', S.advanced); document.body.classList.toggle('advanced', S.advanced); }
$('btn-advanced').onclick = () => { S.advanced = !S.advanced; localStorage.setItem('pneuma.advanced', S.advanced ? '1' : '0'); renderAdvanced(); emit('advanced'); };
renderAdvanced();

$('btn-doctor').onclick = async () => {
  const st = await (await fetch('/api/state')).json(); const b = st.backend || {};
  const real = b.kind === 'real';
  modal(`<h3>Doctor</h3>
  <table>
    <tr><td>Backend</td><td><b>${real ? 'pneuma core · vbd-warp' : 'fake'}</b> ${real ? '' : '(kinematic, no physics)'}</td></tr>
    ${real ? `<tr><td>Device</td><td>${b.device ?? 'not started yet (starts with the first Inflate / Equilibrium)'}</td></tr>
    <tr><td>Quality tier</td><td>${b.tier}</td></tr>
    <tr><td>Solver state</td><td>${b.phase} ${b.message ? '· ' + b.message : ''}</td></tr>` :
    `<tr><td>Why</td><td>${b.message || 'started with --backend fake'}</td></tr>`}
    <tr><td>Session / commands</td><td>local adapter in <code>pneuma_app/ui/model.py</code>, translated to the core by <code>bridge.py</code></td></tr>
    <tr><td>Commands</td><td style="font-family:var(--mono);font-size:10px">${S.commands?.join(' ') ?? ''}</td></tr>
  </table><div class="btnrow"><button data-close>Close</button></div>`);
};

// ---------------------------------------------------------------- status & issues
function renderStatus() {
  const t = S.telemetry; const b = $('st-issues');
  const e = S.issues.filter(i => i.severity === 'error').length, w = S.issues.length - e;
  b.textContent = e || w ? `${e} errors · ${w} warnings` : 'design valid';
  b.className = 'issues-btn' + (e ? ' err' : w ? ' warn' : '');
  const ss = S.simStatus || {};
  $('st-backend').textContent = S.fake ? 'backend: fake' : `backend: ${ss.backend ?? 'vbd-warp'}${ss.device ? ' · ' + ss.device : ''} · ${ss.tier ?? ''}`;
  $('st-time').textContent = `t ${fmt(t['sim.t'] ?? 0, 2)} s · ${ss.phase ?? (S.running ? 'running' : 'paused')}`;
  $('st-fps').textContent = S.fake ? `sim ${fmt(t['sim.fps'] ?? 0, 0)} Hz · ${fmt(t['sim.ms'] ?? 0, 2)} ms · view ${fmt(S.uiFps ?? 0, 0)} fps`
    : S.running && ss.phase === 'running' ? `${fmt(t['sim.ms'] ?? 0, 1)} ms per 1/60 s frame (${fmt((t['sim.fps'] ?? 0) / 60, 2)}× real time) · view ${fmt(S.uiFps ?? 0, 0)} fps`
    : `view ${fmt(S.uiFps ?? 0, 0)} fps`;
  renderSimButtons();
  const badge = $('simbadge'); const busy = ['compiling', 'preparing', 'equilibrium'].includes(ss.phase);
  badge.className = S.fake ? 'fake' : ss.phase === 'error' ? 'error' : busy ? 'busy' : '';
  $('simbadge-text').textContent = S.fake ? 'fake backend · shapes are illustrative'
    : `${ss.phase ?? ''}${ss.message ? ' · ' + ss.message : ''}`;
  const prog = $('simprog'); prog.hidden = ss.progress == null;
  if (ss.progress != null) prog.firstElementChild.style.width = `${Math.round(ss.progress * 100)}%`;
  if (ss.tier && document.activeElement !== $('sim-tier')) $('sim-tier').value = ss.tier;
  $('sim-tier').hidden = !!S.fake;
}
function showIssues(force) {
  const pop = $('issues-pop');
  if (!force && !pop.hidden) { pop.hidden = true; return; }
  pop.replaceChildren();
  if (!S.issues.length) pop.textContent = 'No issues.';
  for (const i of S.issues) {
    const d = document.createElement('div'); d.className = 'iss';
    d.innerHTML = `<span class="code ${i.severity}">${i.code}</span>${i.message}`;
    d.onclick = () => { if (i.refs[0]) select(i.refs[0]); };
    pop.append(d);
  }
  pop.hidden = false;
}
$('st-issues').onclick = () => showIssues(false);

// ---------------------------------------------------------------- splitter
{
  let drag = false;
  $('splitter').addEventListener('pointerdown', e => { drag = true; e.target.setPointerCapture(e.pointerId); });
  $('splitter').addEventListener('pointermove', e => {
    if (!drag) return; const r = $('views').getBoundingClientRect();
    const pct = Math.min(80, Math.max(20, (e.clientX - r.left) / r.width * 100));
    $('views').style.setProperty('--split', pct + '%');
  });
  $('splitter').addEventListener('pointerup', () => { drag = false; });
}

// ---------------------------------------------------------------- keyboard
window.addEventListener('keydown', async e => {
  if (e.target.matches('input, select, textarea')) return;
  const k = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); cmd(e.shiftKey ? 'redo' : 'undo'); return; }
  if ((e.ctrlKey || e.metaKey) && k === 'y') { e.preventDefault(); cmd('redo'); return; }
  if ((e.ctrlKey || e.metaKey) && k === 's') { e.preventDefault(); saveDesign(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (k === 'escape') { if (hasDraft()) cancelTool(); else if (S.tool !== 'select') setTool('select'); else select(null); $('modal').hidden = true; return; }
  if (k === 'enter' && S.tool === 'airbeam') { finishAirbeam(); return; }
  if ((k === 'delete' || k === 'backspace') && S.sel) { const r = await cmd('delete', { ref: S.sel }); if (r) select(null); return; }
  if (k === ' ') { e.preventDefault(); simAction(S.running ? 'pause' : 'run'); return; }
  if (k === 'home') { fitView(); render2d(); frameAll(); return; }
  const tool = TOOLS.find(t => t[3].toLowerCase() === k); if (tool) setTool(tool[0]);
  const step = Number(k); if (step >= 1 && step <= 5) goStep(STEPS[step - 1][0]);
});

on('design', () => { renderStepper(); renderStatus(); });
on('frame', renderStatus);

// ---------------------------------------------------------------- boot
(async () => {
  const st = await (await fetch('/api/state')).json(); S.commands = st.commands;
  await refresh();
  renderTools(); renderStepper(); fitView(); render2d();
  $('sim-run').textContent = S.running ? '❚❚ Pause' : '▶ Inflate';
  setTimeout(frameAll, 400);
  window.__pneuma = { S, cmd, select, setTool, goStep, simAction, emit };   // for automated UI tests
})();
