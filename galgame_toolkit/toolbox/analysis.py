"""纯数据工具门面：脚本分析、资源一致性、小说解析改编、本地度量与像素化。

这一层**不依赖**引擎装配、渲染循环或任何外部后端进程，只吃纯数据结构
（`StoryScript` / `ResourceBundle` / spec / 路径）并返回报告或数据对象。
外部使用者可以直接从本模块导入，无需拉起 render / engine / 后端工厂链路；
需要自写适配器时，实现对应底层抽象即可，不必经过装配门面。

装配类工具（角色工程、渲染场景/循环、抠图与绘图后端工厂、ComfyUI 探测）
放在 :mod:`galgame_toolkit.toolbox.service`。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..assets.art.pixelize import PixelizeResult, pixelize_image
from ..assets.art.vision_adapters import (
    get_vision_adapter,
    list_vision_adapters,
    vision_adapter_summary,
)
from ..assets.manifest import load_manifest
from ..assets.probe import AssetProbe, AssetProbeReport
from ..assets.registry import ResourceBundle
from ..core.story import StoryScript
from ..script_tools.analyzer import ScriptAnalysis, ScriptAnalyzer
from ..script_tools.condition_report import ConditionAnalyzer, ConditionReport
from ..script_tools.consistency import (
    ResourceConsistencyChecker,
    ResourceConsistencyReport,
)
from ..script_tools.overview import ScriptOverview, ScriptOverviewBuilder
from ..script_tools.resource_report import ScriptResourceCollector, ScriptResourceReport
from ..script_tools.validator import ScriptValidator, ValidationReport
from ..script_tools.variable_report import VariableReport, VariableUsageAnalyzer
from ..story_builder.adapter import AdaptResult, NovelAdapter
from ..story_builder.builder import OutlineBuilder
from ..story_builder.exporter import StoryExporter
from ..story_builder.source import NovelParser, SourceDocument
from ..visual.checks import (
    PALETTE_COLORS_MAX,
    CheckReport,
    CheckResult,
    check_isolated_pixels,
    check_palette_budget,
)


def load_script(path: str | Path) -> StoryScript:
    """从 JSON 文件加载剧情脚本。"""

    return StoryScript.from_json_file(path)


def load_resources(path: str | Path) -> ResourceBundle:
    """从 Manifest 加载资源包。"""

    return load_manifest(path)


def validate_script(script: StoryScript) -> ValidationReport:
    """校验剧情脚本的节点、跳转和选项结构。"""

    return ScriptValidator().validate(script)


def analyze_script(script: StoryScript, start_node: str | None = None) -> ScriptAnalysis:
    """分析结局节点、死节点和不可达节点。"""

    return ScriptAnalyzer().analyze(script, start_node=start_node)


def collect_script_resources(script: StoryScript) -> ScriptResourceReport:
    """收集剧本引用的背景、CG、角色、UI 和音频。"""

    return ScriptResourceCollector().collect(script)


def check_resource_consistency(
    script: StoryScript,
    resources: ResourceBundle,
    include_unused: bool = True,
) -> ResourceConsistencyReport:
    """交叉检查脚本引用、Manifest 登记项和本地素材文件。"""

    return ResourceConsistencyChecker().check(script, resources, include_unused=include_unused)


def overview_script(script: StoryScript, start_node: str | None = None) -> ScriptOverview:
    """生成脚本静态概览：节点、结局、变量、条件和资源引用。"""

    return ScriptOverviewBuilder().build(script, start_node=start_node)


def analyze_conditions(script: StoryScript) -> ConditionReport:
    """扫描条件类型、恒真恒假、不可能比较和剧情语义条件。"""

    return ConditionAnalyzer().analyze(script)


def analyze_variable_usage(script: StoryScript) -> VariableReport:
    """扫描变量初始化、条件读取、文本插值和只写未读情况。"""

    return VariableUsageAnalyzer().analyze(script)


def describe_resources(bundle: ResourceBundle) -> dict[str, Any]:
    """描述资源包登记项。"""

    return bundle.describe()


def export_art_specs(bundle: ResourceBundle) -> dict[str, Any]:
    """导出角色、背景、音频规格清单。"""

    return bundle.art_specs()


def probe_resources(bundle: ResourceBundle) -> AssetProbeReport:
    """扫描资源包中已登记的本地素材。"""

    return AssetProbe(bundle).scan()


def assess_image_quality(
    image_path: str | Path,
    palette_budget: int = PALETTE_COLORS_MAX,
) -> CheckReport:
    """对本地图片跑离线视觉 QA：孤立像素占比与调色板色数预算。

    纯本地度量，不解析 WebGL/多 pass 通道；素材缺失时返回未通过报告，不抛异常。
    """

    path = Path(image_path)
    if not path.exists():
        return CheckReport(
            checks=(CheckResult("素材存在", False, f"文件不存在：{path}"),)
        )

    import numpy as np
    from PIL import Image

    img = np.asarray(Image.open(path).convert("RGBA"))
    return CheckReport(
        checks=(
            check_isolated_pixels(img),
            check_palette_budget(img, palette_budget),
        )
    )


def parse_novel_text(text: str, title: str = "未命名小说") -> SourceDocument:
    """解析小说文本为章节资料。"""

    return NovelParser().parse_text(text, title=title)


def parse_novel_file(path: str | Path) -> SourceDocument:
    """解析小说文件为章节资料。"""

    return NovelParser().parse_file(path)


def adapt_novel(document: SourceDocument) -> AdaptResult:
    """把小说资料转换成可运行剧情脚本和素材需求。"""

    outline = OutlineBuilder().build(document)
    return NovelAdapter().adapt(outline)


def export_adapted_script(result: AdaptResult, path: str | Path) -> Path:
    """导出改编结果为 JSON。"""

    return StoryExporter().export(result, path)


def pixelize_asset(
    source: str | Path,
    destination: str | Path,
    size: int,
    crop_bottom: float = 0.0,
    white_bg: bool = False,
    threshold: int = 243,
    keep_aspect: bool = False,
    palette: list[str] | tuple[str, ...] | None = None,
) -> PixelizeResult:
    """把本地素材整理成像素游戏可用的小尺寸、限色板图片。

    纯本地后处理：裁底边、BOX 降采样、白底渐隐、可选锁定色板量化。色板由调用方
    传入，工具库不内置项目专属配色；源图缺失时返回带警告的失败结果，不伪装成功。
    """

    return pixelize_image(
        source,
        destination,
        size=size,
        crop_bottom=crop_bottom,
        white_bg=white_bg,
        threshold=threshold,
        keep_aspect=keep_aspect,
        palette=palette,
    )


def list_vision_model_adapters() -> list[dict[str, Any]]:
    """列出视觉模型/视觉插件适配说明。"""

    return [adapter.to_dict() for adapter in list_vision_adapters()]


def get_vision_model_adapter(adapter_key: str) -> Any:
    """按 key 获取单个视觉模型/插件适配说明。"""

    return get_vision_adapter(adapter_key)


def vision_model_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源汇总视觉模型/插件适配项。"""

    return vision_adapter_summary()
