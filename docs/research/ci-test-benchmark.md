# CI 测试基线：bundle、逐文件与分片尾部

- 议题：[corejetuo924762/dshgo-mod#22](https://github.com/corejetuo924762/dshgo-mod/issues/22)
- 事实源：`feat/strip-remote-paired@d6482370cf260e296bf7108832b8055c3d62ae34`
- 调查日：2026-11-28
- 范围：GitHub hosted runner 上的 CI 墙钟时间与测试覆盖；不是应用、手机或引擎性能测量。

## 结论

[CI run 46129805267](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267) 是该 SHA 当前唯一可取得的同提交运行：`workflow_dispatch`、attempt 1、成功，09:17:55Z 至 09:45:07Z，共 **27:12**。Flutter 逐文件最慢片为 **26:58 job / 25:17 测试步骤**，三片测试步骤首尾差 **1:37**，最慢片与较早两片结束时刻相差 **1:51**。

相同 SHA 的 PR、bundle run、第二个 dispatch 或 main run 均不存在；PR 事件的历史 CI run 也为零。因此本次**没有 bundle 对照实测、没有独立编译耗时、没有逐文件耗时分布，也不能给出经验证的加速比例或门禁提升值**。以下优化只是待受控实验检验的候选，不能关闭这些未决决策。

当前可保留的基线是“同一 SHA、相同 runner 条件、完整测试集合、隔离复跑不降级”下的逐文件样本。候选 bundle 必须逐测试与这个样本对齐，不能只比较 job 总时长，也不能删除、跳过慢测试或缩短断言等待来制造收益。

## 已有记录与实现

基线 `docs/` 下没有 bundle 与逐文件耗时、CI 分片均衡或门禁预算的专项研究笔记；`docs/testing/` 的设备/网络实测回答其他问题，未拿来替代本次证据。本文件是该问题的新专项记录。

| 路径 | 已核实的行为 |
| --- | --- |
| `.github/workflows/ci.yml:20-24,149-169` | Flutter 3.47.7；`ubuntu-24.04`；三片、`fail-fast: false`；当前 `timeout-minutes: 40` 是防慢 runner 被杀的容错上限。 |
| `.github/workflows/ci.yml:171-262` | 三片都执行 checkout、Flutter 安装、字体/shell 缓存恢复与安装、`flutter pub get --enforce-lockfile`；测试并发均为 4。 |
| `.github/workflows/ci.yml:245-256` | 仅 PR 执行 bundle；失败时从 JSON 报告生成独立复跑清单，再以独立结果计数。 |
| `.github/workflows/ci.yml:257-262` | dispatch/main 逐文件运行；按排序后 `NR % 3` 分配，避免 `--total-shards` 在每片重复编译。 |
| `app/tool/bundle_tests.py:30-44,85-111` | 按目录与 widget/plain 分包；每包最多 40 文件或估算工作量 150；显式 solo、独立配置/binding 等保持独立。 |
| `app/tool/bundle_tests.py:76-82,124-147` | 工作量是静态估算，不是本次计时；重目标优先放到当前最轻片，每个目标另加固定估算成本 8。 |
| `app/tool/bundle_tests.py:150-195` | 解析失败和迟到错误；进程中断时把未完成及未出现的成员纳入独立复跑；不完整报告或非测试失败直接失败。 |
| `app/test/bundle_solo.txt` | 当前显式列出 11 个独立文件；其他自动独立规则仍生效。 |
| `app/tool/test_bundle_tests.py` | 覆盖分片归属、solo、失败归属、进程中断及不完整报告。 |

静态计划由基线源码实际运行 `plan()` 与同一分配算法得到，未运行 Flutter：共 **1343** 个测试文件；bundle 模式为 **133 包（1320 个成员）+ 23 个独立目标 = 156 个启动目标**。三分片的估算负载为 **3117/3117/3108**，目标数 **49/54/53**，原文件数 **325/496/522**。逐文件模式为 **448/448/447** 个启动目标。估算负载均衡不等于实际耗时均衡，原文件数也不能当执行成本。

## Actions 实测

数据来源为 Actions run、jobs 与原始日志 API，复核命令见末节。时间均为 2026-11-28 UTC；时长按 API 整秒时间戳计算，日志微秒值只用于核对。

三片日志均显示 runner image **20261122.23.1**、Flutter 3.47.7、缓存命中；没有下载字体或 shell。准备是 checkout、Flutter/Node 安装及测试前步骤之和，不含 job 调度等待；`flutter test` 步骤内含编译、进程启动和测试，现有日志无法拆分。

| 分片与日志 | 准备（秒） | 测试步骤 | Job 总时长 | 结果 |
| --- | ---: | ---: | ---: | --- |
| [Flutter 0](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282516) | 82 | 09:19:25–09:43:05，**23:40** | **25:07** | 4896 passed，116 skipped |
| [Flutter 1](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282514) | 96 | 09:19:39–09:44:56，**25:17** | **26:58** | 4856 passed，193 skipped |
| [Flutter 2](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282494) | 85 | 09:19:28–09:43:09，**23:41** | **25:12** | 5399 passed，47 skipped |

原生日志命令为 `flutter test --no-pub --concurrency=4 --reporter github $(find ... | sort | awk 'NR % 3 == N')`；bundle 步骤被跳过。skip 是既有条件性测试，不是本轮删减量，须在对照中保持其名称与原因。

| 其他作业 | 主要步骤实测 | Job 总时长 |
| --- | --- | ---: |
| [Dart packages](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282480) | 准备 1:08；三个包并行 analyze/test 9:05 | 10:15 |
| [Runtime and bridge](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282482) | Unit tests 4:05；media/examples 0:20；guard/native 0:48 | 6:16 |
| [Flutter analyze](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282489) | analyze/l10n 1:12；stage contracts 0:09 | 2:47 |
| [Android JVM](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282502) | JVM test 5:01，明确排除 Flutter Dart 编译 | 7:23 |
| [Android arm64 build](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140932282518) | `Build the arm64 APK` 17:34 | 19:50 |
| [Companion memory offline replay](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46129805267/job/140933784272) | 15 个离线 fixture replay 2:50 | 3:49 |
| Generated/tooling/SDK/web | Python tooling 1:18；market/sites/worker 0:34 | 2:25 |
| Android startup policy | startup-policy 1:56 | 2:16 |

`CI OK` 在最慢 Flutter 片后开始，2 秒完成。当前关键路径是 Flutter 1，不是 Android build。这里只能确认最慢 job 的位置；CPU、I/O、网络或个别测试对时长的贡献尚无剖析证据。APK 构建时长也不是 Flutter 测试编译时长。

### 尾部口径

三片测试步骤持续时间极差为 97 秒；以 09:43:05 最早结束为起点，Flutter 0/2 已完成后，Flutter 1 又运行约 111 秒。这是本次**末片尾部**的可复现口径。它可能包含慢文件、编译/进程调度及 runner 差异，不能直接归责于 `companion_page_test.dart`，也不能据此增加片数或改写权重。

## 证据缺口

1. **同 SHA bundle 缺失。** `GET actions/runs?head_sha=...` 只返回 46129805267；该 run 的 PR 列表为空，CI 的 `event=pull_request` 查询为空。相邻 SHA 的 run 不纳入对照。
2. **重复样本缺失。** 只有一次成功逐文件 run，不能估算波动、p50/p95 或冷/暖缓存影响；当前 cache hit 条件不能保证下一 run 相同。
3. **编译与测试未分离。** `Test every third file` 是聚合墙钟步骤，原始 GitHub reporter 没有完整逐文件起止清单。
4. **覆盖等价尚未动态核验。** 源码和 6 个 `test_bundle_tests.py` 单测支持隔离复跑设计，但不是同 SHA bundle 全量通过，也不证明 bundle 与逐文件测试事件完全相同。
5. **尾部归因与收益缺失。** 没有每目标耗时或尾部活跃目标，不能提出可信的权重、片数或并发调整值。

## 保覆盖的候选杠杆

按“先补观测，再一次改一个变量”的顺序实验；下表不是已测优化。

| 候选 | 保持的覆盖与隔离 | 必须取得的验收证据 |
| --- | --- | --- |
| PR 使用既有 bundle | 全部 1343 个原文件恰好出现一次；保留自动 solo 和显式 solo；bundle 失败按现行规则独立复跑，独立结果裁决 | 三片目标清单、完整 JSON 报告、原文件并集/交集、passed/failed/skipped 名称与原因、复跑清单及独立结果 |
| 用实测目标耗时校准静态权重 | 不改测试本体、不删除慢测试；solo 约束不变 | 先记录逐目标耗时，再离线重放分配；同 SHA 配对实测最慢片与尾部是否改善，报告波动 |
| 调整片数或 `--concurrency` | 测试集合与隔离规则不变；每次只改一个参数 | 每片目标数、运行资源约束、完整结果、最慢片和尾部；不能仅看累计 CPU/分钟 |
| 减少重复准备 | 同一 Flutter/lockfile、字体和 shell 输入；goldens 所需环境不降低 | cache key/hit/miss、下载量、准备分项、失败时诊断仍齐全；先证明准备确为可优化项 |

现有逐文件全量基线继续作为 bundle 的对照和发布准入依据。快速 PR 可采用“受影响范围检查 + 相同提交完整 bundle 回归”的候选结构，但在覆盖等价及重复实测完成前，不能把它定为缩减全量范围的既证方案；main 仍应保留逐文件全量。

## 暂定门禁预算与验收

以下是基于单一样本的**暂定观测预算**，不是服务承诺、优化目标或永久超时上限：

| 门禁 | 当前证据与暂定口径 | 收紧/放宽条件 |
| --- | --- | --- |
| PR 快速反馈 | bundle 时长尚无数据；不设虚构的“10 分钟”目标。先发布逐片 p50/p95、准备和复跑时长，再由 #21 决定预算 | 至少 5 组同 SHA、同 runner image、同缓存条件的逐文件/bundle 配对样本，覆盖等价全通过 |
| Flutter 逐文件全量 | 单片测试步骤当前 23:40–25:17；**暂保留 40 分钟 timeout**，不要将 27:12 总时长直接当每片预算 | 同条件重复样本稳定后按实测分布重审；改分片/并发后重新建立基线 |
| 分片尾部 | 本次 1:51；作为后续对照指标，不设未经样本支持的硬阈值 | 逐目标耗时证明尾部来源，配对 run 验证调整有效且不破坏覆盖 |
| CI 汇总 | 本次 27:12；按关键路径观测，不将并行 job 时长相加 | bundle、Android 构建或准备变化后重算关键路径 |

建议把“同 SHA bundle 与逐文件配对实测、逐目标耗时、尾部归因、至少 5 组样本后的预算决策”作为 #21 的输入；若地图还需单独实验票，可在 `Not yet specified` 增加该项，但本调查不替代也不关闭该决策。

## 可复现实验

### A. 复核本报告

```bash
export SHA=d6482370cf260e296bf7108832b8055c3d62ae34
export RUN=46129805267

gh api "repos/corejetuo924762/dshgo-mod/actions/runs/$RUN" \
  --jq '{event,head_branch,head_sha,run_attempt,conclusion,created_at,run_started_at,updated_at,html_url}'
gh api "repos/corejetuo924762/dshgo-mod/actions/runs/$RUN/jobs?per_page=100" \
  --jq '.jobs[] | {id,name,conclusion,started_at,completed_at,html_url,steps:[.steps[]|{name,started_at,completed_at,conclusion}]}'
gh api "repos/corejetuo924762/dshgo-mod/actions/runs?head_sha=$SHA&per_page=100" \
  --jq '.workflow_runs[] | {id,event,head_sha,conclusion,html_url}'
gh api "repos/corejetuo924762/dshgo-mod/actions/workflows/ci.yml/runs?event=pull_request&per_page=100" \
  --jq '.workflow_runs[] | {id,head_sha,html_url}'

gh run view "$RUN" --log --job 140932282516 > /tmp/flutter-0.log
gh run view "$RUN" --log --job 140932282514 > /tmp/flutter-1.log
gh run view "$RUN" --log --job 140932282494 > /tmp/flutter-2.log

git checkout --detach "$SHA"
cd app
python3 -m unittest tool/test_bundle_tests.py
for shard in 0 1 2; do
  python3 tool/bundle_tests.py --shard "$shard/3" > "/tmp/bundle-targets-$shard.txt"
done
```

### B. 同条件 A/B 测量

在专用实验工作流中固定 `runs-on: ubuntu-24.04`、Flutter 3.47.7、并发 4、字体/shell 和依赖缓存键。输入只切换 `per_file` / `bundle`；复用基线准备步骤，分别执行原逐文件命令和 PR bundle 命令。每个模式至少 5 次，顺序 `A B B A A B B A A B`，记录是否同日及 runner image 是否变化。变化则按 image/cache 分层，不能混成一个均值。

每个 job 输出但不公开上传敏感环境信息：

```json
{
  "schema": 1,
  "sha": "d6482370cf260e296bf7108832b8055c3d62ae34",
  "mode": "per_file 或 bundle",
  "repetition": 1,
  "runner_image": "ImageVersion",
  "flutter_version": "3.47.7",
  "cache": "各依赖/字体/shell 的 hit 或 miss",
  "prepare_seconds": "从 checkout 到 flutter test 前",
  "test_step_seconds": "聚合墙钟",
  "tail_seconds": "本片结束时间减三片最早结束时间",
  "targets_file": "完整目标清单",
  "report_file": "完整 file-reporter JSON",
  "retry_targets_file": "仅 bundle 的独立复跑清单",
  "retry_report_file": "独立复跑 JSON"
}
```

两种模式都使用 `--file-reporter json:$RUNNER_TEMP/<mode>-<shard>.json`；bundle 之后照旧执行 `--failed` 和独立复跑，不能用 `&& exit` 省略报告归档。失败样本保留并标明，不把失败 job 的时长混入成功样本的时长统计。

`flutter test` 若在当前固定版本支持机器可读的逐 suite 时间，则从报告直接汇总；否则在实验分支用一次性 wrapper 记录每个目标进程的单调钟 start/end、exit code 与目标路径，原测试内容不变。进程级“加载/编译+执行”与 JSON `testStart/testDone` 的差值只能作为观测口径，不能把全部差值断言为编译。保存原始数据、汇总脚本版本和命令，确保第三方能重算。

### C. 验收与统计

1. 对 bundle 的 133 个生成文件反解成员，加 23 个 solo；与逐文件 1343 个排序路径完全相等，三片内无重复、跨片无遗漏。
2. 以原文件路径规范化测试身份，比较测试名称、结果及 skip 原因。bundle 内失败且独立通过的项标为隔离差异并进入 solo 候选，不得因独立复跑通过就隐去这一差异。
3. 分别报告每片准备、聚合测试、独立复跑和末片尾部的原始值；按配对顺序比较最慢片，不只报告总 runner 分钟。
4. 至少 5 组成功配对后再报告中位数与范围；样本不足或条件漂移时只报原始数据，不给百分比收益。
5. 预算决策必须同时满足：覆盖等价、失败隔离复跑通过、结果可复现、同条件时长有稳定改善。未满足时保留现状和未决问题。

## 本次验证边界

- 实际读取了 Actions run/jobs/logs 一手数据及基线源码；独立子代理复核的日志计数与主调查一致。
- 本地运行 `python -m unittest discover -s app/tool -p 'test_bundle_tests.py'`：**6/6 通过**。
- 本地实际计算 bundle 与逐文件静态目标，未运行 Flutter、未新建 PR、未触发 workflow、未修改生产测试或 CI 配置。
- GitHub 数据会随新 run 和日志保留期变化；本文数字绑定上述 SHA、run/job ID 与调查日。
