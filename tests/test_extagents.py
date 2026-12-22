import os, stat, sys, tempfile, textwrap, time, unittest
from pathlib import Path
from vacore import extagents
from vacore.core import Store, VacoreError, Workspace
from vacore.engine import Engine

FAKE = '''#!{py}
import sys, os
sys.stdout.write("hecho: " + " ".join(sys.argv[1:]) + "\\n")
task = open("VACORE_TAREA.md", encoding="utf-8").read()
if "FALLAR" in task: sys.stderr.write("boom\\n"); sys.exit(3)
if "COLGAR" in task:
    import time; time.sleep(60)
open("app.js", "a", encoding="utf-8").write("// editado por el agente\\n")
open("nuevo.md", "w", encoding="utf-8").write("hola\\n")
open(".env", "w").write("SECRETO=1\\n")
open("foto.png", "wb").write(b"\\x89PNG\\x00")
os.remove("viejo.txt")
open("env.txt", "w").write(str(sorted(k for k in os.environ if k.startswith("VACORE_") or k.endswith("_API_KEY"))))
'''

@unittest.skipIf(os.name == 'nt', 'el agente falso es un script de shell')
class ExtAgentsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = Path(self.tmp.name)
        self.proj = root / 'proj'; self.proj.mkdir()
        (self.proj / 'app.js').write_text('console.log(1);\n'); (self.proj / 'viejo.txt').write_text('x'); (self.proj / '.env').write_text('CLAVE=1\n')
        self.fake = root / 'fakeclaude'; self.fake.write_text(FAKE.format(py=sys.executable)); self.fake.chmod(self.fake.stat().st_mode | stat.S_IEXEC)
        self.store = Store(str(root / 's.sqlite3')); self.e = Engine(self.store); self.xa = extagents.ExternalAgents(self.e); self.p = self.store.add_project('proj', str(self.proj))
        self.old = extagents.AGENTS['claude']['bin']; extagents.AGENTS['claude']['bin'] = str(self.fake)
        os.environ['VACORE_PROBE'] = '1'; os.environ['GROQ_API_KEY'] = 'secreto'
    def tearDown(self):
        extagents.AGENTS['claude']['bin'] = self.old; os.environ.pop('VACORE_PROBE', None); os.environ.pop('GROQ_API_KEY', None); self.tmp.cleanup()
    def go(self, goal='Añade un comentario', **kw):
        run = self.xa.start(self.p['id'], {'agent': 'claude', 'objective': goal, 'consent': True, **kw})
        for _ in range(100):
            r = self.store.one('SELECT * FROM runs WHERE id=?', (run,))
            if r['status'] not in ('queued', 'running'): return run, r
            time.sleep(0.1)
        self.fail('el agente no terminó')

    def test_changes_are_staged_for_review_and_nothing_touches_the_project(self):
        run, r = self.go()
        self.assertEqual(r['status'], 'completed')
        self.assertEqual((self.proj / 'app.js').read_text(), 'console.log(1);\n')       # la carpeta real no se tocó
        self.assertTrue((self.proj / 'viejo.txt').exists())
        ch = {c['path']: c for c in self.store.rows('SELECT * FROM changes WHERE run_id=?', (run,))}
        self.assertEqual(set(ch), {'app.js', 'nuevo.md', 'env.txt'}); self.assertIn('editado por el agente', ch['app.js']['after'])
        self.assertTrue(all(c['state'] == 'pending' for c in ch.values()))
        notes = ' '.join(__import__('json').loads(r['result'])['plan'])
        self.assertIn('viejo.txt', notes); self.assertIn('foto.png', notes)

    def test_secrets_stay_out(self):
        run, _ = self.go()
        env = next(c for c in self.store.rows('SELECT * FROM changes WHERE run_id=?', (run,)) if c['path'] == 'env.txt')['after']
        self.assertNotIn('GROQ_API_KEY', env)
        self.assertFalse(any(c['path'] == '.env' for c in self.store.rows('SELECT * FROM changes WHERE run_id=?', (run,))))

    def test_accepting_a_change_applies_it(self):
        run, _ = self.go(); ch = next(c for c in self.store.rows('SELECT * FROM changes WHERE run_id=?', (run,)) if c['path'] == 'app.js')
        self.store.apply(ch['id']); self.assertIn('editado por el agente', (self.proj / 'app.js').read_text())

    def test_failure_and_timeout_import_nothing(self):
        run, r = self.go('FALLAR'); self.assertEqual(r['status'], 'failed'); self.assertIn('código 3', r['error']); self.assertEqual(self.store.rows('SELECT * FROM changes WHERE run_id=?', (run,)), [])

    def test_timeout_stops_the_agent(self):
        extagents.MIN_TIMEOUT = 1
        try: run, r = self.go('COLGAR', timeout=1)
        finally: extagents.MIN_TIMEOUT = 60
        self.assertEqual(r['status'], 'failed'); self.assertIn('superó 1 s', r['error']); self.assertEqual(self.store.rows('SELECT * FROM changes WHERE run_id=?', (run,)), [])

    def test_cancel_stops_the_agent(self):
        run = self.xa.start(self.p['id'], {'agent': 'claude', 'objective': 'COLGAR', 'consent': True}); time.sleep(1.0); self.store.cancel(run)
        for _ in range(100):
            r = self.store.one('SELECT * FROM runs WHERE id=?', (run,))
            if r['status'] not in ('queued', 'running'): break
            time.sleep(0.1)
        self.assertEqual(r['status'], 'cancelled')

    def test_validation(self):
        with self.assertRaises(VacoreError): self.xa.start(self.p['id'], {'agent': 'claude', 'objective': 'x'})                 # sin consentimiento
        with self.assertRaises(VacoreError): self.xa.start(self.p['id'], {'agent': 'nadie', 'objective': 'x', 'consent': True})
        with self.assertRaises(VacoreError): self.xa.start(self.p['id'], {'agent': 'claude', 'objective': '', 'consent': True})
        extagents.AGENTS['claude']['bin'] = 'no-existe-este-programa'
        with self.assertRaises(VacoreError): self.xa.start(self.p['id'], {'agent': 'claude', 'objective': 'x', 'consent': True})

    def test_args_override_and_no_user_text_in_argv(self):
        a = extagents.args_for('claude'); self.assertNotIn('Añade', ' '.join(a)); self.assertIn(extagents.TASK_FILE, ' '.join(a))
        os.environ['VACORE_AGENT_CODEX_ARGS'] = '["exec","{prompt}"]'
        try: self.assertEqual(extagents.args_for('codex')[0], 'exec')
        finally: os.environ.pop('VACORE_AGENT_CODEX_ARGS')
        os.environ['VACORE_AGENT_CODEX_ARGS'] = '["exec","sin-prompt"]'
        try:
            with self.assertRaises(VacoreError): extagents.args_for('codex')
        finally: os.environ.pop('VACORE_AGENT_CODEX_ARGS')

    def test_detect_lists_all_agents(self):
        d = extagents.detect(lambda b: '/x/claude' if b == extagents.AGENTS['claude']['bin'] else None); self.assertEqual({x['id'] for x in d}, set(extagents.AGENTS)); self.assertTrue(next(x for x in d if x['id'] == 'claude')['installed'])

    def test_clean_env_removes_vacore_keys(self):
        e = extagents.clean_env({'VACORE_X': '1', 'GROQ_API_KEY': 'k', 'HOME': '/h', 'ANTHROPIC_API_KEY': 'mia'}); self.assertEqual(sorted(e), ['ANTHROPIC_API_KEY', 'HOME'])

if __name__ == '__main__': unittest.main()
