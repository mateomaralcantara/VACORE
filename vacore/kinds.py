"""Tipos de proyecto que VACORE sabe construir y verificar ejecutándolos. 'web' se verifica en el navegador del Studio (ver pipeline);
los demás se ejecutan en una copia temporal con su propio ejecutor de pruebas. Un tipo nuevo = una entrada aquí + reglas, habilidad y probador en prompts."""
import re
from . import pyrun, noderun

def _py_ghost(content, code):
    names = {p[:-3].replace('/', '.'): t for p, t in code.items() if p.endswith('.py')}
    for m in re.finditer(r'^\s*from\s+([\w.]+)\s+import\s+([^\n]+)', content, re.M):
        mod = m.group(1)
        if mod in ('unittest', 'unittest.mock') or mod.split('.')[0] in pyrun.ALLOWED_TEST_MODULES: continue
        src = names.get(mod)
        if src is None: return True
        for n in re.findall(r'[A-Za-z_]\w*', m.group(2).split('#')[0]):
            if n not in ('as', 'import') and not re.search(r'(?:^|\n)\s*(?:def|class)\s+' + n + r'\b|(?:^|\n)' + n + r'\s*=', src): return True
    return False

def _js_ghost(content, code):
    mods = {p[:-3] if p.endswith('.js') else p: t for p, t in code.items() if p.endswith('.js')}
    for m in re.finditer(r"""(?:const|let|var)\s+(\{[^}]*\}|\w+)\s*=\s*require\(\s*['"]\.\./([^'"]+?)(?:\.js)?['"]\s*\)""", content):
        src = mods.get(m.group(2))
        if src is None: return True
        if m.group(1).startswith('{'):
            for n in re.findall(r'[A-Za-z_$][\w$]*', re.sub(r':\s*[\w$]+', '', m.group(1))):
                if not re.search(r'\b' + re.escape(n) + r'\b', src): return True
    return False

def _py_id(r):
    m = re.search(r'\.(test_(C\d+)_\w*)$', r['id']); return (m.group(2), m.group(1)) if m else None
def _js_id(r):
    m = re.match(r'(C\d+)\b\s*(.*)$', r['id']); return (m.group(1), r['id']) if m else None

RUNTIMES = {
    'python': {'label': 'Python', 'stack': 'python', 'entry': 'main.py', 'exts': ('.py', '.md', '.txt', '.json'), 'tester': 'probadorpy', 'test_glob': 'tests/test_<nombre>.py',
               'is_code': lambda p: p.endswith('.py'), 'check': pyrun.check_py, 'validate': pyrun.validate_test_file, 'ghost': _py_ghost, 'test_id': _py_id,
               'run': lambda w, extra: pyrun.run_tests(w, extra, timeout=pyrun.TIMEOUT),
               'ran': 'ejecutando el programa en Python', 'ran_short': 'ejecutando Python', 'report': 'ejecutando el programa con Python'},
    'node': {'label': 'Node.js', 'stack': 'node', 'entry': 'main.js', 'exts': ('.js', '.md', '.txt', '.json'), 'tester': 'probadornode', 'test_glob': 'tests/<nombre>.test.js',
             'is_code': lambda p: p.endswith('.js'), 'check': noderun.check_js, 'validate': noderun.validate_test_file, 'ghost': _js_ghost, 'test_id': _js_id,
             'run': lambda w, extra: noderun.run_tests(w, extra, timeout=noderun.TIMEOUT),
             'ran': 'ejecutando el programa en Node.js', 'ran_short': 'ejecutando Node.js', 'report': 'ejecutando el programa con Node.js'},
}
KINDS = ('web', 'auto') + tuple(RUNTIMES)
