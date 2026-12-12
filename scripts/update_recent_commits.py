
import json
import os
import re
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError


USERNAME = os.getenv("GITHUB_USERNAME", "ahamad-dev")
TOKEN = os.getenv("GITHUB_TOKEN")

README_FILE = Path("README.md")

START_MARKER = "<!--START_SECTION:recent-commits-->"
END_MARKER = "<!--END_SECTION:recent-commits-->"

API_BASE = "https://api.github.com"


def github_get(endpoint, params=None):

    url = f"{API_BASE}{endpoint}"

    if params:
        url += "?" + urllib.parse.urlencode(params)

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2026-03-10",
        "User-Agent": "GitHub-Profile-Updater"
    }

    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"

    request = urllib.request.Request(url, headers=headers)

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as error:

        if error.code in (404, 409):
            return []

        details = error.read().decode("utf-8", errors="replace")

        raise RuntimeError(
            f"GitHub API error {error.code}: {details}"
        )


def fetch_all_pages(endpoint, params=None):

    results = []
    page = 1

    while True:

        query = dict(params or {})
        query.update({
            "per_page": 100,
            "page": page
        })

        data = github_get(endpoint, query)

        if not isinstance(data, list):
            raise RuntimeError("Unexpected GitHub API response.")

        results.extend(data)

        if len(data) < 100:
            break

        page += 1

    return results


def get_public_repositories():

    endpoint = f"/users/{USERNAME}/repos"

    repositories = fetch_all_pages(
        endpoint,
        {
            "type": "owner",
            "sort": "pushed"
        }
    )

    # Exclude the special profile repository.
    profile_repo = f"{USERNAME}/{USERNAME}".lower()

    return [
        repo for repo in repositories
        if repo.get("full_name", "").lower() != profile_repo
    ]


def parse_date(value):

    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)

    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


def get_repository_commits(repository):

    full_name = repository["full_name"]

    print(f"Checking repository: {full_name}")

    branch_endpoint = f"/repos/{full_name}/branches"

    branches = fetch_all_pages(branch_endpoint)

    commits = []

    for branch in branches:

        branch_name = branch["name"]

        endpoint = f"/repos/{full_name}/commits"

        data = github_get(
            endpoint,
            {
                "sha": branch_name,
                "author": USERNAME,
                "per_page": 10
            }
        )

        if not isinstance(data, list):
            continue

        for item in data:

            sha = item.get("sha")

            if not sha:
                continue

            commit_data = item.get("commit", {})

            author_data = commit_data.get("author") or {}
            committer_data = commit_data.get("committer") or {}

            commit_date = (
                author_data.get("date")
                or committer_data.get("date")
            )

            if not commit_date:
                continue

            commits.append({
                "repository": full_name,
                "repo_url": repository.get("html_url"),
                "sha": sha,
                "message": commit_data.get(
                    "message", "Commit"
                ).splitlines()[0],
                "date": parse_date(commit_date),
                "url": item.get("html_url")
            })

    return commits


def get_recent_commits():

    repositories = get_public_repositories()

    print(f"Found {len(repositories)} public repositories.")

    all_commits = []
    seen = set()

    for repository in repositories:

        commits = get_repository_commits(repository)

        for commit in commits:

            key = (
                commit["repository"],
                commit["sha"]
            )

            if key not in seen:
                seen.add(key)
                all_commits.append(commit)

    all_commits.sort(
        key=lambda item: item["date"],
        reverse=True
    )

    return all_commits[:8]


def escape_markdown(message):

    return re.sub(
        r"([\\`*_{}\[\]()#+.!|>])",
        r"\\\1",
        message
    )


def generate_markdown(commits):

    if not commits:
        return (
            "_No recent public commits found. "
            "Your section will update when GitHub "
            "finds public commits attributed to you._"
        )

    lines = []

    for commit in commits:

        date = commit["date"].strftime("%d %b %Y")

        repo = commit["repository"]
        sha = commit["sha"]

        message = escape_markdown(
            commit["message"][:100]
        )

        repo_url = commit["repo_url"]
        commit_url = commit["url"]

        lines.append(
            f"- **{date}** · "
            f"[{repo}]({repo_url}) · "
            f"[`{sha[:7]}`]({commit_url}) — "
            f"{message}"
        )

    return "\n".join(lines)


def update_readme(new_content):

    if not README_FILE.exists():
        raise FileNotFoundError("README.md not found.")

    content = README_FILE.read_text(encoding="utf-8")

    if (
        content.count(START_MARKER) != 1
        or content.count(END_MARKER) != 1
    ):
        raise ValueError("README markers are missing or duplicated.")

    start = content.index(START_MARKER)
    end = content.index(END_MARKER)

    if end <= start:
        raise ValueError("Invalid README markers.")

    start += len(START_MARKER)

    updated = (
        content[:start]
        + "\n\n"
        + new_content
        + "\n\n"
        + content[end:]
    )

    if updated != content:

        README_FILE.write_text(
            updated,
            encoding="utf-8"
        )

        print("README updated successfully.")

    else:
        print("README is already up to date.")


def main():

    print("Starting GitHub profile update...")

    commits = get_recent_commits()

    markdown = generate_markdown(commits)

    update_readme(markdown)

    print("GitHub profile update completed!")


if __name__ == "__main__":
    main()
