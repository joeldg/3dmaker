import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { STLLoader } from './vendor/STLLoader.js';

const $ = (s, el = document) => el.querySelector(s);
const el = (tag, props = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in n ? (n[k] = v) : n.setAttribute(k, v);
  n.append(...kids.filter(k => k != null));
  return n;
};
const mm = v => (Math.round(v * 100) / 100).toString();

async function api(path, method = 'GET', body) {
  let r;
  try {
    r = await fetch('/api' + path, { method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body && JSON.stringify(body) });
  } catch { throw new Error('The viewer has stopped. Start it again, then reload this page.'); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'That didn\'t work. Check the values and try again.');
  return data;
}
let toastTimer;
function toast(text) {
  const t = $('#toast'); t.textContent = text; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 6000);
}
async function busy(text, job) {
  $('#busy').textContent = text; $('#busy').hidden = false;
  try { return await job(); } finally { $('#busy').hidden = true; }
}

/* ---------- 3D stage: Z is up, units are millimetres ---------- */
const stage = $('#stage'), canvas = $('#view');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(32, 1, 0.5, 6000);
camera.up.set(0, 0, 1);
const controls = new OrbitControls(camera, canvas);
scene.add(new THREE.HemisphereLight(0xffffff, 0x47635a, 1.5));
const key = new THREE.DirectionalLight(0xffffff, 2.1); key.position.set(-60, -90, 140); scene.add(key);
const fill = new THREE.DirectionalLight(0xffffff, 0.6); fill.position.set(120, 60, 30); scene.add(fill);
for (const [step, opacity] of [[1, .07], [10, .34]]) {
  const half = step === 1 ? 60 : 130, p = [];
  for (let i = -half; i <= half; i += step) p.push(-half, i, 0, half, i, 0, i, -half, 0, i, half, 0);
  const g = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  const lines = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xf0cf4e, transparent: true, opacity, depthWrite: false }));
  lines.position.z = -0.05; scene.add(lines);
}
const material = new THREE.MeshStandardMaterial({ color: 0xece9df, roughness: .62, flatShading: true });
const edgeMaterial = new THREE.LineBasicMaterial({ color: 0x22302b, transparent: true, opacity: .55 });
const marks = new THREE.Group(); scene.add(marks);
let mesh, edges, dirty = true;
const redraw = () => (dirty = true);
controls.addEventListener('change', redraw);

function resize() {
  const w = stage.clientWidth, h = stage.clientHeight;
  renderer.setSize(w, h, false); camera.aspect = w / Math.max(h, 1); camera.updateProjectionMatrix(); redraw();
}
new ResizeObserver(resize).observe(stage);
renderer.setAnimationLoop(() => { if (dirty) { dirty = false; renderer.render(scene, camera); placeTag(); } });

const VIEWS = { iso: [-.65, -1, .75], top: [0, -.0001, 1], front: [0, -1, 0], right: [1, 0, 0] };
function look(name) {
  if (!mesh) return;
  const ball = mesh.geometry.boundingSphere, fov = camera.fov * Math.PI / 360;
  const dist = ball.radius / Math.sin(Math.min(fov, Math.atan(Math.tan(fov) * camera.aspect))) * 1.12;
  controls.target.copy(ball.center);
  camera.position.copy(ball.center).addScaledVector(new THREE.Vector3(...VIEWS[name]).normalize(), dist);
  controls.update(); redraw();
}
for (const b of document.querySelectorAll('[data-view]')) b.onclick = () => look(b.dataset.view);

let loadId = 0;
async function showMesh(url, keepView) {
  const id = ++loadId;
  const geo = url && await new STLLoader().loadAsync(url);
  if (id !== loadId) return;  // a newer choice was made meanwhile
  for (const o of [mesh, edges]) if (o) { scene.remove(o); o.geometry.dispose(); }
  mesh = edges = null; clearMarks();
  if (geo) {
    geo.computeBoundingSphere(); geo.computeBoundingBox();
    mesh = new THREE.Mesh(geo, material);
    edges = new THREE.LineSegments(new THREE.EdgesGeometry(geo, 28), edgeMaterial);
    scene.add(mesh, edges);
    if (!keepView) look('iso');
  }
  redraw();
}

/* ---------- measuring: click two points, corners attract ---------- */
let measuring = false, picks = [];
const ray = new THREE.Raycaster();
function clearMarks() {
  picks = []; marks.clear(); $('#tag').hidden = true;
  $('#reading').hidden = !measuring;
  $('#reading').textContent = 'Click two points on the part. Clicks near a corner snap to it.';
  redraw();
}
$('#measure').onclick = e => {
  measuring = !measuring; e.target.setAttribute('aria-pressed', measuring);
  stage.classList.toggle('measuring', measuring); clearMarks();
};
const toScreen = v => { const p = v.clone().project(camera); return [(p.x + 1) / 2 * stage.clientWidth, (1 - p.y) / 2 * stage.clientHeight]; };
let down;
canvas.addEventListener('pointerdown', e => (down = [e.clientX, e.clientY]));
canvas.addEventListener('pointerup', e => {
  if (!measuring || !mesh || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
  const box = canvas.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
  ray.setFromCamera(new THREE.Vector2(x / box.width * 2 - 1, 1 - y / box.height * 2), camera);
  const hit = ray.intersectObject(mesh)[0];
  if (!hit) return;
  // Snap to the ends of nearby visible edges, never to the mesh's hidden triangulation.
  let best = hit.point, near = 13;
  const pos = edges.geometry.attributes.position, v = new THREE.Vector3(), reach = hit.distance * .06;
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    if (v.distanceTo(hit.point) > reach) continue;
    const [sx, sy] = toScreen(v), d = Math.hypot(sx - x, sy - y);
    if (d < near) { near = d; best = v.clone(); }
  }
  if (picks.length === 2) clearMarks();
  picks.push(best);
  const dot = new THREE.Mesh(new THREE.SphereGeometry(hit.distance * .006, 16, 12), new THREE.MeshBasicMaterial({ color: 0xf0cf4e, depthTest: false }));
  dot.position.copy(best); dot.renderOrder = 2; marks.add(dot);
  if (picks.length === 2) {
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(picks), new THREE.LineBasicMaterial({ color: 0xf0cf4e, depthTest: false }));
    line.renderOrder = 2; marks.add(line);
    const d = picks[1].clone().sub(picks[0]), total = `${d.length().toFixed(2)} mm`;
    $('#reading').replaceChildren(el('b', {}, total), el('span', {}, `X ${Math.abs(d.x).toFixed(2)}   Y ${Math.abs(d.y).toFixed(2)}   Z ${Math.abs(d.z).toFixed(2)}`));
    $('#tag').textContent = total; $('#tag').hidden = false;
  }
  redraw();
});
function placeTag() {
  if (picks.length !== 2) return;
  const [x, y] = toScreen(picks[0].clone().add(picks[1]).multiplyScalar(.5));
  $('#tag').style.left = x + 'px'; $('#tag').style.top = y + 'px';
}

/* ---------- library ---------- */
let current, variant = 'part', printers = [], slicers = [];
const STATUS = { measuring: 'Measuring', modelling: 'Modelling', 'fit-test': 'Fit testing', printed: 'Printed', done: 'Done', example: 'Example', ready: '' };
const KIND = { broken: 'Replacing a broken part', duplicate: 'Copying a part', missing: 'Making a missing part', gauge: 'Measuring tool' };

async function loadList() {
  const parts = await api('/parts'), box = $('#parts');
  box.replaceChildren();
  for (const [group, title] of [['parts', 'Parts'], ['kit', 'Measuring kit']]) {
    box.append(el('h2', {}, title));
    const list = parts.filter(p => p.group === group);
    if (!list.length) box.append(el('p', { className: 'links' }, 'None yet.'));
    for (const p of list) {
      const b = el('button', { onclick: () => select(p.slug) }, p.meta.name, STATUS[p.meta.status] ? el('small', {}, STATUS[p.meta.status]) : null);
      b.dataset.slug = p.slug; b.setAttribute('aria-current', p.slug === current?.slug); box.append(b);
    }
  }
  return parts;
}

async function select(slug, keepView = false) {
  const part = await api('/parts/' + encodeURIComponent(slug)).catch(e => (toast(e.message), null));
  if (!part) return;
  if (current?.slug !== slug) variant = 'part';
  current = part; history.replaceState(null, '', '#' + slug);
  if (!part.report?.variants[variant]) variant = 'part';
  for (const b of document.querySelectorAll('#parts button')) b.setAttribute('aria-current', b.dataset.slug === slug);
  drawVariants(); drawPanel();
  $('#empty').hidden = part.built;
  $('#empty').textContent = part.built ? '' : 'Not built yet. Choose Build in the panel.';
  await showMesh(part.built && `/api/parts/${slug}/files/${variant}.stl`, keepView);
}

function drawVariants() {
  const have = Object.keys(current.report?.variants ?? {});
  $('#variants').replaceChildren(...(have.length < 2 ? [] : have.map(v => {
    const b = el('button', { onclick: () => { variant = v; drawVariants(); drawPanel(); showMesh(`/api/parts/${current.slug}/files/${v}.stl`); } }, v === 'part' ? 'Whole part' : 'Fit test');
    b.setAttribute('aria-pressed', v === variant); return b;
  })));
}

/* ---------- details panel ---------- */
function drawPanel() {
  const { meta, report, built, stale } = current, panel = $('#panel'), r = report?.variants?.[variant];
  const sub = [KIND[meta.kind], meta.device, meta.material].filter(Boolean).join(', ');
  panel.replaceChildren(el('header', {}, el('h2', {}, meta.name), sub ? el('p', {}, sub) : null,
    meta.use ? el('p', { style: 'margin-top:8px;color:inherit' }, meta.use) : null,
    meta.caution ? el('p', { className: 'note' }, meta.caution) : null,
    meta.error ? el('p', { className: 'note bad' }, meta.error) : null,
    stale ? el('p', { className: 'note' }, 'model.py has changed since this was built. Rebuild to see the changes.') : null));
  if (r) panel.append(el('section', {}, el('h3', {}, 'Size'),
    el('p', { className: 'size' }, r.size_mm.map(mm).join(' × ') + ' mm'),
    el('p', { className: 'facts' }, `${mm(r.volume_cm3)} cm³${r.bodies > 1 ? `, ${r.bodies} separate pieces` : ''}`),
    ...(r.warnings.length ? r.warnings.map(w => el('p', { className: 'note' }, w)) : [el('p', { className: 'ok' }, 'No printing problems found.')])));
  panel.append(dimensions());
  if (built) { panel.append(exportsSection(), el('section', { id: 'print' })); drawPrint(); }
  if (current.notes) panel.append(el('section', {}, el('details', {}, el('summary', {}, 'Notes'), el('pre', { style: 'margin-top:8px' }, current.notes))));
}

function dimensions() {
  const dims = current.report?.params ?? [], section = el('section', {}, el('h3', {}, 'Dimensions'));
  const form = el('form'), err = el('p', { className: 'error', hidden: true }), inputs = {};
  err.setAttribute('role', 'alert');
  const go = el('button', { className: 'primary' }, dims.length ? 'Apply and rebuild' : 'Build');
  const update = () => { if (dims.length) go.disabled = !current.stale && !dims.some(d => Number(inputs[d.name].value) !== d.current); };
  for (const d of dims) {
    const i = inputs[d.name] = el('input', { type: 'number', value: mm(d.current), min: d.min, max: d.max, step: 'any', required: true, id: 'd-' + d.name });
    i.value = d.current;
    const row = el('div', { className: 'dim' }, el('label', { htmlFor: i.id }, d.label, d.source === 'guess' ? el('span', { className: 'guess' }, ' (guess, measure this)') : null),
      el('div', { className: 'unit' }, i, el('span', {}, d.unit)), d.note ? el('small', {}, d.note) : null);
    i.oninput = () => { row.classList.toggle('changed', Number(i.value) !== d.current); update(); };
    form.append(row);
  }
  const save = async params => {
    err.hidden = true;
    try {
      await busy('Rebuilding…', () => api(`/parts/${current.slug}/build`, 'POST', { params }));
      await select(current.slug, true); toast('Rebuilt. The export files are up to date.');
    } catch (e) { err.textContent = e.message + (current.built ? '\nThe last good version is still in place.' : ''); err.hidden = false; }
  };
  form.onsubmit = e => {
    e.preventDefault();
    const params = { ...current.saved };
    for (const d of dims) { const v = Number(inputs[d.name].value); if (v !== d.current) params[d.name] = v; }
    save(dims.length ? params : null);
  };
  const reset = Object.keys(current.saved).length ? el('button', { type: 'button', className: 'btn', onclick: () => save({}) }, 'Reset to original') : null;
  form.append(el('div', { className: 'row' }, go, reset), err);
  update(); section.append(form); return section;
}

function exportsSection() {
  const files = current.files.filter(f => f.variant === variant);
  const open = el('div', { className: 'row' }, ...slicers.map(s => el('button', {
    className: 'btn', onclick: () => api('/open', 'POST', { slug: current.slug, variant, slicer: s.id }).then(r => toast(r.message), e => toast(e.message)),
  }, 'Open in ' + s.name)));
  return el('section', {}, el('h3', {}, 'Export'),
    el('div', { className: 'row', style: 'margin-top:0' }, ...files.map(f => el('a', { className: 'btn', href: `/api/parts/${current.slug}/files/${f.variant}.${f.ext}`, download: f.name }, f.ext.toUpperCase()))), open);
}

/* ---------- printing ---------- */
let chosen; try { chosen = localStorage.getItem('printer'); } catch {}
async function drawPrint() {
  const box = $('#print'), slug = current.slug, v = variant;
  const add = el('button', { className: 'linkish', onclick: () => editPrinter() }, 'Add a printer');
  if (!printers.length) {
    box.replaceChildren(el('h3', {}, 'Print'), slicers.length
      ? el('p', { className: 'facts' }, 'Set up a printer once, then slice and print from here.')
      : el('p', { className: 'facts' }, 'No slicer was found on this computer. Install Bambu Studio, Snapmaker Orca or OrcaSlicer, then restart the viewer.'),
    slicers.length ? el('div', { className: 'row' }, el('button', { className: 'btn', onclick: () => editPrinter() }, 'Add a printer')) : null);
    return;
  }
  const p = printers.find(p => p.id === chosen) ?? printers[0]; chosen = p.id;
  const pick = el('select', { ariaLabel: 'Printer', onchange: e => { chosen = e.target.value; try { localStorage.setItem('printer', chosen); } catch {} drawPrint(); } },
    ...printers.map(q => el('option', { value: q.id, selected: q.id === p.id }, q.name)));
  const state = el('p', { className: 'facts', style: 'margin-top:8px' }, 'Checking…'), row = el('div', { className: 'row' }), err = el('p', { className: 'error', hidden: true });
  err.setAttribute('role', 'alert');
  const wants = current.meta.material?.trim().split(/[ ,/]/)[0], mismatch = wants && !p.filament.toUpperCase().includes(wants.toUpperCase())
    ? el('p', { className: 'note' }, `This part is meant to be ${current.meta.material}. The printer is set up for ${p.filament}.`) : '';
  box.replaceChildren(el('h3', {}, 'Print', add), pick, el('p', { className: 'facts', style: 'margin-top:6px' }, `${p.process}, ${p.filament} `,
    el('button', { className: 'linkish', onclick: () => editPrinter(p) }, 'Change')), mismatch, state, row, err);
  const fail = e => { err.textContent = e.message; err.hidden = false; };
  let s; try { s = await api(`/sliced?slug=${slug}&variant=${v}&printer=${p.id}`); } catch (e) { state.hidden = true; return fail(e); }
  if (!box.isConnected || slug !== current.slug) return;
  state.textContent = s.ready ? ['Sliced', s.time, s.grams && `${s.grams} g`].filter(Boolean).join(', ') + '.' : s.reason;
  const slice = el('button', { className: s.ready ? 'btn' : 'primary', onclick: async () => {
    err.hidden = true;
    try { await busy('Slicing…', () => api('/slice', 'POST', { slug, variant: v, printer: p.id })); drawPrint(); } catch (e) { fail(e); }
  } }, s.ready ? 'Slice again' : 'Slice');
  row.append(s.ready ? el('button', { className: 'primary', onclick: () => confirmPrint(p, s, v) }, p.send === 'moonraker' ? 'Print…' : 'Send to print app…') : '', slice);
}

async function confirmPrint(p, s, v) {
  const d = $('#print-dialog'), form = $('#print-form'), direct = p.send === 'moonraker', go = $('.primary', form), err = $('.error', form), box = $('input', form);
  $('h2', d).textContent = direct ? `Start printing on ${p.name}?` : `Send to ${p.name}'s print app?`;
  $('.check span', d).textContent = direct ? 'The bed is empty and the right filament is loaded.' : 'I\'ll check the preview and press Print there.';
  go.textContent = direct ? 'Start print' : 'Send'; go.disabled = true; box.checked = false; err.hidden = true;
  const live = el('dd', {}, direct ? 'Checking…' : '');
  const facts = [['Part', `${current.meta.name}${v === 'fit-test' ? ' (fit test)' : ''}`], ['Quality', p.process], ['Filament', p.filament], ['Time', s.time || 'Unknown'], ['Weight', s.grams ? s.grams + ' g' : 'Unknown']];
  $('dl', d).replaceChildren(...facts.flatMap(([a, b]) => [el('dt', {}, a), el('dd', {}, b)]), ...(direct ? [el('dt', {}, 'Printer is'), live] : []));
  let ready = !direct; const sync = () => (go.disabled = !(ready && box.checked)); box.onchange = sync;
  d.showModal();
  form.onsubmit = async e => {
    e.preventDefault(); go.disabled = true; err.hidden = true;
    try { const r = await api('/print', 'POST', { slug: current.slug, variant: v, printer: p.id, confirmed: true }); d.close(); toast(r.message); }
    catch (x) { err.textContent = x.message; err.hidden = false; box.checked = false; }
  };
  if (direct) try {
    const st = await api(`/printers/${p.id}/status`); ready = st.ready;
    live.textContent = st.ready ? 'Idle and ready' : { printing: 'Busy printing', paused: 'Paused mid-print' }[st.state] ?? `Not ready (${st.state})`; sync();
  } catch (x) { live.textContent = 'Not reachable'; err.textContent = x.message; err.hidden = false; }
}

let editId = 0;
async function editPrinter(p) {
  const d = $('#printer-dialog'), form = $('#printer-form'), f = form.elements, err = $('.error', form);
  form.reset(); err.hidden = true;
  const fill = (sel, items, want) => { sel.replaceChildren(...items.map(([v, t]) => el('option', { value: v }, t))); if (items.some(([v]) => v === want)) sel.value = want; };
  const net = () => ($('#network').hidden = f.send.value !== 'moonraker');
  const loadOptions = async (want = {}, id = ++editId) => {
    if (!f.machine.value) return fill(f.process, []), fill(f.filament, []);
    const [vendor, machine] = JSON.parse(f.machine.value);
    const o = await api(`/slicers/${f.slicer.value}/options?vendor=${encodeURIComponent(vendor)}&machine=${encodeURIComponent(machine)}`);
    if (id !== editId) return;  // a newer choice was made meanwhile
    for (const [sel, names, pick] of [[f.process, o.processes, want.process ?? o.default_process], [f.filament, o.filaments, want.filament ?? o.default_filament]])
      fill(sel, [...(names.includes(pick) ? [] : [['', 'Choose…']]), ...names.map(x => [x, x])], pick);
  };
  const loadMachines = async (want = {}) => {
    const id = ++editId;
    fill(f.machine, [['', 'Loading…']]); fill(f.process, []); fill(f.filament, []);
    const list = await api(`/slicers/${f.slicer.value}/machines`);
    if (id !== editId) return;
    fill(f.machine, [['', 'Choose…'], ...list.map(m => [JSON.stringify([m.vendor, m.name]), m.name])], want.machine && JSON.stringify([want.vendor, want.machine]));
    if (!want.send) f.send.value = { bambu: 'bambu', snapmaker: 'moonraker' }[f.slicer.value] ?? 'slicer';
    net(); await loadOptions(want);
  };
  const guard = job => job.catch(e => { err.textContent = e.message; err.hidden = false; });
  fill(f.slicer, slicers.map(s => [s.id, s.name]), p?.slicer);
  if (p) { f.name.value = p.name; f.send.value = p.send; f.host.value = p.host; f.api_key.placeholder = p.has_key ? 'Saved. Leave empty to keep it.' : ''; }
  f.slicer.onchange = () => guard(loadMachines()); f.machine.onchange = () => guard(loadOptions()); f.send.onchange = net;
  const del = $('#remove-printer'); del.hidden = !p;
  const done = async () => { printers = await api('/printers'); d.close(); drawPrint(); };
  del.onclick = () => guard(api('/printers/' + p.id, 'DELETE').then(done));
  form.onsubmit = e => {
    e.preventDefault(); err.hidden = true;
    const [vendor, machine] = JSON.parse(f.machine.value || '["",""]');
    const body = { name: f.name.value, slicer: f.slicer.value, vendor, machine, process: f.process.value, filament: f.filament.value, send: f.send.value, host: f.host.value, api_key: f.api_key.value };
    guard(api(p ? '/printers/' + p.id : '/printers', p ? 'PUT' : 'POST', body).then(r => { chosen = r.id; return done(); }));
  };
  d.showModal(); await guard(loadMachines(p));
}
for (const b of document.querySelectorAll('[data-close]')) b.onclick = () => b.closest('dialog').close();

/* ---------- start ---------- */
try {
  [slicers, printers] = await Promise.all([api('/slicers'), api('/printers')]);
  const parts = await loadList(), want = decodeURIComponent(location.hash.slice(1));
  const first = parts.find(p => p.slug === want) ?? parts[0];
  if (first) await select(first.slug); else { $('#empty').textContent = 'No parts yet. Ask Claude to start one.'; $('#empty').hidden = false; }
} catch (e) { $('#empty').textContent = e.message; $('#empty').hidden = false; }
// Pick up parts that Claude adds or rebuilds while this page is open.
addEventListener('focus', async () => {
  if (document.querySelector('dialog[open]') || document.querySelector('.changed') || !current) return;
  try {
    await loadList();
    const now = await api('/parts/' + current.slug);
    if (JSON.stringify([now.report, now.meta, now.notes, now.stale]) !== JSON.stringify([current.report, current.meta, current.notes, current.stale])) await select(current.slug, true);
  } catch {}
});
