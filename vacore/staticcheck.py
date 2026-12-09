"""Static checks for small web projects: no network, no execution, no dependencies.

These checks find likely problems fast (missing files, ids that do not exist, unbalanced brackets, resources the
preview blocks). They are hints for the Corrector, not proof: the browser run is the authority.
"""
import re
from html.parser import HTMLParser

SEVERE, MEDIUM = 'alta', 'media'

class _Html(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []; self.refs = []; self.modules = False; self.external = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'): self.ids.append(a['id'])
        src = a.get('src') if tag in ('script', 'img', 'source', 'iframe') else a.get('href') if tag == 'link' else None
        if src:
            if re.match(r'^(https?:)?//', src): self.external.append(src)
            elif not src.startswith(('data:', 'blob:', '#')): self.refs.append(src.split('?')[0].split('#')[0])
        if tag == 'script' and a.get('type') == 'module': self.modules = True

def _norm(base, ref):
    parts = (base.rsplit('/', 1)[0].split('/') if '/' in base else []) + ref.lstrip('./').split('/') if not ref.startswith('/') else ref.lstrip('/').split('/')
    out = []
    for p in parts:
        if p == '..': out and out.pop()
        elif p and p != '.': out.append(p)
    return '/'.join(out)

def balance(code, css=False):
    """Return an error text if brackets look unbalanced, else None. Skips strings, comments and regex literals."""
    pairs = {')': '(', ']': '[', '}': '{'}; stack = []; i = 0; n = len(code); prev = ''
    while i < n:
        c = code[i]; nxt = code[i + 1] if i + 1 < n else ''
        if c == '/' and nxt == '*':
            j = code.find('*/', i + 2); i = n if j < 0 else j + 2; continue
        if c == '/' and nxt == '/' and not css:
            j = code.find('\n', i); i = n if j < 0 else j; continue
        if c in '"\'`':
            q = c; i += 1
            while i < n and code[i] != q:
                if code[i] == '\\': i += 1
                elif code[i] == '\n' and q != '`': break
                i += 1
            i += 1; prev = q; continue
        if c == '/' and not css and (prev in '(,=:[!&|?{};' or prev == ''):
            j = i + 1; cls = False
            while j < n and code[j] != '\n':
                if code[j] == '\\': j += 1
                elif code[j] == '[': cls = True
                elif code[j] == ']': cls = False
                elif code[j] == '/' and not cls: break
                j += 1
            if j < n and code[j] == '/': i = j + 1; prev = '/'; continue
        if c in '([{': stack.append((c, code.count('\n', 0, i) + 1))
        elif c in ')]}':
            if not stack or stack[-1][0] != pairs[c]: return f"'{c}' sin pareja cerca de la línea {code.count(chr(10), 0, i) + 1}"
            stack.pop()
        if not c.isspace(): prev = c
        i += 1
    return f"'{stack[-1][0]}' sin cerrar (abierto en la línea {stack[-1][1]})" if stack else None

def check(files):
    """files: {path: text}. Returns [{'severity','file','problem'}]."""
    out = []; add = lambda sev, f, p: out.append({'severity': sev, 'file': f, 'problem': p})
    paths = set(files); html = {p: t for p, t in files.items() if p.lower().endswith(('.html', '.htm'))}; all_ids = set(); ref_ids = {}
    if not html: add(SEVERE, 'index.html', 'No existe ningún archivo HTML: sin index.html no hay vista previa.')
    elif 'index.html' not in html: add(SEVERE, 'index.html', 'Falta index.html en la raíz: es el archivo que abre la vista previa.')
    for p, t in html.items():
        h = _Html()
        try: h.feed(t); h.close()
        except Exception: add(MEDIUM, p, 'El HTML no se pudo analizar; revisa etiquetas mal cerradas.'); continue
        all_ids.update(h.ids)
        dup = sorted({i for i in h.ids if h.ids.count(i) > 1})
        if dup: add(MEDIUM, p, 'ids repetidos: ' + ', '.join(dup[:5]))
        for r in h.refs:
            if _norm(p, r) not in paths: add(SEVERE, p, f'Enlaza «{r}» pero ese archivo no existe en el proyecto.')
        for r in h.external: add(SEVERE, p, f'Carga un recurso externo ({r[:60]}): la vista previa lo bloquea.')
        if h.modules: add(MEDIUM, p, 'Usa type="module": no funciona al abrir index.html desde la vista previa.')
        if '<html' in t.lower() and 'lang=' not in t.lower()[:400]: add('baja', p, 'Falta el atributo lang en <html>.')
    for p, t in files.items():
        low = p.lower()
        if low.endswith(('.js', '.css')):
            err = balance(t, css=low.endswith('.css'))
            if err: add(MEDIUM, p, 'Posible error de sintaxis (revisar): ' + err)
        if low.endswith('.js'):
            for m in re.finditer(r"""getElementById\(\s*['"]([^'"]+)['"]\s*\)|querySelector(?:All)?\(\s*['"]#([A-Za-z][\w-]*)['"]""", t):
                i = m.group(1) or m.group(2)
                ref_ids.setdefault(i, p)
            if re.search(r'\beval\s*\(|new\s+Function\s*\(|document\.write\s*\(', t): add(MEDIUM, p, 'Usa eval, new Function o document.write: inseguro y bloqueado en la vista previa.')
            if re.search(r"""fetch\(\s*['"]https?://|XMLHttpRequest|importScripts|new\s+WebSocket""", t): add(SEVERE, p, 'Hace una petición de red: la vista previa no tiene red y fallará.')
    if html:
        for i, f in sorted(ref_ids.items()):
            if i not in all_ids: add(SEVERE, f, f'El código busca el id «{i}» pero ningún HTML lo define (error en tiempo de ejecución).')
    return out

def blocking(findings): return [f for f in findings if f['severity'] in (SEVERE, MEDIUM)]
