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
if __name__=='__main__': unittest.main()
