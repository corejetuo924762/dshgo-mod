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
| 第一组 | #38 测试门禁 + #39 产物边界 | 待填 | 待填 | push | CI OK | 待填 |
| 第二组 | #40 Release job | 待填 | 待填 | push | CI OK | 待填 |
| 第三组 | #41 资产与线路换钉 | 待填 | 待填 | push | CI OK | 待填 |
| 第四组 | #42 证据与契约收口 | 待填 | 待填 | push | CI OK | 待填 |

同一组里若有两张票分别合入，各自都要有基线；同一次 main run 可以同时充当多组基线，只要它的 SHA 早于各组的分支点。

## 台账二：每组 PR 的 CI OK

判据：该组 PR 最后一次提交上的 `pull_request` run，`CI OK` 为 `success`；被跳过的 job 只能是路径未命中的 `skipped`。

| 组 | PR | run id | 提交 SHA | 事件 | job 名 | 结论 |
|---|---|---|---|---|---|---|
| 第一组 | 待填 | 待填 | 待填 | pull_request | CI OK | 待填 |
| 第二组 | 待填 | 待填 | 待填 | pull_request | CI OK | 待填 |
| 第三组 | 待填 | 待填 | 待填 | pull_request | CI OK | 待填 |
| 第四组 | 待填 | 待填 | 待填 | pull_request | CI OK | 待填 |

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
