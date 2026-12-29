#!/usr/bin/env python3
"""Print the version of the desktop to publish, taken from its newest changelog.

usage: release.py [--again]

The changelogs are the files of releases/ in the singularity-desktop repository, at the
commit components.json pins. A version that is already published is refused unless
--again is given, so every release brings its own changelog.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

LIST = Path(__file__).resolve().parent / "components.json"
DESKTOP = "repos/singularityos-lab/singularity-desktop/contents/releases"
PACKAGES = "repos/singularityos-lab/packaging/releases/tags/deb"
NAME = re.compile(r"(\d{4}\.\d{1,2}\.(\d+))\.json")


def ask(path, *arguments):
    return subprocess.run(["gh", "api", path, *arguments],
                          check=True, capture_output=True, text=True).stdout


def main():
    commit = next(item["commit"] for item in json.loads(LIST.read_text())
                  if item["name"] == "singularity-desktop-data")
    found = [match for item in json.loads(ask(f"{DESKTOP}?ref={commit}"))
             if (match := NAME.fullmatch(item["name"]))]
    if not found:
        raise SystemExit("releases/ of singularity-desktop has no changelog to publish")
    newest = max(found, key=lambda match: int(match[2]))
    version, number = newest[1], newest[2]
    changelog = json.loads(ask(f"{DESKTOP}/{newest[0]}?ref={commit}",
                               "-H", "Accept: application/vnd.github.raw+json"))
    if changelog["version"] != version or not changelog["changes"]:
        raise SystemExit(f"{newest[0]} names another version or has no changes")
    online = ask(PACKAGES, "--jq", ".assets[].name").splitlines()
    if "--again" not in sys.argv[1:] and any(
            name.startswith(f"singularity-shell_{version}-") for name in online):
        raise SystemExit(f"{version} is already published: add the changelog of the next release")
    print(f"version={version}")
    print(f"number={number}")


if __name__ == "__main__":
    main()
