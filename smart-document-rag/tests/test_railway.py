import ssl
import unittest

import pymysql

from config import cloud_settings


class RailwayConfigTest(unittest.TestCase):
    def setUp(self):
        self.values = dict(MYSQL_HOST="example.proxy.rlwy.net", MYSQL_PORT="15123",
                           MYSQL_DATABASE="railway", MYSQL_USER="demo", MYSQL_PASSWORD="dummy")

    def test_public_tcp_tls(self):
        config = cloud_settings(self.values)
        self.assertEqual(config["MYSQL_PORT"], 15123)
        db = pymysql.connect(defer_connect=True, **config["MYSQL_TLS"])
        self.assertTrue(db.ssl)
        self.assertTrue(db.ctx.check_hostname)
        self.assertEqual(db.ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreaterEqual(db.ctx.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_url_decoding(self):
        config = cloud_settings(dict(MYSQL_PUBLIC_URL="mysql://demo:a%23b@example.proxy.rlwy.net:1234/railway"))
        self.assertEqual(config["MYSQL_PASSWORD"], "a#b")

    def test_no_local_fallback(self):
        for host in ("mysql.railway.internal", "localhost", "127.0.0.1", "", "host:1234"):
            with self.assertRaises(RuntimeError):
                cloud_settings(dict(self.values, MYSQL_HOST=host))
        with self.assertRaises(RuntimeError):
            cloud_settings({})
        with self.assertRaises(RuntimeError):
            cloud_settings(dict(MYSQL_PUBLIC_URL="mysql://${{MYSQLUSER}}:${{MYSQLPASSWORD}}@host:123/db"))

    def test_pin_requires_ca_and_valid_digest(self):
        for ca, pin in ((None, "1" * 64), ("invalid", "invalid")):
            with self.assertRaises(RuntimeError):
                cloud_settings(dict(self.values, MYSQL_SSL_CA_PEM=ca, MYSQL_SSL_CERT_SHA256=pin))

    def test_pin_rejects_wrong_peer_before_authentication(self):
        from unittest.mock import patch
        from config import PinnedMySQLContext

        context = PinnedMySQLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.expected_digest = bytes(32)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        with patch.object(ssl.SSLContext, "wrap_socket") as wrap:
            peer = wrap.return_value
            peer.getpeercert.return_value = b"different certificate"
            with self.assertRaises(ssl.SSLCertVerificationError):
                context.wrap_socket(None)
            peer.close.assert_called_once()
