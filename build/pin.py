#!/usr/bin/env python3
"""Pin every component to the head of its default branch.

usage: pin.py [COMPONENT...]
"""
import json
import subprocess
import sys
from functools import cache
from pathlib import Path

LIST = Path(__file__).resolve().parent / "components.json"
GITHUB = "https://github.com/singularityos-lab/"


@cache
def head(repo):
    answer = subprocess.run(["git", "ls-remote", f"{GITHUB}{repo}.git", "HEAD"],
                            check=True, capture_output=True, text=True).stdout
    return answer.split()[0]


def main():
    wanted = set(sys.argv[1:])
    components = json.loads(LIST.read_text())
    for item in components:
        if wanted and item["name"] not in wanted:
            continue
        if "repos" in item:
            item["repos"] = {repo: head(repo) for repo in item["repos"]}
        else:
            item["commit"] = head(item["repo"])
    LIST.write_text(json.dumps(components, indent=2) + "\n")


if __name__ == "__main__":
    main()
