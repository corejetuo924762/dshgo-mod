"""Tests for tooling/release_preflight.py.

    python3 -m unittest discover -s tooling -p 'test_*.py'

The release job trusts this script to stop a draft that would ship the wrong
bytes: a version name app/pubspec.yaml does not own, an APK without the runtime
manifest, a foreign ABI, or the licensed companion pack. Each test fails one of
those inputs on purpose.
"""

import hashlib
import json
import pathlib
import tempfile
import unittest
import zipfile

import release_preflight

RUNTIME_MANIFEST = (
    '{"abi": "arm64-v8a", "schema": 1, '
    '"jniLibs": {"libproot.so": {}, "libtalloc.so": {}}}'
)


def write_apk(path, entries):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)


def good_entries():
    return {
        "AndroidManifest.xml": b"binary",
        "classes.dex": b"dex",
        "assets/runtime/manifest.json": b"{}",
        "lib/arm64-v8a/libproot.so": b"elf",
        "lib/arm64-v8a/libtalloc.so": b"elf",
    }


def write_runtime(root):
    assets = root / "assets" / "runtime"
    assets.mkdir(parents=True)
    (assets / "manifest.json").write_text(RUNTIME_MANIFEST, encoding="utf-8")


class VersionTest(unittest.TestCase):
    def test_the_build_number_is_not_part_of_the_version_name(self):
        self.assertEqual(release_preflight.version_name("name: x\nversion: 1.4.1+1\n"), "1.4.1")

    def test_a_prerelease_version_keeps_its_suffix(self):
        self.assertEqual(
            release_preflight.version_name("version: 1.5.0-beta.1+7\n"), "1.5.0-beta.1"
        )

    def test_a_pubspec_without_a_version_is_an_error(self):
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.version_name("name: x\n")

    def test_a_non_release_version_is_an_error(self):
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.version_name("version: build-7\n")

    def test_the_tag_is_v_plus_the_version_name(self):
        self.assertEqual(release_preflight.tag("1.4.1"), "v1.4.1")

    def test_an_input_that_disagrees_with_the_pubspec_is_an_error(self):
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.expect("1.4.1", "1.5.0")

    def test_an_empty_input_takes_the_pubspec(self):
        self.assertEqual(release_preflight.expect("1.4.1", ""), "1.4.1")


class AdmissionTest(unittest.TestCase):
    def test_only_a_push_to_main_counts(self):
        runs = [
            {"databaseId": 1, "headSha": "abc", "event": "pull_request", "headBranch": "feature"},
            {"databaseId": 2, "headSha": "abc", "event": "workflow_dispatch", "headBranch": "main"},
            {"databaseId": 3, "headSha": "abc", "event": "push", "headBranch": "feature"},
        ]
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.push_runs(runs, "abc")

    def test_a_push_to_main_is_returned(self):
        runs = [
            {"databaseId": 1, "headSha": "abc", "event": "push", "headBranch": "main"},
            {"databaseId": 2, "headSha": "def", "event": "push", "headBranch": "main"},
        ]
        self.assertEqual([run["databaseId"] for run in release_preflight.push_runs(runs, "abc")], [1])

    def test_ci_ok_must_be_success(self):
        release_preflight.ci_ok([{"name": "CI OK", "conclusion": "success"}])
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.ci_ok([{"name": "CI OK", "conclusion": "failure"}])
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.ci_ok([{"name": "CI OK", "conclusion": None}])

    def test_a_run_without_ci_ok_fails(self):
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.ci_ok([{"name": "Flutter analyze", "conclusion": "success"}])


class ApkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.runtime = self.root / "runtime"
        write_runtime(self.runtime)
        self.apk = self.root / "app.apk"

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_complete_apk_passes(self):
        write_apk(self.apk, good_entries())
        release_preflight.check_apk(self.apk, self.runtime)

    def test_a_missing_runtime_manifest_fails(self):
        entries = good_entries()
        entries.pop("assets/runtime/manifest.json")
        write_apk(self.apk, entries)
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.check_apk(self.apk, self.runtime)

    def test_the_companion_pack_fails(self):
        entries = good_entries()
        entries["assets/companion/whale-girl.zip"] = b"pack"
        write_apk(self.apk, entries)
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.check_apk(self.apk, self.runtime)

    def test_a_foreign_abi_fails(self):
        entries = good_entries()
        entries["lib/x86_64/libproot.so"] = b"elf"
        write_apk(self.apk, entries)
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.check_apk(self.apk, self.runtime)

    def test_a_missing_jni_library_fails(self):
        entries = good_entries()
        entries.pop("lib/arm64-v8a/libtalloc.so")
        write_apk(self.apk, entries)
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.check_apk(self.apk, self.runtime)


class AssetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dist = pathlib.Path(self.tmp.name)
        self.name = "1.5.0"
        self.apk = self.dist / f"dsh-go-{self.name}-arm64.apk"
        self.apk.write_bytes(b"apk bytes")
        digest = hashlib.sha256(b"apk bytes").hexdigest()
        (self.dist / "SHA256SUMS").write_text(
            f"{digest}  dsh-go-{self.name}-arm64.apk\n", encoding="utf-8"
        )
        (self.dist / "update.json").write_text(
            json.dumps({"schema": 1, "version": f"{self.name}+10251234"}), encoding="utf-8"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_three_assets_pass(self):
        release_preflight.check_assets(self.dist, self.name)

    def test_an_extra_asset_fails(self):
        # A delta patch is no longer part of a release: the app downloads the APK.
        (self.dist / f"dsh-go-{self.name}-from-1.4.1-arm64.dshdelta").write_bytes(b"patch")
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.check_assets(self.dist, self.name)

    def test_a_missing_checksum_entry_fails(self):
        (self.dist / "SHA256SUMS").write_text("", encoding="utf-8")
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.check_assets(self.dist, self.name)

    def test_a_manifest_for_another_version_fails(self):
        (self.dist / "update.json").write_text(
            json.dumps({"schema": 1, "version": "1.4.1+10251234"}), encoding="utf-8"
        )
        with self.assertRaises(release_preflight.PreflightError):
            release_preflight.check_assets(self.dist, self.name)


if __name__ == "__main__":
    unittest.main()
