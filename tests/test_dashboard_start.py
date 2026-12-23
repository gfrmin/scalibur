"""Tests for starting dashboard.py on a new database and on an old one."""

import runpy
import sqlite3
from pathlib import Path

import flask
import pytest

import db
import etl

DASHBOARD = Path(__file__).parent.parent / "dashboard.py"


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Run dashboard.py as a program, up to where it would start serving.

    Returns the database path and a function that starts it and gives a client.
    """
    path = tmp_path / "measurements.db"
    monkeypatch.setattr(db, "DATABASE_PATH", path)
    monkeypatch.setattr(etl, "DATABASE_PATH", path)
    monkeypatch.setattr(flask.Flask, "run", lambda *args, **kwargs: None)
    return path, lambda: runpy.run_path(str(DASHBOARD), run_name="__main__")["app"].test_client()


def test_starts_on_an_empty_database(start):
    """The dashboard can be the first program to run, before the scanner."""
    _, run = start
    client = run()
    assert client.get("/").status_code == 200
    assert client.get("/api/profiles").json == []


def test_starts_on_a_database_from_before_profiles(start):
    """An old database gets the new column and keeps its measurements."""
    path, run = start
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE raw_packets (
                id INTEGER PRIMARY KEY, timestamp DATETIME, packet_hex TEXT NOT NULL
            );
            CREATE TABLE measurements (
                id INTEGER PRIMARY KEY, timestamp DATETIME, weight_kg REAL NOT NULL
            );
            INSERT INTO measurements VALUES (1, '2026-01-01 08:00:00', 70.5);
        """)
    conn.close()

    run()

    [row] = db.get_measurements()
    assert (row["weight_kg"], row["profile_id"]) == (70.5, None)
