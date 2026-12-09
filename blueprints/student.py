"""Student area. Stage 2 contains only the (placeholder) dashboard."""
from flask import Blueprint, render_template

from helpers import role_required

bp = Blueprint("student", __name__, url_prefix="/student")


@bp.route("/")
@role_required("student")
def dashboard():
    return render_template("student/dashboard.html")
