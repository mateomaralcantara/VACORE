"""Ejecución y análisis de programas Python generados, dentro de una COPIA temporal del proyecto.

Qué protege (y qué no): trabaja en una copia, con el entorno limpio (sin las claves de VACORE), con tiempo máximo, salida limitada y
sin dejar archivos en tu proyecto. NO es una caja aislada: el código se ejecuta con tus permisos y puede usar la red o tus archivos si
su autor lo escribe. Por eso solo corre si lo autorizas, y el análisis estático rechaza antes lo más peligroso.
"""
import ast, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from .core import VacoreError, Workspace
from .extagents import copy_project, clean_env

TIMEOUT, OUT_LIMIT = 60, 20_000
MARK = '@@VACORE@@ '
# Lo que un programa de práctica no necesita y sí puede hacer daño. Es una barrera de código, no una caja de seguridad.
DANGEROUS_MODULES = {'subprocess', 'socket', 'ctypes', 'shutil', 'urllib', 'requests', 'http', 'ftplib', 'smtplib', 'telnetlib', 'webbrowser', 'multiprocessing', 'pickle', 'marshal'}
DANGEROUS_CALLS = {'eval', 'exec', 'compile', '__import__'}
ALLOWED_TEST_MODULES = {'unittest', 'json', 're', 'math', 'io', 'random', 'datetime', 'collections', 'itertools', 'functools', 'string', 'decimal', 'fractions', 'statistics', 'typing', 'copy', 'dataclasses', 'enum', 'contextlib', 'textwrap', 'time', 'sys', 'unittest.mock'}

def check_py(files):
    """files {ruta: texto} -> hallazgos como los de staticcheck: [{'severity','file','problem'}]."""
    out = []; add = lambda sev, f, p: out.append({'severity': sev, 'file': f, 'problem': p})
    py = {p: t for p, t in files.items() if p.endswith('.py')}
    if not py: add('alta', 'main.py', 'No hay ningún archivo .py: un programa Python necesita al menos main.py.')
    local = {Path(p).stem for p in py} | {p.split('/')[0] for p in py if '/' in p}
    for p, t in py.items():
        try: tree = ast.parse(t)
        except SyntaxError as e: add('alta', p, f'Error de sintaxis en la línea {e.lineno}: {e.msg}'); continue
        for n in ast.walk(tree):
            mods = [a.name.split('.')[0] for a in n.names] if isinstance(n, ast.Import) else [(n.module or '').split('.')[0]] if isinstance(n, ast.ImportFrom) and n.level == 0 else []
            for m in mods:
                if m in DANGEROUS_MODULES and not p.startswith('tests/'): add('alta', p, f'Importa «{m}»: no se permite en programas de VACORE (red, procesos, borrado de carpetas o ejecución de código ajeno).')
                elif m and m not in local and m not in sys.stdlib_module_names: add('alta', p, f'Importa «{m}», que no es de la biblioteca estándar ni del proyecto: VACORE no instala paquetes.')
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DANGEROUS_CALLS: add('alta', p, f'Usa {n.func.id}(): no se permite.')
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ('system', 'popen', 'rmtree', 'remove', 'unlink', 'rmdir') and isinstance(n.func.value, ast.Name) and n.func.value.id in ('os', 'shutil', 'pathlib'): add('alta', p, f'Usa {n.func.value.id}.{n.func.attr}(): no se permite borrar ni lanzar procesos.')
    return out

def validate_test_file(path, content, criteria_ids):
    """Una prueba escrita por el modelo solo puede usar la biblioteca estándar «inofensiva» y módulos del proyecto. -> ids de criterio que cubre."""
    if not re.fullmatch(r'tests/test_[a-z0-9_]{1,40}\.py', path): raise VacoreError(f'Ruta de prueba no válida: «{path}». Usa tests/test_<nombre>.py.')
    if len(content.encode('utf-8')) > 16_000: raise VacoreError(f'{path} pasa de 16 KB.')
    try: tree = ast.parse(content)
    except SyntaxError as e: raise VacoreError(f'{path} tiene un error de sintaxis (línea {e.lineno}).')
    for n in ast.walk(tree):
        if isinstance(n, ast.Import): mods = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom): mods = [n.module or ''] if n.level == 0 else []
        else: mods = []
        for m in mods:
            top = m.split('.')[0]
            if top in DANGEROUS_MODULES or top in ('os', 'pathlib', 'builtins', 'importlib', 'inspect', 'gc', 'signal', 'threading', 'asyncio', 'tempfile', 'glob'): raise VacoreError(f'{path} importa «{m}»: las pruebas no pueden tocar archivos, procesos ni la red.')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DANGEROUS_CALLS | {'open', 'input', 'breakpoint'}: raise VacoreError(f'{path} usa {n.func.id}(): no se permite en pruebas.')
    found = {m.group(1) for m in re.finditer(r'def test_(C\d+)_', content) if m.group(1) in criteria_ids}
    if not found: raise VacoreError(f'{path} no tiene ninguna prueba que se llame test_C<n>_<descripción> con un criterio existente.')
    return found

def run_tests(w, extra_files, timeout=TIMEOUT):
    """Copia el proyecto, añade las pruebas, ejecuta y devuelve (resultados, salida). resultados: [{'id','status','detail'}] o lanza VacoreError."""
    tmp = tempfile.mkdtemp(prefix='vacore-py-')
    try:
        copy_project(w, tmp)
        for p, text in extra_files.items(): t = Path(tmp) / p; t.parent.mkdir(parents=True, exist_ok=True); t.write_text(text, encoding='utf-8')
        (Path(tmp) / 'tests' / '__init__.py').touch()
        env = clean_env(); env['PYTHONDONTWRITEBYTECODE'] = '1'; env['PYTHONIOENCODING'] = 'utf-8'
        runner = str(Path(__file__).with_name('pyrunner.py'))
        proc = subprocess.Popen([sys.executable, '-E', '-s', runner], cwd=tmp, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        try: out, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.communicate(); return None, f'El programa o una prueba no termina (más de {timeout} s): probablemente un bucle infinito o espera una entrada con input().'
        out = (out or '')[-OUT_LIMIT:]
        line = next((l for l in reversed(out.splitlines()) if l.startswith(MARK)), None)
        if not line: return [], out[-800:]
        try: return json.loads(line[len(MARK):]), out
        except ValueError: return [], out[-800:]
    finally: shutil.rmtree(tmp, ignore_errors=True)
