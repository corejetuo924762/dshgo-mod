#!/usr/bin/env python3
"""Report what the working tree holds: temporary outputs, goldens and fixtures.

Two checks, because a temporary artifact can leak in two ways.

Every category's sample path must be ignored: this one needs nothing on disk, so
a build output nobody has produced yet is still covered the day someone does.
Every temporary path that does exist must be ignored and untracked, which is the
state a local build leaves behind; a tracked one, or one .gitignore misses, is
listed and makes the exit status non-zero.

Goldens (app/test/**/goldens, and the *.png baselines beside them) and fixtures
(**/fixtures/**) are test baselines with a source. They are reported as kept and
never as temporary artifacts; a baseline that .gitignore swallows is a problem.

This is a report, not a gate: .github/workflows/ci.yml runs it as a job of its
own, outside CI OK.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (name, pattern, sample): a directory named here is temporary in full, so its
# subtree is not walked. The sample is the path .gitignore has to ignore, and is
# what makes the rule checkable on a checkout where the directory does not exist
# yet. Patterns match the path relative to the root with "/" separators.
TEMPORARY_DIRECTORIES = (
    ("app/build", re.compile(r"^app/build$"), "app/build/"),
    ("app/android/build", re.compile(r"^app/android/build$"), "app/android/build/"),
    ("site/build", re.compile(r"^site/build$"), "site/build/"),
    ("runtime/ohos/process/build", re.compile(r"^runtime/ohos/process/build$"), "runtime/ohos/process/build/"),
    ("dist", re.compile(r"^dist$"), "dist/"),
    ("runtime/out*", re.compile(r"^runtime/out[^/]*$"), "runtime/out-arm64/"),
    ("tooling/shots", re.compile(r"^tooling/shots$"), "tooling/shots/"),
    ("app/test/promo_capture", re.compile(r"^app/test/promo_capture$"), "app/test/promo_capture/"),
    ("**/.dart_tool", re.compile(r"(?:^|/)\.dart_tool$"), "app/.dart_tool/"),
    ("**/__pycache__", re.compile(r"(?:^|/)__pycache__$"), "tooling/__pycache__/"),
    ("**/test/**/failures", re.compile(r"(?:^|/)test/(?:.*/)?failures$"), "app/test/access/failures/"),
)

# (name, pattern, sample): files that are temporary wherever they sit.
TEMPORARY_FILES = (
    ("*.apk", re.compile(r"\.apk$"), "releases/app-release.apk"),
    ("*.aab", re.compile(r"\.aab$"), "releases/app-release.aab"),
)

# Baselines kept on purpose: reported, never temporary, not walked.
KEPT_DIRECTORIES = (
    ("golden", re.compile(r"(?:^|/)goldens$")),
    ("fixture", re.compile(r"(?:^|/)fixtures$")),
)

# The *.png baselines that do not sit in a goldens directory.
GOLDEN_FILE = re.compile(r"^app/test/(?!.*/failures/).*\.png$")

VERDICT_TEXT = {
    "ignored": "ignored",
    "tracked": "TRACKED",
    "uncovered": "NOT IGNORED",
    "uncovered-rule": "NOT IGNORED",
    "kept": "kept",
    "pending": "new, to commit",
    "hidden": "IGNORED BASELINE",
}

PROBLEM_TEXT = {
    "tracked": "git tracks a temporary artifact",
    "uncovered": ".gitignore does not cover this temporary artifact",
    "uncovered-rule": ".gitignore does not cover this temporary artifact's path",
    "hidden": ".gitignore hides this baseline",
}


@dataclass(frozen=True)
class Finding:
    path: str
    category: str  # temporary | golden | fixture | rule
    rule: str
    verdict: str  # see VERDICT_TEXT


def _match(rules, path: str) -> str | None:
    for rule in rules:
        name, pattern = rule[0], rule[1]
        if pattern.search(path):
            return name
    return None


def _git(root: Path, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def _tracked(root: Path) -> set[str]:
    result = _git(root, "ls-files", "-z")
    if result.returncode != 0:
        raise SystemExit(f"git ls-files failed in {root}: {result.stderr.strip()}")
    return {path for path in result.stdout.split("\0") if path}


def _ignored(root: Path, paths: list[str]) -> set[str]:
    if not paths:
        return set()
    result = _git(root, "check-ignore", "--no-index", "-z", "--stdin", stdin="\0".join(paths) + "\0")
    # 1 is "none of them matched", which is an answer, not a failure.
    if result.returncode not in (0, 1):
        raise SystemExit(f"git check-ignore failed in {root}: {result.stderr.strip()}")
    return {path for path in result.stdout.split("\0") if path}


def _walk(root: Path) -> list[tuple[str, str, str, bool]]:
    """(path, category, rule, is directory) for everything this check reports."""
    rows: list[tuple[str, str, str, bool]] = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        directory = Path(dirpath)
        prefix = directory.relative_to(root).as_posix()
        prefix = "" if prefix == "." else prefix
        keep = []
        for name in sorted(dirnames):
            # .git is not the tree under test, and node_modules is a dependency
            # tree: neither can hold an artifact this check is about.
            if name in (".git", "node_modules"):
                continue
            rel = f"{prefix}/{name}" if prefix else name
            temporary = _match(TEMPORARY_DIRECTORIES, rel)
            if temporary:
                rows.append((rel, "temporary", temporary, True))
                continue
            kept = _match(KEPT_DIRECTORIES, rel)
            if kept:
                rows.append((rel, kept, kept, True))
                continue
            keep.append(name)
        dirnames[:] = keep
        for name in sorted(filenames):
            rel = f"{prefix}/{name}" if prefix else name
            if GOLDEN_FILE.search(rel):
                rows.append((rel, "golden", "*.png", False))
                continue
            temporary = _match(TEMPORARY_FILES, rel)
            if temporary:
                rows.append((rel, "temporary", temporary, False))
    return rows


def _is_tracked(path: str, tracked: set[str]) -> bool:
    prefix = path + "/"
    return any(name == path or name.startswith(prefix) for name in tracked)


def rules(root: Path) -> list[Finding]:
    """Every rule's sample path, and whether .gitignore ignores it."""
    samples = [(name, sample) for name, _, sample in (*TEMPORARY_DIRECTORIES, *TEMPORARY_FILES)]
    ignored = _ignored(root, [sample for _, sample in samples])
    return [
        Finding(sample, "rule", name, "ignored" if sample in ignored else "uncovered-rule")
        for name, sample in samples
    ]


def scan(root: Path) -> list[Finding]:
    tracked = _tracked(root)
    rows = _walk(root)
    # git decides an ignore rule against a directory only when asked about it as one.
    ignored = _ignored(root, [path + "/" if is_dir else path for path, _, _, is_dir in rows])
    findings = rules(root)
    for path, category, rule, is_dir in rows:
        queried = path + "/" if is_dir else path
        if category in ("golden", "fixture"):
            if _is_tracked(path, tracked):
                verdict = "kept"
            elif queried in ignored:
                verdict = "hidden"
            else:
                verdict = "pending"
        elif _is_tracked(path, tracked):
            verdict = "tracked"
        elif queried in ignored:
            verdict = "ignored"
        else:
            verdict = "uncovered"
        findings.append(Finding(path, category, rule, verdict))
    return findings


def problems(root: Path) -> list[Finding]:
    return [finding for finding in scan(root) if finding.verdict in PROBLEM_TEXT]


def report(findings: list[Finding]) -> str:
    lines = []
    for title, rows in (
        ("Ignore rules (each category's sample path)", [f for f in findings if f.category == "rule"]),
        (
            "Temporary artifacts in this checkout (ignored and untracked is the wanted state)",
            [f for f in findings if f.category == "temporary"],
        ),
        (
            "Kept test baselines (never reported as temporary)",
            [f for f in findings if f.category in ("golden", "fixture")],
        ),
    ):
        lines.append(title)
        if not rows:
            lines.append("  (none)")
        for finding in rows:
            rule = "" if finding.rule == finding.category else f"  [{finding.rule}]"
            lines.append(f"  {VERDICT_TEXT[finding.verdict]:<15} {finding.path}{rule}")
        lines.append("")
    broken = [finding for finding in findings if finding.verdict in PROBLEM_TEXT]
    if broken:
        lines.append(f"{len(broken)} problem(s):")
        for finding in broken:
            lines.append(f"  {finding.path}: {PROBLEM_TEXT[finding.verdict]}")
    else:
        lines.append("No problems.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="checkout to inspect (default: this one)")
    args = parser.parse_args(argv)
    findings = scan(args.root.resolve())
    print(report(findings))
    return 1 if any(finding.verdict in PROBLEM_TEXT for finding in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
