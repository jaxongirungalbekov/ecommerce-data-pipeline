"""Command line entry point: python -m pipeline <generate|load|transform|report|run>."""

import argparse
import logging
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb

from pipeline.generate import generate
from pipeline.load import load

ROOT = Path(__file__).resolve().parent.parent
LANDING_DIR = ROOT / "data" / "landing"
DB_PATH = ROOT / "data" / "warehouse.duckdb"
DBT_DIR = ROOT / "dbt"

log = logging.getLogger("pipeline")


def run_generate(args: argparse.Namespace) -> None:
    files = generate(LANDING_DIR, args.start, args.days, args.seed)
    log.info("generate: %d files for %d days", files, args.days)


def run_load(_: argparse.Namespace) -> None:
    result = load(LANDING_DIR, DB_PATH)
    log.info(
        "load: %d files loaded (%d rows), %d unchanged files skipped",
        result.loaded,
        result.rows,
        result.skipped,
    )


def run_transform(args: argparse.Namespace) -> None:
    command = [
        sys.executable,
        "-c",
        "from dbt.cli.main import cli; cli()",
        "build",
        "--project-dir",
        str(DBT_DIR),
        "--profiles-dir",
        str(DBT_DIR),
    ]
    if args.full_refresh:
        command.append("--full-refresh")
    env = {**os.environ, "DUCKDB_PATH": str(DB_PATH), "PYTHONUTF8": "1"}
    subprocess.run(command, env=env, check=True)


def run_report(_: argparse.Namespace) -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        print("\nRevenue by month (UZS)")
        for month, orders, revenue, aov in con.execute(
            """
            select strftime(order_date, '%Y-%m'), sum(completed_orders), sum(revenue),
                   sum(revenue) / nullif(sum(completed_orders), 0)
            from marts.mart_daily_sales group by 1 order by 1
            """
        ).fetchall():
            print(
                f"  {month}  orders={orders:>6,}  revenue={revenue:>16,.0f}  avg={aov or 0:>12,.0f}"
            )

        print("\nCustomer segments")
        for segment, customers, revenue in con.execute(
            """
            select segment, count(*), sum(monetary)
            from marts.mart_customer_rfm group by 1 order by 3 desc
            """
        ).fetchall():
            print(f"  {segment:<10} customers={customers:>5,}  revenue={revenue:>16,.0f}")


def run_all(args: argparse.Namespace) -> None:
    for step in (run_generate, run_load, run_transform, run_report):
        step(args)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="pipeline")
    commands = parser.add_subparsers(dest="command", required=True)

    steps = {
        "generate": (run_generate, "write simulated source files"),
        "load": (run_load, "load new or changed files into raw"),
        "transform": (run_transform, "build and test the dbt models"),
        "report": (run_report, "print headline metrics"),
        "run": (run_all, "run every step in order"),
    }
    for name, (handler, help_text) in steps.items():
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(handler=handler)
        if name in ("generate", "run"):
            command.add_argument("--start", type=date.fromisoformat, default=date(2026, 1, 1))
            command.add_argument("--days", type=int, default=180)
            command.add_argument("--seed", type=int, default=42)
        if name in ("transform", "run"):
            command.add_argument("--full-refresh", action="store_true")

    args = parser.parse_args()
    try:
        args.handler(args)
    except subprocess.CalledProcessError as error:
        log.error("dbt failed with exit code %d", error.returncode)
        return error.returncode
    return 0
