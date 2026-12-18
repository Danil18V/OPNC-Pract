import pytest

import appp as app_module


@pytest.mark.parametrize("password,ok", [
    ("12345", False),
    ("123456", True),
    ("qwerty", True),
    ("", False),
    ("пароль", True),
])
def test_password_length(password, ok):
    assert (len(password) >= 6) is ok


@pytest.mark.parametrize("year,ok", [
    ("1888", True),
    ("1887", False),
    ("2020", True),
    ("2100", True),
    ("2101", False),
    ("abc", False),
    ("", False),
])
def test_year_validation(year, ok):
    try:
        y = int(year)
        valid = 1888 <= y <= 2100
    except ValueError:
        valid = False
    assert valid is ok


@pytest.mark.parametrize("rating,ok", [
    ("0", True),
    ("10", True),
    ("5.5", True),
    ("-1", False),
    ("11", False),
    ("abc", False),
])
def test_rating_validation(rating, ok):
    try:
        r = float(rating)
        valid = 0 <= r <= 10
    except ValueError:
        valid = False
    assert valid is ok


def test_normalize_genres():
    raw = "  боевик ,комедия,  боевик "
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    seen = set()
    unique = []
    for p in parts:
        low = p.lower()
        if low not in seen:
            seen.add(low)
            unique.append(p)
    assert ", ".join(unique) == "боевик, комедия"


class FakeCursor:
    def __init__(self, row=None, lastrowid=1):
        self._row = row
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._row


class FakeDB:
    def __init__(self, existing=None):
        self.existing = existing
        self.inserted = None

    def execute(self, sql, params=()):
        if sql.startswith("SELECT"):
            return FakeCursor(row=self.existing)
        if sql.startswith("INSERT"):
            self.inserted = params[0]
            return FakeCursor(lastrowid=42)
        return FakeCursor()

    def commit(self):
        pass


def test_director_empty():
    did, err = app_module.resolve_director_id(FakeDB(), "", "")
    assert did is None and err is None


def test_director_new_no_name():
    did, err = app_module.resolve_director_id(FakeDB(), "__new__", "  ")
    assert did is None
    assert "имя" in err.lower()


def test_director_new_create():
    db = FakeDB(existing=None)
    did, err = app_module.resolve_director_id(db, "__new__", "Тарантино")
    assert did == 42
    assert err is None
    assert db.inserted == "Тарантино"


def test_director_new_existing():
    db = FakeDB(existing={"id": 7})
    did, err = app_module.resolve_director_id(db, "__new__", "Нолан")
    assert did == 7
    assert err is None
    assert db.inserted is None