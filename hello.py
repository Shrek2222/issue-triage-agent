import os
from dotenv import load_dotenv
import anthropic
from github import Github, Auth

load_dotenv()  # reads .env into environment variables

# Claude: the SDK picks up ANTHROPIC_API_KEY automatically
claude = anthropic.Anthropic()
resp = claude.messages.create(
    model="claude-haiku-5-5",
    max_tokens=100,
    messages=[{"role": "user", "content": "Say hello in five words."}],
)
print("Claude:", resp.content[0].text)

# GitHub: authenticate with your token and read a public repo
gh = Github(auth=Auth.Token(os.environ["GITHUB_TOKEN"]))
repo = gh.get_repo("microsoft/vscode")
print("Repo:", repo.full_name, "| open issues:", repo.open_issues_count)