"""条件 / 变量 / 分支测试口。

用法（在项目根目录执行）：

    # 1) 静态检查：校验、变量读写、条件规则、概览、资源一致性
    python tools/condition_test.py examples/scripts/prologue.json

    # 2) 跑运行时分支：按脚本依次推进，打印每帧可见选项与状态
    python tools/condition_test.py examples/scripts/prologue.json --run

不带参数时默认加载 examples/scripts/prologue.json。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 保证直接运行本脚本时能导入项目包
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from galgame_toolkit import GalGameEngine, load_script
from galgame_toolkit.toolbox.service import (
    analyze_conditions,
    analyze_variable_usage,
    check_resource_consistency,
    generate_artwork,
    load_resources,
    overview_script,
    probe_comfyui_generator,
    validate_script,
)


def print_json(title: str, payload: object) -> None:
    print(f"\n===== {title} =====")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def static_checks(script_path: Path, manifest_path: Path | None) -> None:
    script = load_script(script_path)

    validation = validate_script(script)
    print_json("结构校验", validation.to_dict())

    variables = analyze_variable_usage(script)
    print_json("变量读写 / 类型冲突", variables.to_dict())

    conditions = analyze_conditions(script)
    print_json("条件规则 / 恒真恒假", conditions.to_dict())

    overview = overview_script(script)
    print_json("脚本概览", overview.to_dict())

    if manifest_path and manifest_path.exists():
        bundle = load_resources(manifest_path)
        consistency = check_resource_consistency(script, bundle)
        print_json("资源一致性", consistency.to_dict())
    else:
        print("\n===== 资源一致性 =====")
        print("未提供 Manifest 路径，已跳过。")


def probe_generator() -> None:
    report = probe_comfyui_generator(base_url="http://127.0.0.1:8188")
    print_json("ComfyUI 文生图探测", report)


def run_runtime(script_path: Path, manifest_path: Path | None) -> None:
    script = load_script(script_path)
    bundle = load_resources(manifest_path) if manifest_path and manifest_path.exists() else None
    engine = GalGameEngine(script=script, resources=bundle)

    start_node = next(iter(script.nodes))
    print(f"===== 运行时分支演示（起始节点 {start_node}） =====")
    frame = engine.start(start_node)

    steps = 0
    max_steps = 50
    while frame is not None and steps < max_steps:
        print(f"\n[节点 {frame.node_id}] {frame.speaker}: {frame.text}")
        print(f"  可见选项: {[choice['text'] for choice in frame.choices]}")
        print(f"  变量: {engine.state.variables}")
        print(f"  标签: {sorted(engine.state.flags)}")
        if frame.ending:
            print(f"  结局标记: {frame.ending}")

        if frame.choices:
            # 演示：优先选第一项；要测隐藏选项可在此手动改索引。
            frame = engine.choose(0)
        elif frame.next:
            frame = engine.next()
        else:
            break
        steps += 1

    print("\n===== 运行结束 =====")
    print(f"历史记录条数: {len(engine.history.records())}")


def main() -> None:
    parser = argparse.ArgumentParser(description="条件 / 变量 / 分支测试口")
    parser.add_argument("script", nargs="?", default="examples/scripts/prologue.json", help="剧情 JSON 路径")
    parser.add_argument("--manifest", default=None, help="资源 Manifest 路径（可选）")
    parser.add_argument("--run", action="store_true", help="执行运行时分支演示，否则只做静态检查")
    parser.add_argument("--probe-generator", action="store_true", help="探测 ComfyUI 文生图节点并退出")
    args = parser.parse_args()

    if args.probe_generator:
        probe_generator()
        return

    script_path = Path(args.script)
    manifest_path = Path(args.manifest) if args.manifest else None

    if not script_path.exists():
        print(f"脚本不存在: {script_path}", file=sys.stderr)
        sys.exit(1)

    if args.run:
        run_runtime(script_path, manifest_path)
    else:
        static_checks(script_path, manifest_path)


if __name__ == "__main__":
    main()
