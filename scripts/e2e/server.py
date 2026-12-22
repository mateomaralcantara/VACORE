"""Start VACORE Studio with a scripted fake model, for browser end-to-end checks only."""
import json, os, sys, tempfile
from pathlib import Path

repo = sys.argv[1]; port = int(sys.argv[2]); work = Path(tempfile.mkdtemp(prefix='vacore-e2e-'))
os.environ['VACORE_PROJECTS_DIR'] = str(work / 'proyectos')
sys.path.insert(0, repo)
from vacore import server as srv_mod
from vacore.core import Store
from vacore.engine import Engine
from vacore.pipeline import Pipeline
from vacore.providers import ProviderError, COMPAT

INDEX = '''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Propinas</title><link rel="stylesheet" href="style.css"></head>
<body><main><h1>Calculadora de propinas</h1>
<label>Total <input id="total" type="number" value="50"></label>
<label>Propina % <input id="pct" type="number" value="10"></label>
<p class="res">Propina: <strong id="propina">—</strong></p>
<p class="res">Total a pagar: <strong id="pagar">—</strong></p></main>
<script src="app.js"></script></body></html>'''
CSS = 'body{font-family:system-ui;background:#f4f7fb;margin:0}main{max-width:360px;margin:40px auto;background:#fff;padding:24px;border-radius:12px;box-shadow:0 4px 20px #0001}label{display:block;margin:10px 0}input{width:100%;padding:8px;font-size:16px}.res{font-size:18px}strong{color:#1b6ef3}'
APP_BUG = '''// Calcula la propina cada vez que cambian los campos.
function actualizar() {
  const total = Number(document.getElementById('total').value);
  const pct = Number(document.getElementById('pct').value);
  const propina = total * pct / 100;
  document.getElementById('propina').textContent = propina.toFixed(2);
  document.getElementById('pagar').textContent = (total + propina).toFixed(2);
}
document.getElementById('total').addEventListener('input', actualizar);
document.getElementById('pct').addEventListener('input', actualizar);
fetch('https://example.com/tasas').catch(() => console.warn('Sin conexión externa'));
actualizr();
'''
APP_FIXED = APP_BUG.replace("fetch('https://example.com/tasas').catch(() => console.warn('Sin conexión externa'));\n", '').replace('actualizr();', 'actualizar();')

APP_P_BUG = APP_FIXED.replace('total * pct / 100', 'total * pct / 10')   # real logic bug: tip is 10x too big
PIPE_CALLS = []

def pipeline_role(role, data):
    """Scripted answers for the complete process. The tests below run for real, in the browser, against this code."""
    PIPE_CALLS.append(role)
    lesson = {'summary': 'La app calcula la propina y el total al escribir.', 'steps': [{'path': 'app.js', 'what': 'Calcula con los valores de los campos.', 'why': 'Así el resultado se actualiza solo.'}],
              'concepts': [{'name': 'Evento input', 'explanation': 'Se dispara cada vez que escribes en un campo.'}], 'check_question': '¿Qué pasa si el porcentaje es 0?'}
    if role == 'ejercicios':
        snip = "document.getElementById('total').addEventListener('input', actualizar);"
        return {'exercises': [{'concept': 'eventos', 'file': 'app.js', 'question': f'¿Cuándo se ejecuta actualizar() en la pregunta {i}?', 'snippet': snip,
                               'options': ['Cada vez que escribes en el campo total', 'Solo al cargar la página', 'Nunca'], 'answer': 0, 'explanation': 'El evento input se dispara con cada tecla.'} for i in range(3 if data.get('cantidad', 5) <= 5 else data['cantidad'])]}
    if role == 'producto':
        return {'title': 'Calculadora de propinas', 'summary': 'Calcula la propina y el total a pagar.', 'features': ['Campo de total', 'Campo de porcentaje'], 'assumptions': ['Moneda sin símbolo'],
                'criteria': [{'text': 'Con total 80 y 15% la propina es 12.00', 'check': 'auto'}, {'text': 'Con total 80 y 15% el total a pagar es 92.00', 'check': 'auto'}, {'text': 'Se ve limpia y legible', 'check': 'manual'}]}
    if role == 'arquitecto':
        return {'files': [{'path': 'index.html', 'purpose': 'estructura'}, {'path': 'style.css', 'purpose': 'estilos'}, {'path': 'app.js', 'purpose': 'lógica'}],
                'steps': [{'title': 'Estructura y estilos', 'files': ['index.html', 'style.css'], 'covers': ['C3']}, {'title': 'Lógica del cálculo', 'files': ['app.js'], 'covers': ['C1', 'C2']}], 'risks': ['Campos vacíos']}
    if role == 'constructor':
        if data['paso_actual']['id'] == 'S1': return {'answer': 'Estructura lista.', 'plan': [], 'changes': [{'path': 'index.html', 'content': INDEX}, {'path': 'style.css', 'content': CSS}], 'lesson': lesson}
        return {'answer': 'Lógica lista.', 'plan': [], 'changes': [{'path': 'app.js', 'content': APP_P_BUG}], 'lesson': lesson}
    if role == 'probador':
        t = lambda c, name, sel, val: {'criterion': c, 'name': name, 'steps': [{'do': 'type', 'sel': '#total', 'value': '80'}, {'do': 'type', 'sel': '#pct', 'value': '15'}, {'do': 'expect_text', 'sel': sel, 'value': val}]}
        return {'tests': [t('C1', 'propina de 80 al 15%', '#propina', '12.00'), t('C2', 'total a pagar', '#pagar', '92.00')]}
    if role == 'revisor': return {'verdict': 'aprobado', 'findings': [{'severity': 'baja', 'file': 'style.css', 'problem': 'El contraste del texto secundario podría ser mayor.'}]}
    if role == 'corrector':
        return {'answer': 'F1: la propina salía 10 veces mayor; dividía entre 10 en vez de 100. Corregido.', 'plan': ['Dividir entre 100'], 'changes': [{'path': 'app.js', 'content': APP_FIXED}], 'lesson': lesson}
    if role == 'pulido': return {'answer': 'Nada seguro que mejorar.', 'plan': [], 'changes': []}
    return {'answer': 'README listo.', 'plan': [], 'changes': [{'path': 'README.md', 'content': '# Calculadora de propinas\nAbre index.html en el navegador.\n'}], 'lesson': lesson}

def fake(provider, model, messages, consent, raw=False):
    if '[ROL:' in messages[0]['content']:
        return pipeline_role(messages[0]['content'].split('[ROL:')[1].split(']')[0], json.loads(messages[1]['content'])), {'input_tokens': 500, 'output_tokens': 300, 'cost_usd': None}
    if provider == 'groq':  # simulated rate limit, to exercise the automatic fallback
        raise ProviderError('Proveedor respondió HTTP 429 (límite de uso alcanzado).', 429)
    data = json.loads(messages[1]['content'])
    mode_builder = 'desde cero' in messages[0]['content']
    if data.get('selection'):
        return {'answer': 'Te explico el fragmento seleccionado.', 'plan': [], 'changes': [],
                'lesson': {'summary': 'Seleccionaste: ' + data['selection']['text'][:40],
                           'steps': [{'path': data['selection']['path'], 'what': 'addEventListener conecta un evento con una función.', 'why': 'Así el resultado se recalcula al escribir.'}],
                           'concepts': [{'name': 'Evento', 'explanation': 'Algo que ocurre en la página, como escribir en un campo.'}],
                           'check_question': '¿Qué pasaría si quitas la línea addEventListener?'}}, {'input_tokens': 300, 'output_tokens': 120, 'cost_usd': None}
    if data.get('runtime_errors'):
        return {'answer': f"Recibí {len(data['runtime_errors'])} error(es) de la vista previa y los corregí.", 'plan': ['Corregir el nombre de la función', 'Quitar la llamada externa'],
                'changes': [{'path': 'app.js', 'content': APP_FIXED}],
                'lesson': {'summary': 'El error era un nombre mal escrito: actualizr en vez de actualizar.',
                           'steps': [{'path': 'app.js', 'what': 'Se corrigió la llamada a actualizar().', 'why': 'JavaScript no encuentra funciones con nombres mal escritos (ReferenceError).'}],
                           'concepts': [{'name': 'ReferenceError', 'explanation': 'Error que aparece cuando usas un nombre que no existe.'}],
                           'check_question': '¿Por qué el navegador dijo que actualizr no está definida?'}}, {'input_tokens': 900, 'output_tokens': 400, 'cost_usd': None}
    if mode_builder:
        return {'answer': 'Creé una calculadora de propinas con tres archivos.', 'plan': ['Estructura en index.html', 'Estilos en style.css', 'Lógica en app.js'],
                'changes': [{'path': 'index.html', 'content': INDEX}, {'path': 'style.css', 'content': CSS}, {'path': 'app.js', 'content': APP_BUG}],
                'lesson': {'summary': 'La página tiene dos campos y muestra la propina y el total.',
                           'steps': [{'path': 'index.html', 'what': 'Define los campos y dónde se muestra el resultado.', 'why': 'HTML describe la estructura de la página.'},
                                     {'path': 'app.js', 'what': 'Calcula la propina al escribir.', 'why': 'JavaScript reacciona a lo que hace el usuario.'}],
                           'concepts': [{'name': 'DOM', 'explanation': 'La página vista como un árbol de elementos que JavaScript puede leer y cambiar.'}],
                           'check_question': '¿Qué archivo cambiarías para poner los números en verde?'}}, {'input_tokens': 700, 'output_tokens': 1500, 'cost_usd': None}
    return {'answer': 'Sin cambios.', 'plan': [], 'changes': []}, {}

MODELS = {'ollama': {'available': True, 'models': ['qwen2.5-coder:3b']}, 'openai': {'available': False, 'model': '', 'paid': True},
          'anthropic': {'available': False, 'model': 'claude-opus-5-5', 'sdk_installed': False, 'paid': True},
          'compat': {pid: {'label': pid, 'available': pid == 'groq', 'models': ['llama-fake'] if pid == 'groq' else [], 'strengths': {'llama-fake': 2},
                           'configured_models': [], 'class': COMPAT[pid]['cls'], 'missing': [] if pid == 'groq' else [COMPAT[pid]['key']], 'note': ''} for pid in COMPAT},
          'paid_locked': False}
srv_mod.models = lambda: MODELS
server = srv_mod.Server(port, Store(work / 'state.sqlite3'))
server.engine = Engine(server.store, fake, lambda: MODELS)
server.pipeline = Pipeline(server.engine)
from vacore.practice import Practice
server.practice = Practice(server.engine)
# Agente externo de mentira: un script que añade un comentario a app.js dentro de la copia.
import stat, sys as _sys, tempfile as _tf
from vacore import extagents
from vacore.extagents import ExternalAgents
_fake = os.path.join(_tf.mkdtemp(prefix='vacore-e2e-agent-'), 'claude-falso')
open(_fake, 'w').write('#!' + _sys.executable + '\nimport sys\nopen("app.js", "a", encoding="utf-8").write("// comentario del agente externo\\n")\nprint("Listo: añadí un comentario.")\n')
os.chmod(_fake, os.stat(_fake).st_mode | stat.S_IEXEC)
extagents.AGENTS['claude']['bin'] = _fake
server.extagents = ExternalAgents(server.engine)
print('ready', flush=True)
server.serve_forever()
