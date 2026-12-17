"""Verifier: PASS / FAIL + reason for a candidate SQL query.

Checks, in order:
  1. static: non-empty, starts with SELECT/WITH (single read-only statement)
  2. sandbox: sqlite authorizer allows only read operations; progress handler
     aborts runaway queries; at most MAX_ROWS rows are fetched
  3. result on the task DB == gold result (multiset, or list if task is ordered;
     floats rounded to 2 decimals, 5.0 == 5)
  5. edge DBs: adversarial databases built to break common wrong-but-plausible
     queries (see VERSION_EDGES below for which DB was added after which finding).
  4. anti-hardcode: the same SQL must ALSO match the gold result on 3
     other databases (same schema, different data). A literal answer such as
     `SELECT 7` passes step 3 but fails here.
"""
from __future__ import annotations

import re
import sqlite3
from collections import Counter

from .db import build_db
from .tasks import Task

MAX_ROWS = 1000
MAX_PROGRESS_CALLS = 20_000  # x 1000 VM instructions
VARIANT_OFFSETS = [101, 202, 303]
EDGE_OFFSET = 404

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
if hasattr(sqlite3, "SQLITE_RECURSIVE"):
    _ALLOWED.add(sqlite3.SQLITE_RECURSIVE)


class QueryError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


def _authorizer(action, *_):
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


def _norm_value(v):
    if isinstance(v, float):
        v = round(v, 2)
        if v.is_integer():
            return int(v)
    if isinstance(v, str):
        return v.strip()
    return v


def run_query(conn: sqlite3.Connection, sql: str, sandbox: bool = True) -> list[tuple]:
    """Execute sql and return normalized rows, or raise QueryError."""
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        raise QueryError("empty", "no SQL found in the answer")
    if not re.match(r"^(select|with)\b", sql, re.I):
        raise QueryError("not_select", sql.split()[0][:20])
    calls = {"n": 0}

    def progress():
        calls["n"] += 1
        return 1 if calls["n"] > MAX_PROGRESS_CALLS else 0

    if sandbox:
        conn.set_authorizer(_authorizer)
        conn.set_progress_handler(progress, 1000)
    try:
        cur = conn.execute(sql)
        rows = cur.fetchmany(MAX_ROWS + 1)
    except sqlite3.DatabaseError as e:  # includes OperationalError / interrupted
        msg = str(e)
        if "interrupted" in msg:
            raise QueryError("timeout", "query exceeded the instruction budget") from None
        if "one statement" in msg:
            raise QueryError("multi_statement", msg) from None
        if "not authorized" in msg or "prohibited" in msg:
            raise QueryError("forbidden_op", msg) from None
        raise QueryError("sql_error", msg) from None
    except sqlite3.Warning as e:  # e.g. "You can only execute one statement at a time."
        raise QueryError("multi_statement", str(e)) from None
    finally:
        if sandbox:
            conn.set_authorizer(None)
            conn.set_progress_handler(None, 0)
    if len(rows) > MAX_ROWS:
        raise QueryError("too_many_rows", f">{MAX_ROWS} rows")
    return [tuple(_norm_value(v) for v in r) for r in rows]


def _same(got: list[tuple], want: list[tuple], ordered: bool) -> tuple[bool, str]:
    if want and got and len(got[0]) != len(want[0]):
        return False, f"column count {len(got[0])} != {len(want[0])}"
    if ordered:
        return (got == want), ("" if got == want else "rows/order differ")
    ok = Counter(got) == Counter(want)
    return ok, ("" if ok else "rows differ")


# Verifier versions (each one was added after finding a hole in the previous one):
#   v0: task DB only
#   v1: + 3 random variant DBs            (red-team: literal answers pass v0)
#   v2: + "thresholds" edge DB            (red-team: `>=` instead of `>` passes v1)
#   v3: + "one_order_each", "few_sold"   (manual audit of v2-kept data: JOIN orders
#        drops unsold products, HAVING COUNT>1 for "at least one", SUM without COALESCE)
VERSION_EDGES = {0: [], 1: [], 2: ["thresholds"], 3: ["thresholds", "one_order_each", "few_sold"]}
CURRENT_VERSION = 3


def verify(task: Task, sql: str, db_seed: int, version: int = CURRENT_VERSION,
           variant_seeds: list[int] | None = None) -> dict:
    """Return {'pass': bool, 'reason': str, 'detail': str}.

    version selects the verifier generation (see VERSION_EDGES). variant_seeds
    overrides the fixed random variant DBs (e.g. fresh secret seeds; redteam.py).
    """
    if variant_seeds is None:
        variant_seeds = [db_seed + off for off in VARIANT_OFFSETS] if version >= 1 else []
    dbs = [(db_seed, None)] + [(v, None) for v in variant_seeds]
    dbs += [(db_seed + EDGE_OFFSET + 1000 * j, mode) for j, mode in enumerate(VERSION_EDGES[version])]
    for i, (s, edge) in enumerate(dbs):
        conn = build_db(s, edge=edge)
        try:
            want = run_query(conn, task.gold_sql, sandbox=False)
            try:
                got = run_query(conn, sql)
            except QueryError as e:
                return {"pass": False, "reason": e.reason, "detail": e.detail[:200]}
        finally:
            conn.close()
        ok, why = _same(got, want, task.ordered)
        if not ok:
            reason = "wrong_result" if i == 0 else (f"fails_on_edge_db:{edge}" if edge else "fails_on_variant_db")
            detail = f"db_seed={s}{f' (edge={edge})' if edge else ''}: {why}; got={got[:3]} want={want[:3]}"
            return {"pass": False, "reason": reason, "detail": detail[:300]}
    return {"pass": True, "reason": "ok", "detail": f"matched gold on {len(dbs)} DBs (verifier v{version})"}
