# -*- coding: utf-8 -*-
"""命令行外壳。

两种运行方式：

  1. 普通 Python（推荐，跨机器可移植）
       python -m treegen seed=21 views=full quality=preview
     会自动找到 Blender 并在其中执行内核。

  2. 已经在 Blender 里
       blender -b --factory-startup --python -m treegen -- seed=21
     此时直接执行，不再套一层子进程。

输出：人类可读的日志走 stderr，结构化结果以一行 JSON 走 stdout，
前缀 TREEGEN_RESULT。退出码 0 表示成功且自检通过。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from . import __version__, schema
from .blender_env import blender_command, find_blender

EXIT_OK = 0
EXIT_BAD_PARAM = 2
EXIT_NO_BLENDER = 3
EXIT_FAILED = 4

RESULT_PREFIX = "TREEGEN_RESULT "


def _emit(payload):
    sys.stdout.write(RESULT_PREFIX + json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _log(*a):
    sys.stderr.write("[treegen] " + " ".join(str(x) for x in a) + "\n")
    sys.stderr.flush()


def _in_blender():
    try:
        import bpy  # noqa: F401
        return True
    except ImportError:
        return False


def _run_in_blender(argv):
    """在 Blender 进程内执行。"""
    from .blender.build import build
    params, errors = schema.parse(argv)
    if errors:
        _emit({"ok": False, "error": "bad_param", "detail": errors})
        return EXIT_BAD_PARAM
    params = schema.resolve(params)
    out_dir = os.path.abspath(params.pop("out"))
    _log("version", __version__, "| mode", params["mode"], "| seed", params["seed"],
         "| seeds", params.get("seeds") or "(none)",
         "| quality", params["quality"], "| views", ",".join(params["views"]) or "(none)")
    try:
        result = build(params, out_dir, log=_log)
    except Exception as e:                                     # 兜底：不让异常泄漏给调用方
        import traceback
        _emit({"ok": False, "error": "internal", "detail": "%s: %s" % (type(e).__name__, e),
               "traceback": traceback.format_exc(limit=6)})
        return EXIT_FAILED
    result["version"] = __version__
    _emit(result)
    return EXIT_OK if result["ok"] else EXIT_FAILED


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]

    if argv and argv[0] in ("-h", "--help"):
        _print_help()
        return EXIT_OK
    if argv and argv[0] == "--schema":
        print(json.dumps(schema.schema_json(), ensure_ascii=False, indent=2))
        return EXIT_OK
    if argv and argv[0] == "--version":
        print(__version__)
        return EXIT_OK

    if _in_blender():
        return _run_in_blender(argv)

    # ---- 宿主模式：先本地校验参数，再拉起 Blender
    params, errors = schema.parse(argv)
    if errors:
        _emit({"ok": False, "error": "bad_param", "detail": errors})
        return EXIT_BAD_PARAM

    blender = find_blender()
    if blender is None:
        _emit({"ok": False, "error": "blender_not_found",
               "detail": "未找到 Blender 可执行文件。请设置环境变量 TREEGEN_BLENDER，"
                         "或把 blender 加入 PATH。",
               "searched": ["TREEGEN_BLENDER", "PATH", "常见安装目录"]})
        return EXIT_NO_BLENDER

    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_bootstrap.py")
    cmd = blender_command(blender, script, argv)
    _log("blender:", blender)
    t = time.time()
    # stdout 只用来取那一行结构化结果，其余内容连同 Blender 的 stderr 一起透传到
    # 自己的 stderr：调用方（尤其是 MCP 任务日志）能实时看到阶段进度，而不是等跑完。
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=None, text=True,
                            encoding="utf-8", errors="replace", bufsize=1)
    line = None
    try:
        for ln in proc.stdout:
            if ln.startswith(RESULT_PREFIX):
                line = ln[len(RESULT_PREFIX):].strip()
            else:
                sys.stderr.write(ln)
                sys.stderr.flush()
    finally:
        proc.stdout.close()
        proc.wait()
    if line is None:
        _emit({"ok": False, "error": "no_result",
               "detail": "Blender 没有返回结果（它的输出已透传到 stderr）",
               "returncode": proc.returncode})
        return EXIT_FAILED
    payload = json.loads(line)
    payload["host_seconds"] = round(time.time() - t, 2)
    _emit(payload)
    if payload.get("error") == "bad_param":
        return EXIT_BAD_PARAM
    return EXIT_OK if payload.get("ok") else EXIT_FAILED


def _print_help():
    sys.stderr.write("treegen %s —— 程序化树木生成\n\n" % __version__)
    sys.stderr.write("用法: python -m treegen [key=value ...]\n\n")
    sys.stderr.write("示例:\n")
    sys.stderr.write("  python -m treegen seed=21 views=full quality=preview\n")
    sys.stderr.write("  python -m treegen seeds=1-12 views=full quality=preview   # 批量出 12 棵 + 拼图\n")
    sys.stderr.write("  python -m treegen seed=7 light=1,0,0.5 phototropism=0.4    # 向光性\n\n")
    sys.stderr.write("参数:\n")
    for p in schema.PARAMS:
        d = "" if p["default"] is None or p["default"] == "" else " (默认 %s)" % p["default"]
        sys.stderr.write("  %-17s %-6s %s%s\n" % (p["name"], p["type"], p["desc"], d))
    sys.stderr.write("\n其他: --schema 导出参数 schema, --version 版本号\n")


if __name__ == "__main__":
    sys.exit(main())
