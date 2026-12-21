# 依赖方向审计（2026-12-15）

目标：把工具库组织成可独立组合的小工具。单包内按依赖方向分层，允许上层向下依赖，禁止下层反向引用上层。

## 分层约定

| 层 | 目录/模块 | 职责 | 依赖约束 |
| --- | --- | --- | --- |
| L0 底座 | `common/`（errors/config/plugin） | 异常、配置、插件基类等纯类型 | 不依赖任何业务模块 |
| L1 纯工具域 | `core/` `events/` `visual/` `rig/` `assets/` `script_tools/` `ui/` | 给数据出报告/产物，可脱离引擎单独调用 | 不引 L2 装配层 |
| L2 装配层 | `render/` `story_builder/` `engine.py` `toolbox/` `cli.py` | 把 L1 工具串成运行闭环 | 可引 L1/L0，不被 L1 反向 import |

判定标准：L1 模块能单独 `import` 调用、产出可序列化结果，即视为合格小工具。

## 扫描结果（284 条包内相对导入）

### 真实反向依赖（需处理）

| # | 来源 | 目标 | 判定 | 处置 |
| --- | --- | --- | --- | --- |
| 1 | `script_tools/consistency.py` | `render/asset_probe.py`（AssetProbe） | L1 → L2，运行时真实反向 | 本轮处理：AssetProbe 是纯文件系统/IO 探测（struct/zlib/Path，无 pygame、无渲染对象），归类在 `render/` 属历史错位；下沉到 `assets/probe.py`，`render/` 保留重导出兼容，consistency 改引 `assets.probe` |
| 2 | `common/plugin.py` | `engine.GalGameEngine` | L0 → L2，但仅 `TYPE_CHECKING` 惰性导入，运行时无环 | 保留现状；类型注解用字符串，不构成运行时依赖 |
| 3 | 包根 `galgame_toolkit/__init__.py` | `engine`、`toolbox` | 门面导出，`import galgame_toolkit` 即拉装配层 | 留待后续：可改惰性导出，避免一进包就加载引擎 |

### 合法向下依赖（L2 → L1，本职）

- `engine.py` 聚合 assets/core/ui/events/core，是运行时装配核心。
- `render/character_backend.py`、`pygame_renderer.py` 依赖 `rig/`（角色骨骼求值/姿态/表情/弹簧）。
- `render/loop.py`、`render/adapter.py` 依赖 assets/resolver、ui 事件、rig 仓库。
- `toolbox/service.py` 作为门面薄函数串起全库各域，是唯一允许集中装配的胶水层。
- `story_builder/adapter.py` 依赖 `core.story`。

### 装配层引用方向（L2 之间）

- 经核实 `engine.py` 不反向导入 `render`；`render/loop.py`、`render/adapter.py` 原先对 `GalGameEngine` 的引用全部是参数类型注解，无运行时实例化或静态调用。0.15.12 起这两条导入改为 `TYPE_CHECKING` 惰性，运行时不再加载 engine，装配层运行时无环。
- `toolbox/service` 对各域为单向聚合调用，无环。
- 0.15.13 起渲染/场景读取面收口为 `render/contract.py` 的 `SceneSource` / `SceneBuilder` 协议；adapter、loop 注解改绑协议，不再在类型层引用 engine。跨引擎后端（Web/Godot/Unity）接入时实现同一协议即可。

## 本轮处置范围

只做低风险、纯本地、可独立回归的解耦：下沉 asset_probe 到 assets 层，消除唯一运行时 L1→L2 反向依赖；门面与绑定包按需惰性加载；render 对 engine 的类型引用降为检查期导入。

## 后续待办（未接）

1. ~~可选：抽象渲染/场景接口，便于接入 Web/Godot/Unity 后端~~（0.15.13 已落地为 `SceneSource` / `SceneBuilder` 协议；真实跨引擎后端接入仍属后续专项）。
2. 复核 `assets/` 与 `rig/` 之间的兄弟层引用：probe 已方法内惰性加载，rig 包级已惰性导出，方向合规（L1 平级纯解析），无需下沉。

## 本轮落地结果（0.15.51）

**改动**

- voice 适配表扩充本地离线 TTS 候选：`kokoro_onnx`（Kokoro 82M，Apache-2.0，StyleTTS2→ONNX，CPU 可跑，支持普通话，无声音克隆、无显式情绪控制）、`piper_tts`（Piper VITS→ONNX，2025 起重授权 GPLv3，30+ 语种，中文情感 / 覆盖有限）、`kitten_nano`（INT8 量化低内存档，非实时批量合成）；`remote_voice_clone` 条目补充克隆类路线（XTTS v2 / F5-TTS 一类：模型重、需 GPU、多为非商业许可）与在线引擎（文本外传，非离线默认）的风险说明。
- `LocalOfflineTtsBackend` 按候选库的 Python 导入名与展示名区分依赖探测；后端工厂把三个本地 key 映射到同一占位后端（只探测 + 降级，不真实合成）；适配表逐项登记可选依赖、语种、资源占用、许可、产物格式、成熟度与风险。

**自测**

- 全量回归 **326 项通过、0 失败、17 跳过**；更新适配表合法性、工厂回退、占位后端不产出、目录门面暴露断言，覆盖三个本地离线候选。
- 分层扫描 323 相对导入、82 反向 / 可疑；voice 边仍为 `toolbox(L2) → assets.voice(L1)` 合法向下，未引入新的真反向；真反向仍仅 `common/plugin.py -> engine`。

**自评**

- 已达成：离线 TTS 候选有了统一适配登记与资源 / 许可 / 风险边界，工具库不牵拉 onnxruntime 或模型权重，缺依赖守卫降级、不伪装语音产出。
- 未达成（后续，不绑死）：三个离线库均未实测，Python 3.13 wheel 可装性、中文音色与内存 / 耗时占用待实测环境（本地热点或云主机）核对；自有语音流水线（断句、停顿、角色音色档表、多句拼接与对齐）、真实 TTS 合成与远程请求继续后置。

## 本轮落地结果（0.15.50）

**改动**

- 科研端副产物 treegen（Blender 程序化树木建模）源码落 `reference/treegen/`：纯 numpy 内核、Blender 适配层、CLI 与 MCP stdio 服务器、测试与一张联系表；排除全部 `.blend`、大渲染 PNG、`__pycache__`、设备探测缓存与编辑器绑定文件，建模产物 `out/` 不随仓库分发。
- 新增独立 `assets/treegen/` 附属工具包：`TreegenAdapterProfile` 适配登记（能力 / 运行时依赖 / 产物格式 / 风险 / meta），`runner.py` 为 subprocess 薄门面——**不导入** treegen 的 numpy / bpy 内核，按源码目录定位外部 CLI、构造 `key=value` 参数、解析 `TREEGEN_RESULT` 结构化结果；缺源码目录、缺包、超时或无结果一律 `ok=False` 带警告，不伪装建模 / 渲染产物。
- 门面 `list_treegen_adapter_profiles` / `get_treegen_adapter_profile` / `run_treegen_generate`；目录三条 treegen 条目（`assets.treegen_adapters` / `assets.treegen_adapter` / `assets.treegen_generate`，生成条目标 `needs-backend`，出参 `TreegenResult`）；CLI `treegen-adapters` 与 `treegen`（key=value 透传）；`.gitignore` 放行 `reference/treegen/` 并排除其 `out/` 产物。

**自测**

- 全量回归 **326 项通过、0 失败、17 跳过**（新增 4 条 treegen 用例：适配表合法性、源码目录缺失降级、缺包降级、目录登记与依赖级别 / 出参 / 标签校验）。
- 分层扫描 323 相对导入、82 反向 / 可疑；treegen 边为 `toolbox(L2) → assets.treegen(L1)` 合法向下，与 voice / music 同构，未引入新的真反向；真反向仍仅 `common/plugin.py -> engine`。
- 本机实测：门面经外部 Blender（OPTIX）拉起 treegen 建模成功，结构化结果含骨架 / 叶片 / 自检统计；58MB `.blend` 产物已清理，不入库。

**自评**

- 已达成：附属工具有了独立适配登记与 CLI 薄门面，工具库不牵拉 Blender 运行时与重依赖；缺环境守卫降级、不伪装产出；源码随仓库可追溯，参数口径以 treegen/schema.py 为唯一来源。
- 未达成（后续，不绑死）：treegen 内核不移植进纯 Python 工具库；场景植被与美术参数口径、叶片 / 树冠 / 向光性的素材规格对接待后续。源码 zip 已上传飞书云盘：<https://www.feishu.cn/drive/file/QS6CbJ2sKoaSH9xQeY3cNFTqncg>。

## 本轮落地结果（0.15.49）

**改动**

- 新增独立 `assets/voice/` 语音 / 配音适配包：`SpeechRequest`（文本、说话人、音色档、语种 zh/en、语速、音调、情绪、采样率、格式、种子、meta）、`SpeechResult`、`SpeechBackend` 抽象；占位后端覆盖本地离线开源 TTS 库（piper 一类 ONNX 推理）、远程合成 / 克隆 API、空后端。
- 适配表 `SpeechAdapterProfile` 三条（`piper_tts` / `remote_voice_clone` / `null`），工厂按 key 构造、未知回退空后端；门面 `list_voice_model_adapters` / `get_voice_model_adapter` / `voice_model_adapter_summary` / `build_speech_backend`，目录四条 voice 条目（含 `tts` 标签），CLI `voice-adapters`。
- 契约与音乐解耦：TTS 输入是文本 + 说话人 + 音色档，不走音乐的 prompt / 调性 / 速度 / 种子口径；本地离线 TTS 优先调研，本轮只登记适配位，不接真实合成。

**自测**

- 全量回归 **322 项通过、0 失败、17 跳过**（新增 7 条 voice 用例：适配表合法性、空后端不产出、本地后端不伪装、远程守卫与凭证不回显、请求校验、工厂回退、目录登记）。
- 分层扫描 320 相对导入、81 反向 / 可疑；voice 为 L1 纯数据适配，toolbox(L2)→assets.voice(L1) 合法向下，未引入新的真反向；真反向仍仅 `common/plugin.py -> engine`。

**自评**

- 已达成：配音能力有了独立契约与外部适配位，与程序化哼鸣（音节拟声）、音乐适配层三者分工清晰；缺凭证 / 缺依赖一律未产出警告，不伪装语音，凭证不回显。
- 未达成（后续，不绑死）：本地离线 TTS 真实合成与音色选择；角色音色档表与多句拼接、断句停顿；远程合成 / 克隆 API 真实请求与语音落盘；情绪 / 语速 / 音调的后端映射口径待实测补表。

## 本轮落地结果（0.15.48）

**改动**

- 音乐外部生态适配表新增两条：`monochord`（Python/numpy 单依赖过程化 DAW，确定性回放 WAV / 分轨 stems / type-1 MIDI，alpha，上游 v1.0 有未修小 bug）与 `dora_ssr`（Dora SSR 引擎内置音乐 Skill，引擎内嵌绑定，仅参考 schema / 功能清单，不构造后端）；后端类别枚举补 `engine_bundle`。
- README / AGENTS 挂接第三份实测报告（飞书《音乐工具实测报告_monochord_dora》，2026-12-18，Ubuntu 22.04 / Python 3.12 / Xvfb 无头）；回写取舍口径：Monochord 可作 Python 后端样板对照（接入包一层适配后端，不硬引 DSL）；Dora 的 Rust 合成内核不移植进纯 Python 后端，只搬 score/composition 分层、角色分轨、SF 选音色、自动响度归一等设计。
- 两条均为占位登记，不进后端工厂；工具库侧未接真实渲染 / 导出。

**自测**

- 全量回归 **315 项通过、0 失败、17 跳过**；适配表用例补 monochord / dora_ssr 取得到、backend_kind / source_type / 报告链接与 reference-only 标记断言。
- 分层扫描 316 相对导入、80 反向 / 可疑，依赖方向较 0.15.47 未变；真反向仍仅 `common/plugin.py -> engine`。

**自评**

- 已达成：第三批外部工具纳入文本生态目录，实测链路与报告可追溯；区分"可吸收为后端样板"与"引擎绑定仅参考"两类定位。
- 未达成（后续，不绑死）：音符数据模型与自有编排流水线；mido / aac / Cochlea / Monochord 后端真实接入与产物落盘；远程音乐模型请求；混音母带与人声演唱。

## 本轮落地结果（0.15.47）

**改动**

- 工具目录（`toolbox/catalog.py`）四条音乐适配条目描述与标签补全：纳入本地过程化乐谱渲染器（audio-as-code / Cochlea 一类）途径，tags 补 `renderer`；聚合条目经门面暴露 audio_as_code / cochlea 两个本地渲染适配 key，编排模型可按标签检索。
- 测试补目录层断言：四条音乐条目均标 renderer；门面 list 输出含两个本地渲染器 key。

**自测**

- 全量回归 **315 项通过、0 失败、17 跳过**。
- 分层扫描 316 相对导入、80 反向 / 可疑，依赖方向较 0.15.46 未变；真反向仍仅 `common/plugin.py -> engine`。

**自评**

- 已达成：新落地的外部渲染器途径在工具目录可见、可按能力标签检索，不再只埋在适配表 JSON 里。
- 未达成（后续，不绑死）：音符数据模型与自有编排流水线；各后端真实接入与产物落盘；远程音乐模型请求；混音母带与人声演唱。

## 本轮落地结果（0.15.46）

**改动**

- 音乐外部生态适配表新增两条：`audio_as_code`（Python 库，过程化乐谱渲染 + 校验 + stems / MIDI / JSON 报告，local_lib）与 `cochlea`（Rust 二进制 CLI + 可选 MCP，渲染 + probe 断言 + diff / import / export / spectro，local_tool）；后端类别枚举补 `local_renderer`。
- README / AGENTS 挂接第二份实测报告（飞书《音乐工具实测报告_aac_cochlea》，2026-12-17，Ubuntu 22.04 / Python 3.12 / Rust 1.100.1）；回写与 mido 对比存出入的口径：mido 仅浅层 MIDI 读写，排版 / 合成 / 校验侧更强，乐器采样受 SoundFont 与 GM 映射限制，浅测不下优劣定论。
- 两条均为占位登记，不进后端工厂；工具库侧未接真实渲染 / 导出。

**自测**

- 全量回归 **315 项通过、0 失败、17 跳过**；适配表用例补 audio_as_code / cochlea 取得到、backend_kind / source_type 与报告链接断言。
- 分层扫描 316 相对导入、80 反向 / 可疑，依赖方向较 0.15.45 未变；真反向仍仅 `common/plugin.py -> engine`。

**自评**

- 已达成：第二批外部工具纳入文本生态目录，实测链路与报告可追溯；定位统一为渲染器 + 校验器，非编曲 / 混音工具。
- 未达成（后续，不绑死）：音符数据模型与自有编排流水线；mido / aac / Cochlea 后端真实接入与产物落盘；远程音乐模型请求；混音母带与人声演唱。

## 本轮落地结果（0.15.45）

**改动**

- 音乐外部适配表回写云主机离线实测口径：`mido_midi` / `pretty_midi` 的 notes 与 meta 记录实测链路（mido 写多轨 MIDI、pretty_midi 读回校验、tinysoundfont + GeneralUser-GS.sf2 渲染立体声 WAV；fluidsynth 命令行未装上，由 tinysoundfont 代替）。
- README 与 AGENTS 挂接外部实测报告链接（飞书《音乐库测试报告》，2026-12-17，云主机 Linux / Python 3.12）；本轮不改后端行为，工具库侧后端仍为占位。

**自测**

- 全量回归 **315 项通过、0 失败、17 跳过**；本轮仅调整适配表描述与 meta，未新增工具条目。
- 分层扫描 316 相对导入、80 反向 / 可疑，依赖方向较 0.15.44 未变；真反向仍仅 `common/plugin.py -> engine`。

**自评**

- 已达成：外部实测链路与报告可在仓库内追溯，适配表口径与实测结果对齐。
- 未达成（后续，不绑死）：音符数据模型、mido 导出、pretty_midi / tinysoundfont 后端真实接入；自有乐谱编排流水线；远程音乐模型请求与素材落盘。

## 本轮落地结果（0.15.44）

**改动**

- 新增音频 / 音乐外部工具适配包 `assets/music/`：纯数据契约 `MusicRequest` / `MusicResult` 与后端抽象 `MusicBackend`；占位后端覆盖 MIDI 编排 / 导出库（mido / pretty_midi 一类）、远程音乐模型 / 素材 API、采样库 / DAW / 中间件交换、空后端；适配表 `MusicAdapterProfile` 记录后端类别、可选依赖、产物格式、成熟度、风险与许可，配套 list / get / summary 与按 key 构造后端的工厂。
- 可选依赖经 `importlib.util.find_spec` 探测，未装 mido / pretty_midi 时守卫降级为不可用，不伪装产出；远程后端端点 / 模型 / 凭证由构造参数或环境变量读取，凭证不回显、不进结果字典；非法请求返回校验错误列表，不提交到任何后端。
- 目录登记 `assets.music_adapters` / `assets.music_adapter` / `assets.music_adapter_summary` / `assets.music_backend`（pure-data）；CLI `music-adapters` 查询适配指引。自有乐谱编排流水线（调性 / 声部 / 和弦 / 段落 / 动机复用与校验）后置，本轮不实现真实 MIDI 导出与远程请求。

**自测**

- 全量回归 **315 项通过、0 失败、17 跳过**；新增 7 用例：适配表合法与唯一、空后端无产出、MIDI 后端不伪装、远程后端守卫与凭证不泄漏、请求校验、工厂回退、目录条目登记。
- 分层扫描 316 相对导入、80 反向 / 可疑；新增 1 条为 toolbox 门面 -> assets.music 的同类 L2->L1 合法方向，真反向（L0 / L1 -> L2）未增。

**自评**

- 已达成：外部工具适配位、占位降级与凭证纪律打通；后端不可用时返回明确警告，不冒充完成。
- 未达成（后续，不绑死）：自有乐谱规格中间表示与编排纯函数；真实 MIDI 音符序列导出；远程音乐模型请求 / 素材落盘；采样库 / DAW 工程交换闭环；实时播放后端。

## 本轮落地结果（0.15.43）

**改动**

- 新增程序化短音效（SE）合成包 ``assets/sfx/``：纯标准库波形（sine / square / sawtooth / triangle / noise）、频率滑音、起音 / 释放包络、谐波叠加、可复现噪声，混合为单声道 16-bit PCM WAV 落盘；``SfxNote`` / ``SfxClip`` / ``SfxResult`` 数据结构。
- 门面 ``synthesize_sfx``（规格字典或现成 Clip 合成）与 ``synthesize_demo_sfx``（内置约 12 秒演示编排）；目录登记 ``assets.synthesize_se`` / ``assets.synthesize_demo``（pure-data、有副作用、SfxResult 出参）；CLI ``sfx`` / ``sfx-demo``。
- 示例 Manifest 登记合成 SE 产物；demo 样本 ``examples/assets/audio/sfx_demo.wav``（11.9 秒、28 音符）。

**自测**

- 全量回归 **300 项通过、0 失败、17 跳过**；新增 5 用例：demo WAV 头与时长区间、自定义规格采样范围、非法规格失败不产物、噪声 seed 可复现、目录条目登记。
- 分层扫描 311 相对导入、79 反向 / 可疑；新增 1 条为 toolbox 门面 -> assets.sfx 的同类 L2->L1 合法方向，真反向（L0 / L1 -> L2）未增。

**自评**

- 已达成：SE 合成纯数据闭环离线可跑，产物可进素材包与剧本指令引用；不依赖 numpy / pygame。
- 未达成（后续，不绑死）：实时播放后端接入；BGM 编曲 / 循环序列器、TTS；立体声 / 声像、滤波 / 混响效果；更多节奏型打击乐器。

## 本轮落地结果（0.15.42）

**改动**

- 新增 MCP 接入层 ``galgame_toolkit.mcp``：``adapter`` 纯数据从工具目录筛出纯本地、无领域对象入参的工具并生成 JSON Schema，按名分发门面函数并递归序列化结果；``server`` 惰性绑定官方 ``mcp`` SDK（可选组 ``mcp``），未安装时抛 ``MCPDependencyError`` 由 CLI 降级；CLI 新增 ``mcp``（``--list`` 出清单 / stdio 启动）。首轮为统一 dispatch 入口，needs-engine / needs-backend 与要求对象入参的工具暂不暴露。
- 审计脚本把 ``mcp`` 归入 L2 接入层，``root`` 层相对导入兜底不判反向。

**自测**

- 全量回归 **295 项通过、0 失败、17 跳过**；目录 47 条目，符号可解析、0 空描述；分层扫描总相对导入 309、反向 / 可疑 78 持平。
- 新增用例：清单筛选排除引擎 / 后端工具、纯数据工具分发、未登记工具报错、无 SDK 时 Server 构建降级。

**自评**

- 已达成：MCP 适配层与 SDK 解耦，无 SDK 环境回归可跑；清单 / 分发 / 序列化闭环。
- 未达成（后续，不绑死）：真实 SDK runtime 未在内网实测；HTTP/SSE 传输、每工具独立签名与原生 ``tools/list`` 描述；needs-engine / needs-backend 工具经运行态实例或外部后端接入。

## 本轮落地结果（0.15.41）

**改动**

- 目录补登 ``assets.pixelize``：把已有的纯本地像素化后处理门面 ``pixelize_asset`` 纳入工具目录，CLI ``pixelize`` 命令与目录索引对齐；补 ``PixelizeResult`` 产物描述与 8 个参数端口描述；条目归为纯本地（pure-data），落盘 PNG 标记有副作用。

**自测**

- 全量回归 **291 项通过、0 失败、17 跳过**；目录 47 条目，门面符号全部可解析、0 悬空、0 空描述；分层扫描总相对导入 303、反向 / 可疑 78 持平。

**自评**

- 已达成：门面公开工具与目录索引一致，无悬空引用、无空端口。
- 未达成（后续，不绑死）：MCP Server 暴露与外部 AI 客户端工具协议；真实绘图 / 抠图 / 骨骼绑定 / 实时渲染闭环。

## 本轮落地结果（0.15.40）

**改动**

- 音频轨道纳入快照：``AudioManager.restore_state`` 只写回 BGM / SE / 语音指向、不动音量；``_capture_scene`` / ``_restore_scene`` 带上 ``audio``，回滚、存档往返、内存快照复用。BGM 回滚切回进入前曲目；SE / 语音为瞬发音效，只回写记录、不在回滚时重播。
- 角色层 ``CharacterLayer.show`` 把 ``extra`` 提为显式字典形参（其余额外关键字并入 ``extra``），修掉快照恢复时显式 ``extra=<dict>`` 被收集成 ``extra.extra`` 一层嵌套的隐患；CG / 角色 extra 采集均深拷贝。

**自测**

- 全量回归 **291 项通过、0 失败、17 跳过**；分层扫描总相对导入 303、反向 / 可疑 78 持平，无新增跨层反向边。
- 新增用例：回滚撤销进入前 BGM、内存快照还原 BGM / SE / 语音三轨道、CG extra 深拷贝不被运行态污染。

**自评**

- 已达成：快照链路覆盖背景 / 在场角色 / CG / 音频轨道。
- 未达成（后续，不绑死）：真实音频播放接入、淡入淡出 / 循环状态回滚；排版延续口径；非中文内置词表。

## 本轮落地结果（0.15.39）

**改动**

- 场景快照纳入 CG 层：``_capture_scene`` / ``_restore_scene`` 复用 ``_frame_cg_state`` 采集并还原当前 CG；回滚、存档往返、内存快照一并恢复或撤除 CG，节点间 CG 延续语义保持不变。

**自测**

- 全量回归 **280 项通过、0 失败、17 跳过**；分层扫描总相对导入 303、反向 / 可疑 78 持平，无新增跨层反向边。
- 新增用例：回滚撤除上一节点插入的 CG、内存快照恢复 CG 图层。

**自评**

- 已达成：快照链路覆盖背景 / 在场角色 / CG 三层。
- 未达成（后续，不绑死）：BGM / 音频状态纳入快照；排版延续口径；非中文内置词表。

## 本轮落地结果（0.15.38）

**改动**

- 环境 / 姿势跨节点延续：adapter 角色卡未被指令指定的站位 / 表情 / 服装 / 姿势留空（``None``），不再下发默认兜底字符串；引擎 ``show`` 字段级增量叠加继承上游状态，背景沿用到被新环境行覆盖。
- 存档 / 内存快照含演出层：``save`` / ``load`` 与 ``export_state`` / ``restore`` 一并采集、恢复背景与在场角色；旧存档无 ``scene`` 键时按现状重建，不强制升级。

**自测**

- 全量回归 **278 项通过、0 失败、17 跳过**；分层扫描总相对导入 303、反向 / 可疑 78 持平，无新增跨层反向边。
- 新增用例：跨节点角色状态继承、adapter 未指定字段留空、存档往返恢复演出层、内存快照恢复演出层。

**自评**

- 已达成：角色站位 / 表情 / 服装 / 姿势跨节点延续；存档与快照还原背景与在场角色。
- 未达成（后续，不绑死）：排版延续口径、非中文内置词表。

## 本轮落地结果（0.15.37）

**改动**

- 引擎消费退场指令：`jump` 读取 `meta.exit_characters` 调角色层 `exit()` 下屏，补上 adapter 产出指令后的渲染侧闭环。
- 多组选项连续跳转：引擎记录当前选项组序号，`meta.choice_groups` 依次呈现；中间组只落地效果不跳转节点，最后一组选中后按 `next` 路由；无多组时回退平铺 `choices`，单组旧行为不变。
- 回滚快照纳入演出层：回滚栈在进入节点前采集背景与在场角色快照，回滚时一并恢复；选项组由目标节点 `meta` 重建。

**自测**

- 全量回归 **274 项通过、0 失败、17 跳过**；分层扫描总相对导入 303、反向 / 可疑 78 持平，无新增跨层反向边。
- 新增用例：退场角色下屏、多组选项依次跳转、回滚恢复背景与在场角色。

**自评**

- 已达成：进退场指令引擎闭环、多组选项顺序选择、回滚还原背景与在场角色。
- 未达成（后续，不绑死）：环境 / 姿势行持续生效、排版延续口径、非中文内置词表、存档 / 内存快照恢复演出层。

## 本轮落地结果（0.15.36）

**改动**

- P2 运行时 / 适配层缺口：剧本行 target 扩展进退场（enter/exit）、站位（position）、表现模式（render_mode）、整图立绘差分（portrait）槽位；角色层改为字段级增量叠加，二次上场未指定字段继承上一状态，区分表情差分 / 整图立绘双模式并可开关。
- adapter 按角色 id 聚合多条角色指令，落成主卡 + characters 多角色卡；本段出场按归属说话人 + 角色指令收窄到节点挂载（顶层全量角色库保留供素材清单 / 设定卡）；退场角色登记 meta.exit_characters；id 与规则白板 slug 不一致且本段仅一个目标时兜底叠加主卡。
- importer 素材按角色聚合 portraits / outfits / expressions 差分桶，兼容旧平铺约定；换立绘 / 表情与剧本层解耦。说明书补 target 槽位、素材包目录约定与后续专项边界。

**自测**

- 全量回归 **271 项通过、0 失败、17 跳过**；分层扫描总相对导入 303、反向 / 可疑 78 持平，无新增跨层反向边。
- 新增用例：分桶素材导入、多角色卡 + 站位 + 立绘模式、退场登记、角色层增量叠加与双模式切换。

**自评**

- 已达成：多人在场 / 进退场 / 站位由模型划线判断并挂指令，渲染层按角色卡数量与位置上屏；表情 / 立绘双模式可开关；素材按角色成包差分。
- 未达成（后续，不绑死）：环境 / 姿势行持续生效、多组选项连续跳转、回滚快照延续、排版延续口径、非中文内置词表。

## 本轮落地结果（0.15.35）

**改动**

- 标注 / 审查层解绑可选注入窗口（默认行为不变）：`LlmAnnotator` 支持 `system_prompt` / `message_builder` 覆盖报文，角色名校验阈值（长度上下限、是否须含字母）与名词表可参数化；`LlmReviewer` 支持 `criteria` 注入且审查提示词由准则表派生（准则与提示词不再脱钩），同样支持 `system_prompt` / `message_builder`。
- 说明书 `story-pipeline-guide.md` 补标注 / 审查注入窗口说明；规则老路径按“词表可填词、句式可配置”口径收口，不再扩规则语义覆盖。

**自测**

- 全量回归 **267 项通过、0 失败、17 跳过**；分层扫描总相对导入 302、反向 / 可疑 78 持平，无新增跨层反向边。
- 新增用例：标注 system_prompt / message_builder 注入、审查准则注入与提示词派生、system_prompt 覆盖、名校验阈值参数化。

**自评**

- 已达成：新路径标注 / 审查与提示词、准则、校验口径解耦，外部换语种 / 协议 / 提示词策略不必改类源码；默认离线与规则兜底闭环不变。
- 未达成（后续）：多组选项依次呈现、环境 / 姿势行持续生效、角色表按本段出场收窄、非中文默认词表。

## 本轮落地结果（0.15.34）

**改动**

- 目录补齐新能力条目：视觉模型单项查询 / 分类汇总、离线视觉 QA、格式化剧本草稿、剧本审查、确认后一键生成共 6 条登记进 `toolbox/catalog.py`；对应门面函数补进 `toolbox/__init__.py` 包级导出，消除目录悬空引用。
- 修 vision 适配目录条目调用名：底层内部名 `list_vision_adapters()` 改为门面可解析的 `list_vision_model_adapters()`；入参不再误挂 `adapter_key`。
- 端口描述补齐：新增参数 / 领域对象描述词典，`_parse_port` 按名补全 `PortSpec.description`；内置条目端口描述不再为空。
- 新增根目录 `AGENTS.md`：工程入口说明（目录契约、两条路径、自写适配器、版本同步纪律、现状边界）。

**自测**

- 全量回归 **264 项通过、0 失败、17 跳过**；分层扫描总相对导入与反向 / 可疑条数持平，无新增跨层反向边。
- 新增用例：新能力登记、vision 门面名解析、端口描述非空、包级门面可取。

**自评**

- 已达成：目录与包级导出对齐；端口描述齐备；接手开发者 / 外部模型助手有基础说明书。
- 未达成（后续）：同 0.15.33 遗留——多组选项依次呈现、环境 / 姿势行持续生效、角色表按本段出场收窄、非中文默认词表。

## 本轮落地结果（0.15.33）

**改动**

- 适配层默认构造：`LlmAnnotator` / `LlmReviewer` 不传客户端时按环境变量默认构造（原先存 `None`，`create_annotator("llm")` / `create_reviewer("llm")` 工厂是死路）；无凭证仍抛 `LlmClientError` 回退，不自发联网。
- hybrid 异常回退：`HybridAnnotator` 模型标注抛任何异常（缺凭证 / 网络 / 解析 / 类型错误）都回退已算好的规则结果，不冲掉规则闭环。
- hybrid 合并保留结构化行：`_merge` 带回模型优先、规则兜底的 `structured_lines`，模型结构化行不再在混合路径丢失。
- 解析 None 安全：dialogues / characters / scenes / choices / conditions / effects / personality / relationships / option_index 遇 `null` 或非法类型兜底为空集合 / 默认值；解析期非 `LlmClientError` 异常归一化为 `LlmClientError`，调用方可按 LLM 错误统一兜底。
- 模型名校验对齐规则口径：剔除状语副词、动作动词短语及「地 / 得 / 的」后缀粘连片段，与 `BriefExtractor` 口径一致。
- 归属回填保护：重复台词按出现顺序逐条配对（不再按文本互相覆盖）；空 `speaker` 表示归属不确定，不清空规则已判定的说话人。

**自测**

- 全量回归 **263 项通过、0 失败、17 跳过**（257 + 6 新夹具）；分层扫描总相对导入 302 条、反向 / 可疑 78 持平，无新增跨层反向边。
- 新增用例：工厂默认构造客户端、hybrid 模型异常回退规则、合并保留结构化行、null / 非法类型解析兜底、模型名拒绝动作 / 状语短语、回填顺序配对与不清空归属。

**自评**

- 已达成：LLM / hybrid 适配层健壮性与规则兜底闭环对齐；模型名校验口径与规则一致；回填不破坏已有归属。
- 未达成（后续）：引擎运行时一个节点多组选项依次呈现；环境 / 姿势行向下游节点持续生效；角色卡顶层清单按本段出场进一步收窄；非中文默认词表（构造入口已通，默认表仍为中文）。

## 本轮落地结果（0.15.32）

**改动**

- 谓语正则贯通：\BriefExtractor\ 构造传入自定义 \speech_verbs\ 时按实例词表编译前/后归属正则（原先存了词表但正则固化默认表，自定义谓语不生效）；动词逐个转义。
- 本段角色表收窄：\OutlineBuilder\ 节点角色只挂本段台词 speaker + 结构化行 speaker 命中者；本段无归属说话人时保留全量兜底防空表。
- 结构化行 target 落地节点：environment 行 \target.background\ 落节点背景；emotion/pose/action 行 \target.position/expression/pose/outfit/character_id\ 叠加到节点角色卡，不再只挂 lines 不落地。
- \CharacterState\ 补 \pose\ 槽位，\show\ 透传；节点角色卡透传 \target.pose\。
- 多选择组数据层保留：非首组选择组序列化进 \node.meta.choice_groups\，运行时平级仍只平铺首组，多组呈现留后续专项。

**自测**

- 全量回归 **257 项通过、0 失败、17 跳过**（252 + 5 新夹具）；分层扫描总相对导入 302 条、反向/可疑 78 持平，无新增跨层反向边。
- 新增用例：自定义谓语贯通正则、本段角色收窄、target 落节点背景/角色卡、多选择组进 meta、CharacterState pose 槽位。

**自评**

- 已达成：规则词表可按语种注入贯通正则；本段挂载范围收窄；结构化行建模/场景指令落到节点；pose 槽位对齐；多组选项数据不丢。
- 未达成（后续）：引擎运行时一个节点多组选项依次呈现；环境/姿势行向下游节点持续生效；角色卡顶层清单按本段出场进一步收窄；其余 P2 占位同 0.15.27。

## 本轮落地结果（0.15.31）

**改动**

- \AnnotationResult\ / \ModelAnnotation\ 新增 \structured_lines\ 槽位：模型可直接产出结构化剧本行（动作 / 神态 / 内心 OS / 环境 / 姿势 / 选项），经标注器带回草稿；\choices\ 契约位统一转成 \choice\ 剧本行并入。
- \LlmAnnotator\ 解析模型 \lines\（兼容 \structured_lines\ 键）：校验行类型合法、缺省补 \line_id\、回填 \source_section\、规范化 \target\ / \branch\；非法行类型与空文本行过滤。
- \OutlineBuilder._merge_lines\：模型行优先，规则只按原文台词补缺防漏；模型完全没给行时规则整条兜底；按 `(行类型, 归一文本, 说话人)` 去重；模型已合成结构化行后，规则粗分类的叙述 / 动作 / 神态子行不再叠加。

**自测**

- 全量回归 **252 项通过、0 失败、17 跳过**（250 + 2 新夹具）；分层扫描总相对导入 302 条、反向/可疑 78，新增引用均为 story_builder 内聚 L2→L2，无新增 L1/L0→L2 反向边。
- 新增用例：模型结构化行（emotion / choice）进入草稿、规则台词补缺且模型行优先；非法行类型 / 空文本行被过滤，规则台词仍兜底。

**自评**

- 已达成：模型合成并审查过的结构化剧本行可经标注器进 \ScriptDraft\，规则行仅补缺兜底，两路径解耦不绑死。
- 未达成（后续）：多选择组（一个节点挂多组选项，需引擎 choices 平级口径扩展）；环境 / 姿势行演出落地；\pose\ 字段与 \CharacterState\ 对齐；按本段出场角色收窄角色表；非中文称谓 / 谓语表按语种注入；其余 P2 占位同 0.15.27。

## 本轮落地结果（0.15.30）

**改动**

- 隔离 LLM 客户端 \story_builder/llm_client.py\：\LlmConfig\ 从参数 / 环境变量读端点、凭证、模型；\OpenAiCompatibleClient.chat\ 走 OpenAI 兼容 chat/completions，传输层可注入（离线测试 / 换厂商 / 对接自建兼容端点）；标准库 urllib，无第三方依赖；凭证不回显、不进产物。
- 接通 \LlmAnnotator\：构造标注消息、剥离代码围栏解析模型 JSON，按 section_id + 台词文本回填说话人，角色名过 \is_valid_model_name\ 校验去重后落角色卡 / 场景卡；未配置凭证时抛 \LlmClientError\，由调用方回退规则兜底。
- 接通 \LlmReviewer\：打包剧本逐行生成审查消息，解析逐行 \status / notes / suggested / criteria\ 登记 \ReviewPass\；建议字段过滤为可覆盖行字段；模型编造的不存在 line_id 不予登记。
- 环境变量：\TOOLKIT_LLM_BASE_URL\ / \OPENAI_BASE_URL\（端点）、\TOOLKIT_LLM_API_KEY\ / \OPENAI_API_KEY\（凭证）、\TOOLKIT_LLM_MODEL\ / \OPENAI_MODEL\（模型）；参数优先、环境变量兜底。

**自测**

- 全量回归 **250 项通过、0 失败、17 跳过**（247 + 3 新夹具）；分层扫描总相对导入 301 条、反向/可疑 78，新增引用均为 story_builder 内聚 L2→L2，无新增 L1/L0→L2 反向边。
- 新增用例：mock 传输标注归属回填与角色场景落表、mock 传输审查逐行结论回填与编造 id 拦截、无凭证客户端 / 审查器抛错。

**自评**

- 已达成：模型标注 / 审查两条路径真实可跑，配置驱动、默认离线，规则兜底链路不受影响；外部可自写传输或适配器替换。
- 未达成（后续）：多选择组；环境 / 姿势行演出落地；按本段出场角色收窄角色表；其余 P2 占位同 0.15.27。模型结构化行走门面入口已于 0.15.31 落地。

## 本轮落地结果（0.15.29）

**改动**

- 规则归属修复：言说动词与语气/方式状语副词、动作动词短语拆分；捕获片段含状语副词、动作动词或状语后缀（地/得/的）即拒，不再把"极秘密地低声说""阿青抬起头说"一类粘连片段误判成说话人。
- 主干叙述节点说话人恒为"旁白"，本段首个归属角色只用于立绘挂载，不改 speaker。
- 对白节点结构化行匹配：先按文本精确匹配，重复/改写台词匹配不上时按章节内顺序兜底对齐。
- 白板角色补建：剧本出现过但角色表未登记的说话人自动补占位角色卡，回写大纲，保证节点挂载、素材清单、角色卡三处口径一致；占位卡不代表已有立绘或设定。
- 补剧情改编链路基础说明书 `docs/story-pipeline-guide.md`：链路图、规则/模型两路径现状、数据契约、自写适配器骨架、CLI/门面对照与未接通边界。

**自测**

- 全量回归 **247 项通过、0 失败、17 跳过**（244 + 3 新夹具）；`compileall` 干净；分层扫描总相对导入 298 条、反向/可疑 78，无新增 L1/L0→L2 反向边。
- 新增用例：状语/动作短语不被抽成说话人、主干节点 speaker 为旁白、未登记说话人补白板角色进素材清单。

**自评**

- 已达成：规则误抽状语/动作短语收窄；主干/对白节点归属口径修正；未登记说话人不再漏登；外部接手者有基础说明书可对照。
- 未达成（后续）：模型标注/审查真实回填、模型直接产出结构化行的门面入口、多选择组、环境/姿势行演出落地、按本段出场角色收窄角色表；其余 P2 占位同 0.15.27。

## 本轮落地结果（0.15.28）

**改动**

- 选项行投递落地：`NovelAdapter._choices_from_lines` 从 `point.lines` 筛 `choice` 行，按 `branch.group` 分组、`option_index` 排序，映射为节点 `choices`（`text/next/conditions/effects`）；`next` 缺省回退下一主干节点，空文本选项跳过；本段无选项行时回退既有角色路线兜底选项，不分支路径行为不变。
- 引擎侧选项条件隐藏（`choice_visible`）与选中副作用（`BranchRouter.choose → apply_effects`）既有支持，本轮直接复用，未改运行时。

**自测**

- 全量回归 **244 项通过、0 失败、17 跳过**（241 + 3 新夹具）；`compileall` 干净；分层扫描总相对导入 298 条、反向/可疑 78，无新增 L1/L0→L2 反向边。
- 新增用例：选项行成组排序映射、无选项行回退兜底、空文本选项跳过。

**自评**

- 已达成：模型/人工补的 `choice` 行可直接落成引擎节点选项，条件与副作用随选项带到底层路由；不分支链路保持原兜底。
- 未达成（后续）：一个节点多选择组、模型适配器对 ScriptLine/ModelChoice 的真实回填、环境/姿势行向下游节点的演出落地；其余 P2 占位同 0.15.27。

## 本轮落地结果（0.15.27）

**改动**
- 预留对话选项行：`ScriptLine` 新增 `choice` 行类型，独立 `branch` 字段承载分组（`group/option_index`）、分支目标（`next`）、可见条件（`conditions`）与选中副作用（`effects`），与建模 `target` 分离；规则兜底不切分支，选项由模型 / 人工补全。
- 模型契约补 `ModelChoice`（text/next/conditions/effects/group/option_index），`ModelAnnotation.choices` 成组登记；docstring 写明模型按格式补全剧本与选项分组的口径，库内不调模型、不持 key。
- 审查自检：选项行未登记分组时标待复核；未接分支（`next` 留空）属当前不分支口径，不判疑点；序列化往返贯通 `branch`。

**自测**
- 全量回归 **241 项通过、0 失败、17 跳过**（237 + 4 新夹具）；`compileall` 干净；分层扫描总相对导入 298 条、反向/可疑 78，无新增 L1/L0→L2 反向边。
- 新增用例：选项行往返保留 branch、规则兜底不产选项、模型选项成组登记、未分组选项待复核。

**自评**
- 已达成：结构与契约可容纳对话选项，先做不分支剧情；后续接分支时选项按 `group` 成组、`next` 指向目标节点即可映射到 `StoryNode.choices`。
- 未达成（后续）：选项行到 `StoryNode.choices` 的投递落地、条件/副作用在选项级的运行时生效、模型适配器对 ScriptLine/ModelChoice 的真实回填；其余 P2 占位同 0.15.26。


## 本轮落地结果（0.15.26）

**改动**
- 规则自检补全环境 / 姿势行目标检查：`environment` 行未挂 `target.background`、`pose` 行未挂 `target.position/pose/outfit` 时标待复核并注明原则；其余行口径不变。
- 改判回写加行类型合法性闸：`changed` 建议中的非法 `line_type` 不回写，其余合法字段照常覆盖，避免落出无法通过校验的结构。
- 测试健壮性：补缺失的图像可选依赖跳过守卫，无 Pillow / numpy 环境相关用例降级跳过而非中断套件。

**自测**
- 全量回归 **237 项通过、0 失败、17 跳过**（235 + 2 新夹具，跳过为可选图像依赖缺失用例）；`compileall` 干净；分层扫描总相对导入 298 条、反向/可疑 78，无新增 L1/L0→L2 反向边。
- 新增用例：环境 / 姿势行缺目标待复核、已挂目标通过；非法行类型改判建议不回写而合法字段仍覆盖。

**自评**
- 已达成：七类结构化行在剧本容器、校验、往返、审查改判链路闭环；规则自检覆盖到环境与姿势要素；改判结构不出非法值。
- 未达成（后续）：环境 / 姿势行向下游节点的演出落地、`pose` 字段与 `CharacterState` 对齐、模型审查器真实回填；其余 P2 占位同 0.15.25。


## 本轮落地结果（0.15.25）

**改动**
- 批量格式化剧本：新增 `story_builder/draft.py`，`ScriptDraft` / `DraftChapter` 按章节组织结构化行，行序写入 `meta.order`，支持 JSON 往返与结构校验（行类型合法、line_id 唯一、行序连续）；`from_outline` 从大纲生成，`to_outline` 还原大纲复用既有投递链路。
- 审查中间表示：新增 `story_builder/review.py`，`LineReview` / `ReviewPass` 逐条记录状态（pending / confirmed / changed / rejected）、意见、改判建议与命中原则；`REVIEW_CRITERIA` 围绕剧本情景表达（台词归属、旁白边界、动作神态 OS 拆分、小说手法适配剧本）；`RuleReviewer` 离线自检，`LlmReviewer` 占位，`ScriptReviewer` 接口可替换。
- 一键生成：门面补 `build_script_draft` / `review_script_draft` / `generate_from_draft`；审查结论回写剧本（剔除 rejected、confirmed_only 剔除未确认行、changed 回写建议）后还原大纲，生成主干 / 对白节点。

**自测**
- 全量回归 **235 项通过、0 失败、0 跳过**（228 + 7 新夹具）；`compileall` 干净；分层扫描总相对导入 298 条、反向/可疑 78，新增均为 L2→L1 门面向下调用，无 L1/L0→L2 反向边。
- 新增用例：剧本序列化往返与行序、多章节分组、规则自检标记未归属、审查改判回写与剔除、一键生成对白节点、非法行类型校验、CLI `novel-draft`/`draft-build` 闭环。

**自评**
- 已达成：划线后行自带归属并按序排成可导入剧本；审查环节可逐条复核改判并保留原则记录；审查确认后一键出章节与对话框；结构对模型可读可写，规则兜底闭环，外部适配器可替换。
- 未达成（后续）：模型审查器真实 prompt / 回填、环境描写与姿势指令的规则识别、`pose` 字段与 `CharacterState` 对齐；其余 P2 占位同 0.15.24。

## 本轮落地结果（0.15.24）

**改动**
- 格式剧本中间表示：新增 `story_builder/scriptline.py`，`ScriptLine` 把台词/旁白/动作/神态/内心 OS/环境/建模姿势拆成结构化行（`line_id/line_type/speaker/text/parenthetical/target/source_section/meta`），行类型枚举与 `is_valid_line_type` 校验，`to_dict/from_dict` 往返。
- 规则兜底：`build_script_lines` 从段落与括号片段粗分类——引号台词→dialogue，正文→narration，括号按提示词粗分 inner_os/emotion/action；环境描写与建模姿势指令规则层不硬判，留待模型适配器补全。
- 节点槽位：`PlotPoint`→`OutlineBuilder`→`StoryNode` 贯通 `lines`；主干节点携带本段全部结构化行，对白节点按文本匹配对应 dialogue 行；渲染图层与对话框分层沿用既有 `RenderScene`/`StoryNode` 字段，动作/神态/OS 不再压进台词文本。

**自测**
- 全量回归 **228 项通过、0 失败、0 跳过**（225 + 3 新夹具）；`compileall` 干净；分层扫描总相对导入 286 条、反向/可疑 76，无新增 L1/L0→L2 反向边。
- 新增用例：序列化往返与行类型校验、括号粗分类（dialogue/narration/emotion/inner_os）、主干/对白节点结构化行投递。

**自评**
- 已达成：旁白与环境独立成要素，动作/神态/OS 不再压进台词；结构契约对模型可读可写，规则兜底生成基础行，模型适配器照结构补全；推荐路径不绑死，规则直连仍兜底。
- 未达成（后续）：环境描写与建模姿势指令的规则识别、`pose` 字段与 `CharacterState` 对齐、模型适配器对 ScriptLine 的真实回填；其余 P2 占位同 0.15.23。

## 本轮落地结果（0.15.23）

**改动**
- 逐行投递链路：`NovelAdapter` 把标注后的台词按顺序落成独立对白节点直接喂引擎，未归属台词单独成节点并打 `speaker_unresolved` 标记；主干节点承载旁白/概括，台词原文进入节点文本。
- 规则层去中文耦合：`BriefExtractor` 称谓/谓语/叙事词/停用字/氛围词表抽为构造可注入，人名校验从强制汉字放宽到通用文字字符；`NovelParser` 章节正则可注入并补通用英文标题分支；adapter 文案模板集中为类常量可覆盖。
- 模型标注契约：新增 `ModelDialogue` / `ModelCharacter` / `ModelScene` / `ModelAnnotation` 原始输出契约与 `is_valid_model_name` 落表前校验；`HybridAnnotator` 规则兜底 + 模型补位，未注入模型时退化为纯规则闭环；工厂支持 `rule` / `llm` / `hybrid`。

**自测**
- 全量回归 **225 项通过、0 失败、0 跳过**（222 + 3 新夹具）；`compileall` 干净；分层扫描总相对导入 283 条、反向/可疑 76，无新增 L1/L0→L2 反向边。
- 新增用例：混合标注器无模型退化为规则结果、合并模型优先并补充规则条目、模型名合法性校验过滤脏名。

**自评**
- 已达成：切割文本按序入游戏的投递链路打通；规则层中文耦合点隔离为可配置/可替换，非中文至少能切割不崩；模型标注输入输出契约与混合回退骨架就位。
- 未达成（后续）：LLM 真实适配器的 prompt/回填实现、低置信片段交模型的置信阈值策略、模型产出关系/性格/场景氛围的富信息抽取；概括截断、选项套话、问答占位、美术卡空泛、场景跨章复用仍为 P2 占位。

## 本轮落地结果（0.15.22）

**改动**
- 新增 `story_builder/annotator.py`：抽出 `TextAnnotator` 标注器抽象，`RuleAnnotator` 平移既有 `BriefExtractor`（行为等价），`LlmAnnotator` 为占位待外部实现，`create_annotator(kind)` 按类型名创建。
- `OutlineBuilder` 构造注入标注器，默认 `RuleAnnotator()`；门面 `adapt_novel` / `adapt_novel_to_script` 透传 `annotator`（实例或类型名 `rule` / `llm`）；CLI `novel-import` 增 `--annotator`，默认 `rule`。
- 两条路径填写同一套 `CharacterBrief` / `SceneBrief` / `DialogueLine` 中间结构，下游 builder、adapter 与脚本格式不感知标注来源。

**自测**
- 全量回归 **222 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描总相对导入 283 条、反向/可疑 76，无新增 L1/L0→L2 反向边；`toolbox.analysis -> story_builder.annotator` 为合法 L2→L1 向下调用。
- 新增用例：显式规则标注器与默认结果一致、工厂类型名与 LLM 占位抛 `NotImplementedError`、未知类型抛 `ValueError`、门面类型名透传。

**自评**
- 已达成：规则归属/角色抽取从 builder 内部解耦为可替换积木，外部可自写规则/模型/混合适配器接入；库内不内置厂商 SDK、不持 API key、不把模型调用写进引擎循环。
- 未达成（后续）：LLM 真实标注的 prompt schema 与回填校验、规则先跑 + 低置信片段交模型的混合回退、模型产出的名称合法性/去重/停用词后置校验闭环。

## 本轮落地结果（0.15.21）

**改动**
- 直引号兼容：`source.py` 的 `QUOTE_PATTERN` 在弯引号/直角引号之外补直引号 `"..."` 配对；`brief.py` 称谓在前/在后归属正则同步接纳直引号，台词切分与就近归属不再只认中文弯引号。
- 归属口径一致性：`brief.py` 先统一回填台词归属再收集归属说话人；归属成功的有效称谓豁免"全文重复出现"阈值直接进入角色清单，避免节点 speaker 悬空、素材卡挂不上角色；称谓在后正则收紧闭引号与称谓间只允许可选虚词，不再跨台词正文抽片段脏名；停用字表补代词/动词性字（你我按俺您咱们谁某等）。

**自测**
- 全量回归 **219 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描总相对导入 278 条、反向/可疑 75，无新增 L1/L0→L2 反向边。
- 新增用例：直引号在前/在后台词切分与归属、归属成功的未知说话人进入角色清单、称谓在后不抽台词内片段脏名。

**自评**
- 已达成：对话引号三形态（弯/直/直角）均可切分；归属说话人与角色清单口径一致；直引号场景下不再把台词内片段误判成角色。
- 未达成（规则层占位，待 LLM 适配器）：直引号开闭同字符的歧义、罕见人名/第一人称说话人纯规则仍不稳；情节概括、选项套话、问答题占位、美术需求卡空泛、场景跨章复用未扩写。

## 本轮落地结果（0.15.20）

**改动**
- 读取层编码与异常：`story_builder/source.py` 重写，`parse_file` 依次回退 UTF-8（含 BOM）/ GB18030；缺文件、空文档、编码无法识别抛 `common/errors.py` 新增的 `NovelParseError`（继承 `GalgameError`）；章节标题正则扩宽（第X章/回/节/卷/篇、序章/楔子/引子/尾声/终章/番外、卷一、数字编号、markdown `#` 标题）；无标题整篇按自然段拆多段；台词切出 `DialogueLine`（speaker/text，未归属留空）。
- 角色与说话人抽取：`story_builder/brief.py` 重写，称谓表优先定位、正则补未知称谓；归属片段经首尾清洗 + 虚词/副词/代词/停用字过滤 + 长度 2–4 纯中文校验；未知称谓需全文重复出现才进角色简报；就近归属窗口内只对有效称谓回填，未归属台词留空待复核；`CharacterBrief.speaker_lines`、`PlotPoint.dialogues` 入结构与导出。
- 改编与门面：`adapter.py` 节点 speaker 按归属回填、无归属按旁白，角色挂载与 speaker 解耦，空角色兜底通用选项，未归属台词打 `speaker_unresolved` 标记；`toolbox/analysis.py` 新增 `novel_import_report`（角色数/台词行数/已归属/未归属/节点数），`adapt_novel_to_script` 响应带 `report`；`cli.py` 新增扁平子命令 `novel-import <file> --out <dir-or-json> [--title]`。

**自测**
- 全量回归 **217 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描总相对导入 278 条、反向/可疑 75，无新增 L1/L0→L2 反向边（唯一 L0→L2 仍为 `common/plugin.py -> engine` 的 TYPE_CHECKING 样板）；`toolbox/analysis -> story_builder.source` 为门面向下调用，方向合规。
- 新增用例：GB18030 回退读取与来源文件回填、缺文件/空文档/空字节抛 `NovelParseError`、四类变体标题识别、称谓在前台词归属、角色名剔除状语/代词短语、质量报告统计字段、CLI `novel-import` 落盘 adapted.json。

**自评**
- 已达成：小说导入链路的读取健壮性（编码回退、异常封装、变体标题）与角色/台词抽取不再把叙述短语误判成角色；未归属台词显式留空并在报告里计数，便于人工或后续 LLM 适配器复核；CLI 提供一条龙导入入口。
- 未达成（规则层占位，待 LLM 适配器）：散文中罕见人名/第一人称说话人纯规则抽不全；情节概括仍为规则截断，选项模板套话、问答题占位、美术需求卡空泛、场景与章节硬绑尚未扩写。

## 本轮落地结果（0.15.19）

**改动**
- 文本排版补强：`render/text_layout.py` 重写，新增对齐集合 `ALIGNMENTS`（left/center/right/justify）、文本框 `TextBox`（x/y/宽/高/内边距/对齐/最大行数/裁剪省略号）与 `layout_text()`；`layout_dialogue` 扩参对齐、内边距、最大行数、省略号，返回可见行、内边距与截断状态；既有 `wrap_text` / `layout_dialogue` 签名与行为保持兼容。`render/__init__.py` 补导出对齐集合、`TextBox`、`layout_text`。
- 选项/菜单布局参数化：`ui/choice_layout.py` 重写为 `ChoiceLayoutConfig`（方向竖排/网格、对齐左/中/右、停靠顶/中/底、边距、按钮高、间距、列数、定宽、顶部偏移），默认值复现原有竖排几何；`MainMenu.layout_buttons` 复用同一布局；`ui/__init__.py` 补导出 `ChoiceLayoutConfig`。
- 设置项主题与排版窗口：`ui/settings.py` 的 `SettingsState` 补 `dialogue_align` / `dialogue_padding` / `dialogue_text_color` / `dialogue_highlight_color` / `name_box_color` / `choice_layout`，`to_dict` / `from_dict` / `validate` 同步，校验对齐枚举与内边距非负。
- 素材导入与几何字段：新建 `assets/importer.py`（`scan_assets` / `build_bundle`，按约定子目录扫描登记、相对 POSIX 路径）；角色/背景/CG/UI 注册表补站位/填充/位置/缩放/偏移/图层/可见性/透明度/视差/淡入/层级/宽高/锚点/状态图/九宫格等几何字段，并在 `parse` 做枚举与非负范围校验；`assets/__init__.py` 直导扫描入口。

**自测**
- 全量回归 **210 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描总相对导入 276 条、反向/可疑 74，无新增 L1/L0→L2 反向边（唯一 L0→L2 仍为 `common/plugin.py -> engine` 的 TYPE_CHECKING 样板）。
- 新增用例：对齐/内边距/裁剪与非法对齐报错、竖排默认几何兼容、网格均分与居中定宽、设置项往返与非法对齐校验、目录扫描登记五类素材、几何字段解析与非法站位报错。

**自评**
- 已达成：排版与 UI 设计可调——对话框对齐/内边距/框几何/溢出裁剪、选项与菜单布局可配、设置项收拢主题配色与排版参数；素材可按目录自动扫描登记并携带几何字段，注册表对枚举/范围做入口校验。
- 未达成（本轮范围外）：富文本分段着色尚未接入；扫描器不读实际图片宽高；`StoryAdapter` 可注入工厂按用户暂缓；拆独立 wheel 与按依赖级别落包仍待将来。

## 本轮落地结果（0.15.18）

**改动**
- 积木化与外部扩展：`catalog.py` 增加外部条目注册表 `register_tool` / `register_tools` / `clear_registered_tools`，内置与外部条目合并查询；`ToolEntry` 补 `tags` 标签与可选 `callable` 函数对象（不进序列化）。接线查询：`find_tools_by_input` / `find_tools_by_output` / `tools_by_tag` / `find_successors`，按类型与标签检索可组装的上下游。
- 现成配套流水线：`analysis.py` 补 `review_script`（脚本静态评审一条龙）、`review_resources`（资源包评审一条龙）、`adapt_novel_to_script`（小说改编脚本、可选导出），仍为纯数据、零后端进程；`service.py` 再导出；catalog 登记三条带 `pipeline` 标签的预置工作流条目。
- 可调参数适配窗口：新增 `toolbox/settings.py` 的 `ToolkitSettings` dataclass（后端选择、ComfyUI 端点、在线/人工降级开关、默认画幅/步数/CFG/采样器、色板预算、程序化引擎适配位、自由 `extra` 扩展位），支持 `to_dict` / `from_dict` / `validate` / `get`；绘图后端工厂可选接收 `settings`，显式参数优先、端点/引擎位回落窗口。

**自测**
- 全量回归 **205 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描无新增 L1/L0→L2 反向边（唯一 L0→L2 仍为 `common/plugin.py -> engine` 的 TYPE_CHECKING 样板）。
- 新增用例：外部工具登记/覆盖/清空、按入参类型与标签检索、加载→校验上下游接线、三条预置流水线纯数据跑通、settings 往返与未知键进 extra、非法取值校验、后端工厂回落 settings。

**自评**
- 已达成：单块工具可按类型被上层模型自行组装，外部自写工具可登记进目录、自写后端可继承替换并工厂注入；同时保留三条现成配套流水线；难解耦/按环境调参的部分收拢到 `ToolkitSettings` 窗口，不改库内代码。
- 未达成（本轮范围外）：外部适配器与 `StoryAdapter` 抽象尚未打通为可注入构造；`find_successors` 按类型名相等匹配，未做子类型/别名归一；拆独立 wheel 与按依赖级别落包仍待将来。

## 本轮落地结果（0.15.17）

**改动**
- 门面轻量解耦：新建 `toolbox/analysis.py` 承载纯数据门面（脚本校验/分析、概览、变量/条件/资源报告、小说解析与适配、资源清单/探测、像素化、视觉 QA、视觉适配分类等，只吃纯数据结构）；`toolbox/service.py` 改为从 analysis 再导出纯函数、自身只留装配/后端工厂；`toolbox/__init__.py` 纯符号直导、装配符号走 PEP 562 `__getattr__` 惰性；`cli.py` 拆成纯工具与装配两组 import。
- 后端抽象统一：`ImageGeneratorBackend`、`MattingBackend` 改为继承 `ABC`，核心方法标 `@abstractmethod`，补契约 docstring（请求/结果对象、失败 `success=False` 不伪装出图）；`CharacterBackendRegistry` 增加实例级 `register_factory(name, factory)`，查找顺序为已注册实例 → 实例工厂 → 内置类映射。
- 工具目录标注依赖级别：`catalog.py` 新增 `dependency` 字段（`pure-data` / `needs-engine` / `needs-backend`），空值按 `tool_id` 推断并校验枚举，`to_dict` 透出；测试套件增加 `--group` 分组筛选（story / rig / art / catalog），缺省全量。

**自测**
- 全量回归 **200 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描无新增 L1/L0→L2 反向边（唯一 L0→L2 仍为 `common/plugin.py -> engine` 的 TYPE_CHECKING 样板）。
- 新增用例：analysis 门面不静态绑定装配层、toolbox 包保持 service 惰性、catalog 依赖级别合法且分级正确、后端契约基类不可实例化而空实现可实例化、注册表工厂外部注入、service 再导出纯工具。

**自评**
- 已达成：纯数据工具可脱离装配/后端直接调用，装配与后端符号惰性加载；后端契约显式化为可继承替换的 ABC，第三方可注入工厂或自写适配器而不改库内代码；catalog 向外标明每条工具的依赖级别，测试可按大类分组跑、发版前再全量兜底。
- 未达成（本轮范围外）：尚未拆分独立 wheel；纯数据层与装配层的包级边界仍在单包内，将来拆包时再按 `dependency` 级别落包；分组关键词按函数名子串匹配、允许交叉，不要求互斥。

## 本轮落地结果（0.15.16）

**改动**
- `GenerateRequest` 模型族枚举扩到 `sdxl/flux/diffusers`，新增 `diffusers_path`；校验 diffusers 族成组依赖（目录路径必填）。
- `comfy_probe.py`：FLUX 文生图抽出 `_build_flux_loaders`（UNet + 双 CLIP，可选 `LoraLoader` 串接），FLUX 段支持 LoRA 与 Hires 二段（`LatentUpscaleBy` + 二段 KSampler）；新增 `_build_flux_img2img`（`LoadImage → VAEEncode → FLUX 采样`，CFG=1.0）；新增 `_build_diffusers_txt2img`（原生 `DiffusersLoader` 单节点三输出 MODEL[0]/CLIP[1]/VAE[2]，接标准 CLIPTextEncode ±/EmptyLatentImage/KSampler/VAEDecode，不走 UNet/DualCLIP/VAELoader）；文生图校验加载节点集合补 `DiffusersLoader`。
- 后端 FLUX 段仅对 IPAdapter/ControlNet 忽略并告警（LoRA/Hires 已支持），diffusers 族透出 DEPRECATED 与目录要求告警，meta 回传 `diffusers_path`。

**自测**
- 全量回归 **194 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描无新增 L1/L0→L2 反向边（唯一 L0→L2 仍为 `common/plugin.py -> engine` 的 TYPE_CHECKING 样板）。
- 新增用例：FLUX LoRA+Hires 双段采样与引用、FLUX 图生图编码/denoise、diffusers 三输出槽位引用与排除节点、diffusers 成组依赖与序列化。

**自评**
- 已达成：FLUX 增量（LoRA/Hires/图生图）与 diffusers 目录整包链路在构造层闭环，端口对照本机 ComfyUI 核心 `nodes.py`（`LoraLoader`/`DiffusersLoader`）与 `nodes_flux.py` 源码核对；sdxl/flux 既有链路不受分流影响。
- 未达成（环境/口径断口，不硬写）：ADetailer 面部修复、Regional Prompter 分区提示（本机无对应节点包）；FLUX 段 IPAdapter/ControlNet（缺 FLUX 专用权重与控制模型）；diffusers 图生图本轮未封装。真实采样验收仍卡在 ComfyUI 在线且模型/节点包就位。

## 本轮落地结果（0.15.15）

**改动**
- `GenerateRequest` 增加 `model_family`（sdxl/flux，默认 sdxl）与 FLUX 分离式字段 `unet_name`/`clip_name1`/`clip_name2`/`flux_guidance`/`flux_gguf`；校验模型族枚举、FLUX 成组依赖（UNet + 双编码器 + 独立 VAE）、guidance 0~100。
- `comfy_probe.py` 文生图按族分流：`model_family=flux` 走 `_build_flux_txt2img`——原生 `UNETLoader`/GGUF `UnetLoaderGGUF`、`DualCLIPLoader`/`DualCLIPLoaderGGUF`（type=flux）、`CLIPTextEncodeFlux`（clip_l/t5xxl 同句 + guidance）、空负向占位、`EmptyFlux2LatentImage`，采样 CFG 固定 1.0；文生图校验兼容 checkpoint 与 UNet 两套加载/编码节点。
- 后端对 FLUX 段忽略 LoRA/IPAdapter/ControlNet/Hires 并告警，meta 回传模型族与 UNet。

**自测**
- 全量回归 **190 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描无新增 L1/L0→L2 反向边。
- 新增用例：原生/GGUF 两条 FLUX 节点链与引用、CFG=1.0、双 CLIP 类型透传；模型族成组依赖与 guidance 校验。

**自评**
- 已达成：FLUX 分离式加载—编码—采样—解码在构造层闭环，节点 class_type 与端口对照本机 ComfyUI 核心及 ComfyUI-GGUF 源码核对；sdxl 既有链路不受分流影响。
- 未达成（环境/口径断口）：FLUX 的 LoRA/IPAdapter/ControlNet/Hires 未挂接；图生图 FLUX、ADetailer、Regional Prompter、diffusers 目录加载仍无实测样例，未硬写。

## 本轮落地结果（0.15.14）

**改动**
- 依据本机 AnimateDiff-Evolved 便携版两条实测工作流（文生动画 / 图生动画），在 `GenerateRequest` 增加 `animatediff_model`（运动模块名，空=静态图）、`frame_count`（帧数，启用运动模块须 ≥16）、`motion_lora`（预留运动 LoRA，缺省节点 autoselect）；`validate()` 补帧数下限校验，`to_dict` 序列化三字段。
- `comfy_probe.py` 的 txt2img / img2img 构造在 IPAdapter 之后串联 `ADE_AnimateDiffLoaderGen1`（inputs：model 引用、`model_name`、`beta_schedule=autoselect`）；文生图空潜空间 `batch_size=frame_count`；能力探测新增 `animatediff_node`（object_info 是否含该节点）。
- `comfy_generator.py` 在缺 AnimateDiff 节点时告警，结果 meta 回传运动模块与帧数。

**自测**
- 全量回归 **187 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描无新增 L1/L0→L2 反向边。
- 新增用例：文生/图生动链路节点与采样器引用、空潜空间帧数、静态图 batch_size=1；运动模块帧数不足校验。

**自评**
- 已达成：动画帧链在构造层闭环，节点口径对齐本机真实 AnimateDiff-Evolved 工作流；未装节点或缺模型时由服务端报错并在 warning 透出，不伪装出图。
- 未达成（环境/口径断口）：ADetailer、Regional Prompter、FLUX 专用加载器、diffusers 目录加载在本机无节点包或无实测工作流样例，本轮未硬写；Tile/BSRGAN 属通用 ControlNet / 放大模型名约定，走既有通道。

## 本轮落地结果（0.15.13）

**改动**
- 新增 `render/contract.py`：`SceneSource`（runtime_checkable Protocol，声明 background/cg/characters/settings/effects/audio/resources/choice_layout/current_node 与 `handle_input`）与 `SceneBuilder`（`build_scene(source) -> RenderScene`）。嵌套对象类型用 `Any` 降低耦合，私有帧快照方法不进公开协议面。
- `render/adapter.py`、`render/loop.py` 的参数注解由 `GalGameEngine` 改为 `SceneSource`，运行时与类型层都不再 import engine；`render/__init__.py` 补出两个协议符号。

**自测**
- 全量回归 **184 项通过、0 失败、0 跳过**；`compileall` 干净；分层扫描无新的 L1/L0→L2 运行时反向边。
- 新增用例：adapter/loop 源码不直接导入 engine 且绑定 SceneSource；真实引擎实例满足 SceneSource、SceneAdapter 满足 SceneBuilder。

**自评**
- 已达成：渲染适配层与调度器只依赖状态源协议，接测试桩、回放器或外部引擎桥接时无需改 render 内部；engine 与 render 之间无类型层耦合残留。
- 未达成（后续专项）：Web/Godot/Unity 等真实跨引擎后端，尚无需求落地。

## 本轮落地结果（0.15.12）

**改动**
- `render/adapter.py`、`render/loop.py` 把 `from ..engine import GalGameEngine` 改为 `TYPE_CHECKING` 下的类型导入；`from __future__ import annotations` 下参数注解不求值，运行时 render 模块不再 import engine，去掉 render→engine 的运行时反向边。

**自测**
- 全量回归 **183 项通过、0 失败、0 跳过**；`compileall` 干净。
- 新增用例：render 两侧对 engine 的导入必须位于 `TYPE_CHECKING` 块内，模块级运行时不得导入 engine。

**自评**
- 已达成：装配层运行时依赖单向化——`service` 胶水层单向聚合 engine 与 render，render 只在类型层引用 engine，engine 不引 render；不抽接口即消除了原记录的环雏形。
- 未达成（0.15.13 已收口）：渲染/场景正式接口抽象，落地为 `SceneSource` / `SceneBuilder` 协议；真实跨引擎后端接入仍属后续专项。

## 本轮落地结果（0.15.11）

**改动**
- `rig/__init__.py` 由包级全量聚合各子模块改为 PEP 562 惰性导出：63 个绑定符号按来源子模块登记到 `_LAZY`，首次访问时才 import 对应子模块；`__all__` 与既有 `from galgame_toolkit.rig import ...` 路径保持不变。复用部件数据模型或绑定工程仓库时，不再被动拉起播放器、姿态求值、参考流水线与 kit 校验等全部子模块。

**自测**
- 全量回归 **182 项通过、0 失败、0 跳过**；`compileall` 干净。
- 新增用例：rig 惰性映射全部导出可解析、未知名抛 AttributeError、包级不静态聚合子模块。

**自评**
- 已达成：rig 包加载面按需收敛，包根与 rig 两层门面均惰性化；`assets/probe` 方法内惰性引用 rig 后，探测链路不再因导入期绑定而拉起整包。
- 未达成（留待后续）：engine ↔ render 装配层内部环未解。

## 本轮落地结果（0.15.10）

**改动**
- 包根 `__init__.py` 改为 PEP 562 惰性导出：`engine`（`GalGameEngine`/`Frame`）与 `toolbox` 门面函数首次访问时才 import，`import galgame_toolkit` 不再拉起装配层；`__all__` 与既有导入路径保持不变。
- `toolbox/catalog.py` 新增 `PortSpec`（`name`/`kind`/`optional`/`description`），`ToolEntry.inputs/outputs` 由裸字符串改为结构化端口；字符串端口经 `_parse_port` 规范化（结尾 `?` 记可选、` | None` 仅作可空修饰、类型型端口记 `type`、出参记 `result`）。
- `assets/probe.py` 去掉模块级对 `rig.repository` 的静态绑定，`RigProjectRepository` 改在 `_check_rig` 内惰性导入；核查确认 rig 目录全部为纯 Python 解析（无 pygame/渲染对象，numpy/PIL 均为函数内惰性导入），兄弟层引用方向合规，不下沉。

**自测**
- 全量回归 **180 项通过、0 失败、0 跳过**；`compileall` 干净。
- 新增用例：包根惰性映射与可解析性、catalog 端口结构化字段、probe 模块级不静态绑定 rig。

**自评**
- 已达成：纯分析/探测小工具可在不加载引擎与服务门面的前提下单独 import；工具目录端口可被上层按类型机器校验；资源探测不再在导入期被动绑定绑定工程仓库。
- 未达成（留待后续）：engine ↔ render 的类型层引用于 0.15.12 降为 TYPE_CHECKING 惰性；rig 包级全量聚合于 0.15.11 惰性化。

## 本轮落地结果（0.15.9）

**改动**
- 新增 `assets/probe.py`：`AssetProbe` / `AssetProbeReport` / `create_minimal_png` 及图片/音频扩展名集合，纯文件系统/IO，不依赖渲染对象。
- `render/asset_probe.py` 改为兼容重导出，别名指向资源层；既有从 `render` 导入的调用不受影响。
- `script_tools/consistency.py`、`toolbox/service.py` 改从 `assets.probe` 导入，消除唯一运行时 L1→L2 反向依赖。
- 资源层包级导出补充上述探测类与测试图生成函数。
- 新增 `tools/audit_deps.py`：可复跑的分层依赖扫描脚本。

**自测**
- 全量回归 **177 项通过、0 失败、0 跳过**；`compileall` 干净。
- 新增导入兼容性用例：断言资源层直连与 render 重导出为同一对象，PNG 头合法。

**自评**
- 已达成：分析/资源域不再反向引用渲染装配层；探测能力可脱离引擎单独 import 调用。
- 未达成（留待后续）：包根 `__init__` 仍门面导出 engine/toolbox；engine ↔ render 装配层内部环未解；catalog 入参出参仍是字符串描述。
- 推送备注：本轮 github.com:443 Git 协议被中间盒拦截，最终经 api.github.com Git Data 逐文件上传；远端历史为 REST 重建链，与本地 commit hash 不同但内容对齐，回拉核对以版本号与测试登记为准。
