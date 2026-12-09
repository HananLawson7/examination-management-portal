"""Checks the database rules against a temporary database (never touches instance/emp.db)."""
import os
import sqlite3
import tempfile

import database as db

results = []


def record(ok, label, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + label + (f"  -> {detail}" if detail else ""))


def expect_fail(label, conn, sql, params=()):
    try:
        conn.execute(sql, params)
    except sqlite3.IntegrityError as e:
        record(True, label, e)
    else:
        record(False, label, "no error was raised")


def expect_ok(label, conn, sql, params=()):
    try:
        conn.execute(sql, params)
        record(True, label)
    except sqlite3.Error as e:
        record(False, label, e)


def main():
    path = os.path.join(tempfile.mkdtemp(), "test.db")
    db.init_db(path)
    db.init_db(path)  # second run must not create a second admin

    with db.db_connection(path) as c:
        n = c.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]
        record(n == 1, "exactly one admin after two init runs")
        row = c.execute("SELECT password_hash FROM users WHERE role='admin'").fetchone()
        record(row[0] != "Admin@123" and len(row[0]) > 20, "admin password is stored hashed")

        # fixtures: examiners 2 and 3, student 4, one course, two exams
        for uid, name, role in [(2, "ExA", "examiner"), (3, "ExB", "examiner"), (4, "Stu", "student")]:
            c.execute("INSERT INTO users(id,name,email,password_hash,role) VALUES(?,?,?,?,?)",
                      (uid, name, f"{name}@x", "h", role))
        c.execute("INSERT INTO courses(id,code,name) VALUES(1,'C1','Course')")
        for eid in (1, 2):
            c.execute("INSERT INTO examinations(id,course_id,name,exam_type,duration_minutes,max_marks,"
                      "slot_create_start,slot_create_end,booking_start,booking_end) "
                      "VALUES(?,1,'E','Viva',20,100,'2026-01-01','2026-01-10','2026-01-11','2026-01-20')", (eid,))
        c.execute("INSERT INTO examiner_assignments(exam_id,examiner_id) VALUES(1,2),(2,2)")
        c.execute("INSERT INTO rubrics(id,exam_id,criterion,max_marks) VALUES(1,1,'Clarity',10),(2,2,'Other',10)")

        SLOT = ("INSERT INTO slots(exam_id,examiner_id,slot_date,start_time,end_time,capacity,available_seats) "
                "VALUES(?,?,?,?,?,?,?)")
        expect_fail("1 slot by unassigned examiner rejected", c, SLOT, (1, 3, "2026-02-01", "10:00", "10:20", 2, 2))
        expect_fail("2 available_seats != capacity rejected", c, SLOT, (1, 2, "2026-02-01", "10:00", "10:20", 2, 1))
        expect_fail("  slot ending before it starts rejected", c, SLOT, (1, 2, "2026-02-01", "10:20", "10:00", 2, 2))
        expect_ok("  valid slot for exam 1", c, SLOT, (1, 2, "2026-02-01", "10:00", "10:20", 2, 2))
        expect_ok("  valid slot for exam 2", c, SLOT, (2, 2, "2026-02-01", "11:00", "11:20", 2, 2))

        BOOK = "INSERT INTO bookings(student_id,slot_id,exam_id) VALUES(?,?,?)"
        expect_fail("4 booking exam_id not matching slot rejected", c, BOOK, (4, 1, 2))
        expect_ok("  valid booking", c, BOOK, (4, 1, 1))
        expect_fail("  duplicate active booking for same exam rejected", c, BOOK, (4, 1, 1))
        c.execute("UPDATE bookings SET status='Cancelled' WHERE id=1")
        expect_ok("  rebooking after cancel allowed", c, BOOK, (4, 1, 1))
        n = c.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
        record(n == 2, "  cancelled booking row still kept as history")

        EVAL = "INSERT INTO evaluations(booking_id,examiner_id,total_marks) VALUES(?,?,?)"
        expect_fail("  evaluation by an examiner who does not own the slot rejected", c, EVAL, (2, 3, 5))
        expect_fail("  evaluation of a cancelled booking rejected", c, EVAL, (1, 2, 5))
        expect_ok("  evaluation by the slot's examiner", c, EVAL, (2, 2, 5))

        SCORE = "INSERT INTO evaluation_scores(evaluation_id,rubric_id,marks) VALUES(?,?,?)"
        expect_fail("3 marks above rubric maximum rejected", c, SCORE, (1, 1, 11))
        expect_fail("  rubric from a different exam rejected", c, SCORE, (1, 2, 5))
        expect_ok("  valid score", c, SCORE, (1, 1, 8))

    # rollback behaviour of db_connection
    try:
        with db.db_connection(path) as c:
            c.execute("INSERT INTO courses(code,name) VALUES('RB','Rollback test')")
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    with db.db_connection(path) as c:
        n = c.execute("SELECT COUNT(*) FROM courses WHERE code='RB'").fetchone()[0]
    record(n == 0, "6 db_connection rolls back when an error occurs")

    print(f"\n{sum(results)}/{len(results)} checks passed")
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    main()