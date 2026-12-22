import os, tempfile, unittest
from pathlib import Path
from vacore import folders
from vacore.core import VacoreError

class FolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.r = Path(self.tmp.name)
        (self.r / 'Zeta').mkdir(); (self.r / 'alfa' / 'app').mkdir(parents=True); (self.r / 'alfa' / 'index.html').write_text('x')
        (self.r / '.oculta').mkdir(); (self.r / 'archivo.txt').write_text('x')
    def tearDown(self): self.tmp.cleanup()

    def test_lists_only_visible_folders_sorted_and_flags_projects(self):
        b = folders.browse(str(self.r)); names = [f['name'] for f in b['folders']]
        self.assertEqual(names, ['alfa', 'Zeta']); self.assertNotIn('archivo.txt', str(b))
        self.assertTrue(next(f for f in b['folders'] if f['name'] == 'alfa')['project']); self.assertFalse(b['is_project'])
        self.assertTrue(folders.browse(str(self.r / 'alfa'))['is_project'])

    def test_parent_and_roots(self):
        self.assertEqual(folders.browse(str(self.r / 'alfa'))['parent'], str(self.r))
        top = folders.browse(Path(self.r.anchor)); self.assertEqual(top['parent'], '')
        self.assertTrue(folders.browse('')['folders'])

    def test_errors(self):
        with self.assertRaises(VacoreError): folders.browse(str(self.r / 'no-existe'))
        with self.assertRaises(VacoreError): folders.browse(str(self.r / 'archivo.txt'))

if __name__ == '__main__': unittest.main()
