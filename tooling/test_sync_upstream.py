"""Scenario tests for tooling/sync_upstream.py.

    python3 -m unittest discover -s tooling -p "test_*.py"

Each test builds a throwaway git repo, feeds it two refs and a protected-path
list, and asserts only what the tool promises from the outside: the shape of the
result tree, the protected-change list, and the exit code. No internal
structure is asserted.
"""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tooling" / "sync_upstream.py"


class Repo:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "sync-test@example.com")
        self.git("config", "user.name", "sync test")
        # What #47 configures on the real repo: a driver that keeps our side and
        # reports a clean merge. The tool must still surface the overwritten
        # official change, because the driver hides it.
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

    def rev(self, ref="HEAD"):
        return self.git("rev-parse", ref).stdout.strip()

    def commit_on_branch(self, branch, files, message):
        """Check out [branch] and commit [files] (rel -> text) onto it."""
        self.git("checkout", "-q", branch)
        for rel, text in files.items():
            self.write(rel, text)
        self.commit(message)


def base_repo(path):
    """A repo whose merge base has a protected path and a plain file."""
    repo = Repo(path)
    repo.write(".gitattributes", "remote/** merge=ours\n")
    repo.write("remote/link.dart", "local-line\n")
    repo.write("app.txt", "base\n")
    repo.commit("base")
    # local and upstream both start at the merge base; each test advances one,
    # the other, or both.
    repo.git("branch", "local")
    repo.git("branch", "upstream")
    return repo


def run_tool(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, encoding="utf-8",
    )


class SyncUpstreamTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _run(self, repo, *args):
        return run_tool("--repo", str(repo.path), *args)

    def _human_diff(self, repo, base, upstream, spec):
        """The paths a person sees in the default diff from base to upstream."""

        # The plain, default form a person runs: a rename is one R line that
        # names both paths. The tool must surface the same set of paths.
        out = repo.git("diff", "--name-status", base, upstream, "--", spec).stdout
        paths = []
        for line in out.splitlines():
            paths.extend(line.split("\t")[1:])
        return paths

    def _both_edit_remote(self, repo):
        """Local and upstream both change remote/link.dart; leave the tree on local."""
        repo.commit_on_branch("local", {"remote/link.dart": "local version\n"}, "local remote")
        repo.commit_on_branch("upstream", {"remote/link.dart": "upstream version\n"}, "upstream remote")
        repo.git("checkout", "-q", "local")

    def test_upstream_advances_merges_cleanly(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"local.txt": "local\n"}, "local work")
        repo.commit_on_branch("upstream", {"app.txt": "upstream\n"}, "upstream work")
        repo.git("checkout", "-q", "local")

        result = self._run(repo, "--upstream", "upstream", "--protected", "remote/**")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("merged:", result.stdout)
        self.assertIn("changed no protected path", result.stdout)
        self.assertEqual(repo.read("app.txt"), "upstream\n")
        self.assertEqual(repo.read("local.txt"), "local\n")
        self.assertNotEqual(repo.rev(), repo.rev("upstream"))

    def test_local_advances_with_upstream_behind_is_up_to_date(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"local.txt": "local\n"}, "local work")
        result = self._run(repo, "--upstream", "main", "--protected", "remote/**")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("up to date", result.stdout)
        self.assertEqual(repo.read("local.txt"), "local\n")

    def test_fast_forward_input_still_makes_a_real_merge_commit(self):
        repo = base_repo(self._tmp.name)
        base = repo.rev()
        # Local has no commit of its own: a plain git merge here would fast-forward.
        repo.git("branch", "-f", "local", "main")
        repo.commit_on_branch("upstream", {"app.txt": "upstream\n"}, "upstream work")
        repo.git("checkout", "-q", "local")

        result = self._run(repo, "--upstream", "upstream", "--protected", "remote/**")

        self.assertEqual(result.returncode, 0, result.stderr)
        parents = repo.git("rev-list", "--parents", "-n", "1", "HEAD").stdout.split()
        self.assertEqual(len(parents), 3, "a fast-forward would have exactly one parent")
        self.assertIn(base, parents[1:], "the merge keeps local as a parent")
        self.assertNotEqual(repo.rev(), base, "local moved forward")

    def test_both_edit_a_protected_path_keeps_local_and_exits_three(self):
        repo = base_repo(self._tmp.name)
        self._both_edit_remote(repo)

        result = self._run(repo, "--upstream", "upstream", "--protected", "remote/**", "--json")

        self.assertEqual(result.returncode, 3, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "clean")
        # The driver kept our side, silently; the tool must still report the loss.
        self.assertEqual(repo.read("remote/link.dart"), "local version\n")
        reported = [c["path"] for c in payload["protected_changes"]]
        self.assertEqual(reported, self._human_diff(repo, "main", "upstream", "remote/**"))
        self.assertEqual(reported, ["remote/link.dart"])

    def test_protected_list_matches_a_person_read_diff_across_paths(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"app.txt": "local\n"}, "local app")
        repo.commit_on_branch(
            "upstream",
            {"remote/link.dart": "upstream remote\n", "remote/new.dart": "added\n"},
            "upstream touches two protected paths",
        )
        repo.git("checkout", "-q", "local")

        result = self._run(repo, "--upstream", "upstream", "--protected", "remote/**", "--json")

        self.assertEqual(result.returncode, 3, result.stderr)
        reported = sorted(c["path"] for c in json.loads(result.stdout)["protected_changes"])
        self.assertEqual(reported, sorted(self._human_diff(repo, "main", "upstream", "remote/**")))
        self.assertEqual(reported, ["remote/link.dart", "remote/new.dart"])

    def test_conflict_exits_one_and_restores_the_tree(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"app.txt": "local\n"}, "local app")
        repo.commit_on_branch("upstream", {"app.txt": "upstream\n"}, "upstream app")
        repo.git("checkout", "-q", "local")
        head_before = repo.rev()

        result = self._run(repo, "--upstream", "upstream", "--protected", "remote/**")

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("conflict", result.stdout)
        self.assertIn("app.txt", result.stdout)
        self.assertEqual(repo.rev(), head_before)
        self.assertFalse((repo.path / ".git" / "MERGE_HEAD").exists())

    def test_protected_file_read_from_a_file(self):
        repo = base_repo(self._tmp.name)
        self._both_edit_remote(repo)
        specs = pathlib.Path(self._tmp.name) / "protected.txt"
        specs.write_text("# protected\nremote/**\n", encoding="utf-8")

        result = self._run(repo, "--upstream", "upstream", "--protected-file", str(specs))

        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(repo.read("remote/link.dart"), "local version\n")

    def test_rename_on_a_protected_path_matches_a_person_read_diff(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"app.txt": "local\n"}, "local app")
        repo.git("checkout", "-q", "upstream")
        repo.git("mv", "remote/link.dart", "remote/renamed.dart")
        repo.commit("upstream renames a protected path")
        repo.git("checkout", "-q", "local")

        result = self._run(repo, "--upstream", "upstream", "--protected", "remote/**", "--json")

        self.assertEqual(result.returncode, 3, result.stderr)
        reported = sorted(c["path"] for c in json.loads(result.stdout)["protected_changes"])
        self.assertEqual(reported, ["remote/link.dart", "remote/renamed.dart"])
        self.assertEqual(reported, sorted(self._human_diff(repo, "main", "upstream", "remote/**")))

    def test_usage_error_is_four_not_a_conflict(self):
        result = run_tool()  # --upstream is required
        self.assertEqual(result.returncode, 4)
        self.assertIn("sync_upstream:", result.stderr)

    def test_dirty_work_tree_is_refused(self):
        repo = base_repo(self._tmp.name)
        repo.commit_on_branch("local", {"app.txt": "local\n"}, "local app")
        repo.commit_on_branch("upstream", {"app.txt": "upstream\n"}, "upstream app")
        repo.git("checkout", "-q", "local")
        repo.write("app.txt", "uncommitted\n")
        head_before = repo.rev()

        result = self._run(repo, "--upstream", "upstream", "--protected", "remote/**")

        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn("uncommitted", result.stderr)
        self.assertEqual(repo.rev(), head_before)
        self.assertEqual(repo.read("app.txt"), "uncommitted\n")


if __name__ == "__main__":
    unittest.main()
