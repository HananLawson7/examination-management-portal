"""Login, logout and self-registration (students and examiners only)."""
import re
import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from database import db_connection
from helpers import ROLE_HOME, User

bp = Blueprint("auth", __name__)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@bp.route("/")
def home():
    """Send each visitor to the right place for their role."""
    if current_user.is_authenticated:
        return redirect(url_for(ROLE_HOME[current_user.role]))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("auth.home"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with db_connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

        # Same message for "no such email" and "wrong password" so nobody can
        # use the form to find out which emails are registered.
        if row is None or not check_password_hash(row["password_hash"], password):
            flash("Invalid email or password.", "danger")
        elif row["status"] == "pending":
            flash("Your examiner account is awaiting Admin approval. "
                  "You can log in once it has been approved.", "warning")
        elif row["status"] == "inactive":
            flash("This account has been deactivated. Please contact the Admin.", "danger")
        else:
            session.clear()                 # start a fresh session for the new login
            login_user(User(row))
            return redirect(url_for("auth.home"))

    return render_template("auth/login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/register/<role>", methods=["GET", "POST"])
def register(role):
    # Only these two roles can self-register. There is no admin registration.
    if role not in ("student", "examiner"):
        abort(404)
    if current_user.is_authenticated:
        return redirect(url_for("auth.home"))

    form = {}
    if request.method == "POST":
        form = {
            "name": request.form.get("name", "").strip(),
            "email": request.form.get("email", "").strip().lower(),
            "phone": request.form.get("phone", "").strip(),
            "department": request.form.get("department", "").strip(),
        }
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        errors = []
        if not form["name"] or len(form["name"]) > 100:
            errors.append("Name is required (maximum 100 characters).")
        if not EMAIL_PATTERN.match(form["email"]) or len(form["email"]) > 150:
            errors.append("Please enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm:
            errors.append("The two passwords do not match.")
        if role == "examiner" and not form["department"]:
            errors.append("Department is required for examiners.")

        if not errors:
            # Students are active at once. Examiners wait for Admin approval.
            status = "pending" if role == "examiner" else "active"
            try:
                with db_connection() as conn:
                    conn.execute(
                        "INSERT INTO users (name, email, password_hash, role, phone, department, status) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (form["name"], form["email"], generate_password_hash(password),
                         role, form["phone"] or None, form["department"] or None, status),
                    )
            except sqlite3.IntegrityError:
                # The UNIQUE constraint on users.email caught a duplicate.
                errors.append("An account with this email already exists.")

        if not errors:
            if role == "examiner":
                flash("Registration received. You can log in after the Admin approves your account.", "success")
            else:
                flash("Registration successful. Please log in.", "success")
            return redirect(url_for("auth.login"))

        for message in errors:
            flash(message, "danger")

    return render_template("auth/register.html", role=role, form=form)
