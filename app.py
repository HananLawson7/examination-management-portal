"""Application entry point: builds the Flask app and wires everything together."""
from flask import Flask, render_template
from flask_login import LoginManager

import config
from database import db_connection, init_db
from helpers import User, init_csrf

login_manager = LoginManager()


@login_manager.user_loader
def load_user(user_id):
    """Called by Flask-Login on EVERY request to turn the session's user id into a user.

    Reading the user from the database each time means an account that the Admin
    deactivates loses access immediately, even if it is currently logged in.
    """
    with db_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None or row["status"] != "active":
        return None
    return User(row)


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,       # signs the session cookie
        SESSION_COOKIE_HTTPONLY=True,       # cookie is hidden from page scripts
        SESSION_COOKIE_SAMESITE="Lax",      # cookie is not sent on cross-site POSTs
    )

    init_db()  # creates tables + seeds the admin on first run; harmless afterwards

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"            # where anonymous users are sent
    login_manager.login_message = "Please log in to continue."
    login_manager.login_message_category = "warning"

    init_csrf(app)

    from blueprints import admin, auth, examiner, student
    app.register_blueprint(auth.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(examiner.bp)
    app.register_blueprint(student.bp)

    messages = {
        400: ("Bad request", "The request could not be verified. Please go back, reload the page and try again."),
        403: ("Access denied", "You do not have permission to view this page."),
        404: ("Page not found", "The page you asked for does not exist."),
        405: ("Method not allowed", "That action is not allowed on this page."),
    }

    def make_handler(code):
        def handler(error):
            title, text = messages[code]
            return render_template("errors/error.html", code=code, title=title, text=text), code
        return handler

    for code in messages:
        app.register_error_handler(code, make_handler(code))

    return app


if __name__ == "__main__":
    create_app().run(debug=True)   # debug=True: auto-reload + error pages (local use only)
