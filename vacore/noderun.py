"""Programas de Node.js (sin red ni servidores): análisis estático, validación de pruebas y ejecución con `node:test` en una copia temporal.

Mismas garantías y mismos límites que `pyrun`: copia temporal, entorno limpio, tiempo máximo y autorización; NO es una caja aislada.
"""
import json, re, shutil, subprocess, tempfile
from pathlib import Path
from .core import VacoreError
from .extagents import copy_project, clean_env

TIMEOUT, OUT_LIMIT = 60, 20_000
MARK = '@@VACORE@@ '
BUILTINS = {'assert', 'assert/strict', 'buffer', 'events', 'fs', 'path', 'os', 'readline', 'stream', 'string_decoder', 'url', 'util', 'zlib', 'crypto', 'timers', 'perf_hooks', 'querystring', 'util/types'}
DANGEROUS = {'child_process', 'net', 'http', 'https', 'http2', 'dgram', 'dns', 'tls', 'cluster', 'worker_threads', 'vm', 'inspector', 'repl', 'v8', 'wasi'}
FS_WRITE = re.compile(r'\.(writeFile|writeFileSync|appendFile|appendFileSync|unlink|unlinkSync|rm|rmSync|rmdir|rmdirSync|rename|renameSync|mkdir|mkdirSync|createWriteStream|copyFile|copyFileSync|truncate|chmod)\s*\(')
REQ = re.compile(r"""require\(\s*['"]([^'"]+)['"]\s*\)""")
TEST_ALLOWED = {'node:test', 'node:assert', 'node:assert/strict', 'assert', 'assert/strict'}

def _mod(m): return m[5:] if m.startswith('node:') else m

def check_js(files, w=None):
    """files {ruta: texto} -> hallazgos [{'severity','file','problem'}]. La sintaxis se comprueba con `node --check` (no ejecuta nada)."""
    out = []; add = lambda sev, f, p: out.append({'severity': sev, 'file': f, 'problem': p})
    js = {p: t for p, t in files.items() if p.endswith(('.js', '.cjs', '.mjs'))}
    if not js: add('alta', 'main.js', 'No hay ningún archivo .js: un programa de Node necesita al menos main.js.')
    names = {p[:-3] if p.endswith('.js') else p for p in js}
    for p, t in js.items():
        if p.endswith('.mjs') or re.search(r'^\s*(import\s.+\sfrom\s|export\s)', t, re.M): add('alta', p, 'Usa módulos ES (import/export): VACORE solo admite CommonJS (require y module.exports).')
        for m in REQ.findall(t):
            mod = _mod(m)
            if m.startswith('.'):
                base = str(Path(p).parent / m).replace('\\', '/')
                norm = str(Path(*[x for x in re.split(r'/', base) if x not in ('', '.')])) if base else base
                import posixpath; norm = posixpath.normpath(base)
                if norm not in names and norm + '/index' not in names and norm[:-3] not in names: add('alta', p, f'Hace require(«{m}») pero ese archivo no existe en el proyecto.')
            elif mod.split('/')[0] in DANGEROUS and not p.startswith('tests/'): add('alta', p, f'Usa «{mod}»: no se permite en programas de VACORE (red, procesos o ejecución de código ajeno).')
            elif mod not in BUILTINS and mod.split('/')[0] not in DANGEROUS and not mod.startswith('test'): add('alta', p, f'Usa el paquete «{mod}», que no es de Node ni del proyecto: VACORE no instala paquetes (npm).')
        if re.search(r'\beval\s*\(|new\s+Function\s*\(', t): add('alta', p, 'Usa eval o new Function: no se permite.')
        if FS_WRITE.search(t): add('alta', p, 'Escribe, mueve o borra archivos con fs: no se permite.')
        if re.search(r'process\.(binding|dlopen|kill)\b|process\.stdin', t): add('alta', p, 'Usa process.binding, dlopen, kill o lee de la entrada estándar: no se permite.')
    if js and not out:        # solo si lo anterior está limpio: node --check no ejecuta nada, solo analiza la sintaxis
        tmp = tempfile.mkdtemp(prefix='vacore-js-')
        try:
            for p, t in js.items(): f = Path(tmp) / p; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(t, encoding='utf-8')
            for p in js:
                try: r = subprocess.run(['node', '--check', str(Path(tmp) / p)], capture_output=True, text=True, timeout=15, env=clean_env(), stdin=subprocess.DEVNULL)
                except (OSError, subprocess.TimeoutExpired): add('media', p, 'No se pudo comprobar la sintaxis con Node.'); break
                if r.returncode: add('alta', p, 'Error de sintaxis: ' + (r.stderr.strip().splitlines() or ['desconocido'])[-1][:200])
        finally: shutil.rmtree(tmp, ignore_errors=True)
    return out

def validate_test_file(path, content, criteria_ids):
    """Una prueba solo puede usar node:test, node:assert y módulos del proyecto. -> ids de criterio que cubre."""
    if not re.fullmatch(r'tests/[a-z0-9_]{1,40}\.test\.js', path): raise VacoreError(f'Ruta de prueba no válida: «{path}». Usa tests/<nombre>.test.js.')
    if len(content.encode('utf-8')) > 16_000: raise VacoreError(f'{path} pasa de 16 KB.')
    for m in REQ.findall(content):
        if not m.startswith('.') and m not in TEST_ALLOWED: raise VacoreError(f'{path} usa «{m}»: las pruebas solo pueden usar node:test, node:assert y módulos del proyecto.')
    if re.search(r'^\s*(import\s.+\sfrom\s|export\s)', content, re.M): raise VacoreError(f'{path} usa import/export: usa require.')
    if re.search(r'\beval\s*\(|new\s+Function\s*\(|process\.|child_process|\bfs\b', content): raise VacoreError(f'{path} usa eval, process, fs o child_process: no se permite en pruebas.')
    found = {m.group(1) for m in re.finditer(r"""\b(?:test|it)\(\s*['"`](C\d+)\b""", content) if m.group(1) in criteria_ids}
    if not found: raise VacoreError(f'{path} no tiene ninguna prueba cuyo nombre empiece con un criterio existente, por ejemplo test("C1 suma dos números", …).')
    return found

def run_tests(w, extra_files, timeout=TIMEOUT):
    """-> (resultados, salida). resultados: [{'id','status','detail'}]; None si superó el tiempo."""
    if not shutil.which('node'): raise VacoreError('No encuentro Node.js en este equipo. Instálalo desde nodejs.org (versión 20 o superior).')
    tmp = tempfile.mkdtemp(prefix='vacore-node-')
    try:
        copy_project(w, tmp)
        for p, text in extra_files.items(): t = Path(tmp) / p; t.parent.mkdir(parents=True, exist_ok=True); t.write_text(text, encoding='utf-8')
        runner = str(Path(__file__).with_name('noderunner.js'))
        proc = subprocess.Popen(['node', '--no-warnings', runner], cwd=tmp, env=clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        try: out, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.communicate(); return None, f'El programa o una prueba no termina (más de {timeout} s): probablemente un bucle infinito.'
        out = (out or '')[-OUT_LIMIT:]
        line = next((l for l in reversed(out.splitlines()) if l.startswith(MARK)), None)
        if not line: return [], out[-800:]
        try: return json.loads(line[len(MARK):]), out
        except ValueError: return [], out[-800:]
    finally: shutil.rmtree(tmp, ignore_errors=True)
