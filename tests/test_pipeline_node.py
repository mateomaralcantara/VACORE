import shutil, tempfile, unittest
from pathlib import Path
from vacore import noderun
from vacore.core import Store, VacoreError, Workspace
from vacore.engine import Engine
from vacore.pipeline import Pipeline
from tests.test_pipeline import Script

CALC_BUG = 'function sumar(a, b) {\n  return a - b;\n}\n\nfunction dividir(a, b) {\n  if (b === 0) throw new Error("no se puede dividir entre cero");\n  return a / b;\n}\n\nmodule.exports = { sumar, dividir };\n'
CALC_OK = CALC_BUG.replace('a - b', 'a + b')
MAIN = 'const { sumar } = require("./calc");\n\nif (require.main === module) {\n  console.log(sumar(2, 3));\n}\n'
TESTS = ("const test = require('node:test');\nconst assert = require('node:assert/strict');\nconst { sumar, dividir } = require('../calc');\n\n"
         "test('C1 suma 2 y 3', () => { assert.equal(sumar(2, 3), 5); });\n"
         "test('C2 dividir entre cero falla', () => { assert.throws(() => dividir(1, 0)); });\n")
NODE = shutil.which('node') is not None

class NodeScript(Script):
    def solucion(self, d):
        k = self.kw.get('decide', 'node')
        return {'kind': k, 'title': 'Calculadora', 'reason': 'Es lógica de cálculo sin pantalla.', 'alternatives': [{'kind': 'web', 'why_not': 'No necesita interfaz.'}], 'structure': ['main.js — arranque', 'calc.js — lógica'], 'limits': []}
    def producto(self, d): return {'title': 'Calculadora', 'summary': 'Suma y divide.', 'features': ['sumar'], 'criteria': [{'text': 'Suma 2 y 3 y da 5', 'check': 'auto'}, {'text': 'Dividir entre cero da un error', 'check': 'auto'}, {'text': 'El código es legible', 'check': 'manual'}]}
    def arquitecto(self, d): return {'files': [{'path': 'calc.js', 'purpose': 'lógica'}, {'path': 'main.js', 'purpose': 'arranque'}], 'steps': [{'title': 'Lógica', 'files': ['calc.js'], 'covers': ['C1', 'C2']}, {'title': 'Arranque', 'files': ['main.js'], 'covers': ['C3']}]}
    def constructor(self, d):
        if d['paso_actual']['id'] == 'S2': return {'answer': 'ok', 'plan': [], 'changes': [{'path': 'main.js', 'content': MAIN}]}
        return {'answer': 'ok', 'plan': [], 'changes': [{'path': 'calc.js', 'content': CALC_BUG}]}
    def probadornode(self, d): return {'files': [{'path': 'tests/calc.test.js', 'content': TESTS}]}
    def corrector(self, d): return {'answer': 'Corregí la suma.', 'plan': [], 'changes': [{'path': 'calc.js', 'content': CALC_OK}]}
    def docs(self, d): return {'answer': 'README listo', 'plan': [], 'changes': [{'path': 'README.md', 'content': '# Calculadora\nEjecuta node main.js.'}], 'lesson': {'summary': 'Aprendiste a sumar.', 'steps': [], 'concepts': [], 'check_question': '¿?'}}

@unittest.skipUnless(NODE, 'hace falta Node.js')
class NodePipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.base = Path(self.tmp.name); self.store = Store(self.base / 'db.sqlite')
        self.root = self.base / 'proj'; self.root.mkdir(); self.p = self.store.add_project('p', self.root)
    def tearDown(self): self.tmp.cleanup()
    def go(self, kind, **kw):
        self.script = NodeScript(**kw); self.pl = Pipeline(Engine(self.store, provider=self.script))
        self.id = self.pl.start(self.p['id'], {'objective': 'Una calculadora', 'provider': 'ollama', 'model': 'm', 'kind': kind, 'run_code': True, 'autonomy': 'puntos'}); self.pl.wait(self.id)
        v = self.pl.view(self.id); seen = []
        for _ in range(20):
            if v['status'] != 'waiting' or v['waiting_for'] == 'final_accept': break
            seen.append(v['waiting_for']); self.pl.approve(self.id, {'confirm': True}); self.pl.wait(self.id); v = self.pl.view(self.id)
        self.seen = seen; return v

    def test_node_program_is_tested_for_real_and_fixed(self):
        v = self.go('node'); self.assertEqual(v['waiting_for'], 'final_accept'); st = {c['id']: c for c in v['criteria']}
        self.assertEqual((st['C1']['status'], st['C2']['status'], st['C3']['status']), ('pass', 'pass', 'manual')); self.assertIn('Node.js', st['C1']['evidence'])
        self.assertEqual(self.script.count('corrector'), 1); self.assertEqual(v['report']['verified'], 'ejecutando el programa con Node.js')
        self.assertIn('a + b', (self.root / 'calc.js').read_text()); self.assertFalse((self.root / 'tests').exists()); self.assertEqual(self.script.count('solucion'), 0)

    def test_the_solution_architect_chooses_and_explains(self):
        v = self.go('auto'); self.assertEqual(v['waiting_for'], 'final_accept'); self.assertEqual(self.script.count('solucion'), 1)
        self.assertEqual(v['request']['kind'], 'node'); self.assertEqual(v['spec']['decision']['kind'], 'node'); self.assertIn('lógica', v['spec']['decision']['reason'])
        self.assertTrue((self.root / 'main.js').exists()); self.assertFalse((self.root / 'index.html').exists())

    def test_auto_can_choose_python_or_web_and_still_needs_authorization(self):
        pl = Pipeline(Engine(self.store, provider=NodeScript()))
        with self.assertRaises(VacoreError): pl.start(self.p['id'], {'objective': 'x', 'provider': 'ollama', 'model': 'm', 'kind': 'auto'})
        with self.assertRaises(VacoreError): pl.start(self.p['id'], {'objective': 'x', 'provider': 'ollama', 'model': 'm', 'kind': 'node'})

class AutoWebTests(unittest.TestCase):
    def test_auto_can_decide_web(self):
        with tempfile.TemporaryDirectory() as t:
            store = Store(Path(t) / 'db.sqlite'); root = Path(t) / 'p'; root.mkdir(); p = store.add_project('p', root)
            pl = Pipeline(Engine(store, provider=NodeScript(decide='web'))); i = pl.start(p['id'], {'objective': 'Una web', 'provider': 'ollama', 'model': 'm', 'kind': 'auto', 'run_code': True}); pl.wait(i); v = pl.view(i)
            self.assertEqual(v['waiting_for'], 'approve_spec'); self.assertEqual(v['request']['kind'], 'web'); self.assertEqual(v['request']['verify'], 'browser'); self.assertEqual(v['spec']['stack'], 'web-vanilla')
            with self.assertRaises(VacoreError): pl.start(p['id'], {'objective': 'x', 'provider': 'ollama', 'model': 'm', 'kind': 'cobol', 'run_code': True})

class NodeRunTests(unittest.TestCase):
    def test_static_check_and_test_validation(self):
        f = noderun.check_js({'main.js': 'const cp = require("child_process");\nconst e = require("express");\nconst x = require("./falta");\neval("1");\nrequire("fs").writeFileSync("a","b");\n', 'ok.js': 'const m = require("node:path");\nmodule.exports = {};\n'})
        text = ' '.join(x['problem'] for x in f)
        for needle in ('child_process', 'express', 'falta', 'eval', 'fs'): self.assertIn(needle, text)
        self.assertEqual(noderun.check_js({'main.js': 'const path = require("path");\nconsole.log(path.sep);\n'}), [])
        self.assertTrue(any('import/export' in x['problem'] for x in noderun.check_js({'main.js': 'import fs from "fs";\n'})))
        ok = "const test = require('node:test');\ntest('C1 x', () => {});\n"
        self.assertEqual(noderun.validate_test_file('tests/a.test.js', ok, {'C1'}), {'C1'})
        for bad in ("const fs = require('fs');\ntest('C1 x', () => {});\n", "process.exit(0);\ntest('C1 x', () => {});\n", "test('otra cosa', () => {});\n"):
            with self.assertRaises(VacoreError): noderun.validate_test_file('tests/a.test.js', bad, {'C1'})
        with self.assertRaises(VacoreError): noderun.validate_test_file('../a.test.js', ok, {'C1'})

    @unittest.skipUnless(NODE, 'hace falta Node.js')
    def test_infinite_loop_is_stopped_and_syntax_errors_are_reported(self):
        d = tempfile.mkdtemp()
        try:
            (Path(d) / 'calc.js').write_text('while (true) {}\nmodule.exports = {};\n'); w = Workspace(d)
            res, out = noderun.run_tests(w, {'tests/a.test.js': "const test = require('node:test');\nrequire('../calc');\ntest('C1 x', () => {});\n"}, timeout=3)
            self.assertIsNone(res); self.assertIn('no termina', out)
            self.assertTrue(any('sintaxis' in x['problem'] for x in noderun.check_js({'main.js': 'const a = ;\n'})))
        finally: shutil.rmtree(d, ignore_errors=True)

if __name__ == '__main__': unittest.main()
