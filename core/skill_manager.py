"""
Skill Manager - Skill定义管理 + 自动创建
参考 Kimi Code CLI skill:skill-creator 机制
"""
import os
import json
import toml
from typing import Dict, List, Optional
from datetime import datetime
from pathlib import Path

class SkillManager:
    def __init__(self, skills_dir: str = "skills", config_path: str = "config.toml"):
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(exist_ok=True)
        self.config_path = config_path
        self.config = toml.load(config_path)

        # 加载已保存的Skill
        self.custom_skills: Dict[str, Dict] = {}
        self._load_custom_skills()

    def _load_custom_skills(self):
        """从skills目录加载自定义Skill"""
        for skill_file in self.skills_dir.glob("*.toml"):
            try:
                skill = toml.load(skill_file)
                skill_name = skill_file.stem
                self.custom_skills[skill_name] = skill
                print(f"[SkillManager] 加载自定义Skill: {skill_name}")
            except Exception as e:
                print(f"[SkillManager] 加载Skill失败 {skill_file}: {e}")

    def create_skill_from_session(self, session_id: str, session_history: List[Dict],
                                   skill_name: str, description: str) -> str:
        """
        根据会话历史自动创建Skill
        参考 Kimi Code CLI skill-creator 机制

        Args:
            session_id: 会话ID
            session_history: 会话历史记录 [{role, content, tool_calls}]
            skill_name: Skill名称（英文，用于文件名）
            description: Skill描述

        Returns:
            创建的Skill文件路径
        """
        # 分析会话历史，提取常用工具调用模式
        tool_patterns = self._extract_tool_patterns(session_history)

        # 生成Skill定义
        skill_def = {
            "skill": {
                "name": skill_name,
                "description": description,
                "created_from": session_id,
                "created_at": datetime.now().isoformat(),
                "version": "1.0.0"
            },
            "tools": tool_patterns,
            "prompt": {
                "system": self._generate_system_prompt(session_history, skill_name),
                "examples": self._extract_examples(session_history)
            }
        }

        # 保存为TOML
        skill_file = self.skills_dir / f"{skill_name}.toml"
        with open(skill_file, 'w', encoding='utf-8') as f:
            toml.dump(skill_def, f)

        self.custom_skills[skill_name] = skill_def

        # 更新config.toml引用（可选）
        self._update_config_with_skill(skill_name, skill_def)

        print(f"[SkillManager] 创建Skill: {skill_name} -> {skill_file}")
        return str(skill_file)

    def _extract_tool_patterns(self, session_history: List[Dict]) -> List[Dict]:
        """从会话历史中提取工具调用模式"""
        tool_usage: Dict[str, Dict] = {}

        for msg in session_history:
            if msg.get("role") == "assistant" and "tool_calls" in msg:
                for tc in msg["tool_calls"]:
                    tool_name = tc.get("function", {}).get("name", "")
                    if tool_name not in tool_usage:
                        tool_usage[tool_name] = {
                            "name": tool_name,
                            "count": 0,
                            "arguments_samples": []
                        }
                    tool_usage[tool_name]["count"] += 1

                    args = tc.get("function", {}).get("arguments", {})
                    if len(tool_usage[tool_name]["arguments_samples"]) < 3:
                        tool_usage[tool_name]["arguments_samples"].append(args)

        # 只保留高频工具（使用>=2次）
        frequent_tools = [
            tool for tool in tool_usage.values() 
            if tool["count"] >= 2
        ]

        return frequent_tools

    def _generate_system_prompt(self, session_history: List[Dict], 
                                 skill_name: str) -> str:
        """根据会话生成System Prompt"""
        # 提取用户的初始需求描述
        user_intents = []
        for msg in session_history[:3]:  # 只看前3轮
            if msg.get("role") == "user":
                user_intents.append(msg.get("content", "")[:200])

        intent = " ".join(user_intents)[:300]

        prompt = f"""# {skill_name} Skill

你是一个专门处理以下任务的助手：
{intent}

## 工作流
1. 理解用户意图
2. 调用合适的工具完成任务
3. 验证结果并反馈

## 注意事项
- 优先使用已验证的工具组合
- 遇到异常时尝试替代方案
- 保持操作的原子性（可回滚）
"""
        return prompt

    def _extract_examples(self, session_history: List[Dict]) -> List[Dict]:
        """从会话中提取示例"""
        examples = []

        # 找成功的工具调用序列
        for i in range(len(session_history) - 1):
            msg = session_history[i]
            next_msg = session_history[i + 1]

            if (msg.get("role") == "assistant" and 
                "tool_calls" in msg and
                next_msg.get("role") == "tool"):

                examples.append({
                    "input": msg.get("content", "")[:200],
                    "tool_calls": msg["tool_calls"],
                    "result": next_msg.get("content", "")[:300]
                })

        # 最多保留5个示例
        return examples[:5]

    def _update_config_with_skill(self, skill_name: str, skill_def: Dict):
        """将新Skill更新到config.toml"""
        try:
            config = toml.load(self.config_path)

            if "skills" not in config:
                config["skills"] = {}

            # 转换为config.toml格式
            tools_refs = []
            for tool in skill_def.get("tools", []):
                tool_name = tool["name"]
                # 判断是MCP工具还是原生工具
                if "__" in tool_name:
                    parts = tool_name.split("__")
                    tools_refs.append({
                        "source": "mcp",
                        "server": parts[0],
                        "tool": parts[1]
                    })
                else:
                    tools_refs.append({
                        "source": "native",
                        "tool": tool_name
                    })

            config["skills"][skill_name] = {
                "name": skill_def["skill"]["name"],
                "description": skill_def["skill"]["description"],
                "tools": tools_refs,
                "auto_created": True,
                "from_session": skill_def["skill"]["created_from"]
            }

            with open(self.config_path, 'w', encoding='utf-8') as f:
                toml.dump(config, f)

        except Exception as e:
            print(f"[SkillManager] 更新config.toml失败: {e}")

    def get_skill_prompt(self, skill_name: str) -> Optional[str]:
        """获取Skill的System Prompt"""
        if skill_name in self.custom_skills:
            return self.custom_skills[skill_name].get("prompt", {}).get("system", "")

        # 从config.toml读取
        skills_cfg = self.config.get("skills", {})
        if skill_name in skills_cfg:
            # 预置Skill没有prompt，返回通用描述
            return f"你正在使用 {skills_cfg[skill_name].get('name', skill_name)} Skill"

        return None

    def list_skills(self) -> List[Dict]:
        """列出所有可用Skill"""
        skills = []

        # 预置Skill
        for name, cfg in self.config.get("skills", {}).items():
            skills.append({
                "name": name,
                "display_name": cfg.get("name", name),
                "description": cfg.get("description", ""),
                "type": "builtin",
                "tool_count": len(cfg.get("tools", []))
            })

        # 自定义Skill
        for name, cfg in self.custom_skills.items():
            skills.append({
                "name": name,
                "display_name": cfg["skill"]["name"],
                "description": cfg["skill"]["description"],
                "type": "custom",
                "tool_count": len(cfg.get("tools", []))
            })

        return skills
