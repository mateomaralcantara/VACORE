"""Inventario de proyectos: recorre una carpeta y dice qué proyectos hay, cuáles están vivos, cuáles son copias y cuáles conviene archivar.

Todo lo decide el código leyendo solo nombres, tamaños y fechas (no abre el contenido de tus archivos, salvo la línea `url =` de
`.git/config`, que solo sirve para detectar copias del mismo repositorio y nunca se devuelve con credenciales). No usa ningún
modelo, así que no gasta créditos. No borra ni mueve nada.
"""
import os, re, time
from pathlib import Path
from .core import BLOCK_DIRS, VacoreError

MARKERS = {'package.json': 'Node/JS', 'requirements.txt': 'Python', 'pyproject.toml': 'Python', 'setup.py': 'Python', 'index.html': 'Web', 'Cargo.toml': 'Rust',
           'go.mod': 'Go', 'pom.xml': 'Java', 'build.gradle': 'Java', 'composer.json': 'PHP', 'pubspec.yaml': 'Dart/Flutter', 'Gemfile': 'Ruby', '.git': 'Git'}
CODE_EXT = {'.py', '.js', '.jsx', '.ts', '.tsx', '.html', '.css', '.java', '.go', '.rs', '.php', '.rb', '.c', '.cpp', '.cs', '.dart', '.kt', '.swift', '.vue', '.svelte', '.sql', '.sh', '.ps1'}
SKIP = BLOCK_DIRS | {'node_modules', 'target', 'vendor', '.next', '.nuxt', 'coverage', 'out', 'bin', 'obj'}
MAX_PROJECTS, MAX_FILES, MAX_SECONDS = 400, 6000, 25
DAY = 86400
COPY_SUFFIX = re.compile(r'([-_ ](copy|copia|master|main|old|backup|bak|final|nuevo|new|v\d+|\d+)|\s*\(\d+\))+$', re.I)

def _name_key(n): return COPY_SUFFIX.sub('', n.lower()).strip(' -_') or n.lower()

def _remote(path):
    """owner/repo of the git remote, without credentials or host; None if there is none."""
    try:
        for line in (path / '.git' / 'config').read_text(encoding='utf-8', errors='ignore').splitlines():
            m = re.match(r'\s*url\s*=\s*(.+)', line)
            if m:
                u = re.sub(r'^[a-z+]+://', '', m.group(1).strip()); u = re.sub(r'^[^@/]*@', '', u)      # no scheme, no credentials
                u = re.sub(r'^[^/:]+[/:]', '', u)                                                      # no host
                return re.sub(r'\.git$', '', u).strip('/').lower() or None
    except OSError: pass
    return None

def _measure(root, deadline):
    n = code = size = 0; newest = 0.0; tests = readme = False; langs = {}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP and not d.startswith('.')]
        base = os.path.basename(dp).lower()
        if base in ('test', 'tests', '__tests__', 'spec', 'e2e'): tests = True
        for f in fn:
            n += 1
            if n > MAX_FILES or time.monotonic() > deadline: return dict(files=n, code=code, bytes=size, newest=newest, tests=tests, readme=readme, langs=langs, capped=True)
            try: st = os.stat(os.path.join(dp, f))
            except OSError: continue
            size += st.st_size; newest = max(newest, st.st_mtime); low = f.lower(); ext = os.path.splitext(low)[1]
            if ext in CODE_EXT: code += 1; langs[ext] = langs.get(ext, 0) + 1
            if low.startswith('readme'): readme = True
            if low.startswith('test_') or low.endswith(('_test.py', '.test.js', '.test.ts', '.spec.js', '.spec.ts', '_test.go')): tests = True
    return dict(files=n, code=code, bytes=size, newest=newest, tests=tests, readme=readme, langs=langs, capped=False)

def _stack(path):
    out = []
    for m, label in MARKERS.items():
        if (path / m).exists() and label not in out and label != 'Git': out.append(label)
    return out

def _advice(p, copy_of):
    if copy_of: return 'Archivar', f'Parece una copia de «{copy_of}», que está más al día.'
    if p['code'] < 3: return 'Archivar', 'Casi no tiene código (menos de 3 archivos).'
    age = p['age_days']
    if age <= 45: return 'Conservar', 'Se tocó en los últimos 45 días.'
    solid = p['tests'] or p['code'] >= 15
    if age <= 180: return ('Revisar', 'Dormido, pero tiene pruebas o mucho código.') if solid else ('Archivar', 'Dormido y pequeño.')
    return ('Revisar', 'Lleva más de 6 meses quieto, pero tiene pruebas y bastante código.') if p['tests'] and p['code'] >= 30 else ('Archivar', 'Lleva más de 6 meses sin tocarse.')

def scan(folder, depth=2):
    root = Path(str(folder or '')).expanduser()
    try: root = root.resolve(strict=True)
    except (OSError, RuntimeError): raise VacoreError('No encuentro esa carpeta.')
    if not root.is_dir(): raise VacoreError('Eso no es una carpeta.')
    if root == Path(root.anchor): raise VacoreError('Elige una carpeta concreta, no la raíz del disco.')
    depth = depth if isinstance(depth, int) and not isinstance(depth, bool) else 2; depth = max(1, min(3, depth))
    deadline = time.monotonic() + MAX_SECONDS; found = []; truncated = False
    def walk(d, level):
        nonlocal truncated
        try: kids = sorted(x for x in d.iterdir() if x.is_dir() and x.name not in SKIP and not x.name.startswith('.'))
        except OSError: return
        for k in kids:
            if len(found) >= MAX_PROJECTS or time.monotonic() > deadline: truncated = True; return
            if k.is_symlink(): continue
            if any((k / m).exists() for m in MARKERS): found.append(k)
            elif level < depth: walk(k, level + 1)
    if any((root / m).exists() for m in MARKERS): found.append(root)
    else: walk(root, 1)
    now = time.time(); items = []
    for p in found:
        m = _measure(p, deadline); newest = m['newest'] or p.stat().st_mtime
        items.append({'name': p.name, 'path': str(p), 'stack': _stack(p), 'git': (p / '.git').exists(), 'remote': _remote(p), 'files': m['files'], 'code': m['code'], 'bytes': m['bytes'], 'tests': m['tests'],
                      'readme': m['readme'], 'age_days': max(0, int((now - newest) // DAY)), 'last': time.strftime('%Y-%m-%d', time.localtime(newest)), 'capped': m['capped'],
                      'main_language': max(m['langs'], key=m['langs'].get).lstrip('.') if m['langs'] else None})
    groups = {}
    for it in items: groups.setdefault(('r', it['remote']) if it['remote'] else ('n', _name_key(it['name'])), []).append(it)
    for g in groups.values():
        g.sort(key=lambda x: (x['age_days'], -x['code']))
        for i, it in enumerate(g):
            copy_of = g[0]['name'] if i > 0 and len(g) > 1 else None
            it['copy_of'] = copy_of; it['advice'], it['reason'] = _advice(it, copy_of)
    order = {'Conservar': 0, 'Revisar': 1, 'Archivar': 2}; items.sort(key=lambda x: (order[x['advice']], x['age_days']))
    count = {k: sum(1 for i in items if i['advice'] == k) for k in order}
    return {'root': str(root), 'projects': items, 'summary': count, 'truncated': truncated}
