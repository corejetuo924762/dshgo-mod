# fork 长期跟随上游 + 永久保留本地子系统：机制、边界与引擎补丁重钉

调研时间 2026-12-04。只采信一手来源（git 官方 Documentation/*.adoc、docs.github.com 原文 md、npm registry 元数据、本仓 `runtime/` 实现），以及本仓已实测事实。查不到的写「未证实」，不做推测。

本仓事实基线（实测）：
- 本仓 `corejetuo924762/dshgo-mod` 是 `ccch1mneyyy/dsh-Go` 的真实 git 后代，merge-base=`3b9fbbbb5953ad1afc383ddec16bd63bc02c3442`，落后官方 main 414 提交、本地领先 78 提交。
- 引擎运行时层：`runtime/build-runtime.sh:45` 用 `DSH_VERSION="${DSH_VERSION:-0.2.2-rc.1}"`；`runtime/build-runtime.sh:12-13` 注释「pinned per DSH version in runtime/patches/pins.json; an unvetted DSH version fails the build」。
- `runtime/patches/pins.json` 共 3480 行、schema 2（`pins.json:2978`），结构为 `patches → DSH version → file → {before, after}: sha256`；`patches` 下恰好 266 个补丁键，其中 `0.2.2-rc.1` 版本键 266 个（即当前全部补丁只钉了 rc.1），另保留 `0.2.1-rc.4` 54 个、`0.2.1-rc.2` 3 个历史片段。
- 目录内 `.diff` 文件数 = 266（与 `pins.json` 补丁键数量一致）。
- `targetSets`（`pins.json:2979`）实测：`android` 229 项、`ohos` 266 项，且 android 是 ohos 的子集（并集=目录全部 266 个 `.diff`）。注：`runtime/patches/TARGETS.md:5` 写的「149 / 181」是 main-dd130b31 时期的历史快照，不是当前值。
- 应用顺序只有一个来源：`series`（每个 `.diff` 一行），`targetSets` 只决定选哪些（`TARGETS.md:24`）。
- npm registry 实测：`@deepseek-ai/dsh` 的 `dist-tags` 为 `next=0.2.2-rc.5`、`latest=0.2.2-rc.5`、`alpha=0.2.3-alpha.3`；即上游引擎已经到 rc.5，本仓仍钉 rc.1。

---

## 1. fork 长期跟随上游、同时永久保留一个本地子系统的可靠做法

**结论**：主流做法确实是「定时把 upstream merge 进 fork 并开 PR」，但它只解决「文本层面的跟随」，对「永久保留本地子系统」不够，对本仓的 `pins.json` 更是结构性失配。真正可靠的是「叠加层 + 明确定义点合并」，而不是在同一条主干里做永久的双向合并。

| 做法 | 一手依据 | 评价 |
|---|---|---|
| 定时 `schedule` 触发，把上游合进 fork 后由 `create-pull-request` 开 PR | create-pull-request 官方 examples「Use case: Create a pull request to update X periodically」明确写「The workflow executes on a schedule and raises a pull request when there are changes」[examples.md](https://github.com/peter-evans/create-pull-request/blob/main/docs/examples.md) | 主流姿势，可落地 |
| 网页/CLI 的 Sync fork | 「If the changes from the upstream repository cause conflicts, GitHub will prompt you to create a pull request to resolve the conflicts」[syncing-a-fork](https://docs.github.com/en/pull-requests/how-tos/work-with-forks/syncing-a-fork) | 有冲突就转人工，不能静默 |
| 「只在明确定义点向下游合并，不习惯性合并」 | git 官方 gitworkflows：「Do not merge to downstream except with a good reason: upstream API changes affect your branch; your branch no longer merges to upstream cleanly」[gitworkflows.adoc](https://github.com/git/git/blob/master/Documentation/gitworkflows.adoc) | 官方不建议高频向下游合并 |

**局限一：语义冲突**。merge 在**分支层**把上游全部提交带进来（gitworkflows：「a merge can carry over the changes from 1, 10, or 1000 commits」）。一旦上游触碰了你「想保留本地版本」的路径，merge 会把上游改动带进来，而本地子系统（本仓是删掉 `packages/dsh_remote` + pairing 直连改造）并不是上游的「同一段文本」，行级三方能合并的只是字节，合不出语义——这正是「语义冲突」。

**局限二：`pins.json` 结构性冲突（本仓最致命处）**。`pins.json` 是**单个 3480 行 JSON**，内容是 266 个补丁 × 版本 × 文件 × `{before, after}` 的字节级哈希。上游任意一个被补丁覆盖的文件字节一变，该文件在**所有**触及它的补丁里的 `before/after` 全部失配。而 `--record` 是整体 `json.dump(..., sort_keys=True)` 重写（`runtime/lib/rtbuild.py:534-538`），所以 git 三方合并会把整个文件判为冲突、无法按补丁粒度自动合并。这不是「能解的文本冲突」，是「哈希树整体失效」。

**更可靠的架构**：把「本地子系统」和「引擎补丁」当作**叠加层**处理——补丁层本来就是叠加层（`runtime/patches/*.diff`），但它的「锁」`pins.json` 必须跟着引擎版本**人工重钉**（见第 4、5 节）。对于纯路径删除类改造（如删 `packages/dsh_remote`），可在 Git 层用「删除 + 保持删除」策略配合第 2 节的 merge driver 兜底，但凡是碰到引擎运行时字节的，都必然落回人工。

---

## 2. git 有没有官方机制「整块路径永远用本地版本」

**结论**：有 `merge` 属性 + 自定义 merge driver 这条官方机制，但它**不是**「永远整块保留」，而且**没有**内置的 `ours` 驱动。常见误解（以为 `merge=ours` 是内置、以为它永远生效）都是错的。

**官方内置驱动只有三种**：`text` / `binary` / `union`（gitattributes「Built-in merge drivers」）。要点原文：
- `text`：常规三方合并，冲突处留 `<<<<<<< ======= >>>>>>>` 标记。
- `binary`：「Keep the version from your branch in the work tree, **but leave the path in the conflicted state** for the user to sort out.」——保留你的版本，但**仍标记为冲突**，不是干净通过。
- `union`：两边行都保留，顺序随机，官方警告「Do not use this if you do not understand the implications」。

**`merge` 属性取值语义**（gitattributes「Performing a three-way merge」）：
- Set（`merge`）→ 用内置三方驱动；Unset（`-merge`）→ 取当前分支版本**并声明冲突**（适合无合并语义的二进制）；String → 用**指定的自定义驱动**。
- 因此「整块永远用本地版本」只能靠 **String + 自定义驱动**，不能靠内置。

**自定义驱动的最小可复制形态**（驱动定义必须在 `.git/config` 或 `.gitconfig`，`gitattributes` 只引用名字）：

```gitattributes
# .gitattributes
runtime/patches/**    merge=ours
packages/dsh_remote/** merge=ours
```

```ini
# .git/config 或 ~/.gitconfig
[merge "ours"]
    name = always keep our version
    driver = true
```

依据：官方规定驱动「is expected to leave the result of the merge in the file named with `%A` by overwriting it, and exit with zero status if it managed to merge them cleanly, or non-zero if there were conflicts」（gitattributes「Defining a custom merge driver」）。`driver = true` 正是利用这一点：`true` 忽略全部参数、退出 0、`%A`（当前版本）原样保留 → 视为干净合并且保留本地。官方给的占位符：`%O` 共同祖先、`%A` 当前、`%B` 对方、`%L` 冲突标记长度、`%P` 结果路径、`%S/%X/%Y` 冲突标签；`merge.*.recursive` 控制「多个共同祖先时内合并用哪个驱动」。

**真实行为与坑（逐条，均有一手依据）**：
1. **无内置 `ours`**：内置只有 `text/binary/union`，`merge=ours` 必须自己定义驱动，否则该名字没有对应 `[merge "ours"]` 时行为未定义/报错。
2. **只在真正需要文件级三方合并时才调用驱动**：gitattributes 明说 `merge` 属性「affects how three versions of a file are merged **when a file-level merge is necessary**」。单侧改动（只有一方改）不进入三方合并，直接采用改动方，驱动不触发。
3. **快进不触发**：git-merge「FAST-FORWARD MERGE」——当前 HEAD 是被合并提交的祖先时，「a new commit is not needed… `HEAD` is updated to point at the named commit, without creating an extra merge commit」。快进时根本不进入合并逻辑，**任何 merge driver 都不会跑**。这是 `merge=ours` 最容易被骗过去的地方：以为「永远保留」，实际快进时上游改动直接进树。
4. **`binary` 不是「静默保留」**：它保留工作树版本但把路径留在 conflicted 状态。
5. **退出码语义**：驱动 exit 0 = 干净解决、非 0 = 冲突；「When the driver crashes… exit with non-zero status that are higher than 128」视为失败而非冲突。
6. **`-X ours` ≠ `-s ours` ≠ `merge=ours` 驱动**：`git merge -X ours`（ort 策略选项）「forces conflicting hunks to be auto-resolved cleanly by favoring 'our' version」，非冲突片段仍采用对方；`git merge -s ours` 是**合并策略**，「does not even look at what the other tree contains at all… discards everything the other tree did」（[merge-strategies.adoc](https://github.com/git/git/blob/master/Documentation/merge-strategies.adoc)）。三者常被混为一谈。

**可作为脚本兜底的官方工具**：
- `git merge-file <current> <base> <other>`：对单文件做三方合并，`--ours/--theirs/--union` 把冲突偏一侧解决、结果写回 `<current>`（[git-merge-file.adoc](https://github.com/git/git/blob/master/Documentation/git-merge-file.adoc)）。
- `git apply --3way` / `git am -3`：补丁不能干净套用时回退三方合并（git-apply：「Attempt 3-way merge if the patch records the identity of blobs… possibly leaving the conflict markers」；git-am `-3/--3way` 同义）。

---

## 3. GitHub Actions 定时合上游 + 自动开 PR，以及「不能自动解决冲突」的处理

**标准姿势**：

| 要点 | 一手原文 | 来源 |
|---|---|---|
| `on.schedule` + cron 定时 | 「Use POSIX cron syntax to schedule workflows… By default, scheduled workflows run in UTC… run on the latest commit on the default branch. The shortest interval you can run scheduled workflows is once every 5 minutes.」 | [actions-scheduled-workflow-example reusable](https://github.com/github/docs/blob/main/data/reusables/repositories/actions-scheduled-workflow-example.md)、[workflow-syntax `on.schedule`](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule) |
| 定时改仓库并开 PR | 「The workflow executes on a schedule and raises a pull request when there are changes」 | [create-pull-request examples](https://github.com/peter-evans/create-pull-request/blob/main/docs/examples.md) |
| create-pull-request 行为 | 「Commit all changes to a new branch, or update an existing pull request branch… Create or update a pull request」 | [create-pull-request README](https://github.com/peter-evans/create-pull-request) |

落地形态（官方示例的组合，非本仓实施代码）：`checkout` fork → 加 `upstream` remote → `git fetch upstream` → `git merge upstream/main`（冲突则本步非零退出）→ `peter-evans/create-pull-request` 建分支开 PR。

**「不能自动解决冲突时要红/要人工」的做法**：
- **让 merge 失败即 job 失败**：`git merge upstream/main` 冲突时以非零退出，shell `set -e` 下 job 直接红；create-pull-request 不会被执行，PR 不产生——天然「红了=要人工」。
- **平台侧的等价行为**：GitHub 原生 Sync fork 在冲突时「prompt you to create a pull request to resolve」；`gh repo sync` 冲突时「can't sync」（[syncing-a-fork](https://docs.github.com/en/pull-requests/how-tos/work-with-forks/syncing-a-fork)）。
- 可让 CI 把「冲突」作为显式失败而不是静默跳过（本仓 `.github/workflows/pr-gate.yml:27-44` 就是同一哲学：宁可红，不要静默 skip）。

**必须知道的坑：用 `GITHUB_TOKEN` 建的 PR 不会触发后续 workflow**。官方原文：「the following workflow uses `GITHUB_TOKEN`… It will not trigger any workflows that run when…」；要触发就用 PAT 或 GitHub App 安装令牌（[trigger-a-workflow](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)）。所以定时 PR 想让它自身跑 CI，需 `secrets.PAT`（create-pull-request README/examples 同样这么建议）。权限上需 `pull-requests: write`（可写 PR）、`contents: write`。

**与本仓政策的冲突点**：`AGENTS.md:41-46` 明令「暂不接受任何外部 PR」「禁止合并任何外部 PR」「禁止替用户创建 PR，除非用户当次明确要求」，`.github/workflows/pr-gate.yml` 自动关闭外部 PR。因此「定时把上游合进来开 PR」若照搬成**对外的**自动 PR，与本仓政策直接冲突；这条自动化只能用于**仓内自己的维护分支/内部流程**，或由维护者在当次会话显式授权。

---

## 4. 为什么 `pins.json` 这种「按版本钉 266 个 diff 的 before/after SHA256」在引擎升版时必然要人工重钉

**结论**：必然要人工重钉/重新校验，引擎版本适配**无法完全自动化**，只能在工具辅助下人工确认。判断依据全部落在实现与文档上。

| 判断依据 | 证据 |
|---|---|
| 哈希是**字节级**、逐文件钉死 | `pins.json:3-9` 等每个条目形如 `"0.2.2-rc.1": { "<file>": { "after": "...", "before": "..." } }`；266 个补丁各钉一套 |
| 上游文件任一字节变化 → `before` 失配即拒绝 | `runtime/lib/rtbuild.py:470-474`：`actual not in states` → `sys.exit("target %s: %s sha256 %s differs from the vetted DSH %s patch chain")`；`:516-518` 单文件 `before != pin["before"]` 亦 `sys.exit` |
| `after` 也必须精确匹配 | `runtime/lib/rtbuild.py:520-522`：`after != pin["after"]` → `sys.exit(... patched sha256 ... != pinned ...)` |
| 未钉版本直接构建失败（设计如此） | `runtime/build-runtime.sh:12-13`「an unvetted DSH version fails the build」 |
| `--record` 只是「记录当前观测值」，不是「自动求正确值」 | `runtime/lib/rtbuild.py:433-439` 文档串：「--record applies the hunks strictly and writes the observed hashes… (use **after reviewing the upstream file and the patch**)」；`TARGETS.md:83`「先审源码/差分并登记 targetSets，再从相应原始版本的前缀运行 `--record`… 不能拿一棵未知修改状态的树作为新基线」 |

**为什么这是「必然人工」而不是「可自动解冲突」**：
1. **失配的性质不是行级冲突，而是整树哈希失效**。一个上游文件字节变化，会让所有触及它的补丁的 `before`（以及下游链的 `after`）全部对不上；`rtbuild.py:445-461` 还要求同文件多补丁的 pins 构成**一条有序哈希链**（`chain[rel][-1] != pin["before"]` 即 `broken patch hash chain`）。升版等于整条链从头算。
2. **「对」没有机器可判定的定义**。`--record` 只会把你喂给它的树的实际哈希写进去；如果喂的是脏树，它照样「记录成功」。所以 `record` 前必须人工审「上游文件改了什么 + 补丁是否仍语义正确」——这是**语义判断**，哈希给不了。
3. **补丁能 apply ≠ 补丁仍正确**。三方合并/模糊匹配可以让 diff 套上，但 `after` 对不上恰恰说明产出字节变了，需要人确认「变的是上游本该变的，还是补丁打歪了」。
4. 本仓现状即是证据：上游引擎到 `0.2.2-rc.5`，本仓只钉到 `0.2.2-rc.1`（npm dist-tags vs `pins.json` 版本键 266 个全在 rc.1）。跨版本适配没被「自动跟随」，正是因为它不能被自动跟随。

---

## 5. 「引擎补丁重钉」业内常见做法

**结论**：两条路都用得上，但不是二选一，而是「自动 rebase 补丁 → 人工审差分 → 在干净前缀上 `--record` 重录 → 跑校验」的闭环。**纯自动生成新 pin 而不审，业内不认**，因为会把错误基线也一并钉死。

| 手段 | 官方能力原文/来源 | 在重钉里的角色 |
|---|---|---|
| `git rebase --onto` 把补丁序列搬到新基线 | 「Transplant a series of commits onto a different starting point」[git-rebase.adoc](https://github.com/git/git/blob/master/Documentation/git-rebase.adoc) | 自动 rebase 补丁（当本地以提交形式维护补丁时） |
| `git am -3` / `git apply --3way` 补丁不干净时三方回退 | git-am `-3`、git-apply `--3way`（见第 2 节引文） | 自动套用 + 冲突处停下 |
| `git range-diff` 审阅新旧补丁系列差异 | 「shows the differences between two versions of a patch series」[git-range-diff.adoc](https://github.com/git/git/blob/master/Documentation/git-range-diff.adoc) | **人工审**：确认 rebase 后每个补丁仍等价 |
| `git rerere` 复用历史冲突解 | 「recording conflicted automerge results and corresponding hand resolve results… applying previously recorded hand resolutions」[git-rerere.adoc](https://github.com/git/git/blob/master/Documentation/git-rerere.adoc) | 降低重复冲突的人工量，但仍需首个人工解 |
| `git quiltimport` 维护 series 顺序 | 「Applies a quilt patchset… preserving the patch boundaries, patch order, and patch descriptions」[git-quiltimport.adoc](https://github.com/git/git/blob/master/Documentation/git-quiltimport.adoc) | 对应本仓 `series` 的顺序语义 |
| 本仓 `--record` 自动重录 pins | `runtime/lib/rtbuild.py:531-539`；前置条件见 `TARGETS.md:83` | 自动生成新 pin，但必须先「干净前缀 + 人工审差分」 |

**给本仓的判断**（对应「266 个 .diff 仍能 apply 且 hash 对得上」）：
1. 机械层可自动化：加 `targetSets` 登记、按 `series` 顺序重放、在全新干净前缀上跑 `--record`、由 `rtbuild.py` 的哈希链与 `after` 校验兜底。
2. 但「apply 成功且 hash 对得上」只证明**字节稳定**，不证明**语义正确**。`rtbuild.py:438-439` 反复强调「after reviewing the upstream file and the patch」——审查是前置条件，不是可选项。
3. 因此正确流程是：`git rebase --onto`（或等价重放）+ `git range-diff` 人工审 → 干净前缀 `--record` → 全量校验。**自动 rebase + 人工审 是主线；自动生成新 pin 是这一主线的末端动作，不能取代人工审**。

---

## 结论：哪些层近乎自动，哪一层注定人工

这套「自动同步官方、只保留远程访问替换」的诉求，**Git 层近乎全自动、CI 层半自动、引擎补丁层注定人工**。Git 层：`schedule` + `create-pull-request` 定时把上游 main 合进 fork 并开 PR，冲突时让 merge 非零退出、job 变红转人工，再用 `merge` 属性/自定义驱动（`driver = true`）为「永久保留」的路径兜底——但要注意 `merge=ours` 无内置、只在真三方合并时触发、快进不触发，所以它只是兜底不是保证；纯路径删除类改造（删 `packages/dsh_remote`、pairing 直连）在 Git 层基本可自动化。CI/校验层：哈希链、`after` 校验、门禁变红都能自动跑，属于「自动发现问题」。**唯独引擎运行时补丁层注定人工**：`pins.json` 的 266 套 `before/after` 是字节级哈希树，上游一升版（现已到 `0.2.2-rc.5`，本仓仍钉 rc.1）整条链失效，`rtbuild.py` 会在 `470-474`/`516-522` 直接拒绝，`--record` 只能记录「你喂给它的树的实测值」而不能判定「值对不对」，所以必须先由人审上游差分与补丁语义、在干净前缀上重录、再由机器校验——这一层的「适配」永远是工具辅助下的人工确认，不存在纯自动版本。

---

## 口径校正（讨论定稿后复核）

本节前述「本仓仍钉 rc.1、上游已到 rc.5」只说明本仓引擎相对 **npm 上的最新发布** 落后，**不等于落后官方仓库**：官方仓库 `ccch1mneyyy/dsh-Go` 的 `runtime/build-runtime.sh` 同样写 `DSH_VERSION="${DSH_VERSION:-0.2.2-rc.1}"`（本地实测 `git show FETCH_HEAD:runtime/build-runtime.sh` 第 45 行）。因此「跟上官方」在引擎层应理解为跟随**官方仓库当前所钉的 DSH 版本**，而不是直接追 npm dist-tags 的 `latest`。官方仓库升版本时本仓落后的问题仍然成立，第 4、5 节的结论不受影响。
