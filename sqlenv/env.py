"""Environment: reset(seed) -> observation, step(action) -> (observation, reward, done, info).

One episode = one question. The model's action is a SQL query (string). The
environment executes it in a read-only sandbox on the task DB, shows the model the
first rows (or the error), and the verifier decides PASS/FAIL.
"""
from __future__ import annotations

import re

from .db import SCHEMA, build_db
from .tasks import Task, make_task
from .verifier import QueryError, run_query, verify

SYSTEM_PROMPT = (
    "You are an expert SQLite assistant. Given a database schema and a question, "
    "write ONE SQLite SELECT query that answers it. Reply with the query inside a "
    "```sql code block and nothing else."
)


def extract_sql(text: str) -> str:
    """Take the first ```sql ... ``` (or ``` ... ```) block; fall back to the raw text."""
    m = re.search(r"```(?:sql|sqlite)?\s*(.*?)```", text, re.S | re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"```(?:sql|sqlite)?\s*(.*)", text, re.S | re.I)  # unterminated block
    if m:
        return m.group(1).strip()
    return text.strip()


class SqlEnv:
    def __init__(self, verifier_version: int | None = None):
        self.verifier_version = verifier_version
        self.task: Task | None = None
        self.db_seed: int | None = None
        self.trajectory: list[dict] = []

    def reset(self, seed: int) -> dict:
        self.task = make_task(seed)
        self.db_seed = seed
        self.trajectory = []
        obs = {"schema": SCHEMA, "question": self.task.question}
        self.trajectory.append({"role": "env", "obs": obs})
        return obs

    def user_prompt(self) -> str:
        return f"Schema:\n{SCHEMA}\n\nQuestion: {self.task.question}"

    def step(self, action: str) -> tuple[dict, float, bool, dict]:
        assert self.task is not None, "call reset() first"
        sql = extract_sql(action)
        conn = build_db(self.db_seed)
        try:
            rows = run_query(conn, sql)
            obs = {"rows": rows[:5], "n_rows": len(rows)}
        except QueryError as e:
            obs = {"error": e.reason, "detail": e.detail[:200]}
        finally:
            conn.close()
        kw = {} if self.verifier_version is None else {"version": self.verifier_version}
        verdict = verify(self.task, sql, self.db_seed, **kw)
        reward = 1.0 if verdict["pass"] else 0.0
        self.trajectory.append({"role": "model", "action": action, "sql": sql})
        self.trajectory.append({"role": "env", "obs": obs, "verdict": verdict})
        return obs, reward, True, {"verdict": verdict, "sql": sql}
