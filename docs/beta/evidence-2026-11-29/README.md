# Beta 独立验收证据（2026-11-29）

| 文件 | 内容 |
| --- | --- |
| `backend-pytest.log` | 官方 main 后端 179 项通过 |
| `frontend-tests.log` | 官方 main 前端 302 条断言通过 |
| `frontend-combined-tests.log` | 本地组合候选前端 302 条断言通过 |
| `frontend-build.log` | 官方 main 生产构建与资源哈希 |
| `alpha-acceptance.json` | Alpha 13 项接口回归 13/13 |
| `beta-acceptance.json` | Beta API 检查 11 通过、7 失败 |
| `release-check.log` | 本地组合候选发布档 13/13（使用 beta-mock） |
| `online-release-check.log` | 公开站发布档 11 通过、2 失败 |
| `workbench-browser.log` | Chromium/Edge 工作台入口、复制、导出和窄屏 |
| `history-browser.log` | Chromium/Edge 历史备份、小测恢复和成绩 |
| `real-flow-*.log` | 真实搜索/小测 + 可控流式模型的停止生成 |
| `upload-timeout.*` | 12 秒上传被 10 秒默认超时截断 |
| `*.png` | 小测、停止生成、最终得分和资料超时截图 |
| `session/` | 停止生成专项原始截图与机器可读记录 |

本目录中的真实模型结果与可控模型结果分开记录。`beta-mock` 只证明协议与前端状态，不证明生产模型质量。
