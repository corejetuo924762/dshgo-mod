# CI/CD 现状清单：产物、工作流与发布契约

## 范围与证据基线

本笔记回答 [#23](https://github.com/corejetuo924762/dshgo-mod/issues/23)，服务于探索地图 [#18](https://github.com/corejetuo924762/dshgo-mod/issues/18)。唯一代码事实源是 [`d6482370cf260e296bf7108832b8055c3d62ae34`](https://github.com/corejetuo924762/dshgo-mod/commit/d6482370cf260e296bf7108832b8055c3d62ae34)（下称“基线”）。路径链接均固定到该提交；行号来自该提交的原始文件。运行与 Actions 产物是会变化的远端状态，快照时间为 **2026-11-28 18:05 +08:00**，不是基线文件中的事实。

- 基线 `.github/workflows/` 恰好有 10 个 YAML 工作流。
- [CI run 46129805267](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267) 是基线 SHA 上的 `workflow_dispatch`，状态 `completed`、结论 `success`，2026-11-28 09:17:55Z 开始，09:45:07Z 结束；总跨度约 27 分钟。13 个实际 job 成功，条件性 `iOS runtime regression` 跳过，`CI OK` 成功。[运行 job 列表](https://api.github.com/repos/corejetuo924762/dshgo-mod/actions/runs/46129805267/jobs)是一手记录。
- 该 run 只上传 3 个 artifact：`dsh-go-arm64-d648…`、65,087,448 bytes，`companion-memory-replay`、151,753 bytes，`companion-engine-replay`、95,723 bytes；三者均未过期。[run artifacts API](https://api.github.com/repos/corejetuo924762/dshgo-mod/actions/runs/46129805267/artifacts)。
- 同次快照中，fork 共有 **22 个未过期 artifact，262,061,374 bytes**，约 249.9 MiB。[仓库 artifacts API](https://api.github.com/repos/corejetuo924762/dshgo-mod/actions/artifacts)。这只是当时存量，不是清理目标或长期容量预算。- 基线工作流没有 Android Release / GitHub Release 发布 job。fork 的 Actions secrets 列表在快照时 `total_count=0`；这只说明仓库级 Actions secrets，不证明组织级 secrets、外部环境或发布机器状态。[仓库 secrets API](https://api.github.com/repos/corejetuo924762/dshgo-mod/actions/secrets)。

## 一、测试基准与临时产物分类

分类依据应是“是否为受审输入或可追溯证据”，不是“图片大不大”或“是不是测试生成”。

| 类别 | 基线中的已证实例 | 处置边界 | 一手证据 |
|---|---|---|---|
| 受版本控制的测试基准 | `app/test/**/goldens/*.png` 在基线由 `git ls-files` 计得 **998** 张。Flutter job 为它们固定 Noto CJK 与 Noto Color Emoji 2.051；`golden-updates` 仅包含改动或新增图片，明确要求审核后替换基线。 | 它们是预期输出，不是“本地测试残留”。更新须经渲染环境一致、差异审核与版本控制；不得以性能或去产物名义删除。 | [`ci.yml` L174-L208](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L174-L208)、[`goldens.yml` L76-L127](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/goldens.yml#L76-L127) |
| 有来源的 fixture / 回放清单 | 例如 `app/test/chat/fixtures/`、`app/test/plugin_config/fixtures/`；companion 使用 15 组 case 清单和带源 SHA-256 的合成模型 fixture，缺失或不匹配即 `NOT_RUN`。 | 是受控测试输入，不是任意旧输出。保留来源、版本和摘要；不能拿被测实现的新输出自动覆盖预期。 | [`memory-replay-cases.json`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/companion/memory-replay-cases.json)、[`memory-model-fixtures.json`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/companion/memory-model-fixtures.json)、[`README-memory-replay.md` L5-L27](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/companion/README-memory-replay.md#L5-L27) |
| 可再生构建输出 | `runtime/.cache/`、`runtime/out*`、`runtime/.work/`、`app/build/`、Gradle 输出、`*.apk`、`*.aab`、`dist/` 均被忽略；基线 tracked `runtime/out/**` 与 `dist/**` 都为 0。 | 默认临时，可由固定源码和工具链重建；不要混入测试基准。候选 Release 资产是另一层受控发布记录，不因可由源码重建而自动删除。 | [`.gitignore` L7-L21、L42-L43](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.gitignore#L7-L43)、[`release_assets.py` L204-L227](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/release_assets.py#L204-L227) |
| 失败诊断证据 | golden 失败 PNG 写入 `app/test/**/failures/`，只在 failure 时以 7 天 artifact 保留；基线 tracked failure PNG 为 0。iOS 的日志、报告、截图也有按 job 的失败或 always 上传。 | 临时但须能定位具体 run / SHA；保留足够诊断窗口。不能用其替换 golden，除非独立审核确认新基准。 | [`.gitignore` L20-L21](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.gitignore#L20-L21)、[`ci.yml` L263-L270](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L263-L270)、[`ios-compile.yml` L518-L526](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ios-compile.yml#L518-L526) |
| 同次运行的回放证据 | runtime 把真实 engine JUnit 以 `companion-engine-replay` 保留 7 天；memory job 下载它并输出 `companion-memory-replay`，两者均 `always()`、7 天。 | 是审计证据而非测试输入基准。artifact 名固定但属于单个 run；消费端必须校验 raw、来源和完成状态。 | [`ci.yml` L389-L407](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L389-L407)、[`ci.yml` L442-L460](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L442-L460)、[`README-memory-replay.md` L37-L55](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/companion/README-memory-replay.md#L37-L55) |
| CI 候选构建 artifact | `dsh-go-arm64-${github.sha}` 保留 7 天；`runtime-arm64-v8a` 14 天；配套 runtime debug 原件与 `build-report.json` 90 天；OHOS AOT 14 天；iOS unsigned IPA 14 天。 | 按“调试候选 / 编译证据 / 调试符号”分层保留，不等同正式 Release。发布时必须绑定同一 SHA、测试结论和正式签名。 | [`ci.yml` L543-L564](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L543-L564)、[`runtime.yml` L41-L69](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/runtime.yml#L41-L69)、[`ohos-compile.yml` L160-L169](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ohos-compile.yml#L160-L169)、[`ios-compile.yml` L548-L560](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ios-compile.yml#L548-L560) |
| 发布文件与更新元数据 | `dist/` 由脚本生成 APK、`SHA256SUMS`、`update.json` 和可选 `.dshdelta`；上传器把清单改写为 R2、GitHub、dl 三种线路版本。 | 是受版本、大小、SHA-256 和签名约束的发布契约，不属于“临时测试残留”。版本目录中的同文件名按不可变资产处理。 | [`release_assets.py` L261-L304](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/release_assets.py#L261-L304)、[`publish-release.sh` L162-L204](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L162-L204) |

补充边界：`app/tool/bundle_tests.py` 在测试时生成 `app/test/_bundles/` 临时入口并明确“Not committed”；PR bundle 失败后会单独复跑失败文件，以单独执行结果为准，然后清理 golden failure PNG 再复跑。临时测试生成物不等于可以跳过的回归。[`bundle_tests.py` L1-L20、L114-L142](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/app/tool/bundle_tests.py#L1-L20)、[`ci.yml` L241-L262](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L241-L262)。

## 二、10 个工作流的职责与入口

| 工作流 | 入口与职责 | fork / 汇总条件 |
|---|---|---|
| [`ci.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L1-L74) | `pull_request` / `push` 到 main、手动 dispatch。`changes` 做路径分类；其余覆盖生成物、Python/tooling/SDK/web、Flutter analyze、三分片 Flutter、三个 Dart packages、runtime/bridge、companion 回放、Android JVM、arm64 APK、启动策略，并按条件调用 iOS regression。 | fork 外部 PR 的 `changes` 不执行，下游因 needs 不运行；静态 YAML 中 `CI OK` 仍可能由 `always()` 执行，且未直接拒绝 `changes == skipped`，实际门禁表现待核。[`pr-gate`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/pr-gate.yml#L1-L8) 在本 fork 又因仓库名条件跳过。PR 跑受影响范围，非 PR（包括手动 dispatch）路径输出强制为 true，iOS regression 仍仅 PR。 |
| [`runtime.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/runtime.yml#L1-L27) | 手动 dispatch；PR 仅当本工作流文件变化。构建、检查 arm64 runtime bundle，上传去 debug 的装包件及原始调试符号。 | 外部 fork PR 的唯一 job 跳过。不是 CI `needs` 链，不能从 CI OK 推断它已运行。 |
| [`goldens.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/goldens.yml#L1-L26) | 仅手动 dispatch，可指定测试路径；固定字体渲染更新、收集改动 golden 和状态说明，保留 7 天。 | 生成待审核更新，不直接 commit / push，不属于 CI OK。测试失败也可能留下更新 artifact，必须读 `STATUS.txt`，不能把 artifact 存在当测试通过。 |
| [`pr-gate.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/pr-gate.yml#L1-L27) | `pull_request_target` 的 opened / reopened；只 checkout 默认分支的 `.github`，以可信代码执行外部 PR 入口策略。 | job 硬编码 `github.repository == 'ccch1mneyyy/dsh-Go'`，在 `corejetuo924762/dshgo-mod` 必跳过。 |
| [`tawcroot-compat.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/tawcroot-compat.yml#L1-L26) | 手动 dispatch；PR 仅在 tawcroot 相关路径变化时触发。验证补丁、双 ABI launcher、Linux host shared-memory probe。 | 外部 fork PR 跳过；不属于 CI OK。 |
| [`ios-compile.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ios-compile.yml#L1-L53) | main / iOS 分支相关路径 push、手动 dispatch、`workflow_call`。完整模式覆盖 phone protocol、模拟器与无签名设备编译、真实 engine/工具/UI/归档检查；regression-only 模式收窄到 engine app 回归。 | 可由 CI 的 `ios-runtime` 调用，但仅 PR 且路径命中；基线手动 CI run 未运行它。独立 push / dispatch 也不汇入 CI OK。 |
| [`ios-guest.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ios-guest.yml#L1-L40) | main / iOS 分支 guest 相关路径 push、手动 dispatch。Linux 路由与所有权检查，macOS 构建 iSH / N-API，在模拟器执行 guest 和审批链。 | 独立专项，不属于 CI OK；不能用 guest 成功代替完整 iOS compile。 |
| [`ios-ui-tour.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ios-ui-tour.yml#L1-L26) | main / `feat/ios-foundation` 的 UI 相关路径 push、手动 dispatch；构建不含 engine 的模拟器 tour，上传截图与视频。 | 视觉观察产物，不是回归断言或发布签名证据，不属于 CI OK。 |
| [`ohos-compile.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ohos-compile.yml#L1-L34) | main / OHOS 分支相关路径 push、手动 dispatch、`workflow_call`。编译到 arm64 `libapp.so` / AOT，不签名完整 HAP。 | `workflow_call` 且传 `source_sha` 时 checkout 硬编码上游 `ccch1mneyyy/dsh-Go`，不是 fork 自身源。独立专项，不属于 CI OK。 |
| [`ohos-release-dispatch.yml`](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ohos-release-dispatch.yml#L1-L18) | Release published 或手动 dispatch；把精确 `github.sha` 派发到私有 OHOS HAP 构建仓库，要求 token。 | job 同样硬编码上游仓库名，在 fork 必跳过；不是 Android Release 工作流，也不属于 CI OK。 |

### CI OK 的实际汇总语义

`ci-ok` `always()`，needs 包含 11 个直接 / 间接节点；失败条件是 `changes` 非 success、任一 need failure / cancelled、memory 被选中时 replay 非 success、PR 选中 iOS 时 iOS 非 success。[`ci.yml` L580-L592](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L580-L592)。

因此：

1. **路径未选中的普通 job 可以 skipped 而 CI OK 通过**；手动 dispatch 则 app/packages/runtime/memory/android 等路径输出为 true。基线 run 的 iOS skipped 不令 CI 失败，因为 iOS 的强制成功条件仅针对 PR。
2. **`memory-replay` 自身是 `always()` 且仅检查 memory 输出**，所以 runtime 失败后的 replay 仍可能启动并产生缺证 / 失败结果；CI OK 另外由 runtime failure 拒绝。下载 engine artifact 的步骤 `continue-on-error: true`，不是“缺 engine 证据也通过”的许可，回放器会把缺失 / 不完整报告记为 `NOT_RUN` 或失败。[`ci.yml` L419-L460](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L419-L460)、[`replay-memory.py` L27-L87](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/companion/replay-memory.py#L27-L87)。
3. Runtime、goldens、独立 iOS guest/UI、OHOS compile、tawcroot 专项均不自动进入这个唯一汇总门禁。是否纳入 branch protection 或 Release 准入仍是后续设计决策，而非当前事实。
4. **外部 fork PR 有静态汇总缺口**：`changes` 因第 28 行条件为 skipped，其他 job 随 needs 跳过，但 `ci-ok` 用 `always()` 启动，其失败表达式没有直接覆盖 `changes == skipped` / `checks == skipped`，所以 YAML 存在“没有实际测试而 CI OK 呈成功”的路径。这里的已证事实是表达式与控制流；是否已在真实外部 PR 或 branch protection 中出现，尚无对应 run 证据。

## 三、runtime / companion 预检的可复用边界

### Android runtime 与 companion pack

`tooling/build-apk.sh` 在 release 模式下，**开始任何 Flutter 构建前**对所有所选 flavor 调用 `check_runtime_bundle.py`。checker 校验 ABI、runtime manifest schema 1/2、归档名称 / 大小 / SHA-256、四个必需 JNI 条目及所有声明 JNI 文件的大小 / SHA-256；它不验证 ELF 语义，也不保证最终 APK 内容。[`build-apk.sh` L159-L180](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/build-apk.sh#L159-L180)、[`check_runtime_bundle.py` L1-L5、L38-L82](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/check_runtime_bundle.py#L1-L82)。

companion pack 的契约是：release 默认需要 `app/assets/companion/whale-girl.zip` 或 `DSH_COMPANION_PACK` 指向的包，缺失即停止，显式 `--no-companion` 才允许不带；place 后构建，release 构建后运行 pack check 和 JNI class check。脚本拒绝遗留 OHOS `pubspec_overrides.yaml`，release 还必须成功构建 tawcroot。[`build-apk.sh` L170-L232](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/build-apk.sh#L170-L232)。

**当前 CI 的重要差异**：`ci.yml` 的 arm64 job 直接运行 `flutter build apk`，注释明确说有意不含 runtime bundle 和 companion pack。它没有调用 `build-apk.sh`，所以上述 runtime / companion / tawcroot 预检不是基线 arm64 CI artifact 的已执行证据。它实际做的是版本号注入、APK 存在性、JNI class、arm64 native library 列表检查与上传。[`ci.yml` L492-L564](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/.github/workflows/ci.yml#L492-L564)。

### companion memory replay

可复用的是证据接口，而不只是命令名：

- 固定 15 个 case 和源 fixture 摘要是启动前门槛，不因执行失败自动重签 fixture。
- Dart / engine 结果读取完整 raw 流；skip、隐藏测试、重复名称、截断和未完成均不算通过。
- 输出目录包含 `results.jsonl`、`summary.json`、`run-inputs.json` 和 raw；最后才原子发布 `execution_complete: true` 的完成记录。
- checkout 身份包含 HEAD、tracked diff 摘要及生产范围未跟踪文件摘要，防止在同一 SHA 上混用脏树结果。
- exit 0 只代表有限离线执行完成，不代表真实模型、真实设备或所有产品语义通过。

证据：[`README-memory-replay.md` L17-L68](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/companion/README-memory-replay.md#L17-L68)。这是一套可保留的“预检 → 执行 → raw → 完成标记”接口；artifact 存在本身不是通过证明。

## 四、可复用发布脚本与更新元数据契约

### `tooling/release_assets.py`：从已构建 APK 到 `dist/`

输入：默认 arm64 APK，或显式 `FLAVOR=PATH`；`--version`、`--notes`、`--out`、`--base-url`、`--delta-from N`。默认从 `app/pubspec.yaml` 取版本名，从 APK manifest 经 aapt2 取 versionCode。[`release_assets.py` L204-L253](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/release_assets.py#L204-L253)。

已证校验与输出：

- 所有 flavor 的 versionName 与 release 名一致、versionCode 一致、非占位值且不超过上限；显式 `+build` 必须一致。
- ZIP native ABI 必须恰好匹配 flavor，且通过 JNI class check。
- 资产命名为 `dsh-go-<version>-<flavor>.apk`，写 `size` / `sha256`，另写 `SHA256SUMS`。
- `update.json` 为 schema 1，含 `version=name+build`、`tag=v<name>`、标题、UTC `publishedAt`、notes、page、assets；可选 `patches.arm64`。
- 默认从最近 3 个上游 Release 取 arm64 旧包，先核旧 `SHA256SUMS`，生成增量，只有小于新 APK 60% 才保留；`--delta-from 0` 可完全离线禁用此段。

证据：[`release_assets.py` L55-L59、L97-L121、L184-L201、L261-L304](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/release_assets.py#L184-L201)。

**未包含的保证**：脚本不验证 Android 正式签名或证书连续性，不核对 CI run，也不从 Actions artifact 自动选择同 SHA 构建。`docs/release.md` 把 apksigner v1/v2/v3、非 debug 证书和证书连续性作为生成 `dist/` 前的独立人工步骤。[`docs/release.md` L92-L104](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/docs/release.md#L92-L104)。Gradle 在没有 `key.properties` 时会让 release 回落 debug 签名，因此后续 Release 自动化必须显式 fail closed，不能仅看 build 成功。[`build.gradle.kts` L143-L167](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/app/android/app/build.gradle.kts#L143-L167)。

**fork 移植点**：`REPO` 和增量旧版来源硬编码为 `ccch1mneyyy/dsh-go`，不是当前 fork；复用时必须参数化仓库 / 更新源，且明确是否沿用上游旧版作为 delta base。[`release_assets.py` L40-L48、L132-L165](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/tooling/release_assets.py#L132-L165)。

### `publish-release.sh`：跨线路验证后切换 latest

输入是 `release_assets.py` 的 `dist/`，要求 `update.json`、`SHA256SUMS` 和 arm64 资产。脚本先交叉核对：清单中每个 APK / patch 的名称、大小、SHA-256 必须与 `SHA256SUMS` 和本地文件一致；文件名禁止路径穿越。[`publish-release.sh` L162-L204](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L162-L204)。

可复用事务顺序：

1. 预检所有启用的线路和工具。密钥从文件读取；`--skip-verify` 必须搭配 `--no-latest`。[`publish-release.sh` L68-L160](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L68-L160)。
2. 从 changelog 同一版本提取 `### 中文` 与 `### English`，生成 R2、GitHub、dl 各自的清单：R2 使用 `/beta/<version>/` URL 和 `routes`；GitHub 删除 asset URL 让 App 按 tag / 文件名派生；dl 使用绝对下载 URL。patch 不带独立 URL，与 APK 同目录。[`publish-release.sh` L224-L298](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L224-L298)。
3. 上传 R2、可选 dl / 香港桶、可选 GitHub draft。版本目录同文件大小不同即停止；已发布 GitHub 文件还要核对 digest，不能用同版本覆盖不同二进制。[`publish-release.sh` L312-L478](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L312-L478)。
4. 每条启用线路下载回来，核对完整大小和 SHA-256；然后才发布 GitHub draft、写版本清单及 latest 清单，并检查页面和更新入口。[`publish-release.sh` L480-L582](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L480-L582)。
5. 版本名含 `-` 时 GitHub 标 prerelease，dl 根 `update.json` 不切换；`--no-latest` 只上传和验证，不切换最新版。[`publish-release.sh` L198-L204、L443-L450、L552-L559](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L552-L559)。

**fork / Android-only 移植点**：GitHub `REPO` 同样硬编码上游；R2、dl、CN 与 changelog 中英文段落是现脚本必须满足或显式关闭 / 改造的外围契约。若 #18 首个范围只交付 GitHub Releases Android arm64，不能无意中把上游 R2 / dl / 香港桶当 fork 已配置的发布线路。[`publish-release.sh` L34-L63、L108-L121](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/scripts/publish-release.sh#L108-L121)。

### App 消费端：schema 1 的真实约束

`app/lib/update/release.dart` 是消费端一手实现：

- 只接受 schema <= 1；`version` 必须可解析，`tag` 缺省为 `v<version-name>`。
- assets 仅识别 `arm64` / `x64`，文件名限制为普通文件名；`url` 可省略并按 GitHub tag / name 派生，也可相对清单 URL 解析。
- `size` / `sha256` 在模型中可空，下载信任链可由 GitHub digest 或 `SHA256SUMS` 补齐；当前生成器会主动写齐这些字段，应保留这一强约束。
- patch 必须至少有有效 `from` 旧 APK SHA-256、`name`、`size`、`sha256`；`fromVersion` 仅说明，不参与选择。
- `notesByLocale` 是发布器增强字段；`routes` 是页面 / Worker 的线路元数据，不是 `ReleaseInfo` 的核心解析字段。

证据：[`release.dart` L25-L48、L51-L97、L160-L180、L234-L283](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/app/lib/update/release.dart#L234-L283)。

**消费端也有上游硬编码**：App 的 `updateRepo = 'ccch1mneyyy/dsh-go'`，GitHub latest / tag asset URL 都由它派生，另有 `go.dshtui.com` 与 `dl.dshtui.com` 更新源；[`update_config.dart` L19-L44](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/app/lib/update/update_config.dart#L19-L44)。Worker 从 `beta/update.json` 只接受带合法版本、普通文件名、有限 size 和 64 hex SHA-256 的 arm64 build，`notesByLocale` 回退到 `notes`，`routes` 经 allowlist 解析且 `global` 隐含存在；[`beta.ts` L102-L147](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/src/beta.ts#L102-L147)、[`routes.ts` L50-L79](https://github.com/corejetuo924762/dshgo-mod/blob/d6482370cf260e296bf7108832b8055c3d62ae34/services/share-worker/src/routes.ts#L50-L79)。因此复用发布脚本不能只改 producer，还要在实施规格中同步决定 App / Worker 的更新源，避免发布位置与消费位置分离。

## 五、已证结论与未决问题

### 已证结论

1. **基线 CI 是可运行的全量手动入口，不是完整发布链。** run 46129805267 成功并产出 APK 与两份 companion 证据；iOS 条件回归未运行，独立 runtime / OHOS / iOS 专项也未被这一 run 覆盖。
2. **998 张 golden 与有来源 fixture 必须保留为测试基准。** 当前 Git 忽略规则已经把失败图、构建目录、runtime 输出、`dist/` 与临时 bundle 区分开；没有证据支持“删除 golden 来清理产物”。
3. **`CI OK` 只汇总 `ci.yml` 自己声明的 needs，并按路径允许 skipped。** 它不代表 10 个工作流全通过。fork 的 PR Gate 与 OHOS release dispatch 因上游仓库名条件而不生效，OHOS `workflow_call` 还会 checkout 上游。
4. **可复用发布构建块已经存在，但当前 Android CI 绕过了完整 `build-apk.sh` 预检。** 后续可把 runtime checker、companion pack 检查、release asset 生成和清单消费端作为接口复用，不能把现有 7 天 CI APK 直接视作正式签名 Release。
5. **发布器已有“本地摘要交叉核对 → 多线路回下载验证 → latest 切换”的可靠顺序。** 但仓库、线路、secret、changelog 和旧版 delta 来源均有上游假设，需要实施票明确参数化与裁剪，而不是原样在 fork 执行。

### 未决问题

1. PR 快速层与 main 全量层的目标时长、样本数和 bundle 隔离清单，需由测试实测票给出；本笔记不根据单次约 27 分钟 run 推断稳定预算。
2. 22 个现存 artifact 的保留 / 删除策略、各专项证据的必要保留期及 Release 资产长期归档位置，尚未由本研究证明或修改。
3. `CI OK` 是否继续作为唯一 branch-protection check，哪些平台专项应在哪些路径 / 分支 / Release 条件下强制纳入，需在实施规格中明确；不能靠把独立工作流名字放进文档就形成门禁。
4. Android Release 如何注入正式签名、如何 fail closed、如何验证证书连续性，以及如何绑定“同一 SHA 的全量 CI 结论 + 对应 APK”尚无自动化实现。
5. `release_assets.py` 的 `REPO` / delta 旧版来源、`publish-release.sh` 的 GitHub / R2 / dl / CN 线路和更新 URL，以及 App / Worker 消费端的上游仓库与镜像地址应怎样参数化，哪些用于 fork 首发，尚待发布票决定。
6. runtime debug 90 天 artifact 是否对外提供、iOS / OHOS / x64 是否进入正式发布，仍属地图已列出的后续范围。
7. 本研究未重跑 Flutter、构建 APK、执行发布 dry-run 或创建 Release。十份 YAML 均通过本地解析，两个 shell 脚本通过 `bash -n`；按 CI discovery 方式运行的 6 项 runtime/companion 预检测试通过。`test_release_assets.py` 在本机 Python 3.14 下 20 项中 17 项通过、3 项失败：临时 `gh` fixture 未按测试预期接管调用，观察到真实上游 tag / APK，导致旧版列表、下载字节和损坏摘要用例失败。这属于本次测试环境结果，不能写成发布脚本单测全绿；基线 CI 的 Python tooling job 成功是独立既有证据。研究结论来自固定提交的源文件、测试契约和基线 run，不冒充新的端到端发布验证。
