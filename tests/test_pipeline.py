import json, tempfile, threading, time, unittest, urllib.request
from pathlib import Path
from vacore.core import Store, VacoreError
from vacore.engine import Engine
from vacore.pipeline import Pipeline, TEST_OPS
from vacore import router, staticcheck, prompts

INDEX = '<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Suma</title><link rel="stylesheet" href="style.css"></head><body><main><input id="a" type="number"><input id="b" type="number"><button id="sumar">Sumar</button><p id="res" aria-live="polite"></p></main><script src="app.js"></script></body></html>'
CSS = 'body{font-family:system-ui}main{max-width:320px;margin:2rem auto}'
APP_BUG = "// BUG\nfunction sumar(){var a=Number(document.getElementById('a').value),b=Number(document.getElementById('b').value);document.getElementById('res').textContent=String(a-b);}\ndocument.getElementById('sumar').addEventListener('click',sumar);\n"
APP_OK = "function sumar(){var a=Number(document.getElementById('a').value),b=Number(document.getElementById('b').value);document.getElementById('res').textContent=String(a+b);}\ndocument.getElementById('sumar').addEventListener('click',sumar);\n"
USAGE = {'input_tokens': 10, 'output_tokens': 5, 'cost_usd': None}

class Script:
    """Scripted model: answers by the [ROL:x] tag in the system prompt. `calls` records (role, extra) for assertions."""
    def __init__(self, **kw): self.kw = kw; self.calls = []; self.lock = threading.Lock()
    def __call__(self, provider, model, messages, consent=False, raw=False):
        role = messages[0]['content'].split('[ROL:')[1].split(']')[0]; data = json.loads(messages[1]['content'])
        with self.lock: self.calls.append((role, data))
        fn = getattr(self, role); r = fn(data)
        if isinstance(r, Exception): raise r
        return r, dict(USAGE)
    def count(self, role): return sum(1 for r, _ in self.calls if r == role)
    def producto(self, d): return {'title': 'Sumadora', 'summary': 'Suma dos números.', 'features': ['sumar'], 'criteria': [{'id': 'X', 'text': 'Suma 2 y 3 y muestra 5', 'check': 'auto'}, {'text': 'Con campos vacíos no falla', 'check': 'auto'}, {'text': 'Se ve ordenada', 'check': 'manual'}]}
    def arquitecto(self, d):
        if self.kw.get('bad_plan_once') and 'correccion_pedida' not in d and not getattr(self, '_bp', False): self._bp = True; return {'files': [{'path': 'index.html'}], 'steps': [{'files': ['index.html'], 'covers': ['C1']}]}
        return {'files': [{'path': 'index.html', 'purpose': 'estructura'}, {'path': 'style.css', 'purpose': 'estilos'}, {'path': 'app.js', 'purpose': 'lógica'}],
                'steps': [{'title': 'Estructura', 'files': ['index.html', 'style.css'], 'covers': ['C3']}, {'title': 'Lógica', 'files': ['app.js'], 'covers': ['C1', 'C2']}]}
    def constructor(self, d):
        if d['paso_actual']['id'] == 'S1': return {'answer': 'ok', 'plan': [], 'changes': [{'path': 'index.html', 'content': INDEX}, {'path': 'style.css', 'content': CSS}]}
        pad = '\n// ' + 'x' * 70_000 + '\n' if self.kw.get('big') else ''
        return {'answer': 'ok', 'plan': [], 'changes': [{'path': 'app.js', 'content': (APP_BUG if self.kw.get('bug', True) else APP_OK) + pad}]}
    def probador(self, d):
        if self.kw.get('ghost'):
            return {'tests': [{'criterion': 'C1', 'name': 'fantasma', 'steps': [{'do': 'click', 'sel': '#botonQueNoExiste'}, {'do': 'expect_exists', 'sel': '#res'}]},
                              {'criterion': 'C1', 'name': 'real', 'steps': [{'do': 'click', 'sel': '#sumar'}, {'do': 'expect_exists', 'sel': '#res'}]}]}
        return {'tests': [{'criterion': 'C1', 'name': 'suma 2+3', 'steps': [{'do': 'type', 'sel': '#a', 'value': '2'}, {'do': 'type', 'sel': '#b', 'value': '3'}, {'do': 'click', 'sel': '#sumar'}, {'do': 'expect_text', 'sel': '#res', 'value': '5'}]},
                          {'criterion': 'C2', 'name': 'vacío', 'steps': [{'do': 'click', 'sel': '#sumar'}, {'do': 'expect_exists', 'sel': '#res'}]},
                          {'criterion': 'C1', 'name': 'selector peligroso', 'steps': [{'do': 'click', 'sel': 'a<b'}, {'do': 'expect_exists', 'sel': '#res'}]}]}
    def revisor(self, d):
        if self.kw.get('review_finds') and self.count('revisor') == 1: return {'verdict': 'cambios', 'findings': [{'severity': 'media', 'file': 'app.js', 'where': 'sumar', 'problem': 'No valida vacío', 'fix': 'usar || 0'}]}
        return {'verdict': 'aprobado', 'findings': [{'severity': 'baja', 'file': 'style.css', 'problem': 'Podría tener más contraste'}]}
    def corrector(self, d):
        if self.kw.get('never_fix'): return {'answer': 'no sé', 'plan': [], 'changes': []}
        if self.kw.get('break_first') and self.count('corrector') == 1: return {'answer': 'cambio arriesgado', 'plan': [], 'changes': [{'path': 'app.js', 'content': APP_BUG + '// BREAK\n'}]}
        if self.kw.get('cosmetic_fix'): return {'answer': 'retoque', 'plan': [], 'changes': [{'path': 'app.js', 'content': APP_BUG + '// v%d\n' % self.count('corrector')}]}
        return {'answer': 'Corregí la operación: era resta.', 'plan': [], 'changes': [{'path': 'app.js', 'content': APP_OK + '// corregido\n'}]}
    def pulido(self, d):
        if self.kw.get('polish_breaks'): return {'answer': 'x', 'plan': [], 'changes': [{'path': 'app.js', 'content': APP_OK + 'function roto( {\n'}]}
        if self.kw.get('polish_changes'): return {'answer': 'x', 'plan': [], 'changes': [{'path': 'style.css', 'content': CSS + 'button{min-height:44px}'}]}
        return {'answer': 'nada', 'plan': [], 'changes': []}
    def docs(self, d): return {'answer': 'README listo', 'plan': [], 'changes': [{'path': 'README.md', 'content': '# Sumadora\nAbre index.html.'}], 'lesson': {'summary': 'Aprendiste a sumar.', 'steps': [], 'concepts': [], 'check_question': '¿Qué hace sumar()?'}}

def browser(files_dir):
    """Stands in for the studio: runs nothing, but answers like a browser would for this tiny app."""
    def run(pl):
        app = (Path(files_dir) / 'app.js').read_text(encoding='utf-8'); bug = '// BUG' in app and '-' in app
        res = []
        for t in pl['tests']:
            ok = not (bug and t['criterion'] == 'C1'); res.append({'criterion': t['criterion'], 'name': t['name'], 'ok': ok, 'detail': '' if ok else 'esperaba 5 pero salió -1'})
        return [], res
    return run

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.base = Path(self.tmp.name); self.store = Store(self.base / 'db.sqlite')
        self.root = self.base / 'proj'; self.root.mkdir(); self.p = self.store.add_project('p', self.root); self.make()
    def tearDown(self): self.tmp.cleanup()
    def make(self, **kw):
        self.script = Script(**kw); self.engine = Engine(self.store, provider=self.script); self.pl = Pipeline(self.engine); self.run_browser = browser(self.root)
    def start(self, **body):
        base = {'objective': 'Una sumadora', 'provider': 'ollama', 'model': 'm', 'verify': 'browser'}; base.update(body)
        self.id = self.pl.start(self.p['id'], base); return self.settle()
    def settle(self):
        self.pl.wait(self.id); return self.pl.view(self.id)
    def approve(self): self.pl.approve(self.id, {'confirm': True}); return self.settle()
    def browse(self):
        v = self.pl.view(self.id); self.assertEqual(v['waiting_for'], 'browser_verify'); errs, res = self.run_browser(v); self.pl.report_verify(self.id, errs, res); return self.settle()
    def drive_to_accept(self):
        v = self.settle()
        for _ in range(30):
            if v['status'] != 'waiting': break
            w = v['waiting_for']
            if w == 'browser_verify': v = self.browse()
            elif w == 'final_accept': return v
            elif w.startswith('approve_'): v = self.approve()
            else: self.fail('espera inesperada ' + w)
        return v

    def test_full_pipeline_with_corrector(self):
        v = self.start(autonomy='puntos')
        self.assertEqual((v['status'], v['waiting_for']), ('waiting', 'approve_spec'))
        self.assertEqual([c['id'] for c in v['criteria']], ['C1', 'C2', 'C3'])           # ids renumbered by code, not trusted from the model
        v = self.approve(); self.assertEqual(v['waiting_for'], 'approve_plan')
        v = self.approve(); self.assertEqual(v['waiting_for'], 'browser_verify')         # built (auto-applied) and now waits for the browser
        self.assertTrue((self.root / 'app.js').exists())
        self.assertEqual([t['name'] for t in v['tests']], ['suma 2+3', 'vacío'])          # the dangerous selector was dropped
        v = self.browse()                                                                 # C1 fails -> Corrector -> verify again
        self.assertEqual(v['waiting_for'], 'browser_verify'); self.assertEqual(v['fix_round'], 1)
        self.assertIn('corregido', (self.root / 'app.js').read_text(encoding='utf-8'))
        v = self.browse(); self.assertEqual(v['waiting_for'], 'final_accept')
        self.assertEqual([c['status'] for c in v['criteria']], ['pass', 'pass', 'manual'])
        rep = v['report']; self.assertEqual(rep['counts'], {'pass': 2, 'fail': 0, 'manual': 1, 'pending': 0}); self.assertEqual(rep['verified'], 'en el navegador')
        self.assertTrue((self.root / 'README.md').exists()); self.assertEqual(v['lesson']['check_question'], '¿Qué hace sumar()?')
        self.assertEqual(self.script.count('corrector'), 1); self.assertEqual(self.script.count('revisor'), 1)
        self.pl.approve(self.id, {'confirm': True}); v = self.pl.view(self.id); self.assertEqual(v['status'], 'done')
        self.assertTrue(any(m['source'] == 'proceso' for m in self.store.memory(self.p['id'])))
        self.assertEqual(v['usage']['calls'], len(self.script.calls))

    def test_every_model_call_is_a_run_with_events(self):
        self.make(); self.start(autonomy='auto'); self.drive_to_accept()
        runs = self.store.rows("SELECT request FROM runs WHERE project_id=?", (self.p['id'],)); roles = [json.loads(r['request'])['pipeline']['role'] for r in runs]
        self.assertIn('producto', roles); self.assertIn('constructor', roles)
        r = self.store.run(self.pl.view(self.id)['runs'][0]['run']); self.assertEqual(r['status'], 'completed'); self.assertTrue(any('proceso / producto' in e['message'] for e in r['events']))

    def test_plan_gate_asks_again_when_criteria_are_not_covered(self):
        self.make(bad_plan_once=True); v = self.start(autonomy='auto')
        self.assertEqual(self.script.count('arquitecto'), 2)
        self.assertIn('no cubren', json.dumps(self.script.calls[2][1]['correccion_pedida']))  # second plan call received the exact reason
        self.assertNotEqual(v['status'], 'failed')

    def test_invalid_twice_fails_clearly(self):
        self.make(); self.script.producto = lambda d: {'title': 'x', 'criteria': []}
        v = self.start(autonomy='auto'); self.assertEqual(v['status'], 'failed'); self.assertIn('criterios', v['error'])

    def test_review_findings_trigger_corrector_and_rereview(self):
        self.make(bug=False, review_finds=True); self.start(autonomy='auto'); v = self.drive_to_accept()
        self.assertEqual(v['waiting_for'], 'final_accept'); self.assertEqual(v['fix_round'], 1); self.assertEqual(v['review_round'], 2)
        self.assertEqual(self.script.count('revisor'), 2)

    def test_stuck_then_accept_as_is(self):
        self.make(never_fix=True); self.start(autonomy='auto', max_fix_rounds=1); v = self.settle()
        v = self.browse()                         # Corrector changes nothing -> VACORE regenerates the tests once, in case they were wrong
        self.assertEqual(v['waiting_for'], 'browser_verify'); self.assertEqual(self.script.count('probador'), 2)
        v = self.browse()
        self.assertEqual(v['waiting_for'], 'stuck'); self.assertTrue(v['stuck']['failures'])
        self.pl.resume(self.id, {'action': 'accept_as_is'}); v = self.settle()
        self.assertEqual(v['waiting_for'], 'final_accept'); self.assertTrue(v['report']['accepted_with_failures']); self.assertEqual(v['report']['counts']['fail'], 1)

    def test_stuck_can_regenerate_the_tests(self):
        self.make(never_fix=True); self.start(autonomy='auto', max_fix_rounds=1); self.settle(); self.browse(); v = self.browse()
        self.assertEqual(v['waiting_for'], 'stuck'); n = self.script.count('probador')
        self.pl.resume(self.id, {'action': 'regen_tests'}); v = self.settle()
        self.assertEqual(v['waiting_for'], 'browser_verify'); self.assertEqual(self.script.count('probador'), n + 1)

    def test_tests_with_selectors_missing_from_the_code_are_dropped(self):
        self.make(ghost=True); v = self.start(autonomy='puntos'); v = self.approve(); v = self.approve()
        self.assertEqual([t['name'] for t in v['tests']], ['real'])
        self.assertTrue(any('descartada' in e['msg'] for e in v['log']), v['log'])

    def test_same_failures_after_a_fix_make_VACORE_suspect_the_tests(self):
        self.make(cosmetic_fix=True); self.start(autonomy='auto'); v = self.settle()
        v = self.browse(); v = self.browse()           # round 1 only touched a comment: identical failure comes back
        self.assertEqual(self.script.count('corrector'), 1)           # no second Corrector call was spent
        self.assertEqual(v['waiting_for'], 'browser_verify'); self.assertEqual(self.script.count('probador'), 2)
        self.assertTrue(any('sospecho de las pruebas' in e['msg'] for e in v['log']), v['log'])
        sent = [d for r, d in self.script.calls if r == 'probador'][1]
        self.assertTrue(sent['pruebas_sospechosas'])

    def test_token_budget_stops_and_can_be_extended(self):
        self.make(); self.start(autonomy='auto', max_tokens=50_000); v = self.settle(); self.assertEqual(v['waiting_for'], 'browser_verify')
        pl = self.pl._load(self.id); pl['usage']['input_tokens'] = 60_000; self.pl._save(pl)      # the process has already used more than its cap
        v = self.browse()                                                                      # C1 fails -> the Corrector needs a call -> budget stop
        self.assertEqual((v['status'], v['waiting_for']), ('waiting', 'budget')); self.assertIn('tokens', v['wait_msg'])
        self.pl.resume(self.id, {'action': 'more_calls'}); v = self.settle(); self.assertEqual(v['request']['max_tokens'], 250_000)   # settle: the worker restarts; never leave it running into tearDown

    def test_budget_stops_and_can_be_extended(self):
        self.make(); self.start(autonomy='auto', max_calls=6); v = self.settle()
        for _ in range(10):
            if v['waiting_for'] == 'browser_verify': v = self.browse()
            else: break
        self.assertEqual(v['waiting_for'], 'budget'); calls = v['usage']['calls']; self.assertEqual(calls, 6)
        self.pl.resume(self.id, {'action': 'more_calls'}); v = self.drive_to_accept(); self.assertEqual(v['waiting_for'], 'final_accept')

    def test_polish_that_breaks_things_is_reverted(self):
        self.make(bug=False, polish_breaks=True); self.start(autonomy='auto'); v = self.settle()
        v = self.browse()          # first verification passes -> review -> polish (breaks app.js) -> verify again
        self.assertEqual(v['waiting_for'], 'browser_verify')
        # the "browser" now sees the broken file as a console error
        self.pl.report_verify(self.id, ['SyntaxError: Unexpected token'], []); v = self.settle()
        self.assertEqual(v['waiting_for'], 'final_accept'); self.assertTrue(v['polish']['reverted']); self.assertNotIn('roto', (self.root / 'app.js').read_text(encoding='utf-8'))
        self.assertEqual(v['report']['polish'], 'revertido')

    def test_pasos_waits_before_applying(self):
        self.make(); v = self.start(autonomy='pasos'); v = self.approve(); v = self.approve()   # spec, plan
        self.assertEqual(v['waiting_for'], 'approve_step'); self.assertFalse((self.root / 'index.html').exists())
        changes = self.store.run(v['pending_run'])['changes']; self.assertEqual({c['state'] for c in changes}, {'pending'})
        v = self.approve(); self.assertTrue((self.root / 'index.html').exists()); self.assertEqual(v['waiting_for'], 'approve_step')   # step 2 now

    def test_static_mode_needs_no_browser(self):
        self.make(bug=False); self.start(autonomy='auto', verify='static'); v = self.settle()
        self.assertEqual(v['waiting_for'], 'final_accept'); self.assertEqual(v['report']['verified'], 'solo estática')
        self.assertEqual([c['status'] for c in v['criteria']], ['manual', 'manual', 'manual'])   # honest: not claimed as passed

    def test_static_failure_goes_to_corrector(self):
        self.make(bug=False); self.script.constructor = lambda d: {'answer': 'x', 'plan': [], 'changes': [{'path': 'index.html', 'content': INDEX}, {'path': 'style.css', 'content': CSS}]} if d['paso_actual']['id'] == 'S1' else {'answer': 'x', 'plan': [], 'changes': [{'path': 'app.js', 'content': "document.getElementById('nope').click();\n"}]}
        self.start(autonomy='auto', verify='static'); self.settle()
        self.assertGreaterEqual(self.script.count('corrector'), 1); fails = [c for c in self.script.calls if c[0] == 'corrector'][0][1]['fallos']
        self.assertTrue(any('nope' in f['detail'] for f in fails))

    def test_cancel_and_recover_and_single_active(self):
        self.make(); self.start(autonomy='puntos')
        with self.assertRaises(VacoreError): self.pl.start(self.p['id'], {'objective': 'otra', 'provider': 'ollama', 'model': 'm'})
        self.pl.cancel(self.id); self.assertEqual(self.pl.view(self.id)['status'], 'cancelled')
        self.make(); self.start(autonomy='puntos'); pl = self.store.pipeline(self.id); pl['status'] = 'running'; self.store.save_pipeline(self.id, pl)
        self.pl.recover(); v = self.pl.view(self.id); self.assertEqual(v['waiting_for'], 'resume')
        self.pl.resume(self.id, {'action': 'continue'}); self.assertEqual(self.settle()['waiting_for'], 'approve_plan')   # picks up at the saved stage

    def test_revise_spec_sends_feedback(self):
        self.make(); self.start(autonomy='puntos'); self.pl.revise(self.id, {'feedback': 'añade modo oscuro'}); v = self.settle()
        self.assertEqual(self.script.count('producto'), 2); self.assertEqual(self.script.calls[-1][1]['feedback'], 'añade modo oscuro'); self.assertEqual(v['waiting_for'], 'approve_spec')

    def test_request_validation(self):
        self.make()
        for bad in ({'objective': ''}, {'objective': 'x', 'autonomy': 'loco'}, {'objective': 'x', 'verify': 'no'}, {'objective': 'x', 'provider': 'nube'}, {'objective': 'x', 'provider': 'ollama', 'model': ''}, {'objective': 'x', 'provider': 'groq', 'model': 'm', 'consent': False}):
            with self.assertRaises(VacoreError): self.pl.start(self.p['id'], {'provider': 'ollama', 'model': 'm', **bad})

    def test_a_large_app_js_is_never_hidden_from_checks_or_agents(self):
        # Regression: files over the old 40/60 KB budgets were skipped silently, so the static check
        # claimed app.js did not exist and the Corrector could not even see (or replace) it.
        self.make(big=True); v = self.start()
        for _ in range(14):
            if v['status'] != 'waiting' or v['waiting_for'] == 'final_accept': break
            v = self.browse() if v['waiting_for'] == 'browser_verify' else self.approve()
        self.assertFalse([f for f in v['static'] if 'no existe' in f['problem']], v['static'])
        for role in ('probador', 'revisor', 'corrector'):
            sent = [d for r, d in self.script.calls if r == role]
            self.assertTrue(sent, role)
            self.assertIn('app.js', [f['path'] for f in sent[0]['files']], role)

    def test_a_corrector_round_that_breaks_working_criteria_is_reverted(self):
        self.make(break_first=True)
        def run(pl):
            app = (self.root / 'app.js').read_text(encoding='utf-8'); res = []
            for t in pl['tests']:
                ok = not (t['criterion'] == 'C1' and '// BUG' in app) and not (t['criterion'] == 'C2' and '// BREAK' in app)
                res.append({'criterion': t['criterion'], 'name': t['name'], 'ok': ok, 'detail': '' if ok else 'falló'})
            return [], res
        self.run_browser = run; v = self.start(autonomy='puntos'); v = self.approve(); v = self.approve()
        v = self.browse()                                    # C1 fails -> round 1 (risky: breaks C2, fixes nothing)
        v = self.browse()                                    # measured again -> reverted
        self.assertTrue(any('se revirtió' in e['msg'] for e in v['log']), v['log'])
        self.assertNotIn('// BREAK', (self.root / 'app.js').read_text(encoding='utf-8'))
        self.assertEqual([c['status'] for c in v['criteria']][:2], ['fail', 'pass'])        # earlier measurements are kept
        for _ in range(4):
            if v['waiting_for'] != 'browser_verify': break
            v = self.browse()
        self.assertEqual(v['waiting_for'], 'final_accept')
        second = [d for r, d in self.script.calls if r == 'corrector'][1]
        self.assertIn('REVERTIDA', json.dumps(second['historial_de_arreglos'], ensure_ascii=False))

class HelpersTests(unittest.TestCase):
    def test_router_tier_override_and_avoid(self):
        models = {'ollama': {'available': True, 'models': ['qwen:3b']}, 'compat': {'groq': {'available': True, 'models': ['g'], 'strengths': {'g': 3}, 'missing': []}, 'gemini': {'available': True, 'models': ['m'], 'strengths': {'m': 3}, 'missing': []}}}
        kw = dict(models=models, mode='review', objective='x', ctx_bytes=0, allow=['groq', 'gemini'], consent=True, priority='calidad')
        a = router.plan(**kw); b = router.plan(**kw, avoid=['groq'], tier=3)
        self.assertEqual(a['chain'][0]['provider'], 'groq'); self.assertEqual(b['chain'][0]['provider'], 'gemini'); self.assertIn('groq', [c['provider'] for c in b['chain']])  # moved later, not removed
        self.assertEqual(b['tier'], 3); self.assertIn('rol', b['reasons'][0])

    def test_all_roles_have_prompts_with_their_tag(self):
        for r in prompts.ROLES: self.assertIn(f'[ROL:{r}]', prompts.role_prompt(r))
        self.assertIn('RESPONDE', ''.join(prompts.role_prompt('constructor').upper().split('{{')[0]) or 'RESPONDE')
        self.assertNotIn('{{', ''.join(prompts.role_prompt(r) for r in prompts.ROLES))
        sys, used = prompts.compose('probador', ''); self.assertIn('pruebas-de-humo', used)
        sys, used = prompts.compose('constructor', 'un juego de snake con canvas'); self.assertIn('juego-canvas', used); self.assertIn('accesibilidad', used)
        sys, used = prompts.compose('constructor', 'una calculadora'); self.assertNotIn('juego-canvas', used)

    def test_user_skills_dir(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'mia.md').write_text('---\nnombre: mia\ncuando: pizza\nroles: constructor\n---\nUsa siempre queso.', encoding='utf-8')
            os.environ['VACORE_SKILLS_DIR'] = d
            try:
                self.assertIn('mia', prompts.pick_skills('constructor', 'una web de pizza')); self.assertNotIn('mia', prompts.pick_skills('constructor', 'otra cosa'))
                self.assertFalse(prompts.load_skills()['mia']['builtin'])
            finally: del os.environ['VACORE_SKILLS_DIR']

    def test_static_checks(self):
        self.assertEqual(staticcheck.check({'index.html': INDEX, 'style.css': CSS, 'app.js': APP_OK}), [])
        found = staticcheck.check({'index.html': INDEX, 'app.js': "document.getElementById('x');function f(){"})
        text = json.dumps(found, ensure_ascii=False); self.assertIn('style.css', text); self.assertIn('«x»', text); self.assertIn('sin cerrar', text)
        self.assertEqual(staticcheck.balance("var r=/[(]/g; var s='}'; /* } */ // {\nif(a){b()}"), None)

class BenchTests(unittest.TestCase):
    def test_bench_runs_cases_and_reports(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('bench', Path(__file__).resolve().parent.parent / 'scripts' / 'bench.py'); bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'db.sqlite'); engine = Engine(store, provider=Script(bug=False))
            rows = bench.run(engine, {'uno': 'Una sumadora', 'dos': 'Otra sumadora'}, provider='ollama', model='m', dir=tmp)
            self.assertEqual([r['estado'] for r in rows], ['llegó a aceptación'] * 2); self.assertTrue(all(r['llamadas'] >= 6 for r in rows))
            self.assertIn('2 de 2 casos', bench.table(rows)); self.assertEqual(rows[0]['fallos_estaticos_finales'], 0)

class ApiTests(unittest.TestCase):
    def test_http_flow_with_scripted_model(self):
        from vacore.server import Server
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); store = Store(base / 'db.sqlite'); root = base / 'p'; root.mkdir(); proj = store.add_project('p', root)
            srv = Server(0, store); script = Script(bug=False); srv.engine.provider = script
            t = threading.Thread(target=srv.serve_forever, daemon=True); t.start(); b = f'http://127.0.0.1:{srv.server_port}'
            def call(path, body=None):
                req = urllib.request.Request(b + '/api/' + path, data=json.dumps(body).encode() if body is not None else None, headers={'X-Vacore-Token': srv.token, 'Content-Type': 'application/json', 'Origin': b})
                with urllib.request.urlopen(req, timeout=5) as r: return json.loads(r.read())
            try:
                pid = call(f"projects/{proj['id']}/pipelines", {'objective': 'sumadora', 'provider': 'ollama', 'model': 'm', 'autonomy': 'auto', 'verify': 'static'})['id']
                srv.pipeline.wait(pid); v = call('pipelines/' + pid); self.assertEqual(v['waiting_for'], 'final_accept'); self.assertTrue(v['progress'])
                self.assertEqual(call('pipelines/' + pid + '/approve', {'confirm': True})['status'], 'done')
                self.assertEqual(len(call(f"projects/{proj['id']}/pipelines")), 1)
                self.assertTrue(call('catalog')['agents']['skills'])
            finally: srv.shutdown(); srv.server_close(); t.join()

class ProbeTests(unittest.TestCase):
    def test_test_runner_neutralizes_blocking_dialogs(self):
        from vacore.server import PREVIEW_PROBE
        for needle in ('window.alert=', 'window.confirm=', 'window.prompt='): self.assertIn(needle, PREVIEW_PROBE)
        self.assertIn('usa un mensaje dentro de la página', PREVIEW_PROBE)

if __name__ == '__main__': unittest.main()
