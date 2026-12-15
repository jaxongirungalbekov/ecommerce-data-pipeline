from argparse import Namespace
from datetime import date

import duckdb
import pytest

from pipeline import cli
from pipeline.generate import generate
from pipeline.load import load

START = date(2026, 1, 1)


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*.csv")}


def query(db, sql):
    with duckdb.connect(str(db), read_only=True) as con:
        return con.execute(sql).fetchall()


def test_extending_the_range_keeps_earlier_files(tmp_path):
    generate(tmp_path / "short", START, 5)
    generate(tmp_path / "long", START, 10)
    short, long = snapshot(tmp_path / "short"), snapshot(tmp_path / "long")
    assert short
    assert all(long[name] == content for name, content in short.items())


def test_second_load_changes_nothing(tmp_path):
    landing, db = tmp_path / "landing", tmp_path / "w.duckdb"
    files = generate(landing, START, 3)
    first = load(landing, db)
    second = load(landing, db)
    assert (first.loaded, first.skipped) == (files, 0)
    assert (second.loaded, second.skipped) == (0, files)
    assert query(db, "select sum(row_count) from raw._load_log")[0][0] == first.rows


def test_changed_file_replaces_its_rows(tmp_path):
    landing, db = tmp_path / "landing", tmp_path / "w.duckdb"
    generate(landing, START, 2)
    load(landing, db)
    path = landing / "orders" / "2026-01-02.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:4]) + "\n", encoding="utf-8")

    assert load(landing, db).loaded == 1
    count = "select count(*) from raw.orders where _source_file = 'orders/2026-01-02.csv'"
    assert query(db, count) == [(3,)]


def test_failed_file_is_rolled_back(tmp_path):
    landing, db = tmp_path / "landing", tmp_path / "w.duckdb"
    generate(landing, START, 1)
    load(landing, db)
    before = query(db, "select count(*) from raw.orders")
    (landing / "orders" / "2026-01-01.csv").write_text("order_id\n1,2,3,4,5,6,7,8\n")

    with pytest.raises(duckdb.Error):
        load(landing, db)
    assert query(db, "select count(*) from raw.orders") == before


def test_incremental_build_equals_full_refresh(tmp_path, monkeypatch):
    landing, db = tmp_path / "landing", tmp_path / "w.duckdb"
    monkeypatch.setattr(cli, "DB_PATH", db)
    fact = "select * exclude (loaded_at) from marts.fct_orders order by order_id"

    for days in (10, 14):  # the second batch carries status updates for earlier orders
        generate(landing, START, days)
        load(landing, db)
        cli.run_transform(Namespace(full_refresh=False))
    incremental = query(db, fact)

    cli.run_transform(Namespace(full_refresh=True))
    assert incremental == query(db, fact)
