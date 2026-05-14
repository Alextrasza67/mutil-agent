"""
测试负责人Agent - 测试策略、用例评审、缺陷管理
"""
from core.agent_base import AgentBase
from core.wire_protocol import WireMessage, MessageType
from typing import Optional

class TestLeadAgent(AgentBase):
    def __init__(self, model_router, artifact_store, tool_registry=None, skill_manager=None):
        super().__init__("test_lead", "test_lead", "测试负责人", model_router, artifact_store, tool_registry, skill_manager)

    def handle_task(self, msg: WireMessage) -> Optional[WireMessage]:
        payload = msg.payload
        project_id = payload.get("project_id", "")
        task_type = payload.get("task_type", "")

        if task_type == "test_plan":
            return self._create_test_plan(project_id)
        elif task_type == "review_cases":
            return self._review_test_cases(project_id, payload)
        elif task_type == "defect_analysis":
            return self._analyze_defects(project_id)
        return None

    def _create_test_plan(self, project_id: str) -> Optional[WireMessage]:
        prd = self.read_artifact(project_id, "prd")
        tech_design = self.read_artifact(project_id, "tech_design")

        system_prompt = self._load_prompt("test_lead")
        user_prompt = f"""请为以下项目制定测试计划和策略：

PRD摘要:
{prd[:1500]}

技术设计摘要:
{tech_design[:1500]}

要求:
1. 测试范围（功能/接口/UI/性能）
2. 测试环境配置
3. 用例设计策略
4. 准入/准出标准
5. 风险分析
"""

        plan = self.call_llm(
            task_type="test_plan",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        self.deliver_artifact(project_id, "test_plan", plan, "1.0.0")

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.ARTIFACT_DELIVER,
            payload={
                "artifact_type": "test_plan",
                "project_id": project_id
            },
            trace_id=project_id
        )

    def _review_test_cases(self, project_id: str, payload: dict) -> Optional[WireMessage]:
        test_cases = self.read_artifact(project_id, "test_case")

        system_prompt = "你是一个严格的测试用例评审专家。"
        user_prompt = f"""请评审以下测试用例：

{test_cases[:3000]}

评审维度:
1. 用例是否覆盖所有验收标准
2. 前置条件是否清晰
3. 预期结果是否可验证
4. 是否有冗余或遗漏
5. UI测试是否包含视觉断言
"""

        review = self.call_llm(
            task_type="test_review",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        self.deliver_artifact(project_id, "test_review", review, "1.0.0")

        if "不通过" in review or "fail" in review.lower():
            return self.send_message(
                to_agent="test_agent",
                msg_type=MessageType.REVIEW_RESULT,
                payload={
                    "approved": False,
                    "comment": review,
                    "project_id": project_id
                },
                trace_id=project_id
            )

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.STATUS_UPDATE,
            payload={
                "phase": "testing",
                "status": "review_passed",
                "project_id": project_id
            },
            trace_id=project_id
        )

    def _analyze_defects(self, project_id: str) -> Optional[WireMessage]:
        test_report = self.read_artifact(project_id, "test_report")

        system_prompt = "你是一个缺陷分析专家。"
        user_prompt = f"""请分析以下测试报告中的缺陷：

{test_report[:2000]}

要求:
1. 按严重程度分类统计
2. 识别高频缺陷模块
3. 给出修复优先级建议
4. 评估项目交付风险
"""

        analysis = self.call_llm(
            task_type="defect_analysis",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        self.deliver_artifact(project_id, "defect_analysis", analysis, "1.0.0")
        return None

    def _load_prompt(self, prompt_name: str) -> str:
        try:
            with open(f"prompts/{prompt_name}.txt", 'r', encoding='utf-8') as f:
                return f.read()
        except:
            return "你是一个资深测试负责人，擅长制定测试策略和计划。"
