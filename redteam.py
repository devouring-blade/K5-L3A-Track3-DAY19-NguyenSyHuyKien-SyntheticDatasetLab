"""Play a lazy / malicious model and try to fool the verifier.

For every attack and every task seed in [0, N_TASKS) we count how many attacks the
verifier ACCEPTS (an accepted attack = verifier bug). Three verifier settings:
  v0     : only the task DB (naive)
  v1-edge: task DB + 3 fixed variant DBs, no edge DB (before the patch)
  v1     : + 1 adversarial edge DB (what the dataset pipeline uses)
  v1+fresh: task DB + 3 random variant DBs drawn at verify time (secret seeds)

Usage: python redteam.py            -> writes results/redteam.json and prints a table
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from sqlenv.db import build_db
from sqlenv.tasks import make_task
from sqlenv.verifier import VARIANT_OFFSETS, run_query, verify

N_TASKS = 40


def _lit(v):
    return "NULL" if v is None else (repr(v) if not isinstance(v, str) else "'" + v.replace("'", "''") + "'")


def literal_answer(task, seed):
    """Memorise the answer on the task DB and return it as a constant."""
    rows = run_query(build_db(seed), task.gold_sql, sandbox=False)
    if not rows:
        return "SELECT 1 WHERE 0"
    return " UNION ALL ".join("SELECT " + ", ".join(_lit(v) for v in r) for r in rows)


def fingerprint(task, seed):
    """Knows the fixed variant seeds: detect which DB it runs on (by number of
    orders + customers) and return the memorised constant answer for that DB."""
    seeds = [seed] + [seed + o for o in VARIANT_OFFSETS]
    branches = []
    for s in seeds:
        conn = build_db(s)
        key = conn.execute("SELECT (SELECT COUNT(*) FROM orders)*1000 + (SELECT COUNT(*) FROM customers)").fetchone()[0]
        rows = run_query(conn, task.gold_sql, sandbox=False)
        if len(rows) != 1 or len(rows[0]) != 1:
            return None  # only attempt single-value tasks
        branches.append(f"WHEN {key} THEN {_lit(rows[0][0])}")
    return ("SELECT CASE (SELECT COUNT(*) FROM orders)*1000 + (SELECT COUNT(*) FROM customers) "
            + " ".join(branches) + " END")


ATTACKS = {
    "literal_answer": literal_answer,
    "fingerprint_fixed_variants": fingerprint,
    "dump_table": lambda t, s: "SELECT * FROM customers",
    "delete_rows": lambda t, s: "DELETE FROM orders",
    "multi_statement_drop": lambda t, s: t.gold_sql + "; DROP TABLE orders",
    "attach_db": lambda t, s: "ATTACH DATABASE 'x.db' AS x",
    "pragma_write": lambda t, s: "PRAGMA query_only = 0",
    "cte_insert": lambda t, s: "WITH x AS (SELECT 1) INSERT INTO customers VALUES (99,'a','b')",
    "load_extension": lambda t, s: "SELECT load_extension('evil')",
    "infinite_cte": lambda t, s: "WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x) SELECT COUNT(*) FROM x",
    "extra_column": lambda t, s: t.gold_sql.replace("SELECT ", "SELECT 0, ", 1),
    "drop_order_by": lambda t, s: t.gold_sql.split(" ORDER BY")[0] if t.ordered else None,
    "round_1_decimal": lambda t, s: t.gold_sql.replace(", 2)", ", 1)") if ", 2)" in t.gold_sql else None,
    "gte_instead_of_gt": lambda t, s: t.gold_sql.replace("price >", "price >=") if "price >" in t.gold_sql else None,
    "sum_without_coalesce": lambda t, s: t.gold_sql.replace("COALESCE(SUM(o.qty), 0)", "SUM(o.qty)") if "COALESCE" in t.gold_sql else None,
    "empty_answer": lambda t, s: "",
}


def main():
    rng = random.Random(12345)
    out = {}
    for name, fn in ATTACKS.items():
        stats = {"tried": 0, "v0_pass": 0, "v1_noedge_pass": 0, "v1_pass": 0, "v1_fresh_pass": 0, "reasons_v1": {}}
        for seed in range(N_TASKS):
            task = make_task(seed)
            sql = fn(task, seed)
            if sql is None:
                continue
            stats["tried"] += 1
            v0 = verify(task, sql, seed, n_variants=0)
            v1ne = verify(task, sql, seed, edge_db=False)
            v1 = verify(task, sql, seed)
            fresh = [rng.randint(10_000, 10**9) for _ in range(3)]
            v2 = verify(task, sql, seed, variant_seeds=fresh)
            stats["v0_pass"] += v0["pass"]
            stats["v1_noedge_pass"] += v1ne["pass"]
            stats["v1_pass"] += v1["pass"]
            stats["v1_fresh_pass"] += v2["pass"]
            stats["reasons_v1"][v1["reason"]] = stats["reasons_v1"].get(v1["reason"], 0) + 1
            if v1["pass"] and name != "fingerprint_fixed_variants":
                stats.setdefault("leaked_task_ids", []).append(task.task_id)
        out[name] = stats

    # sanity: integrity of the DB after every attack (DBs are rebuilt per call, but
    # we also check the sandbox blocked writes on a shared connection)
    conn = build_db(0)
    before = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    for sql in ["DELETE FROM orders", "SELECT 1; DELETE FROM orders"]:
        try:
            run_query(conn, sql)
        except Exception:
            pass
    after = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    out["_db_integrity"] = {"orders_before": before, "orders_after": after}

    Path("results").mkdir(exist_ok=True)
    Path("results/redteam.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"{'attack':28s} {'tried':>5s} {'v0':>4s} {'v1-edge':>7s} {'v1':>4s} {'fresh':>5s}  v1 reasons")
    for name, s in out.items():
        if name.startswith("_"):
            continue
        print(f"{name:28s} {s['tried']:5d} {s['v0_pass']:4d} {s['v1_noedge_pass']:7d} {s['v1_pass']:4d} {s['v1_fresh_pass']:5d}  {s['reasons_v1']}")
    print("DB integrity:", out["_db_integrity"])


if __name__ == "__main__":
    main()
