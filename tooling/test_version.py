"""Tests for tooling/version.py and the manifest behind it.

    python3 -m unittest discover -s tooling -p 'test_*.py'

The point of the manifest is that one file owns each version, so most of these
tests are about the ways that could stop being true: a workflow spelling the
number out again, a composite action that grew a default of its own, a key that
nothing reads.
"""

import json
import pathlib
import re
import shlex
import subprocess
import unittest

# The CI runner that discovers these tests installs only Pillow and numpy, so the
# structural tests over workflows need PyYAML to be present and say so plainly when
# it is not, rather than failing the whole module on import.
try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - depends on the runner image
    yaml = None

import version


requires_yaml = unittest.skipUnless(
    yaml is not None,
    "PyYAML is required: three of these tests read the workflows, and a skip here",
)


def require_yaml() -> None:
    """Fail rather than skip: a green run that checked nothing is worse than a red one."""
    if yaml is None:
        raise AssertionError("PyYAML is not installed; the workflow checks cannot run")

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
ACTIONS = ROOT / ".github" / "actions"


class ManifestTest(unittest.TestCase):
    def test_every_exported_name_resolves(self):
        for path in version.ENV_NAMES:
            with self.subTest(path=path):
                self.assertRegex(version.value(path), r"\S")

    def test_the_ndk_version_comes_from_its_own_pin(self):
        source = json.loads(
            (ROOT / "runtime" / "tawcroot" / "source.json").read_text(encoding="utf-8")
        )
        self.assertEqual(version.value("ndk.version"), source["ndkVersion"])

    def test_every_exported_name_is_asked_for_somewhere(self):
        # An export nothing requests is dead weight the next reader has to read; the
        # manifest is only worth its keys if a caller actually reaches for them.
        requested: set[str] = set()
        asked_paths: list[str] = []
        sources = list(WORKFLOWS.glob("*.y*ml")) + list((ROOT / "tooling").glob("*.sh"))
        for source in sources:
            for line in source.read_text(encoding="utf-8").splitlines():
                if "version.py" not in line:
                    continue
                asked_paths.append(line)
                # Every identifier on a version.py command line names a value it serves.
                requested.update(
                    name for name in re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", line)
                    if name != "GITHUB_OUTPUT"
                )
        # A path asked for by value (the workstation toolchain script) counts too.
        for name in version.ENV_NAMES.values():
            with self.subTest(name=name):
                self.assertIn(name, requested, f"nothing asks version.py for {name}")
        # Whoever asks by path must name a path that exists; the workflows ask by
        # exported name instead, which the loop above already covers.
        for line in asked_paths:
            for path in re.findall(r"version\.py\"?\s+value\s+([\w.]+)", line):
                with self.subTest(path=path):
                    version.value(path)

    def test_outputs_are_github_output_lines(self):
        lines = version.outputs(["FLUTTER_VERSION", "NODE_VERSION"])
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertRegex(line, r"^[A-Z_]+=\S+$")

    def test_an_unknown_name_is_an_error_not_an_empty_value(self):
        with self.assertRaises(KeyError):
            version.outputs(["NOT_A_VERSION"])


class DriftTest(unittest.TestCase):
    def test_the_repository_is_clean(self):
        self.assertEqual(version.check(), [])

    def test_a_workflow_that_spells_a_version_out_fails_the_check(self):
        # The guard has to be able to fail, or it proves nothing.
        offending = WORKFLOWS / "zz-drift-probe.yml"
        offending.write_text("jobs:\n  probe:\n    steps:\n", encoding="utf-8")
        try:
            version.check()
            flutter = version.value("flutter.version")
            offending.write_text(
                f"env:\n  FLUTTER_VERSION: {flutter}\n", encoding="utf-8"
            )
            problems = version.check()
            self.assertTrue(
                any("zz-drift-probe.yml" in problem for problem in problems),
                problems,
            )
        finally:
            offending.unlink()

    def test_check_passes_on_a_comment(self):
        # A comment naming a version is documentation, not a second source.
        offending = WORKFLOWS / "zz-comment-probe.yml"
        offending.write_text(
            f"# built with {version.value('flutter.version')}\n", encoding="utf-8"
        )
        try:
            self.assertEqual(version.check(), [])
        finally:
            offending.unlink()


class CompositeTest(unittest.TestCase):
    @requires_yaml
    def test_actions_keep_no_version_defaults(self):
        # A composite that defaults a version is a second source for it: the caller
        # would silently build with something the manifest never named. Read the parsed
        # inputs, not the file text: a comment naming a version is documentation.
        require_yaml()
        literals = {version.value(path) for path in version.ENV_NAMES}
        for action in sorted(ACTIONS.glob("*/action.yml")):
            document = yaml.safe_load(action.read_text(encoding="utf-8"))
            for name, spec in ((document or {}).get("inputs") or {}).items():
                default = (spec or {}).get("default")
                if not isinstance(default, str):
                    continue
                for literal in literals:
                    self.assertNotIn(
                        literal,
                        default,
                        f"{action.relative_to(ROOT)} defaults input {name} to {literal}",
                    )

    def test_actions_take_the_versions_they_need_as_inputs(self):
        for action, expected in {
            "flutter-toolchain": ["version", "archive-sha256"],
            "golden-fonts": ["cjk-version", "emoji-version", "emoji-sha256"],
            "ndk": ["version"],
        }.items():
            text = (ACTIONS / action / "action.yml").read_text(encoding="utf-8")
            for name in expected:
                # An input is two spaces deep under the top-level inputs: key.
                self.assertRegex(
                    text,
                    rf"(?m)^\s{{2}}{re.escape(name)}:$",
                    f"{action} input {name}",
                )


class WorkflowTest(unittest.TestCase):
    def test_no_workflow_uses_a_version_from_the_env_context(self):
        # The versions arrive as step outputs. An env reference would mean a second
        # declaration somewhere, which is what the manifest replaced.
        for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
            text = workflow.read_text(encoding="utf-8")
            for name in ("FLUTTER_VERSION", "NODE_VERSION", "NOTO_CJK_VERSION", "NOTO_EMOJI_VERSION"):
                self.assertNotIn(
                    "env." + name, text, f"{workflow.name} reads env.{name}"
                )

    @requires_yaml
    def test_every_step_output_reference_has_its_step(self):
        # steps.<id>.outputs.<x> with no <id> step fails at run time, on a runner.
        for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
            text = workflow.read_text(encoding="utf-8")
            referenced = set(re.findall(r"steps\.([a-z0-9-]+)\.outputs", text))
            # YAML anchors redefine a step and a step may start with the list dash,
            # so the id can sit at any depth and either side of the dash.
            declared = set(re.findall(r"(?m)^\s*(?:-\s+)?id: ([a-z0-9-]+)$", text))
            self.assertEqual(referenced - declared, set(), workflow.name)

    @requires_yaml
    def test_a_job_that_reads_a_version_reads_the_manifest_itself(self):
        # A job that references steps.versions.outputs needs that step in its own
        # steps. Read the parsed document: a job reaches the step through an anchor
        # (*versions), so the literal text says nothing either way.
        for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
            document = yaml.safe_load(workflow.read_text(encoding="utf-8"))
            for name, job in (document.get("jobs") or {}).items():
                steps = job.get("steps") or []
                if not any("steps.versions.outputs" in json.dumps(step) for step in steps):
                    continue
                ids = {step.get("id") for step in steps if isinstance(step, dict)}
                self.assertIn("versions", ids, f"{workflow.name}:{name}")

    @requires_yaml
    def test_every_workflow_command_runs(self):
        # The workflows call the CLI too, and a YAML line folding turned a backslash
        # continuation into an argument once: this runs each command as the runner
        # would, so the same mistake cannot reach a pull request again.
        for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
            document = yaml.safe_load(workflow.read_text(encoding="utf-8"))
            for name, job in (document.get("jobs") or {}).items():
                for step in job.get("steps") or []:
                    if not isinstance(step, dict):
                        continue
                    run = step.get("run") or ""
                    commands = [
                        line.split(">>")[0].strip()
                        for line in run.splitlines()
                        if "version.py outputs" in line
                    ]
                    for command in commands:
                        result = subprocess.run(
                            shlex.split(command),
                            cwd=ROOT,
                            capture_output=True,
                            text=True,
                            check=False,
                        )
                        self.assertEqual(
                            result.returncode,
                            0,
                            f"{workflow.name}:{name}: {command}\n{result.stderr}",
                        )

    def test_the_cli_runs(self):
        result = subprocess.run(
            ["python3", str(ROOT / "tooling" / "version.py"), "value", "flutter.version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), version.value("flutter.version"))


if __name__ == "__main__":
    unittest.main()
