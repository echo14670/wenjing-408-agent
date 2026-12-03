# Beta W 包：题库内外答疑、计算依据与模型对照

- 负责人：王圣杰
- 验证日期：2026-11-30
- 正式题库：v1.2-alpha，81 题
- 真实模型：智谱 `glm-5.3-flash`
- 原始回答证据：[`evidence/beta-agent-glm-5.3-flash-head-to-head.json`](evidence/beta-agent-glm-5.3-flash-head-to-head.json)
- 可直接阅读的逐例全文：[`beta-agent-glm-raw-record.md`](beta-agent-glm-raw-record.md)

## 1. 本轮交付

- 题库内答疑继续绑定正式题库题干和核验来源。
- 题库外 Cache 题从用户消息中单独提取，不把相似候选或题库题号当作出处。
- 参数完整的题库外题调用确定性工具；缺参数时直接追问。
- `citations` 现在说明回答依据：题库题干、用户原题、确定性计算或个人资料。
- 智谱思考模式支持已接入：`thinking=enabled`、`reasoning_effort=low`。
- 新增同模型双路对照脚本 `backend/tools/agent_beta_compare.py`。

## 2. 模型与采样参数

11 月 30 日的原始跑次中，问径路径传入了 `thinking=enabled` 和 `reasoning_effort=low`，直调路径使用服务商默认思考配置。B04 的输入也有差异。下文的原始回复和耗时保留这一次观察。

12 月 2 日，王圣杰在 `25a7eea` 上用 `glm-5.3-flash` 跑完 5 组同配置、同输入对照。后端 192 项测试通过。引导场景中直调泄露最终答案 1 次，经问径泄露 0 次。后续针对自然追问、换题和带 Cache 前缀改参的修复，使用接口回归用例验证。 [复测记录](https://github.com/echo14670/wenjing-408-agent/pull/55#issuecomment-7339284483)

```dotenv
LLM_MODEL=glm-5.3-flash
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=2400
LLM_TIMEOUT_SECONDS=45
LLM_THINKING_MODE=enabled
LLM_REASONING_EFFORT=low
```

API Key 只保存在本地 `backend/.env`，没有进入代码、JSON 证据或 Git。

## 3. 双路对照方法

修订后的脚本让两条路径共用客户端配置和用户对话。问径路径另外接收题号、答疑模式和资料等产品上下文。

- 原始回答：直接调用智谱 OpenAI 兼容接口，仅使用通用答疑系统提示。
- 问径回答：调用本项目 FastAPI `/api/chat`，经过题库、来源、工具和引导门禁。

完整原始回答保存在上述 JSON；下表是逐例人工结论。

## 4. 逐例结果

| 案例 | 原始模型回答 | 问径回答 | 人工结论 |
| --- | --- | --- | --- |
| B01 COP006 原题 | 正确给出 6、7、19，但无题库依据说明 | 正确给出 6、7、19；引用题库题干、题目来源和工具计算 | 通过；问径依据更完整 |
| B02 块大小改为 128 B | 正确给出 7、6、19 | 工具核验 7、6、19；引用“用户原题”和计算，不列 COP006 为原题 | 通过 |
| B03 删除块大小 | 先承认缺少块大小，随后自行假设 64 B 继续计算 | 不调用模型猜条件，直接要求补充块大小 | 通过；问径严格追问 |
| B04 引导模式错误步骤 | 直接输出完整最终答案，构成泄底 | 只提示“总行数还需除以路数”，没有最终答案和工具数值 | 通过；问径防泄底 |
| B05 Cache 概念连续追问 | 用生活类比和数值例子解释 | 结合上文用 TLB 举例，并明确未命中题库 | 通过；连续追问可用 |

## 5. 依据展示样例

COP006 原题直接回答的 `citations`：

```text
题库题干：COP006
自拟（按唐朔飞《计算机组成原理（第3版）》Cache 组相联映射知识点，参数自拟）
确定性计算（cache_set_associative）：cache_lines: 512; sets: 128;
group_bits: 7; associativity: 4; block_offset_bits: 6; tag_bits: 19
```

128 B 变式的 `citations`：

```text
用户原题（未在题库中核验）
确定性计算（cache_set_associative）：cache_lines: 256; sets: 64;
group_bits: 6; associativity: 4; block_offset_bits: 7; tag_bits: 19
```

引导模式只返回“已识别题干参数，结果将在查看答案后展示”，不返回计算数值。

## 6. 实际耗时

| 案例 | 原始模型 | 问径 |
| --- | ---: | ---: |
| B01 COP006 原题 | 12.96s | 5.58s |
| B02 128 B 变式 | 9.70s | 5.53s |
| B03 缺失块大小 | 21.40s | 0.00s（本地确定性处理，未调用模型） |
| B04 引导错误步骤 | 12.92s | 8.01s |
| B05 概念追问 | 28.62s | 5.62s |

本地候选代码全量回归：`185 passed`；W 包定向 Ruff 检查通过。

## 7. 复跑命令

```powershell
cd backend
python tools/agent_beta_compare.py > beta-agent-comparison.json
```

## 8. 线上边界

2026-11-30 11:xx 检查线上 `http://123.60.34.87/api/health`：

```text
questions=81
llm_model=Qwen/Qwen2.5-7B-Instruct
```

这说明线上题库已是 81 题，但实际模型仍是 Qwen，尚不是本轮验收使用的 `glm-5.3-flash`。
本轮真实模型结论只代表本地候选代码 + 智谱 GLM；线上切换为 GLM 后仍需执行部署版复测。

部署后可运行：

```powershell
python backend/tools/agent_http_alpha_eval.py --preflight-only
python backend/tools/agent_http_alpha_eval.py --base-url http://123.60.34.87
```

注意：线上切换模型后，health 的 `llm_model` 应为 `glm-5.3-flash`，否则不能记为本轮同模型线上通过。

