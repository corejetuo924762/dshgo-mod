import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_temp_artifacts as check

# Ignores every rule's sample path, so a case that is about one rule can vary it
# without the other rules turning into problems of their own.
BASELINE = """app/build/\napp/android/build/\nsite/build/\nruntime/ohos/process/build/\ndist/\nruntime/out*/\ntooling/shots/\napp/test/promo_capture/\n**/.dart_tool/\n**/__pycache__/\n**/test/**/failures/\n*.apk\n*.aab\n"""


class Repo:
    """A throwaway git checkout with the paths a case needs."""

    def __init__(self, root: Path):
        self.root = root

    def write(self, path: str, text: str = "") -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
            check=True,
            capture_output=True,
            text=True,
        )

    def add_all(self) -> None:
        self.git("add", "-A")


class ScanTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = Repo(self.root)
        self.repo.git("init", "-q")
        self.repo.write(".gitignore", BASELINE)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def findings(self) -> dict[str, check.Finding]:
        return {finding.path: finding for finding in check.scan(self.root)}

    def verdict(self, path: str, category: str = "temporary") -> str:
        findings = self.findings()
        self.assertIn(path, findings, sorted(findings))
        self.assertEqual(findings[path].category, category)
        return findings[path].verdict

    def test_a_tracked_build_directory_is_a_problem(self):
        self.repo.write("app/build/app/outputs/app.apk")
        self.repo.git("add", "-f", "app/build/app/outputs/app.apk")
        self.assertEqual(self.verdict("app/build"), "tracked")
        self.assertEqual([finding.path for finding in check.problems(self.root)], ["app/build"])

    def test_an_unignored_temporary_directory_is_a_problem(self):
        self.repo.write(".gitignore", "*.pyc\n")
        self.repo.write("runtime/out-arm64/vm.bin")
        self.assertEqual(self.verdict("runtime/out-arm64"), "uncovered")

    def test_an_ignored_untracked_temporary_directory_is_clean(self):
        self.repo.write("app/build/app/outputs/app.apk")
        self.assertEqual(self.verdict("app/build"), "ignored")
        self.assertEqual(check.problems(self.root), [])

    def test_pycache_is_temporary_wherever_it_sits(self):
        self.repo.write("tooling/__pycache__/check_temp_artifacts.cpython-314.pyc")
        self.assertEqual(self.verdict("tooling/__pycache__"), "ignored")

    def test_goldens_and_fixtures_are_kept_not_temporary(self):
        self.repo.write("app/test/access/goldens/access_pick_dark.png")
        self.repo.write("app/test/chat/fixtures/follow_artifacts.jsonl")
        self.repo.add_all()
        self.assertEqual(self.verdict("app/test/access/goldens", "golden"), "kept")
        self.assertEqual(self.verdict("app/test/chat/fixtures", "fixture"), "kept")
        self.assertEqual(check.problems(self.root), [])

    def test_a_baseline_gitignore_swallows_is_a_problem(self):
        self.repo.write(".gitignore", BASELINE + "app/test/\n")
        self.repo.write("app/test/access/goldens/access_pick_dark.png")
        self.assertEqual(self.verdict("app/test/access/goldens", "golden"), "hidden")
        self.assertEqual(len(check.problems(self.root)), 1)

    def test_golden_failures_are_temporary(self):
        self.repo.write("app/test/access/failures/access_pick_dark_masterImage.png")
        self.assertEqual(self.verdict("app/test/access/failures"), "ignored")

    def test_a_tracked_apk_is_a_problem(self):
        # Outside a temporary directory, so the file itself is the row.
        self.repo.write("releases/app-arm64-release.apk")
        self.repo.git("add", "-f", "releases/app-arm64-release.apk")
        self.assertEqual(self.verdict("releases/app-arm64-release.apk"), "tracked")

    def test_each_rule_is_checked_before_its_directory_exists(self):
        # Nothing has been built in this checkout, and app/build/'s line is gone:
        # only the rule check can see the missing line.
        self.repo.write(".gitignore", BASELINE.replace("app/build/\n", ""))
        self.assertEqual(self.verdict("app/build/", "rule"), "uncovered-rule")
        self.assertEqual(self.verdict("releases/app-release.apk", "rule"), "ignored")

    def test_every_rule_has_its_ignore_line(self):
        self.assertEqual(check.problems(self.root), [])


class ExitStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = Repo(self.root)
        self.repo.git("init", "-q")
        self.repo.write(".gitignore", BASELINE)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_main(self) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return check.main(["--root", str(self.root)])

    def test_a_clean_tree_exits_zero(self):
        self.repo.write("app/build/x.txt")
        self.assertEqual(self.run_main(), 0)

    def test_a_missing_ignore_line_exits_non_zero(self):
        self.repo.write(".gitignore", "")
        self.assertEqual(self.run_main(), 1)


if __name__ == "__main__":
    unittest.main()
