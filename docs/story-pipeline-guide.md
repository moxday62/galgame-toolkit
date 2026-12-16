# 剧情改编链路 · 基础接入说明书

> 面向接手本仓库的开发者 / 外部模型助手。这份文档讲清"积木怎么拼、哪条路径能跑、哪条还是占位"，
> 避免把**预留接口**误当成**已接通能力**。阅读前先看 README 顶部的实验原型风险声明。

## 1. 一句话定位

本工具库是一组**解耦的小工具积木**：规则兜底链路离线可跑；模型（LLM）适配链路提供可选的 OpenAI 兼容
客户端，**配置驱动、默认离线**——凭证只从参数或环境变量读取，不写进代码与产物，缺凭证时回退规则兜底，
规则链路不受影响。库内不内置厂商 SDK、不持有随包 key，也不在引擎循环里强制发网络请求。

两条路径填写**同一套中间结构**（`CharacterBrief` / `SceneBrief` / `ScriptLine` / `StoryScript`），
下游 builder / adapter / exporter 不感知标注来源，可以按需要替换规则、模型或混合适配器。

## 2. 推荐链路

```text
小说原文 (txt / str)
   │  NovelParser.parse_text / parse_file        (source.py)
   ▼
SourceDocument ── sections[].dialogues[]          (台词切分，speaker 暂为空)
   │  TextAnnotator.annotate(sections)          (annotator.py / brief.py)
   │  · 规则：RuleAnnotator（离线兜底，可跑）
   │  · 模型：LlmAnnotator（OpenAI 兼容客户端，凭证经参数 / 环境变量注入）
   ▼
StoryOutline ── characters[] / scenes[] / plot_points[]
   │  OutlineBuilder.build                       (builder.py)
   ▼
ScriptDraft ── chapters[].lines[]（有序结构化行，可序列化 JSON 往返）  (draft.py / scriptline.py)
   │  ScriptReviewer.review(draft)              (review.py)
   │  · 规则：RuleReviewer（离线自检，可跑）
   │  · 模型：LlmReviewer（OpenAI 兼容客户端，凭证经参数 / 环境变量注入）
   ▼
ReviewPass ── 逐行状态 / 意见 / 改判建议
   │  ReviewPass.apply_to_draft → 确认后回写剧本
   │  generate_from_draft / NovelAdapter.adapt    (adapter.py)
   ▼
StoryScript ── 主干叙述节点 + 独立对白节点 + 选项 + 素材需求卡
   │  StoryExporter.export                       (exporter.py)
   ▼
JSON 剧情脚本 + asset_manifest + art_requests
```

- **不绕链路直连也行**：外部可以自己构造 `ScriptDraft`（直接填结构化行），跳过解析与标注环节，
  直接进审查 / 生成；积木之间靠中间结构对接，不强求走完整流水线。
- **规则直连兜底**：即使不接任何模型，规则链路也能闭环出一份保守剧本；归属拿不准的台词**留空**，不伪造角色。

## 3. 两条路径对照（先看这张表，最容易误解）

| 环节 | 规则路径（现状可跑） | 模型路径（现状可跑，可选客户端） |
|---|---|---|
| 台词归属 speaker | `RuleAnnotator` + `BriefExtractor`：称谓表 + 言说动词正则 + 就近窗口；覆盖不到留空 | `LlmAnnotator` 经 OpenAI 兼容客户端回填 `section.dialogues[].speaker`；不确定留空 |
| 角色 / 场景抽取 | 规则抽称谓与场景，落 `CharacterBrief` / `SceneBrief` | `LlmAnnotator` 按 `ModelCharacter` / `ModelScene` 契约产出，校验去重后落同一套结构 |
| 结构化行补全（动作/神态/OS/环境/姿势/选项） | `build_script_lines` 只从原文规则重建；环境/姿势规则层不硬判 | 模型在 `lines` 产出 `ScriptLine` 结构化行（`ModelChoice` 转 choice 行并入），经 `AnnotationResult.structured_lines` 带回草稿；模型行优先，规则台词补缺兜底 |
| 剧本审查 | `RuleReviewer` 离线自检，只标疑点不自动改判 | `LlmReviewer` 逐条复核，写 `changed`/`rejected` 与 `suggested`；编造 line_id 不登记 |
| 网络 / SDK / key | 无 | 可选 OpenAI 兼容客户端；默认离线，凭证参数 / 环境变量注入，不回显、不进产物 |

> ⚠️ **模型路径默认离线**：`LlmAnnotator` / `LlmReviewer` 虽已接通，但**未配置凭证时调用会抛 `LlmClientError`**，
> 由调用方回退规则兜底，规则链路不受影响。`create_annotator("llm")` 工厂只造读环境变量的默认客户端；要注入
> 带凭证或自定义传输的实例须走 Python 门面。命令行 `--annotator` 只能传类型名，**无法在命令行注入适配器实例**。

## 4. 核心积木清单

| 模块 | 职责 | 关键类型 / 函数 | 可替换点 |
|---|---|---|---|
| `source.py` | 读取、编码回退（UTF-8 BOM → GB18030）、标题识别、台词切分 | `NovelParser`, `SourceDocument`, `SourceSection`, `DialogueLine` | `chapter_pattern` 可注入；解析器可整体替换 |
| `brief.py` | 规则角色 / 场景 / 说话人抽取与归属 | `BriefExtractor`, `CharacterBrief`, `SceneBrief`, `PlotPoint` | 称谓 / 谓语 / 副词 / 动作动词 / 停用词 / 氛围词表均可构造覆盖 |
| `annotator.py` | 标注器抽象 + 模型输出契约 | `TextAnnotator`, `RuleAnnotator`, `LlmAnnotator`, `HybridAnnotator`, `create_annotator`, `ModelAnnotation`, `ModelDialogue`, `ModelCharacter`, `ModelScene`, `ModelChoice`, `is_valid_model_name` | 实现 `TextAnnotator` 接口即可替换 |
| `llm_client.py` | 可选 OpenAI 兼容客户端（配置 / env、传输可注入） | `LlmConfig`, `OpenAiCompatibleClient`, `LlmClientError` | 注入 `transport` 换厂商 / 离线测试；端点 / 模型可配置 |
| `builder.py` | 大纲构建：剧情点、角色、场景、结构化行 | `OutlineBuilder` | 标注器注入 |
| `scriptline.py` | 格式化剧本中间表示（八类结构化行） | `ScriptLine`, `LINE_TYPES`, `build_script_lines`, `EXAMPLE_SCRIPT_LINE`, `EXAMPLE_CHOICE_LINE` | 外部可直接构造行 |
| `draft.py` | 批量格式化剧本容器，JSON 往返 / 校验 / 还原大纲 | `ScriptDraft`, `DraftChapter` | 可外部直接构造导入 |
| `review.py` | 审查中间表示与改判回写 | `ReviewPass`, `LineReview`, `RuleReviewer`, `LlmReviewer`, `create_reviewer` | 实现 `ScriptReviewer` 接口即可替换 |
| `adapter.py` | 大纲 → 引擎节点 / 选项 / 素材卡 | `NovelAdapter`, `AdaptResult` | 文案模板集中在类常量，可覆盖 |
| `exporter.py` | 导出 JSON 剧本 | `StoryExporter` | — |
| `toolbox/analysis.py` | 纯数据门面（不依赖引擎装配 / 后端进程） | `adapt_novel`, `adapt_novel_to_script`, `build_script_draft`, `review_script_draft`, `generate_from_draft` | 标注器 / 审查器实例透传 |

## 5. 数据契约

### 5.1 `ScriptLine` 八类行（`scriptline.py`）

| `line_type` | 含义 | 主要字段 |
|---|---|---|
| `dialogue` | 角色台词 | `speaker` 说话人，`text` 台词 |
| `narration` | 旁白 / 叙述 | `speaker` 留空 |
| `action` | 动作描写 | `target.character_id` |
| `emotion` | 神态 / 表情 | `target.expression` |
| `inner_os` | 内心 OS | `speaker` 为主角 |
| `environment` | 环境 / 场景描写 | `target.background` |
| `pose` | 建模 / 姿势 / 站位 / 服装 | `target.position/pose/outfit` |
| `choice` | 主角 / 玩家可选项 | `branch` 承载分组与路由 |

`target`（建模 / 场景指令）与 `branch`（分支路由）**分离填写，不混填**：

```jsonc
// target（角色指令；background 只挂 environment 行）
{ "character_id": "shen_qing", "expression": "smile", "position": "left",
  "pose": null, "outfit": "default", "render_mode": "expression",
  "portrait": null, "enter": true, "exit": false, "background": null }

// branch（仅 choice 行）
{ "group": "reply_001", "option_index": 0, "next": "scene_stay",
  "conditions": [], "effects": {} }
```

角色指令槽位（均可选，缺省回退默认值）：

- `character_id`：指令对应的角色，进退场 / 站位 / 表情都挂在它名下；模型想让几人同时在场就挂几条角色指令，剧本层不预设出场人数。
- `position`：站位参数，由模型自填自由串（默认回退 `center`），不强绑左 / 中 / 右三档；渲染层按角色卡数量与位置上屏。
- `expression`：表情差分键（`render_mode=expression` 时用）；`portrait`：整图立绘差分键（`render_mode=portrait` 时用）。
- `render_mode`：`expression`（换表情差分，默认）/ `portrait`（换整张贴图立绘），两种表现方式可开关，不绑死。
- `enter` / `exit`：进场 / 退场标记，与 `character_id` 对应；退场角色登记到节点 `meta.exit_characters`，由渲染层下屏。
- `pose` / `outfit`：姿势 / 服装差分；`background`：仅 `environment` 行使用。

- 选项成组：同组选项共用 `branch.group`，`option_index` 从 0 起；先做不分支剧情时 `next` / `conditions` / `effects` 可留空。
- 归属不确定的说话人**留空**，不伪造角色；行类型非法时审查回写会剔除该字段。

### 5.2 模型输出契约（`annotator.py`）

- `ModelDialogue(speaker, text)`：一段台词的说话人（空串 = 未归属）与原文。
- `ModelCharacter(name, role, personality, relationships)`：角色候选。
- `ModelScene(name, atmosphere)`：场景候选。
- `ModelChoice(text, next, conditions, effects, group, option_index)`：选项。
- `ModelAnnotation(section_id, dialogues, characters, scenes, choices, structured_lines)`：按章节归组；`structured_lines` 为模型合成的 `ScriptLine` dict 列表（动作 / 神态 / OS / 环境 / 姿势 / 选项），`line_type` 须在八类内，缺省补 `line_id` 与 `source_section`，非法类型 / 空文本行过滤。`choices` 兼容位统一转成 `choice` 剧本行并入。

模型产出落表前过 `is_valid_model_name`：长度 2–12、须含文字字符、命中停用字 / 叙事词即拒、去重；
其他语种可在调用时传入覆盖后的叙事词 / 停用词表。**该校验只作用于角色名落表，不拦截台词 `speaker` 回填。**

### 5.3 引擎选项结构（`core/story.py`）

节点 `choices` 为 `list[dict]`，每条：`{ "text": str, "next": str, "conditions"?: list[dict], "effects"?: dict }`；
加载校验要求 `text` 与 `next` 必备。运行时选项按 `conditions` 隐藏，选中先 `apply_effects` 再跳 `next`。

### 5.4 角色素材包目录约定（`assets/importer.py`）

素材按 `character_id` 聚合成一个角色素材包，包内按差分类型分桶扫描登记；换立绘 / 表情属后期美术加工，
与剧本层独立，剧本链路只产出对话框文本与角色指令，不绑定具体贴图：

```text
characters/<character_id>/portraits/<差分键>.png     # 整图立绘差分
characters/<character_id>/outfits/<服装键>.png       # 服装差分
characters/<character_id>/expressions/<表情键>.png   # 表情差分
characters/<character_id>/<差分键>.png               # 兼容旧约定，归 portraits
```

扫描结果进 Manifest 的 `characters[<id>]`：`portraits` / `outfits` / `expressions` 三个分桶；
`build_bundle(root)` 直接登记进资源包。平铺旧目录约定仍兼容，不强制迁移。

## 6. 自写适配器怎么接

### 6.1 标注适配器（替代 / 补充规则归属）

内置 `LlmAnnotator` 已按 OpenAI 兼容 `chat/completions` 协议接通；对接自建或其他兼容端点时，
构造 `LlmConfig` 注入客户端即可，不必自写适配器。凭证读取优先级：构造参数 > 环境变量：

- 端点：`TOOLKIT_LLM_BASE_URL` → `OPENAI_BASE_URL`；
- 凭证：`TOOLKIT_LLM_API_KEY` → `OPENAI_API_KEY`；
- 模型：`TOOLKIT_LLM_MODEL` → `OPENAI_MODEL`。

```python
from galgame_toolkit.story_builder import (
    LlmAnnotator, LlmConfig, OpenAiCompatibleClient,
    TextAnnotator, AnnotationResult, SourceSection,
)

# 复用内置客户端：参数优先，缺省回退环境变量
client = OpenAiCompatibleClient(LlmConfig(endpoint="http://127.0.0.1:8000/v1",
                                           api_key="…", model="my-model"))
annotator = LlmAnnotator(client=client)
```

标注器另留可选注入窗口（均为关键字参数，不传走默认模板与默认校验口径）：

- `system_prompt`：覆盖默认系统提示词；`message_builder`：整体替换报文构造（返回 OpenAI 风格 `messages` 列表），便于换语种 / 协议 / 提示词策略；
- `name_min_length` / `name_max_length` / `require_alpha` 与名词表覆盖项（`name_narrative_words` 等）：调整角色名合法性校验口径，适配短名、外来译名或非文字编号。

只有协议报文与 OpenAI 兼容协议不同时，才需要自写 `TextAnnotator`：

```python
from galgame_toolkit.story_builder import TextAnnotator, AnnotationResult, SourceSection

class MyLlmAnnotator(TextAnnotator):
    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        # 1. 调用你的模型，按 ModelAnnotation 契约组织输出；
        # 2. 回填 section.dialogues[].speaker（不确定留空）；
        # 3. 映射成 CharacterBrief / SceneBrief 返回。
        ...
```

注入 Python 门面：

```python
from galgame_toolkit.toolbox.analysis import adapt_novel_to_script

resp = adapt_novel_to_script(text=novel_text, annotator=MyLlmAnnotator())
```

混合（规则兜底 + 模型补位）：

```python
from galgame_toolkit.story_builder import HybridAnnotator, RuleAnnotator

annotator = HybridAnnotator(fallback=RuleAnnotator(), model=MyLlmAnnotator())
```

### 6.2 审查适配器（模型逐条复核剧本）

内置 `LlmReviewer` 已接通同一套 OpenAI 兼容客户端；协议不同时才自写 `ScriptReviewer`：

```python
from galgame_toolkit.story_builder import ScriptReviewer, ReviewPass, ScriptDraft

class MyLlmReviewer(ScriptReviewer):
    def review(self, draft: ScriptDraft) -> ReviewPass:
        # 逐条复核；通过写 confirmed，需改判写 changed + suggested，
        # 不采纳写 rejected。suggested 只允许覆盖：line_type/speaker/text/
        # parenthetical/target。
        ...
```

注入：`review_script_draft(draft, reviewer=MyLlmReviewer())`。

内置 `LlmReviewer` 另留可选注入窗口（关键字参数，不传走默认准则与默认模板）：

- `criteria`：覆盖审查准则表；审查提示词由该表派生，避免准则与提示词脱钩；
- `system_prompt`：覆盖默认系统提示词；`message_builder`：整体替换报文构造（返回 OpenAI 风格 `messages` 列表）。

### 6.3 直接构造剧本（绕开解析 / 标注）

模型 / 人工逐条改完的 `ScriptDraft` 可序列化为 JSON，经 `ScriptDraft.from_dict` 读回，
再 `generate_from_draft(draft, review_pass=...)` 一键生成章节与对话框节点。

## 7. 现成流水线与 CLI 对照

| 目的 | Python 门面 | CLI 命令 |
|---|---|---|
| 小说 → 可运行脚本（一条龙） | `adapt_novel_to_script(text=..., file_path=..., annotator=...)` | `novel-import <file> --out <dir-or-json> [--title] [--annotator rule\|llm\|hybrid]` |
| 小说 → 可审查格式化剧本 | `build_script_draft(document, annotator=...)` | `novel-draft <file> --out <draft.json> [--review <review.json>] [--annotator ...]` |
| 跑一轮剧本审查 | `review_script_draft(draft, reviewer=...)` | （随 `novel-draft --review` 输出） |
| 审查确认后一键生成 | `generate_from_draft(draft, review_pass=..., confirmed_only=...)` | `draft-build <draft.json> [--review <review.json>] --out <script.json> [--include-pending]` |

- CLI `--annotator` / `--reviewer` 缺省均为规则实现；传 `llm` 落到模型适配类，未配置凭证时抛 `LlmClientError`，由调用方回退规则兜底。CLI 无法注入带凭证 / 自定义传输的客户端实例。
- `draft-build --include-pending` 保留未确认 / 待复核行；缺省只生成已确认或已改判的行。

## 8. 现状边界（未接通 / 规则局限，别当成已实现）

- **模型标注 / 模型审查已接通**：`LlmAnnotator` / `LlmReviewer` 经可选 OpenAI 兼容客户端完成归属回填、角色场景落表与逐行审查；默认离线，缺凭证回退规则。
- **适配层健壮性**：hybrid 模型标注 / 审查抛任意异常（缺凭证、网络、解析、类型错误）均回退规则结果；模型 JSON 的 `null` 数组 / 对象字段与非法序号兜底为空集合 / 默认值，解析异常归一化为 `LlmClientError`；模型名校验剔除状语副词、动作动词短语与「地 / 得 / 的」后缀；归属回填按出现顺序配对，空 `speaker` 不清空已有归属。
- **模型结构化行入口已接通**：模型在 `lines` 产出的动作 / 神态 / OS / 环境 / 姿势 / 选项行经标注器带回 `ScriptDraft`，模型行优先、规则台词补缺兜底；结构化行 `target`（背景 / 表情 / 姿势 / 站位 / 服装 / 进退场 / 表现模式 / 整图差分）叠加到节点角色卡与背景。
- **多角色在场与进退场已落地**：本段出场角色按归属台词说话人 + 结构化行角色指令收窄到节点挂载（顶层全量角色库仍保留供素材清单 / 设定卡）；多条角色指令落成主卡 + `characters` 多角色卡，站位由模型指令透传；退场角色登记到 `meta.exit_characters`，引擎 `jump` 读取后调角色层 `exit()` 下屏。单人对镜说话换谁上谁、多人同时在场由模型判断挂几条指令，剧本层不预设人数。
- **角色层增量叠加与双表现模式已落地**：已在场角色再次 `show` 走字段级增量合并，未指定字段继承上一状态，不被整体重建冲掉站位 / 服装 / 姿势；下游节点未再声明站位 / 表情 / 服装 / 姿势时沿用上一节点，adapter 角色卡未指定字段留空，不下发默认值冲刷；`expression`（换表情差分）与 `portrait`（换整图立绘）两种模式可开关，`change_expression` / `show_portrait` 对应切换。
- **素材包按角色聚合差分已落地**：`importer` 按 `portraits` / `outfits` / `expressions` 分桶扫描登记，兼容旧平铺约定；换立绘 / 表情是后期美术加工，与剧本层解耦。
- **规则归属局限**：散文中罕见人名、第一人称说话人、跨句指代、非中文称谓多靠正则与就近窗口，覆盖不到即留空；
  规则词表（称谓 / 谓语 / 状语 / 停用字 / 环境词）可在构造 `BriefExtractor` 时覆盖，自定义谓语会贯通归属正则；通用语义理解不在规则层承诺范围。规则老路径按"敏感词列表"口径维护，支持模型填词与结构句式可配置即收口，不再打磨规则语义覆盖。
- **白板角色**：一键导入时，剧本里出现过但角色表未登记的说话人会自动补一张占位角色卡（`notes` 标注"白板占位，待模型/人工补角色卡"），
  保证节点挂载、素材清单与角色卡三处口径一致；占位卡不代表已有立绘或设定。
- **多组选项连续跳转已落地**：`meta.choice_groups` 为有序选项组，引擎记录当前组序号依次呈现；中间组选项只落地效果、不跳转节点，最后一组选中后按其 `next` 路由；无多组时回退平铺 `choices`，单组行为不变。
- **回滚快照含演出层已落地**：回滚栈在进入节点前采集背景、在场角色、CG 与音频轨道快照，回滚时一并恢复到上一节点的场景（角色 / 背景 / CG / BGM 随回滚还原；SE / 语音只回写记录不重播），选项组由目标节点 `meta` 重建。
- **存档 / 内存快照含演出层已落地**：`save` / `load` 与 `export_state` / `restore` 一并采集、恢复背景、在场角色、CG 与音频轨道；旧存档无 `scene` 键时按现状重建，不强制升级。
- **环境背景延续已落地**：节点未声明 `background` 时保留上一节点背景，环境行设定沿用到被新环境行覆盖为止。
- **仍属后续专项（不绑死）**：排版延续口径（继承上段结尾 vs 审查模型补开头，模型可选判断）；非中文内置词表（当前靠大模型 + 注入词表，规则层不内置多语种表）。

## 9. 常见误解 Q&A

**Q：报告里归属错配，是不是模型画线没生效？**
A：先确认跑的是哪条路径。默认 `rule` / CLI 不传 `--annotator` 时全程规则兜底；模型路径未注入外部适配器时同样退化为规则。
归属错配在这种情况下是规则边界问题，与模型无关。

**Q：模型给了角色名，为什么角色表里没有？**
A：角色名落表前过 `is_valid_model_name`（长度 / 文字字符 / 停用词 / 叙事词 / 状语副词 / 动作动词短语 / 地得的后缀 / 去重）；短称谓、单字名、非中文译名可能被拦。
台词 `speaker` 回填不受该校验约束，但角色卡要进表才会挂立绘与素材卡。

**Q：主干叙述节点上为什么挂了角色名？**
A：已修正——主干叙述节点 `speaker` 恒为"旁白"；本段首个归属角色只用于立绘挂载，不改说话人。

**Q：未登记说话人为什么在素材清单里找不到？**
A：已补白板角色自动登记；若仍缺失，检查是否走了外部直接构造的 `ScriptDraft`，其 `characters` 需与 `chapters[].lines[].speaker` 对齐。

**Q：库内置了哪个模型 / 用什么 key？**
A：不随包内置任何模型与 key。库内只提供可选 OpenAI 兼容客户端，默认离线；凭证由调用方经参数或环境变量注入，
不回显、不进产物。未配置凭证时标注 / 审查回退规则兜底，规则链路不受影响。
