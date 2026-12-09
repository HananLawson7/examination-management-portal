import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "instance", "emp.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")

# Values come from environment variables; the defaults are for local demos only.
SECRET_KEY = os.environ.get("EMP_SECRET_KEY", "dev-only-change-me")

# Used ONCE, the first time the database is created.
# There is deliberately no admin registration route.
ADMIN_NAME = os.environ.get("EMP_ADMIN_NAME", "Administrator")
ADMIN_EMAIL = os.environ.get("EMP_ADMIN_EMAIL", "admin@emp.local")
ADMIN_PASSWORD = os.environ.get("EMP_ADMIN_PASSWORD", "Admin@123")