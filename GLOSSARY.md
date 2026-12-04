# dsh-Go

本项目的交付与测试领域词汇。

## Language

**测试基准**:
作为测试预期输入而版本化的 golden、fixture、oracle 或固定样本。
_Avoid_: 测试垃圾、临时产物

**临时产物**:
由测试或构建运行生成、不作为测试预期输入、仅在限定窗口内保留的输出。
_Avoid_: 测试基准、发布产物

**发布产物**:
随某个可识别的软件版本正式交付的安装包、校验信息及更新元数据。
_Avoid_: 临时产物

**快速门禁**:
变更合并前必须通过的验证集合。
_Avoid_: 全量基线

**全量基线**:
发布前用于确认完整回归覆盖的验证集合。
_Avoid_: 快速门禁

**runtime 源码测试**:
在临时装好的 patched DSH 上跑引擎单元测试，不产出可装包 runtime 的验证。
_Avoid_: runtime 打包、构建 runtime

**runtime 打包**:
由 `runtime/build-runtime.sh` 组装 arm64 运行时并校验其包内容，产出可嵌入 APK 的 bundle 与调试符号。
_Avoid_: runtime 源码测试、runtime 构建

## 官方同步

**官方（上游）**:
本仓库所跟随的原始仓库 `ccch1mneyyy/dsh-Go`，是本仓库的 git 祖先。
_Avoid_: 远端、origin、官方源

**本地分叉**:
本仓库 `corejetuo924762/dshgo-mod`，在官方历史之上叠加本地资产的 git 后代。
_Avoid_: fork、mod 版、改版

**本地资产**:
本地分叉长期保留、官方同步时不被官方版本覆盖的改动，当前只有两块：远程访问替换、本地 CI/CD 收口。
_Avoid_: 自定义修改、私人 patch

**官方同步**:
把官方分叉点之后的提交并入本地分叉、同时让本地资产保持原文的例行操作。
_Avoid_: 更新代码、拉最新、升级

**引擎补丁**:
`runtime/patches/` 下逐个文件打在 DSH npm 包上的 `.diff`，由 `pins.json` 以 before/after SHA256 钉死。
_Avoid_: 修改、hack、本地改动

**补丁重钉**:
官方升 DSH 版本后，重算引擎补丁的 pin，使补丁在新版本上仍能精确套用。
_Avoid_: 重新打补丁、升级补丁、适配补丁

**受保护路径**:
本地资产所在的路径，配置自定义 merge driver，同步冲突时固定取本地版本，并单独产出被覆盖的官方改动清单供人复核。
_Avoid_: 白名单、忽略路径、exclude
