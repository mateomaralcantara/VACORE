"""Local single-user HTTP server. No shell or arbitrary process execution."""
from __future__ import annotations
import argparse, json, os, secrets, sys, webbrowser, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from .core import Store, Workspace, VacoreError, Conflict, MODES, SKILLS, validate
from .engine import Engine, models
from . import __version__
ROOT=Path(__file__).resolve().parent.parent
WEB=ROOT/'web'

class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): pass  # Never log URLs or request bodies containing paths/code.
    def send(self,status,body,ctype='application/json; charset=utf-8'):
        if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=False).encode('utf-8')
        self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"); self.end_headers(); self.wfile.write(body)
    def body(self):
        if self.headers.get('Content-Type','').split(';')[0]!='application/json': raise VacoreError('Se requiere JSON.')
        size=int(self.headers.get('Content-Length','0'))
        if not 0<size<=500_000: raise VacoreError('Tamaño de solicitud inválido.')
        value=json.loads(self.rfile.read(size))
        if not isinstance(value,dict): raise VacoreError('Se requiere un objeto JSON.')
        return value
    def dispatch(self,method):
        host=f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host')!=host: return self.send(403,{'error':'Host no autorizado.'})
        u=urlsplit(self.path); path=u.path; q=parse_qs(u.query); s=self.server.store; e=self.server.engine
        if method=='GET' and path in ('/','/app.js','/style.css'):
            name={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[path]; data=(WEB/name).read_text(encoding='utf-8')
            if path=='/': data=data.replace('__VACORE_TOKEN__',self.server.token)
            return self.send(200,data.encode(),{'/':'text/html; charset=utf-8','/app.js':'text/javascript; charset=utf-8','/style.css':'text/css; charset=utf-8'}[path])
        if self.headers.get('X-Vacore-Token')!=self.server.token: return self.send(403,{'error':'Sesión local inválida. Recarga la página.'})
        if method=='POST' and self.headers.get('Origin')!=f'http://{host}': return self.send(403,{'error':'Origen no autorizado.'})
        b=self.body() if method=='POST' else {}; parts=path.strip('/').split('/')
        if path=='/api/health' and method=='GET': return self.send(200,{'ready':True,'version':__version__,'local_only':True})
        if path=='/api/catalog' and method=='GET': return self.send(200,{'modes':MODES,'skills':SKILLS,'tools':['workspace.read','workspace.tree','stage.diff','stage.apply','stage.rollback','syntax.check'],'max_concurrent':1})
        if path=='/api/models' and method=='GET': return self.send(200,models())
        if path=='/api/projects':
            if method=='GET': return self.send(200,s.rows('SELECT * FROM projects ORDER BY created DESC'))
            return self.send(201,s.add_project(b.get('name',''),b['path']))
        if len(parts)>=3 and parts[:2]==['api','projects']:
            pid=parts[2]; p=s.project(pid); w=Workspace(p['root']); action=parts[3] if len(parts)==4 else ''
            if action=='tree' and method=='GET': return self.send(200,w.tree())
            if action=='file' and method=='GET': return self.send(200,w.read(q.get('path',[''])[0]))
            if action=='runs' and method=='GET': return self.send(200,s.rows('SELECT id,status,created,updated,request FROM runs WHERE project_id=? ORDER BY created DESC,rowid DESC LIMIT 100',(pid,)))
            if action=='runs' and method=='POST': return self.send(202,{'id':e.start(pid,b)})
            if action=='manual' and method=='POST': return self.send(201,{'id':e.manual(pid,b['path'],b['content'],b.get('hash'))})
            if action=='memory' and method=='GET': return self.send(200,s.memory(pid))
            if action=='memory' and method=='POST': return self.send(201,{'id':s.add_memory(pid,b['note'])})
            if action=='check' and method=='POST':
                f=w.read(b['path']); return self.send(200,validate(f['path'],f['content']))
        if len(parts)>=3 and parts[:2]==['api','runs']:
            rid=parts[2]; r=s.run(rid)
            if len(parts)==3 and method=='GET': return self.send(200,r)
            if len(parts)==4 and method=='POST':
                if parts[3]=='cancel': s.cancel(rid); return self.send(200,{'requested':True})
                if parts[3]=='retry':
                    if r['status'] not in ('failed','interrupted','cancelled') or r['request']['mode']=='manual': raise VacoreError('Esta ejecución no admite reintento.')
                    req={**r['request'],'consent':b.get('consent') is True}; return self.send(202,{'id':e.start(r['project_id'],req)})
        if len(parts)>=3 and parts[:2]==['api','changes']:
            cid=parts[2]
            if len(parts)==3 and method=='GET': return self.send(200,s.diff(cid))
            if len(parts)==4 and method=='POST' and b.get('confirm') is True:
                if parts[3] in ('apply','rollback'): return self.send(200,s.apply(cid,parts[3]=='rollback'))
                if parts[3]=='reconcile': return self.send(200,s.reconcile(cid))
        if len(parts)==3 and parts[:2]==['api','memory'] and method=='POST' and b.get('confirm') is True:
            with s.db() as c: c.execute('DELETE FROM memory WHERE id=?',(parts[2],))
            return self.send(200,{'deleted':True})
        self.send(404,{'error':'Ruta no encontrada.'})
    def handle_method(self,method):
        try: self.dispatch(method)
        except Conflict as ex: self.send(409,{'error':str(ex)})
        except (VacoreError,ValueError,KeyError,TypeError,FileNotFoundError,PermissionError) as ex: self.send(400,{'error':str(ex)[:500]})
        except (BrokenPipeError,ConnectionResetError): pass
        except Exception: self.send(500,{'error':'Error interno. Revisa permisos y configuración local.'})
    def do_GET(self): self.handle_method('GET')
    def do_POST(self): self.handle_method('POST')

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,port,store):
        super().__init__(('127.0.0.1',port),Handler); self.store=store; self.engine=Engine(store); self.token=secrets.token_hex(32)

def main():
    parser=argparse.ArgumentParser(description='VACORE OS local'); parser.add_argument('--port',type=int,default=3015); parser.add_argument('--no-browser',action='store_true'); parser.add_argument('--data',default=str(ROOT/'.vacore'/'state.sqlite3')); args=parser.parse_args()
    try: server=Server(args.port,Store(args.data))
    except OSError as e: print('No se pudo iniciar:',e,file=sys.stderr); return 1
    url=f'http://127.0.0.1:{server.server_port}'
    print(f'VACORE OS {__version__}\n{url}\nSolo acceso local. Ctrl+C para cerrar.',flush=True)
    if not args.no_browser: threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
    return 0
if __name__=='__main__': raise SystemExit(main())
