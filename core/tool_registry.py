"""
Tool Registry - 统一工具注册层
整合 MCP 工具和原生 Python 工具，对外提供统一接口
"""
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass
from core.mcp_manager import MCPManager, MCPTool

@dataclass
class NativeTool:
    name: str
    description: str
    parameters: Dict
    handler: Callable

    def to_openai_format(self) -> Dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters
            }
        }

class ToolRegistry:
    def __init__(self, mcp_manager: MCPManager):
        self.mcp = mcp_manager
        self.native_tools: Dict[str, NativeTool] = {}
        self._register_builtin_tools()

    def _register_builtin_tools(self):
        """注册内置原生工具"""

        # Git工具
        self.register_native(
            name="git_commit",
            description="提交Git变更",
            parameters={
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "提交信息"},
                    "files": {"type": "array", "items": {"type": "string"}, "description": "要提交的文件列表"}
                },
                "required": ["message"]
            },
            handler=self._git_commit_handler
        )

        self.register_native(
            name="git_diff",
            description="查看Git差异",
            parameters={
                "type": "object",
                "properties": {
                    "file": {"type": "string", "description": "指定文件"}
                }
            },
            handler=self._git_diff_handler
        )

        # 代码分析工具
        self.register_native(
            name="analyze_java",
            description="分析Java代码质量",
            parameters={
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Java代码内容"}
                },
                "required": ["code"]
            },
            handler=self._analyze_java_handler
        )

        self.register_native(
            name="analyze_react",
            description="分析React组件代码",
            parameters={
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "React代码内容"}
                },
                "required": ["code"]
            },
            handler=self._analyze_react_handler
        )

    def register_native(self, name: str, description: str, 
                        parameters: Dict, handler: Callable):
        """注册原生工具"""
        self.native_tools[name] = NativeTool(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler
        )

    def get_tools_for_skill(self, skill_name: str) -> List[Dict]:
        """获取Skill对应的所有工具（OpenAI格式）"""
        tools = []

        # MCP工具
        mcp_tools = self.mcp.get_tools_for_skill(skill_name)
        for tool in mcp_tools:
            tools.append(tool.to_openai_format())

        # 原生工具
        skills_cfg = self.mcp.config.get("skills", {})
        if skill_name in skills_cfg:
            for tool_ref in skills_cfg[skill_name].get("tools", []):
                if tool_ref.get("source") == "native":
                    tool_name = tool_ref["tool"]
                    if tool_name in self.native_tools:
                        tools.append(self.native_tools[tool_name].to_openai_format())

        return tools

    def get_tools_for_agent(self, agent_id: str) -> List[Dict]:
        """获取Agent对应的所有工具"""
        agents_cfg = self.mcp.config.get("agents", {})
        if agent_id not in agents_cfg:
            return []

        skill_names = agents_cfg[agent_id].get("skills", [])
        tools = []
        seen = set()

        for skill_name in skill_names:
            for tool in self.get_tools_for_skill(skill_name):
                tool_name = tool["function"]["name"]
                if tool_name not in seen:
                    seen.add(tool_name)
                    tools.append(tool)

        return tools

    async def execute(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """执行工具调用"""
        # 检查是否是MCP工具 (格式: server__tool_name)
        if "__" in tool_name:
            parts = tool_name.split("__", 1)
            if len(parts) == 2:
                server_name, mcp_tool_name = parts
                return await self.mcp.call_tool(server_name, mcp_tool_name, arguments)

        # 检查是否是原生工具
        if tool_name in self.native_tools:
            try:
                return self.native_tools[tool_name].handler(**arguments)
            except Exception as e:
                return {"error": str(e)}

        return {"error": f"未知工具: {tool_name}"}

    # === 原生工具Handler ===
    def _git_commit_handler(self, message: str, files: Optional[List[str]] = None):
        import subprocess
        try:
            if files:
                subprocess.run(["git", "add"] + files, check=True)
            else:
                subprocess.run(["git", "add", "."], check=True)
            result = subprocess.run(
                ["git", "commit", "-m", message],
                capture_output=True,
                text=True,
                check=True
            )
            return {"success": True, "output": result.stdout}
        except subprocess.CalledProcessError as e:
            return {"success": False, "error": e.stderr}

    def _git_diff_handler(self, file: Optional[str] = None):
        import subprocess
        cmd = ["git", "diff"]
        if file:
            cmd.append(file)
        result = subprocess.run(cmd, capture_output=True, text=True)
        return {"diff": result.stdout}

    def _analyze_java_handler(self, code: str):
        """简化版Java代码分析"""
        issues = []
        if "System.out.println" in code:
            issues.append("建议使用SLF4J替代System.out.println")
        if "catch (Exception e)" in code and "//" not in code:
            issues.append("捕获Exception后应有处理逻辑或注释")
        return {"issues": issues, "score": max(0, 100 - len(issues) * 10)}

    def _analyze_react_handler(self, code: str):
        """简化版React代码分析"""
        issues = []
        if "any" in code:
            issues.append("避免使用any类型，应定义具体类型")
        if "useEffect" in code and "[]" not in code:
            issues.append("useEffect应明确依赖数组")
        return {"issues": issues, "score": max(0, 100 - len(issues) * 10)}
