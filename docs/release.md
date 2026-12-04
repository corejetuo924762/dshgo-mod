# 发版与应用内更新

App 以 APK 分发、不上商店，更新靠 App 自己查 GitHub Releases、下载、校验、调系统安装器。本文是发版约定和步骤，以及更新链路的取舍。代码在 `app/lib/update/`（检查、下载、校验）、`app/lib/state/update_state.dart`（状态与节流）、`app/lib/ui/update/`（设置行、弹窗）、`app/android/.../update/`（PackageInstaller 安装）。

> **正式发版前必须先换成固定的发布密钥**（见「签名」）。存在 `app/android/key.properties` 时 release 使用其中的发布密钥；缺少配置时仅为本地构建回落到 debug key，不可用于正式发布。

## 资产约定

每个版本一个 GitHub Release，仓库 `corejetuo924762/dshgo-mod`，必须公开（私有仓库匿名访问一律 404，App 只会显示「暂时检查不了」）。正式发版只产三件套：arm64 APK、`SHA256SUMS`、`update.json`，都挂在同一个 Release 上。

`update.json` 供更新清单回退读取，`SHA256SUMS` 供缺少 GitHub digest 时校验 APK，都由 App 自己用，不要求用户手动下载。GitHub 自动生成的 Source code 压缩包是源码快照，不是安装包，也不算资产。

| 项 | 约定 | 例子 |
|---|---|---|
| 版本名 | `app/pubspec.yaml` 的 `version: X.Y.Z[-pre]`，即 versionName；后面的 `+1` 只是占位 | `1.2.0` |
| 构建号 | Android versionCode，由 `tooling/build-apk.sh` 按构建时间生成，见「构建号」 | `10251234` |
| tag | `v` + 版本名（不带 `+N`） | `v1.2.0`、`v1.3.0-beta.1` |
| APK | `dsh-go-<版本名>-arm64.apk`，只发 arm64；文件名不带 `+N`（GitHub 会改写 `+`） | `dsh-go-1.2.0-arm64.apk` |
| 校验和 | `SHA256SUMS`，`sha256sum` 的标准输出，只列上面那一个 APK | `<hex>  dsh-go-1.2.0-arm64.apk` |
| 清单 | `update.json`（schema 1），App 读它判断最新版 | 见下 |
| 更新说明 | Release 正文（Markdown），App 弹窗里原样渲染 | |

`update.json` 由 `tooling/release_assets.py` 生成，不要手写：

```json
{
  "schema": 1,
  "version": "1.2.0+10251234",
  "tag": "v1.2.0",
  "title": "DSH Go 1.2.0",
  "publishedAt": "2026-11-01T08:00:00Z",
  "notes": "### 中文\n…",
  "page": "https://github.com/corejetuo924762/dshgo-mod/releases/tag/v1.2.0",
  "assets": {
    "arm64": { "name": "dsh-go-1.2.0-arm64.apk", "size": 180107933, "sha256": "…" }
  }
}
```

`assets.*.url` 可省：省略时 App 用 tag 和文件名拼 GitHub 下载地址；`--base-url` 只在自托管时写绝对地址或相对 `update.json` 的地址。正式发版传 `--delta-from 0`，所以清单里没有 `patches`，`SHA256SUMS` 里也只有那一个 APK。增量补丁的格式与 App 端回落规则见 `docs/design/delta-update.md`，补丁能力保留给本地与自托管构建。

版本比较按 semver：预发布版低于正式版（`1.3.0-beta.1 < 1.3.0`），`+N` 只在两边都有时才参与比较（GitHub API 只给 tag，不带 `+N`）。所以 **同一个版本名重新打包不会被当成新版本**，要发就升版本名。

## 构建号

所有 APK，不论开发包还是正式包，一律用 `tooling/build-apk.sh` 出：

```sh
tooling/build-apk.sh                 # release arm64（真机）
tooling/build-apk.sh -f x64          # 本地模拟器验证，不公开发布
tooling/build-apk.sh -f all          # 双架构本地验证；正式发版不用此选项
tooling/build-apk.sh --dry-run -f all   # 只打印要执行的命令
```

脚本把构建时间编成 versionCode，传给 `--build-number`，同时传 `--build-name` 和 `DSH_APP_VERSION`：

```text
versionCode = (年 - 2026) × 10^8 + MMDDhhmm      时钟固定按 UTC+8
2026-10-25 12:34 → 10251234    2027-01-02 03:04 → 101020304    2046-12-31 23:59 → 2012312359
```

- **一条序列**：开发包和正式包按同一个时钟编号，后打的包号一定更大，正式包总能覆盖之前装的开发包。
- **每次都变**：系统和厂商 ROM 常按「包名 + versionCode」决定要不要刷新缓存的图标。号一直不变时，换了图标资源，通知和状态栏也可能一直显示旧的（vivo OriginOS 上出现过）。
- **看得懂**：设置里显示 `1.0.0 (10251234)`，一眼知道是 10 月 25 日 12:34 打的包；`python3 tooling/build_number.py --decode N` 可反查。
- **上限**：Android 限 2,100,000,000，这套编码用到 2046 年底。
- **绕过脚本时**（`flutter run`、IDE）：`build.gradle.kts` 发现 versionCode 还是占位的 `1`，就按同一公式现算。否则装到已有新号的设备上会被当成降级，`flutter run` 会先卸载旧版再装，数据全清。
- 测试：`python3 -m unittest discover -s tooling -p 'test_*.py'`。

## 发版步骤

发布链全部在 GitHub Actions 上走，不在发版机上手工拼 `dist/`。

1. **改版本名**：`app/pubspec.yaml` 的 `version:`，版本名按 semver 升；`+1` 不动。之后打的开发包也带新版本名，不会被提示「更新」到这一版。
   - **同步使用说明**：按本版界面改动更新 `docs/guide/`，把 `docs/guide/README.md` 的 `> dsh-go X.Y.Z` 改成新版本名，`python3 app/tool/guide_sync.py` 重新生成 App 内置技能，`python3 app/tool/guide_sync.py --check` 通过再打包（它核对入口路径、界面文字、页面链接与版本号）。
2. **写更新说明**：在 [docs/changelog.md](changelog.md) 写 `## X.Y.Z · 日期` 一节，下面 `### 中文`、`### English` 两节。Release 正文与 `update.json.notes` 都从这一节取，脚本缺这一节即报错退出；正文与 changelog 该节逐字一致。
3. **dispatch 发布 workflow**：

   ```sh
   gh workflow run release-apk.yml --ref main
   ```

   `version_name` 留空即读 `app/pubspec.yaml`；显式给出时必须与 pubspec 相等。`build` job 先用 `tooling/build-apk.sh --no-companion` 出 arm64 包（运行时要先由 `runtime.yml` 产出 `runtime/out/arm64-v8a/`），只保留 14 天 artifact；`release` job 只在 `workflow_dispatch` 下运行。
4. **准入（admit）**：`release` job 第一步跑 `python3 -I tooling/release_preflight.py admit`，它用 `gh run list --commit <SHA> --branch main --workflow ci.yml --event push` 找到同一个 `headSha`、带 `CI OK` 且 `conclusion=success` 的那次 run；找不到即 fail，不产 Release。一次 run 只对应一个 commit，同一个 SHA 上的 CI 结果就是这份内容的结果。
5. **正式签名**：`release` job 把四条 `ANDROID_*` secret 解码成临时 `key.properties`（`umask 077`，构建后 `if: always()` 删除）；任一 secret 为空即 fail，不回落 debug 签名。构建后 `apksigner verify -v --min-sdk-version 21 --print-certs`：v1、v2、v3 全为 `true`，证书主题不含 `CN=Android Debug`。
6. **三层预检**：`python3 -I tooling/check_runtime_bundle.py arm64`；APK 内 `assets/runtime/manifest.json` 在场；`release_assets.py` 的 `check_abis`（ABI 唯一）与 `check_apk_jni`（R8 未裁掉 JNI）。任一失败即中止且不产 Release。CI 发布包不带伙伴小屋，所以还要断言资产内不出现 `whale-girl.zip`。
7. **生成三件套**：

   ```sh
   python3 tooling/release_assets.py --notes-from-changelog --notes-out "$RUNNER_TEMP/notes.md" --delta-from 0
   ```

   产物在 `dist/`，只有 `dsh-go-<版本名>-arm64.apk`、`SHA256SUMS`、`update.json`。`--delta-from 0` 不联网，也不产 `.dshdelta`；`--notes-out` 把同一份正文写进文件，建 draft 时作为 `--notes-file` 传给 `gh release create`。
8. **建 draft**：`release` job 用 `GITHUB_TOKEN`（`contents: write` 只在该 job）建 `v<版本名>` 的 draft 并上传三件套，不自动 publish。同版本名已有 Release 时 `gh release view` 直接 fail，要发就升版本名。
9. **读取 draft 并比对**：publish 前，`release` job 用带 token 的只读 `gh release download` 把 draft 的三件套拉回本地，与 `dist/` 逐字节比对：名字、大小、SHA-256 都要一致，再用 `diff -r` 比字节。不一致即 fail，draft 留在原处供检查或删除，不公开。匿名回验发生在 publish 之后，属于人工步骤：draft 的资产匿名请求是 404，`releases/latest/download/...` 在 publish 前也不指向这一版，所以 CI 内能证明的是「draft 装的正是 `dist/` 的字节」，公开 URL 要等本人点 publish 后再用不带凭据的请求核对。
10. **真机双路径**：draft 之后在真机上走两条路径，见「真机验证清单」。两条都有结论才进入下一步，并记录系统版本、厂商 ROM 与卸载清空范围。
11. **本人点 publish**：以上全部通过后，由本人在 GitHub 上把 draft 改成正式发布。发布后 Release 不可变：资产不可增改删，tag 不可移动。

运行时的调试原件（`runtime-debug-arm64-v8a`，含 `build-report.json`）按决策另存在仓库外的私有归档里，只增不删，不进公开 Release；CI 的 90 天 artifact 只是过渡副本。

## 回滚点

| 阶段 | 做法 |
|---|---|
| draft 之前 | 什么都不产生：job 失败就重跑，不发任何东西 |
| publish 之前 | 把本次 draft 删除并清 tag，`releases/latest` 回到上一版 |
| publish 之后 | Release 不可变：只能撤回成 draft（`gh release edit v<版本> --repo corejetuo924762/dshgo-mod --draft=true`）或删除并清 tag（`gh release delete v<版本> --repo corejetuo924762/dshgo-mod --cleanup-tag`）；tag 名不可复用，要发同版本必须升版本名 |

## 签名

Android 只接受和已装版本**同一签名**的覆盖安装。`build.gradle.kts` 从 `app/android/key.properties` 读取发布签名；配置缺失时回落到打包机器的 `~/.android/debug.keystore`，仅供本地构建。正式发版必须先配置发布密钥。

做法：生成一把发布密钥，只在发版机器和 GitHub secret 上用，并离线备份（丢了等于以后再也发不了更新，所有用户都得卸载重装）。

```sh
keytool -genkeypair -v -keystore /home/you/keys/dsh-release.jks -keyalg RSA -keysize 4096 -validity 36500 -alias dsh
```

`app/android/key.properties`（**加进 .gitignore，不要提交**）：

```properties
storeFile=/home/you/keys/dsh-release.jks
storePassword=…
keyAlias=dsh
keyPassword=…
```

`app/android/app/build.gradle.kts`：

```kotlin
import java.util.Properties

val keyProps = Properties().apply {
    rootProject.file("key.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}

android {
    signingConfigs {
        create("release") {
            storeFile = keyProps.getProperty("storeFile")?.let { file(it) }
            storePassword = keyProps.getProperty("storePassword")
            keyAlias = keyProps.getProperty("keyAlias")
            keyPassword = keyProps.getProperty("keyPassword")
        }
    }
    buildTypes {
        release {
            signingConfig = signingConfigs.getByName(if (keyProps.isEmpty) "debug" else "release")
        }
    }
}
```

CI 的 `release` job 不解码这份文件：四条 `ANDROID_*` secret（`ANDROID_KEYSTORE_BASE64`、`ANDROID_KEYSTORE_PASSWORD`、`ANDROID_KEY_ALIAS`、`ANDROID_KEY_PASSWORD`）在构建前写成同格式的临时 `key.properties`，构建后删除。本地发版机与 CI 走同一个 Gradle 读取点，没有第二条签名路径。

正式签名的证书 SHA-256 固定为 `BD:5D:29:…:24:10`，发版前用它核对 `apksigner --print-certs` 的输出。

**换钥匙的代价**：已经装了 debug 签名版的人，第一次更新会被系统拒绝。App 会在安装前比对签名，提示「签名不一致，不能直接覆盖」，引导去发布页下载；他们得**卸载旧版再装新版一次**，卸载会清空本地数据（对话、Linux 环境、设置、Keystore 里的 API Key）。之后的更新都正常。已装 1.0.x–1.4.1 的用户属于这一类：旧证书 `14:37:14:…:52:B3` 换成 `BD:5D:29:…:24:10`，只能卸载重装。

想让老用户免卸载，有两条路，各有代价：

| 做法 | 好处 | 代价 |
|---|---|---|
| 把现在那台机器的 `debug.keystore` 当发布密钥长期用 | 老用户无感 | 证书是「Android Debug」，口令是公开的 `android`，安全全靠文件不外泄；以后想换还是要走一次这个流程 |
| APK 签名 v3 密钥轮换（`apksigner rotate` 生成 lineage，用 `apksigner sign --lineage` 重签） | Android 9+ 的老用户直接覆盖更新 | AGP 不直接支持，要在构建后手工重签；Android 8.x（minSdk 26）不认 lineage，仍需重装 |

App 的签名预检认 lineage：新包的签名历史里含已装版本的签名，就当作一致。

## App 怎么更新

```text
启动 6 秒后或从后台返回时（到期才查，设置里可关），也可在 设置 → 关于 → 检查更新 手动刷新
  → 比较可达的官方清单，选版本最新的一个；官方源均不可用时才问公共加速镜像
  → 比已装版本新、且没被「跳过」→ 弹窗：版本、下载大小（有补丁可用时是补丁的大小）、更新说明
  → 立即更新：有补丁就下补丁、用已装 APK 拼出新包，否则下整包；都在 cache/updates/，断点续传，可取消，关掉弹窗也继续
  → SHA-256 校验（不一致删掉、换下一个源从头下）
  → 没有「安装未知应用」权限 → 引导到系统设置，回来自动继续
  → 预检：包名、签名和已装版本一致
  → PackageInstaller 会话安装，系统弹确认框 → App 被替换并退出
```

- **节流**：成功检查后 24 小时内不再自动查；失败后 4 小时内不重试；时钟被往回拨视为到期。手动检查不受限。
- **跳过这个版本**：这个版本不再自动弹，有更新的版本照常提醒；「关于」里显示「已跳过」。手动检查仍会打开弹窗。
- **稍后**：只关弹窗，不跳过版本或关闭自动检查；达到间隔后启动或回到前台会重新联网检查。
- **上次的结果会缓存**：重启后不联网也能看到「新版本」标记；装好新版后自动清掉缓存和残留安装包。
- **导出安装包**：「可以安装」，或签名不一致 / 安装被拦截的失败界面，可以「导出安装包」：把校验过的包复制到 `Download/DSH-Go/`（MediaStore，文件名就是清单里的资产名）。这是给「首次安装被厂商拦、只能自己重签」的人兜底，不是常规更新路径——重签后的包和官方签名不同，App 内更新会一直停在「签名不一致」，以后每版都得手动重签覆盖装。能走 Shizuku / 本机 ADB 就别走这条路。导出只是复制，`cache/updates/` 里的原文件、安装和清理逻辑都不变（提权安装器要求文件直接在 `cache/updates` 下，别把下载目录搬走）。
- **磁盘**：开始下载前要求可用空间 ≥ 安装包 × 2 + 64 MB（下载 + 安装暂存）。走补丁也是这个门槛：补丁拼完就删，峰值仍是安装暂存那一刻。
- 安装用 PackageInstaller 会话（把文件流写进会话），不用 FileProvider，也不需要 `content://`。

### 增量更新

`update.json` 可以带 `patches`，按 flavor 列出从某个旧 APK 到这一版 APK 的补丁。正式发版不产补丁（`--delta-from 0`），这一节保留给本地与自托管构建：

```json
"patches": {
  "arm64": [
    { "from": "<旧 APK 的 SHA-256>", "fromVersion": "1.0.7", "name": "<补丁文件名>", "size": 12345678, "sha256": "<补丁文件的 SHA-256>" }
  ]
}
```

补丁和 APK 放在同一个版本、同样的镜像上，地址照 APK 的推：APK 地址的最后一段换成 `name`，然后是 GitHub 这一版的同名附件经各个镜像。缺字段的补丁条目直接忽略；APK 和补丁的 `name` 会成为下载目录里的文件名，必须是普通文件名（字母或数字开头，只含字母、数字和 `._+-`），否则那一项也忽略。没有 `patches` 的旧清单行为不变。

补丁格式 `DSHDLT01`，整数一律大端：

| 部分 | 内容 |
|---|---|
| 头（80 字节） | 8 字节 `DSHDLT01` · 32 字节旧 APK 的 SHA-256 · 32 字节新 APK 的 SHA-256 · u64 新 APK 长度 |
| `0x01` COPY | u64 旧 APK 里的偏移 · u64 长度：复制旧 APK 的这一段 |
| `0x02` DATA | u64 长度 · 这么多字节：原样写出 |
| `0x00` END | 结束；写出的必须正好是头里的长度，SHA-256 也要对上 |

App 这边（`app/lib/update/delta.dart`、`app/lib/state/update_state.dart`）：

1. **已装 APK 的哈希**：清单里有本机 flavor 的补丁时，才去算 `applicationInfo.sourceDir` 的 SHA-256，在后台 isolate 里算，按 versionCode + 安装时间缓存（`update_installed_sha256`），每个装上的包只算一次。检查要等它算完才算结束，所以弹窗一出来就是对的大小。
2. **用补丁**：某条补丁的 `from` 等于这个哈希 → 下载补丁（续传、换源、超时都和 APK 一样）→ 校验补丁的 SHA-256 → 头里的旧 APK 哈希、新 APK 哈希和长度都要对上 → 从已装 APK 流式拼到整包下载会用的同一个文件（先写 `.part`，对上了才改名）→ 长度和 SHA-256 等于清单里 APK 的 → 删掉补丁，后面的签名预检和 PackageInstaller 安装不变。
3. **回落**：上面任何一步失败 → 不提示，当场改下整包，并记住这一版不再试补丁（`update_patch_failed`）。没有 `from` 对得上的补丁不算失败，直接下整包。取消下载不算失败，下次接着下补丁。
4. **内存**：补丁顺序读、旧 APK 按偏移读，各一个 64 KiB 缓冲，边写边算哈希。180 MB、约 42 万个操作的合成补丁，桌面上（AOT）2.1 秒、常驻内存 8 MB。

补丁不改变信任链：它只是拿到同一个 APK 的另一种办法，最后核对的仍是清单里 APK 的 SHA-256，安装前照旧过签名预检。

## 镜像与回落

源列表集中在 `app/lib/update/update_config.dart`。默认配置只有 GitHub 一条线路：先读 `releases/latest/download/update.json`，不可用时才花 GitHub API 配额；两者都不可用才比较公共加速镜像。下载线路的顺序和校验不变。

| 源 | 用于 | 好处 | 坏处 |
|---|---|---|---|
| GitHub（`releases/latest/download/update.json`；必要时回落 `api.github.com/repos/corejetuo924762/dshgo-mod/releases/latest`） | 元数据 + APK | 不占 API 配额；和 APK 同一个 CDN；API 带 digest，不额外请求校验和 | 国内常慢或不通；API 匿名 60 次/小时/IP，校园网、运营商 NAT 和代理出口下常常已经 403 |
| 公共加速镜像（默认 `ghfast.top`、`gh-proxy.com`） | 元数据 + APK | 零成本，国内大多能用 | 第三方：随时失效、换域名（几个月一换很常见），有的整段网络一律 403（`ghfast.top` 2026-11 起从我们机器出去全是 403，仍留在列表里，被拒只多一次请求）；能看到下载者 IP；大文件可能限速；理论上能篡改内容（见「安全」） |

自托管线路（自有清单与下载站）只能在构建期用 `--dart-define=DSH_UPDATE_MIRROR=https://…` 打开，默认关闭；仓库外的自托管线路不属于本规格范畴。

构建时可以改（`--dart-define`，不用改代码）：

| 变量 | 作用 |
|---|---|
| `DSH_UPDATE_MIRROR=https://…` | 打开一份自托管副本（同样的 `/update.json` + `/download/<版本>/<文件>` 布局）；默认空串 = 不打开 |
| `DSH_UPDATE_FEED=https://…/update.json` | 只换要问的清单；空串 = 不问清单 |
| `DSH_UPDATE_MIRRORS=a,b` | 换掉公共加速镜像列表（前缀 + 完整 GitHub 地址）；空串 = 不用 |
| `DSH_WORKSHOP_ORIGIN=https://…` | 换创意工坊的部署，默认 `https://go.dshtui.com`；空串 = 这个包不带工坊入口 |

公共镜像要定期确认还活着，失效的直接从列表删。

下载的超时策略：连接 15 秒、30 秒没收到数据算断线；同一个地址断线续传最多再试 2 次，连不上或返回错误就换下一个源。补丁和 APK 用同一套。

## 安全

- **SHA-256**：来自元数据（API 的 `digest`、`update.json` 的 `sha256`，都没有时读 `SHA256SUMS`）。缺校验和的版本 App 不装，只给发布页链接。它防的是传输损坏，以及只篡改 APK 的镜像。
- **签名**才是最后一道防线：镜像如果同时篡改清单和 APK，校验和也能对上，但它签不出我们的签名，系统和 App 的预检都会拒绝覆盖安装。所以发布密钥必须固定且保密，绝不能用一把谁都拿得到的钥匙。
- **降级**：系统拒绝 versionCode 更低的包；App 也只在版本更新时提示。正式包要在升完版本名之后、用 `build-apk.sh` 现打，不要拿早先打好的包去发：手机上若装着更晚打的旧版本名开发包，App 会提示更新，系统却会按降级拒装。

## 出问题时 App 的表现

| 情况 | 表现 |
|---|---|
| 还没有 release、仓库私有、限流、断网 | 「关于」里显示「暂时检查不了」；手动检查弹一条提示，不弹错误对话框；自动检查静默 |
| 新版没有本机 flavor 的 APK | 弹窗说明，按钮改为「打开发布页」 |
| 下载断了 | 保留已下载部分，「重试」接着下 |
| 校验不通过 | 删除文件，换源重下；都不通过就报错 |
| 签名不一致 | 安装前拦下，说明要卸载重装，按钮「打开发布页」「导出安装包」 |
| 用户在系统确认框里取消 | 回到「安装包已下载」，可再装 |

## 官方同步与发版前真机验证的先后

同步 PR 由 `.github/workflows/sync-upstream.yml` 每天检查官方主分支后发起（内部维护流程，见 ADR 0002）。

**官方同步合并以 CI 全量门禁（`CI OK`）全绿为准**，真机验证后置到发版前统一执行。`.github/workflows/ci.yml` 每个作业通过、最终 `CI OK` 为绿，同步 PR 才可合并，非全绿不可合并——这与普通 PR 看 `CI OK` 是同一个出口，合并环节不重复卡真机。

同一次同步带进来的 PRoot、直接启动、手机操控、更新安装相关改动，仍要在发版前按下节清单在真机上验一遍；两者是先后关系，不是二选一，依据见 ADR 0003。

**同步流程的失败态**：冲突（`sync_upstream.py` 退出 1）、受保护路径清单非空（退出 3，PR 转为草稿并标红）、引擎补丁层被官方触及（`engine_touch.hit`）三种情况都会让 `Sync Upstream` 工作流以非零退出变红，并在 PR 正文和 `::error::` 里标出原因。

## 真机验证清单（尚未在真机上跑过）

- [ ] 首次安装：「安装未知应用」引导页能打开，授权后回到 App 自动继续安装
- [ ] 同签名覆盖：确认后 App 退出，重开后版本号变化、对话和设置还在，运行时按新版本升级
- [ ] 双路径之一（卸载重装）：装 1.0.x–1.4.1 旧正式版 → 检查更新 → 提示签名不一致并引导卸载 → 卸载重装新包 → 再检查更新读到新仓库清单且判为最新
- [ ] 双路径之二（覆盖升级）：装上一版正式版 → 检查更新 → 下载安装 → 数据与设置保留
- [ ] 签名不同的包：安装前提示「签名不一致」，不出现系统报错
- [ ] 系统确认框按返回：回到「已取消安装」，可以再装
- [ ] 下载中切到后台、断网再恢复、杀进程后重进：都能续传
- [ ] 国产 ROM（vivo / 小米 / 华为）：自带的安装拦截页、「安全安装」流程不会让 App 卡在「安装中」（App 回到前台 3 秒后会自动放开）
- [ ] 公共镜像实测可用；GitHub 不通时能回落

每一条发布与 CI 证据的取数口径和填写位置见 [发布与 CI 证据台账](release-evidence.md)。
