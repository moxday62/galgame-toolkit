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
from ..assets.probe import AssetProbe, AssetProbeReport, create_minimal_png
from ..assets.music import (
    MusicAdapterProfile,
    MusicRequest,
    MusicResult,
    create_music_backend,
    get_music_adapter,
    list_music_adapters,
    music_adapter_summary,
)
from ..assets.voice import (
    SpeechAdapterProfile,
    SpeechRequest,
    SpeechResult,
    create_speech_backend,
    get_voice_adapter,
    list_voice_adapters,
    voice_adapter_summary,
)
from ..assets.treegen import (
    TreegenResult,
    get_treegen_adapter,
    list_treegen_adapters,
    run_treegen,
)
from ..assets.sfx import DEFAULT_SAMPLE_RATE, SfxClip, SfxResult, build_demo_clip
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
from ..story_builder.annotator import TextAnnotator, create_annotator
from ..story_builder.builder import OutlineBuilder
from ..story_builder.draft import ScriptDraft
from ..story_builder.exporter import StoryExporter
from ..story_builder.review import ReviewPass, RuleReviewer, ScriptReviewer, create_reviewer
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


def _resolve_annotator(annotator: TextAnnotator | str | None) -> TextAnnotator | None:
    """规整标注器入参：None 走 builder 默认规则；字符串按类型名创建；实例直接透传。"""

    if annotator is None:
        return None
    if isinstance(annotator, str):
        return create_annotator(annotator)
    return annotator


def adapt_novel(document: SourceDocument, annotator: TextAnnotator | str | None = None) -> AdaptResult:
    """把小说资料转换成可运行剧情脚本和素材需求。

    ``annotator`` 可传规则/模型/混合标注器实例，或类型名 ``"rule"`` / ``"llm"``；
    缺省使用离线规则标注器。
    """

    outline = OutlineBuilder(_resolve_annotator(annotator)).build(document)
    return NovelAdapter().adapt(outline)


def export_adapted_script(result: AdaptResult, path: str | Path) -> Path:
    """导出改编结果为 JSON。"""

    return StoryExporter().export(result, path)


def _resolve_reviewer(reviewer: ScriptReviewer | str | None) -> ScriptReviewer:
    """规整审查器入参：None 走规则自检；字符串按类型名创建；实例直接透传。"""

    if reviewer is None:
        return RuleReviewer()
    if isinstance(reviewer, str):
        return create_reviewer(reviewer)
    return reviewer


def build_script_draft(
    document: SourceDocument,
    annotator: TextAnnotator | str | None = None,
) -> ScriptDraft:
    """解析 → 大纲 → 批量格式化剧本。

    结构化行按章节与先后顺序排好，可序列化为 JSON 供模型 / 人工逐条审查；
    ``annotator`` 透传给大纲构建，缺省离线规则标注器。
    """

    outline = OutlineBuilder(_resolve_annotator(annotator)).build(document)
    return ScriptDraft.from_outline(outline)


def review_script_draft(
    draft: ScriptDraft,
    reviewer: ScriptReviewer | str | None = None,
) -> ReviewPass:
    """对格式化剧本做一轮审查，返回逐行记录（状态 / 意见 / 改判建议）。

    审查围绕剧本情景表达：台词归属、旁白边界、动作神态 OS 拆分、小说手法适配
    剧本表达。审查器可替换：规则自检离线兜底，模型适配走可选 OpenAI 兼容客户端，缺凭证回退规则。
    """

    return _resolve_reviewer(reviewer).review(draft)


def generate_from_draft(
    draft: ScriptDraft,
    review_pass: ReviewPass | None = None,
    confirmed_only: bool = True,
) -> AdaptResult:
    """审查确认后一键生成章节与游戏对话框节点。

    传入 ``review_pass`` 时先按审查结论回写剧本：剔除 ``rejected`` 行，
    ``confirmed_only`` 为真时剔除未确认 / 待复核行，``changed`` 行应用改判建议；
    随后还原大纲并走既有投递链路生成主干 / 对白节点。
    """

    if review_pass is not None:
        draft, _dropped = review_pass.apply_to_draft(draft, confirmed_only=confirmed_only)
    outline = draft.to_outline()
    return NovelAdapter().adapt(outline)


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


def synthesize_sfx(
    spec: dict[str, Any] | SfxClip,
    output_path: str | Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> SfxResult:
    """程序化合成短音效（SE）并落盘为单声道 16-bit PCM WAV。

    ``spec`` 可为合成规格字典（``{"notes": [...], "master_volume": ...}``）或现成
    SfxClip；纯本地波形 / 包络 / 滑音 / 噪声混合，不做实时播放、不做 BGM 编曲与语音。
    规格非法或目录不可写时返回带警告的失败结果，不伪装成功。
    """

    try:
        clip = spec if isinstance(spec, SfxClip) else SfxClip.from_dict(spec)
        clip.sample_rate = sample_rate
        return clip.write_wav(output_path)
    except (ValueError, TypeError) as exc:
        return SfxResult(
            sample_rate=sample_rate,
            warnings=[f"合成规格非法: {exc}"],
        )


def synthesize_demo_sfx(
    output_path: str | Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> SfxResult:
    """生成内置演示编排（约 12 秒）的合成音效样本 WAV。"""

    return build_demo_clip(sample_rate=sample_rate).write_wav(output_path)


def list_vision_model_adapters() -> list[dict[str, Any]]:
    """列出视觉模型/视觉插件适配说明。"""

    return [adapter.to_dict() for adapter in list_vision_adapters()]


def get_vision_model_adapter(adapter_key: str) -> Any:
    """按 key 获取单个视觉模型/插件适配说明。"""

    return get_vision_adapter(adapter_key)


def vision_model_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源汇总视觉模型/插件适配项。"""

    return vision_adapter_summary()


def list_music_model_adapters() -> list[dict[str, Any]]:
    """列出音频 / 音乐外部工具适配说明。"""

    return [adapter.to_dict() for adapter in list_music_adapters()]


def get_music_model_adapter(adapter_key: str) -> Any:
    """按 key 获取单个音频 / 音乐外部工具适配说明。"""

    return get_music_adapter(adapter_key)


def music_model_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源汇总音频 / 音乐外部工具适配项。"""

    return music_adapter_summary()


def build_music_backend(adapter_key: str) -> Any:
    """按适配 key 构造对应音频 / 音乐后端；未知 key 回退空后端。"""

    return create_music_backend(adapter_key)


def list_voice_model_adapters() -> list[dict[str, Any]]:
    """列出语音 / 配音外部工具适配说明。"""

    return [adapter.to_dict() for adapter in list_voice_adapters()]


def get_voice_model_adapter(adapter_key: str) -> Any:
    """按 key 获取单个语音 / 配音外部工具适配说明。"""

    return get_voice_adapter(adapter_key)


def voice_model_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源汇总语音 / 配音外部工具适配项。"""

    return voice_adapter_summary()


def build_speech_backend(adapter_key: str) -> Any:
    """按适配 key 构造对应语音 / 配音后端；未知 key 回退空后端。"""

    return create_speech_backend(adapter_key)


def list_treegen_adapter_profiles() -> list[dict[str, Any]]:
    """列出 treegen 附属工具适配说明。"""

    return [profile.to_dict() for profile in list_treegen_adapters()]


def get_treegen_adapter_profile(adapter_key: str) -> Any:
    """按 key 取单个 treegen 附属工具适配说明；找不到返回 None。"""

    return get_treegen_adapter(adapter_key)


def run_treegen_generate(**params: Any) -> TreegenResult:
    """调起外部 treegen CLI 生成树木；缺源码 / Blender / 超时守卫降级，不伪装产物。"""

    return run_treegen(params=params)


# ---------- 预置流水线（现成配套组合，仍为纯数据、零后端进程） ----------

def review_script(
    path: str | Path,
    start_node: str | None = None,
    resources_path: str | Path | None = None,
    include_unused: bool = True,
) -> dict[str, Any]:
    """一条龙静态评审剧情脚本：加载 → 校验 → 结构分析 → 概览 → 条件/变量/资源报告。

    ``resources_path`` 传入 Manifest 时追加脚本与资源包一致性检查；不传则跳过。
    返回各步产物字典，便于上层挑用，不必按固定顺序重复解析脚本。
    """

    script = load_script(path)
    report: dict[str, Any] = {
        "script": script,
        "validation": validate_script(script),
        "analysis": analyze_script(script, start_node=start_node),
        "overview": overview_script(script, start_node=start_node),
        "conditions": analyze_conditions(script),
        "variables": analyze_variable_usage(script),
        "resources": collect_script_resources(script),
    }
    if resources_path is not None:
        bundle = load_resources(resources_path)
        report["resources_bundle"] = bundle
        report["consistency"] = check_resource_consistency(
            script, bundle, include_unused=include_unused
        )
    return report


def review_resources(manifest_path: str | Path) -> dict[str, Any]:
    """一条龙评审资源包：加载 → 登记描述 → 美术规格 → 本地素材探测。"""

    bundle = load_resources(manifest_path)
    return {
        "bundle": bundle,
        "describe": describe_resources(bundle),
        "art_specs": export_art_specs(bundle),
        "probe": probe_resources(bundle),
    }


def novel_import_report(result: AdaptResult) -> dict[str, Any]:
    """汇总小说改编的抽取质量：角色数、台词数、未归属台词数（规则层口径，需人工复核）。"""

    characters = [brief.name for brief in result.outline.characters]
    total_lines = 0
    attributed = 0
    unresolved = 0
    for node in result.script.nodes.values():
        for dialogue in node.meta.get("dialogues", []):
            total_lines += 1
            if dialogue.get("speaker"):
                attributed += 1
            else:
                unresolved += 1

    return {
        "character_count": len(characters),
        "characters": characters,
        "dialogue_lines": total_lines,
        "attributed_lines": attributed,
        "unresolved_lines": unresolved,
        "nodes": len(result.script.nodes),
    }


def adapt_novel_to_script(
    text: str | None = None,
    file_path: str | Path | None = None,
    title: str = "未命名小说",
    output_path: str | Path | None = None,
    annotator: TextAnnotator | str | None = None,
) -> dict[str, Any]:
    """一条龙把小说改编成脚本：解析 → 大纲/改编 → 可选导出 JSON。

    ``text`` 与 ``file_path`` 二选一；传 ``output_path`` 时把改编脚本落盘。
    ``annotator`` 透传给大纲构建，缺省离线规则标注器；可传自写适配器实例或类型名。
    返回 ``document``、``result``（AdaptResult）、质量 ``report`` 与可选 ``export_path``。
    """

    if file_path is not None:
        document = parse_novel_file(file_path)
    elif text is not None:
        document = parse_novel_text(text, title=title)
    else:
        raise ValueError("adapt_novel_to_script 需要传入 text 或 file_path")

    result = adapt_novel(document, annotator=annotator)
    response: dict[str, Any] = {
        "document": document,
        "result": result,
        "report": novel_import_report(result),
        "export_path": None,
    }
    if output_path is not None:
        response["export_path"] = export_adapted_script(result, output_path)
    return response
