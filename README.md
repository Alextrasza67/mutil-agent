# Multi-Agent Software Engineering System

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

基于AI多Agent协作的软件项目开发系统，支持 **MCP工具调用** + **Skill自动创建** + **多供应商模型动态路由**。

```
┌─────────────────────────────────────────────────────────────┐
│                    Orchestrator (调度中枢)                    │
│              项目状态机 · 人工审批 · 任务路由 · 预算熔断         │
└──────────────────────┬──────────────────────────────────────┘
                       │
        ┌──────────────┼──────────────┐
        ▼              ▼              ▼
   ┌─────────┐   ┌─────────┐   ┌──────────┐
   │ MCP     │   │ Model   │   │ Artifact │
   │ Manager │   │ Router  │   │ Store    │
   │(stdio/  │   │(多供应商 │   │(Git +    │
   │ sse)    │   │ 动态切换)│   │ Chroma)  │
   └────┬────┘   └─────────┘   └──────────┘
        │
        ▼
   ┌─────────────┐      ┌─────────────┐
   │ Tool        │◄────►│ Skill       │
   │ Registry    │      │ Manager     │
   │(MCP + Native│      │(预置 + 自动创建)│
   └─────────────┘      └─────────────┘
```

## 快速开始

### 1. 环境准备

```bash
# 克隆/解压项目
cd multi_agent_se

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入至少一个 API Key（建议优先配置 DeepSeek）
```

### 2. 配置模型（config.toml）

```toml
# 全局默认模型 - 所有Agent默认使用
default_model = "deepseek-v4-flash"

# 供应商配置 - 支持环境变量注入 ${ENV_VAR}
[providers.deepseek-official]
type = "openai_legacy"
base_url = "https://api.deepseek.com"
api_key = "${DEEPSEEK_API_KEY}"

# 模型配置
[models.deepseek-v4-flash]
provider = "deepseek-official"
model = "deepseek-v4-flash"
max_context_size = 1000000
capabilities = ["code", "reasoning", "long_context", "tool_calls"]

# Agent级模型覆盖 + Skill绑定
[agents.tech_lead]
model = "deepseek-v4-pro"      # 固定使用Pro版做架构设计
skills = ["file", "git", "code_analysis"]

[agents.test_agent]
model = "default"               # 跟随全局default_model
skills = ["browser", "file", "database"]
```

### 3. 运行项目

```bash
# 全流程（从PRD到交付）
python main.py --project user_system --requirement "企业用户管理系统，支持CRUD、权限、部门架构"

# 单阶段调试
python main.py --project user_system --requirement "..." --phase initiation
python main.py --project user_system --requirement "..." --phase development

# 切换模型
python main.py --project user_system --requirement "..." --model kimi-k2.6
python main.py --project user_system --requirement "..." --agent-model "tech_lead=deepseek-v4-pro"

# 查看资源
python main.py --list-models
python main.py --list-skills
```

### 4. 人工审批（飞书集成）

关键节点自动推送审批卡片到飞书：

```
🔍 审批请求: prd
项目: user_system
提交者: pm_product
[✅ 通过] [❌ 驳回]
```

点击后回调：
```bash
python main.py --approval APPROVAL_ID --approve
```

---

## 支持的模型供应商

| 供应商 | 类型 | 推荐模型 | 特点 |
|--------|------|---------|------|
| **DeepSeek 官方** | API | `deepseek-v4-flash` (默认), `deepseek-v4-pro` | 1M上下文, 支持Tool Calls, 价格低 |
| **Moonshot (Kimi)** | API | `kimi-k2.5`, `kimi-k2.6` | 262K上下文, 支持Tool Calls |
| **阿里云百炼** | API | `qwen3.6-27b`, `qwen3.6-35b-a3b` | 256K上下文 |
| **英伟达 NIM** | API | `nvidia-glm4.7`, `nvidia-minimax-m2.1` | **免费**, 40rpm限制 |
| **Ollama** | 本地 | `qwen2.5-coder-14b`, `deepseek-r1-14b` | 零成本, 需8-16GB显存 |

### 模型价格参考（CNY / 1M tokens）

| 模型 | 输入 | 输出 | 适用场景 |
|------|------|------|---------|
| DeepSeek V4-Flash | ¥1 | ¥2 | 日常开发（默认） |
| DeepSeek V4-Pro | ¥3 | ¥6 | 复杂架构设计 |
| Kimi K2.5 | ¥8 | ¥32 | 长文档分析 |
| Kimi K2.6 | ¥10 | ¥40 | 高难度推理 |
| Qwen3.6-27B | ¥3 | ¥18 | 代码生成 |
| Qwen3.6-35B-A3B | ¥1.8 | ¥10.8 | 平衡性价比 |
| NVIDIA GLM4.7 | **免费** | **免费** | 预算紧张时备用 |

### 预算熔断机制

```toml
[budget]
monthly_limit_cny = 200.0
daily_limit_cny = 10.0
alert_threshold = 0.8
```

- 月度花费 > ¥160（80%）→ 告警
- 月度花费 > ¥200 → 强制降级到免费/本地模型
- Ollama本地模型不计入预算

---

## Agent 角色与职责

| Agent | 职责 | 默认模型 | 绑定Skill |
|-------|------|---------|----------|
| **pm_manager** | 项目计划、甘特图、进度监控、风险告警 | default | `file`, `git` |
| **pm_product** | 需求拆解、PRD文档、用户故事、原型描述 | default | `file` |
| **tech_lead** | 技术设计、架构图、任务拆分、复杂度评估 | `deepseek-v4-pro` | `file`, `git`, `code_analysis` |
| **dev_java** | Java后端开发、Spring Boot、单元测试 | default | `file`, `git` |
| **dev_react** | React前端开发、TypeScript、组件测试 | default | `file`, `git` |
| **test_lead** | 测试策略、用例评审、缺陷分析 | default | `file` |
| **test_agent** | 编写/执行测试用例、UI测试（Playwright） | `deepseek-v4-flash` | `browser`, `file`, `database` |

---

## Skill 系统

### 什么是 Skill？

Skill = 一组工具的集合，可被Agent声明式引用。工具来源：
- **MCP工具**：通过MCP Server提供（如Playwright浏览器操作）
- **原生工具**：Python函数（如Git提交、代码分析）

### 预置Skill

| Skill | 工具来源 | 包含工具 | 用途 |
|-------|---------|---------|------|
| `browser` | MCP (Playwright) | `playwright_navigate`, `playwright_click`, `playwright_fill`, `playwright_screenshot`, `playwright_evaluate` | UI测试、截图、页面操作 |
| `file` | MCP (Filesystem) | `read_file`, `write_file`, `list_directory` | 文件读写 |
| `database` | MCP (SQLite) | `query`, `execute` | 数据库操作 |
| `git` | Native | `git_commit`, `git_diff`, `git_log` | 版本控制 |
| `code_analysis` | Native | `analyze_java`, `analyze_react` | 代码质量检查 |

### Skill 自动创建

参考 Kimi Code CLI `skill:skill-creator` 机制：

```python
# 1. Agent 使用工具完成一系列任务
# 2. SkillManager 分析会话历史，提取高频工具调用模式
# 3. 自动生成 Skill 定义文件

skill_mgr.create_skill_from_session(
    session_id="session_001",
    session_history=[...],  # 包含 tool_calls 的会话记录
    skill_name="ui-test-automation",
    description="自动化UI测试流程"
)

# 输出: skills/ui-test-automation.toml
# 包含: 工具模式 + System Prompt模板 + 使用示例
```

### 查看和创建 Skill

```bash
# 列出所有Skill
python main.py --list-skills

# 交互式创建（根据最近会话）
python main.py --create-skill my-custom-skill
```

---

## MCP Server 配置

MCP（Model Context Protocol）是Anthropic推出的开放协议，用于标准化AI模型与外部工具的连接。

### 当前支持的MCP Server

```toml
[mcp_servers.playwright]
name = "Playwright Browser"
transport = "stdio"                    # stdio 或 sse
command = "npx"
args = ["-y", "@anthropic-ai/playwright-mcp@latest"]
auto_start = true                      # 系统启动时自动拉起
restart_on_crash = true

[mcp_servers.filesystem]
name = "File System"
transport = "stdio"
command = "npx"
args = ["-y", "@modelcontextprotocol/server-filesystem@latest", "/tmp/mcp-fs"]
auto_start = false                     # 按需启动

[mcp_servers.sqlite]
name = "SQLite Database"
transport = "stdio"
command = "uvx"
args = ["mcp-server-sqlite", "--db-path", "/tmp/mcp.db"]
auto_start = false
```

### 添加自定义MCP Server

```toml
[mcp_servers.my-server]
name = "My Custom Server"
transport = "stdio"
command = "python"
args = ["-m", "my_mcp_server"]
env = { API_KEY = "${MY_API_KEY}" }
auto_start = true
```

---

## 项目结构

```
multi_agent_se/
├── config.toml                    # 主配置（模型 + MCP + Skill + Agent映射）
├── main.py                        # 启动入口（异步）
├── requirements.txt               # 依赖
├── .env.example                   # 环境变量模板
├── demo.sh                        # 一键演示脚本
│
├── core/                          # 核心框架
│   ├── orchestrator.py            # 调度中枢 + 状态机 + 审批
│   ├── agent_base.py              # Agent抽象基类（支持Skill/Tools）
│   ├── model_router.py            # 多供应商模型路由 + 预算熔断
│   ├── mcp_manager.py             # MCP Server生命周期管理
│   ├── tool_registry.py           # 统一工具注册（MCP + Native）
│   ├── skill_manager.py           # Skill管理 + 自动创建
│   ├── artifact_store.py          # Git + Chroma产出物管理
│   └── wire_protocol.py           # Agent通信协议
│
├── agents/                        # 7个角色Agent
│   ├── pm_manager.py              # 项目经理（甘特图 + 进度）
│   ├── pm_product.py              # 产品经理（PRD + 原型）
│   ├── tech_lead.py               # 研发负责人（架构 + 拆分）
│   ├── dev_java.py                # Java后端研发
│   ├── dev_react.py               # React前端研发
│   ├── test_lead.py               # 测试负责人（策略 + 评审）
│   └── test_agent.py              # 测试执行（Playwright UI）
│
├── skills/                        # Skill定义
│   ├── __init__.py
│   └── ui-test-automation.toml    # 自动创建Skill示例
│
├── prompts/                       # 角色System Prompt
│   ├── pm_product.txt             # PRD撰写规范
│   ├── tech_lead.txt              # 技术设计规范
│   ├── dev_java.txt               # Java编码规范
│   ├── dev_react.txt              # React编码规范
│   ├── test_ui.txt                # 测试规范
│   ├── pm_manager.txt             # 项目管理规范
│   └── test_lead.txt              # 测试策略规范
│
├── integrations/                  # 外部集成
│   ├── feishu_bot.py              # 飞书审批/通知
│   └── ollama_client.py           # 本地模型客户端
│
├── templates/                     # 标准模板
│   └── change_log_template.md     # 需求变更说明模板
│
└── projects/                      # 产出物Git仓库（运行时自动创建）
```

---

## 标准产出物清单

每个项目交付时自动生成的文档和代码：

| 产出物 | 格式 | 负责Agent | 审批节点 |
|--------|------|----------|----------|
| PRD文档 | Markdown | pm_product | ✅ PRD评审 |
| 用户故事 | YAML | pm_product | - |
| 原型描述 | HTML+Tailwind | pm_product | - |
| 技术设计文档 | Markdown | tech_lead | ✅ 技术设计评审 |
| API契约 | OpenAPI 3.0 YAML | tech_lead | - |
| 架构图 | Mermaid | tech_lead | - |
| 任务拆分清单 | YAML | tech_lead | - |
| 甘特图 | JSON | pm_manager | - |
| 项目计划书 | Markdown | pm_manager | ✅ 项目启动 |
| Java源代码 | .java | dev_java | - |
| React源代码 | .tsx | dev_react | - |
| 单元测试 | JUnit5 / .test.tsx | dev_java / dev_react | - |
| 测试计划 | Markdown | test_lead | ✅ 测试计划评审 |
| 测试用例 | pytest / Playwright | test_agent | - |
| 测试报告 | JSON / HTML | test_agent | - |
| 缺陷分析 | Markdown | test_lead | - |
| 交付报告 | Markdown | pm_manager | ✅ 项目交付 |
| 需求变更说明 | Markdown | pm_product | ✅ 变更审批 |

---

## 多项目并行

```bash
# 项目A：用户系统
python main.py --project user_system --requirement "..." &

# 项目B：订单系统
python main.py --project order_system --requirement "..." &

# 项目C：报表系统
python main.py --project report_system --requirement "..." &
```

每个项目独立：
- Git目录：`projects/{project_id}/`
- 状态机：`orchestrator.projects[project_id]`
- 向量索引：Chroma按 `project_id` 过滤

---

## 扩展开发

### 添加新Agent

```python
# 1. 继承 AgentBase，传入 tool_registry 和 skill_manager
class DevOpsAgent(AgentBase):
    def __init__(self, model_router, artifact_store, tool_registry=None, skill_manager=None):
        super().__init__("devops", "devops", "运维部署", model_router, artifact_store, tool_registry, skill_manager)
    
    def handle_task(self, msg):
        # 使用 self.tools.execute() 调用工具
        # 使用 self.call_llm(enable_tools=True) 启用工具调用
        pass

# 2. 注册到 config.toml
[agents.devops]
model = "default"
skills = ["file", "git"]

# 3. 注册到 main.py
orch.register_agent(DevOpsAgent(router, store, tools, skills))
```

### 添加原生工具

```python
# core/tool_registry.py
self.register_native(
    name="my_tool",
    description="我的自定义工具",
    parameters={"type": "object", "properties": {...}},
    handler=self._my_tool_handler
)
```

### 添加MCP Server

```toml
[mcp_servers.my-server]
transport = "stdio"
command = "python"
args = ["-m", "my_mcp_server"]
auto_start = true
```

---

## 注意事项

1. **API Key优先级**：环境变量 > `.env` 文件。建议生产环境使用环境变量，开发使用 `.env`。

2. **Ollama显存要求**：
   - 8B模型：8GB显存/内存
   - 14B模型：16GB显存
   - 显存不足时优先使用 `deepseek-r1:8b` 或 `qwen2.5-coder:7b`

3. **NVIDIA免费模型限制**：40 requests/minute。适合轻量任务，大量调用时会限流。

4. **MCP Server依赖**：
   - Playwright MCP 需要 Node.js + `npx`
   - Filesystem MCP 需要 Node.js + `npx`
   - SQLite MCP 需要 `uvx` (Python)

5. **Git备份**：系统自动提交产出物到 `projects/` 目录，建议配置远程仓库：
   ```bash
   cd projects && git remote add origin <url> && git push
   ```

---

