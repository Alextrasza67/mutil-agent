"""
MCP Manager - 管理MCP Server生命周期和工具调用
支持 stdio 和 sse 两种传输方式
"""
import asyncio
import subprocess
import json
import os
import signal
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from pathlib import Path

@dataclass
class MCPServerConfig:
    name: str
    transport: str           # "stdio" or "sse"
    command: str
    args: List[str]
    env: Dict[str, str] = field(default_factory=dict)
    auto_start: bool = False
    restart_on_crash: bool = False
    url: str = ""           # for sse transport

@dataclass
class MCPTool:
    name: str
    server_name: str
    description: str
    input_schema: Dict

    def to_openai_format(self) -> Dict:
        """转换为OpenAI tools格式"""
        return {
            "type": "function",
            "function": {
                "name": f"{self.server_name}__{self.name}",
                "description": self.description,
                "parameters": self.input_schema
            }
        }

class MCPManager:
    def __init__(self, config_path: str = "config.toml"):
        import toml
        self.config = toml.load(config_path)
        self.servers: Dict[str, MCPServerConfig] = {}
        self.processes: Dict[str, subprocess.Popen] = {}
        self.tools: Dict[str, MCPTool] = {}  # key: "server__tool_name"
        self._initialized = False

        self._parse_config()

    def _parse_config(self):
        mcp_raw = self.config.get("mcp_servers", {})
        for name, cfg in mcp_raw.items():
            self.servers[name] = MCPServerConfig(
                name=cfg.get("name", name),
                transport=cfg.get("transport", "stdio"),
                command=cfg.get("command", ""),
                args=cfg.get("args", []),
                env=cfg.get("env", {}),
                auto_start=cfg.get("auto_start", False),
                restart_on_crash=cfg.get("restart_on_crash", False),
                url=cfg.get("url", "")
            )

    async def initialize(self):
        """初始化所有auto_start的MCP Server"""
        if self._initialized:
            return

        print("[MCPManager] 初始化MCP Servers...")
        for name, server in self.servers.items():
            if server.auto_start:
                await self.start_server(name)

        self._initialized = True
        print(f"[MCPManager] 已启动 {len(self.processes)} 个MCP Server")

    async def start_server(self, name: str) -> bool:
        """启动指定MCP Server"""
        if name not in self.servers:
            print(f"[MCPManager] 未知MCP Server: {name}")
            return False

        server = self.servers[name]

        if server.transport == "sse":
            return await self._connect_sse(name, server)
        else:
            return await self._start_stdio(name, server)

    async def _start_stdio(self, name: str, server: MCPServerConfig) -> bool:
        """启动stdio模式的MCP Server"""
        try:
            env = os.environ.copy()
            env.update(server.env)

            process = subprocess.Popen(
                [server.command] + server.args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env
            )

            self.processes[name] = process
            print(f"[MCPManager] 启动Server: {name} (PID: {process.pid})")

            # 发送initialize请求
            init_request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "multi-agent-se", "version": "1.0.0"}
                }
            }

            process.stdin.write(json.dumps(init_request) + "\n")
            process.stdin.flush()

            # 读取响应
            response = process.stdout.readline()
            init_result = json.loads(response)

            if "result" in init_result:
                # 发送initialized通知
                process.stdin.write(json.dumps({
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized"
                }) + "\n")
                process.stdin.flush()

                # 获取工具列表
                await self._fetch_tools(name, process)
                return True
            else:
                print(f"[MCPManager] Server {name} 初始化失败: {init_result}")
                return False

        except Exception as e:
            print(f"[MCPManager] 启动Server {name} 失败: {e}")
            return False

    async def _connect_sse(self, name: str, server: MCPServerConfig) -> bool:
        """连接sse模式的MCP Server"""
        # TODO: 实现SSE连接
        print(f"[MCPManager] SSE模式尚未实现: {name}")
        return False

    async def _fetch_tools(self, server_name: str, process: subprocess.Popen):
        """从MCP Server获取工具列表"""
        try:
            tools_request = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list"
            }

            process.stdin.write(json.dumps(tools_request) + "\n")
            process.stdin.flush()

            response = process.stdout.readline()
            result = json.loads(response)

            if "result" in result and "tools" in result["result"]:
                for tool_data in result["result"]["tools"]:
                    tool = MCPTool(
                        name=tool_data["name"],
                        server_name=server_name,
                        description=tool_data.get("description", ""),
                        input_schema=tool_data.get("inputSchema", {})
                    )
                    key = f"{server_name}__{tool.name}"
                    self.tools[key] = tool
                    print(f"[MCPManager] 注册工具: {key}")

        except Exception as e:
            print(f"[MCPManager] 获取工具列表失败: {e}")

    async def call_tool(self, server_name: str, tool_name: str, 
                        arguments: Dict[str, Any]) -> Any:
        """调用MCP工具"""
        if server_name not in self.processes:
            # 按需启动
            if not await self.start_server(server_name):
                return {"error": f"MCP Server {server_name} 未启动"}

        process = self.processes[server_name]

        call_request = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            }
        }

        try:
            process.stdin.write(json.dumps(call_request) + "\n")
            process.stdin.flush()

            response = process.stdout.readline()
            result = json.loads(response)

            if "result" in result:
                return result["result"]
            elif "error" in result:
                return {"error": result["error"]}
            else:
                return {"error": "未知响应格式"}

        except Exception as e:
            return {"error": str(e)}

    def get_tools_for_skill(self, skill_name: str) -> List[MCPTool]:
        """获取Skill对应的所有MCP工具"""
        skills_cfg = self.config.get("skills", {})
        if skill_name not in skills_cfg:
            return []

        skill = skills_cfg[skill_name]
        tools = []

        for tool_ref in skill.get("tools", []):
            if tool_ref.get("source") == "mcp":
                key = f"{tool_ref['server']}__{tool_ref['tool']}"
                if key in self.tools:
                    tools.append(self.tools[key])

        return tools

    def get_all_tools(self) -> List[Dict]:
        """获取所有工具（OpenAI格式）"""
        return [tool.to_openai_format() for tool in self.tools.values()]

    async def shutdown(self):
        """关闭所有MCP Server"""
        print("[MCPManager] 关闭MCP Servers...")
        for name, process in self.processes.items():
            try:
                process.terminate()
                process.wait(timeout=5)
                print(f"[MCPManager] 关闭Server: {name}")
            except:
                process.kill()

        self.processes.clear()
        self.tools.clear()
        self._initialized = False
