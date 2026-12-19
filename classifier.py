import argparse
import json

import anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-haiku-5-5"
PROMPT_VERSION = "v2"
PRICE_IN, PRICE_OUT = 0.10, 0.50  # USD per million tokens (Haiku 5.5; check the pricing page)

SYSTEM_PROMPT = """You triage GitHub issues for the VS Code repository.
Classify each issue into exactly one category, the way this repo's maintainers label issues:

- bug: a defect in VS Code itself. Something in VS Code or its built-in features behaves differently from how it is designed to, and the VS Code team would fix it in this repo.
- feature_request: a request for new behavior, or a change to how VS Code is designed to work.
- question: an issue the maintainers would close as not a VS Code defect, even if it reads like a bug report. This includes problems caused by other products or services (Visual Studio, GitHub Actions, Codespaces or course environments, third-party extensions), the user's own setup, code, permissions or policies, and requests for help using VS Code.

The "Type" field in the issue template is chosen by the reporter, so do not rely on it.
When an issue reports an error, decide whether the cause is in VS Code itself or somewhere else."""

CLASSIFY_TOOL = {
    "name": "classify_issue",
    "description": "Record the classification of a GitHub issue.",
    "input_schema": {
        "type": "object",
        "properties": {
            "reasoning": {"type": "string", "description": "One short sentence."},
            "category": {"type": "string", "enum": ["bug", "feature_request", "question"]},
            "confidence": {"type": "number", "description": "0.0 to 1.0"},
        },
        "required": ["reasoning", "category", "confidence"],
    },
}

# timeout: give up on a stuck request after 30s. max_retries: retry brief network errors twice.
client = anthropic.Anthropic(timeout=30, max_retries=2)


def classify(title, body):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=400,  # caps the reply length, and so the cost
        system=SYSTEM_PROMPT,
        tools=[CLASSIFY_TOOL],
        tool_choice={"type": "tool", "name": "classify_issue"},  # must answer via the tool
        messages=[{"role": "user", "content": f"Title: {title}\n\n{body}"}],
    )
    block = next(b for b in resp.content if b.type == "tool_use")
    result = dict(block.input)
    result["input_tokens"] = resp.usage.input_tokens
    result["output_tokens"] = resp.usage.output_tokens
    return result


def safe(text):
    # The Windows console can crash on emoji; replace anything non-ASCII when printing.
    return text.encode("ascii", "replace").decode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=6)
    args = parser.parse_args()
    limit = min(args.limit, 20)  # hard cap: this is a spot check, not the eval

    with open("data/eval_dev.jsonl", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    sample = rows[:: len(rows) // limit][:limit]  # spread across all three categories

    tokens_in = tokens_out = correct = 0
    for row in sample:
        r = classify(row["title"], row["body"])
        tokens_in += r["input_tokens"]
        tokens_out += r["output_tokens"]
        guess = r.get("category")
        correct += guess == row["true_label"]
        mark = "OK  " if guess == row["true_label"] else "MISS"
        print(f"{mark} #{row['number']}  truth={row['true_label']}  guess={guess}  conf={r.get('confidence')}")
        print(f"       {safe(row['title'])[:80]}")
        print(f"       {safe(r.get('reasoning', ''))[:120]}\n", flush=True)

    cost = tokens_in / 1e6 * PRICE_IN + tokens_out / 1e6 * PRICE_OUT
    print(f"{correct}/{len(sample)} correct | {tokens_in} in + {tokens_out} out tokens | cost ${cost:.4f}")