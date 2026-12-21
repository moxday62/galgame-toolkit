# AGENTS.md — 接手本仓库的开发者 / 外部模型助手须知

> 本文件是仓库的**工程入口说明**：讲清怎么跑测试与审计、目录契约怎么读、两条剧情路径怎么拼、
> 外部适配器怎么接，以及哪些仍是占位 / 降级路径。剧情改编链路的完整细节见
> [`docs/story-pipeline-guide.md`](docs/story-pipeline-guide.md)，依赖分层见
> [`docs/dependency-audit.md`](docs/dependency-audit.md)。

## 1. 仓库定位与纪律

本工具库是一组**解耦的小工具积木**：规则兜底链路离线可跑；模型（LLM）适配链路提供可选的
OpenAI 兼容客户端，**配置驱动、默认离线**。

- **不内置模型与 key**：库内只提供可选客户端，凭证只从构造参数或环境变量读取，不写进代码、清单、日志或产物。
- **缺凭证回退规则**：标注 / 审查未配置凭证时抛 `LlmClientError`，由调用方回退规则兜底，规则链路不受影响。
- **不伪装产物**：绘图 / 抠图后端不可用或未接入时，返回失败与警告，不生成占位图、不冒充已完成。
- **积木间靠中间结构对接**：不强求走完整流水线；外部可直接构造 `ScriptDraft` / `SourceDocument` 等对象喂给下游。

## 2. 目录结构

| 目录 / 模块 | 职责 |
| --- | --- |
| `core/` | 剧情脚本数据模型（节点、选项、条件、变量、资源引用） |
| `events/` | 引擎输入事件归一化 |
| `visual/` | 离线视觉 QA（孤立像素、色数预算）与像素化度量 |
| `assets/` | 资源包登记、素材探测、抠图 / 绘图后端适配、视觉模型适配表、程序化合成短音效（SE）、音频 / 音乐 / 语音外部工具适配、treegen 附属工具门面 |
| `rig/` | 角色部件、网格、面部动作、姿态求值与动作片段 |
| `render/` | 引擎状态到渲染场景的适配、部件分层绘制、后端注册表 |
| `script_tools/` | 脚本校验、结构分析、条件 / 变量 / 资源报告、一致性检查 |
| `story_builder/` | 小说解析、标注 / 审查抽象、大纲、结构化行、草稿、改编与导出 |
| `toolbox/` | 纯数据门面（`analysis.py`）、装配门面（`service.py`）、工具目录契约（`catalog.py`）、适配窗口（`settings.py`） |
| `engine.py` | 运行时装配核心 |
| `mcp/` | MCP 接入层：目录工具筛选、JSON Schema、门面分发与 SDK 惰性绑定 |
| `cli.py` | 命令行入口 |
| `tests/run_tests.py` | 自登记测试套件（无 pytest） |
| `tools/audit_deps.py` | 包内相对导入与反向依赖审计脚本 |

## 3. 快速命令

```powershell
# 全量回归（无 pytest；新测试须既写函数体又登记进 main() 内 tests 列表）
python tests/run_tests.py

# 依赖方向审计（分层 / 反向边扫描）
python tools/audit_deps.py

# 命令行总览
python -m galgame_toolkit.cli --help
```

测试约定：断言用 `assert_true(condition, message)`；需要隔离的外部注册用 `register_tool` 后在 `finally` 里
`clear_registered_tools()`；可选图像依赖（Pillow / numpy）缺失时用守卫降级为跳过，不视为失败。

## 4. 工具目录契约（`toolbox/catalog.py`）

目录把可调用工具登记成机器可读索引，上层模型 / CLI / 外部服务先查目录再选工具。

- **条目**：`ToolEntry(tool_id, group, label, python_call, cli_command, inputs, outputs, shared_pipeline, description, ...)`。
- **端口**：`PortSpec(name, kind, optional, description)`；`kind` 为 `param`（普通参数）/ `type`（领域对象入参）/ `result`（报告或产物出参）。
  目录内置条目可只写字符串端口名，`_parse_port` 会按名匹配内置描述词典补全；条目也可直接传 `PortSpec` 显式覆盖描述。
- **依赖级别**：`pure-data`（纯数据 / 本地文件，零引擎零后端）/ `needs-engine`（需运行中引擎实例）/ `needs-backend`（需外部后端进程或服务）。
- **分组与流水线**：`group` 为 story / assets / rig / render / adapter / ui；`shared_pipeline` 把同一条链路的工具串起来。
- **外部注册**：`register_tool` / `register_tools` 把自写函数登记进目录，与内置条目合并查询；同 `tool_id` 外部条目覆盖内置。
- **接线查询**：`find_tools_by_input(type)` / `find_tools_by_output(type)` / `find_successors(tool_id)` / `tools_by_tag(tag)` 用于推断上下游可接什么。

### 4.1 包级调用名必须可解析

目录条目 `python_call` 写的函数名，应能从 `galgame_toolkit.toolbox` 包级取到：纯数据门面在
`analysis.py` 并在 `toolbox/__init__.py` 显式导出；装配门面在 `service.py` 惰性加载。**新增目录条目时，
确认对应符号已进包级导出**，避免出现"目录里有条目、顶层解析不到"的悬空引用。

### 4.2 目录与适配解耦

目录只登记"能力与端口"，不绑死具体适配器实现。外部可以：
- 自写标注器 / 审查器实现对应抽象接口，注入门面函数；
- 自写后端并经 `register_tool` 登记进目录；
- 直接构造中间结构（`ScriptDraft` 等）跳过解析 / 标注环节。

## 5. 两条剧情路径

同一套中间结构在两条路径间复用，下游 builder / adapter / exporter 不感知标注来源。

```text
小说原文 → NovelParser → SourceDocument
  → TextAnnotator.annotate（规则 RuleAnnotator / 模型 LlmAnnotator / 混合 HybridAnnotator）
  → OutlineBuilder → ScriptDraft（章节 + 有序结构化行，可 JSON 往返）
  → ScriptReviewer.review（规则 RuleReviewer / 模型 LlmReviewer）→ ReviewPass
  → generate_from_draft / NovelAdapter → StoryScript → StoryExporter → JSON 剧本 + Manifest
```

- **规则路径**：离线闭环，归属拿不准的台词留空，不伪造角色。
- **模型路径**：可选 OpenAI 兼容客户端；默认离线，凭证参数 / 环境变量注入，不回显、不进产物。
- **直接构造**：模型 / 人工改完的 `ScriptDraft` 可序列化 JSON，读回后 `generate_from_draft` 一键生成章节与对话框节点。

结构化行八类：`dialogue` / `narration` / `action` / `emotion` / `inner_os` / `environment` / `pose` / `choice`；
`target`（建模 / 场景指令）与 `branch`（分支路由）分离填写。契约细节见 guide 第 5 节。

## 6. 自写适配器怎么接

### 6.1 标注适配器

协议报文与 OpenAI 兼容协议不同时，实现 `TextAnnotator`：

```python
from galgame_toolkit.story_builder import TextAnnotator, AnnotationResult, SourceSection

class MyLlmAnnotator(TextAnnotator):
    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        # 按 ModelAnnotation 契约组织输出；不确定的 speaker 留空；映射成 CharacterBrief / SceneBrief
        ...
```

注入：`adapt_novel(document, annotator=MyLlmAnnotator())` 或门面 `build_script_draft(document, annotator=...)`。

### 6.2 审查适配器

实现 `ScriptReviewer`，`review(draft) -> ReviewPass`；通过写 `confirmed`，需改判写 `changed` + `suggested`，
不采纳写 `rejected`。注入：`review_script_draft(draft, reviewer=MyLlmReviewer())`。

### 6.3 后端 / 工具登记

自写后端可经 `catalog.register_tool(ToolEntry(...))` 登记进目录，供接线查询与编排检索。

## 7. 版本同步纪律

改动影响对外行为时，版本号三处必须一致：

- `pyproject.toml` 的 `version`
- `galgame_toolkit/__init__.py` 的 `__version__`
- `README.md` 顶部"当前版本"

并在 `docs/dependency-audit.md` 顶部按版本倒序补一节"本轮落地结果"（改动 / 自测 / 自评）。

## 8. 现状边界（勿当成已实现）

- 模型标注 / 审查已接通，默认离线、缺凭证回退规则；规则归属对罕见人名、第一人称、跨句指代、非中文称谓覆盖有限。
- 排版延续口径、非中文默认词表仍为后续项。环境 / 姿势延续到下游节点、多角色进退场 / 站位、表情差分 / 整图立绘双模式、本段出场收窄到节点挂载、素材按角色分桶、多组选项依次呈现已落地；回滚 / 存档 / 内存快照已恢复背景、在场角色、CG 与音频轨道（SE / 语音只回写记录不重播，细节见 guide 第 8 节）。
- 完整创作—出图—绑定—演出工作流尚未端到端闭环；绘图 / 抠图 / 骨骼绑定 / 实时渲染多为离线或桩实现。
- MCP 接入已落地骨架：`mcp/adapter.py` 纯数据筛选纯本地无状态工具并生成 Schema，`mcp/server.py` 惰性绑定官方 SDK（可选依赖 `pip install mcp`，缺失降级）；首轮统一 dispatch 入口，needs-engine / needs-backend 与领域对象入参工具不暴露；HTTP/SSE、每工具独立签名为后续项。
- 程序化合成短音效已落地：`assets/sfx` 纯标准库波形 / 滑音 / 包络 / 谐波 / 可复现噪声混合为单声道 16-bit PCM WAV；门面 `synthesize_sfx` / `synthesize_demo_sfx`，CLI `sfx` / `sfx-demo`；不做实时播放、BGM 编曲与 TTS，立体声 / 声像 / 滤波混响为后续项。
- 音频 / 音乐外部工具适配初版：`assets/music` 提供 `MusicRequest` / `MusicResult` / `MusicBackend` 抽象与适配表（MIDI 库、远程模型、采样 / DAW 交换、空后端），工厂按 key 构造；可选依赖未装或端点未配返回未产出警告，不伪装产出，凭证不回显；CLI `music-adapters` 查询。自有乐谱编排、真实 MIDI 导出与远程请求为后续项。
- 语音 / 配音外部工具适配初版：`assets/voice` 提供 `SpeechRequest` / `SpeechResult` / `SpeechBackend` 抽象与适配表（本地离线候选 Kokoro 82M / kokoro-onnx、Piper VITS→ONNX、Kitten TTS Nano INT8 低内存档；远程合成 / 克隆 API；空后端），工厂按 key 构造占位后端；契约含文本、说话人、音色档、语种、语速、音调、情绪、采样率；可选依赖未装或端点未配返回未产出警告，不伪装语音，凭证不回显；CLI `voice-adapters` 查询。本地离线候选已登记适配位但未实测，可装性 / 中文音色待实测环境核对；真实合成、角色音色档表、断句与多句拼接、远程请求为后续项。
- 附属工具 treegen（Blender 程序化树木建模）：源码随仓库在 `reference/treegen/`（排除 `.blend` / 大渲染 PNG / 缓存 / 探测文件，产物 `out/` 不入库）；`assets/treegen` 只做适配登记与 subprocess 薄门面，**不导入**其 numpy / bpy 内核，门面 `list_treegen_adapter_profiles` / `get_treegen_adapter_profile` / `run_treegen_generate`，CLI `treegen-adapters` / `treegen`；真实建模渲染依赖外部 Blender 5.x，缺源码目录 / 缺 Blender / 超时或无结构化结果返回未产出警告，不伪装产物。treegen 内核不移植进纯 Python 库，场景植被与美术参数对接为后续项。
- 音乐外部库云主机离线实测（2026-12-17，Linux / Python 3.12）：mido 1.3.3 写 6 轨 MIDI、pretty_midi 0.2.11 读回校验、tinysoundfont + GeneralUser-GS.sf2 渲染立体声 WAV，链路本地离线跑通；fluidsynth 命令行未装上，由 tinysoundfont 代替。工具库侧后端仍为占位，未接真实导出。实测报告：<https://www.feishu.cn/drive/file/UlSWbV0aTowVLhxfJYWcIPu9nwh>。
- 第二轮外部实测（2026-12-17，Ubuntu 22.04 / Python 3.12 / Rust 1.100.1）：audio-as-code 0.5.0（Python 库）与 Cochlea 0.7.0（Rust 二进制 + 可选 MCP）做过程化乐谱渲染 + 数值校验，离线确定性跑通 WAV / stems / MIDI；定位是渲染器 + 校验器，非编曲 / 混音工具。与 mido 对比存出入：mido 仅浅层 MIDI 读写，排版 / 合成 / 校验侧 aac 与 Cochlea 更强，乐器采样受 SoundFont 与 GM 映射限制，浅测不下优劣定论。Cochlea 速度 / 调性检测误判明显，只作弱断言参考；export 挤 channel 0、部分 GM 映射错误需手动重映射。实测报告：<https://www.feishu.cn/drive/file/BBCXbr4n2ol2taxFqBvcnR0Inef>。
- 第三轮外部实测（2026-12-18，Ubuntu 22.04 / Python 3.12，Xvfb 无头）：Monochord v1.0.0（MIT，numpy 单依赖过程化 DAW，12 合成器 / 17 效果，确定性回放 WAV / 4 分轨 / MIDI；v1.0 上游仍有未修小 bug，接入需锁版本打补丁）适合作为 Python 后端样板对照；Dora SSR v1.10.3（MIT，整包引擎内置音乐 Skill，composition / score 双路径，SF2/SF3 采样回放，自动 −14 LUFS 归一）与引擎运行时强绑定、无独立音乐 crate，拆不进纯 Python 库，仅参考 schema 与功能清单，Rust 合成内核不移植。两者非 ML 作曲、同种子可复现。实测报告：<https://www.feishu.cn/drive/file/Yu2mbIgQGoiRy5x0lOecSVqLnSf>。

更细的误解排查与契约字段见 [`docs/story-pipeline-guide.md`](docs/story-pipeline-guide.md) 第 8、9 节。
