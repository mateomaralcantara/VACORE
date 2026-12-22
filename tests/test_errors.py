import unittest
from vacore.engine import request_json
from vacore.providers import ProviderError

class ConnectionReasonTests(unittest.TestCase):
    def test_refused_connection_is_explained(self):
        with self.assertRaises(ProviderError) as cm: request_json('http://127.0.0.1:1/api/tags', timeout=2)
        self.assertIn('no está activo', str(cm.exception)); self.assertNotIn('127.0.0.1', str(cm.exception))

if __name__ == '__main__': unittest.main()
