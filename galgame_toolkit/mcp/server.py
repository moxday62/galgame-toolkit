"""MCP Server 绑定（惰性导入官方 SDK）。

SDK 属于可选依赖：未安装 ``mcp`` 包时，导入本模块不报错，只有真正启动
``run_server()`` 时抛出 :class:`MCPDependencyError`，由 CLI 给出降级提示。
核心库回归不依赖真实 MCP runtime。

首轮采用统一 dispatch 工具对接协议：

- ``galgame_list_tools``：返回适配层筛出的工具清单与 JSON Schema；
- ``galgame_call_tool``：按工具名 + 参数字典分发到门面函数。

这样不需要为每个目录工具动态生成 SDK 函数签名，对接面最小；后续若需要
每工具独立签名与原生 ``tools/list`` 描述，可在本模块按所装 SDK 版本扩展。
"""

from __future__ import annotations

from typing import Any

from . import adapter


class MCPDependencyError(RuntimeError):
    """缺少 MCP SDK 依赖时抛出，附带安装提示。"""


def is_sdk_available() -> bool:
    """探测官方 ``mcp`` 包是否可导入（不触发顶层硬依赖）。"""

    try:
        return importlib_find_spec("mcp")
    except Exception:  # noqa: BLE001 - 探测失败一律视为不可用
        return False


def importlib_find_spec(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def _load_fastmcp():
    try:
        from mcp.server.fastmcp import FastMCP  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001
        raise MCPDependencyError(
            "未安装 MCP SDK。请先安装可选依赖：pip install mcp"
        ) from exc
    return FastMCP


def build_server() -> Any:
    """构建注册好工具的 FastMCP 实例；SDK 缺失时抛 :class:`MCPDependencyError`。"""

    FastMCP = _load_fastmcp()
    mcp = FastMCP("galgame-toolkit")

    def galgame_list_tools() -> list[dict[str, Any]]:
        return adapter.list_mcp_tools()

    def galgame_call_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return adapter.invoke_mcp_tool(name, arguments)

    # FastMCP 装饰器注册；统一两个入口，schema 固定。
    mcp.tool()(galgame_list_tools)
    mcp.tool()(galgame_call_tool)
    return mcp


def run_server() -> None:
    """以 stdio 传输启动 MCP Server（本地 AI 客户端默认对接方式）。"""

    mcp = build_server()
    mcp.run()
