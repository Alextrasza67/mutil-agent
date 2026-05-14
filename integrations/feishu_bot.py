"""
飞书Bot集成 - 人工审批节点
支持：审批卡片推送、结果回调、进度通知
"""
import os
import json
import requests
from typing import Dict, Optional
from datetime import datetime

class FeishuBot:
    def __init__(self, app_id: str = None, app_secret: str = None, 
                 webhook_url: str = None, approval_chat_id: str = None):
        self.app_id = app_id or os.getenv("FEISHU_APP_ID", "")
        self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET", "")
        self.webhook_url = webhook_url or os.getenv("FEISHU_WEBHOOK", "")
        self.approval_chat_id = approval_chat_id or os.getenv("FEISHU_CHAT_ID", "")
        self.tenant_access_token = None

    def _get_tenant_token(self) -> str:
        """获取飞书tenant_access_token"""
        if self.tenant_access_token:
            return self.tenant_access_token

        url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
        resp = requests.post(url, json={
            "app_id": self.app_id,
            "app_secret": self.app_secret
        })
        data = resp.json()
        self.tenant_access_token = data.get("tenant_access_token", "")
        return self.tenant_access_token

    def send_approval_card(self, approval_id: str, project_id: str,
                          artifact_type: str, submitter: str,
                          content_preview: str = "", 
                          artifact_url: str = "") -> bool:
        """发送审批卡片到飞书群/个人"""

        token = self._get_tenant_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

        # 构建卡片内容
        card = {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": f"🔍 审批请求: {artifact_type}"
                },
                "template": "blue"
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**项目:** {project_id}\n**提交者:** {submitter}\n**产出物:** {artifact_type}\n**时间:** {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                    }
                },
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**内容预览:**\n```{content_preview[:500]}```"
                    }
                },
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "✅ 通过"},
                            "type": "primary",
                            "value": {"action": "approve", "approval_id": approval_id}
                        },
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "❌ 驳回"},
                            "type": "danger",
                            "value": {"action": "reject", "approval_id": approval_id}
                        }
                    ]
                }
            ]
        }

        payload = {
            "receive_id": self.approval_chat_id,
            "msg_type": "interactive",
            "content": json.dumps(card)
        }

        url = "https://open.feishu.cn/open-apis/im/v1/messages"
        resp = requests.post(url, headers=headers, json=payload, 
                            params={"receive_id_type": "chat_id"})

        if resp.status_code == 200:
            print(f"[FeishuBot] 审批卡片已发送: {approval_id}")
            return True
        else:
            print(f"[FeishuBot] 发送失败: {resp.text}")
            return False

    def send_progress_notification(self, project_id: str, phase: str,
                                   status: str, progress: int,
                                   gantt_image_url: str = "") -> bool:
        """发送进度通知"""
        if not self.webhook_url:
            return False

        color = "green" if status == "done" else "blue" if status == "in_progress" else "grey"

        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": f"📊 项目进度: {project_id}"},
                    "template": color
                },
                "elements": [
                    {
                        "tag": "div",
                        "text": {
                            "tag": "lark_md",
                            "content": f"**当前阶段:** {phase}\n**状态:** {status}\n**进度:** {progress}%"
                        }
                    }
                ]
            }
        }

        resp = requests.post(self.webhook_url, json=payload)
        return resp.status_code == 200

    def handle_webhook(self, request_body: Dict) -> Dict:
        """处理飞书回调（审批结果、消息事件）"""
        # 解析事件类型
        event_type = request_body.get("header", {}).get("event_type", "")

        if event_type == "im.message.receive_v1":
            # 处理消息
            message = request_body.get("event", {}).get("message", {})
            content = json.loads(message.get("content", "{}"))

            # 检查是否是按钮点击
            if message.get("msg_type") == "interactive":
                action = content.get("action", {})
                if action.get("value", {}).get("action") == "approve":
                    approval_id = action["value"]["approval_id"]
                    return {"action": "approve", "approval_id": approval_id}
                elif action.get("value", {}).get("action") == "reject":
                    approval_id = action["value"]["approval_id"]
                    return {"action": "reject", "approval_id": approval_id}

        return {}
