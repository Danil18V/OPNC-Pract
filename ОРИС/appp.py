import os
import sqlite3
from functools import wraps

from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, g, abort)
from flask_session import Session
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.config["SECRET_KEY"] = "kinobaza-secret-key"
app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_FILE_DIR"] = os.path.join(os.path.dirname(__file__), "flask_session")
Session(app)

DATABASE = os.path.join(os.path.dirname(__file__), "cinema.db")

# варианты сортировки (ключ из URL -> что подставить в ORDER BY)
SORT_OPTIONS = {
    "year_desc":   "m.year DESC, m.title ASC",
    "year_asc":    "m.year ASC, m.title ASC",
    "title_asc":   "m.title ASC",
    "title_desc":  "m.title DESC",
    "rating_desc": "m.rating DESC, m.title ASC",
    "rating_asc":  "m.rating ASC, m.title ASC",
    "genre_asc":   "m.genre ASC, m.title ASC",
}


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DATABASE) as db:
        with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as f:
            db.executescript(f.read())
        if db.execute("SELECT COUNT(*) FROM directors").fetchone()[0] == 0:
            db.executemany("INSERT INTO directors (name) VALUES (?)",
                           [("Кристофер Нолан",), ("Фрэнк Дарабонт",), ("Неизвестен",)])
        db.commit()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Сначала войдите в аккаунт.", "warning")
            return redirect(url_for("login", next=request.full_path))
        return view(*args, **kwargs)
    return wrapped


def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return get_db().execute("SELECT id, username FROM users WHERE id = ?", (uid,)).fetchone()


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


# ---------- регистрация / вход ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        errors = []

        if not username:
            errors.append("Введите имя пользователя.")
        if len(password) < 6:
            errors.append("Пароль должен быть не меньше 6 символов.")

        db = get_db()
        if not errors:
            if db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone():
                errors.append("Такое имя уже занято.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("register.html", username=username)

        db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                   (username, generate_password_hash(password)))
        db.commit()
        flash("Аккаунт создан, теперь войдите.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Неверный логин или пароль.", "danger")
            return render_template("login.html", username=username)

        session["user_id"] = user["id"]
        session["username"] = user["username"]
        flash("Вы вошли как " + user["username"], "success")
        return redirect(request.args.get("next") or url_for("index"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Вы вышли.", "info")
    return redirect(url_for("index"))


# ---------- главная: поиск + фильтр + сортировка ----------

@app.route("/")
def index():
    q = (request.args.get("q") or "").strip()
    genre = (request.args.get("genre") or "").strip()
    year_from = request.args.get("year_from", "").strip()
    year_to = request.args.get("year_to", "").strip()
    sort = request.args.get("sort", "year_desc")
    if sort not in SORT_OPTIONS:
        sort = "year_desc"

    sql = """
        SELECT m.*, d.name AS director_name, u.username AS owner
        FROM movies m
        LEFT JOIN directors d ON m.director_id = d.id
        LEFT JOIN users u ON m.user_id = u.id
        WHERE 1=1
    """
    params = []

    # поиск по названию и описанию
    if q:
        sql += " AND (m.title LIKE ? OR m.description LIKE ?)"
        like = "%" + q + "%"
        params.append(like)
        params.append(like)

    # фильтр по жанру
    if genre:
        sql += " AND m.genre = ?"
        params.append(genre)

    # фильтр по году
    if year_from:
        try:
            sql += " AND m.year >= ?"
            params.append(int(year_from))
        except ValueError:
            pass
    if year_to:
        try:
            sql += " AND m.year <= ?"
            params.append(int(year_to))
        except ValueError:
            pass

    sql += " ORDER BY " + SORT_OPTIONS[sort]

    db = get_db()
    movies = db.execute(sql, params).fetchall()

    # список жанров для выпадашки
    genres = [r["genre"] for r in db.execute(
        "SELECT DISTINCT genre FROM movies WHERE genre IS NOT NULL AND genre != '' ORDER BY genre"
    ).fetchall()]

    return render_template("index.html", movies=movies, sort=sort, q=q,
                           genre=genre, year_from=year_from, year_to=year_to,
                           genres=genres)


@app.route("/movies/<int:movie_id>")
def detail(movie_id):
    movie = get_db().execute("""
        SELECT m.*, d.name AS director_name, u.username AS owner
        FROM movies m
        LEFT JOIN directors d ON m.director_id = d.id
        LEFT JOIN users u ON m.user_id = u.id
        WHERE m.id = ?
    """, (movie_id,)).fetchone()

    if movie is None:
        abort(404)   # 404 если фильма нет

    return render_template("detail.html", movie=movie)


# ---------- добавить ----------

@app.route("/movies/add", methods=["GET", "POST"])
@login_required
def add_movie():
    db = get_db()
    directors = db.execute("SELECT id, name FROM directors ORDER BY name").fetchall()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        year_raw = request.form.get("year", "").strip()
        genre = request.form.get("genre", "").strip()
        description = request.form.get("description", "").strip()
        rating_raw = request.form.get("rating", "").strip()
        director_id = request.form.get("director_id") or None

        errors = []
        if not title:
            errors.append("Нужно название.")
        if not year_raw:
            errors.append("Нужен год.")
        else:
            try:
                y = int(year_raw)
                if y < 1888 or y > 2100:
                    errors.append("Год странный, проверьте.")
            except ValueError:
                errors.append("Год должен быть числом.")
        if not description:
            errors.append("Нужно описание.")

        rating = 0.0
        if rating_raw:
            try:
                rating = float(rating_raw)
                if rating < 0 or rating > 10:
                    errors.append("Рейтинг от 0 до 10.")
            except ValueError:
                errors.append("Рейтинг должен быть числом.")

        if director_id:
            try:
                director_id = int(director_id)
                if not db.execute("SELECT id FROM directors WHERE id = ?", (director_id,)).fetchone():
                    errors.append("Такого режиссёра нет.")
            except ValueError:
                errors.append("Режиссёр указан неверно.")
        else:
            director_id = None

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("add.html", directors=directors,
                                   title=title, year=year_raw, genre=genre,
                                   description=description, rating=rating_raw,
                                   director_id=director_id)

        db.execute("""INSERT INTO movies (title, year, genre, description, rating, director_id, user_id)
                      VALUES (?, ?, ?, ?, ?, ?, ?)""",
                   (title, int(year_raw), genre or None, description,
                    rating, director_id, session["user_id"]))
        db.commit()
        flash("Фильм добавлен.", "success")
        return redirect(url_for("index"))

    return render_template("add.html", directors=directors)


# ---------- редактировать ----------

@app.route("/movies/<int:movie_id>/edit", methods=["GET", "POST"])
@login_required
def edit_movie(movie_id):
    db = get_db()
    movie = db.execute("SELECT * FROM movies WHERE id = ?", (movie_id,)).fetchone()

    if movie is None:
        abort(404)   # фильма нет
    if movie["user_id"] != session["user_id"]:
        abort(403)   # чужой фильм менять нельзя

    directors = db.execute("SELECT id, name FROM directors ORDER BY name").fetchall()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        year_raw = request.form.get("year", "").strip()
        genre = request.form.get("genre", "").strip()
        description = request.form.get("description", "").strip()
        rating_raw = request.form.get("rating", "").strip()
        director_id = request.form.get("director_id") or None

        errors = []
        if not title:
            errors.append("Нужно название.")
        if not year_raw:
            errors.append("Нужен год.")
        else:
            try:
                y = int(year_raw)
                if y < 1888 or y > 2100:
                    errors.append("Год странный, проверьте.")
            except ValueError:
                errors.append("Год должен быть числом.")
        if not description:
            errors.append("Нужно описание.")

        rating = 0.0
        if rating_raw:
            try:
                rating = float(rating_raw)
                if rating < 0 or rating > 10:
                    errors.append("Рейтинг от 0 до 10.")
            except ValueError:
                errors.append("Рейтинг должен быть числом.")

        if director_id:
            try:
                director_id = int(director_id)
                if not db.execute("SELECT id FROM directors WHERE id = ?", (director_id,)).fetchone():
                    errors.append("Такого режиссёра нет.")
            except ValueError:
                errors.append("Режиссёр указан неверно.")
        else:
            director_id = None

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("edit.html", movie=movie, directors=directors,
                                   title=title, year=year_raw, genre=genre,
                                   description=description, rating=rating_raw,
                                   director_id=director_id)

        db.execute("""UPDATE movies
                      SET title=?, year=?, genre=?, description=?, rating=?, director_id=?
                      WHERE id=? AND user_id=?""",
                   (title, int(year_raw), genre or None, description,
                    rating, director_id, movie_id, session["user_id"]))
        db.commit()
        flash("Изменения сохранены.", "success")
        return redirect(url_for("detail", movie_id=movie_id))

    return render_template("edit.html", movie=movie, directors=directors,
                           title=movie["title"], year=movie["year"],
                           genre=movie["genre"] or "", description=movie["description"],
                           rating=movie["rating"] if movie["rating"] else "",
                           director_id=movie["director_id"])


# ---------- удалить ----------

@app.route("/movies/<int:movie_id>/delete", methods=["POST"])
@login_required
def delete_movie(movie_id):
    db = get_db()
    movie = db.execute("SELECT * FROM movies WHERE id = ?", (movie_id,)).fetchone()

    if movie is None:
        abort(404)
    if movie["user_id"] != session["user_id"]:
        abort(403)

    db.execute("DELETE FROM movies WHERE id = ? AND user_id = ?",
               (movie_id, session["user_id"]))
    db.commit()
    flash("Фильм удалён.", "info")
    return redirect(url_for("index"))


# ---------- ошибки ----------

@app.errorhandler(403)
def forbidden(e):
    return render_template("403.html"), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    init_db()
    app.run(debug=True)