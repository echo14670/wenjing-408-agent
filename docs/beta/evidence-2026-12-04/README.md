# Beta 最终候选验收证据（2026-12-04）

> 基线：`main@573e7be`（PR #59 合并前）。以下原始日志与截图用于核对这次验收。

| 文件 | 内容 |
| --- | --- |
| `backend-pytest.log` | 后端 254 项通过 |
| `frontend-tests.log` | 前端 328 条断言通过 |
| `frontend-build.log` | 生产构建和资源哈希 |
| `beta-acceptance.json` | Beta API 15/15 |
| `release-check.log` | 本地候选发布档 18/18 |
| `online-release-check.log` | 公开站旧部署，7 项失败 |
| `workbench-browser.log` | 工作台入口、复制导出、窄屏 |
| `history-browser.log` | 历史与未交卷/已交卷小测恢复 |
| `materials-browser.log` | 资料超时重试和保存去重 |
| `candidate/` | 主候选停止生成和小测截图 |
| `windows/` | Windows 包构建、启动、发布档和双浏览器证据 |

Windows 包中的真实模型相关证据使用可控流式模型；PR #55 的真实 GLM 对照证据位于 `docs/alpha/evidence/beta-agent-glm-5.3-flash-head-to-head.json`。
