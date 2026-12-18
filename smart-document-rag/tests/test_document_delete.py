from html import escape
import unittest
from unittest.mock import patch

from pymysql.err import OperationalError

import models
from app import create_app


class DocumentDeleteTest(unittest.TestCase):
    def setUp(self):
        app = create_app({"TESTING": True, "CLOUD": False, "SECRET_KEY": "test"})
        self.client = app.test_client()
        self.account = {"id": 3, "role": "user", "username": "tester", "fullname": "Tester"}
        self.filename = 'A <"test">.pdf'
        with self.client.session_transaction() as session:
            session.update(user_id=self.account["id"], csrf_token="valid")
        self.start_patch("models.accounts_ready", return_value=True)
        self.start_patch("models.load_account", return_value=self.account)
        self.start_patch("models.list_documents", return_value=[])
        self.start_patch("app.Path.unlink")
        self.delete = self.start_patch("models.delete_document", return_value=self.filename)
        self.start_patch("flask.logging.default_handler.emit")

    def start_patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def post_delete(self, token="valid"):
        return self.client.post(
            "/documents/7/delete", data={"csrf_token": token}, follow_redirects=True
        )

    def test_success_displays_filename_once_and_refreshes_empty_list(self):
        response = self.post_delete()
        self.assertEqual(response.history[0].status_code, 303)
        self.assertEqual(response.status_code, 200)
        self.delete.assert_called_once_with(7, self.account | {"legacy": False})
        self.assertIn("Xóa tài liệu thành công", response.text)
        self.assertIn(escape(self.filename).replace("&quot;", "&#34;"), response.text)
        self.assertIn('data-document-stat="all">0</dd>', response.text)
        self.assertIn("Bạn chưa có tài liệu nào", response.text)
        self.assertNotIn("Xóa tài liệu thành công", self.client.get("/documents").text)

    def test_json_delete_confirms_removal_and_escapes_toast(self):
        response = self.client.post(
            "/documents/7/delete", data={"csrf_token": "valid"}, headers={"Accept": "application/json"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["removed"])
        self.assertIn("Xóa tài liệu thành công", response.json["toast"])
        self.assertIn("&lt;", response.json["toast"])

    def test_json_delete_rejects_invalid_csrf_without_removal(self):
        response = self.client.post(
            "/documents/7/delete", data={"csrf_token": "invalid"}, headers={"Accept": "application/json"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json["removed"])
        self.delete.assert_not_called()

    def test_missing_or_forbidden_document_shows_error(self):
        self.delete.return_value = None
        response = self.post_delete()
        self.assertIn("không có quyền xóa", response.text)
        self.assertIn("sd-toast--error", response.text)

    def test_csrf_prevents_delete(self):
        response = self.post_delete("invalid")
        self.delete.assert_not_called()
        self.assertIn("Phiên biểu mẫu đã hết hạn", response.text)
        self.assertNotIn("Xóa tài liệu thành công", response.text)

    def test_database_error_shows_error(self):
        self.delete.side_effect = OperationalError("delete failed")
        response = self.post_delete()
        self.assertIn("sd-toast--error", response.text)
        self.assertNotIn("Xóa tài liệu thành công", response.text)

    def test_file_cleanup_error_reports_partial_result(self):
        with patch("app.Path.unlink", side_effect=PermissionError):
            response = self.post_delete()
        self.assertIn("chưa dọn được tệp gốc", response.text)
        self.assertNotIn("Xóa tài liệu thành công", response.text)


class DocumentDeleteModelTest(unittest.TestCase):
    @patch("models.connection")
    def test_locks_and_deletes_only_a_document_in_scope(self, connection):
        db = connection.return_value
        cursor = db.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"filename": "A.pdf"}
        cursor.execute.return_value = 1
        self.assertEqual(models.delete_document(7, {"id": 3, "role": "user"}), "A.pdf")
        lookup, delete = cursor.execute.call_args_list
        for statement in (lookup, delete):
            sql, params = statement.args
            self.assertIn("d.user_id = %s", sql)
            self.assertEqual(params, (7, 3))
        self.assertIn("FOR UPDATE", lookup.args[0])
        db.commit.assert_called_once()

    @patch("models.connection")
    def test_missing_document_rolls_back(self, connection):
        db = connection.return_value
        cursor = db.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = None
        self.assertIsNone(models.delete_document(7, {"id": 3, "role": "user"}))
        cursor.execute.assert_called_once()
        db.rollback.assert_called_once()
        db.commit.assert_not_called()
