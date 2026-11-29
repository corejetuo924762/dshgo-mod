# bundle 隔离差异实测：差集、覆盖等价与历史样本

- 议题：[corejetuo924762/dshgo-mod#34](https://github.com/corejetuo924762/dshgo-mod/issues/34)
- 事实源：`main@17f5ef53500907dfb3d349767fdd7af9bc6c9df1`（本地与 `origin/main` 一致，无落后提交）
- 观测日：2026-11-29
- 范围：`app/tool/bundle_tests.py` 生成的 bundle 与 `app/test/bundle_solo.txt` 的隔离边界；不改工具、不改 workflow、不改清单。

## 结论

### 1. 覆盖等价成立（三片全量、两个口径一致）

对当前 `main` 离线跑 `bundle_tests.py --shard N/3` 三次，取每个生成 bundle 的成员并集，与逐文件集合比对：

| 口径 | 数值 |
| --- | ---: |
| 逐文件 `find test -name '*_test.dart'` | **1343** |
| bundle 模式覆盖的唯一原文件 | **1343** |
| 缺失（逐文件有、bundle 无） | **0** |
| 多余（bundle 有、不是测试文件） | **0** |
| 跨片重复 | **0** |
| 单包内重复成员 | **0** |

分片构成：`shard 0/3: 41 of 133 bundles, 8 of 23 files on their own`、`shard 1/3: 48 of 133 bundles, 6 of 23 files on their own`、`shard 2/3: 44 of 133 bundles, 9 of 23 files on their own`。合计 **133 包 + 23 单跑 = 156 个启动目标**，原始文件 1343，集合相等。

23 个单跑来自两条规则，互不重叠：显式 `bundle_solo.txt` **11** 条；自动规则（`own_config` 的 `flutter_test_config.dart`、带自有 binding、非 `void main() {`）**12** 条，分别为 `test/chat/artifact_cache_name_test.dart`、`test/chat/artifact_ohos_workspace_materialize_test.dart`、`test/motion/frame_clock_binding_test.dart`、`test/notify/notify_ohos_action_test.dart`、`test/ohos/attachment_files_test.dart`、`test/ohos/linux_environment_page_test.dart`、`test/runtime/phone_callback_bridge_test.dart`、`test/secrets/hosted_storage_recovery_test.dart`、`test/secrets/secure_storage_test.dart`、`test/state/system_actions_state_test.dart`、`test/state/wave7_real_http_cache_test.dart`、`test/update/update_retry_phase_test.dart`。显式清单里的 11 条都确实进了单跑，没有失效条目。

### 2. 当前差集为空：两轮真实 PR bundle 运行无一处隔离差异

在 `main` 之上只加一个触发文件，连开两轮 PR run：

| run | head | 墙钟 | 结论 | 三片通过数 | bundle 内失败 | `::warning` |
| --- | --- | --- | --- | --- | --- | ---: |
| [46254287781](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46254287781) | `3f07a438ac` | 10:50:39Z–11:04:53Z | success | 3496 / 5787 / 5869 | **0** | 未触发 |
| [46255947584](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46255947584) | `e55138b72b` | 11:10:50Z–11:26:15Z | success | 3496 / 5787 / 5869 | **0** | 未触发 |

两轮 `Failed in a bundle, run again alone` 分组为空，`again.txt` 为空，`flutter test` 第一条命令直接 `&& exit` 成功退出；通过/跳过计数逐片完全相同（15152 passed、356 skipped），说明这两轮没有换出任何测试身份。**与现有 `bundle_solo.txt` 求差，差集为空。**

### 3. 历史样本里有隔离差异，但当前不复现

扫描 `ci.yml` 可拉取的 PR run 日志（成功与失败样本），有 3 个 run 在 bundle 内出现失败，其中 2 个属于"bundle 内失败、单跑通过"：

| run | 失败文件 | 所在包 | 独立复跑 | 性质 |
| --- | --- | --- | --- | --- |
| [46226384701](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46226384701)（`a64bafb64`） | `test/chat/phone_skill_composer_test.dart` | `chat_widget_5_test.dart` | 3 passed | **隔离差异**：`A Timer is still pending even after the widget tree was disposed`，timer 来自 `DshConnection._exchange` 的 8 s 交换，属跨文件残留 |
| [46231715750](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46231715750)（`a3ebcff03`） | `test/plugins/native/native_capabilities_test.dart` | `plugins_widget_0_test.dart` | 26 passed | **隔离差异**：`voice.stopped` 事件缺失，断言 412 行只收到 `['voice.speechStart','voice.speechEnd']` |
| [46230019246](https://github.com/corejetuo924762/dshgo-mod/actions/runs/46230019246)（`069fe4ed3`） | `test/shell/shell_golden_test.dart`、`test/remote/remote_golden_test.dart` | `shell_widget_0_test.dart`、`remote_widget_0_test.dart` | 单跑仍 6 failed | **不是隔离差异**：golden 在两处都失败，是该提交自身的问题 |

两个隔离差异文件都不在 `bundle_solo.txt`，且当前 `main` 仍把它们打进 bundle（`plugins_widget_0` 在 shard 1，`chat_widget_5` 在 shard 2），但两轮实测都在包内通过。归因到此为止——**根因未定位**，可核实的事实是：

- `a64bafb64..17f5ef5350` 之间 `app/test/chat`、`app/lib/ui/chat`、`app/test/support` 无提交，`phone_skill_composer_test.dart` 在两次观测中内容相同（最新改动是 `12c3e3c2c3`，已在该 run 之前）。
- `a3ebcff03..17f5ef5350` 之间 `app/test/plugins/native`、`app/lib/plugins/native` 无改动。
- 区间内改变 bundle 组成的是 `17d35e77e7`（分片按伙伴页真实耗时排，改了 `work()`），它会改变包切分与同包邻居。

因此这 2 例只能记为"曾出现、当前不复现"，不能判定为已修复，也不能据此断言清单已完备。

## 对票决的影响

"bundle 内失败、单跑通过的文件必须已在 `bundle_solo.txt`，否则该 shard 判红"这条判定，在**当前差集为空**的前提下可以直接落地，落地后不会因清单缺失而误红。

但失败化把 `::warning` 换成 `::error` 后，两条历史差异一旦在新的 bundle 排布下复发，就会直接把 PR 判红——这正是这条门禁想要的行为，不是误伤。需要同时明确的口径：

1. 判定对象是 `--failed` 生成、且独立复跑通过的文件集合；独立复跑也失败的文件维持现有的红，不算隔离差异。
2. `bundle_solo.txt` 是这类文件的白名单，只有显式清单里的条目算已登记；自动单跑（`flutter_test_config.dart`、自有 binding）不属于隔离差异，不参与判定。
3. 清单补录属于拓扑/实施票（#36）的写入范围，本票只做观测与比对，不动清单。

## 复现命令

```bash
# 覆盖等价：三片反解成员并集，与逐文件集合比对
cd app
for i in 0 1 2; do python3 tool/bundle_tests.py --shard $i/3; done
find test -name '*_test.dart' | sort | wc -l   # 1343
# 差异判定（CI 同一条链）
python3 tool/bundle_tests.py --shard N/3 > "$RUNNER_TEMP/targets.txt"
flutter test --no-pub --concurrency=4 --reporter github \
  --file-reporter "json:$RUNNER_TEMP/bundles.json" $(cat "$RUNNER_TEMP/targets.txt") && exit
python3 tool/bundle_tests.py --failed "$RUNNER_TEMP/bundles.json" > "$RUNNER_TEMP/again.txt"
```

历史样本的原始数据用 `gh run view <id> --log` 与 `gh api .../actions/jobs/<job>/logs` 取得，关键行是 `warning]These passed alone`、`Failed in a bundle, run again alone` 与 `❌ .../_bundles/<包>: <文件>`。

## 本次验证边界

- 两轮 PR run 是本票唯一为此目的触发的运行；探测分支只含一个一次性触发文件，取完即关，未合入 `main`。
- 本机未运行 Flutter：覆盖等价是 `bundle_tests.py` 的实际输出（生成文件反解），不是估算；通过数、失败数与 skip 数全部来自 Actions 日志。
- 历史样本是同一 workflow 的真实 PR run，不是受控对比；没有完整报告的 run 不纳入统计。
- 差异根因未定位；本文只记录可核实的事实与"曾出现、当前不复现"的状态，不推断修复来源。
