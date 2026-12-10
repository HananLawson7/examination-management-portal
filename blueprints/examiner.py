"""Examiner slot management."""
import sqlite3
from datetime import date, datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from database import db_connection
from helpers import role_required

bp = Blueprint("examiner", __name__, url_prefix="/examiner")


def _today():
    return date.today().isoformat()


@bp.route("/")
@role_required("examiner")
def dashboard():
    with db_connection() as conn:
        assigned = conn.execute("""
            SELECT COUNT(*) FROM examiner_assignments
            WHERE examiner_id=? AND is_active=1
        """, (current_user.id,)).fetchone()[0]
        slots = conn.execute(
            "SELECT COUNT(*) FROM slots WHERE examiner_id=? AND status!='Cancelled'",
            (current_user.id,)
        ).fetchone()[0]
        booked = conn.execute("""
            SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id
            WHERE s.examiner_id=? AND b.status='Booked'
        """, (current_user.id,)).fetchone()[0]
        pending = conn.execute("""
            SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id
            LEFT JOIN evaluations e ON e.booking_id=b.id
            WHERE s.examiner_id=? AND b.status='Booked' AND e.id IS NULL
        """, (current_user.id,)).fetchone()[0]
    stats = [
        ("Assigned Examinations", assigned),
        ("Created Slots", slots),
        ("Students Booked", booked),
        ("Pending Evaluations", pending),
    ]
    return render_template("examiner/dashboard.html", stats=stats)


@bp.route("/slots", methods=["GET", "POST"])
@role_required("examiner")
def slots():
    if request.method == "POST":
        try:
            exam_id = int(request.form.get("exam_id", ""))
            slot_date = request.form.get("slot_date", "").strip()
            start_time = request.form.get("start_time", "").strip()
            end_time = request.form.get("end_time", "").strip()
            capacity = int(request.form.get("capacity", ""))
            if capacity < 1 or capacity > 100:
                raise ValueError("Capacity must be between 1 and 100.")
            if not slot_date or not start_time or not end_time or end_time <= start_time:
                raise ValueError("Enter a valid date and a start time earlier than the end time.")
            date.fromisoformat(slot_date)
            with db_connection() as conn:
                exam = conn.execute("""
                    SELECT e.* FROM examinations e
                    JOIN examiner_assignments ea ON ea.exam_id=e.id
                    WHERE e.id=? AND ea.examiner_id=? AND ea.is_active=1
                """, (exam_id, current_user.id)).fetchone()
                if exam is None:
                    raise ValueError("You are not actively assigned to that examination.")
                if exam["status"] != "Slot Creation":
                    raise ValueError("The examination must be in Slot Creation status.")
                if not exam["slot_create_start"] <= slot_date <= exam["slot_create_end"]:
                    raise ValueError("The slot date must be within the examination's slot-creation window.")
                duration = (datetime.strptime(end_time, "%H:%M") - datetime.strptime(start_time, "%H:%M")).total_seconds() / 60
                if duration != exam["duration_minutes"]:
                    raise ValueError("Slot duration must match the examination duration.")
                overlap = conn.execute("""
                    SELECT 1 FROM slots
                    WHERE examiner_id=? AND slot_date=? AND status!='Cancelled'
                      AND start_time < ? AND end_time > ?
                """, (current_user.id, slot_date, end_time, start_time)).fetchone()
                if overlap:
                    raise ValueError("This time overlaps another slot assigned to you.")
                conn.execute("""
                    INSERT INTO slots
                    (exam_id, examiner_id, slot_date, start_time, end_time, capacity, available_seats, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'Available')
                """, (exam_id, current_user.id, slot_date, start_time, end_time, capacity, capacity))
            flash("Examination slot created.", "success")
            return redirect(url_for("examiner.slots"))
        except (ValueError, sqlite3.IntegrityError) as exc:
            flash(str(exc) or "Could not create the slot.", "danger")

    with db_connection() as conn:
        exams = conn.execute("""
            SELECT e.id, e.name, e.slot_create_start, e.slot_create_end
            FROM examinations e
            JOIN examiner_assignments ea ON ea.exam_id=e.id
            WHERE ea.examiner_id=? AND ea.is_active=1 AND e.status='Slot Creation'
            ORDER BY e.name
        """, (current_user.id,)).fetchall()
        rows = conn.execute("""
            SELECT s.*, e.name AS exam_name
            FROM slots s JOIN examinations e ON e.id=s.exam_id
            WHERE s.examiner_id=? ORDER BY s.slot_date, s.start_time
        """, (current_user.id,)).fetchall()
    return render_template("examiner/slots.html", exams=exams, slots=rows)


@bp.route("/slots/<int:slot_id>/cancel", methods=["POST"])
@role_required("examiner")
def cancel_slot(slot_id):
    with db_connection() as conn:
        slot = conn.execute(
            "SELECT * FROM slots WHERE id=? AND examiner_id=?",
            (slot_id, current_user.id)
        ).fetchone()
        if slot is None:
            flash("Slot not found.", "warning")
        elif slot["status"] in ("Cancelled", "Completed"):
            flash("This slot cannot be cancelled.", "warning")
        else:
            active = conn.execute(
                "SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status='Booked'",
                (slot_id,)
            ).fetchone()[0]
            if active:
                flash("This slot has active bookings. Contact the administrator before cancelling it.", "warning")
            else:
                conn.execute("UPDATE slots SET status='Cancelled' WHERE id=?", (slot_id,))
                flash("Slot cancelled.", "success")
    return redirect(url_for("examiner.slots"))

# STAGE 5

@bp.route('/evaluations')
@role_required('examiner')
def evaluations():
    with db_connection() as conn:
        rows=conn.execute("SELECT b.id,u.name AS student,e.name AS exam,ev.id AS evaluated FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN users u ON u.id=b.student_id JOIN examinations e ON e.id=b.exam_id LEFT JOIN evaluations ev ON ev.booking_id=b.id WHERE s.examiner_id=? AND b.status IN ('Booked','Completed')",(current_user.id,)).fetchall()
    return render_template('examiner/evaluations.html',rows=rows)

@bp.route('/evaluations/<int:booking_id>',methods=['GET','POST'])
@role_required('examiner')
def evaluate_booking(booking_id):
    import math
    with db_connection() as conn:
        if request.method=='POST':
            conn.execute('BEGIN IMMEDIATE')
        b=conn.execute("SELECT b.*,e.name AS exam,e.max_marks,e.results_published FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN examinations e ON e.id=b.exam_id WHERE b.id=? AND s.examiner_id=? AND b.status IN ('Booked','Completed')",(booking_id,current_user.id)).fetchone()
        if not b:
            return 'Forbidden',403
        rubrics=conn.execute('SELECT * FROM rubrics WHERE exam_id=?',(b['exam_id'],)).fetchall()
        ev=conn.execute('SELECT * FROM evaluations WHERE booking_id=?',(booking_id,)).fetchone()
        scores={r['rubric_id']:r['marks'] for r in conn.execute('SELECT es.* FROM evaluation_scores es JOIN evaluations ev ON ev.id=es.evaluation_id WHERE ev.booking_id=?',(booking_id,))}
        if request.method=='POST':
            if b['results_published']:
                return 'Published results are locked',409
            try:
                marks={r['id']:float(request.form.get('score_'+str(r['id']),'')) for r in rubrics}
                if not rubrics or any(not math.isfinite(marks[r['id']]) or not 0<=marks[r['id']]<=r['max_marks'] for r in rubrics) or sum(marks.values())>b['max_marks']:
                    raise ValueError()
            except ValueError:
                flash('Invalid rubric marks.','danger')
                return redirect(url_for('examiner.evaluate_booking',booking_id=booking_id))
            conn.execute('INSERT INTO evaluations(booking_id,examiner_id,total_marks,remarks) VALUES(?,?,?,?) ON CONFLICT(booking_id) DO UPDATE SET total_marks=excluded.total_marks,remarks=excluded.remarks,evaluated_at=CURRENT_TIMESTAMP',(booking_id,current_user.id,sum(marks.values()),request.form.get('remarks','')[:2000]))
            eid=conn.execute('SELECT id FROM evaluations WHERE booking_id=?',(booking_id,)).fetchone()[0]
            conn.execute('DELETE FROM evaluation_scores WHERE evaluation_id=?',(eid,))
            conn.executemany('INSERT INTO evaluation_scores(evaluation_id,rubric_id,marks) VALUES(?,?,?)',[(eid,k,v) for k,v in marks.items()])
            conn.execute("UPDATE bookings SET status='Completed' WHERE id=?",(booking_id,))
            flash('Evaluation saved.','success')
            return redirect(url_for('examiner.evaluations'))
    return render_template('examiner/evaluate.html',b=b,rubrics=rubrics,ev=ev,scores=scores)

# STAGE 6
from datetime import date, datetime

@bp.route("/slot-editing",methods=["GET","POST"])
@role_required("examiner")
def slot_editing():
    with db_connection() as conn:
        if request.method=="POST":
            conn.execute("BEGIN IMMEDIATE")
            sid=request.form.get("slot_id",type=int)
            capacity=request.form.get("capacity",type=int)
            day=request.form.get("slot_date","")
            start=request.form.get("start_time","")
            end=request.form.get("end_time","")
            s=conn.execute("SELECT s.*,e.status AS exam_status,e.slot_create_start,e.slot_create_end,e.duration_minutes FROM slots s JOIN examinations e ON e.id=s.exam_id WHERE s.id=? AND s.examiner_id=?",(sid,current_user.id)).fetchone()
            today=date.today().isoformat()
            try:
                duration=(datetime.strptime(end,"%H:%M")-datetime.strptime(start,"%H:%M")).total_seconds()/60
                date.fromisoformat(day)
                valid=bool(s and capacity and capacity>0 and day>=today and duration==s["duration_minutes"])
            except ValueError:
                valid=False
            assigned=s and conn.execute("SELECT 1 FROM examiner_assignments WHERE exam_id=? AND examiner_id=? AND is_active=1",(s["exam_id"],current_user.id)).fetchone()
            booked=s and conn.execute("SELECT 1 FROM bookings WHERE slot_id=? AND status IN ('Booked','Completed')",(sid,)).fetchone()
            overlap=conn.execute("SELECT 1 FROM slots WHERE examiner_id=? AND id!=? AND slot_date=? AND status!='Cancelled' AND start_time<? AND end_time>?",(current_user.id,sid,day,end,start)).fetchone()
            if not valid or not assigned or booked or overlap or s["status"]!="Available" or s["exam_status"]!="Slot Creation" or not s["slot_create_start"]<=today<=s["slot_create_end"]:
                flash("Cannot edit slot: check timing, duration, assignment, overlap and bookings.","danger")
            else:
                conn.execute("UPDATE slots SET slot_date=?,start_time=?,end_time=?,capacity=?,available_seats=? WHERE id=?",(day,start,end,capacity,capacity,sid))
                flash("Slot updated.","success")
            return redirect(url_for("examiner.slot_editing"))
        rows=conn.execute("SELECT s.*,e.name AS exam FROM slots s JOIN examinations e ON e.id=s.exam_id WHERE s.examiner_id=? AND s.status='Available'",(current_user.id,)).fetchall()
    return render_template("examiner/slot_editing.html",rows=rows)

