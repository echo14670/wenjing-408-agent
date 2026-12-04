# 问径 408 · v0.2.0-beta.1 最终独立验收

> 验收人：沈雷（Beta-10）
>
> 验收日期：2026-12-05
>
> 正式候选：`27c78b2d3e38f5b36fff08fd3bfabf77a4069801`
>
> GitHub Release：[`v0.2.0-beta.1`](https://github.com/echo14670/wenjing-408-agent/releases/tag/v0.2.0-beta.1)
>
> 结论：**通过。公开站与官方 Windows 包已验证为同一候选，允许将本版本登记为“已上线、已独立验收”。**

## 一、基线修正

12 月 4 日中午报告的代码基线是 `573e7be`。当日下午团队继续合入 PR #59/#60/#61/#62，并冻结正式候选 `27c78b2`；之后 `main@82f22ac` 仅增加发布台账文档，没有应用代码变化。

因此本轮最终签署以 **`27c78b2`** 为准，不再引用 `573e7be` 的阶段性结论。

## 二、收尾任务

| 负责人 | 任务 | 最终状态 |
| --- | --- | --- |
| 周玘晖 | 搜题归一化 | **通过**。`12.`、`（12）`、`第十二题`、`第12题`、`第 12 题`、换行、`64B/64 B` 均命中原题；`64 B → 128 B` 返回 `similar`。 |
| 高一鹏 | 资料 60 秒等待与重试 | **通过**。后端等待上限 60 秒、前端 65 秒；超时提示、重试、跨页面预览和保存去重通过 Chromium/Edge。 |
| 林明亮 | 题库收尾 | **通过**。题库 85 题全部 `verified`，pending 0、disputed 0；COP009 和 DS021/COP021/OS022/NET021 已入库。 |
| Halloween | PR #55 答疑修复与 GLM 对照 | **通过并合并**。真实 `glm-5.3-flash` 同配置 5 组对照完成；直调引导泄底 1 次、问径 0 次。 |

## 三、正式候选验证

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 候选后端 pytest | **271 passed** | [official-backend-pytest.log](evidence-2026-12-05/official-backend-pytest.log) |
| 候选前端默认测试 | **339 条断言通过，0 失败** | [official-frontend-tests.log](evidence-2026-12-05/official-frontend-tests.log) |
| 候选生产构建 | 成功，254 modules | [official-frontend-build.log](evidence-2026-12-05/official-frontend-build.log) |
| 公开站 Beta API | **15/15 通过** | [online-beta-acceptance-27c.json](evidence-2026-12-05/online-beta-acceptance-27c.json) |
| 公开站发布档 | **18/18 通过** | [online-final-release-check.log](evidence-2026-12-05/online-final-release-check.log) |
| 官方 Windows 包发布档 | **19/19 通过** | [official-windows-release-check.log](evidence-2026-12-05/windows/official-windows-release-check.log) |

公开站 health 已返回：

- `build_commit=27c78b2d3e38f5b36fff08fd3bfabf77a4069801`
- `questions=85`
- `verified=85`
- `skipped=[]`
- `llm_model=Qwen/Qwen2.5-7B-Instruct`
- `/api/quiz/co-memory-01` 返回 200

## 四、真实模型

公开站真实 Qwen 链路通过：

- 直接讲解返回 200，工具结果为 `cache_lines=512, sets=128, group_bits=7, block_offset_bits=6, tag_bits=19`。
- 引导首次只给提示，工具结果为空，未提前公布最终答案。
- 主动查看后返回完整推导和工具结果。
- 公开站 Edge、Chromium 均完成真实 Qwen 答疑和三题小测。

原始回答见 [online-real-qwen.json](evidence-2026-12-05/online-real-qwen.json)。

现有 GLM 证据属于 PR #55 的同配置对照；`v0.2.0-beta.1` 发布口径明确为 SiliconFlow Qwen，两者不能混写成同一线上模型。

## 五、Windows 官方包

GitHub Release 资产：

- 文件：`wenjing-408-agent-v0.2.0-beta.1-windows.zip`
- 大小：1,279,898 字节
- SHA-256：`ee452f21d3002b2811e55716f018e70644081621223283cb2337bb731c2a9c70`
- `VERSION.json`：commit `27c78b2…`、questions 85、题库 SHA-256 `41d42ff3…`
- 112 个包内文件，具备 `start-wenjing.cmd`

从全新解压目录使用 Python 3.12 启动，成功加载 85 题、跳过 0。Edge 与 Chromium 通过：

- 搜索、推荐、停止生成、刷新恢复；
- 三题小测 A/B/B 得 2/3；
- 题干与选项复制、Markdown 下载；
- 学习记录、旧备份、未交卷和已交卷恢复；
- 资料超时重试、跨页预览和保存去重。

公开站与官方 Windows 包的 `index.html` SHA-256 均为：

`873E25CA1603C72C4B2A603B9D30CA1BA653750485C061245403B35ED73CB46A`

证据见 [windows/](evidence-2026-12-05/windows/) 与 [public/](evidence-2026-12-05/public/)。

## 六、发布记录

- Tag：`v0.2.0-beta.1`
- Release：预发布
- 公开站：已部署 `27c78b2`
- 回滚点：`wenjing-backend:backup-20261204-212340`（`9e9793a`）及对应静态资源备份
- 官方 Windows 包：已上传并与公开站静态资源一致

## 七、遗留边界

- 图片和扫描件 OCR 不在本版本范围，页面已说明限制。
- PR #59 已合并并进入 `27c78b2`，不属于未完成项。
- 本轮最终签收结论只覆盖 Alpha/Beta 既定主流程和官方发布资产，不扩展到课程要求的其他未声明功能。
