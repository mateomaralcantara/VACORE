import json, tempfile, time, unittest
from pathlib import Path
from vacore import codemap
from vacore.core import Store, VacoreError, Workspace
from vacore.engine import Engine

def project(root):
    r = Path(root); (r / 'juego').mkdir(parents=True)
    (r / 'README.md').write_text('# Domino\nJuego de domino con reglas.\n')
    (r / 'engine.py').write_text('"""Motor de reglas del domino."""\nimport random\nfrom juego import fichas\n\nclass Mesa:\n    def jugar(self): pass\n    def repartir(self): pass\n\ndef puntuar(mano):\n    return sum(mano)\n')
    (r / 'juego' / 'fichas.py').write_text('def generar_fichas():\n    return [(a, b) for a in range(7) for b in range(a, 7)]\n')
    (r / 'ia.py').write_text('def elegir_jugada(mesa):\n    # estrategia de la maquina\n    return mesa\n' + '\n'.join(f'# relleno {i}' for i in range(400)))
    (r / 'datos.txt').write_text('mi clave: AIzaSyA1234567890abcdefghijklmnopqrstuvwxyz\n')
    return r

class CodemapTests(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.root = project(self.tmp.name + '/p'); self.w = Workspace(self.root)
    def tearDown(self): self.tmp.cleanup()

    def test_map_lists_every_file_with_its_outline_and_skips_secrets(self):
        cm = codemap.build(self.w); text = codemap.map_text(cm)
        for name in ('README.md', 'engine.py', 'juego/fichas.py', 'ia.py'): self.assertIn(name, text)
        self.assertIn('class Mesa(jugar, repartir)', text); self.assertIn('def puntuar()', text); self.assertIn('usa: juego, random', text)
        self.assertEqual(cm['omitted'], ['datos.txt']); self.assertNotIn('AIza', text); self.assertIn('datos.txt', text)    # se avisa, pero sin contenido

    def test_map_shrinks_to_fit_the_budget(self):
        cm = codemap.build(self.w); small = codemap.map_text(cm, budget=300)
        self.assertLessEqual(len(small), 600); self.assertIn('engine.py', small)

    def test_retrieval_finds_the_relevant_file_and_never_a_secret(self):
        cm = codemap.build(self.w)
        got = [x['path'] for x in codemap.retrieve(cm, '¿cómo decide la máquina qué jugada elegir?', budget=2000)]
        self.assertEqual(got[0], 'ia.py'); self.assertNotIn('datos.txt', got)
        got = [x['path'] for x in codemap.retrieve(cm, 'explícame todo', budget=60000)]; self.assertNotIn('datos.txt', got)

    def test_retrieval_sends_only_the_relevant_part_of_a_big_file(self):
        cm = codemap.build(self.w); r = codemap.retrieve(cm, 'estrategia máquina jugada', budget=60000, per_file=300)
        ia = next(x for x in r if x['path'] == 'ia.py'); self.assertTrue(ia['partial']); self.assertIn('estrategia de la maquina', ia['content']); self.assertLess(len(ia['content']), 600)

    def test_looks_secret(self):
        for t in ('AIzaSyA1234567890abcdefghijklmnopqrstuvwxyz', 'sk-abcdefghijklmnopqrstuvwxyz123456', 'api_key = "abcdef1234567890abcd"', '-----BEGIN RSA PRIVATE KEY-----'): self.assertTrue(codemap.looks_secret(t), t)
        for t in ('x = 1', 'def token_ok(): pass', 'password = input()'): self.assertFalse(codemap.looks_secret(t), t)

class WholeProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = project(self.tmp.name + '/p'); self.s = Store(self.tmp.name + '/s.sqlite3'); self.p = self.s.add_project('domino', str(self.root)); self.seen = []
        def fake(provider, model, messages, consent, raw=False):
            self.seen.append(json.loads(messages[1]['content']))
            return {'answer': 'Respuesta', 'plan': [], 'changes': []}, {}
        self.e = Engine(self.s, fake)
    def tearDown(self): self.tmp.cleanup()
    def wait(self, rid):
        for _ in range(100):
            r = self.s.one('SELECT * FROM runs WHERE id=?', (rid,))
            if r['status'] not in ('queued', 'running'): return r
            time.sleep(0.05)
        self.fail('no terminó')

    def test_whole_project_query_sends_map_and_relevant_files(self):
        rid = self.e.start(self.p['id'], {'mode': 'tutor', 'objective': '¿cómo elige la máquina su jugada?', 'model': 't', 'files': [], 'whole': True}); self.assertEqual(self.wait(rid)['status'], 'completed')
        d = self.seen[0]; self.assertLessEqual(len(d['project_map']), 3600); self.assertLessEqual(sum(len(f['content']) for f in d['files']), 7500)      # modelo local: poco contexto
        self.assertIn('engine.py', d['project_map']); self.assertIn('juego/fichas.py', d['project_map'])
        self.assertIn('ia.py', [f['path'] for f in d['files']]); self.assertNotIn('datos.txt', [f['path'] for f in d['files']]); self.assertNotIn('AIza', json.dumps(d))
        ev = ' '.join(x['message'] for x in self.s.rows('SELECT message FROM events WHERE run_id=?', (rid,))); self.assertIn('consulta sobre todo el proyecto', ev)

    def test_without_the_flag_nothing_changes(self):
        rid = self.e.start(self.p['id'], {'mode': 'tutor', 'objective': 'Explica', 'model': 't', 'files': ['engine.py']}); self.wait(rid)
        self.assertNotIn('project_map', self.seen[0])

    def test_a_file_with_keys_is_refused_for_the_cloud_but_allowed_locally(self):
        with self.assertRaises(VacoreError) as cm: self.e.start(self.p['id'], {'mode': 'tutor', 'objective': 'x', 'provider': 'auto', 'auto_providers': ['groq'], 'files': ['datos.txt'], 'consent': True})
        self.assertIn('claves', str(cm.exception))

    def test_editing_modes_only_get_files_they_may_rewrite(self):
        e = Engine(self.s, lambda *a: ({'answer': 'ok', 'plan': [], 'changes': [{'path': 'ia.py', 'content': 'def elegir_jugada(m):\n    return 1\n'}]}, {}))
        rid = e.start(self.p['id'], {'mode': 'coder', 'objective': 'mejora la estrategia de la máquina en ia.py', 'model': 't', 'files': [], 'whole': True})
        r = self.wait(rid); self.assertEqual(r['status'], 'completed'); self.assertEqual(json.loads(r['result'])['changes_count'], 1)

if __name__ == '__main__': unittest.main()
