import argparse
import json
import os
import random
import time
from pathlib import Path

from dotenv import load_dotenv
from github import Github, Auth

load_dotenv()

# repo label -> our category
LABEL_MAP = {
    "bug": "bug",
    "feature-request": "feature_request",
    "*question": "question",
}
EXCLUDE = {"testplan-item", "*duplicate"}  # internal test plans; duplicates come later
PAGE = 50
MIN_BODY = 50     # skip near-empty issues
MAX_BODY = 4000   # truncate long bodies to keep Claude costs down later

parser = argparse.ArgumentParser()
parser.add_argument("repo", nargs="?", default="microsoft/vscode")
parser.add_argument("--per-category", type=int, default=70)
parser.add_argument("--test-size", type=int, default=20, help="per category, held out")
parser.add_argument("--max-scan", type=int, default=300, help="hard cap on items scanned per label")
args = parser.parse_args()
if args.test_size >= args.per_category:
    parser.error("--test-size must be smaller than --per-category")

gh = Github(auth=Auth.Token(os.environ["GITHUB_TOKEN"]), per_page=PAGE, timeout=30, retry=0)
start = time.time()
print(f"Connecting to {args.repo}...", flush=True)
repo = gh.get_repo(args.repo)

dev, test = [], []
for repo_label, category in LABEL_MAP.items():
    print(f"\n[{category}] fetching closed issues labeled '{repo_label}'...", flush=True)
    label = repo.get_label(repo_label)
    kept, scanned = [], 0
    for issue in repo.get_issues(state="closed", labels=[label]):
        scanned += 1
        if scanned % PAGE == 0:
            print(f"  scanned {scanned}, kept {len(kept)} ({time.time() - start:.1f}s)", flush=True)
        if scanned > args.max_scan:
            print("  hit --max-scan cap, stopping this label")
            break
        if "/pull/" in issue.html_url:
            continue
        names = {l.name for l in issue.labels}
        if names & EXCLUDE:
            continue
        if len(names & LABEL_MAP.keys()) != 1:  # ambiguous: carries two category labels
            continue
        body = (issue.body or "").strip()
        if len(body) < MIN_BODY:
            continue
        kept.append({
            "number": issue.number,
            "url": issue.html_url,
            "title": issue.title,
            "body": body[:MAX_BODY],
            "true_label": category,
            "repo_labels": sorted(names),
        })
        if len(kept) >= args.per_category:
            break
    print(f"  done: kept {len(kept)} of {scanned} scanned")
    random.Random(42).shuffle(kept)  # fixed seed = same split every run
    test += kept[:args.test_size]
    dev += kept[args.test_size:]

out = Path("data")
out.mkdir(exist_ok=True)
for name, rows in (("eval_dev.jsonl", dev), ("eval_test.jsonl", test)):
    with open(out / name, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows):4} rows -> data/{name}")

print(f"\ntotal time: {time.time() - start:.1f}s")