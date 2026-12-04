"""Integration tests for the protected-path merge driver (spec #45 / ticket #47).

    cd tooling && python3 -m unittest test_protected_paths -v

Only external behaviour is asserted: which tracked files carry a merge driver,
what a real three-way merge leaves in the tree, and whether --no-ff stops a
fast-forward from bypassing the merge. No internal structure is inspected, and
every scenario runs in a throwaway git repo with the standard library plus git.
"""

import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROTECTED_FILE = ROOT / "tooling" / "protected-paths.txt"
SETUP_SCRIPT = ROOT / "tooling" / "setup-merge-drivers.sh"


def _run(cmd, **kwargs):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", **kwargs)


def _posix(path):
    """A git-bash friendly path: a driver command runs under sh, which eats backslashes."""
    return str(path).replace("\\", "/")


def read_specs():
    """The protected pathspecs from the single source, comments and blanks dropped."""
    lines = PROTECTED_FILE.read_text(encoding="utf-8").splitlines()
    return [s.strip() for s in lines if s.strip() and not s.strip().startswith("#")]


class Repo:
    """A throwaway git repository for a real merge scenario."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "pp@example.com")
        self.git("config", "user.name", "protected paths test")

    def git(self, *args, check=True):
        return _run(["git", "-C", str(self.path), *args], check=check)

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

    def parents(self):
        return self.git("rev-list", "--parents", "-n", "1", "HEAD").stdout.split()


def git_ls(*pathspecs):
    args = ["git", "-C", str(ROOT), "ls-files", "-z"]
    if pathspecs:
        args += ["--", *pathspecs]
    return [p for p in _run(args).stdout.split("\0") if p]


def merge_attrs(files):
    """The merge attribute value git reports for each tracked path, in one call."""
    proc = _run(
        ["git", "-C", str(ROOT), "check-attr", "-z", "--stdin", "merge"],
        input="\0".join(files) + "\0",
    )
    tokens = proc.stdout.split("\0")
    result = {}
    for i in range(0, len(tokens) - 2, 3):
        path, _attr, value = tokens[i], tokens[i + 1], tokens[i + 2]
        if path:
            result[path] = value
    return result


class ProtectedListDrivesEveryPath(unittest.TestCase):
    """The list is the single source; .gitattributes must protect exactly it."""

    def test_protected_list_is_one_source_and_every_file_carries_the_driver(self):
        specs = read_specs()
        self.assertTrue(specs, "protected-paths.txt must name at least one path")

        protected = set()
        for spec in specs:
            files = set(git_ls(spec))
            self.assertTrue(files, "protected spec matched no tracked file: " + spec)
            protected |= files

        every = git_ls()
        attrs = merge_attrs(every)
        driven = {p for p, value in attrs.items() if value not in ("unspecified", "unset")}

        # Forward: every listed path is protected. Reverse: nothing else is.
        self.assertEqual(
            protected, driven,
            "protected-paths.txt and the .gitattributes merge rules must name the same set",
        )

        names = {attrs[p] for p in protected}
        self.assertEqual(len(names), 1, "expected one merge driver, got " + str(sorted(names)))
        driver = names.pop()

        self.assert_setup_script_configures(driver)

    def assert_setup_script_configures(self, driver):
        """The shipped setup script defines the very driver .gitattributes names."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            repo.write("README", "x\n")
            repo.commit("init")
            result = _run(["bash", str(SETUP_SCRIPT)], cwd=str(repo.path))
            self.assertEqual(result.returncode, 0, result.stderr)
            quoted = _run(["git", "-C", str(repo.path), "config", "--get", "merge." + driver + ".driver"])
            self.assertEqual(quoted.stdout.strip(), "true")
            named = _run(["git", "-C", str(repo.path), "config", "--get", "merge." + driver + ".name"])
            self.assertTrue(named.stdout.strip())


class MergeDriverKeepsLocal(unittest.TestCase):
    """A real three-way merge on a protected path keeps our version and calls the driver."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def repo_with_protected_path(self, driver):
        repo = Repo(self._tmp.name)
        repo.git("config", "merge.ours.name", "keep our side")
        repo.git("config", "merge.ours.driver", driver)
        repo.write(".gitattributes", "app/lib/remote/** merge=ours\n")
        repo.write("app/lib/remote/link.dart", "base\n")
        repo.write("app.txt", "base\n")
        repo.commit("base")
        repo.git("branch", "local")
        repo.git("branch", "upstream")
        return repo

    def test_both_sides_edit_the_protected_file_keeps_local_and_calls_the_driver(self):
        log = pathlib.Path(self._tmp.name) / "driver.log"
        script = pathlib.Path(self._tmp.name) / "keep-ours.sh"
        # Behaves as true (exit 0, %A untouched -> our version stays) but records the
        # path it was invoked for, so "the driver ran" is observable from outside.
        script.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$1\" >> '" + _posix(log) + "'\nexit 0\n",
            encoding="utf-8",
        )
        repo = self.repo_with_protected_path("sh '" + _posix(script) + "' %P")

        repo.git("checkout", "-q", "local")
        repo.write("app/lib/remote/link.dart", "local version\n")
        repo.commit("local edit")
        repo.git("checkout", "-q", "upstream")
        repo.write("app/lib/remote/link.dart", "upstream version\n")
        repo.commit("upstream edit")
        repo.git("checkout", "-q", "local")

        result = repo.git("merge", "--no-ff", "--no-edit", "upstream", check=False)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(repo.read("app/lib/remote/link.dart"), "local version\n")
        self.assertEqual(len(repo.parents()), 3, "the merge must be a real two-parent commit")
        self.assertTrue(log.exists(), "the merge driver was never called")
        self.assertIn("app/lib/remote/link.dart", log.read_text(encoding="utf-8"))


class NoFastForwardBypass(unittest.TestCase):
    """--no-ff turns a would-be fast-forward into a real merge that keeps local."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_fast_forwardable_input_still_makes_a_two_parent_merge(self):
        repo = Repo(self._tmp.name)
        repo.git("config", "merge.ours.name", "keep our side")
        repo.git("config", "merge.ours.driver", "true")
        repo.write(".gitattributes", "app/lib/remote/** merge=ours\n")
        repo.write("app/lib/remote/link.dart", "local\n")
        repo.write("app.txt", "base\n")
        repo.commit("base")
        # local has no commits of its own: a plain git merge upstream would fast-forward.
        repo.git("branch", "local")
        repo.git("branch", "upstream")
        repo.git("checkout", "-q", "upstream")
        repo.write("app.txt", "upstream\n")
        repo.commit("upstream work")
        repo.git("checkout", "-q", "local")
        local = repo.rev()

        # Precondition: local is an ancestor of upstream, so this input is fast-forwardable.
        self.assertEqual(
            repo.git("merge-base", "--is-ancestor", local, "upstream", check=False).returncode, 0,
            "the scenario must be one a plain merge would fast-forward",
        )

        result = repo.git("merge", "--no-ff", "--no-edit", "upstream", check=False)

        self.assertEqual(result.returncode, 0, result.stderr)
        parents = repo.parents()
        self.assertEqual(len(parents), 3, "a fast-forward would have exactly one parent")
        self.assertIn(local, parents[1:], "the merge keeps local as a parent")
        self.assertEqual(repo.read("app/lib/remote/link.dart"), "local\n", "protected path keeps the local version")
        self.assertEqual(repo.read("app.txt"), "upstream\n", "the non-protected change still arrives")


if __name__ == "__main__":
    unittest.main()
