#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).with_name("manifest.json")


def git(*args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=ROOT, text=True, capture_output=True, check=False
    )
    if check and proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def git_rc(*args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args], cwd=ROOT, text=True, capture_output=True, check=False
    )
    return proc.returncode, proc.stdout.strip()


def tree_has(ref: str, path: str) -> bool:
    return git_rc("cat-file", "-e", f"{ref}:{path}")[0] == 0


def count_pair(out: str) -> tuple[int, int]:
    parts = out.split()
    if len(parts) != 2:
        return 0, 0
    return int(parts[0]), int(parts[1])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Report custom branch state against an upstream ref"
    )
    parser.add_argument(
        "--ref",
        help="upstream ref to compare against (default: manifest upstream.tracking_ref)",
    )
    parser.add_argument(
        "--json", action="store_true", help="print machine-readable JSON"
    )
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text())
    integration = manifest["integration_branch"]
    upstream = args.ref or manifest["upstream"]["tracking_ref"]

    rc, upstream_commit = git_rc("rev-parse", "--verify", f"{upstream}^{{commit}}")
    if rc != 0:
        print(f"upstream ref not found: {upstream}", file=sys.stderr)
        return 2

    rc, merge_base = git_rc("merge-base", upstream, integration)
    if rc != 0 or not merge_base:
        print(f"no merge base between {upstream} and {integration}", file=sys.stderr)
        return 2

    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    dirty = [line for line in git("status", "--porcelain").splitlines() if line]

    left, right = count_pair(
        git("rev-list", "--left-right", "--count", f"{upstream}...{integration}")
    )
    custom_delta = git("diff", "--shortstat", f"{merge_base}..{integration}")
    tree_delta = git("diff", "--shortstat", f"{upstream}..{integration}")
    local_commits = [
        line
        for line in git("log", "--oneline", f"{merge_base}..{integration}").splitlines()
        if line
    ]

    forbidden_found = [
        path for path in manifest["forbidden_paths"] if tree_has(integration, path)
    ]

    rc_plugins, plugins_out = git_rc(
        "ls-tree", "--name-only", f"{integration}:plugins/platforms"
    )
    plugins = (
        [line for line in plugins_out.splitlines() if line] if rc_plugins == 0 else []
    )
    allowed_plugins = set(manifest["allowed_platform_plugins"])
    unexpected_plugins = sorted(set(plugins) - allowed_plugins)
    missing_plugins = sorted(allowed_plugins - set(plugins))

    stack = []
    for entry in manifest["history_stack"]:
        name = entry["branch"]
        rc_branch, _ = git_rc("rev-parse", "--verify", "--quiet", f"refs/heads/{name}")
        ancestor = (
            rc_branch == 0
            and git_rc("merge-base", "--is-ancestor", name, integration)[0] == 0
        )
        stack.append(
            {
                "branch": name,
                "purpose": entry["purpose"],
                "exists": rc_branch == 0,
                "ancestor_of_integration": ancestor,
            }
        )

    leftovers = [
        path for path in manifest["known_leftovers"] if tree_has(integration, path)
    ]

    result = {
        "branch": branch,
        "integration_branch": integration,
        "upstream_ref": upstream,
        "upstream_commit": upstream_commit,
        "merge_base": merge_base,
        "upstream_only_commits": left,
        "custom_only_commits": right,
        "custom_delta": custom_delta,
        "tree_delta": tree_delta,
        "local_commits": local_commits,
        "dirty_files": dirty,
        "forbidden_found": forbidden_found,
        "platform_plugins": plugins,
        "unexpected_platform_plugins": unexpected_plugins,
        "missing_platform_plugins": missing_plugins,
        "history_stack": stack,
        "known_leftovers": leftovers,
        "ok": not forbidden_found and not unexpected_plugins,
    }

    if args.json:
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1

    print("custom workflow status")
    print(
        f"branch: {branch} ({'dirty: ' + str(len(dirty)) + ' files' if dirty else 'clean'})"
    )
    print(f"upstream: {upstream} ({upstream_commit[:10]})")
    print(f"merge base: {merge_base[:10]}")
    print(f"upstream-only commits: {left}")
    print(f"custom-only commits: {right}")
    print(f"custom delta: {custom_delta or 'none'}")
    print(f"tree-to-tree delta: {tree_delta or 'none'}")
    print("local stack commits:")
    for line in local_commits:
        print(f"  {line}")
    print("removed-feature checks:")
    print(
        f"  forbidden paths: {'OK' if not forbidden_found else 'VIOLATIONS: ' + ', '.join(forbidden_found)}"
    )
    print(f"  platform plugins: {', '.join(plugins) or '(none)'}")
    if unexpected_plugins:
        print(f"  unexpected platform plugins: {', '.join(unexpected_plugins)}")
    if missing_plugins:
        print(f"  missing allowed platform plugins: {', '.join(missing_plugins)}")
    print("history stack:")
    for item in stack:
        state = (
            "ancestor"
            if item["ancestor_of_integration"]
            else ("present" if item["exists"] else "missing")
        )
        print(f"  {item['branch']}: {state} ({item['purpose']})")
    if leftovers:
        print("known leftovers:")
        for path in leftovers:
            print(f"  {path}")
    if dirty:
        print("dirty files:")
        for line in dirty:
            print(f"  {line}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
