import os
import sys
import time
from collections import Counter

from dotenv import load_dotenv
from github import Github, Auth

load_dotenv()

REPO = sys.argv[1] if len(sys.argv) > 1 else "microsoft/vscode"
SAMPLE = 300      # real issues to count
PAGE = 50         # items per request (smaller = faster responses)
MAX_ITEMS = 1000  # hard cap on items scanned, PRs included (= 20 requests max)

# timeout: give up on any request after 20s. retry=0: fail loudly, don't retry silently.
gh = Github(auth=Auth.Token(os.environ["GITHUB_TOKEN"]), per_page=PAGE, timeout=20, retry=0)

start = time.time()
print(f"Connecting to {REPO}...", flush=True)
repo = gh.get_repo(REPO)
print(f"Connected in {time.time() - start:.1f}s. Fetching closed issues...", flush=True)

counts = Counter()
seen = 0
scanned = 0
for issue in repo.get_issues(state="closed"):
    scanned += 1
    if scanned % PAGE == 0:
        print(f"  page {scanned // PAGE} done: {seen} issues so far ({time.time() - start:.1f}s)", flush=True)
    if scanned >= MAX_ITEMS:
        break
    # PRs show up in the Issues API too. Check the URL rather than
    # issue.pull_request, which triggers an extra API call per issue.
    if "/pull/" in issue.html_url:
        continue
    counts.update(label.name for label in issue.labels)
    seen += 1
    if seen >= SAMPLE:
        break

print(f"\nLabels across {seen} recently closed issues in {REPO}:\n")
for name, n in counts.most_common(30):
    print(f"{n:5}  {name}")

remaining, limit = gh.rate_limiting
print(f"\nGitHub API calls left this hour: {remaining}/{limit}  |  total time: {time.time() - start:.1f}s")