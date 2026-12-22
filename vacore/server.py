"""Local single-user HTTP server. No shell or arbitrary process execution."""
from __future__ import annotations
import argparse, html, json, os, re, secrets, sys, webbrowser, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, unquote
from .core import Store, Workspace, VacoreError, Conflict, MODES, SKILLS, validate, projects_dir
from .engine import Engine, models
from .pipeline import Pipeline
from .practice import Practice
from . import inventory, folders
from .extagents import ExternalAgents
from . import prompts
from . import __version__, envfile
ROOT=Path(__file__).resolve().parent.parent
WEB=ROOT/'web'

PREVIEW_TYPES={'.html':'text/html; charset=utf-8','.htm':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8',
               '.json':'application/json; charset=utf-8','.svg':'image/svg+xml','.txt':'text/plain; charset=utf-8','.md':'text/plain; charset=utf-8'}
# Injected into previewed HTML: reports errors and console output to the studio (parent window).
PREVIEW_PROBE='''<script>(function(){var send=function(kind,text){try{parent.postMessage({vacorePreview:true,kind:kind,text:String(text).slice(0,600)},'*');}catch(_){}};
window.addEventListener('error',function(e){var t=e.target;if(t&&t!==window&&(t.src||t.href)){send('error','No se pudo cargar: '+(t.src||t.href).split('/').pop());return;}send('error',(e.message||'Error')+(e.filename?' ('+e.filename.split('/').pop()+':'+e.lineno+')':''));},true);
window.addEventListener('unhandledrejection',function(e){var r=e.reason;send('error','Promesa rechazada: '+(r&&r.message?r.message:r));});
document.addEventListener('securitypolicyviolation',function(e){send('error','Bloqueado por la vista previa (recurso externo o no permitido): '+e.blockedURI);});
['log','info','warn','error'].forEach(function(k){var o=console[k];console[k]=function(){send(k,Array.prototype.map.call(arguments,function(a){try{return typeof a==='string'?a:JSON.stringify(a);}catch(_){return String(a);}}).join(' '));return o.apply(console,arguments);};});
window.addEventListener('load',function(){send('ready','Página cargada');});
function wait(ms){return new Promise(function(r){setTimeout(r,ms);});}
function txt(el){var v=(el.value!==undefined&&el.value!==null&&el.tagName!=='BUTTON'&&el.tagName!=='LI')?String(el.value):'';return v+' '+(el.textContent||'');}
var alerts=[];
async function runTest(t){alerts=[];window.alert=function(m){alerts.push(String(m).slice(0,100));};window.confirm=function(){return true;};window.prompt=function(){return '';};for(var i=0;i<t.steps.length;i++){var s=t.steps[i];try{
if(s.do==='wait'){await wait(Math.min(Math.max(+s.value||100,0),2000));continue;}
if(s.do==='expect_count'){var n=document.querySelectorAll(s.sel).length;if(n!==+s.value)throw Error('hay '+n+' elemento(s) '+s.sel+' y se esperaban '+s.value);}
else{var el=document.querySelector(s.sel);if(!el)throw Error('no existe '+s.sel);
if(s.do==='click')el.click();
else if(s.do==='type'){el.focus();el.value=String(s.value);el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));}
else if(s.do==='expect_text'){if(txt(el).indexOf(String(s.value))<0)throw Error(s.sel+' contiene «'+txt(el).trim().slice(0,60)+'» y se esperaba «'+s.value+'»');}
else if(s.do==='expect_nonempty'){if(txt(el).trim()==='')throw Error(s.sel+' está vacío y se esperaba que mostrara algo');}
else if(s.do==='expect_value'){if(String(el.value)!==String(s.value))throw Error(s.sel+' vale «'+el.value+'» y se esperaba «'+s.value+'»');}}
}catch(err){return {ok:false,detail:'Paso '+(i+1)+' ('+s.do+'): '+err.message+(alerts.length?' · la app mostró alert(): «'+alerts.join(' | ')+'» (usa un mensaje dentro de la página, no alert)':'')};}await wait(40);}return {ok:true,detail:''};}
window.addEventListener('message',function(e){var d=e.data;if(e.source!==parent||!d||d.vacoreTest!==true||!d.test)return;
runTest(d.test).then(function(r){try{parent.postMessage({vacorePreview:true,kind:'test',result:r},'*');}catch(_){}});});})();</script>'''
EMPTY_PREVIEW='<!doctype html><meta charset="utf-8"><body style="font:15px system-ui;color:#555;padding:24px">{}</body>'


def no_index_message(root):
    """Texto del panel Resultado cuando no hay index.html: distingue un proyecto vacío de uno que no es una página web."""
    try: files=Workspace(root).tree()['files']
    except (VacoreError,OSError): files=[]
    if not files: return 'Este proyecto está vacío: todavía no tiene index.html ni otros archivos.'
    kinds=sorted({os.path.splitext(f['path'])[1].lstrip('.').lower() for f in files if os.path.splitext(f['path'])[1]})[:5]
    return html.escape(f"Este proyecto tiene {len(files)} archivo(s) ({', '.join(kinds) or 'sin extensión'}) pero no es una página web: no tiene index.html, así que no hay vista previa. VACORE sí puede leerlo, explicarlo y modificarlo; para ejecutarlo hazlo tú (por ejemplo con su archivo INICIAR o con python).")

class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): pass  # Never log URLs or request bodies containing paths/code.
    def send(self,status,body,ctype='application/json; charset=utf-8'):
        if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=False).encode('utf-8')
        self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer')
        embed=getattr(self.server,'embed',False)      # opt-in (--embed): only the VS Code webview may frame the Studio; everything else stays denied
        if not embed: self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-src 'self'; frame-ancestors "+('vscode-webview:' if embed else "'none'")+"; base-uri 'none'; form-action 'none'"); self.end_headers(); self.wfile.write(body)
    def send_preview(self,status,body,ctype):
        # Generated code runs in a sandboxed iframe: no network, no forms, framed only by the studio.
        origin=f'http://127.0.0.1:{self.server.server_port}'
        csp=(f"default-src 'none'; script-src {origin} 'unsafe-inline'; style-src {origin} 'unsafe-inline'; img-src {origin} data: blob:; font-src {origin} data:; "
             f"media-src {origin} data: blob:; connect-src 'none'; form-action 'none'; frame-ancestors {origin}; base-uri 'none'; sandbox allow-scripts allow-modals")
        self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Content-Security-Policy',csp)
        # The sandboxed frame has an opaque origin: CORS lets it load project scripts with readable error messages.
        # Only reachable with the secret preview key; no credentials are involved.
        self.send_header('Access-Control-Allow-Origin','*'); self.end_headers(); self.wfile.write(body)
    def preview(self,parts):
        # /preview/<preview_key>/<project_id>/<path...>
        if len(parts)<3 or not secrets.compare_digest(parts[1],self.server.preview_key): return self.send_preview(404,EMPTY_PREVIEW.format('Vista previa no disponible.').encode(),'text/html; charset=utf-8')
        try: p=self.server.store.project(parts[2])
        except VacoreError: return self.send_preview(404,EMPTY_PREVIEW.format('Proyecto no encontrado.').encode(),'text/html; charset=utf-8')
        rel='/'.join(unquote(x) for x in parts[3:] if x) or 'index.html'
        try:
            f=Workspace(p['root']).read(rel)
        except (VacoreError,OSError):
            message=no_index_message(p['root']) if rel=='index.html' else 'Archivo no disponible en la vista previa: '+rel
            return self.send_preview(404,EMPTY_PREVIEW.format(message).encode(),'text/html; charset=utf-8')
        ext=os.path.splitext(rel)[1].casefold(); ctype=PREVIEW_TYPES.get(ext,'text/plain; charset=utf-8'); body=f['content']
        if ext in ('.html','.htm'):
            # Load project scripts in CORS mode so runtime errors keep their message (not just "Script error.").
            body=re.sub(r'<script\b(?![^>]*\bcrossorigin\b)(?=[^>]*\bsrc\s*=)',r'<script crossorigin="anonymous"',body,flags=re.I)
            m=re.search(r'<head[^>]*>',body,re.I)
            body=body[:m.end()]+PREVIEW_PROBE+body[m.end():] if m else PREVIEW_PROBE+body
        return self.send_preview(200,body.encode('utf-8'),ctype)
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
        u=urlsplit(self.path); path=u.path; q=parse_qs(u.query); s=self.server.store; e=self.server.engine; pl=self.server.pipeline; pr=self.server.practice; xa=self.server.extagents
        if method=='GET' and path in ('/','/app.js','/style.css'):
            name={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[path]; data=(WEB/name).read_text(encoding='utf-8')
            if path=='/': data=data.replace('__VACORE_TOKEN__',self.server.token).replace('__VACORE_PREVIEW__',self.server.preview_key)
            return self.send(200,data.encode(),{'/':'text/html; charset=utf-8','/app.js':'text/javascript; charset=utf-8','/style.css':'text/css; charset=utf-8'}[path])
        if method=='GET' and path.startswith('/preview/'): return self.preview(path.strip('/').split('/'))
        if self.headers.get('X-Vacore-Token')!=self.server.token: return self.send(403,{'error':'Sesión local inválida. Recarga la página.'})
        if method=='POST' and self.headers.get('Origin')!=f'http://{host}': return self.send(403,{'error':'Origen no autorizado.'})
        b=self.body() if method=='POST' else {}; parts=path.strip('/').split('/')
        if path=='/api/health' and method=='GET': return self.send(200,{'ready':True,'version':__version__,'local_only':True,'projects_dir':str(projects_dir())})
        if path=='/api/catalog' and method=='GET': return self.send(200,{'modes':MODES,'skills':SKILLS,'agents':prompts.catalog(),'tools':['workspace.read','workspace.tree','stage.diff','stage.apply','stage.rollback','syntax.check','preview.sandbox'],'max_concurrent':1})
        if path=='/api/folders' and method=='GET': return self.send(200,folders.browse(q.get('path',[''])[0]))
        if path=='/api/agents' and method=='GET': return self.send(200,xa.available())
        if path=='/api/inventory' and method=='POST': return self.send(200,inventory.scan(b.get('path'),b.get('depth',2)))
        if path=='/api/models' and method=='GET': return self.send(200,models())
        if path=='/api/projects/new' and method=='POST': return self.send(201,s.create_project(b.get('name','')))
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
            if action=='pipelines' and method=='GET': return self.send(200,pl.list(pid))
            if action=='pipelines' and method=='POST': return self.send(202,{'id':pl.start(pid,b)})
            if action=='practice' and method=='GET': return self.send(200,pr.overview(pid))
            if action=='practice' and method=='POST': return self.send(201,{'id':pr.generate(pid,b)})
            if action=='agent' and method=='POST': return self.send(202,{'id':xa.start(pid,b)})
            if action=='course' and method=='GET': return self.send(200,pr.course(pid))
            if action=='memory' and method=='GET': return self.send(200,s.memory(pid))
            if action=='memory' and method=='POST': return self.send(201,{'id':s.add_memory(pid,b['note'])})
            if action=='check' and method=='POST':
                f=w.read(b['path']); return self.send(200,validate(f['path'],f['content']))
        if len(parts)>=3 and parts[:2]==['api','practice']:
            xid=parts[2]
            if len(parts)==3 and method=='GET': return self.send(200,pr.view(xid))
            if len(parts)==4 and parts[3]=='answer' and method=='POST': return self.send(200,pr.answer(xid,b))
            if len(parts)==4 and parts[3]=='finish' and method=='POST': return self.send(200,pr.finish(xid))
            if len(parts)==4 and parts[3]=='certificate' and method=='GET': return self.send(200,pr.certificate(xid,q.get('name',[''])[0]))
        if len(parts)>=3 and parts[:2]==['api','pipelines']:
            xid=parts[2]
            if len(parts)==3 and method=='GET': return self.send(200,pl.view(xid))
            if len(parts)==4 and method=='POST':
                act=parts[3]
                if act=='approve': return self.send(200,pl.approve(xid,b))
                if act=='revise': return self.send(200,pl.revise(xid,b))
                if act=='verify': pl.report_verify(xid,b.get('errors'),b.get('results')); return self.send(200,{'ok':True})
                if act=='resume': return self.send(200,pl.resume(xid,b))
                if act=='cancel': return self.send(200,pl.cancel(xid))
        if len(parts)>=3 and parts[:2]==['api','runs']:
            rid=parts[2]; r=s.run(rid)
            if len(parts)==3 and method=='GET': return self.send(200,r)
            if len(parts)==4 and method=='POST':
                if parts[3]=='cancel': s.cancel(rid); return self.send(200,{'requested':True})
                if parts[3]=='retry':
                    if r['status'] not in ('failed','interrupted','cancelled') or r['request']['mode']=='manual' or 'pipeline' in r['request']: raise VacoreError('Esta ejecución no admite reintento.')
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
        except ConnectionError: pass  # Browser closed the tab or reloaded mid-response (WinError 10053/10054, EPIPE).
        except Exception as ex:
            # Only the exception type and code location are reported: never the message, which could carry content.
            import traceback
            fr=traceback.extract_tb(ex.__traceback__)[-1:]; where=f'{type(ex).__name__} en {os.path.basename(fr[0].filename)}:{fr[0].lineno}' if fr else type(ex).__name__
            print('[vacore] error interno:',where,file=sys.stderr,flush=True)
            try: self.send(500,{'error':f'Error interno ({where}). Revisa permisos y configuración local.'})
            except ConnectionError: pass
    def do_GET(self): self.handle_method('GET')
    def do_POST(self): self.handle_method('POST')

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def handle_error(self,request,client_address):
        if isinstance(sys.exc_info()[1],ConnectionError): return  # Client left; nothing to report.
        super().handle_error(request,client_address)
    def __init__(self,port,store,embed=False):
        super().__init__(('127.0.0.1',port),Handler); self.embed=embed; self.store=store; self.engine=Engine(store); self.pipeline=Pipeline(self.engine); self.pipeline.recover(); self.practice=Practice(self.engine); self.extagents=ExternalAgents(self.engine); self.token=secrets.token_hex(32); self.preview_key=secrets.token_hex(16)

def main():
    parser=argparse.ArgumentParser(description='VACORE OS local'); parser.add_argument('--port',type=int,default=3015); parser.add_argument('--no-browser',action='store_true'); parser.add_argument('--embed',action='store_true',help='Permite que la extensión de VS Code muestre el Studio dentro del editor');  parser.add_argument('--check',action='store_true',help='Diagnóstico de proveedores y salir'); parser.add_argument('--live',action='store_true',help='Con --check, probar las claves en la red (sin consumir tokens)'); parser.add_argument('--models',action='store_true',help='Como --check --live, y lista los IDs de modelo de cada proveedor'); parser.add_argument('--data',default=str(ROOT/'.vacore'/'state.sqlite3')); args=parser.parse_args()
    for line in envfile.describe(envfile.load(ROOT/'.env')): print(line,flush=True)
    if args.check or args.models:
        from . import doctor
        print(doctor.report(live=args.live or args.models,listing=args.models),flush=True); return 0
    try: server=Server(args.port,Store(args.data),embed=args.embed)
    except OSError as e: print('No se pudo iniciar:',e,file=sys.stderr); return 1
    url=f'http://127.0.0.1:{server.server_port}'
    print(f'VACORE OS {__version__}\n{url}\nSolo acceso local. Ctrl+C para cerrar.',flush=True)
    if not args.no_browser: threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
    return 0
if __name__=='__main__': raise SystemExit(main())
