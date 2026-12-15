"""统一工具目录。

这个目录不是简单罗列命令，而是把现有 Python 工具、CLI 子命令、共享数据模型和调用链路
整理成机器可读索引。上层 AI、CLI 或外部服务可以先查目录，再选择同一个工具完成读取、校验、
分析、资源汇总、场景排版或导出。

分组原则：
- story: 剧情脚本读取、校验、结构分析、概览；
- assets: 资源包读取、资源描述、美术规格、素材探测；
- rig: 角色绑定工程加载、校验、部件/动作数据、姿态求值与动作播放；
- render: 引擎状态到渲染场景的适配、部件分层绘制、CG/选项/镜头、渲染后端适配表；
- adapter: 小说/资料解析、大纲、剧情改编与导出；
- ui: 菜单、选项、设置、输入事件等界面状态。

同一组内的工具共享相同输入/输出模型，避免每个 CLI 命令各自实现一套排版规则。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# 形如 StoryScript / ResourceBundle / Path 的类型型端口（首字母大写、无下划线）。
_TYPE_PORT_RE = re.compile(r"^[A-Z][A-Za-z0-9]*$")


# 工具依赖级别：
# - ``pure-data``：只吃纯数据结构/本地文件，零引擎、零外部后端进程，可直接拿来用；
# - ``needs-engine``：需要运行中的引擎实例装配出帧场景；
# - ``needs-backend``：需要外部后端进程/服务（本机 ComfyUI、在线模型、抠图后端）。
VALID_DEPENDENCY_LEVELS = {"pure-data", "needs-engine", "needs-backend"}

# 需要运行中引擎实例才能装配帧场景的工具。
_ENGINE_TOOLS = {"render.build_scene", "render.create_loop"}
# 需要外部后端进程/服务（本机 ComfyUI、在线模型、抠图后端）的工具。
_BACKEND_TOOLS = {
    "assets.matting",
    "assets.rembg_backend",
    "assets.large_model_matting",
    "assets.comfy_probe",
    "assets.generate",
    "assets.nano_banana",
    "assets.comfy_generator_probe",
}


def _infer_dependency(tool_id: str, group: str) -> str:
    """按工具 ID 与分组推断依赖级别；可被显式 ``dependency`` 覆盖。"""

    if tool_id in _ENGINE_TOOLS:
        return "needs-engine"
    if tool_id in _BACKEND_TOOLS:
        return "needs-backend"
    return "pure-data"


@dataclass(frozen=True)
class PortSpec:
    """单个入参或出参端口的结构化描述。

    kind:
    - ``param``：普通参数（路径、开关、强度、端点等）；
    - ``type``：入参接收的脚本/资源/绑定工程等领域对象；
    - ``result``：出参产出的领域对象或报告。
    """

    name: str
    kind: str = "param"
    optional: bool = False
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "optional": self.optional,
            "description": self.description,
        }


def _parse_port(text: str, default_kind: str) -> PortSpec:
    """把目录条目里的字符串端口规范化为 PortSpec。

    结尾 ``?`` 表示可选；`` | None`` 后缀只是可空修饰，不进端口名。
    """

    raw = text.strip()
    optional = raw.endswith("?")
    name = raw[:-1].strip() if optional else raw
    name = name.replace(" | None", "").strip()
    if default_kind == "result":
        kind = "result"
    elif _TYPE_PORT_RE.match(name):
        kind = "type"
    else:
        kind = "param"
    return PortSpec(name=name, kind=kind, optional=optional)


@dataclass(frozen=True)
class ToolEntry:
    """单个可调用工具的目录条目。

    ``callable`` 为外部注册时可挂的实际函数对象（可选，不进序列化）；
    ``tags`` 为能力标签，便于上层按关键词检索组装。
    """

    tool_id: str
    group: str
    label: str
    python_call: str
    cli_command: str | None
    inputs: list[PortSpec]
    outputs: list[PortSpec]
    shared_pipeline: str
    description: str
    side_effect: bool = False
    status: str = "ready"
    dependency: str = ""
    tags: tuple[str, ...] = ()
    callable: Any = None

    def __post_init__(self) -> None:
        inputs = [p if isinstance(p, PortSpec) else _parse_port(p, "param") for p in self.inputs]
        outputs = [p if isinstance(p, PortSpec) else _parse_port(p, "result") for p in self.outputs]
        object.__setattr__(self, "inputs", inputs)
        object.__setattr__(self, "outputs", outputs)
        dependency = self.dependency or _infer_dependency(self.tool_id, self.group)
        if dependency not in VALID_DEPENDENCY_LEVELS:
            raise ValueError(f"非法依赖级别: {dependency!r}")
        object.__setattr__(self, "dependency", dependency)
        object.__setattr__(self, "tags", tuple(self.tags))

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_id": self.tool_id,
            "group": self.group,
            "label": self.label,
            "python_call": self.python_call,
            "cli_command": self.cli_command,
            "inputs": [p.to_dict() for p in self.inputs],
            "outputs": [p.to_dict() for p in self.outputs],
            "shared_pipeline": self.shared_pipeline,
            "description": self.description,
            "side_effect": self.side_effect,
            "status": self.status,
            "dependency": self.dependency,
            "tags": list(self.tags),
        }


def _tool_entries() -> list[ToolEntry]:
    return [
        ToolEntry(
            tool_id="story.load",
            group="story",
            label="加载剧情脚本",
            python_call="load_script(path)",
            cli_command=None,
            inputs=["story_json_path"],
            outputs=["StoryScript"],
            shared_pipeline="script-pipeline",
            description="读取剧情 JSON，供校验、分析、概览和资源收集复用同一脚本对象。",
        ),
        ToolEntry(
            tool_id="story.validate",
            group="story",
            label="校验剧情脚本",
            python_call="validate_script(script)",
            cli_command="validate",
            inputs=["StoryScript"],
            outputs=["ValidationReport"],
            shared_pipeline="script-pipeline",
            description="检查节点 ID、跳转目标、选项结构、条件字段和未初始化变量警告。",
        ),
        ToolEntry(
            tool_id="story.analyze",
            group="story",
            label="分析剧情结构",
            python_call="analyze_script(script, start_node=None)",
            cli_command="analyze",
            inputs=["StoryScript", "start_node?"],
            outputs=["ScriptAnalysis"],
            shared_pipeline="script-pipeline",
            description="汇总结局节点、死节点、不可达节点和邻接关系。",
        ),
        ToolEntry(
            tool_id="story.overview",
            group="story",
            label="生成脚本概览",
            python_call="overview_script(script, start_node=None)",
            cli_command="overview",
            inputs=["StoryScript", "start_node?"],
            outputs=["ScriptOverview"],
            shared_pipeline="script-pipeline",
            description="汇总节点、结局、变量、条件和资源引用，供 AI 接入前检查。",
        ),
        ToolEntry(
            tool_id="story.condition_report",
            group="story",
            label="条件静态规则报告",
            python_call="analyze_conditions(script)",
            cli_command="conditions",
            inputs=["StoryScript"],
            outputs=["ConditionReport"],
            shared_pipeline="script-pipeline",
            description="汇总条件类型、变量引用、恒真/恒假、不可能比较和路线/章节/道具/线索/成就等语义条件。",
        ),
        ToolEntry(
            tool_id="story.variable_report",
            group="story",
            label="变量读写与条件报告",
            python_call="analyze_variable_usage(script)",
            cli_command="variables",
            inputs=["StoryScript"],
            outputs=["VariableReport"],
            shared_pipeline="script-pipeline",
            description="扫描变量初始化、条件读取、文本插值、只写未读和未初始化读取，输出每个变量涉及的节点。",
        ),
        ToolEntry(
            tool_id="story.collect_resources",
            group="story",
            label="收集脚本资源引用",
            python_call="collect_script_resources(script)",
            cli_command="resources",
            inputs=["StoryScript"],
            outputs=["ScriptResourceReport"],
            shared_pipeline="script-pipeline",
            description="收集剧本引用的背景、CG、角色、UI 和音频，与素材探测串联。",
        ),
        ToolEntry(
            tool_id="story.resource_consistency",
            group="story",
            label="脚本与资源包一致性检查",
            python_call="check_resource_consistency(script, resources, include_unused=True)",
            cli_command="consistency",
            inputs=["StoryScript", "ResourceBundle", "include_unused?"],
            outputs=["ResourceConsistencyReport"],
            shared_pipeline="script-pipeline",
            description="交叉检查脚本引用、Manifest 登记项和本地素材文件，区分未登记、未使用、文件缺失、扩展名不支持和图片无效。",
        ),
        ToolEntry(
            tool_id="story.review_script",
            group="story",
            label="一条龙静态评审脚本",
            python_call="review_script(path, start_node=None, resources_path=None, include_unused=True)",
            cli_command=None,
            inputs=["story_json_path", "start_node?", "resources_path?", "include_unused?"],
            outputs=["dict"],
            shared_pipeline="script-pipeline",
            description="现成配套组合：加载、校验、结构分析、概览、条件/变量/资源报告一次跑完；可选接入资源包做一致性检查。",
            tags=("pipeline", "review"),
        ),
        ToolEntry(
            tool_id="assets.resource_load",
            group="assets",
            label="加载资源包",
            python_call="load_resources(path)",
            cli_command=None,
            inputs=["manifest_json_path"],
            outputs=["ResourceBundle"],
            shared_pipeline="asset-pipeline",
            description="读取 Manifest 中的角色、背景、CG、UI、音频登记项，供描述、规格和探测复用。",
        ),
        ToolEntry(
            tool_id="assets.describe",
            group="assets",
            label="描述资源包",
            python_call="describe_resources(bundle)",
            cli_command="describe",
            inputs=["ResourceBundle"],
            outputs=["dict"],
            shared_pipeline="asset-pipeline",
            description="列出资源包内登记的角色、背景、CG、UI 和音频 ID。",
        ),
        ToolEntry(
            tool_id="assets.art_specs",
            group="assets",
            label="导出美术规格",
            python_call="export_art_specs(bundle)",
            cli_command="specs",
            inputs=["ResourceBundle"],
            outputs=["dict"],
            shared_pipeline="asset-pipeline",
            description="导出角色差分、服装、绑定路径、背景遮罩和音频音量等规格。",
        ),
        ToolEntry(
            tool_id="assets.probe",
            group="assets",
            label="探测本地素材",
            python_call="probe_resources(bundle)",
            cli_command="probe",
            inputs=["ResourceBundle"],
            outputs=["AssetProbeReport"],
            shared_pipeline="asset-pipeline",
            description="检查图片/音频路径是否存在、扩展名是否支持、PNG 头是否合法。",
        ),
        ToolEntry(
            tool_id="assets.review_resources",
            group="assets",
            label="一条龙评审资源包",
            python_call="review_resources(manifest_path)",
            cli_command=None,
            inputs=["manifest_json_path"],
            outputs=["dict"],
            shared_pipeline="asset-pipeline",
            description="现成配套组合：加载资源包、登记描述、美术规格、本地素材探测一次跑完。",
            tags=("pipeline", "review"),
        ),
        ToolEntry(
            tool_id="assets.cg",
            group="assets",
            label="剧情 CG 登记与插入",
            python_call="describe_resources(bundle)",
            cli_command=None,
            inputs=["StoryScript", "ResourceBundle"],
            outputs=["Frame", "RenderCG", "ScriptResourceReport"],
            shared_pipeline="asset-pipeline",
            description="节点可通过 cg 与 cg_state 指定整幅剧情插画；资源包登记 CG 路径、图层、缩放与可见性，渲染适配器输出独立 CG 图层。",
        ),
        ToolEntry(
            tool_id="assets.matting",
            group="assets",
            label="按参与方式选择抠图后端",
            python_call="inspect_matting(image_path, spec, backend_key='auto', base_url='http://127.0.0.1:8188', allow_online=True, allow_manual=True, participation=None)",
            cli_command="matting",
            inputs=["image_path", "CharacterArtSpec", "backend_key?", "base_url?", "allow_online?", "allow_manual?", "participation?"],
            outputs=["MattingResult"],
            shared_pipeline="asset-pipeline",
            description="自动无人工途径含 ComfyUI、rembg、在线 API；人工途径含蒙版导入与局部修补。不可用时记录降级路径和复查报告。",
        ),
        ToolEntry(
            tool_id="assets.rembg_backend",
            group="assets",
            label="本地 rembg 小模型后端",
            python_call="create_matting_backend('rembg')",
            cli_command="matting --backend rembg",
            inputs=["image_path", "CharacterArtSpec", "model_name?"],
            outputs=["MattingResult"],
            shared_pipeline="asset-pipeline",
            description="可选依赖的本地小模型后端；未安装时返回明确提示并纳入降级，不伪装成已完成抠图。",
        ),
        ToolEntry(
            tool_id="assets.large_model_matting",
            group="assets",
            label="大模型自主抠图后端",
            python_call="create_matting_backend('large_model', model_endpoint=endpoint, model_name=model)",
            cli_command="matting --backend large_model",
            inputs=["image_path", "CharacterArtSpec", "model_endpoint?", "model_name?"],
            outputs=["MattingResult"],
            shared_pipeline="asset-pipeline",
            description="视觉模型自己判断主体并返回前景或蒙版；接口未配置时返回不可达与复查标记，真实请求由具体实现补齐。",
        ),
        ToolEntry(
            tool_id="assets.vision_adapters",
            group="assets",
            label="视觉模型/插件适配与下载指引",
            python_call="list_vision_adapters()",
            cli_command="vision",
            inputs=["adapter_key?"],
            outputs=["list[dict]"],
            shared_pipeline="asset-pipeline",
            description="区分原生视觉模型、ComfyUI 插件、本地 ONNX 模型、远程 API 和人工蒙版途径；记录安装目录、下载来源和风险边界。",
        ),
        ToolEntry(
            tool_id="assets.comfy_probe",
            group="assets",
            label="探测 ComfyUI 抠图能力",
            python_call="probe_comfyui(base_url='http://127.0.0.1:8188')",
            cli_command="comfy",
            inputs=["base_url?"],
            outputs=["dict"],
            shared_pipeline="asset-pipeline",
            description="查询 ComfyUI 版本、本地背景移除模型、本地/远程抠图节点和缺失模型警告。",
        ),
        ToolEntry(
            tool_id="assets.comfy_workflow_check",
            group="assets",
            label="校验 ComfyUI 抠图工作流",
            python_call="validate_comfy_workflow(workflow, base_url='http://127.0.0.1:8188')",
            cli_command=None,
            inputs=["workflow", "base_url?"],
            outputs=["list[str]"],
            shared_pipeline="asset-pipeline",
            description="检查 API 工作流是否包含本地模型加载与背景移除节点，返回缺失节点错误。",
        ),
        ToolEntry(
            tool_id="assets.generate",
            group="assets",
            label="调用绘图后端生成素材",
            python_call="generate_artwork(prompt, output_dir, backend_key='null', base_url='http://127.0.0.1:8188', checkpoint=None, negative_prompt='', width=1024, height=1536, steps=25, cfg=7.0, sampler='euler', scheduler='normal', seed=None, lora=None, lora_strength_model=1.0, lora_strength_clip=1.0, controlnet_name=None, controlnet_image=None, controlnet_strength=1.0, controlnet_mode='balanced', mask_image=None, inpaint_grow_mask=4, upscale_model=None, upscale_scale=2.0, reference_images=(), image_strength=0.7, endpoint=None, api_key=None, model=None, frame_spec=None, views=None, engine_endpoint=None, engine_kind='generic', adapter=None)",
            cli_command="generate",
            inputs=["prompt", "output_dir", "backend_key?", "checkpoint?", "negative_prompt?", "width?", "height?", "steps?", "cfg?", "sampler?", "scheduler?", "seed?", "lora?", "lora_strength_model?", "lora_strength_clip?", "controlnet_name?", "controlnet_image?", "controlnet_strength?", "controlnet_mode?", "mask_image?", "inpaint_grow_mask?", "upscale_model?", "upscale_scale?", "reference_images?", "image_strength?", "endpoint?", "api_key?", "model?", "frame_spec?", "views?", "engine_endpoint?", "engine_kind?", "adapter?"],
            outputs=["GenerateResult"],
            shared_pipeline="asset-pipeline",
            description="从文生图/图生图请求到落盘图片；backend_key 可选 comfyui（本机工作流）/ nano_banana（在线 Gemini 图像模型）/ procedural（程序化/Web 后端契约，未接引擎占位：经适配器对接外部引擎后才按帧规格与通道视图渲染，当前不产出图片；frame_spec 传帧规格、views 传目标通道视图）/ null（空后端）。reference_images 传本地参考图路径列表做角色一致性，image_strength 为 denoise 重绘强度（0~1）。ComfyUI 侧可选接入 LoRA（lora + 双强度）、ControlNet（控制模型 + 控制参考图 + 强度/模式）、Inpaint（mask_image 蒙版 + 膨胀像素）、Upscale（放大模型 + 倍数）；在线后端暂不透传这些节点参数。需要立绘、差分、背景、CG、皮套部件图时必须走绘图后端出真实 PNG 并落盘，不要用文字描述或纯色占位代替；后端不可用或未接入时返回失败与警告，不伪装成已出图。",
            side_effect=True,
        ),
        ToolEntry(
            tool_id="assets.nano_banana",
            group="assets",
            label="调用 Nano Banana 在线模型出图",
            python_call="generate_artwork(prompt, output_dir, backend_key='nano_banana', endpoint=None, api_key=None, model=None, negative_prompt='', width=1024, height=1536, seed=None, reference_images=(), image_strength=0.7)",
            cli_command="generate --backend nano_banana",
            inputs=["prompt", "output_dir", "endpoint?", "api_key?", "model?", "negative_prompt?", "width?", "height?", "seed?", "reference_images?", "image_strength?"],
            outputs=["GenerateResult"],
            shared_pipeline="asset-pipeline",
            description=(
                "在线图像生成途径（Nano Banana / Gemini Flash Image），支持携带参考图做多模态图生图/角色一致性。调用契约："
                "①何时用：本机 ComfyUI 不可用、需要立绘/表情差分/服装差分/背景/CG/部件位图，或要按参考图保持角色一致时，用本后端出图并把 PNG 落到 output_dir；"
                "②提示词：写清角色外貌、发型、服装、表情、视角、画风、画幅，负向词单列；差分图层须与脸底一致；参考图经 reference_images 传本地路径；"
                "③凭证：只从环境变量 NANO_BANANA_API_KEY（或 GEMINI_API_KEY）或显式 api_key 读取，不写进代码/清单/日志；"
                "④产物：返回 GenerateResult，output_path 为落盘 PNG；缺凭证、服务不可达、参考图缺失或返回空图时 success=False 并给警告，不生成占位图；"
                "⑤授权：素材外传前核对授权与服务条款，角色形象/服装/版权人工复查；"
                "⑥边界：LoRA/ControlNet/Inpaint/Upscale 节点链仅 ComfyUI 本机后端支持，在线后端不透传这些参数。"
            ),
            side_effect=True,
        ),
        ToolEntry(
            tool_id="assets.generator_backends",
            group="assets",
            label="列出绘图后端途径",
            python_call="generator_backend_summary()",
            cli_command="generator-backends",
            inputs=[],
            outputs=["dict[str, list[dict]]"],
            shared_pipeline="asset-pipeline",
            description="列出本机 ComfyUI、Nano Banana 在线模型和空后端的能力、运行要求、成熟度与风险，供编排模型按环境选择绘图后端。",
        ),
        ToolEntry(
            tool_id="assets.comfy_generator_probe",
            group="assets",
            label="探测 ComfyUI 文生图节点",
            python_call="probe_comfyui_generator(base_url='http://127.0.0.1:8188')",
            cli_command="comfy-gen",
            inputs=["base_url?"],
            outputs=["dict"],
            shared_pipeline="asset-pipeline",
            description="查询 ComfyUI 服务可达性、版本以及文生图/图生图采样、加载、编码、解码与保存节点是否齐全。",
        ),
        ToolEntry(
            tool_id="assets.matting_backends",
            group="assets",
            label="列出抠图后端途径",
            python_call="list_matting_backends()",
            cli_command="matting --backend ...",
            inputs=[],
            outputs=["list[dict]"],
            shared_pipeline="asset-pipeline",
            description="列出 ComfyUI 本地工作流、rembg 本地小模型、在线/大模型辅助、人工蒙版和空后端的能力、网络要求和成熟度。",
        ),
        ToolEntry(
            tool_id="rig.load",
            group="rig",
            label="加载绑定工程",
            python_call="load_rig_project(path)",
            cli_command=None,
            inputs=["rig_json_path"],
            outputs=["CharacterRig"],
            shared_pipeline="rig-pipeline",
            description="读取角色部件、网格、面部动作和动作片段。",
        ),
        ToolEntry(
            tool_id="rig.validate",
            group="rig",
            label="校验绑定工程",
            python_call="validate_rig_project(rig)",
            cli_command="rig",
            inputs=["CharacterRig"],
            outputs=["list[str]"],
            shared_pipeline="rig-pipeline",
            description="检查部件父子关系、重复 ID、透明度、网格绑定、关联差分层、归一化包围盒和关键帧面部参数。",
        ),
        ToolEntry(
            tool_id="rig.extract",
            group="rig",
            label="离线提取部件清单",
            python_call="extract_rig_project(config, source_dir, output_dir)",
            cli_command="rig-extract",
            inputs=["extract_config", "source_dir", "output_dir"],
            outputs=["CharacterRig"],
            shared_pipeline="rig-pipeline",
            description="绿幕去背去溢色、差分特征提取、紧裁剪归一化与清单导出；阈值按规格传入，不写死角色专属规则。",
            side_effect=True,
        ),
        ToolEntry(
            tool_id="rig.build_reference",
            group="rig",
            label="参考工程 25 部件流水线",
            python_call="build_reference_rig_project(config, source_dir, output_dir)",
            cli_command="rig-build-reference",
            inputs=["reference_config", "source_dir", "output_dir"],
            outputs=["CharacterRig"],
            shared_pipeline="rig-pipeline",
            description="对照参考仓库把分层绿幕 sheet 切成 25 部件（眼四层/超采样嘴型/呆毛/双耳），计算锚点与腮红 UV，产出接触表与状态重组图；解剖盒与颜色规则集中在配置。",
            side_effect=True,
        ),
        ToolEntry(
            tool_id="render.build_scene",
            group="render",
            label="构建渲染场景",
            python_call="build_render_scene(engine)",
            cli_command=None,
            inputs=["GalGameEngine"],
            outputs=["RenderScene"],
            shared_pipeline="render-pipeline",
            description="把引擎当前状态整理成背景、角色、对话框、镜头、特效和音频场景。",
        ),
        ToolEntry(
            tool_id="render.create_loop",
            group="render",
            label="创建渲染调度器",
            python_call="create_render_loop(engine, renderer=None)",
            cli_command=None,
            inputs=["GalGameEngine", "Renderer?"],
            outputs=["RenderLoop"],
            shared_pipeline="render-pipeline",
            description="创建只负责调度的渲染循环；未传渲染器时使用 NullRenderer。",
        ),
        ToolEntry(
            tool_id="render.backends",
            group="render",
            label="列出角色后端",
            python_call="list_render_backends()",
            cli_command="backends",
            inputs=[],
            outputs=["list[BackendProfile]"],
            shared_pipeline="render-pipeline",
            description="列出静态、Live2D、VTS、Spine、DragonBones、RuiC、序列帧后端适配说明。",
        ),
        ToolEntry(
            tool_id="render.backend_detail",
            group="render",
            label="查询单个后端",
            python_call="get_render_backend(backend_key)",
            cli_command=None,
            inputs=["backend_key"],
            outputs=["BackendProfile | None"],
            shared_pipeline="render-pipeline",
            description="按 key 查询后端成熟度、依赖、渲染要求、适用场景和风险。",
        ),
        ToolEntry(
            tool_id="render.backend_summary",
            group="render",
            label="后端分类汇总",
            python_call="render_backend_summary()",
            cli_command="backends --format json",
            inputs=[],
            outputs=["dict[str, list]"],
            shared_pipeline="render-pipeline",
            description="按类别汇总后端适配项，供 CLI 或上层服务选择。",
        ),
        ToolEntry(
            tool_id="adapter.parse_text",
            group="adapter",
            label="解析小说文本",
            python_call="parse_novel_text(text, title='未命名小说')",
            cli_command=None,
            inputs=["text"],
            outputs=["SourceDocument"],
            shared_pipeline="adapter-pipeline",
            description="把纯文本章节拆成资料文档，供大纲和改编复用。",
        ),
        ToolEntry(
            tool_id="adapter.parse_file",
            group="adapter",
            label="解析小说文件",
            python_call="parse_novel_file(path)",
            cli_command=None,
            inputs=["novel_text_path"],
            outputs=["SourceDocument"],
            shared_pipeline="adapter-pipeline",
            description="读取小说文件并切分章节、角色、场景和情节点。",
        ),
        ToolEntry(
            tool_id="adapter.adapt",
            group="adapter",
            label="改编为剧情脚本",
            python_call="adapt_novel(document)",
            cli_command=None,
            inputs=["SourceDocument"],
            outputs=["AdaptResult"],
            shared_pipeline="adapter-pipeline",
            description="生成 StoryScript、素材需求卡、角色简报和占位问答题。",
        ),
        ToolEntry(
            tool_id="adapter.export_script",
            group="adapter",
            label="导出改编脚本",
            python_call="export_adapted_script(result, path)",
            cli_command=None,
            inputs=["AdaptResult", "export_json_path"],
            outputs=["Path"],
            shared_pipeline="adapter-pipeline",
            description="把改编结果序列化为可被引擎加载的 JSON。",
            side_effect=True,
        ),
        ToolEntry(
            tool_id="adapter.adapt_novel_to_script",
            group="adapter",
            label="一条龙改编小说为脚本",
            python_call="adapt_novel_to_script(text=None, file_path=None, title='未命名小说', output_path=None)",
            cli_command=None,
            inputs=["text?", "novel_text_path?", "title?", "export_json_path?"],
            outputs=["dict"],
            shared_pipeline="adapter-pipeline",
            description="现成配套组合：解析小说、生成大纲与改编脚本，可选导出 JSON；文本与文件二选一。",
            tags=("pipeline", "adapt"),
        ),
    ]


# 外部注册的工具条目：第三方可把自写函数登记进机器可读目录，与内置条目合并查询。
_EXTRA_ENTRIES: list[ToolEntry] = []


def register_tool(entry: ToolEntry) -> ToolEntry:
    """登记一个外部工具条目；同 ``tool_id`` 覆盖此前的外部条目。"""

    for index, existing in enumerate(_EXTRA_ENTRIES):
        if existing.tool_id == entry.tool_id:
            _EXTRA_ENTRIES[index] = entry
            return entry
    _EXTRA_ENTRIES.append(entry)
    return entry


def register_tools(entries: list[ToolEntry]) -> None:
    """批量登记外部工具条目。"""

    for entry in entries:
        register_tool(entry)


def clear_registered_tools() -> None:
    """清空外部注册条目（测试与隔离场景使用）。"""

    _EXTRA_ENTRIES.clear()


def _all_entries() -> list[ToolEntry]:
    """内置条目与外部注册条目的合并列表（内置在前，外部在后）。"""

    return [*_tool_entries(), *_EXTRA_ENTRIES]


def _type_names(ports: list[PortSpec]) -> list[str]:
    return [p.name for p in ports if p.kind == "type"]


def _result_names(ports: list[PortSpec]) -> list[str]:
    return [p.name for p in ports if p.kind == "result"]


def tool_catalog() -> dict[str, Any]:
    """返回完整工具目录（内置 + 外部注册）。"""

    entries = [entry.to_dict() for entry in _all_entries()]
    groups: dict[str, list[str]] = {}
    pipelines: dict[str, list[str]] = {}
    cli_map: dict[str, str] = {}

    for entry in entries:
        groups.setdefault(entry["group"], []).append(entry["tool_id"])
        pipelines.setdefault(entry["shared_pipeline"], []).append(entry["tool_id"])
        if entry["cli_command"]:
            for command in entry["cli_command"].split("|"):
                cli_map[command.strip()] = entry["tool_id"]

    return {
        "library": "galgame-toolkit",
        "version": "0.6.0",
        "groups": groups,
        "shared_pipelines": pipelines,
        "cli_map": cli_map,
        "tools": entries,
    }


def list_tools(group: str | None = None, dependency: str | None = None) -> list[dict[str, Any]]:
    """按分组与依赖级别列出工具条目。"""

    entries = _all_entries()
    if group is not None:
        entries = [entry for entry in entries if entry.group == group]
    if dependency is not None:
        entries = [entry for entry in entries if entry.dependency == dependency]
    return [entry.to_dict() for entry in entries]


def get_tool(tool_id: str) -> ToolEntry | None:
    """按工具 ID 查询条目（内置优先，其次外部注册）。"""

    for entry in _all_entries():
        if entry.tool_id == tool_id:
            return entry
    return None


def shared_pipeline(tool_id: str) -> str | None:
    """返回工具所属共享流水线。"""

    entry = get_tool(tool_id)
    return entry.shared_pipeline if entry else None


def find_tools_by_input(type_name: str) -> list[ToolEntry]:
    """找出接收某类型领域对象作为入参的工具（接线：上游产物可喂给它们）。"""

    return [entry for entry in _all_entries() if type_name in _type_names(entry.inputs)]


def find_tools_by_output(type_name: str) -> list[ToolEntry]:
    """找出产出某类型结果对象的工具（接线：要得到该产物可选这些工具）。"""

    return [entry for entry in _all_entries() if type_name in _result_names(entry.outputs)]


def tools_by_tag(tag: str) -> list[ToolEntry]:
    """按能力标签检索工具。"""

    return [entry for entry in _all_entries() if tag in entry.tags]


def find_successors(tool_id: str) -> list[ToolEntry]:
    """找出可接在该工具之后的下游工具：下游类型入参能匹配该工具任一结果类型。"""

    source = get_tool(tool_id)
    if source is None:
        return []
    produced = set(_result_names(source.outputs))
    successors: list[ToolEntry] = []
    for entry in _all_entries():
        if entry.tool_id == tool_id:
            continue
        if produced & set(_type_names(entry.inputs)):
            successors.append(entry)
    return successors
