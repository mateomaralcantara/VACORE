"""Optional `.env` file for VACORE's own settings (never for project files).

Rules, all deliberate:
- The file is always `<carpeta de VACORE>/.env`; there is no setting that points elsewhere.
- Only known names are accepted (VACORE_*, and the provider key names). Anything else, such as PATH,
  PYTHONPATH or proxy variables, is ignored so a `.env` cannot change how Python or the network behave.
- A variable already set in the real environment wins over the file.
- Values are never printed, logged or returned: only names.
- VACORE only reads this file. It never writes it.
"""
import os, re
from pathlib import Path

KEY_NAMES = ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GROQ_API_KEY', 'GEMINI_API_KEY', 'OPENROUTER_API_KEY',
             'MISTRAL_API_KEY', 'DEEPSEEK_API_KEY', 'CEREBRAS_API_KEY')
MAX_BYTES = 64_000
NAME = re.compile(r'^[A-Z][A-Z0-9_]{0,63}$')

def allowed(name):
    return bool(NAME.match(name)) and (name.startswith('VACORE_') or name in KEY_NAMES)

def parse(text):
    """Return ([(name, value)], [ignored names]). Understands comments, `export`, quotes and blank lines."""
    pairs, ignored = [], []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'): continue
        if line.startswith('export '): line = line[7:].lstrip()
        name, sep, value = line.partition('=')
        name, value = name.strip(), value.strip()
        if not sep: continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'': value = value[1:-1]
        elif ' #' in value: value = value.split(' #', 1)[0].rstrip()  # trailing comment on an unquoted value
        if not allowed(name): ignored.append(name[:64]); continue
        if value: pairs.append((name, value))
    return pairs, ignored

def load(path):
    """Load the file into os.environ. Returns {'loaded': [...], 'ignored': [...], 'skipped': [...], 'problem': str|None}, names only."""
    result = {'loaded': [], 'ignored': [], 'skipped': [], 'problem': None}
    p = Path(path)
    if not p.exists(): return result
    if p.is_symlink() or not p.is_file(): result['problem'] = 'El archivo .env no es un archivo normal; se ignora.'; return result
    if p.stat().st_size > MAX_BYTES: result['problem'] = 'El archivo .env es demasiado grande; se ignora.'; return result
    try: text = p.read_text(encoding='utf-8-sig')  # Windows Notepad may add a BOM
    except (OSError, UnicodeDecodeError): result['problem'] = 'No se pudo leer .env como UTF-8; se ignora.'; return result
    pairs, result['ignored'] = parse(text)
    for name, value in pairs:
        if name in os.environ: result['skipped'].append(name); continue
        os.environ[name] = value; result['loaded'].append(name)
    return result

def describe(result):
    """One or two Spanish lines for the console. Names only."""
    lines = []
    if result['problem']: lines.append(result['problem'])
    if result['loaded']: lines.append('Configuración leída de .env: ' + ', '.join(result['loaded']))
    if result['skipped']: lines.append('Ya definidas en el entorno (se respetan): ' + ', '.join(result['skipped']))
    if result['ignored']: lines.append('Ignoradas en .env (nombre no permitido): ' + ', '.join(result['ignored']))
    return lines
