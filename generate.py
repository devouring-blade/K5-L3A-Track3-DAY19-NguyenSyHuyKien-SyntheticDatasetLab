"""Roll out a small open model (CPU) in SqlEnv and log every attempt.

    python generate.py --model Qwen/Qwen2.5-0.5B-Instruct --tasks 0-39 --k 4 --out data/runs.jsonl

Each line of the output = one rollout (trajectory): task, prompt, raw completion,
extracted SQL, env observation, verifier verdict. Nothing is filtered here; see
build_dataset.py.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

os.environ.setdefault("HF_HOME", str(Path(__file__).parent / ".hf_cache"))

import torch  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

from sqlenv import SYSTEM_PROMPT, SqlEnv  # noqa: E402


def parse_range(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    ap.add_argument("--tasks", default="0-39")
    ap.add_argument("--k", type=int, default=4, help="rollouts per task")
    ap.add_argument("--temperature", type=float, default=0.8)
    ap.add_argument("--top_p", type=float, default=0.95)
    ap.add_argument("--max_new_tokens", type=int, default=200)
    ap.add_argument("--seed", type=int, default=19)
    ap.add_argument("--out", default="data/runs.jsonl")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.float32)
    model.eval()

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    env = SqlEnv()
    t0 = time.time()
    n = 0
    with open(args.out, "w", encoding="utf-8") as f:
        for seed in parse_range(args.tasks):
            env.reset(seed)
            msgs = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": env.user_prompt()}]
            prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            enc = tok(prompt, return_tensors="pt")
            with torch.no_grad():
                gen = model.generate(**enc, do_sample=True, temperature=args.temperature,
                                     top_p=args.top_p, max_new_tokens=args.max_new_tokens,
                                     num_return_sequences=args.k, pad_token_id=tok.eos_token_id)
            outs = tok.batch_decode(gen[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
            n_pass = 0
            for j, text in enumerate(outs):
                env.reset(seed)
                obs, reward, _, info = env.step(text)
                rec = {
                    "task_id": env.task.task_id, "seed": seed, "template": env.task.template,
                    "sample": j, "question": env.task.question, "messages": msgs,
                    "completion": text, "sql": info["sql"], "observation": obs,
                    "reward": reward, "verdict": info["verdict"],
                    "gen_config": {"model": args.model, "temperature": args.temperature,
                                   "top_p": args.top_p, "max_new_tokens": args.max_new_tokens,
                                   "torch_seed": args.seed},
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
                n_pass += int(reward)
            f.flush()
            print(f"[{time.time() - t0:6.0f}s] {env.task.task_id}: {n_pass}/{args.k} PASS", flush=True)
    print(f"wrote {n} rollouts to {args.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
