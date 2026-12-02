import logging
import os
import secrets
import string
import time
from urllib.parse import urlparse

import psycopg2
from flask import (
    Flask, abort, flash, g, jsonify, redirect, render_template, request, url_for,
)
from psycopg2 import errors, pool
from psycopg2.extras import RealDictCursor
from werkzeug.middleware.proxy_fix import ProxyFix

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

# Учитываем заголовки X-Forwarded-* от будущего reverse-proxy
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

db_pool: pool.ThreadedConnectionPool | None = None


# ---------- База данных ----------
def get_db_dsn() -> str:
    if database_url := os.environ.get("DATABASE_URL"):
        return database_url

    host = os.environ.get("DB_HOST", "db")
    port = os.environ.get("DB_PORT", "5432")
    dbname = os.environ.get("POSTGRES_DB", "shortener")
    user = os.environ.get("POSTGRES_USER", "shortener")
    password = os.environ.get("POSTGRES_PASSWORD", "shortener")
    return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"


def init_db_pool(retries: int = 10, delay: float = 2.0) -> None:
    global db_pool
    if db_pool is not None:
        return

    dsn = get_db_dsn()
    for attempt in range(1, retries + 1):
        try:
            db_pool = pool.ThreadedConnectionPool(minconn=1, maxconn=10, dsn=dsn)
            conn = db_pool.getconn()
            try:
                with conn.cursor() as cur:
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS links (
                            id         SERIAL PRIMARY KEY,
                            code       VARCHAR(16) UNIQUE NOT NULL,
                            url        TEXT NOT NULL,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                            clicks     INTEGER NOT NULL DEFAULT 0
                        );
                    """)
                conn.commit()
            finally:
                db_pool.putconn(conn)

            logger.info("PostgreSQL pool initialized and schema verified.")
            return
        except psycopg2.OperationalError as exc:
            logger.warning(
                "Database not ready (attempt %d/%d): %s", attempt, retries, exc
            )
            if attempt == retries:
                raise
            time.sleep(delay)


def get_db():
    if db_pool is None:
        init_db_pool()
    if "db" not in g:
        g.db = db_pool.getconn()
    return g.db


@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn is not None and db_pool is not None:
        if exc is not None:
            conn.rollback()
        db_pool.putconn(conn)


# Инициализируем пул и таблицу при загрузке модуля (работает и для WSGI, и для dev-сервера)
init_db_pool()


# ---------- Утилиты ----------
def generate_code(length: int = 6) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def is_valid_url(url: str) -> bool:
    if len(url) > 2048:
        return False
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme in ("http", "https") and bool(p.netloc)


# ---------- Маршруты ----------
@app.route("/health")
def health():
    try:
        conn = get_db()
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception as exc:
        logger.error("Healthcheck failed: %s", exc)
        return jsonify({"status": "error", "database": "unavailable"}), 503


@app.route("/", methods=["GET", "POST"])
def index():
    conn = get_db()

    if request.method == "POST":
        url = (request.form.get("url") or "").strip()

        if not url:
            flash("Введите URL", "error")
        elif not is_valid_url(url):
            flash("Некорректный URL — нужен http:// или https://", "error")
        else:
            for _ in range(5):
                code = generate_code()
                try:
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO links (code, url) VALUES (%s, %s);",
                            (code, url),
                        )
                    conn.commit()
                    flash("Ссылка создана", "success")
                    break
                except errors.UniqueViolation:
                    conn.rollback()
            else:
                flash("Не удалось сгенерировать уникальный код, попробуйте снова", "error")

        return redirect(url_for("index"))

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT
                id,
                code,
                url,
                clicks,
                TO_CHAR(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS UTC') AS created_at
            FROM links
            ORDER BY id DESC
            LIMIT 20;
        """)
        links = cur.fetchall()

    return render_template("index.html", links=links, host=request.host_url)


@app.route("/<string:code>")
def follow(code: str):
    conn = get_db()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "UPDATE links SET clicks = clicks + 1 WHERE code = %s RETURNING url;",
            (code,),
        )
        row = cur.fetchone()

    if row is None:
        abort(404)

    conn.commit()
    return redirect(row["url"], code=302)


@app.errorhandler(404)
def not_found(_e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    is_dev = os.environ.get("ENV", "DEV").upper() == "DEV"
    app.run(host="0.0.0.0", port=5000, debug=is_dev)