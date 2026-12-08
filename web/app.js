'use strict';
// VACORE Studio: three panels (Code, Result, Tutor) on top of the local VACORE API.
const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="vacore-token"]').content;
const previewKey = document.querySelector('meta[name="vacore-preview"]').content;
// 'auto' and 'ollama' stay on this PC unless the user ticks cloud providers for 'auto'.
const isRemote = p => !['ollama', 'auto'].includes(p);
const CLOUD = ['groq', 'gemini', 'openrouter', 'mistral', 'deepseek', 'cerebras', 'openai', 'anthropic'];
const CLOUD_LABEL = {groq: 'Groq', gemini: 'Gemini', openrouter: 'OpenRouter', mistral: 'Mistral', deepseek: 'DeepSeek', cerebras: 'Cerebras', openai: 'OpenAI', anthropic: 'Claude'};
const EDIT_MODES = ['builder', 'coder', 'debug'];
const MAX_CONTEXT_FILES = 8, MAX_CONTEXT_BYTES = 48000;
const RUN_LABEL = {builder: 'Construir', coder: 'Modificar', debug: 'Reparar', tutor: 'Explicar', architect: 'Analizar', review: 'Revisar'};

const state = {
  allow: new Set(), projects: [], pid: '', tree: [], picked: new Set(), file: null, dirty: false,
  runId: null, run: null, change: null, poll: null, models: null, pending: false,
  logs: [], view: 'studio',
};

// ---------- helpers ----------
const el = (tag, text, cls) => { const x = document.createElement(tag); if (text !== undefined) x.textContent = text; if (cls) x.className = cls; return x; };
function notice(text, error = false) { $('notice').textContent = text; $('notice').classList.toggle('error', error); }
async function api(path, body) {
  const opts = {headers: {'X-Vacore-Token': token}};
  if (body !== undefined) { opts.method = 'POST'; opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  const r = await fetch('/api/' + path, opts);
  const d = await r.json();
  if (!r.ok) throw Error(d.error || `HTTP ${r.status}`);
  return d;
}
const safe = fn => async (...args) => { try { await fn(...args); } catch (e) { notice(e.message, true); } };
const url = p => `projects/${encodeURIComponent(state.pid)}/${p}`;
function requireProject() { if (!state.pid) throw Error('Crea un proyecto nuevo o abre una carpeta primero.'); }
function btn(text, fn, cls = 'secondary') { const b = el('button', text, cls); b.onclick = safe(fn); return b; }
const confirmDiscard = () => !state.dirty || confirm('Tienes una edición sin guardar como cambio. ¿Descartarla?');

// ---------- views ----------
function setView(name) {
  state.view = name;
  document.querySelectorAll('.view').forEach(x => x.classList.toggle('active', x.id === name));
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('active', x.dataset.view === name));
  if (name === 'memory') safe(loadMemory)();
  if (name === 'history') safe(loadHistory)();
}
document.querySelectorAll('.tab').forEach(b => b.onclick = () => setView(b.dataset.view));

// ---------- projects ----------
async function loadProjects() {
  state.projects = await api('projects');
  $('project').replaceChildren(new Option('Seleccionar proyecto', ''));
  state.projects.forEach(p => $('project').add(new Option(p.name, p.id)));
  if (state.pid && state.projects.some(p => p.id === state.pid)) $('project').value = state.pid;
  else if (state.projects.length) await selectProject(state.projects[0].id);
}
// After a reload, show the latest run again (its lesson and any change still waiting for approval).
async function restoreLastRun() {
  const p = state.pid;
  const rows = await api(url('runs'));
  if (p !== state.pid || !rows.length) return;
  await showRun(rows[0].id);
  const r = state.run;
  if (!r || ['queued', 'running'].includes(r.status)) return;
  renderLesson(r);
  const pending = r.changes.find(c => c.state === 'pending');
  if (pending) {
    await openChange(pending.id);
    notice('Recuperé tu última ejecución: tiene cambios pendientes. Revísalos y pulsa «Aplicar todos».');
  }
}
async function selectProject(id) {
  if (!confirmDiscard()) { $('project').value = state.pid; return; }
  Object.assign(state, {pid: id, runId: null, run: null, change: null, file: null, dirty: false});
  clearTimeout(state.poll); state.picked.clear();
  $('project').value = id;
  $('root').textContent = state.projects.find(x => x.id === id)?.root || '';
  closeEditor(); renderRun(); renderLesson(null);
  await loadTree();
  $('mode').value = state.tree.length ? 'coder' : 'builder'; updateRunLabel();
  refreshPreview();
  await restoreLastRun();
  if (state.view === 'memory') await loadMemory();
  if (state.view === 'history') await loadHistory();
}
$('project').onchange = safe(() => selectProject($('project').value));
$('newProject').onclick = () => { $('newName').value = ''; $('newDialog').showModal(); };
$('closeNew').onclick = () => $('newDialog').close();
$('newForm').onsubmit = safe(async e => {
  e.preventDefault();
  const p = await api('projects/new', {name: $('newName').value});
  $('newDialog').close(); state.pid = p.id;
  await loadProjects(); await selectProject(p.id);
  $('mode').value = 'builder'; updateRunLabel(); $('objective').focus();
  notice('Proyecto creado en ' + p.root + '. Describe qué quieres construir y pulsa Construir.');
});
$('addProject').onclick = () => $('projectDialog').showModal();
$('closeDialog').onclick = () => $('projectDialog').close();
$('projectForm').onsubmit = safe(async e => {
  e.preventDefault();
  const p = await api('projects', {path: $('projectPath').value, name: $('projectName').value});
  $('projectDialog').close(); state.pid = p.id;
  await loadProjects(); await selectProject(p.id);
  notice('Carpeta abierta. No se modificó ningún archivo.');
});

// ---------- file tree and context ----------
async function loadTree() {
  if (!state.pid) { state.tree = []; renderTree(); return; }
  const p = state.pid, d = await api(url('tree'));
  if (p !== state.pid) return;
  state.tree = d.files;
  state.picked = new Set([...state.picked].filter(x => state.tree.some(f => f.path === x)));
  renderTree();
}
function renderTree() {
  const t = $('tree'); t.replaceChildren();
  const q = $('filter').value.toLowerCase();
  for (const f of state.tree.filter(f => f.path.toLowerCase().includes(q))) {
    const row = el('div', undefined, 'file-row' + (state.file?.path === f.path ? ' current' : ''));
    const c = el('input'); c.type = 'checkbox'; c.checked = state.picked.has(f.path);
    c.title = 'Incluir siempre como contexto'; c.setAttribute('aria-label', 'Incluir ' + f.path);
    c.onchange = () => {
      if (c.checked && state.picked.size >= MAX_CONTEXT_FILES) { c.checked = false; notice('Máximo ocho archivos.', true); return; }
      c.checked ? state.picked.add(f.path) : state.picked.delete(f.path); renderContextInfo();
    };
    const b = btn(f.path, () => openFile(f.path)); b.title = f.path;
    row.append(c, b); t.append(row);
  }
  if (!t.children.length) t.append(el('p', state.pid ? 'Proyecto vacío. Pulsa Construir para crearlo.' : 'Crea o abre un proyecto para empezar.', 'empty'));
  renderContextInfo();
}
// Files sent to the model: the ones you tick, or else the main project files up to 8 files / 48 KB.
function contextFiles() {
  if (state.picked.size) return [...state.picked];
  const rank = p => ['index.html', 'style.css', 'app.js', 'script.js', 'main.js'].indexOf(p.toLowerCase());
  const files = [...state.tree].sort((a, b) => {
    const ra = rank(a.path), rb = rank(b.path);
    return (ra < 0 ? 99 : ra) - (rb < 0 ? 99 : rb) || a.bytes - b.bytes;
  });
  const out = []; let total = 0;
  for (const f of files) {
    if (out.length >= MAX_CONTEXT_FILES || total + f.bytes > MAX_CONTEXT_BYTES) continue;
    out.push(f.path); total += f.bytes;
  }
  return out;
}
function renderContextInfo() {
  $('selected').textContent = state.picked.size
    ? `${state.picked.size} archivo(s) marcados como contexto`
    : `Contexto automático: ${contextFiles().length} archivo(s)`;
}
$('filter').oninput = renderTree;
$('refreshTree').onclick = safe(loadTree);

// ---------- editor ----------
async function openFile(path) {
  if (!confirmDiscard()) return;
  const p = state.pid, d = await api(url('file?path=' + encodeURIComponent(path)));
  if (p !== state.pid) return;
  state.file = d; state.dirty = false; updateEditor();
}
function updateEditor() {
  $('fileName').textContent = state.file.path;
  $('editor').disabled = false; $('editor').value = state.file.content;
  $('fileState').textContent = state.file.hash ? 'Guardado' : 'Nuevo';
  $('stageFile').disabled = false; $('explainSel').disabled = !state.file.hash;
  renderTree();
}
function closeEditor() {
  state.file = null; state.dirty = false;
  $('editor').value = ''; $('editor').disabled = true;
  $('fileName').textContent = 'Sin archivo abierto'; $('fileState').textContent = '—';
  $('stageFile').disabled = $('explainSel').disabled = true;
}
function markDirty() { state.dirty = true; $('fileState').textContent = 'Sin guardar'; }
$('editor').oninput = markDirty;
$('editor').onkeydown = e => {
  if (e.key !== 'Tab') return;
  e.preventDefault(); e.target.setRangeText('    ', e.target.selectionStart, e.target.selectionEnd, 'end'); markDirty();
};
$('newFile').onclick = safe(() => {
  requireProject(); if (!confirmDiscard()) return;
  const path = prompt('Ruta del archivo nuevo (ej. js/utilidades.js):'); if (!path) return;
  state.file = {path, content: '', hash: null}; state.dirty = false; updateEditor();
});
$('stageFile').onclick = safe(async () => {
  requireProject(); if (!state.file) return;
  const d = await api(url('manual'), {path: state.file.path, content: $('editor').value, hash: state.file.hash});
  state.dirty = false; $('fileState').textContent = 'Cambio preparado';
  await showRun(d.id); notice('Edición guardada como cambio. Revísala y pulsa Aplicar.');
});
$('explainSel').onclick = safe(async () => {
  if (!state.file?.hash) return;
  const ed = $('editor');
  let text = ed.value.slice(ed.selectionStart, ed.selectionEnd);
  if (!text.trim()) text = ed.value; // no selection: explain the whole file
  if (text.length > 8000) throw Error('Selecciona un fragmento más corto (máximo 8000 caracteres).');
  const q = $('question').value.trim() || 'Explícame este código paso a paso.';
  await startRun('tutor', q, {files: [state.file.path], selection: {path: state.file.path, text}});
});

// ---------- models ----------
async function detect() {
  state.models = await api('models');
  $('lock').textContent = state.models.paid_locked ? 'APIs de pago bloqueadas' : 'API de pago habilitada';
  $('lock').classList.toggle('warn', !state.models.paid_locked);
  $('providerStatus').textContent = JSON.stringify(state.models, null, 2);
  renderModels();
}
// What the UI knows about each cloud provider: usable models, class and what is still missing.
function cloudInfo(id) {
  const m = state.models || {};
  if (m.compat?.[id]) return {...m.compat[id], label: CLOUD_LABEL[id]};
  const o = m[id];
  if (!o) return {label: CLOUD_LABEL[id], available: false, models: [], class: 'paid', missing: []};
  return {label: CLOUD_LABEL[id], available: !!o.available, models: o.available && o.model ? [o.model] : [], class: 'paid',
          missing: o.available ? [] : [id === 'anthropic' && o.sdk_installed === false ? 'pip install anthropic' : 'VACORE_ALLOW_REMOTE / VACORE_ALLOW_PAID']};
}
function renderAutoBox() {
  const box = $('autoProviders'); box.replaceChildren();
  for (const id of CLOUD) {
    const info = cloudInfo(id);
    const l = el('label', undefined, 'check' + (info.available ? '' : ' off')), c = el('input'); c.type = 'checkbox';
    c.disabled = !info.available; c.checked = info.available && state.allow.has(id);
    c.onchange = () => { c.checked ? state.allow.add(id) : state.allow.delete(id); updateConsent(); };
    l.title = info.available ? info.note || '' : 'Falta configurar: ' + (info.missing || []).join(', ');
    l.append(c, document.createTextNode(` ${info.label} (${info.class === 'free' ? 'gratis con límites' : 'de pago'})`));
    box.append(l);
  }
}
// The consent box only appears when something would leave this PC.
function updateConsent() {
  const p = $('provider').value, auto = p === 'auto', names = [...state.allow].map(x => CLOUD_LABEL[x]).join(', ');
  const need = auto ? state.allow.size > 0 : isRemote(p);
  $('remoteLabel').hidden = !need;
  $('consentText').textContent = auto
    ? `Autorizo que VACORE envíe el encargo y los archivos del proyecto a: ${names}. Los planes gratis pueden usar tus datos y los de pago pueden cobrar.`
    : `Autorizo enviar el encargo y los archivos del proyecto a ${CLOUD_LABEL[p] || p}. Puede usar tus datos o cobrar según el plan.`;
  if (!need) $('consent').checked = false;
}
function renderModels() {
  const p = $('provider').value, m = state.models, old = $('model').value, auto = p === 'auto';
  let list = [];
  if (p === 'ollama') list = m?.ollama?.models || [];
  else if (isRemote(p)) list = cloudInfo(p).models;
  $('autoBox').hidden = !auto; $('model').disabled = auto;
  if (auto) { renderAutoBox(); $('model').replaceChildren(new Option('VACORE elige', '')); }
  else {
    $('model').replaceChildren(new Option(list.length ? 'Seleccionar modelo' : 'No disponible', ''));
    list.forEach(x => $('model').add(new Option(x, x)));
    $('model').value = list.includes(old) ? old : list[0] || '';
  }
  $('consent').checked = false; updateConsent();
  if (!auto && !list.length) {
    const info = isRemote(p) ? cloudInfo(p) : null;
    notice(p === 'ollama' ? 'Abre Ollama e instala un modelo: ollama pull qwen2.5-coder:3b'
      : `${info.label} no está disponible. Falta configurar: ${(info.missing || []).join(', ') || 'modelos'} (ver Configuración).`);
  }
}
$('detect').onclick = safe(detect);
$('detectSettings').onclick = safe(detect);
$('provider').onchange = renderModels;

// ---------- runs ----------
function updateRunLabel() { $('run').textContent = RUN_LABEL[$('mode').value] || 'Ejecutar'; }
$('mode').onchange = updateRunLabel;

async function startRun(mode, objective, extra = {}) {
  requireProject();
  if (state.pending) return;
  const provider = $('provider').value, model = $('model').value, consent = $('consent').checked;
  if (provider !== 'auto' && !model) throw Error('Selecciona un modelo (pulsa ↻ para detectarlos).');
  if (!objective.trim()) throw Error('Escribe qué quieres construir, cambiar o preguntar.');
  const allow = provider === 'auto' ? [...state.allow] : [];
  if (isRemote(provider) || allow.length) {
    if (!consent) throw Error('Marca la casilla de autorización para enviar datos a la nube.');
    const who = allow.length ? allow.map(x => CLOUD_LABEL[x]).join(', ') : CLOUD_LABEL[provider];
    if (!confirm(`Se podrán enviar el encargo y los archivos de contexto a: ${who}. Puede usar tus datos o tener costo. ¿Continuar?`)) return;
  }
  const body = {
    mode, provider, model, objective, consent,
    files: extra.files ?? contextFiles(),
    include_tree: true, include_memory: $('includeMemory').checked,
    tutor_level: $('tutorLevel').value,
  };
  if (provider === 'auto') { body.auto_providers = allow; body.priority = $('priority').value; }
  if (extra.errors) body.errors = extra.errors;
  if (extra.selection) body.selection = extra.selection;
  state.pending = true; $('run').disabled = true;
  try {
    const r = await api(url('runs'), body);
    renderLesson(null, 'El modelo está trabajando… Con modelos locales puede tardar varios minutos. El cronómetro de arriba indica que sigue activo.');
    await showRun(r.id);
  } finally {
    state.pending = false;
    if (!state.run || !['queued', 'running'].includes(state.run.status)) $('run').disabled = false;
  }
}
$('run').onclick = safe(() => startRun($('mode').value, $('objective').value));
$('ask').onclick = safe(() => startRun('tutor', $('question').value));
$('cancel').onclick = safe(async () => {
  if (!state.runId) return;
  await api('runs/' + state.runId + '/cancel', {});
  notice('Cancelación solicitada. Si el modelo ya estaba respondiendo, el resultado se descartará.');
});

async function showRun(id) { clearTimeout(state.poll); state.runId = id; state.change = null; state.run = null; await refreshRun(id); }
async function refreshRun(id) {
  const r = await api('runs/' + id);
  if (id !== state.runId) return;
  const wasActive = state.run && ['queued', 'running'].includes(state.run.status);
  state.run = r; renderRun();
  const active = ['queued', 'running'].includes(r.status);
  if (active) { state.poll = setTimeout(() => safe(() => refreshRun(id))(), 1300); return; }
  if (wasActive || r.result) renderLesson(r);
  if (wasActive && r.status === 'completed') {
    const n = r.result?.changes_count || 0;
    notice(n ? `${n} cambio(s) listos. Revísalos en el panel Código y pulsa «Aplicar todos».` : 'Respuesta lista en el panel Tutor.');
    if (n && r.changes[0]) await openChange(r.changes[0].id);
  }
  if (wasActive && r.status === 'failed') notice(r.error || 'La ejecución falló.', true);
}
// "3:05" since the run was created; shows the local model is still alive.
function elapsed(created) {
  const t = Date.parse(created); if (isNaN(t)) return '';
  const sec = Math.max(0, Math.round((Date.now() - t) / 1000));
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
}
// Which model answered and why: the visible part of the automatic harness.
function renderRoute(r) {
  const box = $('route'), route = r?.result?.route;
  if (!route) { box.hidden = true; return; }
  box.replaceChildren(); box.hidden = false;
  box.append(el('div', `Tarea de nivel ${route.tier} · ${route.reasons.join(', ')}`));
  const line = el('div');
  route.attempts.forEach((a, i) => {
    if (i) line.append(document.createTextNode(' → '));
    line.append(el('span', `${a.ok ? '✓' : '✗'} ${a.provider}/${a.model}`, a.ok ? 'ok' : 'bad'));
  });
  box.append(line);
  if (route.degraded) box.append(el('div', 'Ningún modelo permitido alcanza ese nivel: se usó el mejor disponible. Revisa la calidad.', 'warn'));
  const failed = route.attempts.filter(a => !a.ok);
  if (failed.length) box.append(el('div', failed.map(a => `${a.provider}: ${a.error}`).join(' · '), 'muted'));
}
function renderRun() {
  const r = state.run, active = r && ['queued', 'running'].includes(r.status);
  $('runState').textContent = r ? {queued: 'En cola', running: 'Trabajando…', completed: 'Completado', failed: 'Falló', cancelled: 'Cancelado', interrupted: 'Interrumpido'}[r.status] + (active ? ' ' + elapsed(r.created) : '') : 'Sin ejecución';
  $('run').disabled = !!active || state.pending; $('cancel').disabled = !active;
  $('events').textContent = r ? r.events.map(e => `${e.created} [${e.kind}] ${e.message}`).join('\n') : '';
  const u = r?.result?.usage;
  $('usage').textContent = u ? `Tokens: ${u.input_tokens ?? '—'} entrada · ${u.output_tokens ?? '—'} salida` + (u.served_by ? ` · respondió ${u.served_by}` : '') : '—';
  renderRoute(r); renderChanges();
}

// ---------- tutor panel ----------
function renderLesson(r, waiting) {
  const box = $('lesson'); box.replaceChildren(); box.classList.remove('empty');
  if (waiting) { box.append(el('p', waiting, 'muted')); return; }
  if (!r) { box.classList.add('empty'); box.textContent = 'Aquí el tutor te explicará, en lenguaje sencillo, qué hizo el código y por qué.'; return; }
  if (r.status === 'failed') { box.append(el('p', r.error || 'La ejecución falló.', 'error-text')); return; }
  const res = r.result || {}, lesson = res.lesson;
  if (res.answer) box.append(el('p', res.answer, 'answer-text'));
  if (lesson?.summary) { box.append(el('h4', 'Qué se hizo')); box.append(el('p', lesson.summary)); }
  if (lesson?.steps?.length) {
    box.append(el('h4', 'Paso a paso'));
    for (const s of lesson.steps) {
      const d = el('div', undefined, 'step');
      if (s.path) d.append(el('code', s.path));
      if (s.what) d.append(el('p', s.what));
      if (s.why) d.append(el('p', 'Por qué: ' + s.why, 'muted'));
      box.append(d);
    }
  }
  if (lesson?.concepts?.length) {
    box.append(el('h4', 'Conceptos'));
    for (const c of lesson.concepts) { const d = el('div', undefined, 'concept'); d.append(el('strong', c.name), el('p', c.explanation)); box.append(d); }
  }
  if (res.plan?.length) { box.append(el('h4', 'Plan')); const ol = el('ol'); res.plan.forEach(x => ol.append(el('li', x))); box.append(ol); }
  if (lesson?.check_question) { box.append(el('h4', 'Comprueba lo que aprendiste')); box.append(el('p', lesson.check_question, 'question')); }
  if (!box.children.length) box.append(el('p', 'El modelo no incluyó explicación en esta respuesta (suele pasar con modelos locales pequeños). Selecciona código y pulsa «Explicar selección», o escribe una pregunta abajo.', 'muted'));
}

// ---------- changes ----------
function renderChanges() {
  const out = $('changes'); out.replaceChildren();
  const list = state.run?.changes || [];
  if (!list.length) out.append(el('p', 'No hay cambios preparados.', 'empty'));
  for (const c of list) {
    const row = el('div', undefined, 'change-row' + (state.change?.id === c.id ? ' current' : ''));
    row.append(el('span', c.path), el('span', {pending: 'pendiente', applied: 'aplicado', rolled_back: 'revertido', applying: 'aplicando', rolling_back: 'revirtiendo'}[c.state] || c.state, 'state ' + c.state), btn('Ver', () => openChange(c.id)));
    out.append(row);
  }
  $('applyAll').disabled = !(state.run?.status === 'completed' && list.some(c => c.state === 'pending'));
  if (!state.change) {
    $('diff').hidden = true; $('diff').textContent = ''; $('diffInfo').textContent = '';
    $('apply').disabled = $('rollback').disabled = $('reconcile').disabled = true;
  }
}
async function openChange(id) {
  const c = await api('changes/' + id);
  if (c.run_id !== state.runId) return;
  state.change = c;
  $('diff').hidden = false; $('diff').textContent = c.diff || '(Sin diferencias de líneas)';
  $('diffInfo').textContent = `${c.path} · ${c.validation.message}`;
  $('apply').disabled = c.state !== 'pending' || !c.validation.ok || state.run.status !== 'completed';
  $('rollback').disabled = c.state !== 'applied';
  $('reconcile').disabled = !['applying', 'rolling_back'].includes(c.state);
  renderChanges();
}
async function afterWrite(path) {
  await refreshRun(state.runId); await loadTree();
  // The project now has files: the next request modifies it instead of creating it from scratch.
  if ($('mode').value === 'builder' && state.tree.length) { $('mode').value = 'coder'; updateRunLabel(); }
  if (path && state.file?.path === path && !state.dirty) { try { await openFile(path); } catch { closeEditor(); } }
  refreshPreview();
}
async function operate(action) {
  const c = state.change; if (!c) return;
  if (state.dirty && state.file?.path === c.path) throw Error('Tienes una edición sin guardar de este archivo. Guárdala o descártala primero.');
  const verb = {apply: 'Aplicar', rollback: 'Revertir', reconcile: 'Reconciliar'}[action];
  if (!confirm(`${verb} ${c.path}?`)) return;
  const r = await api('changes/' + c.id + '/' + action, {confirm: true});
  await afterWrite(c.path); await openChange(c.id);
  notice(`${c.path}: ${r.state === 'applied' ? 'aplicado' : r.state === 'rolled_back' ? 'revertido' : r.state}.`);
}
$('apply').onclick = safe(() => operate('apply'));
$('rollback').onclick = safe(() => operate('rollback'));
$('reconcile').onclick = safe(() => operate('reconcile'));
$('applyAll').onclick = safe(async () => {
  const pending = (state.run?.changes || []).filter(c => c.state === 'pending');
  if (!pending.length) return;
  if (state.dirty && pending.some(c => c.path === state.file?.path)) throw Error('Guarda o descarta tu edición antes de aplicar.');
  if (!confirm(`Aplicar ${pending.length} cambio(s) en tu proyecto?\n\n${pending.map(c => '• ' + c.path).join('\n')}`)) return;
  const failed = [];
  for (const c of pending) {
    try { await api('changes/' + c.id + '/apply', {confirm: true}); } catch (e) { failed.push(c.path + ': ' + e.message); }
  }
  await afterWrite(state.file?.path);
  state.change = null; renderChanges();
  notice(failed.length ? 'Algunos cambios no se aplicaron:\n' + failed.join('\n') : 'Cambios aplicados. Mira el resultado en el panel 2.', failed.length > 0);
});

// ---------- result panel (sandboxed preview) ----------
function previewUrl() { return `/preview/${previewKey}/${encodeURIComponent(state.pid)}/index.html`; }
function refreshPreview() {
  state.logs = []; renderConsole();
  $('preview').src = state.pid ? previewUrl() + '?t=' + Date.now() : 'about:blank';
}
function renderConsole() {
  const box = $('console'); box.replaceChildren();
  const errors = state.logs.filter(l => l.kind === 'error');
  $('consoleCount').textContent = `${errors.length} error(es)`;
  $('consoleCount').classList.toggle('bad', errors.length > 0);
  $('repair').disabled = !errors.length;
  box.classList.toggle('empty', !state.logs.length);
  if (!state.logs.length) { box.textContent = state.pid ? 'Sin mensajes todavía.' : 'Pulsa ▶ Ejecutar para ver el proyecto funcionando.'; return; }
  for (const l of state.logs) box.append(el('div', `[${l.kind}] ${l.text}`, 'log ' + l.kind));
  box.scrollTop = box.scrollHeight;
}
window.addEventListener('message', e => {
  // Only accept messages from our own preview iframe.
  if (e.source !== $('preview').contentWindow || !e.data || e.data.vacorePreview !== true) return;
  const kind = ['log', 'info', 'warn', 'error', 'ready'].includes(e.data.kind) ? e.data.kind : 'log';
  if (state.logs.length < 200) state.logs.push({kind, text: String(e.data.text).slice(0, 600)});
  renderConsole();
});
$('refreshPreview').onclick = safe(() => { requireProject(); refreshPreview(); });
$('openPreview').onclick = safe(() => { requireProject(); window.open(previewUrl(), '_blank', 'noopener'); });
$('repair').onclick = safe(async () => {
  const errors = [...new Set(state.logs.filter(l => l.kind === 'error').map(l => l.text))].slice(0, 20);
  $('mode').value = 'debug'; updateRunLabel();
  await startRun('debug', 'Corrige los errores que aparecen en la vista previa del proyecto.', {errors});
});

// ---------- memory ----------
async function loadMemory() {
  const n = $('notes'); n.replaceChildren();
  if (!state.pid) { n.textContent = 'Selecciona un proyecto.'; return; }
  const p = state.pid, rows = await api(url('memory'));
  if (p !== state.pid) return;
  for (const r of rows) {
    const d = el('div', undefined, 'note');
    d.append(el('small', r.created + ' · ' + r.source, 'muted'), el('p', r.note),
      btn('Eliminar', async () => { if (confirm('¿Eliminar esta nota?')) { await api('memory/' + r.id, {confirm: true}); await loadMemory(); } }));
    n.append(d);
  }
  if (!rows.length) n.textContent = 'Sin notas todavía.';
}
$('saveNote').onclick = safe(async () => { requireProject(); await api(url('memory'), {note: $('note').value}); $('note').value = ''; await loadMemory(); notice('Nota guardada.'); });

// ---------- history ----------
async function loadHistory() {
  const h = $('historyList'); h.replaceChildren();
  if (!state.pid) { h.textContent = 'Selecciona un proyecto.'; return; }
  const p = state.pid, rows = await api(url('runs'));
  if (p !== state.pid) return;
  for (const r of rows) {
    const req = JSON.parse(r.request), d = el('div', undefined, 'history-row');
    d.append(el('span', `${r.created} · ${r.status} · ${req.mode} · ${req.objective}`),
      btn('Abrir', async () => { setView('studio'); await showRun(r.id); renderLesson(state.run); }));
    if (['failed', 'cancelled', 'interrupted'].includes(r.status) && req.mode !== 'manual')
      d.append(btn('Reintentar', async () => {
        const paid = isRemote(req.provider) || (req.auto_providers || []).length > 0;
        if (paid && !confirm('Nueva llamada a la nube. ¿Continuar?')) return;
        const n = await api('runs/' + r.id + '/retry', {consent: paid});
        setView('studio'); await showRun(n.id);
      }));
    h.append(d);
  }
  if (!rows.length) h.textContent = 'No hay ejecuciones todavía.';
}
$('refreshHistory').onclick = safe(loadHistory);

window.addEventListener('beforeunload', e => { if (state.dirty) { e.preventDefault(); e.returnValue = ''; } });

// ---------- start ----------
(async () => {
  try {
    const h = await api('health');
    $('health').textContent = 'Local · v' + h.version; $('version').textContent = 'v' + h.version;
    $('projectsDir').textContent = h.projects_dir; $('newDir').textContent = h.projects_dir;
    await detect();
    await loadProjects();
    updateRunLabel();
  } catch (e) { notice(e.message, true); }
})();
