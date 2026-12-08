# TrialGuild · 自改进 Agent RAG

一个**自改进的多专家 Agent RAG 系统**，用于临床试验方案（入排标准）的生成、五维评估与迭代进化。

> 知识库（PubMed / FDA / Belmont / 合成 MIMIC-III）→ 多专家 guild 内循环 → 五维评估 → 诊断 + 架构师外循环进化 → 帕累托前沿

## 它能做什么

输入一句话试验需求（例如某种药 + 目标疾病 + 人群 + 关键条件），系统会：

1. **检索证据**：从 PubMed 摘要、FDA 指南、Belmont 伦理报告、合成 MIMIC-III 电子病历库取相关材料；
2. **多专家协作**：规划者（planner）拆解任务，医学研究员 / 患者队列分析员 / 伦理专家并行产出，综合者（synthesizer）合成最终入排标准；
3. **五维评估**：科学性、合规性、伦理性（LLM 评判）+ 可行性（据入排标准实时查询病历库估算可招募人数）+ 简洁性；
4. **自我改进**：诊断官找出最弱维度，架构师做**最小增量变异**生成新一代 SOP，重新评估；
5. **帕累托前沿**：输出历代版本的帕累托最优集与可视化（散点 / 平行坐标 / 雷达 / 进化甘特图）。

## 架构

```
pipeline.py                  # 端到端流水线：run_pipeline(cycles, request) -> dict
  ├─ knowledge.py            # 知识库构建 + FAISS 向量检索
  ├─ agents.py               # guild 内循环（LangGraph 线性图）+ text-to-SQL 专家
  ├─ evaluation.py           # 五维评估（feasibility 随入排标准阈值动态重算）
  ├─ evolution.py            # 外循环：诊断官 + 架构师 + SOP 基因池
  ├─ pareto.py               # 帕累托前沿 + matplotlib 可视化
  ├─ llm_client.py           # DeepSeek 云端客户端（chat + 结构化输出）
  └─ config.py               # 路径 / 模型映射 / LLM 工厂（deepseek|local 双后端）

backend/                     # FastAPI 后端（:8000）
  └─ app/api/routes/v1/      # health / run(SSE 流式) / results / artifacts
web/                         # Next.js 15 前端（:3000）
deploy/dsh-proxy/            # DSH 环境反向代理插件（可选，见下）
start-all.sh                 # 一键启动前后端
```

## 快速开始

### 0. 前置

- Python 3.10+
- Node.js 18+（前端）
- （可选）本机 [ollama](https://ollama.com)，用于 RAG 的 embedding（`bge-m3`）

### 1. 安装

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# 后端额外依赖
.venv/bin/pip install "fastapi>=0.115,<0.140" "uvicorn[standard]>=0.30" "pydantic-settings>=2.5"

cd web && npm install
```

或直接 `./start-all.sh --setup`。

### 2. 配置

```bash
cp .env.example .env
# 编辑 .env：填 DEEPSEEK_API_KEY（chat 模型默认走云端 deepseek-flash）
```

| 变量 | 说明 | 默认 |
| --- | --- | --- |
| `GUILD_LLM_BACKEND` | `deepseek`（云端）/ `local`（本机 qwen2.5:3b） | `deepseek` |
| `DEEPSEEK_API_KEY` | DeepSeek 平台密钥（`deepseek` 后端必填） | 空 |
| `DEEPSEEK_MODEL` | 云端模型 | `deepseek-flash` |
| `GUILD_EMBED_MODEL` | 向量化模型（本机 ollama） | `bge-m3` |
| `ENTREZ_EMAIL` | NCBI 抓 PubMed 用 | `researcher@example.com` |

### 3. 启动

```bash
./start-all.sh            # 后端 :8000 + 前端 :3000（dev）
./start-all.sh --prod     # 前端生产模式
```

浏览器打开 <http://localhost:3000>，输入试验需求（留空用内置 T2DM + CKD 案例），点「运行流水线」，结果会实时流式显示。

> 独立部署时前端无 basePath 前缀；如需挂载到某个前缀，构建时设
> `NEXT_PUBLIC_BASE_PATH=/你的前缀 npm run build`（见 `web/next.config.ts`）。

### 4. 命令行跑（无前端）

```bash
.venv/bin/python main.py --cycles 2 --request "Draft inclusion/exclusion criteria for ..."
```

## 在 DSH 环境里透出 Web 应用

本仓库在 DSH（DeepSeek Harness）环境里运行时，用户浏览器只能访问 DSH 界面所在的 3080 端口。`deploy/dsh-proxy/` 是一个 DSH 插件，把 `/medagent` 前缀反向代理到 Next.js(3000)。

```bash
# 先起后端 + 前端（--prod），再注入反代插件
cd deploy/dsh-proxy
# 经 DSH 注入器安装（见 DSH 文档），注册 /medagent 前缀
```

前端构建时带上 `NEXT_PUBLIC_BASE_PATH=/medagent`，即可经 `http://<host>:3080/medagent` 访问。

## 目录说明（已忽略）

- `data/`：知识库与合成 MIMIC-III（首次运行自动生成，可重新抓取）
- `outputs/`：每次运行的结果 JSON 与图表
- `logs/`：服务日志

## 参考

- 原型思路来自公众号文章《构建自改进的 Agent RAG 系统》（<https://mp.weixin.qq.com/s/R3EpMJwzm1BJeaSBYUWVGA>）。
- 本实现把文章中的 70B/8B/7B 大模型适配为：chat → 云端 `deepseek-flash`（或本机 `qwen2.5:3b`）、embedding → 本机 `bge-m3`。

## License

[MIT](./LICENSE)
