"""
研发负责人Agent - 技术设计、任务拆分
"""
from core.agent_base import AgentBase
from core.wire_protocol import WireMessage, MessageType
from typing import Optional
import json

class TechLeadAgent(AgentBase):
    def __init__(self, model_router, artifact_store, tool_registry=None, skill_manager=None):
        super().__init__("tech_lead", "tech_lead", "研发负责人", model_router, artifact_store, tool_registry, skill_manager)

    def handle_task(self, msg: WireMessage) -> Optional[WireMessage]:
        payload = msg.payload
        project_id = payload["project_id"]

        prd_content = self.read_artifact(project_id, "prd")

        history = self.store.search_history(
            query=prd_content[:500],
            artifact_type="tech_design",
            n_results=2
        )

        history_context = "\n".join([
            f"历史设计: {h['metadata']['project']}\n{h['content'][:400]}"
            for h in history
        ]) if history else "无历史参考"

        system_prompt = self._load_prompt("tech_lead")
        user_prompt = f"""请根据以下PRD生成技术设计文档：

PRD内容：
{prd_content[:3000]}

历史参考：
{history_context}

技术栈：Java + Spring Boot + React + TypeScript
要求：
1. 架构图使用Mermaid语法
2. 接口设计使用OpenAPI 3.0 YAML
3. 任务拆分清单（含复杂度评估：low/medium/high）
4. 数据库设计（ER图描述）
"""

        tech_design = self.call_llm(
            task_type="tech_design",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        self.deliver_artifact(project_id, "tech_design", tech_design, "1.0.0")

        tasks = self._extract_tasks(tech_design)
        self.deliver_artifact(project_id, "task_board", json.dumps(tasks, ensure_ascii=False, indent=2), "1.0.0")

        api_contract = self._extract_api(tech_design)
        if api_contract:
            self.deliver_artifact(project_id, "api_contract", api_contract, "1.0.0")

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.ARTIFACT_DELIVER,
            payload={
                "artifact_type": "tech_design",
                "project_id": project_id,
                "tasks_count": len(tasks)
            },
            trace_id=project_id
        )

    def _extract_tasks(self, tech_design: str) -> list:
        prompt = f"""从以下技术设计文档中提取任务拆分清单，返回JSON数组：
每个任务包含：id, title, module, complexity(low/medium/high), assignee(java/react), estimated_hours

文档：
{tech_design[:2000]}

只返回JSON，不要其他内容。"""

        try:
            result = self.call_llm(
                task_type="task_extraction",
                system_prompt="你是一个任务解析助手，只输出JSON。",
                user_prompt=prompt
            )
            return json.loads(result.strip().strip("`").replace("json", ""))
        except:
            return []

    def _extract_api(self, tech_design: str) -> str:
        import re
        match = re.search(r"```yaml(.*?)```", tech_design, re.DOTALL)
        if match:
            return match.group(1).strip()
        return ""

    def _load_prompt(self, prompt_name: str) -> str:
        try:
            with open(f"prompts/{prompt_name}.txt", 'r', encoding='utf-8') as f:
                return f.read()
        except:
            return "你是一个资深研发负责人，擅长Java/React架构设计。"
