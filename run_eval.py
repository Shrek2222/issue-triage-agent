import argparse
import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from classifier import classify, MODEL, PROMPT_VERSION, PRICE_IN, PRICE_OUT

CATS = ["bug", "feature_request", "question"]
EST_IN, EST_OUT = 1400, 150  # tokens per issue, rounded up from the spot check

parser = argparse.ArgumentParser()
parser.add_argument("--split", choices=["dev", "test"], default="dev")
parser.add_argument("--limit", type=int, help="run on a spread-out subset")
args = parser.parse_args()

with open(f"data/eval_{args.split}.jsonl", encoding="utf-8") as f:
    rows = [json.loads(line) for line in f]
if args.limit and 0 < args.limit < len(rows):
    rows = rows[:: len(rows) // args.limit][: args.limit]

est = len(rows) * (EST_IN * PRICE_IN + EST_OUT * PRICE_OUT) / 1e6
print(f"Prompt {PROMPT_VERSION} | model {MODEL} | {len(rows)} issues from '{args.split}'")
print(f"Estimated cost: ${est:.3f}")
if input("Proceed? [y/N] ").strip().lower() != "y":
    raise SystemExit("Cancelled, nothing was sent.")

results, confusion = [], Counter()
tokens_in = tokens_out = correct = errors_in_a_row = 0
start = time.time()
for i, row in enumerate(rows, 1):
    try:
        r = classify(row["title"], row["body"])
        guess = r.get("category", "error")
        tokens_in += r["input_tokens"]
        tokens_out += r["output_tokens"]
        errors_in_a_row = 0
    except Exception as e:
        r, guess = {"reasoning": f"{type(e).__name__}: {e}"}, "error"
        errors_in_a_row += 1
        print(f"  error on #{row['number']}: {type(e).__name__}", flush=True)
        if errors_in_a_row >= 5:
            print("5 errors in a row, stopping early.")
            break
    correct += guess == row["true_label"]
    confusion[(row["true_label"], guess)] += 1
    results.append({
        "number": row["number"], "title": row["title"], "true_label": row["true_label"],
        "guess": guess, "confidence": r.get("confidence"), "reasoning": r.get("reasoning"),
    })
    if i % 10 == 0:
        print(f"  {i}/{len(rows)} done, {correct} correct ({time.time() - start:.0f}s)", flush=True)

out = Path("results")
out.mkdir(exist_ok=True)
path = out / f"{PROMPT_VERSION}_{args.split}_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
with open(path, "w", encoding="utf-8") as f:
    for res in results:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")

n = len(results)
cost = tokens_in / 1e6 * PRICE_IN + tokens_out / 1e6 * PRICE_OUT
print(f"\nAccuracy: {correct}/{n} = {correct / n:.1%}")
print("\nConfusion matrix (rows = truth, columns = guess):")
cols = CATS + ["error"]
print(f"{'':18}" + "".join(f"{c:>17}" for c in cols))
for t in CATS:
    print(f"{t:18}" + "".join(f"{confusion[(t, g)]:>17}" for g in cols))
print(f"\nTokens: {tokens_in} in + {tokens_out} out | cost ${cost:.4f} | {time.time() - start:.0f}s")
print(f"Saved per-issue results to {path}")