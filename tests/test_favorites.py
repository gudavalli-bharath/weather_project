import unittest
from unittest.mock import Mock, patch

from mysql.connector import Error as MySQLError, IntegrityError

from app import create_app


class FavoriteRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True})
        self.client = self.app.test_client()

    def test_create_requires_valid_json_fields(self):
        response = self.client.post("/api/favorites", json={"city": "", "country": "IN"})
        self.assertEqual(response.status_code, 400)

    def test_create_rejects_malformed_json(self):
        response = self.client.post(
            "/api/favorites", data="{invalid", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    @patch("routes.favorites.database.cursor")
    def test_create_returns_record(self, cursor_context):
        db_cursor = Mock()
        db_cursor.lastrowid = 7
        db_cursor.fetchone.return_value = {
            "id": 7,
            "city": "Vijayawada",
            "country": "IN",
            "nickname": "Home",
            "created_at": "2026-01-01",
        }
        cursor_context.return_value.__enter__.return_value = (Mock(), db_cursor)
        cursor_context.return_value.__exit__.return_value = False
        response = self.client.post(
            "/api/favorites",
            json={"city": " Vijayawada ", "country": "in", "nickname": "Home"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["id"], 7)
        self.assertEqual(db_cursor.execute.call_args_list[0].args[1], ("Vijayawada", "IN", "Home"))

    @patch("routes.favorites.database.cursor")
    def test_create_duplicate_returns_conflict(self, cursor_context):
        db_cursor = Mock()
        db_cursor.execute.side_effect = IntegrityError("duplicate")
        cursor_context.return_value.__enter__.return_value = (Mock(), db_cursor)
        cursor_context.return_value.__exit__.return_value = False
        response = self.client.post(
            "/api/favorites", json={"city": "Vijayawada", "country": "IN"}
        )
        self.assertEqual(response.status_code, 409)

    @patch("routes.favorites.database.cursor")
    def test_read_missing_favorite_returns_404(self, cursor_context):
        db_cursor = Mock()
        db_cursor.fetchone.return_value = None
        cursor_context.return_value.__enter__.return_value = (Mock(), db_cursor)
        cursor_context.return_value.__exit__.return_value = False
        response = self.client.get("/api/favorites/999")
        self.assertEqual(response.status_code, 404)

    @patch("routes.favorites.database.cursor")
    def test_update_missing_favorite_returns_404(self, cursor_context):
        db_cursor = Mock()
        db_cursor.rowcount = 0
        db_cursor.fetchone.return_value = None
        cursor_context.return_value.__enter__.return_value = (Mock(), db_cursor)
        cursor_context.return_value.__exit__.return_value = False
        response = self.client.put(
            "/api/favorites/999",
            json={"city": "Vijayawada", "country": "IN"},
        )
        self.assertEqual(response.status_code, 404)

    @patch("routes.favorites.database.cursor")
    def test_delete_missing_favorite_returns_404(self, cursor_context):
        db_cursor = Mock()
        db_cursor.rowcount = 0
        cursor_context.return_value.__enter__.return_value = (Mock(), db_cursor)
        cursor_context.return_value.__exit__.return_value = False
        response = self.client.delete("/api/favorites/999")
        self.assertEqual(response.status_code, 404)

    @patch("routes.favorites.database.cursor")
    def test_database_failure_returns_safe_message(self, cursor_context):
        cursor_context.side_effect = MySQLError("private database detail")
        response = self.client.get("/api/favorites")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("private database detail", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
