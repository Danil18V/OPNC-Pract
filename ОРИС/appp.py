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
        # если режиссёров ещё нет - добавим начальных
        if db.execute("SELECT COUNT(*) FROM directors").fetchone()[0] == 0:
            db.executemany("INSERT INTO directors (name) VALUES (?)",
                           [("Кристофер Нолан",), ("Фрэнк Дарабонт",), ("Неизвестен",)])
        db.commit()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Сначала войдите в аккаунт.", "warning")
            return redirect(url_for("login", next=request.path))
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


# ---------- READ ----------

@app.route("/")
def index():
    movies = get_db().execute("""
        SELECT m.*, d.name AS director_name, u.username AS owner
        FROM movies m
        LEFT JOIN directors d ON m.director_id = d.id
        LEFT JOIN users u ON m.user_id = u.id
        ORDER BY m.year DESC, m.title
    """).fetchall()
    return render_template("index.html", movies=movies)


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
        flash("Фильм не найден.", "warning")
        return redirect(url_for("index"))

    return render_template("detail.html", movie=movie)


# ---------- CREATE ----------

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
                                   description=description, director_id=director_id)

        db.execute("""INSERT INTO movies (title, year, genre, description, director_id, user_id)
                      VALUES (?, ?, ?, ?, ?, ?)""",
                   (title, int(year_raw), genre or None, description,
                    director_id, session["user_id"]))
        db.commit()
        flash("Фильм добавлен.", "success")
        return redirect(url_for("index"))

    return render_template("add.html", directors=directors)


# ---------- UPDATE ----------

@app.route("/movies/<int:movie_id>/edit", methods=["GET", "POST"])
@login_required
def edit_movie(movie_id):
    db = get_db()
    movie = db.execute("SELECT * FROM movies WHERE id = ?", (movie_id,)).fetchone()

    if movie is None:
        flash("Фильм не найден.", "warning")
        return redirect(url_for("index"))
    if movie["user_id"] != session["user_id"]:
        abort(403)

    directors = db.execute("SELECT id, name FROM directors ORDER BY name").fetchall()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        year_raw = request.form.get("year", "").strip()
        genre = request.form.get("genre", "").strip()
        description = request.form.get("description", "").strip()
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
                                   description=description, director_id=director_id)

        db.execute("""UPDATE movies SET title=?, year=?, genre=?, description=?, director_id=?
                      WHERE id=? AND user_id=?""",
                   (title, int(year_raw), genre or None, description,
                    director_id, movie_id, session["user_id"]))
        db.commit()
        flash("Изменения сохранены.", "success")
        return redirect(url_for("detail", movie_id=movie_id))

    return render_template("edit.html", movie=movie, directors=directors,
                           title=movie["title"], year=movie["year"],
                           genre=movie["genre"] or "", description=movie["description"],
                           director_id=movie["director_id"])


# ---------- DELETE ----------

@app.route("/movies/<int:movie_id>/delete", methods=["POST"])
@login_required
def delete_movie(movie_id):
    db = get_db()
    movie = db.execute("SELECT * FROM movies WHERE id = ?", (movie_id,)).fetchone()

    if movie is None:
        flash("Фильм не найден.", "warning")
        return redirect(url_for("index"))
    if movie["user_id"] != session["user_id"]:
        abort(403)

    db.execute("DELETE FROM movies WHERE id = ? AND user_id = ?", (movie_id, session["user_id"]))
    db.commit()
    flash("Фильм удалён.", "info")
    return redirect(url_for("index"))


@app.errorhandler(403)
def forbidden(e):
    return render_template("403.html"), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    init_db()
    app.run(debug=True)