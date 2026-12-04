#!/usr/bin/env python3
"""Detect whether the official tree touches engine files covered by our patches.

The official repo (ccch1mneyyy/dsh-Go) does not vendor node_modules, so the 143
engine files our pins cover have no same-named path upstream: comparing covered
files by upstream path cannot work. The only three honest signals that the
official tree touched the engine patch layer are (docs/research/upstream-sync-strategy.md
sections 4/5, ADR 0003/0004):

  1. runtime/build-runtime.sh's DSH_VERSION. If the official repo moves it, the
     engine version changes and our whole before/after hash chain is invalidated.
     This is the strongest signal: a hit means every patch is affected.
  2. The patch .diff files and pins.json under runtime/patches/: the official
     repo edited a patch file that our declared (targetSets) set intersects.
  3. runtime/locks/ (the official npm lock, dsh-<version>/).

This tool only *detects*. It never rewrites pins.json, never runs rtbuild
--record, and never touches any patch or lock: re-pinning is a human loop
(ADR 0003). The verdict is a pure function of the pinned version, the official
version, the list of official patch-file changes and the list of official lock
changes, so it is unit-testable without a runner.

    python3 tooling/engine_patch_touch.py --upstream-ref upstream/main --json

Exit codes: 0 = miss (silent), 3 = hit (the sync run must go red), 2 = cannot run
(bad ref, missing pin, no merge base, bad arguments). Exit 2 is its own code
because 1 is a merge conflict elsewhere in the sync workflow and 3 is a hit.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

EXIT_MISS = 0
EXIT_HIT = 3
EXIT_CANNOT_RUN = 2

DEFAULT_UPSTREAM = "upstream/main"
DEFAULT_BASE = "HEAD"
BUILD_RUNTIME = "runtime/build-runtime.sh"
PINS_REL = "runtime/patches/pins.json"
PATCH_DIR = "runtime/patches/"
LOCKS_DIR = "runtime/locks/"


def read_dsh_version(text):
    """Extract the pinned engine version from build-runtime.sh.

    Handles both the shell-default form DSH_VERSION="${DSH_VERSION:-x.y.z}" the
    repo uses and a plain DSH_VERSION=x.y.z assignment.
    """
    match = re.search(r'DSH_VERSION="\$\{DSH_VERSION:-([^}]+)\}"', text)
    if match:
        return match.group(1).strip()
    match = re.search(r'^\s*DSH_VERSION="?([0-9][^"\s}]*)"?', text, re.MULTILINE)
    if match:
        return match.group(1).strip()
    return None


def declared_patch_names(pins):
    """Patch names our targetSets declare (android/ohos). Falls back to all pins."""
    names = set()
    sets = pins.get("targetSets") or {}
    for platform in ("android", "ohos"):
        for name in sets.get(platform) or []:
            names.add(name)
    if not names:
        names = set((pins.get("patches") or {}).keys())
    return names


def decide(pinned_version, pins, official_dsh_version, official_changed_patch_files,
           official_changed_lock_files=()):
    """Judge whether the official tree touched our engine patch layer.

    Returns {hit, kind, severity, affected, reason, summary}. Pure: no git, no
    filesystem, no side effects. A version-pin change invalidates the whole chain
    (ADR 0004) so every pinned patch is affected; otherwise only patch names that
    intersect our declared set and actually carry a pin for the pinned version hit.
    An engine lock change is weaker than both: the patch files still apply, but the
    dependency tree they patch may have moved, so it is a high hit over the locks.
    """
    declared = declared_patch_names(pins)
    pins_patches = pins.get("patches") or {}
    pinned_patches = sorted(
        name for name in declared if pinned_version in (pins_patches.get(name) or {})
    )

    if official_dsh_version != pinned_version:
        affected = pinned_patches or sorted(declared)
        return {
            "hit": True,
            "kind": "version-change",
            "severity": "critical",
            "affected": affected,
            "reason": (
                "官方 build-runtime.sh 的 DSH_VERSION 由 %s 变为 %s：引擎版本变化使本仓整条 "
                "before/after 补丁哈希链失效，全部 %d 个补丁需人工重钉（ADR 0003/0004）。"
                % (pinned_version, official_dsh_version or "(缺失)", len(affected))
            ),
            "summary": "引擎版本钉变化，命中全部补丁（需人工重钉）",
        }

    changed_names = {os.path.basename(path) for path in official_changed_patch_files or []}
    affected = sorted(name for name in pinned_patches if name in changed_names)
    if affected:
        return {
            "hit": True,
            "kind": "patch-touched",
            "severity": "high",
            "affected": affected,
            "reason": (
                "官方改动了本仓已声明并被钉的补丁文件：%s；需人工评估补丁是否仍适用，"
                "命中不代表可自动重钉（ADR 0003）。" % "、".join(affected)
            ),
            "summary": "官方触及本仓补丁文件 %d 个（需人工评估）" % len(affected),
        }

    changed_locks = sorted(official_changed_lock_files or [])
    if changed_locks:
        return {
            "hit": True,
            "kind": "locks-change",
            "severity": "high",
            "affected": changed_locks,
            "reason": (
                "官方改动了引擎锁文件：%s；补丁文件未变，但依赖树可能已移动，"
                "需人工确认补丁仍适用（ADR 0003）。" % "、".join(changed_locks)
            ),
            "summary": "官方触及引擎锁 %d 个（需人工评估）" % len(changed_locks),
        }

    return {
        "hit": False,
        "kind": "no-engine-change",
        "severity": "none",
        "affected": [],
        "reason": "官方未触及 DSH_VERSION、已声明补丁文件或引擎锁，无需人工处理。",
        "summary": "未触及引擎补丁层",
    }


def _cannot_run(message):
    """Exit 2: the tool could not read its inputs at all; no verdict exists."""
    print("engine_patch_touch: %s" % message, file=sys.stderr)
    raise SystemExit(EXIT_CANNOT_RUN)


def _read_text(path):
    try:
        with open(path, encoding="utf-8") as source:
            return source.read()
    except OSError as error:
        _cannot_run("cannot read %s: %s" % (path, error))


def _git(root, *args):
    return subprocess.run(
        ["git", "-C", root, *args],
        capture_output=True, text=True, encoding="utf-8",
    )


def collect(repo_root, base_ref, upstream_ref):
    """Read the two official inputs (version pin + changed patch files) from git.

    Reads the pinned version from our own build-runtime.sh (the ADR 0004 pin)
    and compares it to the version the official ref pins. The pins.json version
    keys only decide which patches carry a pin. Never writes anything.
    """
    try:
        pins = json.loads(_read_text(os.path.join(repo_root, PINS_REL)))
    except json.JSONDecodeError as error:
        _cannot_run("cannot parse %s: %s" % (PINS_REL, error))
    pinned_version = read_dsh_version(_read_text(os.path.join(repo_root, BUILD_RUNTIME)))
    if pinned_version is None:
        _cannot_run("no DSH_VERSION found in local %s" % BUILD_RUNTIME)

    shown = _git(repo_root, "show", "%s:%s" % (upstream_ref, BUILD_RUNTIME))
    if shown.returncode != 0:
        _cannot_run(
            "cannot read %s from %s: %s" % (BUILD_RUNTIME, upstream_ref, shown.stderr.strip())
        )
    official_dsh_version = read_dsh_version(shown.stdout)
    if official_dsh_version is None:
        _cannot_run("no DSH_VERSION found in %s:%s" % (upstream_ref, BUILD_RUNTIME))

    merge_base = _git(repo_root, "merge-base", base_ref, upstream_ref)
    if merge_base.returncode != 0:
        _cannot_run(
            "cannot compute merge-base of %s..%s: %s"
            % (base_ref, upstream_ref, merge_base.stderr.strip())
        )
    base_sha = merge_base.stdout.strip()

    return {
        "pins": pins,
        "pinned_version": pinned_version,
        "official_dsh_version": official_dsh_version,
        "changed_patch_files": _changed_paths(repo_root, base_sha, upstream_ref, PATCH_DIR),
        "changed_lock_files": _changed_paths(repo_root, base_sha, upstream_ref, LOCKS_DIR),
        "merge_base": base_sha,
    }


def _changed_paths(repo_root, base_sha, upstream_ref, pathspec):
    """Tracked paths the official ref changed under one pathspec, since merge base."""
    diff = _git(
        repo_root, "diff", "--name-only", "%s..%s" % (base_sha, upstream_ref), "--", pathspec
    )
    if diff.returncode != 0:
        _cannot_run("cannot diff %s: %s" % (pathspec, diff.stderr.strip()))
    return [line for line in diff.stdout.splitlines() if line.strip()]


def _write_output(handle, name, value):
    text = str(value)
    if "\n" in text:
        handle.write("%s<<__ENGINE_TOUCH_EOF__\n%s\n__ENGINE_TOUCH_EOF__\n" % (name, text))
    else:
        handle.write("%s=%s\n" % (name, text))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo-root", default=".", help="repository root (default: cwd)")
    parser.add_argument("--base-ref", default=DEFAULT_BASE,
                        help="ref the merge-base is taken from (default: HEAD)")
    parser.add_argument("--upstream-ref", default=DEFAULT_UPSTREAM,
                        help="official ref to inspect (default: upstream/main)")
    parser.add_argument("--json", action="store_true", help="print the decision as JSON")
    parser.add_argument("--github-output", help="append hit/affected/reason/summary here")
    args = parser.parse_args(argv)

    data = collect(args.repo_root, args.base_ref, args.upstream_ref)
    decision = dict(decide(
        data["pinned_version"], data["pins"],
        data["official_dsh_version"], data["changed_patch_files"],
        data["changed_lock_files"],
    ))
    decision["pinnedVersion"] = data["pinned_version"]
    decision["officialDshVersion"] = data["official_dsh_version"]
    decision["changedPatchFiles"] = data["changed_patch_files"]
    decision["changedLockFiles"] = data["changed_lock_files"]

    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as handle:
            _write_output(handle, "hit", "true" if decision["hit"] else "false")
            _write_output(handle, "severity", decision["severity"])
            _write_output(handle, "affected", ", ".join(decision["affected"]) or "（无）")
            _write_output(handle, "reason", decision["reason"])
            _write_output(handle, "summary", decision["summary"])

    if args.json:
        print(json.dumps(decision, ensure_ascii=False, sort_keys=True, indent=2))
    elif decision["hit"]:
        print("命中（%s/%s）：%s\n受影响补丁：%s"
              % (decision["kind"], decision["severity"], decision["reason"],
                 ", ".join(decision["affected"])))
    else:
        print("未命中：%s" % decision["reason"])

    return EXIT_HIT if decision["hit"] else EXIT_MISS


if __name__ == "__main__":
    raise SystemExit(main())
