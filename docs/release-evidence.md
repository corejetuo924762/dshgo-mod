# 发布与 CI 证据台账

这份文档固定「一条证据长什么样、去哪里取、填到哪一格」。规格 #37 的验收只认 GitHub Actions 上的外部可观察结果：本机禁止跑测试套件，任何「本地跑过」都不算证据。

本文件里的表格就是填写模板：拿到一条证据就填一行，还没有的事实一律留 `待填`，不猜、不补。

## 证据格式

每条证据固定五个字段，缺一不可：

```text
run id + 提交 SHA + 事件（pull_request / push / workflow_dispatch）+ job 名 + 结论
```

- **run id**：Actions 运行编号，`gh run list --repo corejetuo924762/dshgo-mod --commit <SHA>` 的第一列。
- **提交 SHA**：`headSha`，取完整 40 位；短哈希只用于正文指路，台账里写全。
- **事件**：`pull_request`、`push` 或 `workflow_dispatch`，与 run 的 `event` 字段一致。
- **job 名**：页面上显示的名字（如 `CI OK`、`Flutter 0`、`Dart packages`、`release`），不是 YAML 里的 job id。
- **结论**：`success` / `failure` / `cancelled` / `skipped`；只写 `skipped` 时要写清为什么合法（路径未命中）。

一条 run 可以支撑多条证据（每个 job 一行），但同一行不能混两个 run。事件是 `pull_request` 的行不能拿来当 main 基线，反之亦然。

## 取数与保存

1. 取一次 run 的全貌：`gh run view <run id> --repo corejetuo924762/dshgo-mod --json headSha,event,conclusion,jobs`。
2. 取 main 上的全量 run：`gh run list --repo corejetuo924762/dshgo-mod --branch main --event push --workflow ci.yml --limit 10`。
3. 取 PR 的 run：`gh run list --repo corejetuo924762/dshgo-mod --event pull_request --limit 20`，按 `headSha` 对上 PR 的最后一次提交。
4. 取发布 run：`gh run list --repo corejetuo924762/dshgo-mod --event workflow_dispatch --workflow release-apk.yml`。
5. 取 draft 地址与资产：`gh release view <tag> --repo corejetuo924762/dshgo-mod --json url,isDraft,assets`。
6. 原始输出（`apksigner` 文本、`gh release download` 后的 `sha256sum` 列表）贴在对应小节里，不要把结论只写成一句话。

`main` 是 `strict: true`，中途任何一次合入都会让前一份基线作废：每组开 PR 之前先取一次 main 全量绿基线，再取该组 PR 的 `CI OK`。顺序写反时台账自己会露馅——基线的 SHA 会比 PR 的分支点还新。

## 台账一：每组 main 全量绿基线

判据：`push` 到 `main` 的 `CI` run，`CI OK` 为 `success`。基线要取在该组 PR 分支点之前的那次提交上。

| 组 | 内容 | run id | 提交 SHA | 事件 | job 名 | 结论 |
|---|---|---|---|---|---|---|
| 组 | 内容 | run id | 提交 SHA | 事件 | job 名 | 结论 |
|---|---|---|---|---|---|---|
| 第一组 | #38 测试门禁 + #39 产物边界 | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |
| 第二组 | #40 Release job | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |
| 第三组 | #41 资产与线路换钉 | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |
| 第四组 | #42 证据与契约收口 | 46398930560 | 48aea9ebc2fb5e85d9a269c7e1cce3e33db0a6b4 | push | CI OK | success |

> 取证说明（2026-11-30）：`main` 上 `48aea9ebc2` 的 `CI OK` 由 `workflow_dispatch` run 46398930560 给出（14 个 job 全 success）；此后 `main` 没有再前进，集成分支的基线始终是它。因为四张票都合在**同一条集成分支**上、一次合并到位，四组共用这一份基线。`#39` 的存量清理在同一 SHA 之后执行，不影响基线成立。

同一组里若有两张票分别合入，各自都要有基线；同一次 main run 可以同时充当多组基线，只要它的 SHA 早于各组的分支点。

## 台账二：每组 PR 的 CI OK

判据：该组 PR 最后一次提交上的 `pull_request` run，`CI OK` 为 `success`；被跳过的 job 只能是路径未命中的 `skipped`。

| 组 | PR | run id | 提交 SHA | 事件 | job 名 | 结论 |
|---|---|---|---|---|---|---|
| 第一组 | [#44](https://github.com/corejetuo924762/dshgo-mod/pull/44) | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |
| 第二组 | 同上 | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |
| 第三组 | 同上 | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |
| 第四组 | 同上 | 47058185006 | cc7fa2b2a42c77536b74354b9e28bc2bc0c56847 | pull_request | CI OK | success |

> 取证说明（2026-12-03 更新）：五张票合在集成分支 `ci/cicd-spec-37` 上，通过内部 PR [#44](https://github.com/corejetuo924762/dshgo-mod/pull/44) 一次性评审，没有逐组开 PR。上表是该 PR 最后一次提交 `cc7fa2b2a4` 上的 `pull_request` run 47058185006：attempt 1，14 个 job 全 `success`，`CI OK` `success`，artifact 0 条；同一提交的 `Release APK` run 47058185282 里 `runtime / build` 与 `build` 均 `success`，`release` job 按设计 `skipped`。此前同一 PR 的 `pull_request` 全绿 run：47028258297（`85128878`，attempt 2）与 46422695000（`36b6286378`，attempt 1），判据一致。
>
> **bundle 分支已实跑**：Flutter 0/1/2 的 `Test this shard's bundles` 三片分别跑 41 / 48 / 44 个 bundle（合计 133），单跑 8 / 6 / 9（合计 23），与 #34 实测的「133 包 + 23 单跑」一致。最近一次 run 47058185006（`cc7fa2b2a4`）的分项计时注解原文：`Flutter 0: 351 s total, 351 s in the bundles, 0 s alone`、`Flutter 1: 277 s total, 277 s in the bundles, 0 s alone`、`Flutter 2: 280 s total, 280 s in the bundles, 0 s alone`；更早的 run 47028258297（`85128878`）为 328 / 272 / 315 s，46422695000（`36b6286378`）为 342 / 285 / 417 s，均在 4.5-7 分钟区间。
>
> 过程记录：`workflow_dispatch` 的 run 46413656128（`f15a271b26`）14 job 全绿、artifact 0 条，作为 main 逐文件路径的对照；更早 run 46407775560 attempt 1 曾红在 `Android compile check`，日志为 `repo.maven.apache.org` 返回 **HTTP 429**（外部限流，同 SHA 的 `main` 对照 run 46398930560 该 job 为 success），重跑后全绿。
>
> **人为失败注入已实跑**：临时提交 `445b1030f6` 在 `app/test/zzdemo/` 放一对文件——`a_writes_test.dart` 在 bundle 内把 `demoWrites` 置 1，`b_reads_test.dart` 断言它为 0。run **47053459840**（`pull_request`，`445b1030f6`）的 `Flutter 2` job 为 **failure**：bundle 内 `b_reads_test.dart` 失败（`Expected: <0> / Actual: <1>`），回退单跑通过（`1 test passed`），日志先打 `::warning::These passed alone and failed in a bundle; list them in app/test/bundle_solo.txt: test/zzdemo/b_reads_test.dart`，随即打 `::error::These passed alone and failed in a bundle, and app/test/bundle_solo.txt does not list them: test/zzdemo/b_reads_test.dart` 并以 `exit 1` 结束；同 run 的 `CI OK` 为 **failure**。分项计时 `Flutter 2: 306 s total, 301 s in the bundles, 5 s alone`。演示随后由 revert 提交 `bf709e3bf6` 撤回，未留在分支上。
>
> 撤回后的回归：revert 提交 `bf709e3bf6` 的 `pull_request` run **47055134064** attempt 1 红在 `Dart packages`（`test/dsh_go_heartbeat_test.dart` 的 `Expected: <1000> / Actual: <1002>` 毫秒断言，时序抖动，与本次改动无关），`gh run rerun --failed` 后 attempt 2 的 14 个 job 全 `success`、`CI OK` 为 `success`，其中 `Flutter 0/1/2` 三片均走 bundle 路径且全绿——演示文件已随撤回消失。


## 台账三：发布链（dispatch → draft → 回验）

每一项都以同一次 dispatch 为准：`release-apk.yml` 的 `workflow_dispatch` run。draft、资产、签名输出都挂在这次 run 的 `release` job 上。

| 项 | 内容 | run id | 提交 SHA | 事件 | job 名 | 结论 |
|---|---|---|---|---|---|---|
| dispatch run | 整次发布运行 | 待填 | 待填 | workflow_dispatch | release | 待填 |
| 准入断言 | release_preflight.py admit 通过 | 待填 | 待填 | workflow_dispatch | release | 待填 |
| 正式签名 | apksigner verify v1/v2/v3 全 true、无 CN=Android Debug | 待填 | 待填 | workflow_dispatch | release | 待填 |
| 三层预检 | bundle / APK / JNI 三步全过 | 待填 | 待填 | workflow_dispatch | release | 待填 |
| 三件套 | dist/ 恰为 APK + SHA256SUMS + update.json | 待填 | 待填 | workflow_dispatch | release | 待填 |
| draft 回验 | draft 资产与 dist/ 逐字节一致 | 待填 | 待填 | workflow_dispatch | release | 待填 |

### draft 地址

```text
draft URL：待填
tag：待填
```

### 三资产匿名回验

draft 本身不能用匿名 URL 取：GitHub 只把 draft 及其资产交给有仓库读权限的 token，未认证请求得到 404，`releases/latest/download/...` 也永远不会指向 draft。所以分两段记录：

1. **publish 前（CI 内）**：`release` job 的「Re-download the draft's assets and compare them with dist/」用 `gh release download` 把 draft 的三件套拉到临时目录，逐文件比对 SHA-256、大小，再 `diff -r` 比对字节；只调 `gh release download` 与 `gh release view` 两个读操作。
2. **publish 后（人工）**：Release 公开后才存在匿名地址，用不带凭据的请求拉三个资产，与 `dist/` 比对。

| 资产 | 大小（字节） | SHA-256 | publish 前回验 | publish 后匿名回验 |
|---|---|---|---|---|
| dsh-go-<版本名>-arm64.apk | 待填 | 待填 | 待填 | 待填 |
| SHA256SUMS | 待填 | 待填 | 待填 | 待填 |
| update.json | 待填 | 待填 | 待填 | 待填 |

匿名回验用的地址（publish 之后才有内容）：

```text
https://api.github.com/repos/corejetuo924762/dshgo-mod/releases/latest
https://github.com/corejetuo924762/dshgo-mod/releases/latest/download/update.json
https://github.com/corejetuo924762/dshgo-mod/releases/latest/download/SHA256SUMS
https://github.com/corejetuo924762/dshgo-mod/releases/latest/download/dsh-go-<版本名>-arm64.apk
```

### apksigner 输出

原样贴 `apksigner verify -v --min-sdk-version 21 --print-certs` 的文本，至少保留 `Verified using v1/v2/v3 scheme` 三行与证书主题、证书 SHA-256 两行。

```text
待填
```

## 台账四：真机双路径

draft 之后、publish 之前，在真机上走两条路径，各写一条结论；两条都有结论才允许 publish。桌面端结果不能替代。

| 路径 | 起始版本 | 结果 | 记录（系统版本 / 厂商 ROM / 卸载清空范围） |
|---|---|---|---|
| 卸载重装 | 待填 | 待填 | 待填 |
| 覆盖升级 | 待填 | 待填 | 待填 |

两条路径的判定标准见 `docs/release.md` 的「真机验证清单」：卸载重装要看到签名不一致提示并引导卸载、重装后能读到新仓库清单；覆盖升级要看到版本号变化且对话与设置保留。

## 规格关闭时的核对

- [ ] 台账一四组齐，每组的基线 SHA 都早于该组 PR 的分支点。
- [ ] 台账二四组齐，每组 `CI OK` 为 success。
- [ ] 台账三的 dispatch run、draft 地址、三资产回验、`apksigner` 输出齐。
- [ ] 台账四两条路径都有结论。
- [ ] `python3 tooling/check_release_contract.py` 输出四条全 PASS（承接 #17 的四条判据），输出原样贴在这里。
- [ ] `main` 保护核对：必过只有 `CI OK`、skipped 合法、未配 review、`strict: true`。

## 台账五：Actions 产物边界（#39）

判据：一次**成功**的 CI run 不产生任何 artifact；诊断产物只出现在失败 run 上，且 retention 为 7 天。

| 项 | run id | 提交 SHA | 事件 | job 名 | 结论 |
|---|---|---|---|---|---|
| 成功 run 的 artifact 列表为空 | 46407775560 | c309df69af5619871719a06ea201346f78e81d58 | workflow_dispatch | 全部 14 个 | 实测 0 条 artifact |
| Git 卫生检查 | 46407775560 | c309df69af5619871719a06ea201346f78e81d58 | workflow_dispatch | Temporary artifacts and baselines | success（脚本输出 `No problems.`） |
| 首次实跑（改动前）确有 APK 产物，用于对照 | 46386408166 | 95074197b26b19edb868c35f7d94de10ce554795 | workflow_dispatch | Flutter 0 | failure，产 `golden-failures-0`（7 天） |

存量清理的「清理前清单 → 清理后核对」两份记录在规格实施过程中保管，结论：114 条 → 删除 76 条 → 剩余 38 条，剩余全部属「保留 / 保留至自然过期 / 本票边界外的其他工作流」三类。
