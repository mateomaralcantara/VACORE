"""Registry of remote providers that speak the OpenAI chat-completions protocol.

Base URLs are fixed here on purpose: a configurable URL could send an API key to any host.
Model ids change often, so they are never hard-coded: the user lists them in VACORE_<ID>_MODELS.
No function here reads or returns a key value; they only check that one is set.
"""
import os
from .core import VacoreError

class ProviderError(VacoreError):
    """A provider call failed. `code` is the HTTP status, or 0 when there was no HTTP answer."""
    def __init__(self, message, code=0):
        super().__init__(message); self.code = code

# cls 'free' = free tier with limits (needs VACORE_ALLOW_REMOTE); 'paid' also needs VACORE_ALLOW_PAID.
# strength is an assumption (1 weak, 2 good, 3 strong), not a measurement: override per model with "name@2".
COMPAT = {
    'groq':       {'label': 'Groq',       'base': 'https://api.groq.com/openai/v1',                          'key': 'GROQ_API_KEY',       'cls': 'free', 'strength': 2, 'cost': 1,
                   'note': 'Plan gratis con límites; al pasarte devuelve error 429.'},
    'gemini':     {'label': 'Gemini',     'base': 'https://generativelanguage.googleapis.com/v1beta/openai', 'key': 'GEMINI_API_KEY',     'cls': 'free', 'strength': 2, 'cost': 1, 'max_out': 32768,
                   'note': 'Plan gratis con límites: Google puede usar tus datos. Si tu proyecto tiene facturación, puede cobrar.'},
    'openrouter': {'label': 'OpenRouter', 'base': 'https://openrouter.ai/api/v1',                            'key': 'OPENROUTER_API_KEY', 'cls': 'free', 'strength': 2, 'cost': 1,
                   'note': 'Los modelos que terminan en :free son gratis; los demás cobran y exigen VACORE_ALLOW_PAID.'},
    'mistral':    {'label': 'Mistral',    'base': 'https://api.mistral.ai/v1',                               'key': 'MISTRAL_API_KEY',    'cls': 'free', 'strength': 2, 'cost': 1,
                   'note': 'Plan gratis (Experiment): las peticiones pueden usarse para entrenar modelos.'},
    'deepseek':   {'label': 'DeepSeek',   'base': 'https://api.deepseek.com',                                'key': 'DEEPSEEK_API_KEY',   'cls': 'paid', 'strength': 3, 'cost': 2,
                   'note': 'De pago y barato. Los precios cambian: revísalos en su página oficial.'},
    'cerebras':   {'label': 'Cerebras',   'base': 'https://api.cerebras.ai/v1',                              'key': 'CEREBRAS_API_KEY',   'cls': 'paid', 'strength': 2, 'cost': 2,
                   'note': 'Solo créditos de prueba únicos; después es de pago.'},
}
# Providers with their own adapter that also take part in automatic routing.
OWN = {'openai': {'label': 'OpenAI', 'strength': 3, 'cost': 3}, 'anthropic': {'label': 'Claude', 'strength': 3, 'cost': 3}}
REMOTE_IDS = tuple(COMPAT) + tuple(OWN)

def allow_remote(): return os.environ.get('VACORE_ALLOW_REMOTE') == '1'
def allow_paid(): return allow_remote() and os.environ.get('VACORE_ALLOW_PAID') == '1'

def parse_models(value, default_strength):
    """'a@3,b' -> [('a', 3), ('b', default)]. Invalid entries are ignored."""
    out = []
    for item in (value or '').split(','):
        name, _, s = item.strip().partition('@')
        name = name.strip()
        if not name or len(name) > 160 or ' ' in name: continue
        try: strength = min(3, max(1, int(s))) if s else default_strength
        except ValueError: strength = default_strength
        if name not in [n for n, _ in out]: out.append((name, strength))
    return out

def configured_models(pid):
    return parse_models(os.environ.get(f'VACORE_{pid.upper()}_MODELS'), COMPAT[pid]['strength'])

def model_class(pid, model):
    """'free' or 'paid' for this exact model. OpenRouter is free only for ids ending in :free."""
    if pid == 'openrouter': return 'free' if model.endswith(':free') else 'paid'
    return COMPAT[pid]['cls']

def missing(pid, model=None):
    """Names of the settings still missing (never a value). Empty list = usable."""
    cfg = COMPAT[pid]; out = []
    if not allow_remote(): out.append('VACORE_ALLOW_REMOTE=1')
    if not os.environ.get(cfg['key']): out.append(cfg['key'])
    if not configured_models(pid): out.append(f'VACORE_{pid.upper()}_MODELS')
    if model is not None and model_class(pid, model) == 'paid' and not allow_paid(): out.append('VACORE_ALLOW_PAID=1')
    return out

def status(pid):
    """Public status of one compat provider for the UI. Contains no key."""
    cfg = COMPAT[pid]; models = configured_models(pid)
    usable = [(n, s) for n, s in models if not missing(pid, n)]
    return {'label': cfg['label'], 'available': bool(usable), 'models': [n for n, _ in usable], 'strengths': {n: s for n, s in usable},
            'configured_models': [n for n, _ in models], 'class': cfg['cls'], 'missing': missing(pid), 'note': cfg['note']}

def check(pid, model, consent):
    """Raise a clear Spanish error unless this exact call is allowed."""
    if pid not in COMPAT: raise VacoreError('Proveedor no admitido.')
    if consent is not True: raise VacoreError(f"{COMPAT[pid]['label']} requiere tu autorización explícita en esta ejecución.")
    if model not in [n for n, _ in configured_models(pid)]: raise VacoreError(f'Modelo no autorizado para {COMPAT[pid]["label"]}. Lístalo en VACORE_{pid.upper()}_MODELS.')
    gaps = missing(pid, model)
    if gaps: raise VacoreError(f"{COMPAT[pid]['label']} bloqueado. Falta configurar: " + ', '.join(gaps) + '.')
