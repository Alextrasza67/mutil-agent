"""
Ollama本地客户端封装
"""
import requests
from typing import List, Dict, Generator

class OllamaClient:
    def __init__(self, base_url: str = "http://localhost:11434"):
        self.base_url = base_url

    def list_models(self) -> List[str]:
        """列出本地可用模型"""
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=10)
            data = resp.json()
            return [m["name"] for m in data.get("models", [])]
        except Exception as e:
            print(f"[Ollama] 连接失败: {e}")
            return []

    def chat(self, model: str, messages: List[Dict], 
             temperature: float = 0.7, max_tokens: int = 4096,
             stream: bool = False) -> str:
        """非流式对话"""
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens
            }
        }

        try:
            resp = requests.post(url, json=payload, timeout=300)
            data = resp.json()
            return data.get("message", {}).get("content", "")
        except Exception as e:
            return f"[Ollama Error] {str(e)}"

    def chat_stream(self, model: str, messages: List[Dict],
                    temperature: float = 0.7, max_tokens: int = 4096) -> Generator[str, None, None]:
        """流式对话（用于长文本生成）"""
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens
            }
        }

        try:
            with requests.post(url, json=payload, stream=True, timeout=300) as resp:
                for line in resp.iter_lines():
                    if line:
                        data = json.loads(line)
                        chunk = data.get("message", {}).get("content", "")
                        if chunk:
                            yield chunk
        except Exception as e:
            yield f"[Ollama Stream Error] {str(e)}"

    def pull_model(self, model: str) -> bool:
        """拉取模型（首次使用）"""
        url = f"{self.base_url}/api/pull"
        try:
            resp = requests.post(url, json={"name": model}, stream=True, timeout=600)
            for line in resp.iter_lines():
                if line:
                    data = json.loads(line)
                    if data.get("status") == "success":
                        return True
            return False
        except Exception as e:
            print(f"[Ollama] 拉取模型失败: {e}")
            return False
