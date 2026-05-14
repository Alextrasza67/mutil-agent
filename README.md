# Multi-Agent Software Engineering System 

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)



基于AI多Agent协作的软件项目开发系统，支持 **MCP工具调用** + **Skill自动创建**。

## 核心特性

- **MCP支持**: 连接Playwright、文件系统、SQLite等MCP Server
- **Skill系统**: Agent声明式使用Skill集合，支持会话自动创建Skill
- **多供应商模型**: DeepSeek、Kimi、阿里云百炼、英伟达NIM、Ollama本地
- **预算熔断**: 200 CNY/月内自动路由模型
- **人工审批**: 飞书IM关键节点确认

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 填入各平台 API Key

# 3. 运行项目
python main.py --project demo --requirement "用户管理系统"

# 4. 查看模型和Skill
python main.py --list-models
python main.py --list-skills
```

## Skill 系统

### 预置Skill

| Skill | 工具来源 | 用途 | 绑定Agent |
|-------|---------|------|----------|
| `browser` | MCP (Playwright) | UI测试、截图、导航 | test_agent |
| `file` | MCP (Filesystem) | 文件读写 | 所有Agent |
| `database` | MCP (SQLite) | 数据库操作 | test_agent |
| `git` | Native | Git提交、Diff | pm_manager, tech_lead, dev_* |
| `code_analysis` | Native | 代码质量分析 | tech_lead |

### 自动创建Skill

```bash
# 交互式创建（根据会话历史）
python main.py --create-skill my-custom-skill

# 或修改 config.toml 添加Skill定义
[skills.my-skill]
name = "我的自定义Skill"
description = "..."
tools = [
    { source = "mcp", server = "playwright", tool = "..." },
    { source = "native", tool = "..." }
]
```

### Skill 创建机制

参考 Kimi Code CLI `skill:skill-creator`:
1. Agent执行一系列工具调用完成任务
2. SkillManager分析会话历史，提取高频工具调用模式
3. 自动生成Skill定义文件（`skills/{name}.toml`）
4. 包含System Prompt模板和示例

## MCP Server 配置

编辑 `config.toml`:

```toml
[mcp_servers.playwright]
transport = "stdio"
command = "npx"
args = ["-y", "@anthropic-ai/playwright-mcp@latest"]
auto_start = true

[mcp_servers.filesystem]
transport = "stdio"
command = "npx"
args = ["-y", "@modelcontextprotocol/server-filesystem@latest", "/tmp/mcp-fs"]
auto_start = false
```

## 模型配置

```toml
# 默认模型
default_model = "deepseek-v4-flash"

# Agent级覆盖
[agents.tech_lead]
model = "deepseek-v4-pro"
skills = ["file", "git", "code_analysis"]

[agents.test_agent]
model = "deepseek-v4-flash"
skills = ["browser", "file", "database"]
```

## 供应商支持

| 供应商 | 模型 | 特点 |
|--------|------|------|
| DeepSeek官方 | V4-Flash, V4-Pro | 1M上下文, 支持Tool Calls |
| Moonshot | K2.5, K2.6 | 262K上下文, 支持Tool Calls |
| 阿里云百炼 | Qwen3.6-27B, 35B-A3B | 256K上下文 |
| 英伟达NIM | GLM4.7, MiniMax M2.1 | **免费**, 40rpm限制 |
| Ollama本地 | Qwen2.5-Coder, DeepSeek-R1 | 零成本, 需显存 |

## 架构图

```
┌─────────────────────────────────────────────┐
│              Orchestrator (调度中枢)           │
│         项目状态机 · 人工审批 · 任务路由        │
└──────────────┬──────────────────────────────┘
               │
    ┌──────────┼──────────┐
    ▼          ▼          ▼
┌───────┐ ┌────────┐ ┌──────────┐
│ MCP   │ │ Model  │ │ Artifact │
│Manager│ │Router  │ │ Store    │
│(stdio/│ │(多供应商)│ │(Git+    │
│ sse)  │ │        │ │ Chroma)  │
└───┬───┘ └────────┘ └──────────┘
    │
    ▼
┌─────────────┐     ┌──────────┐
│ Tool        │────►│ Skill    │
│ Registry    │     │ Manager  │
│(MCP+Native) │     │(自动创建) │
└─────────────┘     └──────────┘
```

## License

MIT
