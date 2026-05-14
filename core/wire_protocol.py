"""
SWP (Software Engineering Wire Protocol)
基于JSON-RPC 2.0扩展，强制关联产出物
"""
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Literal
from enum import Enum
import uuid
from datetime import datetime

class MessageType(Enum):
    TASK_ASSIGNMENT = "task_assignment"
    ARTIFACT_DELIVER = "artifact_deliver"
    REVIEW_REQUEST = "review_request"
    REVIEW_RESULT = "review_result"
    STATUS_UPDATE = "status_update"
    APPROVAL_REQUEST = "approval_request"  # 飞书人工审批
    APPROVAL_RESULT = "approval_result"
    CHANGE_REQUEST = "change_request"      # 需求/设计变更
    RISK_ALERT = "risk_alert"

class TaskStatus(Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    PENDING_REVIEW = "pending_review"
    PENDING_APPROVAL = "pending_approval"  # 等待人工确认
    APPROVED = "approved"
    REJECTED = "rejected"
    DONE = "done"
    BLOCKED = "blocked"

@dataclass
class ArtifactRef:
    """产出物引用，所有通信必须关联"""
    path: str                           # 仓库路径，如 /proj/v1.2/pm_prd.md
    version: str = "1.0.0"
    checksum: str = ""                  # git commit hash
    artifact_type: str = ""             # prd/tech_design/code/test_case

@dataclass
class TaskPayload:
    task_id: str
    task_type: str                      # implement_api/write_test/review_code
    title: str
    description: str
    input_artifacts: List[ArtifactRef] = field(default_factory=list)
    output_artifacts: List[ArtifactRef] = field(default_factory=list)
    complexity: Literal["low", "medium", "high"] = "medium"
    model_hint: str = "auto"            # auto或指定模型
    deadline: Optional[str] = None
    project_id: str = ""
    parent_task_id: Optional[str] = None

@dataclass
class WireMessage:
    jsonrpc: str = "2.0"
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    trace_id: str = ""                  # 用于全链路追踪
    from_agent: str = ""                # 发送方agent_id
    to_agent: str = ""                  # 接收方agent_id
    msg_type: MessageType = MessageType.TASK_ASSIGNMENT
    payload: Dict = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict:
        return {
            "jsonrpc": self.jsonrpc,
            "id": self.id,
            "trace_id": self.trace_id,
            "from": self.from_agent,
            "to": self.to_agent,
            "type": self.msg_type.value,
            "payload": self.payload,
            "timestamp": self.timestamp
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "WireMessage":
        return cls(
            jsonrpc=data.get("jsonrpc", "2.0"),
            id=data["id"],
            trace_id=data.get("trace_id", ""),
            from_agent=data["from"],
            to_agent=data["to"],
            msg_type=MessageType(data["type"]),
            payload=data["payload"],
            timestamp=data.get("timestamp", datetime.now().isoformat())
        )

# 标准产出物模板
ARTIFACT_TEMPLATES = {
    "prd": {
        "required_sections": ["背景", "目标用户", "功能需求", "非功能需求", "验收标准", "变更日志"],
        "format": "markdown",
        "naming": "{project}/prd_v{version}.md"
    },
    "tech_design": {
        "required_sections": ["架构概述", "技术选型", "模块划分", "接口设计", "数据库设计", "风险分析"],
        "format": "markdown",
        "naming": "{project}/tech_design_v{version}.md"
    },
    "api_contract": {
        "format": "openapi3_yaml",
        "naming": "{project}/api_v{version}.yaml"
    },
    "task_board": {
        "format": "yaml",
        "naming": "{project}/tasks_v{version}.yaml"
    },
    "code": {
        "format": "source_code",
        "naming": "{project}/src/{module}/{file}"
    },
    "unit_test": {
        "format": "source_code",
        "naming": "{project}/test/{module}/{file}"
    },
    "test_case": {
        "format": "source_code",
        "naming": "{project}/e2e/{file}.spec.ts"
    },
    "test_report": {
        "format": "json",
        "naming": "{project}/reports/test_v{version}.json"
    },
    "change_log": {
        "format": "markdown",
        "naming": "{project}/changes_v{version}.md"
    }
}
