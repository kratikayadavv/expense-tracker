import re
import tempfile
import unittest
from pathlib import Path

from app import create_app


class ExpenseTrackerTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = str(Path(self.temp_dir.name) / "test.db")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.database_path,
                "SECRET_KEY": "test-secret-key",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def csrf_token(self, response):
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def register(self, name, email):
        page = self.client.get("/register")
        return self.client.post(
            "/register",
            data={
                "csrf_token": self.csrf_token(page),
                "name": name,
                "email": email,
                "password": "secure-pass-123",
                "password_confirmation": "secure-pass-123",
            },
            follow_redirects=True,
        )

    def login(self, email):
        page = self.client.get("/login")
        return self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token(page),
                "email": email,
                "password": "secure-pass-123",
            },
            follow_redirects=True,
        )

    def add_expense(self, description, amount="25.50"):
        page = self.client.get("/expenses/new")
        return self.client.post(
            "/expenses/new",
            data={
                "csrf_token": self.csrf_token(page),
                "date": "2026-11-15",
                "category": "Food",
                "description": description,
                "amount": amount,
            },
            follow_redirects=True,
        )

    def test_registration_login_and_personal_expense_crud(self):
        response = self.register("Avery Rose", "avery@example.com")
        self.assertIn(b"account is ready", response.data)
        self.assertIn(b"Sign in", response.data)

        response = self.login("avery@example.com")
        self.assertIn(b"Good to see you, Avery", response.data)
        response = self.add_expense("Market groceries")
        self.assertIn(b"Expense added successfully", response.data)
        self.assertIn(b"Market groceries", response.data)
        self.assertIn(b"25.50", response.data)

        response = self.client.get("/expenses?q=Market&category=Food")
        self.assertIn(b"Market groceries", response.data)
        response = self.client.get("/dashboard")
        self.assertIn(b"25.50", response.data)

        with self.app.app_context():
            from app import get_db

            expense_id = get_db().execute(
                "SELECT id FROM expenses WHERE description = ?",
                ("Market groceries",),
            ).fetchone()["id"]

        edit_page = self.client.get("/expenses/{}/edit".format(expense_id))
        response = self.client.post(
            "/expenses/{}/edit".format(expense_id),
            data={
                "csrf_token": self.csrf_token(edit_page),
                "date": "2026-11-16",
                "category": "Shopping",
                "description": "Updated groceries",
                "amount": "35.00",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Expense updated successfully", response.data)
        self.assertIn(b"Updated groceries", response.data)

        delete_page = self.client.get("/expenses")
        response = self.client.post(
            "/expenses/{}/delete".format(expense_id),
            data={"csrf_token": self.csrf_token(delete_page)},
            follow_redirects=True,
        )
        self.assertIn(b"Expense deleted", response.data)
        self.assertIn(b"No transactions found", response.data)

        logout_page = self.client.get("/dashboard")
        response = self.client.post(
            "/logout",
            data={"csrf_token": self.csrf_token(logout_page)},
            follow_redirects=True,
        )
        self.assertIn(b"You have been logged out", response.data)
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_users_cannot_access_or_change_another_users_expenses(self):
        self.register("Avery", "avery@example.com")
        self.login("avery@example.com")
        self.add_expense("Private lunch")
        with self.app.app_context():
            from app import get_db

            expense_id = get_db().execute(
                "SELECT id FROM expenses WHERE description = ?", ("Private lunch",)
            ).fetchone()["id"]

        self.client.post(
            "/logout",
            data={"csrf_token": self.csrf_token(self.client.get("/dashboard"))},
        )
        self.register("Blake", "blake@example.com")
        self.login("blake@example.com")
        self.assertEqual(
            self.client.get("/expenses/{}/edit".format(expense_id)).status_code, 404
        )
        delete_page = self.client.get("/expenses")
        self.assertEqual(
            self.client.post(
                "/expenses/{}/delete".format(expense_id),
                data={"csrf_token": self.csrf_token(delete_page)},
            ).status_code,
            404,
        )
        self.assertNotIn(b"Private lunch", self.client.get("/expenses").data)

    def test_rejects_mismatched_password_and_invalid_expense(self):
        page = self.client.get("/register")
        response = self.client.post(
            "/register",
            data={
                "csrf_token": self.csrf_token(page),
                "name": "Avery",
                "email": "avery@example.com",
                "password": "secure-pass-123",
                "password_confirmation": "different-pass",
            },
            follow_redirects=True,
        )
        self.assertIn(b"password confirmation does not match", response.data)
        self.register("Avery", "avery@example.com")
        self.login("avery@example.com")
        page = self.client.get("/expenses/new")
        response = self.client.post(
            "/expenses/new",
            data={
                "csrf_token": self.csrf_token(page),
                "date": "not-a-date",
                "category": "Food",
                "description": "Broken expense",
                "amount": "-4",
            },
            follow_redirects=True,
        )
        self.assertIn(b"valid expense date", response.data)
        self.assertNotIn(b"Broken expense", self.client.get("/expenses").data)

    def test_post_without_csrf_token_is_rejected(self):
        self.assertEqual(
            self.client.post(
                "/register",
                data={
                    "name": "Avery",
                    "email": "avery@example.com",
                    "password": "secure-pass-123",
                    "password_confirmation": "secure-pass-123",
                },
            ).status_code,
            400,
        )


if __name__ == "__main__":
    unittest.main()
