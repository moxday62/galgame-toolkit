# -*- coding: utf-8 -*-
"""Blender 可执行文件探测。

不写死任何本机路径。按以下顺序查找：
  1. 环境变量 TREEGEN_BLENDER
  2. 系统 PATH 里的 blender / blender.exe
  3. 各平台常见安装位置（通配匹配，支持多个版本并存）

找不到时返回 None，由调用方给出可行动的报错。
"""
from __future__ import annotations

import glob
import os
import shutil
import sys


def find_blender():
    """返回可执行文件路径，找不到返回 None。"""
    env = os.environ.get("TREEGEN_BLENDER")
    if env and os.path.isfile(env):
        return env

    which = shutil.which("blender") or shutil.which("blender.exe")
    if which:
        return which

    pats = []
    if sys.platform.startswith("win"):
        for root in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     os.environ.get("LOCALAPPDATA", "")):
            if root:
                pats.append(os.path.join(root, "Blender Foundation", "Blender *", "blender.exe"))
    elif sys.platform == "darwin":
        pats += ["/Applications/Blender*.app/Contents/MacOS/Blender",
                 os.path.expanduser("~/Applications/Blender*.app/Contents/MacOS/Blender")]
    else:
        pats += ["/usr/bin/blender", "/usr/local/bin/blender",
                 "/opt/blender*/blender", os.path.expanduser("~/blender*/blender"),
                 "/snap/bin/blender"]

    hits = []
    for p in pats:
        hits.extend(glob.glob(p))
    hits = [h for h in hits if os.path.isfile(h)]
    if not hits:
        return None
    # 版本号高的优先
    return sorted(hits)[-1]


def blender_command(blender, script, args):
    """拼出完整的命令行。"""
    return [blender, "-b", "--factory-startup", "--python", script, "--"] + list(args)
