"""Staged project pipeline ("proceso completo"): brief, plan, build, verify, review, fix, polish, docs, accept.

The flow is deterministic Python; models decide only inside each stage and always answer in a fixed JSON shape.
Every stage has a gate that is checked by code (criteria covered, tests run in the browser, no blocking findings),
every model call is a normal run (events, route, staged changes), and the state is saved after each step so the
process can wait for you, survive a restart and be resumed. Nothing is written outside the project folder and every
applied change keeps its before/after record, so it can be rolled back from the Cambios panel.
"""
import copy, hashlib, json, re, threading, time
from .core import VacoreError, Workspace, MAX_CHANGES, now
from . import prompts, staticcheck, kinds
from .engine import TUTOR_LEVELS, clean_lesson

STAGES = ('brief', 'plan', 'build', 'verify', 'review', 'fix', 'polish', 'docs', 'accept')
STAGE_LABEL = {'brief': 'Especificación', 'plan': 'Arquitectura', 'build': 'Construcción', 'verify': 'Verificación', 'review': 'Revisión',
               'fix': 'Corrección', 'polish': 'Pulido', 'docs': 'Documentación', 'accept': 'Aceptación'}
# Where each autonomy level stops to ask you. The final acceptance always asks.
AUTONOMY = {'pasos': {'spec', 'plan', 'step', 'review', 'fix', 'polish'}, 'puntos': {'spec', 'plan'}, 'auto': set()}
ROLE_TIER = {'producto': 2, 'arquitecto': 3, 'constructor': 2, 'probador': 2, 'probadorpy': 2, 'probadornode': 2, 'solucion': 3, 'revisor': 3, 'corrector': 2, 'pulido': 2, 'docs': 1}
DEFAULT_CALLS, MAX_CALLS = 40, 150
DEFAULT_TOKENS, MAX_TOKENS = 600_000, 3_000_000   # input + output tokens across the whole process (when the provider reports them)
DEFAULT_ROUNDS, MAX_ROUNDS = 3, 10
CONTEXT_BYTES = 110_000   # what a model stage may read; a 60-90 KB app.js must fit (earlier 40 KB hid it from the Corrector)
STATIC_BYTES = 600_000    # local checks cost nothing, so they always see every project file
TEST_OPS = ('click', 'type', 'expect_text', 'expect_value', 'expect_exists', 'expect_count', 'expect_nonempty', 'wait')
SELECTOR = re.compile(r'^[#.\w\[\]=\s>~+:*,"\'()\-]{1,120}$')
ACTIVE = ('running', 'waiting')

class Stop(Exception):
    """A handler needs outside input (you, the browser, more budget). `kind` becomes waiting_for."""
    def __init__(self, kind, message): super().__init__(message); self.kind = kind

class Cancelled(Exception): pass

def _txt(v, n): return v.strip()[:n] if isinstance(v, str) else ''
def _list(v, n, m): return [_txt(x, m) for x in v[:n] if isinstance(x, str) and x.strip()] if isinstance(v, list) else []
def _fit(files, limit):
    """Files (already in priority order) that fit a model's budget, plus the names left out: nothing is dropped silently."""
    out = {}; total = 0; left = []
    for p, t in files.items():
        n = len(t.encode('utf-8'))
        if total + n > limit: left.append(p); continue
        out[p] = t; total += n
    return out, left

def _digest(files): return hashlib.sha256(json.dumps(sorted(files.items()), ensure_ascii=False).encode()).hexdigest()[:16]

def _rt(pl): return kinds.RUNTIMES.get(pl['request'].get('kind'))      # None = proyecto web

class Pipeline:
    def __init__(self, engine):
        self.e = engine; self.s = engine.store; self.threads = {}; self.mutex = threading.Lock()

    # ------------------------------------------------------------------ public API
    def start(self, pid, body):
        goal = str(body.get('objective', '')).strip()
        if not goal or len(goal) > 6000: raise VacoreError('Escribe qué quieres construir (máximo 6000 caracteres).')
        autonomy = body.get('autonomy', 'puntos'); verify = body.get('verify', 'browser'); level = body.get('tutor_level', 'explicacion')
        if autonomy not in AUTONOMY: raise VacoreError('Nivel de autonomía inválido.')
        kind = body.get('kind', 'web')
        if kind not in kinds.KINDS: raise VacoreError('Tipo de proyecto inválido.')
        if kind != 'web':
            if body.get('run_code') is not True: raise VacoreError('Marca la casilla de autorización: VACORE ejecutará en tu equipo el programa que genere y sus pruebas.')
            verify = kinds.RUNTIMES[kind]['stack'] if kind in kinds.RUNTIMES else 'browser'
        if verify not in ('browser', 'static', 'python', 'node'): raise VacoreError('Modo de verificación inválido.')
        if level not in TUTOR_LEVELS: raise VacoreError('Nivel de tutor inválido.')
        provider, model, auto, priority = self.e.provider_cfg(body)
        if provider != 'auto' and not model: raise VacoreError('Selecciona un modelo.')
        calls = self._int(body.get('max_calls'), DEFAULT_CALLS, 6, MAX_CALLS); rounds = self._int(body.get('max_fix_rounds'), DEFAULT_ROUNDS, 1, MAX_ROUNDS)
        if any(x['status'] in ACTIVE for x in self.s.pipelines(pid)): raise VacoreError('Este proyecto ya tiene un proceso activo. Termínalo o cancélalo primero.')
        self.s.project(pid)
        pl = {'status': 'running', 'stage': 'brief', 'waiting_for': None, 'wait_msg': '',
              'request': {'objective': goal, 'kind': kind, 'run_code': kind != 'web', 'autonomy': autonomy, 'verify': verify, 'provider': provider, 'model': model, 'consent': body.get('consent') is True,
                          'auto_providers': auto, 'priority': priority, 'tutor_level': level, 'max_calls': calls, 'max_tokens': self._int(body.get('max_tokens'), DEFAULT_TOKENS, 50_000, MAX_TOKENS), 'max_fix_rounds': rounds, 'polish': body.get('polish', True) is not False},
              'spec': None, 'decision': None, 'plan': None, 'criteria': [], 'step_index': 0, 'tests': None, 'tests_regen': 0, 'verify': None, 'static': [], 'apply_failures': [], 'fix_probe': None, 'last_fix_sig': None, 'suspect_tests': None,
              'findings': [], 'fix_round': 0, 'fix_source': None, 'review_round': 0, 'reviewed_hash': None, 'code_hash': None, 'history': [],
              'polish': {'done': False, 'pending': False, 'run': None, 'reverted': False}, 'pending_run': None, 'built_by': [], 'models': [], 'skills': [],
              'usage': {'calls': 0, 'input_tokens': 0, 'output_tokens': 0}, 'runs': [], 'log': [], 'lesson': None, 'lesson_run': None, 'report': None, 'error': None,
              'stuck': None, 'feedback': None, 'plan_feedback': None, 'accepted_with_failures': False, 'verified_in': None}
        id = self.s.create_pipeline(pid, pl); self._spawn(id); return id

    def view(self, id):
        pl = self.s.pipeline(id); pl['progress'] = self._progress(pl); pl['log'] = pl['log'][-60:]; pl['runs'] = pl['runs'][-30:]
        pl['code_hash'] = None; pl['reviewed_hash'] = None
        return pl

    def list(self, pid): return self.s.pipelines(pid)

    def approve(self, id, body):
        if body.get('confirm') is not True: raise VacoreError('Confirma la acción.')
        pl = self._load(id); w = pl['waiting_for'] or ''
        if pl['status'] != 'waiting' or not (w.startswith('approve_') or w == 'final_accept'): raise VacoreError('El proceso no está esperando tu aprobación.')
        if w == 'final_accept':
            pl['status'] = 'done'; pl['waiting_for'] = None; self._log(pl, 'Proyecto aceptado.')
            try: self.s.add_memory(pl['project_id'], self._summary(pl), 'proceso')
            except VacoreError: pass
            self._save(pl); return {'status': 'done'}
        self._apply_pending(pl); pl['status'] = 'running'; pl['waiting_for'] = None; self._save(pl); self._spawn(id); return {'status': 'running'}

    def revise(self, id, body):
        feedback = _txt(body.get('feedback'), 2000); pl = self._load(id)
        if not feedback: raise VacoreError('Escribe qué quieres cambiar.')
        if pl['status'] != 'waiting' or pl['waiting_for'] not in ('approve_spec', 'approve_plan'): raise VacoreError('Solo puedes pedir cambios a la especificación o al plan cuando el proceso los muestra.')
        if pl['waiting_for'] == 'approve_spec': pl['feedback'] = feedback; pl['stage'] = 'brief'
        else: pl['plan_feedback'] = feedback; pl['stage'] = 'plan'
        pl['status'] = 'running'; pl['waiting_for'] = None; self._log(pl, 'Pediste cambios: ' + feedback[:200]); self._save(pl); self._spawn(id); return {'status': 'running'}

    def report_verify(self, id, errors, results):
        """The studio ran the tests in the preview and reports what happened (measured in the browser)."""
        pl = self._load(id)
        if pl['status'] != 'waiting' or pl['waiting_for'] != 'browser_verify': raise VacoreError('El proceso no espera una verificación.')
        errors = _list(errors, 20, 600); clean = []
        for r in (results if isinstance(results, list) else [])[:60]:
            if isinstance(r, dict): clean.append({'criterion': _txt(r.get('criterion'), 10), 'name': _txt(r.get('name'), 120), 'ok': r.get('ok') is True, 'detail': _txt(r.get('detail'), 300)})
        self._finish_verify(pl, errors, clean, True); pl['status'] = 'running'; pl['waiting_for'] = None; self._save(pl); self._spawn(id)

    def resume(self, id, body):
        pl = self._load(id); a = body.get('action'); w = pl['waiting_for']
        if pl['status'] != 'waiting': raise VacoreError('El proceso no está en pausa.')
        if w == 'budget' and a == 'more_calls': pl['request']['max_calls'] = min(MAX_CALLS, pl['request']['max_calls'] + 10); pl['request']['max_tokens'] = min(MAX_TOKENS, pl['request'].get('max_tokens', DEFAULT_TOKENS) + 200_000)
        elif w == 'stuck' and a == 'more_rounds': pl['request']['max_fix_rounds'] = min(MAX_ROUNDS, pl['request']['max_fix_rounds'] + 2)
        elif w == 'stuck' and a == 'regen_tests':
            # For when the measurements, not the app, are probably wrong: new tests from the current code, plus two more rounds.
            pl['tests'] = None; pl['tests_regen'] += 1; pl['stuck'] = None; pl['fix_probe'] = None; pl['stage'] = 'verify'
            pl['request']['max_fix_rounds'] = min(MAX_ROUNDS, pl['fix_round'] + 2); self._log(pl, 'Pediste regenerar las pruebas con el código actual.')
        elif w == 'stuck' and a == 'accept_as_is':
            pl['accepted_with_failures'] = True; pl['stage'] = 'docs'; pl['stuck'] = None; self._log(pl, 'Seguiste adelante con los fallos anotados.')
        elif w == 'resume' and a == 'continue': pass
        elif w == 'browser_verify' and a == 'static_only':
            self._finish_verify(pl, [], None, False); self._log(pl, 'Verificación solo estática (sin navegador).')
        else: raise VacoreError('Acción no válida para el estado actual.')
        pl['status'] = 'running'; pl['waiting_for'] = None; self._save(pl); self._spawn(id); return {'status': 'running'}

    def cancel(self, id):
        self.s.cancel_pipeline(id); pl = self._load(id)
        if pl['status'] == 'waiting': pl['status'] = 'cancelled'; pl['waiting_for'] = None; self._log(pl, 'Cancelado.'); self._save(pl)
        return {'requested': True}

    def recover(self):
        """After a restart nothing is running: processes that were active wait for you to continue."""
        for r in self.s.rows("SELECT id FROM pipelines WHERE status='running'"):
            pl = self._load(r['id']); pl['status'] = 'waiting'; pl['waiting_for'] = 'resume'; pl['wait_msg'] = 'VACORE se reinició. Pulsa Continuar para retomar donde quedó.'; self._save(pl)

    # ------------------------------------------------------------------ plumbing
    @staticmethod
    def _int(v, default, lo, hi):
        try: return max(lo, min(hi, int(v))) if v is not None else default
        except (TypeError, ValueError): raise VacoreError('Número inválido en los límites del proceso.')
    def _load(self, id): pl = self.s.pipeline(id); pl.pop('created', None); pl.pop('updated', None); return pl
    def _save(self, pl): self.s.save_pipeline(pl['id'], pl)
    def _ws(self, pl): return Workspace(self.s.project(pl['project_id'])['root'])
    def _log(self, pl, msg): pl['log'].append({'t': now(), 'stage': pl['stage'], 'msg': str(msg)[:600]}); pl['log'] = pl['log'][-200:]
    def _spawn(self, id):
        with self.mutex:
            t = self.threads.get(id)
            if t and t.is_alive(): return
            t = threading.Thread(target=self._drive, args=(id,), daemon=True); self.threads[id] = t; t.start()
    def wait(self, id, timeout=30):
        """Block until the worker stops (tests and scripts)."""
        t = self.threads.get(id)
        if t: t.join(timeout)

    def _drive(self, id):
        while True:
            pl = None
            try:
                pl = self._load(id)
                if self.s.pipeline_cancelled(id) and pl['status'] == 'running': raise Cancelled()
                if pl['status'] == 'running': getattr(self, '_st_' + pl['stage'])(pl)
            except Stop as st:
                pl['status'] = 'waiting'; pl['waiting_for'] = st.kind; pl['wait_msg'] = str(st); self._log(pl, str(st))
            except Cancelled:
                pl = pl or self._load(id); pl['status'] = 'cancelled'; pl['waiting_for'] = None; self._log(pl, 'Cancelado.')
            except Exception as e:
                pl = pl or self._load(id); pl['status'] = 'failed'; pl['waiting_for'] = None
                pl['error'] = str(e)[:700] if isinstance(e, VacoreError) else 'Error interno del proceso (' + type(e).__name__ + ').'; self._log(pl, 'Detenido: ' + pl['error'])
            if pl: self._save(pl)
            with self.mutex:
                if self._load(id)['status'] != 'running': self.threads.pop(id, None); return

    def _progress(self, pl):
        order = {s: i for i, s in enumerate(STAGES)}; cur = order.get(pl['stage'], 0); done = pl['status'] == 'done'; out = []
        for s in STAGES:
            if done or (order[s] < cur and not (s == 'fix' and not pl['fix_round'])): st = 'done'
            elif s == pl['stage']: st = 'current'
            elif s == 'fix' and not pl['fix_round'] and order[s] < cur: st = 'skipped'
            elif s == 'polish' and not pl['request']['polish'] and order[s] < cur: st = 'skipped'
            else: st = 'pending'
            if s == 'fix' and not pl['fix_round'] and (done or cur > order['fix']): st = 'skipped'
            if s == 'polish' and (not pl['request']['polish'] or pl['polish']['reverted']) and (done or cur > order['polish']): st = 'skipped'
            out.append({'id': s, 'label': STAGE_LABEL[s], 'state': st})
        return out

    def _checkpoint(self, pl, kind, message):
        if kind in AUTONOMY[pl['request']['autonomy']]: raise Stop('approve_' + kind, message)

    # ------------------------------------------------------------------ model calls
    def _call(self, pl, role, data, validate, mode, text='', extra='', tier=None, avoid=(), priority=None):
        """One model call as a normal run. `validate(obj, run_id)` returns the normalised result or raises VacoreError
        (then the model is asked once more, told what was wrong)."""
        req = pl['request']; last = ''
        for attempt in range(2):
            if pl['usage']['calls'] >= req['max_calls']: raise Stop('budget', f"Llegaste al límite de {req['max_calls']} llamadas a modelos. Puedes darle 10 más.")
            used = pl['usage']['input_tokens'] + pl['usage']['output_tokens']; cap = req.get('max_tokens', DEFAULT_TOKENS)
            if used >= cap: raise Stop('budget', f"Llegaste al límite de {cap:,} tokens ({used:,} usados). Puedes darle más.".replace(',', '.'))
            if self.s.pipeline_cancelled(pl['id']): raise Cancelled()
            system, skills = prompts.compose(role, text or req['objective'], (_rt(pl) or {}).get('stack') or (pl['spec'] or {}).get('stack', 'web-vanilla'), extra)
            payload = dict(data)
            if last: payload['correccion_pedida'] = 'Tu respuesta anterior no sirvió: ' + last + ' Corrígelo y responde otra vez con el JSON completo.'
            user = json.dumps(payload, ensure_ascii=False)
            if len(user.encode('utf-8')) > 100_000: raise VacoreError('Contexto combinado excesivo para la etapa ' + role + '.')
            messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]
            run_id = self.s.create_run(pl['project_id'], {'mode': mode, 'objective': f"[{role}] " + (text or req['objective'])[:200], 'provider': req['provider'], 'model': req['model'],
                                                         'pipeline': {'id': pl['id'], 'stage': pl['stage'], 'role': role}, 'consent': req['consent']})
            self.s.state(run_id, 'running'); self.s.event(run_id, 'harness', f"proceso / {role} / {', '.join(skills) or 'sin habilidades'}")
            pl['usage']['calls'] += 1; pl['runs'].append({'run': run_id, 'role': role, 'stage': pl['stage']}); started = time.monotonic(); route = None
            if not self.e.slot.acquire(timeout=900): raise VacoreError('Otra ejecución mantiene ocupado el modelo. Inténtalo de nuevo.')
            try:
                if req['provider'] == 'auto':
                    areq = {'mode': mode, 'objective': text or req['objective'], 'consent': req['consent'], 'auto_providers': req['auto_providers'], 'priority': priority or req['priority']}
                    obj, usage, route = self.e._auto(run_id, areq, messages, len(user), tier=tier or ROLE_TIER[role], avoid=avoid, raw=True)
                else:
                    self.s.event(run_id, 'model', req['provider'] + ' / ' + req['model'])
                    obj, usage = self.e.provider(req['provider'], req['model'], messages, req['consent'], raw=True)
            except Exception as ex:
                self.s.state(run_id, 'failed', error=str(ex)[:300] if isinstance(ex, VacoreError) else 'Error del proveedor'); raise
            finally: self.e.slot.release()
            usage = dict(usage or {}); pl['usage']['input_tokens'] += usage.get('input_tokens') or 0; pl['usage']['output_tokens'] += usage.get('output_tokens') or 0
            served = usage.get('served_by') or (route['attempts'][-1]['model'] if route else req['model'])
            if served and served not in pl['models']: pl['models'].append(served)
            if route and route.get('degraded'): self._log(pl, f'Ningún modelo permitido alcanza el nivel que pide «{role}»: se usó el mejor disponible. Revisa la calidad.')
            if self.s.pipeline_cancelled(pl['id']): self.s.state(run_id, 'cancelled'); raise Cancelled()
            try: norm = validate(obj, run_id)
            except VacoreError as ve:
                last = str(ve)[:400]; self.s.state(run_id, 'failed', error='Respuesta no válida: ' + last); self._log(pl, f'«{role}» respondió algo inválido ({last[:160]}).')
                if attempt: raise VacoreError(f'La etapa «{role}» no produjo un resultado válido: {last}') from None
                continue
            result = {'answer': _txt(norm.get('answer') or norm.get('summary') or '', 6000), 'role': role, 'usage': usage, 'route': route, 'duration_ms': int((time.monotonic() - started) * 1000),
                      'plan': norm.get('plan', []), 'changes_count': norm.get('staged', 0), 'lesson': norm.get('lesson'), 'skills': skills}
            self.s.state(run_id, 'completed', result); self.s.event(run_id, 'complete', 'Etapa completada.')
            for sk in skills:
                if sk not in pl['skills']: pl['skills'].append(sk)
            if route:
                ok = [a['provider'] for a in route['attempts'] if a['ok']]
                if role in ('constructor', 'corrector') and ok and ok[-1] not in pl['built_by']: pl['built_by'].append(ok[-1])
            elif role in ('constructor', 'corrector') and req['provider'] not in pl['built_by']: pl['built_by'].append(req['provider'])
            return norm, run_id
        raise VacoreError('Etapa sin resultado.')  # unreachable

    # ------------------------------------------------------------------ project files
    def _read_all(self, pl, limit=CONTEXT_BYTES, first=()):
        w = self._ws(pl); rank = lambda p: (0 if p in first else 1, ['index.html', 'app.js', 'script.js', 'main.js', 'style.css'].index(p) if p in ('index.html', 'app.js', 'script.js', 'main.js', 'style.css') else 9, p)
        out = {}; total = 0
        for f in sorted(w.tree()['files'], key=lambda f: rank(f['path'])):
            if total + f['bytes'] > limit: continue
            try: out[f['path']] = w.read(f['path'])['content']
            except VacoreError: continue
            total += f['bytes']
        return out
    def _index(self, pl): return [f['path'] for f in self._ws(pl).tree()['files']][:150]
    def _ctx(self, pl, paths, limit=CONTEXT_BYTES):
        """Existing files among `paths` (content + hash), in order, up to `limit` bytes."""
        w = self._ws(pl); out = []; total = 0
        for p in paths:
            try: f = w.read(p)
            except VacoreError: continue
            if total + f['bytes'] > limit: continue
            out.append(f); total += f['bytes']
        return out

    def _norm_edit(self, obj):
        if not isinstance(obj.get('changes', []), list): raise VacoreError('changes debe ser una lista de archivos.')
        changes = []
        for c in obj.get('changes', []):
            if not isinstance(c, dict) or not isinstance(c.get('path'), str) or not isinstance(c.get('content'), str): raise VacoreError('Cada cambio necesita path y content (texto completo del archivo).')
            changes.append({'path': c['path'], 'content': c['content']})
        if len(changes) > MAX_CHANGES: raise VacoreError(f'Máximo {MAX_CHANGES} archivos por respuesta: divide el trabajo.')
        return {'answer': _txt(obj.get('answer'), 6000), 'plan': _list(obj.get('plan'), 20, 600), 'changes': changes, 'lesson': clean_lesson(obj.get('lesson'))}

    def _edit_validator(self, pl, ctx, only=None):
        w = self._ws(pl); expected = {f['path']: f['hash'] for f in ctx}
        def v(obj, run_id):
            n = self._norm_edit(obj)
            if only is not None:
                n['changes'] = [c for c in n['changes'] if c['path'] in only]
                if not n['changes'] and only: raise VacoreError('Entrega el archivo ' + ', '.join(sorted(only)) + ' completo en changes.')
            n['staged'] = self.s.stage(run_id, w, n['changes'], expected); return n
        return v

    def _apply_run(self, pl, run_id):
        """Apply every pending change of a run. A change that cannot be applied becomes a finding for the Corrector."""
        failures = []
        for c in self.s.run(run_id)['changes']:
            if c['state'] != 'pending': continue
            try: self.s.apply(c['id'])
            except VacoreError as e: failures.append({'severity': 'alta', 'file': c['path'], 'problem': 'No se pudo aplicar el cambio: ' + str(e)[:200]})
        pl['apply_failures'] = failures
        if failures: self._log(pl, f'{len(failures)} cambio(s) no se pudieron aplicar.')
        return failures
    def _apply_pending(self, pl):
        if pl.get('pending_run'): self._apply_run(pl, pl['pending_run']); pl['pending_run'] = None

    def _deliver(self, pl, run_id, kind, message):
        """Apply now, or wait for your approval first (autonomy 'pasos')."""
        if kind in AUTONOMY[pl['request']['autonomy']]: pl['pending_run'] = run_id; raise Stop('approve_' + kind, message)
        self._apply_run(pl, run_id)

    # ------------------------------------------------------------------ stage 0: brief
    def _v_spec(self, obj, run_id):
        crit = []
        for c in (obj.get('criteria') if isinstance(obj.get('criteria'), list) else [])[:12]:
            text = _txt(c.get('text'), 300) if isinstance(c, dict) else _txt(c, 300)
            if text: crit.append({'id': f'C{len(crit) + 1}', 'text': text, 'check': 'manual' if isinstance(c, dict) and c.get('check') == 'manual' else 'auto'})
        if len(crit) < 2: raise VacoreError('Faltan criterios de aceptación: escribe entre 3 y 10, cada uno comprobable mirando la app.')
        return {'title': _txt(obj.get('title'), 120) or 'Proyecto', 'summary': _txt(obj.get('summary'), 1500), 'users': _txt(obj.get('users'), 300), 'stack': 'web-vanilla',
                'features': _list(obj.get('features'), 12, 300), 'constraints': _list(obj.get('constraints'), 12, 300), 'assumptions': _list(obj.get('assumptions'), 12, 300),
                'questions': _list(obj.get('questions'), 3, 300), 'criteria': crit}

    def _v_solution(self, obj, run_id):
        kind = obj.get('kind')
        if kind not in ('web',) + tuple(kinds.RUNTIMES): raise VacoreError('kind debe ser web, python o node.')
        alts = [{'kind': a.get('kind') if a.get('kind') in ('web',) + tuple(kinds.RUNTIMES) else _txt(a.get('kind'), 20), 'why_not': _txt(a.get('why_not'), 300)} for a in (obj.get('alternatives') if isinstance(obj.get('alternatives'), list) else [])[:4] if isinstance(a, dict)]
        reason = _txt(obj.get('reason'), 600)
        if not reason: raise VacoreError('Explica en reason por qué elegiste ese tipo.')
        return {'kind': kind, 'title': _txt(obj.get('title'), 120), 'reason': reason, 'alternatives': alts, 'structure': _list(obj.get('structure'), 12, 200), 'limits': _list(obj.get('limits'), 6, 300)}

    def _decide(self, pl):
        """Arquitecto de solución: elige el tipo de proyecto antes de cualquier especificación y deja la decisión razonada (se muestra al aprobar)."""
        req = pl['request']
        d, run = self._call(pl, 'solucion', {'objective': req['objective'], 'file_index': self._index(pl)}, self._v_solution, 'architect', text=req['objective'])
        req['kind'] = d['kind']; req['verify'] = kinds.RUNTIMES[d['kind']]['stack'] if d['kind'] in kinds.RUNTIMES else 'browser'; pl['decision'] = d
        self._log(pl, f"Arquitecto de solución: {kinds.RUNTIMES[d['kind']]['label'] if d['kind'] in kinds.RUNTIMES else 'aplicación web'}. {d['reason']}")

    def _st_brief(self, pl):
        req = pl['request']; data = {'objective': req['objective'], 'file_index': self._index(pl)}
        if pl['feedback']: data['feedback'] = pl['feedback']; data['especificacion_anterior'] = pl['spec']
        if req.get('kind') == 'auto': self._decide(pl)
        spec, run = self._call(pl, 'producto', data, self._v_spec, 'architect', text=req['objective'])
        if _rt(pl): spec['stack'] = _rt(pl)['stack']
        if pl.get('decision'): spec['decision'] = pl['decision']
        pl['spec'] = spec; pl['feedback'] = None; pl['plan'] = None; pl['tests'] = None
        pl['criteria'] = [{**c, 'status': 'pending', 'evidence': ''} for c in spec['criteria']]
        self._log(pl, f"Especificación lista: {len(spec['criteria'])} criterios de aceptación." + (' El modelo pregunta: ' + ' · '.join(spec['questions']) if spec['questions'] else ''))
        pl['stage'] = 'plan'; self._checkpoint(pl, 'spec', 'Revisa la especificación y los criterios de aceptación. Aprueba o pide cambios.')

    # ------------------------------------------------------------------ stage 1: plan
    def _v_plan(self, obj, run_id, ids, existing, w, kind='web'):
        files = []; steps = []
        def clean(path):
            p = _txt(path, 200)
            try: w.path(p, True)
            except VacoreError: raise VacoreError(f'Ruta no permitida en el plan: «{p}». Usa rutas relativas como index.html o js/app.js.')
            return p
        for f in (obj.get('files') if isinstance(obj.get('files'), list) else []):
            p = clean(f.get('path') if isinstance(f, dict) else f)
            if p and p not in [x['path'] for x in files]: files.append({'path': p, 'purpose': _txt(f.get('purpose'), 300) if isinstance(f, dict) else ''})
        for s in (obj.get('steps') if isinstance(obj.get('steps'), list) else [])[:6]:
            if not isinstance(s, dict): continue
            sf = []
            for p in (s.get('files') if isinstance(s.get('files'), list) else [])[:5]:
                p = clean(p)
                if p and p not in sf: sf.append(p)
                if p and p not in [x['path'] for x in files]: files.append({'path': p, 'purpose': ''})
            covers = [c for c in (s.get('covers') if isinstance(s.get('covers'), list) else []) if c in ids]
            if sf: steps.append({'id': f'S{len(steps) + 1}', 'title': _txt(s.get('title'), 200) or f'Paso {len(steps) + 1}', 'files': sf, 'covers': covers})
        if not steps: raise VacoreError('El plan necesita al menos un paso con archivos.')
        missing = [i for i in ids if i not in {c for s in steps for c in s['covers']}]
        if missing: raise VacoreError('Los pasos no cubren estos criterios de aceptación: ' + ', '.join(missing) + '. Ajusta covers o añade un paso.')
        rt = kinds.RUNTIMES.get(kind)
        if rt:
            if rt['entry'] not in [f['path'] for f in files] and rt['entry'] not in existing: raise VacoreError(f"El plan debe incluir {rt['entry']} en la raíz (punto de entrada del programa).")
            if any(not f['path'].endswith(rt['exts']) for f in files): raise VacoreError(f"Un programa {rt['label']} solo lleva archivos {rt['exts'][0]} (y como mucho {', '.join(rt['exts'][1:])}).")
            if any(f['path'].startswith('tests/') for f in files): raise VacoreError('No planifiques la carpeta tests/: las pruebas las escribe otra etapa.')
        elif 'index.html' not in [f['path'] for f in files] and 'index.html' not in existing: raise VacoreError('El plan debe incluir index.html en la raíz.')
        if len(files) > 12: raise VacoreError('Demasiados archivos (máximo 12).')
        return {'files': files, 'steps': steps, 'risks': _list(obj.get('risks'), 8, 300), 'summary': f'{len(steps)} paso(s), {len(files)} archivo(s)'}

    def _st_plan(self, pl):
        ids = [c['id'] for c in pl['criteria']]; existing = self._index(pl); w = self._ws(pl)
        data = {'especificacion': pl['spec'], 'file_index': existing}
        if pl['plan_feedback']: data['feedback'] = pl['plan_feedback']; data['plan_anterior'] = pl['plan']
        plan, run = self._call(pl, 'arquitecto', data, lambda o, r: self._v_plan(o, r, ids, existing, w, pl['request'].get('kind', 'web')), 'architect', text=pl['spec']['summary'] + ' ' + pl['request']['objective'])
        pl['plan'] = plan; pl['plan_feedback'] = None; pl['step_index'] = 0; self._log(pl, 'Plan listo: ' + plan['summary'] + '.')
        pl['stage'] = 'build'; self._checkpoint(pl, 'plan', 'Revisa el plan de archivos y pasos. Aprueba o pide cambios.')

    # ------------------------------------------------------------------ stage 2: build
    def _st_build(self, pl):
        steps = pl['plan']['steps']; i = pl['step_index']
        if i >= len(steps): pl['stage'] = 'verify'; return
        step = steps[i]; plan_files = [f['path'] for f in pl['plan']['files']]
        ctx = self._ctx(pl, step['files'] + [p for p in plan_files if p not in step['files']])
        crit = [c for c in pl['spec']['criteria'] if c['id'] in step['covers']]
        data = {'especificacion': {k: pl['spec'][k] for k in ('title', 'summary', 'features', 'constraints', 'assumptions')}, 'criterios_de_este_paso': crit,
                'plan': {'files': pl['plan']['files'], 'steps': steps}, 'paso_actual': step, 'numero_de_paso': f'{i + 1} de {len(steps)}',
                'files': [{'path': f['path'], 'content': f['content']} for f in ctx], 'file_index': self._index(pl)}
        text = pl['spec']['summary'] + ' ' + ' '.join(c['text'] for c in crit) + ' ' + pl['request']['objective']
        norm, run = self._call(pl, 'constructor', data, self._edit_validator(pl, ctx), 'builder' if not ctx else 'coder', text=text, tier=3 if len(step['files']) >= 4 else None)
        pl['step_index'] = i + 1; self._log(pl, f"Paso {i + 1}/{len(steps)} «{step['title']}»: {norm['staged']} archivo(s) propuestos.")
        if pl['step_index'] >= len(steps): pl['stage'] = 'verify'
        self._deliver(pl, run, 'step', f"Revisa los cambios del paso {i + 1} (panel Código) y aprueba para aplicarlos.")

    # ------------------------------------------------------------------ stage 3: verify
    def _v_tests(self, obj, run_id, auto_ids, code=None):
        tests = []; dropped = 0
        for t in (obj.get('tests') if isinstance(obj.get('tests'), list) else [])[:20]:
            if not isinstance(t, dict) or t.get('criterion') not in auto_ids: continue
            steps = []; valid = True
            for s in (t.get('steps') if isinstance(t.get('steps'), list) else [])[:12]:
                sel = _txt(s.get('sel'), 120) if isinstance(s, dict) else ''
                if not isinstance(s, dict) or s.get('do') not in TEST_OPS or (s['do'] != 'wait' and not SELECTOR.match(sel)): valid = False; break   # a changed test could pass for the wrong reason: drop it whole
                v = s.get('value'); v = '' if v is None else str(v)[:200]
                steps.append({'do': s['do'], **({'sel': sel} if s['do'] != 'wait' else {}), **({'value': v} if s['do'] in ('type', 'expect_text', 'expect_value', 'expect_count', 'wait') else {})})
            if valid and code is not None:
                # An id or class that appears nowhere in the code can only fail for the wrong reason: that is a bad test, not a bad app.
                tokens = {m for st in steps if st.get('sel') for m in re.findall(r'[#.]([A-Za-z_][\w-]*)', st['sel'])}
                if any(tok.lower() not in code for tok in tokens): dropped += 1; continue
            if valid and steps and any(x['do'].startswith('expect') for x in steps): tests.append({'criterion': t['criterion'], 'name': _txt(t.get('name'), 120) or t['criterion'], 'steps': steps})
        if not tests: raise VacoreError('No devolviste ninguna prueba válida: usa solo los pasos permitidos, selectores que existan y al menos un expect_*.')
        return {'tests': tests, 'dropped': dropped, 'summary': f'{len(tests)} prueba(s)' + (f' ({dropped} descartada(s) por usar selectores que no existen en el código)' if dropped else '')}

    def _static(self, pl, files): return (_rt(pl)['check'](files) if _rt(pl) else staticcheck.check(files))

    def _v_tests_rt(self, obj, run_id, auto_ids, code, rt):
        """Pruebas del Probador: solo imports y llamadas permitidos, y solo nombres que existen en el código."""
        out = []; dropped = 0
        for f in (obj.get('files') if isinstance(obj.get('files'), list) else [])[:4]:
            if not isinstance(f, dict) or not isinstance(f.get('path'), str) or not isinstance(f.get('content'), str): continue
            cov = rt['validate'](f['path'], f['content'], auto_ids)
            if rt['ghost'](f['content'], code): dropped += 1; continue
            out.append({'path': f['path'], 'content': f['content'], 'criteria': sorted(cov)})
        if not out: raise VacoreError(f"No devolviste ninguna prueba válida: archivos {rt['test_glob']} con pruebas cuyo nombre empiece por el id del criterio, que importen solo módulos que existen y nombres que existen en el código.")
        return {'tests': out, 'dropped': dropped, 'summary': f'{len(out)} archivo(s) de pruebas' + (f' ({dropped} descartado(s) por importar nombres que no existen en el código)' if dropped else '')}

    def _st_verify_rt(self, pl, files):
        rt = _rt(pl)
        if any(f['severity'] == 'alta' for f in pl['static']):      # código peligroso o que ni compila: no se ejecuta, se corrige primero
            self._log(pl, 'El análisis encontró problemas graves: el programa no se ejecuta hasta corregirlos.'); self._finish_verify(pl, [], None, False); return
        auto = [c for c in pl['criteria'] if c['check'] == 'auto']
        if pl['tests'] is None:
            pl['tests'] = []
            if auto:
                code = {p: t for p, t in files.items() if rt['is_code'](p) and not p.startswith('tests/')}
                try:
                    res, run = self._call(pl, rt['tester'], {'criterios': auto, **({'pruebas_sospechosas': pl['suspect_tests']} if pl.get('suspect_tests') else {}), 'files': [{'path': p, 'content': t} for p, t in _fit(code, CONTEXT_BYTES)[0].items()]},
                                          lambda o, r: self._v_tests_rt(o, r, {c['id'] for c in auto}, code, rt), 'review', text=pl['spec']['summary'] + ' ' + ' '.join(c['text'] for c in auto))
                    pl['tests'] = res['tests']; pl['suspect_tests'] = None; self._log(pl, f"{res['summary']} preparado(s).")
                except VacoreError as e: self._log(pl, 'No se pudieron generar pruebas automáticas: ' + str(e)[:200])
        self._log(pl, 'Ejecutando el programa y sus pruebas en una copia temporal…')
        errors, rows = [], []
        results, out = rt['run'](self._ws(pl), {t['path']: t['content'] for t in (pl['tests'] or [])})
        if results is None: errors.append(out)
        elif not results and pl['tests']: errors.append('No se ejecutó ninguna prueba. Salida: ' + out[-300:].strip())
        for r in results or []:
            ident = rt['test_id'](r)
            if not ident:
                if r['status'] in ('fail', 'error'): errors.append(f"{r['id'].rsplit('.', 1)[-1]}: {r['detail'][-300:].strip()}")
                continue
            rows.append({'criterion': ident[0], 'name': ident[1], 'ok': r['status'] in ('ok', 'skip'), 'detail': '' if r['status'] in ('ok', 'skip') else (r['detail'][-300:].strip() or 'falló')})
        self._finish_verify(pl, errors, rows, True)

    def _st_verify(self, pl):
        files = self._read_all(pl, STATIC_BYTES); pl['code_hash'] = _digest(files)
        pl['static'] = self._static(pl, files) + pl['apply_failures']
        if _rt(pl): return self._st_verify_rt(pl, files)
        auto = [c for c in pl['criteria'] if c['check'] == 'auto']
        if pl['tests'] is None:
            pl['tests'] = []
            if auto and 'index.html' in files:
                try:
                    res, run = self._call(pl, 'probador', {'criterios': auto, **({'pruebas_sospechosas': pl['suspect_tests']} if pl.get('suspect_tests') else {}), 'files': [{'path': p, 'content': t} for p, t in _fit({p: t for p, t in files.items() if p.endswith(('.html', '.js'))}, CONTEXT_BYTES)[0].items()]},
                                          lambda o, r: self._v_tests(o, r, {c['id'] for c in auto}, '\n'.join(files.values()).lower()), 'review', text=pl['spec']['summary'] + ' ' + ' '.join(c['text'] for c in auto))
                    pl['tests'] = res['tests']; pl['suspect_tests'] = None; self._log(pl, f"{res['summary']} automáticas preparadas.")
                except VacoreError as e: self._log(pl, 'No se pudieron generar pruebas automáticas: ' + str(e)[:200])
        if pl['request']['verify'] == 'static' or 'index.html' not in files: self._finish_verify(pl, [], None, False); return
        raise Stop('browser_verify', 'Verificando en el navegador: se abre la vista previa y se ejecutan las pruebas. Mantén abierta la pestaña de VACORE.')

    def _finish_verify(self, pl, errors, results, browser):
        failures = []; byc = {}; before = copy.deepcopy(pl['criteria']); prev_verify = pl['verify']
        for r in results or []: byc.setdefault(r['criterion'], []).append(r)
        for c in pl['criteria']:
            rs = byc.get(c['id'], [])
            if c['check'] == 'manual': c['status'] = 'manual'; c['evidence'] = 'Requiere tu revisión visual.'
            elif not rs: c['status'] = 'manual'; c['evidence'] = 'Sin prueba automática: ' + ('solo verificación estática.' if not browser else 'no se pudo probar sola.')
            elif all(r['ok'] for r in rs): c['status'] = 'pass'; c['evidence'] = f"{len(rs)} prueba(s) correctas {_rt(pl)['ran'] if _rt(pl) else 'en el navegador'}."
            else:
                bad = [r for r in rs if not r['ok']]; c['status'] = 'fail'; c['evidence'] = '; '.join(f"«{r['name']}»: {r['detail']}" for r in bad)[:400]
                failures += [{'kind': 'prueba', 'criterion': c['id'], 'test': r['name'], 'detail': r['detail']} for r in bad]
        probe = pl.get('fix_probe'); pl['fix_probe'] = None
        if probe and browser and results:
            was = {c['id'] for c in before if c['status'] == 'pass'}; broke = [c['id'] for c in pl['criteria'] if c['id'] in was and c['status'] == 'fail']
            failing_before = sum(1 for c in before if c['status'] == 'fail'); failing_after = sum(1 for c in pl['criteria'] if c['status'] == 'fail')
            if broke and failing_after >= failing_before:
                # The round made things no better and broke what worked: undo it, keep the earlier measurements, and tell the next round.
                for c in self.s.run(probe['run'])['changes']:
                    if c['state'] == 'applied':
                        try: self.s.apply(c['id'], True)
                        except VacoreError: pass
                pl['criteria'] = before; pl['verify'] = prev_verify
                if pl['history']: pl['history'][-1]['answer'] += f" [REVERTIDA: empeoró, rompió {', '.join(broke)}. No repitas este enfoque]"
                self._log(pl, f"La ronda del Corrector rompió {', '.join(broke)} sin mejorar nada: se revirtió y el proyecto quedó como antes.")
                pl['stage'] = 'fix'; pl['fix_source'] = 'verify'; pl['static'] = self._static(pl, self._read_all(pl, STATIC_BYTES)) + pl['apply_failures']; return
            for f in failures:
                if f.get('criterion') in broke: f['regresion'] = True
        for e in dict.fromkeys(errors or []): failures.append({'kind': 'consola', 'detail': e})
        ran_ok = browser and not failures
        for f in pl['static']:
            if f['severity'] == 'alta' or (f['severity'] == 'media' and not (ran_ok and f['problem'].startswith('Posible error de sintaxis'))):
                failures.append({'kind': 'estático', 'file': f['file'], 'detail': f['problem']})
        for i, f in enumerate(failures): f['id'] = f'F{i + 1}'
        pl['verify'] = {'browser': browser, 'errors': errors or [], 'results': results or [], 'failures': failures, 'passed': not failures}
        if browser: pl['verified_in'] = pl['request']['kind'] if _rt(pl) else 'browser'
        elif not pl['verified_in']: pl['verified_in'] = 'static'
        self._log(pl, 'Verificación ' + ((_rt(pl)['ran_short'] if _rt(pl) else 'en navegador') if browser else 'estática') + ': ' + (f'{len(failures)} fallo(s).' if failures else 'sin fallos.'))
        if pl['polish']['pending']:   # verifying after the polish pass: never leave the project worse
            pl['polish']['pending'] = False
            if failures: self._revert_polish(pl)
            pl['stage'] = 'docs'; return
        if failures: pl['stage'] = 'fix'; pl['fix_source'] = 'verify'; return
        if pl['reviewed_hash'] != pl['code_hash'] and pl['review_round'] < 3: pl['stage'] = 'review'
        else: pl['stage'] = 'polish' if pl['request']['polish'] and not pl['polish']['done'] else 'docs'

    def _revert_polish(self, pl):
        for c in self.s.run(pl['polish']['run'])['changes']:
            if c['state'] == 'applied':
                try: self.s.apply(c['id'], True)
                except VacoreError: pass
        pl['polish']['reverted'] = True; self._log(pl, 'El pulido rompió algo: se revirtió y el proyecto quedó como estaba antes.')

    # ------------------------------------------------------------------ stage 4: review
    def _v_review(self, obj, run_id):
        findings = []
        for f in (obj.get('findings') if isinstance(obj.get('findings'), list) else [])[:12]:
            if not isinstance(f, dict) or not _txt(f.get('problem'), 600): continue
            sev = f.get('severity') if f.get('severity') in ('alta', 'media', 'baja') else 'media'
            findings.append({'id': f'R{len(findings) + 1}', 'severity': sev, 'file': _txt(f.get('file'), 200), 'where': _txt(f.get('where'), 200), 'problem': _txt(f.get('problem'), 600), 'fix': _txt(f.get('fix'), 600)})
        blocking = any(f['severity'] in ('alta', 'media') for f in findings)
        return {'verdict': 'cambios' if blocking else 'aprobado', 'findings': findings, 'summary': f"{'Cambios necesarios' if blocking else 'Aprobado'}: {len(findings)} hallazgo(s)."}

    def _st_review(self, pl):
        files = self._read_all(pl, STATIC_BYTES); shown, left = _fit(files, CONTEXT_BYTES)
        data = {'especificacion': pl['spec'], 'criterios': pl['criteria'], 'resultado_de_pruebas': (pl['verify'] or {}).get('results', []), 'hallazgos_estaticos': pl['static'], 'files': [{'path': p, 'content': t} for p, t in shown.items()], **({'archivos_no_incluidos_por_tamaño': left} if left else {})}
        res, run = self._call(pl, 'revisor', data, self._v_review, 'review', text=pl['spec']['summary'], avoid=tuple(pl['built_by']))
        pl['findings'] = res['findings']; pl['review_round'] += 1; pl['reviewed_hash'] = _digest(files); blocking = [f for f in res['findings'] if f['severity'] != 'baja']
        self._log(pl, 'Revisión: ' + res['summary'])
        if blocking: pl['stage'] = 'fix'; pl['fix_source'] = 'review'
        else: pl['stage'] = 'polish' if pl['request']['polish'] and not pl['polish']['done'] else 'docs'
        self._checkpoint(pl, 'review', 'Revisión terminada. Mira los hallazgos y aprueba para continuar.')

    # ------------------------------------------------------------------ stage 5: fix (the Corrector)
    def _failures_for_fix(self, pl):
        out = []
        if pl['fix_source'] == 'verify' or pl['fix_source'] is None: out += [{k: v for k, v in f.items()} for f in (pl['verify'] or {}).get('failures', [])]
        out += [{'kind': 'revisión', 'severity': f['severity'], 'file': f['file'], 'detail': f['problem'] + (' Sugerencia: ' + f['fix'] if f['fix'] else '')} for f in pl['findings'] if f['severity'] != 'baja' and pl['fix_source'] == 'review']
        for i, f in enumerate(out): f['id'] = f'F{i + 1}'
        return out

    def _st_fix(self, pl):
        req = pl['request']
        if pl['fix_round'] >= req['max_fix_rounds']:
            pl['stuck'] = {'round': pl['fix_round'], 'failures': self._failures_for_fix(pl)}
            raise Stop('stuck', f"El Corrector lleva {pl['fix_round']} ronda(s) sin dejar el proyecto limpio. Puedes darle 2 rondas más o seguir adelante con los fallos anotados.")
        fails = self._failures_for_fix(pl)
        if not fails: pl['stage'] = 'verify'; return
        sig = sorted([f.get('criterion', ''), f.get('test', ''), f.get('detail', '')] for f in fails if f['kind'] == 'prueba')   # lists: the state is stored as JSON
        if sig and sig == pl.get('last_fix_sig') and pl['tests_regen'] < 2 and pl['fix_source'] == 'verify' and len(sig) == len(fails):
            # A whole round changed the code and the very same measurements came back: suspect the tests before spending another Corrector call.
            pl['suspect_tests'] = [{'criterion': c, 'name': n, 'detail': d[:200]} for c, n, d in sig][:8]
            pl['tests'] = None; pl['tests_regen'] += 1; pl['last_fix_sig'] = None; pl['stage'] = 'verify'
            self._log(pl, 'Las mismas pruebas fallan igual tras una corrección: sospecho de las pruebas y las regenero antes de otra ronda.'); return
        pl['last_fix_sig'] = sig
        first = [f.get('file') for f in fails if f.get('file')]; files = self._read_all(pl, CONTEXT_BYTES, first)
        ctx = [{'path': p, 'content': t} for p, t in files.items()]; w = self._ws(pl); cx = [w.read(p) for p in files]
        left = [f['path'] for f in w.tree()['files'] if f['path'] not in files]
        rnd = pl['fix_round']; tier = min(3, 2 + rnd)
        data = {'especificacion': {k: pl['spec'][k] for k in ('title', 'summary', 'constraints')}, 'fallos': fails, 'historial_de_arreglos': pl['history'][-4:], 'ronda': f'{rnd + 1} de {req["max_fix_rounds"]}', 'files': ctx, **({'archivos_no_incluidos_por_tamaño': left} if left else {})}
        text = ' '.join(f['detail'] for f in fails)[:600] + ' ' + pl['spec']['summary']
        norm, run = self._call(pl, 'corrector', data, self._edit_validator(pl, cx), 'debug', text=text, tier=tier, priority='calidad' if rnd >= 1 else None)
        pl['fix_round'] += 1; pl['history'].append({'round': pl['fix_round'], 'answer': norm['answer'][:400], 'files': [c['path'] for c in norm['changes']]})
        self._log(pl, f"Corrector (ronda {pl['fix_round']}): {norm['staged']} archivo(s) corregidos. {norm['answer'][:200]}")
        pl['stage'] = 'verify'; pl['apply_failures'] = []
        if not norm['staged']:
            if pl['tests_regen'] < 1 and pl['fix_source'] == 'verify' and any(f['kind'] == 'prueba' for f in fails):
                pl['tests'] = None; pl['tests_regen'] += 1; self._log(pl, 'El Corrector no cambió el código: pido regenerar las pruebas por si eran incorrectas.'); return
            pl['stage'] = 'fix'; pl['fix_round'] = req['max_fix_rounds']; return
        pl['fix_probe'] = {'run': run, 'round': pl['fix_round']} if pl['fix_source'] == 'verify' else None
        self._deliver(pl, run, 'fix', f"Revisa las correcciones de la ronda {pl['fix_round']} y aprueba para aplicarlas.")

    # ------------------------------------------------------------------ stage 6: polish
    def _st_polish(self, pl):
        pl['polish']['done'] = True
        if not pl['request']['polish']: pl['stage'] = 'docs'; return
        files = self._read_all(pl, CONTEXT_BYTES); w = self._ws(pl); cx = [w.read(p) for p in files]
        notes = [{'file': f['file'], 'detail': f['problem']} for f in pl['static'] if f['severity'] == 'baja'] + [{'file': f['file'], 'detail': f['problem']} for f in pl['findings'] if f['severity'] == 'baja']
        data = {'especificacion': {k: pl['spec'][k] for k in ('title', 'summary')}, 'sugerencias': notes, 'files': [{'path': p, 'content': t} for p, t in files.items()]}
        norm, run = self._call(pl, 'pulido', data, self._edit_validator(pl, cx), 'coder', text=pl['spec']['summary'])
        if not norm['staged']: self._log(pl, 'Pulido: no había nada que mejorar con seguridad.'); pl['stage'] = 'docs'; return
        self._log(pl, f"Pulido: {norm['staged']} archivo(s) mejorados (se verifica y se revierte si algo se rompe).")
        pl['polish']['run'] = run; pl['polish']['pending'] = True; pl['stage'] = 'verify'
        self._deliver(pl, run, 'polish', 'Revisa el pulido (diseño, textos y ortografía) y aprueba para aplicarlo.')

    # ------------------------------------------------------------------ stage 7: docs + lesson
    def _st_docs(self, pl):
        files = self._read_all(pl, 30_000); w = self._ws(pl); cx = self._ctx(pl, ['README.md'])
        data = {'especificacion': pl['spec'], 'nivel_de_tutor': TUTOR_LEVELS[pl['request']['tutor_level']], 'files': [{'path': p, 'content': t} for p, t in files.items()] + [{'path': f['path'], 'content': f['content']} for f in cx]}
        try:
            norm, run = self._call(pl, 'docs', data, self._edit_validator(pl, cx, only={'README.md'}), 'coder', text=pl['spec']['summary'])
            self._apply_run(pl, run); pl['lesson'] = norm['lesson']; pl['lesson_run'] = run; self._log(pl, 'README y lección listos.')
        except VacoreError as e: self._log(pl, 'No se pudo generar la documentación: ' + str(e)[:200])
        pl['stage'] = 'accept'

    # ------------------------------------------------------------------ stage 8: acceptance
    def _summary(self, pl):
        r = pl['report']; c = r['counts']
        return (f"Proceso completo «{pl['spec']['title']}»: {c['pass']} criterios comprobados, {c['fail']} con fallo, {c['manual']} para revisar a mano. "
                f"{r['calls']} llamadas, {r['fix_rounds']} ronda(s) del Corrector, verificación {r['verified']}. Archivos: {', '.join(r['files'])}.")[:3900]

    def _st_accept(self, pl):
        cr = pl['criteria']; counts = {k: sum(1 for c in cr if c['status'] == k) for k in ('pass', 'fail', 'manual')}; counts['pending'] = sum(1 for c in cr if c['status'] == 'pending')
        open_f = [f for f in pl['findings'] if f['severity'] != 'baja']
        pl['report'] = {'criteria': cr, 'counts': counts, 'open_findings': open_f, 'notes': [f for f in pl['findings'] if f['severity'] == 'baja'], 'files': [f['path'] for f in self._ws(pl).tree()['files']],
                        'calls': pl['usage']['calls'], 'fix_rounds': pl['fix_round'], 'reviews': pl['review_round'], 'models': pl['models'],
                        'verified': {'browser': 'en el navegador', 'python': 'ejecutando el programa con Python', 'node': 'ejecutando el programa con Node.js', 'static': 'solo estática'}.get(pl['verified_in'], 'no realizada'),
                        'polish': 'omitido' if not pl['request']['polish'] else 'revertido' if pl['polish']['reverted'] else 'aplicado' if pl['polish']['run'] else 'sin cambios',
                        'accepted_with_failures': pl['accepted_with_failures'], 'stages': [s['id'] for s in self._progress(pl) if s['state'] == 'done']}
        raise Stop('final_accept', 'Informe de aceptación listo. Revisa cada criterio con su evidencia y acepta el proyecto, o pide más cambios desde el estudio.')
