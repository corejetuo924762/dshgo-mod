# 官方同步边界：本地只保留远程访问替换与本地 CI/CD 收口

官方 `ccch1mneyyy/dsh-Go` 是本仓库的 git 祖先。本地分叉已领先官方 78 个提交、落后官方 414 个提交，领先部分并不只是远程访问替换：`packages/dsh_remote` 的删除与扫码配对直连之外，还有整套 CI/CD 收口（`.github/` 复合动作与工作流、`docs/agents`）、文档与测试改动。为了让"跟随官方更新"这件事有确定边界，决定把本地资产收窄为**两块**：远程访问替换、本地 CI/CD 收口；其余 App 界面、文档、测试一律以官方版本为准。

判定方法：一个文件是否属于本地资产，看它改的是"远程访问"还是"CI/CD 收口"，改的是别的就归官方。`services/share-worker/`（配对用量白名单）、`packages/dsh_client/` 的配对接口、`app/lib/remote/**` 与配对相关 golden 归远程访问；`.github/**`、`tooling/**` 归 CI/CD 收口。`docs/agents`、`AGENTS.md`、`GLOSSARY.md` 这类流程文档归官方，本地不再保留独立改动。

## Consequences

- 官方在 App 界面或文档上有新改动时，本地直接采用，不再合成。
- 本地 CI/CD 收口与官方 CI 演进的冲突需要每次同步人工复核。
- 引擎层（DSH npm 版本 + 266 个引擎补丁）不随这条边界决定，另行决策。
- 官方仍自带 `packages/dsh_remote`，本地每次同步都要重新确认删除动作仍被保留。
