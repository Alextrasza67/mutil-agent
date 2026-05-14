"""
Orchestrator v3 - 支持 MCP + Skill
"""
import toml
from typing import Dict, List, Optional
from datetime import datetime
from core.wire_protocol import WireMessage, MessageType, TaskPayload, TaskStatus, ArtifactRef
from core.agent_base import AgentBase
from core.model_router import ModelRouter
from core.artifact_store import ArtifactStore
from core.mcp_manager import MCPManager
from core.tool_registry import ToolRegistry
from core.skill_manager import SkillManager

class ProjectStateMachine:
    STATES = {
        "init": ["prd_writing"],
        "prd_writing": ["prd_review"],
        "prd_review": ["design", "rejected_prd"],
        "design": ["tech_review"],
        "tech_review": ["development", "rejected_design"],
        "development": ["testing"],
        "testing": ["test_review", "bug_fix"],
        "bug_fix": ["testing"],
        "test_review": ["delivery", "rejected_test"],
        "delivery": ["done"],
        "done": []
    }

    def __init__(self):
        self.state = "init"
        self.history = []

    def transition(self, action: str) -> bool:
        if action in self.STATES.get(self.state, []):
            self.history.append((self.state, action, datetime.now().isoformat()))
            self.state = action
            return True
        return False

    def get_available_actions(self) -> List[str]:
        return self.STATES.get(self.state, [])

class Orchestrator:
    def __init__(self, config_path: str = "config.toml"):
        self.config = toml.load(config_path)
        self.router = ModelRouter(config_path)
        self.store = ArtifactStore("projects", "vector_db")

        # MCP + Tool + Skill 初始化
        self.mcp_manager = MCPManager(config_path)
        self.tool_registry = ToolRegistry(self.mcp_manager)
        self.skill_manager = SkillManager("skills", config_path)

        self.agents: Dict[str, AgentBase] = {}
        self.projects: Dict[str, ProjectStateMachine] = {}
        self.pending_approvals: Dict[str, Dict] = {}
        self.gantt_data: Dict[str, List[Dict]] = {}

        self.project_templates = self.config.get("project_templates", {
            "small_java_react": {
                "phases": [
                    {"phase": "initiation", "agents": ["pm_manager", "pm_product"], 
                     "artifacts": ["prd", "user_stories"], "approval": "prd_review"},
                    {"phase": "design", "agents": ["tech_lead"], 
                     "artifacts": ["tech_design", "api_contract", "task_board"], "approval": "tech_design_review"},
                    {"phase": "development", "agents": ["dev_java", "dev_react"], 
                     "parallel": True, "artifacts": ["code", "unit_tests"]},
                    {"phase": "testing", "agents": ["test_lead", "test_agent"], 
                     "artifacts": ["test_cases", "test_report"], "approval": "test_plan_review"},
                    {"phase": "delivery", "agents": ["pm_manager"], 
                     "artifacts": ["delivery_report", "gantt"]}
                ]
            }
        })

    async def initialize(self):
        """异步初始化MCP等组件"""
        await self.mcp_manager.initialize()

    async def shutdown(self):
        """清理资源"""
        await self.mcp_manager.shutdown()

    def register_agent(self, agent: AgentBase):
        self.agents[agent.agent_id] = agent

    def create_project(self, project_id: str, template: str = "small_java_react") -> bool:
        if project_id in self.projects:
            return False

        self.projects[project_id] = ProjectStateMachine()
        self.gantt_data[project_id] = []

        self.store.save_artifact(project_id, "project_meta", 
            f"# Project: {project_id}\nCreated: {datetime.now().isoformat()}\nTemplate: {template}")

        print(f"[Orchestrator] 项目 {project_id} 创建成功")
        return True

    def start_phase(self, project_id: str, phase_name: str):
        psm = self.projects.get(project_id)
        if not psm:
            return

        template = self.project_templates.get("small_java_react", {})
        phase_cfg = next((p for p in template.get("phases", []) if p["phase"] == phase_name), None)
        if not phase_cfg:
            return

        print(f"[Orchestrator] 项目 {project_id} 进入阶段: {phase_name}")

        for agent_id in phase_cfg["agents"]:
            agent = self.agents.get(agent_id)
            if not agent:
                continue

            task_payload = {
                "task_id": f"{project_id}_{phase_name}_{agent_id}",
                "task_type": phase_name,
                "title": f"{phase_name} - {agent.name}",
                "description": f"执行项目 {project_id} 的 {phase_name} 阶段",
                "project_id": project_id,
                "input_artifacts": self._get_input_artifacts(project_id, phase_name),
                "output_artifacts": [
                    {"artifact_type": art, "version": "1.0.0"} 
                    for art in phase_cfg.get("artifacts", [])
                ]
            }

            msg = WireMessage(
                trace_id=project_id,
                from_agent="orchestrator",
                to_agent=agent_id,
                msg_type=MessageType.TASK_ASSIGNMENT,
                payload=task_payload
            )

            response = agent.receive(msg)
            if response:
                self.handle_message(response)

        self._update_gantt(project_id, phase_name, "in_progress")

    def handle_message(self, msg: WireMessage):
        print(f"[Orchestrator] 收到 {msg.from_agent} -> {msg.msg_type.value}")

        if msg.msg_type == MessageType.ARTIFACT_DELIVER:
            project_id = msg.trace_id
            artifact_type = msg.payload.get("artifact_type", "")

            agent_cfg = self.config.get("agents", {}).get(msg.from_agent, {})
            approval_nodes = agent_cfg.get("approval_nodes", [])

            if artifact_type in approval_nodes:
                self._request_approval(project_id, msg)
            else:
                self._auto_advance(project_id, msg)

        elif msg.msg_type == MessageType.STATUS_UPDATE:
            self._update_gantt(msg.trace_id, msg.payload.get("phase", ""), 
                              msg.payload.get("status", "unknown"))

        elif msg.msg_type == MessageType.RISK_ALERT:
            pm = self.agents.get("pm_manager")
            if pm:
                pm.receive(msg)

    def _request_approval(self, project_id: str, msg: WireMessage):
        approval_id = f"{project_id}_{msg.payload['artifact_type']}_{datetime.now().strftime('%H%M%S')}"
        self.pending_approvals[approval_id] = {
            "project_id": project_id,
            "msg": msg,
            "status": "pending",
            "requested_at": datetime.now().isoformat()
        }

        print(f"[Orchestrator] 审批请求已创建: {approval_id}")
        print(f"  项目: {project_id}")
        print(f"  产出物: {msg.payload.get('artifact_type')}")
        print(f"  提交者: {msg.from_agent}")
        print(f"  [待接入飞书Bot推送审批卡片]")

    def approve(self, approval_id: str, approved: bool, comment: str = ""):
        req = self.pending_approvals.get(approval_id)
        if not req:
            return False

        req["status"] = "approved" if approved else "rejected"
        req["comment"] = comment

        project_id = req["project_id"]
        msg = req["msg"]

        if approved:
            print(f"[Orchestrator] 审批通过: {approval_id}")
            self._auto_advance(project_id, msg)
        else:
            print(f"[Orchestrator] 审批驳回: {approval_id}, 原因: {comment}")
            agent = self.agents.get(msg.from_agent)
            if agent:
                reject_msg = WireMessage(
                    trace_id=project_id,
                    from_agent="orchestrator",
                    to_agent=msg.from_agent,
                    msg_type=MessageType.APPROVAL_RESULT,
                    payload={
                        "approved": False,
                        "comment": comment,
                        "original_task": msg.payload
                    }
                )
                agent.receive(reject_msg)

        return True

    def _auto_advance(self, project_id: str, msg: WireMessage):
        psm = self.projects[project_id]
        current = psm.state

        transitions = {
            "init": ("prd_writing", "initiation"),
            "prd_review": ("design", "design"),
            "tech_review": ("development", "development"),
            "test_review": ("delivery", "delivery")
        }

        if current in transitions:
            next_state, next_phase = transitions[current]
            psm.transition(next_state)
            self.start_phase(project_id, next_phase)

    def _get_input_artifacts(self, project_id: str, phase_name: str) -> List[ArtifactRef]:
        refs = []
        if phase_name in ["design", "development"]:
            content = self.store.get_artifact(project_id, "prd")
            if content:
                refs.append(ArtifactRef(path=f"projects/{project_id}/prd_v1.0.0.md", artifact_type="prd"))
        if phase_name == "development":
            content = self.store.get_artifact(project_id, "tech_design")
            if content:
                refs.append(ArtifactRef(path=f"projects/{project_id}/tech_design_v1.0.0.md", artifact_type="tech_design"))
        return refs

    def _update_gantt(self, project_id: str, phase: str, status: str):
        if project_id not in self.gantt_data:
            self.gantt_data[project_id] = []

        entry = next((g for g in self.gantt_data[project_id] if g.get("phase") == phase), None)
        if not entry:
            entry = {
                "phase": phase,
                "start": datetime.now().isoformat(),
                "end": None,
                "status": status,
                "progress": 0
            }
            self.gantt_data[project_id].append(entry)
        else:
            entry["status"] = status
            if status == "done":
                entry["end"] = datetime.now().isoformat()
                entry["progress"] = 100
            elif status == "in_progress":
                entry["progress"] = 50

        import json
        gantt_json = json.dumps(self.gantt_data[project_id], ensure_ascii=False, indent=2)
        self.store.save_artifact(project_id, "gantt", gantt_json, 
                                version=datetime.now().strftime("%Y%m%d"))

    def get_gantt(self, project_id: str) -> List[Dict]:
        return self.gantt_data.get(project_id, [])

    def get_cost_report(self) -> Dict:
        return self.router.get_cost_report()
