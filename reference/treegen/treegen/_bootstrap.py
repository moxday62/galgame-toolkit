# -*- coding: utf-8 -*-
"""在 Blender 内部运行的引导脚本。

Blender 的 --python 是按文件路径执行的，没有包上下文，所以这里手动
把包目录加入 sys.path，再按模块方式导入。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from treegen.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
