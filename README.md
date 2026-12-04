# 问径 · 408 智能体

> 面向 408 考研学生的搜题与答疑助手，提供题库精准检索、AI 引导式追问和本地资料解析。

当前阶段：仓库初始化与并行开发准备。

## 核心资源

- [项目总览（腾讯文档）](https://docs.qq.com/markdown/DYXBPbEdYWGtHYkVC)
- [开发交接与执行指南（腾讯文档）](https://docs.qq.com/markdown/DYWpLVFZ0dVZ3aGJh)
- [开发基准与设计规范（腾讯文档）](https://docs.qq.com/markdown/DYVZUc3RMUmJXVXFD)
- [Apifox API 契约](https://hr124ptabw.apifox.cn/)

## 仓库结构

```text
project-root/
├── frontend/                 # 前端项目
│   ├── public/               # 静态资源
│   ├── src/api/              # 请求封装
│   ├── src/assets/           # 图片与全局样式
│   ├── src/components/       # 公共组件
│   ├── src/router/           # 路由配置
│   ├── src/store/            # 状态管理
│   ├── src/utils/            # 工具函数
│   └── src/views/            # 核心页面
├── backend/                  # 后端项目
│   ├── app/api/              # 路由接口
│   ├── app/core/             # 配置
│   ├── app/schemas/          # 数据校验
│   ├── app/services/         # 业务逻辑
│   ├── data/questions.json   # 题库资产
│   └── tests/                # 后端测试
├── docs/                     # 交付文档
├── .gitignore
├── docker-compose.yml
└── README.md
```

## 协作规则

- `main` 是受保护主干，禁止直接 push。
- 开发分支使用 `feature/<scope>`，完成后通过 Pull Request 合入 `main`。
- PR 至少获得 1 个批准，由 TL 负责最终合并。
- 提交信息使用 `type: description`，例如 `feat: 新增检索接口`、`fix: 修复上传异常`。
- 接口字段和返回结构以 Apifox 为准。修改契约前必须报备 TL，并同步更新 Apifox。
- 禁止提交 `.env`、API Key、个人凭据和本地工作区文件。

## 快速开始

克隆仓库：

```powershell
git clone https://github.com/echo14670/wenjing-408-agent.git
cd wenjing-408-agent
```

### 后端（检索与答疑链路已就绪）

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt     # macOS / Linux：source .venv/bin/activate 后 pip install
copy .env.example .env                             # 按需修改阈值，.env 不要提交
.venv\Scripts\python -m uvicorn main:app --reload --port 8000
```

- 自检：`http://localhost:8000/api/health`（题目数、科目分布、核验状态、脏数据明细）
- 接口文档：`http://localhost:8000/docs`
- 测试：`pytest`（在 `backend` 目录下执行，113 条用例）
- Agent 接口：`POST /api/chat`，状态见 [docs/progress-agent-wangshengjie.md](docs/progress-agent-wangshengjie.md)
- Agent 质量、固定案例对比和模型配置见 [docs/agent-quality-report.md](docs/agent-quality-report.md)
- Alpha 正式题库适配与 12 个固定案例见 [docs/alpha/agent-evaluation.md](docs/alpha/agent-evaluation.md)
- 推荐接口 `POST /api/recommend`，召回规则见 [docs/bank-integration-and-recommend.md](docs/bank-integration-and-recommend.md)

题库资产与工具：

| 命令 | 用途 |
| --- | --- |
| `python tools/convert_questions.py stats data/questions.json` | 载入统计（题数 + 字段完整性 + 健康问题） |
| `python tools/convert_questions.py convert 源文件.json data/questions.json` | 源表转标准题库（中英列名自动映射） |
| `python tools/calibrate_threshold.py data/questions.json --report ../docs/threshold-calibration.md` | 阈值校准（输出安全区间） |

- `backend/data/questions.json`：当前运行题库 85 题（由 `backend/data/source-bank.json` 生成）
- `docs/questions.json`：同一批 85 题的归档产物
- `data/questions.sample.json`：16 题回归基线（含已核验的 Cache 基准题 Q001）

三态判定口径与阈值调优见 [docs/question-bank-design.md](docs/question-bank-design.md)，
题库接入 / 载入统计 / 推荐接口见 [docs/bank-integration-and-recommend.md](docs/bank-integration-and-recommend.md)，
阈值校准明细见 [docs/threshold-calibration.md](docs/threshold-calibration.md)。

### 前端

在另一个终端启动前端，打开 http://127.0.0.1:5173。

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

### 在本机切换答疑模型

在 `backend/.env` 中加入以下两项。前端地址使用其他端口时，对应修改 `CORS_ORIGINS`。

```dotenv
MODEL_PROFILES_FILE=.local/model-profiles.json
CORS_ORIGINS=http://127.0.0.1:5173
```

从 `backend` 目录启动后端，使用 `--host 127.0.0.1`。

打开旧版界面左下角的「模型配置」。远程 API 使用 OpenAI 兼容的 HTTPS 地址和 API 密钥。
本地模型需在后端所在机器上运行，Ollama 可使用 `http://127.0.0.1:11434/v1`。
可获取可用模型或手工填写模型 ID，测试连接后选择「保存并使用」。下一条答疑使用当前选择，也可以切回「后端默认」。

模型配置通过回环地址访问。路径可选已忽略的 `backend/.local/`，或本机仓库之外的目录。配置文件含密钥，存放在本机。保持 `MODEL_PROFILES_FILE` 为空时，部署继续使用环境变量中的默认模型。

## 环境变量

- 前端本地配置使用 `frontend/.env.development`。
- 后端复制 `backend/.env.example` 为 `backend/.env` 后填写本地值。
- 默认模型的密钥保存在本地 `.env`。通过界面录入的密钥由本机后端保存。
- Agent 默认使用 DeepSeek OpenAI 兼容接口；本地填写 `LLM_API_KEY`，默认模型为 `deepseek-flash`。

## 部署

测试/演示环境地址：http://123.60.34.87/
