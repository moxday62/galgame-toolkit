"""treegen 薄 subprocess 门面。

不导入 treegen 内核（避免 numpy / bpy 牵拉工具库纯数据层）；按源码目录定位外部 CLI，
构造 ``key=value`` 参数拉起 ``python -m treegen``，解析 ``TREEGEN_RESULT`` 结构化结果。

降级纪律（对齐绘图 / 抠图 / 音频后端）：缺源码目录、缺 Blender、超时或无结果时，
返回 ``ok=False`` 与明确警告，**不伪装**建模 / 渲染产物；不回显凭证、不把本机路径写进产物。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

RESULT_PREFIX = "TREEGEN_RESULT "
ENV_HOME = "GALGAME_TREEGEN_HOME"

# 退出码口径（与 treegen/cli.py 保持一致）：0 成功，2 坏参数，3 无 Blender，4 失败。
_EXIT_LABEL = {2: "bad_param", 3: "blender_not_found", 4: "failed"}


def _default_source_dir() -> Path:
    """定位随仓库分发的 treegen 源码目录；环境变量优先。"""

    env = os.environ.get(ENV_HOME)
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    repo = here.parents[3]
    return repo / "reference" / "treegen"


@dataclass
class TreegenResult:
    """一次 treegen 调起的结构化结果（纯数据契约）。"""

    ok: bool
    payload: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0
    source_dir: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "payload": self.payload,
            "warnings": self.warnings,
            "error": self.error,
            "seconds": self.seconds,
            "source_dir": self.source_dir,
        }


def _argv_from_params(params: dict[str, Any]) -> list[str]:
    """把参数字典转成 treegen CLI 的 ``key=value`` 序列。"""

    argv: list[str] = []
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, bool):
            rendered = "true" if value else "false"
        elif isinstance(value, (list, tuple)):
            rendered = ",".join(str(item) for item in value)
        else:
            rendered = str(value)
        argv.append(f"{key}={rendered}")
    return argv


def run_treegen(
    params: dict[str, Any] | None = None,
    source_dir: str | os.PathLike[str] | None = None,
    python_executable: str | None = None,
    timeout: float | None = None,
) -> TreegenResult:
    """调起外部 treegen CLI 生成树木；缺环境时守卫降级，不抛异常。

    :param params: treegen 参数字典（口径见 treegen/schema.py），None 值跳过；
    :param source_dir: treegen 源码目录，缺省取环境变量或仓库内 ``reference/treegen``；
    :param python_executable: 解释器路径，缺省用当前 Python；
    :param timeout: 秒级超时，超时返回失败而不是挂起；
    """

    params = dict(params or {})
    src = Path(source_dir) if source_dir else _default_source_dir()

    if not src.is_dir():
        return TreegenResult(
            ok=False,
            warnings=[f"未找到 treegen 源码目录: {src}；附属工具未随包分发或路径已移动"],
            error="source_not_found",
            source_dir=str(src),
        )
    if not (src / "treegen").is_dir():
        return TreegenResult(
            ok=False,
            warnings=[f"源码目录缺少 treegen Python 包: {src}"],
            error="package_missing",
            source_dir=str(src),
        )

    argv = _argv_from_params(params)
    cmd = [python_executable or sys.executable, "-m", "treegen", *argv]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(src) + os.pathsep + env.get("PYTHONPATH", "")

    started = time.time()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(src),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return TreegenResult(
            ok=False,
            warnings=[f"treegen 超时（{timeout}s），已终止等待"],
            error="timeout",
            seconds=round(time.time() - started, 2),
            source_dir=str(src),
        )

    payload: dict[str, Any] | None = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith(RESULT_PREFIX):
            try:
                payload = json.loads(line[len(RESULT_PREFIX):].strip())
            except json.JSONDecodeError:
                payload = None
            break

    if payload is None:
        return TreegenResult(
            ok=False,
            warnings=["treegen / Blender 未返回结构化结果；stderr 尾部见 payload"],
            error="no_result",
            seconds=round(time.time() - started, 2),
            source_dir=str(src),
            payload={
                "returncode": proc.returncode,
                "stderr_tail": (proc.stderr or "")[-500:],
            },
        )

    ok = bool(payload.get("ok"))
    warnings: list[str] = []
    if proc.returncode != 0:
        warnings.append(f"退出码 {proc.returncode}（{_EXIT_LABEL.get(proc.returncode, 'unknown')}）")
    if not ok:
        warnings.append(str(payload.get("error") or "treegen 报告生成失败"))

    return TreegenResult(
        ok=ok,
        payload=payload,
        warnings=warnings,
        error=payload.get("error") or _EXIT_LABEL.get(proc.returncode),
        seconds=round(time.time() - started, 2),
        source_dir=str(src),
    )
