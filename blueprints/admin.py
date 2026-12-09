"""Admin area. Stage 2 contains only the dashboard with system statistics."""
from flask import Blueprint, render_template

from database import db_connection
from helpers import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")

# (label shown on the card, SQL that counts it). These are fixed strings, not user input.
STATS = [
    ("Total Courses", "SELECT COUNT(*) FROM courses"),
    ("Total Examinations", "SELECT COUNT(*) FROM examinations"),
    ("Total Examiners", "SELECT COUNT(*) FROM users WHERE role = 'examiner'"),
    ("Total Students", "SELECT COUNT(*) FROM users WHERE role = 'student'"),
    ("Total Slots", "SELECT COUNT(*) FROM slots"),
    ("Total Bookings", "SELECT COUNT(*) FROM bookings"),
]


@bp.route("/")
@role_required("admin")
def dashboard():
    with db_connection() as conn:
        stats = [(label, conn.execute(sql).fetchone()[0]) for label, sql in STATS]
    return render_template("admin/dashboard.html", stats=stats)
