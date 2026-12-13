"""剧情与素材的高层调用工具。

这些函数不重复实现引擎规则，只把现有核心模块包装成容易直接调用的入口。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..assets.art import (
    ComfyUIProbe,
    ComfyUIBackend,
    ComfyUIGeneratorBackend,
    GenerateRequest,
    GenerateResult,
    ImageGeneratorBackend,
    LargeModelMattingBackend,
    MattingBackend,
    MattingResult,
    MattingBackendRegistry,
    NanoBananaGeneratorBackend,
    NanoBananaProfile,
    get_nano_banana_profile,
    ProceduralGeneratorBackend,
    NullImageGeneratorBackend,
    NullMattingBackend,
    PixelizeResult,
    RembgBackend,
    pixelize_image,
    get_vision_adapter,
    list_vision_adapters,
    vision_adapter_summary,
)
from ..assets.manifest import load_manifest
from ..assets.registry import ResourceBundle
from ..core.story import StoryScript
from ..render.asset_probe import AssetProbe, AssetProbeReport
from ..render.scene import RenderScene
from ..render.adapter import SceneAdapter
from ..render.renderer import NullRenderer, Renderer
from ..render.loop import RenderLoop
from ..render.backend_profiles import (
    backend_selection_summary,
    get_backend_profile,
    list_backend_profiles,
)
from ..rig.repository import RigProjectRepository
from ..rig.extract import PartExtractSpec, RigExtractConfig, extract_project, save_rig_manifest
from ..rig.asset_pipeline import (
    HeaddressEarsRule,
    ReferenceRigConfig,
    build_reference_rig,
)
from ..script_tools.analyzer import ScriptAnalyzer, ScriptAnalysis
from ..script_tools.condition_report import ConditionAnalyzer, ConditionReport
from ..script_tools.consistency import ResourceConsistencyChecker, ResourceConsistencyReport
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


def load_rig_project(path: str | Path) -> Any:
    """加载角色绑定工程。"""

    return RigProjectRepository().load(path)


def validate_rig_project(rig: Any) -> list[str]:
    """校验角色绑定工程结构。"""

    return RigProjectRepository().validate(rig)


def extract_rig_project(
    config: dict[str, Any],
    source_dir: str | Path,
    output_dir: str | Path,
) -> Any:
    """按配置把分层 sheet 提取成部件 PNG 并组装绑定工程。

    ``config`` 含 ``character_id``、可选 ``model_format``/``canvas_size``/``anchors``/``blush_uv``
    和 ``parts``（部件提取规格列表）。返回组装后的 `CharacterRig`，并在输出目录写出部件清单 JSON。
    """

    specs = [PartExtractSpec.from_dict(item) for item in config.get("parts", [])]
    canvas = config.get("canvas_size")
    anchors = {k: tuple(v) for k, v in config.get("anchors", {}).items()}
    extract_config = RigExtractConfig(
        character_id=config.get("character_id", "extracted"),
        model_format=config.get("model_format", "rig2d"),
        canvas_size=tuple(canvas) if canvas else None,
        anchors=anchors,
        blush_uv=config.get("blush_uv", {}),
        meta=config.get("meta", {}),
    )
    rig = extract_project(specs, source_dir, output_dir, extract_config)
    save_rig_manifest(rig, Path(output_dir) / "rig_manifest.json")
    return rig


def build_reference_rig_project(
    config: dict[str, Any],
    source_dir: str | Path,
    output_dir: str | Path,
) -> Any:
    """按参考工程流程把分层 sheet 切成 25 部件并组装绑定工程。

    ``config`` 可覆盖 ``character_id``、各解剖盒（``brow_left_box`` 等，
    ``[x0, y0, x1, y1]``）、``interior_erode``、``pad`` 与 ``headdress_ears`` 规则。
    返回组装后的 `CharacterRig`，部件与清单写入输出目录。
    """

    def _box(key: str) -> tuple[int, int, int, int] | None:
        value = config.get(key)
        return tuple(value) if value else None

    headdress = HeaddressEarsRule(**(config.get("headdress_ears") or {}))
    rig_config = ReferenceRigConfig(
        character_id=config.get("character_id", "reference"),
        sheets=config.get("sheets", ReferenceRigConfig.sheets),
        brow_left_box=_box("brow_left_box"),
        brow_right_box=_box("brow_right_box"),
        eye_left_box=_box("eye_left_box"),
        eye_right_box=_box("eye_right_box"),
        mouth_box=_box("mouth_box"),
        interior_erode=config.get("interior_erode", 3),
        pad=config.get("pad", 10),
        headdress_ears=headdress,
    )
    return build_reference_rig(rig_config, source_dir, output_dir)


def list_render_backends() -> list[Any]:
    """列出可选角色后端适配说明。"""

    return list_backend_profiles()


def get_render_backend(backend_key: str) -> Any:
    """按 key 获取单个角色后端适配说明。"""

    return get_backend_profile(backend_key)


def render_backend_summary() -> dict[str, list[Any]]:
    """按类别汇总后端适配项。"""

    return backend_selection_summary()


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


def create_matting_backend(
    backend_key: str = "null",
    base_url: str = "http://127.0.0.1:8188",
    model_endpoint: str | None = None,
    model_name: str | None = None,
) -> MattingBackend:
    """按 key 创建抠图后端；未知后端回退空后端。"""

    if backend_key == "comfyui":
        return ComfyUIBackend(base_url=base_url, model_name=model_name)
    if backend_key == "rembg":
        return RembgBackend()
    if backend_key in {"large_model", "online_api"}:
        return LargeModelMattingBackend(endpoint=model_endpoint, model=model_name)
    return NullMattingBackend()


def create_matting_registry(
    model_endpoint: str | None = None,
    model_name: str | None = None,
) -> MattingBackendRegistry:
    """创建抠图后端注册表，包含本地、大模型自动、人工和空后端。"""

    return MattingBackendRegistry(online_endpoint=model_endpoint, online_model=model_name)


def list_vision_model_adapters() -> list[dict[str, Any]]:
    """列出视觉模型/视觉插件适配说明。"""

    return [adapter.to_dict() for adapter in list_vision_adapters()]


def get_vision_model_adapter(adapter_key: str) -> Any:
    """按 key 获取单个视觉模型/插件适配说明。"""

    return get_vision_adapter(adapter_key)


def vision_model_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源汇总视觉模型/插件适配项。"""

    return vision_adapter_summary()


def probe_comfyui(base_url: str = "http://127.0.0.1:8188") -> dict[str, Any]:
    """探测 ComfyUI 服务、本地分割模型和可用远程抠图节点。"""

    return ComfyUIProbe(base_url=base_url).probe().to_dict()


def validate_comfy_workflow(workflow: dict[str, Any], base_url: str = "http://127.0.0.1:8188") -> list[str]:
    """校验提交给 ComfyUI 的 API 工作流节点结构。"""

    return ComfyUIProbe(base_url=base_url).validate_workflow(workflow)


def list_matting_backends() -> list[dict[str, Any]]:
    """列出双途径抠图后端能力说明。"""

    return create_matting_registry().profiles()


def inspect_matting(
    image_path: str | Path,
    spec: Any,
    backend_key: str = "null",
    base_url: str = "http://127.0.0.1:8188",
    allow_online: bool = True,
    allow_manual: bool = True,
    participation: str | None = None,
    model_endpoint: str | None = None,
    model_name: str | None = None,
) -> MattingResult:
    """按后端、参与方式或优先级探测抠图后端并生成风险报告。

    ``participation`` 支持 ``unattended``（无人工自动途径）和 ``attended``（有人工蒙版/修补途径）。
    大模型自动后端通过 ``model_endpoint`` / ``model_name`` 接入视觉模型接口。
    """

    if backend_key == "auto":
        preferred = None
    else:
        preferred = backend_key
    registry = MattingBackendRegistry(online_endpoint=model_endpoint, online_model=model_name)
    if backend_key == "comfyui":
        registry.register("comfyui", ComfyUIBackend(base_url=base_url, model_name=model_name), registry.profile("comfyui") or _default_comfyui_profile())
    if backend_key == "rembg":
        registry.register("rembg", RembgBackend(), registry.profile("rembg") or _default_rembg_profile())
    if backend_key in {"large_model", "online_api"}:
        registry.register(
            backend_key,
            LargeModelMattingBackend(endpoint=model_endpoint, model=model_name),
            registry.profile(backend_key) or _default_large_model_profile(),
        )
    return registry.inspect(
        image_path,
        spec,
        preferred=preferred,
        allow_online=allow_online,
        allow_manual=allow_manual,
        participation=participation,
    )


def _default_comfyui_profile() -> Any:
    from ..assets.art.matting_registry import MattingBackendProfile

    return MattingBackendProfile(
        key="comfyui",
        route="local",
        participation="unattended",
        label="本机 ComfyUI 自动抠图工作流",
        requires_local_model=True,
        network="local",
        maturity="interface-ready",
        notes="优先复用本机已安装的分割/背景移除模型。",
    )


def _default_rembg_profile() -> Any:
    from ..assets.art.matting_registry import MattingBackendProfile

    return MattingBackendProfile(
        key="rembg",
        route="local",
        participation="unattended",
        label="本地 rembg 自动小模型",
        requires_local_model=True,
        network="offline",
        maturity="interface-ready",
        notes="可选依赖；支持本地小模型，模型许可需单独核对。",
    )


def _default_large_model_profile() -> Any:
    from ..assets.art.matting_registry import MattingBackendProfile

    return MattingBackendProfile(
        key="large_model",
        route="large_model",
        participation="unattended",
        label="大模型自主抠图后端",
        requires_local_model=False,
        network="remote",
        maturity="interface-ready",
        notes="视觉模型自己判断主体并返回前景或蒙版；endpoint 未配置时返回不可达与复查标记。",
    )


def build_render_scene(engine: Any) -> RenderScene:
    """从引擎当前状态收集一帧渲染场景。

    经 `RenderLoop` 统一装配后端、同步角色状态并回写部件姿态，
    与长期运行的渲染循环走同一条后端链路。
    """

    loop = RenderLoop(engine, NullRenderer())
    return loop.render_current()


# ---------- 文生图 / 绘图后端 ----------

def create_generator_backend(
    backend_key: str = "null",
    base_url: str = "http://127.0.0.1:8188",
    checkpoint: str | None = None,
    endpoint: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    engine_endpoint: str | None = None,
    engine_kind: str = "generic",
    adapter: Any = None,
) -> ImageGeneratorBackend:
    """按 key 创建绘图后端；未知后端回退占位后端。

    支持 ``comfyui``（本机工作流）、``nano_banana``（在线 Gemini 图像模型）、
    ``procedural``（程序化/Web 渲染，经适配器对接外部引擎，未接入时降级占位）；
    其余或未接入时返回空后端。
    """

    if backend_key == "comfyui":
        return ComfyUIGeneratorBackend(base_url=base_url, checkpoint=checkpoint)
    if backend_key == "nano_banana":
        return NanoBananaGeneratorBackend(endpoint=endpoint, api_key=api_key, model=model or "gemini-2.5-flash-image")
    if backend_key == "procedural":
        return ProceduralGeneratorBackend(
            engine_endpoint=engine_endpoint,
            engine_kind=engine_kind,
            adapter=adapter,
        )
    return NullImageGeneratorBackend()


def generate_artwork(
    prompt: str,
    output_dir: str | Path,
    backend_key: str = "null",
    base_url: str = "http://127.0.0.1:8188",
    checkpoint: str | None = None,
    negative_prompt: str = "",
    width: int = 1024,
    height: int = 1536,
    steps: int = 25,
    cfg: float = 7.0,
    sampler: str = "euler",
    scheduler: str = "normal",
    seed: int | None = None,
    lora: str | None = None,
    lora_strength_model: float = 1.0,
    lora_strength_clip: float = 1.0,
    controlnet_name: str | None = None,
    controlnet_image: str | None = None,
    controlnet_strength: float = 1.0,
    controlnet_mode: str = "balanced",
    mask_image: str | None = None,
    inpaint_grow_mask: int = 4,
    upscale_model: str | None = None,
    upscale_scale: float = 2.0,
    reference_images: list[str] | tuple[str, ...] = (),
    image_strength: float = 0.7,
    vae_name: str | None = None,
    ipadapter_refs: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    ipadapter_model: str | None = None,
    clip_vision: str | None = None,
    hires_enabled: bool = False,
    hires_steps: int = 20,
    hires_denoise: float = 0.5,
    hires_scale_by: float = 1.5,
    hires_method: str = "nearest-exact",
    endpoint: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    frame_spec: Any = None,
    views: list[str] | tuple[str, ...] | None = None,
    engine_endpoint: str | None = None,
    engine_kind: str = "generic",
    adapter: Any = None,
) -> GenerateResult:
    """调用绘图后端生成一张素材并落到 output_dir。

    ``reference_images`` 为本地参考图路径列表（图生图/角色一致性）；``image_strength``
    为参考图重绘强度（denoise，0~1）。可选接入 LoRA、ControlNet 控制条件、Inpaint
    局部重绘蒙版与放大模型；后端不可用或未接入时返回 `success=False` 与明确警告。

    ``procedural`` 后端经适配器对接外部程序化/Web 引擎；``frame_spec`` 为帧规格
    （FrameSpec 或其字典），``views`` 为目标通道视图，``engine_endpoint``/``adapter``
    用于定位引擎；未接入时降级占位，不伪造出图。
    """

    request = GenerateRequest(
        prompt=prompt,
        negative_prompt=negative_prompt,
        seed=seed,
        width=width,
        height=height,
        steps=steps,
        cfg=cfg,
        sampler=sampler,
        scheduler=scheduler,
        checkpoint=checkpoint,
        lora=lora,
        lora_strength_model=lora_strength_model,
        lora_strength_clip=lora_strength_clip,
        controlnet_name=controlnet_name,
        controlnet_image=controlnet_image,
        controlnet_strength=controlnet_strength,
        controlnet_mode=controlnet_mode,
        mask_image=mask_image,
        inpaint_grow_mask=inpaint_grow_mask,
        upscale_model=upscale_model,
        upscale_scale=upscale_scale,
        reference_images=tuple(reference_images),
        image_strength=image_strength,
        vae_name=vae_name,
        ipadapter_refs=tuple(ipadapter_refs),
        ipadapter_model=ipadapter_model,
        clip_vision=clip_vision,
        hires_enabled=hires_enabled,
        hires_steps=hires_steps,
        hires_denoise=hires_denoise,
        hires_scale_by=hires_scale_by,
        hires_method=hires_method,
        meta={
            "frame_spec": frame_spec,
            "views": list(views) if views else None,
        },
    )
    backend = create_generator_backend(
        backend_key,
        base_url=base_url,
        checkpoint=checkpoint,
        endpoint=endpoint,
        api_key=api_key,
        model=model,
        engine_endpoint=engine_endpoint,
        engine_kind=engine_kind,
        adapter=adapter,
    )
    return backend.generate(request, output_dir)


def generator_backend_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源类型汇总可用绘图后端画像（本机 / 在线 / 空后端）。"""

    nano = get_nano_banana_profile().to_dict()
    nano["backend_key"] = nano["adapter_key"]
    profiles = [
        {
            "backend_key": "comfyui",
            "display_name": "本机 ComfyUI 工作流",
            "source_type": "local_service",
            "capability": "本机扩散模型采样出图，支持 checkpoint/LoRA、独立 VAE 覆盖、txt2img 与参考图 img2img（denoise 强度可调），可选 IPAdapter 角色/服装/质感视觉参考、ControlNet 控制条件、Inpaint 蒙版局部重绘、Hires 二段细化与模型放大",
            "runtime_requirement": "本机 ComfyUI 在线，采样/编码/解码/保存节点齐全；IPAdapter 需装 IPAdapter_plus 节点包并放好 ipadapter 与 clip_vision 权重",
            "maturity": "interface-ready",
            "notes": "优先使用本机后端；服务不可用时回退在线或空后端。可选节点缺模型/缺节点时由服务端报错，工具库不随包携带权重。",
        },
        nano,
        {
            "backend_key": "procedural",
            "display_name": "程序化 / Web 后端契约（占位，未接引擎）",
            "source_type": "procedural_engine",
            "capability": "契约占位：经适配器对接外部程序化/Web 引擎（如像素游戏/动画/角色表引擎）后，按帧规格与通道视图渲染；当前未接入可运行引擎，不产出图片。实时光照、多 pass 通道、分层视差等由引擎侧完成",
            "runtime_requirement": "需先注入引擎适配器或配置程序化引擎端点；当前未对接，浏览器/渲染环境按引擎要求具备",
            "maturity": "contract-ready",
            "notes": "本工具库不内置 WebGL2 引擎；未接入时降级占位，不伪装出图。跨进程引擎对接为后续集成项。",
        },
        {
            "backend_key": "null",
            "display_name": "空后端（占位）",
            "source_type": "placeholder",
            "capability": "不采样，只返回未生成结果与警告",
            "runtime_requirement": "无外部依赖",
            "maturity": "placeholder",
            "notes": "未接入真实绘图后端时使用；不要用占位图冒充成品素材。",
        },
    ]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for profile in profiles:
        grouped.setdefault(profile["source_type"], []).append(profile)
    return grouped


def probe_comfyui_generator(base_url: str = "http://127.0.0.1:8188") -> dict[str, Any]:
    """探测 ComfyUI 服务与文生图所需采样/解码节点是否可用。"""

    probe = ComfyUIProbe(base_url=base_url)
    capability = probe.probe().to_dict()
    workflow = probe.build_txt2img_workflow({"prompt": "probe"})
    capability["txt2img_workflow_errors"] = probe.validate_txt2img_workflow(workflow)
    return capability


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


def create_render_loop(engine: Any, renderer: Renderer | None = None) -> RenderLoop:
    """创建渲染调度器；未传渲染器时使用 NullRenderer。"""

    return RenderLoop(engine, renderer or NullRenderer())
