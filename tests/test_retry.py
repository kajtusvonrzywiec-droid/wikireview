# SPDX-License-Identifier: AGPL-3.0-or-later
import io
import sys
import ssl
import unittest
from pathlib import Path
from urllib.error import URLError, HTTPError
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app

class Retry(unittest.TestCase):
    def setUp(self):
        self.clock=patch('app.time.monotonic',return_value=100);self.clock.start();self.addCleanup(self.clock.stop)
        self.sleep=patch('app.time.sleep');self.s=self.sleep.start();self.addCleanup(self.sleep.stop)
        self.cool=patch.object(app,'API_NEXT',0);self.cool.start();self.addCleanup(self.cool.stop)
        self.context=patch('app.tls_context');self.context.start();self.addCleanup(self.context.stop)
    def test_reset_recovers_same_request(self):
        with patch('app.urlopen',side_effect=[URLError(ConnectionResetError(10054,'reset')),io.BytesIO(b'{"query":{}}')]) as f:
            self.assertEqual(app.api({'gorcontinue':'next'}),{'query':{}})
            self.assertEqual(f.call_count,2);self.assertIs(f.call_args_list[0].args[0],f.call_args_list[1].args[0]);self.s.assert_called_once_with(5)
    def test_retry_after(self):
        with patch('app.urlopen',side_effect=[HTTPError(app.API,429,'rate',{'Retry-After':'12'},None),io.BytesIO(b'{}')]):
            app.api({});self.s.assert_called_once_with(12)
    def test_maxlag(self):
        with patch('app.urlopen',side_effect=[io.BytesIO(b'{"error":{"code":"maxlag"}}'),io.BytesIO(b'{}')]):
            app.api({});self.s.assert_called_once_with(5)
    def test_bounded_retries(self):
        with patch('app.urlopen',side_effect=URLError(ConnectionResetError())) as f:
            with self.assertRaises(RuntimeError): app.api({})
            self.assertEqual(f.call_count,4);self.assertEqual([x.args[0] for x in self.s.call_args_list],[5,10,20])
    def test_long_retry_after_no_more_requests(self):
        with patch('app.urlopen',side_effect=HTTPError(app.API,503,'busy',{'Retry-After':'120'},None)) as f:
            with self.assertRaises(RuntimeError):app.api({})
            with self.assertRaises(RuntimeError):app.api({})
            self.assertEqual(f.call_count,1);self.s.assert_not_called()
    def test_forbidden_no_retry(self):
        with patch('app.urlopen',side_effect=HTTPError(app.API,403,'denied',{},None)) as f:
            with self.assertRaises(HTTPError):app.api({})
            self.assertEqual(f.call_count,1)
    def test_certificate_no_retry(self):
        with patch('app.urlopen',side_effect=URLError(ssl.SSLCertVerificationError('expired'))) as f:
            with self.assertRaises(URLError):app.api({})
            self.assertEqual(f.call_count,1)
    def test_winerror_wrapped(self):
        error=OSError('reset');error.winerror=10054
        self.assertTrue(app.transient(URLError(error)))
