import os
import sys
import sqlite3

import pytest

# добавляем папку OPИС в sys.path, чтобы import appp работал
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import appp as app_module


@pytest.fixture
def app(tmp_path):
    """Тестовое приложение с отдельной БД во временной папке."""
    db_path = tmp_path / "test.db"
    app_module.DATABASE = str(db_path)

    app_module.app.config["TESTING"] = True
    app_module.app.config["SECRET_KEY"] = "test-key"
    app_module.app.config["SESSION_TYPE"] = "filesystem"
    app_module.app.config["SESSION_FILE_DIR"] = str(tmp_path / "sessions")

    with sqlite3.connect(db_path) as db:
        schema_path = os.path.join(os.path.dirname(app_module.__file__), "schema.sql")
        with open(schema_path, encoding="utf-8") as f:
            db.executescript(f.read())

        db.executemany(
            "INSERT INTO directors (name) VALUES (?)",
            [("Нолан",), ("Дарабонт",)],
        )
        db.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ("alice", "x"),
        )
        db.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ("bob", "x"),
        )
        db.execute(
            """INSERT INTO movies
               (title, year, genre, description, rating, director_id, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            ("Матрица", 1999, "фантастика", "Про матрицу", 8.7, 1, 1),
        )
        db.execute(
            """INSERT INTO movies
               (title, year, genre, description, rating, director_id, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            ("Побег", 1994, "драма", "Про побег", 9.3, 2, 2),
        )
        db.commit()

    yield app_module.app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_client(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["username"] = "alice"
    return client