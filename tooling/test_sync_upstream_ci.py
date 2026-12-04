"""Tests for tooling/sync_upstream_ci.py and .github/workflows/sync-upstream.yml.

    python3 -m unittest test_sync_upstream_ci -v

Two kinds of test. The behaviour tests build throwaway git repositories, run the
real tooling/sync_upstream.py against them, and assert the decision the CI helper
reaches from the observable exit code and JSON payload: open a normal PR, open a
draft that fails, create nothing, or fail on a conflict. The structural tests read
the workflow with PyYAML and assert only what a maintainer can see from outside:
the trigger, the protected-path source, the sync invocation, the token, the PR
body placeholder and the permissions. No internal structure is asserted.
"""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "sync-upstream.yml"

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - depends on the runner image
    yaml = None

import sync_upstream
import sync_upstream_ci


def require_yaml() -> None:
    if yaml is None:
        raise AssertionError("PyYAML is not installed; the workflow checks cannot run")


class Repo:
    """A throwaway repo with the merge driver #47 configures on the real repo."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "sync-ci-test@example.com")
        self.git("config", "user.name", "sync ci test")
        self.git("config", "merge.ours.driver", "true")
        self.git("config", "merge.ours.name", "keep our side")

    def git(self, *args, check=True):
        return subprocess.run(
            ["git", "-C", str(self.path), *args],
            capture_output=True, text=True, encoding="utf-8", check=check,
        )

    def write(self, rel, text):
        target = self.path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def read(self, rel):
        return (self.path / rel).read_text(encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def commit_on_branch(self, branch, files, message):
        self.git("checkout", "-q", branch)
        for rel, text in files.items():
            self.write(rel, text)
        self.commit(message)


def base_repo(path):
    repo = Repo(path)
    repo.write(".gitattributes", "remote/** merge=ours\n")
    repo.write("remote/link.dart", "local-line\n")
    repo.write("app.txt", "base\n")
    repo.commit("base")
    repo.git("branch", "local")
    repo.git("branch", "upstream")
    return repo


class DecisionFromRepoTest(unittest.TestCase):
    """End-to-end: the real sync tool result drives the CI decision."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _decide(self, repo, *specs):
        result = sync_upstream.sync_upstream(repo.path, "upstream", protected_paths=tuple(specs))
        payload = sync_upstream_ci.payload_from_result(result)
        return result.exit_code, sync_upstream_ci.decide(result.exit_code, payload)

    def test_upstream_advances_opens_a_normal_pr(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"local.txt": "local\n"}, "local work")
        repo.commit_on_branch("upstream", {"app.txt": "upstream\n"}, "upstream work")
        repo.git("checkout", "-q", "local")

        code, decision = self._decide(repo, "remote/**")

        self.assertEqual(code, 0)
        self.assertEqual(decision["action"], "open-pr")
        self.assertTrue(decision["open"])
        self.assertFalse(decision["draft"])
        self.assertFalse(decision["fail"])
        self.assertEqual(repo.read("app.txt"), "upstream\n")

    def test_fast_forward_input_still_opens_a_pr(self):
        repo = base_repo(self._tmp.name)
        repo.git("branch", "-f", "local", "main")
        repo.commit_on_branch("upstream", {"app.txt": "upstream\n"}, "upstream work")
        repo.git("checkout", "-q", "local")

        code, decision = self._decide(repo, "remote/**")

        self.assertEqual(code, 0)
        self.assertEqual(decision["action"], "open-pr")
        self.assertTrue(decision["open"])
        self.assertFalse(decision["draft"])

    def test_both_edit_a_protected_path_opens_a_failing_draft(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"remote/link.dart": "local version\n"}, "local remote")
        repo.commit_on_branch("upstream", {"remote/link.dart": "upstream version\n"}, "upstream remote")
        repo.git("checkout", "-q", "local")

        code, decision = self._decide(repo, "remote/**")

        self.assertEqual(code, 3)
        self.assertEqual(decision["action"], "open-draft-pr")
        self.assertTrue(decision["open"])
        self.assertTrue(decision["draft"])
        self.assertTrue(decision["fail"])
        self.assertIn("remote/link.dart", decision["protected_list"])
        self.assertIsInstance(decision["reason"], str)
        self.assertIn("受保护路径", decision["reason"])
        # The driver kept the local version; the draft is the only place it surfaces.
        self.assertEqual(repo.read("remote/link.dart"), "local version\n")

    def test_a_conflict_creates_nothing_and_fails(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"app.txt": "local\n"}, "local app")
        repo.commit_on_branch("upstream", {"app.txt": "upstream\n"}, "upstream app")
        repo.git("checkout", "-q", "local")
        head_before = repo.git("rev-parse", "HEAD").stdout.strip()

        code, decision = self._decide(repo, "remote/**")

        self.assertEqual(code, 1)
        self.assertEqual(decision["action"], "conflict")
        self.assertFalse(decision["open"])
        self.assertTrue(decision["fail"])
        self.assertIn("app.txt", decision["reason"])
        self.assertEqual(repo.git("rev-parse", "HEAD").stdout.strip(), head_before)

    def test_no_change_creates_no_pr(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"local.txt": "local\n"}, "local work")
        repo.git("checkout", "-q", "local")

        code, decision = self._decide(repo, "remote/**")

        self.assertEqual(code, 0)
        self.assertEqual(decision["action"], "up-to-date")
        self.assertFalse(decision["open"])
        self.assertFalse(decision["fail"])


class DecideUnitTest(unittest.TestCase):
    """The pure decision on exit codes the shell step can hand over."""

    def test_usage_error_fails_without_a_pr(self):
        decision = sync_upstream_ci.decide(4, {"status": "error", "detail": "not a work tree"})
        self.assertEqual(decision["action"], "error")
        self.assertFalse(decision["open"])
        self.assertTrue(decision["fail"])
        self.assertIn("not a work tree", decision["reason"])

    def test_up_to_date_payload_creates_nothing(self):
        decision = sync_upstream_ci.decide(0, {"status": "up-to-date", "protected_changes": []})
        self.assertEqual(decision["action"], "up-to-date")
        self.assertFalse(decision["open"])
        self.assertFalse(decision["fail"])

    def test_clean_payload_opens_a_pr(self):
        decision = sync_upstream_ci.decide(0, {"status": "clean", "protected_changes": []})
        self.assertEqual(decision["action"], "open-pr")
        self.assertTrue(decision["open"])
        self.assertFalse(decision["draft"])
        self.assertFalse(decision["fail"])

    def test_protected_payload_opens_a_draft_and_fails(self):
        decision = sync_upstream_ci.decide(
            3, {"status": "clean", "protected_changes": [{"status": "M", "path": "remote/a.dart"}]}
        )
        self.assertEqual(decision["action"], "open-draft-pr")
        self.assertTrue(decision["draft"])
        self.assertTrue(decision["fail"])
        self.assertIn("remote/a.dart", decision["protected_list"])

    def test_empty_protected_list_is_explicit(self):
        decision = sync_upstream_ci.decide(0, {"status": "clean", "protected_changes": []})
        self.assertEqual(decision["protected_list"], "（无）")


class WorkflowStructureTest(unittest.TestCase):
    def setUp(self):
        require_yaml()
        self.document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        # PyYAML reads the bare key "on" as the boolean True.
        self.triggers = self.document.get("on", self.document.get(True))

    def test_runs_on_a_schedule(self):
        self.assertIsNotNone(self.triggers)
        schedule = self.triggers.get("schedule")
        self.assertTrue(schedule, "no schedule trigger")
        self.assertTrue(any("cron" in entry for entry in schedule), schedule)
        self.assertIn("workflow_dispatch", self.triggers)

    def test_reads_the_protected_path_list_from_the_single_source(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("tooling/protected-paths.txt", text)

    def test_runs_the_sync_tool_in_a_bash_step(self):
        runs = [
            step.get("run", "")
            for job in (self.document.get("jobs") or {}).values()
            for step in (job.get("steps") or [])
            if isinstance(step, dict)
        ]
        self.assertTrue(any("sync_upstream" in run for run in runs), "no step runs sync_upstream")
        self.assertTrue(
            any("tooling/sync_upstream.py" in run for run in runs),
            "the step should drive tooling/sync_upstream.py",
        )

    def test_uses_the_sync_token_not_the_default_token(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("secrets.SYNC_TOKEN", text)

    def test_the_pull_request_body_carries_the_protected_change_list(self):
        steps = [
            step
            for job in (self.document.get("jobs") or {}).values()
            for step in (job.get("steps") or [])
            if isinstance(step, dict)
        ]
        create = [s for s in steps if "create-pull-request" in str(s.get("uses", ""))]
        self.assertEqual(len(create), 1, "expected one create-pull-request step")
        body = str((create[0].get("with") or {}).get("body", ""))
        self.assertIn("受保护", body)
        self.assertIn("protected_list", body)

    def test_grants_pull_request_and_contents_write(self):
        permissions = self.document.get("permissions") or {}
        self.assertEqual(permissions.get("pull-requests"), "write")
        self.assertEqual(permissions.get("contents"), "write")

    def test_serialises_concurrent_runs(self):
        self.assertIn("concurrency", self.document)


if __name__ == "__main__":
    unittest.main()
