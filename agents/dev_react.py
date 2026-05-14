"""
React前端研发Agent
"""
from core.agent_base import AgentBase
from core.wire_protocol import WireMessage, MessageType
from typing import Optional

class DevReactAgent(AgentBase):
    def __init__(self, model_router, artifact_store, tool_registry=None, skill_manager=None):
        super().__init__("dev_react", "developer", "React前端", model_router, artifact_store, tool_registry, skill_manager)

    def handle_task(self, msg: WireMessage) -> Optional[WireMessage]:
        payload = msg.payload
        project_id = payload["project_id"]

        prd = self.read_artifact(project_id, "prd")
        api_contract = self.read_artifact(project_id, "api_contract")
        task_info = payload.get("task_info", {})

        page = task_info.get("page", "unknown")

        system_prompt = self._load_prompt("dev_react")
        user_prompt = f"""请实现以下React前端页面：

页面：{page}

PRD相关部分：
{prd[:2000]}

API契约：
{api_contract[:1500]}

要求：
1. React 18 + TypeScript
2. 使用Ant Design或Tailwind CSS
3. 使用Hooks（useState, useEffect, useQuery等）
4. 包含React Testing Library单元测试
5. 组件化设计，props类型完整
"""

        code = self.call_llm(
            task_type="react_code",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        self.deliver_artifact(project_id, f"code_react_{page}", code, "1.0.0")

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.STATUS_UPDATE,
            payload={
                "phase": "development",
                "status": "done",
                "page": page,
                "project_id": project_id
            },
            trace_id=project_id
        )

    def _load_prompt(self, prompt_name: str) -> str:
        try:
            with open(f"prompts/{prompt_name}.txt", 'r', encoding='utf-8') as f:
                return f.read()
        except:
            return "你是一个资深React前端工程师，精通TypeScript、Hooks、Ant Design。"
