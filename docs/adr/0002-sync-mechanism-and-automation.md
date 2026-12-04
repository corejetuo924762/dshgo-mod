# 官方同步用 merge 保留真实历史，自动化作为内部维护例外

官方同步采用 `git merge` 把官方 main 并入本地分支，不用 rebase、不抽 overlay：本地与官方有真实共同祖先，合并后可追溯、可整体 revert，本地资产不必反复重放。为让"本地资产永不被官方覆盖"不是只靠人盯，受保护路径（`app/lib/remote/**`、`app/lib/ui/remote/**`、`packages/dsh_client/` 的配对接口、`services/share-worker/` 用量白名单、配对相关 golden）配自定义 merge driver 兜底。

关键约束：git 没有内置 `ours` 驱动，且**快进合并根本不会调用任何 merge driver**。所以同步一律 `--no-ff`，否则 driver 等于没配。

自动化形态破例：`AGENTS.md` 现行条款禁止替用户创建 PR、禁止合并外部 PR，本决策把"定时把官方 main 合进本地并发起同步 PR"定性为**内部维护流程例外**，据此在 `AGENTS.md` 增补例外条款。此类 PR 由仓库自身的 GitHub Actions 发起，不是外部贡献，不改变"不接受外部 PR"的立场。又因 `GITHUB_TOKEN` 创建的 PR 不会触发后续 workflow，该流程需配 PAT 或 GitHub App 令牌，否则同步 PR 上的 CI 根本不会跑。

## Consequences

- 每次同步都会产生一个 `--no-ff` 合并提交，回滚以单提交为单位。
- merge driver 取本地时是**静默**丢弃官方改动，必须额外产出"官方在受保护路径上的改动清单"，否则会无声丢掉官方修复。
- `AGENTS.md` 与 `pr-gate.yml` 的对外政策不变，例外仅限该内部流程。
- 引擎层不随本条自动化：DSH 版本跟官方仓库所钉的版本，补丁重钉另行决策。
