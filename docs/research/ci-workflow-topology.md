# GitHub Actions 复用与汇总能力边界 · 本仓 11 个 CI 入口拓扑

调研日期 2026-11-29。基线 `origin/main` @ `17f5ef5350`（Merge pull request #33 from corejetuo924762/ci/release-apk-workflow）。
证据规则：外部结论一律「URL + 原文关键句」；仓内结论一律「路径:行号」；两者都拿不到的进第五章标「未验证」，不补猜测。

## 范围与证据基线

外部一手来源（`docs.github.com` 与 actions 官方 action 仓库 README）：

| # | 主题 | URL | 备注 |
|---|---|---|---|
| S1 | 可复用工作流 | https://docs.github.com/en/actions/sharing-automations/reusing-workflows | 现重定向到 `/en/actions/how-tos/reuse-automations/reuse-workflows` |
| S2 | 复用配置参考（限制、允许关键词、权限、cache-mode） | https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations | |
| S3 | composite action 教程 | https://docs.github.com/en/actions/sharing-automations/creating-actions/creating-a-composite-action | |
| S4 | action 元数据语法（composite 支持的 keys） | https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax | |
| S5 | contexts 参考（`inputs` / `secrets` 在 composite 的可用性） | https://docs.github.com/en/actions/reference/workflows-and-actions/contexts | |
| S6 | 触发事件：`workflow_run` / `workflow_dispatch` / `workflow_call` | https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows#workflow_run | 现重定向到 `/en/actions/reference/workflows-and-actions/events-that-trigger-workflows` |
| S7 | 必需状态检查的成立条件与排错 | https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks | 任务给的旧地址 `/en/actions/managing-workflow-runs-and-deployments/managing-workflow-runs/requiring-status-checks` 与 `/en/actions/managing-workflow-runs/requiring-status-checks` 现在都返回 404；同内容迁到此处 |
| S8 | 状态检查概念（check vs commit status；pending 是否阻塞） | https://docs.github.com/en/pull-requests/reference/status-checks | |
| S9 | 受保护分支 / 必需检查认可的状态与来源 | https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches | |
| S10 | workflow 语法（`concurrency`、`workflow_dispatch.inputs.type`） | https://docs.github.com/en/actions/using-workflows/workflow-syntax-for-github-actions#concurrency | 现重定向到 `/en/actions/reference/workflows-and-actions/workflow-syntax`；`concurrency` 正文由 reusable 片段拼装，片段原文见 `data/reusables/actions/jobs/section-using-concurrency.md` |
| S11 | artifact 存取教程 | https://docs.github.com/en/actions/using-workflows/storing-workflow-data-as-artifacts | 现重定向到 `/en/actions/tutorials/store-and-share-data` |
| S12 | `upload-artifact` 输入与不可变语义 | https://github.com/actions/upload-artifact#readme | `overwrite` |
| S13 | `download-artifact` 输入与跨 run 限制 | https://github.com/actions/download-artifact#readme | `github-token` + `run-id` |
| S14 | 安全使用（`workflow_run` / `pull_request_target` 风险） | https://docs.github.com/en/actions/reference/security/secure-use | |
| S15 | 依赖缓存与 `cache-mode` | https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching | |

仓内基线：`.github/workflows/` 共 11 个文件、2088 行。

| 文件 | 行数 | 文件 | 行数 |
|---|---|---|---|
| `ci.yml` | 574 | `ohos-compile.yml` | 169 |
| `ios-compile.yml` | 583 | `release-apk.yml` | 138 |
| `ios-guest.yml` | 246 | `goldens.yml` | 127 |
| `ios-ui-tour.yml` | 78 | `runtime.yml` | 69 |
| `pr-gate.yml` | 45 | `tawcroot-compat.yml` | 49 |
| `ohos-release-dispatch.yml` | 23 | | |

本笔记不含任何运行结果：仓内事实全部来自 YAML 文本本身，不含 CI 实测。

---

## 一、GitHub 复用与汇总的一手能力边界

### 1.1 可复用工作流（`on.workflow_call`）

**A1｜可复用的唯一开关是 `on: workflow_call`，文件必须直接位于 `.github/workflows/`。**
原文（S1）：「For a workflow to be reusable, the values for `on` must include `workflow_call`」；「Reusable workflows are YAML-formatted files… you locate reusable workflows in the `.github/workflows` directory of a repository. Subdirectories of the `workflows` directory are not supported.」

**A2｜inputs 只有 boolean/number/string；secrets 可点名或 `inherit`；outputs 必须先把 step 输出抬成 job 输出，再抬到 workflow 输出。**
原文（S1）：「For inputs, the data type of the input value must match the type specified in the called workflow (either boolean, number, or string).」；「Workflows that call reusable workflows in the same organization or enterprise can use the `inherit` keyword to implicitly pass the secrets.」；「The `value` must be set to the value of a job-level output within the called workflow. Step-level outputs must first be mapped to job-level outputs」。
语法（S10）：`on.workflow_call.inputs.<id>.type`「This must be one of: `boolean`, `number`, or `string`.」

**A3｜crets 只传给「直接被调」那一层；链条 A > B > C 中 C 拿不到 A 的 secrets，除非 B 再显式传。**
原文（S1）：「Secrets are only passed to directly called workflow, so in the workflow chain A > B > C, workflow C will only receive secrets from A if they have been passed from A to B, and then from B to C.」

**A4｜权限只降不升；调用 job 不写 `permissions` 时，被调工作流拿的是 `GITHUB_TOKEN` 默认权限，不是 caller 的显式权限。**
原文（S2）：「If `jobs.<job_id>.permissions` is not specified in the calling job, the called workflow will have the default permissions for the `GITHUB_TOKEN`.」；「The `GITHUB_TOKEN` permissions passed from the caller workflow can be only downgraded (not elevated) by the called workflow.」；「`GITHUB_TOKEN` permissions can only be the same or more restrictive in nested workflows.」
配套（S2）：「When a reusable workflow is triggered by a caller workflow, the `github` context is always associated with the caller workflow. The called workflow is automatically granted access to `github.token` and `secrets.GITHUB_TOKEN`.」

**A5｜嵌套上限 10 层（caller + 9 层被调），禁止环；单个 workflow 最多调 50 个不同的可复用工作流；被调工作流内部可以再 `uses` 另一个可复用工作流。**
原文（S1）：「You can connect a maximum of ten levels of workflows - that is, the top-level caller workflow and up to nine levels of reusable workflows.」；「Loops in the workflow tree are not permitted.」；「From within a reusable workflow you can call another reusable workflow.」
原文（S2）：「You can call a maximum of 50 unique reusable workflows from a single workflow file.」

**A6｜`jobs.<job_id>.uses` 是「整 job 替换」而非「插入 steps」：调用 job 只允许 12 个关键词，写不了 `steps` / `runs-on` / `environment`。**
原文（S2）列出 calling job 只允许 `name`、`uses`、`with`、`with.<input_id>`、`secrets`、`secrets.<secret_id>`、`secrets.inherit`、`strategy`、`needs`、`if`、`concurrency`、`permissions`、`cache-mode`；同页另有「Reusable workflows are called directly within a job, and not from within a job step.」
**这是本仓复用路线的分水岭：装 Flutter、装字体这类 step 级重复，`workflow_call` 结构上消不掉。**

**A7｜workflow 级 `env` 不跨调用边界双向传播，`GITHUB_ENV` 也传不回去。**
原文（S2）：「Any environment variables set in an `env` context defined at the workflow level in the caller workflow are not propagated to the called workflow.」；「Similarly, environment variables set in the `env` context, defined in the called workflow, are not accessible in the `env` context of the caller workflow. Instead, you must use outputs of the reusable workflow.」；「You cannot, therefore, use `GITHUB_ENV` to pass values to job steps in the caller workflow.」
替代路径（S2）：「To reuse variables in multiple workflows, set them at the organization, repository, or environment levels and reference them using the `vars` context.」

**A8｜concurrency 不随 call 继承，必须在调用 job 上显式声明，且 group 撞名会互杀。**
原文（S2）：calling job 支持 `jobs.<job_id>.concurrency`；「If you use `jobs.<job_id>.concurrency.cancel-in-progress: true`, do not use the same value for `jobs.<job_id>.concurrency.group` in the called and caller workflows as this will cause the workflow that is already running to be cancelled. A called workflow uses the name of its caller workflow in `${{ github.workflow }}`」。
一手文档只写「calling job 可以声明 `concurrency`」，未写「caller 的 workflow 级 `concurrency` 会传递到被调工作流」——该点见第五章 Q1。

**A9｜cache 访问按 `cache-mode`（read / write / write-only / none）随调用链向下限流，超额请求校验失败、run 不启动。**
原文（S1）：「When a caller workflow calls a reusable workflow, `cache-mode` propagates to the called workflow.」；「If a called workflow declares a `cache-mode` that requests access beyond this explicit limit, the run does not start and GitHub reports a validation error.」

### 1.2 composite action

**B1｜composite 的最小骨架是 `runs.using: composite` + `runs.steps`；顶层可用键只有 name / author / description / inputs / outputs / runs / branding，没有顶层 `env`、`secrets`。**
原文（S4）：`runs.using`「**Required** You must set this value to `composite`.」；`runs.steps`「**Required** The steps that you plan to run in this action. These can be either `run` steps or `uses` steps.」；元数据语法的顶层小节序列为 `name`、`author`、`description`、`inputs`、`outputs`、`runs`、`branding`。
示例（S3）：`runs` 下 `using: "composite"` 加 `steps` 列表，并用 `outputs.<id>.value: ${{ steps.<id>.outputs.x }}` 暴露输出。

**B2｜composite 里能用 `uses`，因此 `actions/cache/restore`、`actions/cache/save`、`upload-artifact` 都能封装进去。**
原文（S4）：`runs.steps[*].uses`「**Optional** Selects an action to run as part of a step in your job.」
配套（S15）：「`ACTIONS_CACHE_MODE` is only set in the environment of JavaScript and Docker container actions. It is not available to `run` steps, including `run` steps in composite actions.」——这句成立的前提正是 composite 里既有 `uses` 步骤也有 `run` 步骤；它同时给出限制：composite 的 `run` 步骤看不到 cache 模式环境变量。本仓字体四步的 cache 用在 `uses` 步骤上，不受此限。

**B3｜composite 步骤支持 `if` 与 `continue-on-error`，粒度是「步骤」而不是整个 action。**
原文（S4）：`runs.steps[*].if`「**Optional** You can use the `if` conditional to prevent a step from running unless a condition is met. You can use any supported context and expression to create a conditional.」；`runs.steps[*].continue-on-error`「**Optional** Prevents the action from failing when a step fails. Set to `true` to allow the action to pass when this step fails.」

**B4｜env 是逐 step 的 map；要改工作流环境得靠 `GITHUB_ENV`。**
原文（S4）：`runs.steps[*].env`「**Optional** Sets a `map` of environment variables for only that step. If you want to modify the environment variable stored in the workflow, use `echo "{name}={value}" >> $GITHUB_ENV` in a composite step.」

**B5｜crets 在 composite 里不可见，只能由调用方当 input 显式传。**
原文（S5）：「The `secrets` context contains the names and values of secrets that are available to a workflow run. The `secrets` context is not available for composite actions due to security reasons. If you want to pass a secret to a composite action, you need to do it explicitly as an input.」

**B6｜composite 不会自动拿到 `INPUT_<NAME>` 环境变量，要读 `inputs` context。**
原文（S4）：「If the action is written using a composite, then it will not automatically get `INPUT_<VARIABLE_NAME>`. With composite actions you can use the `inputs` context to access action inputs.」
（对照 S3 教程示例仍在用 `INPUT_WHO_TO_GREET: ${{ inputs.who-to-greet }}` 手动映射。）

### 1.3 `workflow_run`

**C1｜`workflow_run` 起的工作流是特权的：能拿到 secrets 和写 token，即使上游故意没给权限。**
原文（S6）：「The workflow started by the `workflow_run` event is able to access secrets and write tokens, even if the previous workflow was not.」
风险原文（S14）：「The `pull_request_target` and `workflow_run` workflow triggers, when used with the checkout of an untrusted pull request, expose the repository to security compromises. These workflows are privileged」；S6 内嵌警告：「Running untrusted code on the `workflow_run` trigger may lead to security vulnerabilities. These vulnerabilities include cache poisoning and granting unintended access to write privileges or secrets.」

**C2｜它跑在默认分支上，不是 PR 头上：`GITHUB_SHA` = default branch 最后一次提交。这一条直接判死「用 `workflow_run` 给 PR 头 SHA 补必需检查」。**
原文（S6）：表格 `GITHUB_SHA` =「Last commit on default branch」，`GITHUB_REF` =「Default branch」；「This event will only trigger a workflow run if the workflow file exists on the default branch.」

**C3｜最多串三层；多个上游只要任一个完成就触发；不管上游结论如何都会触发。**
原文（S6）：「You can not use `workflow_run` to chain together more than three levels of workflows.」；「If you specify multiple `workflows` for the `workflow_run` event, only one of the workflows needs to run.」；「A workflow run is triggered regardless of the conclusion of the previous workflow.」——要筛结论得自己写 `if: github.event.workflow_run.conclusion == success` 一类条件。

**C4｜与上游的关联方式是 `github.event.workflow_run`：拿 `workflow_run.id` 当 `run-id` 下载上游 artifact。**
原文（S6）：「if your triggering workflow generates artifacts, a workflow triggered with the `workflow_run` event can access these artifacts.」示例用 `run-id: ${{ github.event.workflow_run.id }}` 配 `github-token: ${{ secrets.GITHUB_TOKEN }}`。

**C5｜「能否跨 fork」：文档只把触发面定在「base 仓 default branch 上存在 workflow 文件」，没有直接写 fork。可确认的是 PR 来自 fork 时其结论仍不能算到 PR 头上（D2），所以跨 fork 只对「取数据/做特权后处理」有意义，对 required check 无意义。**
原文（S6）：见 C2 两处。fork 相关表述出现在 `pull_request_target` 段落（S6、S14）。**「fork PR 的上游 run 是否触发 workflow_run」→ 未验证（Q3）。**

### 1.4 required status checks

**D1｜成立条件一：只有由指定事件触发的 workflow job 产生的 check 才会被评估；`workflow_dispatch` 不在名单里。**
原文（S7）：「For checks created by workflow jobs to be evaluated for a pull request, the workflow run must be triggered by one of these events: `push`、`pull_request`、`pull_request_review`、`pull_request_target`、`deployment`、`deployment_status`」；「if a workflow is triggered by `workflow_dispatch` on a pull request head branch, checks reported by its jobs do not appear in the pull request checks section. Even if the checks pass for the head commit, they do not satisfy a required status check in a branch ruleset.」
另（S7）：「Merge queues require the separate `merge_group` event.」

**D2｜成立条件二：必须是该 PR 最新 commit SHA 上、且七日内有成功记录；成功 = success / skipped / neutral。**
原文（S7）：「Required checks must pass on the latest commit SHA. Checks from earlier commits do not satisfy the requirement.」；「Successful check statuses are `success`, `skipped`, and `neutral`.」；「A required status check must have completed successfully in the chosen repository during the past seven days.」
（S9）：「Required status checks must have a `successful`, `skipped`, or `neutral` status before collaborators can make changes to a protected branch.」

**D3｜check 名来自 job 名，且全仓必须唯一，否则会 ambiguous 并直接卡住合并。**
原文（S9）：「If you use branch protection rules that require specific status checks, make sure that job names are unique across all workflows. Using the same job name in multiple workflows can cause ambiguous status check results and block pull requests from being merged.」job 名由 `jobs.<job_id>.name` 定义（S10 有该小节）。
**对本仓是硬约束：多个工作流里都有同名的 `build` / `compile`（见第三、四章）。**

**D4｜「被跳过」有两种命运：job 被 `if` 跳过 → 报 Success、不阻塞；整个 workflow 被 paths/branches/commit 跳过 → check 停在 Pending、反而阻塞。**
原文（S6 内嵌 reusable、S8 同）：「A job that is skipped will report its status as "Success". It will not prevent a pull request from merging, even if it is a required check.」
原文（S7）：「A workflow is skipped by path filtering, branch filtering, or a commit message → Associated checks stay in a "Pending" state and block merging → Avoid requiring workflows that can be skipped.」

**D5｜依赖失败 job 的下游 job 被 skip 时可能不阻塞，需要用 `always()` 兜。**
原文（S7）：「A job depends on a failed job → The dependent job is skipped and may not block merging → Use `always()` with `needs` for required checks that depend on other jobs.」

**D6｜必需检查只看每个 workflow 最新的那个 check suite；用 `GITHUB_TOKEN` 手工调 API 造的 check run 容易停在 Expected。**
原文（S7）：「required status checks only evaluate the latest check suite for each workflow.」；「We recommend that you do not use the `GITHUB_TOKEN` to create check runs manually with the API.」→ 真要自己造：「Put the logic for your check in a dedicated job, and require that job check.」

### 1.5 `workflow_dispatch`

**E1｜inputs 支持五种类型，`options` 只对 `choice` 合法；而 `workflow_call` 的 inputs 只有三种类型。**
原文（S10）：`on.workflow_dispatch.inputs.<input_id>.type`「The value of this parameter is a string specifying the data type of the input. This must be one of: `boolean`, `choice`, `number`, `environment` or `string`.」；`options`「A sequence of strings that sets the options of the dropdown list for an input with `type: choice`. `options` is valid only for `choice` inputs: a workflow that defines `options` on an input of any other type is invalid and fails to run.」
（对比 A2：`workflow_call` 的 type 只能是 `boolean` / `number` / `string`。）

**E2｜按钮可见性绑在默认分支；跑过一次之后可对任意 branch/tag dispatch。**
原文（S6）：「On the GitHub UI, the Run workflow button will be present if the workflow file exists on the default branch. Once a workflow has run at least once, you can dispatch it against any branch or tag via the GitHub API or GitHub CLI.」

**E3｜`workflow_dispatch` 触发的 run 不进入 PR 的 checks，也不满足 required check（同 D1）。**
→ 手工入口只能当人工观察通道，永远不能当门禁。

### 1.6 `concurrency`

**F1｜同一 group 内同时最多「一个在跑 + 一个排队」，新的排队者顶掉旧的排队者；只有 `cancel-in-progress: true` 才取消正在跑的那个。作用域严格限于同 group。**
原文（S10 拼装的 reusable 正文 `data/reusables/actions/jobs/section-using-concurrency.md`）：「Use `concurrency` to ensure that only a single job or workflow using the same concurrency group will run at a time.」；「there can be at most one running and one pending job in a concurrency group at any time. When a concurrent job or workflow is queued, if another job or workflow using the same concurrency group in the repository is in progress, the queued job or workflow will be `pending`. Any existing `pending` job or workflow in the same concurrency group, if it exists, will be canceled and the new queued job or workflow will take its place.」；「To also cancel any currently running job or workflow in the same concurrency group, specify `cancel-in-progress: true`.」
（同片段在新版分支里另有 `queue: single / max` 语义；本仓未使用 `queue`。）

**F2｜group 名大小写不敏感；顺序按「开始等待的时间」FIFO，实际启动顺序不保证。**
原文（同上）：「The concurrency group name is case insensitive. For example, `prod` and `Prod` will be treated as the same concurrency group.」；「Jobs or workflow runs in the same concurrency group are processed in first-in-first-out (FIFO) order according to the time each one started waiting on the concurrency group, not the time each workflow was dispatched. Since the actual start time of a job or run may vary, ordering is not guaranteed.」

**F3｜表达式上下文：workflow 级只允许 `github` / `inputs` / `vars`；job 级额外允许 `needs` / `strategy` / `matrix`。**
原文（同上）：workflow 级「The expression can only use `github`, `inputs` and `vars` contexts.」；job 级「Allowed expression contexts: `github`, `inputs`, `vars`, `needs`, `strategy`, and `matrix`.」

**F4｜排队中的 run 在 check 里表现为 `pending` / `expected` 这类非通过态，本身会阻塞必需检查。**
原文（S8）状态表：`pending` =「The check run is at the front of the queue but the group-based concurrency limit has been reached.」，该表最后一列（是否阻塞合并）为 Yes；`expected` 同为 Yes。

### 1.7 artifacts

**G1｜同一 run 内 job 之间传文件是官方主路径：上游 upload、下游 download，用 `needs` 保证顺序。**
原文（S11）：「You can use the `upload-artifact` and `download-artifact` actions to share data between jobs in a workflow.」；「Jobs that are dependent on a previous job artifacts must wait for the dependent job to complete successfully.」

**G2｜同名 artifact 自 v4 起不可变；想覆盖必须显式 `overwrite: true`，且会换新 ID。**
原文（S12）：`overwrite` 注释「If true, an artifact with a matching name will be deleted before a new one is uploaded. If false, the action will fail if an artifact for the given name already exists. Does not fail if the artifact does not exist. Optional. Default is false」；「Previously the behavior allowed for the artifact names to be the same which resulted in unexpected mutations and accidental corruption. Artifacts created by upload-artifact@v4 are immutable.」；「Although it is not possible to mutate an Artifact, can completely overwrite one. But do note that this will give the Artifact a new ID, the previous one will no longer exist」。

**G3｜`download-artifact` 默认只能取本 run；跨 run / 跨仓必须给 `github-token` + `run-id`（`run-id` 默认 `${{ github.run_id }}`）。**
原文（S13）：`run-id` 注释「The id of the workflow run where the desired download artifact was uploaded from. If github-token is specified, this is the run that artifacts will be downloaded from. Optional. Default is `${{ github.run_id }}`」；「By default, the permissions are scoped so they can only download Artifacts within the current workflow run. To elevate permissions for this scenario, you can specify a `github-token` along with other repository and run identifiers」。
原文（S11）：「If you want to download artifacts from a different workflow or workflow run, you need to supply a token and run identifier.」
---

## 二、本仓 11 个入口的触发器、并发与权限矩阵

| 文件 | 触发器（行号） | `concurrency`（行号）| group / cancel | `permissions`（行号） | 进 `ci-ok`? |
|---|---|---|---|---|---|
| `ci.yml` | `pull_request` branches [main] :7-8；`push` branches [main] :9-10；`workflow_dispatch`（无 inputs）:11 | :16-18 | `ci-${{ github.event.pull_request.number || github.ref }}`；`cancel-in-progress: ${{ github.event_name == pull_request }}` | :13-14 `contents: read`；`changes` job 另加 `pull-requests: read` :31-33 | 自身即门禁 |
| `release-apk.yml` | `workflow_dispatch`（`version_name` string）:15-20；`pull_request` [main] paths 仅自身文件 :21-23 | :28-30 | `release-apk-${{ github.ref }}`；cancel true | :25-26 `contents: read` | 否 |
| `runtime.yml` | `workflow_dispatch` :12；`pull_request` [main] paths 仅自身文件 :13-15 | :20-22 | `runtime-${{ github.ref }}`；cancel true | :17-18 `contents: read` | 否 |
| `goldens.yml` | `workflow_dispatch`（`paths` string，默认 `test`）:3-10 | :15-17 | `goldens-${{ github.ref }}`；cancel true | :12-13 `contents: read` | 否 |
| `pr-gate.yml` | `pull_request_target` types [opened, reopened] :12-13 | :15-17 | `pr-gate-${{ github.event.pull_request.number }}`；`cancel-in-progress: false` | 无 workflow 级；job 级 `contents: read` / `issues: write` / `pull-requests: write` :23-26 | 否 |
| `tawcroot-compat.yml` | `pull_request` [main] paths 5 条 :4-11；`workflow_dispatch` :12 | :14-16 | `tawcroot-compat-${{ github.event.pull_request.number || github.ref }}`；cancel true | :18-19 `contents: read` | 否 |
| `ios-compile.yml` | `push` branches [main, feat/ios-**, ios/**] paths 5 条 :8-15；`workflow_dispatch`（`regression_only` boolean）:16-21；`workflow_call`（`regression_only` boolean）:22-26 | :31-33 | `ios-compile-${{ github.ref }}`；cancel true | :28-29 `contents: read` | 否 |
| `ios-guest.yml` | `push` branches [main, feat/ios-**, ios/**] paths 16 条 :9-28；`workflow_dispatch` :29 | :34-36 | `ios-guest-${{ github.ref }}`；cancel true | :31-32 `contents: read` | 否 |
| `ios-ui-tour.yml` | `push` branches [main, feat/ios-foundation] paths 4 条 :6-14；`workflow_dispatch` :15 | :20-22 | `ios-ui-tour-${{ github.ref }}`；cancel true | :17-18 `contents: read` | 否 |
| `ohos-compile.yml` | `push` branches [main, claude/harmonyos-ohos, ohos/**] paths 4 条 :10-16；`workflow_dispatch` :17；`workflow_call`（`source_sha` string, required）:18-24 | :28-30 | `ohos-compile-${{ inputs.source_sha || github.ref }}`；cancel true | :25-26 `contents: read` | 否 |
| `ohos-release-dispatch.yml` | `release` types [published] :4-5；`workflow_dispatch` :6 | 无 | — | :8 `permissions: {}`（job 仍用 `secrets.OHOS_BUILD_DISPATCH_TOKEN` :18） | 否 |

矩阵要点：

1. **没有任何工作流使用 `workflow_run`**；`workflow_call` 只有 2 处（`ios-compile.yml:22`、`ohos-compile.yml:18`），并且**仓内 0 个 caller**——这两个 `workflow_call` 的消费方在仓外（`ohos-compile.yml:21` 的 `source_sha` 说明与私有 HAP 构建仓；`ios-compile.yml:18` 的 `regression_only` 说明）。
2. **11 个文件里 10 个在 workflow 级声明 `contents: read`**；例外是 `pr-gate.yml`（不写 workflow 级、只在 job 上写）与 `ohos-release-dispatch.yml`（`permissions: {}`）。
3. **`ci.yml` 的路径过滤在 job 内（`dorny/paths-filter`，:42-54），不在 `on` 上**——因此 `ci.yml` 不会因「workflow 级 paths 跳过」把必需检查打成 Pending（对照 D4）。反之 `runtime.yml` / `release-apk.yml` / `tawcroot-compat.yml` 的 paths 在 `on` 上。
4. **concurrency group 分两类**：按 PR 号 + ref 的（`ci.yml`、`tawcroot-compat.yml`、`pr-gate.yml`），与纯 `github.ref` 的（其余 7 个）。`ohos-compile.yml` 是唯一把 `inputs.source_sha` 放进 group 的。
5. **`ci-ok`（`ci.yml:563-574`）的 `needs` 恰好覆盖 `ci.yml` 内全部 10 个 job**：`changes, checks, analyze, flutter, dart, runtime, memory-replay, android, android-build, startup-policy`（:566）。**其余 10 个工作流的任何 job 都不进 `ci-ok`**，包括 `pr-gate.yml`（`pull_request_target`，只关 PR，不做质量门禁）。
6. `ci-ok` 的失败条件（:570-573）：`needs.changes.result != success`，或 `needs.*` 出现 `failure` / `cancelled`，或 `memory == true && needs.memory-replay.result != success`。
7. **`env` 的单点定义只存在于 `ci.yml:20-24`**（`FLUTTER_VERSION 3.47.7`、`NODE_VERSION 24.22.1`、`GRADLE_VERSION 9.3.1`、`TZ`）。其余各写一遍：`goldens.yml:20-22`、`release-apk.yml:41`（注释自称 One pin for every workflow (ci.yml declares the same name)）、`ios-compile.yml:56-57`（`FLUTTER_VERSION` + `FLUTTER_SHA256`）、`ios-ui-tour.yml:30-31`、`ios-guest.yml:48`（Node 写字面量 `24.22.1`）、`ohos-compile.yml:37-38`（oh-flutter tag/commit）。按 A7，`env` 本就不跨 workflow 传播，这类重复语法上不可避免。

---

## 三、重复准备清单（逐项对照表）

### 3.1 装 Flutter（Linux 走 action，macOS 手写下载）

| 形态 | 位置 | 重复度 |
|---|---|---|
| `subosito/flutter-action@1a4494… # v2`（anchor `&flutter`） | `ci.yml:113-118`，经 `*flutter` 复用于 :155、:264、:413、:459、:492 | 文件内 anchor 复用 |
| 同 action、同版本、同 `cache: true` | `goldens.yml:42-46` | 与 ci.yml 逐字近似 |
| 同 action、同版本 | `release-apk.yml:64-68` | 与 ci.yml 逐字近似 |
| 手写：下载 `flutter_macos_arm64_${FLUTTER_VERSION}-stable.zip` → `shasum -c` → `unzip -x android-*` → `GITHUB_PATH` | `ios-compile.yml:84-91`、`ios-compile.yml:408-415`（同 job 内第二次）、`ios-ui-tour.yml:37-44` | **3 处逐字相同**（仅 `ios-compile.yml:94` 的 resolve 步骤多一行 `flutter --version`） |

Linux 侧 4 处 action + macOS 侧 3 处 8 行块。两类都是 step 级，按 A6 只能靠 composite action 消。

### 3.2 `flutter pub get --enforce-lockfile`

| 位置 | 上下文 |
|---|---|
| `ci.yml:119` | analyze，`working-directory: app` |
| `ci.yml:222` | flutter（3 shard 各跑一次） |
| `ci.yml:423` | memory-replay，与 `l10n_merge --no-gen` + `gen-l10n` 同一条 `run` |
| `ci.yml:463` | android，随后写 `android/local.properties` |
| `ci.yml:515` | android-build，同上并改写 gradle-wrapper 源 |
| `goldens.yml:75` | render |
| `ios-compile.yml:98` | compile |
| `ios-compile.yml:422` | engine（带 `!cancelled()` 守卫） |
| `ios-ui-tour.yml:50` | tour |
| `release-apk.yml:110` | build |

10 处、5 个文件。其中 `ci.yml:463`、`ci.yml:515`、`release-apk.yml:111` 三处还各自重复同一段「写 local.properties + 把腾讯 gradle 镜像换成官方源」。

### 3.3 字体四步（restore / download / save / install）

| 文件 | 行号 | 命名 |
|---|---|---|
| `ci.yml` | `160-190`（anchor `&restore-fonts` / `&download-fonts` / `&save-fonts` / `&install-fonts`），并在 `memory-replay` :414-417 复用 | Restore the fonts the goldens were drawn with / Download the fonts / Save the fonts / Install the fonts |
| `goldens.yml` | `47-74` | Restore golden fonts / Download golden fonts / Save golden fonts / Install golden fonts |

逐行比对：除 4 个 `name:` 与 anchor 标记外**完全一致**——同 `key: test-fonts-${{ env.NOTO_CJK_VERSION }}-${{ env.NOTO_EMOJI_VERSION }}`、同 `apt-get download fonts-noto-cjk=…`、同 emoji SHA256 `72a635cb…`、同 `sudo install -Dm644` 目标路径。`goldens.yml:47` 的注释自认 Match ci.yml font inputs; different glyph versions produce different goldens.
消费方：`ci.yml` 的 `flutter` 与 `memory-replay` 两个 job，加 `goldens.yml` 一个工作流。按 3 shard 计，`ci.yml` 一次 run 内这套逻辑执行 4 次。

### 3.4 壳（fish/zsh）缓存四步

仅 `ci.yml:194-221`（含 `Name the runner image` 取 `$ImageVersion` 进 key）。**无重复**，但与字体四步同构（restore → download → save → install），若做 composite 可共用同一参数化实现。

### 3.5 装 NDK（三种互不相同的写法）

| 位置 | 方式 |
|---|---|
| `ci.yml:506-512` | 从 `FlutterExtension.*` 正则抠 `ndkVersion`，再 `sdkmanager --install "ndk;$version"` |
| `release-apk.yml:78-106` | 硬编码 `28.2.13676358`，curl `android-ndk-r28c-linux.zip` + `sha1sum -c` + unzip + 写 `ANDROID_NDK_HOME`；注释说明 `sdkmanager` 在该镜像上会中途死掉 |
| `tawcroot-compat.yml:35-37` | 从 `runtime/tawcroot/source.json` 读 `ndkVersion`，再 `sdkmanager --install` |

这不是「重复」而是三份会各自漂移的实现：同一个 NDK 版本号在 Flutter SDK、`release-apk.yml` 字面量、`runtime/tawcroot/source.json` 三处各自维护。`release-apk.yml:114-117` 的注释明确说明它故意不装（依赖 runner 自带）。

### 3.6 装 Node

| 位置 | 写法 |
|---|---|
| `ci.yml:67-70`（anchor `&node`） | `actions/setup-node@949feb2… # v7.1.0` + `node-version: ${{ env.NODE_VERSION }}`；经 `*node` 复用于 :112、:154、:319 |
| `goldens.yml:39-41` | 同 action、同 pin，读 `env.NODE_VERSION` |
| `ios-guest.yml:46-48` | 同 action、同 pin，但**字面量 `24.22.1`**，不读 env |

macOS 工作流（`ios-compile`、`ios-ui-tour`、`ohos-compile`）不装 Node，用 runner 自带。

### 3.7 Java

`ci.yml:454-458`（anchor `&java`，复用于 :490、:559）与 `release-apk.yml:69-73`：**同一个 SHA `b843ebf9…`，注释却一个写 `# v6.1.0`、一个写 `# v4`**——pin 注释已经漂了。

### 3.8 runtime 三段（build-runtime.sh + check_runtime_bundle.py + `runtime/.cache` 缓存）

| 文件 | 行号 | 内容 |
|---|---|---|
| `release-apk.yml` | `47-63` | restore `runtime/.cache`（key `runtime-downloads-v1-${{ hashFiles(runtime/build-runtime.sh, runtime/locks/**) }}`，restore-keys `runtime-downloads-v1-`）→ `runtime/build-runtime.sh arm64-v8a`（:55）→ `python3 -I tooling/check_runtime_bundle.py arm64`（:57）→ save |
| `runtime.yml` | `34-50` | 同上三段，key / restore-keys / 路径 / 命令**逐字相同**；差异只有 :26 的 fork 判定与注释行 |

全仓最干净的一处逐字重复（timeout 分别是 90 / 45 分钟）。`ci.yml:321-352` 是另一种准备：装「打过补丁的 DSH 前缀 + pnpm 前缀」（key `runtime-prefixes-v1-…`），不共用 `runtime/.cache`。第三处 DSH 前缀准备在 `ios-guest.yml:62-68`（`runtime/locks/dsh-0.2.2-rc.1` + `rtbuild.py patch-dsh --target ohos`）。

### 3.9 l10n / 生成物

| 位置 | 命令 |
|---|---|
| `ci.yml:73` | `python3 app/tool/l10n_merge.py --check`（连同 `guide_sync.py --check`、`sync-skill.mjs --check`、`make_replay_viewer.py`） |
| `ci.yml:123` | `python3 tool/l10n_merge.py`（随后 `git diff --exit-code -- lib/l10n`） |
| `ci.yml:423` | `l10n_merge.py --no-gen && flutter gen-l10n` |
| `ios-compile.yml:96-99`、`ios-compile.yml:420-423` | 同上两条（第二次在 engine job） |
| `ios-ui-tour.yml:48-51` | 同上 |

`gen-l10n` 出现 4 处（`ci.yml:423`、`ios-compile.yml:99`、`ios-compile.yml:423`、`ios-ui-tour.yml:51`）；`l10n_merge` 6 处。`ci.yml` 是唯一做 `--check`（只校不写）的地方，其余都是「先生成再跑」。

### 3.10 iOS 引擎 + iSH（跨文件逐字重复最多的一块）

| 块 | `ios-compile.yml` | `ios-guest.yml` | 一致性 |
|---|---|---|---|
| `Prepare the engine`（`prepare-engine.sh` + `::error title=prepare-engine` 包裹） | `173-182` | `89-98` | **逐字相同** |
| `Install the iSH build tools`（`brew install llvm lld` + meson/ninja venv + 3 条 `GITHUB_PATH` + `ld.lld --version`） | `202-211` | `107-116` | **逐字相同** |
| `Identify the pinned iSH build inputs`（两个 `--cache-key` 再 `shasum -a 256`） | `213-219` | `118-124` | **逐字相同** |
| `Restore the iSH frameworks and fixed source archive` | `221-229` | `126-134` | **逐字相同**（同 3 条 cache path、同 key 前缀 `${{ runner.os }}-ish-`） |
| `Compile iSH and its N-API owner…`（双 sdk 循环 + lipo / otool / vtool / nm 校验） | `231-250` | `136-155` | **逐字相同** |
| `Save the compiled iSH cache` | `252-260` | `157-165` | **逐字相同** |
| `Cache the fixed Alpine guest fixture`（同 SHA256） | `319-324` | `205-209` | 同 key、同哈希 |
| `Run real guest tools through the simulator approval chain` | `326-345` | `211-232` | 近似；`ios-compile` 多一行注释，`ios-guest` 多一行 `crash-channel.sh`（`ios-guest.yml:221`） |

机械比对（去注释、去 `name:`、trim 后求集合差）：`ios-compile.yml:202-269` 与 `ios-guest.yml:107-174` 两个窗口的**唯一行集合差为空**。`ios-guest.yml:1-5` 的文件头也自认 The steps are the same as in ios-compile.yml engine job.
另有 `ls -d "$DSH_IOS_ENGINE_WORK"/node-v*-darwin-arm64/bin/node` 这一取 runner Node 的写法，两个文件共 14 次（`ios-compile.yml:313/344/361/376/391/405/435/450/456/462` 10 处；`ios-guest.yml:102/193/199/231` 4 处）。

### 3.11 checkout 与 action pin 的不一致

- `actions/checkout` + `persist-credentials: false`：13 处（`ci.yml:66`、`goldens.yml:38`、`ios-compile.yml:43/61/130`、`ios-guest.yml:45/87`、`ios-ui-tour.yml:35`、`ohos-compile.yml:54`、`pr-gate.yml:33`、`release-apk.yml:45`、`runtime.yml:32`、`tawcroot-compat.yml:30`），横跨 9 个文件；`pr-gate.yml:29` 另有一次 checkout 没写 `persist-credentials`（`pull_request_target` 的稀疏 checkout）。
- `actions/upload-artifact` 在本仓有**两个 pin**：`cf430e03… # v7.0.2`（`ci.yml:247/384/437/542`、`goldens.yml:122`、`ohos-compile.yml:163`、`release-apk.yml:133`、`runtime.yml:51/62`）与 `ea165f8d… # v4.6.2`（`ios-compile.yml` 7 处、`ios-guest.yml:169/236`、`ios-ui-tour.yml:66/74`）。
- `pr-gate.yml:29/36` 用浮动 tag（`actions/checkout@v7`、`actions/github-script@v9`），是全仓唯一不 pin SHA 的工作流；该文件在 `pull_request_target` 下只 sparse-checkout `.github`，浮动 tag 有其语境，但仍与其余文件的 pin 风格不一致。
- `actions/setup-java` 同 SHA、注释版本号不一致（见 3.7）。

### 3.12 同名 artifact 与同名 job

- 同名 artifact 跨两个工作流：`dsh-go-arm64-${{ github.sha }}` 同时出现在 `ci.yml:544`（retention 7）与 `release-apk.yml:135`（retention 14）。按 G2，名称唯一性按 run 计，二者不在同一 run，故当前不冲突（跨 run 是否冲突见 Q7）。
- `ohos-compile.yml:165-168` 是全仓唯一使用 `overwrite:` 的地方：`overwrite: ${{ inputs.source_sha != '' }}`——被 `workflow_call` 调用（外部重复编译同一 SHA）时允许覆盖。
- 同名 job（按 D3 会 ambiguous）：`build` 同时是 `runtime.yml:25` 与 `release-apk.yml:33` 的 job id 且都无 `name:`；`compile` 同时是 `ios-compile.yml:50` 与 `ohos-compile.yml:33` 的 job id 且都无 `name:`。`ci.yml` 的 `runtime` job 有 `name: Runtime and bridge`（:311），不与之撞。

---

## 四、能力与需求的对齐结论

**1｜job 级重复：两处值得用 `workflow_call`，其余不值得。**
值得的是 3.8（`runtime.yml` ↔ `release-apk.yml` 的 runtime 三段）与 3.10（`ios-compile.yml` 的 engine job ↔ `ios-guest.yml` 的 guest job）。代价按 A6 / A7 / A8 / A4 逐条：调用 job 不能自带 `runs-on`（要靠 `matrix` / `if` 变通或接受同 runner）、`env` 必须当 inputs 传或退回字面量、`concurrency` 必须在调用 job 重写且 group 不得与 caller 同名、权限只能降。
不值得的是 3.1 / 3.2 / 3.3 / 3.9：它们是 step 级，`workflow_call` 结构上做不到（A6），硬套只会把整 job 再复制一遍，比现状更差。
本仓已有先例接受这条路：`ohos-compile.yml:18-24` 用 `workflow_call` + `source_sha` 供仓外私有 HAP 构建复用，并用 `overwrite`（:168）处理同一 SHA 重复编译。

**2｜step 级重复：只能用 composite action，本仓目前 0 个。**
`.github/` 下现有 `APPROVED_CONTRIBUTORS`、`ISSUE_TEMPLATE`、`PULL_REQUEST_TEMPLATE.md`、`scripts`、`workflows`，**没有 `actions/` 目录**；以 `**/action.yml`、`**/action.yaml` 检索（排除依赖与构建目录）无命中，即仓内没有可被 `uses: ./…` 引用的自建 action。按 B1-B6，把 3.1 / 3.2 / 3.3 / 3.9 收成 composite 可行：这些步骤不读 secrets（B5 不构成障碍）、不需要 `INPUT_` 环境变量（用 `inputs` context 即可，B6）、字体四步的 cache 用在 `uses` 步骤上，不受 B2 的 `ACTIONS_CACHE_MODE` 限制。

**3｜`ci-ok` 是唯一合格的必需检查候选，其余 10 个入口都不能当门禁。**
按 D1：`goldens.yml`（仅 `workflow_dispatch`）与所有手工触发路径永不进 required check。按 D3：`ci-ok` 的 job 名 `CI OK`（:564）全仓唯一，安全；但 3.12 的 `build` / `compile` 重名一旦被设成必需检查会立刻 ambiguous。按 D4：`ci.yml` 的过滤在 job 内，被跳过的 job 报 Success，所以「PR 不碰某区域」不会卡合并——这正是本仓能同时做到「PR 只跑碰到的」与「required check 不误伤」的原因，且**不能**把 paths 挪到 `on:` 上，否则变成 Pending 阻塞。按 D5：`memory-replay` 用 `if: always() && …`（:404）、`ci-ok` 用 `if: always()`（:565）并显式判 `needs.changes.result`（:571），两处都踩在文档推荐做法上。
外来 PR 的实际结论只能给文本推导（见 Q4），不能当观测。

**4｜`workflow_run` 不应引入。**
按 C2 它跑在 default branch 上，按 D2 必需检查只认 PR 最新 SHA → 无法为 PR 头补检查；按 C1 / S14 它是特权触发器且与 main 共享 cache，引入即扩大攻击面；按 C3 还有三层上限。本仓现状（0 处 `workflow_run`）与文档结论一致。跨 workflow 取 artifact 的正确姿势是 G3（`github-token` + `run-id = github.event.workflow_run.id`）；本仓没有这种需求，反而在 `runtime.yml:1-8` 的文件头写明人工路径（`gh run download <run-id> -n runtime-arm64-v8a`），是对 G3 的直接承认。run 内传递的正例是 `ci.yml:384`（upload `companion-engine-replay`）→ `:426`（download，`continue-on-error: true`），完全落在同一 run 内。

**5｜真正消不掉的重复必须靠单一常量源，而 `env` 不跨 workflow（A7）。**
`FLUTTER_VERSION` / `NODE_VERSION` / `FLUTTER_SHA256` / `NOTO_*` / NDK 版本在 7 个文件里各写一遍。A7 排除 workflow 级 `env` 传播，A2 的 outputs 只能传值不能传配置；文档给的常规解是 `vars`（org / repo / environment 级）。本仓已有更贴 code 的做法：`tawcroot-compat.yml:35` 从 `runtime/tawcroot/source.json` 读版本——版本号与代码同 commit，不依赖仓库设置。

---

## 五、未验证与未决问题

| # | 问题 | 为什么未验证 | 定案需要什么 |
|---|---|---|---|
| Q1 | caller 的 **workflow 级** `concurrency` 是否传递到被调工作流 | S2 只把 `jobs.<job_id>.concurrency` 列进 calling job 的允许关键词，未声明 workflow 级会传递 | GitHub 侧实测，或 S2 后续版本明确表述 |
| Q2 | composite 是否继承 workflow / job 级 `env` | S4 只写逐 step 的 env map 与用 `GITHUB_ENV` 改工作流环境，未声明继承 | 实测；若采纳第四章第 2 条，`FLUTTER_VERSION` 等须先确认是否要当 input 显式传 |
| Q3 | fork PR 的上游 run 能否触发 `workflow_run` | S6 只写「在 base 仓 default branch 上存在 workflow 文件时触发」，未出现 fork 字样 | GitHub 的 fork 权限页或实测 |
| Q4 | 本仓 `ci-ok` 在外来 fork PR 上的实际结论 | YAML 推导：`changes` 被 `:28` 的 if 跳过 → `needs.changes.result == skipped` → `:571` 条件成立 → `exit 1`；但这是文本推导，无真实 run 观测 | 一次外来 fork PR 的 run 记录（本任务不跑 CI） |
| Q5 | 当前分支保护 / ruleset 实际把哪些 check 设为必需 | 仓库设置不在 git 内，本地读不到 | `gh api repos/…/branches/main/protection` 或网页 |
| Q6 | check 的显示名是否带 workflow 名前缀 | S9 只要求 job 名全仓唯一，未定义显示格式 | 一次真实 run 的 checks 列表 |
| Q7 | 同名 artifact 跨两个 workflow（不同 run）是否冲突 | S12 的 `overwrite` 语义按 run 描述，未明说跨 run | 实测或 upload-artifact issue |
| Q8 | `ios-compile.yml` / `ohos-compile.yml` 的 `workflow_call` 现在是否有仓外 caller | 仓内 0 个 caller；消费方在私有构建仓（`ohos-release-dispatch.yml:22` 指向 `ccch1mneyyy/dsh-go-ohos-build`） | 私有仓的工作流文件 |
| Q9 | `pr-gate.yml:21` 的 `github.repository == ccch1mneyyy/dsh-Go` 与当前 remote `corejetuo924762/dshgo-mod` 的差异是历史遗留还是有意 | 只能确认两者字面不同，不能推断意图 | 仓库迁移记录或维护者确认 |
| Q10 | `release-apk.yml` 与 `ci.yml` 同名 artifact 但 retention 不同（7 vs 14）是有意还是漂移 | 无注释说明 | 维护者确认 |

证据边界补充：S7 / S8 的原任务 URL 现已 404，本笔记用的是官方 docs 仓库当前承载同一内容的新地址（已在基线表注明）；原文关键句与 404 前版本未做逐字对照——若需要 URL 未变的严格证据链，应补一份网页存档比对。

