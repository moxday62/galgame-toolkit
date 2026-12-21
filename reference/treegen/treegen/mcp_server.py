# -*- coding: utf-8 -*-
"""treegen MCP 服务器（stdio / JSON-RPC 2.0）。

零第三方依赖：只用 Python 标准库实现 MCP 的 stdio 传输，不要求安装 ``mcp`` 包，
所以任何装了 Python 3.8+ 的机器都能直接跑：

    python -m treegen.mcp_server

设计要点
--------
* 工具声明直接读 :mod:`treegen.schema`，和 CLI 校验、文档是同一份定义。
* 真正的生成过程仍然由 CLI 完成（宿主 Python 校验参数 -> 拉起 Blender）。
  MCP 层只做参数转换、任务排队和结果整形，不重复实现内核。
* 生成可能跑几分钟到几十分钟（尤其是批量 / final 档），所以做成任务制：
  工具调用最多阻塞 ``wait`` 秒，超时不会失败，而是返回 ``job_id``，
  调用方用 ``tree_job`` 轮询。这样 Agent 的工具调用超时不会丢掉已经跑完的结果。
* 任务串行执行：同一时刻只有一个 Blender 在跑，避免多任务抢显卡；
  队列有上限，满了直接拒绝而不是无限堆积。
* 每个任务的 stdout / stderr 落盘成日志文件，运行中就能读尾部，
  所以 ``tree_job`` 能报告当前阶段和进度，而不是只有一个秒数。
* ``tree_cancel`` 可以中止排队中或运行中的任务（连同 Blender 子进程一起结束）。
* stdout 只写 JSON-RPC 报文，日志一律走 stderr。
"""
from __future__ import annotations

import base64
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import uuid

from . import __version__, schema
from .blender_env import find_blender

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL = "2024-11-05"

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # tree/
OUT_ROOT = os.path.abspath(os.environ.get("TREEGEN_MCP_OUT") or os.path.join(_ROOT, "mcp_out"))

RESULT_PREFIX = "TREEGEN_RESULT "
MAX_JOBS = 64            # 保留多少条历史任务记录
MAX_PENDING = 8          # 排队 + 运行中的任务上限
STDERR_TAIL = 4000

INSTRUCTIONS = (
    "程序化树木生成工具。tree_generate 生成一棵，tree_batch 一次生成多棵并给出拼图。"
    "先用 quality=preview 确认形态，满意后再用 standard / final 出交付图。"
    "生成是异步任务：返回 status=queued/running 时用 tree_job 轮询同一个 job_id，"
    "不想等了就用 tree_cancel。参数说明用 tree_schema 查询，环境问题用 tree_env 排查。"
)


def _log(*a):
    sys.stderr.write("[treegen-mcp] " + " ".join(str(x) for x in a) + "\n")
    sys.stderr.flush()


# --------------------------------------------------------------------------- 参数转换
_JSON_TYPE = {"int": "integer", "float": "number", "bool": "boolean",
              "enum": "string", "list": "array", "str": "string"}


def _prop_schema(spec):
    t = spec["type"]
    if spec["name"] == "seeds":
        return {"description": spec["desc"],
                "anyOf": [{"type": "string", "description": "如 \"1-12\" 或 \"3,8,21\""},
                          {"type": "array", "items": {"type": "integer"}}]}
    if spec["name"] == "light":
        return {"description": spec["desc"],
                "anyOf": [{"type": "string", "description": "如 \"1,0,0.6\""},
                          {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}]}
    p = {"type": _JSON_TYPE[t], "description": spec["desc"]}
    if t == "enum":
        p["enum"] = list(spec["choices"])
    elif t == "list":
        p["items"] = {"type": "string", "enum": list(spec["choices"])}
    elif t in ("int", "float"):
        if spec.get("min") is not None:
            p["minimum"] = spec["min"]
        if spec.get("max") is not None:
            p["maximum"] = spec["max"]
    if spec.get("default") not in (None, ""):
        p["default"] = spec["default"]
    return p


def _input_schema(extra=None, drop=()):
    props, required = {}, []
    for spec in schema.PARAMS:
        if spec["name"] in drop:
            continue
        props[spec["name"]] = _prop_schema(spec)
    for k, v in (extra or {}).items():
        props[k] = v
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}


def _to_argv(arguments, drop=()):
    """把 MCP 的 JSON 参数转成 CLI 的 ``key=value`` 列表。

    返回 ``(argv, 错误列表)``。类型不对时直接给出可行动的报错，不抛异常。
    """
    argv, errors = [], []
    for name, value in (arguments or {}).items():
        if name in drop or value is None:
            continue
        spec = schema.BY_NAME.get(name)
        if spec is None:
            errors.append({"name": name, "message": "未知参数，可用参数：%s"
                           % ", ".join(sorted(schema.BY_NAME))})
            continue
        t = spec["type"]
        if name in ("light", "seeds", "out"):
            if isinstance(value, (list, tuple)):
                if name == "light":
                    if len(value) != 3:
                        errors.append({"name": name, "message": "light 数组必须是 3 个分量"})
                        continue
                    raw = ",".join(repr(float(x)) for x in value)
                elif name == "seeds":
                    if not all(isinstance(x, int) and not isinstance(x, bool) for x in value):
                        errors.append({"name": name, "message": "seeds 数组里必须是整数"})
                        continue
                    raw = ",".join(str(x) for x in value)
                else:
                    errors.append({"name": name, "message": "out 必须是字符串"})
                    continue
            elif isinstance(value, str):
                raw = value
            else:
                errors.append({"name": name, "message": "%s 必须是字符串" % name})
                continue
        elif t == "bool":
            if not isinstance(value, bool):
                errors.append({"name": name, "message": "必须是 true / false"})
                continue
            raw = "true" if value else "false"
        elif t == "list":
            if isinstance(value, str):
                raw = value
            elif isinstance(value, (list, tuple)):
                raw = ",".join(str(v) for v in value)
            else:
                errors.append({"name": name, "message": "必须是字符串数组"})
                continue
        elif t in ("int", "float"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                errors.append({"name": name, "message": "必须是数字"})
                continue
            raw = repr(value)
        else:                                              # enum / str
            if not isinstance(value, str):
                errors.append({"name": name, "message": "必须是字符串"})
                continue
            raw = value
        argv.append("%s=%s" % (name, raw))
    return argv, errors


def _resolve_out(arguments):
    """输出目录一律落在 OUT_ROOT 之下，拒绝绝对路径和越级。"""
    raw = (arguments or {}).get("out") or "out"
    if not isinstance(raw, str):
        return None, "out 必须是字符串"
    if os.path.isabs(raw):
        return None, "out 只能是相对路径（相对 %s）" % OUT_ROOT
    path = os.path.abspath(os.path.join(OUT_ROOT, raw))
    if path != OUT_ROOT and not path.startswith(OUT_ROOT + os.sep):
        return None, "out 不能跳出输出根目录 %s" % OUT_ROOT
    return path, None


# --------------------------------------------------------------------------- 任务
_TREE_RE = re.compile(r"===\s*tree\s+(\d+)/(\d+)")
_STAGE_MARKS = (
    ("kernel done", "kernel"),
    ("scene built", "scene"),
    ("saved ", "saved"),
    ("rendered ", "render"),
    ("contact sheet", "contact_sheet"),
)


def _tail(path, nbytes):
    """读文件末尾 nbytes 字节，读不到返回空串。"""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > nbytes:
                f.seek(size - nbytes)
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def _kill_tree(proc):
    """连同子进程一起结束。Windows 用 taskkill /T，POSIX 杀进程组。"""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                           capture_output=True, timeout=30)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception as e:
        _log("kill failed:", repr(e))
        try:
            proc.kill()
        except Exception:
            pass


class Job:
    def __init__(self, argv, out_dir, label):
        self.id = uuid.uuid4().hex[:12]
        self.argv = argv
        self.out_dir = out_dir
        self.label = label
        self.status = "queued"                 # queued / running / done / failed / cancelled
        self.created = time.time()
        self.started = None
        self.finished = None
        self.result = None
        self.error = None
        self.returncode = None
        self.proc = None
        self.cancel_requested = False
        self.log_path = os.path.join(out_dir, "job_%s.log" % self.id)
        self.out_path = os.path.join(out_dir, "job_%s.out" % self.id)
        # 增量扫描日志用：只读新写出来的部分，阶段信息不会被渲染进度刷掉
        self._scan_off = 0
        self._stage = None
        self._trees_total = None
        self._trees_done = None
        self._recent = []

    def progress(self, tail_lines=6):
        """从日志里读出当前阶段。运行中也能读，不需要等任务结束。

        增量扫描：每次只读上次之后新写的内容。Blender 渲染时会刷很长的进度行，
        如果每次都只读文件尾部，阶段标记会被刷出窗口，读回来就变成空了。
        """
        try:
            size = os.path.getsize(self.log_path)
        except OSError:
            size = 0
        if size > self._scan_off:
            try:
                with open(self.log_path, "rb") as f:
                    f.seek(self._scan_off)
                    chunk = f.read(size - self._scan_off).decode("utf-8", "replace")
            except OSError:
                chunk = ""
            self._scan_off = size
            for ln in chunk.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                self._recent.append(ln[:200])            # 超长的渲染进度行截断
                if len(self._recent) > 40:
                    self._recent = self._recent[-40:]
                m = _TREE_RE.search(ln)
                if m:
                    self._trees_total = int(m.group(2))
                    self._trees_done = int(m.group(1)) - 1
                for mark, stage in _STAGE_MARKS:
                    if mark in ln:
                        self._stage = stage
        return {"stage": self._stage, "trees_total": self._trees_total,
                "trees_done": self._trees_done, "log_tail": self._recent[-tail_lines:]}

    def snapshot(self, include_result=True):
        d = {
            "job_id": self.id,
            "status": self.status,
            "label": self.label,
            "out_dir": self.out_dir,
            "argv": list(self.argv),
            "log_path": self.log_path,
            "queued_seconds": round((self.started or time.time()) - self.created, 1),
            "run_seconds": (round(time.time() - self.started, 1)
                            if self.started and not self.finished
                            else (round(self.finished - self.started, 1) if self.finished else None)),
        }
        if self.status in ("queued", "running"):
            d["progress"] = self.progress()
        if self.error:
            d["error"] = self.error
        if self.returncode is not None:
            d["returncode"] = self.returncode
        if include_result and self.result is not None:
            d["result"] = _shape_result(self.result)
        if self.status in ("failed", "cancelled"):
            tail = _tail(self.log_path, STDERR_TAIL)
            if tail:
                d["log_tail"] = tail.splitlines()[-20:]
        return d


class Runner:
    """单工作线程的任务队列，保证同一时刻只有一个 Blender 在跑。"""

    def __init__(self):
        self.q = queue.Queue()
        self.jobs = {}
        self.lock = threading.Lock()
        self.worker = threading.Thread(target=self._loop, daemon=True)
        self.worker.start()

    def pending(self):
        with self.lock:
            return sum(1 for j in self.jobs.values() if j.status in ("queued", "running"))

    def submit(self, argv, out_dir, label):
        """入队。队列已满时返回 None。"""
        job = Job(argv, out_dir, label)
        with self.lock:
            live = sum(1 for j in self.jobs.values() if j.status in ("queued", "running"))
            if live >= MAX_PENDING:
                return None
            if len(self.jobs) >= MAX_JOBS:
                oldest = min(self.jobs.values(), key=lambda j: j.created)
                if oldest.status in ("done", "failed", "cancelled"):
                    self.jobs.pop(oldest.id, None)
            self.jobs[job.id] = job
        self.q.put(job)
        return job

    def get(self, job_id):
        with self.lock:
            return self.jobs.get(job_id)

    def cancel(self, job_id):
        """请求中止。返回 (是否受理, 说明)。"""
        job = self.get(job_id)
        if job is None:
            return False, "unknown_job"
        if job.status not in ("queued", "running"):
            return False, "任务已结束（status=%s），没有可取消的东西" % job.status
        job.cancel_requested = True
        if job.status == "queued":
            job.status = "cancelled"
            job.finished = time.time()
            job.error = "已取消（排队中）"
            return True, "已从队列移除"
        return True, "已请求中止，正在结束生成进程"

    def _loop(self):
        while True:
            job = self.q.get()
            try:
                self._run(job)
            except Exception as e:                              # 不让工作线程死掉
                job.status = "failed"
                job.error = "runner: %s: %s" % (type(e).__name__, e)
                job.finished = time.time()
            finally:
                self.q.task_done()

    def _run(self, job):
        if job.cancel_requested or job.status == "cancelled":  # 排队期间就被取消了
            job.status = "cancelled"
            job.finished = job.finished or time.time()
            return
        job.status = "running"
        job.started = time.time()
        os.makedirs(job.out_dir, exist_ok=True)
        cmd = [sys.executable, "-m", "treegen"] + job.argv
        _log("job", job.id, "cmd", " ".join(cmd))
        # stdout / stderr 都落盘：既避免管道被写满卡死，也能在运行中读进度
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" \
            else {"start_new_session": True}
        try:
            with open(job.log_path, "w", encoding="utf-8") as logf, \
                    open(job.out_path, "w", encoding="utf-8") as outf:
                proc = subprocess.Popen(cmd, cwd=_ROOT, stdout=outf, stderr=logf, **kw)
                job.proc = proc
                while proc.poll() is None:
                    if job.cancel_requested:
                        _kill_tree(proc)
                        try:
                            proc.wait(timeout=20)
                        except Exception:
                            pass
                        job.status = "cancelled"
                        job.error = "已取消"
                        job.returncode = proc.returncode
                        job.finished = time.time()
                        return
                    time.sleep(0.2)
                job.returncode = proc.returncode
        except Exception as e:
            job.status = "failed"
            job.error = "无法启动生成进程：%s: %s" % (type(e).__name__, e)
            job.finished = time.time()
            return
        job.finished = time.time()

        line = None
        for ln in _tail(job.out_path, 1 << 20).splitlines():
            if ln.startswith(RESULT_PREFIX):
                line = ln[len(RESULT_PREFIX):]
        if line is None:
            job.status = "failed"
            job.error = "生成进程没有返回结构化结果（returncode=%s）" % job.returncode
            return
        try:
            payload = json.loads(line)
        except ValueError as e:
            job.status = "failed"
            job.error = "结果不是合法 JSON：%s" % e
            return
        job.result = payload
        job.status = "done" if payload.get("ok") else "failed"
        if job.status == "failed" and not job.error:
            job.error = payload.get("error") or "自检未通过或渲染失败"


RUNNER = Runner()


def _wait(job, seconds):
    deadline = time.time() + max(0.0, float(seconds))
    while job.status in ("queued", "running") and time.time() < deadline:
        time.sleep(0.25)
    return job


# --------------------------------------------------------------------------- 结果整形
def _shorten_checks(checks):
    out = []
    for c in checks or []:
        d = {"name": c.get("name"), "ok": bool(c.get("ok"))}
        for k in ("detail", "value", "message"):
            if c.get(k) is not None:
                d[k] = c[k]
        out.append(d)
    return out


def _shape_tree(t):
    d = {
        "ok": bool(t.get("ok")),
        "seed": t.get("seed"),
        "outputs": t.get("outputs", {}),
        "stats": t.get("stats", {}),
        "render_device": t.get("render_device"),
        "render_devices": t.get("render_devices", {}),
        "objects": t.get("objects", {}),
        "warnings": t.get("warnings", []),
        "timings": t.get("timings", {}),
    }
    if t.get("checks") is not None:
        d["checks"] = _shorten_checks(t["checks"])
    return d


def _shape_result(r):
    """去掉对调用方无用的字段（重复的 params、大段 traceback），保留结论和产出。"""
    if r.get("batch"):
        return {
            "ok": bool(r.get("ok")),
            "batch": True,
            "seeds": r.get("seeds", []),
            "outputs": r.get("outputs", {}),
            "contact_sheet_size": r.get("contact_sheet_size"),
            "warnings": r.get("warnings", []),
            "timings": r.get("timings", {}),
            "trees": [_shape_tree(t) for t in r.get("trees", [])],
        }
    out = _shape_tree(r)
    if r.get("error"):
        out["error"] = r["error"]
    if r.get("detail"):
        out["detail"] = r["detail"]
    return out


def _collect_images(result, max_bytes):
    paths = []
    if result.get("batch"):
        sheet = (result.get("outputs") or {}).get("contact_sheet")
        if sheet:
            paths.append(sheet)
    else:
        for p in ((result.get("outputs") or {}).get("renders") or {}).values():
            if p:
                paths.append(p)
    blocks, skipped = [], []
    for p in paths:
        try:
            size = os.path.getsize(p)
        except OSError:
            skipped.append({"path": p, "reason": "文件不存在"})
            continue
        if size > max_bytes:
            skipped.append({"path": p, "reason": "%d 字节，超过 image_max_bytes" % size})
            continue
        with open(p, "rb") as f:
            blocks.append({"type": "image",
                           "data": base64.b64encode(f.read()).decode("ascii"),
                           "mimeType": "image/png"})
    return blocks, skipped


# --------------------------------------------------------------------------- 工具
def _tool_generate(batch):
    def handler(arguments):
        arguments = dict(arguments or {})
        wait = arguments.pop("wait", 900)
        return_images = arguments.pop("return_images", True)
        max_bytes = arguments.pop("image_max_bytes", 900000)
        for k in ("wait", "return_images", "image_max_bytes"):
            arguments.pop(k, None)

        out_dir, err = _resolve_out(arguments)
        if err:
            return _error_result("bad_param", [{"name": "out", "message": err}])
        arguments.pop("out", None)

        if batch:
            seeds = arguments.pop("seeds", None)
            if not seeds:
                return _error_result("bad_param", [{"name": "seeds", "message": "批量模式必须给 seeds"}])
            arguments["seeds"] = seeds
            arguments.pop("seed", None)
        else:
            arguments.pop("seeds", None)

        argv, errors = _to_argv(arguments)
        if errors:
            return _error_result("bad_param", errors)
        argv.append("out=%s" % out_dir)
        _params, errors = schema.parse(argv)                 # 复用 CLI 的校验，错误信息一致
        if errors:
            return _error_result("bad_param", errors)

        label = "batch" if batch else "seed=%s" % _params.get("seed")
        job = RUNNER.submit(argv, out_dir, label)
        if job is None:
            return _error_result("queue_full", [{
                "name": "queue",
                "message": "排队和运行中的任务已达上限 %d 个，先等它们跑完或用 tree_cancel 取消"
                           % MAX_PENDING}])
        _wait(job, wait)

        snap = job.snapshot()
        if job.status in ("queued", "running"):
            snap["hint"] = "任务仍在进行，用 tree_job 传同一个 job_id 轮询；不想等用 tree_cancel"
            return _text_result(snap)
        if job.status in ("failed", "cancelled") and job.result is None:
            return _text_result(snap, is_error=True)

        content = [{"type": "text", "text": json.dumps(snap, ensure_ascii=False, indent=2)}]
        if return_images and job.result is not None:
            blocks, skipped = _collect_images(job.result, max_bytes)
            content.extend(blocks)
            if skipped:
                snap["images_skipped"] = skipped
                content[0] = {"type": "text",
                              "text": json.dumps(snap, ensure_ascii=False, indent=2)}
        return {"content": content, "isError": job.status != "done"}
    return handler


def _tool_job(arguments):
    arguments = dict(arguments or {})
    job_id = arguments.get("job_id")
    wait = arguments.get("wait", 0)
    return_images = arguments.get("return_images", False)
    max_bytes = arguments.get("image_max_bytes", 900000)
    job = RUNNER.get(job_id)
    if job is None:
        return _text_result({"error": "unknown_job", "job_id": job_id,
                             "hint": "job_id 只在本次服务进程内有效"}, is_error=True)
    _wait(job, wait)
    snap = job.snapshot()
    content = [{"type": "text", "text": json.dumps(snap, ensure_ascii=False, indent=2)}]
    if return_images and job.result is not None and job.status == "done":
        blocks, _ = _collect_images(job.result, max_bytes)
        content.extend(blocks)
    return {"content": content, "isError": job.status in ("failed", "cancelled")}


def _tool_cancel(arguments):
    arguments = dict(arguments or {})
    ok, message = RUNNER.cancel(arguments.get("job_id"))
    if not ok:
        return _text_result({"ok": False, "error": message,
                             "job_id": arguments.get("job_id")}, is_error=True)
    return _text_result({"ok": True, "job_id": arguments.get("job_id"), "message": message})


def _tool_schema(arguments):
    return _text_result(schema.schema_json())


def _tool_env(arguments):
    blender = find_blender()
    info = {
        "treegen_version": __version__,
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "package_root": _ROOT,
        "out_root": OUT_ROOT,
        "blender": blender,
        "blender_found": blender is not None,
        "pending_jobs": RUNNER.pending(),
        "max_pending": MAX_PENDING,
        "jobs": {j.id: j.status for j in RUNNER.jobs.values()},
    }
    if blender is None:
        info["hint"] = ("未找到 Blender。设置环境变量 TREEGEN_BLENDER 指向 blender.exe，"
                        "或把 blender 加入 PATH。")
    else:
        try:
            proc = subprocess.run([blender, "--version"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=60)
            first = (proc.stdout or "").strip().splitlines()
            info["blender_version"] = first[0] if first else None
        except Exception as e:
            info["blender_version_error"] = "%s: %s" % (type(e).__name__, e)
    return _text_result(info)


def _text_result(payload, is_error=False):
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
            "isError": bool(is_error)}


def _error_result(code, detail):
    return _text_result({"ok": False, "error": code, "detail": detail}, is_error=True)


_WAIT_PROP = {"type": "number", "minimum": 0, "maximum": 3600, "default": 900,
              "description": "最多阻塞等待的秒数。超时不算失败，返回 job_id 供 tree_job 轮询。"}
_IMG_PROP = {"type": "boolean", "default": True,
             "description": "是否把渲染图作为图片内容一并返回（模型可直接看到结果）。"}
_BYTES_PROP = {"type": "integer", "minimum": 0, "maximum": 20000000, "default": 900000,
               "description": "超过这个字节数的图片不内嵌，只给路径。"}

TOOLS = [
    {
        "name": "tree_generate",
        "description": ("生成一棵程序化树木：真实叶片网格 + 程序材质，可选渲染整树/叶丛/树干特写。"
                        "同 seed 结果逐位一致。返回结构化结果（产出路径、面数、自检结论、警告）。"),
        "inputSchema": _input_schema(
            extra={"wait": _WAIT_PROP, "return_images": _IMG_PROP, "image_max_bytes": _BYTES_PROP},
            drop=("seeds",)),
        "handler": _tool_generate(False),
    },
    {
        "name": "tree_batch",
        "description": ("一次生成多棵形态不同的树（seeds 写成 \"1-12\" 或 \"3,8,21\"），"
                        "并输出一张拼图 contact_sheet 方便挑选。最多 64 棵。耗时较长，建议先用 preview 档。"),
        "inputSchema": _input_schema(
            extra={"wait": _WAIT_PROP, "return_images": _IMG_PROP, "image_max_bytes": _BYTES_PROP},
            drop=("seed",)),
        "handler": _tool_generate(True),
    },
    {
        "name": "tree_job",
        "description": ("查询或等待一个生成任务。status 为 queued / running / done / failed / cancelled。"
                        "运行中会附带 progress（当前阶段、批量进度、日志尾部）。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string", "description": "tree_generate / tree_batch 返回的 job_id"},
                "wait": {"type": "number", "minimum": 0, "maximum": 3600, "default": 0,
                         "description": "本次最多再等多少秒"},
                "return_images": {"type": "boolean", "default": False,
                                  "description": "任务完成时是否一并返回图片"},
                "image_max_bytes": _BYTES_PROP,
            },
            "required": ["job_id"],
            "additionalProperties": False,
        },
        "handler": _tool_job,
    },
    {
        "name": "tree_cancel",
        "description": ("中止一个排队中或运行中的任务，连同正在跑的 Blender 子进程一起结束。"
                        "已经完成的任务取消不了，会直接告诉你。"),
        "inputSchema": {
            "type": "object",
            "properties": {"job_id": {"type": "string", "description": "要取消的任务 job_id"}},
            "required": ["job_id"],
            "additionalProperties": False,
        },
        "handler": _tool_cancel,
    },
    {
        "name": "tree_schema",
        "description": "导出全部参数的类型、默认值、取值范围和说明，以及渲染档位预设。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "handler": _tool_schema,
    },
    {
        "name": "tree_env",
        "description": "检查运行环境：Blender 是否找到、版本、输出根目录、当前任务队列。排查失败时先调它。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "handler": _tool_env,
    },
]

TOOLS_BY_NAME = {t["name"]: t for t in TOOLS}


def _public_tools():
    return [{"name": t["name"], "description": t["description"],
             "inputSchema": t["inputSchema"]} for t in TOOLS]


# --------------------------------------------------------------------------- JSON-RPC
def _send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _reply(req_id, result):
    _send({"jsonrpc": "2.0", "id": req_id, "result": result})


def _reply_error(req_id, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    _send({"jsonrpc": "2.0", "id": req_id, "error": err})


def _handle(msg):
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if req_id is None:                                       # 通知：不需要回复
        return

    if method == "initialize":
        want = params.get("protocolVersion")
        version = want if want in PROTOCOL_VERSIONS else DEFAULT_PROTOCOL
        _reply(req_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "treegen", "version": __version__},
            "instructions": INSTRUCTIONS,
        })
    elif method == "ping":
        _reply(req_id, {})
    elif method == "tools/list":
        _reply(req_id, {"tools": _public_tools()})
    elif method == "tools/call":
        name = params.get("name")
        tool = TOOLS_BY_NAME.get(name)
        if tool is None:
            _reply_error(req_id, -32602, "未知工具：%s" % name,
                         {"available": sorted(TOOLS_BY_NAME)})
            return
        try:
            result = tool["handler"](params.get("arguments") or {})
        except Exception as e:                                # 兜底：不让异常打断服务
            import traceback
            _log("tool error:", traceback.format_exc())
            result = _error_result("internal", "%s: %s" % (type(e).__name__, e))
        _reply(req_id, result)
    elif method in ("shutdown",):
        _reply(req_id, {})
    else:
        _reply_error(req_id, -32601, "未实现的方法：%s" % method)


def serve(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _reply_error(None, -32700, "无法解析的 JSON")
            continue
        try:
            _handle(msg)
        except Exception as e:
            _log("handler error:", repr(e))
            if msg.get("id") is not None:
                _reply_error(msg["id"], -32603, "内部错误：%s" % e)


def main():
    _log("treegen-mcp %s 已启动，输出根目录 %s" % (__version__, OUT_ROOT))
    try:
        serve()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
