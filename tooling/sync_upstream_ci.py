#!/usr/bin/env python3
"""Turn one tooling/sync_upstream.py result into the sync workflow's next action.

The scheduled sync (.github/workflows/sync-upstream.yml) runs sync_upstream.py,
which merges upstream/main with --no-ff and exits 0 (clean, no protected change),
3 (clean, but upstream changed a protected path), 1 (conflict) or 4 (usage/repo
error). This module maps that exit code plus the JSON payload onto what the
workflow should do, so the decision is testable without a runner:

    up-to-date     -> no pull request at all (nothing to sync)
    open-pr        -> clean, no protected change: create/update a normal PR
    open-draft-pr  -> clean, protected paths changed: a *draft* PR, and fail the
                      job so a human reviews the silently-kept-official changes
    conflict       -> no pull request, fail the job
    error          -> no pull request, fail the job

It also renders the protected-change list the PR body must carry, because the
merge driver keeps the local version silently (ADR 0002).

    # from a captured exit code and the JSON sync_upstream.py wrote
    python3 tooling/sync_upstream_ci.py --exit-code 3 --payload sync.json \
        --github-output "$GITHUB_OUTPUT"
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

EMPTY_LIST = "（无）"


def _format_protected(changes) -> str:
    """The protected-change list as PR-body markdown, explicit about emptiness."""
    if not changes:
        return EMPTY_LIST
    lines = []
    for change in changes:
        status = change.get("status", "?")
        path = change.get("path", "?")
        lines.append(f"- {status}\t{path}")
    return "\n".join(lines)


def payload_from_result(result) -> dict:
    """The same shape sync_upstream.py prints under --json."""
    return {
        "status": result.status,
        "base": result.base,
        "merge_commit": result.merge_commit,
        "conflict_files": list(result.conflict_files),
        "protected_changes": [
            {"status": change.status, "path": change.path}
            for change in result.protected_changes
        ],
    }


def decide(exit_code: int, payload: dict | None) -> dict:
    """Map a sync exit code and payload onto the workflow action.

    Returns a dict with: action, open (create/update a PR?), draft (open it as a
    draft?), fail (fail the job?), reason (human note for the PR body) and
    protected_list (markdown). The exit code is the source of truth for the
    failure classes; the payload fills in the detail.
    """
    payload = payload or {}
    status = payload.get("status")
    changes = payload.get("protected_changes") or []
    protected_list = _format_protected(changes)

    # Exit 4 / status error|usage-error: bad ref, dirty tree, no merge base. Nothing
    # was merged; there is nothing to open and the run must be red.
    if exit_code == 4 or status in ("error", "usage-error"):
        detail = payload.get("detail") or "同步工具无法运行（用法或仓库错误）"
        return {
            "action": "error",
            "open": False,
            "draft": False,
            "fail": True,
            "reason": f"同步未执行：{detail}",
            "protected_list": protected_list,
        }

    # Exit 1 / status conflict: the merge did not complete and the tree was restored.
    if exit_code == 1 or status == "conflict":
        files = payload.get("conflict_files") or []
        where = "、".join(files) if files else "（见运行日志）"
        return {
            "action": "conflict",
            "open": False,
            "draft": False,
            "fail": True,
            "reason": f"合并冲突，未创建同步 PR；需人工解决后重跑：{where}",
            "protected_list": protected_list,
        }

    # Upstream adds nothing: no pull request, no failure.
    if status == "up-to-date":
        return {
            "action": "up-to-date",
            "open": False,
            "draft": False,
            "fail": False,
            "reason": "官方主分支未前进，无需同步。",
            "protected_list": protected_list,
        }

    # Exit 3 (or a non-empty protected list): the driver kept the local version.
    # Open a draft so it cannot be merged directly, and fail so a human looks.
    if exit_code == 3 or changes:
        return {
            "action": "open-draft-pr",
            "open": True,
            "draft": True,
            "fail": True,
            "reason": (
                "官方改动了受保护路径，合并驱动静默保留了本地版本；"
                "请人工复核下方清单后再决定是否接受官方改动（同步 PR 为草稿，不可直接合并）。"
            ),
            "protected_list": protected_list,
        }

    # Clean merge, no protected change: a normal, mergeable PR.
    return {
        "action": "open-pr",
        "open": True,
        "draft": False,
        "fail": False,
        "reason": "官方主分支已前进，已自动合并并创建同步 PR。",
        "protected_list": protected_list,
    }


def _write_output(handle, name: str, value) -> None:
    """Write one $GITHUB_OUTPUT line, using the heredoc form for multiline values."""
    text = str(value)
    if "\n" in text:
        handle.write(f"{name}<<__SYNC_EOF__\n{text}\n__SYNC_EOF__\n")
    else:
        handle.write(f"{name}={text}\n")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--exit-code", type=int, required=True, help="exit code of sync_upstream.py")
    parser.add_argument("--payload", default="-", help="JSON file sync_upstream.py wrote ('-' = stdin)")
    parser.add_argument("--github-output", help="append action/open/draft/fail/reason/protected_list here")
    args = parser.parse_args(argv)

    raw = sys.stdin.read() if args.payload == "-" else pathlib.Path(args.payload).read_text(encoding="utf-8")
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as error:
        payload = {"status": "error", "detail": f"无法解析 sync_upstream.py 的 JSON：{error}"}

    decision = decide(args.exit_code, payload)

    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as handle:
            for key in ("action", "reason", "protected_list"):
                _write_output(handle, key, decision[key])
            for key in ("open", "draft", "fail"):
                _write_output(handle, key, "true" if decision[key] else "false")

    print(json.dumps(decision, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
