# SPDX-License-Identifier: AGPL-3.0-or-later
import io
import ssl
import sys
import unittest
from pathlib import Path
from urllib.error import URLError
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app

class TLS(unittest.TestCase):
    def test_default_verifies(self):
        ctx=app.tls_context()
        self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
    def test_explicit_bundle(self):
        with patch.object(app,'CA_BUNDLE','custom.pem'),patch('app.ssl.create_default_context') as context:
            app.tls_context()
            context.assert_called_once_with(cafile='custom.pem')
    def test_api_uses_context(self):
        with patch('app.urlopen',return_value=io.BytesIO(b'{"query":{}}')) as fetch,patch('app.tls_context') as context:
            self.assertEqual(app.api({}),{'query':{}})
            self.assertIs(fetch.call_args.kwargs['context'],context.return_value)
    def test_failed_cert_no_insecure_retry(self):
        error=URLError(ssl.SSLCertVerificationError('certificate has expired'))
        with patch('app.urlopen',side_effect=error) as fetch:
            with self.assertRaises(URLError):app.api({})
            self.assertEqual(fetch.call_count,1)
        self.assertIn('certifi',app.connection_error(error))
    def test_connection_check_does_not_open_database(self):
        with patch('sys.argv',['app.py','--check-connection']),patch('app.api',return_value={'query':{'general':{'sitename':'Wikipedia'}}}),patch('app.Store') as store,patch('builtins.print'):
            app.main()
            store.assert_not_called()
