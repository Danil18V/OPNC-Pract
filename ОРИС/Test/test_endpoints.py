import sqlite3

import appp as app_module


def test_index_ok(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Матрица" in r.get_data(as_text=True)


def test_search_found(client):
    r = client.get("/?q=Матрица")
    text = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "Матрица" in text
    assert "Побег" not in text


def test_search_not_found(client):
    r = client.get("/?q=абракадабра")
    assert "Ничего не найдено" in r.get_data(as_text=True)


def test_sort_title(client):
    r = client.get("/?sort=title_asc")
    text = r.get_data(as_text=True)
    assert text.index("Матрица") < text.index("Побег")


def test_detail_ok(client):
    r = client.get("/movies/1")
    assert r.status_code == 200
    assert "Матрица" in r.get_data(as_text=True)


def test_detail_404(client):
    r = client.get("/movies/9999")
    assert r.status_code == 404


def test_register_and_login(client):
    r = client.post("/register",
                    data={"username": "charlie", "password": "qwerty"},
                    follow_redirects=True)
    assert "Аккаунт создан" in r.get_data(as_text=True)

    r = client.post("/login",
                    data={"username": "charlie", "password": "qwerty"},
                    follow_redirects=True)
    assert "Вы вошли как charlie" in r.get_data(as_text=True)


def test_login_wrong_password(client):
    r = client.post("/login",
                    data={"username": "alice", "password": "wrong"},
                    follow_redirects=True)
    assert "Неверный логин или пароль" in r.get_data(as_text=True)


def test_add_requires_login(client):
    r = client.get("/movies/add")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_delete_requires_login(client):
    r = client.post("/movies/1/delete")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_edit_foreign_forbidden(auth_client):
    r = auth_client.get("/movies/2/edit")
    assert r.status_code == 403


def test_delete_foreign_forbidden(auth_client):
    r = auth_client.post("/movies/2/delete")
    assert r.status_code == 403


def test_add_movie(auth_client):
    r = auth_client.post("/movies/add", data={
        "title": "Интерстеллар",
        "year": "2014",
        "genre": "фантастика",
        "description": "Про космос",
        "rating": "8.6",
        "director_id": "1",
    }, follow_redirects=True)
    assert r.status_code == 200
    assert "Фильм добавлен" in r.get_data(as_text=True)

    with sqlite3.connect(app_module.DATABASE) as db:
        row = db.execute(
            "SELECT title, year FROM movies WHERE title = ?",
            ("Интерстеллар",),
        ).fetchone()
    assert row is not None
    assert row[0] == "Интерстеллар"
    assert row[1] == 2014


def test_add_bad_year(auth_client):
    r = auth_client.post("/movies/add", data={
        "title": "Плохой",
        "year": "1800",
        "description": "описание",
    }, follow_redirects=True)
    assert "Год странный" in r.get_data(as_text=True)

    with sqlite3.connect(app_module.DATABASE) as db:
        row = db.execute(
            "SELECT id FROM movies WHERE title = ?", ("Плохой",)
        ).fetchone()
    assert row is None


def test_edit_own(auth_client):
    r = auth_client.post("/movies/1/edit", data={
        "title": "Матрица 2",
        "year": "1999",
        "genre": "фантастика",
        "description": "новое",
        "rating": "9.0",
        "director_id": "1",
    }, follow_redirects=True)
    assert r.status_code == 200

    with sqlite3.connect(app_module.DATABASE) as db:
        row = db.execute(
            "SELECT title, rating FROM movies WHERE id = 1"
        ).fetchone()
    assert row[0] == "Матрица 2"
    assert row[1] == 9.0


def test_delete_own(auth_client):
    r = auth_client.post("/movies/1/delete", follow_redirects=True)
    assert "Фильм удалён" in r.get_data(as_text=True)

    with sqlite3.connect(app_module.DATABASE) as db:
        row = db.execute("SELECT id FROM movies WHERE id = 1").fetchone()
    assert row is None