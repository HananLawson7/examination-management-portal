"""Student examination discovery and slot booking."""
import sqlite3
from datetime import date, datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from database import db_connection
from helpers import role_required

bp = Blueprint("student", __name__, url_prefix="/student")


def _today():
    return date.today().isoformat()


@bp.route("/")
@role_required("student")
def dashboard():
    today = _today()
    with db_connection() as conn:
        exams = conn.execute("""
            SELECT COUNT(*) FROM examinations
            WHERE status='Booking Open' AND booking_start<=? AND booking_end>=?
        """, (today, today)).fetchone()[0]
        slots = conn.execute("""
            SELECT COUNT(*) FROM slots s JOIN examinations e ON e.id=s.exam_id
            WHERE e.status='Booking Open' AND e.booking_start<=? AND e.booking_end>=?
              AND s.status='Available' AND s.available_seats>0
        """, (today, today)).fetchone()[0]
        booked = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE student_id=? AND status='Booked'",
            (current_user.id,)
        ).fetchone()[0]
        upcoming = conn.execute("""
            SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id
            WHERE b.student_id=? AND b.status='Booked' AND s.slot_date>=?
        """, (current_user.id, today)).fetchone()[0]
        published = conn.execute("""
            SELECT COUNT(DISTINCT b.exam_id) FROM bookings b
            JOIN examinations e ON e.id=b.exam_id
            WHERE b.student_id=? AND e.results_published=1
        """, (current_user.id,)).fetchone()[0]
    stats = [
        ("Available Examinations", exams),
        ("Available Slots", slots),
        ("Upcoming Examinations", upcoming),
        ("Booked Slots", booked),
        ("Published Results", published),
    ]
    return render_template("student/dashboard.html", stats=stats)


@bp.route("/exams")
@role_required("student")
def exams():
    today = _today()
    with db_connection() as conn:
        rows = conn.execute("""
            SELECT e.*, c.code AS course_code, c.name AS course_name,
                   (SELECT COUNT(*) FROM slots s
                    WHERE s.exam_id=e.id AND s.status='Available' AND s.available_seats>0) AS available_slots
            FROM examinations e JOIN courses c ON c.id=e.course_id
            WHERE e.status='Booking Open' AND e.booking_start<=? AND e.booking_end>=?
            ORDER BY e.booking_start, e.name
        """, (today, today)).fetchall()
    return render_template("student/exams.html", exams=rows)


@bp.route("/exams/<int:exam_id>/slots")
@role_required("student")
def exam_slots(exam_id):
    today = _today()
    with db_connection() as conn:
        exam = conn.execute("""
            SELECT e.*, c.code AS course_code
            FROM examinations e JOIN courses c ON c.id=e.course_id
            WHERE e.id=? AND e.status='Booking Open'
              AND e.booking_start<=? AND e.booking_end>=?
        """, (exam_id, today, today)).fetchone()
        if exam is None:
            flash("This examination is not currently open for booking.", "warning")
            return redirect(url_for("student.exams"))
        rows = conn.execute("""
            SELECT s.*, u.name AS examiner_name
            FROM slots s JOIN users u ON u.id=s.examiner_id
            WHERE s.exam_id=? AND s.status='Available' AND s.available_seats>0
            ORDER BY s.slot_date, s.start_time
        """, (exam_id,)).fetchall()
        existing = conn.execute("""
            SELECT id FROM bookings
            WHERE student_id=? AND exam_id=? AND status IN ('Booked','Completed')
        """, (current_user.id, exam_id)).fetchone()
    return render_template("student/slots.html", exam=exam, slots=rows, already_booked=bool(existing))


@bp.route("/slots/<int:slot_id>/book", methods=["POST"])
@role_required("student")
def book_slot(slot_id):
    try:
        with db_connection() as conn:
            # Acquire the SQLite write lock before checking availability to prevent overbooking.
            conn.execute("BEGIN IMMEDIATE")
            slot = conn.execute("""
                SELECT s.*, e.status AS exam_status, e.booking_start, e.booking_end
                FROM slots s JOIN examinations e ON e.id=s.exam_id
                WHERE s.id=?
            """, (slot_id,)).fetchone()
            today = _today()
            if slot is None:
                raise ValueError("Slot not found.")
            if slot["exam_status"] != "Booking Open" or not slot["booking_start"] <= today <= slot["booking_end"]:
                raise ValueError("Booking is not currently open for this examination.")
            if slot["status"] != "Available" or slot["available_seats"] < 1:
                raise ValueError("This slot is no longer available.")
            if slot["slot_date"] < today:
                raise ValueError("You cannot book a slot in the past.")
            existing = conn.execute("""
                SELECT 1 FROM bookings
                WHERE student_id=? AND exam_id=? AND status IN ('Booked','Completed')
            """, (current_user.id, slot["exam_id"])).fetchone()
            if existing:
                raise ValueError("You already have an active booking for this examination.")
            conn.execute("""
                INSERT INTO bookings(student_id, slot_id, exam_id, status)
                VALUES (?, ?, ?, 'Booked')
            """, (current_user.id, slot_id, slot["exam_id"]))
            remaining = slot["available_seats"] - 1
            conn.execute(
                "UPDATE slots SET available_seats=?, status=? WHERE id=?",
                (remaining, "Full" if remaining == 0 else "Available", slot_id)
            )
        flash("Your examination slot has been booked.", "success")
    except (ValueError, sqlite3.IntegrityError) as exc:
        flash(str(exc) or "Could not complete the booking.", "danger")
    return redirect(url_for("student.my_bookings"))


@bp.route("/bookings")
@role_required("student")
def my_bookings():
    with db_connection() as conn:
        rows = conn.execute("""
            SELECT b.*, e.name AS exam_name, c.code AS course_code,
                   s.slot_date, s.start_time, s.end_time, s.status AS slot_status,
                   u.name AS examiner_name
            FROM bookings b JOIN examinations e ON e.id=b.exam_id
            JOIN courses c ON c.id=e.course_id
            JOIN slots s ON s.id=b.slot_id
            JOIN users u ON u.id=s.examiner_id
            WHERE b.student_id=? ORDER BY b.booked_at DESC
        """, (current_user.id,)).fetchall()
    return render_template("student/bookings.html", bookings=rows, today=_today())


@bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@role_required("student")
def cancel_booking(booking_id):
    try:
        with db_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            booking = conn.execute("""
                SELECT b.*, s.slot_date, s.start_time, s.status AS slot_status
                FROM bookings b JOIN slots s ON s.id=b.slot_id
                WHERE b.id=? AND b.student_id=?
            """, (booking_id, current_user.id)).fetchone()
            if booking is None or booking["status"] != "Booked":
                raise ValueError("Active booking not found.")
            slot_start = datetime.fromisoformat(
                booking["slot_date"] + "T" + booking["start_time"]
            )
            if slot_start <= datetime.now():
                raise ValueError("A booking cannot be cancelled after its slot has started.")
            conn.execute("""
                UPDATE bookings SET status='Cancelled', cancelled_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (booking_id,))
            if booking["slot_status"] not in ("Cancelled", "Completed"):
                conn.execute("""
                    UPDATE slots
                    SET available_seats=MIN(capacity, available_seats+1),
                        status='Available'
                    WHERE id=?
                """, (booking["slot_id"],))
        flash("Booking cancelled. The seat is available again.", "success")
    except (ValueError, sqlite3.IntegrityError) as exc:
        flash(str(exc) or "Could not cancel the booking.", "danger")
    return redirect(url_for("student.my_bookings"))

# STAGE 5

@bp.route('/results')
@role_required('student')
def results():
    with db_connection() as conn:
        rows=conn.execute("SELECT ev.*,e.name AS exam,e.max_marks FROM evaluations ev JOIN bookings b ON b.id=ev.booking_id JOIN examinations e ON e.id=b.exam_id WHERE b.student_id=? AND e.results_published=1 AND b.status='Completed'",(current_user.id,)).fetchall()
        details={r['id']:conn.execute('SELECT r.criterion,r.max_marks,es.marks FROM evaluation_scores es JOIN rubrics r ON r.id=es.rubric_id WHERE es.evaluation_id=?',(r['id'],)).fetchall() for r in rows}
    return render_template('student/results.html',rows=rows,details=details)

# STAGE 6
from datetime import date, datetime

@bp.route("/profile",methods=["GET","POST"])
@role_required("student")
def profile():
    with db_connection() as conn:
        if request.method=="POST":
            name=request.form.get("name","").strip()
            phone=request.form.get("phone","").strip()
            department=request.form.get("department","").strip()
            if not name or len(name)>120 or len(phone)>30 or len(department)>120:
                flash("Invalid profile details.","danger")
            else:
                conn.execute("UPDATE users SET name=?,phone=?,department=? WHERE id=?",(name,phone,department,current_user.id))
                flash("Profile updated.","success")
            return redirect(url_for("student.profile"))
        user=conn.execute("SELECT * FROM users WHERE id=?",(current_user.id,)).fetchone()
    return render_template("student/profile.html",user=user)

@bp.route("/exam-search")
@role_required("student")
def exam_search():
    q=request.args.get("q","").strip()
    with db_connection() as conn:
        rows=conn.execute("SELECT e.*,c.code,c.name AS course FROM examinations e JOIN courses c ON c.id=e.course_id WHERE e.status='Booking Open' AND (e.name LIKE ? OR c.code LIKE ? OR c.name LIKE ?)",tuple(["%"+q+"%"]*3)).fetchall()
    return render_template("student/exam_search.html",rows=rows,q=q)
