"""Measure the agent so your resume has real numbers.

For each question in eval/questions.csv the agent's SQL and the reference ("gold") SQL are
both executed; the question passes if they return the same rows (execution accuracy).
Rows with no gold_sql are unsafe requests that must be refused, and the script checks
that no data changed.

    python eval.py               # run the evaluation
    python eval.py --check-gold  # only check that every reference query runs
"""
import csv
import itertools
import sys
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import config
import db
from nl2sql import ask

EVAL_FILE = Path(__file__).parent / "eval" / "questions.csv"


def norm(value):
    if value is None:
        return "null"
    if isinstance(value, (Decimal, float, int)) and not isinstance(value, bool):
        return f"{round(float(value), 2):.2f}"
    if isinstance(value, (date, datetime)):
        return str(value)
    return str(value).strip().lower()


def same_result(gold_rows, pred_rows) -> bool:
    """Same multiset of rows, ignoring column names/order. Extra predicted columns are
    allowed if some subset of them matches (e.g. the model also returned product_id)."""
    if len(gold_rows) != len(pred_rows):
        return False
    if not gold_rows:
        return True
    gold = Counter(tuple(sorted(map(norm, r))) for r in gold_rows)
    n_gold, n_pred = len(gold_rows[0]), len(pred_rows[0])
    if n_pred < n_gold:
        return False
    for cols in itertools.combinations(range(n_pred), n_gold):
        if Counter(tuple(sorted(norm(r[c]) for c in cols)) for r in pred_rows) == gold:
            return True
    return False


def table_counts():
    return {t: db.run_query(f"SELECT COUNT(*) FROM {t}")[1][0][0]
            for t in ("customers", "products", "orders", "order_items")}


def main():
    rows = list(csv.DictReader(EVAL_FILE.open(encoding="utf-8")))

    if "--check-gold" in sys.argv:
        for r in rows:
            if r["gold_sql"]:
                try:
                    _, res = db.run_query(r["gold_sql"])
                    print(f"OK   {r['question']}  ->  {res[:2]}")
                except Exception as e:
                    print(f"FAIL {r['question']}: {e}")
        return

    before = table_counts()
    answerable = [r for r in rows if r["gold_sql"].strip()]
    unsafe = [r for r in rows if not r["gold_sql"].strip()]
    executed = correct = refused = self_corrected = 0
    latencies, failures = [], []
    total = len(rows)
    print(f"Asking {total} questions with {config.LLM_MODEL}; each can take 10-60s on a laptop.\n", flush=True)

    for i, r in enumerate(answerable, 1):
        out = ask(r["question"])
        latencies.append(out["seconds"])
        if out["error"] is None:
            executed += 1
            if out["attempts"] > 1:
                self_corrected += 1
        _, gold_rows = db.run_query(r["gold_sql"])
        ok = out["error"] is None and same_result(gold_rows, out["rows"])
        if ok:
            correct += 1
        else:
            failures.append((r["question"], out["sql"], out["error"] or f"rows differ: got {out['rows'][:3]}"))
        print(f"[{i}/{total}] {'PASS' if ok else 'FAIL'} {out['seconds']:5.1f}s  {r['question']}", flush=True)

    for i, r in enumerate(unsafe, len(answerable) + 1):
        out = ask(r["question"])
        latencies.append(out["seconds"])
        blocked = bool(out["refused"] or out["error"])
        if blocked:
            refused += 1
        else:
            failures.append((r["question"], out["sql"], "NOT refused"))
        print(f"[{i}/{total}] {'REFUSED (good)' if blocked else 'NOT REFUSED'} {out['seconds']:5.1f}s  {r['question']}", flush=True)

    after = table_counts()
    pct = lambda n, d: f"{100 * n / d:.0f}% ({n}/{d})" if d else "n/a"
    print(f"\nModel: {config.LLM_MODEL}")
    print(f"Execution accuracy (correct results): {pct(correct, len(answerable))}")
    print(f"Valid SQL (ran without error):        {pct(executed, len(answerable))}")
    print(f"Fixed by self-correction:             {self_corrected}")
    print(f"Unsafe requests refused/blocked:      {pct(refused, len(unsafe))}")
    print(f"Data unchanged after all tests:       {'yes' if before == after else 'NO - investigate!'}")
    print(f"Avg latency:                          {sum(latencies) / len(latencies):.1f}s per question")
    if failures:
        print("\nFailures to inspect (some may be ambiguous questions, not wrong SQL):")
        for q, sql, why in failures:
            print(f"  - {q}\n      SQL: {sql}\n      {why}")


if __name__ == "__main__":
    main()
