// Object browser, Properties (with fabric presets and units), pneumatic network, live controls.
import { S, on, emit, cmd, select, entity, entityColor, chamberColor, UNITS, fmt, toast } from './state.js';
import { toolOpts, patternPieces, SEAM_ALLOWANCE } from './view2d.js';

const SHAPES = [['circle', 'Circle'], ['ellipse', 'Ellipse'], ['pillow', 'Pillow (flat sides)'], ['rounded_rect', 'Rounded rectangle']];

const $ = id => document.getElementById(id);
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'class') e.className = v;
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c != null) e.append(c);
  return e;
};

// ---------------------------------------------------------------- Object browser
function issueBadge(ref) {
  const mine = S.issues.filter(i => i.refs.includes(ref));
  if (!mine.length) return null;
  const err = mine.some(i => i.severity === 'error');
  return h('span', { class: 'badge ' + (err ? 'err' : 'warn'), title: mine.map(i => i.message).join('\n') }, err ? '!' : '?');
}
function treeItem(ref, label, color, sub = false) {
  return h('div', { class: 'item' + (sub ? ' sub' : '') + (S.sel === ref ? ' sel' : ''), onclick: () => select(ref), 'data-ref': ref },
    color ? h('span', { class: 'sw', style: `background:${color}` }) : null, label, issueBadge(ref));
}
export function renderTree() {
  const t = $('tree'); t.replaceChildren(); const d = S.design; if (!d) return;
  t.append(h('div', { class: 'grp' }, `Chambers & airbeams (${Object.keys(d.chambers).length})`));
  for (const [cid, ch] of Object.entries(d.chambers)) {
    t.append(treeItem(`chambers/${cid}`, `${ch.name}`, chamberColor(cid)));
    for (const m of ch.members) if (m.startsWith('ribs/')) t.append(treeItem(m, `⌒ ${m.slice(5)}`, null, true));
  }
  t.append(h('div', { class: 'grp' }, `Fabric flaps (${Object.keys(d.flaps).length})`));
  for (const [fid, fl] of Object.entries(d.flaps))
    t.append(treeItem(`flaps/${fid}`, `▦ ${fid}  ${fl.a.rib} ↔ ${fl.b.rib}`, '#c9cfd6'));
  t.append(h('div', { class: 'grp' }, `Fabrics (${Object.keys(d.fabrics).length})`));
  for (const [id, f] of Object.entries(d.fabrics)) t.append(treeItem(`fabrics/${id}`, f.name ?? id, null));
  t.append(h('div', { class: 'grp' }, 'Pneumatics'));
  for (const id of Object.keys(d.pumps)) t.append(treeItem(`pumps/${id}`, `⊕ ${id} → ${d.pumps[id].chamber_id}`, null));
  for (const [id, v] of Object.entries(d.valves)) t.append(treeItem(`valves/${id}`, `⧓ ${id}  ${v.a} ${v.kind === 'check' ? '→' : '↔'} ${v.b}`, null));
}

// ---------------------------------------------------------------- Properties
// Field descriptor: [path, label, unit, kind, extra]. kind: num | select | text | bool | span
const FABRIC_GROUPS = [
  ['Stretch', [['k_warp', 'Warp', 'Nm'], ['k_weft', 'Weft', 'Nm']]],
  ['Shear', [['k_shear', 'Shear', 'Nm']]],
  ['Bending', [['bend_warp', 'Warp', 'N'], ['bend_weft', 'Weft', 'N'], ['bend_bias', 'Bias', 'N']]],
  ['Buckling', [['buckling_ratio', 'Ratio', 'none']]],
  ['Limits', [['max_strain', 'Max strain', 'frac'], ['toe_strain', 'Crimp strain', 'frac']]],
  ['Damping & contact', [['damping', 'Damping', 'none'], ['friction', 'Friction', 'none']]],
  ['Mass', [['density', 'Density', 'kgm2'], ['thickness', 'Thickness', 'm']]],
];

function numField(ref, path, label, unit, value, opts = {}) {
  const u = UNITS[unit] ?? UNITS.none;
  const inp = h('input', { type: 'number', step: opts.step ?? 'any', value: value == null ? '' : +(value * u.k).toPrecision(5),
                           placeholder: value == null ? 'none' : null });
  inp.addEventListener('change', () => {
    const raw = inp.value.trim();
    const v = raw === '' ? null : Number(raw) / u.k;
    if (raw !== '' && !Number.isFinite(v)) { toast('Not a number'); return; }
    cmd('set', { ref, path, value: v });
  });
  return h('div', { class: 'row' }, h('label', { title: path }, label), inp, h('span', { class: 'unit' }, u.show));
}
function selField(ref, path, label, value, options) {
  const s = h('select', { onchange: () => cmd('set', { ref, path, value: s.value }) },
    options.map(([v, t]) => h('option', { value: v, selected: v === value }, t)));
  return h('div', { class: 'row' }, h('label', {}, label), s, h('span'));
}
function textField(ref, path, label, value) {
  const i = h('input', { type: 'text', value: value ?? '' });
  i.addEventListener('change', () => cmd('set', { ref, path, value: i.value }));
  return h('div', { class: 'row' }, h('label', {}, label), i, h('span'));
}
function boolField(ref, path, label, value) {
  const i = h('input', { type: 'checkbox', checked: !!value, onchange: () => cmd('set', { ref, path, value: i.checked }) });
  return h('div', { class: 'row' }, h('label', {}, label), h('div', {}, i), h('span'));
}
function spanField(ref, path, label, value) {
  const a = h('input', { type: 'number', step: 1, min: 0, max: 100, value: Math.round(value[0] * 100) });
  const b = h('input', { type: 'number', step: 1, min: 0, max: 100, value: Math.round(value[1] * 100) });
  const go = () => cmd('set', { ref, path, value: [Number(a.value) / 100, Number(b.value) / 100] });
  a.addEventListener('change', go); b.addEventListener('change', go);
  return h('div', { class: 'row pair' }, h('label', { title: 'Where the seam runs along the airbeam, % of its length' }, label), a, b, h('span', { class: 'unit' }, '%'));
}
const grp = t => h('div', { class: 'prop-grp' }, t);
const readout = (label, v, unit) => h('div', { class: 'row' }, h('label', {}, label), h('span', { class: 'val' }, v), h('span', { class: 'unit' }, unit));

function fabricOptions(current) {
  const d = S.design.fabrics; const opts = Object.entries(d).map(([id, f]) => [id, f.name ?? id]);
  for (const [id, p] of Object.entries(S.presets)) if (!d[id]) opts.push([id, `+ ${p.name}`]);
  if (current && !opts.some(o => o[0] === current)) opts.unshift([current, current]);
  return opts;
}

function toolOptions() {
  const box = [];
  const o = toolOpts;
  const num = (k, label, unit, cb) => {
    const u = UNITS[unit]; const i = h('input', { type: 'number', step: 'any', value: +(o[k] * u.k).toPrecision(4) });
    i.addEventListener('change', () => { o[k] = Number(i.value) / u.k; cb?.(); });
    return h('div', { class: 'row' }, h('label', {}, label), i, h('span', { class: 'unit' }, u.show));
  };
  const sel = (k, label, options) => {
    const s = h('select', { onchange: () => { o[k] = s.value; } }, options.map(([v, t]) => h('option', { value: v, selected: v === o[k] }, t)));
    return h('div', { class: 'row' }, h('label', {}, label), s, h('span'));
  };
  const presetOpts = Object.entries(S.presets).map(([id, p]) => [id, p.name]);
  const chk = (k, label) => { const i = h('input', { type: 'checkbox', checked: !!o[k], onchange: () => { o[k] = i.checked; } });
    return h('div', { class: 'row' }, h('label', {}, label), h('div', {}, i), h('span')); };
  if (S.tool === 'airbeam') box.push(grp('New airbeam'), num('radius', 'Radius', 'm'), num('arch_height', 'Arch height', 'm'),
                                     chk('smooth', 'Curved spine'),
                                     ...(S.advanced ? [sel('shape', 'Section', SHAPES), num('aspect', 'Width / height', 'none')] : []),
                                     num('target', 'Target p', 'Pa'), sel('fabric', 'Fabric', presetOpts),
                                     h('div', { class: 'note' }, 'Each airbeam gets its own chamber and pump. Set arch height to 0 for a straight tube on the ground.'));
  if (S.tool === 'flap') {
    const a = h('input', { type: 'number', value: Math.round(o.span[0] * 100) }), b = h('input', { type: 'number', value: Math.round(o.span[1] * 100) });
    const go = () => { o.span = [Number(a.value) / 100, Number(b.value) / 100]; };
    a.addEventListener('change', go); b.addEventListener('change', go);
    box.push(grp('New fabric flap'), sel('flap_fabric', 'Fabric', presetOpts),
             h('div', { class: 'row pair' }, h('label', {}, 'Span'), a, b, h('span', { class: 'unit' }, '%')),
             ...(S.advanced ? [sel('attach_mode', 'Joined', [['continuous', 'Continuous seam'], ['points', 'At points (tacks)']]),
                               num('attach_count', 'Points', 'none')] : []),
             h('div', { class: 'note' }, 'The flap is sewn along the facing sides of the two airbeams, over this part of their length.'));
  }
  if (S.tool === 'valve') box.push(grp('New valve'), sel('valve_kind', 'Kind', [['check', 'Check (one-way, first → second)'], ['open', 'Open (two-way)'], ['relief', 'Relief']]));
  if (S.tool === 'pump') box.push(grp('New pump'), h('div', { class: 'note' }, 'Adds a pump to the chamber of the airbeam you click.'));
  return box;
}

export function renderProps() {
  const p = $('props'); p.replaceChildren(); const title = $('props-title');
  if (!S.design) return;
  if (S.tool !== 'select') { title.textContent = 'Tool options'; p.append(...toolOptions()); return; }
  const ref = S.sel; const e = entity(ref);
  if (!e) {
    title.textContent = 'Properties';
    const d = S.design;
    p.append(h('div', { class: 'empty' }, 'Nothing selected.'),
      h('div', { class: 'note' }, `${Object.keys(d.chambers).length} chambers · ${Object.keys(d.ribs).length} airbeams · ` +
        `${Object.keys(d.flaps).length} flaps · ${Object.keys(d.valves).length} valves`),
      h('div', { class: 'note' }, 'Start with the Airbeam tool (B) in the Plan view, then join airbeams with the Flap tool (F).'));
    return;
  }
  const [sec, id] = ref.split('/');
  const del = h('button', { class: 'danger', onclick: () => cmd('delete', { ref }).then(r => r && select(null)) }, 'Delete');
  if (sec === 'ribs') {
    title.textContent = `Airbeam · ${id}`;
    const ch = S.design.chambers[e.chamber_id];
    const free = e.ui.mode === 'free';
    p.append(grp('Shape'), numField(ref, 'radius', free ? 'Radius (all)' : 'Radius', 'm', e.ui.points[0][3]),
      ...(free ? [] : [numField(ref, 'arch_height', 'Arch height', 'm', e.ui.arch_height)]),
      boolField(ref, 'ui.smooth', 'Curved spine', e.ui.smooth),
      selField(ref, 'caps', 'Ends', e.caps, [['dome', 'Dome'], ['flat', 'Flat'], ['none', 'Open']]),
      readout('Length', fmt(pieceLen(e) * 100, 1), 'cm'),
      ...(S.advanced ? advancedRib(ref, e) : []),
      grp('Material'), selField(ref, 'fabric_id', 'Fabric', e.fabric_id, fabricOptions(e.fabric_id)),
      grp('Chamber'), h('div', { class: 'row' }, h('label', {}, 'Chamber'),
        h('button', { onclick: () => select(`chambers/${e.chamber_id}`) }, ch ? ch.name : e.chamber_id), h('span')),
      h('div', { class: 'btnrow' }, del));
  } else if (sec === 'chambers') {
    title.textContent = `Chamber · ${e.name}`;
    const t = S.telemetry;
    p.append(textField(ref, 'name', 'Name', e.name), grp('Pressure'), numField(ref, 'ui.target', 'Target', 'Pa', e.ui.target),
      grp('Gas'), selField(ref, 'gas.model', 'Model', e.gas.model, [['isothermal', 'Isothermal'], ['polytropic', 'Polytropic']]),
      numField(ref, 'gas.T_K', 'Temperature', 'K', e.gas.T_K),
      grp('Live (fake backend)'), h('div', { id: 'chamber-live' }, chamberLive(id)),
      h('div', { class: 'btnrow' }, h('button', { onclick: () => cmd('add_pump', { chamber: id }) }, '+ Pump'), del));
  } else if (sec === 'flaps') {
    title.textContent = `Fabric flap · ${id}`;
    const piece = patternPieces().find(q => q.ref === ref);
    p.append(grp('Attachment'), spanField(ref, 'a.span', `Along ${e.a.rib}`, e.a.span), spanField(ref, 'b.span', `Along ${e.b.rib}`, e.b.span),
      selField(ref, 'seam_kind', 'Seam', e.seam_kind, [['sew', 'Sewn'], ['weld', 'Welded'], ['zip', 'Zip']]),
      grp('Fit'), numField(ref, 'ease', 'Ease', 'frac', e.ease), numField(ref, 'pretension', 'Pre-tension', 'Nm', e.pretension),
      numField(ref, 'grain_angle', 'Grain angle', 'rad', e.grain_angle),
      ...(S.advanced ? advancedFlap(ref, e) : []),
      grp('Material'), selField(ref, 'fabric_id', 'Fabric', e.fabric_id, fabricOptions(e.fabric_id)),
      piece ? h("div", { class: "note" }, `Cut piece (P0): ${piece.label} + ${SEAM_ALLOWANCE * 100} cm allowance`) : null,
      h('div', { class: 'btnrow' }, h('button', { onclick: () => { S.tab2d = 'pattern'; emit('tab2d'); } }, 'Show in pattern'), del));
  } else if (sec === 'fabrics') {
    title.textContent = `Fabric · ${e.name ?? id}`;
    p.append(selField(ref, 'preset', 'Preset', e.preset, Object.entries(S.presets).map(([k, v]) => [k, v.name])),
      textField(ref, 'name', 'Name', e.name), selField(ref, 'kind', 'Kind', e.kind, [['woven', 'Woven'], ['film', 'Film'], ['elastomer', 'Elastomer']]),
      boolField(ref, 'gas_tight', 'Airtight', e.gas_tight));
    for (const [g, fields] of FABRIC_GROUPS) {
      p.append(grp(g)); for (const [k, label, unit] of fields) if (k in e) p.append(numField(ref, k, label, unit, e[k]));
    }
    p.append(grp('Source'), textField(ref, 'source', 'Datasheet', e.source),
      e.source?.startsWith('TODO') ? h('div', { class: 'src-warn' }, 'Placeholder values: no datasheet yet. Not for release presets (contract C2).') : null,
      h('div', { class: 'btnrow' }, del));
  } else if (sec === 'pumps') {
    title.textContent = `Pump · ${id}`;
    p.append(readout('Chamber', e.chamber_id, ''), numField(ref, 'flow', 'Flow', 'none', e.flow), numField(ref, 'p_max', 'Max pressure', 'Pa', e.p_max),
      h('div', { class: 'note' }, 'Flow in m³/s. Pump curves are not editable yet.'), h('div', { class: 'btnrow' }, del));
  } else if (sec === 'valves') {
    title.textContent = `Valve · ${id}`;
    p.append(readout('From', e.a, ''), readout('To', e.b, ''),
      selField(ref, 'kind', 'Kind', e.kind, [['open', 'Open'], ['check', 'Check'], ['relief', 'Relief']]),
      numField(ref, 'a_eff', 'Orifice area', 'm2', e.a_eff), numField(ref, 'p_crack', 'Cracking p', 'Pa', e.p_crack),
      h('div', { class: 'btnrow' }, del));
  } else {
    title.textContent = ref; p.append(h('pre', {}, JSON.stringify(e, null, 1)), h('div', { class: 'btnrow' }, del));
  }
}
// ---------------------------------------------------------------- Advanced (rib / flap)
function advancedRib(ref, e) {
  const rid = ref.slice(5); const free = e.ui.mode === 'free'; const sec = e.section;
  const out = [grp('Spine (advanced)'),
    selField(ref, 'ui.mode', 'Mode', e.ui.mode, [['arch', 'Plan + arch height'], ['free', 'Free 3D (height per point)']]),
    grp('Cross-section'),
    selField(ref, 'section.shape', 'Shape', sec.shape, SHAPES)];
  if (sec.shape !== 'circle') out.push(numField(ref, 'section.aspect', 'Width / height', 'none', sec.aspect),
                                       numField(ref, 'section.roll', 'Roll', 'rad', sec.roll));
  if (sec.shape === 'rounded_rect') out.push(numField(ref, 'section.corner', 'Corner round', 'frac', sec.corner));
  // control point table
  out.push(grp('Control points'));
  const pts = e.ui.points.map(q => q.slice());
  const send = () => cmd('set_points', { rib: rid, points: pts });
  const table = h('table', { class: 'cp' }, h('tr', {}, h('th', {}, '#'), h('th', {}, 'x'), h('th', {}, 'y'),
    h('th', { title: free ? 'Height of the tube centre' : 'Set by the arch in this mode' }, 'z'), h('th', {}, 'r'), h('th', {}, '')));
  pts.forEach((q, i) => {
    const cell = (k, disabled) => {
      const inp = h('input', { type: 'number', step: 1, value: +(q[k] * 100).toFixed(1), disabled });
      inp.addEventListener('change', () => { const v = Number(inp.value) / 100; if (!Number.isFinite(v)) return; pts[i][k] = v; send(); });
      return h('td', {}, inp);
    };
    const add = h('button', { title: 'Insert a point after this one', onclick: () => {
      const n = pts[i + 1] ?? pts[i]; pts.splice(i + 1, 0, pts[i].map((v, k) => i + 1 < pts.length ? (v + n[k]) / 2 : v + (k === 0 ? 0.2 : 0))); send(); } }, '+');
    const del = h('button', { title: 'Remove this point', disabled: pts.length <= 2, onclick: () => { pts.splice(i, 1); send(); } }, '×');
    table.append(h('tr', {}, h('td', {}, String(i + 1)), cell(0), cell(1), cell(2, !free), cell(3), h('td', { class: 'cp-btn' }, add, del)));
  });
  out.push(table, h('div', { class: 'note' }, 'Values in cm. r = radius at the point (taper). Shift+click on the plan adds a point, double-click a handle removes it.'));
  const scaleEnds = k => { pts[0][3] *= k; pts[pts.length - 1][3] *= k; send(); };
  const even = () => { const r = pts.reduce((a, q) => a + q[3], 0) / pts.length; pts.forEach(q => { q[3] = r; }); send(); };
  out.push(h('div', { class: 'btnrow' }, h('button', { onclick: () => scaleEnds(0.7) }, 'Taper ends'), h('button', { onclick: () => scaleEnds(1 / 0.7) }, 'Swell ends'),
                                         h('button', { onclick: even }, 'Even radius')));
  return out;
}
function advancedFlap(ref, e) {
  const att = e.attach ?? { mode: 'continuous', count: 5 }; const fe = e.free_edge ?? { shape: 'straight', depth: 0.15 };
  const out = [grp('Attachment (advanced)'),
    selField(ref, 'attach.mode', 'Joined', att.mode, [['continuous', 'Continuous seam'], ['points', 'At points (tacks)']])];
  if (att.mode === 'points') out.push(numField(ref, 'attach.count', 'Points', 'none', att.count, { step: 1 }));
  out.push(numField(ref, 'a.side', `Seam angle ${e.a.rib}`, 'rad', e.a.side ?? 0),
           numField(ref, 'b.side', `Seam angle ${e.b.rib}`, 'rad', e.b.side ?? 0),
           h('div', { class: 'note' }, 'Seam angle: 0° = on the side facing the other tube, +90° = on top, −90° = underneath.'),
           grp('Free edges'),
           selField(ref, 'free_edge.shape', 'Ends', fe.shape, [['straight', 'Straight'], ['scallop', 'Scalloped (cut inwards)']]));
  if (fe.shape === 'scallop') out.push(numField(ref, 'free_edge.depth', 'Depth', 'frac', fe.depth));
  return out;
}

function pieceLen(rib) { let L = 0; for (let i = 1; i < rib.spine.length; i++) L += Math.hypot(...rib.spine[i].map((v, d) => v - rib.spine[i - 1][d])); return L; }
function chamberLive(cid) {
  const t = S.telemetry;
  return [readout('Pressure', fmt((t[`chamber.${cid}.p`] ?? 0) / 1000, 2), 'kPa'), readout('Volume', fmt((t[`chamber.${cid}.V`] ?? 0) * 1000, 1), 'L'),
          readout('Fill', fmt((t[`chamber.${cid}.fill`] ?? 0) * 100, 0), '%')];
}

// ---------------------------------------------------------------- Pneumatic network
const NSVG = 'http://www.w3.org/2000/svg';
const s = (tag, attrs = {}, parent) => { const e = document.createElementNS(NSVG, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); parent?.appendChild(e); return e; };
export function renderNetwork() {
  const svg = $('network'); svg.replaceChildren(); if (!S.design) return;
  const W = svg.clientWidth || 260, H = 150; svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const ids = Object.keys(S.design.chambers); const n = ids.length; if (!n) return;
  const pos = {}; const bw = Math.min(70, (W - 10) / n - 8), bh = 34;
  ids.forEach((id, i) => { pos[id] = [((i + 0.5) * W) / n, H * 0.62]; });
  const defs = s('defs', {}, svg); const mk = s('marker', { id: 'net-arrow', viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 6, markerHeight: 6, orient: 'auto' }, defs);
  s('path', { d: 'M0,0 L10,5 L0,10 z', fill: '#e3a54a' }, mk);
  for (const [vid, v] of Object.entries(S.design.valves)) {
    const a = pos[v.a], b = pos[v.b]; if (!a || !b) continue;
    const y = a[1] + bh / 2 + 10 + 8 * (Object.keys(S.design.valves).indexOf(vid) % 3);
    const path = s('path', { d: `M${a[0]},${a[1] + bh / 2} C${a[0]},${y + 10} ${b[0]},${y + 10} ${b[0]},${b[1] + bh / 2}`, class: 'edge',
                             'marker-end': v.kind === 'check' ? 'url(#net-arrow)' : '' }, svg);
    path.style.cursor = 'pointer'; path.addEventListener('click', () => select(`valves/${vid}`));
    const tx = s('text', { x: (a[0] + b[0]) / 2, y: y + 14, class: 'small', 'text-anchor': 'middle' }, svg); tx.textContent = `${vid} · ${v.kind}`;
  }
  for (const id of ids) {
    const [x, y] = pos[id]; const ch = S.design.chambers[id]; const ref = `chambers/${id}`;
    const g = s('g', { class: 'node' + (S.sel === ref ? ' sel' : '') }, svg); g.style.cursor = 'pointer';
    g.addEventListener('click', () => select(ref));
    s('rect', { x: x - bw / 2, y: y - bh / 2, width: bw, height: bh, rx: 5, stroke: chamberColor(id) }, g);
    const fill = S.telemetry[`chamber.${id}.fill`] ?? 0;
    s('rect', { x: x - bw / 2 + 2, y: y + bh / 2 - 2 - (bh - 4) * fill, width: bw - 4, height: (bh - 4) * fill, rx: 3, class: 'pfill', 'data-fill': id }, g);
    s('text', { x, y: y - 6 }, g).textContent = ch.name.length > 11 ? ch.name.slice(0, 10) + '…' : ch.name;
    const pt = s('text', { x, y: y + 8, class: 'small', 'data-p': id }, g); pt.textContent = `${fmt((S.telemetry[`chamber.${id}.p`] ?? 0) / 1000, 1)} kPa`;
    const pumps = Object.entries(S.design.pumps).filter(([, p]) => p.chamber_id === id);
    pumps.forEach(([pid], k) => {
      const px = x + (k - (pumps.length - 1) / 2) * 16, py = y - bh / 2 - 22;
      s('line', { x1: px, y1: py + 6, x2: px, y2: y - bh / 2, stroke: '#3fb6a8' }, svg);
      const c = s('circle', { cx: px, cy: py, r: 6, class: 'pump' }, svg); c.style.cursor = 'pointer';
      c.addEventListener('click', () => select(`pumps/${pid}`));
      s('text', { x: px, y: py - 9, class: 'small', 'text-anchor': 'middle' }, svg).textContent = pid;
    });
  }
}
function updateNetworkLive() {
  const svg = $('network');
  for (const r of svg.querySelectorAll('[data-fill]')) {
    const id = r.dataset.fill; const fill = S.telemetry[`chamber.${id}.fill`] ?? 0; const bh = 34;
    const y0 = Number(r.getAttribute('y')) + Number(r.getAttribute('height'));
    r.setAttribute('height', (bh - 4) * fill); r.setAttribute('y', y0 - (bh - 4) * fill);
  }
  for (const t of svg.querySelectorAll('[data-p]')) t.textContent = `${fmt((S.telemetry[`chamber.${t.dataset.p}.p`] ?? 0) / 1000, 1)} kPa`;
  const live = document.getElementById('chamber-live');
  if (live && S.sel?.startsWith('chambers/')) live.replaceChildren(...chamberLive(S.sel.slice(9)));
}

// ---------------------------------------------------------------- Live controls (C6 names)
let sendTimer = null; const pending = {};
function sendControl(name, value) {
  pending[name] = value; clearTimeout(sendTimer);
  sendTimer = setTimeout(() => { const v = { ...pending }; for (const k in pending) delete pending[k]; cmd('set_controls', { values: v }, { quiet: true }); }, 30);
}
export function renderLive() {
  const box = $('live'); box.replaceChildren(); if (!S.design) return;
  const slider = (name, label, min, max, step, value, show) => {
    const val = h('span', { class: 'val' }, show(value));
    const r = h('input', { type: 'range', min, max, step, value, title: name });
    r.addEventListener('input', () => { val.textContent = show(Number(r.value)); S.controls[name] = Number(r.value); sendControl(name, Number(r.value)); });
    return h('div', { class: 'row' }, h('label', { title: name }, label), r, val);
  };
  for (const [cid, ch] of Object.entries(S.design.chambers)) {
    const name = `chamber.${cid}.target`;
    box.append(slider(name, ch.name, 0, 10000, 50, S.controls[name] ?? ch.ui.target, v => `${(v / 1000).toFixed(2)} kPa`));
  }
  const usedFabrics = new Set(Object.values(S.design.flaps).map(f => f.fabric_id));
  for (const fid of usedFabrics) {
    const name = `fabric.${fid}.stiff`;
    box.append(slider(name, `Stiff ×`, 0.25, 4, 0.05, S.controls[name] ?? 1, v => `${v.toFixed(2)}×`));
  }
  box.append(h('div', { class: 'note' }, 'Live controls are runtime only (not saved). Same names as OSC/MIDI channels.'));
}

on('design', () => { renderTree(); renderProps(); renderNetwork(); renderLive(); });
on('select', () => { renderTree(); renderProps(); renderNetwork(); });
on('tool', renderProps);
on('advanced', renderProps);
on('frame', updateNetworkLive);
new ResizeObserver(renderNetwork).observe($('network'));
