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
const RUN_LABEL = {pipeline: 'Iniciar proceso completo', builder: 'Construir', coder: 'Modificar', debug: 'Reparar', tutor: 'Explicar', architect: 'Analizar', review: 'Revisar'};

const state = {
  allow: new Set(), projects: [], pid: '', tree: [], picked: new Set(), file: null, dirty: false,
  runId: null, run: null, change: null, poll: null, models: null, pending: false,
  logs: [], view: 'studio',
  pipeId: null, pipeline: null, pipePoll: null, verifying: false, verifyNote: '', pipeRuns: 0, shownLesson: null,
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
  if (name === 'practice') safe(loadPractice)();
  if (name === 'agents') safe(loadAgents)();
  if (name === 'inventory' && !$('invPath').value) $('invPath').value = localStorage.getItem('vacoreInvPath') || '';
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
  Object.assign(state, {pid: id, runId: null, run: null, change: null, file: null, dirty: false, practiceId: null});
  clearTimeout(state.poll); clearTimeout(state.pipePoll); state.picked.clear(); Object.assign(state, {pipeId: null, pipeline: null, verifying: false, pipeRuns: 0, shownLesson: null}); renderPipeline();
  $('project').value = id;
  $('root').textContent = state.projects.find(x => x.id === id)?.root || '';
  closeEditor(); renderRun(); renderLesson(null);
  await loadTree();
  $('mode').value = state.tree.length ? 'coder' : 'builder'; updateRunLabel();
  refreshPreview();
  await restoreLastRun();
  await restorePipeline();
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
function updateRunLabel() { $('run').textContent = RUN_LABEL[$('mode').value] || 'Ejecutar'; $('autonomyBox').hidden = $('kindField').hidden = $('mode').value !== 'pipeline'; $('runCodeLabel').hidden = $('mode').value !== 'pipeline' || $('kind').value === 'web'; }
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
    files: extra.files ?? ($('whole').checked && !state.picked.size && mode !== 'builder' ? [] : contextFiles()),
    whole: $('whole').checked,
    include_tree: true, include_memory: $('includeMemory').checked,
    tutor_level: $('tutorLevel').value,
  };
  if (provider === 'auto') { body.auto_providers = allow; body.priority = $('priority').value; }
  if (extra.errors) body.errors = extra.errors;
  if (extra.selection) body.selection = extra.selection;
  state.pending = true; $('run').disabled = true;
  try {
    if (mode === 'pipeline') {
      const calls = 'Un proceso completo hace unas 8 a 16 llamadas a modelos (límite 40): especifica, planifica, construye, prueba, revisa, corrige, pule y documenta. Con modelos locales puede tardar bastante.';
      if (!confirm(calls + '\n\nLos cambios se aplican en la carpeta del proyecto y se pueden revertir uno a uno. ¿Empezar?')) return;
      body.autonomy = $('autonomy').value; body.verify = 'browser'; body.kind = $('kind').value;
      if (body.kind !== 'web') { if (!$('runCode').checked) throw Error('Marca la casilla de autorización para ejecutar el programa generado en tu equipo.'); body.run_code = true; }
      const pr = await api(url('pipelines'), body);
      notice('Proceso iniciado. Verás cada etapa en el panel «Proceso completo».');
      await showPipeline(pr.id);
      return;
    }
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
// Waiters for the verification driver: the preview announces 'ready' and sends each test result.
const hub = {ready: [], test: []};
window.addEventListener('message', e => {
  // Only accept messages from our own preview iframe.
  if (e.source !== $('preview').contentWindow || !e.data || e.data.vacorePreview !== true) return;
  if (e.data.kind === 'test') { hub.test.splice(0).forEach(f => f(e.data.result)); return; }
  const kind = ['log', 'info', 'warn', 'error', 'ready'].includes(e.data.kind) ? e.data.kind : 'log';
  if (state.logs.length < 200) state.logs.push({kind, text: String(e.data.text).slice(0, 600)});
  renderConsole();
  if (kind === 'ready') hub.ready.splice(0).forEach(f => f(true));
});
$('refreshPreview').onclick = safe(() => { requireProject(); refreshPreview(); });
$('openPreview').onclick = safe(() => { requireProject(); window.open(previewUrl(), '_blank', 'noopener'); });
$('repair').onclick = safe(async () => {
  const errors = [...new Set(state.logs.filter(l => l.kind === 'error').map(l => l.text))].slice(0, 20);
  $('mode').value = 'debug'; updateRunLabel();
  await startRun('debug', 'Corrige los errores que aparecen en la vista previa del proyecto.', {errors});
});

// ---------- complete process (pipeline) ----------
const PIPE_WAIT = {
  approve_spec: 'Revisa la especificación', approve_plan: 'Revisa el plan', approve_step: 'Revisa los cambios del paso', approve_fix: 'Revisa la corrección',
  approve_polish: 'Revisa el pulido', approve_review: 'Revisa los hallazgos', browser_verify: 'Probando en el navegador', budget: 'Límite de llamadas alcanzado',
  stuck: 'El Corrector necesita tu decisión', resume: 'Pausado tras reiniciar VACORE', final_accept: 'Aceptación final',
};
const CRIT_BADGE = {pass: ['✔ pasa', 'ok'], fail: ['✘ falla', 'bad'], manual: ['👁 revisar tú', 'warn'], pending: ['· pendiente', 'muted']};
const SEV = {alta: 'bad', media: 'warn', baja: 'muted'};
const sleep = ms => new Promise(r => setTimeout(r, ms));
function once(list, ms, onTimeout) {
  return new Promise(res => {
    const f = v => { clearTimeout(t); res(v); };
    const t = setTimeout(() => { const i = list.indexOf(f); if (i >= 0) list.splice(i, 1); res(onTimeout); }, ms);
    list.push(f);
  });
}
async function restorePipeline() {
  const p = state.pid, rows = await api(url('pipelines'));
  if (p !== state.pid) return;
  const active = rows.find(r => ['running', 'waiting'].includes(r.status));
  if (active) await showPipeline(active.id);
}
async function showPipeline(id) { clearTimeout(state.pipePoll); state.pipeId = id; state.pipeRuns = 0; state.shownLesson = null; await refreshPipeline(id); }
async function refreshPipeline(id) {
  const p = await api('pipelines/' + id);
  if (id !== state.pipeId) return;
  state.pipeline = p; renderPipeline(); await handlePipeline(p);
}
async function handlePipeline(p) {
  clearTimeout(state.pipePoll);
  if (p.runs.length !== state.pipeRuns) { state.pipeRuns = p.runs.length; await loadTree(); if (!(p.status === 'waiting' && p.waiting_for === 'browser_verify')) refreshPreview(); }
  if (p.status === 'running') { state.pipePoll = setTimeout(() => safe(() => refreshPipeline(p.id))(), 1500); return; }
  if (p.status === 'waiting' && p.waiting_for === 'browser_verify') { driveVerify(p).catch(e => notice(e.message, true)); return; }
  if (p.status === 'waiting' && p.pending_run && state.runId !== p.pending_run) {
    await showRun(p.pending_run);
    if (state.run?.changes?.[0]) await openChange(state.run.changes[0].id);
  }
  if (p.lesson_run && p.lesson && state.shownLesson !== p.lesson_run) {
    state.shownLesson = p.lesson_run; await showRun(p.lesson_run); renderLesson(state.run);
  }
}
// The studio is the browser: it loads each test on a fresh copy of the preview, runs it there and reports what happened.
async function driveVerify(p) {
  if (state.verifying) return;
  state.verifying = true;
  try {
    const results = [], errors = new Set(), tests = p.tests || [];
    const fresh = async () => {
      const w = once(hub.ready, 6000, null); refreshPreview(); const ok = await w;
      if (!ok) errors.add('La vista previa no terminó de cargar.');
      await sleep(150);
    };
    const gather = () => state.logs.filter(l => l.kind === 'error').forEach(l => errors.add(l.text));
    state.verifyNote = 'Cargando la vista previa…'; renderPipeline(); await fresh(); gather();
    for (let i = 0; i < tests.length; i++) {
      if (state.pipeId !== p.id) return;
      const t = tests[i]; state.verifyNote = `Prueba ${i + 1} de ${tests.length}: ${t.name}`; renderPipeline();
      await fresh();
      const w = once(hub.test, 8000, {ok: false, detail: 'La prueba no respondió: la página puede estar bloqueada o en un bucle.'});
      $('preview').contentWindow.postMessage({vacoreTest: true, test: t}, '*');
      const r = await w; gather();
      results.push({criterion: t.criterion, name: t.name, ok: r.ok === true, detail: String(r.detail || '')});
    }
    if (state.pipeId !== p.id) return;
    state.verifyNote = 'Enviando resultados…'; renderPipeline();
    await api(`pipelines/${p.id}/verify`, {errors: [...errors].slice(0, 20), results});
  } finally { state.verifying = false; state.verifyNote = ''; }
  await refreshPipeline(p.id);
}
async function pipeAct(action, body = {}, after) {
  const p = state.pipeline; if (!p) return;
  await api(`pipelines/${p.id}/${action}`, body);
  state.shownLesson = null; await refreshPipeline(p.id); await loadTree(); if (after) after();
}
function list(items, cls) { const ul = el('ul', undefined, cls); items.forEach(x => ul.append(el('li', x))); return ul; }
function renderSpec(p) {
  const d = el('div', undefined, 'pipe-block'), s = p.spec;
  d.append(el('h4', s.title), el('p', s.summary));
  if (s.decision) {
    const x = s.decision, name = {web: 'Aplicación web', python: 'Programa de Python', node: 'Programa de Node.js'}[x.kind] || x.kind;
    d.append(el('strong', 'Decisión del arquitecto de solución: ' + name), el('p', x.reason));
    if (x.alternatives?.length) d.append(list(x.alternatives.map(a => `No ${a.kind}: ${a.why_not}`)));
    if (x.structure?.length) { d.append(el('strong', 'Estructura prevista')); d.append(list(x.structure)); }
    if (x.limits?.length) { d.append(el('strong', 'Límites', 'warn-text')); d.append(list(x.limits)); }
  }
  if (s.features?.length) { d.append(el('strong', 'Funciones')); d.append(list(s.features)); }
  if (s.assumptions?.length) { d.append(el('strong', 'Supuestos del agente')); d.append(list(s.assumptions)); }
  if (s.questions?.length) { d.append(el('strong', 'El agente pregunta (respóndele en «Pedir cambios»)', 'warn-text')); d.append(list(s.questions)); }
  return d;
}
function renderPlan(p) {
  const d = el('div', undefined, 'pipe-block'), pl = p.plan;
  d.append(el('h4', 'Archivos')); d.append(list(pl.files.map(f => f.path + (f.purpose ? ' — ' + f.purpose : ''))));
  d.append(el('h4', 'Pasos')); d.append(list(pl.steps.map(s => `${s.id} ${s.title} → ${s.files.join(', ')} (cubre ${s.covers.join(', ') || '—'})`)));
  if (pl.risks?.length) { d.append(el('h4', 'Riesgos')); d.append(list(pl.risks)); }
  return d;
}
function renderCriteria(list_) {
  const t = el('table', undefined, 'crit'), head = el('tr');
  ['', 'Criterio de aceptación', 'Estado', 'Evidencia'].forEach(h => head.append(el('th', h))); t.append(head);
  for (const c of list_) {
    const [txt, cls] = CRIT_BADGE[c.status] || CRIT_BADGE.pending, tr = el('tr');
    tr.append(el('td', c.id), el('td', c.text + (c.check === 'manual' ? ' (manual)' : '')), el('td', txt, 'badge ' + cls), el('td', c.evidence || '', 'muted'));
    t.append(tr);
  }
  return t;
}
function renderFindings(items) {
  const d = el('div', undefined, 'pipe-block');
  for (const f of items) { const row = el('div', undefined, 'finding'); row.append(el('span', f.severity, 'badge ' + (SEV[f.severity] || '')), el('span', ` ${f.file || ''} ${f.where ? '· ' + f.where : ''}: ${f.problem}` + (f.fix ? ' → ' + f.fix : ''))); d.append(row); }
  return d;
}
function pipeActions(p) {
  const bar = el('div', undefined, 'toolbar'), w = p.waiting_for;
  const A = (text, fn, cls) => bar.append(btn(text, fn, cls || 'secondary'));
  if (w === 'approve_spec' || w === 'approve_plan') {
    const fb = el('textarea'); fb.rows = 2; fb.placeholder = 'Opcional: qué cambiarías (se lo pasamos al agente)'; fb.setAttribute('aria-label', 'Cambios que pides');
    A('Aprobar y seguir', () => pipeAct('approve', {confirm: true}), 'primary');
    A('Pedir cambios', async () => { if (!fb.value.trim()) throw Error('Escribe qué quieres cambiar.'); await pipeAct('revise', {feedback: fb.value}); });
    return [fb, bar];
  }
  if (['approve_step', 'approve_fix', 'approve_polish'].includes(w)) A('Aplicar cambios y seguir', async () => { if (confirm('¿Aplicar los cambios mostrados en el panel Código y continuar?')) await pipeAct('approve', {confirm: true}, refreshPreview); }, 'primary');
  else if (w === 'approve_review') A('Continuar', () => pipeAct('approve', {confirm: true}), 'primary');
  else if (w === 'browser_verify') A('Verificar sin navegador', () => pipeAct('resume', {action: 'static_only'}));
  else if (w === 'budget') A('Darle 10 llamadas más', () => pipeAct('resume', {action: 'more_calls'}), 'primary');
  else if (w === 'stuck') { A('2 rondas más del Corrector', () => pipeAct('resume', {action: 'more_rounds'}), 'primary'); A('Regenerar las pruebas', () => pipeAct('resume', {action: 'regen_tests'})); A('Seguir con los fallos anotados', () => pipeAct('resume', {action: 'accept_as_is'})); }
  else if (w === 'resume') A('Continuar', () => pipeAct('resume', {action: 'continue'}), 'primary');
  else if (w === 'final_accept') A('Aceptar proyecto', async () => { await pipeAct('approve', {confirm: true}); notice('Proyecto aceptado. Quedó una nota en la Memoria.'); }, 'primary');
  return [bar];
}
async function cancelPipeline() { if (state.pipeline && confirm('¿Cancelar el proceso? Lo ya aplicado se queda en el proyecto (puedes revertirlo en Cambios).')) await pipeAct('cancel', {}); }
function renderPipeline() {
  const p = state.pipeline, box = $('pipe');
  if (!p) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false; box.replaceChildren();
  const head = el('div', undefined, 'pipe-head'), active = ['running', 'waiting'].includes(p.status);
  const status = {running: 'Trabajando…', waiting: PIPE_WAIT[p.waiting_for] || 'En pausa', done: 'Terminado', failed: 'Falló', cancelled: 'Cancelado'}[p.status];
  head.append(el('h2', 'Proceso completo'), el('span', status, 'pill ' + (p.status === 'failed' ? 'bad' : p.status === 'done' ? '' : p.status === 'waiting' ? 'warn' : 'dim')));
  if (active) head.append(btn('Cancelar proceso', cancelPipeline));
  box.append(head);
  const st = el('ol', undefined, 'stepper');
  p.progress.forEach(s => st.append(el('li', s.label, 'chip ' + s.state)));
  box.append(st);
  if (p.status === 'failed') box.append(el('p', p.error || 'El proceso falló.', 'error-text'));
  if (p.status === 'waiting') {
    box.append(el('p', p.wait_msg, 'pipe-msg'));
    if (p.waiting_for === 'browser_verify' && state.verifyNote) box.append(el('p', state.verifyNote, 'muted'));
    if (p.waiting_for === 'approve_spec' && p.spec) box.append(renderSpec(p));
    if (p.waiting_for === 'approve_plan' && p.plan) box.append(renderPlan(p));
    if (['approve_review', 'stuck'].includes(p.waiting_for)) {
      const items = p.waiting_for === 'stuck' ? (p.stuck?.failures || []).map(f => ({severity: 'alta', file: f.file || f.criterion || f.kind, problem: f.detail || f.test || '', fix: ''})) : p.findings;
      if (items.length) box.append(renderFindings(items));
    }
    pipeActions(p).forEach(x => box.append(x));
  }
  if (p.criteria?.length && (p.criteria.some(c => c.status !== 'pending') || ['final_accept', 'done'].includes(p.waiting_for) || p.status === 'done')) box.append(renderCriteria(p.criteria));
  if (p.report) {
    const r = p.report, d = el('div', undefined, 'pipe-block');
    d.append(el('p', `Criterios: ${r.counts.pass} pasan · ${r.counts.fail} fallan · ${r.counts.manual} para revisar tú. Verificación ${r.verified}. Pulido ${r.polish}. ${r.fix_rounds} ronda(s) del Corrector, ${r.reviews} revisión(es).`));
    if (r.accepted_with_failures) d.append(el('p', 'Seguiste adelante con fallos anotados: revísalos antes de usar la app.', 'warn-text'));
    if (r.open_findings.length) { d.append(el('strong', 'Hallazgos abiertos')); d.append(renderFindings(r.open_findings)); }
    if (r.notes.length) { d.append(el('strong', 'Notas de mejora opcionales')); d.append(list(r.notes.map(n => `${n.file}: ${n.problem}`))); }
    box.append(d);
  }
  const foot = el('div', undefined, 'muted tiny');
  foot.textContent = `Llamadas ${p.usage.calls}/${p.request.max_calls} · rondas del Corrector ${p.fix_round}/${p.request.max_fix_rounds} · modelos: ${p.models.join(', ') || '—'} · habilidades: ${p.skills.join(', ') || '—'} · autonomía: ${p.request.autonomy}`;
  box.append(foot);
  const det = el('details'); det.append(el('summary', 'Registro del proceso')); det.append(el('pre', p.log.map(l => `${l.t.slice(11, 19)} [${l.stage}] ${l.msg}`).join('\n')));
  box.append(det);
}
async function loadAgents() {
  const c = await api('catalog'), box = $('agentsInfo'); box.replaceChildren();
  box.append(el('p', 'Agentes: ' + c.agents.roles.join(' · ')));
  box.append(list(c.agents.skills.map(s => `${s.name}${s.always ? ' (siempre)' : ' (si el proyecto menciona: ' + s.when.join(', ') + ')'} — roles: ${s.roles.join(', ')}${s.builtin ? '' : ' · tuya'}`)));
}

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
    if (['failed', 'cancelled', 'interrupted'].includes(r.status) && req.mode !== 'manual' && !req.pipeline)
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
    await detect(); loadAgents().catch(() => {});
    await loadProjects();
    updateRunLabel();
  } catch (e) { notice(e.message, true); }
})();

// ---------- practice, exams and learning path ----------
const STATUS_CLASS = {'dominado': 'ok', 'en progreso': 'warn', 'sin empezar': 'muted'};
async function loadPractice() {
  const prog = $('practiceProgress'); prog.replaceChildren();
  if (!state.pid) { prog.className = 'empty'; prog.textContent = 'Selecciona un proyecto.'; $('courseSummary').textContent = ''; return; }
  const p = state.pid, [o, c] = await Promise.all([api(url('practice')), api(url('course'))]);
  if (p !== state.pid) return;
  prog.className = ''; $('courseSummary').textContent = c.modules.length ? `${c.mastered} de ${c.modules.length} conceptos dominados (3 intentos o más y 80 % de aciertos).` : '';
  if (!c.modules.length) { prog.className = 'empty'; prog.textContent = 'Todavía no hay conceptos. Termina un proyecto con el proceso completo o crea ejercicios.'; }
  for (const m of c.modules) {
    const row = el('div', undefined, 'concept'), pct = Math.round(m.mastery * 100);
    row.append(el('strong', m.concept), el('span', m.attempts ? `${pct}% · ${m.attempts} resp.` : '', 'muted'));
    if (m.about) row.append(el('span', m.about, 'muted about'));
    const bar = el('div', undefined, 'bar'); const fill = el('div'); fill.style.width = pct + '%'; bar.append(fill); bar.setAttribute('role', 'img'); bar.setAttribute('aria-label', `Dominio de ${m.concept}: ${pct}%`);
    row.append(bar, el('span', m.status + (m.is_due ? ' · toca repasar' : ''), 'badge ' + (m.is_due ? 'warn' : STATUS_CLASS[m.status])));
    prog.append(row);
  }
  const h = $('practiceHistory'); h.replaceChildren();
  for (const s of o.sets.slice(0, 5)) h.append(btn(`Práctica ${s.created.slice(5, 16).replace('T', ' ')} · ${s.score}/${s.total}`, () => showPractice(s.id), 'secondary'));
  for (const x of c.exams.slice(0, 4)) h.append(btn(`Examen ${x.created.slice(5, 16).replace('T', ' ')}${x.finished ? ` · ${x.result.score}/${x.result.total}${x.result.passed ? ' ✔' : ''}` : ' · sin terminar'}`, () => showPractice(x.id), 'secondary'));
  if (!state.practiceId && (o.sets[0] || c.exams[0])) await showPractice((o.sets[0] || c.exams[0]).id);
}
async function showPractice(id) {
  state.practiceId = id; const v = await api('practice/' + id), box = $('practiceSet'); box.replaceChildren(); box.className = '';
  const exam = v.kind === 'exam', open = exam && !v.finished;
  $('practiceTitle').textContent = open ? `Examen · ${v.answered}/${v.total} respondidas` : `${exam ? 'Examen' : 'Ejercicios'} · ${v.score}/${v.total} correctas`;
  if (exam && v.finished) {
    const r = v.result, pct = Math.round(100 * r.score / r.total), card = el('div', undefined, 'pq result ' + (r.passed ? 'pass' : 'fail'));
    card.append(el('p', `${r.passed ? 'Aprobado' : 'No aprobado'}: ${r.score} de ${r.total} (${pct} %). Se aprueba con 70 % o más.`, 'q-text'));
    if (r.passed) {
      const name = el('input'); name.id = 'certName'; name.placeholder = 'Tu nombre para la constancia'; name.maxLength = 60; name.setAttribute('aria-label', 'Tu nombre');
      card.append(name, btn('Ver constancia', async () => showCertificate(id, name.value), 'primary'));
    }
    box.append(card);
  }
  for (const e of v.exercises) {
    const card = el('div', undefined, 'pq'); card.append(el('p', `${e.id}. ${e.question}`, 'q-text'), el('span', e.concept, 'badge'));
    if (e.snippet) { const pre = el('pre'); pre.append(el('code', e.snippet)); card.append(pre); }
    const opts = el('div', undefined, 'options'), done = e.chosen !== undefined && !open;
    e.options.forEach((text, i) => {
      const b = el('button', text, 'secondary option'); b.disabled = done;
      if (open && e.chosen === i) b.classList.add('picked');
      if (done) { if (i === e.answer) b.classList.add('right'); else if (i === e.chosen) b.classList.add('wrong'); }
      b.onclick = safe(async () => {
        const r = await api(`practice/${id}/answer`, {exercise: e.id, choice: i});
        await showPractice(id); if (!exam) { await loadPractice(); notice(r.correct ? '¡Correcto!' : 'No era esa. Lee la explicación.', !r.correct); }
      });
      opts.append(b);
    });
    card.append(opts);
    if (done) card.append(el('p', (e.correct ? '✔ ' : '✘ ') + e.explanation, e.correct ? 'explain ok' : 'explain bad'));
    box.append(card);
  }
  if (open) { const fin = btn('Terminar examen', async () => {
      if (!confirm('Al terminar verás tu nota y ya no podrás cambiar respuestas. ¿Terminar?')) return;
      await api(`practice/${id}/finish`, {}); await showPractice(id); await loadPractice(); }, 'primary'); fin.disabled = v.answered < v.total; box.append(fin); }
}
async function showCertificate(id, name) {
  const c = await api(`practice/${id}/certificate?name=${encodeURIComponent(name)}`), b = $('certBody'); b.replaceChildren(); b.className = 'cert';
  const h = el('h2', 'Constancia de práctica'); h.id = 'certTitle';
  b.append(h, el('p', 'VACORE certifica que', 'muted'), el('p', c.name, 'cert-name'), el('p', `resolvió el examen del proyecto «${c.project}» con ${c.score} de ${c.total} (${c.percent} %).`),
    el('p', 'Conceptos: ' + c.concepts.join(', ') + '.'), el('p', `Fecha: ${c.date} · Código: ${c.code}`, 'muted'), el('p', c.notice, 'muted small'));
  $('certDialog').showModal();
}
$('certClose').onclick = () => $('certDialog').close();
$('certPrint').onclick = () => window.print();
async function makeSet(kind) {
  requireProject();
  const provider = $('provider').value, model = $('model').value, consent = $('consent').checked;
  if (provider !== 'auto' && !model) throw Error('Selecciona un modelo en la pestaña Estudio (pulsa ↻ para detectarlos).');
  const allow = provider === 'auto' ? [...state.allow] : [];
  if (isRemote(provider) || allow.length) {
    if (!consent) throw Error('Marca la casilla de autorización en Estudio para enviar el código a la nube.');
    if (!confirm('Se enviará el código del proyecto al proveedor elegido para crear las preguntas. ¿Continuar?')) return;
  }
  const body = {provider, model, consent, kind, count: kind === 'exam' ? 10 : 5}; if (provider === 'auto') { body.auto_providers = allow; body.priority = $('priority').value; }
  const bs = [$('makePractice'), $('makeExam')]; bs.forEach(b => b.disabled = true); $('practiceStatus').textContent = kind === 'exam' ? 'Creando el examen con tu código…' : 'Creando ejercicios con tu código…';
  try { const r = await api(url('practice'), body); state.practiceId = r.id; await loadPractice(); await showPractice(r.id); notice(kind === 'exam' ? 'Examen listo.' : 'Ejercicios listos.'); }
  finally { bs.forEach(b => b.disabled = false); $('practiceStatus').textContent = ''; }
}
$('makePractice').onclick = safe(() => makeSet('practice'));
$('makeExam').onclick = safe(() => makeSet('exam'));

// ---------- inventory ----------
$('invScan').onclick = safe(async () => {
  const path = $('invPath').value.trim(); if (!path) throw Error('Escribe la ruta de la carpeta que quieres revisar.');
  localStorage.setItem('vacoreInvPath', path); $('invScan').disabled = true; $('invStatus').textContent = 'Revisando carpetas…';
  try {
    const r = await api('inventory', {path, depth: 2}), rows = $('invRows'); rows.replaceChildren(); $('invSummary').replaceChildren();
    $('invStatus').textContent = r.projects.length ? `${r.projects.length} proyecto(s) en ${r.root}` + (r.truncated ? ' · la lista se cortó; escanea una subcarpeta para ver el resto' : '') : 'No encontré proyectos en esa carpeta (busco hasta 2 niveles).';
    for (const k of ['Conservar', 'Revisar', 'Archivar']) $('invSummary').append(el('span', `${k}: ${r.summary[k]}`, 'badge ' + (k === 'Conservar' ? 'ok' : k === 'Revisar' ? 'warn' : 'muted')), document.createTextNode(' '));
    $('invTable').hidden = !r.projects.length;
    for (const p of r.projects) {
      const tr = el('tr'), name = el('td'); name.append(el('strong', p.name), el('div', p.path, 'muted small'));
      const code = `${p.code} arch.` + (p.tests ? ' · con pruebas' : '') + (p.readme ? ' · README' : '');
      const adv = el('td'); adv.append(el('span', p.advice, 'badge ' + (p.advice === 'Conservar' ? 'ok' : p.advice === 'Revisar' ? 'warn' : 'muted')), el('div', p.reason, 'muted small'));
      const act = el('td'); act.append(btn('Abrir en VACORE', async () => { await api('projects', {path: p.path, name: p.name}); await loadProjects(); notice('Proyecto añadido: ' + p.name); }, 'secondary'));
      tr.append(name, el('td', (p.stack.join(', ') || '—') + (p.git ? ' · git' : '')), el('td', `${p.last} (hace ${p.age_days} d)`), el('td', code), adv, act); rows.append(tr);
    }
  } finally { $('invScan').disabled = false; }
});

// ---------- external coding agents ----------
async function loadAgents() {
  const list = $('agentList'); list.replaceChildren(); state.agents = await api('agents');
  if (!state.agent || !state.agents.some(a => a.id === state.agent && a.installed)) state.agent = (state.agents.find(a => a.installed) || {}).id || null;
  for (const a of state.agents) {
    const b = el('button', a.label + (a.installed ? '' : ' (no instalado)') + (a.installed && !a.verified ? ' · sin verificar' : ''), a.id === state.agent ? 'primary' : 'secondary'); b.disabled = !a.installed;
    b.onclick = () => { state.agent = a.id; loadAgents(); }; list.append(b);
  }
  if (!state.agent) $('agentStatus').textContent = 'No encuentro ningún agente instalado. Instala uno (por ejemplo Claude Code) y recarga.';
}
$('agentRun').onclick = safe(async () => {
  requireProject();
  if (!state.agent) throw Error('No hay un agente instalado para usar.');
  if (!$('agentTask').value.trim()) throw Error('Escribe la tarea para el agente.');
  if (!$('agentConsent').checked) throw Error('Marca la casilla de autorización.');
  const r = await api(url('agent'), {agent: state.agent, objective: $('agentTask').value, consent: true});
  setView('studio'); await showRun(r.id); notice('El agente está trabajando en una copia. Aquí verás sus cambios para revisarlos.');
});

// ---------- VS Code bridge ----------
// Solo el panel de VS Code (que embebe el Studio con --embed) puede mandar «explain». Todo lo demás se ignora.
const samePath = (a, b) => a.replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase() === b.replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();
async function hostExplain(d) {
  if (!d || d.vacore !== 'explain' || typeof d.root !== 'string' || typeof d.path !== 'string' || typeof d.text !== 'string' || !d.text.trim()) return;
  if (d.text.length > 8000) throw Error('Selecciona un fragmento más corto (máximo 8000 caracteres).');
  await loadProjects();
  const p = state.projects.find(x => samePath(x.root, d.root));
  if (!p) throw Error('La carpeta abierta en VS Code no está como proyecto en VACORE.');
  if (state.pid !== p.id) await selectProject(p.id);
  setView('studio'); await openFile(d.path);
  if (!state.file || state.file.path !== d.path) throw Error('No pude abrir ' + d.path + ' en VACORE.');
  const q = ($('question').value || '').trim() || (typeof d.question === 'string' && d.question.trim()) || 'Explícame este código paso a paso.';
  await startRun('tutor', q, {files: [d.path], selection: {path: d.path, text: d.text}});
}
window.vacoreHostExplain = hostExplain;      // también lo usa la prueba de navegador
window.addEventListener('message', safe(async e => {
  if (window.parent === window || e.source !== window.parent || !String(e.origin).startsWith('vscode-webview://')) return;
  await hostExplain(e.data);
}));

// ---------- folder picker ----------
const picker = {target: null, current: null};
async function browseTo(path) {
  const b = await api('folders?path=' + encodeURIComponent(path || '')); picker.current = b;
  $('folderPath').textContent = b.path || 'Inicio'; $('folderUp').disabled = !b.path; $('folderUse').disabled = !b.path;
  $('folderUse').textContent = b.is_project ? 'Usar esta carpeta (parece un proyecto)' : 'Usar esta carpeta';
  const list = $('folderList'); list.replaceChildren();
  if (!b.folders.length) list.append(el('p', 'No hay subcarpetas aquí.', 'muted'));
  for (const f of b.folders) {
    const row = el('button', undefined, 'folder-row secondary'); row.type = 'button'; row.setAttribute('role', 'listitem');
    row.append(el('span', '📁 ' + f.name), ...(f.project ? [el('span', 'proyecto', 'badge ok')] : []));
    row.onclick = safe(() => browseTo(f.path)); list.append(row);
  }
  if (b.truncated) list.append(el('p', 'Hay más carpetas de las que se muestran.', 'muted'));
}
function pickFolder(input) {
  picker.target = input; $('folderDialog').showModal();
  return safe(() => browseTo(input.value.trim() || ''))().then(() => { if (!picker.current) return browseTo(''); });
}
$('folderUp').onclick = safe(() => browseTo(picker.current.parent));
$('folderHome').onclick = safe(() => browseTo(''));
$('folderCancel').onclick = () => $('folderDialog').close();
$('folderUse').onclick = () => { if (picker.current?.path) { picker.target.value = picker.current.path; picker.target.dispatchEvent(new Event('input')); } $('folderDialog').close(); };
$('browseProject').onclick = () => pickFolder($('projectPath'));
$('invBrowse').onclick = () => pickFolder($('invPath'));

$('kind').onchange = updateRunLabel;
