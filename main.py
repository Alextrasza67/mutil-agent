#!/usr/bin/env python3
"""
Multi-Agent SE v3 - 支持 MCP + Skill
"""
import argparse
import os
import sys
import asyncio
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.orchestrator import Orchestrator
from core.model_router import ModelRouter
from core.artifact_store import ArtifactStore
from core.mcp_manager import MCPManager
from core.tool_registry import ToolRegistry
from core.skill_manager import SkillManager
from agents.pm_manager import PMManagerAgent
from agents.pm_product import PMProductAgent
from agents.tech_lead import TechLeadAgent
from agents.dev_java import DevJavaAgent
from agents.dev_react import DevReactAgent
from agents.test_lead import TestLeadAgent
from agents.test_agent import TestAgent

def parse_agent_model_args(args_list):
    result = {}
    if not args_list:
        return result
    for item in args_list:
        if "=" in item:
            agent_id, model_name = item.split("=", 1)
            result[agent_id.strip()] = model_name.strip()
    return result

async def main():
    parser = argparse.ArgumentParser(
        description="Multi-Agent Software Engineering System v3 (MCP + Skill)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Skill控制:
  --list-skills                    列出所有Skill
  --create-skill <name>            从当前会话创建Skill（交互模式）

模型控制:
  --model <name>                   全局覆盖模型
  --agent-model <agent=model>      指定Agent模型
        """
    )

    parser.add_argument("--project", "-p", help="项目ID")
    parser.add_argument("--requirement", "-r", help="需求描述")
    parser.add_argument("--template", "-t", default="small_java_react", help="项目模板")
    parser.add_argument("--phase", default="all", help="执行阶段")

    parser.add_argument("--config-file", "-c", default="config.toml", help="配置文件路径")
    parser.add_argument("--config", type=str, default=None, help="直接传入TOML配置字符串")

    parser.add_argument("--model", "-m", default=None, help="全局覆盖默认模型")
    parser.add_argument("--agent-model", action="append", default=[], help="指定Agent模型")

    parser.add_argument("--approval", default=None, help="审批ID（回调）")
    parser.add_argument("--approve", action="store_true", help="通过审批")
    parser.add_argument("--reject", action="store_true", help="驳回审批")
    parser.add_argument("--comment", default="", help="审批意见")

    parser.add_argument("--list-models", action="store_true", help="列出可用模型")
    parser.add_argument("--list-skills", action="store_true", help="列出可用Skill")
    parser.add_argument("--create-skill", default=None, help="从会话创建Skill（需提供名称）")
    parser.add_argument("--debug", action="store_true", help="调试模式")

    args = parser.parse_args()

    # 模式: 列出模型
    if args.list_models:
        print("=" * 60)
        print("📋 可用模型列表")
        print("=" * 60)
        router = ModelRouter(config_path=args.config_file, cli_config_override=args.config)
        models = router.list_available_models()
        for m in models:
            status = "✅" if m["available"] else "❌"
            cap = ", ".join(m['capabilities'])
            print(f"  {status} {m['name']:25s} | {m['display_name']}")
            print(f"     Provider: {m['provider']} ({m['type']}) | Context: {m['max_context']} | [{cap}]")
        print(f"\n默认模型: {router.default_model}")
        print(f"Agent模型映射:")
        for agent_id, model in router.agent_models.items():
            resolved = model if model != "default" else router.default_model
            print(f"  {agent_id:15s} -> {resolved}")
        return

    # 模式: 列出Skill
    if args.list_skills:
        print("=" * 60)
        print("🔧 可用Skill列表")
        print("=" * 60)
        skill_mgr = SkillManager("skills", args.config_file)
        skills = skill_mgr.list_skills()
        for s in skills:
            icon = "🎯" if s["type"] == "builtin" else "✨"
            print(f"  {icon} {s['name']:20s} | {s['display_name']}")
            print(f"     {s['description'][:60]}...")
            print(f"     工具数: {s['tool_count']} | 类型: {s['type']}")
        return

    # 模式: 创建Skill
    if args.create_skill:
        print(f"[SkillCreator] 创建Skill: {args.create_skill}")
        print("[SkillCreator] 请提供会话历史（JSON格式），或按Ctrl+C退出")
        # 简化版：实际应读取会话文件
        return

    # 模式: 审批回调
    if args.approval:
        orch = Orchestrator(config_path=args.config_file)
        if args.approve:
            orch.approve(args.approval, True, args.comment)
        elif args.reject:
            orch.approve(args.approval, False, args.comment or "人工驳回")
        else:
            print("请指定 --approve 或 --reject")
        return

    if not args.project or not args.requirement:
        parser.error("--project 和 --requirement 是必需的（其他模式除外）")

    print("=" * 60)
    print("🚀 Multi-Agent Software Engineering System v3")
    print("   支持: MCP + Skill + 多供应商模型")
    print("=" * 60)

    agent_model_overrides = parse_agent_model_args(args.agent_model)

    print(f"[1/6] 加载配置: {args.config_file}")
    router = ModelRouter(
        config_path=args.config_file,
        cli_model=args.model,
        cli_config_override=args.config
    )

    for agent_id, model_name in agent_model_overrides.items():
        if model_name == "default":
            if agent_id in router.agent_models:
                del router.agent_models[agent_id]
        else:
            router.agent_models[agent_id] = model_name
        print(f"  [CLI覆盖] Agent '{agent_id}' -> {model_name}")

    print(f"[2/6] 初始化产出物仓库...")
    store = ArtifactStore("projects", "vector_db")

    print(f"[3/6] 初始化MCP Manager...")
    mcp = MCPManager(args.config_file)

    print(f"[4/6] 初始化Tool Registry...")
    tools = ToolRegistry(mcp)

    print(f"[5/6] 初始化Skill Manager...")
    skills = SkillManager("skills", args.config_file)

    print(f"[6/6] 初始化调度中枢...")
    orch = Orchestrator(config_path=args.config_file)
    orch.router = router
    orch.store = store
    orch.mcp_manager = mcp
    orch.tool_registry = tools
    orch.skill_manager = skills

    # 异步初始化MCP
    await orch.initialize()

    # 注册Agent（传入tools和skills）
    print("\n🤖 注册Agent...")
    agents = {
        "pm_manager": PMManagerAgent(router, store, tools, skills),
        "pm_product": PMProductAgent(router, store, tools, skills),
        "tech_lead": TechLeadAgent(router, store, tools, skills),
        "dev_java": DevJavaAgent(router, store, tools, skills),
        "dev_react": DevReactAgent(router, store, tools, skills),
        "test_lead": TestLeadAgent(router, store, tools, skills),
        "test_agent": TestAgent(router, store, tools, skills),
    }

    for agent_id, agent in agents.items():
        orch.register_agent(agent)
        actual_model = router.get_model_for_agent(agent_id)
        model_cfg = router.get_model_config(actual_model)
        skill_list = agent.agent_skills
        print(f"  ✓ {agent_id:12s} -> {actual_model:20s} | Skills: {', '.join(skill_list)}")

    print(f"\n📁 创建项目: {args.project}")
    orch.create_project(args.project, args.template)

    phases = {
        "initiation": "📝 阶段1: 需求分析 & PRD撰写",
        "design": "🏗️ 阶段2: 技术设计",
        "development": "💻 阶段3: 开发",
        "testing": "🧪 阶段4: 测试",
        "delivery": "📦 阶段5: 交付"
    }

    for phase_key, phase_desc in phases.items():
        if args.phase in ["all", phase_key]:
            print(f"\n{phase_desc}")
            orch.start_phase(args.project, phase_key)

    print("\n" + "=" * 60)
    print("💰 成本报告")
    print("=" * 60)
    cost = orch.get_cost_report()
    print(f"本日花费: {cost['daily_spent_cny']}/{cost['daily_limit_cny']} CNY")
    print(f"本月花费: {cost['monthly_spent_cny']}/{cost['monthly_limit_cny']} CNY")
    print(f"默认模型: {cost['default_model']}")
    if cost['cli_override']:
        print(f"CLI覆盖: {cost['cli_override']}")

    print("\n📦 项目产出物")
    print("=" * 60)
    artifacts = store.list_project_artifacts(args.project)
    for art in artifacts:
        print(f"  • {art['type']} v{art['version']} ({art['size']} bytes)")

    print("\n📊 甘特图")
    print("=" * 60)
    gantt = orch.get_gantt(args.project)
    for task in gantt:
        status_icon = "✅" if task.get("status") == "done" else "🔄" if task.get("status") == "in_progress" else "⏳"
        print(f"  {status_icon} {task.get('phase', 'unknown')}: {task.get('progress', 0)}%")

    # 关闭MCP
    await orch.shutdown()

    print("\n✅ 执行完成")

if __name__ == "__main__":
    asyncio.run(main())
