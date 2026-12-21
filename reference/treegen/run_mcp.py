# -*- coding: utf-8 -*-
"""MCP 服务器启动器（供 MCP 客户端配置使用）。

客户端通常只支持 ``command + args``，不一定支持设置工作目录，
所以这里把包目录塞进 sys.path，再用绝对路径启动，避免依赖 cwd。

    python C:/.../tree/run_mcp.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from treegen.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
