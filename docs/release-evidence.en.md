# Release and CI evidence ledger

This page fixes what one piece of evidence looks like, where it comes from and which cell it goes in. Spec #37 accepts only externally observable results from GitHub Actions: the local machine never runs the test suites, so "it passed locally" is not evidence.

The tables on this page are the template: fill one row per piece of evidence, leave a fact that does not exist yet as `TBD`, and never guess.

## Evidence format

Every row carries five fields, none optional:

```text
run id + commit SHA + event (pull_request / push / workflow_dispatch) + job name + conclusion
```

- **run id**: the Actions run number, the first column of `gh run list --repo corejetuo924762/dshgo-mod --commit <SHA>`.
- **commit SHA**: `headSha`, all 40 characters; a short hash is fine in prose, never in the ledger.
- **event**: `pull_request`, `push` or `workflow_dispatch`, matching the run's `event` field.
- **job name**: the name on the run page (`CI OK`, `Flutter 0`, `Dart packages`, `release`), not the YAML job id.
- **conclusion**: `success` / `failure` / `cancelled` / `skipped`; a `skipped` cell must say why that skip is legitimate (its paths did not match).

One run can support several rows, one per job, but a row never mixes two runs. A `pull_request` row cannot serve as a main baseline, and the other way round.

## Where the data comes from

1. The whole run: `gh run view <run id> --repo corejetuo924762/dshgo-mod --json headSha,event,conclusion,jobs`.
2. Main's full runs: `gh run list --repo corejetuo924762/dshgo-mod --branch main --event push --workflow ci.yml --limit 10`.
3. A pull request's runs: `gh run list --repo corejetuo924762/dshgo-mod --event pull_request --limit 20`, matched by `headSha` to the PR's last commit.
4. Release runs: `gh run list --repo corejetuo924762/dshgo-mod --event workflow_dispatch --workflow release-apk.yml`.
5. The draft's URL and assets: `gh release view <tag> --repo corejetuo924762/dshgo-mod --json url,isDraft,assets`.
6. Raw output (the `apksigner` text, the `sha256sum` lines after `gh release download`) goes into the matching subsection, not into a one-line conclusion.

`main` is `strict: true`, so any merge in between invalidates the previous baseline: take a main full-run baseline before opening each group's PR, then that group's PR `CI OK`. Reversing the order shows up in the ledger itself, because the baseline SHA would be newer than the PR's branch point.

## Ledger 1: each group's green main baseline

Criterion: a `CI` run on a `push` to `main` with `CI OK` at `success`, taken at a commit that is an ancestor of that group's PR branch point.

| Group | Content | run id | commit SHA | event | job name | conclusion |
|---|---|---|---|---|---|---|
| Group | Content | run id | commit SHA | event | job name | conclusion |
|---|---|---|---|---|---|---|
| 1 | #38 test gate + #39 artifact boundary | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |
| 2 | #40 release job | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |
| 3 | #41 assets and one-line routing | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |
| 4 | #42 evidence and contract closure | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |

> Where this comes from (2026-11-30): `CI OK` at `48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4` on `main` came from `workflow_dispatch` run 46398930560 (all 14 jobs `success`); `main` has not moved since, so the integration branch's baseline is that commit. All four groups share it because every ticket merged into **one integration branch** in a single pass. #39's cleanup ran after that SHA, which does not affect the baseline.

When a group holds two tickets merged separately, each needs its own baseline; one main run can serve several groups as long as its SHA predates every branch point it serves.

## Ledger 2: each group's PR CI OK

Criterion: the `pull_request` run on that PR's last commit, with `CI OK` at `success`; a skipped job is legitimate only when its paths did not match.

| Group | PR | run id | commit SHA | event | job name | conclusion |
|---|---|---|---|---|---|---|
| 1 | [#44](https://github.com/corejetuo924762/dshgo-mod/pull/44) | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |
| 2 | same | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |
| 3 | same | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |
| 4 | same | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |

> Where this comes from (updated 2026-12-03): the five tickets merged into the integration branch `ci/cicd-spec-37` and are reviewed once through internal PR [#44](https://github.com/corejetuo924762/dshgo-mod/pull/44); there was no per-group PR. The table cites the `pull_request` run 47058185006 at that PR's last commit `cc7fa2b2a4`: attempt 1, all 14 jobs `success`, `CI OK` `success`, 0 artifacts; in the same commit's `Release APK` run 47058185282 both `runtime / build` and `build` are `success` and the `release` job is `skipped` by design. Earlier all-green `pull_request` runs on the same PR: 47028258297 (`85128878`, attempt 2) and 46422695000 (`36b6286378`, attempt 1), same criterion.
>
> **The bundle path has now run for real**: `Test this shard's bundles` on Flutter 0/1/2 took 41 / 48 / 44 bundles (133 together) and 8 / 6 / 9 files on their own (23 together), matching the 133 bundles and 23 solo files measured in #34. The latest run 47058185006 (`cc7fa2b2a4`) read `Flutter 0: 351 s total, 351 s in the bundles, 0 s alone`, `Flutter 1: 277 s total, 277 s in the bundles, 0 s alone`, `Flutter 2: 280 s total, 280 s in the bundles, 0 s alone`; earlier runs 47028258297 (`85128878`) read 328 / 272 / 315 s and 46422695000 (`36b6286378`) 342 / 285 / 417 s, all inside a 4.5-7 minute band.
>
> History: `workflow_dispatch` run 46413656128 (`f15a271b26`) was all 14 jobs green with 0 artifacts, as the file-by-file control; earlier, run 46407775560 attempt 1 went red on `Android compile check` with `repo.maven.apache.org` answering **HTTP 429** (upstream rate limiting; the same job is `success` in the `main` control run 46398930560), green after a re-run.
>
> **The deliberate-failure demonstration has now run**: temporary commit `445b1030f6` put a pair of files in `app/test/zzdemo/` -- `a_writes_test.dart` sets `demoWrites` to 1 inside the bundle, `b_reads_test.dart` asserts it is 0. Run **47053459840** (`pull_request`, `445b1030f6`) had `Flutter 2` at **failure**: `b_reads_test.dart` failed in its bundle (`Expected: <0> / Actual: <1>`), passed alone (`1 test passed`), and the log printed `::warning::These passed alone and failed in a bundle; list them in app/test/bundle_solo.txt: test/zzdemo/b_reads_test.dart` and then `::error::These passed alone and failed in a bundle, and app/test/bundle_solo.txt does not list them: test/zzdemo/b_reads_test.dart`, ending with `exit 1`; `CI OK` was **failure** in the same run. The timing annotation read `Flutter 2: 306 s total, 301 s in the bundles, 5 s alone`. Revert commit `bf709e3bf6` then removed the demonstration; it is not on the branch.
>
> Back to green after the revert: `pull_request` run **47055134064** at revert commit `bf709e3bf6` had attempt 1 red on `Dart packages` (`test/dsh_go_heartbeat_test.dart`, `Expected: <1000> / Actual: <1002>` on a millisecond assertion, a timing flake unrelated to this change); `gh run rerun --failed` made attempt 2 all 14 jobs `success` with `CI OK` at `success`, the three `Flutter 0/1/2` shards green through the bundle path -- the demonstration files are gone with the revert.


## Ledger 3: the release chain (dispatch, draft, re-check)

Every row comes from the same dispatch: a `workflow_dispatch` run of `release-apk.yml`. The draft, its assets and the signing output all belong to that run's `release` job.

| Item | Content | run id | commit SHA | event | job name | conclusion |
|---|---|---|---|---|---|---|
| dispatch run | The release run as a whole | TBD | TBD | workflow_dispatch | release | TBD |
| admission | release_preflight.py admit passed | TBD | TBD | workflow_dispatch | release | TBD |
| signing | apksigner v1/v2/v3 all true, no CN=Android Debug | TBD | TBD | workflow_dispatch | release | TBD |
| three-layer preflight | bundle / APK / JNI all passed | TBD | TBD | workflow_dispatch | release | TBD |
| three assets | dist/ is exactly APK + SHA256SUMS + update.json | TBD | TBD | workflow_dispatch | release | TBD |
| draft re-check | the draft's assets equal dist/ byte for byte | TBD | TBD | workflow_dispatch | release | TBD |

### The draft

```text
draft URL: TBD
tag: TBD
```

### The three assets and the anonymous re-check

A draft cannot be fetched through an anonymous URL: GitHub serves a draft and its assets only to a token that can read the repository, an unauthenticated request gets 404, and `releases/latest/download/...` never names a draft. So this is recorded in two stages:

1. **Before publish, inside CI**: the `release` job's "Re-download the draft's assets and compare them with dist/" pulls the three files with `gh release download` into a temporary directory, compares each file's SHA-256 and size, then compares the bytes with `diff -r`; it calls only two read operations, `gh release download` and `gh release view`.
2. **After publish, by hand**: only then do anonymous URLs exist; fetch the three assets without credentials and compare them with `dist/`.

| Asset | size (bytes) | SHA-256 | pre-publish re-check | post-publish anonymous check |
|---|---|---|---|---|
| dsh-go-<version>-arm64.apk | TBD | TBD | TBD | TBD |
| SHA256SUMS | TBD | TBD | TBD | TBD |
| update.json | TBD | TBD | TBD | TBD |

The URLs the anonymous check uses (they have content only after publish):

```text
https://api.github.com/repos/corejetuo924762/dshgo-mod/releases/latest
https://github.com/corejetuo924762/dshgo-mod/releases/latest/download/update.json
https://github.com/corejetuo924762/dshgo-mod/releases/latest/download/SHA256SUMS
https://github.com/corejetuo924762/dshgo-mod/releases/latest/download/dsh-go-<version>-arm64.apk
```

### apksigner output

Paste the `apksigner verify -v --min-sdk-version 21 --print-certs` text verbatim, keeping at least the three `Verified using v1/v2/v3 scheme` lines plus the certificate subject and certificate SHA-256 lines.

```text
TBD
```

## Ledger 4: the two on-device paths

After the draft exists and before publish, run both paths on a real device and give each a conclusion; publish needs both. Desktop results do not substitute.

| Path | Starting version | Result | Record (system version / vendor ROM / what the uninstall wiped) |
|---|---|---|---|
| Uninstall and reinstall | TBD | TBD | TBD |
| In-place upgrade | TBD | TBD | TBD |

The pass criteria are in `docs/release.en.md`'s on-device checklist: the reinstall path must show the signature-mismatch hint, lead to an uninstall, and read the new repository's manifest afterwards; the in-place upgrade must change the version name while conversations and settings survive.

## Checks when closing the spec

- [ ] Ledger 1 has all four groups, and every baseline SHA predates that group's PR branch point.
- [ ] Ledger 2 has all four groups, each with `CI OK` at success.
- [ ] Ledger 3 has the dispatch run, the draft URL, the three-asset re-check and the `apksigner` output.
- [ ] Ledger 4 has a conclusion for both paths.
- [ ] `python3 tooling/check_release_contract.py` prints all four criteria PASS (the four #17 criteria), pasted here verbatim.
- [ ] `main`'s protection checked: only `CI OK` required, skips legitimate, no review required, `strict: true`.

## Ledger 5: the actions artifact boundary (#39)

Criterion: a **green** CI run produces no artifact at all; diagnostic artifacts exist only on failed runs, with a 7-day retention.

| Item | run id | commit SHA | event | job name | conclusion |
|---|---|---|---|---|---|
| the green run's artifact list is empty | 46407775560 | c309df69af5619871719a06ea201346f78e81d58 | workflow_dispatch | all 14 jobs | measured: 0 artifacts |
| git hygiene check | 46407775560 | c309df69af5619871719a06ea201346f78e81d58 | workflow_dispatch | Temporary artifacts and baselines | success (the script prints `No problems.`) |
| the first run, before the change, did carry an APK, for contrast | 46386408166 | 95074197b26b19edb868c35f7d94de10ce554795 | workflow_dispatch | Flutter 0 | failure, produced `golden-failures-0` (7 days) |

The "before" and "after" records of the stale-artifact cleanup were kept while the spec ran; the result: 114 entries, 76 deleted, 38 remaining, and every remaining one is a keep, a keep-until-expiry, or belongs to a workflow outside this ticket.
