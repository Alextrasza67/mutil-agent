"""
Model Router v4 - 支持多供应商 + 工具调用
"""
import os
import re
import toml
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
import requests

@dataclass
class ProviderConfig:
    name: str
    type: str
    base_url: str
    api_key: str
    custom_headers: Dict = field(default_factory=dict)

@dataclass
class ModelConfig:
    name: str
    provider_name: str
    api_model: str
    max_context_size: int
    capabilities: List[str]
    display_name: str

class ModelRouter:
    def __init__(self, config_path: str = "config.toml",
                 cli_model: Optional[str] = None,
                 cli_config_override: Optional[str] = None):
        self.config_path = config_path
        self.cli_model = cli_model
        self.raw_config = {}

        if cli_config_override:
            self.raw_config = toml.loads(cli_config_override)
        else:
            with open(config_path, 'r', encoding='utf-8') as f:
                self.raw_config = toml.load(f)

        self.default_model: str = self.raw_config.get("default_model", "")
        self.providers: Dict[str, ProviderConfig] = {}
        self.models: Dict[str, ModelConfig] = {}
        self.agent_models: Dict[str, str] = {}

        budget_cfg = self.raw_config.get("budget", {})
        self.monthly_limit = budget_cfg.get("monthly_limit_cny", 200.0)
        self.daily_limit = budget_cfg.get("daily_limit_cny", 10.0)
        self.monthly_spent = 0.0
        self.daily_spent = 0.0

        self._parse_providers()
        self._parse_models()
        self._parse_agent_mappings()
        self._validate()

    def _parse_providers(self):
        providers_raw = self.raw_config.get("providers", {})
        for name, cfg in providers_raw.items():
            api_key = cfg.get("api_key", "")
            if api_key.startswith("${") and api_key.endswith("}"):
                env_var = api_key[2:-1]
                api_key = os.getenv(env_var, "")

            self.providers[name] = ProviderConfig(
                name=name,
                type=cfg.get("type", "openai_legacy"),
                base_url=cfg.get("base_url", ""),
                api_key=api_key,
                custom_headers=cfg.get("custom_headers", {})
            )

    def _parse_models(self):
        models_raw = self.raw_config.get("models", {})
        for name, cfg in models_raw.items():
            self.models[name] = ModelConfig(
                name=name,
                provider_name=cfg["provider"],
                api_model=cfg["model"],
                max_context_size=cfg.get("max_context_size", 32768),
                capabilities=cfg.get("capabilities", []),
                display_name=cfg.get("display_name", name)
            )

    def _parse_agent_mappings(self):
        agents_raw = self.raw_config.get("agents", {})
        for agent_id, cfg in agents_raw.items():
            model = cfg.get("model", "default")
            self.agent_models[agent_id] = model

    def _validate(self):
        if not self.default_model:
            raise ValueError("配置缺少 default_model")
        if self.default_model not in self.models and self.default_model != "default":
            raise ValueError(f"default_model '{self.default_model}' 未定义")

        for agent_id, model_name in self.agent_models.items():
            if model_name != "default" and model_name not in self.models:
                raise ValueError(f"Agent '{agent_id}' 模型 '{model_name}' 未定义")

    def get_model_for_agent(self, agent_id: str,
                            task_type: Optional[str] = None,
                            context_length: int = 0) -> str:
        if self.cli_model and self.cli_model in self.models:
            return self.cli_model

        agent_model = self.agent_models.get(agent_id, "default")
        if agent_model != "default":
            if self._is_model_available(agent_model, context_length):
                return agent_model

        if self._is_model_available(self.default_model, context_length):
            return self.default_model

        for name, model in self.models.items():
            if self._is_model_available(name, context_length):
                return name

        raise RuntimeError("无可用模型")

    def _is_model_available(self, model_name: str, context_length: int = 0) -> bool:
        if model_name not in self.models:
            return False

        model = self.models[model_name]
        if context_length > model.max_context_size * 0.9:
            return False

        provider = self.providers.get(model.provider_name)
        if provider and provider.type == "ollama":
            return True

        if self.monthly_spent >= self.monthly_limit:
            return False
        if self.daily_spent >= self.daily_limit:
            return False

        return True

    def get_model_config(self, model_name: str) -> ModelConfig:
        if model_name not in self.models:
            raise ValueError(f"未知模型: {model_name}")
        return self.models[model_name]

    def get_provider_config(self, provider_name: str) -> ProviderConfig:
        if provider_name not in self.providers:
            raise ValueError(f"未知供应商: {provider_name}")
        return self.providers[provider_name]

    def call(self, model_name: str, messages: List[Dict],
             temperature: float = 0.7, max_tokens: int = 4096,
             tools: Optional[List[Dict]] = None) -> str:
        """统一调用接口，支持tools参数"""
        model_cfg = self.get_model_config(model_name)
        provider_cfg = self.get_provider_config(model_cfg.provider_name)

        if provider_cfg.type == "ollama":
            return self._call_ollama(provider_cfg, model_cfg, messages, temperature, max_tokens)
        elif provider_cfg.type == "anthropic":
            return self._call_anthropic(provider_cfg, model_cfg, messages, temperature, max_tokens, tools)
        elif provider_cfg.type in ["openai_legacy", "kimi"]:
            return self._call_openai_compatible(provider_cfg, model_cfg, messages, temperature, max_tokens, tools)
        elif provider_cfg.type == "gemini":
            return self._call_gemini(provider_cfg, model_cfg, messages, temperature, max_tokens)
        else:
            return f"[Error] 不支持的provider类型: {provider_cfg.type}"

    def _call_ollama(self, provider: ProviderConfig, model: ModelConfig,
                     messages: List[Dict], temperature: float, max_tokens: int) -> str:
        url = f"{provider.base_url}/api/chat"
        payload = {
            "model": model.api_model,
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

    def _call_openai_compatible(self, provider: ProviderConfig, model: ModelConfig,
                                messages: List[Dict], temperature: float, max_tokens: int,
                                tools: Optional[List[Dict]] = None) -> str:
        headers = {
            "Authorization": f"Bearer {provider.api_key}",
            "Content-Type": "application/json"
        }
        headers.update(provider.custom_headers)

        payload = {
            "model": model.api_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            resp = requests.post(
                f"{provider.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=120
            )
            data = resp.json()

            # 检查是否有工具调用
            if "choices" in data and len(data["choices"]) > 0:
                choice = data["choices"][0]
                message = choice.get("message", {})

                # 如果有工具调用，返回tool_calls信息
                if "tool_calls" in message and message["tool_calls"]:
                    tool_calls = message["tool_calls"]
                    # 简化：返回工具调用描述，实际应由上层处理执行
                    tool_desc = []
                    for tc in tool_calls:
                        fn = tc.get("function", {})
                        tool_desc.append(f"[TOOL_CALL] {fn.get('name')}({fn.get('arguments', '{}')})")
                    return "\n".join(tool_desc) + "\n" + message.get("content", "")

                return message.get("content", "")

            usage = data.get("usage", {})
            self._estimate_and_record_cost(model, usage)

            return data["choices"][0]["message"]["content"]
        except Exception as e:
            return f"[API Error] {str(e)}"

    def _call_anthropic(self, provider: ProviderConfig, model: ModelConfig,
                        messages: List[Dict], temperature: float, max_tokens: int,
                        tools: Optional[List[Dict]] = None) -> str:
        headers = {
            "x-api-key": provider.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json"
        }
        headers.update(provider.custom_headers)

        system_msg = ""
        anthropic_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                anthropic_messages.append(msg)

        payload = {
            "model": model.api_model,
            "messages": anthropic_messages,
            "max_tokens": max_tokens,
            "temperature": temperature
        }
        if system_msg:
            payload["system"] = system_msg
        if tools:
            payload["tools"] = tools

        try:
            resp = requests.post(
                f"{provider.base_url}/v1/messages",
                headers=headers,
                json=payload,
                timeout=120
            )
            data = resp.json()

            # 检查工具调用
            if "content" in data:
                for block in data["content"]:
                    if block.get("type") == "tool_use":
                        return f"[TOOL_CALL] {block.get('name')}({json.dumps(block.get('input', {}))})"
                for block in data["content"]:
                    if block.get("type") == "text":
                        return block.get("text", "")

            usage = data.get("usage", {})
            self._estimate_and_record_cost(model, usage)

            return ""
        except Exception as e:
            return f"[Anthropic Error] {str(e)}"

    def _call_gemini(self, provider: ProviderConfig, model: ModelConfig,
                     messages: List[Dict], temperature: float, max_tokens: int) -> str:
        return "[Gemini] 尚未实现"

    def _estimate_and_record_cost(self, model: ModelConfig, usage: Dict):
        input_tokens = usage.get("prompt_tokens", 0) or usage.get("input_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0) or usage.get("output_tokens", 0)

        price_table = {
            "deepseek-v4-flash": (1.0, 2.0),
            "deepseek-v4-pro": (3.0, 6.0),
            "kimi-k2.5": (8.0, 32.0),
            "kimi-k2.6": (10.0, 40.0),
            "qwen3.6-27b": (3.0, 18.0),
            "qwen3.6-35b-a3b": (1.8, 10.8),
            "z-ai/glm4.7": (0, 0),
            "minimaxai/minimax-m2.1": (0, 0),
        }

        price = price_table.get(model.api_model, (0, 0))
        cost = (input_tokens / 1e6 * price[0]) + (output_tokens / 1e6 * price[1])

        self.monthly_spent += cost
        self.daily_spent += cost

        if self.monthly_spent >= self.monthly_limit * self.raw_config.get("budget", {}).get("alert_threshold", 0.8):
            print(f"[WARNING] 月度预算告警: {self.monthly_spent:.2f}/{self.monthly_limit} CNY")

    def get_cost_report(self) -> Dict:
        return {
            "daily_spent_cny": round(self.daily_spent, 2),
            "monthly_spent_cny": round(self.monthly_spent, 2),
            "daily_limit_cny": self.daily_limit,
            "monthly_limit_cny": self.monthly_limit,
            "default_model": self.default_model,
            "cli_override": self.cli_model or None
        }

    def list_available_models(self) -> List[Dict]:
        result = []
        for name, model in self.models.items():
            provider = self.providers.get(model.provider_name)
            available = self._is_model_available(name)
            result.append({
                "name": name,
                "display_name": model.display_name,
                "provider": model.provider_name,
                "api_model": model.api_model,
                "type": provider.type if provider else "unknown",
                "max_context": model.max_context_size,
                "capabilities": model.capabilities,
                "available": available
            })
        return result
