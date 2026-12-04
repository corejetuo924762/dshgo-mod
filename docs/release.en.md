# Release and in-app updates

The app ships as an APK, not through a store; updates work by asking GitHub Releases, downloading, verifying and handing the file to the system installer. This page is the release contract and procedure, plus the trade-offs of the update path. The code lives in `app/lib/update/` (check, download, verify), `app/lib/state/update_state.dart` (state and throttling), `app/lib/ui/update/` (settings row, sheet) and `app/android/.../update/` (PackageInstaller).

> **A fixed release key is required before any real release** (see "Signing"). When `app/android/key.properties` exists, release builds use the key it names; without it, local builds fall back to the debug key, which is never acceptable for a release.

## Release assets

One GitHub Release per version, in `corejetuo924762/dshgo-mod`, and it must be public (a private repository answers 404 to anonymous requests and the app can only say "can't check right now"). A release contains exactly three files: the arm64 APK, `SHA256SUMS` and `update.json`, all attached to the same Release.

The app reads `update.json` as a fallback manifest and `SHA256SUMS` when GitHub gives no digest; both are for the app, never for people to download by hand. GitHub's auto-generated source archives are source snapshots, not installers, and are not assets.

| Item | Rule | Example |
|---|---|---|
| Version name | `version: X.Y.Z[-pre]` in `app/pubspec.yaml`, i.e. versionName; the trailing `+1` is a placeholder | `1.2.0` |
| Build number | Android versionCode, generated from the build time by `tooling/build-apk.sh`; see "Build numbers" | `10251234` |
| Tag | `v` + version name (no `+N`) | `v1.2.0`, `v1.3.0-beta.1` |
| APK | `dsh-go-<version>-arm64.apk`, arm64 only; the file name carries no `+N` (GitHub rewrites `+`) | `dsh-go-1.2.0-arm64.apk` |
| Checksums | `SHA256SUMS`, standard `sha256sum` output listing that one APK and nothing else | `<hex>  dsh-go-1.2.0-arm64.apk` |
| Manifest | `update.json` (schema 1); the app reads it to find the latest version | below |
| Release notes | The Release body (Markdown), rendered as-is in the app sheet | |

`update.json` is written by `tooling/release_assets.py`; do not hand-write it:

```json
{
  "schema": 1,
  "version": "1.2.0+10251234",
  "tag": "v1.2.0",
  "title": "DSH Go 1.2.0",
  "publishedAt": "2026-11-01T08:00:00Z",
  "notes": "### 中文\n…",
  "page": "https://github.com/corejetuo924762/dshgo-mod/releases/tag/v1.2.0",
  "assets": {
    "arm64": { "name": "dsh-go-1.2.0-arm64.apk", "size": 180107933, "sha256": "…" }
  }
}
```

`assets.*.url` may be omitted: the app then builds the GitHub download URL from the tag and the file name. `--base-url` only matters for a self-hosted copy, where it writes an absolute URL (or one relative to `update.json`). The release path passes `--delta-from 0`, so the manifest has no `patches` and `SHA256SUMS` lists that one APK only. The patch format and the app's fallback rules are in `docs/design/delta-update.md`; the patch capability is kept for local and self-hosted builds.

Versions compare as semver: a pre-release is below the final release (`1.3.0-beta.1 < 1.3.0`), and `+N` only takes part when both sides have it (the GitHub API only gives the tag, without `+N`). **Repackaging the same version name is therefore not a new version**: to ship again, raise the version name.

## Build numbers

Every APK, development or release, comes out of `tooling/build-apk.sh`:

```sh
tooling/build-apk.sh                 # release arm64 (real device)
tooling/build-apk.sh -f x64          # local emulator checks only, never published
tooling/build-apk.sh -f all          # both ABIs for local checks; not for a release
tooling/build-apk.sh --dry-run -f all   # print the commands only
```

The script turns the build time into a versionCode and passes `--build-number`, `--build-name` and `DSH_APP_VERSION`:

```text
versionCode = (year - 2026) × 10^8 + MMDDhhmm      the clock is always UTC+8
2026-10-25 12:34 → 10251234    2027-01-02 03:04 → 101020304    2046-12-31 23:59 → 2012312359
```

- **One sequence**: development and release builds share the clock, so a later build always has a bigger number and a release always covers a development build installed earlier.
- **Always different**: systems and vendor ROMs often decide whether to refresh cached icons by "package name + versionCode". With a constant number, new icon resources can leave the notification and status bar showing the old one (seen on vivo OriginOS).
- **Readable**: settings show `1.0.0 (10251234)`, i.e. a build from 25 October 12:34; `python3 tooling/build_number.py --decode N` decodes it.
- **Limit**: Android allows up to 2,100,000,000; this encoding lasts into the end of 2046.
- **Bypassing the script** (`flutter run`, IDE): `build.gradle.kts` sees the placeholder `1` and computes the number with the same formula. Otherwise a device that already has a later number treats it as a downgrade and `flutter run` uninstalls first, wiping data.
- Tests: `python3 -m unittest discover -s tooling -p 'test_*.py'`.

## Release steps

The release chain runs on GitHub Actions; there is no hand-assembled `dist/` on a release machine.

1. **Raise the version name**: `version:` in `app/pubspec.yaml`, following semver; leave `+1` alone. Development builds from then on carry the new name too, so they are not offered an "update" to it.
   - **Sync the guides**: update `docs/guide/` for this release's UI changes, change `> dsh-go X.Y.Z` in `docs/guide/README.md` to the new name, regenerate the bundled skills with `python3 app/tool/guide_sync.py`, and only build once `python3 app/tool/guide_sync.py --check` passes (it checks entry paths, UI strings, page links and the version).
2. **Write the release notes**: add a `## X.Y.Z · date` section to [docs/changelog.md](changelog.md), with `### 中文` and `### English` inside it. Both the Release body and `update.json.notes` come from that section; the script stops when it is missing, and the body is byte-identical to that section.
3. **Dispatch the release workflow**:

   ```sh
   gh workflow run release-apk.yml --ref main
   ```

   Leave `version_name` empty to take `app/pubspec.yaml`; an explicit value must equal it. The `build` job first produces the arm64 package with `tooling/build-apk.sh --no-companion` (the runtime must come from `runtime.yml` into `runtime/out/arm64-v8a/`) and keeps only a 14-day artifact; the `release` job runs only on `workflow_dispatch`.
4. **Admission**: the first step of the `release` job runs `python3 -I tooling/release_preflight.py admit`, which uses `gh run list --commit <SHA> --branch main --workflow ci.yml --event push` to find the run of that same `headSha` that carries a `CI OK` job with `conclusion=success`; when none does, the job fails and no Release is produced. A run belongs to exactly one commit, so the CI verdict on that SHA is the verdict on these bytes.
5. **Real signing**: the `release` job decodes the four `ANDROID_*` secrets into a temporary `key.properties` (`umask 077`, removed with `if: always()` after the build); an empty secret fails the job, with no fallback to the debug key. After the build, `apksigner verify -v --min-sdk-version 21 --print-certs` must report v1, v2 and v3 all `true` and a certificate subject without `CN=Android Debug`.
6. **Three-layer preflight**: `python3 -I tooling/check_runtime_bundle.py arm64`; `assets/runtime/manifest.json` present in the APK; `release_assets.py`'s `check_abis` (single ABI) and `check_apk_jni` (R8 kept the JNI classes). Any failure aborts without a Release. The CI package carries no companion room, so it also asserts that `whale-girl.zip` does not appear in the assets.
7. **Generate the three assets**:

   ```sh
   python3 tooling/release_assets.py --notes-from-changelog --notes-out "$RUNNER_TEMP/notes.md" --delta-from 0
   ```

   The output in `dist/` is exactly `dsh-go-<version>-arm64.apk`, `SHA256SUMS` and `update.json`. `--delta-from 0` uses no network and produces no `.dshdelta`; `--notes-out` writes the same text to a file for `gh release create --notes-file`.
8. **Create the draft**: the `release` job uses `GITHUB_TOKEN` (`contents: write` scoped to that job) to create a draft for `v<version>` and upload the three assets; it never publishes. If a Release for that version name already exists, `gh release view` fails the job; ship again with a higher version name.
9. **Read the draft back and compare**: before publishing, the `release` job downloads the draft's three assets with a token-bearing, read-only `gh release download` and compares them with `dist/`: names, sizes and SHA-256 all have to match, then a `diff -r` compares the bytes. A mismatch fails the job and leaves the draft in place for inspection or deletion; nothing is published. The anonymous re-check happens after publish and is a manual step: a draft asset answers 404 to an unauthenticated request and `releases/latest/download/...` does not name this release before publish, so what CI can prove is that the draft holds `dist/`'s bytes; the public URLs are checked without credentials once the owner has published.
10. **Two on-device paths**: after the draft exists, run both paths in the on-device checklist. Both need a conclusion before the next step, with the system version, vendor ROM and what the uninstall wiped recorded.
11. **The owner clicks publish**: only when everything above passed does the owner turn the draft into a public Release on GitHub. After that the Release is immutable: assets cannot be added, changed or deleted, and the tag cannot move.

The runtime's debug originals (`runtime-debug-arm64-v8a`, including `build-report.json`) live in a private archive outside the repository, append-only, never in a public Release; the 90-day CI artifact is only a stopgap copy.

## Rollback points

| Stage | What to do |
|---|---|
| Before the draft | Nothing exists yet: re-run the failed job, publish nothing |
| Before publish | Delete this draft and its tag; `releases/latest` returns to the previous release |
| After publish | Releases are immutable: either turn it back into a draft (`gh release edit v<version> --repo corejetuo924762/dshgo-mod --draft=true`) or delete it with its tag (`gh release delete v<version> --repo corejetuo924762/dshgo-mod --cleanup-tag`); a tag name cannot be reused, so shipping the same version again needs a higher version name |

## Signing

Android only accepts an in-place update signed with the **same key** as the installed version. `build.gradle.kts` reads the release signing config from `app/android/key.properties`; when it is missing, the build falls back to the build machine's `~/.android/debug.keystore`, for local builds only. A real release must have the release key configured.

Generate one release key, use it only on the release machine and in GitHub secrets, and keep an offline backup (losing it means no further updates ever; every user would have to uninstall and reinstall).

```sh
keytool -genkeypair -v -keystore /home/you/keys/dsh-release.jks -keyalg RSA -keysize 4096 -validity 36500 -alias dsh
```

`app/android/key.properties` (**add it to .gitignore, never commit it**):

```properties
storeFile=/home/you/keys/dsh-release.jks
storePassword=…
keyAlias=dsh
keyPassword=…
```

`app/android/app/build.gradle.kts`:

```kotlin
import java.util.Properties

val keyProps = Properties().apply {
    rootProject.file("key.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}

android {
    signingConfigs {
        create("release") {
            storeFile = keyProps.getProperty("storeFile")?.let { file(it) }
            storePassword = keyProps.getProperty("storePassword")
            keyAlias = keyProps.getProperty("keyAlias")
            keyPassword = keyProps.getProperty("keyPassword")
        }
    }
    buildTypes {
        release {
            signingConfig = signingConfigs.getByName(if (keyProps.isEmpty) "debug" else "release")
        }
    }
}
```

The CI `release` job does not decode that file: the four `ANDROID_*` secrets (`ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`) are written into a temporary `key.properties` of the same shape before the build and removed afterwards. The release machine and CI read the same Gradle point; there is no second signing path.

The release certificate's SHA-256 is fixed at `BD:5D:29:…:24:10`; check `apksigner --print-certs` against it before a release.

**The cost of changing keys**: anyone on a debug-signed build is refused on the first update. The app compares signatures before installing and says "signatures differ, cannot overwrite", pointing at the release page; they must **uninstall once and install the new build**, and the uninstall wipes local data (conversations, the Linux environment, settings, API keys in the Keystore). Later updates are normal again. Everyone on 1.0.x–1.4.1 is in this group: the old certificate `14:37:14:…:52:B3` becomes `BD:5D:29:…:24:10`, so only a reinstall works.

Keeping old users without an uninstall has two options, both with a cost:

| Approach | Benefit | Cost |
|---|---|---|
| Keep that machine's `debug.keystore` as the release key for good | Old users notice nothing | The certificate says "Android Debug" and the password is the public `android`; security rests entirely on the file not leaking, and changing keys later still needs this procedure |
| APK signature v3 key rotation (`apksigner rotate` for the lineage, `apksigner sign --lineage`) | Old users on Android 9+ update in place | AGP does not support it directly, so it must be re-signed after the build; Android 8.x (minSdk 26) ignores lineage and still needs a reinstall |

The app's signature pre-check understands lineage: if the new package's signing history contains the installed signature, it counts as a match.

## How the app updates

```text
6 s after launch or on returning from the background (only when due; can be turned off in settings), or by hand in Settings → About → Check for updates
  → compare the reachable official manifests and take the newest version; public accelerators only when every official source fails
  → newer than the installed version and not "skipped" → sheet: version, download size (the patch's when one applies), notes
  → Update now: download the patch and rebuild from the installed APK when one applies, else the whole APK; both in cache/updates/, resumable, cancellable, continuing when the sheet closes
  → SHA-256 check (mismatch deletes it and starts over from the next source)
  → no "install unknown apps" permission → open system settings, continue on return
  → pre-check: package name, signature and installed version match
  → PackageInstaller session, system confirmation → the app is replaced and exits
```

- **Throttling**: no automatic check for 24 hours after a successful one; 4 hours after a failure; a clock moved backwards counts as due. Manual checks are never throttled.
- **Skip this version**: no more automatic offers for it, newer versions still show up; About shows "Skipped". A manual check still opens the sheet.
- **Later**: closes the sheet only; it neither skips the version nor turns automatic checks off, and the next launch or return to the foreground checks again once the interval has passed.
- **The last result is cached**: after a restart the "new version" mark shows without a network call; installing clears the cache and any leftover package.
- **Export the package**: "can install", or a failure screen for a signature mismatch or a blocked install, offers "Export package": it copies the verified package to `Download/DSH-Go/` (MediaStore, under the manifest's asset name). This is a last resort for people whose first install is blocked by the vendor and who have to re-sign it themselves, not a normal update path — a re-signed package no longer matches the official signature, so in-app updates stay at "signatures differ" and every future version needs another manual re-sign. Prefer Shizuku / local ADB. The export only copies; the original in `cache/updates/`, the install and the cleanup are unchanged (the privileged installer needs the file directly under `cache/updates`, so do not move the download directory).
- **Disk**: a download needs free space ≥ package × 2 + 64 MB (download plus install staging). Patches use the same threshold: the patch is deleted once rebuilt, and the peak is still the install staging.
- Installation uses a PackageInstaller session (the file is streamed into it), not FileProvider, and needs no `content://`.

### Delta updates

`update.json` may carry `patches`, listing per flavor the patch from an old APK to this release's APK. A release produces none (`--delta-from 0`); this section stays for local and self-hosted builds:

```json
"patches": {
  "arm64": [
    { "from": "<SHA-256 of the old APK>", "fromVersion": "1.0.7", "name": "<patch file name>", "size": 12345678, "sha256": "<SHA-256 of the patch>" }
  ]
}
```

A patch sits next to the APK of the same release, on the same mirrors: take the APK's URL, replace its last segment with `name`, then the same-named asset of this GitHub release through each mirror. An entry missing a field is ignored; the `name` of the APK and of a patch becomes a file name in the download directory, so it must be a plain file name (starting with a letter or digit, only letters, digits and `._+-`), or that entry is ignored too. Old manifests without `patches` behave as before.

Patch format `DSHDLT01`, all integers big-endian:

| Part | Contents |
|---|---|
| Header (80 bytes) | 8 bytes `DSHDLT01` · 32 bytes SHA-256 of the old APK · 32 bytes SHA-256 of the new APK · u64 length of the new APK |
| `0x01` COPY | u64 offset in the old APK · u64 length: copy that range |
| `0x02` DATA | u64 length · that many bytes: write them as-is |
| `0x00` END | End; what was written must be exactly the header's length and hash to the header's SHA-256 |

On the app side (`app/lib/update/delta.dart`, `app/lib/state/update_state.dart`):

1. **Hash of the installed APK**: only when the manifest has a patch for this flavor, hash `applicationInfo.sourceDir`, on a background isolate, cached by versionCode + install time (`update_installed_sha256`), once per installed package. The check waits for it, so the sheet shows the right size immediately.
2. **Use the patch**: a patch whose `from` equals this hash → download the patch (resume, source switching and timeouts as for the APK) → verify the patch's SHA-256 → the old hash, new hash and length in the header must match → stream it together with the installed APK into the same file a whole-APK download would use (write `.part` first, rename only once it matches) → its length and SHA-256 must equal the manifest's APK → delete the patch; the signature pre-check and PackageInstaller install are unchanged.
3. **Fallback**: any failure above → no message, download the whole APK right away, and remember not to try a patch for this release again (`update_patch_failed`). A manifest with no matching `from` is not a failure; download the whole APK. A cancelled download is not a failure either; the next attempt resumes the patch.
4. **Memory**: the patch is read sequentially and the old APK by offset, each with one 64 KiB buffer, hashing as it writes. A synthetic 180 MB patch with about 420,000 operations takes 2.1 s and 8 MB resident on desktop (AOT).

A patch does not change the trust chain: it is just another way to obtain the same APK, the final check is still the manifest's APK SHA-256, and the signature pre-check runs before installation as always.

## Mirrors and fallback

The source list lives in `app/lib/update/update_config.dart`. The default configuration has one line only, GitHub: read `releases/latest/download/update.json` first, spend GitHub API quota only when that is unavailable, and compare public accelerators only when both fail. Download order and verification are unchanged.

| Source | Used for | Benefit | Cost |
|---|---|---|---|
| GitHub (`releases/latest/download/update.json`; falling back to `api.github.com/repos/corejetuo924762/dshgo-mod/releases/latest`) | Metadata + APK | No API quota; same CDN as the APK; the API carries digests, so no extra checksum request | Often slow or unreachable in China; the anonymous API allows 60 requests/hour/IP, often already 403 behind campus networks, carrier NAT and proxy egress |
| Public accelerators (default `ghfast.top`, `gh-proxy.com`) | Metadata + APK | Free, usually reachable in China | Third parties: they come and go, domains change (often every few months), some answer 403 to whole networks (`ghfast.top` has answered 403 to everything from our machines since 2026-11 and stays in the list; a refusal only costs one request); they see the downloader's IP; large files may be throttled; in theory they can tamper with content (see "Security") |

A self-hosted line (own manifest and download host) exists only when a build opens it with `--dart-define=DSH_UPDATE_MIRROR=https://…`; it is off by default. Self-hosted lines outside this repository are outside this specification.

Build-time overrides (`--dart-define`, no code changes):

| Variable | Effect |
|---|---|
| `DSH_UPDATE_MIRROR=https://…` | Turns on a self-hosted copy (same `/update.json` + `/download/<version>/<file>` layout); the default empty string keeps it off |
| `DSH_UPDATE_FEED=https://…/update.json` | Replaces only the manifest to ask; empty string = ask none |
| `DSH_UPDATE_MIRRORS=a,b` | Replaces the public accelerator list (prefix + full GitHub URL); empty string = none |
| `DSH_WORKSHOP_ORIGIN=https://…` | Replaces the workshop deployment, `https://go.dshtui.com` by default; empty string = this build carries no workshop entry |

Check the public mirrors now and then and drop dead ones from the list.

Download timeouts: 15 s to connect, 30 s without data counts as a drop; a single URL resumes at most twice and then the next source is tried. Patches and APKs share the policy.

## Security

- **SHA-256**: from the metadata (the API's `digest`, `update.json`'s `sha256`, or `SHA256SUMS` when neither has it). A version without a checksum is not installed; the app only offers the release page. This guards against transfer damage and mirrors that tamper with the APK alone.
- **The signature** is the last line of defence: a mirror that tampers with both the manifest and the APK can match the checksum, but it cannot produce our signature, and both the system and the app's pre-check refuse the overwrite. The release key must therefore be fixed and secret, never a key anyone can obtain.
- **Downgrades**: the system refuses a lower versionCode, and the app only offers updates. Build a release with `build-apk.sh` after raising the version name rather than shipping an earlier package: a device holding a later-numbered development build would be offered the "update" and the system would refuse it as a downgrade.

## What the app shows when things go wrong

| Situation | Behaviour |
|---|---|
| No release yet, private repository, rate limit, offline | About shows "can't check right now"; a manual check shows a message, not an error dialog; automatic checks stay silent |
| The new version has no APK for this flavor | The sheet explains it and the button becomes "Open release page" |
| The download drops | The downloaded part is kept and "Retry" continues |
| The checksum fails | The file is deleted and another source tried; if all fail, an error |
| Signature mismatch | Blocked before installing, with an explanation that a reinstall is needed and the buttons "Open release page" and "Export package" |
| The user cancels the system dialog | Back to "package downloaded"; it can be installed again |

## Upstream sync and pre-release device verification

A sync PR is opened by `.github/workflows/sync-upstream.yml` after it checks the official main branch each day (an internal maintenance flow; see ADR 0002).

**An upstream sync merges only when the full CI gate (`CI OK`) is green.** Device verification is deferred to just before a release. A sync PR may merge only once every job in `.github/workflows/ci.yml` passes and the final `CI OK` is green; a non-green result cannot merge. This is the same exit as a normal PR checking `CI OK`, so the merge step does not gate on the device again.

Changes to PRoot, direct startup, phone control or update installation brought in by a sync still get the device verification from the checklist below before a release. The two are a sequence, not a choice; the basis is ADR 0003.

**The sync flow's failure states**: a conflict (`sync_upstream.py` exits 1), a non-empty protected-path change list (exits 3; the PR becomes a draft and turns red), or the engine patch layer being touched by the official repo (`engine_touch.hit`) each make the `Sync Upstream` workflow exit non-zero and turn red, with the reason shown in the PR body and in `::error::`.
## On-device checklist (not yet run on a device)

- [ ] First install: the "install unknown apps" page opens, and the app continues the install automatically after permission
- [ ] Same-signature overwrite: after confirming, the app exits; reopening shows a new version with conversations and settings intact, and the runtime upgrades to the new version
- [ ] Path one (uninstall and reinstall): install an old 1.0.x–1.4.1 release → check for updates → the signature mismatch is reported with an uninstall hint → uninstall and install the new package → check again and it reads the new repository's manifest and reports the latest
- [ ] Path two (in-place upgrade): install the previous release → check for updates → download and install → data and settings survive
- [ ] A differently signed package: "signatures differ" before installing, with no system error
- [ ] Back in the system dialog: back to "install cancelled", and it can be installed again
- [ ] Backgrounding during the download, losing and regaining the network, killing the process and reopening: all resume
- [ ] Vendor ROMs (vivo / Xiaomi / Huawei): the built-in install interceptor and "safe install" flow do not leave the app stuck at "installing" (the app releases it 3 s after returning to the foreground)
- [ ] The public mirrors actually work, and the app falls back when GitHub is unreachable

The source of every release and CI evidence row, and where it goes, is the [release and CI evidence ledger](release-evidence.en.md).
