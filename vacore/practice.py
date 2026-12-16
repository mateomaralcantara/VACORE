"""Ejercicios de práctica del tutor: preguntas de opción múltiple hechas con el código real del proyecto.

El modelo solo redacta las preguntas. Todo lo demás lo decide el código: que cada pregunta sea válida, que el código citado
exista de verdad en el proyecto, el orden de las opciones, la corrección, el progreso por concepto y cuándo toca repasar.
"""
import hashlib, json, random, re
from datetime import datetime, timedelta, timezone
from . import prompts
from .core import VacoreError, Workspace, now

MIN_Q, MAX_Q, DEFAULT_Q = 3, 8, 5
EXAM_Q, EXAM_MIN, EXAM_MAX, PASS_RATIO = 10, 6, 12, 0.7
NAME = re.compile(r"^[^\W\d_][\w .'’-]{1,59}$")
INTERVAL_DAYS = (0, 1, 3, 7, 14)     # next review after N correct answers in a row
CODE_BYTES = 60_000
FIRST = ['index.html', 'app.js', 'script.js', 'main.js', 'style.css']

def _txt(v, n): return v.strip()[:n] if isinstance(v, str) else ''
def _norm(s): return re.sub(r'\s+', '', s)        # code is compared ignoring all whitespace

def _due(streak):
    return (datetime.now(timezone.utc) + timedelta(days=INTERVAL_DAYS[min(streak, len(INTERVAL_DAYS) - 1)])).isoformat(timespec='seconds')

def mastery(row): return row['correct'] / row['attempts'] if row['attempts'] else 0.0

class Practice:
    def __init__(self, engine): self.e = engine; self.s = engine.store

    # ---------------------------------------------------------------- creating a set
    def _files(self, pid):
        w = Workspace(self.s.project(pid)['root']); out = {}; total = 0
        rank = lambda f: (FIRST.index(f['path']) if f['path'] in FIRST else 9, f['path'])
        for f in sorted(w.tree()['files'], key=rank):
            if not f['path'].lower().endswith(('.html', '.htm', '.css', '.js', '.py', '.json', '.md')) or total + f['bytes'] > CODE_BYTES: continue
            try: out[f['path']] = w.read(f['path'])['content']
            except VacoreError: continue
            total += f['bytes']
        return out

    def _validate(self, obj, code, want):
        norm_code = _norm(code); out = []
        for e in (obj.get('exercises') if isinstance(obj.get('exercises'), list) else [])[:MAX_Q + 4]:
            if not isinstance(e, dict): continue
            q = _txt(e.get('question'), 400)
            raw = e.get('options') if isinstance(e.get('options'), list) else []
            opts = [_txt(o, 200) for o in raw if isinstance(o, str) and o.strip()]
            ans = e.get('answer')
            if not q or not 3 <= len(opts) <= 4 or len({o.lower() for o in opts}) != len(opts): continue
            if not isinstance(ans, int) or isinstance(ans, bool) or not 0 <= ans < len(opts): continue
            snippet = _txt(e.get('snippet'), 900)
            if snippet and _norm(snippet) not in norm_code: continue          # invented code: the question is about something that is not there
            out.append({'concept': (_txt(e.get('concept'), 60) or 'general').lower(), 'file': _txt(e.get('file'), 200), 'question': q, 'snippet': snippet,
                        'options': opts, 'answer': ans, 'explanation': _txt(e.get('explanation'), 600)})
        if len(out) < min(MIN_Q, want): raise VacoreError(f'Solo {len(out)} pregunta(s) válidas: hacen falta al menos {min(MIN_Q, want)}. Cada una necesita 3-4 opciones distintas, una correcta y código citado que exista.')
        return out[:want]

    def generate(self, pid, body):
        provider, model, auto, priority = self.e.provider_cfg(body)
        if provider != 'auto' and not model: raise VacoreError('Selecciona un modelo.')
        kind = 'exam' if body.get('kind') == 'exam' else 'practice'
        lo, hi, dflt = (EXAM_MIN, EXAM_MAX, EXAM_Q) if kind == 'exam' else (MIN_Q, MAX_Q, DEFAULT_Q)
        n = body.get('count', dflt); n = n if isinstance(n, int) and not isinstance(n, bool) else dflt; n = max(lo, min(hi, n))
        files = self._files(pid)
        if not files: raise VacoreError('Este proyecto todavía no tiene archivos de código para practicar.')
        rows = self.s.progress(pid); today = now()
        due = [r['concept'] for r in rows if r['due'] <= today][:6]; known = [r['concept'] for r in rows if r['streak'] >= 2 and r['due'] > today][:8]
        data = {'cantidad': n, **({'examen': 'Cubre conceptos distintos del código, sin repetir ideas, y reparte la dificultad.'} if kind == 'exam' else {}), 'conceptos_a_repasar': due, 'conceptos_dominados': known, 'files': [{'path': p, 'content': t} for p, t in files.items()]}
        system, skills = prompts.compose('ejercicios', ' '.join(due) or 'ejercicios de práctica', 'web-vanilla')
        user = json.dumps(data, ensure_ascii=False); messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]
        consent = body.get('consent') is True
        run_id = self.s.create_run(pid, {'mode': 'review', 'objective': '[ejercicios] ' + ('examen' if kind == 'exam' else 'práctica') + ' del proyecto', 'provider': provider, 'model': model, 'consent': consent,
                                         'pipeline': {'id': None, 'stage': 'practice', 'role': 'ejercicios'}})
        self.s.state(run_id, 'running'); self.s.event(run_id, 'harness', 'práctica / ejercicios / ' + (', '.join(skills) or 'sin habilidades'))
        if not self.e.slot.acquire(timeout=900): raise VacoreError('Otra ejecución mantiene ocupado el modelo. Inténtalo de nuevo.')
        try:
            if provider == 'auto':
                areq = {'mode': 'review', 'objective': 'ejercicios de práctica', 'consent': consent, 'auto_providers': auto, 'priority': priority}
                obj, usage, route = self.e._auto(run_id, areq, messages, len(user), tier=2, raw=True)
            else:
                self.s.event(run_id, 'model', provider + ' / ' + model); obj, usage = self.e.provider(provider, model, messages, consent, raw=True); route = None
            exercises = self._validate(obj if isinstance(obj, dict) else {}, '\n'.join(files.values()), n)
        except Exception as ex:
            self.s.state(run_id, 'failed', error=str(ex)[:300] if isinstance(ex, VacoreError) else 'Error del proveedor'); raise
        finally: self.e.slot.release()
        sid = self.s.create_practice(pid, {'kind': kind, 'finished': False, 'result': None, 'exercises': [], 'run': run_id, 'answers': {}})
        rng = random.Random(sid)                    # options are shuffled by code: a model that always puts the right one first cannot be exploited
        final = []
        for i, e in enumerate(exercises):
            idx = list(range(len(e['options']))); rng.shuffle(idx)
            final.append({**e, 'id': f'E{i + 1}', 'options': [e['options'][j] for j in idx], 'answer': idx.index(e['answer'])})
        data = self.s.practice(sid); data['exercises'] = final; data.pop('created', None); self.s.save_practice(sid, data)
        self.s.state(run_id, 'completed', {'answer': f'{len(final)} ejercicios', 'role': 'ejercicios', 'usage': dict(usage or {}), 'route': route, 'skills': skills}); self.s.event(run_id, 'complete', 'Ejercicios listos.')
        return sid

    # ---------------------------------------------------------------- doing it
    def view(self, sid):
        d = self.s.practice(sid); ans = d['answers']; kind = d.get('kind', 'practice'); open_exam = kind == 'exam' and not d.get('finished')
        hide = ('answer', 'explanation')
        def one(e):
            a = ans.get(e['id'])
            if a is None: return {k: v for k, v in e.items() if k not in hide}
            if open_exam: return {**{k: v for k, v in e.items() if k not in hide}, 'chosen': a['choice']}      # an exam shows nothing until it is finished
            return {**e, 'chosen': a['choice'], 'correct': a['correct']}
        ex = [one(e) for e in d['exercises']]
        return {'id': d['id'], 'project_id': d['project_id'], 'created': d['created'], 'kind': kind, 'finished': d.get('finished', kind != 'exam'), 'result': d.get('result'), 'exercises': ex,
                'answered': len(ans), 'total': len(ex), 'score': None if open_exam else sum(1 for a in ans.values() if a['correct'])}

    def answer(self, sid, body):
        d = self.s.practice(sid); eid = body.get('exercise'); choice = body.get('choice')
        ex = next((e for e in d['exercises'] if e['id'] == eid), None)
        if ex is None: raise VacoreError('Pregunta no encontrada.')
        if not isinstance(choice, int) or isinstance(choice, bool) or not 0 <= choice < len(ex['options']): raise VacoreError('Opción inválida.')
        ok = choice == ex['answer']
        if d.get('kind') == 'exam':
            if d.get('finished'): raise VacoreError('El examen ya terminó.')
            d['answers'][eid] = {'choice': choice, 'correct': ok}; d.pop('created', None); self.s.save_practice(sid, d)      # may be changed until the exam is finished
            return {'recorded': True, 'answered': len(d['answers']), 'total': len(d['exercises'])}
        if eid in d['answers']: raise VacoreError('Ya respondiste esta pregunta.')
        d['answers'][eid] = {'choice': choice, 'correct': ok}; d.pop('created', None); self.s.save_practice(sid, d)
        prog = self.s.record_answer(d['project_id'], ex['concept'], ok, _due)
        return {'correct': ok, 'answer': ex['answer'], 'explanation': ex['explanation'], 'concept': prog}

    def finish(self, sid):
        d = self.s.practice(sid)
        if d.get('kind') != 'exam': raise VacoreError('Solo los exámenes se terminan.')
        if d.get('finished'): raise VacoreError('El examen ya terminó.')
        if len(d['answers']) < len(d['exercises']): raise VacoreError(f"Faltan {len(d['exercises']) - len(d['answers'])} pregunta(s) por responder.")
        score = sum(1 for a in d['answers'].values() if a['correct']); total = len(d['exercises'])
        d['finished'] = True; d['result'] = {'score': score, 'total': total, 'passed': score / total >= PASS_RATIO, 'at': now()}
        for e in d['exercises']: self.s.record_answer(d['project_id'], e['concept'], d['answers'][e['id']]['correct'], _due)      # the exam counts toward mastery once, when it ends
        d.pop('created', None); self.s.save_practice(sid, d)
        return self.view(sid)

    def certificate(self, sid, name):
        d = self.s.practice(sid); r = d.get('result')
        if d.get('kind') != 'exam' or not d.get('finished') or not r or not r['passed']: raise VacoreError('Solo un examen aprobado (70 % o más) da constancia.')
        name = ' '.join(str(name or '').split())
        if not NAME.match(name): raise VacoreError('Escribe tu nombre (2 a 60 letras, espacios, punto, guion o apóstrofo).')
        concepts = sorted({e['concept'] for e in d['exercises']})
        code = 'VACORE-' + hashlib.sha256(f"{sid}|{r['score']}|{r['total']}|{r['at']}|{name}".encode()).hexdigest()[:12].upper()
        return {'name': name, 'project': self.s.project(d['project_id'])['name'], 'score': r['score'], 'total': r['total'], 'percent': round(100 * r['score'] / r['total']), 'date': r['at'][:10], 'concepts': concepts, 'code': code,
                'notice': 'Constancia interna de VACORE: demuestra que resolviste este examen en tu equipo. No es un título ni tiene validez oficial.'}

    def course(self, pid):
        """Learning path of a project: the concepts its lessons taught and its exercises asked about, with the student's progress on each."""
        self.s.project(pid); today = now(); mods = {}
        for r in self.s.rows('SELECT result FROM runs WHERE project_id=? AND result IS NOT NULL ORDER BY created DESC LIMIT 40', (pid,)):
            try: lesson = (json.loads(r['result']) or {}).get('lesson') or {}
            except (ValueError, TypeError): continue
            for c in lesson.get('concepts') or []:
                if isinstance(c, dict) and _txt(c.get('name'), 60): mods.setdefault(_txt(c['name'], 60).lower(), {'concept': _txt(c['name'], 60).lower(), 'about': _txt(c.get('explanation'), 300)})
        for row in self.s.progress(pid): mods.setdefault(row['concept'], {'concept': row['concept'], 'about': ''})
        prog = {r['concept']: r for r in self.s.progress(pid)}; out = []
        for m in mods.values():
            r = prog.get(m['concept']); att = r['attempts'] if r else 0; mas = round(mastery(r), 2) if r else 0.0
            status = 'sin empezar' if not att else ('dominado' if att >= 3 and mas >= 0.8 else 'en progreso')
            out.append({**m, 'attempts': att, 'mastery': mas, 'status': status, 'is_due': bool(r and r['due'] <= today)})
        order = {'en progreso': 0, 'sin empezar': 1, 'dominado': 2}; out.sort(key=lambda m: (order[m['status']], m['concept']))
        exams = [{'id': d['id'], 'created': d['created'], 'finished': d.get('finished'), 'result': d.get('result')} for d in self.s.practices(pid) if d.get('kind') == 'exam']
        return {'modules': out, 'mastered': sum(1 for m in out if m['status'] == 'dominado'), 'exams': exams}

    def overview(self, pid):
        self.s.project(pid); today = now(); rows = self.s.progress(pid)
        concepts = [{**r, 'mastery': round(mastery(r), 2), 'is_due': r['due'] <= today} for r in rows]
        sets = []
        for d in self.s.practices(pid):
            if d.get('kind') == 'exam': continue
            sets.append({'id': d['id'], 'created': d['created'], 'total': len(d['exercises']), 'answered': len(d['answers']), 'score': sum(1 for a in d['answers'].values() if a['correct'])})
        return {'sets': sets, 'concepts': concepts, 'due': [c['concept'] for c in concepts if c['is_due']]}
