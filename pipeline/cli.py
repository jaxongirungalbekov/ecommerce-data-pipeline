"""Command line entry point: python -m pipeline <step>."""

import argparse
import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from pipeline.dashboard import build_dashboard, collect
from pipeline.extract import download, partition
from pipeline.load import load

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / "data" / "olist" / "source"
LANDING_DIR = ROOT / "data" / "olist" / "landing"
DB_PATH = ROOT / "data" / "olist" / "warehouse.duckdb"
DBT_DIR = ROOT / "dbt"
DASHBOARD_PATH = ROOT / "docs" / "index.html"

log = logging.getLogger("pipeline")


def run_extract(args: argparse.Namespace) -> None:
    fetched = download(SOURCE_DIR)
    log.info("extract: dataset %s", "downloaded" if fetched else "already present")
    files = partition(SOURCE_DIR, LANDING_DIR, args.until)
    log.info("extract: %d landing files written", files)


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
    data = collect(DB_PATH)
    kpis = data["kpis"]
    print(f"\nSales                {kpis['sales']:>14,.0f} BRL")
    print(f"Delivered orders     {kpis['delivered_orders']:>14,}")
    print(f"Delivered late       {kpis['late_rate'] or 0:>14.1%}")
    print(f"Average review       {kpis['average_review'] or 0:>14.2f}")
    print(f"Repeat customers     {kpis['repeat_rate'] or 0:>14.1%}")
    print("\nAverage review by delivery")
    for row in data["delivery"]:
        print(f"  {row['label']:<24} {row['value'] or 0:>5.2f}  orders={row['orders']:>7,}")


def run_dashboard(_: argparse.Namespace) -> None:
    build_dashboard(DB_PATH, DASHBOARD_PATH)
    log.info("dashboard: %s", DASHBOARD_PATH)


def run_all(args: argparse.Namespace) -> None:
    for step in (run_extract, run_load, run_transform, run_report, run_dashboard):
        step(args)


def month(text: str) -> str:
    return datetime.strptime(text, "%Y-%m").strftime("%Y-%m")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="pipeline")
    commands = parser.add_subparsers(dest="command", required=True)

    steps = {
        "extract": (run_extract, "download the dataset and write monthly batches"),
        "load": (run_load, "load new or changed files into raw"),
        "transform": (run_transform, "build and test the dbt models"),
        "report": (run_report, "print headline metrics"),
        "dashboard": (run_dashboard, "write the HTML dashboard to docs/index.html"),
        "run": (run_all, "run every step in order"),
    }
    for name, (handler, help_text) in steps.items():
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(handler=handler)
        if name in ("extract", "run"):
            command.add_argument("--until", type=month, help="last month to release, YYYY-MM")
        if name in ("transform", "run"):
            command.add_argument("--full-refresh", action="store_true")

    args = parser.parse_args()
    try:
        args.handler(args)
    except subprocess.CalledProcessError as error:
        log.error("dbt failed with exit code %d", error.returncode)
        return error.returncode
    return 0
