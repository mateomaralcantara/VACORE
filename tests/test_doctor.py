import os, unittest
from unittest.mock import patch
from vacore import doctor
from vacore.providers import ProviderError

KEYS = ('VACORE_ALLOW_REMOTE', 'VACORE_ALLOW_PAID', 'GROQ_API_KEY', 'VACORE_GROQ_MODELS', 'DEEPSEEK_API_KEY', 'VACORE_DEEPSEEK_MODELS',
        'OPENAI_API_KEY', 'VACORE_OPENAI_MODEL', 'ANTHROPIC_API_KEY', 'VACORE_ANTHROPIC_MODEL')

class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=False); self.env.start()
        for k in KEYS: os.environ.pop(k, None)
    def tearDown(self): self.env.stop()
    def row(self, pid, live=False): return next(r for r in doctor.rows(live) if r['id'] == pid)

    def test_missing_settings_are_named_without_values(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': 'sk-secret-123'})
        r = self.row('groq'); self.assertEqual(r['gaps'], ['VACORE_GROQ_MODELS'])
        self.assertNotIn('sk-secret-123', doctor.report())

    def test_ready_and_paid_gap(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': 'k', 'VACORE_GROQ_MODELS': 'a', 'DEEPSEEK_API_KEY': 'k', 'VACORE_DEEPSEEK_MODELS': 'b'})
        self.assertEqual(self.row('groq')['gaps'], [])
        self.assertEqual(self.row('deepseek')['gaps'], ['VACORE_ALLOW_PAID=1'])

    def test_live_checks_models_and_never_runs_without_consent(self):
        os.environ.update({'GROQ_API_KEY': 'k', 'VACORE_GROQ_MODELS': 'a,b'})
        with patch.object(doctor, 'request_json', side_effect=AssertionError('no red sin VACORE_ALLOW_REMOTE')):
            self.assertIsNone(self.row('groq', live=True)['live'])
        os.environ['VACORE_ALLOW_REMOTE'] = '1'
        with patch.object(doctor, 'request_json', return_value={'data': [{'id': 'a'}, {'id': 'z'}]}) as rj:
            ok, text, ids = self.row('groq', live=True)['live']
        self.assertFalse(ok); self.assertIn('confirmados: a', text); self.assertIn('NO aparecen', text); self.assertTrue(rj.call_args[0][0].endswith('/models')); self.assertEqual(ids, ['a', 'z'])

    def test_live_error_hint_and_gemini_prefix(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': 'k', 'VACORE_GROQ_MODELS': 'a'})
        with patch.object(doctor, 'request_json', side_effect=ProviderError('Proveedor respondió HTTP 401.', 401)):
            self.assertIn('inválida', self.row('groq', live=True)['live'][1])
        self.assertEqual(doctor._ids({'data': [{'id': 'models/gemini-x'}]}), {'gemini-x'})

    def test_listing_filters_non_chat_and_openrouter_free(self):
        os.environ.update({'VACORE_ALLOW_REMOTE': '1', 'GROQ_API_KEY': 'k', 'VACORE_GROQ_MODELS': 'a'})
        with patch.object(doctor, 'request_json', return_value={'data': [{'id': 'a'}, {'id': 'whisper-large'}, {'id': 'text-embedding-x'}]}):
            text = doctor.report(live=True, listing=True)
        self.assertIn('IDs disponibles (1', text); self.assertNotIn('whisper', text)
        self.assertEqual(doctor._chat_ids('openrouter', ['x/y', 'x/z:free']), ['x/z:free'])

    def test_claude_model_with_commas_is_flagged(self):
        os.environ['VACORE_ANTHROPIC_MODEL'] = 'claude-sonnet-5-5,claude-opus-5-5'
        self.assertTrue(any('UN solo modelo' in g for g in self.row('anthropic')['gaps']))
        os.environ['VACORE_ANTHROPIC_MODEL'] = 'claude-sonnet-5-5'
        self.assertFalse(any('UN solo modelo' in g for g in self.row('anthropic')['gaps']))

if __name__ == '__main__': unittest.main()
