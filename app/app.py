import os
import random
import sqlite3
import string
from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import (
    Flask, abort, flash, g, redirect, render_template, request, url_for,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "links.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")


# ---------- База данных ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS links (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                code       TEXT UNIQUE NOT NULL,
                url        TEXT NOT NULL,
                created_at TEXT NOT NULL,
                clicks     INTEGER NOT NULL DEFAULT 0
            )
        """)


# ---------- Утилиты ----------
def generate_code(length=6):
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choices(alphabet, k=length))


def is_valid_url(url: str) -> bool:
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme in ("http", "https") and bool(p.netloc)


# ---------- Маршруты ----------
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        url = (request.form.get("url") or "").strip()

        if not url:
            flash("Введите URL", "error")
        elif not is_valid_url(url):
            flash("Некорректный URL — нужен http:// или https://", "error")
        else:
            db = get_db()
            code = generate_code()
            # защита от коллизий
            while db.execute("SELECT 1 FROM links WHERE code = ?", (code,)).fetchone():
                code = generate_code()

            db.execute(
                "INSERT INTO links (code, url, created_at) VALUES (?, ?, ?)",
                (code, url, datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
            db.commit()
            flash("Ссылка создана", "success")

        return redirect(url_for("index"))

    links = get_db().execute(
        "SELECT * FROM links ORDER BY id DESC LIMIT 20"
    ).fetchall()

    return render_template("index.html", links=links, host=request.host_url)


@app.route("/<string:code>")
def follow(code):
    db = get_db()
    row = db.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
    if row is None:
        abort(404)

    db.execute("UPDATE links SET clicks = clicks + 1 WHERE id = ?", (row["id"],))
    db.commit()

    return redirect(row["url"], code=302)


@app.errorhandler(404)
def not_found(_e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    init_db()
    app.run(debug=True)