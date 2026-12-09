"""Small shared tools: the User class, the role guard and CSRF protection."""
import hmac
import secrets
from functools import wraps

from flask import abort, request, session
from flask_login import UserMixin, current_user, login_required

# Where each role lands after logging in (blueprint.endpoint names).
ROLE_HOME = {
    "admin": "admin.dashboard",
    "examiner": "examiner.dashboard",
    "student": "student.dashboard",
}


class User(UserMixin):
    """Wraps one row of the users table so Flask-Login can work with it."""

    def __init__(self, row):
        self.id = row["id"]
        self.name = row["name"]
        self.email = row["email"]
        self.role = row["role"]
        self.status = row["status"]

    @property
    def is_active(self):
        # Flask-Login refuses to log in users whose is_active is False.
        return self.status == "active"


def role_required(*roles):
    """Allow only logged-in users whose role is in `roles`.

    Not logged in -> redirected to the login page (handled by login_required).
    Logged in with the wrong role -> 403 Access denied.
    """
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return login_required(wrapped)
    return decorator


# ---- CSRF protection --------------------------------------------------------
# A forged page on another site could make your browser submit a form to our app
# (the browser would attach your cookie). To stop that, every form carries a secret
# token that only our own pages know; POST requests without it are rejected.

def generate_csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def init_csrf(app):
    app.jinja_env.globals["csrf_token"] = generate_csrf_token   # usable in templates

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf_token", "")
            expected = session.get("_csrf", "")
            if not expected or not hmac.compare_digest(sent, expected):
                abort(400)
