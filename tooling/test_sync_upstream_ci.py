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
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "sync-upstream.yml"
SYNC_TOOL = ROOT / "tooling" / "sync_upstream.py"

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - depends on the runner image
    yaml = None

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
        """Run the real tool the way the workflow does, then decide from its output."""
        proc = subprocess.run(
            [sys.executable, str(SYNC_TOOL), "--repo", str(repo.path), "--upstream", "upstream",
             "--json", *[a for spec in specs for a in ("--protected", spec)]],
            capture_output=True, text=True, encoding="utf-8",
        )
        return proc.returncode, sync_upstream_ci.decide(proc.returncode, json.loads(proc.stdout))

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
        self.assertEqual(decision["protected_list"], "(none)")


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
        # Naming the file anywhere is not enough: it must be the value handed to
        # --protected-file on one command line, or the tool never reads it.
        runs = [
            str(step.get("run", ""))
            for job in (self.document.get("jobs") or {}).values()
            for step in (job.get("steps") or [])
            if isinstance(step, dict)
        ]
        self.assertTrue(
            any(re.search(r"--protected-file\s+\S*tooling/protected-paths\.txt", run) for run in runs),
            "no run command passes tooling/protected-paths.txt to --protected-file",
        )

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


class SyncMergeGateTest(unittest.TestCase):
    """Ticket #51: the sync PR's merge gate is the full CI gate, and each of the three
    failure states must be able to turn the Sync Upstream workflow red."""

    def setUp(self):
        require_yaml()
        self.text = WORKFLOW.read_text(encoding="utf-8")
        self.document = yaml.safe_load(self.text)
        self.steps = [
            step
            for job in (self.document.get("jobs") or {}).values()
            for step in (job.get("steps") or [])
            if isinstance(step, dict)
        ]

    def test_merge_gate_is_the_full_ci_gate_ci_ok(self):
        # The workflow states its merge gate is the same full gate ci.yml reports as CI OK.
        self.assertIn("ci.yml", self.text)
        self.assertIn("CI OK", self.text)
        self.assertIn("全量门禁", self.text)

    def test_conflict_turns_the_workflow_red(self):
        decide = [s for s in self.steps if "sync_upstream_ci.py" in str(s.get("run", ""))]
        self.assertTrue(decide, "no step runs sync_upstream_ci.py")
        self.assertEqual(decide[0].get("id"), "decide")
        red = [s for s in self.steps if s.get("if") == "steps.decide.outputs.fail == 'true'"]
        self.assertTrue(red, "no step fails the job when decide.fail is set")
        self.assertIn("exit 1", str(red[0].get("run", "")))
        self.assertIn("::error::", str(red[0].get("run", "")))

    def test_non_empty_protected_list_turns_the_workflow_red(self):
        # A non-empty protected list decides open-draft-pr, whose fail=true is exactly
        # steps.decide.outputs.fail; the same gate asserted above makes it red.
        decision = sync_upstream_ci.decide(
            3,
            {"status": "clean", "protected_changes": [{"status": "M", "path": "app/lib/remote/a.dart"}]},
        )
        self.assertTrue(decision["fail"])
        red = [s for s in self.steps if s.get("if") == "steps.decide.outputs.fail == 'true'"]
        self.assertTrue(red)

    def test_engine_touch_turns_the_workflow_red(self):
        touch = [s for s in self.steps if s.get("id") == "engine_touch"]
        self.assertTrue(touch, "no engine_touch step")
        red = [s for s in self.steps if s.get("if") == "steps.engine_touch.outputs.hit == 'true'"]
        self.assertTrue(red, "no step fails the job when engine_touch.hit is set")
        self.assertIn("exit 1", str(red[0].get("run", "")))
        self.assertIn("::error::", str(red[0].get("run", "")))


class DocsStateAcceptanceOrderTest(unittest.TestCase):
    """docs/release.md and docs/architecture.md state that a sync PR merges on the full
    CI gate (CI OK) and on-device verification is deferred to before the release."""

    def _read(self, name):
        return (ROOT / "docs" / name).read_text(encoding="utf-8")

    def test_release_docs_state_the_order(self):
        text = self._read("release.md")
        self.assertIn("CI OK", text)
        self.assertIn("ADR 0003", text)
        self.assertIn("sync-upstream.yml", text)
        self.assertRegex(text, "真机验证[^。\n]{0,40}后置到发版前")
        self.assertRegex(text, "同步[^。\n]{0,30}合并[^。\n]{0,30}CI OK")

    def test_architecture_docs_state_the_order(self):
        text = self._read("architecture.md")
        self.assertIn("CI OK", text)
        self.assertIn("ADR 0003", text)
        self.assertIn("sync-upstream.yml", text)
        self.assertRegex(text, "真机验证[^。\n]{0,40}后置到发版前")


if __name__ == "__main__":
    unittest.main()
