"""The optional .env file: names only, whitelist, no override, no secrets in output."""
import io, os, tempfile, unittest, contextlib
from pathlib import Path
from unittest.mock import patch
from vacore import envfile, providers as P

SECRET = 'SECRET-VALUE-DO-NOT-PRINT-987'

class EnvFileTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ); self.env.start()
        for k in list(os.environ):
            if k.startswith('VACORE_') or k.endswith('_API_KEY') or k in ('PATH_TEST', 'PYTHONPATH', 'HTTPS_PROXY'): del os.environ[k]
        self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name) / '.env'
    def tearDown(self): self.env.stop(); self.tmp.cleanup()

    def test_parse_forms(self):
        text = '\n'.join(['# comentario', '', 'GROQ_API_KEY=abc', 'export VACORE_ALLOW_REMOTE=1', 'VACORE_GROQ_MODELS="m1@2, m2"',
                          "MISTRAL_API_KEY='k y'", 'VACORE_PROJECTS_DIR=C:\\Users\\yo\\Proy # comentario', 'DEEPSEEK_API_KEY=', 'sin igual', ' CEREBRAS_API_KEY = espacios '])
        pairs, ignored = envfile.parse(text)
        self.assertEqual(dict(pairs), {'GROQ_API_KEY': 'abc', 'VACORE_ALLOW_REMOTE': '1', 'VACORE_GROQ_MODELS': 'm1@2, m2', 'MISTRAL_API_KEY': 'k y',
                                       'VACORE_PROJECTS_DIR': 'C:\\Users\\yo\\Proy', 'CEREBRAS_API_KEY': 'espacios'})  # empty values are skipped
        self.assertEqual(ignored, [])

    def test_only_known_names_are_accepted(self):
        self.path.write_text('PYTHONPATH=/evil\nHTTPS_PROXY=http://evil\nPATH=/x\nlowercase=1\nGROQ_API_KEY=ok\nVACORE_ALLOW_REMOTE=1\n', encoding='utf-8')
        r = envfile.load(self.path)
        self.assertEqual(sorted(r['loaded']), ['GROQ_API_KEY', 'VACORE_ALLOW_REMOTE']); self.assertEqual(sorted(r['ignored']), ['HTTPS_PROXY', 'PATH', 'PYTHONPATH', 'lowercase'])
        self.assertNotIn('PYTHONPATH', os.environ); self.assertNotIn('HTTPS_PROXY', os.environ)

    def test_real_environment_wins(self):
        os.environ['GROQ_API_KEY'] = 'from-shell'; self.path.write_text('GROQ_API_KEY=from-file\nGEMINI_API_KEY=g\n', encoding='utf-8')
        r = envfile.load(self.path)
        self.assertEqual(os.environ['GROQ_API_KEY'], 'from-shell'); self.assertEqual(r['skipped'], ['GROQ_API_KEY']); self.assertEqual(r['loaded'], ['GEMINI_API_KEY'])

    def test_windows_bom_and_crlf(self):
        self.path.write_bytes(b'\xef\xbb\xbfGROQ_API_KEY=abc\r\nVACORE_GROQ_MODELS=m\r\n')
        self.assertEqual(envfile.load(self.path)['loaded'], ['GROQ_API_KEY', 'VACORE_GROQ_MODELS']); self.assertEqual(os.environ['GROQ_API_KEY'], 'abc')

    def test_bad_files_are_ignored_with_a_message(self):
        self.assertEqual(envfile.load(self.path), {'loaded': [], 'ignored': [], 'skipped': [], 'problem': None})  # missing file is fine
        self.path.write_text('GROQ_API_KEY=' + 'x' * 70_000, encoding='utf-8'); r = envfile.load(self.path)
        self.assertEqual(r['loaded'], []); self.assertIn('demasiado grande', r['problem'])
        self.path.write_bytes(b'\xff\xfe\x00bad'); self.assertIn('UTF-8', envfile.load(self.path)['problem'])
        self.path.unlink(); target = Path(self.tmp.name) / 'real'; target.write_text('GROQ_API_KEY=x', encoding='utf-8')
        try: self.path.symlink_to(target)
        except OSError: return
        self.assertIn('no es un archivo normal', envfile.load(self.path)['problem']); self.assertNotIn('GROQ_API_KEY', os.environ)

    def test_values_never_appear_in_output(self):
        self.path.write_text(f'GROQ_API_KEY={SECRET}\nPATH={SECRET}\nVACORE_ALLOW_REMOTE=1\n', encoding='utf-8')
        r = envfile.load(self.path); text = '\n'.join(envfile.describe(r))
        self.assertNotIn(SECRET, repr(r)); self.assertNotIn(SECRET, text); self.assertIn('GROQ_API_KEY', text)

    def test_file_activates_a_provider(self):
        self.path.write_text(f'VACORE_ALLOW_REMOTE=1\nGROQ_API_KEY={SECRET}\nVACORE_GROQ_MODELS=llama-x@3\n', encoding='utf-8')
        self.assertFalse(P.status('groq')['available']); envfile.load(self.path)
        self.assertTrue(P.status('groq')['available']); self.assertEqual(P.status('groq')['strengths'], {'llama-x': 3})

    def test_example_file_is_safe_and_ignored_by_git(self):
        root = Path(__file__).resolve().parent.parent
        self.assertIn('.env', (root / '.gitignore').read_text(encoding='utf-8').split())
        text = (root / '.env.example').read_text(encoding='utf-8')
        for line in text.splitlines():
            if line.strip() and not line.startswith('#'):
                name, _, value = line.partition('=')
                self.assertTrue(envfile.allowed(name), name); self.assertEqual(value, '', name + ' must ship empty')

if __name__ == '__main__': unittest.main()
