// 3D window: shows the latest frame from the (fake) backend, picking, maps.
import * as THREE from 'three';
import { OrbitControls } from '../vendor/three/OrbitControls.js';
import { S, on, emit, select, entity, entityColor, chamberColor } from './state.js';

const host = document.getElementById('canvas3d');
const legend = document.getElementById('legend');
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setClearColor(0x16181b);
host.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 200);
camera.up.set(0, 0, 1);                       // Design is Z-up (contract C1)
camera.position.set(4.2, -5.2, 3.4);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0, 0.7);
controls.enableDamping = true;

scene.add(new THREE.HemisphereLight(0xdfe8f0, 0x30343a, 1.6));
const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(3, -4, 6); scene.add(sun);
const grid = new THREE.GridHelper(10, 20, 0x3a4047, 0x262a2f); grid.rotation.x = Math.PI / 2; scene.add(grid);

const geom = new THREE.BufferGeometry();
const mat = new THREE.MeshStandardMaterial({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.75, metalness: 0.0,
                                             flatShading: false });
const mesh = new THREE.Mesh(geom, mat);
scene.add(mesh);

let haveRev = -1, entities = [], entOfVertex = new Uint16Array(0), values = new Float32Array(0), nverts = 0;
let lastFrameAt = 0, uiFps = 0;

const b64 = (s, T) => { const bin = atob(s); const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i); return new T(u8.buffer); };

// Colour maps. Tension uses a perceptual blue->red ramp; the scale is global (max of
// the frame; real solver: 99th percentile so that pinned feet do not wash the map out).
const RAMP = ['#2c3e91', '#2f7fbf', '#3fb6a8', '#a7d36b', '#f2c94c', '#f08a3c', '#d6443a'];
function ramp(t) {
  t = Math.min(1, Math.max(0, t)) * (RAMP.length - 1); const i = Math.min(RAMP.length - 2, Math.floor(t));
  return new THREE.Color(RAMP[i]).lerp(new THREE.Color(RAMP[i + 1]), t - i);
}

function colorize() {
  if (!nverts) return;
  const col = new Float32Array(nverts * 3);
  const maxT = Math.max(1, S.telemetry['sim.maxtension'] || 1);
  const cache = entities.map(ref => new THREE.Color(entityColor(ref)));
  const sel = entities.map(ref => ref === S.sel || (S.sel?.startsWith('chambers/') && ref.startsWith('ribs/') &&
                                                    entity(ref)?.chamber_id === S.sel.slice(9)));
  const fill = entities.map(ref => {
    const e = entity(ref); if (!e) return 0;
    if (ref.startsWith('ribs/')) return S.telemetry[`chamber.${e.chamber_id}.fill`] ?? 0;
    const a = entity(`ribs/${e.a.rib}`), b = entity(`ribs/${e.b.rib}`);
    return Math.min(S.telemetry[`chamber.${a?.chamber_id}.fill`] ?? 0, S.telemetry[`chamber.${b?.chamber_id}.fill`] ?? 0);
  });
  const hl = new THREE.Color('#ffd166');
  for (let v = 0; v < nverts; v++) {
    const e = entOfVertex[v];
    let c = S.map === 'tension' ? ramp(values[v] / maxT) : S.map === 'fill' ? ramp(fill[e]) : cache[e].clone();
    if (sel[e]) c = c.lerp(hl, 0.45);
    col[v * 3] = c.r; col[v * 3 + 1] = c.g; col[v * 3 + 2] = c.b;
  }
  geom.setAttribute('color', new THREE.BufferAttribute(col, 3));
  if (S.map === 'tension') {
    legend.hidden = false;
    const peak = S.telemetry['sim.peaktension'];
    legend.innerHTML = `Membrane tension (N/m) · ${S.fake ? 'illustrative' : 'max principal, solver'}${peak ? ` · peak ${peak.toFixed(0)}` : ''}<div class="bar" style="background:linear-gradient(90deg,${RAMP.join(',')})"></div>` +
      `<div class="ticks"><span>0</span><span>${(maxT / 2).toFixed(0)}</span><span>${maxT.toFixed(0)}</span></div>`;
  } else if (S.map === 'fill') {
    legend.hidden = false;
    legend.innerHTML = `Inflation (p / target)<div class="bar" style="background:linear-gradient(90deg,${RAMP.join(',')})"></div>` +
      `<div class="ticks"><span>0 %</span><span>50 %</span><span>100 %</span></div>`;
  } else legend.hidden = true;
}

function applyFrame(f) {
  const pos = b64(f.positions, Float32Array);
  values = b64(f.values, Float32Array);
  nverts = f.nverts;
  if (f.indices !== undefined) {
    geom.setIndex(new THREE.BufferAttribute(b64(f.indices, Uint32Array), 1));
    entOfVertex = b64(f.entity_of_vertex, Uint16Array);
    entities = f.entities; haveRev = f.rev;
  }
  geom.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geom.computeVertexNormals();
  geom.computeBoundingSphere();
  S.telemetry = f.telemetry;
  S.fake = !!f.fake; S.simStatus = f.status || {};
  if ('sim.run' in f.telemetry) S.running = f.telemetry['sim.run'] > 0;
  colorize();
  emit('frame');
}

async function poll() {
  try {
    const r = await fetch(`/api/frame?rev=${haveRev}`);
    const f = await r.json();
    if (f.rev !== S.rev && f.indices === undefined) haveRev = -1;  // design changed under us: refetch topology
    else applyFrame(f);
    const now = performance.now(); if (lastFrameAt) uiFps = 0.9 * uiFps + 0.1 * 1000 / (now - lastFrameAt); lastFrameAt = now;
    S.uiFps = uiFps;
  } catch (e) { /* server restarting: keep polling */ }
  setTimeout(poll, S.running ? 33 : 120);
}

// picking
const ray = new THREE.Raycaster(); const ndc = new THREE.Vector2(); let downAt = null;
renderer.domElement.addEventListener('pointerdown', e => { downAt = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener('pointerup', e => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 4 || e.button !== 0) return;
  const r = renderer.domElement.getBoundingClientRect();
  ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hit = ray.intersectObject(mesh)[0];
  select(hit ? entities[entOfVertex[hit.face.a]] : null);
});

function resize() {
  const r = host.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false);
  renderer.domElement.style.width = r.width + 'px'; renderer.domElement.style.height = r.height + 'px';
  camera.aspect = r.width / Math.max(1, r.height); camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(host);

export function frameAll() {
  geom.computeBoundingSphere(); const bs = geom.boundingSphere; if (!bs || !isFinite(bs.radius) || bs.radius === 0) return;
  const dir = camera.position.clone().sub(controls.target).normalize();
  controls.target.copy(bs.center);
  camera.position.copy(bs.center).addScaledVector(dir, bs.radius * 2.6);
}

function loop() { controls.update(); renderer.render(scene, camera); requestAnimationFrame(loop); }

document.getElementById('maps').addEventListener('click', e => {
  const m = e.target.closest('button')?.dataset.map; if (!m) return;
  S.map = m; emit('map');
});
on('map', () => { for (const b of document.querySelectorAll('#maps button')) b.classList.toggle('on', b.dataset.map === S.map); colorize(); });
on('select', colorize); on('design', colorize);

resize(); poll(); loop();
