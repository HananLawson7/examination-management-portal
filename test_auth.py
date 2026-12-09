"""Authentication and role-based access tests.

Each test gets a brand-new temporary database, so these tests never touch instance/emp.db.
Run:  python test_auth.py
"""
import os
import re
import shutil
import tempfile
import unittest

import config
from database import db_connection

ADMIN_EMAIL = "admin@emp.local"
ADMIN_PASSWORD = "Admin@123"


class AuthTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._original_db = config.DATABASE
        config.DATABASE = os.path.join(self.tmp, "test.db")   # database.py reads this at call time
        from app import create_app
        self.app = create_app()
        self.client = self.app.test_client()

    def tearDown(self):
        config.DATABASE = self._original_db
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers ----
    def token(self):
        """Read the CSRF token out of a page, the way a browser form would send it."""
        # Logged-out: the login form has a token. Logged-in: /login redirects to a
        # dashboard whose navbar has the logout form (also with a token).
        html = self.client.get("/login", follow_redirects=True).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def post(self, url, data=None, with_token=True, client=None):
        client = client or self.client
        data = dict(data or {})
        if with_token:
            data["csrf_token"] = self.token()
        return client.post(url, data=data)

    def login(self, email, password):
        return self.post("/login", {"email": email, "password": password})

    def register(self, kind, email, name="Test User", password="password123", **extra):
        data = {"name": name, "email": email, "password": password,
                "confirm_password": password, "department": "CSE", "phone": ""}
        data.update(extra)
        return self.post(f"/register/{kind}", data)

    def logout(self):
        return self.post("/logout")

    def make_active(self, email):
        """Stands in for the Admin approving an examiner (built in a later stage)."""
        with db_connection() as conn:
            conn.execute("UPDATE users SET status = 'active' WHERE email = ?", (email,))

    def user_row(self, email):
        with db_connection() as conn:
            return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    def landing_page(self):
        """Where does '/' send the current user? (login redirects to '/', which then routes by role)"""
        return self.client.get("/").headers["Location"]

    def assertRedirectsToLogin(self, response):
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])


class TestAnonymousAccess(AuthTestCase):
    def test_dashboards_redirect_to_login(self):
        for url in ("/admin/", "/examiner/", "/student/"):
            with self.subTest(url=url):
                self.assertRedirectsToLogin(self.client.get(url))

    def test_home_redirects_to_login(self):
        self.assertRedirectsToLogin(self.client.get("/"))

    def test_unknown_page_is_404(self):
        self.assertEqual(self.client.get("/nope").status_code, 404)


class TestLogin(AuthTestCase):
    def test_admin_can_login_and_see_dashboard(self):
        r = self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(self.landing_page().endswith("/admin/"))
        page = self.client.get("/admin/")
        self.assertEqual(page.status_code, 200)
        text = page.get_data(as_text=True)
        for label in ("Total Courses", "Total Examinations", "Total Examiners",
                      "Total Students", "Total Slots", "Total Bookings"):
            self.assertIn(label, text)

    def test_login_is_case_insensitive_for_email(self):
        r = self.login("ADMIN@EMP.LOCAL", ADMIN_PASSWORD)
        self.assertEqual(r.status_code, 302)

    def test_wrong_password_rejected(self):
        r = self.login(ADMIN_EMAIL, "wrong-password")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Invalid email or password", r.get_data(as_text=True))
        self.assertRedirectsToLogin(self.client.get("/admin/"))

    def test_unknown_email_gives_same_message(self):
        r = self.login("nobody@example.com", "whatever123")
        self.assertIn("Invalid email or password", r.get_data(as_text=True))

    def test_logged_in_user_visiting_login_is_redirected(self):
        self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        r = self.client.get("/login")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))
        self.assertTrue(self.landing_page().endswith("/admin/"))

    def test_logout_ends_session(self):
        self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.logout()
        self.assertRedirectsToLogin(self.client.get("/admin/"))

    def test_logout_requires_post(self):
        self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.client.get("/admin/").status_code, 200)  # still logged in


class TestCsrf(AuthTestCase):
    def test_post_without_token_rejected(self):
        r = self.post("/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, with_token=False)
        self.assertEqual(r.status_code, 400)
        self.assertRedirectsToLogin(self.client.get("/admin/"))

    def test_post_with_wrong_token_rejected(self):
        self.token()  # make sure the session has a real token
        r = self.client.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD,
                                             "csrf_token": "forged"})
        self.assertEqual(r.status_code, 400)

    def test_logout_without_token_rejected(self):
        self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        r = self.post("/logout", with_token=False)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.get("/admin/").status_code, 200)


class TestStudentRegistration(AuthTestCase):
    def test_student_registers_and_can_login(self):
        r = self.register("student", "stu@example.com")
        self.assertEqual(r.status_code, 302)
        row = self.user_row("stu@example.com")
        self.assertEqual((row["role"], row["status"]), ("student", "active"))
        self.assertNotIn("password123", row["password_hash"])   # stored hashed
        self.login("stu@example.com", "password123")
        self.assertEqual(self.client.get("/student/").status_code, 200)

    def test_email_is_stored_lowercase_and_duplicates_blocked(self):
        self.register("student", "Stu@Example.com")
        self.assertIsNotNone(self.user_row("stu@example.com"))
        r = self.register("student", "STU@example.com", name="Other")
        self.assertIn("already exists", r.get_data(as_text=True))
        with db_connection() as conn:
            n = conn.execute("SELECT COUNT(*) FROM users WHERE email = 'stu@example.com'").fetchone()[0]
        self.assertEqual(n, 1)

    def test_cannot_reuse_admin_email(self):
        r = self.register("student", ADMIN_EMAIL)
        self.assertIn("already exists", r.get_data(as_text=True))

    def test_short_password_rejected(self):
        r = self.register("student", "a@example.com", password="short")
        self.assertIn("at least 8 characters", r.get_data(as_text=True))
        self.assertIsNone(self.user_row("a@example.com"))

    def test_password_mismatch_rejected(self):
        r = self.register("student", "b@example.com", confirm_password="different123")
        self.assertIn("do not match", r.get_data(as_text=True))
        self.assertIsNone(self.user_row("b@example.com"))

    def test_invalid_email_rejected(self):
        r = self.register("student", "not-an-email")
        self.assertIn("valid email", r.get_data(as_text=True))

    def test_cannot_register_as_admin(self):
        self.assertEqual(self.client.get("/register/admin").status_code, 404)
        self.assertEqual(self.post("/register/admin", {"name": "x"}).status_code, 404)

    def test_role_field_in_form_is_ignored(self):
        self.register("student", "sneaky@example.com", role="admin")
        self.assertEqual(self.user_row("sneaky@example.com")["role"], "student")


class TestExaminerApproval(AuthTestCase):
    def test_examiner_registers_as_pending_and_cannot_login(self):
        r = self.register("examiner", "ex@example.com")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.user_row("ex@example.com")["status"], "pending")
        r = self.login("ex@example.com", "password123")
        self.assertIn("awaiting Admin approval", r.get_data(as_text=True))
        self.assertRedirectsToLogin(self.client.get("/examiner/"))

    def test_pending_message_not_shown_for_wrong_password(self):
        self.register("examiner", "ex@example.com")
        r = self.login("ex@example.com", "wrong-password")
        self.assertIn("Invalid email or password", r.get_data(as_text=True))
        self.assertNotIn("awaiting", r.get_data(as_text=True))

    def test_examiner_requires_department(self):
        r = self.register("examiner", "ex2@example.com", department="")
        self.assertIn("Department is required", r.get_data(as_text=True))

    def test_approved_examiner_can_login(self):
        self.register("examiner", "ex@example.com")
        self.make_active("ex@example.com")
        self.login("ex@example.com", "password123")
        self.assertEqual(self.client.get("/examiner/").status_code, 200)

    def test_deactivated_examiner_cannot_login(self):
        self.register("examiner", "ex@example.com")
        self.make_active("ex@example.com")
        with db_connection() as conn:
            conn.execute("UPDATE users SET status = 'inactive' WHERE email = 'ex@example.com'")
        r = self.login("ex@example.com", "password123")
        self.assertIn("deactivated", r.get_data(as_text=True))


class TestRoleBasedAccess(AuthTestCase):
    def test_student_blocked_from_admin_and_examiner(self):
        self.register("student", "stu@example.com")
        self.login("stu@example.com", "password123")
        self.assertEqual(self.client.get("/student/").status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.assertEqual(self.client.get("/examiner/").status_code, 403)

    def test_examiner_blocked_from_admin_and_student(self):
        self.register("examiner", "ex@example.com")
        self.make_active("ex@example.com")
        self.login("ex@example.com", "password123")
        self.assertEqual(self.client.get("/examiner/").status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.assertEqual(self.client.get("/student/").status_code, 403)

    def test_admin_blocked_from_student_and_examiner_dashboards(self):
        self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/student/").status_code, 403)
        self.assertEqual(self.client.get("/examiner/").status_code, 403)

    def test_each_role_lands_on_own_dashboard(self):
        self.register("student", "stu@example.com")
        self.login("stu@example.com", "password123")
        self.assertTrue(self.landing_page().endswith("/student/"))
        self.logout()
        self.register("examiner", "ex@example.com")
        self.make_active("ex@example.com")
        self.login("ex@example.com", "password123")
        self.assertTrue(self.landing_page().endswith("/examiner/"))

    def test_deactivation_takes_effect_on_next_request(self):
        self.register("student", "stu@example.com")
        self.login("stu@example.com", "password123")
        self.assertEqual(self.client.get("/student/").status_code, 200)
        with db_connection() as conn:
            conn.execute("UPDATE users SET status = 'inactive' WHERE email = 'stu@example.com'")
        self.assertRedirectsToLogin(self.client.get("/student/"))

    def test_admin_dashboard_counts_reflect_database(self):
        self.register("student", "s1@example.com")
        self.register("student", "s2@example.com")
        self.register("examiner", "e1@example.com")
        self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        html = self.client.get("/admin/").get_data(as_text=True)
        counts = dict((label, int(value)) for value, label in re.findall(
            r'stat-value">(\d+)</div>\s*<div class="stat-label">([^<]+)<', html))
        self.assertEqual(counts["Total Students"], 2)
        self.assertEqual(counts["Total Examiners"], 1)
        self.assertEqual(counts["Total Courses"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
