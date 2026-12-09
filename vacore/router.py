"""Task classifier and provider router. Pure functions: no network, no keys, easy to test.

The router never widens permissions. It only chooses among providers the user allowed for this run
(and always Ollama). Rules and thresholds are initial guesses, not calibrated on measured results.
"""
import re
from . import providers as P

EDIT_MODES = ('builder', 'coder', 'debug')
HARD_WORDS = ('arquitectura', 'refactor', 'seguridad', 'autenticaci', 'base de datos', 'sql', 'api', 'optimiz', 'migra',
              'algoritmo', 'concurren', 'rendimiento', 'framework', 'backend', 'servidor')
MAX_ATTEMPTS = 4
COST_LABEL = {0: 'local', 1: 'gratis con límites', 2: 'de pago barato', 3: 'de pago'}

def ollama_strength(name):
    """Rough size heuristic from the model tag: 3b -> 1, 7b -> 2, 32b -> 3. Unknown size counts as small."""
    m = re.search(r'(\d+(?:\.\d+)?)\s*b\b', name.lower())
    if not m: return 1
    size = float(m.group(1))
    return 1 if size <= 4 else 2 if size <= 14 else 3

def classify(mode, objective, ctx_bytes, n_errors=0, has_selection=False):
    """Difficulty 1 (light) to 3 (heavy), with the reasons, so the user can see why."""
    obj = (objective or '').lower(); reasons = []
    if mode == 'tutor':
        tier = 1; reasons.append('explicar es una tarea ligera')
    elif mode in ('architect', 'review'):
        tier = 2; reasons.append('analizar o revisar pide más razonamiento')
    else:
        tier = 1; reasons.append('cambio de código acotado')
    if mode in EDIT_MODES:
        if len(obj) > 400: tier += 1; reasons.append('objetivo largo')
        hard = [w for w in HARD_WORDS if w in obj]
        if hard: tier += 1; reasons.append('tema avanzado: ' + hard[0])
    if ctx_bytes > 16_000: tier += 1; reasons.append('mucho contexto')
    if n_errors >= 5: tier += 1; reasons.append('muchos errores a la vez')
    if has_selection and mode == 'tutor': tier = 1; reasons = ['explicar una selección es ligero']
    return {'tier': min(tier, 3), 'reasons': reasons}

def cooldown_seconds(error):
    """How long to skip a provider after a failure. Bad output from a model does not pause the provider."""
    code = getattr(error, 'code', None)
    if code is None: return 0
    if code == 429: return 60
    if code in (401, 403): return 600
    if code in (400, 404): return 300
    return 30  # 5xx and network errors

def _providers(models):
    """Yield (provider, [(model, strength, cost)], reason_if_unavailable) from the model/status dict."""
    o = models.get('ollama') or {}
    yield 'ollama', [(n, ollama_strength(n), 0) for n in o.get('models', [])], ('Ollama no responde' if not o.get('available') else None)
    for pid in P.COMPAT:
        s = (models.get('compat') or {}).get(pid) or {}
        items = [(n, s.get('strengths', {}).get(n, P.COMPAT[pid]['strength']), 1 if P.model_class(pid, n) == 'free' else P.COMPAT[pid]['cost']) for n in s.get('models', [])]
        yield pid, items, (None if s.get('available') else 'falta configurar: ' + ', '.join(s.get('missing') or ['modelos']))
    for pid, extra in P.OWN.items():
        s = models.get(pid) or {}
        name = s.get('model') or ''
        yield pid, ([(name, extra['strength'], extra['cost'])] if s.get('available') and name else []), (None if s.get('available') else 'bloqueado o sin configurar')

def plan(models, mode, objective, ctx_bytes, n_errors=0, has_selection=False, allow=(), consent=False,
         priority='ahorro', cooldown=None, now=0.0, tier=None, avoid=()):
    """`tier` forces the difficulty (the pipeline knows the role). `avoid` only moves those providers later: a reviewer
    prefers a different provider than the builder, but still uses the same one if nothing else is allowed."""
    cls = classify(mode, objective, ctx_bytes, n_errors, has_selection)
    if tier: cls = {'tier': max(1, min(3, int(tier))), 'reasons': [f'el rol de esta etapa pide nivel {int(tier)}']}
    tier = cls['tier']; avoid = set(avoid)
    cooldown = cooldown or {}; allow = set(allow); excluded = []; picks = []
    for order, (pid, items, unavailable) in enumerate(_providers(models)):
        remote = pid != 'ollama'
        if remote and pid not in allow: continue  # not allowed for this run: not even listed
        if remote and not consent: excluded.append({'provider': pid, 'reason': 'sin tu autorización'}); continue
        if unavailable or not items: excluded.append({'provider': pid, 'reason': unavailable or 'sin modelos'}); continue
        if cooldown.get(pid, 0) > now: excluded.append({'provider': pid, 'reason': 'en pausa tras un fallo reciente'}); continue
        enough = sorted([i for i in items if i[1] >= tier], key=lambda i: (i[2], i[1]))
        model, strength, cost = enough[0] if enough else max(items, key=lambda i: (i[1], -i[2]))
        picks.append({'provider': pid, 'model': model, 'strength': strength, 'cost': cost, 'remote': remote, 'order': order})
    ok = [p for p in picks if p['strength'] >= tier]; rest = [p for p in picks if p['strength'] < tier]
    base = (lambda p: (-p['strength'], p['cost'], p['order'])) if priority == 'calidad' else (lambda p: (p['cost'], p['strength'], p['order']))
    ok.sort(key=lambda p: (p['provider'] in avoid,) + base(p))
    rest.sort(key=lambda p: (-p['strength'], p['cost'], p['order']))
    chain = (ok + rest)[:MAX_ATTEMPTS]
    for p in chain: p['why'] = f"{COST_LABEL[p['cost']]}, nivel {p['strength']} (la tarea pide {tier})"
    return {'tier': tier, 'reasons': cls['reasons'], 'chain': chain, 'excluded': excluded,
            'degraded': bool(chain) and chain[0]['strength'] < tier, 'priority': priority}
