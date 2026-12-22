import os, tempfile, time, unittest
from pathlib import Path
from vacore import inventory
from vacore.core import VacoreError

def mk(root, name, files, age_days=0, git_url=None):
    d = Path(root) / name
    for f in files:
        p = d / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('x')
        t = time.time() - age_days * 86400; os.utime(p, (t, t))
    if git_url:
        (d / '.git').mkdir(exist_ok=True); (d / '.git' / 'config').write_text(f'[remote "origin"]\n\turl = {git_url}\n')
    return d

class InventoryTests(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
    def tearDown(self): self.tmp.cleanup()
    def by(self, r): return {p['name']: p for p in r['projects']}

    def test_classifies_active_dormant_and_empty(self):
        mk(self.root, 'vivo', ['index.html', 'app.js', 'style.css'], 3)
        mk(self.root, 'vacio', ['index.html'], 3)
        mk(self.root, 'viejo', ['index.html', 'a.js', 'b.js'], 400)
        r = self.by(inventory.scan(self.root))
        self.assertEqual(r['vivo']['advice'], 'Conservar'); self.assertEqual(r['vacio']['advice'], 'Archivar'); self.assertEqual(r['viejo']['advice'], 'Archivar')

    def test_dormant_with_tests_is_reviewed(self):
        mk(self.root, 'serio', ['package.json', 'src/a.js', 'src/b.js', 'tests/a.test.js'] + [f'src/m{i}.js' for i in range(14)], 100)
        self.assertEqual(self.by(inventory.scan(self.root))['serio']['advice'], 'Revisar')

    def test_copies_by_name_and_by_remote(self):
        mk(self.root, 'tienda', ['index.html', 'a.js', 'b.js'], 2)
        mk(self.root, 'tienda-copy', ['index.html', 'a.js', 'b.js'], 30)
        mk(self.root, 'otra', ['index.html', 'a.js', 'b.js'], 5, 'https://usuario:secreto@github.com/yo/misma.git')
        mk(self.root, 'otra-distinto-nombre', ['index.html', 'a.js', 'b.js'], 50, 'git@github.com:yo/misma.git')
        r = self.by(inventory.scan(self.root))
        self.assertEqual(r['tienda-copy']['copy_of'], 'tienda'); self.assertEqual(r['tienda-copy']['advice'], 'Archivar')
        self.assertEqual(r['otra-distinto-nombre']['copy_of'], 'otra'); self.assertEqual(r['otra']['advice'], 'Conservar')
        self.assertNotIn('secreto', str(r))

    def test_finds_nested_projects_and_skips_node_modules(self):
        mk(self.root, 'padre/hijo', ['index.html', 'a.js', 'b.js'], 1)
        mk(self.root, 'padre/hijo/node_modules/lib', ['package.json', 'x.js'], 1)
        r = inventory.scan(self.root)
        self.assertEqual([p['name'] for p in r['projects']], ['hijo'])

    def test_bad_paths(self):
        with self.assertRaises(VacoreError): inventory.scan(os.path.join(self.root, 'no-existe'))
        with self.assertRaises(VacoreError): inventory.scan(Path(self.root).anchor)

if __name__ == '__main__': unittest.main()
