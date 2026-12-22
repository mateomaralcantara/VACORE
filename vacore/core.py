"""VACORE local workspace, persistence, policies and staged file changes."""
from __future__ import annotations
import ast, difflib, hashlib, json, os, re, sqlite3, stat, tempfile, threading, unicodedata, uuid
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from contextlib import contextmanager

MAX_FILE = 96_000
MAX_CONTEXT = 48_000
MAX_CHANGES = 6
BLOCK_DIRS = {'.git','.hg','.svn','node_modules','.venv','venv','__pycache__','.next','dist','build','.vacore','.idea','.ssh','.aws','.gnupg','.npm','.cache','.config'}
BLOCK_EXT = {'.pem','.key','.pfx','.p12','.sqlite','.sqlite3','.db','.kdbx','.exe','.dll','.zip','.png','.jpg','.jpeg','.gif','.pdf','.ico','.woff','.woff2','.lock'}
TEXT_EXT = {'.py','.js','.jsx','.ts','.tsx','.mjs','.cjs','.json','.md','.txt','.html','.css','.scss','.yaml','.yml','.toml','.ini','.cfg','.sql','.sh','.ps1','.bat','.cmd','.go','.rs','.java','.cs','.cpp','.c','.h','.hpp','.xml','.svg','.vue','.svelte','.rb','.php','.kt','.swift','.dockerfile','.gitignore','.gitattributes'}
TEXT_NAMES = {'dockerfile','makefile','readme','license','procfile','gemfile','rakefile','cargo.lock'}
MODES = {
 'builder': ('Crear proyecto desde cero','coding','builder','building'),
 'coder': ('Ingeniería autónoma','coding','engineer','engineering'),
 'tutor': ('Tutor interactivo','education','tutor','pedagogy'),
 'architect': ('Arquitectura','analysis','architect','architecture'),
 'review': ('Revisión y seguridad','analysis','reviewer','review'),
 'debug': ('Diagnóstico','coding','debugger','debugging'),
}
SKILLS = {
 'building': 'Crea una aplicación pequeña, completa y funcional desde cero. Archivos cortos y legibles, comentarios breves en español, sin dependencias externas.',
 'engineering': 'Implementa el cambio mínimo coherente. Conserva contratos y dependencias. Propón pruebas y documenta supuestos.',
 'pedagogy': 'Explica en español con ejemplos, una progresión práctica, preguntas de comprobación y sin modificar archivos.',
 'architecture': 'Identifica límites de módulos, dependencias, riesgos y decisiones arquitectónicas. No edites archivos.',
 'review': 'Prioriza defectos demostrables y riesgos; indica archivo y evidencia, distingue hipótesis. No edites archivos.',
 'debugging': 'Describe hipótesis verificables, corrige causas y no síntomas; añade pruebas de regresión cuando sea posible.',
}
class VacoreError(Exception): pass
class Conflict(VacoreError): pass

def projects_dir():
    """Folder where new projects are created. Override with VACORE_PROJECTS_DIR."""
    return Path(os.environ.get('VACORE_PROJECTS_DIR') or Path.home()/'VACORE-Proyectos').expanduser()

def slugify(name):
    ascii_name=unicodedata.normalize('NFKD',str(name)).encode('ascii','ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+','-',ascii_name.lower()).strip('-')[:40].strip('-')

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def uid(): return uuid.uuid4().hex
def digest(b): return hashlib.sha256(b).hexdigest()
def js(v): return json.dumps(v,ensure_ascii=False)
def is_link(p: Path):
    if p.is_symlink(): return True
    try:
        info=p.lstat()
        return bool(getattr(info,'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024))
    except FileNotFoundError: return False

def safe_name(part):
    low=part.casefold()
    if not part or part in ('.','..') or part[-1:] in (' ','.') or any(c in part for c in ':\\<>|?*\x00"') or any(ord(c)<32 for c in part): return False
    if low in BLOCK_DIRS or low.startswith('.') and low not in {'.gitignore','.gitattributes'}: return False
    if any(s in low for s in ('credential','secret','private_key','apikey','api_key','id_rsa','id_ed25519','password')): return False
    if low.split('.')[0] in {'con','prn','aux','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}: return False
    return True

class Workspace:
    def __init__(self, root):
        self.root=Path(root).expanduser().resolve(strict=True)
        if not self.root.is_dir() or self.root==Path(self.root.anchor) or self.root==Path.home().resolve(): raise VacoreError('Selecciona una carpeta de proyecto, no la raíz del disco ni tu perfil de usuario.')
    def path(self, rel, allow_new=False):
        if not isinstance(rel,str) or len(rel)>350 or '\\' in rel or rel.startswith('/') or any(not safe_name(p) for p in rel.split('/')): raise VacoreError('Ruta no autorizada.')
        parts=PurePosixPath(rel).parts
        if not parts: raise VacoreError('Ruta vacía.')
        p=self.root
        for part in parts:
            p=p/part
            if is_link(p): raise VacoreError('Los enlaces y junctions no se admiten.')
        if not p.resolve().is_relative_to(self.root): raise VacoreError('Ruta fuera del proyecto.')
        if p.suffix.casefold() in BLOCK_EXT or (p.suffix.casefold() not in TEXT_EXT and p.name.casefold() not in TEXT_NAMES): raise VacoreError('Tipo de archivo no admitido.')
        if p.exists() and not p.is_file(): raise VacoreError('No es un archivo.')
        if p.exists() and p.stat().st_nlink>1: raise VacoreError('No se admiten archivos con enlaces físicos múltiples.')
        if not allow_new and not p.is_file(): raise VacoreError('Archivo no encontrado.')
        return p
    def read(self,rel):
        p=self.path(rel)
        if p.stat().st_size>MAX_FILE: raise VacoreError('Archivo demasiado grande (límite 96 KB).')
        raw=p.read_bytes()
        if len(raw)>MAX_FILE or b'\x00' in raw: raise VacoreError('Archivo binario o demasiado grande.')
        try: content=raw.decode('utf-8')
        except UnicodeDecodeError: raise VacoreError('Solo archivos UTF-8 en esta versión.')
        return {'path':rel,'content':content,'hash':digest(raw),'bytes':len(raw)}
    def tree(self,limit=500):
        result=[]; visited=0; truncated=False
        for base,dirs,files in os.walk(self.root,followlinks=False):
            dirs[:]=sorted(d for d in dirs if safe_name(d) and not is_link(Path(base)/d))
            visited+=1
            if visited>1000: truncated=True; break
            for f in sorted(files):
                p=Path(base)/f
                rel=p.relative_to(self.root).as_posix()
                try:
                    self.path(rel)
                    size=p.stat().st_size
                    if size<=MAX_FILE: result.append({'path':rel,'bytes':size})
                except (VacoreError,OSError): continue
                if len(result)>=limit: truncated=True; break
            if truncated: break
        return {'files':result,'truncated':truncated}
    def snapshot(self,rel):
        p=self.path(rel,True)
        if p.exists():
            d=self.read(rel); return d['content'],d['hash']
        return None,None
    def write(self,rel,content):
        p=self.path(rel,True)
        p.parent.mkdir(parents=True,exist_ok=True)
        p=self.path(rel,True)
        if content is None:
            if p.exists(): p.unlink()
            return
        data=content.encode('utf-8')
        if len(data)>MAX_FILE: raise VacoreError('Cambio demasiado grande.')
        fd,tmp=tempfile.mkstemp(prefix='.vacore-write-',dir=p.parent)
        try:
            with os.fdopen(fd,'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
            if p.exists(): os.chmod(tmp,stat.S_IMODE(p.stat().st_mode))
            os.replace(tmp,self.path(rel,True))
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

class Store:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True); self.lock=threading.RLock()
        with self.db() as c:
            c.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,root TEXT NOT NULL UNIQUE,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),status TEXT NOT NULL,request TEXT NOT NULL,result TEXT,error TEXT,created TEXT NOT NULL,updated TEXT NOT NULL, cancel INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL REFERENCES runs(id),kind TEXT NOT NULL,message TEXT NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS changes(id TEXT PRIMARY KEY,run_id TEXT NOT NULL REFERENCES runs(id),path TEXT NOT NULL,before TEXT,before_hash TEXT,after TEXT NOT NULL,after_hash TEXT NOT NULL,state TEXT NOT NULL,UNIQUE(run_id,path));
            CREATE TABLE IF NOT EXISTS pipelines(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),status TEXT NOT NULL,data TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,cancel INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS practice_sets(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),data TEXT NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS practice_progress(project_id TEXT NOT NULL REFERENCES projects(id),concept TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,correct INTEGER NOT NULL DEFAULT 0,streak INTEGER NOT NULL DEFAULT 0,due TEXT NOT NULL,updated TEXT NOT NULL,PRIMARY KEY(project_id,concept));
            CREATE TABLE IF NOT EXISTS memory(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),note TEXT NOT NULL,source TEXT NOT NULL,created TEXT NOT NULL);
            ''')
            c.execute("UPDATE runs SET status='interrupted',updated=? WHERE status IN ('queued','running')",(now(),))
    @contextmanager
    def db(self):
        with self.lock:
            c=sqlite3.connect(self.path,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
            try:
                yield c; c.commit()
            except Exception: c.rollback(); raise
            finally: c.close()
    def rows(self,sql,args=()):
        with self.db() as c: return [dict(r) for r in c.execute(sql,args)]
    def one(self,sql,args=()):
        a=self.rows(sql,args)
        if not a: raise VacoreError('Registro no encontrado.')
        return a[0]
    def project(self,id): return self.one('SELECT * FROM projects WHERE id=?',(id,))
    def add_project(self,name,path):
        w=Workspace(path); name=str(name).strip()[:100] or w.root.name
        with self.db() as c:
            old=c.execute('SELECT * FROM projects WHERE root=?',(str(w.root),)).fetchone()
            if old: return dict(old)
            id=uid(); c.execute('INSERT INTO projects VALUES(?,?,?,?)',(id,name,str(w.root),now()))
        return self.project(id)
    def create_project(self,name):
        """Create an empty project folder under projects_dir() and register it."""
        name=str(name).strip()[:80]; slug=slugify(name)
        if not slug or not safe_name(slug): raise VacoreError('Escribe un nombre de proyecto con letras o números.')
        base=projects_dir(); base.mkdir(parents=True,exist_ok=True)
        root=base/slug
        if is_link(root): raise VacoreError('La ruta del proyecto es un enlace; no se admite.')
        if root.exists() and (not root.is_dir() or any(root.iterdir())): raise VacoreError('Ya existe una carpeta con ese nombre y no está vacía: '+str(root))
        root.mkdir(exist_ok=True)
        return self.add_project(name,root)
    def run(self,id):
        r=self.one('SELECT * FROM runs WHERE id=?',(id,))
        for field in ['request','result']: r[field]=json.loads(r[field]) if r[field] else None
        r['changes']=self.rows('SELECT id,path,before_hash,after_hash,state FROM changes WHERE run_id=? ORDER BY path',(id,))
        r['events']=self.rows('SELECT kind,message,created FROM events WHERE run_id=? ORDER BY id',(id,))
        return r
    def event(self,id,kind,message):
        with self.db() as c: c.execute('INSERT INTO events(run_id,kind,message,created) VALUES(?,?,?,?)',(id,kind,str(message)[:1200],now()))
    def create_run(self,pid,req):
        self.project(pid); id=uid(); t=now()
        with self.db() as c: c.execute('INSERT INTO runs(id,project_id,status,request,created,updated) VALUES(?,?,?,?,?,?)',(id,pid,'queued',js(req),t,t))
        return id
    def state(self,id,status,result=None,error=None):
        with self.db() as c: c.execute('UPDATE runs SET status=?,result=?,error=?,updated=? WHERE id=?',(status,js(result) if result is not None else None,error,now(),id))
    def cancel(self,id):
        with self.db() as c: c.execute("UPDATE runs SET cancel=1,updated=? WHERE id=? AND status IN ('queued','running')",(now(),id))
    def cancelled(self,id): return bool(self.one('SELECT cancel FROM runs WHERE id=?',(id,))['cancel'])
    def stage(self,id,w,proposals,expected=None,limit=MAX_CHANGES):
        if not isinstance(proposals,list) or len(proposals)>limit: raise VacoreError(f'Máximo {limit} cambios por ejecución.')
        seen=set(); rows=[]
        for change in proposals:
            rel=change.get('path'); text=change.get('content')
            if not isinstance(text,str) or len(text.encode('utf-8'))>MAX_FILE: raise VacoreError('Contenido propuesto inválido o demasiado grande.')
            p=w.path(rel,True); key=os.path.normcase(str(p.resolve()))
            if key in seen: raise VacoreError('Ruta duplicada en propuesta.')
            seen.add(key); before,h=w.snapshot(rel)
            if expected is not None:
                if rel in expected and h!=expected[rel]: raise Conflict('El archivo cambió durante la generación: '+rel)
                if rel not in expected and h is not None: raise VacoreError('No se puede reemplazar un archivo que no se incluyó en contexto: '+rel)
            if before==text: continue
            rows.append((uid(),id,rel,before,h,text,digest(text.encode('utf-8')),'pending'))
        with self.db() as c: c.executemany('INSERT INTO changes VALUES(?,?,?,?,?,?,?,?)',rows)
        return len(rows)
    def diff(self,id):
        x=self.one('SELECT * FROM changes WHERE id=?',(id,))
        return {**x,'diff':''.join(difflib.unified_diff((x['before'] or '').splitlines(True),x['after'].splitlines(True),fromfile='antes/'+x['path'],tofile='después/'+x['path'])),'validation':validate(x['path'],x['after'])}
    def apply(self,id,rollback=False):
        with self.lock:
            x=self.one('SELECT changes.*,runs.project_id,runs.status AS run_status FROM changes JOIN runs ON runs.id=changes.run_id WHERE changes.id=?',(id,))
            if x['run_status']!='completed': raise VacoreError('La ejecución no ha terminado correctamente.')
            if x['state']!=('applied' if rollback else 'pending'): raise Conflict('Estado de cambio incompatible.')
            w=Workspace(self.project(x['project_id'])['root'])
            before,h=w.snapshot(x['path']); expected=x['after_hash'] if rollback else x['before_hash']
            if h!=expected: raise Conflict('El archivo ha cambiado. No se sobrescribirá.')
            dest=x['before'] if rollback else x['after']
            if not rollback and not validate(x['path'],dest)['ok']: raise VacoreError('El cambio no supera la comprobación sintáctica.')
            # Mark the operation before modifying the file; reconcile explicitly after a crash.
            interim='rolling_back' if rollback else 'applying'
            with self.db() as c: c.execute('UPDATE changes SET state=? WHERE id=?',(interim,id))
            try: w.write(x['path'],dest)
            except Exception:
                # Uncertain partial state: do not automatically overwrite anything.
                raise
            with self.db() as c: c.execute('UPDATE changes SET state=? WHERE id=?',('rolled_back' if rollback else 'applied',id))
            self.event(x['run_id'],'rollback' if rollback else 'apply',x['path'])
            return {'state':'rolled_back' if rollback else 'applied'}
    def reconcile(self,id):
        with self.lock:
            x=self.one('SELECT changes.*,runs.project_id FROM changes JOIN runs ON runs.id=changes.run_id WHERE changes.id=?',(id,))
            if x['state'] not in ('applying','rolling_back'): raise Conflict('No hay operación pendiente de reconciliar.')
            w=Workspace(self.project(x['project_id'])['root']); _,h=w.snapshot(x['path'])
            if h==x['after_hash']: state='applied'
            elif h==x['before_hash']: state='pending' if x['state']=='applying' else 'rolled_back'
            else: raise Conflict('El contenido actual no coincide con las versiones registradas; revisa manualmente.')
            with self.db() as c: c.execute('UPDATE changes SET state=? WHERE id=?',(state,id))
            return {'state':state}
    # ---- pipelines (staged project process); the JSON document is owned by vacore.pipeline
    def create_pipeline(self,pid,data):
        self.project(pid); id=uid(); t=now(); data={**data,'id':id,'project_id':pid}
        with self.db() as c: c.execute('INSERT INTO pipelines(id,project_id,status,data,created,updated) VALUES(?,?,?,?,?,?)',(id,pid,data['status'],js(data),t,t))
        return id
    def pipeline(self,id):
        r=self.one('SELECT * FROM pipelines WHERE id=?',(id,)); d=json.loads(r['data']); d['created']=r['created']; d['updated']=r['updated']; return d
    def save_pipeline(self,id,data):
        with self.db() as c: c.execute('UPDATE pipelines SET status=?,data=?,updated=? WHERE id=?',(data['status'],js(data),now(),id))
    # ---- practice (tutor exercises and what the student has mastered)
    def create_practice(self,pid,data):
        self.project(pid); id=uid(); data={**data,'id':id,'project_id':pid}
        with self.db() as c: c.execute('INSERT INTO practice_sets(id,project_id,data,created) VALUES(?,?,?,?)',(id,pid,js(data),now()))
        return id
    def practice(self,id):
        r=self.one('SELECT * FROM practice_sets WHERE id=?',(id,)); d=json.loads(r['data']); d['created']=r['created']; return d
    def save_practice(self,id,data):
        with self.db() as c: c.execute('UPDATE practice_sets SET data=? WHERE id=?',(js(data),id))
    def practices(self,pid): return [json.loads(r['data'])|{'created':r['created']} for r in self.rows('SELECT data,created FROM practice_sets WHERE project_id=? ORDER BY created DESC,rowid DESC LIMIT 20',(pid,))]
    def progress(self,pid): return self.rows('SELECT concept,attempts,correct,streak,due,updated FROM practice_progress WHERE project_id=? ORDER BY concept',(pid,))
    def record_answer(self,pid,concept,ok,due):
        with self.db() as c:
            r=c.execute('SELECT attempts,correct,streak FROM practice_progress WHERE project_id=? AND concept=?',(pid,concept)).fetchone()
            a,k,st=(r['attempts'],r['correct'],r['streak']) if r else (0,0,0); a+=1; k+=1 if ok else 0; st=st+1 if ok else 0
            c.execute('INSERT INTO practice_progress(project_id,concept,attempts,correct,streak,due,updated) VALUES(?,?,?,?,?,?,?) ON CONFLICT(project_id,concept) DO UPDATE SET attempts=?,correct=?,streak=?,due=?,updated=?',(pid,concept,a,k,st,due(st) if ok else due(0),now(),a,k,st,due(st) if ok else due(0),now()))
            return {'concept':concept,'attempts':a,'correct':k,'streak':st}
    def pipelines(self,pid): return self.rows('SELECT id,status,created,updated FROM pipelines WHERE project_id=? ORDER BY created DESC,rowid DESC LIMIT 30',(pid,))
    def cancel_pipeline(self,id):
        with self.db() as c: c.execute('UPDATE pipelines SET cancel=1,updated=? WHERE id=?',(now(),id))
    def pipeline_cancelled(self,id): return bool(self.one('SELECT cancel FROM pipelines WHERE id=?',(id,))['cancel'])
    def memory(self,pid): return self.rows('SELECT * FROM memory WHERE project_id=? ORDER BY created DESC LIMIT 100',(pid,))
    def add_memory(self,pid,note,source='manual'):
        self.project(pid); note=str(note).strip()
        if not note or len(note)>4000: raise VacoreError('Nota vacía o demasiado larga (máximo 4000 caracteres).')
        id=uid()
        with self.db() as c: c.execute('INSERT INTO memory VALUES(?,?,?,?,?)',(id,pid,note,source,now()))
        return id

def validate(path,content):
    try:
        if path.endswith('.py'): ast.parse(content,filename=path); return {'ok':True,'message':'Sintaxis Python válida (no ejecutada).','kind':'syntax'}
        if path.endswith('.json'): json.loads(content); return {'ok':True,'message':'JSON válido.','kind':'syntax'}
    except (SyntaxError,ValueError) as e: return {'ok':False,'message':str(e),'kind':'syntax'}
    return {'ok':True,'message':'Sin verificador para esta extensión; revisión y pruebas manuales requeridas.','kind':'unchecked'}
