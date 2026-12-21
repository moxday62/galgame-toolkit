# Galgame Python 工具库

一个面向 AI 剧情生成与视觉小说开发的 Python 函数库，覆盖剧情节点、分支选项、变量好感度、条件标签、存档回滚、对话回顾、资源注册、演出指令、设置项、插件扩展、基础输入交互和素材探测。当前版本：`0.15.51`。

> ## ⚠️ 实验原型 · 未经过严谨测试（请先阅读）
>
> 本仓库目前是**早期原型 / 接口框架**，**尚未经过严谨的工程测试**，**完整创作—出图—绑定—演出工作流程尚未闭环**，请勿在未自行验证的前提下直接用于正式项目或商业发布。
>
> - **测试覆盖有限**：内置测试主要覆盖逻辑层、数据模型、工作流构造与接口透传；绘图、抠图、骨骼绑定、实时渲染等链路多为**离线/桩实现**，尚未在真实模型与素材上完成端到端验收。
> - **工作流未闭环**：从 AI 生成立绘、分层拆件、部件补全、骨骼绑定到实时演出的完整流水线，仍有多处缺口与降级路径，部分能力只在代码/目录契约层面就绪。
> - **素材与模型不随仓库分发**：本仓库不携带任何 checkpoint、LoRA、ControlNet、放大模型、立绘、背景、CG、音频或第三方拆件；外部使用者需自行准备素材并核对授权。
> - **凭证不落盘**：在线后端凭证只从环境变量或显式参数读取，不写入代码、清单、日志或产物元数据。
> - **使用风险自担**：本项目按"现状"提供，不提供任何明示或默示担保；因使用本仓库导致的任何直接或间接损失，由使用者自行承担。
>
> 详细已落地能力与仍未接入的部分，见下文"当前边界"与"还没接的部分"。

## 目录

```text
galgame_toolkit/
├── common/             # 配置、统一异常、插件基类
├── core/               # 状态、脚本、路由、对话、表达式、历史、回滚、变量字典
├── assets/             # 立绘、背景、特效、音频、资源注册表、Manifest、美术管线、本地素材探测
│   ├── registry/
│   ├── art/
│   └── probe.py        # 素材存在性/扩展名/PNG 头探测与最小 PNG 测试图生成
├── ui/                 # 选项菜单、主菜单、设置状态、输入事件、选项布局
├── events/             # 触发器、事件规则引擎
├── story_builder/      # 小说/资料解析、大纲、角色简报、剧本转换与导出
├── render/             # 渲染场景适配、渲染器接口、图片缓存、角色后端、NullRenderer 与可选 pygame 预览
├── rig/                # 部件/网格/面部动作/表情预设/动作片段/姿态求值/动作播放器/弹簧物理/眨眼状态机/离线部件提取/工程流水线/动作曲线/角色 kit 口径校验
├── script_tools/       # 脚本校验、结构分析、存档索引
├── visual/             # 六族要素规格模型、QA 通道注册表、阈值口径与离线度量（对照 PixelCore 方法论）
├── toolbox/            # 高层封装：analysis 纯数据门面 / service 装配门面 / catalog 工具目录（外部注册+接线查询）/ settings 适配窗口
├── cli.py              # 无第三方依赖的命令行入口
└── engine.py           # 对外统一入口

examples/
├── scripts/            # 示例剧情 JSON
├── manifest.json       # 示例资源清单
└── demo.py

tests/
├── run_tests.py        # 无第三方依赖的内置测试（含 sys.path 注入）
└── conftest.py         # pytest 兼容的路径配置（可选）
```

## 快速开始

```powershell
python examples/demo.py
```

运行内置测试：

```powershell
python tests/run_tests.py
python tests/run_tests.py --group story   # 只跑 story / rig / art / catalog 某一大类，缺省全量
```

命令行入口：

```powershell
galgame-toolkit validate examples/scripts/prologue.json
galgame-toolkit analyze examples/scripts/prologue.json --start prologue_01
galgame-toolkit resources examples/scripts/prologue.json
galgame-toolkit consistency examples/scripts/prologue.json examples/manifest.json
galgame-toolkit rig examples/rigs/luna_rig.json
galgame-toolkit overview examples/scripts/prologue.json --start prologue_01
galgame-toolkit variables examples/scripts/prologue.json
galgame-toolkit conditions examples/scripts/prologue.json
galgame-toolkit describe examples/manifest.json
galgame-toolkit specs examples/manifest.json
galgame-toolkit backends --format table
galgame-toolkit probe examples/manifest.json
galgame-toolkit catalog --format table
galgame-toolkit novel-import path/to/novel.txt --out path/to/out --title 小说标题
```

`novel-import` 把小说文本改编为剧情脚本：先按标题行/空行/引号切分段落与台词，编码依次回退 UTF-8（含 BOM）→ GB18030；输出目录下写 `adapted.json`，并在报告里给出角色数、台词行数、已归属/未归属台词数。规则抽取的角色与说话人需人工或 LLM 复核，未归属台词留空并打 `speaker_unresolved` 标记。台词归属与角色抽取经 `TextAnnotator` 标注器注入，类型名 `rule` / `llm` / `hybrid`，也可传入自写适配器实例（规则 / 模型 / 混合）；库内不内置模型调用与 API key，模型产出经名称合法性校验（长度、文字字符、停用词/叙事词过滤、去重）后落表。标注后的台词按顺序落成独立对白节点直接喂引擎，旁白/概括为主干节点；规则层称谓、谓语、停用词、氛围词表均可在构造抽取器时覆盖，人名校验放宽到通用文字字符，非中文文本至少能切割不崩。

## 工具目录与共享流水线

工具目录位于 `toolbox/catalog.py`，用来避免每个命令另写一套解析、校验或排版规则。目录按数据对象和共享链路分组；同一流水线内的命令复用同一输入模型、同一资源对象和同一套报告结构。每个工具的入参/出参以 `PortSpec` 结构化登记（`name` / `kind`：`param` 参数、`type` 领域对象、`result` 产物；`optional` 是否可选），便于上层按类型机器校验。

每条工具还标注依赖级别 `dependency`：`pure-data` 只吃纯数据结构、零装配/后端依赖，可直接拿来用；`needs-engine` 需要引擎/渲染循环装配；`needs-backend` 需要绘图/抠图后端实例。纯数据门面在 `toolbox/analysis.py`，装配与后端工厂在 `toolbox/service.py`；包根 `galgame_toolkit` 与 `toolbox` 包对装配层采用惰性导出，只用到脚本校验/分析等小工具时不会被迫拉起整条装配链。外部使用者既可以直接调用纯数据工具，也可以自写适配器替换后端，不必绑定内置装配方式。

积木化组装与外部扩展：目录支持 `register_tool(entry)` / `register_tools([...])` 把自写工具登记进机器可读索引，与内置条目合并查询；每条条目可带能力标签 `tags` 和可选 `callable` 函数对象。上层可按类型接线：`find_tools_by_input(类型)` 找出能接收某产物的下游、`find_tools_by_output(类型)` 找出能产出某对象的工具、`tools_by_tag(标签)` 按能力检索、`find_successors(工具ID)` 给出可接在其后的下游工具。除了单块积木，另保留几条现成配套流水线（仍为纯数据、零后端进程）：`review_script()` 一条龙静态评审脚本、`review_resources()` 评审资源包、`adapt_novel_to_script()` 把小说改编成脚本并可选导出；命令行配套 `novel-draft` 生成可审查的格式化剧本（附规则审查记录）、`draft-build` 在审查确认后一键生成章节与对话框脚本。

可调参数适配窗口：`ToolkitSettings`（`toolbox/settings.py`）把后端选择、ComfyUI 端点、在线/人工降级开关、默认画幅/步数/CFG/采样器、色板预算、程序化引擎适配位与自由 `extra` 扩展位收拢到一个数据对象，支持 `to_dict` / `from_dict` 与范围校验；绘图后端工厂可选接收 `settings`，显式参数优先、未传的端点/引擎位回落窗口配置。难解耦或按环境调参的部分通过这个窗口调，不改库内代码。

| 流水线 | 共享对象 | 复用命令/工具 | 说明 |
| --- | --- | --- | --- |
| `script-pipeline` | `StoryScript` | `validate`、`analyze`、`resources`、`overview`、`variables`、`conditions`、`consistency` | 先由 `load_script()` 读取剧情 JSON，再分别做结构校验、可达性分析、资源引用收集、概览汇总、变量读写/类型冲突报告、条件恒真恒假与语义检查、脚本/Manifest 交叉检查；不允许每个命令重复解析节点格式。 |
| `asset-pipeline` | `ResourceBundle` / 本地图片 | `describe`、`specs`、`probe`、`matting`、`pixelize`、`visual-check` | 先由 `load_resources()` 读取 Manifest，再输出登记项、美术规格、本地素材探测或抠图后端报告；`pixelize` 为不依赖资源包的纯本地素材后处理（裁边、降采样、白底渐隐、锁定色板量化）；`visual-check` 把 visual 层离线度量（孤立像素占比、调色板色数预算）接到本地图片 QA。资源路径、差分、UI、音频和蒙版字段共用同一注册表与素材规则。 |
| `rig-pipeline` | `CharacterRig` | `rig`、`rig.validate` | 加载绑定工程后复用部件、网格、面部参数和动作片段；运行时经 `SkeletonEvaluator` 求值层级姿态、`MotionPlayer` 驱动动作时钟；校验规则只作用于同一套 Rig 数据。 |
| `render-pipeline` | `RenderScene` / 后端配置 | `backends`、`render.build_scene`、`render.create_loop` | 引擎状态先经 `SceneAdapter` 排版成统一场景，再交给可替换后端；后端适配表只描述能力、风险和依赖，不复制剧情规则。 |
| `adapter-pipeline` | `SourceDocument` / `AdaptResult` | `adapter.parse_text`、`adapter.parse_file`、`adapter.adapt`、`adapter.export_script` | 小说解析、大纲、改编和导出共享章节/角色/场景/素材需求结构；后续接真实 LLM 时只替换改编规则，不改下游脚本格式。 |

```powershell
galgame-toolkit catalog --group story --format table
galgame-toolkit catalog --group assets --format json
galgame-toolkit matting examples/assets/characters/luna/smile.png --backend null
galgame-toolkit matting path/to/portrait.png --backend comfyui --url http://127.0.0.1:8188 --body-range full_body
galgame-toolkit mcp --list
galgame-toolkit mcp   # 需先安装可选依赖 pip install mcp，以 stdio 启动 MCP Server
galgame-toolkit sfx-demo examples/assets/audio/sfx_demo.wav
galgame-toolkit sfx spec.json output.wav
galgame-toolkit music-adapters
galgame-toolkit voice-adapters
galgame-toolkit treegen-adapters
galgame-toolkit treegen seed=21 views=full quality=preview
```

抠图后端当前只做连接探测和风险报告：ComfyUI 未启动时返回不可达与复查标记；真实分割工作流、蒙版落盘和边缘羽化属于后续后端接入。剧情层不直接生成像素蒙版，也不绑定某个分割模型。

## 抠图两途径：无人工 / 有人工

抠图先按“是否有人参与”分两条途径；本地/在线只是自动途径内部的后端来源：

| 参与途径 | 后端 | 定位 | 适用场景 | 边界 |
| --- | --- | --- | --- | --- |
| 无人工自动途径 | `comfyui`：本机 ComfyUI 工作流；`rembg`：本地 Python 小模型；`large_model` / `online_api`：大模型视觉接口自主判断主体并返回前景或蒙版 | 自动出初稿，离线优先，素材不外传；在线/大模型作为备选 | 已有分割模型、批量立绘、临时单张处理、调用方提供视觉模型接口 | 自动结果默认标记复查；不承诺清除压在人物身上的水印、Logo 或半透明文字；压边发丝/裙边/手臂/腿部仍需检查 |
| 有人工参与途径 | `manual_mask`：人工蒙版导入；后续可接局部擦除、Inpaint 修补 | 安全兜底和精修 | 复杂背景、水印/Logo 贴在人物附近、自动结果边缘不可信、身体关键区域不能误删 | 蒙版由人工或外部工具提供；工具库保留复查与修补入口，当前为占位后端 |
| 空后端 | `null`：只输出风险报告 | 无像素处理 | 开发期检查规格、裁切框和身体风险 | 不生成前景图或蒙版 |

默认选择顺序：指定后端 → 本地 `comfyui` → 本地 `rembg` → 在线 `online_api` → 人工 `manual_mask` → 空后端。也可以用 `--participation unattended` 只走自动途径，或 `--participation attended` 只走人工途径。

```powershell
galgame-toolkit matting portrait.png --backend auto
galgame-toolkit matting portrait.png --participation unattended
galgame-toolkit matting portrait.png --backend comfyui --url http://127.0.0.1:8188
galgame-toolkit matting portrait.png --backend rembg
galgame-toolkit matting portrait.png --backend large_model --model-endpoint https://host/v1/segment --model-name vision-demo
galgame-toolkit matting portrait.png --backend online_api --no-manual
galgame-toolkit matting portrait.png --backend manual_mask --no-online
```

### 视觉模型 / 视觉插件适配

工具库不重复造分割模型，只做适配与下载指引：

| 适配器 | 视觉来源 | 映射抠图后端 | 插件/模型下载位置 | 状态 |
| --- | --- | --- | --- | --- |
| `native_vision_runtime` | 运行时自带多模态视觉能力 | `large_model` | 无需额外分割插件，使用模型本体视觉通道 | 接口已预留 |
| `comfyui_vision_plugin` | ComfyUI 视觉分割插件/节点包 | `comfyui` | 节点包装入 `ComfyUI/custom_nodes`；分割权重放入 `models/background_removal` 或插件指定目录 | 探测/校验已做，真实工作流未闭环 |
| `local_onnx_segment` | 本地 ONNX 分割小模型（rembg） | `rembg` | 模型缓存到 `~/.rembg/models`，按需下载、不用可删 | 已实测 |
| `remote_vision_api` | 远程视觉模型或在线分割 API | `online_api` | 无本地插件目录，按服务 API 接入 | 占位 |
| `manual_mask_review` | 人工蒙版与局部修补 | `manual_mask` | 无固定插件目录，蒙版由人工/外部工具产出 | 占位 |

查看适配清单：

```powershell
galgame-toolkit vision
galgame-toolkit vision --adapter comfyui_vision_plugin
```

Python 调用：

```python
from galgame_toolkit.toolbox import list_vision_model_adapters, get_vision_model_adapter

adapters = list_vision_model_adapters()
plugin = get_vision_model_adapter("comfyui_vision_plugin")
```

### 本机 ComfyUI 探测

当前便携版可启动，版本 `0.45.0`，服务地址 `http://127.0.0.1:8188`。探测结果：

- 本地背景移除节点：存在 `LoadBackgroundRemovalModel` + `RemoveBackground`；
- 本地分割模型：已下载 `birefnet.safetensors` 到 `models/background_removal`，文件大小约 444 MB；
- 远程节点：`BriaRemoveImageBackground`、`RecraftRemoveBackgroundNode`；
- 显卡：笔记本独显，显存约 6GB（具体型号以本机探测为准）。

```powershell
galgame-toolkit comfy --url http://127.0.0.1:8188
```

Python 校验工作流节点：

```python
from galgame_toolkit.toolbox import probe_comfyui, validate_comfy_workflow

probe = probe_comfyui()
errors = validate_comfy_workflow(workflow)
```

后续接入本地小模型时，应先在 `models/background_removal` 放入 BiRefNet/SAM/RMBG 类模型，再把 ComfyUI API 工作流映射到统一 `MattingResult`；远程 API 与人工蒙版继续复用同一套结果结构。

本地已盘点的模型主要是 SDXL/Illustrious、Flux、LTXV、AnimateDiff、VAE、放大模型和 ControlNet/IPAdapter；当前 `background_removal / detection` 目录还没有现成分割模型。后续接入本地小模型时，应先在 ComfyUI 工作流中确认节点和模型，再把参数映射到统一 `MattingResult`。

## 文生图（绘图）链路

绘图链路与抠图链路分开：这一层负责「从提示词到出一张素材」，不做前景分割。后端抽象为 `ImageGeneratorBackend`（绘图）与 `MattingBackend`（抠图），均为 `ABC` 契约基类：核心方法标 `@abstractmethod`，子类必须实现，基类不可直接实例化；输入为纯数据请求对象、返回结果对象，失败返回 `success=False` 而不伪装出图。真实实现可以是本机 ComfyUI、本地扩散进程、在线文生图 API，或经适配器对接的程序化/Web 渲染引擎；外部可继承这两个基类自写后端并注册到注册表。包内不携带 checkpoint、LoRA、引擎或生成图片。

### 后端与请求参数

| 后端 key | 来源 | 状态 |
| --- | --- | --- |
| `null` | 占位后端，不采样、不产图，只返回请求规格与失败标记 | 已接入 |
| `comfyui` | 本机 ComfyUI HTTP 工作流。文生图：CheckpointLoaderSimple → CLIPTextEncode（正/负）→ EmptyLatentImage → KSampler → VAEDecode → SaveImage；图生图：LoadImage → VAEEncode（或 VAEEncodeForInpaint）→ KSampler（denoise=重绘强度）→ VAEDecode → SaveImage。可选接入 LoraLoader、独立 VAELoader、IPAdapter 串联（IPAdapterModelLoader + CLIPVisionLoader + IPAdapterAdvanced）、LoadControlNetModel + ControlNetApplyAdvanced、Hires 二段细化（LatentUpscaleBy + 二段 KSampler）、UpscaleModelLoader + ImageUpscaleWithModel、AnimateDiff 运动模块（ADE_AnimateDiffLoaderGen1，帧数=frame_count）；FLUX 分离链路（UNETLoader/UnetLoaderGGUF + DualCLIPLoader/DualCLIPLoaderGGUF + CLIPTextEncodeFlux + EmptyFlux2LatentImage，CFG=1.0）可选挂 LoRA、Hires 二段与图生图（LoadImage → VAEEncode）；diffusers 目录整包链路（DiffusersLoader 单节点三输出 MODEL[0]/CLIP[1]/VAE[2]，接标准 CLIPTextEncode ±/KSampler/VAEDecode） | 工作流构造/校验/提交/轮询/下载已接入；参考图/控制图/蒙版先上传到 input 目录再引用文件名；真实采样按本机模型适配；IPAdapter 需装 IPAdapter_plus 节点包并放好 ipadapter 与 clip_vision 权重；AnimateDiff 需装 AnimateDiff-Evolved 节点包并放好运动模块权重，帧数 ≥16；FLUX 需放好 UNet、双文本编码器（clip_l + t5xxl）与独立 VAE（ae），GGUF 量化需装 ComfyUI-GGUF 节点包；diffusers 整包目录需含 model_index.json（原生 DiffusersLoader 已标记 DEPRECATED）；FLUX 段不挂 IPAdapter/ControlNet（缺 FLUX 专用权重与控制模型） |
| `nano_banana` | 在线图像生成后端（Nano Banana / Gemini Flash Image）：按提示词出立绘、差分、背景、CG 等位图；可携带本地参考图做多模态图生图/角色一致性，HTTP 接口可换端点/模型；LoRA/ControlNet/Inpaint/Upscale 节点链不透传到在线后端 | 接口、凭证读取与诚实降级已落地；未在内网实测真实采样，参考图字段以官方文档为准 |
| `procedural` | 程序化 / Web 后端**契约占位**：经适配器对接外部程序化引擎（像素游戏/动画/角色表类）后，才按帧规格与通道视图渲染；当前未接入可运行引擎，不产出图片。实时光照、多 pass 通道、分层视差等由引擎侧完成。工具库不内置 WebGL2 引擎，引擎进程/浏览器细节封闭在适配器内 | 后端契约、`ping` 探测与分级降级占位已落地；跨进程引擎对接为后续集成项，未接入时返回失败与明确原因，不伪装出图 |

`GenerateRequest` 字段：`prompt`、`negative_prompt`、`seed`（None 由后端自取）、`width/height`、`steps`、`cfg`、`sampler`、`scheduler`、`checkpoint`、`lora`（LoRA 名）、`lora_strength_model`/`lora_strength_clip`（LoRA 双强度）、`vae_name`（可选独立 VAE 覆盖，缺省取 checkpoint 自带 VAE）、`controlnet_name`/`controlnet_image`/`controlnet_strength`/`controlnet_mode`（ControlNet 模型、控制参考图、强度、模式）、`ipadapter_refs`（IPAdapter 视觉参考列表，每项 `role`=char/outfit/style、`path`、`weight`、`weight_type`、`end_at`）、`ipadapter_model`/`clip_vision`（IPAdapter 与 CLIP Vision 权重名）、`mask_image`/`inpaint_grow_mask`（Inpaint 蒙版与膨胀像素）、`hires_enabled`/`hires_steps`/`hires_denoise`/`hires_scale_by`/`hires_method`（Hires 二段细化开关与参数）、`upscale_model`/`upscale_scale`（放大模型与倍数）、`animatediff_model`（AnimateDiff 运动模块名，空=静态图）、`frame_count`（动画帧数，启用运动模块须 ≥16）、`motion_lora`（可选运动 LoRA 名，缺省节点 autoselect）、`model_family`（`sdxl` 单文件 checkpoint / `flux` 分离式链路 / `diffusers` 目录整包，默认 sdxl）、`unet_name`/`clip_name1`/`clip_name2`（FLUX 的 UNet、clip_l、t5xxl 文件名）、`flux_guidance`（FLUX 引导强度 0~100）、`flux_gguf`（是否走 GGUF 加载器）、`diffusers_path`（diffusers 族：含 `model_index.json` 的目录相对路径）、`reference_images`（本地参考图路径列表，走 img2img 重绘通道，与 IPAdapter 视觉通道独立）、`image_strength`（denoise 重绘强度 0~1，越大越偏离参考图）、`meta`。后端不可用、缺节点、模型不可用、超时或下载失败时，`GenerateResult.success=False` 并给出明确 `warnings`，不伪装成已出图。参考图路径本地不存在时，ComfyUI 后端降级为文生图并告警；Nano Banana 后端忽略缺失参考图并在警告中列出。可选节点所需模型未在本机对应目录时，服务端会报缺模型错误，由调用方补模型，工具库不随包携带权重。`GenerateRequest.validate()` 校验提示词非空、宽高/步数/放大倍数为正、重绘/控制强度在 0~1、LoRA 强度与蒙版膨胀非负、ControlNet 模式属于 balanced/prompt/negative；成对依赖需同时提供：ControlNet 模型名与控制参考图、IPAdapter 参考与模型/CLIP Vision 权重、Inpaint 蒙版与底图参考图，单边配置即报错；非法请求在各后端入口即拦截，返回 `success=False` 与校验错误，不提交到服务端。

### CLI

```powershell
# 列出绘图后端途径、能力、运行要求与成熟度
galgame-toolkit generator-backends

# 探测本机 ComfyUI 文生图节点是否齐全
galgame-toolkit comfy-gen --url http://127.0.0.1:8188

# 调用本机 ComfyUI 生成素材；--backend null 只生成请求规格不出图
galgame-toolkit generate "1girl, silver hair, school uniform, standing" --out examples/assets/characters/heroine --backend comfyui --checkpoint Illustrious-XL-v2.0.safetensors --negative "blurry, lowres, bad anatomy" --width 1024 --height 1536 --steps 25 --cfg 7.0 --sampler euler

# 图生图/角色一致性：--reference 可重复传入本地参考图；--image-strength 为重绘强度（denoise）
galgame-toolkit generate "保持角色发色与服装，换一个站立姿势" --out examples/assets/characters/heroine --backend comfyui --reference examples/assets/characters/heroine/ref_main.png --image-strength 0.6

# 可选节点（仅 ComfyUI 本机后端）：LoRA 权重、独立 VAE、IPAdapter 角色/服装/质感参考、ControlNet 线稿/姿势控制、Inpaint 蒙版局部重绘、Hires 二段细化、放大
galgame-toolkit generate "按线稿生成立绘" --out examples/assets/characters/heroine --backend comfyui --lora character.safetensors --lora-strength-model 0.85 --lora-strength-clip 0.9 --vae sdxl_vae.safetensors --ipa-char ref_char.png --ipa-outfit ref_outfit.png --ipa-style ref_style.png --ipadapter-model ip-adapter_sdxl_vit-h.safetensors --clip-vision clip_vision_h.safetensors --controlnet controlline.safetensors --controlnet-image lineart.png --controlnet-strength 0.7 --controlnet-mode prompt --mask-image mask.png --inpaint-grow-mask 6 --hires --hires-steps 18 --hires-denoise 0.45 --hires-scale 1.5 --upscale-model upscale2x.pth --upscale-scale 2.5

# 调用 Nano Banana 在线模型出图；凭证缺省读环境变量 NANO_BANANA_API_KEY / GEMINI_API_KEY，不落盘；LoRA/ControlNet/Inpaint/放大不透传到在线后端
galgame-toolkit generate "1girl, silver hair, school uniform, standing" --out examples/assets/characters/heroine --backend nano_banana --width 1024 --height 1536 --model gemini-2.5-flash-image --reference examples/assets/characters/heroine/ref_main.png --image-strength 0.6

# 程序化/Web 后端契约（占位，未接引擎）：适配器在代码层注入（ProceduralEngineAdapter.render 返回 PNG 字节），
# engine_endpoint 可走环境变量 PROCEDURAL_ENGINE_ENDPOINT；未对接引擎时降级占位，不出图。
galgame-toolkit generate "像素小镇夜景" --out examples/assets/backgrounds --backend procedural --width 480 --height 270 --engine-kind pixelcore

# 纯本地像素化后处理：裁底边、降采样到 64px、白底渐隐、按重复传入的 --palette 锁定色板量化；不传 --palette 则不量化
galgame-toolkit pixelize path/to/portrait.png path/to/out.png --size 64 --white-bg --keep-aspect --palette "#1E241E" --palette "#3E5A3A" --palette "#9A8B6A"

# 离线视觉 QA：对本地图片跑孤立像素占比与调色板色数预算检查；通过 exit 0，未通过 exit 1
galgame-toolkit visual-check path/to/portrait.png --budget 256
```

### 调用契约（供编排模型遵循）

- **何时走后端**：需要立绘、表情差分、服装差分、背景、CG、皮套部件位图时，必须调用绘图后端产出真实 PNG 并落到 `output_dir`；不要用文字描述、纯色块或占位 SVG 冒充成品素材。
- **后端选择顺序**：本机 `comfyui` → 在线 `nano_banana` → 空 `null`；后端不可用、缺凭证或返回空图时 `success=False` 并给警告，不生成占位图。
- **提示词**：写清角色外貌、发型、服装、表情、视角、画风与画幅，负向词单列；差分图层须与脸底保持一致。
- **凭证与授权**：API 凭证只从环境变量或显式参数读取，不写进代码、清单、日志；素材外传前核对授权与服务条款，角色形象、服装与版权人工复查。

### Python

```python
from galgame_toolkit.toolbox import generate_artwork, probe_comfyui_generator

# 探测文生图能力
report = probe_comfyui_generator(base_url="http://127.0.0.1:8188")

# 生成素材并落盘；失败时 success=False，warnings 说明原因；可选节点参数仅 ComfyUI 后端生效
result = generate_artwork(
    prompt="1girl, silver hair, school uniform, standing",
    output_dir="examples/assets/characters/heroine",
    backend_key="comfyui",
    checkpoint="Illustrious-XL-v2.0.safetensors",
    negative_prompt="blurry, lowres",
    width=1024,
    height=1536,
    steps=25,
    cfg=7.0,
    sampler="euler",
    scheduler="normal",
    lora="character.safetensors",
    lora_strength_model=0.85,
    lora_strength_clip=0.9,
    controlnet_name="controlline.safetensors",
    controlnet_image="lineart.png",
    controlnet_strength=0.7,
    controlnet_mode="prompt",
    mask_image="mask.png",
    inpaint_grow_mask=6,
    upscale_model="upscale2x.pth",
    upscale_scale=2.5,
    reference_images=["examples/assets/characters/heroine/ref_main.png"],
    image_strength=0.6,
)
if result.success:
    print(result.output_path)

# 调用在线 Nano Banana 后端；endpoint/api_key 缺省走环境变量，不落盘凭证；参考图做多模态一致性
remote = generate_artwork(
    prompt="1girl, silver hair, school uniform, standing",
    output_dir="examples/assets/characters/heroine",
    backend_key="nano_banana",
    width=1024,
    height=1536,
    model="gemini-2.5-flash-image",
    reference_images=["examples/assets/characters/heroine/ref_main.png"],
    image_strength=0.6,
)
```

### 模型与 LoRA 口径

- checkpoint 必须是 ComfyUI `models/checkpoints` 下已存在的文件名；未指定时由服务端默认模型兜底，工作流结构仍可被校验。
- LoRA 经 `LoraLoader` 节点接入，模型名取 `models/loras` 下已存在文件，`strength_model`/`strength_clip` 分别控制模型与 CLIP 强度；角色/服装/画风 LoRA 需先把权重放到对应目录。
- ControlNet 模型名取 `models/controlnet` 下已存在文件，控制参考图（线稿/深度/姿势等）经上传后接入 `ControlNetApplyAdvanced`，`controlnet_strength` 控制干预强度，`control_mode` 选 balanced/prompt/controlnet。
- IPAdapter 视觉参考经 `IPAdapterModelLoader` + `CLIPVisionLoader` + `IPAdapterAdvanced` 串联接入，模型名取 `models/ipadapter`、CLIP Vision 名取 `models/clip_vision` 下已存在文件；角色/服装/质感三路分别注入 attention，`weight` 控制干预强度，`weight_type` 选 linear（保留长相/款式）或 style transfer（只取笔触/配色），`end_at` 控制收手步点。
- 独立 VAE 经 `VAELoader` 接入，模型名取 `models/vae` 下已存在文件；未指定时 VAEDecode 与编码节点回退 checkpoint 自带 VAE。
- Hires 二段细化：一段全噪采样 → `LatentUpscaleBy` 潜空间放大 → 二段低 denoise 重采样；`hires_steps`/`hires_denoise`/`hires_scale_by`/`hires_method` 控制二段参数。二段会重画构图，追求稳定的立绘可一步出图 + 纯超分，不开启 Hires。
- Inpaint 用 `VAEEncodeForInpaint` 接蒙版（白色为待重绘区），`inpaint_grow_mask` 控制蒙版向外膨胀像素；蒙版需为本地 PNG 路径。
- 放大模型名取 `models/upscale_models` 下已存在文件，经 `UpscaleModelLoader` + `ImageUpscaleWithModel` 按 `upscale_scale` 倍数放大解码结果。
- AnimateDiff 运动模块名取 `models/animatediff_models` 下已存在文件，经 `ADE_AnimateDiffLoaderGen1` 串联在模型进采样器前；`frame_count` 作为文生图空潜空间 batch_size，启用时须 ≥16，beta 调度缺省 `autoselect`；图生图由单帧参考图经运动模块扩展为帧序列。需装 AnimateDiff-Evolved 节点包。
- FLUX（`model_family=flux`）：UNet 取 `models/diffusion_models`（或 `unet`）下文件，原生 `UNETLoader`；GGUF 量化走 `UnetLoaderGGUF`（需 ComfyUI-GGUF）。双文本编码器经 `DualCLIPLoader`（type=flux；GGUF 走 `DualCLIPLoaderGGUF`），`clip_name1`=clip_l、`clip_name2`=t5xxl；正向经 `CLIPTextEncodeFlux`（clip_l/t5xxl 同句提示词 + guidance），负向接空编码占位；空潜空间用 `EmptyFlux2LatentImage`，采样 CFG 固定 1.0，独立 VAE 取 `vae_name`（ae.safetensors）。FLUX 段可挂 LoRA（`LoraLoader` 串在 UNet/CLIP 之后）与 Hires 二段细化（`LatentUpscaleBy` + 二段 KSampler），图生图走 `LoadImage → VAEEncode → KSampler`；IPAdapter / ControlNet 暂不挂 FLUX 段（缺 FLUX 专用权重与控制模型），相关字段被忽略。
- diffusers（`model_family=diffusers`）：经原生 `DiffusersLoader` 单节点加载整包目录（`diffusers_path` 指向含 `model_index.json` 的子目录），同时输出 MODEL[0]/CLIP[1]/VAE[2]，其后接标准 `CLIPTextEncode`（正/负）→ `EmptyLatentImage` → `KSampler` → `VAEDecode`，不再接 UNetLoader/DualCLIPLoader/VAELoader。该节点在新版 ComfyUI 已标记 DEPRECATED，保留以兼容本机 NOVA/3DCG 整包；整包目录格式不符时服务端会报错，由调用方补模型。
- 上述可选节点所需模型缺失时，服务端会报缺模型错误；工具库不随包携带任何 checkpoint/LoRA/ControlNet/IPAdapter/放大权重。
- 生成结果的角色服装、表情与授权由使用者自行核对；自动途径产出的立绘/背景/CG 默认需要人工复查。

### 本机采样实测口径（避坑）

以下来自本机 6 GB 显存便携版的实测记录，不同底模/节点版本可能有差异，落地前请在自己环境复核：

- **参考图先裁成正方形**：IPAdapter 拿到非正方形参考图时，CLIP 图像处理器会从中心裁切，竖版全身图中心是躯干，脸和服装细节被裁掉，表现为「喂了图但角色不像」；构图焦点应放在脸部/上半身。
- **IPAdapter 权重区间**：角色约 0.60、服装约 0.45、质感约 0.30；`end_at` 收手步点约 0.45，0.65 容易在人物周围留一圈贴纸描边。权重过高会连构图一起抄，手也更容易崩。串联多路会互相稀释，权重不能都拉高。
- **通道分工**：IPAdapter 管「长什么样」（长相、配色、笔触），对姿势几乎无能；姿势是空间约束，只能由 ControlNet（openpose/scribble 等）管。角色/服装/质感走 IPAdapter，动作走 ControlNet，不要全压在一条通道上。
- **提示词与骨架必须同向**：ControlNet 只约束形状，文字条件若还在说 `standing`、`looking at viewer`、`plain wall background`，会把「举臂抬腿」压成「扶墙摆拍」；挂骨架时提示词要补上对应的姿势描述，别让模型同时听两个相反指令。
- **采样器/重采样**：`er_sde` 类采样器容易出粗线稿，日系平涂优先 `euler`；Hires 二段重采样会重画构图，可能导致眼睛崩坏、手指错乱、半身变特写，结构最稳的做法是一步出图 + 纯模型超分。
- **FLUX 链路约束**：FLUX 的 KSampler CFG 必须为 1.0、负向提示词必须为空，提示词引导强度由 `FluxGuidance` 节点提供；新版 ComfyUI 建议用原生 fp8 权重，GGUF 量化版在新版可能输出纯噪声。
- **动画帧下限**：AnimateDiff v3 在 16 帧以下容易崩（噪点或霓虹条纹），且不一定报错。
- **diffusers 目录格式模型**：NOVA/3DCG 类 diffusers 目录格式必须用 `DiffusersLoader`，`CheckpointLoaderSimple` 会失败。

```python
from galgame_toolkit.toolbox import tool_catalog, get_tool, shared_pipeline

catalog = tool_catalog()
analyzer = get_tool("story.analyze")
assert shared_pipeline("story.validate") == "script-pipeline"
```

```python
from galgame_toolkit import GalGameEngine, GameConfig, SettingsState, StoryScript
from galgame_toolkit.assets import load_manifest

script = StoryScript.from_json_file("examples/scripts/prologue.json")
resources = load_manifest("examples/manifest.json")
engine = GalGameEngine(
    script=script,
    config=GameConfig(title="示例游戏"),
    resources=resources,
    settings=SettingsState(),
)

frame = engine.start("prologue_01")
print(frame.speaker, frame.text)

frame = engine.choose(0)
frame = engine.next()
```

## 架构分层

### 1. Core：剧情运行核心

- `GameState`：变量、标签、对话历史、当前节点、游玩时长；支持快照、还原、字典序列化。
- `StoryScript`：节点集合、JSON 加载、条件判断、文本与选项插值。
- `BranchRouter`：选项效果、变量累加、结局评级。
- `DialoguePresenter`：台词整理、打字机索引与展示状态。
- `HistoryViewer`：对话回顾、最新记录、关键词搜索。
- `RollbackManager`：节点跳转快照栈与回滚。
- `VariableDictionary`：变量定义、默认值初始化与类型校验。合法类型为 `int` / `float` / `string` / `bool` / `list`；未识别类型记为校验错误，布尔值不计入整数，列表与字符串各按自身类型检查，`choices` 取值越界单独报错；默认值类型与声明类型不符也记为校验错误。
- `expression`：`{{变量名}}` 插值与条件比较。

### 2. Assets：资源层

- `CharacterLayer`：多角色站位、表情、服装、透明度；透明度在入口夹取到 `0~100`，越上/下界分别落到 100/0。
- `BackgroundLayer`：背景图与遮罩状态；透明度同样夹取到 `0~100`。
- `CGLayer`：剧情节点插入的整幅 CG，独立于背景和角色立绘图层。
- `EffectManager`：淡入淡出、震动、闪光、镜头位置/缩放/旋转与节点效果队列。
- `AudioManager`：BGM、SE、语音播放接口。
- `AudioArtSpec`：音频资产元数据。`kind` 取 `bgm` / `voice` / `se` / `ambient`；`volume` 限定 0~1，`duration` 非负，非法类型与越界值在 `validate()` 中报错。
- `ResourceBundle`：聚合角色、背景、CG、音频注册表。
- 美术规格：角色表情差分、服装差分、背景光影、画布尺寸、色板与元数据；`CharacterArtSpec` / `BackgroundArtSpec` 的画布宽高须为正整数，边框最大占比在 `0~1`、身体保留边距非负，越界项经 `validate()` 报告。
- 素材管线：目录规范、缺失素材检查、SVG 占位图生成；`assets.importer` 可按约定子目录扫描本地素材自动登记（`scan_assets(root)` 产出 Manifest 字典，`build_bundle(root)` 直接构造资源包），约定 `characters/<id>/<表情或差分>.png`、`backgrounds/`、`cg/`、`ui/`、`audio/`，路径以相对根目录的 POSIX 形式存放，不解析像素、不拉起后端进程；
- 素材几何字段：角色立绘补站位（`left/center/right`）、缩放、水平/垂直偏移、图层、可见性、透明度；背景补填充方式（`cover/contain/stretch/tile`）、位置、缩放、视差、淡入；CG 补位置、偏移、淡入、层级顺序；UI 素材补宽高、锚点、状态图组与九宫格切片；枚举与非负范围在注册表 `parse` 时校验。
- 像素化后处理（`assets.art.pixelize`，可选 `image` 依赖）：裁底边、BOX 降采样、白底按亮度渐隐成透明、可选锁定色板最近色量化；纯本地变换，不依赖 ComfyUI 服务或在线模型，色板由调用方传入，工具库不内置项目专属配色；尺寸为正整数、底部裁切比例在 `[0,1)`、白底阈值在 `[0,255]`，越界参数在入口即抛 `ValueError`。
- `manifest`：从 JSON 清单加载资源包。

### 3. Script Tools：脚本质量工具

- `ScriptValidator`：检查节点 ID、跳转目标、选项结构、条件字段；变量条件的比较符需落在白名单（比较/包含/类型/区间/字符串/集合/长度类），拼写错误的比较符提前报错。
- `ScriptAnalyzer`：分析结局节点、死节点、不可达节点。
- `SaveIndex`：多存档槽位索引。

### 4. Toolbox：高层调用入口

`toolbox` 不重写引擎规则，只把现有模块包装成方便直接调用的函数：

- `load_script`：加载剧情 JSON；
- `load_resources`：加载 Manifest 资源包；
- `validate_script`：校验脚本结构；
- `analyze_script`：分析节点可达性与结局；
- `collect_script_resources`：收集剧本引用的背景、CG、角色、UI 和音频；
- `probe_resources`：扫描本地素材缺失情况；
- `parse_novel_text/parse_novel_file`：解析小说章节；`parse_novel_file` 依次回退 UTF-8（含 BOM）/ GB18030，缺文件、空文档或编码无法识别时抛 `NovelParseError`；台词切分兼容弯引号、直角引号与直引号 `"..."`；
- `adapt_novel`：转换为可运行剧本与素材需求，可传 `annotator` 标注器实例或类型名（`rule` / `llm` / `hybrid`）；
- `TextAnnotator` / `RuleAnnotator` / `LlmAnnotator` / `HybridAnnotator` / `create_annotator`：原文→简报标注器抽象，规则实现零依赖离线兜底；`LlmAnnotator` 经可选 OpenAI 兼容客户端接通，凭证参数 / 环境变量注入、默认离线、缺凭证回退规则；`ModelDialogue` / `ModelCharacter` / `ModelScene` / `ModelChoice` / `ModelAnnotation` 为模型原始输出契约，`is_valid_model_name` 做落表前校验；两条路径填写同一套 `CharacterBrief` / `SceneBrief` 中间结构，下游不感知来源；
- `adapt_novel_to_script`：解析 → 大纲/改编 → 可选导出一条龙，响应带 `report`（角色数、台词行数、已归属/未归属台词数、节点数）；
- `ScriptLine` / `build_script_lines` / `is_valid_line_type`：格式剧本中间表示，把台词/旁白/动作/神态/内心 OS/环境/建模姿势/对话选项拆成结构化行（`line_id/line_type/speaker/text/parenthetical/target/branch/source_section/meta`）；规则兜底从段落与括号片段粗分类，模型适配器可照同一结构补全规则抽不全的部分；`target` 承载角色建模指令（expression/position/pose/outfit/background 等），`branch` 承载对话选项的分组/目标/条件/副作用，主干节点携带本段全部行、对白节点先按文本匹配、匹配不上按章节顺序兜底对齐对应台词行；选项行按 `branch.group` 分组、`option_index` 排序后映射为主干节点选项（`next/conditions/effects` 随选项保留）；这是推荐路径而非硬绑定，规则直连仍可兜底。
- `export_adapted_script`：导出改编 JSON；
- `ScriptDraft` / `DraftChapter`：批量格式化剧本容器，按章节组织、结构化行按先后顺序排列；每行自带归属（台词 / 旁白 / 动作 / 神态 / 内心 OS / 环境 / 姿势 / 选项），可序列化为 JSON 往返并做结构校验（行类型、line_id 唯一、行序连续）；`build_script_draft()` 从大纲生成，外部适配器也可直接构造导入。
- `ReviewPass` / `LineReview` / `RuleReviewer` / `LlmReviewer` / `create_reviewer`：剧本审查中间表示，逐条记录状态（待复核 / 确认 / 改判 / 剔除）、审查意见与改判建议；审查原则围绕剧本情景表达（台词归属、旁白边界、动作神态 OS 拆分、小说手法适配剧本表达）；`review_script_draft()` 跑一轮审查，`generate_from_draft()` 在审查确认后一键生成章节与对话框节点；审查器可替换，规则离线兜底；`LlmReviewer` 复用同一可选客户端，不绑死模型路径。
- 剧情改编链路的积木职责、两条路径现状、数据契约与自写适配器骨架，见 [`docs/story-pipeline-guide.md`](docs/story-pipeline-guide.md)。
- `build_render_scene`：收集当前帧渲染场景；
- `create_render_loop`：创建渲染调度器。

示例：

```python
from galgame_toolkit.toolbox import (
    load_script,
    validate_script,
    analyze_script,
    collect_script_resources,
)

script = load_script("examples/scripts/prologue.json")
report = validate_script(script)
analysis = analyze_script(script, start_node="prologue_01")
resources = collect_script_resources(script)
```

### 5. Events：事件规则

- `EventTrigger`：按事件名挂载处理函数。
- `EventRuleEngine`：根据变量、标签条件匹配可触发规则。

### 5. Common：横切基础设施

- `GameConfig`：标题、资源根目录、存档目录、对话参数、结局阈值；`validate()` 校验打字速度非负、历史记录条数为非负整数，返回错误列表，空列表即合法。
- 统一异常体系：脚本错误、节点缺失、选项错误、资源错误、存档错误、引擎状态错误。
- `EnginePlugin`：自动存档、成就、埋点、外部桥接等扩展基类。

## 剧情节点格式

```json
{
  "id": "prologue_01",
  "speaker": "{{player_name}}",
  "text": "早上好，{{player_name}}。",
  "background": "school_gate",
  "character": {
    "character_id": "luna",
    "position": "center",
    "expression": "smile",
    "outfit": "school_uniform"
  },
  "characters": [],
  "bgm": "morning_bgm",
  "se": "click.mp3",
  "voice": "voices/luna_01.mp3",
  "choices": [
    {
      "text": "主动打招呼",
      "next": "prologue_02",
      "effects": {
        "affection": 2,
        "flag": "spoke_first"
      }
    }
  ],
  "next": "prologue_04",
  "conditions": [],
  "effects": {},
  "effects_before": {},
  "effects_after": {},
  "ending": null,
  "tags": ["prologue"],
  "meta": {
    "effects": [
      { "name": "fade_in", "duration": 0.5 }
    ]
  }
}
```

## 节点字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 剧情节点唯一 ID |
| `speaker` | string | 说话人，支持变量插值 |
| `text` | string | 对话文本，支持变量插值 |
| `background` | string | 背景资源 ID 或路径 |
| `cg` | string | 剧情 CG 资源 ID；位于背景之上、角色/对话框之下 |
| `cg_state` | object | CG 图层参数：`layer`、`scale`、`visible`、`extra` |
| `character` | object | 当前主立绘 |
| `characters` | array | 同时显示的多个立绘 |
| `bgm` | string | BGM 资源 ID 或路径 |
| `se` | string | 音效资源 ID 或路径 |
| `voice` | string | 语音资源 ID 或路径 |
| `choices` | array | 选项列表；每个选项可带 `conditions` 选项级条件，不满足时隐藏 |
| `next` | string | 默认跳转节点 |
| `next_fallback` | string | 节点条件不满足时的回退节点；未配置则直接报错 |
| `conditions` | array | 进入节点的条件 |
| `effects` | object | 节点主体效果 |
| `effects_before` | object | 进入节点前写入的效果 |
| `effects_after` | object | 离开节点后写入的效果 |
| `ending` | string | 结局标记 |
| `tags` | array | 节点分类标签 |
| `meta` | object | 演出效果、备注等扩展数据 |

## 选项效果

```json
{
  "effects": {
    "affection": 2,
    "flag": "spoke_first",
    "remove_flag": "shy",
    "variables": { "route_point": 1 },
    "add_variables": { "trust": 1 }
  }
}
```

选项级条件写在单个选项的 `conditions` 里；条件不满足时该选项隐藏，不参与选择：

```json
{
  "text": "（悄悄递上笔记）",
  "next": "quiet",
  "conditions": [
    { "type": "flag", "flag": "has_notes" }
  ]
}
```

## 脚本初始状态

脚本顶层可声明进入游戏时就存在的变量与标签，引擎启动时自动写入，静态校验不会再把它们标为未初始化：

```json
{
  "initial_variables": { "affection": 0, "player_name": "主角" },
  "initial_flags": ["prologue_started"],
  "nodes": [ ... ]
}
```

节点条件不满足时，可配置 `next_fallback` 回退节点；未配置回退且条件不满足会抛出引擎状态错误。

## 条件写法

### 标签条件

```json
{ "type": "flag", "flag": "spoke_first" }
```

取反：

```json
{ "type": "flag", "flag": "shy", "negate": true }
```

### 变量条件

```json
{ "type": "variable", "key": "affection", "operator": ">=", "value": 5 }
```

支持比较符：`==`、`!=`、`>=`、`<=`、`>`、`<`。

### 存在性、空值与类型条件

```json
{ "type": "exists", "key": "player_name" }
{ "type": "empty", "key": "route" }
{ "type": "not_empty", "key": "clues" }
{ "type": "variable", "key": "affection", "operator": "is_number" }
```

类型判断：`is_int`、`is_float`、`is_number`、`is_string`、`is_bool`、`is_list`、`is_dict`。

### 字符串、集合与范围条件

```json
{ "type": "variable", "key": "name", "operator": "contains", "value": "Lu" }
{ "type": "variable", "key": "clues", "operator": "in", "value": "moon" }
{ "type": "variable", "key": "affection", "operator": "between", "value": [5, 10] }
```

集合类：`in`、`not_in`、`contains`、`not_contains`、`starts_with`、`ends_with`、`length_eq`、`length_gt`、`length_lt`、`between`、`not_between`。

### 条件组合

`and` / `or` / `not` 可嵌套子条件：

```json
{
  "type": "group",
  "logic": "and",
  "conditions": [
    { "type": "flag", "flag": "met" },
    { "type": "variable", "key": "affection", "operator": ">=", "value": 5 }
  ]
}
```

## 受限表达式条件

除结构化字典条件外，也支持较自由的表达式字符串；解析器只允许变量、字面量、比较符和 `and/or/not`，不使用裸 `eval`。

```json
{
  "type": "expression",
  "expression": "affection >= 5 and name == Luna"
}
```

支持写法示例：

```text
affection >= 5
name contains Lu
clues in moon
affection between 5,10
route == ""
met == true
affection + 3 >= 10
score - 2 == 6
(affection >= 5 and name == Luna) or route == Luna
not route == Luna
```

表达式支持括号优先级、加减乘除、`and/or/not`、比较符、类型/字符串/集合/范围判断；额外支持正则 `matches`、忽略大小写 `eq_ignore_case`、去空格比较 `trim_eq`、集合交集 `intersects` 和全部包含 `intersects_all`。解析器只允许白名单语义，不使用裸 `eval`。

## 文本插值

节点说话人与台词支持 `{{变量名}}`：

```python
engine.state.set_var("player_name", "主角")
frame = engine.start("prologue_01")
```

未定义变量会替换为空字符串。

## 校验与分析

```python
from galgame_toolkit import ScriptAnalyzer, ScriptValidator

report = ScriptValidator().validate(script)
if not report.ok:
    raise SystemExit(report.errors)

analysis = ScriptAnalyzer().analyze(script, start_node="prologue_01")
print(analysis.end_nodes, analysis.unreachable_nodes)
```

校验器覆盖的规则：

- 节点必须有合法 `id`；节点字段按白名单校验，未知字段、`choices/conditions` 类型错误在加载阶段抛 `ScriptFormatError`；
- 空脚本（无任何节点）判为不通过；
- 跳转目标必须存在；选项必须含 `text/next`；
- DFS 检测循环跳转（如 `a→b→a`），记为警告；
- 引擎跳转带步数上限保护（默认 1000 步，`engine.max_steps` 可调），疑似死循环时抛出 `EngineStateError`。

## 存档、回滚与历史

```python
engine.save("saves/progress.json")
engine.load("saves/progress.json")

# 回到上一个节点
frame = engine.rollback_one()

# 对话回顾
records = engine.history.latest(limit=10)
matched = engine.history.search("早上好")
```

存档内容包含变量、标签、历史记录、当前节点、设置项和打字机展开进度；读档或快照还原后恢复当前帧状态。

存档索引：

```python
from galgame_toolkit.script_tools import SaveIndex, SaveSlot

index = SaveIndex()
index.add_slot(SaveSlot(slot_id="auto", file_path="auto.json", node_id="start"))
index.save("saves/index.json")
```

## 设置状态

```python
from galgame_toolkit import SettingsState

settings = SettingsState(
    text_speed=0.03,
    auto_play=False,
    bgm_volume=1.0,
    se_volume=1.0,
    voice_volume=1.0,
)
```

`SettingsState.validate()` 校验 BGM/SE/语音音量在 `0~1`、文本速度与自动播放间隔非负、对话框字号与行高不小于 1、对话框对齐落在 `left/center/right/justify`、内边距为非负整数；返回错误列表，空列表即合法，不抛异常。除既有图路径/遮罩色/位置/字号行高外，状态还可携带对话框对齐 `dialogue_align`、内边距 `dialogue_padding`、正文/高亮/名字框配色 `dialogue_text_color` / `dialogue_highlight_color` / `name_box_color`，以及选项布局覆盖 `choice_layout`（方向/对齐/停靠/宽高/间距/列数等），全部经 `to_dict` / `from_dict` 往返。

## 资源 Manifest

```json
{
  "asset_root": "assets",
  "characters": {
    "luna": {
      "name": "露娜",
      "default_expression": "smile",
      "default_outfit": "school_uniform",
      "portraits": {
        "smile": "characters/luna/smile.png"
      },
      "outfits": {
        "school_uniform": "characters/luna/uniform.png"
      }
    }
  },
  "backgrounds": {
    "school_gate": {
      "path": "backgrounds/school_gate.png",
      "overlay_color": null
    }
  },
  "cg": {
    "memory_bridge": {
      "name": "记忆中的走廊",
      "path": "cg/memory_bridge.png",
      "layer": "cg",
      "scale": 1.0,
      "visible": true
    }
  },
  "ui": {
    "dialogue_box": {
      "name": "对话框底图",
      "path": "ui/dialogue_box.png",
      "kind": "dialogue_box",
      "position": "bottom"
    },
    "dialogue_border": {
      "name": "对话框边框",
      "path": "ui/dialogue_border.png",
      "kind": "border",
      "position": "bottom"
    },
    "name_box": {
      "name": "说话人名字框",
      "path": "ui/name_box.png",
      "kind": "name_box",
      "position": "top_left"
    },
    "choice_button": {
      "name": "选项按钮",
      "path": "ui/choice_button.png",
      "kind": "choice_button"
    }
  },
  "audio": {
    "morning_bgm": {
      "path": "audio/morning.mp3",
      "kind": "bgm",
      "loop": true,
      "volume": 1.0
    }
  }
}
```

## 美术素材规格与占位图

美术管线不直接调用生图模型，只维护素材规格、目录路径和缺失检查。

角色规格示例：

```json
{
  "character_id": "luna",
  "name": "露娜",
  "pose": "standing",
  "default_expression": "smile",
  "default_outfit": "school_uniform",
  "palette": ["#6C8EBF", "#EEEEEE", "#222831"],
  "canvas": [1024, 1536],
  "body_range": "full_body",
  "critical_regions": ["legs", "arms", "hair"],
  "crop_frame": {
    "left": 0.04,
    "top": 0.02,
    "right": 0.96,
    "bottom": 0.98,
    "preserve_body": true,
    "padding": 16
  },
  "border_rule": {
    "strategy": "keep",
    "detect_color_border": true,
    "detect_line_border": true,
    "detect_shadow_halo": true,
    "feather_edges": true,
    "keep_body_margin": 12
  },
  "portraits": [
    {"expression": "smile", "path": null},
    {"expression": "happy", "path": null}
  ],
  "outfits": [
    {
      "outfit_id": "school_uniform",
      "name": "校服",
      "portraits": {}
    }
  ]
}
```

生成占位 SVG：

```python
from galgame_toolkit.assets import write_placeholder

write_placeholder(
    "assets/characters",
    "luna",
    "character",
    expression="smile",
    outfit="school_uniform",
)
```

### 边框隐藏与安全裁切

原则是：**先让模型判断主体，再按安全裁切框去掉外围边框；身体关键区域可能受影响时，优先保留主体，不自动强裁。**

- `crop_frame`：按 0~1 比例定义安全裁切框，保留人物主体和边缘余量。
- `border_rule`：识别纯色边框、线条边框、阴影光晕，并决定是否裁边。
- `critical_regions`：标记大腿、手臂、头发、裙摆等容易被误删的区域。
- 坐姿、交叉腿、全身素材会自动进入“蒙版复查”策略，避免腿部被直接切掉。

素材目录规范：

```text
assets/
├── characters/
│   └── luna/
│       └── school_uniform/
│           ├── smile.png
│           └── happy.png
├── backgrounds/
│   ├── school_gate.png
│   └── classroom.png
├── audio/
└── ui/
```

后续接入 AI 生图或人工素材时，只需要按这个结构落盘，并回填 Manifest 路径。

## 插件扩展

继承 `EnginePlugin` 即可挂载跳转、选项、存档、读档生命周期：

```python
from galgame_toolkit.common.plugin import EnginePlugin

class AutoSavePlugin(EnginePlugin):
    name = "auto_save"

    def after_jump(self, frame):
        self.engine.save("saves/auto.json")

    def teardown(self):
        pass
```

注册：

```python
engine.register_plugin(AutoSavePlugin())
```

## 小说转 Galgame 原型

当前是离线规则化原型，不接真实 LLM，流程为：

```text
NovelParser
  ↓ SourceDocument
OutlineBuilder
  ↓ StoryOutline（章节、角色、场景、剧情点）
NovelAdapter
  ↓ StoryScript + asset_manifest + art_requests + quiz_questions
StoryExporter
  ↓ JSON 剧本
```

已补充的改编结构：

- **问答节点**：`QuizQuestion / QuizOption` 保留题目、正确答案、反馈和解析；当前为占位结构，后续由 LLM 适配器填充。
- **素材需求卡**：`NodeArtRequest / CharacterArtRequest / SceneArtRequest` 输出节点需要的立绘、表情、服装、背景和备注。
- **路线标签**：选项会写入 `route_<角色ID>` 标签，后续可接条件分支和结局锁定。
- **脚本选项行映射**：`choice` 类型剧本行优先落成引擎主干节点选项；本段无选项行时回退角色路线兜底选项，不分支剧情行为不变。
- **适配器接口**：`StoryAdapter` 定义大纲到脚本的转换接口；`PlaceholderStoryAdapter` 是默认占位实现。

示例：

```powershell
python examples/novel_to_galgame_demo.py
```

输入示例在 `examples/novel/sample_novel.txt`，导出脚本在 `examples/scripts/novel_adapted.json`。

第一版只做保守抽取：角色姓名、关系和情节重点会标记为“需人工复核”；后续可把 `NovelAdapter` 换成 LLM 适配器，再接入问答节点、分支扩写和素材需求描述。

## 图形渲染层

当前库先提供**渲染场景适配层**，不把具体窗口、输入事件和游戏循环写死在核心引擎里。

### 模块

```text
galgame_toolkit/render/
├── scene.py             # RenderScene / RenderCharacter / RenderBackground / RenderCamera
├── adapter.py           # 引擎状态 → 渲染场景
├── renderer.py          # Renderer 抽象接口与 NullRenderer
├── pygame_renderer.py   # 可选 pygame 简易预览后端
├── loop.py              # 渲染调度器与事件分发入口
├── image_cache.py       # 图片条目缓存与缺失素材占位状态
└── asset_probe.py       # 兼容重导出：素材探测已下沉到 assets/probe.py
```

### 基本用法

```python
from galgame_toolkit import GalGameEngine
from galgame_toolkit.render import NullRenderer, RenderLoop

engine = GalGameEngine(script=script)
engine.start("prologue_01")

loop = RenderLoop(engine, NullRenderer())
scene = loop.render_current()
```

`NullRenderer` 只记录场景数据，不开窗口；需要本地预览时可换成 `PygameRenderer`。pygame 是可选依赖，未安装时核心逻辑和测试不受影响。

### Rig 部件骨骼运行时

`CharacterRig` 描述部件、父子关系、面部参数和动作片段；运行时由 `SkeletonEvaluator` 求值当前姿态，`MotionPlayer` 维护动作时钟：

- 关键帧按部件轨道（`part_id`）驱动，未设专属轨道的部件回退通用轨道；
- 循环动作按时长回绕，非循环动作停在末帧；
- `Rig2DBackend` 按角色绑定播放器，把部件姿态回写到场景；`PygameRenderer` 按姿态分层 blit（位置/旋转/缩放/透明度/可见性），并叠加 CG 图层、选项按钮与相机镜头。
- 后端经资源解析器把工程内相对贴图解析到资源根；表情预设的面部参数覆盖到姿态面部；服装按部件 `meta.variants` 选差分贴图，缺省回退部件默认贴图；后端 `tick(delta)` 统一推进动作时钟。
- Rig 部件贴图全部缺失或姿态为空时，渲染层回退静态立绘，不抛空图异常。

```python
from galgame_toolkit.rig import CharacterRig, MotionPlayer

player = MotionPlayer(rig)
player.play("idle")
player.update(0.016)
poses = player.pose()  # list[PartPose]
```

网格控制点形变不在本后端范围；Live2D/Spine 原生运行时仍为计划接入。

### 离线部件提取与运行时状态

**离线提取链**（`galgame_toolkit.rig.extract`，可选 `image` 依赖：Pillow + numpy）：

- 绿幕去背：按绿色超额量做平滑 alpha，边界去绿溢色并反预乘，透明区 RGB 清零；
- 噪点清理、有效色向透明邻域四邻域扩散，消除暗边/绿边接缝；
- 差分特征提取：与空白底图按 RGB 距离提取眉眼嘴等特征，框边羽化；内部脸区掩码先填小空洞再轻腐蚀（核边长 `interior_erode` 可配，默认 3×3），避免合成图接缝被膨胀成空洞削掉五官；
- 单眼四层拆分：眼白杏仁形孔径、虹膜椭圆（含瞳孔高光）、上睑皮肤（按睫毛拱二次曲线拟合）、睫毛（排除虹膜蓝影与外圈），虹膜/睫毛落点为归一化坐标；
- 超采样嘴型：4x 超采样绘制噘嘴（弧线 + 唇色阴影）与惊讶嘴（竖椭圆分层），越界裁剪贴回；眉笔清洗去碎点并填柔深蓝眉墨；
- 工程流水线：`rig/asset_pipeline.py` 把分层 sheet 按规则切成 25 部件，计算锚点与腮红 UV，并产出接触表与状态重组图；规则阈值集中在配置，不写死进核心；
- 紧裁剪归一化包围盒，保证部件贴回原画布原位；导出参考清单风格 JSON。

**运行时状态**（`galgame_toolkit.rig.state` / `physics` / `expressions` / `motion_presets`）：

- 状态量集中在 `RigRuntimeState`：头部位姿、视线、眉眼、嘴型、腮红、耳尾、呼吸、风向、尾发力，逐字段钳制；`approach()` 按字段速率常量表 `1 - exp(-dt·k)` 平滑逼近目标（基准 9/s、视线 14/s、睁眼 18/s、眨眼中 44/s、张嘴 18/s、噘嘴/惊讶 12.6/s）；
- 参考 7 套表情标定预设（自然/噘嘴/脸红/眨眼/惊讶/困倦/思考）映射到运行时状态；13 段弹簧刚度/阻尼/位移缩放标定表，缩放为乘到画布宽/高上的 UV 归一化系数（水平段 `scale_x`、垂直段 `scale_y`），不是像素系数；
- 动作曲线按 elapsed 秒驱动、smoothstep 包络：点头 1.85s / 歪头 2.6s / 弹跳 1.05s 为单次动作到时自动复位；说话/微风/摇尾为循环动作；弹跳动作输出 `hop_y` 起跳量与 `chest_y` 身体跟随量，经垂直弹簧轴落到部件；
- idle 漂移：头部三频率正弦漂移（0.72/0.31/0.53Hz）叠加呼吸相位（2.15Hz）；thinking 漂移：视线 1.4/0.9Hz 游移、呆毛 9.0Hz 抽动；身体按头部跟随（`body_x=head_x·0.16`、`body_z=head_z·0.22`）；
- `Spring1D` / `RigSpringSet` 双轴二阶弹簧阻尼（水平 x / 垂直 y），供发束、耳朵、尾巴根梢、胸部与起跳段滞后摆动；弹簧目标取自漂移/动作表，头部/身体角速度与起跳帧差分作为冲量激励；未在标准段表内的自定义段回退头部滚转目标；
- `BlinkController` 眨眼状态机（闭快开慢）；左右眼按各自 `eye_l/eye_r` 独立计算，支持单眼 wink，wink 右眼豁免自动眨眼；闭眼强度按参考曲线 `1 - eye/0.75`；半闭时上眼睑皮肤基底保留并按强度下移覆盖，虹膜/睫毛随遮减少，不把整眼整体淡出；
- 外部 resolver 预设面部字段分层并入基础状态（动作帧驱动眨眼口型，预设补眉/腮红），pose 面部取已合并运行时，不让预设整体覆盖；
- 虹膜层按视线叠加平移（按虹膜半径比例缩放）；嘴型缺少对应差分层时，`validate_warnings` 给非阻断告警，运行时记一次退化 warning，不静默退回闭嘴。

```python
from galgame_toolkit.toolbox import extract_rig_project

rig = extract_rig_project(config, source_dir="raw", output_dir="out")
```

CLI：`galgame-toolkit rig-extract <config.json> --source <sheet 目录> --out <输出目录>`。
参考工程 25 部件流水线：`galgame-toolkit rig-build-reference <config.json|{}> --source <绿幕 sheet 目录> --out <输出目录>`，产出部件、QA 接触表与状态重组图。

### 渲染数据划分

- **背景**：背景资源 ID、遮罩色、透明度、额外参数；
- **CG**：剧情插画 ID、路径、图层、缩放、可见状态；
- **角色**：角色 ID、站位、表情、服装、透明度、可见状态、立绘路径；
- **相机**：位置、缩放、旋转、震动强度；
- **效果**：当前节点效果队列；
- **音频**：当前 BGM、SE、语音引用。

### 素材探测

`AssetProbe` 只检查 Manifest 中登记的本地文件是否存在、扩展名是否支持，不解析图片像素：

```python
from galgame_toolkit.assets.probe import AssetProbe

report = AssetProbe(bundle).scan()
print(report.ok, report.missing_images, report.missing_audio)
```

> 历史代码从 `galgame_toolkit.render.asset_probe` 导入仍可用（兼容重导出），新代码请直接走资源层 `galgame_toolkit.assets.probe`。

支持探测的图片扩展名：`.png`、`.jpg`、`.jpeg`、`.webp`、`.svg`；音频按 Manifest 路径检查存在性。图片素材覆盖角色立绘/服装、背景、CG 和 UI 对话框底图、边框、名字框、选项按钮。

### 视觉规格与 QA 度量（`visual/`）

对照开源项目 PixelCore 的方法论，把画面/角色表拆解口径结构化为纯 Python 数据模型与离线度量，不内置 WebGL2 着色器：

- **六族要素**：`PlaneSpec`（深度平面/视差/雾占比/细节层级）、`ShapeSpec`（轮廓/边缘/重复配方）、`FormSpec`（形体/法线/深度偏移/u-v）、`MaterialSpec`（斜坡/重复单元/光照响应/投影）、`LightSpec`（主光/补光/灯体/投影/雾/反射/光泽/透光/辉光）、`MotionSpec`（部件/算子/驱动/周期/振幅/循环长度），汇总为 `FrameSpec`，可 `to_dict / from_dict` 往返；角色表用 `views / cells / parts / loops` 口径。规格内数值范围在构造时校验：平面深度带/雾占比与明度区间满足 `0 ≤ 下界 ≤ 上界 ≤ 1`，材质光照响应 `0~1`、斜坡灰度 `0~255`，运动周期/振幅/循环长度为正；越界抛 `ValueError`。
- **QA 通道注册表**：`QA_VIEWS` 登记 final/prelut/albedo/normal/depth/emissive/light/occluder/material/shadow/occlusion/fog/bloom 共 13 通道，各标注要素族与检查项；`FAMILY_VIEWS` 给出族→通道归属。
- **离线度量**：`isolated_pixel_share`（孤立像素占比，上限 1%）、`unique_color_count`（色数，调色板上限 256）、`palette_within_budget`；`frames_reproducible` 校验同 seed/同 t 采样字节一致。`check_isolated_pixels` / `check_palette_budget` 把度量结果对照阈值直接给出 `CheckResult`（度量 → 阈值 → 结论）。阈值常量集中在 `galgame_toolkit.visual.checks`，工程层可按题材覆盖。
- **业务链路接入**：高层入口 `toolbox.assess_image_quality(image_path, palette_budget=...)` 把上述离线度量接到本地图片 QA，对应 CLI `visual-check`；normal/depth/light 等多 pass 通道仍需渲染后端产出，本层只做离线口径与已有位图度量。

```python
from galgame_toolkit.visual import FrameSpec, PlaneSpec, QA_VIEWS, check_isolated_pixels
from galgame_toolkit.toolbox import assess_image_quality

spec = FrameSpec(deliverable="still", planes=[PlaneSpec("sky", "夜空", depth_band=0.05)])
report = check_isolated_pixels(image)
qa = assess_image_quality("portrait.png")
```

### 角色 kit 口径校验（`rig/kit.py`）

对照 PixelCore figure kit 规则，把角色表与运动的质量口径结构化为纯 Python 模型与离线度量，不绑定具体骨骼后端：

- **转面视图**：`standard_views(n)` 给出 4/5/8 列标准视图（正面 / 四分之三 / 侧面 / 背面…），`ViewSpec` 记录视角与偏航角，可序列化往返；
- **步态参数**：`GaitSpec` 描述走/跑的站位占比、半步幅、起伏、抬脚、摆臂、前倾与步速（按身高 H 归一化），`validate_gait` 对照 §5 区间给出越界告警，`stride_phase` 取步态相位；
- **接触阴影**：`ContactShadowSpec` 记录落地软阴影宽度、层数与基础不透明度；随离地高度收缩淡化，达到 1.5 倍宽度消失，`effective_alpha` 输出淡化后不透明度；
- **尺寸/头身比**：`check_figure_size` 校验身高下限、头占比下限，区分主角 / 人群 / 特写；
- **逐 tick 不跳变**：`PoseFrame` 记录包围盒与视线快照，`check_no_pop` 度量相邻帧包围盒宽/高变化、视线位移与最长静止帧，对照 §13 带宽；少于 2 帧判无可校验帧，`key` 为 `None`（未提供签名）不参与静止判定，不会被当成「与上一帧相同」；
- **循环无缝**：`check_loop_seam` 比较循环片段首末帧姿态量（位移/旋转/缩放/透明度/眼开合/嘴型/眉毛/视线/腮红），数值走差值、字符串走相等比较；另校验首末帧时间跨度递增，零跨度/未递增判为零间隔跳回；帧数不足记明确告警。

```python
from galgame_toolkit.rig.kit import GaitSpec, validate_gait, check_no_pop, PoseFrame

walk = GaitSpec("walk", stance=0.66, half_stride=0.18, bob=1.0,
                foot_lift=0.06, arm_swing=0.38, lean=0.08, speed=1.2)
assert validate_gait(walk) == []

frames = [PoseFrame(box=(0, 0, 20, 30), look=(0, 0), key="a") for _ in range(5)]
report = check_no_pop(frames)
assert report.passed
```

### 已接入的基础交互

- 统一 `InputEvent`：后端把点击、按键、触摸转换成同一结构，内置确认键 / 上下导航 / 回退键 / 数字键分类；
- 事件归一化映射：`map_raw_event` 把后端原始事件（dict 或 pygame-like 对象）统一转换成 `InputEvent`，兼容鼠标左右键/坐标、按键名归一化与退出事件（`quit`），未知事件忽略；不绑定具体窗口框架，`RenderLoop.process_raw_event` 为其分发入口；
- 事件泵与主循环：`RenderLoop.poll_raw_events()` 从可注入事件源取一批原始事件（缺省尝试 `pygame.event.get()`，框架不可用时返回空列表），`pump_events()` 批量归一化并分发；`run(max_frames, stop_on_quit)` 驱动 setup → 取事件 → 分发 → 渲染 的常驻循环，收到退出事件或达到帧数上限后 teardown；节点间隙的无效事件被忽略，不中断循环；
- `ChoiceLayout`：选项按钮布局、命中检测、当前高亮项维护，帧数据带 `selected` 标记供渲染层高亮；`ChoiceLayoutConfig` 可调排列方向（竖排/网格均分）、水平对齐（左/中/右）、按钮停靠位置（顶/中/底）、按钮宽高、间距、边距与网格列数，默认几何复现原有竖排按钮；
- 引擎事件分发：
  - 鼠标左键命中选项进入分支；点击空白先补全打字机，已完成且无选项时推进下一节点；
  - ↑/↓ 在选项间循环移动高亮；数字键 1..n 直接选择对应选项；回车/空格确认当前高亮；
  - 鼠标右键 / Esc 回退上一节点（无历史时停留）；
- `MainMenu.handle_event`：主菜单接入同一事件流，支持上下移动、数字键直选、确认返回选中条目；
- 打字机状态机：按索引推进、完整显示、重置；
- 对话框排版：台词按可用宽度自动折行，字号/行高可在设置项配置（`dialogue_font_size` / `dialogue_line_height`），渲染层按折行逐行绘制，说话人叠在名字框位置；`text_layout` 提供对齐（左/中/右/两端对齐）、内边距、文本框几何（`TextBox`：x/y/宽/高/对齐/最大行数/裁剪省略号）与超出行数截断标记，`layout_text` / `layout_dialogue` 返回可见行、内边距与截断状态；富文本分段着色尚未接入；
- 图片缓存：按路径记录素材存在性、缺失状态和后端图片对象；
- 角色绑定：部件层级、网格、面部动作、表情预设、动作片段；姿态求值沿父子层级累积位置/旋转/缩放/透明度，并对关键帧做线性插值；动作播放器维护时钟、循环/回绕与动作切换；运行时状态量含头部位姿、视线、眉眼、嘴型、腮红、耳尾与呼吸，配 7 套表情标定、13 段弹簧标定、单次/循环动作曲线、字段速率表逼近、idle/thinking 漂移与身体跟随。
- 后端抽象：静态差分后端与纯 Python Rig2D 部件骨骼后端已接入，Live2D、Spine、DragonBones 等原生后端可独立替换。角色后端注册表除内置实例覆盖外，还支持 `register_factory(name, factory)` 注入外部后端构造函数，查找顺序为已注册实例 → 实例工厂 → 内置类映射，便于第三方扩展新后端而不改库内代码。
- 绑定工程校验：检查部件父子关系（缺失父部件、沿父链上溯命中回边的循环引用）、网格、面部动作参数（嘴型与眉毛标签枚举、开合/视线等数值限幅）、关键帧（时间序、透明度 0~100、缩放分量为正、`part_id` 引用部件存在）、关联差分层、归一化包围盒与锚点范围；动作片段没有关键帧记入非阻断告警（`validate_warnings`，待补帧），不阻断工程校验；CLI `rig` 命令输出 `ok/errors/project`；`rig-extract` 从分层 sheet 提取部件并生成清单。
- 后端适配表：CLI `backends` 可查看热门与补充角色后端的成熟度、依赖、渲染要求、适用场景和风险。
- 脚本概览：CLI `overview` 汇总节点、结局、变量、条件、资源引用、类型冲突、恒真/恒假和不可能比较；`variables` 输出变量读写与类型混用；`conditions` 输出条件规则与剧情语义分类；`consistency` 交叉检查脚本引用、Manifest 登记项和本地素材文件。

### 角色后端适配选型

| 类别 | 后端 | 当前状态 | 适合场景 | 主要风险 |
| --- | --- | --- | --- | --- |
| 静态差分 | `static_sprite` | 已接入 | VN 对话、原型、低功耗本地环境、只有表情/服装差分 | 动作是跳变，不支持连续形变 |
| 热门 2D 可动 | `live2d_py` | 计划接入 | 需要眨眼、视线、嘴型、物理形变的日系角色 | C Extension、OpenGL 上下文、版本/位数和模型参数适配容易踩坑 |
| 热门外部播放器 | `vts_bridge` | 计划接入 | 直播/录制演示，复用 VTube Studio 追踪和模型 | 强依赖外部程序，不是内嵌渲染，参数与 VTS 工程绑定 |
| 专业骨骼动画 | `spine` | 计划接入 | 动作、战斗、走位、骨骼分层动画要求高 | Python 原生运行时不稳，网格渲染和授权要求严格 |
| 免费/开源骨骼 | `dragonbones` | 计划接入 | 预算有限、后续落 Godot/Unity/Web 的独立项目 | Python 原生播放链不完整，需核对版本和文档 |
| 本地虚拟形象工程 | `ruic_avatar`（`rig2d`） | 接口就绪：纯 Python 部件骨骼求值/播放/分层绘制；RuiC 原生工程格式与追踪未接入 | 纯 Python/可选 pygame 的 2D 分层可动原型；参考 RuiC 部件/表情/动作工程结构 | 示例素材许可不等于代码 MIT，不能随库外流；网格控制点形变与原生 WASM/浏览器源不在本后端 |
| 补充帧动画 | `frame_sequence` | 计划接入 | 像素风、Q 版、简单呼吸/走路循环、兜底方案 | 动作受限于逐帧美术，扩展性弱 |

选型原则：剧情层只输出角色状态和绑定工程，不绑定具体模型格式；后端通过 `CharacterBackend` 抽象独立替换。Python 原生渲染不稳时，优先走外部播放器桥接；最终落地到 Godot/Unity/Web 时，只把工程数据和参数约定带过去。

### 还没接的部分

- 系统级全局快捷键与平台原生窗口绑定：原始事件到 `InputEvent` 的归一化映射、事件泵（`poll_raw_events`/`pump_events`）与常驻主循环（`run`，支持退出事件停止与帧数上限）已接通；事件源可注入，缺省走 `pygame.event.get()`；未进入剧情节点或当前节点无后续时事件被忽略、不中断循环；全局热键与原生窗口装饰仍未接；
- 富文本分段样式（着色/加粗/混排字号）；台词自动换行、字号与行高已落地；
- Live2D、骨骼动画、粒子、滤镜；
- Web Canvas、Godot、Unity 桥接；
- MCP 接入：``galgame_toolkit.mcp`` 适配层从工具目录筛出纯本地无状态工具并生成 JSON Schema，CLI ``mcp`` 以 stdio 启动；官方 ``mcp`` SDK 为可选依赖（``pip install mcp``，可选组 ``mcp``），未安装时 CLI 给降级提示；首轮为统一 dispatch 入口（``galgame_list_tools`` / ``galgame_call_tool``），needs-engine / needs-backend 与要求领域对象入参的工具暂不暴露；HTTP/SSE 传输、每工具独立签名与原生 ``tools/list`` 描述为后续项；
- 程序化合成短音效（SE）：``assets/sfx`` 纯标准库波形 / 滑音 / 包络 / 谐波 / 可复现噪声，混合为单声道 16-bit PCM WAV 落盘；门面 ``synthesize_sfx`` / ``synthesize_demo_sfx``，CLI ``sfx`` / ``sfx-demo``，demo 样本见 ``examples/assets/audio/sfx_demo.wav``；不做实时播放、BGM 编曲与 TTS，立体声 / 声像 / 滤波混响为后续项；
- 音频 / 音乐外部工具适配：`assets/music` 提供 `MusicRequest` / `MusicResult` 与 `MusicBackend` 抽象，占位后端覆盖本地 MIDI 库（mido / pretty_midi 一类）、本地过程化乐谱渲染器（audio-as-code / Cochlea 一类）、远程音乐模型 / 素材 API、采样库 / DAW / 中间件交换、引擎内嵌绑定（仅参考 schema，不构造后端）与空后端；适配表记录可选依赖、产物格式、成熟度与风险，CLI `music-adapters` 查询指引；可选依赖未装或端点未配置时返回未产出警告，不伪装音频 / MIDI，凭证不回显。自有乐谱编排流水线（调性 / 声部 / 和弦 / 段落 / 动机复用与校验）、真实 MIDI 导出与远程请求为后续项；
- 外部离线实测报告（2026-12-17，云主机 Linux / Python 3.12）：mido 1.3.3 写 6 轨 MIDI、pretty_midi 0.2.11 读回校验、tinysoundfont + GeneralUser-GS.sf2 渲染立体声 WAV，链路本地离线跑通；fluidsynth 命令行未装上，由 tinysoundfont 代替。报告：<https://www.feishu.cn/drive/file/UlSWbV0aTowVLhxfJYWcIPu9nwh>。
- 第二轮外部实测报告（2026-12-17，云主机 Ubuntu 22.04 / Python 3.12 / Rust 1.100.1）：audio-as-code 0.5.0（Python 库）与 Cochlea 0.7.0（Rust 二进制 + 可选 MCP）做过程化乐谱渲染 + 数值校验，均离线确定性跑通 WAV / stems / MIDI；两者定位是渲染器 + 校验器，非编曲 / 混音工具。与 mido 对比存在出入：mido 仅浅层 MIDI 读写，排版 / 合成 / 校验侧 aac 与 Cochlea 更强，乐器采样受 SoundFont 与 GM 映射限制，本轮浅测不下优劣定论。报告：<https://www.feishu.cn/drive/file/BBCXbr4n2ol2taxFqBvcnR0Inef>。
- 第三轮外部实测报告（2026-12-18，云主机 Ubuntu 22.04 / Python 3.12，Xvfb 无头）：Monochord v1.0.0（Python/numpy 单依赖过程化 DAW，确定性回放、分轨 + MIDI）可作为 Python 后端样板对照；Dora SSR v1.10.3（整包游戏引擎，音乐 Skill 强绑定引擎宿主，无独立音乐 crate）拆不进纯 Python 工具库，仅参考 schema 与功能清单。两者都非 ML 作曲，同种子可复现；审美 / 配器归 Agent + Skill 层。报告：<https://www.feishu.cn/drive/file/Yu2mbIgQGoiRy5x0lOecSVqLnSf>。
- 语音 / 配音外部工具适配：`assets/voice` 提供 `SpeechRequest` / `SpeechResult` 与 `SpeechBackend` 抽象，占位后端覆盖本地离线开源 TTS 候选（Kokoro 82M / kokoro-onnx、Piper VITS→ONNX、Kitten TTS Nano INT8 低内存档）、远程语音合成 / 声音克隆 API 与空后端；适配表记录可选依赖、语种、资源占用、许可、产物格式、成熟度与风险（克隆类模型重 / 需 GPU / 多为非商业，在线引擎文本外传，均不作离线默认途径），CLI `voice-adapters` 查询指引；可选依赖未装或端点未配置时返回未产出警告，不伪装语音文件，凭证不回显。自有语音流水线（断句、停顿、角色音色档表、多句拼接与对齐）、真实 TTS 合成与远程请求为后续项；离线库可装性与中文音色待实测环境核对；
- 附属工具 treegen（Blender 程序化树木建模）：源码随仓库在 `reference/treegen/`，`assets/treegen` 只做适配登记与 subprocess 薄门面，不导入其 numpy / bpy 内核；门面 `list_treegen_adapter_profiles` / `get_treegen_adapter_profile` / `run_treegen_generate`，CLI `treegen-adapters` 查询指引、`treegen` 按 `key=value` 调起外部 CLI 出 `.blend` / 机位 PNG / 批量联系表；真实建模渲染依赖外部 Blender 5.x，缺源码目录 / 缺 Blender / 超时或无结构化结果时返回未产出警告，不伪装产物。treegen 内核不移植进纯 Python 工具库，场景植被与美术参数对接为后续项；源码 zip：<https://www.feishu.cn/drive/file/QS6CbJ2sKoaSH9xQeY3cNFTqncg>。
- 文生图、图生图（参考图角色一致性）、LoRA（LoraLoader）、独立 VAE（VAELoader）、IPAdapter 视觉参考串联、ControlNet（控制模型 + 控制参考图）、Inpaint（蒙版局部重绘）、Hires 二段细化（LatentUpscaleBy + 二段 KSampler）、放大（UpscaleModelLoader + ImageUpscaleWithModel）、AnimateDiff 帧动画（ADE_AnimateDiffLoaderGen1，frame_count≥16）、FLUX 分离式链路（UNETLoader/UnetLoaderGGUF + DualCLIPLoader/DualCLIPLoaderGGUF + CLIPTextEncodeFlux，CFG=1.0，可选 LoRA/Hires/图生图）、diffusers 目录整包链路（DiffusersLoader 三输出 MODEL/CLIP/VAE）节点链已在 ComfyUI 后端构造层落地；这些节点真实采样仍需本机 ComfyUI 在线且对应模型/节点包已就位。尚未接入：ADetailer 面部修复、Tile/BSRGAN 等专用放大子类、Regional Prompter 分区提示；FLUX 段的 IPAdapter/ControlNet（缺 FLUX 专用权重与控制模型）；在线 `nano_banana` 后端不透传上述节点参数，接口、凭证读取与降级已落地但未在内网实测真实采样，参考图字段以官方文档为准。

## 测试素材与许可边界

### 工具库本身不内置外部美术素材

这个 Python 库只提供素材目录约定、Manifest 映射、缺失检查和渲染场景接口，**不随包携带任何第三方 PNG、立绘、背景、CG 或音频**。外部使用者需要自己导入素材，并自行核对素材许可、署名要求和商用限制。

### 内部测试可以使用禁止商用素材

如果只是本地原型、剧情测试、界面验证，不对外发布、不打包分发、不放进公开版本，那么非商用素材也可以拿来跑流程。但要注意：

- 禁止商用素材只能留在本地测试环境，不能随工具库或成品一起外流；
- 非商用、署名、禁止转卖、禁止 AI 训练等限制，必须以包内 LICENSE 和页面条款为准；
- 一旦要公开 Demo、上架、商业化或给他人玩，就必须替换成授权明确的素材，或取得作者授权；
- 不能把第三方 PNG 拆出来二次打包售卖；
- 部分素材是 AI 生成后人工修改，发布平台可能要求披露来源。

### 可找素材的方向

- **GitHub / CC0 仓库**：许可通常更宽松，适合原型测试；
- **itch.io VN 标签**：日系立绘、表情差分、校园/咖啡馆/夜景背景较多，但许可混杂；
- **Steam/公开美术资产包**：素材量较大，但条款通常更细，可能要求署名、限制用途；
- **Kenney 类素材站**：偏卡通/低多边形，适合做无版权风险占位。

### 测试导入方式

本地测试时按现有目录放素材即可：

- 角色 PNG：`assets/characters/<id>/<expression>.png`；
- 背景 PNG：`assets/backgrounds/<id>.png`；
- Manifest 回填路径；
- 用 `AssetProbe` 检查缺失素材；
- 渲染层先显示占位或本地 PNG；
- 对外发布前再逐一核对许可，不满足授权的素材必须替换。

## 当前边界

当前库是逻辑层、资源接口层、渲染场景适配层和基础交互桥接；完整图形窗口事件循环、Live2D 与外部引擎桥接仍待接入。可选依赖在 `pyproject.toml` 中分组声明：

- `pygame`：PC 原型窗口与简易绘制；
- `Pillow` + `numpy`：离线部件提取链（绿幕去背/差分/紧裁剪）；未安装时提取相关测试记为 SKIP 跳过，不中断整套测试；
- `rembg`：本地自动去背候选后端；
- Web 前端：通过 HTTP 或本地进程交换 `RenderScene` / `Frame` 数据；
- Ren'Py / Godot / Unity：把对应函数映射到引擎原生 API。

## 许可证

本仓库自带的源代码与文档以 **MIT License** 发布（见 `LICENSE`）。MIT 授权范围**仅限本仓库代码与文档**；不随仓库分发的第三方素材、模型权重、立绘、背景、CG、音频及拆件等，版权归各自权利人所有，使用前须单独核对授权与署名要求。仓库内示例占位图仅用于原型演示，不构成对任何第三方素材的授权。
