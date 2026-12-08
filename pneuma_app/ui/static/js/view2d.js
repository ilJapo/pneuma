// 2D window: Plan (authoring in top view, metres, Z-up design seen from above)
// and Pattern (P0: automatic layout of flat cut pieces, H7 in ui-spec.md).
import { S, on, emit, cmd, select, entity, entityColor, chamberColor, toast } from './state.js';

const NS = 'http://www.w3.org/2000/svg';
const svg = document.getElementById('svg2d');
const hint = document.getElementById('hint2d');
const SNAP = 0.05;            // m, plan snapping grid (Alt disables)
export const SEAM_ALLOWANCE = 0.015; // m, H8: fixed seam allowance for the P0 pattern

export const toolOpts = { radius: 0.12, arch_height: 1.2, fabric: 'tpu-coated-nylon-70d', target: 3000,
                          flap_fabric: 'ripstop-nylon-40d', span: [0.1, 0.9], valve_kind: 'check' };

// --- viewport (pan / zoom), shared by both tabs but remembered per tab -----------------
const vp = { plan: { cx: 0, cy: 0, w: 6 }, pattern: { cx: 2, cy: -1, w: 7 } };
function cur() { return vp[S.tab2d]; }
function applyViewBox() {
  const r = svg.getBoundingClientRect();
  const v = cur(); const h = v.w * (r.height / Math.max(1, r.width));
  svg.setAttribute('viewBox', `${v.cx - v.w / 2} ${-v.cy - h / 2} ${v.w} ${h}`);
}
function toWorld(ev) {
  const pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
  const p = pt.matrixTransform(svg.getScreenCTM().inverse());
  return [p.x, -p.y];
}
const el = (tag, attrs = {}, parent = null) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
};
const P = pts => pts.map(p => `${p[0].toFixed(4)},${(-p[1]).toFixed(4)}`).join(' ');

// --- geometry helpers -------------------------------------------------------------------
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], (a[2] ?? 0) - (b[2] ?? 0));
export function arcLength(pts) { let L = 0; for (let i = 1; i < pts.length; i++) L += dist(pts[i - 1], pts[i]); return L; }
export function resample(pts, n) {
  const seg = []; let tot = 0;
  for (let i = 1; i < pts.length; i++) { seg.push(dist(pts[i - 1], pts[i])); tot += seg.at(-1); }
  const out = []; let i = 0, acc = 0;
  for (let k = 0; k < n; k++) {
    const s = tot * k / (n - 1);
    while (i < seg.length - 1 && acc + seg[i] < s) { acc += seg[i]; i++; }
    const t = seg[i] ? Math.min(1, Math.max(0, (s - acc) / seg[i])) : 0;
    out.push(pts[i].map((v, d) => v + (pts[i + 1][d] - v) * t));
  }
  return out;
}
function spanPts(pts, span, n) {
  const L = arcLength(pts); const full = resample(pts, Math.max(2, Math.ceil(L / 0.02)));
  const m = full.length - 1; const out = [];
  for (let i = 0; i < n; i++) {
    const u = (span[0] + (span[1] - span[0]) * i / (n - 1)) * m;
    const k = Math.min(m - 1, Math.floor(u)); const f = u - k;
    out.push(full[k].map((v, d) => v + (full[k + 1][d] - v) * f));
  }
  return out;
}
function offsetPolyline(pts, r) {          // plan buffer of a polyline with round ends
  const n = pts.length; const L = [], R = [];
  for (let i = 0; i < n; i++) {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
    let tx = b[0] - a[0], ty = b[1] - a[1]; const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
    L.push([pts[i][0] - ty * r, pts[i][1] + tx * r]); R.push([pts[i][0] + ty * r, pts[i][1] - tx * r]);
  }
  const cap = (c, from, sign) => {
    const out = []; const a0 = Math.atan2(from[1] - c[1], from[0] - c[0]);
    for (let k = 1; k < 8; k++) { const a = a0 + sign * Math.PI * k / 8; out.push([c[0] + r * Math.cos(a), c[1] + r * Math.sin(a)]); }
    return out;
  };
  return [...L, ...cap(pts[n - 1], L[n - 1], -1), ...R.reverse(), ...cap(pts[0], R.at(-1), -1)];
}
function distToPolyline(p, pts) {
  let best = Infinity;
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1], b = pts[i]; const dx = b[0] - a[0], dy = b[1] - a[1];
    const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy || 1)));
    best = Math.min(best, Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy));
  }
  return best;
}
export function flapPlanPolygon(fl) {
  const A = entity(`ribs/${fl.a.rib}`), B = entity(`ribs/${fl.b.rib}`);
  if (!A || !B) return null;
  const n = 16; const ea = spanPts(A.ui.plan, fl.a.span, n), eb = spanPts(B.ui.plan, fl.b.span, n);
  const sa = [], sb = [];
  for (let i = 0; i < n; i++) {
    let dx = eb[i][0] - ea[i][0], dy = eb[i][1] - ea[i][1]; const l = Math.hypot(dx, dy) || 1; dx /= l; dy /= l;
    sa.push([ea[i][0] + dx * A.radius[0], ea[i][1] + dy * A.radius[0]]);
    sb.push([eb[i][0] - dx * B.radius[0], eb[i][1] - dy * B.radius[0]]);
  }
  return [...sa, ...sb.reverse()];
}

// --- interaction state -------------------------------------------------------------------
let draft = [];          // airbeam points being drawn
let armed = null;        // first rib picked for flap/valve tools
let drag = null;         // {rib, idx, plan}
let pan = null;
let mouse = [0, 0];

function hitRib(p) {
  let best = null, bd = Infinity;
  for (const [rid, rib] of Object.entries(S.design.ribs)) {
    const d = distToPolyline(p, rib.ui.plan) - rib.radius[0];
    if (d < bd) { bd = d; best = rid; }
  }
  const tol = cur().w / 120;
  return bd <= tol ? best : null;
}
function pointInPoly(p, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > p[1]) !== (yj > p[1]) && p[0] < (xj - xi) * (p[1] - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
function hitFlap(p) {
  for (const [fid, fl] of Object.entries(S.design.flaps)) {
    const poly = flapPlanPolygon(fl); if (poly && pointInPoly(p, poly)) return fid;
  }
  return null;
}
const snap = (p, ev) => ev.altKey ? p : [Math.round(p[0] / SNAP) * SNAP, Math.round(p[1] / SNAP) * SNAP];

const HINTS = {
  select: 'Click to select · drag the yellow handles to reshape · middle/right-drag to pan, wheel to zoom',
  airbeam: 'Click to place spine points · double-click or Enter to finish · Esc cancels · Alt = no snap',
  flap: 'Click the first airbeam, then the second: a fabric flap is sewn between them',
  valve: 'Click two airbeams to connect their chambers with a valve',
  pump: 'Click an airbeam to add a pump to its chamber',
};

// --- rendering ---------------------------------------------------------------------------
export function render() {
  if (!S.design) return;
  applyViewBox();
  svg.replaceChildren();
  defs();
  if (S.tab2d === 'plan') renderPlan(); else renderPattern();
  hint.textContent = S.tab2d === 'plan' ? HINTS[S.tool] : 'P0 pattern: automatic layout, seam allowance ' +
    `${SEAM_ALLOWANCE * 100} cm (dashed = seam line). Click a piece to select it.`;
}

function defs() {
  const d = el('defs', {}, svg);
  const h = el('pattern', { id: 'hatch', width: 0.04, height: 0.04, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, d);
  el('rect', { width: 0.04, height: 0.04, fill: 'rgba(200,207,214,0.10)' }, h);
  el('line', { x1: 0, y1: 0, x2: 0, y2: 0.04, stroke: 'rgba(200,207,214,0.35)', 'stroke-width': 0.006 }, h);
  for (const [id, orient] of [['arrow', 'auto'], ['arrow-r', 'auto-start-reverse']]) {
    const m = el('marker', { id, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 6, markerHeight: 6, orient }, d);
    el('path', { d: 'M0,0 L10,5 L0,10 z', fill: '#c8ced5' }, m);
  }
}

function grid(step) {
  const r = svg.viewBox.baseVal; const g = el('g', {}, svg);
  const x0 = Math.floor(r.x / step) * step, y0 = Math.floor(r.y / step) * step;
  for (let x = x0; x < r.x + r.width; x += step) {
    const major = Math.abs(Math.round(x / step) % 5) === 0;
    el('line', { x1: x, y1: r.y, x2: x, y2: r.y + r.height, class: Math.abs(x) < 1e-9 ? 'axis-y' : major ? 'grid-major' : 'grid-minor' }, g);
  }
  for (let y = y0; y < r.y + r.height; y += step) {
    const major = Math.abs(Math.round(y / step) % 5) === 0;
    el('line', { x1: r.x, y1: y, x2: r.x + r.width, y2: y, class: Math.abs(y) < 1e-9 ? 'axis-x' : major ? 'grid-major' : 'grid-minor' }, g);
  }
}
const gridStep = () => { const w = cur().w; return w > 12 ? 0.5 : w > 3 ? 0.1 : 0.05; };
const fontSize = () => cur().w / 70;

function renderPlan() {
  grid(gridStep());
  const fs = fontSize();
  // valves (dotted links between chamber centroids)
  for (const v of Object.values(S.design.valves)) {
    const c = [v.a, v.b].map(cid => {
      const rib = Object.values(S.design.ribs).find(r => r.chamber_id === cid);
      return rib ? resample(rib.ui.plan, 3)[1] : null;
    });
    if (c[0] && c[1]) el('line', { x1: c[0][0], y1: -c[0][1], x2: c[1][0], y2: -c[1][1], class: 'valve-link' }, svg);
  }
  // flaps
  for (const [fid, fl] of Object.entries(S.design.flaps)) {
    const poly = flapPlanPolygon(fl); if (!poly) continue;
    const ref = `flaps/${fid}`;
    const pg = el('polygon', { points: P(poly), class: 'flap' + (S.sel === ref ? ' sel' : ''), 'data-ref': ref }, svg);
    pg.addEventListener('click', e => { if (S.tool === 'select') { select(ref); e.stopPropagation(); } });
    const mid = resample([poly[0], poly[Math.floor(poly.length / 2)]], 3)[1];
    el('text', { x: mid[0], y: -mid[1], class: 'label', 'font-size': fs, 'text-anchor': 'middle' }, svg).textContent = fid;
  }
  // ribs
  for (const [rid, rib] of Object.entries(S.design.ribs)) {
    const ref = `ribs/${rid}`; const col = chamberColor(rib.chamber_id);
    const g = el('g', { class: 'rib' + (S.sel === ref || S.sel === `chambers/${rib.chamber_id}` ? ' sel' : ''), 'data-ref': ref }, svg);
    const body = el('polygon', { points: P(offsetPolyline(rib.ui.plan, rib.radius[0])), class: 'rib-body', fill: col, stroke: col }, g);
    if (armed === rid) body.classList.add('armed');
    el('polyline', { points: P(rib.ui.plan), class: 'rib-spine', stroke: col }, g);
    const lp = rib.ui.plan[0];
    const ch = S.design.chambers[rib.chamber_id];
    el('text', { x: lp[0], y: -lp[1] - rib.radius[0] - fs * 0.4, class: 'label', 'font-size': fs }, svg).textContent =
      `${rid} · ${ch ? ch.name : '?'}`;
  }
  // handles of the selected rib
  const selRib = S.sel?.startsWith('ribs/') ? S.sel.slice(5) : null;
  if (selRib && S.design.ribs[selRib] && S.tool === 'select') {
    const plan = drag?.rib === selRib ? drag.plan : S.design.ribs[selRib].ui.plan;
    plan.forEach((p, i) => {
      const h = el('circle', { cx: p[0], cy: -p[1], r: cur().w / 140, class: 'handle' }, svg);
      h.addEventListener('pointerdown', e => {
        if (e.button !== 0) return;
        e.stopPropagation(); svg.setPointerCapture(e.pointerId);
        drag = { rib: selRib, idx: i, plan: plan.map(q => q.slice()) };
      });
    });
    if (drag?.rib === selRib) el('polyline', { points: P(drag.plan), class: 'preview' }, svg);
  }
  // airbeam draft preview
  if (S.tool === 'airbeam' && draft.length) {
    const pts = [...draft, snap(mouse, { altKey: false })];
    el('polygon', { points: P(offsetPolyline(pts, toolOpts.radius)), class: 'rib-body', fill: '#3fb6a8', stroke: '#3fb6a8' }, svg);
    el('polyline', { points: P(pts), class: 'preview' }, svg);
    const L = arcLength(pts);
    el('text', { x: mouse[0] + fs, y: -mouse[1] - fs, class: 'dim', 'font-size': fs }, svg).textContent = `${(L * 100).toFixed(0)} cm`;
  }
}

// --- Pattern (P0) -------------------------------------------------------------------------
// Cut pieces derived from the rest geometry. HYPOTHESES (ui-spec.md H7/H8):
// an airbeam = one rectangle (length x circumference) + 2 round cap pieces
// (flat disc, radius = quarter meridian pi*r/2, approximate); a flap = trapezoid whose
// long edges are the sewn spans and whose height is the gap between the tubes x (1 + ease).
export function patternPieces() {
  const pieces = [];
  for (const [rid, rib] of Object.entries(S.design.ribs)) {
    const L = arcLength(rib.spine), C = 2 * Math.PI * rib.radius[0];
    const notches = Object.values(S.design.flaps).flatMap(fl =>
      [fl.a, fl.b].filter(e => e.rib === rid).flatMap(e => e.span.map(s => s * L)));
    pieces.push({ ref: `ribs/${rid}`, name: `${rid} body`, kind: 'rect', w: L, h: C, notches, grain: 0,
                  fabric: rib.fabric_id, color: chamberColor(rib.chamber_id) });
    for (const end of ['A', 'B'])
      pieces.push({ ref: `ribs/${rid}`, name: `${rid} cap ${end}`, kind: 'disc', r: Math.PI * rib.radius[0] / 2,
                    fabric: rib.fabric_id, color: chamberColor(rib.chamber_id) });
  }
  for (const [fid, fl] of Object.entries(S.design.flaps)) {
    const A = S.design.ribs[fl.a.rib], B = S.design.ribs[fl.b.rib]; if (!A || !B) continue;
    const ea = spanPts(A.spine, fl.a.span, 24), eb = spanPts(B.spine, fl.b.span, 24);
    let gap = 0;
    for (let i = 0; i < 24; i++) gap += Math.max(0.01, dist(ea[i], eb[i]) - A.radius[0] - B.radius[0]);
    gap = gap / 24 * (1 + fl.ease);
    pieces.push({ ref: `flaps/${fid}`, name: fid, kind: 'trap', top: arcLength(ea), bottom: arcLength(eb), h: gap,
                  grain: fl.grain_angle, fabric: fl.fabric_id, color: '#c9cfd6' });
  }
  return pieces;
}

let patternBounds = null;
function renderPattern() {
  grid(gridStep());
  let minY = 0;
  const fs = fontSize(); const SA = SEAM_ALLOWANCE;
  const pieces = patternPieces();
  const sheetW = Math.max(3, ...pieces.map(p => (p.w ?? p.top ?? 0) + 4 * SA));
  let x = 0, y = 0, rowH = 0; const gapX = 0.12, gapY = 0.18;
  for (const p of pieces) {
    const w = (p.kind === 'rect' ? p.w : p.kind === 'disc' ? 2 * p.r : Math.max(p.top, p.bottom)) + 2 * SA;
    const h = (p.kind === 'rect' ? p.h : p.kind === 'disc' ? 2 * p.r : p.h) + 2 * SA;
    if (x > 0 && x + w > sheetW) { x = 0; y -= rowH + gapY; rowH = 0; }
    const g = el('g', { 'data-ref': p.ref }, svg);
    const cls = 'piece' + (S.sel === p.ref ? ' sel' : '');
    const ox = x + SA, oy = y - SA;  // top-left of the net shape (y grows up in world, we go down)
    let net, cut;
    if (p.kind === 'rect') {
      net = [[ox, oy], [ox + p.w, oy], [ox + p.w, oy - p.h], [ox, oy - p.h]];
      cut = [[x, y], [x + w, y], [x + w, y - h], [x, y - h]];
    } else if (p.kind === 'disc') {
      const c = [x + w / 2, y - h / 2];
      el('circle', { cx: c[0], cy: -c[1], r: p.r + SA, class: cls, fill: p.color, stroke: p.color }, g);
      el('circle', { cx: c[0], cy: -c[1], r: p.r, class: 'seamline' }, g);
    } else {
      const wmax = Math.max(p.top, p.bottom); const it = (wmax - p.top) / 2, ib = (wmax - p.bottom) / 2;
      net = [[ox + it, oy], [ox + it + p.top, oy], [ox + ib + p.bottom, oy - p.h], [ox + ib, oy - p.h]];
      cut = [[net[0][0] - SA, y], [net[1][0] + SA, y], [net[2][0] + SA, y - h], [net[3][0] - SA, y - h]];
    }
    if (net) {
      el('polygon', { points: P(cut), class: cls, fill: p.color, stroke: p.color }, g);
      el('polygon', { points: P(net), class: 'seamline' }, g);
      // grain line (warp direction), rotated by grain angle
      const c = [(net[0][0] + net[2][0]) / 2, (net[0][1] + net[2][1]) / 2];
      const gl = Math.min(p.h, (p.w ?? p.top)) * 0.35; const a = p.grain || 0;
      const dx = Math.cos(a) * gl, dy = Math.sin(a) * gl;
      el('line', { x1: c[0] - dx, y1: -(c[1] - dy), x2: c[0] + dx, y2: -(c[1] + dy), class: 'grain' }, g);
      // dimensions
      const top = p.kind === 'rect' ? p.w : p.top;
      el('text', { x: (net[0][0] + net[1][0]) / 2, y: -oy - fs * 0.35, class: 'dim', 'font-size': fs * 0.85, 'text-anchor': 'middle' }, g)
        .textContent = `${(top * 100).toFixed(1)} cm`;
      el('text', { x: net[1][0] + SA + fs * 0.2, y: -(oy - p.h / 2), class: 'dim', 'font-size': fs * 0.85 }, g)
        .textContent = `${(p.h * 100).toFixed(1)}`;
      // flap attachment notches on airbeam bodies
      for (const n of p.notches ?? []) el('line', { x1: ox + n, y1: -oy, x2: ox + n, y2: -oy - SA * 1.6, class: 'notch' }, g);
    }
    el('text', { x: x, y: -(y - h) + fs * 1.1, class: 'label', 'font-size': fs }, g).textContent =
      p.kind === 'disc' ? p.name.split(' ').slice(1).join(' ') : `${p.name} · ${p.fabric}`;
    g.addEventListener('click', () => select(p.ref));
    x += w + gapX; rowH = Math.max(rowH, h + fs * 1.5);
    minY = Math.min(minY, y - h - fs * 1.5);
  }
  patternBounds = { x0: 0, x1: sheetW, y0: minY, y1: 0 };
}

export function fitView() {
  if (!S.design) return;
  if (S.tab2d === 'plan') {
    const pts = Object.values(S.design.ribs).flatMap(r => r.ui.plan);
    if (!pts.length) { Object.assign(vp.plan, { cx: 0, cy: 0, w: 6 }); return; }
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
    const r = svg.getBoundingClientRect(); const asp = r.height / Math.max(1, r.width);
    const w = Math.max(Math.max(...xs) - Math.min(...xs), (Math.max(...ys) - Math.min(...ys)) / asp) * 1.35 + 0.6;
    Object.assign(vp.plan, { cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2, w });
  } else {
    if (!patternBounds) { const t = S.tab2d; S.tab2d = 'pattern'; svg.replaceChildren(); renderPattern(); S.tab2d = t; }
    const b = patternBounds; const r = svg.getBoundingClientRect(); const asp = r.height / Math.max(1, r.width);
    const w = Math.max(b.x1 - b.x0, (b.y1 - b.y0) / asp) * 1.1 + 0.2;
    Object.assign(vp.pattern, { cx: (b.x0 + b.x1) / 2, cy: (b.y0 + b.y1) / 2, w });
  }
}

// --- events -------------------------------------------------------------------------------
svg.addEventListener('wheel', e => {
  e.preventDefault();
  const before = toWorld(e); const v = cur();
  v.w *= Math.exp(e.deltaY * 0.0012); v.w = Math.min(60, Math.max(0.2, v.w));
  applyViewBox(); const after = toWorld(e);
  v.cx += before[0] - after[0]; v.cy += before[1] - after[1];
  render();
}, { passive: false });

svg.addEventListener('contextmenu', e => e.preventDefault());
svg.addEventListener('pointerdown', e => {
  svg.focus();
  if (e.button === 1 || e.button === 2) { pan = { x: e.clientX, y: e.clientY, cx: cur().cx, cy: cur().cy }; svg.setPointerCapture(e.pointerId); }
});
svg.addEventListener('pointermove', e => {
  mouse = toWorld(e);
  if (pan) {
    const r = svg.getBoundingClientRect(); const k = cur().w / r.width;
    cur().cx = pan.cx - (e.clientX - pan.x) * k; cur().cy = pan.cy + (e.clientY - pan.y) * k;
    render(); return;
  }
  if (drag) { drag.plan[drag.idx] = snap(mouse, e); render(); return; }
  if (S.tool === 'airbeam' && draft.length) render();
});
svg.addEventListener('pointerup', async e => {
  if (pan) { pan = null; return; }
  if (drag) {
    const d = drag; drag = null;
    const orig = S.design.ribs[d.rib].ui.plan;
    if (JSON.stringify(orig) !== JSON.stringify(d.plan)) await cmd('set_plan', { rib: d.rib, plan: d.plan });
    else render();
  }
});
svg.addEventListener('click', async e => {
  if (S.tab2d !== 'plan' || e.button !== 0) return;
  const p = toWorld(e);
  if (S.tool === 'select') {
    const rib = hitRib(p);
    if (rib) return select(`ribs/${rib}`);
    const fl = hitFlap(p);
    return select(fl ? `flaps/${fl}` : null);
  }
  if (S.tool === 'airbeam') {
    if (e.detail > 1) return;  // part of a double-click
    draft.push(snap(p, e)); render(); return;
  }
  const rib = hitRib(p);
  if (!rib) { toast('Click on an airbeam'); return; }
  if (S.tool === 'pump') {
    const r = await cmd('add_pump', { chamber: S.design.ribs[rib].chamber_id });
    if (r) select(`pumps/${r.pump}`);
    return;
  }
  if (!armed) { armed = rib; render(); return; }
  if (armed === rib) { armed = null; render(); return; }
  const a = armed; armed = null;
  if (S.tool === 'flap') {
    const r = await cmd('add_flap', { a, b: rib, span_a: toolOpts.span, fabric: toolOpts.flap_fabric });
    if (r) select(`flaps/${r.flap}`);
  } else if (S.tool === 'valve') {
    const r = await cmd('add_valve', { a: S.design.ribs[a].chamber_id, b: S.design.ribs[rib].chamber_id, kind: toolOpts.valve_kind });
    if (r) select(`valves/${r.valve}`);
  }
});
svg.addEventListener('dblclick', () => { if (S.tool === 'airbeam') finishAirbeam(); });

export async function finishAirbeam() {
  const pts = draft.filter((p, i) => i === 0 || Math.hypot(p[0] - draft[i - 1][0], p[1] - draft[i - 1][1]) > 1e-6);
  draft = [];
  if (pts.length < 2) { render(); toast('An airbeam needs at least 2 points'); return; }
  const r = await cmd('add_chamber', { plan: pts, radius: toolOpts.radius, arch_height: toolOpts.arch_height,
                                       fabric: toolOpts.fabric, target: toolOpts.target });
  if (r) select(`ribs/${r.rib}`);
}
export function cancelTool() { draft = []; armed = null; drag = null; render(); }
export function hasDraft() { return draft.length > 0 || armed !== null; }

document.getElementById('tabs2d').addEventListener('click', e => {
  const t = e.target.closest('button')?.dataset.tab; if (!t) return;
  S.tab2d = t; emit('tab2d');
});
on('tab2d', () => {
  for (const b of document.querySelectorAll('#tabs2d button')) b.classList.toggle('on', b.dataset.tab === S.tab2d);
  render();
});
on('design', render); on('select', render); on('tool', () => { cancelTool(); });
new ResizeObserver(render).observe(svg);
