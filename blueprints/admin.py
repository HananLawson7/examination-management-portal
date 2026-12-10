"""Admin management routes for courses, examinations, rubrics and examiners."""
import sqlite3
from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, url_for
from database import db_connection
from helpers import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")
EXAM_TYPES = ("Viva", "Practical", "Project Demo", "Assessment")
EXAM_STATUSES = ("Draft", "Slot Creation", "Booking Open", "Closed", "Completed")

def _int(value, label, minimum=1):
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a whole number.")
    if result < minimum:
        raise ValueError(f"{label} must be at least {minimum}.")
    return result

@bp.route("/")
@role_required("admin")
def dashboard():
    queries = [
        ("Total Courses", "SELECT COUNT(*) FROM courses"),
        ("Total Examinations", "SELECT COUNT(*) FROM examinations"),
        ("Total Examiners", "SELECT COUNT(*) FROM users WHERE role='examiner'"),
        ("Total Students", "SELECT COUNT(*) FROM users WHERE role='student'"),
        ("Total Slots", "SELECT COUNT(*) FROM slots"),
        ("Total Bookings", "SELECT COUNT(*) FROM bookings"),
    ]
    with db_connection() as conn:
        stats = [(label, conn.execute(sql).fetchone()[0]) for label, sql in queries]
        pending = conn.execute("SELECT COUNT(*) FROM users WHERE role='examiner' AND status='pending'").fetchone()[0]
    return render_template("admin/dashboard.html", stats=stats, pending=pending)

@bp.route("/courses", methods=["GET", "POST"])
@role_required("admin")
def courses():
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        if not code or not name or len(code) > 30 or len(name) > 120:
            flash("Course code and name are required (maximum 30 and 120 characters).", "danger")
        else:
            try:
                with db_connection() as conn:
                    conn.execute("INSERT INTO courses(code,name,description) VALUES(?,?,?)",
                                 (code, name, description or None))
                flash("Course created successfully.", "success")
                return redirect(url_for("admin.courses"))
            except sqlite3.IntegrityError:
                flash("That course code already exists.", "danger")
    with db_connection() as conn:
        rows = conn.execute("""
            SELECT c.*, COUNT(e.id) AS exam_count
            FROM courses c LEFT JOIN examinations e ON e.course_id=c.id
            GROUP BY c.id ORDER BY c.code
        """).fetchall()
    return render_template("admin/courses.html", courses=rows)

@bp.route("/courses/<int:course_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_course(course_id):
    with db_connection() as conn:
        course = conn.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
    if course is None:
        return render_template("errors/error.html", code=404, title="Not found", text="Course not found."), 404
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        status = request.form.get("status", "active")
        if not code or not name or status not in ("active", "inactive"):
            flash("Enter a valid course code, name and status.", "danger")
        else:
            try:
                with db_connection() as conn:
                    conn.execute("UPDATE courses SET code=?,name=?,description=?,status=? WHERE id=?",
                                 (code, name, description or None, status, course_id))
                flash("Course updated.", "success")
                return redirect(url_for("admin.courses"))
            except sqlite3.IntegrityError:
                flash("That course code is already in use.", "danger")
    return render_template("admin/course_edit.html", course=course)

@bp.route("/exams", methods=["GET", "POST"])
@role_required("admin")
def exams():
    if request.method == "POST":
        try:
            course_id = _int(request.form.get("course_id"), "Course")
            duration = _int(request.form.get("duration_minutes"), "Duration")
            max_marks = _int(request.form.get("max_marks"), "Maximum marks")
            name = request.form.get("name", "").strip()
            exam_type = request.form.get("exam_type", "")
            status = request.form.get("status", "Draft")
            scs = request.form.get("slot_create_start", "")
            sce = request.form.get("slot_create_end", "")
            bs = request.form.get("booking_start", "")
            be = request.form.get("booking_end", "")
            if not name or len(name) > 150:
                raise ValueError("Examination name is required (maximum 150 characters).")
            if exam_type not in EXAM_TYPES or status not in EXAM_STATUSES:
                raise ValueError("Choose a valid examination type and status.")
            if not all((scs, sce, bs, be)) or scs > sce or bs > be:
                raise ValueError("Enter valid slot creation and booking date ranges.")
            with db_connection() as conn:
                if not conn.execute("SELECT 1 FROM courses WHERE id=? AND status='active'", (course_id,)).fetchone():
                    raise ValueError("Select an active course.")
                conn.execute("""INSERT INTO examinations
                    (course_id,name,exam_type,duration_minutes,max_marks,slot_create_start,
                     slot_create_end,booking_start,booking_end,status)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (course_id,name,exam_type,duration,max_marks,scs,sce,bs,be,status))
            flash("Examination created.", "success")
            return redirect(url_for("admin.exams"))
        except (ValueError, sqlite3.IntegrityError) as exc:
            flash(str(exc) or "Could not create examination.", "danger")
    with db_connection() as conn:
        courses = conn.execute("SELECT id,code,name FROM courses WHERE status='active' ORDER BY code").fetchall()
        rows = conn.execute("""SELECT e.*,c.code AS course_code,c.name AS course_name
            FROM examinations e JOIN courses c ON c.id=e.course_id ORDER BY e.id DESC""").fetchall()
    return render_template("admin/exams.html", courses=courses, exams=rows,
                           exam_types=EXAM_TYPES, statuses=EXAM_STATUSES)

@bp.route("/exams/<int:exam_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_exam(exam_id):
    with db_connection() as conn:
        exam = conn.execute("SELECT * FROM examinations WHERE id=?", (exam_id,)).fetchone()
        courses = conn.execute("SELECT id,code,name FROM courses ORDER BY code").fetchall()
    if exam is None:
        return render_template("errors/error.html", code=404, title="Not found", text="Examination not found."), 404
    if request.method == "POST":
        try:
            values = (
                _int(request.form.get("course_id"), "Course"),
                request.form.get("name", "").strip(),
                request.form.get("exam_type", ""),
                _int(request.form.get("duration_minutes"), "Duration"),
                _int(request.form.get("max_marks"), "Maximum marks"),
                request.form.get("slot_create_start", ""),
                request.form.get("slot_create_end", ""),
                request.form.get("booking_start", ""),
                request.form.get("booking_end", ""),
                request.form.get("status", "Draft"),
            )
            if not values[1] or values[2] not in EXAM_TYPES or values[9] not in EXAM_STATUSES:
                raise ValueError("Enter a valid name, examination type and status.")
            if not all(values[5:9]) or values[5] > values[6] or values[7] > values[8]:
                raise ValueError("Enter valid date ranges.")
            with db_connection() as conn:
                conn.execute("""UPDATE examinations SET course_id=?,name=?,exam_type=?,duration_minutes=?,
                    max_marks=?,slot_create_start=?,slot_create_end=?,booking_start=?,booking_end=?,status=?
                    WHERE id=?""", values + (exam_id,))
            flash("Examination updated.", "success")
            return redirect(url_for("admin.exams"))
        except (ValueError, sqlite3.IntegrityError) as exc:
            flash(str(exc) or "Could not update examination.", "danger")
    return render_template("admin/exam_edit.html", exam=exam, courses=courses,
                           exam_types=EXAM_TYPES, statuses=EXAM_STATUSES)

@bp.route("/exams/<int:exam_id>/delete", methods=["POST"])
@role_required("admin")
def delete_exam(exam_id):
    with db_connection() as conn:
        used = conn.execute("SELECT COUNT(*) FROM slots WHERE exam_id=?", (exam_id,)).fetchone()[0]
        if used:
            flash("This examination has slots or booking history and cannot be deleted. Set its status to Closed instead.", "warning")
        else:
            conn.execute("DELETE FROM examinations WHERE id=?", (exam_id,))
            flash("Examination deleted.", "success")
    return redirect(url_for("admin.exams"))

@bp.route("/exams/<int:exam_id>/rubrics", methods=["GET", "POST"])
@role_required("admin")
def rubrics(exam_id):
    with db_connection() as conn:
        exam = conn.execute("SELECT * FROM examinations WHERE id=?", (exam_id,)).fetchone()
    if exam is None:
        return render_template("errors/error.html", code=404, title="Not found", text="Examination not found."), 404
    if request.method == "POST":
        criterion = request.form.get("criterion", "").strip()
        description = request.form.get("description", "").strip()
        try:
            maximum = float(request.form.get("max_marks", ""))
            weightage = float(request.form.get("weightage", "1"))
            if not criterion or maximum <= 0 or weightage <= 0:
                raise ValueError
            with db_connection() as conn:
                conn.execute("INSERT INTO rubrics(exam_id,criterion,max_marks,weightage,description) VALUES(?,?,?,?,?)",
                             (exam_id,criterion,maximum,weightage,description or None))
            flash("Rubric criterion added.", "success")
            return redirect(url_for("admin.rubrics", exam_id=exam_id))
        except (ValueError, sqlite3.IntegrityError):
            flash("Enter a criterion and positive maximum marks and weightage.", "danger")
    with db_connection() as conn:
        rows = conn.execute("SELECT * FROM rubrics WHERE exam_id=? ORDER BY id", (exam_id,)).fetchall()
    return render_template("admin/rubrics.html", exam=exam, rubrics=rows)

@bp.route("/rubrics/<int:rubric_id>/delete", methods=["POST"])
@role_required("admin")
def delete_rubric(rubric_id):
    with db_connection() as conn:
        row = conn.execute("SELECT exam_id FROM rubrics WHERE id=?", (rubric_id,)).fetchone()
        if row is None:
            flash("Rubric not found.", "warning")
            return redirect(url_for("admin.exams"))
        used = conn.execute("SELECT COUNT(*) FROM evaluation_scores WHERE rubric_id=?", (rubric_id,)).fetchone()[0]
        if used:
            flash("This rubric is already used in an evaluation and cannot be deleted.", "warning")
        else:
            conn.execute("DELETE FROM rubrics WHERE id=?", (rubric_id,))
            flash("Rubric deleted.", "success")
        exam_id = row["exam_id"]
    return redirect(url_for("admin.rubrics", exam_id=exam_id))

@bp.route("/examiners", methods=["GET", "POST"])
@role_required("admin")
def examiners():
    if request.method == "POST":
        action = request.form.get("action")
        try:
            examiner_id = _int(request.form.get("examiner_id"), "Examiner")
            with db_connection() as conn:
                user = conn.execute("SELECT id,role FROM users WHERE id=?", (examiner_id,)).fetchone()
                if user is None or user["role"] != "examiner":
                    raise ValueError("Examiner account not found.")
                if action in ("approve", "deactivate", "activate"):
                    status = {"approve":"active","deactivate":"inactive","activate":"active"}[action]
                    conn.execute("UPDATE users SET status=? WHERE id=?", (status, examiner_id))
                    flash("Examiner status updated.", "success")
                elif action == "assign":
                    exam_id = _int(request.form.get("exam_id"), "Examination")
                    conn.execute("""INSERT INTO examiner_assignments(exam_id,examiner_id,is_active)
                        VALUES(?,?,1) ON CONFLICT(exam_id,examiner_id) DO UPDATE SET is_active=1""",
                        (exam_id, examiner_id))
                    flash("Examiner assigned to examination.", "success")
                elif action == "unassign":
                    exam_id = _int(request.form.get("exam_id"), "Examination")
                    conn.execute("UPDATE examiner_assignments SET is_active=0 WHERE exam_id=? AND examiner_id=?",
                                 (exam_id, examiner_id))
                    flash("Examiner assignment deactivated.", "success")
                else:
                    raise ValueError("Unknown action.")
        except (ValueError, sqlite3.IntegrityError) as exc:
            flash(str(exc), "danger")
        return redirect(url_for("admin.examiners"))
    with db_connection() as conn:
        people = conn.execute("SELECT * FROM users WHERE role='examiner' ORDER BY status,name").fetchall()
        exams = conn.execute("SELECT id,name FROM examinations ORDER BY name").fetchall()
        assignments = conn.execute("""SELECT ea.*,u.name AS examiner_name,e.name AS exam_name
            FROM examiner_assignments ea JOIN users u ON u.id=ea.examiner_id
            JOIN examinations e ON e.id=ea.exam_id ORDER BY e.name,u.name""").fetchall()
    return render_template("admin/examiners.html", examiners=people, exams=exams, assignments=assignments)

@bp.route("/slots")
@role_required("admin")
def slots():
    with db_connection() as conn:
        rows = conn.execute("""SELECT s.*,e.name AS exam_name,u.name AS examiner_name
            FROM slots s JOIN examinations e ON e.id=s.exam_id
            JOIN users u ON u.id=s.examiner_id ORDER BY s.slot_date,s.start_time""").fetchall()
    return render_template("admin/slots.html", slots=rows)

@bp.route("/bookings")
@role_required("admin")
def bookings():
    q = request.args.get("q", "").strip()
    with db_connection() as conn:
        rows = conn.execute("""SELECT b.*,u.name AS student_name,u.email,e.name AS exam_name,
            s.slot_date,s.start_time,s.end_time,x.name AS examiner_name
            FROM bookings b JOIN users u ON u.id=b.student_id
            JOIN examinations e ON e.id=b.exam_id JOIN slots s ON s.id=b.slot_id
            JOIN users x ON x.id=s.examiner_id
            WHERE (?='' OR u.name LIKE ? OR u.email LIKE ? OR e.name LIKE ? OR CAST(b.id AS TEXT)=?)
            ORDER BY b.booked_at DESC""", (q, f"%{q}%", f"%{q}%", f"%{q}%", q)).fetchall()
        available_slots = conn.execute("""SELECT s.id,s.slot_date,s.start_time,s.end_time,s.available_seats,
            e.name AS exam_name FROM slots s JOIN examinations e ON e.id=s.exam_id
            WHERE s.available_seats>0 AND s.status='Available' ORDER BY s.slot_date,s.start_time""").fetchall()
    return render_template("admin/bookings.html", bookings=rows, slots=available_slots, q=q)

# STAGE 5

@bp.route('/results',methods=['GET','POST'])
@role_required('admin')
def results():
    with db_connection() as conn:
        if request.method=='POST':
            conn.execute('BEGIN IMMEDIATE')
            eid=request.form.get('exam_id',type=int)
            action=request.form.get('action')
            exam=conn.execute('SELECT * FROM examinations WHERE id=?',(eid,)).fetchone()
            if not exam or action not in ('publish','unpublish'):
                return 'Invalid request',400
            pending=conn.execute("SELECT COUNT(*) FROM bookings b LEFT JOIN evaluations ev ON ev.booking_id=b.id WHERE b.exam_id=? AND b.status IN ('Booked','Completed') AND ev.id IS NULL",(eid,)).fetchone()[0]
            if action=='publish' and (pending or exam['status'] not in ('Closed','Completed')):
                flash('Close booking and complete all evaluations before publishing.','warning')
            else:
                conn.execute('UPDATE examinations SET results_published=? WHERE id=?',(int(action=='publish'),eid))
                flash('Publication updated.','success')
            return redirect(url_for('admin.results'))
        rows=conn.execute("SELECT e.*, (SELECT COUNT(*) FROM bookings b LEFT JOIN evaluations ev ON ev.booking_id=b.id WHERE b.exam_id=e.id AND b.status IN ('Booked','Completed') AND ev.id IS NULL) AS pending FROM examinations e").fetchall()
    return render_template('admin/results.html',rows=rows)

# STAGE 6
from datetime import date, datetime

@bp.route("/booking-management", methods=["GET","POST"])
@role_required("admin")
def booking_management():
    with db_connection() as conn:
        if request.method == "POST":
            conn.execute("BEGIN IMMEDIATE")
            bid=request.form.get("booking_id",type=int)
            sid=request.form.get("slot_id",type=int)
            b=conn.execute("SELECT b.*,e.results_published FROM bookings b JOIN examinations e ON e.id=b.exam_id WHERE b.id=?",(bid,)).fetchone()
            s=conn.execute("SELECT * FROM slots WHERE id=?",(sid,)).fetchone()
            if not b or not s or b["status"]!="Booked" or b["results_published"] or s["exam_id"]!=b["exam_id"] or s["status"]!="Available" or s["available_seats"]<=0 or s["id"]==b["slot_id"] or s["slot_date"]<date.today().isoformat():
                flash("Invalid rescheduling request.","danger")
            else:
                conn.execute("UPDATE bookings SET status='Cancelled',cancelled_at=CURRENT_TIMESTAMP WHERE id=?",(bid,))
                conn.execute("UPDATE slots SET available_seats=available_seats+1,status=CASE WHEN status='Full' THEN 'Available' ELSE status END WHERE id=?",(b["slot_id"],))
                conn.execute("UPDATE slots SET available_seats=available_seats-1,status=CASE WHEN available_seats=1 THEN 'Full' ELSE 'Available' END WHERE id=?",(sid,))
                conn.execute("INSERT INTO bookings(student_id,slot_id,exam_id,rescheduled_from_slot_id) VALUES(?,?,?,?)",(b["student_id"],sid,b["exam_id"],b["slot_id"]))
                flash("Booking rescheduled; original booking retained in history.","success")
            return redirect(url_for("admin.booking_management"))
        rows=conn.execute("SELECT b.*,u.name AS student,e.name AS exam FROM bookings b JOIN users u ON u.id=b.student_id JOIN examinations e ON e.id=b.exam_id WHERE b.status='Booked' AND e.results_published=0").fetchall()
        slots=conn.execute("SELECT s.*,u.name AS examiner FROM slots s JOIN users u ON u.id=s.examiner_id WHERE s.status='Available' AND s.available_seats>0 AND s.slot_date>=?",(date.today().isoformat(),)).fetchall()
    return render_template("admin/booking_management.html",rows=rows,slots=slots)

@bp.route("/slot-reassignment",methods=["GET","POST"])
@role_required("admin")
def slot_reassignment():
    with db_connection() as conn:
        if request.method=="POST":
            conn.execute("BEGIN IMMEDIATE")
            sid=request.form.get("slot_id",type=int)
            uid=request.form.get("examiner_id",type=int)
            s=conn.execute("SELECT s.*,e.results_published FROM slots s JOIN examinations e ON e.id=s.exam_id WHERE s.id=?",(sid,)).fetchone()
            valid=s and conn.execute("SELECT 1 FROM examiner_assignments a JOIN users u ON u.id=a.examiner_id WHERE a.exam_id=? AND a.examiner_id=? AND a.is_active=1 AND u.role='examiner' AND u.status='active'",(s["exam_id"],uid)).fetchone()
            evaluated=s and conn.execute("SELECT 1 FROM evaluations ev JOIN bookings b ON b.id=ev.booking_id WHERE b.slot_id=?",(sid,)).fetchone()
            overlap=s and conn.execute("SELECT 1 FROM slots WHERE examiner_id=? AND id!=? AND slot_date=? AND status!='Cancelled' AND start_time<? AND end_time>?",(uid,sid,s["slot_date"],s["end_time"],s["start_time"])).fetchone()
            if not valid or evaluated or overlap or s["results_published"] or s["status"] not in ("Available","Full") or s["slot_date"]<date.today().isoformat():
                flash("Reassignment rejected: check assignment, overlap, date and evaluation status.","danger")
            else:
                conn.execute("UPDATE slots SET examiner_id=? WHERE id=?",(uid,sid))
                flash("Slot examiner reassigned.","success")
            return redirect(url_for("admin.slot_reassignment"))
        rows=conn.execute("SELECT s.*,e.name AS exam,u.name AS examiner FROM slots s JOIN examinations e ON e.id=s.exam_id JOIN users u ON u.id=s.examiner_id WHERE s.status IN ('Available','Full') AND e.results_published=0").fetchall()
        assignments=conn.execute("SELECT a.exam_id,u.id,u.name FROM examiner_assignments a JOIN users u ON u.id=a.examiner_id WHERE a.is_active=1 AND u.status='active' AND u.role='examiner'").fetchall()
    return render_template("admin/slot_reassignment.html",rows=rows,assignments=assignments)

@bp.route("/directory")
@role_required("admin")
def directory():
    q=request.args.get("q","").strip()
    with db_connection() as conn:
        rows=conn.execute("SELECT name,email,role,status FROM users WHERE role IN ('student','examiner') AND (name LIKE ? OR email LIKE ?) ORDER BY name",("%"+q+"%","%"+q+"%")).fetchall()
        exams=conn.execute("SELECT e.name,e.status,c.code FROM examinations e JOIN courses c ON c.id=e.course_id WHERE e.name LIKE ? OR c.code LIKE ?",("%"+q+"%","%"+q+"%")).fetchall()
    return render_template("admin/directory.html",rows=rows,exams=exams,q=q)
