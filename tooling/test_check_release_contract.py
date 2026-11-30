"""Tests for tooling/check_release_contract.py.

    cd tooling && python3 -m unittest test_check_release_contract.py

The script re-checks the four #17 criteria spec #37 carries. Each test builds a
small checkout that satisfies all four, then breaks one thing, so a check that
can never go red is caught here instead of in the ledger.
"""

import contextlib
import io
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import check_release_contract

CI_YML = """\
name: CI

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

jobs:
  changes:
    runs-on: ubuntu-24.04
    outputs:
      app: ${{ github.event_name != 'pull_request' || steps.filter.outputs.app == 'true' }}
    steps:
      - run: echo changes

  checks:
    needs: changes
    steps:
      - run: echo checks

  analyze:
    needs: changes
    steps:
      - run: flutter analyze

  flutter:
    name: Flutter ${{ matrix.shard }}
    needs: changes
    if: needs.changes.outputs.app == 'true'
    strategy:
      fail-fast: false
      matrix:
        shard: [0, 1, 2]
    steps:
      - name: Test this shard's bundles
        if: github.event_name == 'pull_request'
        run: |
          python3 tool/bundle_tests.py --shard ${{ matrix.shard }}/3 > targets.txt
          flutter test --no-pub --concurrency=4 $(cat targets.txt)
          python3 tool/bundle_tests.py --unregistered again.txt
      - name: Test every third file
        if: github.event_name != 'pull_request'
        run: |
          flutter test --no-pub --concurrency=4 $(find test -name '*_test.dart' | sort | awk 'NR % 3 == ${{ matrix.shard }}')

  dart:
    name: Dart packages
    needs: changes
    if: needs.changes.outputs.packages == 'true'
    steps:
      - run: |
          dart analyze
          dart test

  runtime:
    needs: changes
    steps:
      - run: echo runtime

  memory-replay:
    needs: changes
    steps:
      - run: echo replay

  android:
    needs: changes
    steps:
      - run: echo android

  android-build:
    needs: changes
    steps:
      - run: echo build

  startup-policy:
    needs: changes
    steps:
      - run: echo startup

  ci-ok:
    name: CI OK
    if: always()
    needs: [changes, checks, analyze, flutter, dart, runtime, memory-replay, android, android-build, startup-policy]
    runs-on: ubuntu-24.04
    steps:
      - if: >-
          needs.changes.result != 'success' || contains(needs.*.result, 'failure') ||
          contains(needs.*.result, 'cancelled') ||
          (needs.changes.outputs.memory == 'true' && needs.memory-replay.result != 'success')
        run: exit 1
"""

CONTRIBUTING_ZH = """\
# 参与贡献

## 常用检查

**Flutter 应用：**

```bash
(cd app && flutter pub get && flutter analyze && flutter test)
```

**Dart 通信包：**

```bash
(cd packages/dsh_client && dart pub get && dart analyze && dart test)
```

**插件 SDK：**

```bash
(cd sdk/plugin-kit && npm install && npm test)
```

## 准备开发环境

- Android：项目路径必须是纯 ASCII，AGP 会硬拒绝含非 ASCII 字符的路径。
- Windows 上 Kotlin 增量编译会因缓存写入失败中断，在用户级 ~/.gradle/gradle.properties 关掉：
  kotlin.incremental=false 与 kotlin.incremental.useClasspathSnapshot=false。
"""

CONTRIBUTING_EN = """\
# Contributing

## Common checks

**Flutter app:**

```bash
(cd app && flutter pub get && flutter analyze && flutter test)
```

**Dart communication packages:**

```bash
(cd packages/dsh_client && dart pub get && dart analyze && dart test)
```

**Plugin SDK:**

```bash
(cd sdk/plugin-kit && npm install && npm test)
```

## Set up development

- Android: the project path must be pure ASCII; AGP refuses non-ASCII paths.
- On Windows Kotlin incremental compilation stops on a cache write. Turn it off in the
  user-level ~/.gradle/gradle.properties: kotlin.incremental=false and
  kotlin.incremental.useClasspathSnapshot=false.
"""

PREFLIGHT = """\
def ci_ok(jobs):
    for job in jobs:
        if job.get("name") == "CI OK":
            if job.get("conclusion") == "success":
                return
"""


class ContractTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.write_ci(CI_YML)
        self.write("CONTRIBUTING.md", CONTRIBUTING_ZH)
        self.write("CONTRIBUTING.en.md", CONTRIBUTING_EN)
        self.write("tooling/release_preflight.py", PREFLIGHT)
        self.write("app/test/bundle_solo.txt", "# files that keep a process to themselves\n")
        for relative in check_release_contract.PAIRED_TESTS:
            self.write(relative, "void main() {}\n")

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_ci(self, text):
        return self.write(".github/workflows/ci.yml", text)

    def verdicts(self):
        return {verdict.key: verdict for verdict in check_release_contract.run_checks(self.root)}

    def statuses(self):
        return {key: verdict.ok for key, verdict in self.verdicts().items()}

    def test_a_complete_checkout_holds_all_four(self):
        self.assertEqual(self.statuses(), {"1": True, "2": True, "3": True, "4": True})

    def test_the_report_names_each_criterion_and_exits_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_release_contract.main(["--root", str(self.root)])
        self.assertEqual(code, 0)
        report = out.getvalue().lower()
        for fragment in ("pr layer", "main runs", "local", "duplicate"):
            self.assertIn(fragment, report)
        self.assertIn("all 4 criteria hold", report)

    def test_a_flutter_job_without_the_bundle_round_fails_the_first(self):
        self.write_ci(CI_YML.replace("python3 tool/bundle_tests.py --shard", "# bundle round removed"))
        self.assertFalse(self.statuses()["1"])

    def test_a_dart_job_that_never_tests_fails_the_first(self):
        self.write_ci(CI_YML.replace("          dart test\n", ""))
        self.assertFalse(self.statuses()["1"])

    def test_a_missing_paired_test_file_fails_the_first(self):
        (self.root / check_release_contract.PAIRED_TESTS[0]).unlink()
        self.assertFalse(self.statuses()["1"])

    def test_a_paired_test_moved_to_the_solo_list_fails_the_first(self):
        self.write("app/test/bundle_solo.txt", check_release_contract.PAIRED_TESTS[0] + "\n")
        self.assertFalse(self.statuses()["1"])

    def test_main_without_the_every_third_file_round_fails_the_second(self):
        self.write_ci(CI_YML.replace("find test -name '*_test.dart'", "echo no tests"))
        self.assertFalse(self.statuses()["2"])

    def test_a_renamed_ci_ok_fails_the_second(self):
        self.write_ci(CI_YML.replace("name: CI OK", "name: CI green"))
        self.assertFalse(self.statuses()["2"])

    def test_a_ci_ok_that_lost_one_decision_clause_fails_the_second(self):
        self.write_ci(CI_YML.replace("contains(needs.*.result, 'cancelled') ||", ""))
        self.assertFalse(self.statuses()["2"])

    def test_a_ci_ok_that_grew_a_need_fails_the_second(self):
        self.write_ci(CI_YML.replace("android-build, startup-policy]", "android-build, startup-policy, repo-hygiene]"))
        self.assertFalse(self.statuses()["2"])

    def test_a_preflight_that_admits_another_name_fails_the_second(self):
        self.write("tooling/release_preflight.py", PREFLIGHT.replace('"CI OK"', '"CI"'))
        self.assertFalse(self.statuses()["2"])

    def test_contributing_without_the_kotlin_switches_fails_the_third(self):
        self.write("CONTRIBUTING.md", CONTRIBUTING_ZH.replace("kotlin.incremental=false", ""))
        self.assertFalse(self.statuses()["3"])

    def test_contributing_without_the_ascii_rule_fails_the_third(self):
        self.write("CONTRIBUTING.en.md", CONTRIBUTING_EN.replace("pure ASCII", "a clean path"))
        self.assertFalse(self.statuses()["3"])

    def test_contributing_without_its_english_twin_fails_the_third(self):
        (self.root / "CONTRIBUTING.en.md").unlink()
        self.assertFalse(self.statuses()["3"])

    def test_a_second_workflow_running_flutter_test_on_a_pr_fails_the_fourth(self):
        self.write(
            ".github/workflows/extra.yml",
            "on:\n  pull_request:\n    branches: [main]\njobs:\n  test:\n    steps:\n      - run: flutter test\n",
        )
        self.assertFalse(self.statuses()["4"])

    def test_a_second_workflow_running_flutter_analyze_on_a_pr_fails_the_fourth(self):
        self.write(
            ".github/workflows/legacy-checks.yml",
            "on:\n  pull_request:\n    branches: [main]\njobs:\n  analyze:\n    steps:\n      - run: flutter analyze\n",
        )
        self.assertFalse(self.statuses()["4"])

    def test_a_targeted_workflow_fails_the_fourth(self):
        self.write(".github/workflows/targeted.yml", "on:\n  workflow_dispatch:\n")
        self.assertFalse(self.statuses()["4"])

    def test_a_missing_ci_workflow_is_a_verdict_not_a_traceback(self):
        (self.root / ".github/workflows/ci.yml").unlink()
        statuses = self.statuses()
        self.assertFalse(statuses["1"])
        self.assertFalse(statuses["2"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(check_release_contract.main(["--root", str(self.root)]), 1)
        self.assertIn("FAIL", out.getvalue())


if __name__ == "__main__":
    unittest.main()
