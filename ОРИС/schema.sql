CREATE TABLE IF NOT EXISTS directors (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS movies (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    year        INTEGER NOT NULL,
    genre       TEXT,
    description TEXT NOT NULL,
    rating      REAL DEFAULT 0,
    director_id INTEGER,
    user_id     INTEGER NOT NULL,
    FOREIGN KEY (director_id) REFERENCES directors(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);