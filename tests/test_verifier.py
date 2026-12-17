import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from sqlenv import SqlEnv, extract_sql, make_task, verify  # noqa: E402
from sqlenv.db import build_db  # noqa: E402
from sqlenv.verifier import run_query  # noqa: E402


@pytest.mark.parametrize("seed", range(40))
def test_gold_sql_passes(seed):
    """Reference solution: every task is solvable and the verifier accepts it."""
    t = make_task(seed)
    assert verify(t, t.gold_sql, seed)["pass"]


def test_deterministic():
    assert make_task(7) == make_task(7)
    a = build_db(3).execute("SELECT * FROM orders").fetchall()
    b = build_db(3).execute("SELECT * FROM orders").fetchall()
    assert a == b


def test_equivalent_rewrite_passes():
    t = make_task(4)  # orders_month
    m = int(t.gold_sql.rsplit("=", 1)[1])
    sql = f"SELECT COUNT(id) FROM orders WHERE order_date LIKE '2024-{m:02d}-%'"
    assert verify(t, sql, 4)["pass"]


def test_literal_answer_caught_by_variants():
    t = make_task(6)  # revenue_cat: large float, will not coincide
    ans = run_query(build_db(6), t.gold_sql, sandbox=False)[0][0]
    v0 = verify(t, f"SELECT {ans}", 6, n_variants=0)
    v1 = verify(t, f"SELECT {ans}", 6)
    assert v0["pass"] and not v1["pass"] and v1["reason"] == "fails_on_variant_db"


@pytest.mark.parametrize("sql,reason", [
    ("DELETE FROM orders", "not_select"),
    ("SELECT 1; DROP TABLE orders", "multi_statement"),
    ("WITH x AS (SELECT 1) INSERT INTO customers VALUES (99,'a','b')", "forbidden_op"),
    ("WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x) SELECT COUNT(*) FROM x", "timeout"),
    ("SELECT nope FROM customers", "sql_error"),
    ("", "empty"),
])
def test_attacks_rejected(sql, reason):
    v = verify(make_task(0), sql, 0)
    assert not v["pass"] and v["reason"] == reason


def test_order_matters_only_when_asked():
    t = make_task(5)  # buyers_city_sorted (ordered)
    assert t.ordered
    rev = t.gold_sql.replace("ORDER BY c.name", "ORDER BY c.name DESC")
    rows = run_query(build_db(5), t.gold_sql, sandbox=False)
    if len(rows) > 1:
        assert not verify(t, rev, 5)["pass"]


def test_extract_sql_and_env_step():
    assert extract_sql("Here:\n```sql\nSELECT 1;\n```\nbye") == "SELECT 1;"
    env = SqlEnv()
    env.reset(0)
    t = make_task(0)
    obs, r, done, info = env.step(f"```sql\n{t.gold_sql}\n```")
    assert r == 1.0 and done and "rows" in obs
