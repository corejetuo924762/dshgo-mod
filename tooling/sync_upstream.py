#!/usr/bin/env python3
"""Merge upstream into the local fork without ever silently dropping the
official changes it overwrites on the protected paths.

    python3 tooling/sync_upstream.py --upstream upstream/main \
        --protected-file tooling/protected-paths.txt

It merges [upstream] into the checked-out branch with --no-ff, so a custom
merge driver on the protected paths actually runs: git never calls a merge
driver on a fast-forward, and the driver keeps the local version *silently*.
Because that silence would hide official fixes, the tool also lists every
protected path upstream changed between the merge base and upstream, whether
the driver resolved them or not. A non-empty list is a non-zero exit.

The protected-path list is an input (repeated --protected specs, or a
--protected-file of one spec per line). The tool does not decide what is
protected or configure any merge driver; it is the merge-and-report half.

Exit codes:
    0  merged (or already up to date); upstream changed no protected path
    3  merged cleanly, but upstream changed protected paths (review the list)
    1  conflict: the merge did not complete; the tree is restored and the
       conflicting files are listed
    4  usage or repository error (bad ref, not a work tree, no merge base,
       dirty work tree)

The merge runs in a work tree, so it must start from a clean one: a dirty
tree is refused (4) rather than risking unrelated edits in a merge --abort.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
from dataclasses import dataclass, field

EXIT_OK = 0
EXIT_CONFLICT = 1
EXIT_PROTECTED = 3
EXIT_ERROR = 4


class GitError(RuntimeError):
    """A git call failed in a way the caller cannot treat as a merge result."""


@dataclass
class ProtectedChange:
    """One protected path upstream changed, as git --name-status reports it."""

    status: str
    path: str


@dataclass
class SyncResult:
    """The outcome of one sync: clean, up-to-date, or conflict."""

    status: str  # "clean" | "up-to-date" | "conflict" | "usage-error"
    base: str | None = None
    merge_commit: str | None = None
    conflict_files: list[str] = field(default_factory=list)
    protected_changes: list[ProtectedChange] = field(default_factory=list)
    detail: str = ""

    @property
    def exit_code(self) -> int:
        if self.status == "conflict":
            return EXIT_CONFLICT
        if self.status == "usage-error":
            return EXIT_ERROR
        if self.protected_changes:
            return EXIT_PROTECTED
        return EXIT_OK


def _git(repo, *args, check=True) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if check and proc.returncode != 0:
        raise GitError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc


def _commit(repo, ref: str) -> str:
    proc = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}", check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise GitError(f"not a commit: {ref}")
    return proc.stdout.strip()


def _protected_changes(repo, base: str, upstream: str, paths: tuple[str, ...]) -> list[ProtectedChange]:
    """The protected paths upstream changed, between the merge base and upstream."""
    if not paths:
        return []
    # --no-renames keeps this a flat status/path list; --name-status -z splits on NUL.
    proc = _git(repo, "diff", "--name-status", "-z", "--no-renames", base, upstream, "--", *paths)
    tokens = proc.stdout.split("\0")
    changes: list[ProtectedChange] = []
    for i in range(0, len(tokens) - 1, 2):
        status, path = tokens[i], tokens[i + 1]
        if status and path:
            changes.append(ProtectedChange(status=status, path=path))
    return changes


def sync_upstream(
    repo,
    upstream: str,
    *,
    protected_paths: tuple[str, ...] = (),
) -> SyncResult:
    """Merge [upstream] into the checked-out branch in [repo] with --no-ff.

    Returns a [SyncResult]; a conflict is a result (exit code 1), not an
    exception. Raises [GitError] only for non-merge failures.
    """
    repo = pathlib.Path(repo)
    top = _git(repo, "rev-parse", "--show-toplevel", check=False)
    if top.returncode != 0 or not top.stdout.strip():
        raise GitError(f"not inside a git work tree: {repo}")
    repo = pathlib.Path(top.stdout.strip())

    up = _commit(repo, upstream)
    loc = _commit(repo, "HEAD")

    # The merge runs in the work tree; a dirty one risks losing unrelated
    # edits when a conflicting merge is aborted, so refuse it up front.
    dirty = _git(repo, "status", "--porcelain", "--untracked-files=no", check=False)
    if dirty.returncode != 0:
        raise GitError(dirty.stderr.strip() or "git status failed")
    if dirty.stdout.strip():
        raise GitError("work tree has uncommitted changes; commit or stash them before syncing")

    mb = _git(repo, "merge-base", loc, up, check=False)
    if mb.returncode != 0 or not mb.stdout.strip():
        raise GitError(f"no merge base between HEAD and {upstream}")
    base = mb.stdout.strip()

    protected = _protected_changes(repo, base, up, tuple(protected_paths))

    if _git(repo, "merge-base", "--is-ancestor", up, loc, check=False).returncode == 0:
        # Upstream adds nothing the local branch does not already have.
        return SyncResult(status="up-to-date", base=base, protected_changes=protected)

    merge = _git(repo, "merge", "--no-ff", "--no-edit", up, check=False)
    if merge.returncode == 0:
        commit = _git(repo, "rev-parse", "HEAD").stdout.strip()
        return SyncResult(status="clean", base=base, merge_commit=commit, protected_changes=protected)

    conflicted = _git(repo, "diff", "--name-only", "--diff-filter=U", "-z", check=False)
    files = [p for p in conflicted.stdout.split("\0") if p]
    _git(repo, "merge", "--abort", check=False)
    if files:
        return SyncResult(
            status="conflict",
            base=base,
            conflict_files=files,
            protected_changes=protected,
            detail=merge.stderr.strip(),
        )
    # A failed merge with no unmerged files (an untracked file in the way, say)
    # is not a conflict; report it as a plain failure instead of crashing.
    return SyncResult(
        status="usage-error",
        base=base,
        protected_changes=protected,
        detail=merge.stderr.strip() or merge.stdout.strip() or "merge failed",
    )


def _read_protected_specs(path: str) -> list[str]:
    lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    return [s for s in (line.strip() for line in lines) if s and not s.startswith("#")]


def _print_human(result: SyncResult) -> None:
    if result.status == "up-to-date":
        print("up to date: nothing to merge from upstream")
    elif result.status == "conflict":
        print("conflict: the merge did not complete; the tree was restored")
        for name in result.conflict_files:
            print(f"  conflict  {name}")
    else:
        print(f"merged: {result.merge_commit}")
    if result.protected_changes:
        count = len(result.protected_changes)
        print(f"upstream changed {count} protected path(s); review before accepting:")
        for change in result.protected_changes:
            print(f"  {change.status}\t{change.path}")
    else:
        print("upstream changed no protected path")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--repo", default=".", help="work tree to merge in (default: .)")
    parser.add_argument("--upstream", required=True, help="ref to merge in, e.g. upstream/main")
    parser.add_argument(
        "--protected", action="append", default=[], metavar="PATHSPEC",
        help="a protected path or pattern (repeatable)",
    )
    parser.add_argument("--protected-file", metavar="FILE", help="file of protected specs, one per line (# comments)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    def usage_error(message):
        parser.print_usage(sys.stderr)
        print(f"sync_upstream: {message}", file=sys.stderr)
        raise SystemExit(EXIT_ERROR)

    parser.error = usage_error
    args = parser.parse_args(argv)

    specs = list(args.protected)
    if args.protected_file:
        specs += _read_protected_specs(args.protected_file)

    try:
        result = sync_upstream(args.repo, args.upstream, protected_paths=tuple(specs))
    except GitError as error:
        if args.json:
            print(json.dumps({"status": "error", "detail": str(error)}, ensure_ascii=False))
        else:
            print(f"sync_upstream: {error}", file=sys.stderr)
        return EXIT_ERROR

    if result.status == "usage-error":
        if args.json:
            print(json.dumps({"status": "usage-error", "detail": result.detail}, ensure_ascii=False))
        else:
            print(f"sync_upstream: merge failed: {result.detail}", file=sys.stderr)
        return result.exit_code

    if args.json:
        print(json.dumps({
            "status": result.status,
            "base": result.base,
            "merge_commit": result.merge_commit,
            "conflict_files": result.conflict_files,
            "protected_changes": [{"status": c.status, "path": c.path} for c in result.protected_changes],
        }, ensure_ascii=False))
    else:
        _print_human(result)
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
