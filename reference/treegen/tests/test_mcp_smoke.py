# -*- coding: utf-8 -*-
"""MCP 服务器冒烟测试：走真实 stdio 协议，不依赖 mcp 包。

用法:
    python tests/test_mcp_smoke.py            # 协议 + 参数校验 + 一次真实 preview 生成
    python tests/test_mcp_smoke.py --fast     # 只测协议和校验，不真的生成
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAST = "--fast" in sys.argv


class Client:
    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "treegen.mcp_server"], cwd=ROOT,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1)
        self.n = 0

    def call(self, method, params=None, notify=False):
        self.n += 1
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            msg["id"] = self.n
        self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        if notify:
            return None
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("服务器没有回应，stderr:\n" + self.proc.stderr.read())
        return json.loads(line)

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


FAILS = []


def check(name, cond, extra=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + (("  -> " + str(extra)) if extra and not cond else ""))
    if not cond:
        FAILS.append(name)


def payload(resp):
    return json.loads(resp["result"]["content"][0]["text"])


def main():
    c = Client()
    try:
        print("[1] 协议握手")
        r = c.call("initialize", {"protocolVersion": "2025-06-18",
                                  "capabilities": {},
                                  "clientInfo": {"name": "smoke", "version": "0"}})
        check("initialize 返回 result", "result" in r, r)
        check("protocolVersion 协商成功", r["result"]["protocolVersion"] == "2025-06-18", r)
        check("声明 tools 能力", "tools" in r["result"]["capabilities"], r)
        c.call("notifications/initialized", {}, notify=True)
        check("ping", c.call("ping").get("result") == {})

        print("[2] 工具声明")
        tools = c.call("tools/list")["result"]["tools"]
        names = sorted(t["name"] for t in tools)
        check("6 个工具", names == ["tree_batch", "tree_cancel", "tree_env", "tree_generate",
                                    "tree_job", "tree_schema"], names)
        gen = next(t for t in tools if t["name"] == "tree_generate")
        props = gen["inputSchema"]["properties"]
        check("generate 不含 seeds", "seeds" not in props)
        check("generate 含 seed/mode/quality", all(k in props for k in ("seed", "mode", "quality")))
        check("含 wait/return_images", "wait" in props and "return_images" in props)
        batch = next(t for t in tools if t["name"] == "tree_batch")
        check("batch 不含 seed", "seed" not in batch["inputSchema"]["properties"])
        check("batch 含 seeds", "seeds" in batch["inputSchema"]["properties"])
        for t in tools:
            check("%s 有 description" % t["name"], bool(t.get("description")))

        print("[3] 参数校验")
        r = c.call("tools/call", {"name": "tree_generate",
                                  "arguments": {"seed": 5, "mode": "nope"}})
        p = payload(r)
        check("非法 mode 报错", p.get("error") == "bad_param" and r["result"]["isError"], p)
        r = c.call("tools/call", {"name": "tree_generate", "arguments": {"seed": 5, "bogus": 1}})
        check("未知参数报错", payload(r).get("error") == "bad_param", payload(r))
        r = c.call("tools/call", {"name": "tree_generate", "arguments": {"seed": "abc"}})
        check("类型错误报错", payload(r).get("error") == "bad_param", payload(r))
        r = c.call("tools/call", {"name": "tree_generate", "arguments": {"out": "../escape"}})
        check("out 越级被拒", payload(r).get("error") == "bad_param", payload(r))
        r = c.call("tools/call", {"name": "tree_batch", "arguments": {}})
        check("batch 缺 seeds 报错", payload(r).get("error") == "bad_param", payload(r))
        r = c.call("tools/call", {"name": "tree_nope", "arguments": {}})
        check("未知工具返回 error", "error" in r, r)

        print("[4] 辅助工具")
        r = c.call("tools/call", {"name": "tree_schema", "arguments": {}})
        s = payload(r)
        check("schema 含 20 个参数", len(s["params"]) == 20, len(s.get("params", [])))
        r = c.call("tools/call", {"name": "tree_env", "arguments": {}})
        e = payload(r)
        check("env 找到 Blender", e.get("blender_found"), e)
        print("      blender:", e.get("blender"), "|", e.get("blender_version"))

        r = c.call("tools/call", {"name": "tree_job", "arguments": {"job_id": "nope"}})
        check("未知 job_id 报错", payload(r).get("error") == "unknown_job", payload(r))

        if FAST:
            print("[5] 跳过真实生成 (--fast)")
        else:
            print("[5] 真实生成（preview，不渲染，只建模）")
            t0 = time.time()
            r = c.call("tools/call", {"name": "tree_generate", "arguments": {
                "seed": 21, "mode": "hybrid", "grass": False, "views": [],
                "blend": "", "quality": "preview", "wait": 600, "return_images": False}})
            p = payload(r)
            check("任务完成", p.get("status") == "done", p)
            check("自检通过", p.get("result", {}).get("ok"), p.get("result"))
            stats = p.get("result", {}).get("stats", {})
            print("      用时 %.1fs  叶片 %s  节点 %s" % (time.time() - t0, stats.get("leaves"), stats.get("nodes")))
            r = c.call("tools/call", {"name": "tree_job", "arguments": {"job_id": p["job_id"]}})
            check("tree_job 能查到同一任务", payload(r).get("status") == "done", payload(r))

            print("[6] 真实渲染（preview + full 视图，返回图片）")
            t0 = time.time()
            r = c.call("tools/call", {"name": "tree_generate", "arguments": {
                "seed": 7, "grass": False, "views": ["full"], "blend": "",
                "quality": "preview", "out": "smoke", "wait": 900}})
            res = r["result"]
            p = json.loads(res["content"][0]["text"])
            check("渲染任务完成", p.get("status") == "done", p)
            imgs = [b for b in res["content"] if b.get("type") == "image"]
            check("返回了图片内容", len(imgs) == 1, len(imgs))
            print("      用时 %.1fs  图片 %d 张" % (time.time() - t0, len(imgs)))

            print("[7] 进度、取消与队列上限")
            r = c.call("tools/call", {"name": "tree_batch", "arguments": {
                "seeds": "41,42,43", "views": ["full"], "blend": "", "quality": "preview",
                "out": "smoke_ctl", "wait": 0, "return_images": False}})
            p = payload(r)
            check("立即返回 job_id", p.get("status") in ("queued", "running") and p.get("job_id"), p)
            jid = p["job_id"]
            prog = {}
            for _ in range(20):                       # 轮询到日志出现为止（Blender 冷启动要几秒）
                time.sleep(2)
                p = payload(c.call("tools/call", {"name": "tree_job", "arguments": {"job_id": jid}}))
                prog = p.get("progress") or {}
                if prog.get("stage") or prog.get("log_tail"):
                    break
            check("运行中有 progress", bool(prog), p)
            check("progress 含阶段或日志", prog.get("stage") or prog.get("log_tail"), prog)
            print("      阶段 %s  批量 %s/%s" % (prog.get("stage"), prog.get("trees_done"), prog.get("trees_total")))

            r = c.call("tools/call", {"name": "tree_cancel", "arguments": {"job_id": jid}})
            check("取消受理", payload(r).get("ok") is True, payload(r))
            p = payload(c.call("tools/call", {"name": "tree_job", "arguments": {"job_id": jid, "wait": 30}}))
            check("任务变成 cancelled", p.get("status") == "cancelled", p)
            r = c.call("tools/call", {"name": "tree_cancel", "arguments": {"job_id": jid}})
            check("重复取消被拒", payload(r).get("ok") is False, payload(r))
            r = c.call("tools/call", {"name": "tree_cancel", "arguments": {"job_id": "nope"}})
            check("取消未知任务报错", payload(r).get("error") == "unknown_job", payload(r))

            ids = []
            full = None
            for i in range(12):
                r = c.call("tools/call", {"name": "tree_generate", "arguments": {
                    "seed": 100 + i, "views": [], "blend": "", "grass": False,
                    "quality": "preview", "out": "smoke_queue", "wait": 0, "return_images": False}})
                q = payload(r)
                if q.get("error") == "queue_full":
                    full = q
                    break
                ids.append(q.get("job_id"))
            check("队列满了会拒绝", full is not None, full)
            print("      排队 %d 个后被拒" % len(ids))
            for j in ids:
                c.call("tools/call", {"name": "tree_cancel", "arguments": {"job_id": j}})
            p = payload(c.call("tools/call", {"name": "tree_job", "arguments": {"job_id": ids[0], "wait": 60}}))
            check("取消后队列恢复可用", p.get("status") in ("cancelled", "done", "failed"), p)
            r = c.call("tools/call", {"name": "tree_generate", "arguments": {
                "seed": 55, "views": [], "blend": "", "grass": False, "quality": "preview",
                "out": "smoke_after", "wait": 600, "return_images": False}})
            check("取消后仍能正常生成", payload(r).get("status") == "done", payload(r))
    finally:
        c.close()

    print()
    if FAILS:
        print("失败 %d 项: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
