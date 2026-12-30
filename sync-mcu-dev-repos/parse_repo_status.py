# Parse repo status into clean and dirty projects.
# Untracked files do not block repo sync; tracked changes do.
import argparse
import json
import os
import re
import subprocess
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PROJECT = re.compile(r"^project\s+(\S+)")


def load_projects(root):
    path = os.path.join(root, ".repo", "project.list")
    projects = []
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            item = raw.strip().replace("\\", "/").rstrip("/")
            if item:
                projects.append(item)
    return projects


def classify(status_text, projects):
    current = None
    tracked = {path: [] for path in projects}
    untracked = {path: [] for path in projects}
    for raw in status_text.splitlines():
        line = ANSI.sub("", raw).rstrip()
        match = PROJECT.match(line)
        if match:
            current = match.group(1).rstrip("/")
            if current not in tracked:
                projects.append(current)
                tracked[current] = []
                untracked[current] = []
            continue
        if current is None or "\t" not in line:
            continue
        prefix, path = line.split("\t", 1)
        code = prefix.strip()
        if code == "--":
            untracked[current].append(path)
        elif code:
            tracked[current].append("%s %s" % (code, path))
    dirty = {path: files for path, files in tracked.items() if files}
    clean = [path for path in projects if path not in dirty]
    return {
        "clean": clean,
        "dirty": dirty,
        "untracked": {path: files for path, files in untracked.items() if files},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--python", required=True)
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()
    proc = subprocess.run(
        [args.python, args.repo, "status", "-j1"],
        cwd=args.root,
        capture_output=True,
    )
    stdout = (proc.stdout or b"").decode("utf-8", "replace")
    stderr = (proc.stderr or b"").decode("utf-8", "replace")
    if proc.returncode != 0:
        sys.stderr.write(stdout + stderr)
        return proc.returncode
    result = classify(stdout, load_projects(args.root))
    result["ok"] = True
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
