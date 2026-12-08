// Shared UI state, event bus and the command client.
// The UI never mutates the design locally: every edit is a JSON command sent to
// the server (A09 command layer stand-in); the reply carries the new revision.

export const S = {
  design: null, rev: -1, issues: [], presets: {}, templates: [], controls: {},
  sel: null,          // selected entity ref, e.g. "ribs/beam1"
  tool: 'select',     // select | airbeam | flap | valve | pump
  step: 'design',     // pipeline step
  tab2d: 'plan',      // plan | pattern
  map: 'fabric',      // fabric | tension | fill
  running: false,
  telemetry: {},
  advanced: localStorage.getItem('pneuma.advanced') === '1',
};

const listeners = {};
export function on(evt, cb) { (listeners[evt] ||= []).push(cb); }
export function emit(evt, ...a) { (listeners[evt] || []).forEach(cb => cb(...a)); }

export async function refresh() {
  const r = await fetch('/api/state');
  const st = await r.json();
  Object.assign(S, { design: st.design, rev: st.rev, issues: st.issues, presets: st.presets,
                     templates: st.templates, controls: st.controls, running: st.running });
  if (S.sel && !entity(S.sel)) S.sel = null;
  emit('design');
}

export async function cmd(name, args = {}, { quiet = false } = {}) {
  const r = await fetch('/api/command', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                          body: JSON.stringify({ cmd: name, args }) });
  const out = await r.json();
  if (!out.ok) { if (!quiet) toast(`${out.code}: ${out.error}`); return null; }
  if (name !== 'set_controls' && name !== 'sim') await refresh();
  return out.result;
}

export function select(ref) { S.sel = ref; emit('select'); }

export function entity(ref) {
  if (!ref || !S.design) return null;
  const [sec, id] = ref.split('/');
  return S.design[sec]?.[id] ?? null;
}

let toastTimer = null;
export function toast(msg, ok = false) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.className = ok ? 'ok' : ''; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
}

// Stable colours per chamber (airbeams inherit the colour of their chamber).
const PALETTE = ['#4cc9b0', '#f08a5d', '#7aa2f7', '#e0c95a', '#c77dde', '#6fcf6f', '#ef6f8f', '#5ad1e0'];
export function chamberColor(cid) {
  const ids = Object.keys(S.design?.chambers ?? {});
  const i = Math.max(0, ids.indexOf(cid));
  return PALETTE[i % PALETTE.length];
}
export function entityColor(ref) {
  const e = entity(ref);
  if (!e) return '#888';
  if (ref.startsWith('ribs/')) return chamberColor(e.chamber_id);
  if (ref.startsWith('chambers/')) return chamberColor(ref.split('/')[1]);
  if (ref.startsWith('flaps/')) return '#c9cfd6';
  return '#9aa3ad';
}

// Unit helpers: stored SI, displayed in comfortable units (A10.3).
export const UNITS = {
  Pa:   { show: 'kPa', k: 1e-3 }, Nm: { show: 'kN/m', k: 1e-3 }, m: { show: 'cm', k: 100 },
  kgm2: { show: 'g/m²', k: 1000 }, rad: { show: '°', k: 180 / Math.PI }, frac: { show: '%', k: 100 },
  N: { show: 'mN', k: 1000 }, none: { show: '', k: 1 }, K: { show: 'K', k: 1 }, m2: { show: 'mm²', k: 1e6 },
};

export const fmt = (v, d = 2) => (v == null || Number.isNaN(v)) ? '—' : Number(v).toFixed(d);
