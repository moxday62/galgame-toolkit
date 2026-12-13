from __future__ import annotations

from pathlib import Path

from galgame_toolkit import GalGameEngine, GameConfig, StoryScript
from galgame_toolkit.story_builder import NovelParser, OutlineBuilder, NovelAdapter, StoryExporter


def main() -> None:
    base_dir = Path(__file__).parent
    novel_path = base_dir / "novel" / "sample_novel.txt"
    output_path = base_dir / "scripts" / "novel_adapted.json"

    document = NovelParser().parse_file(novel_path)
    outline = OutlineBuilder().build(document)
    result = NovelAdapter().adapt(outline)

    StoryExporter().export(result, output_path)

    script = StoryScript.from_json_file(output_path)
    engine = GalGameEngine(script=script, config=GameConfig(title=outline.title))
    frame = engine.start(outline.plot_points[0].point_id)

    print(f"小说标题: {outline.title}")
    print(f"抽取段落: {len(document.sections)}")
    print(f"生成节点: {len(script.nodes)}")
    print(f"首节点: {frame.speaker}: {frame.text}")

    if frame.choices:
        for index, choice in enumerate(frame.choices):
            print(f"[{index}] {choice['text']}")

    frame = engine.choose(0) if frame.choices else engine.next()
    print(f"下一节点: {frame.node_id}")
    print(f"导出文件: {output_path}")


if __name__ == "__main__":
    main()
