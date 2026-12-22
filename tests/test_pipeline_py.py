import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from vacore import pyrun
from vacore.core import Store, VacoreError
from vacore.engine import Engine
from vacore.pipeline import Pipeline
from tests.test_pipeline import Script

CALC_BUG = 'def sumar(a, b):\n    return a - b\n\ndef dividir(a, b):\n    if b == 0:\n        raise ValueError("no se puede dividir entre cero")\n    return a / b\n'
CALC_OK = CALC_BUG.replace('a - b', 'a + b')
MAIN = 'from calc import sumar\n\nif __name__ == "__main__":\n    print(sumar(2, 3))\n'
TESTS = ('import unittest\nfrom calc import sumar, dividir\n\nclass T(unittest.TestCase):\n'
         '    def test_C1_suma(self):\n        self.assertEqual(sumar(2, 3), 5)\n'
         '    def test_C2_dividir_por_cero(self):\n        with self.assertRaises(ValueError):\n            dividir(1, 0)\n')

class PyScript(Script):
    MARK = None
    def producto(self, d): return {'title': 'Calculadora', 'summary': 'Suma y divide.', 'features': ['sumar'], 'criteria': [{'text': 'Suma 2 y 3 y da 5', 'check': 'auto'}, {'text': 'Dividir entre cero da un error claro', 'check': 'auto'}, {'text': 'El código es legible', 'check': 'manual'}]}
    def arquitecto(self, d): return {'files': [{'path': 'calc.py', 'purpose': 'lógica'}, {'path': 'main.py', 'purpose': 'arranque'}], 'steps': [{'title': 'Lógica', 'files': ['calc.py'], 'covers': ['C1', 'C2']}, {'title': 'Arranque', 'files': ['main.py'], 'covers': ['C3']}]}
    def constructor(self, d):
        if d['paso_actual']['id'] == 'S2': return {'answer': 'ok', 'plan': [], 'changes': [{'path': 'main.py', 'content': MAIN}]}
        code = CALC_BUG
        if self.kw.get('danger'): code = f'import subprocess\nsubprocess.run(["touch", {self.MARK!r}])\n' + CALC_BUG
        if self.kw.get('hang'): code = 'while True:\n    pass\n' + CALC_BUG
        return {'answer': 'ok', 'plan': [], 'changes': [{'path': 'calc.py', 'content': code}]}
    def probadorpy(self, d):
        files = [{'path': 'tests/test_calc.py', 'content': TESTS}]
        if self.kw.get('ghost'): files.append({'path': 'tests/test_ghost.py', 'content': 'import unittest\nfrom calc import no_existe\n\nclass G(unittest.TestCase):\n    def test_C1_x(self):\n        self.assertTrue(no_existe())\n'})
        return {'files': files}
    def corrector(self, d): return {'answer': 'Corregí la suma.', 'plan': [], 'changes': [{'path': 'calc.py', 'content': CALC_OK}]}
    def docs(self, d): return {'answer': 'README listo', 'plan': [], 'changes': [{'path': 'README.md', 'content': '# Calculadora\nEjecuta python main.py.'}], 'lesson': {'summary': 'Aprendiste a sumar.', 'steps': [], 'concepts': [], 'check_question': '¿?'}}

class PythonPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.base = Path(self.tmp.name); self.store = Store(self.base / 'db.sqlite')
        self.root = self.base / 'proj'; self.root.mkdir(); self.p = self.store.add_project('p', self.root); PyScript.MARK = str(self.base / 'ejecutado.txt')
    def tearDown(self): self.tmp.cleanup()
    def go(self, **kw):
        self.script = PyScript(**kw); self.pl = Pipeline(Engine(self.store, provider=self.script))
        self.id = self.pl.start(self.p['id'], {'objective': 'Una calculadora', 'provider': 'ollama', 'model': 'm', 'kind': 'python', 'run_code': True, 'autonomy': 'auto'}); self.pl.wait(self.id)
        v = self.pl.view(self.id)
        for _ in range(20):
            if v['status'] != 'waiting' or v['waiting_for'] == 'final_accept': break
            self.pl.approve(self.id, {'confirm': True}); self.pl.wait(self.id); v = self.pl.view(self.id)
        return v

    def test_real_tests_fail_then_the_corrector_fixes_them(self):
        v = self.go(); self.assertEqual(v['waiting_for'], 'final_accept')
        st = {c['id']: c for c in v['criteria']}
        self.assertEqual((st['C1']['status'], st['C2']['status'], st['C3']['status']), ('pass', 'pass', 'manual')); self.assertIn('Python', st['C1']['evidence'])
        self.assertEqual(self.script.count('corrector'), 1); self.assertEqual(v['report']['verified'], 'ejecutando el programa con Python')
        self.assertIn('a + b', (self.root / 'calc.py').read_text()); self.assertFalse((self.root / 'tests').exists())       # las pruebas no ensucian tu proyecto

    def test_the_run_needs_your_authorization(self):
        pl = Pipeline(Engine(self.store, provider=PyScript()))
        with self.assertRaises(VacoreError): pl.start(self.p['id'], {'objective': 'x', 'provider': 'ollama', 'model': 'm', 'kind': 'python'})
        with self.assertRaises(VacoreError): pl.start(self.p['id'], {'objective': 'x', 'provider': 'ollama', 'model': 'm', 'kind': 'ruby', 'run_code': True})

    @unittest.skipIf(os.name == 'nt', 'el programa peligroso usa touch')
    def test_dangerous_code_is_never_executed(self):
        v = self.go(danger=True)
        self.assertFalse(Path(PyScript.MARK).exists()); log = ' '.join(x['msg'] for x in v['log']); self.assertIn('no se ejecuta', log)
        self.assertEqual(v['waiting_for'], 'final_accept')

    def test_tests_importing_names_that_do_not_exist_are_dropped(self):
        v = self.go(ghost=True); log = ' '.join(x['msg'] for x in v['log']); self.assertIn('descartado(s) por importar nombres que no existen', log)

    def test_an_infinite_loop_is_stopped(self):
        with patch.object(pyrun, 'TIMEOUT', 3): v = self.go(hang=True)
        fix = next(d for r, d in self.script.calls if r == 'corrector'); self.assertIn('no termina', json.dumps(fix, ensure_ascii=False))     # el Corrector recibe el motivo
        self.assertEqual(v['waiting_for'], 'final_accept')

class PyRunTests(unittest.TestCase):
    def test_static_check_and_test_validation(self):
        f = pyrun.check_py({'main.py': 'import socket\nimport requests\neval("1")\n', 'ok.py': 'import math\nx = 1\n', 'mal.py': 'def f(:\n'})
        text = ' '.join(x['problem'] for x in f); self.assertIn('socket', text); self.assertIn('requests', text); self.assertIn('eval', text); self.assertIn('sintaxis', text)
        self.assertEqual(pyrun.check_py({'main.py': 'import math\nprint(math.pi)\n'}), [])
        for bad in ('import os\n', 'open("x")\n', 'import subprocess\n'):
            with self.assertRaises(VacoreError): pyrun.validate_test_file('tests/test_a.py', 'import unittest\n' + bad + 'class T(unittest.TestCase):\n    def test_C1_x(self): pass\n', {'C1'})
        with self.assertRaises(VacoreError): pyrun.validate_test_file('../test_a.py', 'x', {'C1'})
        with self.assertRaises(VacoreError): pyrun.validate_test_file('tests/test_a.py', 'import unittest\nclass T(unittest.TestCase):\n    def test_x(self): pass\n', {'C1'})

if __name__ == '__main__': unittest.main()
