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


def build_db(seed: int, edge: str | None = None) -> sqlite3.Connection:
    """edge selects an adversarial variant (None = normal random DB):
      "thresholds"     some prices sit exactly on question thresholds (> vs >=),
                       and the last product is never sold
      "one_order_each" every customer has exactly one order; the most expensive
                       product of each category is never sold (catches JOIN orders
                       that silently drops unsold products, HAVING COUNT > 1)
      "few_sold"       only the cheapest product of each category is ever sold
                       (catches SUM without COALESCE, counting via JOIN orders)
    """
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
    if edge == "thresholds":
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

    # which products may appear in orders
    rows = conn.execute("SELECT id, category, price FROM products").fetchall()
    sellable = [r[0] for r in rows]
    if edge == "thresholds":
        sellable = sellable[:-1]
    elif edge == "one_order_each":
        top = {c: max((r for r in rows if r[1] == c), key=lambda r: r[2])[0] for c in CATEGORIES}
        sellable = [i for i in sellable if i not in top.values()]
    elif edge == "few_sold":
        sellable = [min((r for r in rows if r[1] == c), key=lambda r: r[2])[0] for c in CATEGORIES]

    # orders during 2024: 30..60 random ones (RNG call order kept identical to the
    # original generator for edge=None, so the task DBs never changed)
    n_ord = n_cust if edge == "one_order_each" else rng.randint(30, 60)
    for oid in range(1, n_ord + 1):
        m, d = rng.randint(1, 12), rng.randint(1, 28)
        cid = oid if edge == "one_order_each" else rng.randint(1, n_cust)
        prod = rng.randint(1, pid) if edge is None else rng.choice(sellable)
        conn.execute("INSERT INTO orders VALUES (?,?,?,?,?)",
                     (oid, cid, prod, rng.randint(1, 5), f"2024-{m:02d}-{d:02d}"))
    conn.commit()
    return conn
