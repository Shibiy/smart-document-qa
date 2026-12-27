"""Neon (PostgreSQL) database: users, question history and uploads."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime

import pandas as pd
import psycopg2
from dotenv import load_dotenv

load_dotenv()

_ready = False  # tables are created only once per server process


def _dsn():
    url = os.getenv("DATABASE_URL")
    if not url:
        try:  # Streamlit Cloud: put DATABASE_URL in the app's Secrets
            import streamlit as st
            url = st.secrets["DATABASE_URL"]
        except Exception:
            url = None
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Add your Neon connection string to .env")
    return url


def _connect():
    return psycopg2.connect(_dsn())


def _run(sql, params=None, fetch=False):
    con = _connect()
    try:
        with con.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall() if fetch else None
        con.commit()
        return rows
    finally:
        con.close()


def _df(sql, params=None):
    con = _connect()
    try:
        with con.cursor() as cur:
            cur.execute(sql, params)
            cols = [c.name for c in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)
    finally:
        con.close()


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), 120_000).hex()


def init_db():
    global _ready
    if _ready:
        return
    _run("""CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY, salt TEXT, pw_hash TEXT,
            is_admin INTEGER DEFAULT 0, created TEXT)""")
    _run("""CREATE TABLE IF NOT EXISTS history (
            id SERIAL PRIMARY KEY, username TEXT,
            documents TEXT, question TEXT, answer TEXT, asked_at TEXT)""")
    _run("""CREATE TABLE IF NOT EXISTS uploads (
            id SERIAL PRIMARY KEY, username TEXT,
            filename TEXT, pages INTEGER, uploaded_at TEXT)""")

    admin_name = os.getenv("ADMIN_USERNAME", "admin").strip().lower()
    if not _run("SELECT 1 FROM users WHERE username=%s", (admin_name,), fetch=True):
        add_user(admin_name, os.getenv("ADMIN_PASSWORD", "admin123"), is_admin=True)
    _ready = True


def add_user(username, password, is_admin=False):
    """Returns True if created, False if the username already exists."""
    username = username.strip().lower()
    salt = secrets.token_hex(16)
    rows = _run(
        """INSERT INTO users (username, salt, pw_hash, is_admin, created)
           VALUES (%s,%s,%s,%s,%s)
           ON CONFLICT (username) DO NOTHING RETURNING username""",
        (username, salt, _hash(password, salt), int(is_admin), _now()), fetch=True)
    return bool(rows)


def check_login(username, password):
    """Returns {'username', 'is_admin'} if the login is correct, else None."""
    username = username.strip().lower()
    rows = _run("SELECT salt, pw_hash, is_admin FROM users WHERE username=%s",
                (username,), fetch=True)
    if not rows:
        return None
    salt, pw_hash, is_admin = rows[0]
    if hmac.compare_digest(_hash(password, salt), pw_hash):
        return {"username": username, "is_admin": bool(is_admin)}
    return None


def log_question(username, documents, question, answer):
    _run("INSERT INTO history (username, documents, question, answer, asked_at) VALUES (%s,%s,%s,%s,%s)",
         (username, documents, question, answer, _now()))


def log_upload(username, filename, pages):
    _run("INSERT INTO uploads (username, filename, pages, uploaded_at) VALUES (%s,%s,%s,%s)",
         (username, filename, pages, _now()))


def get_history(username, limit=30):
    return _df("""SELECT asked_at AS "When", documents AS "Documents",
                  question AS "Question", answer AS "Answer"
                  FROM history WHERE username=%s ORDER BY id DESC LIMIT %s""",
               (username, limit))


# Aliases are quoted so Postgres keeps the capital letters admin.py expects.
def all_users():
    return _df('SELECT username AS "Username", is_admin AS "Admin", created AS "Created" FROM users')


def all_uploads():
    return _df('SELECT username AS "User", filename AS "File", pages AS "Pages", uploaded_at AS "Time" FROM uploads ORDER BY id DESC')


def all_history():
    return _df('SELECT username AS "User", documents AS "Documents", question AS "Question", answer AS "Answer", asked_at AS "Time" FROM history ORDER BY id DESC')
