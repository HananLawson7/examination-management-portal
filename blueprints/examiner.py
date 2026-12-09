"""Examiner area. Stage 2 contains only the (placeholder) dashboard."""
from flask import Blueprint, render_template

from helpers import role_required

bp = Blueprint("examiner", __name__, url_prefix="/examiner")


@bp.route("/")
@role_required("examiner")
def dashboard():
    return render_template("examiner/dashboard.html")
