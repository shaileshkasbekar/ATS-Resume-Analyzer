"""
Online deployment: MYSQL_URL settings and automatic database setup.
"""

import uuid

import mysql.connector
import pytest


def test_mysql_url_is_split_into_settings(monkeypatch):
    from config import _mysql_from_url

    monkeypatch.setenv("MYSQL_URL", "mysql://root:p%40ss@db.example.com:12345/railway")

    assert _mysql_from_url() == {"MYSQL_HOST": "db.example.com", "MYSQL_PORT": "12345", "MYSQL_USER": "root",
                                 "MYSQL_PASSWORD": "p@ss", "MYSQL_DATABASE": "railway", "MYSQL_SSL": None}

    monkeypatch.setenv("MYSQL_URL", "mysql://u.root:pw@gateway01.ap-southeast-1.prod.aws.tidbcloud.com:4000/app?ssl-mode=REQUIRED")
    assert _mysql_from_url()["MYSQL_SSL"] == "1" and _mysql_from_url()["MYSQL_USER"] == "u.root"

    monkeypatch.setenv("MYSQL_URL", "")
    assert _mysql_from_url() == {}


def test_setup_creates_fresh_database_and_is_safe_to_rerun(monkeypatch):
    from config import Config
    from database import setup

    name = "ats_test_setup_" + uuid.uuid4().hex[:8]

    try:
        admin = mysql.connector.connect(**Config.mysql_args(database=False))
    except mysql.connector.Error:
        pytest.skip("MySQL is not reachable")

    monkeypatch.setattr(Config, "MYSQL_DATABASE", name)

    try:
        setup.run(log=lambda *_: None)
        setup.run(log=lambda *_: None)   # second start: nothing applied twice

        cursor = admin.cursor()
        cursor.execute(f"USE `{name}`")
        cursor.execute("SELECT COUNT(*) FROM schema_files")
        assert cursor.fetchone()[0] == len(setup.FILES)

        cursor.execute("SELECT COUNT(*) FROM job_roles")
        roles = cursor.fetchone()[0]
        assert roles >= 11

        cursor.execute("SHOW COLUMNS FROM jd_results LIKE 'share_token'")
        assert cursor.fetchone() is not None

        # No duplicate roles after the rerun
        cursor.execute("SELECT COUNT(DISTINCT role_name) FROM job_roles")
        assert cursor.fetchone()[0] == roles
    finally:
        admin.cursor().execute(f"DROP DATABASE IF EXISTS `{name}`")
        admin.close()


def test_railway_style_variable_names_and_bad_reference(monkeypatch, capsys):
    import config

    monkeypatch.setenv("MYSQL_URL", "${{MySQL.MYSQL_URL}}")
    assert config._mysql_from_url() == {}
    assert "not a mysql:// address" in capsys.readouterr().out

    monkeypatch.setenv("MYSQL_HOST", "")
    monkeypatch.setenv("MYSQLHOST", "mysql.railway.internal")
    assert config._setting("MYSQL_HOST", "localhost") == "mysql.railway.internal"


def test_migration_copies_every_row_with_its_id(test_db, monkeypatch, capsys):
    from urllib.parse import quote

    from config import Config
    from tools import migrate_db

    target = "ats_test_target_" + uuid.uuid4().hex[:8]
    base = f"mysql://{quote(Config.MYSQL_USER)}:{quote(Config.MYSQL_PASSWORD)}@{Config.MYSQL_HOST}:{Config.MYSQL_PORT}"
    admin = mysql.connector.connect(**{**Config.mysql_args(database=False), "database": test_db})

    try:
        cursor = admin.cursor()
        cursor.execute("INSERT INTO users (full_name, email, password) VALUES ('Mig', 'mig@test.com', 'x')")
        user_id = cursor.lastrowid
        cursor.execute("INSERT INTO resume_versions (user_id, label, file_name, file_path, resume_text) "
                       "VALUES (%s, 'Mig v1', 'r.pdf', 'uploads/r.pdf', 'Python résumé')", (user_id,))
        cursor.execute("INSERT INTO resume_drafts (user_id, title, data) VALUES (%s, 'Draft', %s)",
                       (user_id, '{"name": "Mig", "skills": [{"label": "", "items": "C++"}]}'))
        admin.commit()

        monkeypatch.setenv("SOURCE_MYSQL_URL", f"{base}/{test_db}")
        monkeypatch.setenv("TARGET_MYSQL_URL", f"{base}/{target}")
        monkeypatch.setattr(migrate_db, "load_dotenv", lambda: None)

        monkeypatch.setattr("sys.argv", ["migrate_db"])
        migrate_db.main()                                              # dry run: nothing created
        cursor.execute("SHOW DATABASES LIKE %s", (target,))
        assert cursor.fetchone() is None

        monkeypatch.setattr("sys.argv", ["migrate_db", "--copy"])
        migrate_db.main()
        assert "every row count matches" in capsys.readouterr().out

        admin.commit()                                                 # see the tables created since our last read
        cursor.execute(f"SELECT u.email, v.label, v.resume_text, d.data FROM `{target}`.users u "
                       f"JOIN `{target}`.resume_versions v ON v.user_id = u.user_id "
                       f"JOIN `{target}`.resume_drafts d ON d.user_id = u.user_id WHERE u.user_id = %s", (user_id,))
        email, label, text, data = cursor.fetchone()
        assert (email, label, text) == ("mig@test.com", "Mig v1", "Python résumé") and "C++" in str(data)

        with pytest.raises(SystemExit) as stop:                        # never overwrites real users by accident
            migrate_db.main()
        assert "already has users" in str(stop.value)
    finally:
        admin.cursor().execute(f"DROP DATABASE IF EXISTS `{target}`")
        admin.close()
