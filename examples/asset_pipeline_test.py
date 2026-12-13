from __future__ import annotations

from pathlib import Path

from galgame_toolkit import GalGameEngine, GameConfig, StoryScript
from galgame_toolkit.assets import load_manifest
from galgame_toolkit.render import AssetProbe, NullRenderer, RenderLoop


def main() -> None:
    base_dir = Path(__file__).parent
    script_path = base_dir / "scripts" / "prologue.json"
    manifest_path = base_dir / "manifest.json"

    script = StoryScript.from_json_file(script_path)
    resources = load_manifest(manifest_path)
    engine = GalGameEngine(script=script, config=GameConfig(title="素材链路测试"), resources=resources)

    probe = AssetProbe(resources)
    report = probe.scan()
    print("素材探测报告:")
    print(f"  通过: {report.ok}")
    print(f"  已登记图片: {report.existing_images}")
    print(f"  缺失图片: {report.missing_images}")
    print(f"  无效图片: {report.invalid_images}")
    print(f"  缺失音频: {report.missing_audio}")

    loop = RenderLoop(engine, NullRenderer())
    frame = engine.start("prologue_01")
    scene = loop.render_current()

    print("\n当前渲染场景:")
    print(f"  背景: {scene.background.path}")
    print(f"  角色: {[character.character_id for character in scene.characters]}")
    print(f"  角色立绘路径: {[character.portrait_path for character in scene.characters]}")
    print(f"  当前台词: {frame.speaker}: {frame.text}")

    if frame.choices:
        frame = engine.choose(0)
        scene = loop.render_current()
        print(f"  下一节点: {frame.node_id}")
        print(f"  下一背景: {scene.background.path}")


if __name__ == "__main__":
    main()
