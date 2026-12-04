# Contributing

[中文](CONTRIBUTING.md) · [Project overview](README.en.md)

## No external pull requests for now

This repository currently **does not accept any external pull requests** (code, docs, configuration or templates).

- External PRs are closed automatically by the intake check, see `.github/workflows/pr-gate.yml`.
- For feature ideas, improvements or bug reports, please [open an issue](https://github.com/ccch1mneyyy/dsh-Go/issues/new/choose) with the use case and expected behavior.
- Internal PRs by the maintainer (and maintainer agents) are unaffected.
- An upstream-sync PR is one of those internal PRs: the repository's own automation merges the official `main` into the local fork on a schedule and opens it, which is internal maintenance rather than external contribution, so the intake check does not close it. The exception covers that flow only; the external PR policy and its automatic closing are unchanged. See [ADR 0002](docs/adr/0002-sync-mechanism-and-automation.md).

This is temporary; this page will be updated when external PRs reopen.

## Welcome

Contributions through issues are welcome — bug reports, documentation and translation improvements, tests, or plugin work. For larger changes to protocols, data formats or permissions, explain the problem and proposed approach before implementation so work can be coordinated.

## Report an issue

Use the repository's bug report or feature request template. Include the app version, Android version, host connection type and minimal repeatable steps. Add a screenshot or short recording for interface issues, after reviewing and redacting private information.

For credential exposure, unauthorized access or actions, and other security issues, follow [SECURITY.en.md](SECURITY.en.md) for private reporting.

## Set up development

Follow [README.en.md](README.en.md) to prepare the toolchain and runtime. Ordinary app development does not require the maintainer's signing key, beta-channel token or production deployment credentials.

- Flutter/Dart: use the repository's Flutter version and the app's Dart SDK requirement.
- Android: use JDK 17 and match the runtime ABI to the APK flavor. The project path must be pure ASCII: AGP fails hard on non-ASCII characters (`Your project path contains non-ASCII characters`), so build from an ASCII directory.
- On Windows Kotlin incremental compilation stops on a cache write (`Could not close incremental caches in .../caches-jvm/jvm/kotlin`). Turn it off in the user-level `~/.gradle/gradle.properties` rather than the repository: `kotlin.incremental=false` and `kotlin.incremental.useClasspathSnapshot=false`.
- Plugin SDK: use Node.js 22.19 or later. The SDK is used from `sdk/plugin-kit/` and is not published to npm.
- HarmonyOS: the public OpenHarmony SDK (API 26) and JDK 17 compile the ArkTS on Linux; Actions builds the Dart code on macOS. See [app/ohos/README.md](app/ohos/README.md).

## Keep changes focused

Use one PR for one independently reviewable problem. Explain the old behavior, its trigger and the resulting behavior. Keep unrelated renames, formatting and directory moves out of the change.

- Maintain interface text in the existing Chinese and English structure. Prefer existing components and icons.
- Add tests that cover behavior changes. For text or layout-only changes, provide relevant checks or screenshots.
- When changing a client, bridge or plugin protocol, check compatibility and the callers on the other side.
- Edit generator inputs, then regenerate their outputs.
- For new or adapted third-party content, record the project, version or commit, source files and license. Keep required attribution, license text and modification notices. Check compatibility with the destination directory's license. Moving a file does not change its license.

## Common checks

Run these commands from the repository root. Select checks relevant to your change and record the commands and actual results in the PR. If a device, asset or dependency is unavailable, say what was not run and why.

[CI](.github/workflows/ci.yml) runs these checks on PRs and `main`: a PR runs the general checks plus what it touches, a push to `main` runs everything, and `CI OK` is the result to read. CI has no devices or real accounts, so verify those separately.

On a PR the Flutter tests run as bundles, one per directory (`app/tool/bundle_tests.py`): a directory's test files are compiled once and share a process, and the shared state is reset before each file. CI runs a file that fails in its bundle once more by itself, and that result is the one that counts; a file that passes alone and fails in its bundle is named in a CI warning, and belongs in `app/test/bundle_solo.txt`. `main` still runs every file by itself.

**Flutter app:**

```bash
(cd app && flutter pub get && flutter analyze && flutter test)
```

**UI work on a phone (hot reload):** `tooling/dev-run.sh` installs the debug build over the release build already on the phone, then attaches Flutter, so pressing `r` applies a change within seconds. It uses `adb install -r` and `flutter attach` instead of `flutter run`, because a failed `flutter run` install uninstalls the app first, which erases the phone's data. Animations stutter in debug mode, so use it for layout, sizes and colours, and judge smoothness on a release build. It needs `app/android/key.properties` with the same key as the build on the phone.

**Dart communication packages:**

```bash
(cd packages/dsh_client && dart pub get && dart analyze && dart test)
```

Dependencies resolve from the source recorded in each lock file: `--enforce-lockfile` requires `PUB_HOSTED_URL` to match that package's own lock file, and another mirror fails the whole resolution. They are not uniform: `app` names `https://pub.dev`, `packages/dsh_client` and `packages/dsh_tavern` name `https://pub.flutter-io.cn`, and `packages/dartssh2` has no lock file in the repository, so a plain `dart pub get` is right there. Skip this or use the wrong source for a package and `dart analyze` reports a flood of `uri_does_not_exist`, which reads like broken code.

**Paired-link regression tests:** coverage for the paired host, entry probing, ticket exchange, the host model and SSH retention lives in `packages/dsh_client/test/` and `app/test/remote/`:

```bash
(cd packages/dsh_client && dart test test/pairing_session_test.dart test/remote_session_test.dart test/carrier_test.dart)
(cd app && flutter pub get && DSH_TEST_FONT_DIR="<font dir>" flutter test --no-pub \
  test/remote/paired_link_test.dart test/remote/paired_pairing_test.dart \
  test/remote/paired_host_store_test.dart test/remote/paired_hosts_ui_test.dart \
  test/remote/hosts_state_test.dart test/remote/paired_e2e_test.dart \
  test/remote/ssh_link_test.dart test/remote/ssh_attach_form_test.dart \
  test/remote/ssh_auth_abort_test.dart test/remote/ssh_key_decode_test.dart)
```

`DSH_TEST_FONT_DIR` points at a directory holding the three Noto Sans CJK faces (Light, Regular, Bold, as `.ttc`); the default is `/usr/share/fonts/noto-cjk`. It is required, not optional: `test/flutter_test_config.dart` runs `loadTestFonts()` from `app/test/support/test_fonts.dart` for every test under `test/`, and that function also insists on `assets/fonts/DshIcons.ttf`, `assets/fonts/JetBrainsMono-{Regular,Medium,Bold,Italic}.ttf` and the Flutter SDK's `MaterialIcons-Regular.otf`. Any missing face throws `StateError`, so the whole file fails at load time and is never mistaken for a failed behaviour assertion. Treat that file as the font list; change it there and nowhere else.

**Plugin SDK:**

```bash
(cd sdk/plugin-kit && npm install && npm test)
```

The SDK type check requires its TypeScript development dependency. That test is skipped when TypeScript is not installed. Review the output and distinguish a skip from a pass. See [SDK maintenance](sdk/plugin-kit/README.en.md) for generator and synchronization steps.

**Interface text:** edit the Chinese and English ARB files in `app/lib/l10n/parts/`, then generate and check:

```bash
python3 app/tool/l10n_merge.py
python3 app/tool/l10n_merge.py --check
```

**User guide:** edit `docs/guide/` (the HarmonyOS guide is `docs/guide/harmony/`; when a feature differs there, edit both), then synchronize the app's bundled guide skill:

```bash
python3 app/tool/guide_sync.py
python3 app/tool/guide_sync.py --check
```

A Windows checkout rewrites the generated files to CRLF (`core.autocrlf`), and `guide_sync.py --check` compares with `read_bytes() != data`, byte for byte, so a line-ending change alone reads as stale and reports `out of date (manifest.json)`. Check the line endings before deciding, and do not commit a CRLF regeneration as if the old output were stale.

**Plugin authoring skill:** edit `sdk/plugin-kit/skill/` or the relevant SDK inputs, then synchronize:

```bash
node sdk/plugin-kit/scripts/sync-skill.mjs
node sdk/plugin-kit/scripts/sync-skill.mjs --check
```

**HarmonyOS:** after changing `app/ohos/`, run the strict ArkTS compile; after changing `runtime/ohos/`, an engine patch or a HarmonyOS channel, run the full gate (inputs and results are described in [GATES.zh.md](tooling/ohos/GATES.zh.md)). HarmonyOS changes must not change Android's behavior or runtime bytes.

```bash
JAVA_HOME=/path/to/jdk tooling/ohos/check-arkts.sh --sdk /path/to/ohos-sdk/linux --hms-stubs
bash tooling/ohos/run-gates.sh --config ../gate-inputs.json --out ../gate-run-001
```

For APK validation, use the build entry point in the README. For changes to Android processes, PRoot, direct startup, phone control or update installation, record the ABI, Android version, startup mode and device used. Desktop test results do not establish device behavior.

Upstream-sync PRs are the exception: such a sync merges on a full green CI gate, and device verification moves to before the release. Changes to PRoot, direct startup, phone control or update installation brought in by a sync still get the device verification described above before the release; they are simply not gated a second time at merge. See [ADR 0003](docs/adr/0003-sync-acceptance-and-pinning-ownership.md).

Online checks, deployments and publishing scripts under `services/` and `infra/` are not part of routine contribution checks. When changing a companion service, confirm that tests target your own local environment; do not run examples with production credentials.

## Open a PR

Complete the default PR template in Chinese or English:

1. The problem, why the change is needed and the resulting behavior.
2. Related issues, affected modules and compatibility effects.
3. Checks actually run, their results and remaining verification gaps.
4. Before-and-after screenshots or recordings for UI changes, using test data with private content removed.
5. Sources and licenses of new content, and any notices that must be updated.

Review the diff for credentials, personal configuration, real conversations, device serial numbers, build caches and private operations notes. Review diagnostic files and logs manually as well; automatic redaction is not a guarantee.

Keep discussion focused on problems, evidence and implementation, and respect different user environments. Contributors remain responsible for understanding, validating and maintaining AI-assisted changes.
