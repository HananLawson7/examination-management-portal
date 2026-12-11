# Examination Management Portal

## Project Overview

The Examination Management Portal is a role-based web application designed to manage examinations, examiner assignments, slot scheduling, student bookings and rubric-based evaluation.

Developed as part of the Modern Application Development I course under the IIT Madras BS in Data Science and Applications programme.

**Developer:** Hanan Lawson L.R.

## Technology Stack

- Backend: Python, Flask
- Frontend: HTML, Jinja2, Bootstrap 5, CSS
- Database: SQLite, sqlite3
- Authentication: Flask-Login, Werkzeug
- Version Control: Git, GitHub

## 1. Installation and Setup

Ensure Python is installed on your system.

Extract the submitted ZIP file and open a terminal in the ExaminationManagementPortal project directory.

### Create a virtual environment

```powershell
python -m venv venv
```

### Activate the virtual environment

Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
source venv/bin/activate
```

### Install dependencies

```bash
pip install -r requirements.txt
```

## 2. Database Initialization

The application uses SQLite for persistent data storage. The database schema and default administrator account are initialized programmatically.

To initialize the database, run:

```bash
python database.py
```

The database is stored at:

```text
instance/emp.db
```

Sample accounts and examination records are provided in the demonstration database to facilitate application evaluation.

## 3. Run the Application

```bash
python app.py
```

Open the following URL in a web browser:

http://127.0.0.1:5000

## 4. Demonstration Login Credentials

| Role | Email | Password |
|---|---|---|
| Admin | admin@emp.local | Admin@123 |
| Student 1 | abcd@gmail.com | newstudent1 |
| Student 2 | abcd1@gmail.com | student2 |
| Student 3 | stud3@gmail.com | student3 |
| Examiner 1 | efgh@gmail.com | examiner1 |
| Examiner 2 | exam2@uni.net | examiner2 |

These credentials are intended for local demonstration and evaluation purposes only.

The student and examiner accounts require the supplied demonstration database. If a fresh database is initialized, new accounts must be registered and examiners must be approved by the administrator.

## 5. Application Features

### Admin Portal

- View dashboard statistics.
- Create and manage courses and examinations.
- Configure examination scheduling and booking windows.
- Approve and assign examiners.
- Create and manage evaluation rubrics.
- View examination slots and student bookings.
- Reschedule bookings and reassign slots.
- Search users and examinations.
- Publish and unpublish examination results.

### Examiner Portal

- Register and obtain administrator approval.
- View assigned examinations.
- Create and manage examination slots.
- Configure slot timings and capacity.
- View booked students.
- Evaluate students using predefined rubrics.
- Enter marks and feedback.

### Student Portal

- Register and log in.
- Browse and search available examinations.
- View available examination slots.
- Book and cancel slots.
- View booking history.
- Access published examination results and feedback.
- Manage profile information.

## 6. Recommended Demonstration Workflow

1. Log in as Admin.
2. Create a course and an examination.
3. Configure examination duration, maximum marks and scheduling windows.
4. Configure evaluation rubrics.
5. Approve and assign an examiner.
6. Set the examination status to Slot Creation.
7. Log in as the assigned Examiner and create an examination slot.
8. Log in as Admin and set the examination status to Booking Open.
9. Log in as Student and book an available slot.
10. Log in as Examiner and evaluate the booked student using the configured rubrics.
11. Log in as Admin, close the examination and publish the results.
12. Log in as Student to view the published marks and feedback.

Ensure that examination scheduling and booking dates are valid when demonstrating the workflow.

## 7. Project Structure

```text
ExaminationManagementPortal/
├── app.py
├── config.py
├── database.py
├── schema.sql
├── helpers.py
├── blueprints/
│   ├── auth.py
│   ├── admin.py
│   ├── examiner.py
│   └── student.py
├── templates/
├── instance/
│   └── emp.db
├── requirements.txt
└── README.md
```

## 8. Database Integrity and Security

The application implements:

- Role-based access control.
- Password hashing.
- CSRF protection.
- Server-side input validation.
- Primary and foreign key constraints.
- Unique indexes to prevent duplicate active bookings.
- Transactional booking and cancellation operations.
- Examiner assignment validation.
- Rubric-based marks validation.
- Controlled publication of examination results.

## 9. Testing

The application passed 19 database schema checks, 32 authentication tests and 6 admin tests. Core examination, booking and evaluation workflows were also manually tested. The subsequent slot-duration validation update passed Python compilation.

## 10. Repository

https://github.com/HananLawson7/examination-management-portal

## Academic Purpose

This application was developed for academic submission and local demonstration as part of the IIT Madras Modern Application Development I course.