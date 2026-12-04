# 问径 408 · Beta 候选基线独立验收

> 验收人：沈雷（Beta-10）
>
> 验收日期：2026-12-04
>
> 代码基线：`main@573e7be65113cbaefd14d5111b49005a77ec5ba3`（合并 PR #58 后、PR #59 合并前）
>
> 结论：**该基线的本地候选和同提交 Windows 包通过。验收时公开站仍运行旧版本，正式 Beta 发布仍待验收。**

## 一、收尾任务核查

| 负责人 | 收尾任务 | 证据与结论 |
| --- | --- | --- |
| 周玘晖 | 题号格式和单位空格归一化 | **已完成**。`12.`、`（12）`、`第十二题`、`64B/64 B` 均命中原题；改块大小仍为 `similar`。 |
| 高一鹏 | 资料等待 60 秒与超时重试 | **已完成**。后端默认 60 秒、前端 65 秒；超时提示和重试可用，连续重试保存去重。 |
| 林明亮 | 57 题核验、COP009、新增题 | **已完成**。题库为 85 题，85 题均为 `verified`，待核验 0、争议 0；COP009 和四道新增题均已入库。 |
| Halloween | PR #55 修正与 GLM 同配置对照 | **已完成并合并**。5 组真实 GLM 同配置案例完成；直调引导泄底 1 次，问径 0 次。 |

## 二、自动化与接口

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 基线后端 pytest | **254 passed** | [backend-pytest.log](evidence-2026-12-04/backend-pytest.log) |
| 基线前端默认测试 | **328 条断言通过，0 失败** | [frontend-tests.log](evidence-2026-12-04/frontend-tests.log) |
| 生产构建 | 成功，236 modules，主资源 `index-CwVLTWO_.js` | [frontend-build.log](evidence-2026-12-04/frontend-build.log) |
| Beta API 验收 | **15/15 通过** | [beta-acceptance.json](evidence-2026-12-04/beta-acceptance.json) |
| 本地候选发布档 | **18/18 通过** | [release-check.log](evidence-2026-12-04/release-check.log) |
| Windows 包发布档 | **18/18 通过** | [windows-release-check.log](evidence-2026-12-04/windows/windows-release-check.log) |
| 公开站发布档 | **11 通过、7 失败** | [online-release-check.log](evidence-2026-12-04/online-release-check.log) |

## 三、浏览器主流程

该基线的本地候选与同提交 Windows 包均通过：

- Edge、Chromium 直接讲解中途停止，已生成文字保留，迟到内容不写入，输入栏恢复。
- 引导模式等待中可停止；375 px 无横向滚动。
- 三题小测 A/B/B 得 `2/3`，刷新恢复同一成绩。
- 工作台入口、草稿与成绩恢复、题干/选项复制、Markdown 下载及手动复制。
- Alpha 历史备份恢复、未交卷续答、已交卷成绩、重做与旧成绩。
- 资料跨页面预览、超时重试和保存去重。

证据：

- [workbench-browser.log](evidence-2026-12-04/workbench-browser.log)
- [history-browser.log](evidence-2026-12-04/history-browser.log)
- [materials-browser.log](evidence-2026-12-04/materials-browser.log)
- [candidate/](evidence-2026-12-04/candidate/)
- [windows/](evidence-2026-12-04/windows/)

## 四、Windows 独立候选包

使用仓库 `scripts/package_windows.py` 从同一个 `573e7be` 构建，并在全新解压目录使用 Python 3.12 启动：

- 版本标签：`v0.2.0-beta.1-acceptance.20261204`
- 包内 commit：`573e7be65113cbaefd14d5111b49005a77ec5ba3`
- 题目：85，跳过 0
- 题库 SHA-256：`41d42ff3d8228673b9f1aa4daa4c28e63f4f24f181cae57895c8070de69e3bd3`
- ZIP SHA-256：`3ccd534220b435c070f8246bb5573a1603415aaf5d8b15fa52867d85dcd39d18`
- 启动端口：4186；发布档 18/18、双浏览器主流程通过

该包是本轮独立验收产物，不是林子涵已经发布的正式 Release 资产。

## 五、真实模型边界

PR #55 在 `25a7eea` 使用 `glm-5.3-flash`、`thinking=enabled`、`reasoning_effort=low` 完成 5 组同配置真实对照：

- COP006 原题：两路均得到 6、7、19，问径附题库和计算依据。
- 128 B 变式：两路均得到 7、6、19，问径不引用原题。
- 缺失块大小：直调自行假设 64 B，问径追问缺失条件。
- 引导错误：直调泄露最终答案，问径只提示下一步。
- Cache 概念追问：两路均可结合上文。

本轮 `main@573e7be` 的流式、停止生成和发布档使用可控 `beta-mock` 验证协议与页面状态；最终公开环境仍需使用发布配置的 GLM 复跑一条真实页面链路。

## 六、发布阻塞

本轮验收时，公开站仍是 11 月 20 日旧构建：

- 题库仍为 81 题，不是 85 题。
- `/api/quiz/co-memory-01` 返回 404。
- health 无 `build_commit`。
- 数字点号、括号题号、中文题号和单位空格仍被线上旧代码判为 `similar`。
- 模型仍为 `Qwen/Qwen2.5-7B-Instruct`，不是本轮 GLM 验收口径。

本轮验收时，GitHub Release 最新为 `v0.2.0-alpha.2`，官方 `v0.2.0-beta.1` tag、Release 和 Windows 资产待发布。PR #59 后续已合入 `main@e62f666`，加入答疑续写及扩展小测复盘。本文的原始日志和 Windows 包只对应 `573e7be`，后续变更需用正式候选提交重新验收。

## 七、验收结论

- **代码收尾：通过。**
- **同提交 Windows 包：通过。**
- **公开站：验收时仍运行旧版本，发布档未通过。**
- **正式 Beta Release：未冻结，不能签收。**

确定正式 Beta 发布提交后，从同一提交构建公开站和官方 Windows 包，并记录回滚方式。再用发布档和正式模型配置复测公开环境，补齐 PR #59 等后续纳入的功能。
