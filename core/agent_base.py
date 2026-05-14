"""
Agent基类 v3 - 支持Skill和Tools调用
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Optional
from core.wire_protocol import WireMessage, MessageType, ArtifactRef, TaskStatus
from core.model_router import ModelRouter
from core.artifact_store import ArtifactStore
from core.tool_registry import ToolRegistry
from core.skill_manager import SkillManager

class AgentBase(ABC):
    def __init__(self, agent_id: str, role: str, name: str,
                 model_router: ModelRouter, artifact_store: ArtifactStore,
                 tool_registry: Optional[ToolRegistry] = None,
                 skill_manager: Optional[SkillManager] = None):
        self.agent_id = agent_id
        self.role = role
        self.name = name
        self.router = model_router
        self.store = artifact_store
        self.tools = tool_registry
        self.skills = skill_manager
        self.status = "idle"
        self.current_task = None
        self.message_queue = []

        # 获取该Agent的Skill列表
        self.agent_skills: List[str] = []
        self._load_agent_skills()

    def _load_agent_skills(self):
        """从config加载Agent的Skill配置"""
        import toml
        config = toml.load("config.toml")
        agents_cfg = config.get("agents", {})
        if self.agent_id in agents_cfg:
            self.agent_skills = agents_cfg[self.agent_id].get("skills", [])

    def receive(self, msg: WireMessage) -> Optional[WireMessage]:
        self.message_queue.append(msg)

        if msg.msg_type == MessageType.TASK_ASSIGNMENT:
            return self.handle_task(msg)
        elif msg.msg_type == MessageType.REVIEW_REQUEST:
            return self.handle_review(msg)
        elif msg.msg_type == MessageType.APPROVAL_RESULT:
            return self.handle_approval(msg)
        elif msg.msg_type == MessageType.CHANGE_REQUEST:
            return self.handle_change(msg)

        return None

    @abstractmethod
    def handle_task(self, msg: WireMessage) -> Optional[WireMessage]:
        pass

    def handle_review(self, msg: WireMessage) -> Optional[WireMessage]:
        return None

    def handle_approval(self, msg: WireMessage) -> Optional[WireMessage]:
        return None

    def handle_change(self, msg: WireMessage) -> Optional[WireMessage]:
        return None

    def call_llm(self, task_type: str, system_prompt: str, user_prompt: str,
                 context_length: int = 0, enable_tools: bool = False) -> str:
        """
        统一LLM调用入口
        支持工具调用（如果模型支持且enable_tools=True）
        """
        model_name = self.router.get_model_for_agent(
            agent_id=self.agent_id,
            task_type=task_type,
            context_length=context_length
        )

        model_cfg = self.router.get_model_config(model_name)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        # 如果启用工具且模型支持
        tools = None
        if enable_tools and self.tools and "tool_calls" in model_cfg.capabilities:
            tools = self.tools.get_tools_for_agent(self.agent_id)
            if tools:
                print(f"[{self.agent_id}] 启用 {len(tools)} 个工具")

        print(f"[{self.agent_id}] 调用模型: {model_name}")

        # 调用LLM（支持tools参数）
        if tools:
            # 使用支持tools的调用方式
            return self._call_with_tools(model_name, messages, tools, temperature=0.7, max_tokens=4096)
        else:
            return self.router.call(model_name, messages, temperature=0.7, max_tokens=4096)

    def _call_with_tools(self, model_name: str, messages: List[Dict], 
                         tools: List[Dict], temperature: float, max_tokens: int) -> str:
        """支持工具调用的LLM调用"""
        # 第一次调用：让模型决定使用哪些工具
        response = self.router.call(
            model_name, messages, 
            temperature=temperature, max_tokens=max_tokens,
            tools=tools
        )

        # 检查是否有工具调用（简化版，实际应解析response的tool_calls）
        # 这里假设response是纯文本，实际实现需要解析OpenAI格式的tool_calls

        return response

    async def execute_tool(self, tool_name: str, arguments: Dict) -> Dict:
        """执行工具调用"""
        if not self.tools:
            return {"error": "ToolRegistry未初始化"}

        print(f"[{self.agent_id}] 执行工具: {tool_name}({arguments})")
        result = await self.tools.execute(tool_name, arguments)
        return result

    def deliver_artifact(self, project_id: str, artifact_type: str,
                         content: str, version: str = "1.0.0",
                         metadata: Dict = None) -> ArtifactRef:
        path = self.store.save_artifact(project_id, artifact_type, content, version, metadata)
        return ArtifactRef(
            path=path,
            version=version,
            artifact_type=artifact_type
        )

    def read_artifact(self, project_id: str, artifact_type: str,
                      version: Optional[str] = None) -> str:
        content = self.store.get_artifact(project_id, artifact_type, version)
        return content or ""

    def send_message(self, to_agent: str, msg_type: MessageType,
                     payload: Dict, trace_id: str = "") -> WireMessage:
        return WireMessage(
            trace_id=trace_id,
            from_agent=self.agent_id,
            to_agent=to_agent,
            msg_type=msg_type,
            payload=payload
        )
