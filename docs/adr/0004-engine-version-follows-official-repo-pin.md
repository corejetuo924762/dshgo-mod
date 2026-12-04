# 引擎 DSH 版本跟随官方仓库所钉版本，而非 npm 最新发布

"跟上官方"在引擎层容易被读成"追 npm 上最新的 `@deepseek-ai/dsh`"，这个读法是错的。官方仓库 `ccch1mneyyy/dsh-Go` 的 `runtime/build-runtime.sh` 同样把 `DSH_VERSION` 默认钉在 `0.2.2-rc.1`，本仓与其一致。npm registry 上的 `dist-tags` 已到 `0.2.2-rc.5`，但那是**上游发布的节奏**，不是官方仓库已经采纳的状态。

因此引擎层的跟随口径是：**官方仓库把 `DSH_VERSION` 钉到哪一版，本仓才跟到哪一版**，并把 266 个引擎补丁按那一版重钉。这一层永远落后于 npm 发布，是设计使然，不是欠债。

## Consequences

- 判断"是否跟上了官方"看的是两个仓库的 `DSH_VERSION` 与 `pins.json` 版本键，不看 npm dist-tags。
- 官方仓库升版时，本仓的 `pins.json` 版本键与补丁必须整链重钉，触发一次人工闭环。
- 不允许为了"用上新版本"而绕过官方仓库的版本钉，那会让补丁链失去可比基线。
