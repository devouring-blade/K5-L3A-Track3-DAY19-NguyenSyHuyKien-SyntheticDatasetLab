"""Task templates: a natural-language question + a gold SQL query.

The gold SQL is never shown to the model. It is only used by the verifier to
compute the expected result on each database.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, asdict

from .db import CATEGORIES, CITIES, PRODUCTS


@dataclass(frozen=True)
class Task:
    task_id: str
    template: str
    question: str
    gold_sql: str
    ordered: bool = False  # True if the question asks for a specific row order

    def to_dict(self) -> dict:
        return asdict(self)


def _all_products():
    return [p for c in CATEGORIES for p in PRODUCTS[c]]


# each template: (name, param sampler, question fmt, gold sql fmt, ordered)
TEMPLATES = [
    ("count_city", lambda r: {"city": r.choice(CITIES)},
     "How many customers live in {city}?",
     "SELECT COUNT(*) FROM customers WHERE city = '{city}'", False),
    ("qty_product", lambda r: {"product": r.choice(_all_products())},
     "What is the total quantity of '{product}' sold across all orders? (0 if never sold)",
     "SELECT COALESCE(SUM(o.qty), 0) FROM orders o JOIN products p ON o.product_id = p.id "
     "WHERE p.name = '{product}'", False),
    ("max_price_cat", lambda r: {"cat": r.choice(CATEGORIES)},
     "What is the name of the most expensive product in the '{cat}' category?",
     "SELECT name FROM products WHERE category = '{cat}' ORDER BY price DESC LIMIT 1", False),
    ("avg_price_cat", lambda r: {"cat": r.choice(CATEGORIES)},
     "What is the average price of products in the '{cat}' category, rounded to 2 decimals?",
     "SELECT ROUND(AVG(price), 2) FROM products WHERE category = '{cat}'", False),
    ("orders_month", lambda r: {"m": r.randint(1, 12)},
     "How many orders were placed in month {m} of 2024?",
     "SELECT COUNT(*) FROM orders WHERE CAST(strftime('%m', order_date) AS INTEGER) = {m}", False),
    ("buyers_city_sorted", lambda r: {"city": r.choice(CITIES)},
     "List the names of customers from {city} who placed at least one order, "
     "sorted alphabetically, without duplicates.",
     "SELECT DISTINCT c.name FROM customers c JOIN orders o ON o.customer_id = c.id "
     "WHERE c.city = '{city}' ORDER BY c.name", True),
    ("revenue_cat", lambda r: {"cat": r.choice(CATEGORIES)},
     "What is the total revenue (quantity times price) from the '{cat}' category, rounded to 2 decimals?",
     "SELECT ROUND(SUM(o.qty * p.price), 2) FROM orders o JOIN products p ON o.product_id = p.id "
     "WHERE p.category = '{cat}'", False),
    ("top_customer", lambda r: {},
     "Which customer bought the largest total quantity of items? Break ties by name ascending. Return the name.",
     "SELECT c.name FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.id "
     "ORDER BY SUM(o.qty) DESC, c.name ASC LIMIT 1", False),
    ("count_price_above", lambda r: {"x": r.choice([50, 80, 100, 120, 150])},
     "How many products cost more than {x}?",
     "SELECT COUNT(*) FROM products WHERE price > {x}", False),
    ("distinct_buyers_cat", lambda r: {"cat": r.choice(CATEGORIES)},
     "How many distinct customers bought at least one product from the '{cat}' category?",
     "SELECT COUNT(DISTINCT o.customer_id) FROM orders o JOIN products p ON o.product_id = p.id "
     "WHERE p.category = '{cat}'", False),
]


def make_task(seed: int) -> Task:
    """Deterministic: same seed -> same task. Templates are cycled so every
    template appears equally often over consecutive seeds."""
    r = random.Random(1000 + seed)
    name, sampler, q, g, ordered = TEMPLATES[seed % len(TEMPLATES)]
    params = sampler(r)
    return Task(task_id=f"t{seed:03d}_{name}", template=name,
                question=q.format(**params), gold_sql=g.format(**params), ordered=ordered)
