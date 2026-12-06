"""Tiny SQLite database. The file (storm.db) sits next to main.py on the host."""
import os
import sqlite3
import time

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "storm.db")

_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row

_conn.executescript("""
CREATE TABLE IF NOT EXISTS kv (guild INTEGER, key TEXT, value TEXT, PRIMARY KEY (guild, key));
CREATE TABLE IF NOT EXISTS warns (id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, user INTEGER,
    mod INTEGER, reason TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS levels (guild INTEGER, user INTEGER, xp INTEGER DEFAULT 0,
    level INTEGER DEFAULT 0, last INTEGER DEFAULT 0, PRIMARY KEY (guild, user));
CREATE TABLE IF NOT EXISTS staff_actions (id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER,
    staff INTEGER, action TEXT, target INTEGER, ts INTEGER);
CREATE TABLE IF NOT EXISTS loa (id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, user INTEGER,
    reason TEXT, until_ts INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS points (guild INTEGER, user INTEGER, points INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0, kills INTEGER DEFAULT 0, PRIMARY KEY (guild, user));
CREATE TABLE IF NOT EXISTS vouches (id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER,
    from_user INTEGER, to_user INTEGER, stars INTEGER, text TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS tickets (channel INTEGER PRIMARY KEY, guild INTEGER, owner INTEGER,
    type TEXT, ts INTEGER, claimed_by INTEGER);
CREATE TABLE IF NOT EXISTS temp_vcs (channel INTEGER PRIMARY KEY, guild INTEGER, owner INTEGER);
CREATE TABLE IF NOT EXISTS stats (guild INTEGER, day TEXT, joins INTEGER DEFAULT 0,
    leaves INTEGER DEFAULT 0, messages INTEGER DEFAULT 0, PRIMARY KEY (guild, day));
CREATE TABLE IF NOT EXISTS tournaments (id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER,
    name TEXT, ts INTEGER, reminded INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS scrims (id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER,
    message INTEGER, host INTEGER, mode TEXT, ts INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS scrim_players (scrim INTEGER, user INTEGER, PRIMARY KEY (scrim, user));
""")
_conn.commit()


def now() -> int:
    return int(time.time())


def run(sql, params=()):
    cur = _conn.execute(sql, params)
    _conn.commit()
    return cur


def one(sql, params=()):
    return _conn.execute(sql, params).fetchone()


def all_(sql, params=()):
    return _conn.execute(sql, params).fetchall()


# ---- key/value (channel + role IDs, counting state, settings)
def get(guild: int, key: str, default=None):
    row = one("SELECT value FROM kv WHERE guild=? AND key=?", (guild, key))
    return row["value"] if row else default


def set_(guild: int, key: str, value):
    run("INSERT INTO kv (guild, key, value) VALUES (?,?,?) "
        "ON CONFLICT(guild, key) DO UPDATE SET value=excluded.value",
        (guild, key, str(value)))


def delete(guild: int, key: str):
    run("DELETE FROM kv WHERE guild=? AND key=?", (guild, key))
