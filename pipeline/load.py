"""Idempotent, file-level incremental load from the landing zone into DuckDB.

Every column lands as text: typing belongs to dbt staging, so a malformed value
cannot block ingestion. `raw._load_log` records the hash of each loaded file:

* same hash     -> skipped
* changed hash  -> that file's rows are replaced
* new file      -> appended

Rows and log entry are written in one transaction, so a crash cannot leave a
file half loaded.
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from pipeline.generate import COLUMNS


@dataclass
class LoadResult:
    loaded: int = 0
    skipped: int = 0
    rows: int = 0


def _prepare(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("create schema if not exists raw")
    con.execute(
        """
        create table if not exists raw._load_log (
            source_file varchar primary key,
            file_hash varchar not null,
            row_count bigint not null,
            loaded_at timestamp not null
        )
        """
    )
    for entity, columns in COLUMNS.items():
        definition = ", ".join(f"{column} varchar" for column in columns)
        con.execute(
            f"create table if not exists raw.{entity} "
            f"({definition}, _source_file varchar, _loaded_at timestamp)"
        )


def load(landing_dir: Path, db_path: Path) -> LoadResult:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    result = LoadResult()
    # One timestamp per run: dbt uses it as the incremental high-water mark.
    loaded_at = datetime.now(UTC).replace(tzinfo=None)

    with duckdb.connect(str(db_path)) as con:
        _prepare(con)
        seen = dict(con.execute("select source_file, file_hash from raw._load_log").fetchall())

        for entity, columns in COLUMNS.items():
            for path in sorted((landing_dir / entity).glob("*.csv")):
                source_file = f"{entity}/{path.name}"
                file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                if seen.get(source_file) == file_hash:
                    result.skipped += 1
                    continue

                names = ", ".join(columns)
                types = {column: "VARCHAR" for column in columns}
                con.execute("begin")
                try:
                    con.execute(f"delete from raw.{entity} where _source_file = ?", [source_file])
                    rows = con.execute(
                        f"""
                        insert into raw.{entity} ({names}, _source_file, _loaded_at)
                        select {names}, ?, ?
                        from read_csv(?, header = true, delim = ',', columns = {types})
                        """,
                        [source_file, loaded_at, str(path)],
                    ).fetchone()[0]
                    con.execute(
                        "insert or replace into raw._load_log values (?, ?, ?, ?)",
                        [source_file, file_hash, rows, loaded_at],
                    )
                    con.execute("commit")
                except Exception:
                    con.execute("rollback")
                    raise
                result.loaded += 1
                result.rows += rows

    return result
