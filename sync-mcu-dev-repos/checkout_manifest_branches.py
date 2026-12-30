# Checkout each repo project onto its manifest revision branch.
# Same rule as .repo/manifests/syncbr.sh: name current HEAD, do not reset to origin.
# Already-on-branch projects stay quiet; only switches, skips, and errors are printed.
from __future__ import print_function

import os
import subprocess
import sys
import xml.etree.ElementTree as ET

root = os.environ["SYNCBR_ROOT"]
manifest = os.environ["SYNCBR_MANIFEST"]
git = os.environ.get("SYNCBR_GIT", "git")
skip_paths = set()
for item in os.environ.get("SYNCBR_SKIP", "").split("|"):
    item = item.strip().replace("\\", "/").rstrip("/")
    if item:
        skip_paths.add(item)


def git_run(args, cwd):
    return subprocess.run(
        [git] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def current_branch(cwd):
    proc = git_run(["rev-parse", "--abbrev-ref", "HEAD"], cwd)
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip()


def current_upstream(cwd):
    proc = git_run(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], cwd)
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip()


def ensure_upstream(cwd, rev):
    wanted = "origin/{0}".format(rev)
    if current_upstream(cwd) == wanted:
        return True
    proc = git_run(["branch", "--set-upstream-to", wanted, rev], cwd)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "set-upstream failed").strip()
        print("[error] upstream {0}: {1}".format(wanted, err), file=sys.stderr)
        return False
    return True


tree = ET.parse(manifest)
man = tree.getroot()
default = man.find("default")
default_rev = default.get("revision") if default is not None else None

failed = 0
kept = 0
switched = 0
skipped = 0
for proj in man.findall("project"):
    path = proj.get("path") or proj.get("name")
    rev = proj.get("revision") or default_rev
    if not path or not rev:
        continue
    if rev.startswith("refs/heads/"):
        rev = rev[len("refs/heads/") :]
    elif rev.startswith("refs/") or (
        len(rev) in (7, 8, 9, 10, 11, 12, 40)
        and all(c in "0123456789abcdef" for c in rev.lower())
    ):
        print("[skip] {0}: revision={1} (not a branch)".format(path, rev))
        skipped += 1
        continue

    proj_dir = os.path.join(root, path.replace("/", os.sep))
    norm = path.replace("\\", "/").rstrip("/")
    if norm in skip_paths:
        print("[skip] {0}: dirty".format(path))
        skipped += 1
        continue
    if not os.path.isdir(proj_dir):
        print("[skip] {0}: directory missing".format(path))
        skipped += 1
        continue

    branch = current_branch(proj_dir)
    if branch == rev:
        if not ensure_upstream(proj_dir, rev):
            failed = 1
        kept += 1
        continue

    print("[checkout] {0} -> {1} (was {2})".format(path, rev, branch or "?"))
    checked = git_run(["checkout", "-B", rev], proj_dir)
    if checked.returncode != 0:
        failed = 1
        err = (checked.stderr or checked.stdout or "checkout failed").strip()
        print("[error] {0}: checkout {1} failed: {2}".format(path, rev, err), file=sys.stderr)
        continue
    if not ensure_upstream(proj_dir, rev):
        failed = 1
    switched += 1

print("[summary] kept={0} switched={1} skipped={2}".format(kept, switched, skipped))
sys.exit(failed)
