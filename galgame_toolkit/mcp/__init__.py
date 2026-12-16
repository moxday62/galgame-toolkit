"""MCP 外部协议接入层。

适配逻辑（清单筛选、Schema 生成、门面分发、结果序列化）在 :mod:`adapter`，
纯数据可独立测试；SDK 绑定在 :mod:`server` 惰性完成，未装 ``mcp`` 包时
不影响核心库与回归。
"""

from __future__ import annotations

from .adapter import (
    MCPToolError,
    invoke_mcp_tool,
    list_mcp_tools,
)
from .server import MCPDependencyError, build_server, is_sdk_available, run_server

__all__ = [
    "MCPToolError",
    "MCPDependencyError",
    "list_mcp_tools",
    "invoke_mcp_tool",
    "build_server",
    "is_sdk_available",
    "run_server",
]
