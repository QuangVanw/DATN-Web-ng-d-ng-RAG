import unittest
from unittest.mock import patch

import models
import rag
from app import create_app, retrieval_chunks
from pymysql.err import OperationalError


class CloudPathsTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(dict(TESTING=True, CLOUD=True, SECRET_KEY="x" * 40))
        self.client = self.app.test_client()

    def test_metadata_checks_need_no_cloud_connection(self):
        with self.app.app_context(), patch("models.connection") as connect:
            self.assertTrue(models.accounts_ready())
            self.assertTrue(models.supports_chunk_pages())
            self.assertTrue(models.supports_docx())
            connect.assert_not_called()

    def test_skip_unsearchable_question(self):
        with patch("models.retrieval_rows") as rows:
            self.assertEqual(rag.retrieve("là gì?", retrieval_chunks({})), [])
            rows.assert_not_called()

    def test_owned_download_uses_one_query(self):
        with patch("models.connection") as connect:
            cursor = connect.return_value.cursor.return_value.__enter__.return_value
            models.download_record(8, dict(id=2, role="user"))
            cursor.execute.assert_called_once()
            sql, params = cursor.execute.call_args.args
            self.assertIn("d.user_id = %s", sql)
            self.assertEqual(params, (8, 2))

    def test_request_closes_connection_on_error(self):
        with patch("models.pymysql.connect") as connect:
            db = connect.return_value
            db.cursor.side_effect = OperationalError(2003, "private detail")
            with self.client.session_transaction() as session:
                session["user_id"] = 9
            with self.assertLogs(self.app.logger, "ERROR"):
                response = self.client.get("/documents")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private detail", response.text)
            db.close.assert_called_once()

    def test_sensitive_pages_and_versioned_asset_cache(self):
        self.assertTrue(self.client.get("/login").cache_control.no_store)
        response = self.client.get("/static/js/main.js?v=1")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.cache_control.public)
        finally:
            response.close()
