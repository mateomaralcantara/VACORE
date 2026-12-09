"""Benchmark of the complete process on reference projects.

Runs each reference project through the pipeline with static verification (no browser), auto-approving every
checkpoint, and reports what it cost and where it got stuck. Use it to compare models and prompt changes with data.

  python scripts/bench.py --provider ollama --model qwen2.5-coder:3b
  python scripts/bench.py --provider auto --allow groq,gemini --priority ahorro --only calculadora

Real providers need their keys in .env and --consent (it sends the reference prompts to the cloud and may cost money).
Static verification cannot prove the app works: "criterios comprobados" will be 0 here. The browser run is the real test.
"""
import argparse, json, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CASES = {
    'calculadora': 'Una calculadora de propinas: campo para el total de la cuenta, campo para el porcentaje y el resultado (propina y total a pagar) en grande.',
    'tareas': 'Una lista de tareas: añadir, marcar como hecha y eliminar tareas, con un contador de pendientes. Debe recordar las tareas al recargar.',
    'conversor': 'Un conversor de unidades de longitud (metros, kilómetros, millas, pies) con dos campos y selectores que convierten al escribir.',
    'landing': 'Una página de aterrizaje para una cafetería: encabezado, carta con tres productos y precios, horario y un formulario de contacto con validación.',
    'memoria': 'Un juego de memoria con 8 pares de cartas con emojis: voltear dos cartas, contar los intentos y mostrar un mensaje al ganar, con botón de reiniciar.',
}

def run_case(pipeline, store, name, objective, opts):
    root = Path(tempfile.mkdtemp(prefix='vacore-bench-', dir=opts.get('dir'))) / name; root.mkdir(parents=True)
    proj = store.add_project(name, root); started = time.monotonic(); notes = []
    body = {'objective': objective, 'autonomy': 'auto', 'verify': 'static', 'provider': opts['provider'], 'model': opts.get('model', ''), 'consent': opts.get('consent', False),
            'auto_providers': opts.get('allow', []), 'priority': opts.get('priority', 'ahorro'), 'max_calls': opts.get('max_calls', 40), 'max_fix_rounds': opts.get('rounds', 3)}
    id = pipeline.start(proj['id'], body); v = None
    for _ in range(opts.get('max_steps', 60)):
        pipeline.wait(id, opts.get('timeout', 1800)); v = pipeline.view(id)
        if v['status'] != 'waiting': break
        w = v['waiting_for']
        if w.startswith('approve_'): pipeline.approve(id, {'confirm': True})
        elif w == 'final_accept': break
        else: notes.append('detenido en ' + w); break
    s = {'caso': name, 'estado': v['status'] if v['waiting_for'] != 'final_accept' else 'llegó a aceptación', 'etapa': v['stage'], 'espera': v['waiting_for'], 'llamadas': v['usage']['calls'],
         'rondas_corrector': v['fix_round'], 'revisiones': v['review_round'], 'tokens': v['usage']['input_tokens'] + v['usage']['output_tokens'], 'segundos': round(time.monotonic() - started),
         'archivos': len([p for p in root.rglob('*') if p.is_file()]), 'fallos_estaticos_finales': len([f for f in v['static'] if f['severity'] != 'baja']), 'modelos': v['models'], 'error': v['error'], 'notas': notes}
    return s

def run(engine, cases, **opts):
    from vacore.pipeline import Pipeline
    pipeline = Pipeline(engine); return [run_case(pipeline, engine.store, n, o, opts) for n, o in cases.items()]

def table(rows):
    cols = ['caso', 'estado', 'etapa', 'llamadas', 'rondas_corrector', 'revisiones', 'tokens', 'segundos', 'archivos', 'fallos_estaticos_finales']
    out = ['  '.join(c.ljust(12) for c in cols)]
    for r in rows: out.append('  '.join(str(r[c]).ljust(12) for c in cols))
    ok = sum(1 for r in rows if r['estado'] == 'llegó a aceptación' and not r['fallos_estaticos_finales'])
    out.append(f'\n{ok} de {len(rows)} casos llegaron a aceptación sin fallos estáticos. Llamadas totales: {sum(r["llamadas"] for r in rows)}; tokens: {sum(r["tokens"] for r in rows)}.')
    for r in rows:
        if r['error'] or r['notas']: out.append(f"  {r['caso']}: {r['error'] or ''} {' '.join(r['notas'])}")
    return '\n'.join(out)

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--provider', default='ollama'); ap.add_argument('--model', default=''); ap.add_argument('--allow', default=''); ap.add_argument('--priority', default='ahorro')
    ap.add_argument('--consent', action='store_true', help='Autoriza enviar los prompts de referencia a la nube'); ap.add_argument('--only', default=''); ap.add_argument('--json', default='')
    ap.add_argument('--max-calls', type=int, default=40); ap.add_argument('--rounds', type=int, default=3)
    a = ap.parse_args(argv)
    from vacore import envfile
    envfile.load(Path(__file__).resolve().parent.parent / '.env')
    from vacore.core import Store
    from vacore.engine import Engine
    cases = {k: v for k, v in CASES.items() if not a.only or k in a.only.split(',')}
    if not cases: sys.exit('Casos disponibles: ' + ', '.join(CASES))
    store = Store(Path(tempfile.mkdtemp(prefix='vacore-bench-db-')) / 'state.sqlite3')
    rows = run(Engine(store), cases, provider=a.provider, model=a.model, consent=a.consent, allow=[x for x in a.allow.split(',') if x], priority=a.priority, max_calls=a.max_calls, rounds=a.rounds)
    print(table(rows))
    if a.json: Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')

if __name__ == '__main__': main()
