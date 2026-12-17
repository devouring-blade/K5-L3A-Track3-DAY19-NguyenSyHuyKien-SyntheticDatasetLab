"""Filter rollouts into a dataset. Pure stdlib, deterministic.

    python build_dataset.py --runs data/pilot_runs.jsonl data/runs_10-29.jsonl --out dataset

Outputs (in --out):
  kept.jsonl       PASS rollouts, de-duplicated per task by normalised SQL (SFT-ready "messages")
  rejected.jsonl   every FAIL rollout with the verifier reason
  dpo_pairs.jsonl  (prompt, chosen=PASS, rejected=FAIL) pairs for tasks that have both
  stats.json       all counts below, recomputable from runs.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


def norm_sql(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip().rstrip(";")).lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", default=["data/pilot_runs.jsonl", "data/runs_10-29.jsonl"])
    ap.add_argument("--out", default="dataset")
    args = ap.parse_args()

    runs = [json.loads(line) for p in args.runs for line in open(p, encoding="utf-8") if line.strip()]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    by_task = defaultdict(list)
    for r in runs:
        by_task[r["task_id"]].append(r)

    kept, rejected, pairs = [], [], []
    dup_removed = 0
    for tid, rs in by_task.items():
        seen = set()
        passes, fails = [], []
        for r in rs:
            if r["verdict"]["pass"]:
                key = norm_sql(r["sql"])
                if key in seen:
                    dup_removed += 1
                    continue
                seen.add(key)
                passes.append(r)
            else:
                fails.append(r)
        for r in passes:
            kept.append({
                "task_id": tid, "template": r["template"], "sample": r["sample"],
                "messages": r["messages"] + [{"role": "assistant", "content": f"```sql\n{r['sql'].strip()}\n```"}],
                "sql": r["sql"], "verdict": r["verdict"], "model": r["gen_config"]["model"],
            })
        for r in fails:
            rejected.append({
                "task_id": tid, "template": r["template"], "sample": r["sample"],
                "question": r["question"], "completion": r["completion"], "sql": r["sql"],
                "reason": r["verdict"]["reason"], "detail": r["verdict"]["detail"],
            })
        for c, rj in zip(passes, fails):
            pairs.append({"task_id": tid, "prompt": c["messages"],
                          "chosen": f"```sql\n{c['sql'].strip()}\n```", "rejected": rj["completion"],
                          "rejected_reason": rj["verdict"]["reason"]})

    def dump(name, rows):
        with open(out / name, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    dump("kept.jsonl", kept)
    dump("rejected.jsonl", rejected)
    dump("dpo_pairs.jsonl", pairs)

    n_pass = sum(r["verdict"]["pass"] for r in runs)
    per_task = {tid: sum(r["verdict"]["pass"] for r in rs) for tid, rs in by_task.items()}
    k = Counter(len(rs) for rs in by_task.values())
    tmpl = defaultdict(lambda: [0, 0])
    for r in runs:
        tmpl[r["template"]][0] += r["verdict"]["pass"]
        tmpl[r["template"]][1] += 1
    stats = {
        "model": runs[0]["gen_config"] if runs else None,
        "rollouts_total": len(runs),
        "tasks": len(by_task),
        "rollouts_per_task": dict(k),
        "pass": n_pass,
        "fail": len(runs) - n_pass,
        "pass_rate": round(n_pass / len(runs), 4) if runs else None,
        "kept_after_dedup": len(kept),
        "duplicate_pass_removed": dup_removed,
        "rejected": len(rejected),
        "dpo_pairs": len(pairs),
        "tasks_all_pass": sum(1 for t, p in per_task.items() if p == len(by_task[t])),
        "tasks_all_fail": sum(1 for p in per_task.values() if p == 0),
        "tasks_mixed": sum(1 for t, p in per_task.items() if 0 < p < len(by_task[t])),
        "fail_reasons": dict(Counter(r["reason"] for r in rejected).most_common()),
        "pass_rate_by_template": {t: f"{p}/{n}" for t, (p, n) in sorted(tmpl.items())},
        "pass_per_task": per_task,
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if k != "pass_per_task"}, indent=2))


if __name__ == "__main__":
    main()
