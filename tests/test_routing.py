"""Providers (OpenAI-compatible APIs) and the automatic router. No network and no real keys are used."""
import json, os, tempfile, threading, time, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch
from vacore import engine, providers as P, router
from vacore.core import Store, VacoreError
from vacore.engine import Engine
from vacore.providers import ProviderError
from vacore.server import Server

KEY = 'SECRET-KEY-DO-NOT-LEAK-123'
MSGS = [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': '{}'}]
CONTRACT = json.dumps({'answer': 'hola', 'plan': [], 'changes': []})

def reply(content=CONTRACT, finish='stop', model='m-served'):
    return {'choices': [{'message': {'content': content}, 'finish_reason': finish}], 'usage': {'prompt_tokens': 11, 'completion_tokens': 7}, 'model': model}

class Base(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ); self.env.start()
        for k in list(os.environ):
            if k.startswith('VACORE_') or k.endswith('_API_KEY'): del os.environ[k]
    def tearDown(self): self.env.stop()

class ProviderTests(Base):
    def test_parse_models(self):
        self.assertEqual(P.parse_models('a@3, b ,a,bad name,c@9,d@x', 2), [('a', 3), ('b', 2), ('c', 3), ('d', 2)])
        self.assertEqual(P.parse_models('', 2), [])

    def test_locked_by_default_and_requirements_are_named(self):
        for pid in P.COMPAT:
            st = P.status(pid)
            self.assertFalse(st['available']); self.assertIn('VACORE_ALLOW_REMOTE=1', st['missing']); self.assertIn(P.COMPAT[pid]['key'], st['missing'])
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': KEY, 'VACORE_GROQ_MODELS': 'llama-x'})
        self.assertTrue(P.status('groq')['available']); self.assertEqual(P.status('groq')['missing'], [])

    def test_free_vs_paid_classes(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'DEEPSEEK_API_KEY': KEY, 'VACORE_DEEPSEEK_MODELS': 'ds',
                           'OPENROUTER_API_KEY': KEY, 'VACORE_OPENROUTER_MODELS': 'a/b:free,a/c'})
        self.assertFalse(P.status('deepseek')['available'])  # paid class needs VACORE_ALLOW_PAID too
        self.assertIn('VACORE_ALLOW_PAID=1', P.missing('deepseek', 'ds'))
        self.assertEqual(P.status('openrouter')['models'], ['a/b:free'])  # only the :free id is usable without the paid flag
        os.environ['VACORE_ALLOW_PAID'] = '1'
        self.assertTrue(P.status('deepseek')['available']); self.assertEqual(P.status('openrouter')['models'], ['a/b:free', 'a/c'])

    def test_models_never_expose_keys(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'VACORE_ALLOW_PAID': '1', 'GROQ_API_KEY': KEY, 'VACORE_GROQ_MODELS': 'llama-x', 'OPENAI_API_KEY': KEY})
        with patch.object(engine, 'request_json', side_effect=VacoreError('x')):
            m = engine.models()
        self.assertNotIn(KEY, json.dumps(m)); self.assertTrue(m['compat']['groq']['available']); self.assertFalse(m['paid_locked'])

    def test_adapter_request_shape_and_result(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': KEY, 'VACORE_GROQ_MODELS': 'llama-x'})
        with patch.object(engine, 'request_json', return_value=reply()) as rj:
            obj, usage = engine.generate('groq', 'llama-x', MSGS, consent=True)
        url, payload, headers = rj.call_args.args[:3]
        self.assertEqual(url, 'https://api.groq.com/openai/v1/chat/completions'); self.assertEqual(headers, {'Authorization': 'Bearer ' + KEY})
        self.assertEqual(payload['model'], 'llama-x'); self.assertEqual(payload['response_format'], {'type': 'json_object'})
        self.assertEqual(obj['answer'], 'hola'); self.assertEqual((usage['input_tokens'], usage['output_tokens'], usage['served_by']), (11, 7, 'm-served'))

    def test_adapter_retries_without_json_mode_on_400(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'MISTRAL_API_KEY': KEY, 'VACORE_MISTRAL_MODELS': 'mm'})
        seen = []
        def rj(url, payload, headers, timeout):
            seen.append('response_format' in payload)
            if payload.get('response_format'): raise ProviderError('rechazada', 400)
            return reply('Aquí está: ' + CONTRACT)  # JSON wrapped in prose is still accepted
        with patch.object(engine, 'request_json', side_effect=rj):
            obj, _ = engine.generate('mistral', 'mm', MSGS, consent=True)
        self.assertEqual(seen, [True, False]); self.assertEqual(obj['answer'], 'hola')
        with patch.object(engine, 'request_json', side_effect=ProviderError('limite', 429)):
            with self.assertRaises(ProviderError) as cm: engine.generate('mistral', 'mm', MSGS, consent=True)
        self.assertEqual(cm.exception.code, 429)  # other errors are not retried

    def test_adapter_refuses_without_every_permission(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'DEEPSEEK_API_KEY': KEY, 'VACORE_DEEPSEEK_MODELS': 'ds'})
        with patch.object(engine, 'request_json', return_value=reply()) as rj:
            with self.assertRaisesRegex(VacoreError, 'VACORE_ALLOW_PAID'): engine.generate('deepseek', 'ds', MSGS, consent=True)
            os.environ['VACORE_ALLOW_PAID'] = '1'
            with self.assertRaises(VacoreError): engine.generate('deepseek', 'ds', MSGS, consent=False)          # no consent
            with self.assertRaises(VacoreError): engine.generate('deepseek', 'otro-modelo', MSGS, consent=True)  # model not listed
            del os.environ['DEEPSEEK_API_KEY']
            with self.assertRaisesRegex(VacoreError, 'DEEPSEEK_API_KEY'): engine.generate('deepseek', 'ds', MSGS, consent=True)
            rj.assert_not_called()

    def test_adapter_bad_answers(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GEMINI_API_KEY': KEY, 'VACORE_GEMINI_MODELS': 'g'})
        for bad, regex in ((reply(finish='length'), 'truncada'), (reply(finish='content_filter'), 'bloque'), ({'nope': 1}, 'inesperada'), (reply('no es json'), 'contrato')):
            with patch.object(engine, 'request_json', return_value=bad):
                with self.assertRaisesRegex(VacoreError, regex): engine.generate('gemini', 'g', MSGS, consent=True)

    def test_http_error_text_never_includes_response_body(self):
        import io, urllib.error
        err = urllib.error.HTTPError('https://x', 401, 'no', {}, io.BytesIO(('Incorrect API key ' + KEY).encode()))
        class Opener:
            def open(self, *a, **k): raise err
        with patch('urllib.request.build_opener', return_value=Opener()):
            with self.assertRaises(ProviderError) as cm: engine.request_json('https://x', {})
        self.assertEqual(cm.exception.code, 401); self.assertNotIn(KEY, str(cm.exception))

    def test_local_ollama_error_reason_is_shown_but_remote_never(self):
        import io, urllib.error
        def run(url):
            err = urllib.error.HTTPError(url, 500, 'x', {}, io.BytesIO(b'{"error":"model requires more system memory"}'))
            class Opener:
                def open(self, *a, **k): raise err
            with patch('urllib.request.build_opener', return_value=Opener()):
                with self.assertRaises(ProviderError) as cm: engine.request_json(url, {})
            return str(cm.exception)
        self.assertIn('more system memory', run('http://127.0.0.1:11434/api/chat'))
        self.assertNotIn('more system memory', run('https://api.groq.com/x'))

class RouterTests(unittest.TestCase):
    def models(self, **extra):
        m = {'ollama': {'available': True, 'models': ['qwen2.5-coder:3b']},
             'compat': {'groq': {'available': True, 'models': ['g-model'], 'strengths': {'g-model': 2}},
                        'deepseek': {'available': True, 'models': ['d-model'], 'strengths': {'d-model': 3}}},
             'openai': {'available': False}, 'anthropic': {'available': False}}
        m.update(extra); return m
    def plan(self, mode='review', objective='x', allow=(), consent=False, **kw):
        return router.plan(self.models(), mode, objective, kw.pop('ctx', 100), allow=allow, consent=consent, **kw)
    def names(self, p): return [c['provider'] for c in p['chain']]

    def test_ollama_strength_from_tag(self):
        self.assertEqual([router.ollama_strength(n) for n in ('qwen3:1.7b', 'qwen2.5-coder:3b', 'qwen2.5-coder:7b', 'x:32b', 'mystery')], [1, 1, 2, 3, 1])

    def test_classify(self):
        self.assertEqual(router.classify('tutor', 'explica', 100)['tier'], 1)
        self.assertEqual(router.classify('coder', 'cambia el color', 100)['tier'], 1)
        self.assertEqual(router.classify('review', 'revisa', 100)['tier'], 2)
        c = router.classify('builder', 'Diseña la arquitectura de un backend con ' + 'x' * 400, 20_000)
        self.assertEqual(c['tier'], 3); self.assertTrue(any('avanzado' in r for r in c['reasons']))
        self.assertEqual(router.classify('tutor', 'explica', 50_000, has_selection=True)['tier'], 1)

    def test_local_only_unless_allowed_and_authorised(self):
        self.assertEqual(self.names(self.plan(allow=[], consent=True)), ['ollama'])      # nothing allowed: local only
        p = self.plan(allow=['groq'], consent=False)                                      # allowed but no consent: never remote
        self.assertEqual(self.names(p), ['ollama']); self.assertEqual(p['excluded'], [{'provider': 'groq', 'reason': 'sin tu autorización'}])
        self.assertNotIn('deepseek', json.dumps(p))                                       # not allowed: not even mentioned

    def test_cheapest_that_is_enough_or_best_with_flag(self):
        self.assertEqual(self.names(self.plan('review', allow=['groq', 'deepseek'], consent=True))[0], 'groq')            # tier 2: free and enough
        self.assertEqual(self.names(self.plan('review', allow=['groq', 'deepseek'], consent=True, priority='calidad'))[0], 'deepseek')
        hard = 'arquitectura y seguridad ' + 'x' * 400
        p = self.plan('builder', hard, allow=['groq', 'deepseek'], consent=True)
        self.assertEqual((p['tier'], self.names(p)[0], p['degraded']), (3, 'deepseek', False))
        p = self.plan('builder', hard, allow=['groq'], consent=True)                      # nobody is strong enough
        self.assertEqual((self.names(p), p['degraded']), (['groq', 'ollama'], True))
        self.assertTrue(self.plan('builder', hard, allow=[], consent=False)['degraded'])

    def test_local_wins_when_enough(self):
        p = self.plan('coder', 'cambia el color', allow=['groq', 'deepseek'], consent=True)
        self.assertEqual(self.names(p), ['ollama', 'groq', 'deepseek'])  # cost order: local, free, paid

    def test_cooldown_and_chain_limit(self):
        p = self.plan(allow=['groq', 'deepseek'], consent=True, cooldown={'groq': 100.0}, now=50.0)
        self.assertEqual(self.names(p), ['deepseek', 'ollama'])
        self.assertIn({'provider': 'groq', 'reason': 'en pausa tras un fallo reciente'}, p['excluded'])
        self.assertIn('groq', self.names(self.plan(allow=['groq'], consent=True, cooldown={'groq': 10.0}, now=50.0)))  # pause expired
        self.assertLessEqual(len(self.plan(allow=list(P.REMOTE_IDS), consent=True)['chain']), router.MAX_ATTEMPTS)

    def test_picks_enough_model_inside_a_provider(self):
        m = self.models(compat={'groq': {'available': True, 'models': ['small', 'big'], 'strengths': {'small': 1, 'big': 3}}})
        pick = lambda mode: router.plan(m, mode, 'x', 100, allow=['groq'], consent=True)['chain']
        self.assertEqual([c['model'] for c in pick('tutor') if c['provider'] == 'groq'], ['small'])   # light task: the cheap one
        self.assertEqual([c['model'] for c in pick('review') if c['provider'] == 'groq'], ['big'])    # needs level 2: the strong one

    def test_cooldown_seconds(self):
        self.assertEqual([router.cooldown_seconds(ProviderError('x', c)) for c in (429, 401, 404, 500, 0)], [60, 600, 300, 30, 30])
        self.assertEqual(router.cooldown_seconds(VacoreError('mal contrato')), 0)

class AutoEngineTests(Base):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory(); self.base = Path(self.tmp.name)
        os.environ['VACORE_PROJECTS_DIR'] = str(self.base / 'p'); self.s = Store(self.base / 'd.db'); self.pid = self.s.create_project('Auto')['id']
        self.m = {'ollama': {'available': True, 'models': ['qwen2.5-coder:3b']},
                  'compat': {'groq': {'available': True, 'models': ['g-model'], 'strengths': {'g-model': 2}},
                             'deepseek': {'available': True, 'models': ['d-model'], 'strengths': {'d-model': 3}}},
                  'openai': {'available': False}, 'anthropic': {'available': False}}
        self.calls = []
    def tearDown(self): super().tearDown(); self.tmp.cleanup()
    def wait(self, rid):
        for _ in range(200):
            r = self.s.run(rid)
            if r['status'] not in ('queued', 'running'): return r
            time.sleep(.02)
        self.fail('timeout')
    def engine(self, fail=()):
        def fake(provider, model, messages, consent):
            self.calls.append((provider, model, consent))
            if provider in fail: raise ProviderError('Proveedor respondió HTTP 429 (límite de uso alcanzado).', 429)
            return {'answer': 'ok de ' + provider, 'plan': [], 'changes': []}, {'input_tokens': 5, 'output_tokens': 6}
        return Engine(self.s, fake, lambda: self.m)
    def go(self, e, **body):
        base = {'mode': 'review', 'objective': 'Revisa', 'provider': 'auto', 'files': []}; base.update(body)
        return self.wait(e.start(self.pid, base))

    def test_falls_back_and_pauses_the_failing_provider(self):
        e = self.engine(fail=('groq',))
        r = self.go(e, auto_providers=['groq', 'deepseek'], consent=True)
        self.assertEqual(r['status'], 'completed'); self.assertEqual([c[0] for c in self.calls], ['groq', 'deepseek'])
        route = r['result']['route']
        self.assertEqual([(a['provider'], a['ok']) for a in route['attempts']], [('groq', False), ('deepseek', True)])
        self.assertEqual(r['result']['usage']['served_by'], 'd-model'); self.assertEqual(r['result']['answer'], 'ok de deepseek')
        kinds = [x['kind'] for x in r['events']]; self.assertIn('route', kinds); self.assertIn('fallback', kinds)
        self.calls.clear(); self.go(e, auto_providers=['groq', 'deepseek'], consent=True)
        self.assertEqual([c[0] for c in self.calls], ['deepseek'])  # groq is paused after the 429

    def test_nothing_remote_without_allowlist_even_if_configured(self):
        r = self.go(self.engine())
        self.assertEqual(r['status'], 'completed'); self.assertEqual([(c[0], c[2]) for c in self.calls], [('ollama', False)])

    def test_validation(self):
        e = self.engine()
        with self.assertRaises(VacoreError): self.go(e, auto_providers=['groq'], consent=False)       # allowing cloud needs consent
        with self.assertRaises(VacoreError): self.go(e, auto_providers=['nope'], consent=True)
        with self.assertRaises(VacoreError): self.go(e, auto_providers=['groq', 'groq'], consent=True)
        with self.assertRaises(VacoreError): self.go(e, priority='gratis')
        self.assertEqual(self.calls, [])

    def test_all_fail_reports_clearly_and_changes_nothing(self):
        r = self.go(self.engine(fail=('ollama', 'groq', 'deepseek')), auto_providers=['groq', 'deepseek'], consent=True)
        self.assertEqual(r['status'], 'failed'); self.assertIn('Ningún proveedor', r['error']); self.assertEqual(r['changes'], [])

    def test_no_model_available(self):
        self.m['ollama'] = {'available': False, 'models': []}
        r = self.go(self.engine()); self.assertEqual(r['status'], 'failed'); self.assertIn('No hay ningún modelo', r['error'])

    def test_direct_compat_provider_requires_permissions(self):
        e = Engine(self.s, lambda *a: ({'answer': 'x', 'changes': []}, {}))
        with self.assertRaises(VacoreError): self.go(e, provider='groq', model='g-model', consent=True)   # not configured
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': KEY, 'VACORE_GROQ_MODELS': 'g-model'})
        with self.assertRaises(VacoreError): self.go(e, provider='groq', model='g-model', consent=False)  # no consent
        self.assertEqual(self.go(e, provider='groq', model='g-model', consent=True)['status'], 'completed')

class RoutingHttpTests(Base):
    def test_models_endpoint_lists_all_providers_without_keys(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': KEY, 'VACORE_GROQ_MODELS': 'g'})
        tmp = tempfile.TemporaryDirectory()
        try:
            srv = Server(0, Store(Path(tmp.name) / 'd.db')); t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
            req = urllib.request.Request(f'http://127.0.0.1:{srv.server_port}/api/models', headers={'X-Vacore-Token': srv.token})
            with urllib.request.urlopen(req, timeout=5) as r: body = r.read().decode()
            data = json.loads(body); self.assertEqual(set(data['compat']), set(P.COMPAT)); self.assertTrue(data['compat']['groq']['available'])
            self.assertFalse(data['compat']['gemini']['available']); self.assertNotIn(KEY, body)
        finally: srv.shutdown(); srv.server_close(); t.join(); tmp.cleanup()

if __name__ == '__main__': unittest.main()
