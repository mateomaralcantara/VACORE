"""Diagnóstico de proveedores: `python start.py --check` (sin red) o `--check --live` (con red).

Nunca imprime una clave: solo si existe. `--live` hace una petición GET a la lista de modelos de cada
proveedor configurado; esa petición no consume tokens ni cuesta dinero, y no envía tu código.
"""
import os
from . import providers as P
from .engine import request_json, models as local_models, claude_model, anthropic_sdk

OPENAI_BASE = 'https://api.openai.com/v1'
ANTHROPIC_BASE = 'https://api.anthropic.com/v1'

def _ids(data):
    out = set()
    for m in (data.get('data') or data.get('models') or []) if isinstance(data, dict) else []:
        if isinstance(m, dict) and isinstance(m.get('id') or m.get('name'), str):
            i = m.get('id') or m.get('name'); out.add(i[7:] if i.startswith('models/') else i)
    return out

def _live(url, headers, wanted):
    """Return (ok, text, ids). `wanted` are the configured model ids to look for in the provider list."""
    try: ids = _ids(request_json(url, headers=headers, timeout=15))
    except P.ProviderError as e:
        extra = ' La clave parece inválida o sin permiso.' if e.code in (400, 401, 403) else ''
        return False, str(e) + extra, []
    if not ids: return True, 'clave aceptada, pero la lista de modelos vino vacía o en otro formato', []
    found = [m for m in wanted if m in ids]; lost = [m for m in wanted if m not in ids]
    text = 'clave aceptada'
    if found: text += '; modelos confirmados: ' + ', '.join(found)
    if lost: text += '; NO aparecen en su lista (revisa el ID exacto): ' + ', '.join(lost)
    return not lost, text, sorted(ids)

def rows(live=False):
    out = []
    remote, paid = P.allow_remote(), P.allow_paid()
    for pid, cfg in P.COMPAT.items():
        models = P.configured_models(pid); gaps = P.missing(pid)
        if not paid and (cfg['cls'] == 'paid' or any(P.model_class(pid, n) == 'paid' for n, _ in models)): gaps.append('VACORE_ALLOW_PAID=1')
        row = {'id': pid, 'label': cfg['label'], 'gaps': gaps, 'models': [n for n, _ in models], 'live': None}
        if live and remote and os.environ.get(cfg['key']):
            row['live'] = _live(cfg['base'] + '/models', {'Authorization': 'Bearer ' + os.environ[cfg['key']]}, row['models'])
        out.append(row)
    gaps = [] if remote else ['VACORE_ALLOW_REMOTE=1']
    if not paid: gaps.append('VACORE_ALLOW_PAID=1')
    model = os.environ.get('VACORE_OPENAI_MODEL', '')
    if not os.environ.get('OPENAI_API_KEY'): gaps.append('OPENAI_API_KEY')
    if not model: gaps.append('VACORE_OPENAI_MODEL')
    row = {'id': 'openai', 'label': 'OpenAI', 'gaps': gaps, 'models': [model] if model else [], 'live': None}
    if live and remote and os.environ.get('OPENAI_API_KEY'):
        row['live'] = _live(OPENAI_BASE + '/models', {'Authorization': 'Bearer ' + os.environ['OPENAI_API_KEY']}, row['models'])
    out.append(row)
    gaps = [] if remote else ['VACORE_ALLOW_REMOTE=1']
    if not paid: gaps.append('VACORE_ALLOW_PAID=1')
    if anthropic_sdk() is None: gaps.append('SDK: python -m pip install anthropic (dentro de tu .venv)')
    if not os.environ.get('ANTHROPIC_API_KEY'): gaps.append('ANTHROPIC_API_KEY (o una sesión iniciada con `ant auth login`)')
    row = {'id': 'anthropic', 'label': 'Claude', 'gaps': gaps, 'models': [claude_model()], 'live': None}
    if ',' in claude_model(): row['gaps'] = gaps + ['VACORE_ANTHROPIC_MODEL admite UN solo modelo (ahora tiene varios separados por coma)']
    if live and remote and os.environ.get('ANTHROPIC_API_KEY'):
        row['live'] = _live(ANTHROPIC_BASE + '/models', {'x-api-key': os.environ['ANTHROPIC_API_KEY'], 'anthropic-version': '2023-06-01'}, row['models'])
    out.append(row)
    return out

SKIP = ('embed', 'whisper', 'tts', 'guard', 'imagen', 'veo', 'audio', 'transcribe', 'moderation', 'ocr', 'rerank', 'image', 'dall-e', 'sora', 'realtime')

def _chat_ids(pid, ids):
    out = [i for i in ids if not any(w in i.lower() for w in SKIP)]
    return [i for i in out if i.endswith(':free')] if pid == 'openrouter' else out

def report(live=False, listing=False):
    lines = ['Diagnóstico de proveedores' + (' (con red)' if live else ' (sin red; añade --live para probar las claves)'), '']
    local = local_models()['ollama']
    if local['available']: lines.append('[OK]    Ollama (local): ' + (', '.join(local['models']) or 'activo, sin modelos descargados'))
    else: lines.append('[FALTA] Ollama (local): no responde. Abre la app de Ollama.')
    ready = 0; data = rows(live)
    for r in data:
        label = r['label'].ljust(10); models = ', '.join(r['models']) or '-'
        if r['gaps']: lines.append(f"[FALTA] {label} falta: " + '; '.join(r['gaps']))
        elif r['live'] is None: ready += 1; lines.append(f"[OK]    {label} configurado. Modelos: {models}")
        elif r['live'][0]: ready += 1; lines.append(f"[OK]    {label} {r['live'][1]}")
        else: lines.append(f"[AVISO] {label} {r['live'][1]}")
        if listing and r['live'] and r['live'][2]:
            ids = _chat_ids(r['id'], r['live'][2]); shown = ids[:60]
            lines.append(f"        IDs disponibles ({len(ids)}" + (', solo los :free' if r['id'] == 'openrouter' else ', sin embeddings, audio ni imágenes') + '): ' + ', '.join(shown) + (' ...' if len(ids) > 60 else ''))
    lines += ['', f'{ready} de {len(data)} proveedores en la nube listos' + ('.' if live else ' (según el .env; sin probar las claves).')]
    if live and not P.allow_remote(): lines.append('Con VACORE_ALLOW_REMOTE sin activar no se prueba ninguna clave en la red.')
    return '\n'.join(lines)
