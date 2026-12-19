# Issue Triage Agent

**An AI agent that reads new GitHub issues and does the first pass of triage automatically, the way a support engineer would.**

When someone opens an issue on a busy open-source project, a maintainer has to read it, decide what it is, label it, check whether it's already been reported, and often ask the reporter for more details. On large projects that's hundreds of issues a week. This project uses Claude to do that first pass:

- **Classify** each issue as a bug, a feature request, or a question
- **Explain** its decision in one sentence, with a confidence score
- **Flag** low-confidence issues for a human instead of guessing *(planned)*
- **Search** for duplicates and **ask** reporters for missing information *(planned)*

Every version of the classifier is scored against **210 real issues from Microsoft's VS Code repo**, using the labels VS Code's maintainers applied by hand as the answer key. Changes are kept only if the score goes up.

### At a glance

| | |
|---|---|
| **Accuracy** | 70.7% → **88.7%** on 150 dev issues (prompt v1 → v2); **91.7%** on the 60-issue held-out test set |
| **Main failure found and fixed** | 38 of 50 "questions" misread as bugs, traced to how VS Code's maintainers use the label; v2 cut that to 7 |
| **Cost per issue** | about $0.00025 (full 150-issue eval: under $0.04) |
| **Stack** | Python · Claude API (Haiku 5.5) · GitHub API |
| **Status** | Classifier and eval pipeline done; agent tools, tracing and CI evals in progress ([roadmap](#roadmap)) |

The focus is the engineering around the model: **a measurable eval pipeline, cost and safety controls, and a written record of what broke and how it was fixed.**

---

## Why this exists

I work as a Solutions Engineer, and a large part of the job is triage: reading a new ticket, deciding what it is, and routing it. This project automates that workflow on public data so the results can be checked by anyone.

GitHub issues are a good stand-in for support tickets. Large open-source projects have years of issues that maintainers already labeled by hand, which gives a free, realistic answer key to measure against.

---

## How it works

```mermaid
flowchart LR
    A[GitHub repo<br/>closed, labeled issues] -->|fetch_eval_set.py| B[(Eval set<br/>150 dev / 60 test)]
    B -->|title + body only| C[classifier.py<br/>Claude Haiku 5.5]
    C -->|structured JSON<br/>category, confidence, reasoning| D[run_eval.py]
    B -->|maintainer label| D
    D --> E[Accuracy +<br/>confusion matrix]
    D --> F[(results/*.jsonl<br/>per-issue guesses)]
    F -->|read the misses| G[Prompt revision]
    G --> C
```

1. **Collect.** `scripts/fetch_eval_set.py` pulls closed issues from `microsoft/vscode` that maintainers labeled `bug`, `feature-request`, or `*question`.
2. **Classify.** `classifier.py` sends each issue's title and body to Claude. The model never sees the label.
3. **Score.** `run_eval.py` compares every guess to the maintainer's label and reports accuracy, a confusion matrix, and cost.
4. **Improve.** Each run is saved under its prompt version, so every change gets a score instead of a guess.

### Design decisions

| Decision | Why |
|---|---|
| **Structured output via a forced tool call** | The model must fill a schema with a fixed `enum` of categories, so the code never parses free text. |
| **`reasoning` field comes before `category`** | The model writes its justification before committing to an answer. |
| **Balanced classes (70 per category)** | In the raw data, bugs outnumber questions about 30 to 1. Balancing stops a bot that always says "bug" from scoring well. |
| **Fetch by label, not by recency** | Questions are about 1% of recent issues. Filtering server-side found 70 of each in under 8 seconds. |
| **Held-out test split (fixed seed)** | Prompts are tuned against `dev` only. `test` is run rarely, so the final score isn't inflated by overfitting. |
| **Drop issues with two category labels** | An example with no single right answer makes a bad answer key. |
| **Duplicates deferred to the agent stage** | A duplicate can't be detected from text alone; it needs a search tool. |
| **Eval data committed to git** | Re-fetching later would return different issues and make old scores incomparable. |

---

## Results

*Dev set: 150 issues (50 per category). Model: Claude Haiku 5.5.*

| Prompt version | Change | Accuracy | Cost (150 issues) |
|---|---|---|---|
| v1 | Baseline: category names only, no definitions | **70.7%** (106/150) | $0.032 |
| v2 | Repo-specific definitions; "question" = not a VS Code defect; ignore the reporter's template "Type" field | **88.7%** (133/150) | $0.037 |

**Held-out test set (60 issues, run once, never tuned on):** v2 scored **91.7%** (55/60). The gain held on unseen issues, so the prompt did not overfit to dev. With 60 issues each one is worth ~1.7 points, so dev and test are best read as "about 90%" together.

**Confusion matrix (v1, dev):** rows are the maintainer's label, columns are the model's guess.

| | → bug | → feature_request | → question | Recall |
|---|---|---|---|---|
| **bug** | **49** | 1 | 0 | 98% |
| **feature_request** | 3 | **47** | 0 | 94% |
| **question** | 38 | 2 | **10** | **20%** |

**What the baseline shows:** bugs and feature requests are close to solved. Nearly all the error is one failure mode: **38 of 50 questions were classified as bugs.** Because of this, "bug" is only right 54% of the time the model says it (49 of 90 bug guesses), so the 98% bug recall overstates how useful the bug label is. See [failure #3](#3-a-label-means-what-the-team-uses-it-to-mean) for the cause. v2 targets this single error.

Full run: 150 Claude calls, 214k input + 21k output tokens, **$0.0318**, 158 seconds (about $0.0002 per issue).

**Confusion matrix (v2, dev):**

| | → bug | → feature_request | → question | Recall |
|---|---|---|---|---|
| **bug** | **43** | 5 | 2 | 86% |
| **feature_request** | 0 | **49** | 1 | 98% |
| **question** | 7 | 2 | **41** | **82%** |

**What changed:** questions misread as bugs fell from 38 to 7, and "bug" precision rose from 54% to 86% (43 of 50 bug guesses correct). Bug recall dropped from 98% to 86%, but v1's 98% came from labeling almost everything a bug. The new error to investigate next: 5 real bugs now read as feature requests, likely because the v2 definition of a feature request ("a change to how VS Code is designed to work") overlaps with bug reports that say "this should behave differently."

**Ceiling:** reading v1's misses by hand, about a dozen issues labeled `*question` read like genuine VS Code bugs even to a person. No prompt can recover those from text alone, so some error is label noise rather than model error.

---

## Failure log

The bugs and surprises found while building this, and what was done about each.

### 1. Hidden N+1 API calls in the GitHub client
**Symptom:** a script meant to read 500 issues appeared to hang.
**Cause:** checking `issue.pull_request` on PyGithub objects triggers a lazy-load. The field isn't in the list response, so the library silently made one extra, throttled request **per issue**. The traceback showed it sleeping inside `__deferRequest`.
**Fix:** detect pull requests from `html_url` (which contains `/pull/`), a field already in the list data. About 500 requests became about 20.

### 2. A script that looked frozen but wasn't
**Symptom:** after fix #1, the script still printed nothing for 10+ seconds.
**Cause:** about 80% of items returned by the Issues API were pull requests, so the first progress message needed ~10 pages before it fired.
**Fix:** per-page progress output, a 20-second request timeout, `retry=0` so failures are loud, and a hard cap on items scanned.

### 3. A label means what the team uses it to mean
**Symptom:** in the smoke test, both misses were `*question` issues classified as bugs. The full v1 eval confirmed it at scale: 38 of 50 questions were called bugs.
**Cause:** both were error reports about **Visual Studio**, a different product. In this repo, `*question` doesn't mean "the user asked a question"; it means the maintainers judged the issue **not a defect in VS Code** and redirected it. The v1 prompt never said so.
VS Code's own [triage wiki](https://github.com/microsoft/vscode/wiki/Automated-Issue-Triaging) lists `*question` among the labels used to close issues for "won't fix" reasons, so the meaning was documented; I found it only after the eval.
**Fix:** v2 gives the model the maintainers' definitions. Questions misread as bugs dropped from 38 to 7.
**Takeaway:** labels encode a team's conventions, not dictionary definitions. Read the customer's docs and examples before building.

### 4. The model trusted the reporter, and was confidently wrong
**Symptom:** several v1 misses were reasoned as "the issue is labeled Bug in its type field." Most of the 38 misses also carried confidence of 0.85–0.95.
**Cause:** the issue template's "Type" dropdown is chosen by the reporter, not the maintainers, and the model treated it as the answer. High confidence on wrong answers means the score is not yet calibrated.
**Fix:** v2 tells the model to ignore the template's "Type" field and decide whether the cause is in VS Code or elsewhere. Confidence stays unused for routing until it is checked against accuracy (calibration).

### 5. Windows-specific traps
- PowerShell 5.1's `>` writes **UTF-16**, which made `requirements.txt` show as binary on GitHub. Fixed with `Out-File -Encoding ascii`.
- The Windows console can crash printing emoji from issue bodies; output is ASCII-sanitized, and all files are read and written as UTF-8 explicitly.

---

## Cost and safety controls

- **Cost shown before spending.** `run_eval.py` prints an estimate and waits for confirmation before making any Claude call.
- **Hard caps.** Spot checks can't exceed 20 calls; GitHub scans are capped per label.
- **Fail fast.** The eval stops after 5 consecutive errors, so a bad key or rate limit can't burn through a full run.
- **Timeouts everywhere.** 30s for Claude, 20–30s for GitHub.
- **Least-privilege tokens.** The GitHub token is fine-grained and read-only on public repos. Secrets live in `.env`, which is git-ignored.

---

## Running it

```bash
git clone https://github.com/Shrek2222/issue-triage-agent.git
cd issue-triage-agent
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows
# source .venv/bin/activate         # macOS / Linux
pip install -r requirements.txt
```

Create `.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
GITHUB_TOKEN=github_pat_...
```

Then:

```bash
python scripts/explore_labels.py microsoft/vscode   # see how a repo labels issues (free)
python scripts/fetch_eval_set.py                    # build the eval set (free)
python classifier.py                                # 6-issue smoke test (~$0.001)
python run_eval.py --limit 9                        # small eval
python run_eval.py                                  # full dev eval (~$0.03)
```

### Repo layout

```
classifier.py              # the classifier: prompt, schema, one Claude call
run_eval.py                # scores the classifier, saves per-issue results
scripts/
  explore_labels.py        # label frequency survey for any repo
  fetch_eval_set.py        # builds balanced dev/test splits
data/
  eval_dev.jsonl           # 150 issues used for tuning
  eval_test.jsonl          # 60 held-out issues
results/                   # one file per eval run, named by prompt version
```

---

## Roadmap

- [x] Environment, secrets handling, smoke test
- [x] Eval set: 210 labeled issues, balanced, with a held-out test split
- [x] Classifier with structured output
- [x] Eval runner: baseline accuracy (70.7%) and confusion matrix
- [x] Prompt iteration with a tracked score history (v1 70.7% → v2 88.7% dev, 91.7% test)
- [ ] Confidence calibration check before using confidence to route issues to a human
- [ ] Agent loop with tools: duplicate search, labeling, commenting (dry-run by default)
- [ ] Error handling: retries with backoff, step limits, resumable state
- [ ] Tracing: tokens, latency, and cost per run
- [ ] Evals in CI: fail the build if accuracy regresses
- [ ] GitHub Action trigger on new issues, piloted with a real maintainer

---

## Tech

Python 3.12 · Anthropic Claude API (Haiku 5.5) · PyGithub · GitHub Actions (planned)