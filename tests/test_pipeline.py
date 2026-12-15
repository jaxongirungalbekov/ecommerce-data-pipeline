import csv
from argparse import Namespace
from datetime import datetime, timedelta

import duckdb
import pytest

from pipeline import cli
from pipeline.dashboard import collect, render
from pipeline.extract import SOURCE_FILES, partition
from pipeline.load import load


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def source(tmp_path):
    """Ninety orders over three months in Olist's format, small enough to run offline."""
    folder = tmp_path / "source"
    folder.mkdir()
    rows = {entity: [] for entity in SOURCE_FILES}
    for n in range(90):
        bought = datetime(2017, 1, 1, 10) + timedelta(days=n)
        canceled = n % 10 == 9
        approved, shipped = bought + timedelta(hours=1), bought + timedelta(days=2)
        delivered = bought + timedelta(days=5 + n % 12)
        # Thirty people with three orders each; person 0 has moved by the second one.
        person = n % 30
        moved = person == 0 and n >= 30
        rows["customers"].append(
            {
                "customer_id": f"c{n}",
                "customer_unique_id": f"u{person}",
                "customer_zip_code_prefix": "01000",
                "customer_city": "rio de janeiro" if moved else "sao paulo",
                "customer_state": "RJ" if moved else "SP",
            }
        )
        rows["orders"].append(
            {
                "order_id": f"o{n}",
                "customer_id": f"c{n}",
                "order_status": "canceled" if canceled else "delivered",
                "order_purchase_timestamp": bought,
                "order_approved_at": approved,
                "order_delivered_carrier_date": "" if canceled else shipped,
                "order_delivered_customer_date": "" if canceled else delivered,
                "order_estimated_delivery_date": (bought + timedelta(days=12)).date(),
            }
        )
        rows["order_items"].append(
            {"order_id": f"o{n}", "order_item_id": 1, "product_id": f"p{n % 2}"}
            | {"price": "10.50", "freight_value": "2.00"}
        )
        # Two part-payments, which must not double the order's items.
        for part, value in ((1, "10.00"), (2, "2.50")):
            rows["payments"].append(
                {"order_id": f"o{n}", "payment_sequential": part}
                | {"payment_type": "voucher", "payment_value": value}
            )
        rows["reviews"].append(
            {
                "review_id": f"r{n}",
                "order_id": f"o{n}",
                "review_score": 1 + n % 5,
                "review_creation_date": delivered,
                "review_answer_timestamp": delivered + timedelta(days=1),
            }
        )
    rows["products"] = [
        {"product_id": "p0", "product_category_name": "beleza_saude"},
        {"product_id": "p1", "product_category_name": ""},
    ]
    rows["category_translation"] = [
        {"product_category_name": "beleza_saude", "product_category_name_english": "health_beauty"}
    ]
    for entity, name in SOURCE_FILES.items():
        write_csv(folder / name, rows[entity])
    return folder


@pytest.fixture
def landing(tmp_path):
    return tmp_path / "landing"


@pytest.fixture
def db(tmp_path):
    return tmp_path / "warehouse.duckdb"


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*.csv")}


def query(db, sql):
    with duckdb.connect(str(db), read_only=True) as con:
        return con.execute(sql).fetchall()


def test_releasing_more_months_keeps_earlier_files(source, tmp_path):
    partition(source, tmp_path / "short", until="2017-02")
    partition(source, tmp_path / "long")
    short, long = snapshot(tmp_path / "short"), snapshot(tmp_path / "long")
    assert len(long) > len(short) > 0
    assert all(long[name] == content for name, content in short.items())


def test_batches_do_not_reveal_the_future(source, landing):
    partition(source, landing)
    with (landing / "orders" / "2017-01.csv").open(encoding="utf-8") as handle:
        january = {row["order_id"]: row for row in csv.DictReader(handle)}
    assert january["o0"]["status"] == "delivered"
    # Bought on 30 January and shipped on 1 February.
    assert january["o29"]["status"] == "canceled"
    assert january["o28"]["status"] == "shipped"
    assert january["o30"]["status"] == "approved"
    assert january["o30"]["shipped_at"] == january["o30"]["delivered_at"] == ""


def test_order_never_arrives_before_its_purchase(source, landing):
    path = source / SOURCE_FILES["orders"]
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    rows[60]["order_delivered_carrier_date"] = "2017-01-05 00:00:00"  # bought in March
    write_csv(path, rows)

    partition(source, landing)
    assert "o60," not in (landing / "orders" / "2017-01.csv").read_text(encoding="utf-8")
    assert "o60," in (landing / "orders" / "2017-03.csv").read_text(encoding="utf-8")


def test_second_load_changes_nothing(source, landing, db):
    files = partition(source, landing)
    first = load(landing, db)
    second = load(landing, db)
    assert (first.loaded, first.skipped) == (files, 0)
    assert (second.loaded, second.skipped) == (0, files)
    assert query(db, "select sum(row_count) from raw._load_log")[0][0] == first.rows


def test_changed_file_replaces_its_rows(source, landing, db):
    partition(source, landing)
    load(landing, db)
    path = landing / "orders" / "2017-02.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:4]) + "\n", encoding="utf-8")

    assert load(landing, db).loaded == 1
    count = "select count(*) from raw.orders where _source_file = 'orders/2017-02.csv'"
    assert query(db, count) == [(3,)]


def test_failed_file_is_rolled_back(source, landing, db):
    partition(source, landing)
    load(landing, db)
    before = query(db, "select count(*) from raw.orders")
    (landing / "orders" / "2017-01.csv").write_text("order_id\n1,2,3,4,5,6,7,8,9,10,11\n")

    with pytest.raises(duckdb.Error):
        load(landing, db)
    assert query(db, "select count(*) from raw.orders") == before


def test_warehouse(source, landing, db, monkeypatch):
    monkeypatch.setattr(cli, "DB_PATH", db)
    fact = "select * exclude (loaded_at) from marts.fct_orders order by order_id"

    for until in ("2017-02", None):  # later batches deliver and review earlier orders
        partition(source, landing, until)
        load(landing, db)
        cli.run_transform(Namespace(full_refresh=False))
    incremental = query(db, fact)
    cli.run_transform(Namespace(full_refresh=True))
    assert incremental == query(db, fact)

    # 81 delivered orders at 10.50 each.
    assert float(query(db, "select sum(sales_amount) from marts.fct_orders")[0][0]) == 850.5

    moved = query(
        db,
        """
        select o.order_id, c.state_code
        from marts.fct_orders o join marts.dim_customers c using (customer_key)
        where o.customer_id = 'u0' order by o.purchased_at
        """,
    )
    assert moved == [("o0", "SP"), ("o30", "RJ"), ("o60", "RJ")]

    data = collect(db)
    for breakdown, key in (("daily", "sales"), ("categories", "value"), ("states", "value")):
        assert sum(row[key] for row in data[breakdown]) == pytest.approx(850.5)


def test_dashboard_escapes_markup_in_data():
    html = render({"categories": [{"label": "</script><b>", "value": 1}]})
    assert "</script><b>" not in html
    assert "__DATA__" not in html
