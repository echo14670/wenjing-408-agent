# /api/upload 上传解析接口说明

> 负责人：高一鹏（后端资料处理与工具接口）｜ v1 支持范围与调用/响应样例
> 契约以 [Apifox](https://hr124ptabw.apifox.cn/) 为准；本文说明支持范围与样例，便于联调与验收。

## 一、接口契约

| 项 | 值 |
| :--- | :--- |
| 方法 / 路径 | `POST /api/upload` |
| 请求格式 | `multipart/form-data`，键名 `file` |
| 响应 | `{ "task_id": str, "extracted_text": str, "failure_details": [] }` |

- `task_id`：本次导入任务 ID（`task_` + 随机串），前端用于追踪一次导入。
- `extracted_text`：提取出的全部纯文本（按页/幻灯片加 `【第N页】` 分隔标记）。
- `failure_details`：**字符串数组**，每项是一条自包含的失败描述（含页码/文件定位）；无失败时为空数组 `[]`。与前端 `normalize.asStringArray` 直接对齐。

---

## 二、支持范围（v1）

| 文件类型 | 处理方式 | 说明 |
| :--- | :--- | :--- |
| `.txt` `.md` `.markdown` | 直接读取（UTF-8，回退 GBK） | 无解析成本 |
| `.csv` | 按文本读取 | 不做结构化切题，留给前端预览 |
| `.json` | 题目数组抽取题干；否则返回可读 JSON | 切题/去重/核验留前端 |
| `.pdf`（含文字层） | `pypdf` 逐页提取文字层 | 每页加 `【第N页】` 标记 |
| `.pdf`（扫描/图片版） | 逐页返回失败项 | 不硬上 OCR，交视觉模型 |
| `.pptx` | `python-pptx` 提取文本框 | 依赖已加入 requirements.txt |
| 图片（png/jpg/jpeg/webp/bmp/tif/tiff） | 返回失败项 | 题图识别走 VLM，不在本接口做 OCR |

**明确不做**：题目切分、答案核验、图结构识别、图片 OCR。这些是前端预览/修正与视觉模型的职责。

---

## 三、限制与边界

| 项 | 默认值 | 配置 |
| :--- | :--- | :--- |
| 单文件大小上限 | 20MB | `.env` 的 `MAX_UPLOAD_BYTES` |
| 允许的扩展名 | 见上表 | `.env` 的 `ALLOWED_UPLOAD_EXTENSIONS`（逗号分隔） |
| 超限 / 空文件 / 不支持类型 | 返回 413 / 400 / 415 | 见下方失败样例 |
| 单页失败 | 不影响其他页 | 成功页正常输出，失败页进 `failure_details` |
| 提取等待上限 | 60 秒 | `.env` 的 `PARSE_TIMEOUT_SECONDS`；超时返回 504 `parse_timeout` |
| 受控慢响应钩子 | 关闭 | `.env` 的 `PARSE_TEST_HOOK_ENABLED=true` 后接受 `X-Parse-Delay-Seconds` |

### 3.1 60 秒等待、超时重试与去重（β）

- 解析在工作线程执行（`anyio.to_thread`），不阻塞事件循环；`anyio.fail_after` 控制 60 秒上限，超时立即返回 504，后台线程结果被丢弃（解析为纯计算、无副作用）。
- 前端请求窗口为 65 秒（`UPLOAD_TIMEOUT_MS`），覆盖统一客户端默认的 10 秒，保证后端 504 先返回。
- 前端用递增 `importSeq` 与 `AbortController` 识别并忽略过期响应；超时后用**同一文件**重试。
- 用户确认才写入；`addFromUpload` 按标题、类型与切片内容去重，同一文件重试成功后确认只保留一份资料。
- 界面区分四态：正在提取、可预览（含部分页面提取失败）、超时可重试、普通错误。

---

## 四、调用样例（curl）

```bash
# 上传含文字层的 PDF
curl -F "file=@notes.pdf" http://localhost:8000/api/upload

# 上传文本 / Markdown
curl -F "file=@chapter.txt" http://localhost:8000/api/upload

# 上传题图（返回失败项，交视觉模型）
curl -F "file=@question.png" http://localhost:8000/api/upload
```

---

## 五、正常样例（响应 JSON）

**文字型 PDF（含文字层）**

```json
{
  "task_id": "task_e281d6a7747c",
  "extracted_text": "【第1页】\nCache 地址划分：行数 = 容量 ÷ 块大小；…",
  "failure_details": []
}
```

**纯文本 TXT**

```json
{
  "task_id": "task_989cb21e38a5",
  "extracted_text": "这是第一行\n这是第二行 408",
  "failure_details": []
}
```

**JSON 题库（题目数组抽取题干）**

```json
{
  "task_id": "task_abc123456789",
  "extracted_text": "【第1题】\n某计算机按字节编址…\n\n【第2题】\n…",
  "failure_details": []
}
```

---

## 六、失败样例

**空文件 → `400`**

```json
{ "detail": { "code": "empty_file", "message": "文件为空" } }
```

**超限 → `413`**

```json
{ "detail": { "code": "file_too_large", "message": "文件超过大小限制（上限 20MB）" } }
```

**不支持类型 → `415`**

```json
{ "detail": { "code": "unsupported_type", "message": "不支持的文件类型：.bin" } }
```

**扫描版 PDF（无文字层）→ 200 + 失败项**

```json
{
  "task_id": "task_xxxxxxxxxxxx",
  "extracted_text": "",
  "failure_details": [
    "第1页：未提取到文本（可能为扫描图片页），需视觉模型/OCR 处理"
  ]
}
```

**纯图片 → 200 + 失败项**

```json
{
  "task_id": "task_xxxxxxxxxxxx",
  "extracted_text": "",
  "failure_details": [
    "question.png：图片需视觉模型/OCR 识别，未在本接口内处理，请走题图识别流程"
  ]
}
```

**部分页失败（成功页正常输出，失败页进 failure_details）**

```json
{
  "task_id": "task_xxxxxxxxxxxx",
  "extracted_text": "【第1页】\n…正文…",
  "failure_details": [
    "第3页：未提取到文本（可能为扫描图片页），需视觉模型/OCR 处理"
  ]
}
**提取超时 → 504（前端可重试）**

```json
{
  "detail": {
    "code": "parse_timeout",
    "message": "资料提取超过 60 秒未完成，请重试"
  }
}
```

---

## 七、依赖配置

- `backend/requirements.txt` 新增：`python-multipart`（form-data 解析）、`pypdf`（PDF 文字提取）、`python-pptx`（PPTX 提取）。
- `backend/.env.example` 新增：`MAX_UPLOAD_BYTES`（大小上限）、`ALLOWED_UPLOAD_EXTENSIONS`（扩展名白名单）。

---

## 八、可执行样例（测试）

`backend/tests/test_upload_api.py` 提供 9 个可执行用例，覆盖文字 PDF、扫描 PDF、损坏 PDF、文本、JSON、图片、不支持类型、空文件、超时；`tests/test_upload_timeout.py` 另覆盖 60 秒超时、受控慢响应与测试钩子（用短时长模拟，避免真实等待），可直接 `pytest tests/test_upload_api.py tests/test_upload_timeout.py` 验证。

---

## 九、前端资料本地闭环与交换格式（materials-exchange v1）

`/api/upload` 只负责把文件解析成 `extracted_text`，**不建后端资料库**。资料的保存、切片、往返闭环全部在浏览器端完成，与本接口的衔接关系如下：

```
文件 → POST /api/upload → extracted_text
        → 前端切片（chunkMaterial）→ localStorage（wenjing:materials:v1）
        → /api/chat 时以 context_chunks 透传（后端只拼装，不落库）
```

### 9.1 交换文件结构（导入/导出，纯前端，不经过后端）

```json
{
  "format": "wenjing-materials",
  "version": 1,
  "exported_at": "2026-11-13T08:00:00.000Z",
  "items": [
    {
      "material_id": "mat_xxx",
      "title": "操作系统笔记",
      "file_type": "pdf",
      "created_at": "2026-11-01T00:00:00.000Z",
      "extracted_text": "……原始正文……"
    }
  ]
}
```

- 顶层固定 `format="wenjing-materials"`、`version=1`、`exported_at`、`items`；item 仅含 `material_id/title/file_type/created_at/extracted_text` 五个字段，`chunks` 不参与导入（以 `extracted_text` 重新切片，统一口径）。
- 导出只含资料本身，禁止包含聊天记录、模型 Key、其他 localStorage 数据。

### 9.2 导入流程与五类异常

导入采用「解析校验 → 预览（条数/重复/错误摘要）→ 用户确认后写入」，取消不改动任何数据：

| 异常类型 | 处理 |
| :--- | :--- |
| 损坏 JSON | 整体拒绝，提示无法解析 |
| 版本不支持 | 整体拒绝（`version` 非 1） |
| 结构错误 | 整体拒绝（`format` 不符或 `items` 缺失） |
| 空正文 | 该条计入无效，不写入 |
| 部分无效 | 有效条目正常导入，无效条目列出原因 |

### 9.3 去重与 ID 补全

- 按 `material_id` 与正文摘要（djb2 哈希，忽略空白）双重判重；命中任一即视为重复，**跳过不覆盖**。
- 缺失 `material_id` 的条目按正文摘要补全为 `mat_<digest>`；同一文件内部也做去重。
- 验收往返：导出 → 清空 → 导入 → 刷新，资料仍在，且答疑侧 `contextFor` 可读取并随 `/api/chat` 的 `context_chunks` 发送。

前端实现：`src/utils/materialExchange.js`、`src/store/materials.js`、`src/views/MaterialsView.vue`；单测见 `scripts/test-material-exchange.mjs`（21 项）。

### 9.4 科目归类与按科引用（β 选做）

- 导入预览时由 `suggestSubject` 按关键词给出四科（ds/co/os/cn）或「其余资料」（other）的建议，可手动改选；确认后科目随资料保存。
- `contextFor(query, { subject })` 只在该科资料内选取片段；该科无资料时返回空数组，界面提示暂无结果。
- 需跨科引用时由调用方显式传 `allowCrossSubject: true` 才回退到全部资料，默认不跨科。
- 早于本版本、无 subject 字段的资料按 other 处理，旧备份可正常加载。
- 纯函数实现：`src/utils/subjects.js`；单测见 `scripts/test-subjects.mjs`。
