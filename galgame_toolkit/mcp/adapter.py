"""MCP 工具适配层（纯数据，不依赖 MCP SDK）。

本模块只做三件与协议无关的事：

1. 从工具目录（``toolbox.catalog``）筛出可被无状态调用的纯本地工具；
2. 按目录端口生成 MCP 工具的 JSON Schema 入参描述；
3. 按工具名分发到对应门面函数，并把返回值序列化成 JSON 友好结构。

真正的 MCP SDK 绑定在 :mod:`galgame_toolkit.mcp.server` 惰性完成；未安装 SDK
时本模块仍可独立测试清单生成、参数映射与序列化逻辑。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .. import toolbox
from ..toolbox import catalog

# 端口名 -> JSON Schema 类型；未命中的端口按 string 处理。
_BOOL_PORTS = {
    "white_bg",
    "keep_aspect",
    "allow_online",
    "allow_manual",
    "include_unused",
    "confirmed_only",
}
_INT_PORTS = {
    "size",
    "steps",
    "threshold",
    "palette_budget",
    "width",
    "height",
    "seed",
    "upscale_scale",
    "cfg",
}
_NUMBER_PORTS = {
    "crop_bottom",
    "image_strength",
    "lora_strength_model",
    "lora_strength_clip",
}
_ARRAY_PORTS = {"palette", "reference_images", "views", "controlnet_image"}

_CALL_RE = re.compile(r"\s*([A-Za-z_]\w*)\s*\(")


class MCPToolError(LookupError):
    """MCP 工具未登记或调用参数非法时抛出。"""


def _port_json_type(name: str) -> str:
    if name in _BOOL_PORTS:
        return "boolean"
    if name in _INT_PORTS:
        return "integer"
    if name in _NUMBER_PORTS:
        return "number"
    if name in _ARRAY_PORTS:
        return "array"
    return "string"


def _eligible(entry: catalog.ToolEntry) -> bool:
    """首轮可被无状态 MCP 调用的工具：纯本地、且不要求领域对象入参。

    ``needs-engine`` / ``needs-backend`` 依赖运行中实例或外部服务，无状态
    单次调用接不住，暂不暴露；要求 ``StoryScript`` / ``ResourceBundle`` 等
    领域对象入参的工具，需先由上游产物喂入，也暂不暴露。
    """

    if entry.dependency != "pure-data":
        return False
    return not any(p.kind == "type" for p in entry.inputs)


def _param_names(entry: catalog.ToolEntry) -> list[str]:
    return [p.name for p in entry.inputs if p.kind == "param"]


def _input_schema(entry: catalog.ToolEntry) -> dict[str, Any]:
    properties: dict[str, Any] = {}
    required: list[str] = []
    for port in entry.inputs:
        if port.kind != "param":
            continue
        properties[port.name] = {
            "type": _port_json_type(port.name),
            "description": port.description,
        }
        if port.kind == "param" and not port.optional:
            required.append(port.name)
    return {"type": "object", "properties": properties, "required": required}


def list_mcp_tools() -> list[dict[str, Any]]:
    """返回可暴露给 MCP 客户端的工具清单（机器可读元数据）。"""

    tools: list[dict[str, Any]] = []
    for entry in catalog._all_entries():
        if not _eligible(entry):
            continue
        tools.append(
            {
                "name": entry.tool_id,
                "label": entry.label,
                "description": entry.description,
                "group": entry.group,
                "dependency": entry.dependency,
                "side_effect": entry.side_effect,
                "input_schema": _input_schema(entry),
            }
        )
    return tools


def _function_name(entry: catalog.ToolEntry) -> str:
    match = _CALL_RE.match(entry.python_call)
    if not match:
        raise MCPToolError(f"目录条目无法解析门面函数: {entry.tool_id}")
    return match.group(1)


def _serialize(value: Any) -> Any:
    """把门面返回值递归成 JSON 友好结构。"""

    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "to_dict"):
        return _serialize(value.to_dict())
    if isinstance(value, dict):
        return {str(k): _serialize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize(v) for v in value]
    return _serialize(getattr(value, "__dict__", {}))


def invoke_mcp_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """按工具名分发到门面函数并返回序列化结果。

    只绑定目录登记的 param 端口；未登记的键忽略，领域对象端口不传。
    门面内部异常向上抛由 server 层包装成 MCP 错误，不在此吞掉。
    """

    entry = catalog.get_tool(name)
    if entry is None:
        raise MCPToolError(f"未登记的 MCP 工具: {name}")

    fn_name = _function_name(entry)
    if not hasattr(toolbox, fn_name):
        raise MCPToolError(f"门面函数在包级不可解析: {fn_name}")
    fn = getattr(toolbox, fn_name)

    allowed = set(_param_names(entry))
    kwargs = {k: v for k, v in (arguments or {}).items() if k in allowed}

    result = fn(**kwargs)
    return {"tool": name, "result": _serialize(result)}
