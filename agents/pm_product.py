"""
产品经理Agent - 需求拆解、PRD生成
"""
from core.agent_base import AgentBase
from core.wire_protocol import WireMessage, MessageType, ArtifactRef
from typing import Optional

class PMProductAgent(AgentBase):
    def __init__(self, model_router, artifact_store, tool_registry=None, skill_manager=None):
        super().__init__("pm_product", "product_manager", "产品经理", model_router, artifact_store, tool_registry, skill_manager)

    def handle_task(self, msg: WireMessage) -> Optional[WireMessage]:
        payload = msg.payload
        project_id = payload["project_id"]
        requirement = payload.get("description", "")

        history = self.store.search_history(
            query=requirement,
            artifact_type="prd",
            n_results=3
        )

        history_context = "\n".join([
            f"历史项目: {h['metadata']['project']}\n{h['content'][:300]}"
            for h in history
        ]) if history else "无历史参考"

        system_prompt = self._load_prompt("pm_product")

        user_prompt = f"""请为以下需求生成PRD文档：

需求描述：{requirement}

历史参考项目：
{history_context}

要求：
1. 使用标准PRD模板
2. 包含用户故事（YAML格式）
3. 包含原型描述（HTML+Tailwind）
4. 输出为Markdown格式
"""

        prd_content = self.call_llm(
            task_type="prd_write",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        artifact = self.deliver_artifact(
            project_id=project_id,
            artifact_type="prd",
            content=prd_content,
            version="1.0.0",
            metadata={"agent": self.agent_id, "task": payload["task_id"]}
        )

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.ARTIFACT_DELIVER,
            payload={
                "artifact_type": "prd",
                "artifact": artifact.to_dict(),
                "project_id": project_id
            },
            trace_id=project_id
        )

    def _load_prompt(self, prompt_name: str) -> str:
        try:
            with open(f"prompts/{prompt_name}.txt", 'r', encoding='utf-8') as f:
                return f.read()
        except:
            return "你是一个专业的产品经理，擅长需求分析和PRD文档撰写。"
