"""Create synthetic shop data. Names and addresses are generated and use the reserved example.com domain."""
from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

import psycopg

REGIONS = ["us-west", "us-east", "emea", "apac"]
SEGMENTS = ["consumer", "business", "enterprise"]
FIRST = ["Ada", "Ben", "Chipo", "Dina", "Eli", "Farai", "Grace", "Hugo", "Ines", "Jun"]
LAST = ["Abara", "Brook", "Costa", "Dube", "Evans", "Fischer", "Gupta", "Hale", "Ito", "Jones"]
START = datetime(2026, 9, 1, tzinfo=UTC)


def seed(dsn: str, customers: int, orders: int, rng: random.Random) -> None:
    people = [(i, f"person{i}@example.com", f"{rng.choice(FIRST)} {rng.choice(LAST)}-{i}", f"+1-555-{i:07d}",
               rng.choice(REGIONS), rng.choices(SEGMENTS, (70, 22, 8))[0], START) for i in range(1, customers + 1)]
    heads, lines, payments = [], [], []
    for order in range(1, orders + 1):
        placed = START + timedelta(minutes=rng.randrange(60 * 24 * 100))
        heads.append((order, rng.randint(1, customers), "placed", "USD", placed, placed))
        total = 0
        for line in range(1, rng.randint(1, 4) + 1):
            quantity, cents = rng.randint(1, 5), rng.randrange(199, 25000)
            total += quantity * cents
            lines.append((order, line, f"SKU-{rng.randint(1, 800):04d}", quantity, cents / 100))
        if rng.random() < 0.8:
            payments.append((order, order, total / 100, placed + timedelta(hours=rng.randint(1, 72))))
    with psycopg.connect(dsn) as connection, connection.cursor() as cursor:
        for table, rows in (("customers", people), ("orders", heads), ("order_lines", lines), ("payments", payments)):
            with cursor.copy(f"COPY shop.{table} FROM STDIN") as copy:
                for row in rows:
                    copy.write_row(row)


def churn(dsn: str, changes: int, rng: random.Random) -> None:
    """Ordinary traffic: status changes, profile edits, late payments and cancelled orders."""
    with psycopg.connect(dsn) as connection:
        customers = connection.execute("SELECT max(customer_id) FROM shop.customers").fetchone()[0]
        orders = connection.execute("SELECT max(order_id) FROM shop.orders").fetchone()[0]
        with connection.cursor() as cursor:
            shipped = [(rng.choice(["shipped", "delivered"]), rng.randint(1, orders)) for _ in range(int(changes * 0.7))]
            cursor.executemany("UPDATE shop.orders SET status = %s, updated_at = clock_timestamp() WHERE order_id = %s", shipped)
            moved = [(rng.choice(REGIONS), rng.choice(SEGMENTS), rng.randint(1, customers)) for _ in range(int(changes * 0.2))]
            cursor.executemany("UPDATE shop.customers SET region = %s, segment = %s, updated_at = clock_timestamp()"
                               " WHERE customer_id = %s", moved)
            cursor.execute("INSERT INTO shop.payments SELECT o.order_id, o.order_id, sum(l.quantity * l.unit_price), now()"
                           " FROM shop.orders o JOIN shop.order_lines l USING (order_id)"
                           " LEFT JOIN shop.payments p USING (order_id) WHERE p.order_id IS NULL"
                           " GROUP BY o.order_id ORDER BY o.order_id LIMIT %s", (int(changes * 0.07),))
            cursor.execute("DELETE FROM shop.order_lines WHERE order_id IN (SELECT o.order_id FROM shop.orders o"
                           " LEFT JOIN shop.payments p USING (order_id) WHERE p.order_id IS NULL"
                           " ORDER BY o.order_id DESC LIMIT %s)", (int(changes * 0.03),))
