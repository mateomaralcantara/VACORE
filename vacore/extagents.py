"""Agentes de programación externos (Claude Code, Codex CLI, Gemini CLI, Aider, OpenCode) conectados a VACORE.

VACORE no sustituye a esos programas: los usa como motor y se queda con lo que ellos no hacen. El agente trabaja en una COPIA temporal
del proyecto, nunca en tu carpeta. Al terminar, el código compara la copia con el original y prepara lo que cambió como cambios
pendientes de revisión (los mismos que el resto de VACORE), con diferencias y botón de aceptar o descartar. Nada se aplica solo.

Qué protege:
- La copia solo lleva los archivos que VACORE ya considera seguros (sin .env, claves, .git, bases de datos ni binarios).
- El agente arranca sin las claves de VACORE en su entorno (sí conserva tu sesión propia, que es lo que le da acceso a tu cuenta).
- La tarea se entrega en un archivo de la copia, no en la línea de comandos: nada que escribas pasa por el intérprete de órdenes.
- Archivos que el agente borre no se borran en tu proyecto: se avisa. Archivos de más de 96 KB o binarios no se importan: se avisa.
- Tiempo máximo y cancelación; una sola ejecución a la vez.
"""
import json, os, shutil, subprocess, tempfile, threading, time
from pathlib import Path
from .core import VacoreError, Workspace, MAX_FILE, digest

TASK_FILE = 'VACORE_TAREA.md'
FIXED_PROMPT = f'Lee el archivo {TASK_FILE} de esta carpeta y cumple la tarea que describe, editando los archivos de esta carpeta. No toques {TASK_FILE}. Al terminar, resume en pocas líneas qué cambiaste.'
MAX_COPY_BYTES, MAX_COPY_FILES, MAX_COPY_FILE = 30_000_000, 3000, 400_000
MAX_CHANGES = 40
DEFAULT_TIMEOUT, MIN_TIMEOUT, MAX_TIMEOUT = 600, 60, 1800
OUT_LIMIT = 4000

# args(prompt) -> lista de argumentos. «verified»: el programa instalado acepta esos parámetros (comprobado con su --help).
AGENTS = {
    'claude':   {'label': 'Claude Code', 'bin': 'claude',   'args': ['-p', '{prompt}', '--permission-mode', 'acceptEdits'], 'verified': True},
    'codex':    {'label': 'Codex CLI',   'bin': 'codex',    'args': ['exec', '--full-auto', '{prompt}'], 'verified': False},
    'gemini':   {'label': 'Gemini CLI',  'bin': 'gemini',   'args': ['--yolo', '-p', '{prompt}'], 'verified': False},
    'aider':    {'label': 'Aider',       'bin': 'aider',    'args': ['--message', '{prompt}', '--yes-always', '--no-auto-commits', '--no-check-update'], 'verified': False},
    'opencode': {'label': 'OpenCode',    'bin': 'opencode', 'args': ['run', '{prompt}'], 'verified': False},
}

def args_for(agent):
    """Parámetros del agente. Se pueden sustituir con VACORE_AGENT_<ID>_ARGS (lista JSON con «{prompt}»), por si el programa cambia sus opciones."""
    raw = os.environ.get(f'VACORE_AGENT_{agent.upper()}_ARGS')
    if raw:
        try: a = json.loads(raw)
        except ValueError: raise VacoreError(f'VACORE_AGENT_{agent.upper()}_ARGS no es una lista JSON válida.')
        if not isinstance(a, list) or not a or not all(isinstance(x, str) for x in a) or not any('{prompt}' in x for x in a): raise VacoreError(f'VACORE_AGENT_{agent.upper()}_ARGS debe ser una lista de textos que incluya «{{prompt}}».')
    else: a = AGENTS[agent]['args']
    return [x.replace('{prompt}', FIXED_PROMPT) for x in a]

def detect(which=shutil.which):
    return [{'id': k, 'label': v['label'], 'installed': which(v['bin']) is not None, 'verified': v['verified']} for k, v in AGENTS.items()]

def clean_env(env=None):
    """Entorno del agente sin las claves ni la configuración de VACORE."""
    env = dict(os.environ if env is None else env)
    for k in list(env):
        u = k.upper()
        if u.startswith('VACORE_') or u in ('GROQ_API_KEY', 'GEMINI_API_KEY', 'OPENROUTER_API_KEY', 'MISTRAL_API_KEY', 'DEEPSEEK_API_KEY', 'CEREBRAS_API_KEY'): del env[k]
    return env

def copy_project(w, dest):
    """Copia a `dest` solo lo que el Workspace considera seguro. Devuelve {ruta: hash} de lo copiado."""
    copied = {}; total = 0
    for base, dirs, files in os.walk(w.root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not (Path(base) / d).is_symlink())
        for f in sorted(files):
            p = Path(base) / f; rel = p.relative_to(w.root).as_posix()
            try: w.path(rel); size = p.stat().st_size
            except (VacoreError, OSError): continue
            if size > MAX_COPY_FILE: continue
            if len(copied) >= MAX_COPY_FILES or total + size > MAX_COPY_BYTES: raise VacoreError('El proyecto es demasiado grande para copiarlo al agente (máximo 3000 archivos o 30 MB de texto).')
            t = Path(dest) / rel; t.parent.mkdir(parents=True, exist_ok=True); raw = p.read_bytes(); t.write_bytes(raw); copied[rel] = digest(raw); total += size
    return copied

def collect(w, workdir, before):
    """Compara la copia con lo que se copió. Devuelve (propuestas, avisos)."""
    proposals, notes = [], []; seen = set()
    for base, dirs, files in os.walk(workdir, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(base) / d).is_symlink()]
        for f in sorted(files):
            p = Path(base) / f; rel = p.relative_to(workdir).as_posix()
            if rel == TASK_FILE: continue
            seen.add(rel)
            try: raw = p.read_bytes()
            except OSError: continue
            if before.get(rel) == digest(raw): continue
            try: w.path(rel, True)
            except VacoreError: notes.append(f'No se importó {rel}: tipo o nombre de archivo no permitido.'); continue
            if len(raw) > MAX_FILE or b'\x00' in raw: notes.append(f'No se importó {rel}: es binario o pasa de 96 KB.'); continue
            try: proposals.append({'path': rel, 'content': raw.decode('utf-8')})
            except UnicodeDecodeError: notes.append(f'No se importó {rel}: no es UTF-8.')
    notes += [f'El agente borró {r}, pero VACORE no borra nada: ese archivo sigue en tu proyecto.' for r in sorted(set(before) - seen)]
    return proposals, notes

class ExternalAgents:
    def __init__(self, engine): self.e = engine; self.s = engine.store

    def available(self): return detect()

    def start(self, pid, body):
        agent = body.get('agent'); goal = str(body.get('objective', '')).strip()
        if agent not in AGENTS: raise VacoreError('Agente desconocido.')
        if not goal or len(goal) > 6000: raise VacoreError('Escribe la tarea (máximo 6000 caracteres).')
        if body.get('consent') is not True: raise VacoreError(f"Marca la casilla: {AGENTS[agent]['label']} enviará una copia de tu código a su proveedor con tu propia sesión.")
        exe = shutil.which(AGENTS[agent]['bin'])
        if not exe: raise VacoreError(f"{AGENTS[agent]['label']} no está instalado en este equipo (no encuentro «{AGENTS[agent]['bin']}»).")
        timeout = body.get('timeout', DEFAULT_TIMEOUT); timeout = timeout if isinstance(timeout, int) and not isinstance(timeout, bool) else DEFAULT_TIMEOUT; timeout = max(MIN_TIMEOUT, min(MAX_TIMEOUT, timeout))
        argv = [exe, *args_for(agent)]
        w = Workspace(self.s.project(pid)['root'])
        if not self.e.slot.acquire(blocking=False): raise VacoreError('Hay una ejecución activa. Espera o cancélala.')
        try:
            run = self.s.create_run(pid, {'mode': 'builder', 'objective': f"[{AGENTS[agent]['label']}] {goal}", 'provider': 'agent:' + agent, 'model': '', 'consent': True, 'pipeline': {'id': None, 'stage': 'agent', 'role': agent}})
            self.s.state(run, 'running'); self.s.event(run, 'harness', f"agente externo / {AGENTS[agent]['label']} / copia temporal")
            threading.Thread(target=self._run, args=(run, w, goal, argv, agent, timeout), daemon=True).start()
        except Exception: self.e.slot.release(); raise
        return run

    def _run(self, run, w, goal, argv, agent, timeout):
        tmp = tempfile.mkdtemp(prefix='vacore-agent-')
        try:
            before = copy_project(w, tmp); (Path(tmp) / TASK_FILE).write_text(goal + '\n', encoding='utf-8')
            self.s.event(run, 'harness', f'{len(before)} archivo(s) copiados; el agente trabaja en la copia')
            proc = subprocess.Popen(argv, cwd=tmp, env=clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
            chunks = []; reader = threading.Thread(target=lambda: [chunks.append(l) for l in proc.stdout], daemon=True); reader.start()
            start = time.monotonic(); why = None
            while proc.poll() is None:
                if self.s.cancelled(run): why = 'cancelado'; break
                if time.monotonic() - start > timeout: why = 'tiempo'; break
                time.sleep(0.5)
            if why: proc.kill()
            proc.wait(timeout=10); reader.join(timeout=3); proc.stdout.close()
            text = ''.join(chunks).strip(); tail = text[-OUT_LIMIT:]
            if why == 'cancelado': return self.s.state(run, 'cancelled', error='Cancelado por ti. No se importó nada.')
            if why == 'tiempo': return self.s.state(run, 'failed', error=f'El agente superó {timeout} s y se detuvo. No se importó nada.')
            if proc.returncode != 0: return self.s.state(run, 'failed', error=f'El agente terminó con error (código {proc.returncode}). Final de su salida: {tail[-600:]}')
            proposals, notes = collect(w, tmp, before)
            count = self.s.stage(run, w, proposals, expected={r: before[r] for r in before}, limit=MAX_CHANGES) if proposals else 0
            self.s.state(run, 'completed', {'answer': (tail or 'El agente terminó sin mensaje.')[-1500:], 'plan': notes, 'changes_count': count, 'agent': agent})
        except VacoreError as ex: self.s.state(run, 'failed', error=str(ex)[:300])
        except Exception as ex: self.s.state(run, 'failed', error=f'Error del agente externo ({type(ex).__name__}).')
        finally:
            shutil.rmtree(tmp, ignore_errors=True); self.e.slot.release()
