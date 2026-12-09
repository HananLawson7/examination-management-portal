-- Examination Management Portal: SQLite schema
-- Part 1: tables ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin','examiner','student')),
    phone         TEXT,
    department    TEXT,
    status        TEXT NOT NULL DEFAULT 'active'
                  CHECK (status IN ('pending','active','inactive')),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS courses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    description TEXT,
    status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive'))
);

CREATE TABLE IF NOT EXISTS examinations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id         INTEGER NOT NULL REFERENCES courses(id),
    name              TEXT NOT NULL,
    exam_type         TEXT NOT NULL
                      CHECK (exam_type IN ('Viva','Practical','Project Demo','Assessment')),
    duration_minutes  INTEGER NOT NULL CHECK (duration_minutes > 0),
    max_marks         INTEGER NOT NULL CHECK (max_marks > 0),
    slot_create_start TEXT NOT NULL,   -- ISO dates: YYYY-MM-DD
    slot_create_end   TEXT NOT NULL,
    booking_start     TEXT NOT NULL,
    booking_end       TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'Draft'
                      CHECK (status IN ('Draft','Slot Creation','Booking Open','Closed','Completed')),
    results_published INTEGER NOT NULL DEFAULT 0 CHECK (results_published IN (0,1)),
    created_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (slot_create_start <= slot_create_end),
    CHECK (booking_start <= booking_end)
);

CREATE TABLE IF NOT EXISTS examiner_assignments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id     INTEGER NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
    examiner_id INTEGER NOT NULL REFERENCES users(id),
    is_active   INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (exam_id, examiner_id)
);

CREATE TABLE IF NOT EXISTS rubrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id     INTEGER NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
    criterion   TEXT NOT NULL,
    max_marks   REAL NOT NULL CHECK (max_marks > 0),
    weightage   REAL NOT NULL DEFAULT 1.0,
    description TEXT
);

-- Part 2: slots, bookings, evaluations --------------------------------------

CREATE TABLE IF NOT EXISTS slots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id         INTEGER NOT NULL REFERENCES examinations(id),
    examiner_id     INTEGER NOT NULL REFERENCES users(id),
    slot_date       TEXT NOT NULL,
    start_time      TEXT NOT NULL,
    end_time        TEXT NOT NULL,
    capacity        INTEGER NOT NULL CHECK (capacity > 0),
    available_seats INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'Available'
                    CHECK (status IN ('Available','Full','Cancelled','Completed')),
    CHECK (available_seats >= 0 AND available_seats <= capacity),
    CHECK (end_time > start_time),
    UNIQUE (id, exam_id)          -- target for bookings' composite foreign key
);

CREATE TABLE IF NOT EXISTS bookings (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id               INTEGER NOT NULL REFERENCES users(id),
    slot_id                  INTEGER NOT NULL,
    exam_id                  INTEGER NOT NULL,
    status                   TEXT NOT NULL DEFAULT 'Booked'
                             CHECK (status IN ('Booked','Cancelled','Completed')),
    booked_at                TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cancelled_at             TEXT,
    rescheduled_from_slot_id INTEGER REFERENCES slots(id),
    -- exam_id must be the exam that this slot belongs to:
    FOREIGN KEY (slot_id, exam_id) REFERENCES slots(id, exam_id)
);

-- At most one ACTIVE booking per student per exam. Cancelled rows stay as history.
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_active_booking
    ON bookings(student_id, exam_id) WHERE status IN ('Booked','Completed');

CREATE TABLE IF NOT EXISTS evaluations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id   INTEGER NOT NULL UNIQUE REFERENCES bookings(id),
    examiner_id  INTEGER NOT NULL REFERENCES users(id),
    total_marks  REAL NOT NULL CHECK (total_marks >= 0),
    remarks      TEXT,
    evaluated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS evaluation_scores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluation_id INTEGER NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,
    rubric_id     INTEGER NOT NULL REFERENCES rubrics(id),
    marks         REAL NOT NULL CHECK (marks >= 0),
    UNIQUE (evaluation_id, rubric_id)
);

CREATE INDEX IF NOT EXISTS ix_slots_exam        ON slots(exam_id, status);
CREATE INDEX IF NOT EXISTS ix_bookings_slot     ON bookings(slot_id);
CREATE INDEX IF NOT EXISTS ix_bookings_student  ON bookings(student_id);
CREATE INDEX IF NOT EXISTS ix_assign_examiner   ON examiner_assignments(examiner_id);

-- Part 3: rule-enforcing triggers -------------------------------------------

-- 1. Slots only for an examiner actively assigned to that exam.
CREATE TRIGGER IF NOT EXISTS trg_slots_examiner_assigned_ins
BEFORE INSERT ON slots
WHEN NOT EXISTS (
    SELECT 1 FROM examiner_assignments ea
    JOIN users u ON u.id = ea.examiner_id
    WHERE ea.exam_id = NEW.exam_id AND ea.examiner_id = NEW.examiner_id
      AND ea.is_active = 1 AND u.role = 'examiner' AND u.status = 'active')
BEGIN
    SELECT RAISE(ABORT, 'Examiner is not actively assigned to this examination');
END;

CREATE TRIGGER IF NOT EXISTS trg_slots_examiner_assigned_upd
BEFORE UPDATE OF exam_id, examiner_id ON slots
WHEN NOT EXISTS (
    SELECT 1 FROM examiner_assignments ea
    JOIN users u ON u.id = ea.examiner_id
    WHERE ea.exam_id = NEW.exam_id AND ea.examiner_id = NEW.examiner_id
      AND ea.is_active = 1 AND u.role = 'examiner' AND u.status = 'active')
BEGIN
    SELECT RAISE(ABORT, 'Examiner is not actively assigned to this examination');
END;

-- 2. A new slot starts with every seat free.
CREATE TRIGGER IF NOT EXISTS trg_slots_initial_seats
BEFORE INSERT ON slots
WHEN NEW.available_seats != NEW.capacity
BEGIN
    SELECT RAISE(ABORT, 'available_seats must equal capacity when a slot is created');
END;

-- 3. Only the slot's own examiner may evaluate, and only an active booking.
CREATE TRIGGER IF NOT EXISTS trg_eval_own_slot_only
BEFORE INSERT ON evaluations
WHEN NOT EXISTS (
    SELECT 1 FROM bookings b JOIN slots s ON s.id = b.slot_id
    WHERE b.id = NEW.booking_id AND s.examiner_id = NEW.examiner_id
      AND b.status IN ('Booked','Completed'))
BEGIN
    SELECT RAISE(ABORT, 'Examiner can only evaluate active bookings in their own slots');
END;

-- 4. Marks must not exceed the rubric maximum; rubric must belong to the booked exam.
CREATE TRIGGER IF NOT EXISTS trg_scores_valid_ins
BEFORE INSERT ON evaluation_scores
WHEN NEW.marks > (SELECT max_marks FROM rubrics WHERE id = NEW.rubric_id)
  OR (SELECT exam_id FROM rubrics WHERE id = NEW.rubric_id) IS NOT
     (SELECT b.exam_id FROM evaluations e JOIN bookings b ON b.id = e.booking_id
      WHERE e.id = NEW.evaluation_id)
BEGIN
    SELECT RAISE(ABORT, 'Marks exceed rubric maximum or rubric belongs to another examination');
END;

CREATE TRIGGER IF NOT EXISTS trg_scores_valid_upd
BEFORE UPDATE OF marks, rubric_id ON evaluation_scores
WHEN NEW.marks > (SELECT max_marks FROM rubrics WHERE id = NEW.rubric_id)
  OR (SELECT exam_id FROM rubrics WHERE id = NEW.rubric_id) IS NOT
     (SELECT b.exam_id FROM evaluations e JOIN bookings b ON b.id = e.booking_id
      WHERE e.id = NEW.evaluation_id)
BEGIN
    SELECT RAISE(ABORT, 'Marks exceed rubric maximum or rubric belongs to another examination');
END;