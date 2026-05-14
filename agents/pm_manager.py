"""
项目经理Agent - 甘特图 + 进度管理
"""
from core.agent_base import AgentBase
from core.wire_protocol import WireMessage, MessageType
from typing import Optional, List, Dict
from datetime import datetime, timedelta
import json

class PMManagerAgent(AgentBase):
    def __init__(self, model_router, artifact_store, tool_registry=None, skill_manager=None):
        super().__init__("pm_manager", "project_manager", "项目经理", model_router, artifact_store, tool_registry, skill_manager)
        self.projects_status: Dict[str, Dict] = {}

    def handle_task(self, msg: WireMessage) -> Optional[WireMessage]:
        payload = msg.payload
        task_type = payload.get("task_type", "")
        project_id = payload.get("project_id", "")

        if task_type == "project_start":
            return self._create_project_plan(project_id, payload)
        elif task_type == "milestone_review":
            return self._review_milestone(project_id, payload)
        elif task_type == "risk_check":
            return self._check_risks(project_id)
        elif task_type == "project_delivery":
            return self._generate_delivery_report(project_id)
        return None

    def _create_project_plan(self, project_id: str, payload: dict) -> Optional[WireMessage]:
        prd = self.read_artifact(project_id, "prd")
        tech_design = self.read_artifact(project_id, "tech_design")

        tasks_json = self.read_artifact(project_id, "task_board")
        tasks = []
        try:
            tasks = json.loads(tasks_json) if tasks_json else []
        except:
            tasks = []

        system_prompt = self._load_prompt("pm_manager")
        user_prompt = f"""请为以下项目生成项目计划书和甘特图数据：

项目ID: {project_id}
PRD摘要:
{prd[:1500]}
技术设计摘要:
{tech_design[:1500]}
任务清单:
{json.dumps(tasks, ensure_ascii=False, indent=2)[:2000]}

要求:
1. 输出甘特图JSON数据
2. 识别关键路径
3. 设定里程碑节点
4. 评估风险点
"""

        plan_content = self.call_llm(
            task_type="project_plan",
            system_prompt=system_prompt,
            user_prompt=user_prompt
        )

        gantt_data = self._extract_json(plan_content)

        self.deliver_artifact(project_id, "project_plan", plan_content, "1.0.0")

        gantt_json = json.dumps(gantt_data, ensure_ascii=False, indent=2) if gantt_data else "{}"
        self.deliver_artifact(project_id, "gantt", gantt_json, "1.0.0")

        self.projects_status[project_id] = {
            "start_date": datetime.now().isoformat(),
            "current_phase": "initiation",
            "tasks": gantt_data.get("tasks", []),
            "risks": []
        }

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.STATUS_UPDATE,
            payload={
                "phase": "initiation",
                "status": "done",
                "project_id": project_id,
                "gantt_created": True
            },
            trace_id=project_id
        )

    def _review_milestone(self, project_id: str, payload: dict) -> Optional[WireMessage]:
        current_phase = payload.get("phase", "")
        if project_id in self.projects_status:
            self.projects_status[project_id]["current_phase"] = current_phase

        gantt_json = self.read_artifact(project_id, "gantt")
        try:
            gantt = json.loads(gantt_json) if gantt_json else {}
            tasks = gantt.get("tasks", [])

            overdue_tasks = []
            for task in tasks:
                if task.get("end"):
                    end_date = datetime.strptime(task["end"], "%Y-%m-%d")
                    if end_date < datetime.now() and task.get("progress", 0) < 100:
                        overdue_tasks.append(task)

            if overdue_tasks:
                risk_msg = f"项目 {project_id} 有 {len(overdue_tasks)} 个任务延期"
                return self.send_message(
                    to_agent="orchestrator",
                    msg_type=MessageType.RISK_ALERT,
                    payload={
                        "level": "warning",
                        "message": risk_msg,
                        "project_id": project_id,
                        "overdue_tasks": overdue_tasks
                    },
                    trace_id=project_id
                )
        except:
            pass
        return None

    def _check_risks(self, project_id: str) -> Optional[WireMessage]:
        required_artifacts = ["prd", "tech_design", "task_board"]
        missing = []
        for art in required_artifacts:
            if not self.store.get_artifact(project_id, art):
                missing.append(art)

        if missing:
            return self.send_message(
                to_agent="orchestrator",
                msg_type=MessageType.RISK_ALERT,
                payload={
                    "level": "high" if len(missing) > 1 else "medium",
                    "message": f"项目 {project_id} 缺失关键产出物: {', '.join(missing)}",
                    "project_id": project_id
                },
                trace_id=project_id
            )
        return None

    def _generate_delivery_report(self, project_id: str) -> Optional[WireMessage]:
        artifacts = self.store.list_project_artifacts(project_id)

        report = f"""# 项目交付报告: {project_id}

## 交付时间
{datetime.now().strftime('%Y-%m-%d %H:%M')}

## 产出物清单
| 类型 | 版本 | 大小(字节) |
|------|------|-----------|
"""
        for art in artifacts:
            report += f"| {art['type']} | {art['version']} | {art['size']} |
"

        gantt = self.read_artifact(project_id, "gantt")
        report += f"
## 甘特图最终状态
```json
{gantt[:1000]}
```
"

        cost = self.router.get_cost_report()
        report += f"""
## 成本统计
- 项目总花费: {cost['monthly_spent_cny']} CNY
"""

        self.deliver_artifact(project_id, "delivery_report", report, "1.0.0")

        return self.send_message(
            to_agent="orchestrator",
            msg_type=MessageType.STATUS_UPDATE,
            payload={
                "phase": "delivery",
                "status": "done",
                "project_id": project_id
            },
            trace_id=project_id
        )

    def _extract_json(self, text: str) -> dict:
        import re
        try:
            match = re.search(r'```json(.*?)```', text, re.DOTALL)
            if match:
                return json.loads(match.group(1).strip())
            match = re.search(r'```(.*?)```', text, re.DOTALL)
            if match:
                return json.loads(match.group(1).strip())
            return json.loads(text)
        except:
            return {}

    def _load_prompt(self, prompt_name: str) -> str:
        try:
            with open(f"prompts/{prompt_name}.txt", 'r', encoding='utf-8') as f:
                return f.read()
        except:
            return "你是一个资深项目经理，精通敏捷开发和项目管理。"
