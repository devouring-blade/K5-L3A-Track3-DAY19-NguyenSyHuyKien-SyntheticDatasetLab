"""Tiny deterministic SQLite "shop" database.

build_db(seed) always returns the same data for the same seed. The schema and the
*names* (cities, categories, product names) are fixed across seeds, while the
numbers (prices, orders, which customer lives where) change. That lets the
verifier re-run a model's SQL on other seeds: a real query keeps matching the
gold query, a hard-coded literal answer does not.
"""
from __future__ import annotations

import random
import sqlite3

CITIES = ["Hanoi", "Da Nang", "Hue", "Can Tho", "Hai Phong"]
CATEGORIES = ["Electronics", "Books", "Toys", "Clothing"]
PRODUCTS = {
    "Electronics": ["Laptop", "Headphones", "Smartwatch", "Keyboard"],
    "Books": ["Novel", "Cookbook", "Atlas", "Dictionary"],
    "Toys": ["Puzzle", "Robot Kit", "Kite", "Yo-yo"],
    "Clothing": ["Jacket", "Ao Dai", "Sneakers", "Scarf"],
}
FIRST = ["An", "Binh", "Chi", "Dung", "Giang", "Ha", "Khanh", "Lan", "Minh", "Nam",
         "Oanh", "Phuc", "Quang", "Son", "Trang", "Uyen", "Viet", "Xuan", "Yen", "Hoa"]
LAST = ["Nguyen", "Tran", "Le", "Pham", "Hoang", "Vu", "Dang", "Bui", "Do", "Ngo"]

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL);
CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, price REAL NOT NULL);
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
                     product_id INTEGER NOT NULL REFERENCES products(id), qty INTEGER NOT NULL,
                     order_date TEXT NOT NULL);
""".strip()


EDGE_PRICES = [50.0, 80.0, 100.0, 120.0, 150.0]  # = thresholds used by count_price_above


def build_db(seed: int, edge: bool = False) -> sqlite3.Connection:
    """edge=True builds an adversarial variant: some prices sit exactly on the
    thresholds used in questions (catches > vs >=) and the last product is never
    sold (catches SUM -> NULL instead of 0)."""
    rng = random.Random(seed)
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)

    # customers: unique full names, 12..20 of them
    n_cust = rng.randint(12, 20)
    names = rng.sample([f"{l} {f}" for l in LAST for f in FIRST], n_cust)
    for i, name in enumerate(names, 1):
        conn.execute("INSERT INTO customers VALUES (?,?,?)", (i, name, rng.choice(CITIES)))

    # products: fixed names, prices unique per seed (no ties on max/min)
    n_prod = sum(len(v) for v in PRODUCTS.values())
    if edge:
        pool = [p for p in range(50, 2000) if p / 10 not in EDGE_PRICES]
        prices = [int(p * 10) for p in EDGE_PRICES] + rng.sample(pool, n_prod - len(EDGE_PRICES))
        rng.shuffle(prices)
    else:
        prices = rng.sample(range(50, 2000), n_prod)
    pid = 0
    for cat in CATEGORIES:
        for pname in PRODUCTS[cat]:
            pid += 1
            conn.execute("INSERT INTO products VALUES (?,?,?,?)",
                         (pid, pname, cat, prices[pid - 1] / 10))  # e.g. 123.4

    # orders: 30..60 orders during 2024
    n_ord = rng.randint(30, 60)
    for oid in range(1, n_ord + 1):
        m, d = rng.randint(1, 12), rng.randint(1, 28)
        conn.execute("INSERT INTO orders VALUES (?,?,?,?,?)",
                     (oid, rng.randint(1, n_cust), rng.randint(1, pid - 1 if edge else pid), rng.randint(1, 5),
                      f"2024-{m:02d}-{d:02d}"))
    conn.commit()
    return conn
