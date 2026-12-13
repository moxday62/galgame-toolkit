from __future__ import annotations

from pathlib import Path

from galgame_toolkit import GalGameEngine, GameConfig, SettingsState, StoryScript, TypewriterController
from galgame_toolkit.assets import load_manifest
from galgame_toolkit.ui import InputEvent


def main() -> None:
    base_dir = Path(__file__).parent
    script_path = base_dir / "scripts" / "prologue.json"
    manifest_path = base_dir / "manifest.json"

    script = StoryScript.from_json_file(script_path)
    resources = load_manifest(manifest_path)
    config = GameConfig(title="示例游戏")
    settings = SettingsState(text_speed=0.03)

    engine = GalGameEngine(
        script=script,
        config=config,
        resources=resources,
        settings=settings,
    )
    # player_name 已在脚本 initial_variables 中声明；此处仅覆盖演示称呼。
    engine.state.set_var("player_name", "主角")

    frame = engine.start("prologue_01")
    engine.complete_text()
    frame = engine._current_frame()
    print(f"{frame.speaker}: {frame.text}")

    for index, choice in enumerate(frame.choices):
        print(f"[{index}] {choice['text']}")

    # 示例选择第一项；接入交互界面后，可把点击位置转换成 InputEvent。
    frame = engine.choose(0)
    print(f"{frame.speaker}: {frame.text}")

    frame = engine.next()
    print(f"{frame.speaker}: {frame.text}")
    print(f"结局标记: {frame.ending}")
    print(f"当前好感度: {engine.state.get_var('affection', 0)}")
    print(f"已触发标签: {sorted(engine.state.flags)}")
    print(f"历史记录条数: {len(engine.history.records())}")


if __name__ == "__main__":
    main()
