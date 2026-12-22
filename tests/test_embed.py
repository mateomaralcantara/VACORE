import tempfile, threading, unittest, urllib.request
from pathlib import Path
from vacore.core import Store
from vacore.server import Server

class EmbedTests(unittest.TestCase):
    def head(self, embed, path='/'):
        with tempfile.TemporaryDirectory() as d:
            srv = Server(0, Store(str(Path(d) / 's.sqlite3')), embed=embed)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{srv.server_port}{path}') as r: return dict(r.headers), r.read().decode()
            finally: srv.shutdown(); srv.server_close()

    def test_by_default_nobody_can_frame_the_studio(self):
        h, _ = self.head(False)
        self.assertEqual(h['X-Frame-Options'], 'DENY'); self.assertIn("frame-ancestors 'none'", h['Content-Security-Policy'])

    def test_embed_lets_only_the_vscode_webview_frame_it(self):
        h, body = self.head(True)
        self.assertNotIn('X-Frame-Options', h); self.assertIn('frame-ancestors vscode-webview:', h['Content-Security-Policy'])
        self.assertIn("script-src 'self'", h['Content-Security-Policy']); self.assertIn('name="vacore-token" content="', body)

    def test_extension_can_read_the_token_from_the_page(self):
        import re
        _, body = self.head(True)
        self.assertTrue(re.search(r'<meta\s+name="vacore-token"\s+content="[0-9a-f]{64}"', body))

if __name__ == '__main__': unittest.main()
