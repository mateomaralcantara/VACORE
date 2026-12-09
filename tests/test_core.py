import json, os, tempfile, time, unittest, urllib.request, urllib.error, threading
from pathlib import Path
from unittest.mock import patch
from vacore.core import Workspace, Store, VacoreError, Conflict, validate
from vacore.engine import Engine, remote_enabled
from vacore.server import Server

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.base=Path(self.tmp.name); self.root=self.base/'project'; self.root.mkdir(); (self.root/'main.py').write_text('x = 1\n',encoding='utf-8'); (self.root/'.env').write_text('SECRET=x'); self.s=Store(self.base/'data.db'); self.p=self.s.add_project('Test',self.root); self.w=Workspace(self.root)
    def tearDown(self): self.tmp.cleanup()
    def stage(self,path='main.py',content='x = 2\n'):
        run=self.s.create_run(self.p['id'],{'mode':'manual'}); self.s.stage(run,self.w,[{'path':path,'content':content}]); self.s.state(run,'completed',{}); return self.s.run(run)['changes'][0]['id']
    def test_read_tree_and_secrets(self):
        self.assertEqual([f['path'] for f in self.w.tree()['files']],['main.py']); self.assertEqual(self.w.read('main.py')['content'],'x = 1\n')
        for p in ('../outside.py','.env','.git/config','C:/file.py','x/../main.py','secret.json','main.py:stream','CON.py'):
            with self.assertRaises(VacoreError): self.w.path(p,True)
    def test_symlink(self):
        outside=self.base/'outside.py'; outside.write_text('outside')
        try: (self.root/'link.py').symlink_to(outside)
        except OSError: self.skipTest('symlink not available')
        with self.assertRaises(VacoreError): self.w.read('link.py')
    def test_stage_apply_rollback(self):
        cid=self.stage(); self.assertEqual(self.w.read('main.py')['content'],'x = 1\n'); self.assertIn('+x = 2',self.s.diff(cid)['diff']); self.s.apply(cid); self.assertEqual(self.w.read('main.py')['content'],'x = 2\n'); self.s.apply(cid,True); self.assertEqual(self.w.read('main.py')['content'],'x = 1\n')
    def test_new_file_and_rollback(self):
        cid=self.stage('src/new.py','print(1)\n'); self.s.apply(cid); self.assertTrue((self.root/'src/new.py').is_file()); self.s.apply(cid,True); self.assertFalse((self.root/'src/new.py').exists())
    def test_conflict(self):
        cid=self.stage(); (self.root/'main.py').write_text('x = 3\n')
        with self.assertRaises(Conflict): self.s.apply(cid)
        self.assertEqual(self.w.read('main.py')['content'],'x = 3\n')
    def test_syntax_gate(self):
        cid=self.stage(content='def ('); self.assertFalse(self.s.diff(cid)['validation']['ok'])
        with self.assertRaises(VacoreError): self.s.apply(cid)
    def test_rollback_conflict(self):
        cid=self.stage(); self.s.apply(cid); (self.root/'main.py').write_text('x = 5\n')
        with self.assertRaises(Conflict): self.s.apply(cid,True)
    def test_reconcile(self):
        cid=self.stage();
        with self.s.db() as c: c.execute("UPDATE changes SET state='applying' WHERE id=?",(cid,))
        self.assertEqual(self.s.reconcile(cid)['state'],'pending')
    def test_memory_and_restart(self):
        self.s.add_memory(self.p['id'],'Recordar contratos'); run=self.s.create_run(self.p['id'],{'mode':'coder'}); self.s.state(run,'running'); new=Store(self.base/'data.db'); self.assertEqual(new.run(run)['status'],'interrupted'); self.assertEqual(new.memory(self.p['id'])[0]['note'],'Recordar contratos')
    def test_mock_model_pipeline(self):
        def fake(provider,model,messages,consent):
            data=json.loads(messages[1]['content']); self.assertEqual(data['files'][0]['path'],'main.py'); self.assertNotIn('SECRET=x',messages[1]['content']); return {'answer':'Cambio propuesto','plan':['Editar'],'changes':[{'path':'main.py','content':'x = 9\n'}]}, {'input_tokens':10,'output_tokens':5,'cost_usd':None}
        e=Engine(self.s,fake); rid=e.start(self.p['id'],{'mode':'coder','objective':'Cambiar x','model':'test','files':['main.py']}); r=self.wait(rid); self.assertEqual(r['status'],'completed'); self.assertEqual(r['result']['changes_count'],1); self.assertEqual(self.w.read('main.py')['content'],'x = 1\n'); self.s.apply(r['changes'][0]['id']); self.assertEqual(self.w.read('main.py')['content'],'x = 9\n')
    def test_tutor_no_mutations(self):
        e=Engine(self.s,lambda *a:({'answer':'Lección','plan':[],'changes':[{'path':'main.py','content':'bad'}]},{})); rid=e.start(self.p['id'],{'mode':'tutor','objective':'Explica','model':'test','files':['main.py']}); r=self.wait(rid); self.assertEqual(r['status'],'completed'); self.assertEqual(r['changes'],[])
    def test_unseen_existing_file_rejected(self):
        e=Engine(self.s,lambda *a:({'answer':'Cambio','changes':[{'path':'main.py','content':'x=9'}]},{})); rid=e.start(self.p['id'],{'mode':'coder','objective':'Editar','model':'test','files':[]}); self.assertEqual(self.wait(rid)['status'],'failed')
    def test_remote_lock(self):
        with patch.dict(os.environ,{'VACORE_ALLOW_PAID':'0','VACORE_ALLOW_REMOTE':'0'}):
            self.assertFalse(remote_enabled()); e=Engine(self.s)
            with self.assertRaises(VacoreError): e.start(self.p['id'],{'mode':'coder','objective':'test','provider':'openai','model':'test','consent':True})
    def test_cancel(self):
        release=threading.Event(); e=Engine(self.s,lambda *a:(release.wait(3) and {'answer':'ok','changes':[]},{})); rid=e.start(self.p['id'],{'mode':'coder','objective':'test','model':'test'}); self.s.cancel(rid); release.set(); self.assertEqual(self.wait(rid)['status'],'cancelled')
    def wait(self,rid):
        for i in range(100):
            r=self.s.run(rid)
            if r['status'] not in ('queued','running'): return r
            time.sleep(.02)
        self.fail('timeout')
    def test_http(self):
        srv=Server(0,self.s); t=threading.Thread(target=srv.serve_forever,daemon=True); t.start(); base=f'http://127.0.0.1:{srv.server_port}'
        def get(path,auth=True,body=None,origin=True):
            h={'X-Vacore-Token':srv.token} if auth else {}; data=None
            if body is not None:
                h['Content-Type']='application/json'; data=json.dumps(body).encode()
                if origin: h['Origin']=base
            with urllib.request.urlopen(urllib.request.Request(base+path,headers=h,data=data),timeout=3) as r: return r.read()
        try:
            self.assertIn(srv.token.encode(),get('/',False)); self.assertIn(b'"ready": true',get('/api/health'))
            with self.assertRaises(urllib.error.HTTPError) as e: get('/api/projects',False)
            self.assertEqual(e.exception.code,403)
            with self.assertRaises(urllib.error.HTTPError) as e: get('/api/projects',True,{'path':str(self.root)},False)
            self.assertEqual(e.exception.code,403)
            self.assertIn(b'main.py',get('/api/projects/'+self.p['id']+'/tree'))
            f=json.loads(get('/api/projects/'+self.p['id']+'/file?path=main.py')); run=json.loads(get('/api/projects/'+self.p['id']+'/manual',body={'path':'main.py','content':'x=4\n','hash':f['hash']})); r=json.loads(get('/api/runs/'+run['id'])); cid=r['changes'][0]['id']; self.assertIn(b'+x=4',get('/api/changes/'+cid)); get('/api/changes/'+cid+'/apply',body={'confirm':True}); self.assertEqual(self.w.read('main.py')['content'],'x=4\n'); get('/api/changes/'+cid+'/rollback',body={'confirm':True}); self.assertEqual(self.w.read('main.py')['content'],'x = 1\n')
        finally: srv.shutdown(); srv.server_close(); t.join()


class StudioTests(unittest.TestCase):
    """VACORE Studio 0.2: new projects, builder mode, tutor lessons, repair errors, Claude adapter, sandboxed preview."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.base = Path(self.tmp.name)
        self.env = patch.dict(os.environ, {'VACORE_PROJECTS_DIR': str(self.base / 'proyectos')}); self.env.start()
        self.s = Store(self.base / 'data.db')
    def tearDown(self): self.env.stop(); self.tmp.cleanup()
    def wait(self, rid):
        for _ in range(100):
            r = self.s.run(rid)
            if r['status'] not in ('queued', 'running'): return r
            time.sleep(.02)
        self.fail('timeout')

    def test_create_project(self):
        p = self.s.create_project('Mi App Ñandú')
        root = Path(p['root'])
        self.assertEqual(root.name, 'mi-app-nandu'); self.assertTrue(root.is_dir()); self.assertEqual(list(root.iterdir()), [])
        self.assertEqual(self.s.create_project('Mi App Ñandú')['id'], p['id'])  # empty folder: same project
        (root / 'index.html').write_text('<p>hola</p>', encoding='utf-8')
        with self.assertRaises(VacoreError): self.s.create_project('Mi App Ñandú')  # never reuses a non-empty folder
        for bad in ('***', '', 'con'):
            with self.assertRaises(VacoreError): self.s.create_project(bad)

    def test_builder_creates_files_with_lesson(self):
        p = self.s.create_project('Propinas'); seen = {}
        def fake(provider, model, messages, consent):
            seen['system'] = messages[0]['content']; seen['data'] = json.loads(messages[1]['content'])
            return {'answer': 'Listo', 'plan': ['Crear archivos'],
                    'changes': [{'path': 'index.html', 'content': '<!doctype html><link rel="stylesheet" href="style.css"><script src="app.js"></script>'},
                                {'path': 'style.css', 'content': 'body{margin:0}'}, {'path': 'app.js', 'content': 'console.log(1)'}],
                    'lesson': {'summary': 'Se creó una página.', 'steps': [{'path': 'app.js', 'what': 'Imprime', 'why': 'Para probar', 'extra': 'x'}, 'basura'],
                               'concepts': [{'name': 'DOM', 'explanation': 'Árbol de la página'}], 'check_question': '¿Qué imprime?'}}, {}
        rid = Engine(self.s, fake).start(p['id'], {'mode': 'builder', 'objective': 'Calculadora de propinas', 'model': 'test', 'files': []})
        r = self.wait(rid)
        self.assertEqual(r['status'], 'completed'); self.assertEqual(r['result']['changes_count'], 3)
        self.assertIn('index.html va en la raíz', seen['system']); self.assertIn('desde cero', seen['system'])
        self.assertIn('file_index', seen['data'])  # builder always sees the file index
        lesson = r['result']['lesson']
        self.assertEqual(lesson['steps'], [{'path': 'app.js', 'what': 'Imprime', 'why': 'Para probar'}])
        self.assertEqual(lesson['concepts'][0]['name'], 'DOM'); self.assertEqual(lesson['check_question'], '¿Qué imprime?')
        self.assertFalse((Path(p['root']) / 'index.html').exists())  # nothing written before approval
        for c in r['changes']: self.s.apply(c['id'])
        self.assertTrue((Path(p['root']) / 'app.js').exists())

    def test_repair_errors_selection_and_levels(self):
        p = self.s.create_project('Reparar'); Path(p['root'], 'app.js').write_text('let x = ;\n', encoding='utf-8'); seen = {}
        def fake(provider, model, messages, consent):
            seen['system'] = messages[0]['content']; seen['data'] = json.loads(messages[1]['content'])
            return {'answer': 'ok', 'plan': [], 'changes': []}, {}
        e = Engine(self.s, fake)
        self.wait(e.start(p['id'], {'mode': 'debug', 'objective': 'Corrige', 'model': 'test', 'files': ['app.js'], 'errors': ['SyntaxError (app.js:1)']}))
        self.assertEqual(seen['data']['runtime_errors'], ['SyntaxError (app.js:1)']); self.assertIn('runtime_errors', seen['system'])
        r = self.wait(e.start(p['id'], {'mode': 'tutor', 'objective': 'Explica', 'model': 'test', 'files': ['app.js'], 'tutor_level': 'guiado', 'selection': {'path': 'app.js', 'text': 'let x'}}))
        self.assertEqual(r['status'], 'completed'); self.assertEqual(seen['data']['selection']['text'], 'let x')
        self.assertIn('NO entregues la solución completa', seen['system']); self.assertIsNone(r['result']['lesson'])
        bad = [{'errors': 'texto'}, {'errors': [1]}, {'errors': ['e'] * 21}, {'tutor_level': 'experto'},
               {'selection': {'path': '../fuera.js', 'text': 'x'}}, {'selection': {'path': 'app.js', 'text': ''}}, {'selection': {'path': 'app.js', 'text': 'x' * 8001}}]
        for extra in bad:
            with self.assertRaises(VacoreError, msg=str(extra)[:60]): e.start(p['id'], {'mode': 'tutor', 'objective': 'x', 'model': 'test', **extra})

    def test_parse_contract(self):
        from vacore.engine import parse_contract
        self.assertEqual(parse_contract('Aquí está:\n```json\n{"answer":"a","plan":[],"changes":[]}\n```')['answer'], 'a')
        for bad in ('', 'no json', '{"answer": 3}', '{"answer":"a","changes":{}}'):
            with self.assertRaises(VacoreError): parse_contract(bad)

    def test_claude_locked_by_default(self):
        p = self.s.create_project('Claude')
        with patch.dict(os.environ, {'VACORE_ALLOW_PAID': '0', 'VACORE_ALLOW_REMOTE': '0'}):
            with self.assertRaises(VacoreError): Engine(self.s).start(p['id'], {'mode': 'builder', 'objective': 'x', 'provider': 'anthropic', 'model': 'claude-opus-5-5', 'consent': True})
        with patch.dict(os.environ, {'VACORE_ALLOW_PAID': '1', 'VACORE_ALLOW_REMOTE': '1'}):
            with self.assertRaises(VacoreError): Engine(self.s).start(p['id'], {'mode': 'builder', 'objective': 'x', 'provider': 'anthropic', 'model': 'claude-opus-5-5', 'consent': False})

    def test_claude_adapter_with_fake_sdk(self):
        from types import SimpleNamespace
        from vacore import engine
        calls = {}
        class APIError(Exception): pass
        class FakeAnthropic:
            def __init__(self, **kw): calls['client'] = kw; self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self.stream))
            def stream(self, **kw):
                calls['request'] = kw
                msg = SimpleNamespace(model='claude-opus-5-5', stop_reason=calls.get('stop', 'end_turn'), usage=SimpleNamespace(input_tokens=120, output_tokens=80),
                                      content=[SimpleNamespace(type='thinking', thinking=''), SimpleNamespace(type='text', text='{"answer":"hola","plan":[],"changes":[]}')])
                class Stream:
                    def __enter__(self): return self
                    def __exit__(self, *a): return False
                    def get_final_message(self): return msg
                return Stream()
        fake_sdk = SimpleNamespace(Anthropic=FakeAnthropic, AuthenticationError=APIError, PermissionDeniedError=APIError, NotFoundError=APIError,
                                   RateLimitError=APIError, APIStatusError=APIError, APIConnectionError=APIError)
        msgs = [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': 'U'}]
        with patch.dict(os.environ, {'VACORE_ALLOW_PAID': '1', 'VACORE_ALLOW_REMOTE': '1'}), patch.object(engine, 'anthropic_sdk', return_value=fake_sdk):
            obj, usage = engine.generate('anthropic', 'claude-opus-5-5', msgs, consent=True)
            self.assertEqual(obj['answer'], 'hola'); self.assertEqual(usage['input_tokens'], 120); self.assertEqual(usage['served_by'], 'claude-opus-5-5')
            req = calls['request']
            self.assertEqual(req['model'], 'claude-opus-5-5'); self.assertEqual(req['system'], 'S'); self.assertEqual(req['messages'], [{'role': 'user', 'content': 'U'}])
            self.assertEqual(req['fallbacks'], 'default'); self.assertIn('server-side-fallback-2026-07-01', req['betas'])
            self.assertNotIn('api_key', calls['client'])  # credentials come from the environment, never from VACORE
            with self.assertRaises(VacoreError): engine.generate('anthropic', 'otro-modelo', msgs, consent=True)
            with self.assertRaises(VacoreError): engine.generate('anthropic', 'claude-opus-5-5', msgs, consent=False)
            calls['stop'] = 'refusal'
            with self.assertRaises(VacoreError): engine.generate('anthropic', 'claude-opus-5-5', msgs, consent=True)
        with patch.dict(os.environ, {'VACORE_ALLOW_PAID': '1', 'VACORE_ALLOW_REMOTE': '1'}), patch.object(engine, 'anthropic_sdk', return_value=None):
            with self.assertRaisesRegex(VacoreError, 'pip install anthropic'): engine.generate('anthropic', 'claude-opus-5-5', msgs, consent=True)

    def test_preview_http(self):
        p = self.s.create_project('Vista'); root = Path(p['root'])
        srv = Server(0, self.s); t = threading.Thread(target=srv.serve_forever, daemon=True); t.start(); base = f'http://127.0.0.1:{srv.server_port}'
        def get(path, headers=None):
            try:
                with urllib.request.urlopen(urllib.request.Request(base + path, headers=headers or {}), timeout=3) as r: return r.status, r.read(), r.headers
            except urllib.error.HTTPError as e: return e.code, e.read(), e.headers
        try:
            key, pid = srv.preview_key, p['id']
            code, body, _ = get(f'/preview/{key}/{pid}/index.html'); self.assertEqual(code, 404); self.assertIn('index.html'.encode(), body)
            (root / 'index.html').write_text('<!doctype html><html><head><title>T</title><script src="app.js"></script></head><body>Hola</body></html>', encoding='utf-8')
            (root / 'app.js').write_text('console.log(1)', encoding='utf-8'); (root / '.env').write_text('SECRET=1', encoding='utf-8')
            code, body, h = get(f'/preview/{key}/{pid}/')
            self.assertEqual(code, 200); self.assertIn(b'vacorePreview', body); self.assertLess(body.index(b'vacorePreview'), body.index(b'<title>'))
            csp = h['Content-Security-Policy']
            self.assertIn("connect-src 'none'", csp); self.assertIn("frame-ancestors " + base, csp); self.assertIn("form-action 'none'", csp)
            self.assertIn('sandbox allow-scripts allow-modals', csp)  # opaque origin even when opened in a new window
            self.assertIsNone(h['X-Frame-Options'])
            # Scripts load in CORS mode so the probe sees real error messages instead of "Script error."
            self.assertIn(b'<script crossorigin="anonymous" src="app.js">', body); self.assertEqual(h['Access-Control-Allow-Origin'], '*')
            code, body, h = get(f'/preview/{key}/{pid}/app.js'); self.assertEqual(code, 200); self.assertTrue(h['Content-Type'].startswith('text/javascript')); self.assertNotIn(b'vacorePreview', body)
            for bad in (f'/preview/{"0" * 32}/{pid}/index.html', f'/preview/{key}/no-existe/index.html', f'/preview/{key}/{pid}/.env',
                        f'/preview/{key}/{pid}/%2E%2E/data.db', f'/preview/{key}/{pid}/..%2F..%2Fdata.db'):
                code, body, _ = get(bad); self.assertEqual(code, 404, bad); self.assertNotIn(b'SECRET', body)
            code, _, _ = get('/api/projects'); self.assertEqual(code, 403)  # the preview key is not an API token
            code, _, _ = get('/api/projects', {'X-Vacore-Token': key}); self.assertEqual(code, 403)
            code, body, _ = get('/'); self.assertIn(key.encode(), body); self.assertIn(srv.token.encode(), body)
            req = urllib.request.Request(base + '/api/projects/new', data=json.dumps({'name': 'Desde API'}).encode(), headers={'X-Vacore-Token': srv.token, 'Content-Type': 'application/json', 'Origin': base})
            with urllib.request.urlopen(req, timeout=3) as r: self.assertEqual(r.status, 201); self.assertTrue(Path(json.loads(r.read())['root']).is_dir())
        finally: srv.shutdown(); srv.server_close(); t.join()

class DisconnectTests(unittest.TestCase):
    def test_client_abort_is_silent(self):
        # Windows raises ConnectionAbortedError (WinError 10053) when the browser closes mid-response.
        from vacore.server import Handler
        h=Handler.__new__(Handler); sent=[]
        h.send=lambda *a,**k: sent.append(a)
        for exc in (ConnectionAbortedError(), ConnectionResetError(), BrokenPipeError()):
            def boom(method,exc=exc): raise exc
            h.dispatch=boom; h.handle_method('GET')
        self.assertEqual(sent,[])
        def internal(method): raise RuntimeError('x')
        def dead(*a,**k): raise ConnectionAbortedError()
        h.dispatch=internal; h.send=dead; h.handle_method('GET')  # 500 reply to a gone client must not raise

if __name__=='__main__': unittest.main()
