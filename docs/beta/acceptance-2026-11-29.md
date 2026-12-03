# 问径 408 · Beta 独立验收报告

> 验收人：沈雷（Beta-10）
>
> 验收日期：2026-11-29
>
> 官方基线：`main@fc4698c408d195fd5aef29221dfdd2fb1f27defa`
>
> 本地组合候选：`cfcd776a609fbcb4782175c6c7ac19b0a570da42`（仅本地合并 PR #51/#52，未推送）
>
> 结论：**暂不通过，不能封包或发起 Beta Release。**

## 一、候选边界

当前官方主干的题库、小测后端、小测前端、停止生成和会话隔离已经可运行，但完整用户流程尚缺两个组件：

- PR #51“工作台小测入口、作答恢复与讲解导出”尚未合并。
- PR #52“Beta 学习记录与小测恢复”尚未合并。

两个 PR 单独均可合并，但本地依次合并时在 `WorkbenchView.vue` 出现真实冲突（导入和“学习记录”区域同时被修改）。本次为验收建立了仅本地的组合候选 `cfcd776`，手工保留双方能力后完成测试；该 commit 不是团队正式候选，不能作为发布依据。

## 二、自动化结果

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 官方 main 后端 pytest | **179 passed** | [backend-pytest.log](evidence-2026-11-29/backend-pytest.log) |
| 官方 main 前端默认测试 | **302 条断言通过，0 失败** | [frontend-tests.log](evidence-2026-11-29/frontend-tests.log) |
| 官方 main 生产构建 | 成功，227 modules，主资源 `index-CLijrVyp.js` | [frontend-build.log](evidence-2026-11-29/frontend-build.log) |
| Alpha 13 项接口回归 | **13/13 通过** | [alpha-acceptance.json](evidence-2026-11-29/alpha-acceptance.json) |
| 本地组合候选默认前端测试 | **302 条断言通过，0 失败** | [frontend-combined-tests.log](evidence-2026-11-29/frontend-combined-tests.log) |
| 本地组合候选构建 | 验收记录为成功，233 modules | 未归档独立日志 |
| Beta API 检查与发布条件 | API **11 通过、4 失败**；另有 3 项发布条件未满足 | [beta-acceptance.json](evidence-2026-11-29/beta-acceptance.json) |
| 本地候选发布档自检 | **13/13 通过**，使用 `beta-mock` 可控模型 | [release-check.log](evidence-2026-11-29/release-check.log) |
| 公开站发布档自检 | **11 通过、2 失败** | [online-release-check.log](evidence-2026-11-29/online-release-check.log) |

## 三、浏览器结果

### 3.1 工作台入口、复制与导出

Chrome 和 Edge 各通过：

- 首页及计组页进入小测，恢复未交卷草稿和固定成绩。
- 桌面拖选 COP006 题干与选项后，不误触选择或展开答案。
- 讲解下载 `.md`、复制原文及手动复制均保留公式、代码围栏和换行。
- 375 px 触屏长按文字不会误作答，轻点仍可正常选择。

证据：[workbench-browser.log](evidence-2026-11-29/workbench-browser.log)、[01-quiz-empty.png](evidence-2026-11-29/01-quiz-empty.png)、[03-quiz-result.png](evidence-2026-11-29/03-quiz-result.png)。

### 3.2 学习记录与小测恢复

Chrome 1440 px 与 Edge 375 px 均通过：

- Alpha 历史备份导入后打开原答疑，恢复过程不重新请求模型。
- 未交卷小测刷新续答。
- A/B/B 经真实后端判分得到 2/3。
- 已交卷刷新、重做新 ID、打开旧成绩、缺失记录提示均正常。
- 答疑、未交卷、已交卷三类记录及学科归档可见。

证据：[history-browser.log](evidence-2026-11-29/history-browser.log)。

### 3.3 停止生成与真实小测

本地组合候选使用真实搜索、真实小测后端和可控流式模型 `beta-mock`。归档中的 `chromium`、`edge` 两组运行均通过。原脚本的 `chromium` 标签对应 Chrome 通道。

- 直接讲解生成一半时停止，保留已到达文字。
- 停止后迟到分片未写入，输入栏恢复可用。
- 引导模式等待时可在 375 px 页面停止，无横向滚动。
- 工作台入口完成 A/B/B，真实后端返回 2/3，刷新后同一作答 ID 成绩保持。

证据：[real-flow-edge.log](evidence-2026-11-29/real-flow-edge.log)、[real-flow-chromium.log](evidence-2026-11-29/real-flow-chromium.log)、[edge-direct-stopped.png](evidence-2026-11-29/edge-direct-stopped.png)、[edge-quiz-score.png](evidence-2026-11-29/edge-quiz-score.png)、[chromium-quiz-score.png](evidence-2026-11-29/chromium-quiz-score.png)。

## 四、缺陷与阻塞

### BETA-K-01 · 搜题归一化不完整（P1）

COP006 完整题干可用。以下任务书明确要求的变体仍返回 `similar`：

| 输入变体 | 预期 | 实际 |
| --- | --- | --- |
| `12. + 完整题干` | original | similar |
| `（12）+ 完整题干` | original | similar |
| `第十二题：+ 完整题干` | original | similar |
| `64 B` 改为 `64B` | original | similar |
| `第12题：` / `第 12 题：` | original | original |
| 改参数 `64 B → 128 B` | similar | similar |

证据：[beta-acceptance.json](evidence-2026-11-29/beta-acceptance.json)。

### BETA-K-02 · 资料上传仍是 10 秒超时（P1）

Beta 要求文字资料最多等待 60 秒。受控 12 秒慢响应在 **10 107 毫秒**后被前端截断，页面显示“请求超时（10 秒无响应）”，没有进入可编辑预览。`uploadFile` 未覆盖统一客户端默认 `REQUEST_TIMEOUT_MS=10000`。

证据：[upload-timeout.log](evidence-2026-11-29/upload-timeout.log)、[upload-timeout.png](evidence-2026-11-29/upload-timeout.png)。

### BETA-K-03 · 未形成正式完整候选（P0）

PR #51、#52 均未合并，且同时合入时 `WorkbenchView.vue` 冲突。官方 main 缺少工作台小测入口和 Beta 学习记录，不能用本地 `cfcd776` 代替正式候选。

### BETA-K-04 · 公开站未部署 Beta（P0）

公开站仍是 11 月 20 日资源：

- `/api/quiz/co-memory-01` 返回 404。
- health 未提供 `build_commit`，无法证明运行版本。
- 页面资源仍为 `index-BNlM9WTO.js` / `index-2GvRLDVq.css`。
- 旧版真实模型可流式返回 48 个 delta，但不是当前候选代码，不能作为 Beta 真模型通过证据。

证据：[online-release-check.log](evidence-2026-11-29/online-release-check.log)。

### BETA-K-05 · 缺少 Beta Windows 包（P0）

GitHub Release 最新仍是 `v0.2.0-alpha.2`，未发现基于 Beta 候选的 Windows ZIP、校验值或干净目录启动记录。

### BETA-K-06 · 候选版本真实模型未验证（阻塞）

停止生成和流式链路本轮使用可控 `beta-mock`，可以证明前端取消与后端 NDJSON 行为，但不能替代同一候选版本的 SiliconFlow/真实模型测试。公开站真实模型属于旧构建，必须部署 Beta 候选后重跑。

## 五、通过项与未关闭项

| 类别 | 状态 |
| --- | --- |
| 官方 main 后端、前端、构建 | 通过 |
| 小测固定题组、版本、A/B/B 判分 | 通过 |
| 未交卷续答、已交卷恢复、重做、旧成绩 | 通过 |
| 答疑与同类题独立会话、停止生成前端逻辑 | 通过 |
| 工作台入口、复制、Markdown 下载、窄屏 | 通过 |
| 题号/单位空格归一化 | **失败** |
| 资料 60 秒等待与重试 | **12 秒慢响应失败**；超时重试待复验 |
| 正式完整候选 | **不存在** |
| 公开站 Beta | **未部署** |
| Beta Windows 包 | **不存在** |
| 同候选真实模型 | **未验证** |

## 六、封包前最低条件

1. 修复 PR #51/#52 的合并冲突并合并；由团队确认正式候选 SHA。
2. 补齐 `12.`、`（12）`、`第十二题` 前缀和 `64B/64 B` 的归一化。
3. 将资料上传等待上限改为 60 秒，并验证超时重试只保存一份。
4. 在同一候选 SHA 上部署公开站，health 返回正确 `build_commit`，小测接口返回 200。
5. 生成同 SHA 的 Windows 包，记录 SHA-256 并从干净目录启动。
6. 用真实模型重跑至少一次直接讲解停止、一次引导等待停止和一条完整答疑。
7. 重跑 API、资料慢上传、双浏览器专项和发布档自检。

## 七、复跑命令

在正式候选的仓库根目录运行下列命令。先启动工作台与真实搜索、小测后端。脚本默认将新生成的报告和截图写到系统临时目录下的 `wenjing-beta-acceptance`。浏览器脚本需要可解析的 Playwright，或通过 `PLAYWRIGHT_MODULE_PATH` 指定其入口。

```powershell
# API（15 项）
python scripts/beta_acceptance.py --base http://127.0.0.1:5195

# 慢上传探针验证 12 秒响应后能显示可编辑的提取文本
$env:BETA_BASE_URL = 'http://127.0.0.1:5195'
node scripts/beta_upload_timeout_probe.mjs
```

停止生成脚本依赖能复现归档中 `beta-mock` 等待和分片的模型服务，需要先在候选后端配置该服务。原验收使用的 mock 服务未随本 PR 入库。联调候选包含 PR #51 和 #52 后，可运行各自提供的工作台和学习记录脚本。 [PR #51](https://github.com/echo14670/wenjing-408-agent/pull/51) · [PR #52](https://github.com/echo14670/wenjing-408-agent/pull/52)

```powershell
# 使用 Chrome 和 Edge 跑停止生成及真实小测
$env:BETA_BROWSER = 'chrome'
node scripts/beta_browser_acceptance.mjs
$env:BETA_BROWSER = 'edge'
node scripts/beta_browser_acceptance.mjs

# 工作台，分别使用 Chrome 和 Edge
$env:WORKBENCH_BASE_URL = $env:BETA_BASE_URL
$env:WORKBENCH_BROWSER = 'chrome'
node frontend/scripts/test-workbench-beta-browser.mjs
$env:WORKBENCH_BROWSER = 'msedge'
node frontend/scripts/test-workbench-beta-browser.mjs

# 学习记录，脚本内运行双浏览器
$env:HISTORY_BASE_URL = $env:BETA_BASE_URL
node frontend/scripts/test-learning-history-browser.mjs
```

公开站部署后，令 `BETA_PUBLIC_URL`、`BETA_CANDIDATE_SHA`、`BETA_MODEL` 分别为站点地址、候选提交号和该候选配置的模型，再运行发布档自检。

```powershell
python scripts/release_check.py --profile release `
  --base $env:BETA_PUBLIC_URL `
  --expect-commit $env:BETA_CANDIDATE_SHA `
  --expect-model $env:BETA_MODEL
```

另按第六节验证 60 秒上限和超时重试、Windows 包和同一候选的真实模型。
