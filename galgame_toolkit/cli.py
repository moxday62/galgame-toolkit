"""无第三方依赖的命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .assets.art import CharacterArtSpec
from .rig.repository import RigProjectRepository
from .toolbox.analysis import (
    adapt_novel_to_script,
    analyze_script,
    analyze_conditions,
    analyze_variable_usage,
    assess_image_quality,
    build_script_draft,
    check_resource_consistency,
    collect_script_resources,
    describe_resources,
    export_adapted_script,
    export_art_specs,
    generate_from_draft,
    get_music_model_adapter,
    get_vision_model_adapter,
    get_voice_model_adapter,
    get_treegen_adapter_profile,
    list_music_model_adapters,
    list_vision_model_adapters,
    list_voice_model_adapters,
    list_treegen_adapter_profiles,
    load_resources,
    load_script,
    overview_script,
    parse_novel_file,
    probe_resources,
    pixelize_asset,
    review_script_draft,
    run_treegen_generate,
    synthesize_demo_sfx,
    synthesize_sfx,
    review_script_draft,
    validate_script,
)
from .story_builder import ReviewPass, ScriptDraft
from .toolbox.catalog import tool_catalog
from .toolbox.service import (
    build_reference_rig_project,
    create_render_loop,
    extract_rig_project,
    generate_artwork,
    generator_backend_summary,
    inspect_matting,
    list_matting_backends,
    probe_comfyui,
    probe_comfyui_generator,
    render_backend_summary,
    validate_rig_project,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="galgame-toolkit", description="Galgame 剧本与素材工具命令")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="校验剧情脚本")
    validate_parser.add_argument("script", help="剧情 JSON 路径")

    analyze_parser = subparsers.add_parser("analyze", help="分析剧情节点可达性")
    analyze_parser.add_argument("script", help="剧情 JSON 路径")
    analyze_parser.add_argument("--start", default=None, help="起始节点 ID")

    resources_parser = subparsers.add_parser("resources", help="收集剧本引用的资源")
    resources_parser.add_argument("script", help="剧情 JSON 路径")

    consistency_parser = subparsers.add_parser("consistency", help="检查脚本与资源包一致性")
    consistency_parser.add_argument("script", help="剧情 JSON 路径")
    consistency_parser.add_argument("manifest", help="资源 Manifest 路径")
    consistency_parser.add_argument("--no-unused", action="store_true", help="不报告 Manifest 中未被脚本引用的资源")

    overview_parser = subparsers.add_parser("overview", help="生成脚本结构概览")
    overview_parser.add_argument("script", help="剧情 JSON 路径")
    overview_parser.add_argument("--start", help="起始节点 ID")

    variables_parser = subparsers.add_parser("variables", help="扫描变量读写与条件引用")
    variables_parser.add_argument("script", help="剧情 JSON 路径")

    conditions_parser = subparsers.add_parser("conditions", help="扫描条件规则与恒真恒假")
    conditions_parser.add_argument("script", help="剧情 JSON 路径")

    rig_parser = subparsers.add_parser("rig", help="校验角色绑定工程")
    rig_parser.add_argument("project", help="绑定工程 JSON 路径")

    extract_parser = subparsers.add_parser("rig-extract", help="从分层 sheet 离线提取部件并生成绑定清单")
    extract_parser.add_argument("config", help="部件提取配置 JSON 路径")
    extract_parser.add_argument("--source", required=True, help="分层 sheet 所在目录")
    extract_parser.add_argument("--out", required=True, help="部件 PNG 与清单输出目录")

    ref_parser = subparsers.add_parser("rig-build-reference", help="对照参考工程切 25 部件并生成绑定清单")
    ref_parser.add_argument("config", help="参考工程配置 JSON 路径（可空传 {}）")
    ref_parser.add_argument("--source", required=True, help="分层绿幕 sheet 所在目录")
    ref_parser.add_argument("--out", required=True, help="部件、QA 接触表与清单输出目录")

    probe_parser = subparsers.add_parser("probe", help="扫描 Manifest 素材")
    probe_parser.add_argument("manifest", help="资源 Manifest 路径")

    backends_parser = subparsers.add_parser("backends", help="列出可选角色后端适配说明")
    backends_parser.add_argument("--format", choices=["table", "json"], default="json")

    describe_parser = subparsers.add_parser("describe", help="描述资源包登记项")
    describe_parser.add_argument("manifest", help="资源 Manifest 路径")

    specs_parser = subparsers.add_parser("specs", help="导出角色/背景/音频规格清单")
    specs_parser.add_argument("manifest", help="资源 Manifest 路径")

    catalog_parser = subparsers.add_parser("catalog", help="查看工具目录与共享流水线")
    catalog_parser.add_argument("--group", help="只显示指定分组")
    catalog_parser.add_argument("--format", choices=["table", "json"], default="json")

    mcp_parser = subparsers.add_parser("mcp", help="以 MCP 协议暴露工具（stdio）")
    mcp_parser.add_argument("--list", action="store_true", help="只打印适配层工具清单，不启动 Server")

    comfy_parser = subparsers.add_parser("comfy", help="探测本机 ComfyUI 抠图能力")
    comfy_parser.add_argument("--url", default="http://127.0.0.1:8188", help="ComfyUI 服务地址")

    comfy_gen_parser = subparsers.add_parser("comfy-gen", help="探测本机 ComfyUI 文生图节点")
    comfy_gen_parser.add_argument("--url", default="http://127.0.0.1:8188", help="ComfyUI 服务地址")

    gen_backends_parser = subparsers.add_parser("generator-backends", help="列出绘图后端途径与成熟度")

    generate_parser = subparsers.add_parser("generate", help="调用绘图后端生成素材")
    generate_parser.add_argument("prompt", help="正向提示词")
    generate_parser.add_argument("--out", required=True, help="输出目录")
    generate_parser.add_argument("--backend", choices=["auto", "comfyui", "nano_banana", "procedural", "null"], default="null")
    generate_parser.add_argument("--url", default="http://127.0.0.1:8188", help="ComfyUI 服务地址")
    generate_parser.add_argument("--endpoint", default=None, help="Nano Banana/Gemini 接口地址（缺省用环境变量或默认端点）")
    generate_parser.add_argument("--api-key", default=None, help="在线模型 API 凭证（缺省读 NANO_BANANA_API_KEY / GEMINI_API_KEY，不落盘）")
    generate_parser.add_argument("--model", default=None, help="在线模型标识，缺省用后端默认模型")
    generate_parser.add_argument("--engine-kind", default="generic", help="程序化/Web 引擎种类标识（仅 procedural 后端）")
    generate_parser.add_argument("--engine-endpoint", default=None, help="程序化引擎端点（缺省读环境变量 PROCEDURAL_ENGINE_ENDPOINT，仅 procedural 后端）")
    generate_parser.add_argument("--checkpoint", default=None, help="checkpoint 名称")
    generate_parser.add_argument("--negative", default="", help="负向提示词")
    generate_parser.add_argument("--width", type=int, default=1024)
    generate_parser.add_argument("--height", type=int, default=1536)
    generate_parser.add_argument("--steps", type=int, default=25)
    generate_parser.add_argument("--cfg", type=float, default=7.0)
    generate_parser.add_argument("--sampler", default="euler")
    generate_parser.add_argument("--scheduler", default="normal")
    generate_parser.add_argument("--seed", type=int, default=None)
    generate_parser.add_argument("--lora", default=None)
    generate_parser.add_argument("--lora-strength-model", type=float, default=1.0, help="LoRA 模型权重强度")
    generate_parser.add_argument("--lora-strength-clip", type=float, default=1.0, help="LoRA CLIP 权重强度")
    generate_parser.add_argument(
        "--reference",
        action="append",
        default=None,
        help="参考图本地路径，可重复传入；图生图/角色一致性用",
    )
    generate_parser.add_argument("--image-strength", type=float, default=0.7, help="参考图重绘强度 denoise（0~1）")
    generate_parser.add_argument("--controlnet", default=None, help="ControlNet 模型名称（本机 models/controlnet 下）")
    generate_parser.add_argument("--controlnet-image", default=None, help="ControlNet 控制参考图本地路径（线稿/深度/姿势等）")
    generate_parser.add_argument("--controlnet-strength", type=float, default=1.0, help="ControlNet 干预强度")
    generate_parser.add_argument("--controlnet-mode", default="balanced", help="ControlNet 模式（balanced / prompt / controlnet）")
    generate_parser.add_argument("--mask-image", default=None, help="Inpaint 局部重绘蒙版 PNG 路径（白色为待重绘区）")
    generate_parser.add_argument("--inpaint-grow-mask", type=int, default=4, help="Inpaint 蒙版向外膨胀像素数")
    generate_parser.add_argument("--upscale-model", default=None, help="放大模型名称（本机 models/upscale_models 下）")
    generate_parser.add_argument("--upscale-scale", type=float, default=2.0, help="放大倍数")
    generate_parser.add_argument("--vae", default=None, help="独立 VAE 模型文件名（本机 models/vae 下）；缺省用 checkpoint 自带 VAE")
    generate_parser.add_argument("--ipa-char", action="append", default=None, help="IPAdapter 角色参考图路径，可重复")
    generate_parser.add_argument("--ipa-outfit", action="append", default=None, help="IPAdapter 服装参考图路径，可重复")
    generate_parser.add_argument("--ipa-style", action="append", default=None, help="IPAdapter 质感/画风参考图路径，可重复")
    generate_parser.add_argument("--ipadapter-model", default=None, help="IPAdapter 权重文件名（本机 models/ipadapter 下）")
    generate_parser.add_argument("--clip-vision", default=None, help="CLIP Vision 权重文件名（本机 models/clip_vision 下）")
    generate_parser.add_argument("--hires", action="store_true", help="启用 Hires 二段细化（潜空间放大后低 denoise 重采样）")
    generate_parser.add_argument("--hires-steps", type=int, default=20, help="Hires 二段采样步数")
    generate_parser.add_argument("--hires-denoise", type=float, default=0.5, help="Hires 二段重绘强度（0~1）")
    generate_parser.add_argument("--hires-scale", type=float, default=1.5, help="Hires 潜空间放大倍数")
    generate_parser.add_argument("--hires-method", default="nearest-exact", help="Hires 潜空间放大方法")

    vision_parser = subparsers.add_parser("vision", help="查看视觉模型/插件适配与下载指引")
    vision_parser.add_argument("--adapter", default=None, help="只查看指定视觉适配器 key")
    vision_parser.add_argument("--format", choices=["table", "json"], default="json")

    music_parser = subparsers.add_parser("music-adapters", help="查看音频/音乐外部工具适配指引")
    music_parser.add_argument("--adapter", default=None, help="只查看指定音频/音乐适配器 key")
    music_parser.add_argument("--format", choices=["table", "json"], default="json")

    voice_parser = subparsers.add_parser("voice-adapters", help="查看语音/配音外部工具适配指引")
    voice_parser.add_argument("--adapter", default=None, help="只查看指定语音/配音适配器 key")
    voice_parser.add_argument("--format", choices=["table", "json"], default="json")

    treegen_adapters_parser = subparsers.add_parser("treegen-adapters", help="查看 treegen 程序化树木生成附属工具指引")
    treegen_adapters_parser.add_argument("--adapter", default=None, help="只查看指定 treegen 适配器 key")
    treegen_adapters_parser.add_argument("--format", choices=["table", "json"], default="json")

    treegen_parser = subparsers.add_parser("treegen", help="调起外部 treegen CLI 生成树木（key=value 透传）")
    treegen_parser.add_argument("params", nargs="*", help="treegen 参数，写成 key=value（如 seed=21 views=full quality=preview）")

    matting_parser = subparsers.add_parser("matting", help="探测抠图后端并生成素材风险报告")
    matting_parser.add_argument("image", help="待检查图片路径")
    matting_parser.add_argument("--backend", choices=["auto", "comfyui", "rembg", "large_model", "online_api", "manual_mask", "null"], default="auto")
    matting_parser.add_argument("--url", default="http://127.0.0.1:8188", help="ComfyUI 服务地址")
    matting_parser.add_argument("--model-endpoint", default=None, help="大模型/视觉模型接口地址")
    matting_parser.add_argument("--model-name", default=None, help="大模型/视觉模型或 ComfyUI 分割模型名称")
    matting_parser.add_argument("--no-online", action="store_true", help="不降级到在线 API 自动途径")
    matting_parser.add_argument("--no-manual", action="store_true", help="不降级到人工蒙版途径")
    matting_parser.add_argument(
        "--participation",
        choices=["unattended", "attended"],
        default=None,
        help="只选择无人工自动途径或有人工蒙版/修补途径",
    )
    matting_parser.add_argument("--pose", default="standing")
    matting_parser.add_argument("--body-range", default="upper_body")

    pixelize_parser = subparsers.add_parser("pixelize", help="把本地素材整理成小尺寸限色板像素图")
    pixelize_parser.add_argument("source", help="源图路径")
    pixelize_parser.add_argument("destination", help="输出 PNG 路径")
    pixelize_parser.add_argument("--size", type=int, default=64, help="输出最长边尺寸（像素）")
    pixelize_parser.add_argument("--crop-bottom", type=float, default=0.0, help="按比例裁掉底部一条（去水印条）")
    pixelize_parser.add_argument("--white-bg", action="store_true", help="把接近纯白的背景渐隐成透明")
    pixelize_parser.add_argument("--threshold", type=int, default=243, help="白底阈值，越高越保守")
    pixelize_parser.add_argument("--keep-aspect", action="store_true", help="保持原图宽高比，否则压到正方形")
    pixelize_parser.add_argument(
        "--palette",
        action="append",
        default=None,
        help="锁定色板十六进制色，可重复传入；不传则不做量化",
    )

    sfx_parser = subparsers.add_parser("sfx", help="按规格字典程序化合成短音效 WAV")
    sfx_parser.add_argument("spec", help="合成规格 JSON 文件路径（notes 事件列表）")
    sfx_parser.add_argument("output", help="输出 WAV 文件路径")
    sfx_parser.add_argument("--sample-rate", type=int, default=44100, help="采样率（Hz）")

    sfx_demo_parser = subparsers.add_parser("sfx-demo", help="生成内置演示编排的合成音效样本")
    sfx_demo_parser.add_argument("output", help="输出 WAV 文件路径")
    sfx_demo_parser.add_argument("--sample-rate", type=int, default=44100, help="采样率（Hz）")

    visual_parser = subparsers.add_parser("visual-check", help="对本地图片跑离线视觉 QA（孤立像素/色数预算）")
    visual_parser.add_argument("image", help="待检查图片路径")
    visual_parser.add_argument("--budget", type=int, default=256, help="调色板色数预算上限")

    novel_parser = subparsers.add_parser("novel-import", help="把小说文本改编为剧情脚本")
    novel_parser.add_argument("file", help="小说文本路径（UTF-8 或 GB18030）")
    novel_parser.add_argument("--out", required=True, help="输出脚本 JSON 路径；传目录则在其下写 adapted.json")
    novel_parser.add_argument("--title", default=None, help="小说标题，缺省取文件名")
    novel_parser.add_argument(
        "--annotator",
        default="rule",
        choices=["rule", "llm", "hybrid"],
        help="台词归属/角色标注器：rule 离线规则（默认）；llm 模型适配（凭证经环境变量注入）；hybrid 规则兜底+模型补位",
    )

    draft_parser = subparsers.add_parser("novel-draft", help="生成可审查的批量格式化剧本（章节+有序结构化行）")
    draft_parser.add_argument("file", help="小说文本路径（UTF-8 或 GB18030）")
    draft_parser.add_argument("--out", required=True, help="格式化剧本 JSON 输出路径，供模型/人工逐条审查")
    draft_parser.add_argument("--title", default=None, help="小说标题，缺省取文件名")
    draft_parser.add_argument("--review", default=None, help="可选：规则审查记录 JSON 输出路径")
    draft_parser.add_argument(
        "--annotator",
        default="rule",
        choices=["rule", "llm", "hybrid"],
        help="台词归属/角色标注器：rule 离线规则（默认）；llm 模型适配（凭证经环境变量注入）；hybrid 规则兜底+模型补位",
    )

    build_parser = subparsers.add_parser("draft-build", help="审查确认后从格式化剧本一键生成章节与对话框脚本")
    build_parser.add_argument("draft", help="格式化剧本 JSON 路径（novel-draft 产物或外部构造）")
    build_parser.add_argument("--review", default=None, help="可选：审查记录 JSON 路径（ReviewPass 产物）")
    build_parser.add_argument("--out", required=True, help="输出脚本 JSON 路径")
    build_parser.add_argument(
        "--include-pending",
        action="store_true",
        help="保留未确认/待复核行；缺省仅生成已确认或已改判的行",
    )

    return parser


def run(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        report = validate_script(load_script(Path(args.script)))
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0 if report.ok else 1

    if args.command == "analyze":
        analysis = analyze_script(load_script(Path(args.script)), start_node=args.start)
        print(json.dumps(analysis.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "resources":
        report = collect_script_resources(load_script(Path(args.script)))
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "consistency":
        report = check_resource_consistency(
            load_script(Path(args.script)),
            load_resources(Path(args.manifest)),
            include_unused=not args.no_unused,
        )
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0 if report.ok else 1

    if args.command == "overview":
        overview = overview_script(load_script(Path(args.script)), start_node=args.start)
        print(json.dumps(overview.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "variables":
        report = analyze_variable_usage(load_script(Path(args.script)))
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "conditions":
        report = analyze_conditions(load_script(Path(args.script)))
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "rig":
        repository = RigProjectRepository()
        rig = repository.load(Path(args.project))
        errors = repository.validate(rig)
        payload = {"ok": not errors, "errors": errors, "project": rig.to_dict()}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if not errors else 1

    if args.command == "rig-extract":
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        rig = extract_rig_project(config, args.source, args.out)
        errors = RigProjectRepository().validate(rig)
        payload = {"ok": not errors, "errors": errors, "manifest": rig.to_dict()}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if not errors else 1

    if args.command == "rig-build-reference":
        config_path = Path(args.config)
        config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        rig = build_reference_rig_project(config, args.source, args.out)
        errors = RigProjectRepository().validate(rig)
        payload = {"ok": not errors, "errors": errors, "manifest": rig.to_dict()}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if not errors else 1

    if args.command == "probe":
        report = probe_resources(load_resources(Path(args.manifest)))
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0 if report.ok else 1

    if args.command == "backends":
        summary = render_backend_summary()
        if args.format == "table":
            for category, items in summary.items():
                print(f"[{category}]")
                for item in items:
                    print(f"- {item['backend_key']}: {item['display_name']}｜{item['maturity']}")
        else:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "describe":
        bundle = load_resources(Path(args.manifest))
        print(json.dumps(describe_resources(bundle), ensure_ascii=False, indent=2))
        return 0

    if args.command == "specs":
        bundle = load_resources(Path(args.manifest))
        print(json.dumps(export_art_specs(bundle), ensure_ascii=False, indent=2))
        return 0

    if args.command == "catalog":
        catalog = tool_catalog()
        tools = catalog["tools"]
        if args.group:
            tools = [tool for tool in tools if tool["group"] == args.group]
        if args.format == "table":
            for tool in tools:
                print(
                    f"- {tool['tool_id']}｜{tool['label']}｜流水线={tool['shared_pipeline']}"
                    f"｜CLI={tool['cli_command'] or '-'}"
                )
        else:
            print(json.dumps({"groups": catalog["groups"], "shared_pipelines": catalog["shared_pipelines"], "tools": tools}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "mcp":
        from .mcp import is_sdk_available, list_mcp_tools, run_server

        if args.list:
            print(json.dumps(list_mcp_tools(), ensure_ascii=False, indent=2))
            return 0
        if not is_sdk_available():
            print(
                json.dumps(
                    {
                        "ok": False,
                        "error": "MCPDependencyError",
                        "message": "未安装 MCP SDK：请先安装可选依赖 pip install mcp",
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1
        run_server()
        return 0

    if args.command == "comfy":
        report = probe_comfyui(base_url=args.url)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.command == "comfy-gen":
        report = probe_comfyui_generator(base_url=args.url)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.command == "generator-backends":
        print(json.dumps(generator_backend_summary(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "generate":
        backend = "null" if args.backend == "auto" else args.backend
        ipadapter_refs: list[dict[str, Any]] = []
        for role, paths in (
            ("char", args.ipa_char),
            ("outfit", args.ipa_outfit),
            ("style", args.ipa_style),
        ):
            for ref_path in (paths or []):
                ipadapter_refs.append({"role": role, "path": ref_path})
        result = generate_artwork(
            prompt=args.prompt,
            output_dir=args.out,
            backend_key=backend,
            base_url=args.url,
            checkpoint=args.checkpoint,
            negative_prompt=args.negative,
            width=args.width,
            height=args.height,
            steps=args.steps,
            cfg=args.cfg,
            sampler=args.sampler,
            scheduler=args.scheduler,
            seed=args.seed,
            lora=args.lora,
            lora_strength_model=args.lora_strength_model,
            lora_strength_clip=args.lora_strength_clip,
            controlnet_name=args.controlnet,
            controlnet_image=args.controlnet_image,
            controlnet_strength=args.controlnet_strength,
            controlnet_mode=args.controlnet_mode,
            mask_image=args.mask_image,
            inpaint_grow_mask=args.inpaint_grow_mask,
            upscale_model=args.upscale_model,
            upscale_scale=args.upscale_scale,
            reference_images=args.reference or (),
            image_strength=args.image_strength,
            vae_name=args.vae,
            ipadapter_refs=ipadapter_refs,
            ipadapter_model=args.ipadapter_model,
            clip_vision=args.clip_vision,
            hires_enabled=args.hires,
            hires_steps=args.hires_steps,
            hires_denoise=args.hires_denoise,
            hires_scale_by=args.hires_scale,
            hires_method=args.hires_method,
            endpoint=args.endpoint,
            api_key=args.api_key,
            model=args.model,
            engine_kind=args.engine_kind,
            engine_endpoint=args.engine_endpoint,
        )
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0 if result.success else 1

    if args.command == "vision":
        if args.adapter:
            adapter = get_vision_model_adapter(args.adapter)
            payload = adapter.to_dict() if adapter else None
            if adapter is None:
                print(json.dumps({"ok": False, "error": f"未知视觉适配器：{args.adapter}"}, ensure_ascii=False, indent=2))
                return 1
        else:
            payload = list_vision_model_adapters()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "music-adapters":
        if args.adapter:
            adapter = get_music_model_adapter(args.adapter)
            payload = adapter.to_dict() if adapter else None
            if adapter is None:
                print(json.dumps({"ok": False, "error": f"未知音频/音乐适配器：{args.adapter}"}, ensure_ascii=False, indent=2))
                return 1
        else:
            payload = list_music_model_adapters()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "voice-adapters":
        if args.adapter:
            adapter = get_voice_model_adapter(args.adapter)
            payload = adapter.to_dict() if adapter else None
            if adapter is None:
                print(json.dumps({"ok": False, "error": f"未知语音/配音适配器：{args.adapter}"}, ensure_ascii=False, indent=2))
                return 1
        else:
            payload = list_voice_model_adapters()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "treegen-adapters":
        if args.adapter:
            adapter = get_treegen_adapter_profile(args.adapter)
            payload = adapter.to_dict() if adapter else None
            if adapter is None:
                print(json.dumps({"ok": False, "error": f"未知 treegen 适配器：{args.adapter}"}, ensure_ascii=False, indent=2))
                return 1
        else:
            payload = list_treegen_adapter_profiles()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "treegen":
        params: dict[str, str] = {}
        for item in args.params:
            if "=" not in item:
                print(json.dumps({"ok": False, "error": f"参数必须写成 key=value：{item}"}, ensure_ascii=False, indent=2))
                return 1
            key, value = item.split("=", 1)
            params[key.strip()] = value
        result = run_treegen_generate(**params)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0 if result.ok else 1

    if args.command == "matting":
        spec = CharacterArtSpec(
            character_id="cli",
            name="CLI 素材",
            pose=args.pose,
            body_range=args.body_range,
        )
        preferred = None if args.backend == "auto" else args.backend
        result = inspect_matting(
            args.image,
            spec,
            backend_key=preferred or "auto",
            base_url=args.url,
            allow_online=not args.no_online,
            allow_manual=not args.no_manual,
            participation=args.participation,
            model_endpoint=args.model_endpoint,
            model_name=args.model_name,
        )
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "pixelize":
        result = pixelize_asset(
            source=args.source,
            destination=args.destination,
            size=args.size,
            crop_bottom=args.crop_bottom,
            white_bg=args.white_bg,
            threshold=args.threshold,
            keep_aspect=args.keep_aspect,
            palette=args.palette,
        )
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0 if result.output_path is not None else 1

    if args.command == "sfx":
        spec_path = Path(args.spec)
        if not spec_path.exists():
            print(json.dumps(
                {"output_path": None, "warnings": [f"规格文件不存在: {spec_path}"]},
                ensure_ascii=False, indent=2,
            ))
            return 1
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        result = synthesize_sfx(spec, args.output, sample_rate=args.sample_rate)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0 if result.success else 1

    if args.command == "sfx-demo":
        result = synthesize_demo_sfx(args.output, sample_rate=args.sample_rate)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0 if result.success else 1

    if args.command == "visual-check":
        report = assess_image_quality(args.image, palette_budget=args.budget)
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0 if report.passed else 1

    if args.command == "novel-import":
        out_path = Path(args.out)
        if out_path.suffix == "":
            out_path = out_path / "adapted.json"
        response = adapt_novel_to_script(
            file_path=args.file,
            title=args.title or "未命名小说",
            output_path=out_path,
            annotator=args.annotator,
        )
        print(
            json.dumps(
                {"report": response["report"], "export_path": str(response["export_path"])},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.command == "novel-draft":
        document = parse_novel_file(args.file)
        draft = build_script_draft(document, annotator=args.annotator)
        review = review_script_draft(draft)

        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(draft.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        review_path: Path | None = None
        if args.review:
            review_path = Path(args.review)
            review_path.parent.mkdir(parents=True, exist_ok=True)
            review_path.write_text(
                json.dumps(review.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        print(
            json.dumps(
                {
                    "chapters": len(draft.chapters),
                    "lines": len(draft.all_lines()),
                    "pending": len(review.pending_line_ids()),
                    "confirmed": review.confirmed_count(),
                    "draft_path": str(out_path),
                    "review_path": str(review_path) if review_path else None,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.command == "draft-build":
        draft = ScriptDraft.from_dict(json.loads(Path(args.draft).read_text(encoding="utf-8")))
        review = None
        if args.review:
            review = ReviewPass.from_dict(
                json.loads(Path(args.review).read_text(encoding="utf-8"))
            )
        result = generate_from_draft(
            draft,
            review,
            confirmed_only=not args.include_pending,
        )
        out_path = export_adapted_script(result, args.out)
        print(
            json.dumps(
                {"nodes": len(result.script.nodes), "export_path": str(out_path)},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    parser.print_help()
    return 2


def main() -> None:
    try:
        sys.exit(run())
    except Exception as exc:  # noqa: BLE001 - CLI 出口统一兜底，不把堆栈甩给用户
        print(
            json.dumps(
                {"ok": False, "error": type(exc).__name__, "message": str(exc)},
                ensure_ascii=False,
                indent=2,
            )
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
