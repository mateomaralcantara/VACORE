"""Mapa y búsqueda de TODO el proyecto, hechos por código (sin modelos, sin gastar créditos).

Un modelo solo ve unos 48 KB por consulta. Para poder preguntar por el software entero, VACORE:
1. Construye un MAPA de todos los archivos (qué clases, funciones, importaciones y títulos tiene cada uno) y lo envía siempre.
2. Busca los archivos y fragmentos MÁS RELACIONADOS con la pregunta y envía esos completos (o su parte relevante).
3. Nunca incluye archivos que parezcan contener claves o contraseñas: los lista como omitidos.
"""
import ast, math, re, unicodedata
from pathlib import Path
from .core import VacoreError, MAX_FILE

MAX_FILES, MAX_READ_BYTES = 800, 8_000_000
SECRET = re.compile(r"(AIza[0-9A-Za-z_\-]{30,}|sk-[A-Za-z0-9_\-]{20,}|gsk_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|xox[abp]-[A-Za-z0-9\-]{10,}|AKIA[0-9A-Z]{16}"
                    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:(api[_-]?key|secret|token|passw(or)?d|clave)\s*[:=]\s*['\"]?[A-Za-z0-9_\-/+=]{16,}))")
STOP = set('el la los las un una unos unas de del al y o u en con por para que qué como cómo cual cuál es son esta este esto estos estas se su sus lo le les mi me te si no más mas muy ya hay del the and for with this that what how'.split())
ENTRY = ('readme', 'main', 'app', 'index', 'start', 'iniciar', 'server', 'engine', 'core', 'manage', 'package', 'pyproject', 'requirements')

def looks_secret(text): return bool(SECRET.search(text or ''))
def _norm(s): return ''.join(c for c in unicodedata.normalize('NFKD', s.lower()) if not unicodedata.combining(c))
def _words(s): return [w[:5] if len(w) >= 6 else w for w in re.findall(r'[a-z0-9_]{3,}', _norm(s)) if w not in STOP]      # raíz de 5 letras: «corrige» encuentra «corrector»

def _py(text):
    out, imps, doc = [], [], ''
    try: tree = ast.parse(text)
    except (SyntaxError, ValueError): return _generic(text, r'^\s*(?:async\s+)?(?:def|class)\s+(\w+)')
    doc = (ast.get_docstring(tree) or '').strip().split('\n')[0][:140]
    for n in tree.body:
        if isinstance(n, ast.ClassDef): out.append(f"class {n.name}({', '.join(m.name for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)))[:80]})")
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)): out.append(f'def {n.name}()')
        elif isinstance(n, ast.Import): imps += [a.name.split('.')[0] for a in n.names]
        elif isinstance(n, ast.ImportFrom): imps.append(((n.module or '').split('.')[0]) or '.')
    return out, sorted(set(imps)), doc

def _generic(text, pattern):
    return [m.group(1) if m.groups() else m.group(0).strip() for m in re.finditer(pattern, text, re.M)][:60], [], ''

def _js(text):
    out = [m.group(1) for m in re.finditer(r'^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?|class)\s+(\w+)', text, re.M)]
    out += [m.group(1) for m in re.finditer(r'^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>', text, re.M)]
    imps = sorted(set(re.findall(r"(?:from|require\()\s*['\"]([^'\"]+)['\"]", text)))
    return out[:60], imps[:30], ''

def _outline(path, text):
    ext = Path(path).suffix.lower()
    if ext == '.py': return _py(text)
    if ext in ('.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs', '.vue', '.svelte'): return _js(text)
    if ext in ('.html', '.htm'):
        t = re.search(r'<title>(.*?)</title>', text, re.S | re.I)
        return [f"script {s}" for s in re.findall(r'<script[^>]+src="([^"]+)"', text)][:10], [], (t.group(1).strip()[:100] if t else '')
    if ext == '.md': return [h.strip('# ').strip() for h in re.findall(r'^#{1,3} .+', text, re.M)][:20], [], ''
    if ext in ('.cmd', '.bat', '.ps1', '.sh'): return [l.strip()[:80] for l in text.splitlines() if l.strip() and not l.strip().lower().startswith(('rem', '::', '#', '@echo'))][:4], [], ''
    if Path(path).name.lower() == 'package.json':
        import json
        try: d = json.loads(text)
        except ValueError: return [], [], ''
        return [f"script {k}" for k in (d.get('scripts') or {})][:10], sorted((d.get('dependencies') or {}))[:20], str(d.get('name', ''))[:60]
    if ext in ('.css', '.scss'): return [], [], f'{len(re.findall(r"\{", text))} reglas'
    first = next((l.strip() for l in text.splitlines() if l.strip()), '')
    return [], [], first[:100]

def build(w):
    """Lee el proyecto una vez. Devuelve {'files': [...], 'omitted': [...], 'truncated': bool}."""
    tree = w.tree(limit=MAX_FILES); files, omitted, total = [], [], 0
    for item in tree['files']:
        if total > MAX_READ_BYTES: break
        try: f = w.read(item['path'])
        except VacoreError: continue
        total += f['bytes']
        if looks_secret(f['content']): omitted.append(item['path']); continue
        outline, imports, doc = _outline(item['path'], f['content'])
        files.append({'path': item['path'], 'bytes': f['bytes'], 'lines': f['content'].count('\n') + 1, 'outline': outline, 'imports': imports, 'doc': doc, 'content': f['content']})
    return {'files': files, 'omitted': omitted, 'truncated': tree['truncated']}

def _importance(f):
    name = Path(f['path']).stem.lower(); depth = f['path'].count('/')
    return (2 if name in ENTRY else 0) + (1 if depth == 0 else 0) + min(len(f['outline']), 10) / 10

def map_text(cm, budget=14_000):
    """Una línea por archivo. Si no cabe, recorta primero los detalles y al final los archivos menos importantes."""
    files = sorted(cm['files'], key=lambda f: (-_importance(f), f['path']))
    def line(f, k):
        parts = [f"{f['path']} ({f['lines']} líneas)"]
        if f['doc'] and k >= 1: parts.append(f['doc'])
        if f['outline'] and k >= 1: parts.append('contiene: ' + ', '.join(f['outline'][:k * 6]))
        if f['imports'] and k >= 2: parts.append('usa: ' + ', '.join(f['imports'][:8]))
        return ' — '.join(parts)
    for k in (4, 2, 1, 0):
        lines = [line(f, k) for f in files]
        if sum(len(l) + 1 for l in lines) <= budget: break
    else:
        out, used = [], 0
        for l in lines:
            if used + len(l) + 1 > budget: break
            out.append(l); used += len(l) + 1
        lines = out + [f'(+{len(files) - len(out)} archivos más sin detallar)']
    note = [f"No se incluyen por parecer contener claves o contraseñas: {', '.join(cm['omitted'])}."] if cm['omitted'] else []
    return '\n'.join(lines + note + (['(el proyecto tiene más archivos de los que se leyeron)'] if cm['truncated'] else []))

def _window(content, words, per_file):
    """Primeras líneas más los alrededores de las líneas que más se parecen a la pregunta (las de más coincidencias primero)."""
    lines = [l[:300] for l in content.splitlines()]
    hits = sorted(((sum(w in _norm(l) for w in words), -i) for i, l in enumerate(lines)), reverse=True)
    keep = set(range(min(12, len(lines)))); used = sum(len(lines[i]) + 1 for i in keep)
    for n, neg in hits:
        if n == 0: break
        i = -neg; block = [k for k in range(max(0, i - 8), min(len(lines), i + 9)) if k not in keep]
        cost = sum(len(lines[k]) + 1 for k in block)
        if used + cost > per_file: continue
        keep.update(block); used += cost
    out, last = [], -2
    for i in sorted(keep):
        if i != last + 1: out.append('... (líneas omitidas) ...')
        out.append(lines[i]); last = i
    return '\n'.join(out)

def retrieve(cm, question, budget=34_000, per_file=8_000, exclude=()):
    """Archivos más relacionados con la pregunta. Devuelve [{'path','content','partial'}]."""
    words = list(dict.fromkeys(_words(question))); files = [f for f in cm['files'] if f['path'] not in set(exclude)]
    scored = []
    for f in files:
        txt = _norm(f['content']); path = _norm(f['path']); out = _norm(' '.join(f['outline'] + [f['doc']]))
        s = sum(3 * (w in path) + 2 * (w in out) + math.log1p(txt.count(w)) for w in words) + _importance(f) * (0.5 if words else 3)
        if f['path'].endswith(('.md', '.txt')) and not any(x in _norm(question) for x in ('doc', 'readme', 'manual', 'guia')): s *= 0.5      # el código pesa más que su documentación
        scored.append((s, f))
    scored.sort(key=lambda x: (-x[0], x[1]['path']))
    # vecinos: lo que importan los dos mejores archivos locales
    top = [f for _, f in scored[:2]]; local = {Path(p).stem for f in top for p in f['imports']}
    chosen, used, names = [], 0, set()
    for s, f in scored + [(0.1, g) for g in files if Path(g['path']).stem in local]:
        if f['path'] in names or used >= budget: continue
        full = len(f['content']) <= per_file; text = f['content'] if full else _window(f['content'], words, per_file)
        if used + len(text) > budget and chosen: continue
        names.add(f['path']); chosen.append({'path': f['path'], 'content': text, 'partial': not full}); used += len(text)
    return chosen
