"""Admin management smoke tests. Run: python test_admin.py"""
import os, re, shutil, tempfile, unittest
import config
from database import db_connection

class AdminTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old_db = config.DATABASE
        config.DATABASE = os.path.join(self.tmp, "test.db")
        from app import create_app
        self.app = create_app()
        self.client = self.app.test_client()
        self.login_admin()

    def tearDown(self):
        config.DATABASE = self.old_db
        shutil.rmtree(self.tmp, ignore_errors=True)

    def token(self):
        html = self.client.get("/admin/").get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def post(self, url, data):
        data = dict(data)
        data["csrf_token"] = self.token()
        return self.client.post(url, data=data, follow_redirects=True)

    def login_admin(self):
        html = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"email":"admin@emp.local","password":"Admin@123","csrf_token":token})

    def test_admin_pages_load(self):
        for path in ("/admin/","/admin/courses","/admin/exams","/admin/examiners","/admin/slots","/admin/bookings"):
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_create_course(self):
        r = self.post("/admin/courses", {"code":"MAD101","name":"Modern App Development","description":"Test"})
        self.assertIn("Course created", r.get_data(as_text=True))
        with db_connection() as c:
            self.assertIsNotNone(c.execute("SELECT id FROM courses WHERE code='MAD101'").fetchone())

    def test_duplicate_course_code_rejected(self):
        self.post("/admin/courses", {"code":"MAD101","name":"One"})
        r = self.post("/admin/courses", {"code":"MAD101","name":"Two"})
        self.assertIn("already exists", r.get_data(as_text=True))

    def test_create_exam_and_rubric(self):
        self.post("/admin/courses", {"code":"MAD101","name":"MAD"})
        with db_connection() as c:
            cid = c.execute("SELECT id FROM courses WHERE code='MAD101'").fetchone()["id"]
        r = self.post("/admin/exams", {"course_id":str(cid),"name":"Viva 1","exam_type":"Viva",
            "duration_minutes":"15","max_marks":"100","slot_create_start":"2026-12-10",
            "slot_create_end":"2026-12-12","booking_start":"2026-12-13","booking_end":"2026-12-15","status":"Draft"})
        self.assertIn("Examination created", r.get_data(as_text=True))
        with db_connection() as c:
            eid = c.execute("SELECT id FROM examinations WHERE name='Viva 1'").fetchone()["id"]
        r = self.post(f"/admin/exams/{eid}/rubrics", {"criterion":"Concepts","max_marks":"40","weightage":"1","description":"Core understanding"})
        self.assertIn("Rubric criterion added", r.get_data(as_text=True))

    def test_approve_examiner_and_assign(self):
        with db_connection() as c:
            c.execute("INSERT INTO users(name,email,password_hash,role,department,status) VALUES('Examiner','ex@test.local','x','examiner','CSE','pending')")
            eid = c.execute("INSERT INTO courses(code,name) VALUES('CSE1','CSE')").lastrowid
            exam = c.execute("""INSERT INTO examinations(course_id,name,exam_type,duration_minutes,max_marks,slot_create_start,slot_create_end,booking_start,booking_end,status)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",(eid,'Exam','Viva',10,100,'2026-12-10','2026-12-11','2026-12-12','2026-12-13','Draft')).lastrowid
            uid = c.execute("SELECT id FROM users WHERE email='ex@test.local'").fetchone()["id"]
        self.post("/admin/examiners", {"examiner_id":str(uid),"action":"approve"})
        self.post("/admin/examiners", {"examiner_id":str(uid),"exam_id":str(exam),"action":"assign"})
        with db_connection() as c:
            self.assertEqual(c.execute("SELECT status FROM users WHERE id=?",(uid,)).fetchone()["status"],"active")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM examiner_assignments WHERE examiner_id=? AND exam_id=? AND is_active=1",(uid,exam)).fetchone()[0],1)

    def test_non_admin_cannot_access_admin_pages(self):
        self.client.post("/logout", data={"csrf_token":self.token()})
        html = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        self.client.post("/register/student", data={"name":"Student","email":"s@test.local","password":"password123","confirm_password":"password123","csrf_token":token})
        html = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"email":"s@test.local","password":"password123","csrf_token":token})
        self.assertEqual(self.client.get("/admin/courses").status_code,403)

if __name__ == "__main__":
    unittest.main(verbosity=2)
