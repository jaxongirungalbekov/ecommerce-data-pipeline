"""Deterministic e-commerce source simulator.

Writes one CSV per entity per day, the way an operational system might export
change batches. Each day has its own random stream, so extending the date range
never changes the files of earlier days.

Defects are injected on purpose (duplicate rows, untidy emails, missing cities)
so the staging layer has real cleaning to do.
"""

import csv
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

CITIES = ["Tashkent", "Samarkand", "Bukhara", "Namangan", "Andijan", "Fergana", "Nukus"]
CITY_WEIGHTS = [40, 15, 10, 11, 10, 9, 5]
FIRST_NAMES = ["Aziz", "Malika", "Jasur", "Nilufar", "Bekzod", "Dilnoza", "Sardor", "Kamola"]
LAST_NAMES = ["Karimov", "Rahimov", "Yusupov", "Aliyev", "Tursunov", "Ergashev"]
CATEGORIES = {
    "Electronics": (300_000, 9_000_000),
    "Clothing": (80_000, 900_000),
    "Home": (50_000, 2_500_000),
    "Books": (25_000, 200_000),
    "Beauty": (30_000, 600_000),
}
PAYMENT_METHODS = ["card", "cash", "installment"]

COLUMNS = {
    "customers": ["customer_id", "full_name", "email", "city", "created_at", "updated_at"],
    "products": ["product_id", "product_name", "category", "unit_price", "updated_at"],
    "orders": ["order_id", "customer_id", "status", "ordered_at", "updated_at"],
    "order_items": ["order_id", "line_number", "product_id", "quantity", "unit_price"],
    "payments": ["payment_id", "order_id", "method", "amount", "paid_at"],
}

PRODUCT_COUNT = 60
INITIAL_CUSTOMERS = 150


def _timestamp(rng: random.Random, day: date) -> datetime:
    return datetime.combine(day, time(8)) + timedelta(seconds=rng.randrange(14 * 3600))


def _write(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def generate(landing_dir: Path, start: date, days: int, seed: int = 42) -> int:
    """Simulate `days` days from `start`; return the number of files written."""
    customers: list[dict] = []
    products: list[dict] = []
    pending: dict[date, list[dict]] = defaultdict(list)  # order updates due on a later day
    order_seq = 0
    files = 0

    for offset in range(days):
        day = start + timedelta(days=offset)
        rng = random.Random(f"{seed}:{day.isoformat()}")
        batch: dict[str, list[dict]] = {entity: [] for entity in COLUMNS}

        if offset == 0:
            for product_id in range(1, PRODUCT_COUNT + 1):
                category = rng.choice(list(CATEGORIES))
                low, high = CATEGORIES[category]
                product = {
                    "product_id": product_id,
                    "product_name": f"{category} item {product_id:03d}",
                    "category": category,
                    "unit_price": rng.randrange(low, high, 1_000),
                    "updated_at": datetime.combine(day, time(0)),
                }
                products.append(product)
                batch["products"].append(dict(product))
        else:
            for product in rng.sample(products, rng.randint(0, 2)):
                product["unit_price"] = round(product["unit_price"] * rng.uniform(0.9, 1.15), -3)
                product["unit_price"] = int(product["unit_price"])
                product["updated_at"] = datetime.combine(day, time(0))
                batch["products"].append(dict(product))

        # Existing customers who move: the source of history in dim_customers.
        if customers:
            for customer in rng.sample(customers, rng.randint(0, 3)):
                customer["city"] = rng.choice([c for c in CITIES if c != customer["city"]])
                customer["updated_at"] = datetime.combine(day, time(0))
                batch["customers"].append(dict(customer))

        for _ in range(INITIAL_CUSTOMERS if offset == 0 else rng.randint(2, 8)):
            customer_id = len(customers) + 1
            first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
            created = datetime.combine(day, time(0, 1))
            email = f"{first}.{last}{customer_id}@example.com"
            customer = {
                "customer_id": customer_id,
                "full_name": f"{first} {last}",
                "email": f"  {email.upper()} " if rng.random() < 0.1 else email.lower(),
                "city": "" if rng.random() < 0.03 else rng.choices(CITIES, CITY_WEIGHTS)[0],
                "created_at": created,
                "updated_at": created,
            }
            customers.append(customer)
            batch["customers"].append(dict(customer))

        batch["orders"].extend(pending.pop(day, []))

        weekend_boost = 1.4 if day.weekday() >= 5 else 1.0
        for _ in range(int(rng.randint(25, 45) * weekend_boost)):
            order_seq += 1
            # Squaring skews activity towards a loyal minority of customers.
            customer = customers[int(len(customers) * rng.random() ** 2)]
            ordered_at = _timestamp(rng, day)
            order = {
                "order_id": order_seq,
                "customer_id": customer["customer_id"],
                "status": "placed",
                "ordered_at": ordered_at,
                "updated_at": ordered_at,
            }
            batch["orders"].append(order)

            total = 0
            for line, product in enumerate(rng.sample(products, rng.randint(1, 4)), start=1):
                quantity = rng.choices([1, 2, 3], [75, 18, 7])[0]
                total += quantity * product["unit_price"]
                batch["order_items"].append(
                    {
                        "order_id": order_seq,
                        "line_number": line,
                        "product_id": product["product_id"],
                        "quantity": quantity,
                        "unit_price": product["unit_price"],
                    }
                )

            outcome = rng.choices(["delivered", "cancelled", "returned"], [88, 8, 4])[0]
            due = day + timedelta(days=rng.randint(1, 4))
            pending[due].append(
                {**order, "status": outcome, "updated_at": datetime.combine(due, time(18))}
            )
            if outcome != "cancelled":
                batch["payments"].append(
                    {
                        "payment_id": order_seq,
                        "order_id": order_seq,
                        "method": rng.choices(PAYMENT_METHODS, [60, 25, 15])[0],
                        "amount": total,
                        "paid_at": ordered_at + timedelta(minutes=rng.randint(1, 30)),
                    }
                )

        # At-least-once delivery: some rows arrive twice.
        for entity in ("orders", "payments"):
            rows = batch[entity]
            rows.extend(rng.sample(rows, len(rows) // 50 + 1))

        for entity, rows in batch.items():
            if rows:
                _write(landing_dir / entity / f"{day.isoformat()}.csv", COLUMNS[entity], rows)
                files += 1

    return files
