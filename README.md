# Co-Scientist

面向科研假设生成、审查、竞赛排序与演化的多智能体工作台。本项目基于
[Kaimen-Inc/Co-Scientist](https://github.com/Kaimen-Inc/Co-Scientist) 二次开发，
增加了 Paper-First / Precision Instrument 双主题前端、Live SSE 监控和
Agent-RL 实验设计工作流。

Co-Scientist 自己运行 Agent、工具调用和 SQLite 任务队列；**pi 仅作为可选的
NBU Provider 配置来源，不参与科研执行**。

## 核心能力

- **六类科研 Agent**：Generation、Reflection、Ranking、Evolution、Proximity、Meta-review。
- **研究闭环**：自然语言目标 → 文献与假设 → 批判审查 → Elo 对战 → 演化 → 综合报告。
- **新研究工作台**：直接创建真实会话，选择 General 或 Agent-RL 工作流，设置预算、
  初始假设数量和运行时间。
- **三种研究视图**：Tournament 天梯榜、Evolution 谱系、Meta-Review 论文式报告。
- **证据检视器**：查看 Reflection、Matchups 和 Citations，并与选中的假设联动。
- **Live SSE**：监控真实数据库会话、Agent 状态和结构化事件，支持暂停、恢复与报告导出。
- **Simulation**：纯前端演示回放，不调用 LLM、不连接 SSE、不写入研究数据库。
- **Agent-RL 扩展**：生成受控、可证伪的实验方案，并可评估外部实验产生的真实 JSON 结果。

## 工作台快速开始

### 1. 安装

推荐 Python 3.11–3.13：

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. 配置模型

默认使用 OpenRouter：

```bash
cp .env.example .env
# 在 .env 中配置 OPENROUTER_API_KEY，或选择其他 Provider。
```

也可以在项目根目录创建 `co-scientist.toml`。该文件已加入 `.gitignore`，用于保存
个人 Provider、模型和预算选择，不应提交凭据。

支持两类后端：

| 类型 | Provider 示例 | 要求 |
|---|---|---|
| API | `openrouter`、`anthropic`、`openai`、`gemini`、`openai_compatible` | 相应 API 凭据 |
| 本地订阅 CLI | `claude_cli`、`codex_cli` | CLI 已安装并完成登录 |

切换 Provider 时应同时检查 `[models]` 中的全部模型 ID，避免沿用其他供应商的默认模型。

### 3. 初始化与检查

```bash
co-scientist init
co-scientist doctor
```

`init` 创建数据目录并应用 SQLite migrations；`doctor` 检查后端与 MCP 握手，
不会发起真实模型研究。

### 4. 启动工作台

```bash
co-scientist serve --host 127.0.0.1 --port 7878
```

打开 `http://127.0.0.1:7878/`，点击 **New Research**：

1. 填写 **Research Goal**。
2. 可选填写 **Constraints / Context**。
3. 选择 General 或 Agent-RL 工作流。
4. 设置预算、初始假设数和 wall-clock 时间上限。
5. 点击 **Launch Session**。

创建成功后，页面自动进入：

```text
/?mode=live&session_id=<session_id>
```

并加载真实快照、刷新会话列表和订阅 SSE。

### 5. Docker 部署

镜像使用 Python 3.12，SQLite 数据持久化在 `./data`，容器监听 `7878`。
`deploy/` 和 `data/` 均已加入 `.gitignore`：前者保存机器专属配置和密钥，后者保存
SQLite、研究 artifacts 和向量索引。`deploy/co-scientist.toml` 是必需的；
`deploy/llm.env` 可选，但未配置密钥时只能浏览工作台，启动真实研究会返回认证错误。

```bash
mkdir -p deploy data
cat > deploy/llm.env <<'EOF'
OPENAI_API_KEY=你的-OpenAI-compatible-API-key
EOF
```

再创建 `deploy/co-scientist.toml`，按需修改 endpoint 和模型：

```toml
[storage]
data_dir = "/app/data"

[llm]
provider = "openai_compatible"

[llm.openai]
base_url = "https://newapi.520837.xyz/v1"

[models]
parse_goal = "glm-5.3"
generation = "glm-5.3"
reflection = "glm-5.3"
evolution = "glm-5.3"
ranking_pairwise = "glm-5.3"
ranking_debate = "glm-5.3"
ranking_priority = "glm-5.3"
metareview_feedback = "glm-5.3"
metareview_final = "glm-5.3"
classifier = "glm-5.3"
judge = "glm-5.3"
experimentation = "glm-5.3"

[embeddings]
provider = "hash"
```

首次部署直接克隆仓库；部署配置不会随 `git pull` 被覆盖：

```bash
git clone -b main https://github.com/Olg1erdzz/CO-SCIENTIST.git AI4S
cd AI4S
# 创建上述 deploy/co-scientist.toml 和 deploy/llm.env
docker compose up -d --build
docker compose exec co-scientist co-scientist init
# 配置有效密钥后运行；缺少密钥时该检查按预期返回非零。
docker compose exec co-scientist co-scientist doctor
```

后续源码更新使用 fast-forward pull，然后重建镜像：

```bash
git pull --ff-only
docker compose up -d --build
```

查看状态和日志：

```bash
docker compose ps
docker compose logs -f --tail 100
```

默认只绑定到服务器回环地址，访问 `http://127.0.0.1:7878/`；远程访问请通过
SSH 端口转发或 HTTPS 反向代理，不要把无认证的 API 直接暴露到公网。
不要从多个进程同时操作同一份 SQLite 数据库。

需要接入现有 Caddy 网络时，先创建网络并显式叠加配置：

```bash
docker network create co-scientist-web  # 已存在则跳过
docker compose -f compose.yaml -f compose.caddy.yaml up -d --build
```

容器镜像不包含宿主机的 `claude` / `codex` CLI 登录态，因此部署配置应使用
`openrouter`、`openai`、`openai_compatible` 等 API provider，而不是
`claude_cli` / `codex_cli`。同理，`ollama` 的 `localhost` 指向容器自身，
连接宿主机 Ollama 时需要额外配置可达地址。

使用原 NBU Provider 时，将 `deploy/co-scientist.toml` 中的 `[llm]` 设置为
`provider = "nbu"`，并在 `[models]` 配置 NBU 实际支持的模型。新建本地
`deploy/nbu.compose.yaml`，把 pi 的 Provider 配置**只读挂载**进容器，不复制密钥：

```yaml
services:
  co-scientist:
    environment:
      PI_MODELS_CONFIG: /run/pi-models/models.json
    volumes:
      - ~/.pi/agent/models.json:/run/pi-models/models.json:ro
```

```bash
docker compose -f compose.yaml -f deploy/nbu.compose.yaml up -d --build
```

NBU 使用校园网私网地址时，宿主机和 Docker 网络必须能够访问该地址；本测试在
校园网内通过只读挂载运行了真实 `deepseek-v4-flash` 会话。会话完成目标解析、
假设生成、Reflection、Tournament 入池和实验设计，并生成报告。模型产物质量仍需
检查：该最小测试中一条假设为 `placeholder`，报告也明确标注证据不足，不能把
`status=done` 当成研究结论有效。

可用 `n_initial=2`、`wall_clock_seconds=300`、`budget_usd=1` 做最小真实测试，
这会实际调用模型；确认无需继续运行后执行 `docker compose down`。

### 6. 监测研究

| 区域 | 内容 |
|---|---|
| 顶部指令栏 | 当前会话、SSE 状态、Pause / Resume / Disconnect |
| Pipeline & Telemetry | Agent 状态和任务数量 |
| Tournament | 假设、Elo、胜负和评分 |
| Evolution | 假设父子关系与演化分支 |
| Meta-Review | 最终研究报告；未生成时显示明确空态 |
| Evidence Inspector | 当前假设的审查、对战与引用 |
| 底部日志 | 最新事件与结构化 Agent 日志 |

**Disconnect 只断开浏览器监控，不会终止后端研究。** Pause / Resume 才是真实会话控制。

快捷键：

- `J` / `K`：上下选择假设
- `1` / `2` / `3`：切换 Tournament / Evolution / Meta-Review
- `` ` ``：展开或收起日志
- `Esc`：关闭日志或 New Research 面板
- `Ctrl/Cmd + Enter`：在创建面板中提交研究

## 创建会话 API

```http
POST /api/sessions
Content-Type: application/json
```

```json
{
  "goal": "How can verifiable process rewards improve long-horizon tool-use agents?",
  "preferences": "Prefer small reproducible held-out evaluations",
  "budget_usd": 10,
  "n_initial": 2,
  "wall_clock_seconds": 3600,
  "workflow_mode": "agent_rl"
}
```

成功返回 `201`：

```json
{"session_id": "ses_...", "status": "running"}
```

字段约束：

| 字段 | 约束 | 省略时默认值 |
|---|---|---|
| `goal` | 非空白，最多 20,000 字符 | 必填 |
| `preferences` | 最多 20,000 字符 | 空字符串 |
| `budget_usd` | `>= 1` | `cfg.run.budget_usd` |
| `n_initial` | `1–10` | `3` |
| `wall_clock_seconds` | `>= 300` | `cfg.run.wall_clock_seconds` |
| `workflow_mode` | `general` / `agent_rl` | `general` |

未知字段会被拒绝；参数错误返回带字段位置的 `422`。旧 `POST /sessions/new`
复用同一创建逻辑，旧 `GET /sessions/new` 重定向至工作台。

## Agent-RL 工作流

```text
Generation → Reflection → Experimentation → Ranking → Evolution → Meta-review
                              │
                    外部真实结果 JSON → ValidateResults
```

Agent-RL 增强包括：

- 明确的算法干预、匹配 baseline 和可观察预测。
- 检查因果可识别性、公平对照、rollout budget、held-out generalization 和 reward hacking。
- 生成最小可证伪实验，包括多随机种子、控制变量和支持/反驳标准。
- 使用真实实验结果进行 `supports` / `refutes` / `inconclusive` 评估。

**重要限制：Agent-RL 模式不会自动训练模型、运行 GPU benchmark 或生成真实测量值。**
当前自动完成的是研究、实验设计和综合报告；真实实验需要在外部执行，再将结果 JSON
接入 `ValidateResults`。不得将 Simulation、LLM 推测或 Demo 数据当作实验结果。

## NBU 配置（可选）

在 `co-scientist.toml` 中设置：

```toml
[llm]
provider = "nbu"
```

运行时从 `~/.pi/agent/models.json` 的 NBU Provider 配置读取 `baseUrl` 和凭据，
转换为 OpenAI-compatible 后端。可使用 `PI_MODELS_CONFIG` 指定其他配置文件，或用
`NBU_API_KEY` 覆盖凭据。凭据不会复制到项目配置或 session snapshot。

NBU 示例模型配置可参考项目中的 Provider 设置；模型必须支持相应的结构化 tool call。
如果请求超时或后台异常，应检查 endpoint 连通性、凭据和模型可用性，而不是单纯增加预算。

## CLI 研究

```bash
co-scientist run "你的研究问题" \
  --n 2 --wall-clock 3600 --budget-usd 10

co-scientist list
co-scientist status <session_id>
co-scientist pause <session_id>
co-scientist resume <session_id>
co-scientist abort <session_id>
co-scientist report <session_id>
co-scientist feedback <session_id> "优先可复现的小规模实验" --kind directive
```

研究报告保存于：

```text
data/artifacts/<session_id>/final/overview.md
```

## 前端架构与数据边界

技术栈为 FastAPI、Jinja2、原生 JavaScript、CSS 和 SSE，无前端构建步骤。

- `workbench.css`：Design Tokens、双主题和三栏骨架。
- `workbench_views.*`：研究视图、谱系、检视器与共享选择状态。
- `workbench_live.*`：Simulation、真实会话、SSE、日志和导出。
- `workbench_research.*`：New Research Protocol 创建面板。
- `web/protocol.py`：数据库快照和标准 SSE 事件适配。
- `web/demo_data.py`：仅用于 Simulation 的专业演示快照。

Demo 与真实会话严格隔离；Simulation 不写入研究数据库。前端设计规范见
[`docs/DESIGH_SPEC.md`](docs/DESIGH_SPEC.md)。

## 主要目录

```text
co_scientist/
├── agents/          # 六类 Agent、Supervisor、Experimentation
├── llm/             # Provider、路由、结构化输出与预算
├── models/          # Session、Hypothesis、Task、Review 等模型
├── storage/         # SQLite repositories、artifacts 与向量索引
├── tools/           # 检索、抓取和研究工具
└── web/
    ├── app.py       # 页面、会话 API、SSE 与控制接口
    ├── protocol.py  # 真实工作台快照与事件协议
    ├── demo_data.py # Simulation 数据
    ├── static/      # 工作台 CSS / JS / 本地字体
    └── templates/   # Jinja 工作台与组件
```

## 测试

```bash
source .venv/bin/activate
pytest co_scientist/tests/unit -q
ruff check co_scientist
git diff --check
```

测试覆盖研究任务、Provider、预算、事件总线、会话创建 API、真实快照、SSE 协议、
工作台结构、双主题 Token 与长研究目标布局。前端浏览器测试还需单独执行 Playwright；
单元测试通过不等于特定在线 Provider 的端到端研究已验证。

## License

Apache-2.0。第三方字体的许可证随 `co_scientist/web/static/fonts/` 一并提供。
