#!/usr/bin/env python3
"""Re-check the four #17 criteria that spec #37 carries, statically.

#17 was closed; spec #37 claims its four criteria stay true and asks that they
still hold when the spec closes. This script turns that claim into a command:
it reads the repository's workflows and docs and prints one verdict per
criterion, so the ledger points at output instead of a memory.

    python3 tooling/check_release_contract.py
    python3 tooling/check_release_contract.py --root some/checkout

It is deliberately outside CI OK: it reports on the release chain's contract,
and a report that blocks every pull request would be a new gate nobody asked
for. Exit status is 0 only when all four hold.
"""

import argparse
import pathlib
import sys

try:
    import yaml
except ModuleNotFoundError:  # a bare checkout: the verdicts below say so
    yaml = None

ROOT = pathlib.Path(__file__).resolve().parent.parent

# #17 criterion 1 names thirteen paired/SSH test files: three in the Dart
# client, ten in the app. They have to run in the PR bundles, so a moved or
# solo-listed file is a silent hole in the coverage the criterion claims.
PAIRED_TESTS = (
    "packages/dsh_client/test/pairing_session_test.dart",
    "packages/dsh_client/test/remote_session_test.dart",
    "packages/dsh_client/test/carrier_test.dart",
    "app/test/remote/paired_link_test.dart",
    "app/test/remote/paired_pairing_test.dart",
    "app/test/remote/paired_host_store_test.dart",
    "app/test/remote/paired_hosts_ui_test.dart",
    "app/test/remote/hosts_state_test.dart",
    "app/test/remote/paired_e2e_test.dart",
    "app/test/remote/ssh_link_test.dart",
    "app/test/remote/ssh_attach_form_test.dart",
    "app/test/remote/ssh_auth_abort_test.dart",
    "app/test/remote/ssh_key_decode_test.dart",
)

# The jobs CI OK aggregates. #37 freezes this set: adding a need would make a
# new job able to block every pull request.
CI_OK_NEEDS = {
    "changes",
    "checks",
    "analyze",
    "flutter",
    "dart",
    "runtime",
    "memory-replay",
    "android",
    "android-build",
    "startup-policy",
}

# The decision CI OK must still make, clause by clause.
CI_OK_CLAUSES = (
    "needs.changes.result != 'success'",
    "contains(needs.*.result, 'failure')",
    "contains(needs.*.result, 'cancelled')",
    "needs.changes.outputs.memory == 'true' && needs.memory-replay.result != 'success'",
)

# Commands that make a workflow a second entrance to the work ci.yml does on a
# pull request: the Flutter and Dart suites, and the analyzers in front of them.
SUITE_COMMANDS = ("flutter test", "dart test", "flutter analyze", "dart analyze")

DOC_COMMANDS = (
    ("Flutter", "flutter pub get && flutter analyze && flutter test"),
    ("Dart", "dart pub get && dart analyze && dart test"),
    ("Plugin SDK", "npm install && npm test"),
)

# The pure-ASCII project-path rule, in each document's own language: the
# Chinese page says 纯 ASCII / 非 ASCII, the English one pure ASCII / non-ASCII.
ASCII_MARKERS = {
    "CONTRIBUTING.md": ("纯 ASCII", "非 ASCII"),
    "CONTRIBUTING.en.md": ("pure ASCII", "non-ASCII"),
}


class Verdict:
    """One criterion's result: a title, a pass/fail and the lines behind it."""

    def __init__(self, key, title):
        self.key = key
        self.title = title
        self.problems = []
        self.notes = []

    def fail(self, message):
        self.problems.append(message)

    def note(self, message):
        self.notes.append(message)

    @property
    def ok(self):
        return not self.problems

    def render(self):
        head = f"[{'PASS' if self.ok else 'FAIL'}] {self.key}. {self.title}"
        lines = [head]
        lines += [f"       - {note}" for note in self.notes]
        lines += [f"       x {problem}" for problem in self.problems]
        return "\n".join(lines)


def load_workflow(root, name):
    if yaml is None:
        raise ValueError("PyYAML is not installed: pip install PyYAML reads the workflows")
    path = root / ".github" / "workflows" / name
    if not path.is_file():
        raise FileNotFoundError(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a workflow mapping")
    return data


def triggers(workflow):
    """The event names a workflow listens to; PyYAML reads a bare on key as True."""
    raw = workflow.get("on")
    if raw is None:
        raw = workflow.get(True)
    if isinstance(raw, str):
        return {raw}
    if isinstance(raw, list):
        return {str(item) for item in raw}
    if isinstance(raw, dict):
        return {str(key) for key in raw}
    return set()


def jobs_of(workflow):
    jobs = workflow.get("jobs")
    return jobs if isinstance(jobs, dict) else {}


def job_named(jobs, name):
    for job in jobs.values():
        if isinstance(job, dict) and job.get("name") == name:
            return job
    return None


def all_runs(job):
    return "\n".join(str(step.get("run") or "") for step in job.get("steps") or [] if isinstance(step, dict))


def step_condition(step):
    return str(step.get("if") or "")


def check_pr_layer(root):
    verdict = Verdict("1", "PR layer: the flutter bundle and Dart packages both run the target tests")
    try:
        workflow = load_workflow(root, "ci.yml")
    except (OSError, ValueError) as error:
        verdict.fail(f"cannot read ci.yml: {error}")
        return verdict
    jobs = jobs_of(workflow)

    flutter = jobs.get("flutter")
    if not isinstance(flutter, dict):
        verdict.fail("ci.yml has no flutter job")
    else:
        matrix = ((flutter.get("strategy") or {}).get("matrix") or {}).get("shard")
        if matrix != [0, 1, 2]:
            verdict.fail(f"flutter shards are {matrix!r}, expected [0, 1, 2]")
        bundle_steps = [
            step
            for step in flutter.get("steps") or []
            if isinstance(step, dict)
            and "pull_request" in step_condition(step)
            and "bundle_tests.py --shard" in str(step.get("run") or "")
            and "flutter test" in str(step.get("run") or "")
        ]
        if not bundle_steps:
            verdict.fail("the flutter job has no pull_request step running bundle_tests.py --shard into flutter test")
        elif "--unregistered" not in str(bundle_steps[0].get("run") or ""):
            verdict.fail("the bundle round lost its --unregistered check, so a pass alone can no longer be rejected")
        else:
            verdict.note("flutter: a pull_request step runs bundle_tests.py --shard, then re-runs failures alone")

    dart = job_named(jobs, "Dart packages")
    if dart is None:
        verdict.fail("no job is named Dart packages")
    elif "dart test" not in all_runs(dart):
        verdict.fail("the Dart packages job never runs dart test")
    else:
        verdict.note("Dart packages: dart analyze and dart test on every matching pull request")

    solo_path = root / "app" / "test" / "bundle_solo.txt"
    solo_text = solo_path.read_text(encoding="utf-8") if solo_path.is_file() else ""
    solo = {line.split("#")[0].strip() for line in solo_text.splitlines()}
    missing = [path for path in PAIRED_TESTS if not (root / path).is_file()]
    if missing:
        verdict.fail("paired/SSH test files are missing: " + ", ".join(missing))
    else:
        verdict.note(f"all {len(PAIRED_TESTS)} paired/SSH test files are in the checkout")
    soloised = [path for path in PAIRED_TESTS if path in solo]
    if soloised:
        verdict.fail("paired/SSH test files moved out of the bundles into bundle_solo.txt: " + ", ".join(soloised))
    return verdict


def check_main_baseline(root):
    verdict = Verdict("2", "main runs the full baseline and CI OK is the required check name")
    try:
        workflow = load_workflow(root, "ci.yml")
    except (OSError, ValueError) as error:
        verdict.fail(f"cannot read ci.yml: {error}")
        return verdict
    jobs = jobs_of(workflow)
    events = workflow.get("on")
    if events is None:
        events = workflow.get(True)
    push = (events or {}).get("push") if isinstance(events, dict) else None
    if "main" not in str(push):
        verdict.fail("ci.yml no longer lists main under a push trigger")
    else:
        verdict.note("ci.yml triggers on a push to main")

    flutter = jobs.get("flutter")
    if not isinstance(flutter, dict):
        verdict.fail("ci.yml has no flutter job")
    else:
        every_third = [
            step
            for step in flutter.get("steps") or []
            if isinstance(step, dict)
            and "!= 'pull_request'" in step_condition(step)
            and "find test -name '*_test.dart'" in str(step.get("run") or "")
            and "NR % 3" in str(step.get("run") or "")
        ]
        if not every_third:
            verdict.fail("the non-PR flutter path no longer runs every file split three ways (find ... | awk 'NR % 3 == ...')")
        else:
            verdict.note("flutter: the non-PR path runs every *_test.dart file, split into three shards")

    ci_ok = job_named(jobs, "CI OK")
    if ci_ok is None:
        verdict.fail("no job is named CI OK: the required check name would change")
        return verdict
    verdict.note("a job is named CI OK")

    needs = set(ci_ok.get("needs") or [])
    extra = sorted(needs - CI_OK_NEEDS)
    missing = sorted(CI_OK_NEEDS - needs)
    if extra or missing:
        verdict.fail(f"CI OK needs changed: unexpected {extra or 'none'}, missing {missing or 'none'}")
    else:
        verdict.note(f"CI OK aggregates exactly the ten frozen jobs ({len(needs)})")

    if "always()" not in step_condition(ci_ok):
        verdict.fail("CI OK lost if: always(): a skipped dependency would leave it pending")
    decision = " ".join(
        str(step.get("if") or "") for step in ci_ok.get("steps") or [] if isinstance(step, dict)
    )
    lost = [clause for clause in CI_OK_CLAUSES if clause not in decision]
    if lost:
        verdict.fail("CI OK's decision lost clauses: " + "; ".join(lost))
    else:
        verdict.note("CI OK still makes the same four decisions")

    preflight = root / "tooling" / "release_preflight.py"
    if not preflight.is_file():
        verdict.fail("tooling/release_preflight.py is gone, so nothing pins the required check name")
    else:
        text = preflight.read_text(encoding="utf-8")
        if '"CI OK"' not in text or "conclusion" not in text:
            verdict.fail("release_preflight.py no longer admits on a CI OK job with conclusion success")
        else:
            verdict.note("release_preflight.py admits on a CI OK job whose conclusion is success")
    verdict.note("branch protection itself is a live repository setting: only CI OK required, checked with gh api (docs/release-evidence.md)")
    return verdict


def check_local_docs(root):
    verdict = Verdict("3", "Local checks and docs: CONTRIBUTING pair, ASCII path, Kotlin incremental")
    documents = (root / "CONTRIBUTING.md", root / "CONTRIBUTING.en.md")
    for path in documents:
        if not path.is_file():
            verdict.fail(f"{path.name} is missing")
    if verdict.problems:
        return verdict
    for path in documents:
        text = path.read_text(encoding="utf-8")
        for label, command in DOC_COMMANDS:
            if command not in text:
                verdict.fail(f"{path.name} no longer shows the {label} command: {command}")
        for marker in ASCII_MARKERS[path.name]:
            if marker not in text:
                verdict.fail(f"{path.name} no longer carries its pure-ASCII project-path rule ({marker})")
        for name in ("kotlin.incremental=false", "kotlin.incremental.useClasspathSnapshot=false"):
            if name not in text:
                verdict.fail(f"{path.name} no longer turns off Kotlin incremental compilation ({name})")
    if not verdict.problems:
        verdict.note("CONTRIBUTING.md and CONTRIBUTING.en.md both carry the three commands, the ASCII rule and both Kotlin switches")
    return verdict


def check_no_duplicate_entry(root):
    verdict = Verdict("4", "No duplicate CI entry point under .github/workflows")
    directory = root / ".github" / "workflows"
    if not directory.is_dir():
        verdict.fail(f"{directory} does not exist")
        return verdict
    present = sorted(path.name for path in directory.iterdir() if path.suffix in (".yml", ".yaml"))
    targeted = [name for name in present if name.startswith("targeted")]
    if targeted:
        verdict.fail("a targeted*.yml came back: " + ", ".join(targeted))
    on_pr = []
    for name in present:
        if name == "ci.yml":
            continue
        try:
            workflow = load_workflow(root, name)
        except (OSError, ValueError) as error:
            verdict.fail(f"cannot read {name}: {error}")
            continue
        if not triggers(workflow) & {"pull_request", "pull_request_target"}:
            continue
        on_pr.append(name)
        text = "\n".join(all_runs(job) for job in jobs_of(workflow).values() if isinstance(job, dict))
        for command in SUITE_COMMANDS:
            if command in text:
                verdict.fail(f"{name} runs {command} on pull requests outside ci.yml")
    if not verdict.problems:
        entries = ", ".join(on_pr)
        verdict.note(f"{len(present)} workflows; the other pull_request entries ({entries}) run no Flutter or Dart suite")
    return verdict


def run_checks(root=ROOT):
    return [
        check_pr_layer(root),
        check_main_baseline(root),
        check_local_docs(root),
        check_no_duplicate_entry(root),
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=pathlib.Path, default=ROOT, help="checkout to read (default: this one)")
    args = parser.parse_args(argv)
    verdicts = run_checks(args.root)
    for verdict in verdicts:
        print(verdict.render())
    failed = [verdict for verdict in verdicts if not verdict.ok]
    if failed:
        print(f"\n{len(failed)} of {len(verdicts)} criteria no longer hold")
        return 1
    print(f"\nall {len(verdicts)} criteria hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
