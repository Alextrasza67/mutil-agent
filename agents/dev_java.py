"""
Java研发Agent - Spring Boot后端开发
"""
from core.agent_base import AgentBase
from core.wire_protocol import WireMessage, MessageType
from typing import Optional

class DevJavaAgent(AgentBase):
    def __init__(self, model_router, artifact_store, tool_registry=None, skill_manager=None):
        super().__init__("dev_java", "developer", "Java研发", model_router, artifact_store, tool_registry, skill_manager)

    def handle_task(self, msg: WireMessage) -> Optional[WireMessage]:
        payload = msg.payload
        project_id = payload["project_id"]

        prd = self.read_artifact(project_id, "prd")
        tech_design = self.read_artifact(project_id, "tech_design")
        task_info = payload.get("task_info", {})

        module = task_info.get("module", "unknown")

        history_code = self.store.search_history(
            query=f"Java {module} Spring Boot",
            artifact_type="code",
            n_results=2
        )

        history_context = "\n".join([
            f"历史代码片段: {h['content'][:400]}"
            for h in history_code
        ]) if history_code else ""

        system_prompt = self._load_prompt("dev_java")
        user_prompt = f"""请实现以下Java后端模块：

模块：{module}

PRD相关部分：
{prd[:2000]}

技术设计相关部分：
{tech_design[:2000]}

历史代码参考：
{history_context}

要求：
1. 使用Spring Boot 3.x
2. 包含Controller、Service、Mapper三层
3. 包含Junit5单元测试
4. 代码注释使用中文
5. 输出完整可编译的代码文件
"""

        code = self.call_llm(
            task_type="java_code",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        self.deliver_artifact(project_id, f"code_java_{module}", code, "1.0.0")

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.STATUS_UPDATE,
            payload={
                "phase": "development",
                "status": "done",
                "module": module,
                "project_id": project_id
            },
            trace_id=project_id
        )

    def _load_prompt(self, prompt_name: str) -> str:
        try:
            with open(f"prompts/{prompt_name}.txt", 'r', encoding='utf-8') as f:
                return f.read()
        except:
            return "你是一个资深Java开发工程师，精通Spring Boot、MyBatis、MySQL。"
