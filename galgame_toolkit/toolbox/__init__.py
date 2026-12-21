"""可直接调用的高层工具封装。

纯数据工具从 :mod:`galgame_toolkit.toolbox.analysis` 直接导入；装配/后端门面
（角色工程、渲染场景与循环、抠图/绘图后端工厂、ComfyUI 探测）在 :mod:`galgame_toolkit.toolbox.service`，
首次访问对应符号时才惰性加载，避免只做脚本校验/分析时被装配链牵拉。
"""

from __future__ import annotations

import importlib
from typing import Any

from .analysis import (  # noqa: F401  纯数据工具公开导出
    adapt_novel,
    adapt_novel_to_script,
    analyze_conditions,
    analyze_script,
    analyze_variable_usage,
    assess_image_quality,
    build_music_backend,
    build_script_draft,
    build_speech_backend,
    check_resource_consistency,
    collect_script_resources,
    describe_resources,
    export_adapted_script,
    export_art_specs,
    generate_from_draft,
    get_music_model_adapter,
    get_vision_model_adapter,
    get_voice_model_adapter,
    list_music_model_adapters,
    list_vision_model_adapters,
    list_voice_model_adapters,
    get_treegen_adapter_profile,
    list_treegen_adapter_profiles,
    run_treegen_generate,
    load_resources,
    load_script,
    overview_script,
    parse_novel_file,
    parse_novel_text,
    probe_resources,
    pixelize_asset,
    synthesize_demo_sfx,
    synthesize_sfx,
    review_resources,
    review_script,
    review_script_draft,
    validate_script,
    music_model_adapter_summary,
    vision_model_adapter_summary,
    voice_model_adapter_summary,
)
from .catalog import (  # noqa: F401  目录契约与外部注册/接线查询
    ToolEntry,
    clear_registered_tools,
    find_successors,
    find_tools_by_input,
    find_tools_by_output,
    get_tool,
    list_tools,
    register_tool,
    register_tools,
    shared_pipeline,
    tool_catalog,
    tools_by_tag,
)
from .settings import ToolkitSettings

# 装配/后端门面符号：名字 -> service 模块属性，首次访问才加载。
_LAZY_SERVICE: dict[str, str] = {
    "load_rig_project": "load_rig_project",
    "validate_rig_project": "validate_rig_project",
    "extract_rig_project": "extract_rig_project",
    "build_reference_rig_project": "build_reference_rig_project",
    "list_render_backends": "list_render_backends",
    "get_render_backend": "get_render_backend",
    "render_backend_summary": "render_backend_summary",
    "build_render_scene": "build_render_scene",
    "create_render_loop": "create_render_loop",
    "create_matting_backend": "create_matting_backend",
    "create_matting_registry": "create_matting_registry",
    "inspect_matting": "inspect_matting",
    "list_matting_backends": "list_matting_backends",
    "probe_comfyui": "probe_comfyui",
    "validate_comfy_workflow": "validate_comfy_workflow",
    "create_generator_backend": "create_generator_backend",
    "generator_backend_summary": "generator_backend_summary",
    "generate_artwork": "generate_artwork",
    "probe_comfyui_generator": "probe_comfyui_generator",
}

__all__ = [
    # 纯数据工具
    "load_script",
    "load_resources",
    "describe_resources",
    "export_art_specs",
    "validate_script",
    "analyze_script",
    "analyze_conditions",
    "analyze_variable_usage",
    "collect_script_resources",
    "check_resource_consistency",
    "probe_resources",
    "pixelize_asset",
    "synthesize_sfx",
    "synthesize_demo_sfx",
    "assess_image_quality",
    "overview_script",
    "parse_novel_text",
    "parse_novel_file",
    "adapt_novel",
    "adapt_novel_to_script",
    "export_adapted_script",
    "build_script_draft",
    "review_script_draft",
    "generate_from_draft",
    "review_script",
    "review_resources",
    "list_music_model_adapters",
    "get_music_model_adapter",
    "music_model_adapter_summary",
    "build_music_backend",
    "list_voice_model_adapters",
    "get_voice_model_adapter",
    "voice_model_adapter_summary",
    "build_speech_backend",
    "list_vision_model_adapters",
    "get_vision_model_adapter",
    "vision_model_adapter_summary",
    "list_treegen_adapter_profiles",
    "get_treegen_adapter_profile",
    "run_treegen_generate",
    # 装配/后端门面（惰性）
    "load_rig_project",
    "validate_rig_project",
    "extract_rig_project",
    "build_reference_rig_project",
    "build_render_scene",
    "create_render_loop",
    "list_render_backends",
    "get_render_backend",
    "render_backend_summary",
    "create_matting_backend",
    "create_matting_registry",
    "inspect_matting",
    "list_matting_backends",
    "probe_comfyui",
    "validate_comfy_workflow",
    "create_generator_backend",
    "generator_backend_summary",
    "generate_artwork",
    "probe_comfyui_generator",
    # 目录契约与外部注册/接线查询
    "ToolEntry",
    "tool_catalog",
    "list_tools",
    "get_tool",
    "shared_pipeline",
    "register_tool",
    "register_tools",
    "clear_registered_tools",
    "find_tools_by_input",
    "find_tools_by_output",
    "tools_by_tag",
    "find_successors",
    # 适配窗口配置
    "ToolkitSettings",
]


def __getattr__(name: str) -> Any:
    """PEP 562 惰性加载 service 装配门面符号。"""

    attr = _LAZY_SERVICE.get(name)
    if attr is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    service = importlib.import_module("galgame_toolkit.toolbox.service")
    value = getattr(service, attr)
    globals()[name] = value
    return value
