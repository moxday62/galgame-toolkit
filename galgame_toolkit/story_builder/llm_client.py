"""可选的 LLM 调用客户端（OpenAI 兼容 chat/completions 协议）。

定位
----
标注器（:mod:`annotator`）与审查器（:mod:`review`）只依赖本模块暴露的
:class:`OpenAiCompatibleClient` 抽象，不直接拼 HTTP；传输层可注入，便于离线测试、
替换厂商实现或对接自建兼容端点。

接入纪律（与既有在线绘图后端保持一致）：

- 凭证只从构造参数或环境变量读取，**不写进代码、清单、日志或产物元数据**；
- 缺凭证、端点不可达或返回为空时，抛出明确的 :class:`LlmClientError`，不伪装成功；
- 不内置厂商 SDK、不随包携带模型权重；本模块仅使用标准库 ``urllib``，无第三方依赖；
- 默认不启用：未配置凭证时标注 / 审查链路走规则兜底，不主动探活在线服务。

环境变量优先级（参数 > 环境变量）：

- 端点：``TOOLKIT_LLM_BASE_URL`` → ``OPENAI_BASE_URL`` → 默认公开端点；
- 凭证：``TOOLKIT_LLM_API_KEY`` → ``OPENAI_API_KEY``；
- 模型：``TOOLKIT_LLM_MODEL`` → ``OPENAI_MODEL`` → 默认模型标识。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

#: 默认 OpenAI 兼容端点；可被参数或环境变量覆盖。
DEFAULT_ENDPOINT = "https://api.openai.com/v1"

#: 默认模型标识；不同接入方可能使用别名，保留为可配置项。
DEFAULT_MODEL = "gpt-4o-mini"

#: 凭证环境变量（按顺序取第一个非空）。
_CREDENTIAL_ENV = ("TOOLKIT_LLM_API_KEY", "OPENAI_API_KEY")
#: 端点环境变量。
_ENDPOINT_ENV = ("TOOLKIT_LLM_BASE_URL", "OPENAI_BASE_URL")
#: 模型环境变量。
_MODEL_ENV = ("TOOLKIT_LLM_MODEL", "OPENAI_MODEL")

#: 自定义传输函数签名：接收请求报文 dict，返回响应报文 dict。
Transport = Callable[[dict[str, Any]], dict[str, Any]]


class LlmClientError(Exception):
    """LLM 调用失败：缺凭证、网络不可达、报文解析失败或返回为空。"""


@dataclass(frozen=True)
class LlmConfig:
    """LLM 接入配置。

    Attributes:
        endpoint: OpenAI 兼容服务根地址（不带末尾斜杠）。
        api_key: 访问凭证；为空表示未配置，调用方应走规则兜底。
        model: 模型标识。
        timeout: 单次请求超时秒数。
        temperature: 采样温度，归属 / 审查类任务偏低以保持稳定。
    """

    endpoint: str
    api_key: str | None
    model: str
    timeout: float = 30.0
    temperature: float = 0.2

    @classmethod
    def from_env(
        cls,
        endpoint: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
    ) -> "LlmConfig":
        """从参数优先、环境变量兜底构造配置；凭证不在返回对象之外回显。"""

        resolved_endpoint = (
            endpoint
            or next((os.environ.get(name) for name in _ENDPOINT_ENV if os.environ.get(name)), None)
            or DEFAULT_ENDPOINT
        ).rstrip("/")
        resolved_key = api_key or next(
            (os.environ.get(name) for name in _CREDENTIAL_ENV if os.environ.get(name)),
            None,
        )
        resolved_model = (
            model
            or next((os.environ.get(name) for name in _MODEL_ENV if os.environ.get(name)), None)
            or DEFAULT_MODEL
        )
        return cls(
            endpoint=resolved_endpoint,
            api_key=resolved_key,
            model=resolved_model,
            timeout=timeout if timeout is not None else 30.0,
        )


class OpenAiCompatibleClient:
    """OpenAI 兼容 chat/completions 客户端。

    传输层可通过 ``transport`` 注入：离线测试传入固定返回的假传输；对接其他兼容
    协议时可只替换传输或端点。未注入时使用标准库 ``urllib`` 实现。
    """

    def __init__(
        self,
        config: LlmConfig | None = None,
        transport: Transport | None = None,
    ) -> None:
        self._config = config or LlmConfig.from_env()
        self._transport = transport

    @property
    def config(self) -> LlmConfig:
        """只读访问接入配置。"""

        return self._config

    def has_credentials(self) -> bool:
        """是否已配置凭证；不主动探活在线服务。"""

        return bool(self._config.api_key)

    def chat(self, messages: list[dict[str, Any]], *, response_json: bool = True) -> str:
        """发起一轮对话，返回 ``choices[0].message.content`` 文本。

        Args:
            messages: OpenAI 风格消息列表（``role`` / ``content``）。
            response_json: 为真时在请求里要求 JSON 输出（兼容端点按能力支持）。

        Raises:
            LlmClientError: 缺凭证、请求失败、解析失败或返回内容为空。
        """

        if not self.has_credentials():
            raise LlmClientError(
                "未配置 LLM 凭证（环境变量 TOOLKIT_LLM_API_KEY 或 OPENAI_API_KEY）；"
                "请注入配置客户端或改用规则标注 / 审查兜底。"
            )

        payload: dict[str, Any] = {
            "model": self._config.model,
            "messages": messages,
            "temperature": self._config.temperature,
        }
        if response_json:
            payload["response_format"] = {"type": "json_object"}

        try:
            response = self._transport(payload) if self._transport else self._urllib_transport(payload)
        except LlmClientError:
            raise
        except Exception as exc:  # 网络 / 序列化 / 解析异常统一封装
            raise LlmClientError(f"LLM 请求失败：{exc}") from exc

        content = self._extract_content(response)
        if not content.strip():
            raise LlmClientError("LLM 返回空内容，未取得可用标注 / 审查结果。")
        return content

    # ---------- 解析与默认传输 ----------

    @staticmethod
    def _extract_content(response: dict[str, Any]) -> str:
        """从 chat/completions 响应里取首条消息内容，容错字段缺失。"""

        choices = response.get("choices") or []
        if not choices:
            raise LlmClientError("LLM 响应缺少 choices 列表。")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if content is None:
            raise LlmClientError("LLM 响应消息缺少 content 字段。")
        return str(content)

    def _urllib_transport(self, payload: dict[str, Any]) -> dict[str, Any]:
        """默认标准库传输：POST 到 ``{endpoint}/chat/completions``。"""

        url = f"{self._config.endpoint}/chat/completions"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._config.api_key}",
        }
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self._config.timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise LlmClientError(f"HTTP {exc.code}：{detail[:200]}") from exc
        except urllib.error.URLError as exc:
            raise LlmClientError(f"端点不可达：{exc.reason}") from exc
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LlmClientError(f"响应不是合法 JSON：{exc}") from exc
