import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql://fitted@localhost:5544/postgres?host=/tmp")
os.environ["API_SECRET_KEY"] = "test-key"
os.environ["SECRETS_KEY"] = "test-secrets"
sys.path.insert(0, str(ROOT / "worker"))
sys.path.insert(0, str(ROOT / "api"))
import importlib.util, pytest, psycopg2

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod); return mod

@pytest.fixture(scope="session", autouse=True)
def schema():
    conn = psycopg2.connect(os.environ["DATABASE_URL"]); conn.autocommit = True
    cur = conn.cursor()
    cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    sql = open(ROOT / "api" / "schema.sql").read()
    cur.execute(sql); cur.execute(sql)      # rejouable
    conn.close()

@pytest.fixture(autouse=True)
def clean():
    conn = psycopg2.connect(os.environ["DATABASE_URL"]); conn.autocommit = True
    conn.cursor().execute("TRUNCATE brands, creators, sequences, prospect_sequences, messages, searches, "
                          "instagram_checked, settings, activities, tasks, matches, job_requests CASCADE")
    conn.close()
