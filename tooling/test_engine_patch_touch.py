"""Tests for tooling/engine_patch_touch.py and its wiring in sync-upstream.yml.

    python3 -m unittest test_engine_patch_touch -v

Two kinds of test. The behaviour tests exercise the pure decide() function on
hit/miss inputs, then build throwaway git repositories and run the real CLI to
assert the exit code and JSON for three upstream scenarios: the official tree
bumps DSH_VERSION, the official tree edits one pinned patch file, or the
official tree changes nothing in the engine layer. Every end-to-end run also
asserts the CLI never rewrites pins.json (byte-for-byte hash before/after). The
structural test reads .github/workflows/sync-upstream.yml with PyYAML and
asserts only what a maintainer sees: a step runs engine_patch_touch against
upstream/main and a non-zero result turns the job red.
"""

import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "sync-upstream.yml"
TOOL = ROOT / "tooling" / "engine_patch_touch.py"

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - depends on the runner image
    yaml = None

import engine_patch_touch


def require_yaml() -> None:
    if yaml is None:
        raise AssertionError("PyYAML is not installed; the workflow checks cannot run")


PINS = {
    "patches": {
        "a.diff": {"0.2.2-rc.1": {"node_modules/x/lib/index.js": {"before": "a" * 64, "after": "b" * 64}}},
        "b.diff": {"0.2.2-rc.1": {"node_modules/y/lib/index.js": {"before": "c" * 64, "after": "d" * 64}}},
    },
    "schema": 2,
    "targetSets": {"android": ["a.diff", "b.diff"], "ohos": ["a.diff"]},
}

BASE_BUILD = '#!/bin/sh\n# pinned engine version\nDSH_VERSION="${DSH_VERSION:-0.2.2-rc.1}"\n'


class DecideTest(unittest.TestCase):
    """The pure decision function, no git or filesystem involved."""

    def test_version_pin_change_is_a_critical_hit_over_all_patches(self):
        decision = engine_patch_touch.decide("0.2.2-rc.1", PINS, "0.2.2-rc.2", [])
        self.assertTrue(decision["hit"])
        self.assertEqual(decision["kind"], "version-change")
        self.assertEqual(decision["severity"], "critical")
        self.assertEqual(decision["affected"], ["a.diff", "b.diff"])
        self.assertTrue(decision["reason"])

    def test_changed_pinned_patch_file_is_a_high_hit(self):
        decision = engine_patch_touch.decide(
            "0.2.2-rc.1", PINS, "0.2.2-rc.1", ["runtime/patches/b.diff"]
        )
        self.assertTrue(decision["hit"])
        self.assertEqual(decision["kind"], "patch-touched")
        self.assertEqual(decision["severity"], "high")
        self.assertEqual(decision["affected"], ["b.diff"])
        self.assertTrue(decision["reason"])

    def test_no_engine_change_is_a_silent_miss(self):
        decision = engine_patch_touch.decide("0.2.2-rc.1", PINS, "0.2.2-rc.1", [])
        self.assertFalse(decision["hit"])
        self.assertEqual(decision["severity"], "none")
        self.assertEqual(decision["affected"], [])
        self.assertTrue(decision["reason"])

    def test_unrelated_patch_file_does_not_trigger_noise(self):
        # The official tree may add or edit its own patches; only names our
        # targetSets declare are covered by our pin chain.
        decision = engine_patch_touch.decide(
            "0.2.2-rc.1", PINS, "0.2.2-rc.1",
            ["runtime/patches/zzz-official-only.diff", "runtime/patches/pins.json"],
        )
        self.assertFalse(decision["hit"])
        self.assertEqual(decision["affected"], [])

    def test_pinned_versions_of_collects_every_version_key(self):
        # Real pins.json keeps historical version keys next to the active one;
        # this must not be mistaken for a single-version invariant.
        multi = {
            "patches": {
                "a.diff": {"0.2.1-rc.2": {}, "0.2.2-rc.1": {}},
                "b.diff": {"0.2.2-rc.1": {}},
            },
            "targetSets": {"android": ["a.diff", "b.diff"], "ohos": ["a.diff"]},
        }
        self.assertEqual(engine_patch_touch.pinned_versions_of(multi), {"0.2.1-rc.2", "0.2.2-rc.1"})

    def test_reads_dsh_version_from_the_pinned_assignment(self):
        self.assertEqual(engine_patch_touch.read_dsh_version(BASE_BUILD), "0.2.2-rc.1")


class Repo:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "engine-touch-test@example.com")
        self.git("config", "user.name", "engine touch test")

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


def make_repo(path):
    repo = Repo(path)
    repo.write("runtime/build-runtime.sh", BASE_BUILD)
    repo.write("runtime/patches/pins.json", json.dumps(PINS, indent=2) + "\n")
    repo.write("runtime/patches/series", "a.diff\nb.diff\n")
    repo.write("runtime/patches/a.diff", "--- a\n+++ b\n")
    repo.write("runtime/patches/b.diff", "--- a\n+++ b\n")
    repo.write("app.txt", "base\n")
    repo.commit("base")
    repo.git("branch", "upstream")
    repo.git("checkout", "-q", "main")
    return repo


def run_cli(repo, *extra):
    return subprocess.run(
        [sys.executable, str(TOOL), "--repo-root", str(repo.path),
         "--base-ref", "main", "--upstream-ref", "upstream", "--json", *extra],
        capture_output=True, text=True, encoding="utf-8",
    )


class EndToEndTest(unittest.TestCase):
    """The real CLI against throwaway repos; asserts codes and pins integrity."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _scenario(self, build_upstream):
        repo = make_repo(self._tmp.name)
        before = (repo.path / "runtime/patches/pins.json").read_bytes()
        before_hash = hashlib.sha256(before).hexdigest()
        repo.git("checkout", "-q", "upstream")
        build_upstream(repo)
        repo.git("checkout", "-q", "main")
        return repo, before_hash

    def _assert_pins_untouched(self, repo, before_hash):
        after = (repo.path / "runtime/patches/pins.json").read_bytes()
        self.assertEqual(hashlib.sha256(after).hexdigest(), before_hash,
                         "the detection step must never rewrite pins.json")
        self.assertEqual(json.loads(after), PINS)

    def test_local_pin_with_historical_version_keys_still_runs(self):
        # A pins.json carrying an older version key (as the real one does) must
        # not break the run: the active pin comes from build-runtime.sh.
        def unrelated(repo):
            repo.write("runtime/patches/pins.json", json.dumps({
                "patches": {
                    "a.diff": {"0.2.1-rc.2": {}, "0.2.2-rc.1": {}},
                    "b.diff": {"0.2.2-rc.1": {}},
                },
                "schema": 2,
                "targetSets": {"android": ["a.diff", "b.diff"], "ohos": ["a.diff"]},
            }, indent=2) + "\n")
            repo.write("app.txt", "upstream app change\n")
            repo.commit("upstream changes app, pins has history")

        repo, before_hash = self._scenario(unrelated)
        proc = run_cli(repo)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(json.loads(proc.stdout)["hit"])
        self._assert_pins_untouched(repo, before_hash)

    def test_official_dsh_version_bump_turns_red(self):
        def bump(repo):
            repo.write("runtime/build-runtime.sh", BASE_BUILD.replace("0.2.2-rc.1", "0.2.2-rc.2"))
            repo.commit("upstream bumps DSH_VERSION")

        repo, before_hash = self._scenario(bump)
        proc = run_cli(repo)
        self.assertEqual(proc.returncode, 3, proc.stderr)
        decision = json.loads(proc.stdout)
        self.assertTrue(decision["hit"])
        self.assertEqual(decision["kind"], "version-change")
        self.assertEqual(sorted(decision["affected"]), ["a.diff", "b.diff"])
        self._assert_pins_untouched(repo, before_hash)

    def test_official_edits_a_pinned_patch_file_turns_red(self):
        def edit(repo):
            repo.write("runtime/patches/b.diff", "--- a\n+++ b\n+// official edit\n")
            repo.commit("upstream edits a pinned patch")

        repo, before_hash = self._scenario(edit)
        proc = run_cli(repo)
        self.assertEqual(proc.returncode, 3, proc.stderr)
        decision = json.loads(proc.stdout)
        self.assertTrue(decision["hit"])
        self.assertEqual(decision["kind"], "patch-touched")
        self.assertEqual(decision["affected"], ["b.diff"])
        self._assert_pins_untouched(repo, before_hash)

    def test_official_without_engine_change_is_silent(self):
        def unrelated(repo):
            repo.write("app.txt", "upstream app change\n")
            repo.commit("upstream changes app only")

        repo, before_hash = self._scenario(unrelated)
        proc = run_cli(repo)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        decision = json.loads(proc.stdout)
        self.assertFalse(decision["hit"])
        self.assertEqual(decision["affected"], [])
        self._assert_pins_untouched(repo, before_hash)

    def test_github_output_reports_the_hit(self):
        def edit(repo):
            repo.write("runtime/patches/a.diff", "--- a\n+++ b\n+// official edit\n")
            repo.commit("upstream edits a pinned patch")

        repo, _ = self._scenario(edit)
        out = pathlib.Path(self._tmp.name) / "gh_output"
        proc = run_cli(repo, "--github-output", str(out))
        self.assertEqual(proc.returncode, 3, proc.stderr)
        text = out.read_text(encoding="utf-8")
        self.assertIn("hit=true", text)
        self.assertIn("a.diff", text)


class WorkflowStructureTest(unittest.TestCase):
    def setUp(self):
        require_yaml()
        self.document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        self.steps = [
            step
            for job in (self.document.get("jobs") or {}).values()
            for step in (job.get("steps") or [])
            if isinstance(step, dict)
        ]

    def test_a_step_runs_engine_patch_touch_against_upstream_main(self):
        self.assertTrue(
            any("engine_patch_touch" in str(step.get("run", "")) and "upstream/main" in str(step.get("run", ""))
                for step in self.steps),
            "no step runs engine_patch_touch against upstream/main",
        )

    def test_a_hit_turns_the_job_red_with_an_error_annotation(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("::error::", text)
        self.assertTrue(
            any("engine_touch.outputs.hit" in str(step.get("if", "")) for step in self.steps),
            "no step gates on the engine-touch hit output",
        )


if __name__ == "__main__":
    unittest.main()
