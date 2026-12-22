"""Se ejecuta DENTRO de un subproceso aparte, en una copia del proyecto: carga las pruebas y escribe un JSON por cada una.

Salida: una línea `@@VACORE@@ <json>` con [{"id": ..., "status": "ok|fail|error|skip", "detail": ...}].
"""
import json, os, sys, unittest

class Collect(unittest.TestResult):
    def __init__(self):
        super().__init__(); self.rows = {}
    def _set(self, test, status, detail=''): self.rows[test.id()] = {'id': test.id(), 'status': status, 'detail': detail[-600:]}
    def addSuccess(self, test): self._set(test, 'ok')
    def addFailure(self, test, err): self._set(test, 'fail', self._exc_info_to_string(err, test))
    def addError(self, test, err): self._set(test, 'error', self._exc_info_to_string(err, test))
    def addSkip(self, test, reason): self._set(test, 'skip', reason)

def main():
    here = os.path.dirname(os.path.abspath(__file__)); sys.path[:] = [x for x in sys.path if os.path.abspath(x or '.') != here]      # que los módulos de VACORE no tapen los del proyecto
    sys.path.insert(0, os.getcwd())
    suite = unittest.defaultTestLoader.discover('tests', top_level_dir=os.getcwd())
    res = Collect(); suite.run(res)
    for t, tb in res.errors + res.failures:       # fallos al importar (módulo con errores): vienen como _FailedTest
        if t.id() not in res.rows: res._set(t, 'error', tb)
    print('@@VACORE@@ ' + json.dumps(list(res.rows.values()), ensure_ascii=False))

if __name__ == '__main__': main()
