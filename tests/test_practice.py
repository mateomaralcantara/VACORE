import json, tempfile, unittest, urllib.request
from pathlib import Path
from vacore.core import Store, VacoreError
from vacore.engine import Engine
from vacore.practice import Practice, _due

APP = "function sumar(){var a=Number(document.getElementById('a').value);\n  return a + 1;\n}\ndocument.getElementById('sumar').addEventListener('click',sumar);\n"
USAGE = {'input_tokens': 10, 'output_tokens': 5, 'cost_usd': None}

def good(i=0, **kw):
    e = {'concept': 'eventos', 'file': 'app.js', 'question': f'¿Qué pasa al hacer clic {i}?', 'snippet': "document.getElementById('sumar').addEventListener('click',sumar);",
         'options': ['Se llama a sumar', 'No pasa nada', 'Se borra la página'], 'answer': 0, 'explanation': 'addEventListener ejecuta sumar en cada clic.'}
    return {**e, **kw}

class Fake:
    def __init__(self, exercises): self.exercises = exercises; self.calls = []
    def __call__(self, provider, model, messages, consent=False, raw=False):
        self.calls.append(json.loads(messages[1]['content'])); return {'exercises': self.exercises}, dict(USAGE)

class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); base = Path(self.tmp.name); self.store = Store(base / 'db.sqlite')
        root = base / 'proj'; root.mkdir(); (root / 'app.js').write_text(APP, encoding='utf-8'); (root / 'index.html').write_text('<!doctype html><title>x</title>', encoding='utf-8')
        self.p = self.store.add_project('p', root)
    def tearDown(self): self.tmp.cleanup()
    def make(self, exercises):
        self.fake = Fake(exercises); self.pr = Practice(Engine(self.store, provider=self.fake)); return self.pr
    def gen(self, **kw): return self.pr.generate(self.p['id'], {'provider': 'ollama', 'model': 'm', **kw})

    def test_generates_validates_and_hides_answers(self):
        self.make([good(i) for i in range(5)]); sid = self.gen(); v = self.pr.view(sid)
        self.assertEqual((v['total'], v['answered']), (5, 0))
        for e in v['exercises']: self.assertNotIn('answer', e); self.assertNotIn('explanation', e)
        self.assertIn('app.js', json.dumps(self.fake.calls[0]))                      # the model saw the real code
        run = self.store.run(self.store.practice(sid)['run']); self.assertEqual(run['status'], 'completed')

    def test_options_are_shuffled_by_code_but_the_answer_follows(self):
        self.make([good(i) for i in range(5)]); sid = self.gen(); d = self.store.practice(sid)
        for e in d['exercises']: self.assertEqual(e['options'][e['answer']], 'Se llama a sumar')
        self.assertTrue(any(e['answer'] != 0 for e in d['exercises']))               # not always the first option

    def test_invalid_questions_are_dropped_and_too_few_fails(self):
        bad = [good(snippet='function inventada(){return 42}'), good(options=['a', 'a', 'b']), good(answer=7), good(answer=True), good(options=['solo uno']), good(question='')]
        self.make(bad + [good(1), good(2), good(3)]); v = self.pr.view(self.gen()); self.assertEqual(v['total'], 3)
        self.make(bad + [good(1)])
        with self.assertRaisesRegex(VacoreError, 'pregunta'): self.gen()
        failed = self.store.rows("SELECT status FROM runs WHERE status='failed'"); self.assertEqual(len(failed), 1)

    def test_snippet_matching_ignores_whitespace_only(self):
        self.make([good(i, snippet="document.getElementById('sumar')\n   .addEventListener('click',sumar);") for i in range(3)]); self.assertEqual(self.pr.view(self.gen())['total'], 3)

    def test_answering_is_graded_by_code_and_recorded_once(self):
        self.make([good(i, concept='eventos' if i < 2 else 'funciones') for i in range(3)]); sid = self.gen(); d = self.store.practice(sid)
        e1 = d['exercises'][0]; wrong = (e1['answer'] + 1) % len(e1['options'])
        r = self.pr.answer(sid, {'exercise': 'E1', 'choice': wrong}); self.assertFalse(r['correct']); self.assertEqual(r['answer'], e1['answer']); self.assertTrue(r['explanation'])
        with self.assertRaisesRegex(VacoreError, 'Ya respondiste'): self.pr.answer(sid, {'exercise': 'E1', 'choice': e1['answer']})
        r = self.pr.answer(sid, {'exercise': 'E2', 'choice': d['exercises'][1]['answer']}); self.assertTrue(r['correct'])
        for bad in ({'exercise': 'E9', 'choice': 0}, {'exercise': 'E3', 'choice': 9}, {'exercise': 'E3', 'choice': True}, {'exercise': 'E3', 'choice': '1'}):
            with self.assertRaises(VacoreError): self.pr.answer(sid, bad)
        v = self.pr.view(sid); self.assertEqual((v['answered'], v['score']), (2, 1)); self.assertIn('answer', v['exercises'][0])       # answers appear only once answered
        self.assertNotIn('answer', v['exercises'][2])

    def test_progress_by_concept_and_spaced_review(self):
        self.make([good(i) for i in range(3)]); sid = self.gen(); d = self.store.practice(sid)
        self.pr.answer(sid, {'exercise': 'E1', 'choice': (d['exercises'][0]['answer'] + 1) % 3})                    # wrong -> due now
        o = self.pr.overview(self.p['id']); c = o['concepts'][0]
        self.assertEqual((c['concept'], c['attempts'], c['correct'], c['streak'], c['is_due']), ('eventos', 1, 0, 0, True)); self.assertEqual(o['due'], ['eventos'])
        self.pr.answer(sid, {'exercise': 'E2', 'choice': d['exercises'][1]['answer']}); self.pr.answer(sid, {'exercise': 'E3', 'choice': d['exercises'][2]['answer']})
        c = self.pr.overview(self.p['id'])['concepts'][0]; self.assertEqual((c['attempts'], c['correct'], c['streak']), (3, 2, 2)); self.assertFalse(c['is_due'])   # 3 days away after 2 in a row
        self.assertEqual(c['mastery'], 0.67)
        self.assertGreater(_due(2), _due(1)); self.assertGreater(_due(1), _due(0))
        self.pr.generate(self.p['id'], {'provider': 'ollama', 'model': 'm'})                                         # next set knows what is mastered / due
        self.assertEqual(self.fake.calls[-1]['conceptos_dominados'], ['eventos'])

    def test_empty_project_and_bad_provider(self):
        self.make([good(i) for i in range(3)]); (Path(self.tmp.name) / 'empty').mkdir(); empty = self.store.add_project('e', Path(self.tmp.name) / 'empty')
        with self.assertRaisesRegex(VacoreError, 'archivos'): self.pr.generate(empty['id'], {'provider': 'ollama', 'model': 'm'})
        with self.assertRaises(VacoreError): self.pr.generate(self.p['id'], {'provider': 'nope', 'model': 'm'})
        with self.assertRaises(VacoreError): self.pr.generate(self.p['id'], {'provider': 'ollama', 'model': ''})

    def test_http_flow(self):
        from vacore.server import Server
        self.make([good(i) for i in range(3)])
        srv = Server(0, self.store); srv.engine.provider = self.fake
        import threading; threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_port; base = f'http://127.0.0.1:{port}'
            def call(path, body=None):
                req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers={'X-Vacore-Token': srv.token, 'Content-Type': 'application/json', 'Origin': base})
                try:
                    with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
            st, r = call(f"/api/projects/{self.p['id']}/practice", {'provider': 'ollama', 'model': 'm'}); self.assertEqual(st, 201)
            st, v = call(f"/api/practice/{r['id']}"); self.assertEqual(st, 200); self.assertNotIn('answer', v['exercises'][0])
            st, a = call(f"/api/practice/{r['id']}/answer", {'exercise': 'E1', 'choice': 0}); self.assertEqual(st, 200); self.assertIn('correct', a)
            st, o = call(f"/api/projects/{self.p['id']}/practice"); self.assertEqual(st, 200); self.assertEqual(o['sets'][0]['answered'], 1)
            st, e = call(f"/api/practice/{r['id']}/answer", {'exercise': 'E1', 'choice': 0}); self.assertEqual(st, 400)
        finally: srv.shutdown(); srv.server_close()

if __name__ == '__main__': unittest.main()
