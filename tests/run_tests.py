from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 可选图像依赖：numpy / Pillow。缺失时相关图像提取用例跳过，而不是中断整条套件。
_HAVE_NUMPY = importlib.util.find_spec("numpy") is not None
_HAVE_PIL = importlib.util.find_spec("PIL") is not None
_HAVE_IMAGE = _HAVE_NUMPY and _HAVE_PIL
SKIPPED: list[str] = []


def skip_if_missing_image(test_name: str) -> bool:
    """图像可选依赖缺失时记录跳过，返回 True 表示用例应跳过。"""

    if not _HAVE_IMAGE:
        SKIPPED.append(test_name)
        return True
    return False

from galgame_toolkit import (
    GalGameEngine,
    GameConfig,
    HistoryViewer,
    SettingsState,
    StoryScript,
    VariableDefinition,
    VariableDictionary,
    ScriptAnalyzer,
    ScriptValidator,
)
from galgame_toolkit.assets import (
    ArtPipeline,
    AudioManager,
    BackgroundArtSpec,
    BorderCleaningRule,
    BorderPolicy,
    ComfyUICapability,
    ComfyUIProbe,
    MattingBackendRegistry,
    NullMattingBackend,
    CharacterArtSpec,
    ComfyUIBackend,
    ResourceBundle,
    RembgBackend,
    LargeModelMattingBackend,
    list_vision_adapters,
    get_vision_adapter,
    CropFrame,
    load_manifest,
    write_placeholder,
)
from galgame_toolkit.common.errors import ConditionError, NodeNotFoundError, ScriptFormatError
from galgame_toolkit.core.expression import evaluate_condition, evaluate_expression, render_text
from galgame_toolkit.core.rollback import RollbackManager
from galgame_toolkit.core.typewriter import TypewriterController
from galgame_toolkit.assets.resolver import ResourceResolver
from galgame_toolkit.events import EventRule, EventRuleEngine, RuleReferenceValidator
from galgame_toolkit.script_tools import (
    SaveIndex,
    SaveSlot,
    ScriptOverviewBuilder,
    ScriptResourceCollector,
    ResourceConsistencyChecker,
    VariableUsageAnalyzer,
    ConditionAnalyzer,
)
from galgame_toolkit.story_builder import NovelAdapter, NovelParser, OutlineBuilder, PlaceholderStoryAdapter, QuizQuestion
from galgame_toolkit.toolbox import (
    adapt_novel,
    analyze_script,
    extract_rig_project,
    build_reference_rig_project,
    get_render_backend,
    get_tool,
    load_resources,
    load_script,
    parse_novel_text,
    probe_resources,
    shared_pipeline,
    tool_catalog,
    validate_script,
)
from galgame_toolkit.render import (
    AssetProbe,
    BackendProfile,
    CharacterBackendRegistry,
    ImageEntry,
    NullRenderer,
    RenderCG,
    RenderCharacter,
    RenderDialogueBox,
    RenderLoop,
    Rig2DBackend,
    SceneAdapter,
    StaticSpriteBackend,
    backend_selection_summary,
    create_minimal_png,
    get_backend_profile,
    layout_dialogue,
    list_backend_profiles,
    wrap_text,
)
from galgame_toolkit.rig import (
    LOOP_MOTIONS,
    MOTION_DURATION,
    SPRING_PRESETS,
    BlinkController,
    CharacterRig,
    ExpressionPreset,
    MotionClip,
    MotionKeyframe,
    MotionPlayer,
    PartPose,
    RigMesh,
    RigPart,
    RigProjectRepository,
    RigRuntimeState,
    RigSpringSet,
    SkeletonEvaluator,
    Spring1D,
    breeze_spring_targets,
    compute_anchors,
    default_reference_layers,
    expression_preset_ids,
    expression_to_state,
    extract_project,
    manifest_to_rig,
    motion_targets,
    rig_to_manifest,
    split_ahoge_pinched,
    split_headdress_ears,
)
from galgame_toolkit.ui import map_raw_event
from galgame_toolkit.ui.input_event import InputEvent
from galgame_toolkit.visual import (
    QA_VIEWS,
    FAMILY_VIEWS,
    FormSpec,
    FrameSpec,
    LightSpec,
    MaterialSpec,
    MotionSpec,
    PlaneSpec,
    ShapeSpec,
    CheckReport,
    CheckResult,
    PALETTE_COLORS_MAX,
    isolated_pixel_share,
    frames_reproducible,
    palette_within_budget,
    unique_color_count,
)
from galgame_toolkit.ui.choice_layout import ChoiceLayout
from galgame_toolkit.ui.menu import MainMenu


def build_script() -> StoryScript:
    return StoryScript.from_dict([
        {
            "id": "start",
            "speaker": "{{player_name}}",
            "text": "早上好，{{player_name}}。",
            "character": {"character_id": "luna", "position": "center", "expression": "smile"},
            "choices": [
                {"text": "打招呼", "next": "warm", "effects": {"affection": 2}},
                {"text": "沉默", "next": "quiet"},
            ],
        },
        {"id": "warm", "speaker": "露娜", "text": "你真开朗。", "character": {"character_id": "luna", "position": "center", "expression": "happy"}, "next": "end"},
        {"id": "quiet", "speaker": "露娜", "text": "慢慢来就好。", "character": {"character_id": "luna", "position": "center", "expression": "gentle"}, "next": "end"},
        {"id": "end", "speaker": "系统", "text": "序幕结束。", "ending": "prologue_clear"},
    ])


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_variable_condition_operators_and_groups() -> None:
    variables = {"affection": 7, "name": "Luna", "clues": ["moon", "letter"], "route": ""}
    flags = {"met"}

    assert_true(evaluate_condition({"type": "variable", "key": "affection", "operator": "between", "value": [5, 10]}, variables, flags), "between 条件应命中")
    assert_true(evaluate_condition({"type": "variable", "key": "name", "operator": "contains", "value": "Lu"}, variables, flags), "contains 条件应命中")
    assert_true(evaluate_condition({"type": "variable", "key": "clues", "operator": "in", "value": "moon"}, variables, flags), "in 条件应命中")
    assert_true(evaluate_condition({"type": "variable", "key": "affection", "operator": "is_number"}, variables, flags), "is_number 条件应命中")
    assert_true(evaluate_condition({"type": "exists", "key": "name"}, variables, flags), "exists 条件应命中")
    assert_true(evaluate_condition({"type": "empty", "key": "route"}, variables, flags), "empty 条件应命中")
    assert_true(evaluate_condition({"type": "not_empty", "key": "name"}, variables, flags), "not_empty 条件应命中")

    group = {
        "type": "group",
        "logic": "and",
        "conditions": [
            {"type": "flag", "flag": "met"},
            {"type": "variable", "key": "affection", "operator": ">=", "value": 5},
        ],
    }
    assert_true(evaluate_condition(group, variables, flags), "and 条件组应命中")

    or_group = {
        "type": "group",
        "logic": "or",
        "conditions": [
            {"type": "flag", "flag": "missing"},
            {"type": "variable", "key": "name", "operator": "==", "value": "Luna"},
        ],
    }
    assert_true(evaluate_condition(or_group, variables, flags), "or 条件组应命中")

    try:
        evaluate_condition({"type": "variable", "key": "affection", "operator": "near", "value": 5}, variables, flags)
    except ConditionError:
        return
    raise AssertionError("未知比较符应抛出 ConditionError")


def test_variable_expression_supports_free_form_conditions() -> None:
    variables = {"affection": 7, "name": "Luna", "clues": ["moon", "letter"], "route": "", "score": 8}
    flags = {"met"}

    assert_true(evaluate_expression("affection >= 5", variables, flags), "数值表达式应命中")
    assert_true(evaluate_expression("name contains Lu", variables, flags), "字符串表达式应命中")
    assert_true(evaluate_expression("clues in moon", variables, flags), "集合表达式应命中")
    assert_true(evaluate_expression("affection between 5,10", variables, flags), "范围表达式应命中")
    assert_true(evaluate_expression("met == true", variables, flags), "标签布尔表达式应命中")
    assert_true(evaluate_expression("affection + 3 >= 10", variables, flags), "加法表达式应命中")
    assert_true(evaluate_expression("score - 2 == 6", variables, flags), "减法表达式应命中")
    assert_true(evaluate_expression("(affection >= 5 and name == Luna) or route == Luna", variables, flags), "括号混合表达式应命中")
    assert_true(evaluate_expression("name matches '^Lu'", variables, flags), "正则表达式应命中")
    assert_true(evaluate_expression("name eq_ignore_case luna", variables, flags), "忽略大小写比较应命中")
    assert_true(evaluate_expression("clues intersects moon", variables, flags), "集合交集应命中")
    assert_true(evaluate_expression("clues intersects_all moon,letter", variables, flags), "集合包含全部应命中")
    assert_true(evaluate_expression("not route == Luna", variables, flags), "not 表达式应命中")

    expression_condition = {
        "type": "expression",
        "expression": "affection >= 5 and name == Luna",
    }
    assert_true(evaluate_condition(expression_condition, variables, flags), "表达式条件应命中")

    try:
        evaluate_expression("affection == 5 and", variables, flags)
    except ConditionError:
        return
    raise AssertionError("非法表达式应抛出 ConditionError")


def test_variable_usage_report_distinguishes_read_write() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start",
            "text": "你好，{{player_name}}",
            "conditions": [{"type": "variable", "key": "affection", "operator": ">=", "value": 5}],
            "effects": {"affection": 2, "unused_counter": 1},
            "next": "end",
        },
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    report = VariableUsageAnalyzer().analyze(script)

    assert_true("player_name" in report.unresolved_text, "文本变量应被标记为未初始化")
    assert_true("affection" not in report.read_only, "条件和 effects 同节点出现时不应误判为未初始化")
    assert_true("unused_counter" in report.write_only, "只写未读变量应进入 write_only")
    assert_true("affection" not in report.type_conflicts, "同类型变量不应报类型冲突")
    usage = report.variables["affection"]
    assert_true(usage.read_in_conditions and usage.written_in_effects, "变量读写节点应被记录")


def test_condition_report_detects_constant_and_semantic_rules() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start",
            "conditions": [
                {"type": "flag", "flag": "true"},
                {"type": "variable", "key": "route_luna", "operator": "==", "value": "luna"},
                {"type": "variable", "key": "affection", "operator": "between", "value": [10, 1]},
            ],
            "effects": {"route_luna": "luna", "affection": 2},
            "next": "end",
        },
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    report = ConditionAnalyzer().analyze(script)
    assert_true(any("flag:true" in item for item in report.constant_true), "恒真标签应被标记")
    assert_true(any("affection" in item for item in report.impossible_comparisons), "不可能范围应被标记")
    assert_true(any(item["category"] == "route" for item in report.semantic_conditions), "路线条件应被归类")
    assert_true("affection" not in report.warnings, "已初始化变量不应报未初始化")


def test_variable_report_detects_type_conflicts() -> None:
    script = StoryScript.from_dict([
        {"id": "start", "next": "end", "effects": {"mode": 1}},
        {"id": "middle", "next": "end", "effects": {"mode": "auto"}},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    report = VariableUsageAnalyzer().analyze(script)
    assert_true("mode" in report.type_conflicts, "同一变量混用 int/string 应被标记")


def test_script_initial_state_seeded_into_engine() -> None:
    script = StoryScript.from_dict({
        "initial_variables": {"affection": 3, "player_name": "主角"},
        "initial_flags": ["prologue_started"],
        "nodes": [
            {"id": "start", "speaker": "{{player_name}}", "text": "早上好，{{player_name}}。", "next": "end"},
            {"id": "end", "text": "结束", "ending": "clear"},
        ],
    })
    engine = GalGameEngine(script)
    frame = engine.start("start")
    assert_true(engine.state.get_var("affection") == 3, "初始变量应被写入运行状态")
    assert_true(engine.state.has_flag("prologue_started"), "初始标签应被写入标签集合")
    assert_true(frame.speaker == "主角", "初始变量应参与文本插值")


def test_engine_consumes_exit_characters_to_hide() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "上场", "character": {"character_id": "lin_jia"}, "next": "b"},
        {"id": "b", "text": "退场", "meta": {"exit_characters": ["lin_jia"]}, "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    assert_true("lin_jia" in engine.characters.characters, "上场角色应在场")
    engine.jump("b")
    assert_true("lin_jia" not in engine.characters.characters, "退场指令登记的角色应下屏")

def test_rollback_restores_scene_layer() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "场景甲", "background": "bg_a",
         "character": {"character_id": "lin_jia"}, "next": "b"},
        {"id": "b", "text": "场景乙", "background": "bg_b",
         "character": {"character_id": "yun_er"}, "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    engine.jump("b")
    assert_true(engine.background.current.path == "bg_b", "进入乙场景应换背景")
    assert_true("yun_er" in engine.characters.characters, "乙场景角色应在场")
    engine.rollback_one()
    assert_true(engine.background.current.path == "bg_a", "回滚应恢复背景")
    assert_true("lin_jia" in engine.characters.characters, "回滚应恢复甲场景角色")
    assert_true("yun_er" not in engine.characters.characters, "乙场景角色应随回滚移除")

def test_engine_inherits_character_state_across_nodes() -> None:
    # 上游节点显式指定站位 / 表情 / 服装 / 姿势；下游节点只挂角色卡、不再给这些字段，
    # 增量叠加应继承上游状态，背景同样延续到未声明背景的节点。
    script = StoryScript.from_dict([
        {"id": "a", "text": "初见", "background": "bg_a",
         "character": {"character_id": "lin_jia", "position": "left",
                         "expression": "smile", "outfit": "uniform",
                         "pose": "crossed_arms"}, "next": "b"},
        {"id": "b", "text": "继续对话",
         "character": {"character_id": "lin_jia"}, "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    engine.jump("b")
    state = engine.characters.characters["lin_jia"]
    assert_true(state.position == "left", "站位应沿用上一节点")
    assert_true(state.expression == "smile", "表情应沿用上一节点")
    assert_true(state.outfit == "uniform", "服装应沿用上一节点")
    assert_true(state.pose == "crossed_arms", "姿势应沿用上一节点")
    assert_true(engine.background.current.path == "bg_a", "背景应延续到未声明背景的节点")

def test_save_load_restores_scene_layer() -> None:
    with tempfile.TemporaryDirectory() as directory:
        script = StoryScript.from_dict([
            {"id": "a", "text": "初见", "background": "bg_a",
             "character": {"character_id": "lin_jia", "position": "left",
                             "expression": "smile"}, "next": "b"},
            {"id": "b", "text": "继续",
             "character": {"character_id": "lin_jia"}, "next": "end"},
            {"id": "end", "text": "结束", "ending": "clear"},
        ])
        engine = GalGameEngine(script)
        engine.start("a")
        engine.jump("b")
        save_path = Path(directory) / "progress.json"
        engine.save(save_path)
        restored = GalGameEngine(script)
        restored.load(save_path)
        state = restored.characters.characters["lin_jia"]
        assert_true(restored.background.current.path == "bg_a", "读档应恢复存档点背景")
        assert_true(state.position == "left", "读档应恢复延续站位")
        assert_true(state.expression == "smile", "读档应恢复延续表情")

def test_rollback_restores_cg_layer() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "无CG", "next": "b"},
        {"id": "b", "text": "插CG", "cg": "memory_bridge", "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    engine.jump("b")
    assert_true(engine.cg.current is not None, "进入 CG 节点应上屏 CG")
    engine.rollback_one()
    assert_true(engine.cg.current is None, "回滚应撤除上一节点插入的 CG")

def test_rollback_restores_bgm() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "无BGM", "next": "b"},
        {"id": "b", "text": "插BGM", "bgm": "bgm_b", "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    engine.jump("b")
    assert_true(engine.audio.current_bgm == "bgm_b", "进入 BGM 节点应记录曲目")
    engine.rollback_one()
    assert_true(engine.audio.current_bgm is None, "回滚应撤销到进入前 BGM")

def test_snapshot_restores_audio_tracks() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "带音轨", "bgm": "bgm_a", "se": "click",
         "voice": "line_01", "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    snapshot = engine.snapshot()
    restored = GalGameEngine(script)
    restored.restore(snapshot)
    assert_true(restored.audio.current_bgm == "bgm_a", "快照应还原 BGM")
    assert_true(restored.audio.current_se == "click", "快照应还原 SE 记录")
    assert_true(restored.audio.current_voice == "line_01", "快照应还原语音记录")

def test_snapshot_cg_extra_is_deep_copy() -> None:
    """快照对 CG extra 深拷贝：运行态改嵌套可变值不串改快照。"""
    script = StoryScript.from_dict([
        {"id": "a", "text": "CG", "cg": "bridge",
         "cg_state": {"extra": {"tags": ["warm"]}}, "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    snapshot = engine.snapshot()
    engine.cg.current.extra["tags"].append("live")
    assert_true(snapshot["scene"]["cg"]["extra"]["tags"] == ["warm"],
                "快照 CG extra 应深拷贝，不被运行态污染")

def test_snapshot_restores_cg_layer() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "带CG", "cg": "memory_bridge", "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    snapshot = engine.snapshot()
    restored = GalGameEngine(script)
    restored.restore(snapshot)
    assert_true(restored.cg.current is not None, "快照应恢复 CG 图层")
    assert_true(restored.cg.current.cg_id == "memory_bridge", "快照应还原 CG ID")

def test_snapshot_restores_scene_layer() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "初见", "background": "bg_a",
         "character": {"character_id": "lin_jia", "position": "left",
                         "expression": "smile"}, "next": "b"},
        {"id": "b", "text": "继续",
         "character": {"character_id": "lin_jia"}, "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    engine.jump("b")
    snapshot = engine.snapshot()
    restored = GalGameEngine(script)
    restored.restore(snapshot)
    state = restored.characters.characters["lin_jia"]
    assert_true(restored.background.current.path == "bg_a", "快照应恢复背景")
    assert_true(state.position == "left", "快照应恢复延续站位")
    assert_true(state.expression == "smile", "快照应恢复延续表情")

def test_adapter_card_leaves_unspecified_fields_empty() -> None:
    from galgame_toolkit.story_builder import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="无指令",
        characters=[{"character_id": "lin_jia", "name": "林甲"}],
        chapters=[DraftChapter(
            chapter_id="p1", title="第一章",
            lines=[ScriptLine(line_id="d__000", line_type="dialogue",
                              speaker="林甲", text="走吧。")],
        )],
    )
    result = NovelAdapter().adapt(draft.to_outline())
    card = result.script.nodes["p1"].character
    assert_true(card is not None, "节点应挂角色卡")
    assert_true(card["position"] is None, "未指定站位应留空供引擎继承")
    assert_true(card["expression"] is None, "未指定表情应留空供引擎继承")
    assert_true(card["outfit"] is None, "未指定服装应留空供引擎继承")

def test_engine_steps_through_choice_groups() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start", "text": "抉择",
            "choices": [{"text": "友好", "next": "end"}],
            "meta": {"choice_groups": {
                "attitude": [
                    {"text": "友好", "next": "end", "effects": {"flag": "warm"}},
                    {"text": "冷淡", "next": "end"},
                ],
                "action": [
                    {"text": "上前", "next": "end"},
                    {"text": "退后", "next": "end"},
                ],
            }},
        },
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    frame = engine.start("start")
    assert_true(len(frame.choices) == 2, "首组应先呈现态度选项")
    assert_true(frame.choices[0]["text"] == "友好", "首组首项应为友好")

    f1 = engine.choose(0)
    assert_true(f1.node_id == "start", "中间组选择应留在当前节点")
    assert_true(engine.state.has_flag("warm"), "中间组选项效果应落地")
    assert_true(len(f1.choices) == 2, "推进到下一组行动选项")
    assert_true(f1.choices[0]["text"] == "上前", "下一组首项应为上前")

    f2 = engine.choose(0)
    assert_true(f2.node_id == "end", "最后一组选择后应按路由跳转")

def test_choice_conditions_hide_unavailable_branches() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start",
            "text": "选择",
            "choices": [
                {"text": "普通选项", "next": "plain"},
                {
                    "text": "隐藏选项",
                    "next": "secret",
                    "conditions": [{"type": "flag", "flag": "has_notes"}],
                },
            ],
        },
        {"id": "plain", "text": "普通路线", "next": "end"},
        {"id": "secret", "text": "隐藏路线", "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    frame = engine.start("start")
    assert_true(len(frame.choices) == 1, "条件不满足的选项应被隐藏")
    engine.state.add_flag("has_notes")
    visible = engine._visible_choices(engine.current_node)
    assert_true(len(visible) == 2, "条件满足后选项应恢复可见")


def test_node_condition_fallback_node_is_used() -> None:
    script = StoryScript.from_dict([
        {
            "id": "locked",
            "text": "锁定节点",
            "conditions": [{"type": "flag", "flag": "unlocked"}],
            "next_fallback": "fallback",
        },
        {"id": "fallback", "text": "回退到这里", "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    frame = engine.start("locked")
    assert_true(frame.node_id == "fallback", "条件不满足时应进入回退节点")


def test_constant_expression_condition_detected() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start",
            "conditions": [
                {"type": "expression", "expression": "true"},
                {"type": "expression", "expression": "false"},
            ],
            "next": "end",
        },
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    report = ConditionAnalyzer().analyze(script)
    assert_true(any("expression:true" in item for item in report.constant_true), "恒真表达式应被标记")
    assert_true(any("expression:false" in item for item in report.constant_false), "恒假表达式应被标记")


def test_validator_reports_fallback_and_choice_condition() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start",
            "choices": [
                {"text": "去 end", "next": "end", "conditions": [{"type": "flag", "flag": "tag"}]},
            ],
            "next_fallback": "missing_node",
        },
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    report = ScriptValidator().validate(script)
    assert_true(any("missing_node" in item for item in report.errors), "回退节点缺失应报错")
    assert_true(report.ok is False, "存在缺失引用时校验不应通过")


def test_validator_reports_invalid_condition_operator() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start",
            "conditions": [
                {"type": "variable", "key": "affection", "operator": "=>", "value": 5},
                {"type": "variable", "key": "affection", "operator": ">=", "value": 5},
            ],
            "next": "end",
        },
        {"id": "end", "text": "结束"},
    ])
    report = ScriptValidator().validate(script)
    assert_true(any("比较符不合法" in e and "=>" in e for e in report.errors), "非法比较符应报错")
    assert_true(not any("比较符不合法" in e and ">=" in e for e in report.errors), "合法比较符不应报错")


def test_validator() -> None:
    report = ScriptValidator().validate(build_script())
    assert_true(report.ok, "脚本校验应通过")
    assert_true(report.errors == [], f"校验错误: {report.errors}")


def test_empty_script_rejected_by_validator() -> None:
    script = StoryScript.from_dict({"nodes": []})
    report = ScriptValidator().validate(script)
    assert_true(not report.ok, "空脚本校验应不通过")
    assert_true(any("没有任何节点" in e for e in report.errors), "应报告空节点错误")


def test_script_rejects_unknown_and_missing_field() -> None:
    try:
        StoryScript.from_dict([{"text": "缺少 id"}])
    except ScriptFormatError:
        pass
    else:
        raise AssertionError("缺少 id 应抛 ScriptFormatError")

    try:
        StoryScript.from_dict([{"id": "x", "bogus_field": 1}])
    except ScriptFormatError:
        pass
    else:
        raise AssertionError("未知字段应抛 ScriptFormatError")


def test_script_rejects_wrong_field_type() -> None:
    try:
        StoryScript.from_dict([{"id": "x", "conditions": "not-a-list"}])
    except ScriptFormatError:
        return
    raise AssertionError("conditions 类型错误应抛 ScriptFormatError")


def test_validator_detects_cycle() -> None:
    script = StoryScript.from_dict([
        {"id": "a", "text": "A", "next": "b"},
        {"id": "b", "text": "B", "next": "a"},
    ])
    report = ScriptValidator().validate(script)
    assert_true(any("循环跳转" in w for w in report.warnings), "应报告循环跳转警告")


def test_catalog_cli_map_has_no_conflict() -> None:
    from collections import Counter

    entries = tool_catalog()["tools"]
    commands: list[str] = []
    for entry in entries:
        if entry["cli_command"]:
            commands.extend(cmd.strip() for cmd in entry["cli_command"].split("|"))
    duplicates = [cmd for cmd, count in Counter(commands).items() if count > 1]
    assert_true(duplicates == [], f"CLI 命令存在重复映射: {duplicates}")

    cli_map = tool_catalog()["cli_map"]
    assert_true(cli_map["validate"] == "story.validate", "validate 应映射到校验工具")
    assert_true(cli_map["analyze"] == "story.analyze", "analyze 应映射到分析工具")
    assert_true(cli_map["overview"] == "story.overview", "overview 应映射到概览工具")
    assert_true(cli_map["resources"] == "story.collect_resources", "resources 不应被 CG 条目覆盖")
    assert_true(cli_map["describe"] == "assets.describe", "describe 不应被资源包条目覆盖")
    assert_true(cli_map["specs"] == "assets.art_specs", "specs 应映射到美术规格工具")
    assert_true(cli_map["probe"] == "assets.probe", "probe 不应被资源包条目覆盖")


def test_analyzer() -> None:
    analysis = ScriptAnalyzer().analyze(build_script(), start_node="start")
    assert_true(analysis.total_nodes == 4, "节点总数应为 4")
    assert_true(analysis.end_nodes == ["end"], "结局节点应为 end")
    assert_true(analysis.unreachable_nodes == [], "不应存在不可达节点")


def test_text_interpolation() -> None:
    text = render_text("你好，{{name}}", {"name": "露娜"})
    assert_true(text == "你好，露娜", f"文本插值错误: {text}")


def test_engine_choice_and_render() -> None:
    engine = GalGameEngine(build_script(), config=GameConfig())
    engine.state.set_var("player_name", "主角")
    frame = engine.start("start")
    assert_true(frame.speaker == "主角", "说话人应完成插值")
    assert_true("主角" in frame.text, "台词应完成插值")
    frame = engine.choose(0)
    assert_true(frame.node_id == "warm", "应进入 warm 节点")
    assert_true(engine.state.get_var("affection") == 2, "好感度应为 2")


def test_missing_node() -> None:
    engine = GalGameEngine(build_script())
    try:
        engine.start("not_exists")
    except NodeNotFoundError:
        return
    raise AssertionError("缺失节点应抛出 NodeNotFoundError")


def test_save_index() -> None:
    with tempfile.TemporaryDirectory() as directory:
        index = SaveIndex()
        index.add_slot(SaveSlot(slot_id="auto", file_path="auto.json", node_id="start"))
        path = Path(directory) / "index.json"
        index.save(path)
        restored = SaveIndex.load(path)
        assert_true(restored.get_slot("auto").node_id == "start", "存档索引应可还原")


def test_engine_save_load() -> None:
    with tempfile.TemporaryDirectory() as directory:
        engine = GalGameEngine(build_script())
        engine.state.set_var("player_name", "主角")
        engine.start("start")
        engine.choose(0)
        save_path = Path(directory) / "progress.json"
        engine.save(save_path)

        restored = GalGameEngine(build_script())
        restored.load(save_path)
        assert_true(restored.state.current_node == "warm", "读档后应回到 warm 节点")
        assert_true(restored.state.get_var("affection") == 2, "读档后好感度应为 2")

        scene = SceneAdapter().build_scene(restored)
        assert_true(scene.characters[0].character_id == "luna", "读档后场景应恢复当前角色")
        assert_true(scene.dialogue_box.background_path is None, "读档后对话框路径应来自设置")
        assert_true(restored.typewriter.state.text == "你真开朗。", "读档后打字机应恢复当前台词")


def test_load_rebinds_components_to_new_state() -> None:
    """读档后 router / triggers / history / rollback 应指向新 state。"""

    with tempfile.TemporaryDirectory() as directory:
        engine = GalGameEngine(build_script())
        engine.start("start")
        engine.choose(0)
        save_path = Path(directory) / "progress.json"
        engine.save(save_path)

        restored = GalGameEngine(build_script())
        restored.load(save_path)

        assert_true(restored.router.state is restored.state, "读档后 router 应指向新 state")
        assert_true(restored.triggers.state is restored.state, "读档后 triggers 应指向新 state")
        assert_true(restored.history.state is restored.state, "读档后 history 应指向新 state")
        assert_true(restored.rollback.state is restored.state, "读档后 rollback 应指向新 state")


def test_load_does_not_replay_jump_side_effects() -> None:
    """读档不应重演跳转副作用：不污染回滚栈、不重复记历史、不重复结算效果。"""

    with tempfile.TemporaryDirectory() as directory:
        engine = GalGameEngine(build_script())
        engine.state.set_var("player_name", "主角")
        engine.start("start")
        engine.choose(0)  # affection +2，进入 warm
        save_path = Path(directory) / "progress.json"
        engine.save(save_path)

        restored = GalGameEngine(build_script())
        restored.load(save_path)

        assert_true(
            not restored.rollback.can_rollback(), "刚读档不应有可回滚历史"
        )
        assert_true(
            len(restored.state.history) == 2, "读档后历史应与存档点一致，不重复追加"
        )
        assert_true(
            restored.state.get_var("affection") == 2, "读档不应重复结算节点效果"
        )
        assert_true(
            restored.typewriter.state.text == "你真开朗。",
            "读档后打字机应沿用存档恢复的台词，不从头重打",
        )


def test_load_continues_playing_after_restore() -> None:
    """读档后接着游玩：选项效果、节点跳转应打到新 state。"""

    with tempfile.TemporaryDirectory() as directory:
        # start 节点第一选项进入 warm（affection +2）；warm 无选项，next -> end。
        engine = GalGameEngine(build_script())
        engine.start("start")
        engine.choose(0)
        save_path = Path(directory) / "progress.json"
        engine.save(save_path)

        restored = GalGameEngine(build_script())
        restored.load(save_path)
        # 回到 warm 节点后继续推进到 end
        restored.next()
        assert_true(restored.state.current_node == "end", "读档后继续推进应进入 end 节点")
        assert_true(restored.state.get_var("affection") == 2, "继续游玩不应丢失已结算的好感度")


def test_snapshot_rebind_and_choice_groups() -> None:
    """restore 快照同样重绑组件，并同步当前节点选项组。"""

    script = StoryScript.from_dict([
        {"id": "a", "text": "初见", "background": "bg_a",
         "choices": [{"text": "打招呼", "next": "b", "effects": {"affection": 3}}], "next": "b"},
        {"id": "b", "text": "继续", "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("a")
    snapshot = engine.snapshot()

    restored = GalGameEngine(script)
    restored.restore(snapshot)

    assert_true(restored.router.state is restored.state, "快照还原后 router 应指向新 state")
    assert_true(restored.history.state is restored.state, "快照还原后 history 应指向新 state")
    assert_true(restored.current_node is not None and restored.current_node.id == "a",
                "快照还原后应定位到原节点")
    assert_true(restored._choice_groups and restored._choice_group_index == 0,
                "快照还原后应重建并同步选项组")


def test_load_preserves_in_node_visual_changes() -> None:
    """节点内改姿势/位置/背景/退场/隐藏 CG，存档读档后应与存档时一致。

    回归「读档重放节点指令把存档点演出层覆盖回节点入口配置」。
    """

    with tempfile.TemporaryDirectory() as directory:
        script = StoryScript.from_dict([
            {"id": "b", "text": "场景乙", "background": "bg_b",
             "character": {"character_id": "hero", "position": "center", "expression": "smile"},
             "cg": "cg_b", "next": "end"},
            {"id": "end", "text": "结束", "ending": "clear"},
        ])
        engine = GalGameEngine(script)
        engine.start("b")
        # 节点内做的演出修改：换站位/姿势/表情、换背景、退场、隐藏 CG
        engine.characters.show("hero", position="left", pose="angry", expression="angry")
        engine.background.set("bg_custom")
        engine.cg.hide()
        save_path = Path(directory) / "progress.json"
        engine.save(save_path)

        restored = GalGameEngine(script)
        restored.load(save_path)

        hero = restored.characters.characters["hero"]
        assert_true(hero.position == "left", "读档应保留节点内改的站位")
        assert_true(hero.pose == "angry", "读档应保留节点内改的姿势")
        assert_true(hero.expression == "angry", "读档应保留节点内改的表情")
        assert_true(restored.background.current.path == "bg_custom", "读档应保留节点内换的背景")
        assert_true(restored.cg.current is None, "读档应保留节点内隐藏的 CG")


def test_snapshot_preserves_in_node_visual_changes() -> None:
    """快照往返同样保留节点内演出修改。"""

    script = StoryScript.from_dict([
        {"id": "b", "text": "场景乙", "background": "bg_b",
         "character": {"character_id": "hero", "position": "center", "expression": "smile"},
         "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("b")
    engine.characters.show("hero", position="right", pose="crossed", outfit="casual")
    engine.background.set("bg_night")
    snapshot = engine.snapshot()

    restored = GalGameEngine(script)
    restored.restore(snapshot)

    hero = restored.characters.characters["hero"]
    assert_true(hero.position == "right", "快照应保留节点内站位")
    assert_true(hero.pose == "crossed", "快照应保留节点内姿势")
    assert_true(hero.outfit == "casual", "快照应保留节点内服装")
    assert_true(restored.background.current.path == "bg_night", "快照应保留节点内背景")


def test_load_round_trips_character_extra() -> None:
    """角色自定义 extra 字段存档读档后保持顶层键，不嵌套成 extra.extra。"""

    with tempfile.TemporaryDirectory() as directory:
        script = StoryScript.from_dict([
            {"id": "b", "text": "场景乙", "background": "bg_b",
             "character": {"character_id": "hero", "position": "center", "expression": "smile"},
             "next": "end"},
            {"id": "end", "text": "结束", "ending": "clear"},
        ])
        engine = GalGameEngine(script)
        engine.start("b")
        engine.characters.show("hero", mood="happy", outfit_id=7)
        save_path = Path(directory) / "progress.json"
        engine.save(save_path)

        restored = GalGameEngine(script)
        restored.load(save_path)
        hero = restored.characters.characters["hero"]
        assert_true(hero.extra == {"mood": "happy", "outfit_id": 7},
                    f"读档后角色 extra 应保持顶层键，实际：{hero.extra}")

        # 连续存读第二次，extra 不应再多加一层嵌套
        restored.save(save_path)
        again = GalGameEngine(script)
        again.load(save_path)
        hero2 = again.characters.characters["hero"]
        assert_true(hero2.extra == {"mood": "happy", "outfit_id": 7},
                    f"连续存读两次后 extra 不应变形，实际：{hero2.extra}")


def test_snapshot_round_trips_character_extra() -> None:
    """快照往返同样保留角色 extra，不嵌套。"""

    script = StoryScript.from_dict([
        {"id": "b", "text": "场景乙", "background": "bg_b",
         "character": {"character_id": "hero", "position": "center"}, "next": "end"},
        {"id": "end", "text": "结束", "ending": "clear"},
    ])
    engine = GalGameEngine(script)
    engine.start("b")
    engine.characters.show("hero", mood="proud", tags=["a", "b"])
    snapshot = engine.snapshot()

    restored = GalGameEngine(script)
    restored.restore(snapshot)
    hero = restored.characters.characters["hero"]
    assert_true(hero.extra == {"mood": "proud", "tags": ["a", "b"]},
                f"快照还原后 extra 应保持顶层键，实际：{hero.extra}")


def test_rollback_manager() -> None:
    engine = GalGameEngine(build_script())
    engine.start("start")
    engine.choose(0)
    frame = engine.rollback_one()
    assert_true(frame.node_id == "start", "回滚后应回到上一个节点 start")
    assert_true(engine.state.current_node == "start", "回滚后当前节点应恢复")


def test_history_viewer() -> None:
    engine = GalGameEngine(build_script())
    engine.start("start")
    records = engine.history.search("早上好")
    assert_true(len(records) == 1, "应搜索到一条台词")


def test_variable_dictionary() -> None:
    dictionary = VariableDictionary([
        VariableDefinition(key="affection", type="int", default=0),
    ])
    engine = GalGameEngine(build_script())
    dictionary.apply_defaults(engine.state)
    assert_true(engine.state.get_var("affection") == 0, "默认变量应写入")
    errors = dictionary.validate(engine.state)
    assert_true(errors == [], f"变量校验错误: {errors}")


def test_validator_negative_edges() -> None:
    """校验器负面边界：非法嘴型/越界数值/反向裁切框/类型与 choices 不符均应被报告。"""

    from galgame_toolkit.rig.face import FaceMotionState

    bad_mouth = FaceMotionState(mouth_shape="zzz")
    assert_true(any("未知嘴型" in e for e in bad_mouth.validate()), "未知嘴型应被报告")

    bad_range = FaceMotionState(eye_open_left=1.5, blush=-0.2)
    range_errors = bad_range.validate()
    assert_true(any("0~1" in e for e in range_errors), "越界面部数值应被报告")

    invalid_crop = CropFrame(left=0.8, right=0.2, top=0.4, bottom=0.1)
    crop_errors = invalid_crop.validate()
    assert_true(any("左右" in e for e in crop_errors), "左右反向裁切框应被报告")
    assert_true(any("上下" in e for e in crop_errors), "上下反向裁切框应被报告")
    assert_true(CropFrame().validate() == [], "默认裁切框不应报错")

    dictionary = VariableDictionary([
        VariableDefinition(key="affection", type="int", default=0),
        VariableDefinition(key="rank", type="string", default="A", choices=["A", "B"]),
    ])
    engine = GalGameEngine(build_script())
    dictionary.apply_defaults(engine.state)

    engine.state.set_var("affection", "high")
    int_errors = dictionary.validate(engine.state)
    assert_true(any("affection" in e for e in int_errors), "字符串赋给 int 变量应被报告")

    engine.state.set_var("affection", True)
    bool_errors = dictionary.validate(engine.state)
    assert_true(any("affection" in e for e in bool_errors), "布尔值赋给 int 变量不应被当作整数")

    engine.state.set_var("affection", 3)
    engine.state.set_var("rank", "C")
    choice_errors = dictionary.validate(engine.state)
    assert_true(any("rank" in e for e in choice_errors), "choices 越界取值应被报告")


def test_face_brows_and_audio_spec_enum_edges() -> None:
    from galgame_toolkit.rig.face import FaceMotionState
    from galgame_toolkit.assets import AudioArtSpec

    bad_brows = FaceMotionState(brows="zzz")
    assert_true(any("未知眉毛" in e for e in bad_brows.validate()), "未知眉毛标签应被报告")
    assert_true(FaceMotionState().validate() == [], "默认眉毛不应报错")

    bad_kind = AudioArtSpec(audio_id="a", name="A", kind="zzz")
    assert_true(any("未知音频类型" in e for e in bad_kind.validate()), "未知音频类型应被报告")

    bad_volume = AudioArtSpec(audio_id="b", name="B", kind="bgm", volume=1.5)
    assert_true(any("0~1" in e for e in bad_volume.validate()), "越界音量应被报告")

    bad_duration = AudioArtSpec(audio_id="c", name="C", kind="se", duration=-1.0)
    assert_true(any("时长" in e for e in bad_duration.validate()), "负时长应被报告")

    ok_audio = AudioArtSpec(audio_id="d", name="D", kind="voice", volume=0.8, duration=3.0)
    assert_true(ok_audio.validate() == [], "合法音频规格不应报错")


def test_variable_dict_recognized_types_and_unknown() -> None:
    engine = GalGameEngine(build_script())
    dictionary = VariableDictionary([
        VariableDefinition(key="flag", type="bool", default=True),
        VariableDefinition(key="tags", type="list", default=[]),
        VariableDefinition(key="nick", type="string", default="x"),
        VariableDefinition(key="weird", type="timestamp", default=0),
    ])
    dictionary.apply_defaults(engine.state)
    errors = dictionary.validate(engine.state)
    assert_true(any("weird" in e and "类型未识别" in e for e in errors), "未知变量类型应被报告")

    engine.state.set_var("flag", "yes")
    bool_errors = dictionary.validate(engine.state)
    assert_true(any("flag" in e and "布尔值" in e for e in bool_errors), "非布尔值赋给 bool 变量应被报告")

    engine.state.set_var("flag", False)
    engine.state.set_var("tags", "not-a-list")
    list_errors = dictionary.validate(engine.state)
    assert_true(any("tags" in e and "列表" in e for e in list_errors), "非列表赋给 list 变量应被报告")


def test_variable_dict_default_matches_declared_type() -> None:
    engine = GalGameEngine(build_script())

    bad = VariableDictionary([
        VariableDefinition(key="score", type="int", default="not-a-number"),
        VariableDefinition(key="nick", type="string", default=12),
    ])
    errors = bad.validate(engine.state)
    joined = " | ".join(errors)
    assert_true("score" in joined and "默认值应为整数" in joined, "int 默认值类型不符应报错")
    assert_true("nick" in joined and "默认值应为字符串" in joined, "string 默认值类型不符应报错")

    good = VariableDictionary([
        VariableDefinition(key="score", type="int", default=5),
        VariableDefinition(key="nick", type="string", default="x"),
    ])
    good.apply_defaults(engine.state)
    assert_true(good.validate(engine.state) == [], "类型匹配的默认值不应报错")


def test_audio_manager_tracks_tracks_and_volume() -> None:
    audio = AudioManager(logger=lambda _: None)
    audio.play_bgm("audio/school.mp3", volume=0.8)
    audio.play_se("audio/click.wav", volume=0.6)
    audio.play_voice("audio/luna_01.ogg", volume=0.9)

    assert_true(audio.current_bgm == "audio/school.mp3", "应记录当前 BGM")
    assert_true(audio.current_se == "audio/click.wav", "应记录当前 SE")
    assert_true(audio.current_voice == "audio/luna_01.ogg", "应记录当前语音")
    assert_true(audio.bgm_volume == 0.8, "应记录 BGM 音量")

    audio.set_se_volume(1.5)
    assert_true(audio.se_volume == 1.0, "音量应限制在 0~1")
    description = audio.describe()
    assert_true(description["voice_volume"] == 0.9, "音频描述应包含语音音量")


def test_event_rule_engine() -> None:
    rules = EventRuleEngine([
        EventRule(
            event_name="met_luna",
            conditions=[{"type": "flag", "flag": "spoke_first"}],
            target_node="warm",
        )
    ])
    matched = rules.match("met_luna", {}, {"spoke_first"})
    assert_true(len(matched) == 1, "应匹配一条事件规则")

    report = RuleReferenceValidator().validate(rules.rules, build_script())
    assert_true(report.missing_targets == [], "现有规则目标节点应存在")

    broken_rule = EventRule(event_name="broken", conditions=[], target_node="missing_node")
    broken_report = RuleReferenceValidator().validate([broken_rule], build_script())
    assert_true("missing_node" in broken_report.missing_targets, "规则缺失目标节点应被报告")

    # None 目标：纯效果规则，不记缺失；空串目标：填了但无效，应记缺失。
    none_rule = EventRule(event_name="none", conditions=[], target_node=None)
    none_report = RuleReferenceValidator().validate([none_rule], build_script())
    assert_true(none_report.missing_targets == [], "无目标节点的纯效果规则不应记缺失")

    empty_rule = EventRule(event_name="empty", conditions=[], target_node="")
    empty_report = RuleReferenceValidator().validate([empty_rule], build_script())
    assert_true(empty_report.missing_targets == ["(空目标节点)"], "空串目标节点应记缺失")


def test_manifest_load() -> None:
    manifest_path = Path(__file__).parent.parent / "examples" / "manifest.json"
    bundle = load_manifest(manifest_path)
    assert_true(bundle.characters.has("luna"), "角色资源应注册")
    assert_true(bundle.backgrounds.has("school_gate"), "背景资源应注册")
    assert_true(bundle.audio.has("morning_bgm"), "音频资源应注册")


def test_settings_round_trip() -> None:
    settings = SettingsState(auto_play=True, bgm_volume=0.8)
    restored = SettingsState.from_dict(settings.to_dict())
    assert_true(restored.auto_play is True, "自动播放设置应还原")
    assert_true(restored.bgm_volume == 0.8, "BGM 音量应还原")


def test_settings_validates_volume_speed_and_font() -> None:
    good = SettingsState()
    assert_true(good.validate() == [], "默认设置不应报错")

    bad = SettingsState(bgm_volume=1.5, se_volume=-0.2, text_speed=-1, dialogue_font_size=0)
    errors = bad.validate()
    joined = " | ".join(errors)
    for token in ("bgm_volume", "se_volume", "文本速度", "对话框字号"):
        assert_true(token in joined, f"错误应覆盖 {token}: {joined}")


def test_art_spec_and_pipeline() -> None:
    character = CharacterArtSpec(
        character_id="luna",
        name="露娜",
        default_expression="smile",
        default_outfit="school_uniform",
        portraits=[],
        body_range="full_body",
    )
    background = BackgroundArtSpec(
        background_id="school_gate",
        name="校门",
        path="backgrounds/school_gate.png",
    )
    with tempfile.TemporaryDirectory() as directory:
        pipeline = ArtPipeline(directory)
        pipeline.ensure_directories()
        report = pipeline.build_report([character], [background])
        assert_true(len(report.missing_paths) > 0, "未接入素材时应报告缺失路径")
        assert_true("luna" in report.border_reports, "应生成边框风险报告")
        placeholder = write_placeholder(directory, "luna", "character", expression="smile")
        assert_true(placeholder.exists(), "占位 SVG 应写入成功")


def test_art_spec_validates_canvas_and_border_rule() -> None:
    bad_character = CharacterArtSpec(
        character_id="x",
        name="x",
        canvas=(0, 100),
        border_rule=BorderCleaningRule(max_border_ratio=1.5),
    )
    errors = bad_character.validate()
    joined = " | ".join(errors)
    assert_true("画布" in joined and "边框最大占比" in joined, "角色规格越界应报错: " + joined)

    bad_background = BackgroundArtSpec(background_id="x", name="x", canvas=(-1, 720))
    bg_errors = bad_background.validate()
    assert_true(any("画布" in e for e in bg_errors), "背景画布越界应报错")

    good = CharacterArtSpec(character_id="x", name="x")
    assert_true(good.validate() == [], "默认角色规格不应报错")


def test_border_policy_preserves_body() -> None:
    character = CharacterArtSpec(
        character_id="luna",
        name="露娜",
        pose="sitting",
        body_range="full_body",
    )
    report = BorderPolicy().evaluate(character)
    assert_true("legs" in report.body_risk_regions, "坐姿全身角色应标记腿部风险")
    assert_true(BorderPolicy().should_keep_body_margin(report), "存在身体风险时应保留边缘余量")
    assert_true(report.recommended_action == "mask_and_inspect", "身体风险场景应建议蒙版复查")


def test_game_config_validates_dialogue_defaults() -> None:
    good = GameConfig()
    assert_true(good.validate() == [], "默认配置不应报错")

    bad = GameConfig(dialogue={"type_speed": -0.1, "history_limit": -3})
    errors = bad.validate()
    joined = " | ".join(errors)
    assert_true("打字速度" in joined and "历史记录" in joined, "越界对话参数应报错: " + joined)


def test_layer_transparency_clamped_to_range() -> None:
    from galgame_toolkit.assets import BackgroundLayer, CharacterLayer

    char_layer = CharacterLayer()
    assert_true(char_layer.show("luna", transparency=150).transparency == 100, "角色透明度越上界应夹到 100")
    assert_true(char_layer.show("luna", transparency=-20).transparency == 0, "角色透明度越下界应夹到 0")

    bg_layer = BackgroundLayer()
    assert_true(bg_layer.set("bg.png", transparency=200).transparency == 100, "背景透明度越上界应夹到 100")
    assert_true(bg_layer.set("bg.png", transparency=-5).transparency == 0, "背景透明度越下界应夹到 0")


def test_novel_adapter_builds_runnable_script() -> None:
    novel_text = """
第一章 雨夜来客
林晚站在旧书店门口，雨水顺着屋檐落下来。她听见身后有人轻轻敲门，回头时，一位撑黑伞的少年站在巷口。

第二章 书页线索
少年把一本泛黄的书递过来。林晚翻开书页，旧地图指向城市边缘的钟楼。
"""
    document = NovelParser().parse_text(novel_text, "雨夜旧书店")
    outline = OutlineBuilder().build(document)
    result = NovelAdapter().adapt(outline)

    validator = ScriptValidator()
    report = validator.validate(result.script)
    assert_true(report.ok, f"改编脚本应通过校验: {report.errors}")
    assert_true(len(result.script.nodes) >= 3, "改编脚本应包含章节节点和结局节点")
    assert_true("ending" in result.script.nodes, "应生成结局节点")
    assert_true(result.asset_manifest["characters"], "应生成角色素材清单")

    engine = GalGameEngine(result.script)
    frame = engine.start(outline.plot_points[0].point_id)
    assert_true(frame.node_id == outline.plot_points[0].point_id, "应能启动改编脚本")
    if frame.choices:
        frame = engine.choose(0)
    else:
        frame = engine.next()
    assert_true(frame.node_id in result.script.nodes, "后续节点应存在于改编脚本")


def test_novel_adapter_emits_art_requests_and_quiz_structure() -> None:
    novel_text = """
第一章 雨夜来客
林晚站在旧书店门口，听见身后有人敲门，一位撑黑伞的少年站在巷口。
"""
    document = NovelParser().parse_text(novel_text, "雨夜旧书店")
    outline = OutlineBuilder().build(document)
    result = NovelAdapter().adapt(outline)

    assert_true(len(result.art_requests) >= 1, "应为每个剧情节点生成素材需求卡")
    first_request = result.art_requests[0]
    assert_true(first_request.characters, "素材需求卡应包含角色立绘需求")
    assert_true(first_request.background, "素材需求卡应包含背景需求")
    assert_true(len(result.quiz_questions) == 1, "应保留占位问答题结构")
    quiz = result.quiz_questions[0]
    assert_true(quiz.correct_option() is not None, "占位问答题应带正确选项")
    assert_true(quiz.tags == ["placeholder"], "占位题目应标记为待扩写")

    exported = NovelAdapter().adapt(outline).to_export()
    assert_true("art_requests" in exported, "导出 JSON 应包含素材需求卡")
    assert_true("quiz_questions" in exported, "导出 JSON 应包含问答题")


def test_placeholder_story_adapter_keeps_interface() -> None:
    novel_text = """
第一章 来客
林晚推开旧书店的门，看见少年站在书架旁。
"""
    document = NovelParser().parse_text(novel_text, "旧书店")
    outline = OutlineBuilder().build(document)
    payload = PlaceholderStoryAdapter().adapt(outline)

    assert_true(payload["adapter"] == "placeholder", "占位适配器应标记自身类型")
    assert_true(payload["nodes"] == [], "占位适配器不应伪造剧情节点")
    assert_true(payload["outline"]["title"] == "旧书店", "占位适配器应保留大纲标题")


def test_novel_gb18030_fallback_and_source_file() -> None:
    from galgame_toolkit.common.errors import NovelParseError  # noqa: F401

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "book.txt"
        path.write_text("序章 开端\n四叔站在堂屋里。", encoding="gb18030")
        document = NovelParser().parse_file(path)
        assert_true(document.source_file == str(path), "parse_file 应回填来源文件路径")
        assert_true("四叔" in document.all_text(), "GB18030 回退解码应读出中文")
        assert_true(document.sections[0].source_file == str(path), "章节应回填来源文件")


def test_novel_missing_file_empty_and_decode_error() -> None:
    from galgame_toolkit.common.errors import NovelParseError

    missing = Path(tempfile.gettempdir()) / "no_such_novel_xyz.txt"
    try:
        NovelParser().parse_file(missing)
        assert_true(False, "缺文件应抛 NovelParseError")
    except NovelParseError:
        pass

    try:
        NovelParser().parse_text("   \n")
        assert_true(False, "空文档应抛 NovelParseError")
    except NovelParseError:
        pass

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "empty.txt"
        path.write_bytes(b"")
        try:
            NovelParser().parse_file(path)
            assert_true(False, "空文件应抛 NovelParseError")
        except NovelParseError:
            pass


def test_novel_variant_chapter_titles_recognized() -> None:
    novel_text = """
楔子
山村的夜很静。
卷一 重逢
少年推开了门。
1、初遇
她在街角停下。
# 尾声
故事暂时告一段落。
"""
    document = NovelParser().parse_text(novel_text, "变体标题")
    titles = [section.title for section in document.sections]
    assert_true(len(document.sections) == 4, f"应识别四种变体标题，实际 {titles}")
    assert_true(any("楔子" in title for title in titles), "应识别楔子标题")
    assert_true(any("卷一" in title for title in titles), "应识别卷一标题")
    assert_true(any("初遇" in title for title in titles), "应识别数字编号标题")
    assert_true(any("尾声" in title for title in titles), "应识别 markdown 尾声标题")


def test_novel_dialogue_attribution_first_speaker() -> None:
    novel_text = """
第一章 归乡
四叔听见脚步声，高声说：“你又来了。”
“我这回是来告别的。”
"""
    document = NovelParser().parse_text(novel_text, "归乡")
    OutlineBuilder().build(document)
    speakers = [dialogue.speaker for dialogue in document.sections[0].dialogues]
    assert_true(len(speakers) == 2, f"应切出两行台词: {speakers}")
    assert_true(speakers[0] == "四叔", f"称谓在前的台词应归属四叔: {speakers}")
    assert_true(speakers[1] in ("", "四叔"), "第二行无明确称谓时留空或就近归属，不应伪造新角色")


def test_novel_characters_drop_narrative_phrases() -> None:
    novel_text = """
第一章 寒暄之后
她先这样问，四叔且走而且高声地说：“下雪了。”
“是的。”四婶应道。
"""
    document = NovelParser().parse_text(novel_text, "寒暄")
    outline = OutlineBuilder().build(document)
    names = [character.name for character in outline.characters]
    assert_true(all("之后" not in name and "地" not in name for name in names), f"角色名不应粘连状语: {names}")
    assert_true("大家" not in names, "代词群体不应作为角色")


def test_novel_plain_quote_dialogue_extracted() -> None:
    from galgame_toolkit.toolbox.analysis import adapt_novel_to_script

    novel_text = """
第一章 来客
林晚说: "请进。"
"就按你说的办。"林晚答道。
"""
    response = adapt_novel_to_script(text=novel_text, title="直引号")
    report = response["report"]
    assert_true(report["dialogue_lines"] == 2, f"直引号配对应切出两行台词: {report}")
    assert_true("林晚" in report["characters"], "称谓在前/在后都应归属林晚并进入角色表")
    assert_true(report["attributed_lines"] == 2, "两行直引号台词都应归属")
    assert_true(all("按你" not in name for name in report["characters"]), "称谓在后不应抽出台词内片段脏名")


def test_novel_attributed_speaker_enters_character_list() -> None:
    from galgame_toolkit.toolbox.analysis import adapt_novel_to_script

    # 未知称谓只出现一次，归属成功后仍应进角色清单，避免节点 speaker 悬空。
    novel_text = """
第一章 雨巷
沈青说：“雨停了。”
"""
    response = adapt_novel_to_script(text=novel_text, title="雨巷")
    report = response["report"]
    assert_true("沈青" in report["characters"], "归属成功的未知说话人应进入角色清单")
    assert_true(report["attributed_lines"] == 1, "归属台词应计入归属数")


def test_novel_import_report_has_stats() -> None:
    from galgame_toolkit.toolbox.analysis import adapt_novel_to_script

    novel_text = """
第一章 来客
四叔说：“请进。”
"""
    response = adapt_novel_to_script(text=novel_text, title="来客")
    report = response["report"]
    for key in ("character_count", "characters", "dialogue_lines", "attributed_lines", "unresolved_lines", "nodes"):
        assert_true(key in report, f"质量报告应包含 {key}")
    assert_true(report["dialogue_lines"] == 1, "应统计到一行台词")
    assert_true(report["attributed_lines"] == 1, "归属台词应计入归属数")


def test_cli_novel_import_command_writes_script() -> None:
    from galgame_toolkit.cli import run as cli_run

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "book.txt"
        src.write_text("第一章 开端\n四叔说：“请坐。”\n", encoding="utf-8")
        out_dir = Path(tmp) / "out"
        exit_code = cli_run(["novel-import", str(src), "--out", str(out_dir), "--title", "开端"])
        assert_true(exit_code == 0, f"novel-import 应退出 0，实际 {exit_code}")
        assert_true((out_dir / "adapted.json").exists(), "目录输出应生成 adapted.json")


def test_cli_draft_and_build_command_roundtrip() -> None:
    from galgame_toolkit.cli import run as cli_run

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "book.txt"
        src.write_text("第一章 开端\n四叔说：“请坐。”\n（微微一笑）\n", encoding="utf-8")
        draft_path = Path(tmp) / "draft.json"
        review_path = Path(tmp) / "review.json"
        code1 = cli_run(
            ["novel-draft", str(src), "--out", str(draft_path), "--review", str(review_path), "--title", "开端"]
        )
        assert_true(code1 == 0, f"novel-draft 应退出 0，实际 {code1}")
        assert_true(draft_path.exists(), "应生成格式化剧本")
        script_path = Path(tmp) / "script.json"
        code2 = cli_run(
            ["draft-build", str(draft_path), "--review", str(review_path), "--out", str(script_path), "--include-pending"]
        )
        assert_true(code2 == 0, f"draft-build 应退出 0，实际 {code2}")
        assert_true(script_path.exists(), "应生成剧情脚本")


def test_novel_adverb_action_phrase_not_speaker() -> None:
    from galgame_toolkit.toolbox.analysis import adapt_novel_to_script

    novel_text = """
第一章 归乡
四叔听见脚步声，极秘密地低声说：“你又来了。”
阿青抬起头说：“雨停了就走吧。”
"""
    response = adapt_novel_to_script(text=novel_text, title="归乡")
    names = response["report"]["characters"]
    assert_true(
        not any("秘密" in name or "抬起" in name for name in names),
        f"状语/动作短语不应成为角色: {names}",
    )
    speakers = [
        dialogue.get("speaker")
        for node in response["result"].script.nodes.values()
        for dialogue in node.meta.get("dialogues", [])
    ]
    assert_true(
        not any("秘密" in s or "抬起" in s for s in speakers if s),
        f"状语/动作短语不应归属说话人: {speakers}",
    )


def test_novel_main_node_speaker_is_narrator() -> None:
    from galgame_toolkit.toolbox.analysis import adapt_novel_to_script

    novel_text = """
第一章 来客
四叔说：“请进。”
“就按你说的办。”
"""
    result = adapt_novel_to_script(text=novel_text, title="来客")["result"]
    for node in result.script.nodes.values():
        if "_dlg_" not in node.id and node.id != "ending":
            assert_true(
                node.speaker == "旁白",
                f"主干叙述节点说话人应为旁白: {node.id}={node.speaker}",
            )


def test_adapter_whiteboard_character_registered() -> None:
    from galgame_toolkit.story_builder import (
        CharacterBrief,
        NovelAdapter,
        PlotPoint,
        StoryOutline,
    )

    point = PlotPoint(
        point_id="p1",
        title="第一章",
        summary="外部剧本。",
        section_id="section_001",
        characters=[],
        dialogues=[{"speaker": "路人甲", "text": "借过一下。"}],
        lines=[],
    )
    outline = StoryOutline(
        title="白板",
        plot_points=[point],
        characters=[CharacterBrief(character_id="si_shu", name="四叔")],
        scenes=[],
    )
    result = NovelAdapter().adapt(outline)
    manifest_names = list(result.asset_manifest["characters"].keys())
    assert_true(
        "路人甲" in manifest_names,
        f"未登记说话人应补白板角色进素材清单: {manifest_names}",
    )
    whiteboard = [b for b in result.outline.characters if b.name == "路人甲"]
    assert_true(
        whiteboard and "白板" in " ".join(whiteboard[0].notes),
        "白板角色卡应标注占位备注",
    )


def test_annotator_rule_injection_matches_default() -> None:
    from galgame_toolkit.story_builder import RuleAnnotator, OutlineBuilder

    novel_text = """
第一章 归乡
四叔听见脚步声，高声说：“你又来了。”
“我这回是来告别的。”
"""
    default_doc = NovelParser().parse_text(novel_text, "归乡")
    default_outline = OutlineBuilder().build(default_doc)

    injected_doc = NovelParser().parse_text(novel_text, "归乡")
    injected_outline = OutlineBuilder(RuleAnnotator()).build(injected_doc)

    default_names = [character.name for character in default_outline.characters]
    injected_names = [character.name for character in injected_outline.characters]
    assert_true(
        default_names == injected_names,
        f"显式规则标注器结果应与默认一致: {default_names} vs {injected_names}",
    )
    assert_true(len(default_outline.scenes) == len(injected_outline.scenes), "场景数应一致")
    default_speakers = [dialogue.speaker for dialogue in default_doc.sections[0].dialogues]
    injected_speakers = [dialogue.speaker for dialogue in injected_doc.sections[0].dialogues]
    assert_true(default_speakers == injected_speakers, "台词归属口径应一致")


def test_annotator_factory_and_llm_placeholder() -> None:
    from galgame_toolkit.story_builder import (
        HybridAnnotator,
        LlmAnnotator,
        LlmClientError,
        RuleAnnotator,
        create_annotator,
    )

    rule = create_annotator("rule")
    assert_true(isinstance(rule, RuleAnnotator), "工厂 rule 应返回规则标注器")
    llm = create_annotator("llm")
    assert_true(isinstance(llm, LlmAnnotator), "工厂 llm 应返回 LLM 标注器")
    hybrid = create_annotator("hybrid")
    assert_true(isinstance(hybrid, HybridAnnotator), "工厂 hybrid 应返回混合标注器")

    # 未注入凭证客户端时，标注走明确错误，由调用方回退规则兜底。
    doc = NovelParser().parse_text("第一章 开端\n四叔说：“请坐。”\n", "占位")
    try:
        llm.annotate(doc.sections)
        assert_true(False, "无凭证 LLM 标注器应抛 LlmClientError")
    except LlmClientError:
        pass

    try:
        create_annotator("unknown")
        assert_true(False, "未知标注器类型应抛 ValueError")
    except ValueError:
        pass


def test_llm_annotator_with_mock_transport() -> None:
    import json as _json
    from galgame_toolkit.story_builder import (
        LlmAnnotator,
        LlmConfig,
        NovelParser,
        OpenAiCompatibleClient,
    )

    payload = {
        "sections": [
            {
                "section_id": "section_001",
                "dialogues": [
                    {"speaker": "四叔", "text": "请坐。"},
                    {"speaker": "林晚", "text": "我这回是来告别的。"},
                ],
                "characters": [
                    {"name": "四叔", "role": "support", "personality": ["沉稳"], "relationships": ["长辈"]},
                    {"name": "林晚", "role": "deuteragonist", "personality": ["克制"], "relationships": []},
                ],
                "scenes": [{"name": "老屋堂屋", "atmosphere": "日常"}],
                "choices": [],
            }
        ]
    }
    # 模型输出常带 ```json 围栏，解析层应剥离后再取对象。
    content = "```json\n" + _json.dumps(payload, ensure_ascii=False) + "\n```"

    def transport(_request: dict) -> dict:
        return {"choices": [{"message": {"content": content}}]}

    config = LlmConfig(endpoint="http://127.0.0.1", api_key="test-key", model="mock")
    client = OpenAiCompatibleClient(config=config, transport=transport)
    annotator = LlmAnnotator(client=client)

    doc = NovelParser().parse_text(
        "第一章 开端\n四叔说：“请坐。”\n“我这回是来告别的。”\n", "占位"
    )
    result = annotator.annotate(doc.sections)

    names = {character.name for character in result.characters}
    assert_true({"四叔", "林晚"} <= names, "模型抽到的角色应落表")
    assert_true(any(scene.name == "老屋堂屋" for scene in result.scenes), "模型抽到的场景应落表")
    dialogues = doc.sections[0].dialogues
    assert_true(dialogues[0].speaker == "四叔", "首条台词应归属四叔")
    assert_true(dialogues[1].speaker == "林晚", "次条台词应归属林晚")


def test_llm_model_structured_lines_flow_into_draft() -> None:
    import json as _json
    from galgame_toolkit.story_builder import (
        LlmAnnotator,
        LlmConfig,
        NovelParser,
        OpenAiCompatibleClient,
        OutlineBuilder,
        ScriptDraft,
    )

    payload = {
        "sections": [
            {
                "section_id": "section_001",
                "dialogues": [
                    {"speaker": "四叔", "text": "请坐。"},
                ],
                "characters": [],
                "scenes": [],
                "choices": [],
                "lines": [
                    {
                        "line_type": "emotion",
                        "speaker": "四叔",
                        "text": "皱眉",
                        "target": {"character_id": "si_shu", "expression": "皱眉"},
                    },
                    {
                        "line_type": "choice",
                        "text": "留下",
                        "branch": {"group": "g1", "option_index": 0},
                    },
                ],
            }
        ]
    }

    def transport(_request: dict) -> dict:
        return {"choices": [{"message": {"content": _json.dumps(payload, ensure_ascii=False)}}]}

    config = LlmConfig(endpoint="http://127.0.0.1", api_key="test-key", model="mock")
    client = OpenAiCompatibleClient(config=config, transport=transport)
    doc = NovelParser().parse_text(
        "第一章 开端\n四叔说：“请坐。”\n“我这回是来告别的。”\n", "占位"
    )
    outline = OutlineBuilder(LlmAnnotator(client=client)).build(doc)

    lines = outline.plot_points[0].lines
    types = [line.get("line_type") for line in lines]
    texts = [line.get("text") for line in lines]
    assert_true("emotion" in types and "choice" in types, "模型结构化行应进入草稿")
    assert_true("皱眉" in texts and "留下" in texts, "模型行文本应保留")
    assert_true("请坐。" in texts, "模型认领的台词应保留")
    assert_true("我这回是来告别的。" in texts, "模型未认领的台词应由规则补缺")

    model_index = min(i for i, text in enumerate(texts) if text in {"皱眉", "留下"})
    rule_fallback_index = texts.index("我这回是来告别的。")
    assert_true(model_index < rule_fallback_index, "模型行应排在规则补缺行之前")

    draft = ScriptDraft.from_outline(outline)
    assert_true(len(draft.chapters[0].lines) == len(lines), "草稿行序应与大纲一致")


def test_llm_model_invalid_lines_are_filtered() -> None:
    import json as _json
    from galgame_toolkit.story_builder import (
        LlmAnnotator,
        LlmConfig,
        NovelParser,
        OpenAiCompatibleClient,
        OutlineBuilder,
    )

    payload = {
        "sections": [
            {
                "section_id": "section_001",
                "dialogues": [],
                "characters": [],
                "scenes": [],
                "choices": [],
                "lines": [
                    {"line_type": "teleport", "text": "越界类型"},
                    {"line_type": "action", "text": ""},
                    {"line_type": "emotion", "text": "轻笑"},
                ],
            }
        ]
    }

    def transport(_request: dict) -> dict:
        return {"choices": [{"message": {"content": _json.dumps(payload, ensure_ascii=False)}}]}

    config = LlmConfig(endpoint="http://127.0.0.1", api_key="test-key", model="mock")
    client = OpenAiCompatibleClient(config=config, transport=transport)
    doc = NovelParser().parse_text("第一章 开端\n四叔说：“请坐。”\n", "占位")
    outline = OutlineBuilder(LlmAnnotator(client=client)).build(doc)

    lines = outline.plot_points[0].lines
    texts = [line.get("text") for line in lines]
    types = [line.get("line_type") for line in lines]
    assert_true("轻笑" in texts, "合法模型行应保留")
    assert_true("越界类型" not in texts, "非法行类型应过滤")
    assert_true("teleport" not in types, "非法行类型不应进入草稿")
    assert_true("请坐。" in texts, "规则台词仍应兜底保留")


def test_llm_reviewer_with_mock_transport() -> None:
    import json as _json
    from galgame_toolkit.story_builder import (
        DraftChapter,
        LlmConfig,
        LlmReviewer,
        OpenAiCompatibleClient,
        ScriptDraft,
    )
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    payload = {
        "reviews": [
            {"line_id": "d__000", "status": "changed", "notes": "归属应改为林晚",
             "suggested": {"speaker": "林晚"}, "criteria": ["speaker_match"]},
            {"line_id": "d__001", "status": "confirmed", "notes": "台词成立", "suggested": {}, "criteria": []},
            {"line_id": "d__999", "status": "rejected", "notes": "编造", "suggested": {}, "criteria": []},
        ]
    }

    def transport(_request: dict) -> dict:
        return {"choices": [{"message": {"content": _json.dumps(payload, ensure_ascii=False)}}]}

    config = LlmConfig(endpoint="http://127.0.0.1", api_key="test-key", model="mock")
    client = OpenAiCompatibleClient(config=config, transport=transport)
    reviewer = LlmReviewer(client=client)

    draft = ScriptDraft(
        title="审查例",
        chapters=[DraftChapter(
            chapter_id="p1",
            title="第一章",
            lines=[
                ScriptLine(line_id="d__000", line_type="dialogue", speaker="甲", text="台词一"),
                ScriptLine(line_id="d__001", line_type="dialogue", speaker="乙", text="台词二"),
            ],
        )],
    )
    review_pass = reviewer.review(draft)

    first = review_pass.get("d__000")
    assert_true(first is not None and first.status == "changed", "首行应记为改判")
    assert_true(first.suggested.get("speaker") == "林晚", "改判建议应回填说话人")
    second = review_pass.get("d__001")
    assert_true(second is not None and second.status == "confirmed", "次行应记为通过")
    assert_true(review_pass.get("d__999") is None, "编造行 id 不应登记")


def test_llm_client_missing_credentials_raises() -> None:
    from galgame_toolkit.story_builder import (
        DraftChapter,
        LlmClientError,
        LlmConfig,
        LlmReviewer,
        OpenAiCompatibleClient,
        ScriptDraft,
    )

    config = LlmConfig(endpoint="http://127.0.0.1", api_key=None, model="mock")
    client = OpenAiCompatibleClient(config=config)
    try:
        client.chat([{"role": "user", "content": "hi"}])
        assert_true(False, "无凭证客户端 chat 应抛 LlmClientError")
    except LlmClientError:
        pass

    # 审查器在无凭证时同样抛错，不静默退化为规则。
    empty_draft = ScriptDraft(
        title="空例",
        chapters=[DraftChapter(chapter_id="p1", title="第一章", lines=[])],
    )
    reviewer = LlmReviewer()
    try:
        reviewer.review(empty_draft)
        assert_true(False, "无凭证审查器应抛 LlmClientError")
    except LlmClientError:
        pass


def test_hybrid_annotator_falls_back_to_rule_without_model() -> None:
    from galgame_toolkit.story_builder import (
        HybridAnnotator,
        NovelParser,
        OutlineBuilder,
        RuleAnnotator,
    )

    text = "第一章 归乡\n四叔听见脚步声，高声说：“你又来了。”\n“我这回是来告别的。”\n"
    rule_doc = NovelParser().parse_text(text, "归乡")
    rule_outline = OutlineBuilder(RuleAnnotator()).build(rule_doc)

    hybrid_doc = NovelParser().parse_text(text, "归乡")
    hybrid = HybridAnnotator()  # 未注入模型，退化为纯规则兜底
    hybrid_outline = OutlineBuilder(hybrid).build(hybrid_doc)

    rule_names = [character.name for character in rule_outline.characters]
    hybrid_names = [character.name for character in hybrid_outline.characters]
    assert_true(rule_names == hybrid_names, "无模型时混合标注器应退化为规则结果")
    rule_speakers = [dialogue.speaker for dialogue in rule_doc.sections[0].dialogues]
    hybrid_speakers = [dialogue.speaker for dialogue in hybrid_doc.sections[0].dialogues]
    assert_true(rule_speakers == hybrid_speakers, "退化兜底台词归属口径应一致")


def test_hybrid_merge_prefers_model_and_fills_rule() -> None:
    from galgame_toolkit.story_builder import (
        CharacterBrief,
        HybridAnnotator,
        SceneBrief,
    )

    rule_chars = [CharacterBrief(character_id="a", name="四叔")]
    model_chars = [CharacterBrief(character_id="b", name="沈青")]
    merged = HybridAnnotator._merge_characters(rule_chars, model_chars)
    names = [character.name for character in merged]
    assert_true("沈青" in names and "四叔" in names, "合并应模型优先并补充规则角色")

    rule_scenes = [SceneBrief(scene_id="s1", name="旧书店")]
    model_scenes = [SceneBrief(scene_id="s2", name="钟楼")]
    merged_scenes = HybridAnnotator._merge_scenes(rule_scenes, model_scenes)
    scene_names = [scene.name for scene in merged_scenes]
    assert_true("钟楼" in scene_names and "旧书店" in scene_names, "场景合并应模型优先并补充规则场景")


def test_model_name_validation_filters_dirty_names() -> None:
    from galgame_toolkit.story_builder import is_valid_model_name

    assert_true(is_valid_model_name("沈青"), "合法汉字人名应通过")
    assert_true(is_valid_model_name("John"), "合法西文人名应通过")
    assert_true(not is_valid_model_name("大家"), "叙事群体词不应通过")
    assert_true(not is_valid_model_name("之后"), "含停用状语字不应通过")
    assert_true(not is_valid_model_name("按你"), "含停用代词字不应通过")



def test_p0_1_llm_factories_default_construct_client() -> None:
    import os
    from galgame_toolkit.story_builder import (
        LlmAnnotator,
        LlmReviewer,
        create_annotator,
        create_reviewer,
    )

    os.environ["TOOLKIT_LLM_API_KEY"] = "sk-test-fake-for-check"
    try:
        annotator = LlmAnnotator()
        reviewer = LlmReviewer()
        assert_true(annotator._client is not None, "不传客户端时应按环境变量默认构造")
        assert_true(annotator._client.has_credentials(), "应从环境变量读到凭证")
        assert_true(reviewer._client is not None, "审查器也应默认构造客户端")
        assert_true(reviewer._client.has_credentials(), "审查器应从环境变量读到凭证")
        assert_true(isinstance(create_annotator("llm"), LlmAnnotator), "llm 工厂不应产出空客户端")
        assert_true(isinstance(create_reviewer("llm"), LlmReviewer), "llm 审查工厂不应产出空客户端")
    finally:
        os.environ.pop("TOOLKIT_LLM_API_KEY", None)


def test_p0_2_hybrid_falls_back_when_model_raises() -> None:
    from galgame_toolkit.story_builder import HybridAnnotator, LlmClientError, SourceSection
    from galgame_toolkit.story_builder.source import DialogueLine

    class _BoomModel:
        def annotate(self, sections):
            raise LlmClientError("缺凭证 / 不可达")

    section = SourceSection(
        section_id="s1",
        title="开场",
        text="你好。",
        dialogues=[DialogueLine(speaker="林晚", text="你好。")],
    )
    hybrid = HybridAnnotator(model=_BoomModel())
    result = hybrid.annotate([section])  # 模型失败应回退规则，不冒泡
    assert_true(result.characters is not None, "回退规则结果应保留角色")
    assert_true(result.scenes is not None, "回退规则结果应保留场景")


def test_p0_3_hybrid_merge_keeps_structured_lines() -> None:
    from galgame_toolkit.story_builder import (
        AnnotationResult,
        HybridAnnotator,
        SourceSection,
    )
    from galgame_toolkit.story_builder.source import DialogueLine

    class _StubModel:
        def annotate(self, sections):
            return AnnotationResult(
                characters=[],
                scenes=[],
                structured_lines=[{"line_type": "emotion"}],
            )

    section = SourceSection(
        section_id="s1",
        title="开场",
        text="你好。",
        dialogues=[DialogueLine(speaker="林晚", text="你好。")],
    )
    hybrid = HybridAnnotator(model=_StubModel())
    result = hybrid.annotate([section])
    assert_true(
        len(result.structured_lines) == 1,
        f"hybrid 合并不应丢失结构化行：{result.structured_lines}",
    )


def test_p0_4_model_output_null_and_bad_types_safe() -> None:
    from galgame_toolkit.story_builder import LlmAnnotator, LlmClientError

    payload = (
        '{"sections": [{"section_id": "s1",'
        '"dialogues": null, "characters": null, "scenes": null,'
        '"choices": [{"text": "往前走", "next": null, "conditions": null,'
        '"effects": null, "group": "g", "option_index": "abc"}],'
        '"lines": null}]}'
    )
    annotations = LlmAnnotator._parse_annotations(payload)
    assert_true(len(annotations) == 1, "null 空字段应解析为空集合而非崩溃")
    choice = annotations[0].choices[0]
    assert_true(choice.conditions == [], "null conditions 应为空列表")
    assert_true(choice.effects == {}, "null effects 应为空字典")
    assert_true(choice.option_index == -1, "非法序号应兜底 -1")
    assert_true(annotations[0].structured_lines == [], "null lines 应为空列表")

    try:
        LlmAnnotator._parse_annotations("{not json")
    except LlmClientError:
        pass
    else:
        assert_true(False, "非法 JSON 应归一化为 LlmClientError")


def test_p1_5_model_name_rejects_adhesive_phrases() -> None:
    from galgame_toolkit.story_builder import is_valid_model_name

    for name in ["抬头", "连忙", "转身", "站起来"]:
        assert_true(not is_valid_model_name(name), f"动作 / 状语短语 {name} 应按规则口径拒绝")
    assert_true(is_valid_model_name("林晚"), "合法人名应通过")


def test_p1_6_backfill_pairs_ordered_and_keeps_speaker() -> None:
    from galgame_toolkit.story_builder import (
        LlmAnnotator,
        ModelAnnotation,
        ModelDialogue,
        OpenAiCompatibleClient,
        SourceSection,
    )
    from galgame_toolkit.story_builder.source import DialogueLine

    section = SourceSection(
        section_id="s1",
        title="开场",
        text="嗯。\n嗯。",
        dialogues=[
            DialogueLine(speaker="", text="嗯。"),
            DialogueLine(speaker="", text="嗯。"),
        ],
    )
    annotation = ModelAnnotation(
        section_id="s1",
        dialogues=[
            ModelDialogue(speaker="", text="嗯。"),
            ModelDialogue(speaker="乙", text="嗯。"),
        ],
    )
    annotator = LlmAnnotator(client=OpenAiCompatibleClient())
    annotator._backfill([section], [annotation])
    speakers = [dialogue.speaker for dialogue in section.dialogues]
    assert_true(speakers == ["", "乙"], f"重复台词应按出现顺序配对：{speakers}")

    section2 = SourceSection(
        section_id="s1",
        title="开场",
        text="喂。",
        dialogues=[DialogueLine(speaker="甲", text="喂。")],
    )
    annotation2 = ModelAnnotation(
        section_id="s1", dialogues=[ModelDialogue(speaker="", text="喂。")]
    )
    annotator._backfill([section2], [annotation2])
    assert_true(section2.dialogues[0].speaker == "甲", "空 speaker 不应清空已有归属")


def test_llm_annotator_prompt_injection_window() -> None:
    import json as _json
    from galgame_toolkit.story_builder import (
        LlmAnnotator,
        LlmConfig,
        NovelParser,
        OpenAiCompatibleClient,
    )

    payload = {
        "sections": [
            {
                "section_id": "section_001",
                "dialogues": [{"speaker": "林晚", "text": "你好。"}],
                "characters": [],
                "scenes": [],
                "choices": [],
            }
        ]
    }
    captured: list[dict] = []

    def transport(request: dict) -> dict:
        captured.append(request)
        return {"choices": [{"message": {"content": _json.dumps(payload, ensure_ascii=False)}}]}

    config = LlmConfig(endpoint="http://127.0.0.1", api_key="test-key", model="mock")
    client = OpenAiCompatibleClient(config=config, transport=transport)

    # system_prompt 覆盖默认系统提示词。
    annotator = LlmAnnotator(client=client, system_prompt="CUSTOM_ANNOTATOR_SYS")
    doc = NovelParser().parse_text("第一章 开端\n林晚说：“你好。”\n", "占位")
    annotator.annotate(doc.sections)
    messages = captured[-1]["messages"]
    assert_true(
        any(m["role"] == "system" and "CUSTOM_ANNOTATOR_SYS" in m["content"] for m in messages),
        "注入的 system_prompt 应进入标注报文",
    )

    # message_builder 整体替换报文构造。
    annotator2 = LlmAnnotator(
        client=client,
        message_builder=lambda sections: [{"role": "system", "content": "BUILDER_REPLACED"}],
    )
    annotator2.annotate(doc.sections)
    messages2 = captured[-1]["messages"]
    assert_true(
        messages2[0]["content"] == "BUILDER_REPLACED",
        "message_builder 应整体替换报文",
    )


def test_llm_reviewer_criteria_and_prompt_injection_window() -> None:
    import json as _json
    from galgame_toolkit.story_builder import (
        DraftChapter,
        LlmConfig,
        LlmReviewer,
        OpenAiCompatibleClient,
        ScriptDraft,
    )
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    payload = {
        "reviews": [
            {"line_id": "d__000", "status": "confirmed", "notes": "ok", "suggested": {}, "criteria": []}
        ]
    }

    captured: list[dict] = []

    def transport(request: dict) -> dict:
        captured.append(request)
        return {"choices": [{"message": {"content": _json.dumps(payload, ensure_ascii=False)}}]}

    config = LlmConfig(endpoint="http://127.0.0.1", api_key="test-key", model="mock")
    client = OpenAiCompatibleClient(config=config, transport=transport)

    custom_criteria = [{"key": "short_name", "label": "短名优先", "hint": "短称谓也应保留"}]
    reviewer = LlmReviewer(client=client, criteria=custom_criteria)
    draft = ScriptDraft(
        title="审查例",
        chapters=[DraftChapter(
            chapter_id="p1",
            title="第一章",
            lines=[ScriptLine(line_id="d__000", line_type="dialogue", speaker="甲", text="台词一")],
        )],
    )
    review_pass = reviewer.review(draft)
    assert_true(review_pass.criteria == custom_criteria, "注入准则应进入审查记录")
    messages = captured[-1]["messages"]
    assert_true(
        any(m["role"] == "system" and "短名优先" in m["content"] for m in messages),
        "准则 label 应派生进审查系统提示词",
    )

    # system_prompt 覆盖派生提示词。
    reviewer2 = LlmReviewer(client=client, system_prompt="CUSTOM_REVIEW_SYS")
    reviewer2.review(draft)
    messages2 = captured[-1]["messages"]
    assert_true(
        any(m["role"] == "system" and m["content"] == "CUSTOM_REVIEW_SYS" for m in messages2),
        "system_prompt 应覆盖派生提示词",
    )


def test_model_name_validation_thresholds_are_parameterized() -> None:
    from galgame_toolkit.story_builder import is_valid_model_name

    assert_true(is_valid_model_name("A", min_length=1), "放宽下限后单字符名应通过")
    assert_true(not is_valid_model_name("A"), "默认下限 2 时单字符名应拒绝")
    long_name = "abcdefghijklmnopqrst"
    assert_true(is_valid_model_name(long_name, max_length=20), "放宽上限后长译名应通过")
    assert_true(not is_valid_model_name(long_name), "默认上限 12 时长名应拒绝")
    assert_true(is_valid_model_name("12", require_alpha=False), "关闭字母要求后纯数字编号应通过")
    assert_true(not is_valid_model_name("12"), "默认要求含字母字符时纯数字应拒绝")


def test_scriptline_roundtrip_and_type_validation() -> None:
    from galgame_toolkit.story_builder import (
        EXAMPLE_SCRIPT_LINE,
        LINE_EMOTION,
        ScriptLine,
        is_valid_line_type,
    )

    line = ScriptLine.from_dict(EXAMPLE_SCRIPT_LINE)
    restored = ScriptLine.from_dict(line.to_dict())
    assert_true(restored.line_id == EXAMPLE_SCRIPT_LINE["line_id"], "序列化往返应保留行 id")
    assert_true(restored.target.get("expression") == "smile", "往返应保留建模指令")
    assert_true(is_valid_line_type(LINE_EMOTION), "合法行类型应通过")
    assert_true(not is_valid_line_type("bogus"), "非法行类型应拒绝")


def test_choice_line_roundtrip_keeps_branch() -> None:
    from galgame_toolkit.story_builder import (
        EXAMPLE_CHOICE_LINE,
        LINE_CHOICE,
        ScriptLine,
        is_valid_line_type,
    )

    line = ScriptLine.from_dict(EXAMPLE_CHOICE_LINE)
    restored = ScriptLine.from_dict(line.to_dict())
    assert_true(is_valid_line_type(LINE_CHOICE), "选项行类型应合法")
    assert_true(restored.branch.get("group") == "reply_001", "往返应保留选项分组")
    assert_true(restored.branch.get("option_index") == 0, "往返应保留组内序号")
    assert_true(restored.branch.get("next") == "scene_stay", "往返应保留分支目标")


def test_rule_fallback_emits_no_choice_lines() -> None:
    from galgame_toolkit.story_builder import LINE_CHOICE, NovelParser, build_script_lines

    doc = NovelParser().parse_text(
        "第一章 归乡\n四叔高声说：“你又来了。”\n（微微一笑）\n",
        "归乡",
    )
    lines = build_script_lines(doc.sections)
    assert_true(not any(line.line_type == LINE_CHOICE for line in lines), "规则兜底不切分支，不应产选项行")


def test_choice_lines_map_to_node_choices() -> None:
    from galgame_toolkit.story_builder import DraftChapter, NovelAdapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="选项映射",
        chapters=[DraftChapter(
            chapter_id="p1",
            title="第一章",
            lines=[
                ScriptLine(line_id="d__000", line_type="dialogue", speaker="甲", text="台词"),
                ScriptLine(
                    line_id="c__001",
                    line_type="choice",
                    text="转身离开",
                    branch={"group": "g1", "option_index": 1, "next": "scene_leave",
                            "conditions": [{"var": "flag_a"}], "effects": {"flag": "route_a"}},
                ),
                ScriptLine(
                    line_id="c__000",
                    line_type="choice",
                    text="留下来",
                    branch={"group": "g1", "option_index": 0, "next": "scene_stay",
                            "conditions": [], "effects": {"route_point": 1}},
                ),
            ],
        )],
    )
    outline = draft.to_outline()
    result = NovelAdapter().adapt(outline)
    main = result.script.nodes["p1"]
    texts = [choice["text"] for choice in main.choices]
    assert_true(texts == ["留下来", "转身离开"], "选项应按 option_index 排序")
    leave = next(choice for choice in main.choices if choice["text"] == "转身离开")
    assert_true(leave["next"] == "scene_leave", "应保留选项分支目标")
    assert_true(leave["conditions"] == [{"var": "flag_a"}], "应保留选项条件")
    assert_true(leave["effects"] == {"flag": "route_a"}, "应保留选项副作用")


def test_choice_lines_fallback_to_route_choices() -> None:
    from galgame_toolkit.story_builder import DraftChapter, NovelAdapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="无选项兜底",
        chapters=[DraftChapter(
            chapter_id="p1",
            title="第一章",
            lines=[ScriptLine(line_id="d__000", line_type="dialogue", speaker="甲", text="台词")],
        )],
    )
    result = NovelAdapter().adapt(draft.to_outline())
    main = result.script.nodes["p1"]
    assert_true(len(main.choices) >= 1, "无脚本选项行时应回退到路线兜底选项")


def test_choice_empty_text_skipped() -> None:
    from galgame_toolkit.story_builder import DraftChapter, NovelAdapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="空文本跳过",
        chapters=[DraftChapter(
            chapter_id="p1",
            title="第一章",
            lines=[
                ScriptLine(line_id="c__000", line_type="choice", text="   ", branch={"group": "g1"}),
                ScriptLine(line_id="c__001", line_type="choice", text="有效选项", branch={"group": "g1", "option_index": 0}),
            ],
        )],
    )
    result = NovelAdapter().adapt(draft.to_outline())
    main = result.script.nodes["p1"]
    texts = [choice["text"] for choice in main.choices]
    assert_true("" not in texts and "   " not in texts, "空文本选项应被跳过")
    assert_true(texts == ["有效选项"], "应只保留有效文本选项")


def test_brief_extractor_custom_speech_verbs_compile_regex() -> None:
    from galgame_toolkit.story_builder.brief import BriefExtractor

    # 默认谓语表不含“嘟囔”；自定义传入后应参与归属正则并抽中说话人。
    extractor = BriefExtractor(speech_verbs=("嘟囔",))
    doc = NovelParser().parse_text("第一章 开端\n林晚嘟囔：“走吧。”\n", "自定义谓语")
    characters = extractor.extract_characters(doc.sections)
    names = {character.name for character in characters}
    assert_true("林晚" in names, "自定义谓语应贯通归属正则并抽中说话人")


def test_builder_section_characters_narrowed_to_present() -> None:
    text = "第一章 林甲段\n林甲说：“去。”\n第二章 林乙段\n林乙说：“留。”\n"
    doc = NovelParser().parse_text(text, "角色收窄")
    outline = OutlineBuilder().build(doc)
    first, second = outline.plot_points
    assert_true(first.characters == ["林甲"], "本段角色表应收窄到出场的林甲")
    assert_true(second.characters == ["林乙"], "本段角色表应收窄到出场的林乙")


def test_adapter_applies_line_targets_to_node() -> None:
    from galgame_toolkit.story_builder import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="目标落地",
        chapters=[DraftChapter(
            chapter_id="p1",
            title="第一章",
            lines=[
                ScriptLine(
                    line_id="e__000", line_type="environment", text="雨巷",
                    target={"background": "alley_night"},
                ),
                ScriptLine(
                    line_id="p__000", line_type="emotion", speaker="林甲", text="皱眉",
                    target={"character_id": "lin_jia", "expression": "frown", "pose": "crossed_arms"},
                ),
                ScriptLine(line_id="d__000", line_type="dialogue", speaker="林甲", text="走吧。"),
            ],
        )],
    )
    result = NovelAdapter().adapt(draft.to_outline())
    main = result.script.nodes["p1"]
    assert_true(main.background == "alley_night", "environment 行背景应落到节点")
    assert_true(main.character is not None, "节点应挂角色卡")
    assert_true(main.character["expression"] == "frown", "emotion 表情应叠加角色卡")
    assert_true(main.character["pose"] == "crossed_arms", "pose 槽位应透传节点角色卡")


def test_adapter_multi_character_cards_with_position_and_mode() -> None:
    from galgame_toolkit.story_builder import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="多人在场",
        characters=[
            {"character_id": "lin_jia", "name": "林甲"},
            {"character_id": "yun_er", "name": "云儿"},
        ],
        chapters=[DraftChapter(
            chapter_id="p1", title="第一章",
            lines=[
                ScriptLine(line_id="a__000", line_type="action", speaker="林甲", text="起身",
                    target={"character_id": "lin_jia", "position": "left",
                            "render_mode": "portrait", "portrait": "smile"}),
                ScriptLine(line_id="a__001", line_type="action", speaker="云儿", text="驻足",
                    target={"character_id": "yun_er", "position": "right", "expression": "smile"}),
                ScriptLine(line_id="d__000", line_type="dialogue", speaker="林甲", text="走吧。"),
            ],
        )],
    )
    result = NovelAdapter().adapt(draft.to_outline())
    main = result.script.nodes["p1"]
    all_cards = [main.character] + main.characters
    ids = [card["character_id"] for card in all_cards]
    assert_true(set(ids) == {"lin_jia", "yun_er"}, f"两人都应上角色卡: {ids}")
    left = next(card for card in all_cards if card["character_id"] == "lin_jia")
    assert_true(left["position"] == "left", "站位应由模型指令透传")
    assert_true(left["render_mode"] == "portrait", "应切换整图立绘模式")
    assert_true(left["portrait"] == "smile", "立绘差分键应透传")


def test_adapter_registers_exit_characters() -> None:
    from galgame_toolkit.story_builder import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="退场",
        characters=[{"character_id": "lin_jia", "name": "林甲"}],
        chapters=[DraftChapter(
            chapter_id="p1", title="第一章",
            lines=[
                ScriptLine(line_id="a__000", line_type="action", speaker="林甲", text="退下",
                    target={"character_id": "lin_jia", "exit": True}),
                ScriptLine(line_id="d__000", line_type="dialogue", speaker="林甲", text="告辞。"),
            ],
        )],
    )
    result = NovelAdapter().adapt(draft.to_outline())
    main = result.script.nodes["p1"]
    assert_true(
        "lin_jia" in main.meta["exit_characters"],
        "退场角色应登记到 meta.exit_characters",
    )

def test_adapter_keeps_choice_groups_in_meta() -> None:
    from galgame_toolkit.story_builder import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    draft = ScriptDraft(
        title="多选择组",
        chapters=[DraftChapter(
            chapter_id="p1",
            title="第一章",
            lines=[
                ScriptLine(line_id="c__000", line_type="choice", text="留下",
                           branch={"group": "g1", "option_index": 0}),
                ScriptLine(line_id="c__001", line_type="choice", text="离开",
                           branch={"group": "g2", "option_index": 0}),
            ],
        )],
    )
    result = NovelAdapter().adapt(draft.to_outline())
    main = result.script.nodes["p1"]
    groups = main.meta.get("choice_groups", {})
    assert_true(set(groups) == {"g1", "g2"}, "全部选择组应保留到节点 meta")
    assert_true([choice["text"] for choice in main.choices] == ["留下"], "运行时只平铺首组")


def test_character_state_carries_pose() -> None:
    from galgame_toolkit.assets.character import CharacterLayer

    layer = CharacterLayer()
    state = layer.show("luna", pose="crossed_arms")
    assert_true(state.pose == "crossed_arms", "pose 应落到角色状态槽位")


def test_character_layer_incremental_overlay_and_mode() -> None:
    from galgame_toolkit.assets.character import CharacterLayer

    layer = CharacterLayer()
    layer.show("luna", position="left", expression="neutral", outfit="uniform")
    # 二次上场只切表情，站位 / 服装应继承，不被整体重建冲掉。
    layer.show("luna", expression="frown")
    state = layer.characters["luna"]
    assert_true(state.position == "left", "二次更新应保留站位")
    assert_true(state.outfit == "uniform", "二次更新应保留服装")
    assert_true(state.expression == "frown", "表情应更新")
    # 整图立绘模式切换。
    layer.show_portrait("luna", "smile_full")
    assert_true(state.render_mode == "portrait", "应切到整图立绘模式")
    assert_true(state.portrait == "smile_full", "立绘差分键应记录")
    # 退场下屏。
    layer.exit("luna")
    assert_true("luna" not in layer.characters, "退场应从角色层移除")

def test_model_choice_registers_group_and_target() -> None:
    from galgame_toolkit.story_builder import ModelAnnotation, ModelChoice

    choice = ModelChoice(text="转身离开", next="scene_leave", group="reply_001", option_index=1)
    annotation = ModelAnnotation(section_id="section_001", choices=[choice])
    assert_true(annotation.choices[0].text == "转身离开", "模型选项应登记文本")
    assert_true(annotation.choices[0].next == "scene_leave", "模型选项应登记分支目标")
    assert_true(annotation.choices[0].conditions == [], "条件默认空列表")
    assert_true(annotation.choices[0].effects == {}, "副作用默认空字典")


def test_reviewer_flags_choice_without_group() -> None:
    from galgame_toolkit.story_builder.draft import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.review import RuleReviewer
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    chapter = DraftChapter(
        chapter_id="c",
        title="选项",
        lines=[
            ScriptLine(line_id="c__000", line_type="choice", text="留下来", branch={}),
            ScriptLine(
                line_id="c__001",
                line_type="choice",
                text="转身离开",
                branch={"group": "reply_001", "option_index": 1, "next": "scene_leave"},
            ),
        ],
    )
    draft = ScriptDraft(title="选项例", chapters=[chapter])
    review = RuleReviewer().review(draft)
    pending = set(review.pending_line_ids())
    assert_true("c__000" in pending, "未登记分组的选项应待复核")
    assert_true("c__001" not in pending, "已登记分组的选项应通过")


def test_scriptline_fallback_classifies_lines() -> None:
    from galgame_toolkit.story_builder import (
        LINE_DIALOGUE,
        LINE_EMOTION,
        LINE_INNER_OS,
        LINE_NARRATION,
        NovelParser,
        build_script_lines,
    )

    doc = NovelParser().parse_text(
        "第一章 归乡\n四叔高声说：“你又来了。”\n（微微一笑）\n（暗想：不能让他看出来。）\n",
        "归乡",
    )
    lines = build_script_lines(doc.sections)
    types = [line.line_type for line in lines]
    assert_true(LINE_DIALOGUE in types, "应生成台词行")
    assert_true(LINE_NARRATION in types, "应生成旁白行")
    assert_true(LINE_EMOTION in types, "神态括号应粗标为表情行")
    assert_true(LINE_INNER_OS in types, "内心 OS 括号应粗标为 OS 行")


def test_node_carries_structured_script_lines() -> None:
    from galgame_toolkit.story_builder import NovelAdapter, NovelParser, OutlineBuilder

    doc = NovelParser().parse_text("第一章 归乡\n四叔高声说：“你又来了。”\n（微微一笑）\n", "归乡")
    outline = OutlineBuilder().build(doc)
    result = NovelAdapter().adapt(outline)
    main = result.script.nodes[outline.plot_points[0].point_id]
    assert_true(len(main.lines) >= 2, "主干节点应携带结构化剧本行")
    dlg = next(node for node in result.script.nodes.values() if "dlg" in node.id)
    assert_true(
        len(dlg.lines) == 1 and dlg.lines[0]["line_type"] == "dialogue",
        "对白节点应匹配对应台词行",
    )


def test_draft_serializes_and_roundtrips() -> None:
    from galgame_toolkit.story_builder.draft import ScriptDraft
    from galgame_toolkit.toolbox.analysis import build_script_draft, parse_novel_text

    doc = parse_novel_text("第一章 归乡\n四叔说：“你又来了。”\n（微微一笑）\n", "归乡")
    draft = build_script_draft(doc)
    assert_true(draft.validate() == [], "格式化剧本结构应通过校验")
    restored = ScriptDraft.from_dict(draft.to_dict())
    assert_true(len(restored.all_lines()) == len(draft.all_lines()), "序列化往返行数应一致")
    assert_true(restored.line_order_map() == draft.line_order_map(), "往返应保留行序")


def test_draft_groups_chapters_in_order() -> None:
    from galgame_toolkit.toolbox.analysis import build_script_draft, parse_novel_text

    text = "第一章 来客\n甲说：“一。”\n\n第二章 送别\n乙说：“二。”\n"
    draft = build_script_draft(parse_novel_text(text, "两章"))
    assert_true(len(draft.chapters) == 2, "应按章节分成两章")
    order = draft.line_order_map()
    positions = list(order.values())
    assert_true(positions == sorted(positions), "全局行序应单调递增")


def test_rule_reviewer_flags_unresolved_and_empty() -> None:
    from galgame_toolkit.toolbox.analysis import build_script_draft, parse_novel_text, review_script_draft

    doc = parse_novel_text("第一章 来客\n“没人认领这句。”\n", "审查")
    draft = build_script_draft(doc)
    review = review_script_draft(draft)
    pending = review.pending_line_ids()
    assert_true(len(pending) >= 1, "未归属台词应标记待复核")
    line = next(line for line in draft.all_lines() if line.line_id in pending)
    record = review.get(line.line_id)
    assert_true("speaker_match" in record.criteria, "未归属应命中归属原则")


def test_review_pass_applies_change_and_drops_lines() -> None:
    from galgame_toolkit.story_builder.review import (
        REVIEW_CHANGED,
        REVIEW_CONFIRMED,
        REVIEW_REJECTED,
        ReviewPass,
    )
    from galgame_toolkit.toolbox.analysis import build_script_draft, parse_novel_text

    doc = parse_novel_text("第一章 来客\n甲说：“留这句。”\n乙说：“改这句。”\n丙说：“剔这句。”\n", "审查")
    draft = build_script_draft(doc)
    dialogue = [line for line in draft.all_lines() if line.line_type == "dialogue"]
    review = ReviewPass(draft_title=draft.title)
    review.review_line(dialogue[0].line_id, status=REVIEW_CONFIRMED)
    review.review_line(
        dialogue[1].line_id,
        status=REVIEW_CHANGED,
        suggested={"speaker": "甲", "line_type": "dialogue"},
    )
    review.review_line(dialogue[2].line_id, status=REVIEW_REJECTED)
    applied, dropped = review.apply_to_draft(draft, confirmed_only=True)
    assert_true(dialogue[2].line_id in dropped, "rejected 行应被剔除")
    kept = applied.get_line(dialogue[1].line_id)
    assert_true(kept is not None and kept.speaker == "甲", "changed 建议应回写归属")
    assert_true(len(applied.all_lines()) < len(draft.all_lines()), "未确认 / 剔除行不应保留")


def test_generate_from_draft_emits_dialogue_nodes() -> None:
    from galgame_toolkit.toolbox.analysis import (
        build_script_draft,
        generate_from_draft,
        parse_novel_text,
        review_script_draft,
    )

    doc = parse_novel_text("第一章 归乡\n四叔说：“你又来了。”\n", "归乡")
    draft = build_script_draft(doc)
    review = review_script_draft(draft)
    result = generate_from_draft(draft, review, confirmed_only=False)
    dialogue_nodes = [node for node in result.script.nodes.values() if "dlg" in node.id]
    assert_true(len(dialogue_nodes) == 1, "应生成独立对白节点")
    main = next(node for node in result.script.nodes.values() if "dlg" not in node.id and node.id != "ending")
    assert_true(len(main.lines) >= 1, "主干节点应携带结构化行")


def test_draft_validate_reports_bad_line_type() -> None:
    from galgame_toolkit.story_builder.draft import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    line = ScriptLine(line_id="x__000", line_type="bogus", text="坏类型")
    draft = ScriptDraft(title="坏例", chapters=[DraftChapter(chapter_id="x", title="坏例", lines=[line])])
    problems = draft.validate()
    assert_true(any("行类型" in problem for problem in problems), "非法行类型应被校验捕获")


def test_reviewer_flags_environment_and_pose_without_target() -> None:
    from galgame_toolkit.story_builder.draft import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.review import RuleReviewer
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    chapter = DraftChapter(
        chapter_id="x",
        title="环境姿势",
        lines=[
            ScriptLine(line_id="env__000", line_type="environment", text="夜色笼罩小镇"),
            ScriptLine(line_id="pose__000", line_type="pose", text="侧身立于窗边"),
            ScriptLine(
                line_id="env__001",
                line_type="environment",
                text="晨光洒进庭院",
                target={"background": "courtyard"},
            ),
            ScriptLine(
                line_id="pose__001",
                line_type="pose",
                text="端坐桌前",
                target={"position": "center", "pose": "sit"},
            ),
        ],
    )
    draft = ScriptDraft(title="环境姿势例", chapters=[chapter])
    review = RuleReviewer().review(draft)
    pending = set(review.pending_line_ids())
    assert_true("env__000" in pending, "未挂背景的环境行应待复核")
    assert_true("pose__000" in pending, "未挂站位/姿势/服装的姿势行应待复核")
    assert_true("env__001" not in pending, "已挂背景的环境行应通过")
    assert_true("pose__001" not in pending, "已挂建模目标的姿势行应通过")


def test_review_drops_invalid_line_type_suggestion() -> None:
    from galgame_toolkit.story_builder.draft import DraftChapter, ScriptDraft
    from galgame_toolkit.story_builder.review import REVIEW_CHANGED, ReviewPass
    from galgame_toolkit.story_builder.scriptline import ScriptLine

    line = ScriptLine(line_id="d__000", line_type="dialogue", speaker="甲", text="台词")
    draft = ScriptDraft(title="非法类型", chapters=[DraftChapter(chapter_id="d", title="非法类型", lines=[line])])
    review = ReviewPass(draft_title=draft.title)
    review.review_line(
        line.line_id,
        status=REVIEW_CHANGED,
        suggested={"line_type": "bogus", "speaker": "乙"},
    )
    applied, dropped = review.apply_to_draft(draft, confirmed_only=False)
    kept = applied.get_line(line.line_id)
    assert_true(kept is not None, "建议行不应被剔除")
    assert_true(kept.line_type == "dialogue", "非法行类型建议不应回写")
    assert_true(kept.speaker == "乙", "其余合法字段建议仍应回写")


def test_annotator_kind_string_passes_through_facade() -> None:
    from galgame_toolkit.toolbox.analysis import adapt_novel_to_script

    novel_text = """
第一章 来客
四叔说：“请进。”
"""
    response = adapt_novel_to_script(text=novel_text, title="标注器类型名", annotator="rule")
    report = response["report"]
    assert_true(report["dialogue_lines"] == 1, "类型名透传应正常解析台词")
    assert_true(report["attributed_lines"] == 1, "规则标注器应归属台词")



def test_render_loop_collects_scene_without_window() -> None:
    engine = GalGameEngine(build_script())
    engine.jump("end")

    renderer = NullRenderer()
    loop = RenderLoop(engine, renderer)
    scene = loop.render_current()

    assert_true(scene.background.path is None, "初始背景应为空")
    assert_true(len(scene.characters) == 0, "无角色立绘节点不应伪造角色")
    assert_true(len(renderer.frames) == 1, "NullRenderer 应记录一帧场景")
    assert_true(scene.audio["bgm"] is None, "未播放 BGM 时音频字段应为空")

    engine.characters.show("luna", position="center", expression="neutral", outfit="default")
    scene = loop.render_current()
    assert_true(len(scene.characters) == 1, "应收集当前角色立绘")
    assert_true(scene.characters[0].character_id == "luna", "角色 ID 应来自引擎")

    scene_dict = scene.to_dict()
    assert_true("characters" in scene_dict, "场景字典应包含角色列表")
    assert_true("camera" in scene_dict, "场景字典应包含相机状态")


def test_dialogue_box_scene_maps_settings_assets() -> None:
    engine = GalGameEngine(build_script())
    engine.settings.dialogue_box_path = "ui/dialogue_box.png"
    engine.settings.dialogue_border_path = "ui/dialogue_border.png"
    engine.settings.name_box_path = "ui/name_box.png"
    engine.settings.choice_button_path = "ui/choice_button.png"
    engine.settings.dialogue_overlay_color = "#111827"
    engine.settings.dialogue_position = "bottom"

    scene = SceneAdapter().build_scene(engine)
    box = scene.dialogue_box
    assert_true(isinstance(box, RenderDialogueBox), "场景应包含对话框素材模型")
    assert_true(box.background_path == "ui/dialogue_box.png", "对话框背景路径应来自设置")
    assert_true(box.border_path == "ui/dialogue_border.png", "对话框边框路径应来自设置")
    assert_true(box.name_box_path == "ui/name_box.png", "名字框路径应来自设置")
    assert_true(box.choice_button_path == "ui/choice_button.png", "选项按钮路径应来自设置")
    assert_true(box.overlay_color == "#111827", "对话框遮罩色应来自设置")
    assert_true(box.position == "bottom", "对话框位置应来自设置")
    assert_true(box.visible, "对话框默认应可见")

    exported = scene.to_dict()
    assert_true("dialogue_box" in exported, "场景导出应包含对话框层")


def test_text_layout_wraps_by_chars_and_computes_height() -> None:
    assert_true(wrap_text(None, 10) == [], "空文本不应产生行")
    assert_true(wrap_text("", 10) == [], "空串不应产生行")

    lines = wrap_text("一二三四五六七八九十十一十二", 6)
    assert_true(lines == ["一二三四五六", "七八九十十一", "十二"], "应按字符数折行")

    multi = wrap_text("第一行内容\n第二行更长一点", 5)
    assert_true(multi[0] == "第一行内容", "显式换行应断行")

    one = wrap_text("不限制长度", 0)
    assert_true(one == ["不限制长度"], "max_chars<=0 不应折行")

    layout = layout_dialogue("一二三四五六七八", 20, line_height=28, max_chars=4)
    assert_true(layout.line_count == 2, "应折为两行")
    assert_true(layout.line_height == 28, "应采用指定行高")
    assert_true(layout.total_height == 56, "总高度应为行数乘行高")

    default = layout_dialogue("测试", 20)
    assert_true(default.line_height == round(20 * 1.4), "缺省行高应为字号乘 1.4")
    empty = layout_dialogue("", 20)
    assert_true(empty.total_height == 0, "空文本总高度应为 0")


def test_dialogue_box_carries_speaker_and_text() -> None:
    engine = GalGameEngine(build_script())
    engine.start("warm")
    scene = SceneAdapter().build_scene(engine)
    box = scene.dialogue_box
    assert_true(box.speaker == "露娜", "场景应带出当前说话人")
    assert_true(box.text == "你真开朗。", "场景应带出当前台词")

    exported = box.to_dict()
    assert_true(exported["speaker"] == "露娜", "导出应含说话人")
    assert_true(exported["text"] == "你真开朗。", "导出应含台词")
    assert_true(exported["font_size"] == 24, "默认字号应为 24")

    bare = GalGameEngine(build_script())
    bare_box = SceneAdapter().build_scene(bare).dialogue_box
    assert_true(bare_box.speaker == "" and bare_box.text == "", "未进入节点时台词应为空")


def test_raw_event_mapper_normalizes_mouse_and_key() -> None:
    left = map_raw_event({"type": "mouse", "button": 1, "x": 100, "y": 200})
    assert_true(left is not None and left.is_mouse_left, "鼠标左键应归一化为左键点击")
    assert_true(left.x == 100 and left.y == 200, "坐标应保留")

    right = map_raw_event({"type": "mouse", "button": 3, "pos": [120, 240]})
    assert_true(right is not None and right.is_mouse_right, "鼠标右键应归一化为右键点击")
    assert_true(right.x == 120 and right.y == 240, "pos 元组应拆成坐标")

    confirm = map_raw_event({"type": "key", "key": "Enter"})
    assert_true(confirm is not None and confirm.is_confirm_key, "回车应识别为确认键")

    up = map_raw_event({"kind": "key_press", "key": "Up"})
    assert_true(up is not None and up.is_nav_up, "上移键应识别为导航上")

    num = map_raw_event({"type": "key", "key": "2"})
    assert_true(num is not None and num.number_index == 1, "数字键 2 应映射为索引 1")

    escape = map_raw_event(SimpleNamespace(type="KEYDOWN", key="escape"))
    assert_true(escape is not None and escape.is_rollback_key, "Esc 应识别为回退键")

    quit_evt = map_raw_event({"type": "quit"})
    assert_true(quit_evt is not None and quit_evt.is_quit, "关闭窗口应识别为退出事件")
    assert_true(map_raw_event({"type": "editor"}) is None, "未知事件类型应返回 None")
    assert_true(map_raw_event(None) is None, "空事件应返回 None")


def test_input_event_dispatches_choice_and_advance() -> None:
    engine = GalGameEngine(build_script())
    engine.start("start")

    layout = ChoiceLayout(width=1280, height=720)
    buttons = layout.build(engine.current_node.choices)
    event = InputEvent(kind="mouse_click", x=buttons[0].x + 10, y=buttons[0].y + 10)
    frame = engine.handle_input(event)
    assert_true(frame.node_id == "warm", "点击选项按钮应进入对应分支")

    complete_event = InputEvent(kind="key_press", key="enter")
    frame = engine.handle_input(complete_event)
    assert_true(frame.text == "你真开朗。", "打字机完成后应显示完整台词")

    frame = engine.handle_input(complete_event)
    assert_true(frame.node_id == "end", "完整台词后按确认应进入下一节点")


def test_render_loop_processes_event() -> None:
    engine = GalGameEngine(build_script())
    loop = RenderLoop(engine, NullRenderer())

    engine.jump("end")
    scene = loop.render_current()
    assert_true(scene.characters == [], "无角色节点场景不应强行填充角色")

    engine.jump("start")
    scene = loop.render_current()
    assert_true(scene.characters[0].character_id == "luna", "起始节点场景应包含角色")
    buttons = ChoiceLayout().build(engine.current_node.choices)
    event = InputEvent(kind="mouse_click", x=buttons[1].x + 10, y=buttons[1].y + 10)
    scene = loop.process_event(event)
    assert_true(scene.characters[0].character_id == "luna", "点击进入角色节点后场景应刷新角色")
    assert_true(engine.current_node.id == "quiet", "渲染循环应把点击事件交给引擎")


def test_render_loop_pumps_injected_raw_events() -> None:
    engine = GalGameEngine(build_script())
    engine.jump("start")
    queue = [
        {"type": "key", "key": "enter"},
        {"type": "mouse", "button": 1, "x": 10, "y": 10},
    ]
    loop = RenderLoop(engine, NullRenderer(), event_source=lambda: queue)

    scenes = loop.pump_events()
    assert_true(len(scenes) == 2, "两个可识别事件都应被事件泵处理")

    frames = loop.run(max_frames=2)
    assert_true(frames == 2, "主循环应按帧数上限跑满两帧")


def test_render_loop_stops_on_quit_event() -> None:
    engine = GalGameEngine(build_script())
    loop = RenderLoop(engine, NullRenderer(), event_source=lambda: [{"type": "quit"}])

    frames = loop.run()
    assert_true(frames == 1, "收到退出事件应在第一帧后停止主循环")


def test_render_loop_poll_degrades_without_framework() -> None:
    engine = GalGameEngine(build_script())

    def _boom() -> list[object]:
        raise RuntimeError("no framework")

    broken = RenderLoop(engine, NullRenderer(), event_source=_boom)
    assert_true(broken.poll_raw_events() == [], "事件源异常时应降级为空列表")

    plain = RenderLoop(engine, NullRenderer())
    assert_true(isinstance(plain.poll_raw_events(), list), "无事件源不应抛错")


def test_keyboard_navigates_choices_and_confirms() -> None:
    engine = GalGameEngine(build_script())
    engine.start("start")

    down = InputEvent(kind="key_press", key="down")
    frame = engine.handle_input(down)
    assert_true(frame.choices[1]["selected"] is True, "下移后第二项应高亮")
    assert_true(frame.choices[0]["selected"] is False, "第一项不应高亮")

    confirm = InputEvent(kind="key_press", key="enter")
    frame = engine.handle_input(confirm)
    assert_true(frame.node_id == "quiet", "确认高亮项应进入沉默分支")

    engine2 = GalGameEngine(build_script())
    engine2.start("start")
    num = InputEvent(kind="key_press", key="2")
    frame = engine2.handle_input(num)
    assert_true(frame.node_id == "quiet", "数字键 2 应直选第二项")


def test_blank_click_completes_text_then_holds() -> None:
    engine = GalGameEngine(build_script())
    engine.start("start")

    blank = InputEvent(kind="mouse_click", x=10, y=10)
    frame = engine.handle_input(blank)
    assert_true(engine.typewriter.state.complete, "点空白应补全文本")

    frame = engine.handle_input(blank)
    assert_true(frame.node_id == "start", "有选项时点空白不应推进")


def test_rollback_on_right_click_and_escape() -> None:
    engine = GalGameEngine(build_script())
    engine.start("start")
    confirm = InputEvent(kind="key_press", key="enter")
    engine.handle_input(confirm)  # 补全 start
    engine.handle_input(confirm)  # 确认高亮 -> warm
    assert_true(engine.current_node.id == "warm", "应进入 warm 分支")

    right = InputEvent(kind="mouse_click", button=2)
    frame = engine.handle_input(right)
    assert_true(frame.node_id == "start", "右键应回退到 start")

    engine.handle_input(confirm)
    engine.handle_input(confirm)
    escape = InputEvent(kind="key_press", key="escape")
    frame = engine.handle_input(escape)
    assert_true(frame.node_id == "start", "Esc 应回退到 start")


def test_main_menu_dispatches_input_event() -> None:
    menu = MainMenu()
    down = InputEvent(kind="key_press", key="down")
    result = menu.handle_event(down)
    assert_true(result is None, "下移只改高亮不选中")
    confirm = InputEvent(kind="key_press", key="enter")
    result = menu.handle_event(confirm)
    assert_true(result["id"] == "load", "确认应返回当前高亮项")

    menu2 = MainMenu()
    num = InputEvent(kind="key_press", key="1")
    result = menu2.handle_event(num)
    assert_true(result["id"] == "start", "数字键 1 应直选第一项")


def test_script_resource_collector_lists_references() -> None:
    report = ScriptResourceCollector().collect(build_script())
    assert_true(report.characters[0]["character_id"] == "luna", "应收集角色引用")
    assert_true("warm" not in report.backgrounds, "无背景节点不应伪造背景引用")
    assert_true(report.audio == [], "无音频节点不应伪造音频引用")

    script = load_script(Path(__file__).parent.parent / "examples" / "scripts" / "prologue.json")
    report = ScriptResourceCollector().collect(script)
    assert_true("school_gate" in report.backgrounds, "示例剧本应收集背景引用")
    assert_true("memory_bridge" in report.cg, "示例剧本应收集 CG 引用")
    assert_true("morning_bgm" in report.audio, "示例剧本应收集 BGM 引用")
    assert_true(any(item["character_id"] == "luna" for item in report.characters), "示例剧本应收集角色引用")


def test_engine_inserts_cg_layer_from_resources() -> None:
    script = StoryScript.from_dict([
        {
            "id": "cg_start",
            "speaker": "系统",
            "text": "一张剧情 CG 覆盖在场景上。",
            "background": "classroom",
            "cg": "memory_bridge",
            "cg_state": {"layer": "cg", "scale": 0.9, "visible": True},
            "next": "cg_end",
        },
        {"id": "cg_end", "speaker": "系统", "text": "CG 节点结束。", "ending": "cg_end"},
    ])
    bundle = load_manifest(Path(__file__).parent.parent / "examples" / "manifest.json")
    engine = GalGameEngine(script, resources=bundle)
    frame = engine.start("cg_start")

    assert_true(frame.cg == "memory_bridge", "帧应记录当前 CG ID")
    assert_true(frame.cg_state is not None, "帧应记录 CG 状态")
    assert_true(frame.cg_state["path"] == "cg/memory_bridge.png", "CG 状态应从资源包解析路径")
    assert_true(frame.cg_state["scale"] == 0.9, "CG 状态应保留节点缩放")

    scene = SceneAdapter().build_scene(engine)
    assert_true(scene.cg is not None, "渲染场景应输出独立 CG 图层")
    assert_true(scene.cg.cg_id == "memory_bridge", "场景 CG ID 应与节点一致")
    assert_true(scene.cg.path == "cg/memory_bridge.png", "场景 CG 路径应来自资源包")

    frame = engine.next()
    assert_true(frame.cg is None, "无 CG 节点应清空当前 CG")
    assert_true(SceneAdapter().build_scene(engine).cg is None, "无 CG 场景不应残留图层")


def test_typewriter_serializes_and_restores_partial_text() -> None:
    controller = TypewriterController(type_speed=0.04)
    controller.show("雨夜旧书店")
    controller.advance(2)
    payload = controller.to_dict()

    restored = TypewriterController.from_dict(payload)
    assert_true(restored.state.text == "雨夜旧书店", "打字机文本应序列化还原")
    assert_true(restored.state.index == 2, "打字机索引应序列化还原")
    assert_true(restored.visible_text() == "雨夜", "部分显示文本应还原")
    assert_true(restored.state.complete is False, "未打完时不应标记完成")

    restored.complete()
    assert_true(restored.state.complete, "补全后应标记完成")
    assert_true(restored.visible_text() == "雨夜旧书店", "完整文本应还原")


def test_resource_consistency_distinguishes_missing_unused_and_files() -> None:
    script = StoryScript.from_dict([
        {
            "id": "start",
            "speaker": "露娜",
            "text": "场景与 CG 同时出现。",
            "background": "school_gate",
            "cg": "memory_bridge",
            "character": {"character_id": "luna", "position": "center", "expression": "smile"},
            "bgm": "morning_bgm",
            "next": "end",
        },
        {"id": "end", "speaker": "系统", "text": "结束。", "ending": "end"},
    ])
    bundle = load_manifest(Path(__file__).parent.parent / "examples" / "manifest.json")
    report = ResourceConsistencyChecker().check(script, bundle)

    missing_ids = {(issue.category, issue.asset_id) for issue in report.missing_registration}
    assert_true(("characters", "missing_hero") not in missing_ids, "示例角色不应被误报未登记")
    unused_ids = {(issue.category, issue.asset_id) for issue in report.unused_manifest}
    assert_true(("backgrounds", "classroom") in unused_ids, "未使用背景应进入未使用清单")
    assert_true(any(issue.category == "ui" for issue in report.unused_manifest), "未使用 UI 应进入未使用清单")

    file_missing = {(issue.category, issue.asset_id) for issue in report.missing_files}
    assert_true(("characters", "luna") in file_missing, "缺失角色差分应进入文件缺失清单")
    assert_true(("backgrounds", "classroom") in file_missing, "缺失背景应进入文件缺失清单")
    assert_true(("cg", "memory_bridge") in file_missing, "缺失 CG 应进入文件缺失清单")
    assert_true(any(issue.category == "ui" for issue in report.missing_files), "缺失 UI 应进入文件缺失清单")
    assert_true(report.invalid_images == [], "示例 PNG 不应被标记无效")

    filtered = ResourceConsistencyChecker().check(script, bundle, include_unused=False)
    assert_true(filtered.unused_manifest == [], "关闭未使用报告后不应输出未使用清单")


def test_main_menu_navigates_entries() -> None:
    menu = MainMenu()
    entry = menu.move_down()
    assert_true(entry["id"] == "load", "向下导航应切换到第二项")
    entry = menu.move_up()
    assert_true(entry["id"] == "start", "向上导航应回到第一项")
    entry = menu.select(2)
    assert_true(entry["label"] == "设置", "按索引选择应返回设置项")
    assert_true(menu.to_dict()["selected_index"] == 2, "菜单字典应记录当前索引")


def test_settings_round_trip_preserves_ui_paths() -> None:
    settings = SettingsState(
        text_speed=0.05,
        bgm_volume=0.7,
        fullscreen=True,
        dialogue_box_path="ui/box.png",
        dialogue_border_path="ui/border.png",
        name_box_path="ui/name.png",
        choice_button_path="ui/button.png",
    )
    restored = SettingsState.from_dict(settings.to_dict())
    assert_true(restored.text_speed == 0.05, "打字机速度应序列化还原")
    assert_true(restored.bgm_volume == 0.7, "BGM 音量应序列化还原")
    assert_true(restored.fullscreen, "全屏开关应序列化还原")
    assert_true(restored.name_box_path == "ui/name.png", "名字框路径应序列化还原")
    assert_true(restored.choice_button_path == "ui/button.png", "选项按钮路径应序列化还原")


def test_motion_clip_validate_time_order() -> None:
    """动作帧时间轴校验：递增通过；逆序、同时间、负时间均应报错。"""

    ok = MotionClip("idle", "待机", frames=[MotionKeyframe(0.0), MotionKeyframe(1.0)])
    assert_true(ok.validate() == [], "时间递增的动作不应报错")

    reversed_clip = MotionClip("rev", "逆序", frames=[MotionKeyframe(1.0), MotionKeyframe(0.0)])
    rev_errors = reversed_clip.validate()
    assert_true(any("逆序" in e for e in rev_errors), "帧时间逆序应被报告")

    duplicate = MotionClip("dup", "同时间", frames=[MotionKeyframe(0.0), MotionKeyframe(0.0)])
    dup_errors = duplicate.validate()
    assert_true(any("时间相同" in e for e in dup_errors), "相邻帧同时间应被报告")

    negative = MotionClip("neg", "负时间", frames=[MotionKeyframe(-1.0)])
    neg_errors = negative.validate()
    assert_true(any("不能为负" in e for e in neg_errors), "负帧时间应被报告")


def test_motion_keyframe_opacity_and_scale_range() -> None:
    bad_opacity = MotionClip("op", "透明度", frames=[MotionKeyframe(0.0, opacity=120)])
    assert_true(any("透明度" in e for e in bad_opacity.validate()), "越界透明度应报错")

    bad_scale = MotionClip("sc", "缩放", frames=[MotionKeyframe(0.0, scale=(0.0, 1.0))])
    assert_true(any("缩放" in e for e in bad_scale.validate()), "非正缩放分量应报错")

    ok = MotionClip("ok", "正常", frames=[MotionKeyframe(0.0, opacity=80, scale=(1.0, 1.2))])
    assert_true(ok.validate() == [], "合法透明度与缩放不应报错")


def test_rig_motion_frame_references_existing_part() -> None:
    head = RigPart(part_id="head", name="头部", part_kind="head")
    frame = MotionKeyframe(0.0, part_id="missing")
    motion = MotionClip(motion_id="look", label="视线", frames=[frame])
    rig = CharacterRig(character_id="luna", parts=[head], animations={"look": motion.to_dict()})

    errors = RigProjectRepository().validate(rig)
    assert_true(any("部件不存在" in e for e in errors), "关键帧引用缺失部件应被报告")


def test_rig_project_validates_parts_and_motion() -> None:
    head = RigPart(part_id="head", name="头部", part_kind="head", image_path="characters/luna/head.png")
    body = RigPart(part_id="body", name="身体", part_kind="body", parent_id="head")
    mesh = RigMesh(mesh_id="face_mesh", part_id="head", grid_size=10.0)
    motion = MotionClip(motion_id="blink", label="眨眼", loop=True, frames=[])
    rig = CharacterRig(character_id="luna", parts=[head, body], meshes=[mesh], animations={"blink": motion.to_dict()})

    repository = RigProjectRepository()
    errors = repository.validate(rig)
    assert_true(errors == [], f"绑定工程应通过校验: {errors}")

    warnings = repository.validate_warnings(rig)
    assert_true(any("blink" in w and "没有关键帧" in w for w in warnings), "空动作片段应进入告警层")

    broken_body = RigPart(part_id="body", name="身体", part_kind="body", parent_id="missing")
    broken_rig = CharacterRig(character_id="luna", parts=[broken_body])
    broken_errors = repository.validate(broken_rig)
    assert_true(any("父部件不存在" in error for error in broken_errors), "缺失父部件应被报告")

    cycle_a = RigPart(part_id="a", name="甲", part_kind="head", parent_id="b")
    cycle_b = RigPart(part_id="b", name="乙", part_kind="body", parent_id="a")
    cycle_rig = CharacterRig(character_id="luna", parts=[cycle_a, cycle_b])
    cycle_errors = repository.validate(cycle_rig)
    assert_true(any("循环" in error for error in cycle_errors), "父子部件互指应被报告为循环")

    backend_registry = CharacterBackendRegistry()
    assert_true("static_sprite" in backend_registry.names(), "默认静态后端应注册")
    assert_true(
        backend_registry.backend_for_format("live2d").backend_name == "static_sprite",
        "未接入格式应回退静态后端",
    )
    backend = backend_registry.get()
    backend.load_model("luna", rig)
    assert_true(backend.active_characters()[0].character_id == "luna", "静态后端应记录当前角色")


def test_rig_pose_evaluator_interpolates_and_accumulates() -> None:
    body = RigPart(part_id="body", name="身体", part_kind="body", position=(0.0, 0.0))
    head = RigPart(part_id="head", name="头部", part_kind="head", parent_id="body", position=(0.0, -100.0))
    rig = CharacterRig(character_id="luna", parts=[body, head])

    frame_a = MotionKeyframe(time=0.0, offset=(0.0, -100.0), rotation=0.0, scale=(1.0, 1.0), opacity=100, part_id="head")
    frame_b = MotionKeyframe(time=1.0, offset=(0.0, -120.0), rotation=10.0, scale=(1.0, 1.0), opacity=100, part_id="head")
    clip = MotionClip(motion_id="idle", label="待机", loop=True, frames=[frame_a, frame_b])

    evaluator = SkeletonEvaluator(rig)
    poses = {pose.part_id: pose for pose in evaluator.evaluate(clip, 0.5)}

    head_pose = poses["head"]
    assert_true(abs(head_pose.position[1] - (-110.0)) < 1e-6, "头部偏移应在两关键帧间线性插值")
    assert_true(abs(head_pose.rotation - 5.0) < 1e-6, "头部旋转应在两关键帧间线性插值")
    assert_true(poses["body"].position == (0.0, 0.0), "根部件位置应保持默认")

    idle_poses = {pose.part_id: pose for pose in evaluator.evaluate(None, 0.0)}
    assert_true(idle_poses["head"].position == (0.0, -100.0), "无动作时应使用部件默认位置")


def test_motion_player_loops_stops_and_rejects_unknown() -> None:
    body = RigPart(part_id="body", name="身体", part_kind="body")
    idle = MotionClip(
        motion_id="idle", label="待机", loop=True, duration=2.0,
        frames=[MotionKeyframe(time=0.0), MotionKeyframe(time=2.0, rotation=8.0)],
    )
    once = MotionClip(
        motion_id="once", label="单次", loop=False, duration=2.0,
        frames=[MotionKeyframe(time=0.0), MotionKeyframe(time=2.0, rotation=-8.0)],
    )
    rig = CharacterRig(
        character_id="luna", parts=[body],
        animations={"idle": idle.to_dict(), "once": once.to_dict()},
    )

    player = MotionPlayer(rig)
    player.play("idle")
    player.update(2.5)
    assert_true(player.state().loop and player.state().time == 0.5, "循环动作应按时长回绕")

    player.play("once")
    player.update(5.0)
    assert_true(player.state().time == 2.0, "非循环动作应停在末帧")

    try:
        player.play("missing")
        assert_true(False, "未知动作应抛出 KeyError")
    except KeyError:
        pass

    player.stop()
    assert_true(player.state().playing is False, "停止后应退出播放状态")


def test_rig2d_backend_loads_applies_expression_and_unloads() -> None:
    body = RigPart(part_id="body", name="身体", part_kind="body")
    smile = MotionClip(motion_id="smile", label="微笑", loop=True, duration=1.0, frames=[MotionKeyframe(time=0.0)])
    rig = CharacterRig(character_id="luna", parts=[body], animations={"smile": smile.to_dict()})

    registry = CharacterBackendRegistry()
    backend = registry.backend_for_format("ruic")
    assert_true(isinstance(backend, Rig2DBackend), "ruic 格式应解析到 Rig2D 后端")

    backend.load_model("luna", rig)
    backend.apply_state(RenderCharacter(character_id="luna", expression="smile"))
    player = backend.player("luna")
    assert_true(player is not None and player.state().playing, "表情命中动作时应进入播放")
    assert_true(len(backend.poses("luna")) == 1, "后端应输出部件姿态")

    backend.apply_state(RenderCharacter(character_id="luna", expression="neutral"))
    assert_true(player.state().playing is False, "表情无对应动作时应停止动作")

    backend.unload("luna")
    assert_true(backend.active_characters() == [], "卸载后应清空角色状态")


def test_resolver_resolves_rig_part_image_and_preset() -> None:
    from galgame_toolkit.assets.registry.character_registry import CharacterAsset

    bundle = ResourceBundle()
    bundle.characters.register(
        "luna",
        CharacterAsset(
            character_id="luna",
            name="luna",
            portraits={"default": "p/default.png"},
            expressions={"smile": {"face": {"mouth_shape": "A", "eye_open_left": 0.3}}},
            rig_path="rigs/luna.json",
            model_format="ruic",
        ),
    )
    resolver = ResourceResolver(bundle)

    rig = resolver.rig_path("luna")
    assert_true(rig is not None and rig.name == "luna.json", "Rig 工程路径应经解析器解析")

    part = resolver.part_image("luna", "head.png")
    assert_true(part is not None and part.name == "head.png", "部件贴图路径应经解析器解析")

    preset = resolver.expression_preset("luna", "smile")
    assert_true(preset is not None and preset["face"]["mouth_shape"] == "A", "应取回表情预设面部参数")

    assert_true(resolver.rig_path("ghost") is None, "未登记角色 Rig 路径应返回 None")


def test_rig2d_backend_applies_preset_outfit_and_transparency() -> None:
    from galgame_toolkit.assets.registry.character_registry import CharacterAsset

    bundle = ResourceBundle()
    bundle.characters.register(
        "luna",
        CharacterAsset(
            character_id="luna",
            name="luna",
            expressions={"smile": {"face": {"mouth_shape": "A", "eye_open_left": 0.3, "blush": 0.6}}},
        ),
    )
    resolver = ResourceResolver(bundle)

    body = RigPart(part_id="body", name="身体", part_kind="body")
    head = RigPart(
        part_id="head",
        name="头部",
        part_kind="head",
        meta={"variants": {"winter": "head_winter.png"}},
    )
    rig = CharacterRig(character_id="luna", parts=[body, head])

    backend = Rig2DBackend(resolver)
    backend.load_model("luna", rig)
    backend.apply_state(RenderCharacter(character_id="luna", expression="smile", outfit="winter", transparency=80))
    for _ in range(60):
        backend.tick(1 / 60)

    poses = {pose.part_id: pose for pose in backend.poses("luna")}
    head_pose = poses["head"]
    assert_true(head_pose.image_path == "head_winter.png", "服装变体应选中对应部件贴图")
    assert_true(head_pose.face.mouth_shape == "A", "表情预设应覆盖嘴型")
    assert_true(abs(head_pose.face.eye_open_left - 0.3) < 0.02, "表情预设应覆盖眼睛参数")
    assert_true(abs(head_pose.face.blush - 0.6) < 0.02, "表情预设应覆盖腮红")
    assert_true(head_pose.opacity == 80, "角色透明度应乘到部件姿态")
    assert_true(poses["body"].image_path is None, "无变体且无原图的部件应回退空贴图")


def test_rig_model_round_trip_extended_fields() -> None:
    part = RigPart(
        part_id="eye", name="眼", part_kind="eye",
        bbox=(0.1, 0.2, 0.5, 0.6), explode_z=1.5,
        hide_in_list=True, grid=(4, 3),
        pivot=(0.5, 0.5),
    )
    rig = CharacterRig(
        character_id="demo", canvas_size=(100, 120),
        anchors={"eye": (0.5, 0.4)}, blush_uv={"left": [0.2, 0.3]},
        parts=[part],
    )
    restored = CharacterRig.from_dict(rig.to_dict())
    rp = restored.part("eye")
    assert_true(rp.bbox == (0.1, 0.2, 0.5, 0.6), "归一化包围盒应往返保留")
    assert_true(rp.explode_z == 1.5 and rp.linked_ids == [], "分层深度与关联层应保留")
    assert_true(rp.hide_in_list and rp.grid == (4, 3), "隐藏标记与网格细分应保留")
    assert_true(restored.canvas_size == (100, 120), "画布尺寸应保留")
    assert_true(restored.anchors["eye"] == (0.5, 0.4), "锚点应保留")

    repo = RigProjectRepository()
    assert_true(repo.validate(restored) == [], "合法清单应无校验错误")

    linked = RigPart(part_id="eye", name="眼", part_kind="eye", linked_ids=["iris", "lash"])
    bad_link = CharacterRig(character_id="bad", parts=[linked])
    errors = repo.validate(bad_link)
    assert_true(any("iris" in e for e in errors), "关联层不存在应报错")

    bad_bbox = RigPart(part_id="b", name="b", part_kind="body", bbox=(1.2, 0.0, 0.2, 0.5))
    errors = repo.validate(CharacterRig(character_id="bb", parts=[bad_bbox]))
    assert_true(any("包围盒" in e for e in errors), "越界包围盒应报错")


def test_spring1d_settles_without_divergence() -> None:
    spring = Spring1D(stiffness=120.0, damping=12.0)
    for _ in range(120):
        spring.step(1.0, 1 / 60)
    assert_true(abs(spring.x - 1.0) < 0.02, "弹簧应趋近目标值")
    assert_true(abs(spring.v) < 1.0, "弹簧末段速度应收敛")

    springs = RigSpringSet()
    springs.ensure("hair", stiffness=120.0, damping=12.0)
    out = springs.step({"hair": 0.8}, 1 / 60)
    assert_true("hair" in out, "弹簧集合应返回各段位移")


def test_runtime_state_clamp_lerp_and_face_roundtrip() -> None:
    state = RigRuntimeState(head_x=5.0, blush=3.0)
    assert_true(state.head_x == 1.0 and state.blush == 1.0, "越界状态量应被钳制")
    other = RigRuntimeState(head_x=-1.0, blush=0.0, gaze_x=0.5)
    mixed = state.lerp(other, 0.5)
    assert_true(abs(mixed.head_x) < 1e-6 and abs(mixed.blush - 0.5) < 1e-6, "线性插值应生效")

    face = mixed.to_face()
    restored = RigRuntimeState()
    restored.apply_face(face)
    assert_true(abs(restored.gaze_x - mixed.gaze_x) < 1e-6, "面部参数应回写往返")


def test_blink_controller_closes_then_opens() -> None:
    blink = BlinkController(min_interval=0.0, max_interval=0.0, close_duration=0.08, open_duration=0.14)
    blink.next_delay = 0.0
    blink.update(1 / 60)  # 触发 idle -> closing
    eye = 1.0
    for _ in range(5):
        eye = blink.update(1 / 60)
    assert_true(eye <= 0.02, "闭眼段应把眼睁度压到接近 0")
    for _ in range(10):
        eye = blink.update(1 / 60)
    assert_true(eye >= 0.99, "睁眼段应回睁")


def test_blink_default_rng_runs_full_cycle() -> None:
    """默认构造不得把 _rng 建成 float；跑完一个完整闭→睁周期不应抛 TypeError。"""

    blink = BlinkController(min_interval=0.0, max_interval=0.0)
    assert_true(callable(blink._rng), "默认随机源必须是可调用对象")
    for _ in range(240):
        eye = blink.update(1 / 60)
    assert_true(0.0 <= eye <= 1.0, "眼睁度应落在 0~1 区间")


def test_extract_primitives_key_diff_crop_bleed() -> None:
    if skip_if_missing_image(__name__):
        return
    from PIL import Image
    import numpy as np
    from galgame_toolkit.rig.extract import (
        bleed_rgb_into_transparent,
        chroma_key_green,
        clean_alpha_specks,
        extract_diff_feature,
        tight_crop_bbox,
    )

    arr = np.zeros((40, 40, 3), dtype=np.uint8)
    arr[:, :] = (0, 255, 0)
    arr[15:25, 15:25] = (220, 40, 40)
    keyed = chroma_key_green(Image.fromarray(arr, "RGB"))
    assert_true(keyed[0, 0, 3] == 0 and keyed[20, 20, 3] == 255, "绿幕背景应透明、前景应保留")
    assert_true(tuple(keyed[0, 0, :3]) == (0, 0, 0), "透明区 RGB 应清零")

    src = np.full((40, 40, 3), (180, 180, 180), dtype=np.uint8)
    blank = np.full((40, 40, 3), (180, 180, 180), dtype=np.uint8)
    src[15:25, 15:25] = (30, 60, 180)
    diff = extract_diff_feature(src, blank, (0, 0, 40, 40))
    assert_true(diff[20, 20, 3] > 100, "差分区域应出不透明掩码")
    assert_true(diff[5, 5, 3] == 0, "无差异区域应透明")

    cleaned = clean_alpha_specks(diff, min_alpha=12)
    _, norm = tight_crop_bbox(cleaned, pad=2)
    assert_true(norm[0] <= 15 / 40 and norm[2] >= 25 / 40, "紧裁剪归一化包围盒应覆盖前景")

    bled = bleed_rgb_into_transparent(keyed, iters=1)
    assert_true(bled.shape == keyed.shape, "颜色扩散应保持形状")


def test_eye_components_split_into_four_layers() -> None:
    """单眼拆成 sclera/iris/lid/lash 四层，落点为归一化坐标，虹膜与睫毛层有像素。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np
    from galgame_toolkit.rig.extract import split_eye_components

    W, H = 60, 60
    head = np.full((H, W, 3), (235, 196, 180), dtype=np.uint8)
    blank = np.full((H, W, 3), (235, 196, 180), dtype=np.uint8)
    head[22:38, 20:40] = (70, 120, 200)  # 蓝虹膜
    head[20:24, 18:42] = (40, 30, 40)  # 上睫毛
    head_rgba = np.dstack([head, np.full((H, W), 255, np.uint8)])
    blank_rgba = np.dstack([blank, np.full((H, W), 255, np.uint8)])

    sclera, iris, lid, lash, center, lash_cy = split_eye_components(
        head_rgba, blank_rgba, (10, 18, 50, 42)
    )
    for layer in (sclera, iris, lid, lash):
        assert_true(layer.shape == (H, W, 4), "四层应全画布 RGBA")
    assert_true(0 <= center[0] <= 1 and 0 <= center[1] <= 1, "虹膜落点应为归一化坐标")
    assert_true(0 <= lash_cy <= 1, "睫毛落点应为归一化坐标")
    assert_true(iris[..., 3].sum() > 0 and lash[..., 3].sum() > 0, "虹膜与睫毛层应有有效像素")


def test_mouth_drawing_pout_and_surprised() -> None:
    """4x 超采样绘制噘嘴与惊讶嘴，两张全画布差分均有笔触。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np
    from galgame_toolkit.rig.extract import make_anime_pout_and_surprised_mouths

    pout, surp = make_anime_pout_and_surprised_mouths(80, 80, 40.0, 52.0)
    assert_true(pout.shape == (80, 80, 4) and surp.shape == (80, 80, 4), "两张差分应为全画布 RGBA")
    assert_true(pout[..., 3].sum() > 0 and surp[..., 3].sum() > 0, "噘嘴与惊讶嘴应有笔触")


def test_clean_brow_ink_replaces_ink_color() -> None:
    """眉笔清洗把混肤光晕填成深蓝眉墨并保留可见。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np
    from galgame_toolkit.rig.extract import clean_brow_ink

    arr = np.zeros((30, 30, 4), np.uint8)
    arr[10:14, 8:22] = [180, 170, 160, 200]
    out = clean_brow_ink(arr)
    assert_true(out[11, 15, 3] > 0, "眉墨应保留可见")
    assert_true(out[11, 15, 2] > out[11, 15, 0], "眉墨应填成深蓝（蓝相大于红相）")


def test_expression_presets_map_to_runtime_state() -> None:
    """参考 7 套表情标定应映射到运行时状态，未知表情返回 None。"""

    ids = expression_preset_ids()
    assert_true(len(ids) == 7, "参考应含 7 套表情")

    pout = expression_to_state("pout")
    assert_true(pout is not None and pout.mouth_pout == 1.0 and pout.blush > 0.0, "噘嘴预设应置 mouth_pout")
    wink = expression_to_state("wink")
    assert_true(wink is not None and wink.eye_r == 0.0 and wink.eye_l == 1.0, "wink 应单眼闭")
    surp = expression_to_state("surprised")
    assert_true(surp is not None and surp.mouth_surp == 1.0, "惊讶预设应置 mouth_surp")
    assert_true(expression_to_state("nonexistent") is None, "未知表情返回 None")


def test_motion_presets_curve_and_spring_targets() -> None:
    """六套动作曲线输出目标量；微风弹簧段名对齐标定表。"""

    nod = motion_targets("nod", 0.5)
    assert_true("head_y" in nod, "nod 应输出低头量")
    assert_true(abs(nod["head_y"]) <= 1.0, "低头量应在归一化量程内")
    talk = motion_targets("talk", 0.0)
    assert_true(talk["mouth_shape"] == "A" and talk["eye_l"] == 1.0, "talk 应置嘴型与睁眼")
    # 单次动作到时停止；nod 时长 1.85s，tilt 2.6s，bounce 1.05s。
    assert_true(MOTION_DURATION["nod"] == 1.85 and MOTION_DURATION["tilt"] == 2.6, "单次动作复位时长应对齐参考")
    assert_true("talk" in LOOP_MOTIONS and "breeze" in LOOP_MOTIONS, "talk/breeze 应可循环")
    breeze = breeze_spring_targets(0.3)
    assert_true(all(seg in SPRING_PRESETS for seg in breeze), "微风弹簧段名应对齐标定表")
    assert_true("side_hair_left" in breeze and "tail_tip" in breeze, "应驱动侧发与尾尖")


def test_runtime_state_approach_converges_to_target() -> None:
    """指数逼近应收敛到目标状态量。"""

    cur = RigRuntimeState.zero()
    target = RigRuntimeState(head_x=1.0, blush=0.8)
    for _ in range(120):
        cur.approach(target, 1 / 60)
    assert_true(abs(cur.head_x - 1.0) < 0.02 and abs(cur.blush - 0.8) < 0.02, "指数逼近应收敛到目标")


def test_reference_pipeline_layers_and_anchors() -> None:
    """参考 25 层规格齐全；锚点/腮红 UV 按部件质心与盒计算。"""

    layers = default_reference_layers()
    assert_true(len(layers) == 25, "参考工程应含 25 层")
    eye = [x for x in layers if x.part_kind == "eye"]
    assert_true(len(eye) == 10, "双眼各五层共 10 个眼部件")

    if skip_if_missing_image(__name__):
        return
    import numpy as np

    W, H = 80, 100
    parts: dict = {}
    boxes: dict[str, tuple[int, int, int, int]] = {}
    for pid, cy in [
        ("face_base", 50), ("eye_left", 40), ("eye_right", 40), ("mouth_closed", 62),
        ("brow_left", 30), ("brow_right", 30), ("ear_left", 45), ("ear_right", 45),
        ("whale_tail", 80), ("body", 70),
    ]:
        arr = np.zeros((H, W, 4), np.uint8)
        arr[cy - 4:cy + 4, 30:50] = [200, 180, 170, 220]
        parts[pid] = arr
        boxes[pid] = (30, cy - 4, 50, cy + 4)

    anchor_data = compute_anchors(parts, boxes, (W, H), 40.0, 25)
    anchors = anchor_data["anchors"]
    blush = anchor_data["blush_uv"]
    assert_true({"mouth", "eyeL", "eyeR", "neck", "waist"} <= set(anchors), "锚点应含嘴/眼/颈/腰")
    assert_true({"left", "right", "radius"} <= set(blush), "腮红 UV 应含左右点与半径")


def test_rig_backend_pout_surp_weights_and_gaze_offset() -> None:
    """噘嘴/惊讶嘴按参考权重分配；虹膜层叠加视线平移。"""

    mouth = RigPart(part_id="mouth_closed", name="嘴", part_kind="mouth",
                    linked_ids=["mouth_open", "mouth_pout", "mouth_surprised"])
    mo = RigPart(part_id="mouth_open", name="张嘴", part_kind="mouth")
    mp = RigPart(part_id="mouth_pout", name="噘嘴", part_kind="mouth")
    ms = RigPart(part_id="mouth_surprised", name="惊讶", part_kind="mouth")
    eye = RigPart(part_id="eye_left_iris", name="虹膜", part_kind="eye", meta={"iris_rx": 12.0, "iris_ry": 12.0})
    rig = CharacterRig(character_id="demo", parts=[mouth, mo, mp, ms, eye])

    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", extra={"mouth_shape": "pout"}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(poses["mouth_pout"].opacity > 0, "噘嘴层应有权重")
    assert_true(poses["mouth_open"].opacity == 0 and poses["mouth_surprised"].opacity == 0, "其余嘴型应隐藏")

    backend.apply_state(RenderCharacter(character_id="demo", extra={"gaze_x": 1.0, "gaze_y": 0.0}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(poses["eye_left_iris"].position[0] > 0, "虹膜层应叠加视线水平平移")


def test_extract_manifest_conversion_round_trip() -> None:
    manifest = {
        "canvasW": 100, "canvasH": 120,
        "anchors": {"eye": [0.5, 0.4]},
        "blushUV": {"left": [0.2, 0.3]},
        "layers": [
            {"id": "mouth", "label": "嘴", "file": "mouth.png", "cols": 4, "rows": 2,
             "explodeZ": 1.6, "bbox": [0.3, 0.6, 0.7, 0.8], "linkedIds": ["mouth_open"]},
        ],
    }
    rig = manifest_to_rig(manifest)
    restored = rig_to_manifest(rig)
    layer = restored["layers"][0]
    assert_true(layer["id"] == "mouth" and layer["linkedIds"] == ["mouth_open"], "关联差分层应往返")
    assert_true(restored["canvasW"] == 100 and restored["anchors"]["eye"] == [0.5, 0.4], "画布与锚点应往返")


def test_rig_backend_applies_extra_state_and_linked_layers() -> None:
    mouth = RigPart(part_id="mouth", name="嘴", part_kind="mouth",
                    linked_ids=["mouth_open", "mouth_pout", "mouth_surprised"])
    mouth_open = RigPart(part_id="mouth_open", name="张嘴", part_kind="mouth")
    mouth_pout = RigPart(part_id="mouth_pout", name="噘嘴", part_kind="mouth")
    mouth_surp = RigPart(part_id="mouth_surprised", name="惊讶", part_kind="mouth")
    eye = RigPart(part_id="eye", name="眼", part_kind="eye", linked_ids=["eye_closed"])
    eye_closed = RigPart(part_id="eye_closed", name="闭眼", part_kind="eye")
    rig = CharacterRig(character_id="demo", parts=[mouth, mouth_open, mouth_pout, mouth_surp, eye, eye_closed])

    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral", extra={"mouth_shape": "A"}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(poses["mouth_open"].opacity == 100, "张嘴层应被选中")
    assert_true(poses["mouth_pout"].opacity == 0 and poses["mouth_surprised"].opacity == 0, "其余嘴型差分层应隐藏")
    assert_true(poses["eye_closed"].opacity == 0, "睁眼时闭眼层应隐藏")

    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral",
                                       extra={"eye_l": 0.0, "eye_r": 0.0}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(poses["eye_closed"].opacity == 100, "闭眼时闭眼层应显示")
    assert_true(poses["eye"].opacity == 0, "闭眼差分覆盖时主睁眼层应隐藏，避免双重眼")


def test_linked_layers_blend_across_close_threshold() -> None:
    """闭眼按参考曲线 ``1 - eye/0.75`` 线性混合；边界值不误触发，半闭态两层按比例可见。"""

    eye = RigPart(part_id="eye", name="眼", part_kind="eye", linked_ids=["eye_closed"])
    eye_closed = RigPart(part_id="eye_closed", name="闭眼", part_kind="eye")
    rig = CharacterRig(character_id="demo", parts=[eye, eye_closed])

    backend = Rig2DBackend()
    backend.load_model("demo", rig)

    # 睁度 0.75 恰好不闭眼：睁眼主层满透明、闭眼层隐藏。
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral",
                                       extra={"eye_l": 0.75, "eye_r": 0.75}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(poses["eye"].opacity == 100 and poses["eye_closed"].opacity == 0, "边界睁度不应触发闭眼")

    # 半闭：睁度 0.375，闭眼强度 0.5，两层各约 50。
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral",
                                       extra={"eye_l": 0.375, "eye_r": 0.375}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(abs(poses["eye_closed"].opacity - 50) <= 1, "半闭态闭眼层应约半透明")
    assert_true(abs(poses["eye"].opacity - 50) <= 1, "半闭态主层应约半透明")

    # 全闭：睁度 0，主层隐藏、闭眼层满显。
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral",
                                       extra={"eye_l": 0.0, "eye_r": 0.0}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(poses["eye"].opacity == 0 and poses["eye_closed"].opacity == 100, "全闭态应主层隐藏、闭眼层满显")


def test_head_pose_derives_runtime_head_state() -> None:
    """动作帧头部姿态应派生到 runtime 的 head_z/head_x，弹簧段跟随头部目标。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    hair = RigPart(
        part_id="hair", name="头发", part_kind="hair",
        meta={"spring": {"segment": "hair", "stiffness": 120.0, "damping": 12.0, "scale": 5.0}},
    )
    frame = MotionKeyframe(time=0.0, part_id="head", rotation=12.0, offset=(30.0, 0.0))
    clip = MotionClip(motion_id="idle", label="待机", loop=True, frames=[frame])
    rig = CharacterRig(character_id="demo", parts=[head, hair], animations={"idle": clip.to_dict()})

    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="idle"))
    for _ in range(60):
        backend.tick(1 / 60)

    runtime = backend.runtime("demo")
    assert_true(runtime is not None and abs(runtime.head_z - 1.0) < 0.06, "头部滚转应派生到 head_z（叠加待机漂移）")
    assert_true(runtime is not None and abs(runtime.head_x - 0.25) < 0.06, "头部位移应派生到 head_x（叠加待机漂移）")
    hair_spring = backend._springs["demo"].springs.get("hair")
    assert_true(hair_spring is not None, "tick 内应注册头发弹簧段")
    assert_true(abs(hair_spring.x - runtime.head_z) < 0.15, "弹簧段应收敛到头部目标")


def test_wink_closes_single_eye_independently() -> None:
    """单眼眨（wink）：左右眼按各自 eye_l/eye_r 独立计算，不联动闭眼。"""

    eye_l = RigPart(part_id="eye_left", name="左眼", part_kind="eye", linked_ids=["eye_left_closed"])
    eye_lc = RigPart(part_id="eye_left_closed", name="左眼闭", part_kind="eye")
    eye_r = RigPart(part_id="eye_right", name="右眼", part_kind="eye", linked_ids=["eye_right_closed"])
    eye_rc = RigPart(part_id="eye_right_closed", name="右眼闭", part_kind="eye")
    rig = CharacterRig(character_id="demo", parts=[eye_l, eye_lc, eye_r, eye_rc])

    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral",
                                       extra={"eye_l": 0.0, "eye_r": 1.0}))
    poses = {p.part_id: p.opacity for p in backend.poses("demo")}
    assert_true(poses["eye_left"] == 0 and poses["eye_left_closed"] == 100, "左眼应闭")
    assert_true(poses["eye_right"] == 100 and poses["eye_right_closed"] == 0, "右眼应睁，不被联动闭眼")


def test_idle_drift_breath_and_body_follow() -> None:
    """待机漂移与呼吸随时间起伏；身体滞后跟随头部水平/滚转量。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    rig = CharacterRig(character_id="demo", parts=[head])
    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral"))

    breaths: list[float] = []
    for _ in range(120):
        backend.tick(1 / 60)
        breaths.append(backend.runtime("demo").breath)

    runtime = backend.runtime("demo")
    assert_true(0.0 <= runtime.breath <= 1.0, "呼吸量应在量程内")
    assert_true(max(breaths) - min(breaths) > 0.2, "呼吸应随时间起伏，而非恒定")
    assert_true(abs(runtime.body_x - runtime.head_x * 0.16) < 0.05, "身体应滞后跟随头部水平量")
    assert_true(abs(runtime.body_z - runtime.head_z * 0.22) < 0.05, "身体应滞后跟随头部滚转量")


def test_thinking_drifts_gaze_and_ahoge() -> None:
    """思考表情叠加视线漂移，并携带呆毛抽动量。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    rig = CharacterRig(character_id="demo", parts=[head])
    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="thinking"))
    for _ in range(10):
        backend.tick(1 / 60)

    runtime = backend.runtime("demo")
    assert_true(abs(runtime.gaze_x) > 0.0 or abs(runtime.gaze_y) > 0.0, "思考表情应叠加视线漂移")
    assert_true(abs(runtime.meta.get("think_ahoge", 0.0)) > 0.0, "思考表情应带呆毛抽动量")


def test_single_motion_auto_stops_after_duration() -> None:
    """单次动作（nod）超过参考时长后自动停止；循环动作不被提前终止。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    frame = MotionKeyframe(time=0.0, part_id="head", rotation=0.0)
    clip = MotionClip(motion_id="nod", label="点头", loop=False, frames=[frame])
    loop_clip = MotionClip(motion_id="talk", label="说话", loop=True, frames=[frame])
    rig = CharacterRig(
        character_id="demo",
        parts=[head],
        animations={"nod": clip.to_dict(), "talk": loop_clip.to_dict()},
    )

    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="nod"))
    player = backend.player("demo")
    assert_true(player is not None and player.playing, "nod 应开始播放")
    for _ in range(120):
        backend.tick(1 / 60)
    assert_true(player is not None and not player.playing, "nod 超过 1.85s 应自动停止")

    backend.apply_state(RenderCharacter(character_id="demo", expression="talk"))
    for _ in range(120):
        backend.tick(1 / 60)
    assert_true(player is not None and player.playing, "talk 属循环动作，不应被提前终止")


def test_spring_excited_by_head_velocity() -> None:
    """头部角速度差应给标准弹簧段注入速度，产生滞后摆动。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    hair = RigPart(
        part_id="bangs_x", name="刘海", part_kind="hair",
        meta={"spring": {"segment": "bangs_x", "stiffness": 120.0, "damping": 12.0, "scale": 5.0}},
    )
    rig = CharacterRig(character_id="demo", parts=[head, hair])
    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral", extra={"head_z": 1.0}))
    backend.tick(1 / 60)

    spring = backend._springs["demo"].springs.get("bangs_x")
    assert_true(spring is not None, "应注册刘海弹簧段")
    assert_true(abs(spring.v) > 0.0, "头部角速度应给弹簧段注入速度")


def test_play_motion_starts_preset_without_clip() -> None:
    """缺陷15：内置参数曲线动作无需工程 MotionClip 即可播放；未知动作返回 False。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    rig = CharacterRig(character_id="demo", parts=[head])  # 无 animations
    backend = Rig2DBackend()
    backend.load_model("demo", rig)

    assert_true(backend.play_motion("demo", "bounce") is True, "内置动作不应依赖预置 MotionClip")
    player = backend.player("demo")
    assert_true(
        player is not None and player.playing and player.current_motion_id == "bounce",
        "动作应进入播放并记录动作 id",
    )
    assert_true(backend.play_motion("demo", "not_a_motion") is False, "未知动作应返回 False 而非抛异常")


def test_bounce_drives_hop_y_vertical_spring() -> None:
    """缺陷14/13：bounce 起跳量落到运行时 hop_y，垂直段弹簧走 y 轴并反映到部件位置。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    body = RigPart(part_id="body", name="身体", part_kind="body", meta={"spring": {"segment": "chest_y"}})
    hop = RigPart(part_id="hop", name="起跳", part_kind="body", meta={"spring": {"segment": "hop_y"}})
    rig = CharacterRig(character_id="demo", parts=[head, body, hop])
    backend = Rig2DBackend()
    backend.load_model("demo", rig)

    backend.apply_state(RenderCharacter(character_id="demo", expression="bounce"))
    for _ in range(12):  # 推进到起跳段（约 0.2s）
        backend.tick(1 / 60)

    runtime = backend.runtime("demo")
    assert_true(runtime is not None and runtime.hop_y > 0.05, "bounce 起跳量应落到运行时 hop_y")
    hop_spring = backend._springs["demo"].springs.get("hop_y")
    chest_spring = backend._springs["demo"].springs.get("chest_y")
    assert_true(hop_spring is not None and chest_spring is not None, "垂直段弹簧应被注册")
    assert_true(abs(hop_spring.y) > 0.0, "垂直段位移应走 y 轴")

    poses = {p.part_id: p for p in backend.poses("demo")}
    assert_true(poses["hop"].position[1] != 0.0, "起跳垂直偏移应反映到部件位置 y")


def test_pipeline_layers_carry_spring_meta() -> None:
    """缺陷11：管线默认部件应带弹簧段配置，使标定段能在后端注册。"""

    from galgame_toolkit.rig.asset_pipeline import default_reference_layers

    layers = {layer.part_id: layer for layer in default_reference_layers()}
    expected = {
        "whale_tail": "tail_base",
        "back_hair": "back_hair",
        "body": "chest_y",
        "ear_left": "ear_left",
        "ear_right": "ear_right",
        "front_hair": "bangs_x",
        "ahoge": "ahoge",
    }
    for part_id, segment in expected.items():
        spring = layers[part_id].meta.get("spring", {})
        assert_true(spring.get("segment") == segment, f"{part_id} 应挂弹簧段 {segment}")


def test_spring_offset_uv_scale_magnitude() -> None:
    """缺陷12：弹簧偏移按 UV 系数乘画布宽/高，不是小像素系数。"""

    head = RigPart(part_id="head", name="头部", part_kind="head")
    hair = RigPart(part_id="bangs_x", name="刘海", part_kind="hair", meta={"spring": {"segment": "bangs_x"}})
    body = RigPart(part_id="body", name="身体", part_kind="body", meta={"spring": {"segment": "chest_y"}})
    rig = CharacterRig(character_id="demo", parts=[head, hair, body])
    backend = Rig2DBackend()
    backend.load_model("demo", rig)

    springs = backend._springs["demo"]
    horizontal = springs.ensure("bangs_x")
    horizontal.x = 1.0
    vertical = springs.ensure("chest_y")
    vertical.y = 1.0

    poses = {p.part_id: p for p in backend.poses("demo")}
    dx = poses["bangs_x"].position[0]
    dy = poses["body"].position[1]
    # 水平 ≈ 0.06*512≈30px，垂直 ≈ -0.08*768≈-61px；UV 系数量级，而非 6px 像素系数。
    assert_true(10.0 < abs(dx) < 60.0, f"水平偏移应为 UV 系数量级，实际 {dx}")
    assert_true(dy < -30.0, f"垂直段应上移（负 y），实际 {dy}")


def test_lid_layer_not_faded_on_half_close() -> None:
    """缺陷17：半闭时上眼睑皮肤基底不淡出，按强度下移覆盖；虹膜/睫毛随遮减少。"""

    eye = RigPart(
        part_id="eye_left_sclera", name="眼白", part_kind="eye",
        linked_ids=["eye_left_iris", "eye_left_lid", "eye_left_lash", "eye_left_closed"],
    )
    iris = RigPart(part_id="eye_left_iris", name="虹膜", part_kind="eye")
    lid = RigPart(part_id="eye_left_lid", name="眼皮", part_kind="eye")
    lash = RigPart(part_id="eye_left_lash", name="睫毛", part_kind="eye")
    closed = RigPart(part_id="eye_left_closed", name="闭眼", part_kind="eye")
    rig = CharacterRig(character_id="demo", parts=[eye, iris, lid, lash, closed])
    backend = Rig2DBackend()
    backend.load_model("demo", rig)

    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral",
                                       extra={"eye_l": 0.375, "eye_r": 0.375}))
    poses = {p.part_id: p for p in backend.poses("demo")}
    lid_pose = poses["eye_left_lid"]
    assert_true(lid_pose.opacity == 100, "上眼睑皮肤基底不应随半闭淡出")
    assert_true(abs(poses["eye_left_closed"].opacity - 50) <= 1, "闭眼层应按 0.5 强度显隐")
    assert_true(poses["eye_left_iris"].opacity <= 51, "虹膜层应被眼皮遮住约一半")
    assert_true(lid_pose.position[1] > 0.0, "眼皮层应向下位移覆盖上半眼")


def test_iris_seed_adapts_non_blue_eye() -> None:
    """缺陷18：暖色/粉橙瞳不依赖蓝相种子，回退饱和度+亮度检出虹膜。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np
    from galgame_toolkit.rig.extract import split_eye_components

    W, H = 60, 60
    head = np.full((H, W, 3), (235, 196, 180), dtype=np.uint8)
    blank = np.full((H, W, 3), (235, 196, 180), dtype=np.uint8)
    head[22:38, 20:40] = (180, 90, 110)  # 粉橙暖色瞳，非蓝相
    head[20:24, 18:42] = (40, 30, 40)
    head_rgba = np.dstack([head, np.full((H, W), 255, np.uint8)])
    blank_rgba = np.dstack([blank, np.full((H, W), 255, np.uint8)])

    sclera, iris, lid, lash, center, cy = split_eye_components(
        head_rgba, blank_rgba, (10, 18, 50, 42)
    )
    assert_true(iris[..., 3].sum() > 0, "暖色瞳应能检出虹膜，不抛检测不到")


def test_thin_eye_layers_warns_instead_of_silent() -> None:
    """缺陷19：眼皮/睫毛像素过少时记录告警，不静默产出 0 像素层。"""

    if skip_if_missing_image(__name__):
        return
    import logging
    import numpy as np
    from galgame_toolkit.rig.extract import split_eye_components

    W, H = 60, 60
    head = np.full((H, W, 3), (235, 196, 180), dtype=np.uint8)
    blank = np.full((H, W, 3), (235, 196, 180), dtype=np.uint8)
    head[22:38, 20:40] = (180, 90, 110)  # 未画睫毛/眼皮笔触，层像素应偏少
    head_rgba = np.dstack([head, np.full((H, W), 255, np.uint8)])
    blank_rgba = np.dstack([blank, np.full((H, W), 255, np.uint8)])

    logger = logging.getLogger("galgame_toolkit.rig.extract")
    records: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    handler = _Capture()
    logger.addHandler(handler)
    try:
        split_eye_components(head_rgba, blank_rgba, (10, 18, 50, 42))
    finally:
        logger.removeHandler(handler)

    assert_true(
        any("睫毛层仅" in m or "上眼睑层仅" in m for m in records),
        "层像素过少应记录告警",
    )


def test_visual_spec_round_trip() -> None:
    """六族要素规格可序列化往返；非法种类被拒绝。"""

    scene = FrameSpec(
        deliverable="still",
        frame="夜宿残柱下的小屋",
        planes=[
            PlaneSpec("sky", "夜空", depth_band=0.05, haze_share=0.4, detail_level="low"),
            PlaneSpec("hill", "暗坡", depth_band=0.55, parallax=0.2, haze_share=0.1),
        ],
        shapes=[ShapeSpec("hill_silhouette", edge="soft")],
        forms=[FormSpec("plane", normal=(0.0, 0.0, 1.0), depth_offset=0.1)],
        materials=[MaterialSpec(ramp=[12, 40, 90], repeat_unit="stone", direction="up")],
        lights=[LightSpec("key", azimuth=30.0, elevation=40.0, color=(1.0, 0.9, 0.8))],
        motions=[MotionSpec("flag", "wave", driver="wind", period=2.0, amplitude=0.3)],
        palette=[0x123456, 0xABCDEF],
        format="480x270",
    )
    restored = FrameSpec.from_dict(scene.to_dict())
    assert_true(restored == scene, "场景规格往返应保持字段一致")
    assert_true(restored.planes[1].parallax == 0.2, "平面视差应保留")

    character = FrameSpec(
        deliverable="character",
        views=["front", "three_quarter", "side", "back"],
        cells=["walk_1", "walk_2", "walk_3", "walk_4"],
        parts=["hair", "body", "face"],
        loops=["walk"],
    )
    char_restored = FrameSpec.from_dict(character.to_dict())
    assert_true(char_restored == character, "角色规格往返应保持字段一致")
    assert_true(char_restored.views[0] == "front", "角色视图应保留")

    try:
        FormSpec("bogus")
        assert_true(False, "非法形体种类应抛 ValueError")
    except ValueError:
        pass
    try:
        FrameSpec(deliverable="movie")
        assert_true(False, "非法交付物种类应抛 ValueError")
    except ValueError:
        pass


def test_visual_spec_rejects_out_of_range_values() -> None:
    cases = [
        lambda: PlaneSpec("p", "x", haze_share=1.5),
        lambda: PlaneSpec("p", "x", value_range=(0.5, 0.2)),
        lambda: MaterialSpec(ramp=[300]),
        lambda: MaterialSpec(ramp=[10], gloss=2.0),
        lambda: MotionSpec("p", "wave", period=0.0),
        lambda: MotionSpec("p", "wave", amplitude=-1.0),
    ]
    for case in cases:
        try:
            case()
            assert_true(False, "越界规格应抛 ValueError")
        except ValueError:
            pass


def test_visual_qa_views_registered() -> None:
    """QA 通道注册表完整，族归属与引用通道自洽。"""

    expected = {
        "final", "prelut", "albedo", "normal", "depth", "emissive",
        "light", "occluder", "material", "shadow", "occlusion", "fog", "bloom",
    }
    assert_true(set(QA_VIEWS) == expected, "应登记 13 个 QA 通道")
    for name, entry in QA_VIEWS.items():
        assert_true(entry["family"] in FAMILY_VIEWS, f"{name} 要素族归属未知")
        assert_true(isinstance(entry["checks"], list) and entry["checks"], f"{name} 缺检查项")
    for family, views in FAMILY_VIEWS.items():
        for view in views:
            assert_true(view in QA_VIEWS, f"族 {family} 引用的 {view} 未注册")


def test_visual_thresholds_coherent() -> None:
    """阈值口径边界合理、与 PixelCore 上限一致。"""

    assert_true(0 < PALETTE_COLORS_MAX <= 256, "调色板上限应为 256")
    assert_true(palette_within_budget(200), "200 色应在预算内")
    assert_true(not palette_within_budget(300), "300 色应超预算")
    report = CheckReport(
        (
            CheckResult("ok", True, "通过"),
            CheckResult("bad", False, "未通过", severity="error"),
        )
    )
    assert_true(not report.passed, "存在 error 失败时整体不通过")
    assert_true(len(report.failures) == 1, "失败项应被汇总")


def test_visual_isolated_pixel_and_palette_metric() -> None:
    """孤立像素占比与色数度量：纯色图孤立为 0，棋盘色数可测。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np

    solid = np.full((20, 20, 3), (120, 120, 120), dtype=np.uint8)
    assert_true(abs(isolated_pixel_share(solid)) < 1e-9, "纯色图不应有孤立像素")
    assert_true(unique_color_count(solid) == 1, "纯色图色数应为 1")

    checker = np.zeros((20, 20, 3), dtype=np.uint8)
    checker[::2, ::2] = (200, 30, 30)
    checker[1::2, 1::2] = (30, 30, 200)
    colors = unique_color_count(checker)
    assert_true(colors == 3, f"棋盘格应 3 色（两色 + 黑），实际 {colors}")
    assert_true(palette_within_budget(colors), "棋盘格色数应在预算内")


def test_visual_rgba_color_and_isolated_metric() -> None:
    """RGBA 真实素材：色数按全通道去重，小图不崩，孤立占比口径统一。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np

    # 4×4 RGBA 16 个互不相同的颜色（R/A 按 0..15 编码）。
    rgba = np.zeros((4, 4, 4), dtype=np.uint8)
    codes = np.arange(16, dtype=np.uint8).reshape(4, 4)
    rgba[..., 0] = codes
    rgba[..., 3] = codes
    assert_true(unique_color_count(rgba) == 16, "RGBA 16 色应全部去重计数")

    # 3×3 RGBA 小图：旧实现按 4 通道重排会直接 ValueError。
    rgba3 = np.full((3, 3, 4), (200, 120, 60, 255), dtype=np.uint8)
    assert_true(unique_color_count(rgba3) == 1, "纯色 RGBA 色数应为 1")
    assert_true(abs(isolated_pixel_share(rgba3)) < 1e-9, "纯色 RGBA 不应有孤立像素")

    # 中心一个异色像素：内部可判定区域仅 1×1，孤立占比应为 1.0。
    arr = np.full((3, 3, 4), (200, 120, 60, 255), dtype=np.uint8)
    arr[1, 1] = (30, 30, 30, 255)
    share = isolated_pixel_share(arr)
    assert_true(abs(share - 1.0) < 1e-9, f"中心异色像素孤立占比应为 1.0，实际 {share}")


def test_visual_check_results_compare_thresholds() -> None:
    """胶水层：度量结果对照阈值给出 CheckResult，而非只返回裸数值。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np
    from galgame_toolkit.visual.checks import check_isolated_pixels, check_palette_budget

    solid = np.full((20, 20, 3), (120, 120, 120), dtype=np.uint8)
    r1 = check_isolated_pixels(solid)
    assert_true(r1.passed and "0.0000" in r1.detail, "纯色孤立像素应通过")
    r2 = check_palette_budget(solid)
    assert_true(r2.passed and "1 色" in r2.detail, "纯色色数应在预算内")

    checker = np.zeros((20, 20, 3), dtype=np.uint8)
    checker[::2, ::2] = (200, 30, 30)
    checker[1::2, 1::2] = (30, 30, 200)
    r3 = check_isolated_pixels(checker)
    assert_true(not r3.passed, "棋盘格高孤立占比应判失败")


def test_visual_frame_reproducibility() -> None:
    """确定性回放：同字节通过，异字节判失败。"""

    assert_true(frames_reproducible(b"abc", b"abc"), "同字节采样应可复现")
    assert_true(not frames_reproducible(b"abc", b"abd"), "异字节采样不应判可复现")



def test_extract_diff_feature_accepts_float01_and_validates_shape() -> None:
    """float32 0~1 输入应自动升位出掩码；形状不符应抛 TypeError，不静默全透明。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np
    from galgame_toolkit.rig.extract import extract_diff_feature

    src = np.full((40, 40, 3), 180 / 255, dtype=np.float32)
    blank = np.full((40, 40, 3), 180 / 255, dtype=np.float32)
    src[15:25, 15:25] = np.array([30, 60, 180]) / 255
    diff = extract_diff_feature(src, blank, (0, 0, 40, 40))
    assert_true(diff[20, 20, 3] > 100, "float01 输入应自动升位并出掩码")

    bad = np.zeros((40, 40), dtype=np.uint8)
    try:
        extract_diff_feature(bad, blank, (0, 0, 40, 40))
        assert_true(False, "错误形状应抛 TypeError")
    except TypeError:
        pass


def test_interior_mask_preserves_features_on_seamed_sheet() -> None:
    """带 1px 接缝的合成图上，内部掩码应先填洞再轻腐蚀，不把五官区掏空。"""

    if skip_if_missing_image(__name__):
        return
    import numpy as np
    from galgame_toolkit.rig.extract import _build_interior_mask

    blank = np.full((40, 40, 4), 255, dtype=np.uint8)
    blank[20, :, 3] = 0  # 一条横向透明接缝
    mask = _build_interior_mask(blank, erode=3)
    coverage = float(mask.mean())
    assert_true(coverage > 0.8, f"轻核+填洞不应把脸区掏空，覆盖率 {coverage:.2f}")


def test_mouth_fallback_reports_missing_link_warning() -> None:
    """嘴型缺少对应差分层时，校验给警告、后端记一次退化告警，不静默退回闭嘴。"""

    mouth = RigPart(part_id="mouth", name="嘴", part_kind="mouth", linked_ids=["mouth_open"])
    mouth_open = RigPart(part_id="mouth_open", name="张嘴", part_kind="mouth")
    rig = CharacterRig(character_id="demo", parts=[mouth, mouth_open])

    warnings = RigProjectRepository().validate_warnings(rig)
    assert_true(any("pout" in w for w in warnings), "应告警缺噘嘴差分")
    assert_true(any("surprised" in w for w in warnings), "应告警缺惊讶差分")

    backend = Rig2DBackend()
    backend.load_model("demo", rig)
    backend.apply_state(RenderCharacter(character_id="demo", expression="neutral", extra={"mouth_shape": "pout"}))
    backend.poses("demo")
    assert_true(("mouth", "pout") in backend._mouth_warnings, "嘴型退化应记一次告警")


def test_extract_project_builds_manifest_from_sheets() -> None:
    if skip_if_missing_image(__name__):
        return
    from PIL import Image
    import numpy as np

    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "raw"
        source.mkdir()
        out = Path(directory) / "out"
        body = np.zeros((40, 40, 3), dtype=np.uint8)
        body[:, :] = (0, 255, 0)
        body[10:30, 10:30] = (230, 200, 180)
        Image.fromarray(body, "RGB").save(source / "body.png")
        config = {
            "character_id": "demo",
            "canvas_size": [40, 40],
            "anchors": {},
            "blush_uv": {},
            "parts": [
                {"part_id": "body", "name": "身体", "part_kind": "body", "source": "body.png"},
            ],
        }
        rig = extract_rig_project(config, source, out)
        assert_true(len(rig.parts) == 1, "应提取出一个部件")
        assert_true((out / "rig_manifest.json").exists(), "应写出清单 JSON")
        errors = RigProjectRepository().validate(rig)
        assert_true(errors == [], f"提取清单应合法: {errors}")


def test_backend_registry_maps_rig_and_fallback_formats() -> None:
    registry = CharacterBackendRegistry()
    for fmt in ("ruic", "ruic2d", "rig2d"):
        assert_true(registry.backend_for_format(fmt).backend_name == "rig2d", f"{fmt} 应映射到 rig2d")
    for fmt in ("live2d", "spine", "static"):
        assert_true(registry.backend_for_format(fmt).backend_name == "static_sprite", f"{fmt} 应回退静态后端")
    try:
        registry.get("does_not_exist")
        assert_true(False, "未注册后端应抛出 KeyError")
    except KeyError:
        pass


def test_scene_choices_carry_selected_index() -> None:
    engine = GalGameEngine(build_script())
    engine.start("start")
    engine.choice_layout.selected_index = 1
    scene = SceneAdapter().build_scene(engine)
    assert_true(len(scene.choices) == 2, "场景应收集当前节点全部可见选项")
    assert_true(scene.choices[0]["selected"] is False, "未选中项不应高亮")
    assert_true(scene.choices[1]["selected"] is True, "选中项应高亮")
    assert_true(scene.to_dict()["choices"][1]["selected"] is True, "选项状态应随场景导出")


def test_portrait_resolver_prefers_outfit_expression_combo() -> None:
    from galgame_toolkit.assets.registry.character_registry import CharacterAsset

    bundle = ResourceBundle()
    bundle.characters.register(
        "luna",
        CharacterAsset(
            character_id="luna",
            name="luna",
            portraits={"default": "p/default.png", "smile": "p/smile.png", "winter:smile": "p/winter_smile.png"},
            outfits={"winter": "p/winter.png"},
        ),
    )
    resolver = ResourceResolver(bundle)

    combo = resolver.character_portrait("luna", "smile", "winter")
    assert_true(combo is not None and combo.name == "winter_smile.png", "服装×表情组合键应优先")

    plain = resolver.character_portrait("luna", "smile")
    assert_true(plain is not None and plain.name == "smile.png", "无服装时应取表情差分")

    fallback = resolver.character_portrait("luna", "frown", "winter")
    assert_true(fallback is not None and fallback.name == "winter.png", "无表情差分回退服装整套立绘")

    assert_true(resolver.character_portrait("ghost", "smile") is None, "未登记角色应返回 None")


def test_null_generator_backend_does_not_fake_image() -> None:
    from galgame_toolkit.assets import GenerateRequest, NullImageGeneratorBackend

    backend = NullImageGeneratorBackend()
    assert_true(backend.ping(), "占位后端应标记可用")
    result = backend.generate(GenerateRequest(prompt="测试立绘"), "tests/generator_test")
    assert_true(result.success is False, "占位后端不应伪造出图")
    assert_true(result.output_path is None, "占位后端不应返回图片路径")
    assert_true("pixel_generated" in result.meta, "结果应记录未生成像素")


def test_kit_standard_views_and_round_trip() -> None:
    """标准转面表视图集合可用；ViewSpec 可序列化往返；非法列数被拒绝。"""

    from galgame_toolkit.rig.kit import standard_views, ViewSpec

    v4 = standard_views(4)
    assert_true(v4 == ("front", "three_quarter", "side", "back"), "4 列转面表应为正/四分之三/侧/背")
    assert_true(len(standard_views(5)) == 5, "5 列应含后侧四分之三")
    assert_true(len(standard_views(8)) == 8, "8 列应全周")

    view = ViewSpec("side", 0.0, "侧面")
    restored = ViewSpec.from_dict(view.to_dict())
    assert_true(restored == view, "视图规格往返应一致")

    try:
        standard_views(3)
        assert_true(False, "非法视图列数应抛 ValueError")
    except ValueError:
        pass


def test_kit_gait_spec_validates_range() -> None:
    """步态参数对照 §5 区间校验；相位归一化；非法步态被拒绝。"""

    from galgame_toolkit.rig.kit import GaitSpec, validate_gait

    walk = GaitSpec(
        kind="walk", stance=0.66, half_stride=0.18, bob=1.0,
        foot_lift=0.06, arm_swing=0.38, lean=0.08, speed=1.2,
    )
    assert_true(validate_gait(walk) == [], "合法行走步态不应告警")
    phase = walk.stride_phase(1.5, 2.0)
    assert_true(0.0 <= phase < 1.0, "步态相位应归一化到 0~1")

    bad = GaitSpec(
        kind="walk", stance=0.9, half_stride=0.5, bob=3.0,
        foot_lift=0.3, arm_swing=0.9, lean=0.5, speed=3.0,
    )
    warns = validate_gait(bad)
    assert_true(len(warns) >= 3, "越界步态应给出多条告警")

    run = GaitSpec(
        kind="run", stance=0.42, half_stride=0.30, bob=0.0,
        foot_lift=0.15, arm_swing=0.38, lean=0.14, speed=6.7,
    )
    assert_true(validate_gait(run) == [], "合法跑步步态不应告警")

    try:
        GaitSpec("hop", stance=0.5, half_stride=0.2, bob=0.0, foot_lift=0.1, arm_swing=0.3, lean=0.1, speed=1.0)
        assert_true(False, "非法步态应抛 ValueError")
    except ValueError:
        pass


def test_kit_contact_shadow_fades_with_lift() -> None:
    """接触阴影随离地高度收缩淡化；达到 1.5 倍宽度消失。"""

    from galgame_toolkit.rig.kit import ContactShadowSpec

    ground = ContactShadowSpec(width=20.0, lift=0.0)
    assert_true(ground.visible(), "落地时阴影应可见")
    assert_true(abs(ground.scale() - 1.0) < 1e-9, "落地收缩比应为 1")
    assert_true(abs(ground.effective_alpha() - 0.5) < 1e-9, "落地不透明度应取基础值")

    mid = ContactShadowSpec(width=20.0, lift=10.0)
    assert_true(0.0 < mid.scale() < 1.0, "半高时应部分收缩")
    assert_true(mid.effective_alpha() < ground.effective_alpha(), "抬升后不透明度应下降")

    high = ContactShadowSpec(width=20.0, lift=31.0)
    assert_true(not high.visible(), "超过 1.5 倍宽度应不可见")
    assert_true(high.scale() == 0.0 and high.effective_alpha() == 0.0, "消失时收缩比与不透明度应为 0")


def test_kit_figure_size_check() -> None:
    """身高与头身比下限校验；人群不查头占比；特写有额外下限。"""

    from galgame_toolkit.rig.kit import check_figure_size

    assert_true(check_figure_size(30, 0.32, "hero") == [], "达标主角不应告警")
    warns = check_figure_size(10, 0.20, "hero")
    assert_true(any("身高" in w for w in warns), "身高不足应告警")
    assert_true(any("头占比" in w for w in warns), "头占比不足应告警")

    assert_true(check_figure_size(30, 0.20, "crowd") == [], "人群角色不查头占比")
    closeup = check_figure_size(30, 0.50, "closeup")
    assert_true(any("特写" in w for w in closeup), "特写角色低于 40 px 应告警")

    unknown = check_figure_size(30, 0.32, "sidekick")
    assert_true(any("角色类型" in w for w in unknown), "非法角色类型应告警")


def test_kit_no_pop_band() -> None:
    """逐 tick 不跳变度量：平稳帧通过；宽跳变/眼动超带宽失败；空/单帧判失败。"""

    from galgame_toolkit.rig.kit import PoseFrame, check_no_pop

    empty = check_no_pop([])
    assert_true(not empty.passed and any("无可校验帧" in f for f in empty.failures), "空帧应判失败")
    single = check_no_pop([PoseFrame(box=(0, 0, 20, 30))])
    assert_true(not single.passed and any("无可校验帧" in f for f in single.failures), "单帧应判失败")

    # 未提供签名（None）的多帧：不误报静止，也不累计静止帧。
    unsigned = [PoseFrame(box=(0, 0, 20 + i, 30)) for i in range(5)]
    rep_u = check_no_pop(unsigned)
    assert_true(rep_u.passed, "无签名帧不应被判静止")
    assert_true(rep_u.longest_still == 0, "无签名不累计静止帧")

    steady = [PoseFrame(box=(0, 0, 20, 30), look=(0, 0), key="a") for _ in range(5)]
    rep = check_no_pop(steady)
    assert_true(rep.passed, "平稳帧序列应通过 no-pop")
    assert_true(rep.max_width_step == 0 and rep.longest_still == 4, "平稳序列无包围盒跳变")

    jump = [PoseFrame(box=(0, 0, 20, 30), key="a"), PoseFrame(box=(0, 0, 30, 30), key="b")]
    rep2 = check_no_pop(jump)
    assert_true(not rep2.passed, "宽跳变超带宽应失败")
    assert_true(rep2.max_width_step == 10, "宽变化应记为 10 px")

    eye = [PoseFrame(box=(0, 0, 20, 30), look=(0, 0), key="a"), PoseFrame(box=(0, 0, 20, 30), look=(5, 0), key="b")]
    rep3 = check_no_pop(eye)
    assert_true(not rep3.passed, "视线位移超带宽应失败")
    assert_true(rep3.max_eye_travel == 5, "视线位移应记为 5 px")


def test_kit_loop_seam_check() -> None:
    """循环片段首末帧一致性校验；空/单帧判失败；嘴型/眉毛字符串与时间跨度纳入校验。"""

    from galgame_toolkit.rig.kit import check_loop_seam

    def _kf(
        time: float,
        ox: float = 0.0,
        look_x: float = 0.0,
        mouth: str = "neutral",
        brows: str = "neutral",
    ) -> MotionKeyframe:
        key = MotionKeyframe(time=time, offset=(ox, 0.0))
        key.face.look_x = look_x
        key.face.mouth_shape = mouth
        key.face.brows = brows
        return key

    zero = MotionClip("walk", "行走", loop=True, frames=[])
    assert_true(any("无可校验帧" in w for w in check_loop_seam(zero)), "0 帧循环应告警")
    one = MotionClip("walk", "行走", loop=True, frames=[_kf(0.0)])
    assert_true(any("无可校验帧" in w for w in check_loop_seam(one)), "单帧循环应告警")

    # 不显式传 duration：__post_init__ 应按末帧时间补齐，帧跨度递增则通过。
    closed = MotionClip(
        "walk", "行走", loop=True,
        frames=[_kf(0.0, ox=1.0, look_x=0.2, mouth="A", brows="neutral"),
                _kf(1.0, ox=1.0, look_x=0.2, mouth="A", brows="neutral")],
    )
    assert_true(closed.duration == 1.0, "缺省 duration 应按末帧时间补齐")
    assert_true(check_loop_seam(closed) == [], "首尾一致的循环应通过")

    mouth = MotionClip("talk", "说话", loop=True, frames=[_kf(0.0, mouth="closed"), _kf(1.0, mouth="open")])
    warns_m = check_loop_seam(mouth)
    assert_true(any("mouth_shape" in w for w in warns_m), "嘴型首尾不一致应告警")

    brows = MotionClip("talk", "说话", loop=True, frames=[_kf(0.0, brows="neutral"), _kf(1.0, brows="angry")])
    warns_b = check_loop_seam(brows)
    assert_true(any("brows" in w for w in warns_b), "眉毛首尾不一致应告警")

    # 两帧同时间（零跨度）：应判零间隔跳回。
    zero_span = MotionClip("walk", "行走", loop=True, frames=[_kf(0.0), _kf(0.0)])
    warns_z = check_loop_seam(zero_span)
    assert_true(any("未递增" in w for w in warns_z), "首末帧零跨度应告警")

    # 一帧 face=None、一帧为默认脸（睁眼 1.0）：兜底对齐默认值，不误报眼睛差异。
    from galgame_toolkit.rig.face import FaceMotionState

    mixed = MotionClip("idle", "待机", loop=True, frames=[_kf(0.0), _kf(1.0)])
    mixed.frames[0].face = None  # type: ignore[assignment]
    mixed.frames[1].face = FaceMotionState()
    assert_true(check_loop_seam(mixed) == [], "None 与默认脸不应误报眼睛差异")

    seam = MotionClip(
        "walk", "行走", loop=True,
        frames=[_kf(0.0, ox=1.0), _kf(1.0, ox=3.0)],
    )
    warns = check_loop_seam(seam)
    assert_true(any("offset_x" in w for w in warns), "首尾位移不一致应告警")

    static = MotionClip("idle", "待机", loop=False, frames=[_kf(0.0), _kf(1.0)])
    assert_true(check_loop_seam(static) == [], "非循环片段不做无缝校验")

    bare = MotionClip("bare", "无面部", loop=True, frames=[_kf(0.0), _kf(1.0)])
    bare.frames[0].face = None  # type: ignore[assignment]
    bare.frames[1].face = None  # type: ignore[assignment]
    assert_true(check_loop_seam(bare) == [], "空面部关键帧应容错不崩溃")


def test_procedural_backend_degrades_without_engine() -> None:
    """未对接程序化引擎时分级降级：无引擎 / 有端点无适配器 / 适配器失败 / 空结果，均不伪造出图。"""

    from galgame_toolkit.assets import GenerateRequest
    from galgame_toolkit.assets.art.procedural_generator import ProceduralGeneratorBackend

    # 1. 无适配器、无端点：引擎不可用。
    bare = ProceduralGeneratorBackend()
    assert_true(bare.ping() is False, "未对接引擎时探测应为 False")
    res = bare.generate(GenerateRequest(prompt="程序化场景"), "tests/generator_test")
    assert_true(res.success is False, "无引擎不应出图")
    assert_true(res.output_path is None, "无引擎不应返回路径")
    assert_true(res.meta["reason"] == "engine_unavailable", "原因应记为 engine_unavailable")

    # 2. 配了端点但未注入适配器：跨进程对接未接入。
    endpoint_only = ProceduralGeneratorBackend(engine_endpoint="http://127.0.0.1:8200")
    assert_true(endpoint_only.ping() is True, "配置端点后探测应视为具备对接条件")
    res = endpoint_only.generate(GenerateRequest(prompt="程序化场景"), "tests/generator_test")
    assert_true(res.success is False, "缺适配器不应出图")
    assert_true(res.meta["reason"] == "adapter_not_available", "原因应记为 adapter_not_available")

    # 3. 适配器抛错：adapter_failed。
    class _BoomAdapter:
        def render(self, request, spec):
            raise RuntimeError("engine down")

    boom = ProceduralGeneratorBackend(adapter=_BoomAdapter(), engine_kind="pixelcore")
    res = boom.generate(GenerateRequest(prompt="程序化场景"), "tests/generator_test")
    assert_true(res.success is False, "适配器失败不应出图")
    assert_true(res.meta["reason"] == "adapter_failed", "原因应记为 adapter_failed")

    # 4. 适配器返回空：empty_result。
    class _EmptyAdapter:
        def render(self, request, spec):
            return b""

    empty = ProceduralGeneratorBackend(adapter=_EmptyAdapter())
    res = empty.generate(GenerateRequest(prompt="程序化场景"), "tests/generator_test")
    assert_true(res.success is False, "空结果不应出图")
    assert_true(res.meta["reason"] == "empty_result", "原因应记为 empty_result")


def test_procedural_backend_adapter_renders_and_passes_spec() -> None:
    """注入适配器后真实落盘；帧规格与通道视图从请求 meta 透传。"""

    import tempfile
    from galgame_toolkit.assets import GenerateRequest
    from galgame_toolkit.assets.art.procedural_generator import ProceduralGeneratorBackend

    captured: dict = {}

    class _FakeAdapter:
        def render(self, request, spec):
            captured["request"] = request
            captured["spec"] = spec
            return b"\x89PNG\r\n\x1a\n-fake-bytes"

    backend = ProceduralGeneratorBackend(adapter=_FakeAdapter(), engine_kind="pixelcore")
    spec_dict = {"deliverable": "character", "views": ["front", "side"]}
    request = GenerateRequest(
        prompt="角色表",
        seed=7,
        meta={"frame_spec": spec_dict, "views": ["front", "side", "back"]},
    )

    with tempfile.TemporaryDirectory() as tmp:
        result = backend.generate(request, tmp)
        assert_true(result.success is True, "适配器成功应标记出图")
        assert_true(result.output_path is not None, "应返回落盘路径")
        assert_true(result.output_path.exists(), "PNG 应已写入磁盘")
        assert_true(result.meta["source"] == "procedural", "来源应记为 procedural")
        assert_true(result.meta["engine_kind"] == "pixelcore", "应记录引擎种类")
        assert_true(result.meta["views"] == ["front", "side", "back"], "视图应透传到 meta")

    assert_true(captured["spec"] == spec_dict, "帧规格应原样交给适配器")
    assert_true(captured["request"].meta["views"] == ["front", "side", "back"], "请求应携带视图")


def test_toolbox_generate_artwork_wires_procedural() -> None:
    """服务层应把程序化引擎参数与规格透传到后端构造。"""

    import galgame_toolkit.toolbox.service as service_module
    from galgame_toolkit.assets.art.generator import GenerateResult
    from galgame_toolkit.toolbox import generate_artwork

    captured: dict = {}

    class _FakeBackend:
        key = "procedural"

        def generate(self, request, output_dir):
            captured["request"] = request
            return GenerateResult(output_path=None, backend_key="procedural", success=False)

    original = service_module.create_generator_backend
    service_module.create_generator_backend = lambda *a, **k: (captured.update(k) or _FakeBackend())
    try:
        result = generate_artwork(
            "程序化场景",
            "tests/generator_test",
            backend_key="procedural",
            frame_spec={"deliverable": "still"},
            views=["final", "light"],
            engine_kind="pixelcore",
        )
    finally:
        service_module.create_generator_backend = original

    assert_true(captured.get("engine_kind") == "pixelcore", "引擎种类应透传到后端构造")
    assert_true(captured.get("adapter") is None, "未注入适配器时应透传 None")
    request = captured.get("request")
    assert_true(request is not None, "服务层应构造生成请求")
    assert_true(request.meta["frame_spec"] == {"deliverable": "still"}, "帧规格应进请求 meta")
    assert_true(request.meta["views"] == ["final", "light"], "视图应进请求 meta")
    assert_true(result.success is False, "占位后端应标记失败")



def test_comfy_txt2img_workflow_contains_required_nodes() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    workflow = probe.build_txt2img_workflow(
        {"prompt": "anime girl", "negative_prompt": "blurry", "width": 512, "height": 768, "seed": 1, "steps": 20, "cfg": 7.0, "sampler": "euler"}
    )
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"文生图工作流节点应齐全: {errors}")
    node_classes = {node.get("class_type") for node in workflow.values()}
    for required in {"CheckpointLoaderSimple", "CLIPTextEncode", "KSampler", "VAEDecode", "SaveImage"}:
        assert_true(required in node_classes, f"缺少 {required} 节点")


def test_generate_request_carries_reference_images() -> None:
    from galgame_toolkit.assets import GenerateRequest

    default = GenerateRequest(prompt="基础立绘")
    assert_true(default.reference_images == (), "默认不应带参考图")
    assert_true(default.image_strength == 0.7, "默认重绘强度应为 0.7")

    request = GenerateRequest(
        prompt="参考角色立绘",
        reference_images=("ref_main.png", "ref_outfit.png"),
        image_strength=0.5,
    )
    data = request.to_dict()
    assert_true(data["reference_images"] == ["ref_main.png", "ref_outfit.png"], "序列化应保留参考图路径")
    assert_true(data["image_strength"] == 0.5, "序列化应保留重绘强度")


def test_generate_request_validates_ranges_and_enum() -> None:
    from galgame_toolkit.assets import GenerateRequest

    good = GenerateRequest(prompt="立绘")
    assert_true(good.validate() == [], "默认合法请求不应报错")

    empty = GenerateRequest(prompt="   ")
    assert_true(any("提示词" in e for e in empty.validate()), "空提示词应报错")

    bad = GenerateRequest(
        prompt="非法请求",
        width=0,
        height=-4,
        steps=0,
        cfg=-1,
        image_strength=1.3,
        controlnet_strength=-0.2,
        upscale_scale=0,
        controlnet_mode="unknown",
    )
    errors = bad.validate()
    joined = " | ".join(errors)
    for token in ("width", "height", "steps", "CFG", "image_strength", "controlnet_strength", "upscale_scale", "ControlNet 模式"):
        assert_true(token in joined, f"错误应覆盖 {token}: {joined}")

    edge = GenerateRequest(prompt="边界", image_strength=0.0, controlnet_strength=1.0, hires_denoise=0.5)
    assert_true(edge.validate() == [], "0~1 边界值应合法")


def test_generate_request_pairwise_dependencies() -> None:
    from galgame_toolkit.assets import GenerateRequest

    only_name = GenerateRequest(prompt="cn", controlnet_name="line.safetensors")
    assert_true(any("控制参考图" in e for e in only_name.validate()), "只给 ControlNet 模型名应缺控制图")

    only_image = GenerateRequest(prompt="cn", controlnet_image="line.png")
    assert_true(any("模型名" in e for e in only_image.validate()), "只给 ControlNet 控制图应缺模型名")

    ipa_missing = GenerateRequest(
        prompt="ipa",
        ipadapter_refs=({"role": "char", "path": "ref.png", "weight": 0.8},),
    )
    assert_true(any("IPAdapter" in e for e in ipa_missing.validate()), "IPAdapter 参考缺模型/CLIP Vision 应报错")

    inpaint_missing = GenerateRequest(prompt="inpaint", mask_image="mask.png")
    assert_true(any("底图参考图" in e for e in inpaint_missing.validate()), "Inpaint 蒙版缺底图应报错")

    complete = GenerateRequest(
        prompt="齐全",
        controlnet_name="line.safetensors",
        controlnet_image="line.png",
        ipadapter_refs=({"role": "char", "path": "ref.png", "weight": 0.8},),
        ipadapter_model="ipa.safetensors",
        clip_vision="clip_v.safetensors",
        mask_image="mask.png",
        reference_images=("base.png",),
    )
    assert_true(complete.validate() == [], "成对依赖齐全时不应报错")


def test_generator_backend_rejects_invalid_request() -> None:
    from galgame_toolkit.assets import GenerateRequest
    from galgame_toolkit.assets.art.comfy_generator import ComfyUIGeneratorBackend

    backend = ComfyUIGeneratorBackend(base_url="http://127.0.0.1:9")
    request = GenerateRequest(prompt="", width=0, image_strength=1.3)
    result = backend.generate(request, "tests/generator_test")
    assert_true(result.success is False, "非法请求不应成功")
    assert_true(result.warnings, "失败结果应带回校验错误")
    assert_true(result.meta.get("reason") == "validation_errors", "失败原因应标记为校验错误")


def test_comfy_img2img_workflow_loads_reference_and_encodes() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "prompt": "anime girl",
        "negative_prompt": "blurry",
        "width": 512,
        "height": 768,
        "seed": 1,
        "steps": 20,
        "cfg": 7.0,
        "sampler": "euler",
        "image_strength": 0.5,
    }
    uploaded = {"filename": "ref_main.png", "subfolder": "", "type": "input"}
    workflow = probe.build_img2img_workflow(payload, uploaded)
    errors = probe.validate_img2img_workflow(workflow)
    assert_true(errors == [], f"图生图工作流节点应齐全: {errors}")

    node_classes = {node.get("class_type") for node in workflow.values()}
    for required in {"LoadImage", "VAEEncode", "KSampler", "VAEDecode", "SaveImage"}:
        assert_true(required in node_classes, f"缺少 {required} 节点")

    sampler = next(node for node in workflow.values() if node.get("class_type") == "KSampler")
    assert_true(sampler["inputs"]["denoise"] == 0.5, "KSampler 应使用请求的重绘强度")
    loader = next(node for node in workflow.values() if node.get("class_type") == "LoadImage")
    assert_true(loader["inputs"]["image"] == "ref_main.png", "LoadImage 应引用已上传参考图")


def test_nano_banana_payload_embeds_reference_images() -> None:
    import base64

    from galgame_toolkit.assets import GenerateRequest, NanoBananaGeneratorBackend

    with tempfile.TemporaryDirectory() as directory:
        ref_path = Path(directory) / "ref_main.png"
        ref_bytes = create_minimal_png()
        ref_path.write_bytes(ref_bytes)

        backend = NanoBananaGeneratorBackend(api_key="dummy")
        request = GenerateRequest(
            prompt="参考角色立绘",
            reference_images=[str(ref_path)],
            image_strength=0.6,
        )
        payload = backend._build_payload(request, [str(ref_path)])

        parts = payload["contents"][0]["parts"]
        assert_true(len(parts) == 2, "文本部分外加一张参考图")
        inline = parts[1].get("inlineData", {})
        assert_true(inline.get("mimeType", "").startswith("image/"), "参考图应带图片 mime")
        decoded = base64.b64decode(inline["data"])
        assert_true(decoded == ref_bytes, "内嵌图片字节应与参考图一致")
        config = payload["generationConfig"]
        assert_true(config["width"] == 1024 and config["height"] == 1536, "配置应透传尺寸")
        assert_true("x-goog-api-key" not in payload, "请求体不应携带凭证字段")


def test_toolbox_generate_artwork_passes_reference_images() -> None:
    import galgame_toolkit.toolbox.service as service_module
    from galgame_toolkit.assets.art.generator import GenerateResult
    from galgame_toolkit.toolbox import generate_artwork

    captured: dict = {}

    class _FakeBackend:
        key = "null"

        def generate(self, request, output_dir):
            captured["request"] = request
            return GenerateResult(output_path=None, backend_key="null", success=False)

    original = service_module.create_generator_backend
    service_module.create_generator_backend = lambda *a, **k: _FakeBackend()
    try:
        result = generate_artwork(
            "测试提示词",
            "tests/generator_test",
            backend_key="null",
            reference_images=["ref_main.png"],
            image_strength=0.6,
        )
    finally:
        service_module.create_generator_backend = original

    request = captured.get("request")
    assert_true(request is not None, "服务层应构造生成请求")
    assert_true(request.reference_images == ("ref_main.png",), "参考图应透传到请求")
    assert_true(request.image_strength == 0.6, "重绘强度应透传到请求")
    assert_true(result.success is False, "空后端生成应标记失败")


def test_generate_request_serializes_optional_nodes() -> None:
    from galgame_toolkit.assets import GenerateRequest

    request = GenerateRequest(
        prompt="带可选节点的立绘",
        lora="character.safetensors",
        lora_strength_model=0.85,
        lora_strength_clip=0.9,
        controlnet_name="controlline.safetensors",
        controlnet_image="cn_line.png",
        controlnet_strength=0.7,
        controlnet_mode="prompt",
        mask_image="mask.png",
        inpaint_grow_mask=6,
        upscale_model="upscale2x.pth",
        upscale_scale=2.5,
    )
    data = request.to_dict()
    assert_true(data["lora"] == "character.safetensors", "LoRA 名应序列化")
    assert_true(data["lora_strength_model"] == 0.85 and data["lora_strength_clip"] == 0.9, "LoRA 强度应序列化")
    assert_true(data["controlnet_name"] == "controlline.safetensors", "ControlNet 模型名应序列化")
    assert_true(data["controlnet_image"] == "cn_line.png", "ControlNet 控制图应序列化")
    assert_true(data["controlnet_strength"] == 0.7 and data["controlnet_mode"] == "prompt", "ControlNet 强度/模式应序列化")
    assert_true(data["mask_image"] == "mask.png" and data["inpaint_grow_mask"] == 6, "Inpaint 蒙版与膨胀应序列化")
    assert_true(data["upscale_model"] == "upscale2x.pth" and data["upscale_scale"] == 2.5, "放大模型与倍数应序列化")


def _nodes_of_type(workflow: dict[str, object], class_type: str) -> list[dict[str, object]]:
    return [node for node in workflow.values() if isinstance(node, dict) and node.get("class_type") == class_type]


def test_comfy_txt2img_attaches_lora() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "prompt": "anime girl",
        "lora": "character.safetensors",
        "lora_strength_model": 0.85,
        "lora_strength_clip": 0.9,
        "width": 512,
        "height": 768,
        "seed": 1,
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"文生图 + LoRA 工作流应校验通过: {errors}")

    lora = _nodes_of_type(workflow, "LoraLoader")
    assert_true(len(lora) == 1, "应接入一个 LoraLoader 节点")
    assert_true(lora[0]["inputs"]["lora_name"] == "character.safetensors", "LoRA 名应透传")
    assert_true(lora[0]["inputs"]["strength_model"] == 0.85, "LoRA model 强度应透传")
    assert_true(lora[0]["inputs"]["strength_clip"] == 0.9, "LoRA clip 强度应透传")

    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["model"] == ["8", 0], "KSampler 模型应接 LoraLoader 输出")


def test_comfy_workflow_attaches_controlnet() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "prompt": "line art girl",
        "controlnet_name": "controlline.safetensors",
        "controlnet_strength": 0.7,
        "controlnet_mode": "prompt",
        "controlnet_image_uploaded": {"filename": "cn_line.png", "subfolder": "", "type": "input"},
        "width": 512,
        "height": 768,
        "seed": 1,
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"文生图 + ControlNet 工作流应校验通过: {errors}")

    loader = _nodes_of_type(workflow, "LoadControlNetModel")
    assert_true(len(loader) == 1, "应接入 LoadControlNetModel 节点")
    apply = _nodes_of_type(workflow, "ControlNetApplyAdvanced")
    assert_true(len(apply) == 1, "应接入 ControlNetApplyAdvanced 节点")
    assert_true(apply[0]["inputs"]["control_net"] == ["9", 0], "ControlNet 条件应接模型输出")
    assert_true(apply[0]["inputs"]["strength"] == 0.7, "ControlNet 强度应透传")
    assert_true(apply[0]["inputs"]["control_mode"] == "prompt", "ControlNet 模式应透传")

    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["positive"] == ["10", 0], "正向条件应接 ControlNet 输出")
    assert_true(sampler["inputs"]["negative"] == ["10", 1], "负向条件应接 ControlNet 输出")


def test_comfy_controlnet_without_image_falls_back_to_plain() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "prompt": "line art girl",
        "controlnet_name": "controlline.safetensors",
        "width": 512,
        "height": 768,
        "seed": 1,
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], "缺控制图的文生图工作流仍应校验通过: " + str(errors))

    assert_true(_nodes_of_type(workflow, "LoadControlNetModel") == [], "缺控制图时不应接 ControlNet 模型节点")
    assert_true(_nodes_of_type(workflow, "ControlNetApplyAdvanced") == [], "缺控制图时不应接 ControlNet 条件节点")
    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["positive"] == ["2", 0], "正向条件应接回文本编码输出")
    assert_true(sampler["inputs"]["negative"] == ["3", 1], "负向条件应接回文本编码输出")


def test_comfy_img2img_inpaint_uses_mask_encoder() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {"prompt": "repaint face", "inpaint_grow_mask": 6, "image_strength": 0.6}
    uploaded = {"filename": "ref.png", "subfolder": "", "type": "input"}
    uploaded_mask = {"filename": "mask.png", "subfolder": "", "type": "input"}
    workflow = probe.build_img2img_workflow(payload, uploaded, uploaded_mask=uploaded_mask)
    errors = probe.validate_img2img_workflow(workflow)
    assert_true(errors == [], f"Inpaint 工作流应校验通过: {errors}")

    encoders = _nodes_of_type(workflow, "VAEEncodeForInpaint")
    assert_true(len(encoders) == 1, "Inpaint 应使用 VAEEncodeForInpaint 编码节点")
    assert_true(encoders[0]["inputs"]["grow_mask_by"] == 6, "蒙版膨胀像素应透传")
    assert_true(encoders[0]["inputs"]["mask"] == ["14", 1], "蒙版应接 mask LoadImage 输出")
    assert_true(_nodes_of_type(workflow, "VAEEncode") == [], "Inpaint 分支不应再接普通 VAEEncode")


def test_comfy_workflow_attaches_upscale() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "prompt": "upscaled girl",
        "upscale_model": "upscale2x.pth",
        "upscale_scale": 2.5,
        "width": 512,
        "height": 768,
        "seed": 1,
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"文生图 + Upscale 工作流应校验通过: {errors}")

    loader = _nodes_of_type(workflow, "UpscaleModelLoader")
    assert_true(len(loader) == 1, "应接入 UpscaleModelLoader 节点")
    upscale = _nodes_of_type(workflow, "ImageUpscaleWithModel")
    assert_true(len(upscale) == 1, "应接入 ImageUpscaleWithModel 节点")
    assert_true(upscale[0]["inputs"]["upscale_model"] == ["12", 0], "放大节点应接放大模型输出")
    assert_true(upscale[0]["inputs"]["upscale_by"] == 2.5, "放大倍数应透传")

    save = _nodes_of_type(workflow, "SaveImage")[0]
    assert_true(save["inputs"]["images"] == ["13", 0], "SaveImage 应接放大后输出")


def test_comfy_txt2img_attaches_ipadapter() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    refs = [
        {"role": "char", "path": "char.png"},
        {"role": "outfit", "path": "outfit.png"},
        {"role": "style", "path": "style.png"},
    ]
    uploaded = [
        {"filename": "char.png", "subfolder": "", "type": "input"},
        {"filename": "outfit.png", "subfolder": "", "type": "input"},
        {"filename": "style.png", "subfolder": "", "type": "input"},
    ]
    payload = {"prompt": "x", "ipadapter_refs": refs, "ipadapter_uploaded": uploaded, "seed": 1}
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"IPAdapter 工作流应校验通过: {errors}")

    loaders = _nodes_of_type(workflow, "IPAdapterModelLoader")
    visions = _nodes_of_type(workflow, "CLIPVisionLoader")
    advs = _nodes_of_type(workflow, "IPAdapterAdvanced")
    assert_true(len(loaders) == 1 and len(visions) == 1, "应接入 IPAdapter 模型与 CLIP Vision 加载节点")
    assert_true(len(advs) == 3, "三路参考应各接一个 IPAdapterAdvanced")

    # 串联：后一路 model 指向前一路 Advanced 输出；末路进 KSampler
    assert_true(advs[1]["inputs"]["model"] == ["20", 0], "服装路应接角色路 Advanced 输出")
    assert_true(advs[2]["inputs"]["model"] == ["22", 0], "质感路应接服装路 Advanced 输出")
    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["model"] == ["24", 0], "采样器应接末路 IPAdapter 输出")

    # 默认权重/类型补全：角色 0.60 linear / 服装 0.45 linear / 质感 0.30 style transfer
    assert_true(advs[0]["inputs"]["weight"] == 0.60 and advs[0]["inputs"]["weight_type"] == "linear", "角色路默认权重/类型")
    assert_true(advs[1]["inputs"]["weight"] == 0.45, "服装路默认权重")
    assert_true(advs[2]["inputs"]["weight"] == 0.30 and advs[2]["inputs"]["weight_type"] == "style transfer", "质感路默认权重/类型")


def test_comfy_workflow_uses_optional_vae() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)

    plain = probe.build_txt2img_workflow({"prompt": "x", "seed": 1})
    plain_dec = _nodes_of_type(plain, "VAEDecode")[0]
    assert_true(plain_dec["inputs"]["vae"] == ["1", 2], "缺省应取 checkpoint 自带 VAE")

    paid = probe.build_txt2img_workflow({"prompt": "x", "vae_name": "sdxl_vae.safetensors", "seed": 1})
    vae_loaders = _nodes_of_type(paid, "VAELoader")
    assert_true(len(vae_loaders) == 1, "指定 vae_name 时应接入 VAELoader")
    paid_dec = _nodes_of_type(paid, "VAEDecode")[0]
    assert_true(paid_dec["inputs"]["vae"] == ["16", 0], "VAEDecode 应接独立 VAE 输出")


def test_comfy_workflow_hires_second_sampling() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)

    plain = probe.build_txt2img_workflow({"prompt": "x", "seed": 1})
    assert_true(len(_nodes_of_type(plain, "KSampler")) == 1, "未开 Hires 应只有一段采样")

    hires = probe.build_txt2img_workflow({
        "prompt": "x", "seed": 1, "hires_enabled": True,
        "hires_steps": 18, "hires_denoise": 0.45, "hires_scale_by": 1.5,
    })
    samplers = _nodes_of_type(hires, "KSampler")
    assert_true(len(samplers) == 2, "Hires 应接两段采样器")
    upscale = _nodes_of_type(hires, "LatentUpscaleBy")
    assert_true(len(upscale) == 1, "Hires 应接潜空间放大节点")
    second = samplers[1]
    assert_true(second["inputs"]["steps"] == 18 and second["inputs"]["denoise"] == 0.45, "二段步数/重绘强度透传")
    dec = _nodes_of_type(hires, "VAEDecode")[0]
    assert_true(dec["inputs"]["samples"] == ["31", 0], "VAEDecode 应接二段采样输出")


def test_comfy_img2img_attaches_ipadapter_vae_hires() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "prompt": "anime girl", "negative_prompt": "blurry",
        "width": 512, "height": 768, "seed": 1, "steps": 20, "cfg": 7.0,
        "sampler": "euler", "image_strength": 0.5,
        "vae_name": "sdxl_vae.safetensors",
        "ipadapter_refs": [{"role": "char", "path": "c.png", "weight": 0.6, "end_at": 0.45}],
        "ipadapter_uploaded": [{"filename": "c.png", "subfolder": "", "type": "input"}],
        "hires_enabled": True, "hires_steps": 15, "hires_denoise": 0.45, "hires_scale_by": 1.5,
    }
    uploaded = {"filename": "ref_main.png", "subfolder": "", "type": "input"}
    workflow = probe.build_img2img_workflow(payload, uploaded)
    errors = probe.validate_img2img_workflow(workflow)
    assert_true(errors == [], f"图生图工作流节点应齐全: {errors}")

    assert_true(len(_nodes_of_type(workflow, "VAELoader")) == 1, "图生图应接入独立 VAE")
    assert_true(len(_nodes_of_type(workflow, "IPAdapterAdvanced")) == 1, "图生图应串联 IPAdapter")
    assert_true(len(_nodes_of_type(workflow, "LatentUpscaleBy")) == 1, "图生图应接 Hires 放大段")
    samplers = _nodes_of_type(workflow, "KSampler")
    assert_true(len(samplers) == 2, f"Hires 应有两段采样, 实际 {len(samplers)}")
    dec = _nodes_of_type(workflow, "VAEDecode")[0]
    assert_true(dec["inputs"]["vae"] == ["16", 0], "图生图 VAE 解码应引用独立 VAE")
    assert_true(dec["inputs"]["samples"] == ["31", 0], "图生图 VAEDecode 应接二段采样输出")


def test_comfy_txt2img_attaches_animatediff() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)

    static = probe.build_txt2img_workflow({"prompt": "x", "seed": 1})
    assert_true(_nodes_of_type(static, "ADE_AnimateDiffLoaderGen1") == [], "静态图不应挂运动模块")
    static_latent = _nodes_of_type(static, "EmptyLatentImage")[0]
    assert_true(static_latent["inputs"]["batch_size"] == 1, "静态图 batch_size 应为 1")

    ad = probe.build_txt2img_workflow({
        "prompt": "x", "seed": 1,
        "animatediff_model": "v3_sd15_mm.ckpt", "frame_count": 16,
    })
    loaders = _nodes_of_type(ad, "ADE_AnimateDiffLoaderGen1")
    assert_true(len(loaders) == 1, "启用 AnimateDiff 应接运动模块加载器")
    loader = loaders[0]
    assert_true(loader["inputs"]["model_name"] == "v3_sd15_mm.ckpt", "运动模块文件名透传")
    assert_true(loader["inputs"]["beta_schedule"] == "autoselect", "beta 调度缺省 autoselect")
    latent = _nodes_of_type(ad, "EmptyLatentImage")[0]
    assert_true(latent["inputs"]["batch_size"] == 16, "动画帧数应作为空潜空间 batch_size")
    sampler = _nodes_of_type(ad, "KSampler")[0]
    assert_true(sampler["inputs"]["model"] == ["40", 0], "采样器应接运动模块输出")


def test_comfy_img2img_attaches_animatediff() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "prompt": "x", "seed": 1, "image_strength": 0.6,
        "animatediff_model": "mm_sdxl_v10_beta.ckpt", "frame_count": 16,
    }
    uploaded = {"filename": "ref.png", "subfolder": "", "type": "input"}
    workflow = probe.build_img2img_workflow(payload, uploaded)
    errors = probe.validate_img2img_workflow(workflow)
    assert_true(errors == [], f"图生图动画工作流应齐全: {errors}")
    loaders = _nodes_of_type(workflow, "ADE_AnimateDiffLoaderGen1")
    assert_true(len(loaders) == 1, "图生图应接运动模块加载器")
    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["model"] == ["40", 0], "采样器应接运动模块输出")


def test_generate_request_validates_animatediff_frames() -> None:
    from galgame_toolkit.assets import GenerateRequest

    bad = GenerateRequest(prompt="立绘", animatediff_model="v3_sd15_mm.ckpt", frame_count=8)
    joined = " | ".join(bad.validate())
    assert_true("AnimateDiff 帧数" in joined, "运动模块帧数不足应报错")

    good = GenerateRequest(prompt="立绘", animatediff_model="v3_sd15_mm.ckpt", frame_count=16)
    assert_true(good.validate() == [], "16 帧运动模块请求应合法")

    static = GenerateRequest(prompt="立绘", frame_count=4)
    assert_true(static.validate() == [], "未挂运动模块时帧数不作动画校验")


def test_comfy_flux_txt2img_native_chain() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "model_family": "flux", "prompt": "anime girl", "seed": 1,
        "unet_name": "flux1-dev-fp8.safetensors",
        "clip_name1": "clip_l.safetensors",
        "clip_name2": "t5xxl_fp8_e4m3fn.safetensors",
        "vae_name": "ae.safetensors", "flux_guidance": 3.5,
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"FLUX 工作流应齐全: {errors}")

    classes = {node.get("class_type") for node in workflow.values()}
    for required in {"UNETLoader", "DualCLIPLoader", "CLIPTextEncodeFlux", "EmptyFlux2LatentImage", "KSampler", "VAEDecode", "SaveImage"}:
        assert_true(required in classes, f"FLUX 缺少 {required}")
    assert_true("CheckpointLoaderSimple" not in classes, "FLUX 不应接单文件 checkpoint 加载器")

    clip = _nodes_of_type(workflow, "DualCLIPLoader")[0]
    assert_true(clip["inputs"]["type"] == "flux", "双 CLIP 类型应为 flux")
    assert_true(clip["inputs"]["clip_name1"] == "clip_l.safetensors", "CLIP1 透传")
    assert_true(clip["inputs"]["clip_name2"] == "t5xxl_fp8_e4m3fn.safetensors", "CLIP2 透传")

    encoder = _nodes_of_type(workflow, "CLIPTextEncodeFlux")[0]
    assert_true(encoder["inputs"]["guidance"] == 3.5, "guidance 透传")
    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["cfg"] == 1.0, "FLUX 采样 CFG 固定 1.0")
    assert_true(sampler["inputs"]["model"] == ["50", 0], "采样器接 UNet 输出")
    assert_true(sampler["inputs"]["positive"] == ["52", 0], "正向接 Flux 编码输出")
    dec = _nodes_of_type(workflow, "VAEDecode")[0]
    assert_true(dec["inputs"]["vae"] == ["16", 0], "FLUX 解码接独立 VAE")


def test_comfy_flux_txt2img_gguf_chain() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "model_family": "flux", "flux_gguf": True, "prompt": "x", "seed": 1,
        "unet_name": "flux1-dev-Q4_K_S.gguf",
        "clip_name1": "clip_l.safetensors",
        "clip_name2": "t5xxl_fp8_e4m3fn.safetensors",
        "vae_name": "ae.safetensors",
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"GGUF FLUX 工作流应齐全: {errors}")

    unet = _nodes_of_type(workflow, "UnetLoaderGGUF")
    clip = _nodes_of_type(workflow, "DualCLIPLoaderGGUF")
    assert_true(len(unet) == 1 and len(clip) == 1, "GGUF 链路应接 GGUF 加载器")
    assert_true("UNETLoader" not in {n.get("class_type") for n in workflow.values()}, "GGUF 不应接原生 UNETLoader")


def test_generate_request_validates_flux_group() -> None:
    from galgame_toolkit.assets import GenerateRequest

    missing = GenerateRequest(prompt="立绘", model_family="flux")
    joined = " | ".join(missing.validate())
    for token in ("unet_name", "clip_name1", "clip_name2", "VAE"):
        assert_true(token in joined, f"FLUX 缺 {token} 应报错: {joined}")

    bad_family = GenerateRequest(prompt="立绘", model_family="pony")
    assert_true(any("模型族" in e for e in bad_family.validate()), "非法模型族应报错")

    bad_guidance = GenerateRequest(
        prompt="立绘", model_family="flux", unet_name="u", clip_name1="c1", clip_name2="c2",
        vae_name="ae.safetensors", flux_guidance=150.0,
    )
    assert_true(any("guidance" in e for e in bad_guidance.validate()), "guidance 越界应报错")

    good = GenerateRequest(
        prompt="立绘", model_family="flux", unet_name="u", clip_name1="c1", clip_name2="c2",
        vae_name="ae.safetensors",
    )
    assert_true(good.validate() == [], "完整 FLUX 请求应合法")


def test_comfy_flux_txt2img_lora_and_hires() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "model_family": "flux", "prompt": "anime girl", "seed": 1,
        "unet_name": "flux1-dev-fp8.safetensors",
        "clip_name1": "clip_l.safetensors",
        "clip_name2": "t5xxl_fp8_e4m3fn.safetensors",
        "vae_name": "ae.safetensors",
        "lora": "anime.safetensors", "lora_strength_model": 0.8, "lora_strength_clip": 0.8,
        "hires_enabled": True, "hires_steps": 15, "hires_denoise": 0.5, "hires_scale_by": 1.5,
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"FLUX LoRA/Hires 工作流应齐全: {errors}")

    lora = _nodes_of_type(workflow, "LoraLoader")
    assert_true(len(lora) == 1, "FLUX 应挂 LoRA")
    assert_true(lora[0]["inputs"]["lora_name"] == "anime.safetensors", "LoRA 名透传")
    assert_true(lora[0]["inputs"]["strength_model"] == 0.8, "model 强度透传")
    samplers = _nodes_of_type(workflow, "KSampler")
    assert_true(len(samplers) == 2, "开 Hires 应有两段采样")
    assert_true(samplers[0]["inputs"]["model"] == ["41", 0], "一段采样接 LoRA 后 MODEL")
    assert_true(len(_nodes_of_type(workflow, "LatentUpscaleBy")) == 1, "Hires 应接潜空间放大")
    dec = _nodes_of_type(workflow, "VAEDecode")[0]
    assert_true(dec["inputs"]["samples"] == ["31", 0], "解码接二段采样输出")


def test_comfy_flux_img2img_chain() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "model_family": "flux", "prompt": "keep pose", "seed": 2, "image_strength": 0.6,
        "unet_name": "flux1-dev-fp8.safetensors",
        "clip_name1": "clip_l.safetensors",
        "clip_name2": "t5xxl_fp8_e4m3fn.safetensors",
        "vae_name": "ae.safetensors",
    }
    uploaded = {"filename": "ref.png", "subfolder": "", "type": "input"}
    workflow = probe.build_img2img_workflow(payload, uploaded)
    errors = probe.validate_img2img_workflow(workflow)
    assert_true(errors == [], f"FLUX 图生图应校验通过: {errors}")

    assert_true(len(_nodes_of_type(workflow, "LoadImage")) == 1, "应接参考图加载")
    assert_true(len(_nodes_of_type(workflow, "VAEEncode")) == 1, "应整图编码")
    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["cfg"] == 1.0, "FLUX 图生图 CFG 固定 1.0")
    assert_true(sampler["inputs"]["denoise"] == 0.6, "denoise 透传")
    assert_true(sampler["inputs"]["latent_image"] == ["5", 0], "潜空间接 VAEEncode 输出")


def test_comfy_diffusers_txt2img_chain() -> None:
    from galgame_toolkit.assets import ComfyUIProbe

    probe = ComfyUIProbe(timeout=1.0)
    payload = {
        "model_family": "diffusers", "prompt": "anime girl", "seed": 3,
        "diffusers_path": "nova3dcg_v40",
    }
    workflow = probe.build_txt2img_workflow(payload)
    errors = probe.validate_txt2img_workflow(workflow)
    assert_true(errors == [], f"diffusers 工作流应齐全: {errors}")

    classes = {node.get("class_type") for node in workflow.values()}
    for required in {"DiffusersLoader", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"}:
        assert_true(required in classes, f"diffusers 缺少 {required}")
    for excluded in {"CheckpointLoaderSimple", "UNETLoader", "DualCLIPLoader", "VAELoader"}:
        assert_true(excluded not in classes, f"diffusers 不应接 {excluded}")

    loader = _nodes_of_type(workflow, "DiffusersLoader")[0]
    assert_true(loader["inputs"]["model_path"] == "nova3dcg_v40", "目录路径透传")
    sampler = _nodes_of_type(workflow, "KSampler")[0]
    assert_true(sampler["inputs"]["model"] == ["50", 0], "MODEL 接 DiffusersLoader 槽位 0")
    dec = _nodes_of_type(workflow, "VAEDecode")[0]
    assert_true(dec["inputs"]["vae"] == ["50", 2], "VAE 接 DiffusersLoader 槽位 2")
    enc = _nodes_of_type(workflow, "CLIPTextEncode")[0]
    assert_true(enc["inputs"]["clip"] == ["50", 1], "CLIP 接 DiffusersLoader 槽位 1")


def test_generate_request_validates_diffusers_group() -> None:
    from galgame_toolkit.assets import GenerateRequest

    missing = GenerateRequest(prompt="立绘", model_family="diffusers")
    joined = " | ".join(missing.validate())
    assert_true("diffusers_path" in joined, f"diffusers 缺目录应报错: {joined}")

    good = GenerateRequest(
        prompt="立绘", model_family="diffusers", diffusers_path="nova3dcg_v40",
    )
    assert_true(good.validate() == [], "完整 diffusers 请求应合法")
    assert_true(good.to_dict()["diffusers_path"] == "nova3dcg_v40", "序列化透传 diffusers_path")


def test_generate_request_serializes_ipadapter_and_hires() -> None:
    from galgame_toolkit.assets import GenerateRequest

    refs = ({"role": "char", "path": "c.png", "weight": 0.7},)
    request = GenerateRequest(
        prompt="x",
        vae_name="sdxl_vae.safetensors",
        ipadapter_refs=refs,
        ipadapter_model="ip-adapter_sdxl_vit-h.safetensors",
        clip_vision="clip_vision_h.safetensors",
        hires_enabled=True,
        hires_steps=18,
        hires_denoise=0.45,
        hires_scale_by=1.5,
    )
    data = request.to_dict()
    assert_true(data["vae_name"] == "sdxl_vae.safetensors", "序列化保留独立 VAE")
    assert_true(data["ipadapter_refs"][0]["weight"] == 0.7, "序列化保留 IPAdapter 权重")
    assert_true(data["ipadapter_model"] == "ip-adapter_sdxl_vit-h.safetensors", "序列化保留 IPAdapter 模型")
    assert_true(data["clip_vision"] == "clip_vision_h.safetensors", "序列化保留 CLIP Vision")
    assert_true(data["hires_enabled"] and data["hires_steps"] == 18 and data["hires_denoise"] == 0.45, "序列化保留 Hires 参数")


def test_pixelize_parameter_matrix() -> None:
    """palette 传/不传 × white_bg 开/关 四组合，覆盖无量化主路径（P0 回归）。"""
    if skip_if_missing_image(__name__):
        return
    from PIL import Image
    import numpy as np
    from galgame_toolkit.assets.art import hex_to_rgb, pixelize_image

    with tempfile.TemporaryDirectory() as directory:
        src = Path(directory) / "src.png"
        arr = np.zeros((20, 20, 4), dtype=np.uint8)
        arr[:, :10, :3] = (30, 60, 40)
        arr[:, :10, 3] = 255
        arr[:, 10:, :3] = (255, 255, 255)
        arr[:, 10:, 3] = 255
        Image.fromarray(arr, "RGBA").save(src)

        palette = ["#1E241E", "#3E5A3A", "#FFFFFF"]
        palette_rgb = {tuple(hex_to_rgb(h)) for h in palette}
        combos = [
            (False, False),  # 无色板、不抠白底
            (False, True),   # 无色板、抠白底
            (True, False),   # 有色板、不抠白底
            (True, True),    # 有色板、抠白底
        ]
        for use_palette, white_bg in combos:
            dst = Path(directory) / f"out_{int(use_palette)}_{int(white_bg)}.png"
            result = pixelize_image(
                src,
                dst,
                size=8,
                white_bg=white_bg,
                palette=palette if use_palette else None,
            )
            tag = f"palette={use_palette}, white_bg={white_bg}"
            assert_true(result.output_path is not None, f"{tag} 应落盘输出")
            out = np.asarray(Image.open(dst).convert("RGBA"))
            assert_true(out.dtype == np.uint8, f"{tag} 输出应为 uint8（不能是 float32）")
            assert_true(out.shape[:2] == (8, 8), f"{tag} 应缩放到 8x8")

            if use_palette:
                unmatched = [
                    tuple(px)
                    for px in out[:, :, :3].reshape(-1, 3)
                    if tuple(px) not in palette_rgb
                ]
                assert_true(not unmatched, f"{tag} 量化后应落在色板内, 离板: {unmatched[:3]}")
            if white_bg:
                right_alpha = out[:, 4:, 3]
                assert_true(right_alpha.max() < 200, f"{tag} 纯白背景应渐隐成透明")


def test_pixelize_rejects_out_of_range_params() -> None:
    if skip_if_missing_image(__name__):
        return
    from PIL import Image
    from galgame_toolkit.assets.art.pixelize import pixelize_array

    img = Image.new("RGBA", (16, 16), (255, 255, 255, 255))
    for kwargs in ({"size": 0}, {"size": 8, "crop_bottom": 1.2}, {"size": 8, "threshold": 300}):
        try:
            pixelize_array(img, **kwargs)
            raised = False
        except ValueError:
            raised = True
        assert_true(raised, f"越界参数应报错: {kwargs}")


def test_pixelize_missing_source_fails_plainly() -> None:
    if skip_if_missing_image(__name__):
        return
    from galgame_toolkit.assets.art import pixelize_image

    result = pixelize_image(Path("no-such-src.png"), Path("no-such-dst.png"), size=8)
    assert_true(result.output_path is None, "源图缺失不应产出文件")
    assert_true(not result.meta.get("pixel_processed"), "应标记未处理")
    assert_true(bool(result.warnings), "应给出缺失警告")


def test_assess_image_quality_runs_offline_checks() -> None:
    if skip_if_missing_image(__name__):
        return
    from PIL import Image
    import numpy as np
    from galgame_toolkit.toolbox.service import assess_image_quality

    with tempfile.TemporaryDirectory() as directory:
        src = Path(directory) / "img.png"
        arr = np.zeros((24, 24, 4), dtype=np.uint8)
        arr[:, :, :3] = (40, 90, 60)
        arr[:, :, 3] = 255
        arr[8:16, 8:16, :3] = (180, 60, 50)
        Image.fromarray(arr, "RGBA").save(src)

        report = assess_image_quality(src)
        names = [check.item for check in report.checks]
        assert_true("孤立像素" in names, "应跑孤立像素占比检查")
        assert_true("调色板色数" in names, "应跑调色板色数预算检查")
        payload = report.to_dict()
        assert_true("passed" in payload and "failures" in payload, "应返回结构化 QA 报告")


def test_assess_image_quality_missing_file_plain() -> None:
    from galgame_toolkit.toolbox.service import assess_image_quality

    report = assess_image_quality(Path("no-such.png"))
    assert_true(not report.passed, "缺素材应判未通过")
    assert_true(any("不存在" in check.detail for check in report.checks), "应给出缺失说明")


def test_toolbox_generate_artwork_passes_optional_nodes() -> None:
    import galgame_toolkit.toolbox.service as service_module
    from galgame_toolkit.assets.art.generator import GenerateResult
    from galgame_toolkit.toolbox import generate_artwork

    captured: dict = {}

    class _FakeBackend:
        key = "null"

        def generate(self, request, output_dir):
            captured["request"] = request
            return GenerateResult(output_path=None, backend_key="null", success=False)

    original = service_module.create_generator_backend
    service_module.create_generator_backend = lambda *a, **k: _FakeBackend()
    try:
        generate_artwork(
            "测试提示词",
            "tests/generator_test",
            backend_key="null",
            lora="character.safetensors",
            lora_strength_model=0.85,
            lora_strength_clip=0.9,
            controlnet_name="controlline.safetensors",
            controlnet_image="cn_line.png",
            controlnet_strength=0.7,
            controlnet_mode="prompt",
            mask_image="mask.png",
            inpaint_grow_mask=6,
            upscale_model="upscale2x.pth",
            upscale_scale=2.5,
            vae_name="sdxl_vae.safetensors",
            ipadapter_refs=[{"role": "char", "path": "char.png"}],
            ipadapter_model="ip-adapter_sdxl_vit-h.safetensors",
            clip_vision="clip_vision_h.safetensors",
            hires_enabled=True,
            hires_steps=18,
            hires_denoise=0.45,
            hires_scale_by=1.5,
            hires_method="nearest-exact",
        )
    finally:
        service_module.create_generator_backend = original

    request = captured.get("request")
    assert_true(request is not None, "服务层应构造生成请求")
    assert_true(request.lora == "character.safetensors", "LoRA 应透传")
    assert_true(request.lora_strength_model == 0.85 and request.lora_strength_clip == 0.9, "LoRA 强度应透传")
    assert_true(request.controlnet_name == "controlline.safetensors", "ControlNet 模型应透传")
    assert_true(request.controlnet_image == "cn_line.png", "ControlNet 控制图应透传")
    assert_true(request.controlnet_strength == 0.7 and request.controlnet_mode == "prompt", "ControlNet 强度/模式应透传")
    assert_true(request.mask_image == "mask.png" and request.inpaint_grow_mask == 6, "Inpaint 蒙版应透传")
    assert_true(request.upscale_model == "upscale2x.pth" and request.upscale_scale == 2.5, "放大模型/倍数应透传")
    assert_true(request.vae_name == "sdxl_vae.safetensors", "独立 VAE 应透传")
    assert_true(request.ipadapter_refs == ({"role": "char", "path": "char.png"},), "IPAdapter 参考应透传")
    assert_true(request.ipadapter_model == "ip-adapter_sdxl_vit-h.safetensors", "IPAdapter 模型应透传")
    assert_true(request.clip_vision == "clip_vision_h.safetensors", "CLIP Vision 应透传")
    assert_true(request.hires_enabled and request.hires_steps == 18 and request.hires_denoise == 0.45, "Hires 参数应透传")


def test_toolbox_generate_artwork_null_backend() -> None:
    from galgame_toolkit.toolbox import generate_artwork

    result = generate_artwork(
        "测试提示词",
        "tests/generator_test",
        backend_key="null",
    )
    assert_true(result.success is False, "空后端生成应标记失败")
    assert_true(result.backend_key == "null", "后端标识应为 null")


def test_nano_banana_backend_missing_credentials_degrades() -> None:
    from galgame_toolkit.assets import GenerateRequest, NanoBananaGeneratorBackend

    backend = NanoBananaGeneratorBackend(api_key="")
    assert_true(backend.ping() is False, "未配置凭证时后端应标记不可用")

    with tempfile.TemporaryDirectory() as directory:
        result = backend.generate(GenerateRequest(prompt="测试立绘"), directory)
        assert_true(result.success is False, "缺凭证不应伪造出图")
        assert_true(result.output_path is None, "缺凭证不应返回图片路径")
        assert_true(result.meta.get("pixel_generated") is False, "结果应记录未生成像素")
        assert_true(any("凭证" in warning for warning in result.warnings), "警告应说明缺凭证")
        pngs = list(Path(directory).glob("*.png"))
        assert_true(pngs == [], "缺凭证时不应落盘占位 PNG")


def test_nano_banana_profile_reports_source_and_contract() -> None:
    from galgame_toolkit.assets import get_nano_banana_profile

    profile = get_nano_banana_profile().to_dict()
    assert_true(profile["generator_backend"] == "nano_banana", "画像应绑定 nano_banana 后端")
    assert_true(profile["source_type"] == "remote_api", "应归类为在线 API 途径")
    assert_true(profile["download_url"], "应给出官方接入文档来源")
    assert_true(profile["risks"], "应列出外传/授权/未实测风险")
    assert_true("output_dir" in profile["notes"] or "落盘" in profile["notes"], "画像应说明产物落盘契约")


def test_toolbox_generator_backend_registry_and_catalog() -> None:
    from galgame_toolkit.toolbox import (
        create_generator_backend,
        generator_backend_summary,
        get_tool,
    )

    backend = create_generator_backend("nano_banana")
    assert_true(backend.key == "nano_banana", "工厂应创建 nano_banana 后端")

    summary = generator_backend_summary()
    remote = {item["backend_key"] for item in summary.get("remote_api", [])}
    assert_true("nano_banana" in remote, "在线途径应列出 nano_banana")

    entry = get_tool("assets.nano_banana")
    assert_true(entry is not None and entry.shared_pipeline == "asset-pipeline", "Nano Banana 工具应归属素材流水线")
    assert_true("backend_key='nano_banana'" in entry.python_call, "调用应选择 nano_banana 后端")

    list_entry = get_tool("assets.generator_backends")
    assert_true(list_entry is not None and list_entry.python_call.startswith("generator_backend_summary"), "应登记绘图后端清单工具")


def test_typewriter_controller_advances_and_completes() -> None:
    controller = TypewriterController(type_speed=0.01)
    controller.show("雨夜旧书店")
    controller.advance(2)
    assert_true(controller.visible_text() == "雨夜", "打字机应按索引显示部分台词")
    controller.complete()
    assert_true(controller.state.complete, "完整显示后状态应标记完成")
    assert_true(controller.visible_text() == "雨夜旧书店", "完整显示后应返回全文")


def test_backend_profiles_list_popular_and_fallback_options() -> None:
    profiles = list_backend_profiles()
    keys = {profile.backend_key for profile in profiles}
    assert_true("static_sprite" in keys, "静态差分后端应在适配表")
    assert_true("live2d_py" in keys, "Live2D 后端应在适配表")
    assert_true("spine" in keys, "Spine 后端应在适配表")
    assert_true("ruic_avatar" in keys, "RuiC 适配项应在适配表")
    summary = backend_selection_summary()
    assert_true("热门 2D 可动" in summary, "热门类别应被汇总")
    fallback = get_render_backend("frame_sequence")
    assert_true(fallback is not None and fallback.category == "补充帧动画", "补充帧动画应可查询")


def test_engine_snapshot_restores_state_and_settings() -> None:
    script = load_script(Path(__file__).parent.parent / "examples" / "scripts" / "prologue.json")
    engine = GalGameEngine(script)
    engine.start("prologue_01")
    engine.settings.text_speed = 0.12
    snapshot = engine.snapshot()

    restored = GalGameEngine(script)
    restored.restore(snapshot)

    assert_true(restored.state.current_node == "prologue_01", "快照应还原当前节点")
    assert_true(restored.settings.text_speed == 0.12, "快照应还原设置")
    assert_true(restored.typewriter.state.index == 0, "快照还原后打字机应回到未展开状态")
    assert_true(len(restored.state.history) == 1, "快照应还原历史记录")


def test_script_overview_lists_endings_variables_and_references() -> None:
    script = load_script(Path(__file__).parent.parent / "examples" / "scripts" / "prologue.json")
    overview = ScriptOverviewBuilder().build(script, start_node="prologue_01")

    assert_true(overview.total_nodes == len(script.nodes), "概览节点数应与脚本一致")
    assert_true(any(node_id == "prologue_04" for node_id in overview.end_nodes), "结局节点应进入概览")
    assert_true("player_name" in overview.variables_used, "模板变量应被识别")
    assert_true(any(item["character_id"] == "luna" for item in overview.referenced_characters), "角色引用应被汇总")
    assert_true("school_gate" in overview.referenced_backgrounds, "背景引用应被汇总")
    assert_true("memory_bridge" in overview.referenced_cg, "CG 引用应被汇总")


def test_tool_catalog_groups_shared_pipelines_and_cli_mapping() -> None:
    catalog = tool_catalog()
    assert_true("story" in catalog["groups"], "剧情工具组应在目录中")
    assert_true("assets" in catalog["groups"], "素材工具组应在目录中")
    assert_true("rig" in catalog["groups"], "绑定工具组应在目录中")
    assert_true("render" in catalog["groups"], "渲染工具组应在目录中")

    story_tools = catalog["shared_pipelines"]["script-pipeline"]
    assert_true("story.validate" in story_tools, "校验应属于同一脚本流水线")
    assert_true("story.overview" in story_tools, "概览应复用同一脚本对象")
    assert_true("resources" in catalog["cli_map"], "resources 命令应映射到脚本资源工具")

    entry = get_tool("story.analyze")
    assert_true(entry is not None and entry.shared_pipeline == "script-pipeline", "分析工具应归属脚本流水线")
    assert_true(shared_pipeline("rig.validate") == "rig-pipeline", "绑定校验应归属绑定流水线")

    gen_entry = get_tool("assets.generate")
    assert_true(gen_entry is not None and gen_entry.cli_command == "generate", "生图工具应映射 generate 命令")
    probe_entry = get_tool("assets.comfy_generator_probe")
    assert_true(probe_entry is not None and probe_entry.cli_command == "comfy-gen", "生图探测应映射 comfy-gen 命令")

    ref_entry = get_tool("rig.build_reference")
    assert_true(ref_entry is not None and ref_entry.shared_pipeline == "rig-pipeline", "参考工程流水线应归属绑定流水线")
    assert_true(ref_entry.cli_command == "rig-build-reference", "参考工程流水线应映射对应 CLI 命令")
    assert_true("build_reference_rig_project" in ref_entry.python_call, "高层入口应调用流水线包装函数")


def test_package_root_lazy_exports_assembly_layer() -> None:
    import galgame_toolkit as g

    assert_true(hasattr(g, "_LAZY"), "包根应保留装配层惰性符号映射")
    for name, (_module_path, _attr) in g._LAZY.items():
        assert_true(name in g.__all__, f"惰性符号 {name} 应出现在 __all__")
        assert_true(getattr(g, name) is not None, f"{name} 应可惰性解析")

    raised = False
    try:
        g.__getattr__("does_not_exist")
    except AttributeError:
        raised = True
    assert_true(raised, "访问未知名应抛 AttributeError")


def test_catalog_ports_are_structured() -> None:
    from galgame_toolkit.toolbox.catalog import PortSpec, get_tool

    entry = get_tool("story.analyze")
    assert_true(entry is not None, "分析工具应存在")
    assert_true(all(isinstance(p, PortSpec) for p in entry.inputs), "入参应为 PortSpec 结构")
    first = entry.inputs[0]
    assert_true(first.name == "StoryScript" and first.kind == "type", "领域对象入参应标记为 type")
    optional_inputs = [p.name for p in entry.inputs if p.optional]
    assert_true("start_node" in optional_inputs, "可选入参应标记 optional")
    assert_true(entry.outputs[0].kind == "result", "出参应标记为 result")

    serialized = entry.to_dict()
    for port in serialized["inputs"]:
        assert_true("name" in port and "kind" in port and "optional" in port, "端口序列化应含结构化字段")


def test_analysis_facade_does_not_bind_assembly() -> None:
    import inspect

    import galgame_toolkit.toolbox.analysis as analysis_mod

    imports = [
        line.strip()
        for line in inspect.getsource(analysis_mod).splitlines()
        if line.strip().startswith(("from ", "import "))
    ]
    for banned in ("from ..render", "from ..engine", "from ..rig", "from .service"):
        assert_true(not any(banned in line for line in imports), f"analysis 门面不应静态装配层依赖 {banned}")


def test_toolbox_package_keeps_service_lazy() -> None:
    import inspect

    import galgame_toolkit.toolbox as tb
    from galgame_toolkit.toolbox import service

    init_source = inspect.getsource(tb)
    head = init_source.split("def __getattr__", 1)[0]
    assert_true("from .service import" not in head, "toolbox 包级不应静态导入 service 装配门面")
    for name in ("load_script", "validate_script", "parse_novel_text"):
        assert_true(hasattr(tb, name), f"纯工具 {name} 应从包级直接可取")
    assert_true(hasattr(service, "generate_artwork"), "service 门面应保留绘图后端工厂")


def test_catalog_dependency_levels_are_valid() -> None:
    from galgame_toolkit.toolbox.catalog import VALID_DEPENDENCY_LEVELS, tool_catalog

    catalog = tool_catalog()
    levels: dict[str, str] = {}
    for entry in catalog["tools"]:
        assert_true(entry["dependency"] in VALID_DEPENDENCY_LEVELS, f"{entry['tool_id']} 依赖级别合法")
        levels[entry["tool_id"]] = entry["dependency"]
    assert_true(levels["render.build_scene"] == "needs-engine", "构建场景需引擎")
    assert_true(levels["render.create_loop"] == "needs-engine", "渲染循环需引擎")
    assert_true(levels["assets.generate"] == "needs-backend", "绘图需后端")
    assert_true(levels["assets.nano_banana"] == "needs-backend", "在线出图需后端")
    assert_true(levels["story.validate"] == "pure-data", "脚本校验为纯数据")
    assert_true(levels["adapter.parse_text"] == "pure-data", "小说解析为纯数据")


def test_backend_contracts_are_abstract() -> None:
    from galgame_toolkit.assets.art.generator import (
        ImageGeneratorBackend,
        NullImageGeneratorBackend,
    )
    from galgame_toolkit.assets.art.matting import (
        MattingBackend,
        NullMattingBackend,
    )

    for abstract in (ImageGeneratorBackend, MattingBackend):
        raised = False
        try:
            abstract()
        except TypeError:
            raised = True
        assert_true(raised, f"{abstract.__name__} 不可直接实例化")
    assert_true(NullImageGeneratorBackend().ping() is True, "空绘图后端可实例化")
    assert_true(NullMattingBackend() is not None, "空抠图后端可实例化")


def test_character_registry_allows_register_factory() -> None:
    from galgame_toolkit.render.backend_registry import CharacterBackendRegistry

    class FakeBackend:
        backend_name = "fake"

    registry = CharacterBackendRegistry()
    registry.register_factory("fake", lambda resolver: FakeBackend())
    got = registry.get("fake")
    assert_true(isinstance(got, FakeBackend), "应返回外部注册工厂的后端")


def test_service_reexports_analysis_pure_tools() -> None:
    from galgame_toolkit.toolbox import service

    for name in ("validate_script", "analyze_script", "parse_novel_text", "pixelize_asset", "probe_resources"):
        assert_true(hasattr(service, name), f"service 应再导出纯工具 {name}")


def test_catalog_external_tool_registration() -> None:
    from galgame_toolkit.toolbox import catalog

    entry = catalog.ToolEntry(
        tool_id="external.hello",
        group="story",
        label="外部工具",
        python_call="hello(script)",
        cli_command=None,
        inputs=["StoryScript"],
        outputs=["dict"],
        shared_pipeline="script-pipeline",
        description="外部登记示例",
    )
    catalog.register_tool(entry)
    try:
        hit = catalog.get_tool("external.hello")
        assert_true(hit is not None and hit.python_call == "hello(script)", "外部条目应可检索")
        assert_true(
            any(e.tool_id == "external.hello" for e in catalog.find_tools_by_input("StoryScript")),
            "按入参类型应能查到外部工具",
        )
        catalog.register_tool(
            catalog.ToolEntry(
                tool_id="external.hello",
                group="story",
                label="覆盖",
                python_call="y()",
                cli_command=None,
                inputs=[],
                outputs=["dict"],
                shared_pipeline="script-pipeline",
                description="同 ID 覆盖",
            )
        )
        assert_true(catalog.get_tool("external.hello").python_call == "y()", "同 ID 外部条目应覆盖")
    finally:
        catalog.clear_registered_tools()
    assert_true(catalog.get_tool("external.hello") is None, "清空后外部条目应移除")


def test_catalog_wiring_queries() -> None:
    from galgame_toolkit.toolbox import catalog

    downstream = catalog.find_tools_by_input("StoryScript")
    assert_true(any(e.tool_id == "story.validate" for e in downstream), "吃 StoryScript 的下游应含校验")
    producers = catalog.find_tools_by_output("StoryScript")
    assert_true(any(e.tool_id == "story.load" for e in producers), "产出 StoryScript 的应含加载")

    pipelines = catalog.tools_by_tag("pipeline")
    pipeline_ids = {e.tool_id for e in pipelines}
    assert_true(
        {"story.review_script", "assets.review_resources", "adapter.adapt_novel_to_script"} <= pipeline_ids,
        "标签应检索到三条预置流水线",
    )
    successors = catalog.find_successors("story.load")
    assert_true(any(e.tool_id == "story.validate" for e in successors), "加载之后可接校验")


def test_mcp_lists_eligible_pure_data_tools() -> None:
    from galgame_toolkit.mcp import list_mcp_tools

    tools = list_mcp_tools()
    assert_true(len(tools) > 0, "MCP 适配层应筛出纯本地工具")
    ids = {t["name"] for t in tools}
    assert_true("render.build_scene" not in ids, "needs-engine 工具不应暴露")
    assert_true("assets.generate" not in ids, "needs-backend 工具不应暴露")
    for t in tools:
        assert_true(t["dependency"] == "pure-data", "MCP 清单只含纯本地工具")
        assert_true(t["input_schema"]["type"] == "object", "入参应为对象 Schema")


def test_mcp_dispatch_pure_data_tool() -> None:
    from galgame_toolkit.mcp import invoke_mcp_tool

    result = invoke_mcp_tool("assets.generator_backends")
    assert_true(result["tool"] == "assets.generator_backends", "分发应回传工具名")
    assert_true(isinstance(result["result"], dict), "后端汇总应序列化为字典")


def test_mcp_unknown_tool_raises() -> None:
    from galgame_toolkit.mcp import MCPToolError, invoke_mcp_tool

    raised = False
    try:
        invoke_mcp_tool("no.such_tool")
    except MCPToolError:
        raised = True
    assert_true(raised, "未登记工具应抛 MCPToolError")


def test_mcp_server_degrades_without_sdk() -> None:
    from galgame_toolkit.mcp import MCPDependencyError, build_server, is_sdk_available

    if is_sdk_available():
        server = build_server()
        assert_true(server is not None, "装了 SDK 应能构建 Server")
    else:
        raised = False
        try:
            build_server()
        except MCPDependencyError:
            raised = True
        assert_true(raised, "未装 SDK 应抛 MCPDependencyError 降级")

def test_sfx_demo_wav_is_valid_pcm() -> None:
    import wave
    from galgame_toolkit.toolbox import synthesize_demo_sfx

    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / 'demo.wav'
        result = synthesize_demo_sfx(out)
        assert_true(result.success, 'demo 合成应落盘成功')
        assert_true(8.0 <= result.duration <= 16.0, f'demo 时长应在 8~16 秒: {result.duration}')
        with wave.open(str(out), 'rb') as wav:
            assert_true(wav.getnchannels() == 1, '应为单声道')
            assert_true(wav.getsampwidth() == 2, '应为 16-bit PCM')
            assert_true(wav.getframerate() == 44100, '采样率应为 44100')
            frames = wav.getnframes()
        assert_true(result.sample_count == frames, '采样数应与 WAV 帧一致')


def test_sfx_custom_spec_renders_in_range() -> None:
    import struct
    import wave
    from galgame_toolkit.toolbox import synthesize_sfx

    spec = {
        'master_volume': 0.7,
        'notes': [
            {'start': 0.0, 'duration': 0.15, 'waveform': 'sine', 'freq': 440.0, 'volume': 0.6},
            {'start': 0.2, 'duration': 0.1, 'waveform': 'noise', 'freq': 1000.0, 'volume': 0.4, 'seed': 7},
        ],
    }
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / 'se.wav'
        result = synthesize_sfx(spec, out)
        assert_true(result.success, '自定义规格应落盘成功')
        with wave.open(str(out), 'rb') as wav:
            raw = wav.readframes(wav.getnframes())
        samples = struct.unpack('<%dh' % (len(raw) // 2), raw)
        assert_true(all(-32768 <= s <= 32767 for s in samples), '样本应在 16-bit 范围内')
        assert_true(max(abs(s) for s in samples) > 0, '合成样本不应全为静音')


def test_sfx_invalid_spec_fails_plainly() -> None:
    from galgame_toolkit.toolbox import synthesize_sfx

    bad_specs = [
        {'notes': [{'duration': 0.1, 'waveform': 'triangle', 'freq': 440.0, 'volume': 1.2}]},
        {'notes': [{'duration': -0.1, 'waveform': 'sine', 'freq': 440.0}]},
        {'notes': [{'duration': 0.1, 'waveform': 'buzz', 'freq': 440.0}]}
    ]
    with tempfile.TemporaryDirectory() as directory:
        for i, spec in enumerate(bad_specs):
            out = Path(directory) / f'bad_{i}.wav'
            result = synthesize_sfx(spec, out)
            assert_true(not result.success, '非法规格不应产出文件')
            assert_true(bool(result.warnings), '非法规格应带警告')
            assert_true(not out.exists(), '不应落盘失败产物')


def test_sfx_noise_seed_deterministic() -> None:
    from galgame_toolkit.assets.sfx import SfxClip, SfxNote

    note = SfxNote(start=0.0, duration=0.1, waveform='noise', freq=1000.0, volume=0.5, seed=42)
    first = SfxClip([note]).render()
    second = SfxClip([SfxNote(**note.to_dict())]).render()
    assert_true(first == second, '相同 seed 的噪声样本应可复现')


def test_catalog_registers_sfx_tools() -> None:
    from galgame_toolkit.toolbox import catalog

    ids = {entry.tool_id for entry in catalog._all_entries()}
    assert_true('assets.synthesize_se' in ids, '目录应登记自定义合成条目')
    assert_true('assets.synthesize_demo' in ids, '目录应登记 demo 合成条目')
    for tool_id in ('assets.synthesize_se', 'assets.synthesize_demo'):
        entry = catalog.get_tool(tool_id)
        assert_true(entry.dependency == 'pure-data', '合成工具应为纯数据')
        assert_true(entry.outputs[0].name == 'SfxResult', '出参应为 SfxResult')
        assert_true(entry.side_effect, '合成落盘 WAV 应标记有副作用')

def test_vocal_renders_in_range() -> None:
    from galgame_toolkit.assets.sfx.vocal import VocalNote, render_vocal

    note = VocalNote(f0=220.0, vowel='a', emotion='neutral')
    samples = render_vocal(note)
    assert_true(len(samples) > 0, '哼鸣样本不应为空')
    assert_true(all(-1.0 <= s <= 1.0 for s in samples), '样本应在 [-1,1]')
    assert_true(max(abs(s) for s in samples) > 0, '不应全为静音')


def test_vocal_invalid_note_fails() -> None:
    from galgame_toolkit.assets.sfx.vocal import VocalNote, render_vocal

    bad = [
        VocalNote(vowel='x'),
        VocalNote(emotion='shout'),
        VocalNote(f0=-10),
        VocalNote(breath=1.5),
    ]
    for note in bad:
        raised = False
        try:
            render_vocal(note)
        except ValueError:
            raised = True
        assert_true(raised, f'非法哼鸣规格应报错: {note.to_dict()}')


def test_vocal_seed_deterministic() -> None:
    from galgame_toolkit.assets.sfx.vocal import VocalNote, render_vocal

    a = render_vocal(VocalNote(f0=180.0, vowel='u', breath=0.2, seed=42))
    b = render_vocal(VocalNote(f0=180.0, vowel='u', breath=0.2, seed=42))
    assert_true(a == b, '相同 seed 的哼鸣样本应可复现')


def test_vocal_sample_matrix_legal() -> None:
    from galgame_toolkit.assets.sfx.vocal import (
        EMOTIONS,
        build_vocal_samples,
        resolve_formants,
    )

    samples = build_vocal_samples()
    assert_true(len(samples) >= 6, '样本矩阵应覆盖多个角色')
    for name, note in samples:
        resolve_formants(note.lang, note.vowel)
        assert_true(note.emotion in EMOTIONS, f'情绪应合法: {name}')
        note.validate()


def test_vocal_tables_separated_by_lang() -> None:
    from galgame_toolkit.assets.sfx.vocal import EN_VOWELS, ZH_FINALS, LANG_VOWELS, SUPPORTED_LANGUAGES

    assert_true(set(LANG_VOWELS) == set(SUPPORTED_LANGUAGES), '语种表应与受支持语种一致')
    assert_true(len(EN_VOWELS) == 5, '英文元音表应含 a/e/i/o/u')
    assert_true(len(ZH_FINALS) >= 20, '中文韵母表应覆盖常用韵母')
    # 两张表独立：改英文表不应影响中文表。
    EN_VOWELS.pop('u')
    assert_true('u' in ZH_FINALS, '中文表应保留 u，不受英文表改动影响')
    EN_VOWELS['u'] = (300.0, 870.0)


def test_vocal_zh_syllable_resolves() -> None:
    from galgame_toolkit.assets.sfx.vocal import split_pinyin, resolve_formants

    assert_true(split_pinyin('hao') == ('h', 'ao'), '拼音应拆出声母 h 与韵母 ao')
    assert_true(split_pinyin('zhuang') == ('zh', 'uang'), '双字母声母应最长匹配')
    for syllable in ('ba', 'hao', 'ni', 'wo', 'mie', 'qing'):
        f1, f2 = resolve_formants('zh', syllable)
        assert_true(f1 > 0 and f2 > 0, f'中文拼音应解析出共振峰: {syllable}')
    # 英文元音在中文表中查不到未知音节时应明确报错。
    raised = False
    try:
        resolve_formants('zh', 'zzz')
    except ValueError:
        raised = True
    assert_true(raised, '未知中文拼音音节应报错')


def test_vocal_unknown_lang_fails() -> None:
    from galgame_toolkit.assets.sfx.vocal import VocalNote, render_vocal

    raised = False
    try:
        render_vocal(VocalNote(vowel='a', lang='ja'))
    except ValueError:
        raised = True
    assert_true(raised, '未收录语种应明确报错')


def test_vocal_demo_wav_writes_samples() -> None:
    import wave
    from galgame_toolkit.assets.sfx.vocal import write_vocal_demo

    with tempfile.TemporaryDirectory() as directory:
        result = write_vocal_demo(directory)
        assert_true(result.success, '哼鸣串照应落盘成功')
        demo = Path(directory) / 'voice_demo.wav'
        assert_true(demo.exists(), '应产出串烧 WAV')
        with wave.open(str(demo), 'rb') as wav:
            assert_true(wav.getnchannels() == 1, '应为单声道')
            assert_true(wav.getsampwidth() == 2, '应为 16-bit PCM')
        assert_true(result.note_count >= 6, '应落盘多个单音节样本')


def test_music_adapter_table_legal() -> None:
    from galgame_toolkit.assets.music import (
        get_music_adapter,
        list_music_adapters,
        music_adapter_summary,
    )

    profiles = list_music_adapters()
    assert_true(len(profiles) >= 4, '适配表覆盖 MIDI 库 / 本地渲染器 / 引擎绑定 / 远程模型 / 交换 / 空后端')
    keys = [profile.adapter_key for profile in profiles]
    assert_true(len(keys) == len(set(keys)), '适配 key 应唯一')
    summary = music_adapter_summary()
    assert_true('null' in summary, '汇总应含空后端分组')
    one = get_music_adapter('remote_music_model')
    assert_true(one is not None and one.backend_kind == 'remote_model', '应取到远程模型适配')
    aac = get_music_adapter('audio_as_code')
    assert_true(aac is not None and aac.backend_kind == 'local_renderer', '应取到 audio-as-code 本地渲染适配')
    assert_true(aac.meta.get('report_url'), 'audio-as-code 适配应挂实测报告链接')
    cochlea = get_music_adapter('cochlea')
    assert_true(cochlea is not None and cochlea.source_type == 'local_tool', '应取到 Cochlea 本地二进制适配')
    assert_true(cochlea.meta.get('report_url'), 'Cochlea 适配应挂实测报告链接')
    mono = get_music_adapter('monochord')
    assert_true(mono is not None and mono.backend_kind == 'local_renderer', '应取到 Monochord 本地渲染适配')
    assert_true(mono.source_type == 'local_lib' and mono.meta.get('report_url'), 'Monochord 适配应挂实测报告链接')
    dora = get_music_adapter('dora_ssr')
    assert_true(dora is not None and dora.backend_kind == 'engine_bundle', '应取到 Dora SSR 引擎绑定适配')
    assert_true(dora.source_type == 'engine_bundle' and dora.meta.get('report_url'), 'Dora SSR 适配应挂实测报告链接')
    assert_true(dora.meta.get('integration') == 'reference-only', 'Dora SSR 应为仅参考 schema')
    assert_true(get_music_adapter('nope') is None, '未知 key 返回 None')


def test_music_null_backend_no_output() -> None:
    from galgame_toolkit.assets.music import MusicRequest, NullMusicBackend

    with tempfile.TemporaryDirectory() as directory:
        result = NullMusicBackend().render(MusicRequest(), directory)
        assert_true(not result.success, '空后端不应产出')
        assert_true(result.output_path is None, '空后端无产出路径')
        assert_true(bool(result.warnings), '空后端应带警告')


def test_music_midi_backend_does_not_fake_output() -> None:
    from galgame_toolkit.assets.music import MidiExportBackend, MusicRequest

    with tempfile.TemporaryDirectory() as directory:
        backend = MidiExportBackend()
        result = backend.render(MusicRequest(kind='bgm', output_format='midi'), directory)
        assert_true(not result.success, 'MIDI 后端未接入流水线不应伪装产出')
        assert_true(result.meta.get('audio_produced') is False, '应标记未产出音频')
        assert_true(bool(result.warnings), '应带降级或未接入警告')


def test_music_remote_backend_guard_and_secret_not_leak() -> None:
    from galgame_toolkit.assets.music import MusicRequest, RemoteMusicModelBackend

    offline = RemoteMusicModelBackend()
    assert_true(not offline.ping(), '未配端点的远程后端不可用')
    with tempfile.TemporaryDirectory() as directory:
        r0 = offline.render(MusicRequest(prompt='ambient'), directory)
        assert_true(not r0.success, '不可达后端不应发起请求')

    remote = RemoteMusicModelBackend(
        endpoint='http://127.0.0.1:9999', api_key='secret-token', model='x'
    )
    assert_true(remote.ping(), '配置端点后后端可达')
    with tempfile.TemporaryDirectory() as directory:
        r1 = remote.render(MusicRequest(prompt=''), directory)
        assert_true(not r1.success, '无 prompt 不应发起请求')
        flat = json.dumps(r1.to_dict(), ensure_ascii=False)
        assert_true('secret-token' not in flat, '凭证不得进结果字典')
    with tempfile.TemporaryDirectory() as directory:
        r2 = remote.render(MusicRequest(prompt='lo-fi loop'), directory)
        assert_true(not r2.success, '真实请求未接入前不应产出素材')


def test_music_request_validation() -> None:
    from galgame_toolkit.assets.music import MusicRequest

    bad = [
        MusicRequest(kind='opera'),
        MusicRequest(output_format='flac'),
        MusicRequest(tempo=0),
        MusicRequest(duration=-1),
        MusicRequest(seed='not-int'),
    ]
    for request in bad:
        assert_true(len(request.validate()) > 0, f'非法请求应报错: {request.to_dict()}')
    assert_true(MusicRequest().validate() == [], '合法请求不应报错')


def test_music_backend_factory_fallback() -> None:
    from galgame_toolkit.assets.music import NullMusicBackend
    from galgame_toolkit.toolbox import build_music_backend

    fallback = build_music_backend('unknown_key')
    assert_true(isinstance(fallback, NullMusicBackend), '未知 key 应回退空后端')
    midi = build_music_backend('mido_midi')
    assert_true(midi.key == 'midi_export', '已知 key 应构造对应后端')


def test_catalog_registers_music_tools() -> None:
    from galgame_toolkit.toolbox import catalog

    ids = {entry.tool_id for entry in catalog._all_entries()}
    for tool_id in (
        'assets.music_adapters',
        'assets.music_adapter',
        'assets.music_adapter_summary',
        'assets.music_backend',
    ):
        assert_true(tool_id in ids, f'目录应登记音乐适配条目: {tool_id}')
    for tool_id in ('assets.music_adapters', 'assets.music_adapter_summary'):
        entry = catalog.get_tool(tool_id)
        assert_true(entry.dependency == 'pure-data', '适配查询应为纯数据')
    backend_entry = catalog.get_tool('assets.music_backend')
    assert_true(backend_entry.outputs[0].name == 'MusicBackend', '后端条目出参应为 MusicBackend')
    for tool_id in ('assets.music_adapters', 'assets.music_adapter', 'assets.music_adapter_summary', 'assets.music_backend'):
        entry = catalog.get_tool(tool_id)
        assert_true('renderer' in entry.tags, f'音乐条目应标 renderer 标签: {tool_id}')
    from galgame_toolkit.toolbox import list_music_model_adapters
    exposed = {row['adapter_key'] for row in list_music_model_adapters()}
    for renderer_key in ('audio_as_code', 'cochlea'):
        assert_true(renderer_key in exposed, f'目录门面应暴露本地渲染器适配: {renderer_key}')


def test_voice_adapter_table_legal() -> None:
    from galgame_toolkit.assets.voice import (
        get_voice_adapter,
        list_voice_adapters,
        voice_adapter_summary,
    )

    profiles = list_voice_adapters()
    assert_true(len(profiles) >= 5, '配音适配表覆盖本地离线候选 / 远程克隆 API / 空后端')
    keys = [profile.adapter_key for profile in profiles]
    assert_true(len(keys) == len(set(keys)), '适配 key 应唯一')
    summary = voice_adapter_summary()
    assert_true('null' in summary, '汇总应含空后端分组')
    local = get_voice_adapter('piper_tts')
    assert_true(local is not None and local.backend_kind == 'local_offline', '应取到本地离线 TTS 适配')
    assert_true(local.source_type == 'local_lib' and local.optional_dependency, '本地离线适配应登记可选依赖')
    kokoro = get_voice_adapter('kokoro_onnx')
    assert_true(kokoro is not None and kokoro.backend_kind == 'local_offline', '应取到 kokoro 离线适配')
    assert_true(kokoro.source_type == 'local_lib' and kokoro.optional_dependency, 'kokoro 应登记可选依赖')
    kitten = get_voice_adapter('kitten_nano')
    assert_true(kitten is not None and kitten.backend_kind == 'local_offline', '应取到 kitten 低内存离线适配')
    remote = get_voice_adapter('remote_voice_clone')
    assert_true(remote is not None and remote.backend_kind == 'remote_api', '应取到远程克隆 API 适配')
    assert_true(remote.source_type == 'remote_api', '远程适配来源类型应为 remote_api')
    assert_true(get_voice_adapter('nope') is None, '未知 key 返回 None')


def test_voice_null_backend_no_output() -> None:
    from galgame_toolkit.assets.voice import NullSpeechBackend, SpeechRequest

    with tempfile.TemporaryDirectory() as directory:
        result = NullSpeechBackend().synthesize(SpeechRequest(text='你好'), directory)
        assert_true(not result.success, '空后端不应产出')
        assert_true(result.output_path is None, '空后端无产出路径')
        assert_true(bool(result.warnings), '空后端应带警告')


def test_voice_local_backend_does_not_fake_output() -> None:
    from galgame_toolkit.toolbox import build_speech_backend
    from galgame_toolkit.assets.voice import SpeechRequest

    with tempfile.TemporaryDirectory() as directory:
        for key in ('piper_tts', 'kokoro_onnx', 'kitten_nano'):
            backend = build_speech_backend(key)
            result = backend.synthesize(SpeechRequest(text='你好', lang='zh'), directory)
            assert_true(not result.success, f'{key} 未接入流水线不应伪装产出')
            assert_true(result.meta.get('audio_produced') is False, f'{key} 应标记未产出音频')
            assert_true(bool(result.warnings), f'{key} 应带降级或未接入警告')


def test_voice_remote_guard_and_secret_not_leak() -> None:
    from galgame_toolkit.assets.voice import RemoteVoiceCloneBackend, SpeechRequest

    offline = RemoteVoiceCloneBackend()
    assert_true(not offline.ping(), '未配端点的远程后端不可用')
    with tempfile.TemporaryDirectory() as directory:
        r0 = offline.synthesize(SpeechRequest(text='你好'), directory)
        assert_true(not r0.success, '不可达后端不应发起请求')

    remote = RemoteVoiceCloneBackend(
        endpoint='http://127.0.0.1:9999', api_key='secret-token', model='x'
    )
    assert_true(remote.ping(), '配置端点后后端可达')
    with tempfile.TemporaryDirectory() as directory:
        r1 = remote.synthesize(SpeechRequest(text=''), directory)
        assert_true(not r1.success, '无文本不应发起请求')
        flat = json.dumps(r1.to_dict(), ensure_ascii=False)
        assert_true('secret-token' not in flat, '凭证不得进结果字典')
    with tempfile.TemporaryDirectory() as directory:
        r2 = remote.synthesize(SpeechRequest(text='你好，世界'), directory)
        assert_true(not r2.success, '真实请求未接入前不应产出素材')


def test_voice_request_validation() -> None:
    from galgame_toolkit.assets.voice import SpeechRequest

    bad = [
        SpeechRequest(text=''),
        SpeechRequest(text='你好', lang='ja'),
        SpeechRequest(text='你好', emotion='angryx'),
        SpeechRequest(text='你好', output_format='flac'),
        SpeechRequest(text='你好', rate=0),
        SpeechRequest(text='你好', pitch=-1),
        SpeechRequest(text='你好', sample_rate=0),
        SpeechRequest(text='你好', seed='not-int'),
    ]
    for request in bad:
        assert_true(len(request.validate()) > 0, f'非法请求应报错: {request.to_dict()}')
    assert_true(SpeechRequest(text='你好').validate() == [], '合法请求不应报错')


def test_voice_backend_factory_fallback() -> None:
    from galgame_toolkit.assets.voice import LocalOfflineTtsBackend, NullSpeechBackend
    from galgame_toolkit.toolbox import build_speech_backend

    fallback = build_speech_backend('unknown_key')
    assert_true(isinstance(fallback, NullSpeechBackend), '未知 key 应回退空后端')
    for key, module_name in (
        ('piper_tts', 'piper'),
        ('kokoro_onnx', 'kokoro_onnx'),
        ('kitten_nano', 'kitten_tts'),
    ):
        local = build_speech_backend(key)
        assert_true(isinstance(local, LocalOfflineTtsBackend), f'{key} 应构造本地离线占位后端')
        assert_true(local.module_name == module_name, f'{key} 应按 {module_name} 探测依赖')


def test_catalog_registers_voice_tools() -> None:
    from galgame_toolkit.toolbox import catalog

    ids = {entry.tool_id for entry in catalog._all_entries()}
    for tool_id in (
        'assets.voice_adapters',
        'assets.voice_adapter',
        'assets.voice_adapter_summary',
        'assets.voice_backend',
    ):
        assert_true(tool_id in ids, f'目录应登记配音适配条目: {tool_id}')
    for tool_id in ('assets.voice_adapters', 'assets.voice_adapter_summary'):
        entry = catalog.get_tool(tool_id)
        assert_true(entry.dependency == 'pure-data', '适配查询应为纯数据')
    backend_entry = catalog.get_tool('assets.voice_backend')
    assert_true(backend_entry.outputs[0].name == 'SpeechBackend', '后端条目出参应为 SpeechBackend')
    for tool_id in ('assets.voice_adapters', 'assets.voice_adapter', 'assets.voice_adapter_summary', 'assets.voice_backend'):
        entry = catalog.get_tool(tool_id)
        assert_true('tts' in entry.tags, f'配音条目应标 tts 标签: {tool_id}')
    from galgame_toolkit.toolbox import list_voice_model_adapters
    exposed = {row['adapter_key'] for row in list_voice_model_adapters()}
    assert_true({'piper_tts', 'kokoro_onnx', 'kitten_nano'} <= exposed, '目录门面应暴露本地离线 TTS 适配')


def test_treegen_adapter_table_legal() -> None:
    from galgame_toolkit.toolbox import (
        get_treegen_adapter_profile,
        list_treegen_adapter_profiles,
    )

    profiles = list_treegen_adapter_profiles()
    assert_true(len(profiles) >= 1, 'treegen 附属工具适配表至少登记一项')
    keys = [row['adapter_key'] for row in profiles]
    assert_true(len(keys) == len(set(keys)), '适配 key 应唯一')
    profile = get_treegen_adapter_profile('treegen_blender')
    assert_true(profile is not None, '应取到 treegen_blender 适配')
    assert_true(profile.backend_kind == 'external_cli', 'treegen 走外部 CLI 门面')
    assert_true(profile.source_type == 'bundled_reference', '源码随仓库 reference 分发')
    assert_true(get_treegen_adapter_profile('nope') is None, '未知 key 返回 None')


def test_treegen_runner_missing_source_dir_degrades_plainly() -> None:
    from galgame_toolkit.assets.treegen import run_treegen

    result = run_treegen(
        params={'seed': 21},
        source_dir='/nonexistent/galgame/reference/treegen-404',
    )
    assert_true(not result.ok, '源码目录缺失时不应标记成功')
    assert_true(result.error == 'source_not_found', '应标记 source_not_found')
    assert_true(bool(result.warnings), '缺目录应带降级警告')
    assert_true(result.payload == {}, '缺目录不应带回建模产物')


def test_treegen_runner_missing_package_degrades_plainly() -> None:
    import tempfile
    from galgame_toolkit.assets.treegen import run_treegen

    with tempfile.TemporaryDirectory() as directory:
        result = run_treegen(params={'seed': 21}, source_dir=directory)
    assert_true(not result.ok, '目录存在但缺 treegen 包时不应标记成功')
    assert_true(result.error == 'package_missing', '应标记 package_missing')


def test_catalog_registers_treegen_tools() -> None:
    from galgame_toolkit.toolbox import catalog

    ids = {entry.tool_id for entry in catalog._all_entries()}
    for tool_id in (
        'assets.treegen_adapters',
        'assets.treegen_adapter',
        'assets.treegen_generate',
    ):
        assert_true(tool_id in ids, f'目录应登记 treegen 条目: {tool_id}')
    listing = catalog.get_tool('assets.treegen_adapters')
    assert_true(listing.dependency == 'pure-data', '适配查询应为纯数据')
    generator = catalog.get_tool('assets.treegen_generate')
    assert_true(generator.dependency == 'needs-backend', '建模调起依赖外部 Blender 后端')
    assert_true(generator.outputs[0].name == 'TreegenResult', '生成条目出参应为 TreegenResult')
    assert_true('treegen' in generator.tags, '生成条目应标 treegen 标签')


def test_catalog_registers_new_draft_and_vision_tools() -> None:
    import galgame_toolkit.toolbox as toolbox
    from galgame_toolkit.toolbox import catalog

    expected = {
        "assets.vision_model_adapter",
        "assets.pixelize",
        "assets.vision_model_summary",
        "assets.assess_image_quality",
        "adapter.script_draft",
        "adapter.review_draft",
        "adapter.generate_from_draft",
    }
    ids = {entry.tool_id for entry in catalog._all_entries()}
    assert_true(expected <= ids, f"新能力应登记进目录: {expected - ids}")

    vision = catalog.get_tool("assets.vision_adapters")
    assert_true(vision is not None, "vision 适配条目应存在")
    assert_true(
        vision.python_call == "list_vision_model_adapters()",
        "vision 条目应使用门面可解析的 list_vision_model_adapters",
    )
    pixelize = catalog.get_tool("assets.pixelize")
    assert_true(pixelize is not None, "pixelize 条目应存在")
    assert_true(pixelize.cli_command == "pixelize", "pixelize 应映射 CLI pixelize 命令")
    assert_true(pixelize.dependency == "pure-data", "像素化后处理应为纯本地工具")
    assert_true(pixelize.outputs[0].name == "PixelizeResult", "pixelize 产物应为 PixelizeResult")
    assert_true(pixelize.side_effect, "pixelize 落盘 PNG 应标记有副作用")

    empty = [
        (entry.tool_id, port.name)
        for entry in catalog._all_entries()
        for port in entry.inputs + entry.outputs
        if not port.description
    ]
    assert_true(empty == [], f"端口描述不应为空: {empty}")

    for name in (
        "build_script_draft",
        "review_script_draft",
        "generate_from_draft",
        "get_vision_model_adapter",
        "vision_model_adapter_summary",
    ):
        assert_true(hasattr(toolbox, name), f"包级应可取纯数据门面 {name}")

def test_preset_pipelines_run_pure_data() -> None:
    from galgame_toolkit.toolbox import analysis

    root = Path(__file__).parent.parent
    review = analysis.review_script(root / "examples" / "scripts" / "prologue.json")
    for key in ("validation", "analysis", "overview", "conditions", "variables", "resources"):
        assert_true(key in review, f"评审结果应含 {key}")

    resource_review = analysis.review_resources(root / "examples" / "manifest.json")
    for key in ("describe", "art_specs", "probe"):
        assert_true(key in resource_review, f"资源评审应含 {key}")

    adapted = analysis.adapt_novel_to_script(
        text="第一章 相遇。\n少女在校门等候。\n\n第二章 线索。\n少年把书递过来。",
        title="测试",
    )
    assert_true("result" in adapted and adapted["export_path"] is None, "改编应返回结果且未导出")


def test_toolkit_settings_roundtrip_and_validate() -> None:
    from galgame_toolkit.toolbox import ToolkitSettings

    settings = ToolkitSettings()
    assert_true(settings.validate() == [], "默认配置应合法")

    restored = ToolkitSettings.from_dict({**settings.to_dict(), "custom_knob": 3})
    assert_true(restored.extra.get("custom_knob") == 3, "未知键应进 extra")
    assert_true(restored.get("custom_knob") == 3, "get 应回落 extra")

    bad = ToolkitSettings(default_backend="unknown", width=-1)
    assert_true(len(bad.validate()) >= 2, "非法后端与负宽高应报错")


def test_generator_backend_reads_settings_fallback() -> None:
    from galgame_toolkit.toolbox import ToolkitSettings, service

    settings = ToolkitSettings(
        comfyui_base_url="http://127.0.0.1:9999",
        engine_kind="pixelcore",
        engine_endpoint="http://eng.local",
    )
    procedural = service.create_generator_backend("procedural", settings=settings)
    assert_true(getattr(procedural, "engine_kind", None) == "pixelcore", "procedural 后端应回落 settings 的 engine_kind")

    comfy = service.create_generator_backend("comfyui", settings=settings)
    assert_true(getattr(comfy, "base_url", None) == "http://127.0.0.1:9999", "ComfyUI 后端应回落 settings 端点")


def test_text_layout_align_padding_and_clip() -> None:
    from galgame_toolkit.render.text_layout import TextBox, layout_dialogue, layout_text

    layout = layout_dialogue(
        "一二三四五六七八九十",
        20,
        max_chars=5,
        align="center",
        padding=(1, 2, 1, 2),
        max_lines=2,
    )
    assert_true(layout.align == "center", "应记录对齐方式")
    assert_true(layout.padding == (1, 2, 1, 2), "内边距应规范化")
    assert_true(layout.truncated, "超出行数应标记截断")
    assert_true(len(layout.visible_lines) == 2, "可见行数应受限")
    assert_true(layout.visible_lines[-1].endswith("…"), "末行应补省略号")

    box = TextBox(x=10, y=20, width=200, height=120, align="right", max_lines=3)
    laid = layout_text("测试文本", box, font_size=20, max_chars=20)
    assert_true(laid.align == "right", "TextBox 对齐应传入排版")

    raised = False
    try:
        layout_dialogue("x", align="diagonal")
    except ValueError:
        raised = True
    assert_true(raised, "非法对齐应抛错")


def test_choice_layout_config_grid_and_align() -> None:
    from galgame_toolkit.ui.choice_layout import ChoiceLayout, ChoiceLayoutConfig

    default = ChoiceLayout(width=1280, height=720)
    buttons = default.build([{"text": "A"}, {"text": "B"}])
    assert_true(buttons[0].x == 80 and buttons[0].width == 1280 - 160, "默认左边距与自适应宽度兼容")
    assert_true(buttons[0].height == 56 and default.config.gap == 16, "默认按钮高与间距兼容")

    grid = ChoiceLayout(width=1280, height=720, config=ChoiceLayoutConfig(orientation="grid", columns=2))
    grid_buttons = grid.build([{"text": "A"}, {"text": "B"}, {"text": "C"}, {"text": "D"}])
    assert_true(grid_buttons[1].x > grid_buttons[0].x, "网格第二列应在右侧")
    assert_true(grid_buttons[2].y > grid_buttons[0].y, "网格第二行应在下一行")

    center = ChoiceLayout(width=1280, height=720, config=ChoiceLayoutConfig(align="center", button_width=400))
    center_buttons = center.build([{"text": "A"}])
    assert_true(center_buttons[0].width == 400 and center_buttons[0].x == (1280 - 400) // 2, "居中定宽按钮应水平居中")

    raised = False
    try:
        ChoiceLayoutConfig(align="diagonal")
    except ValueError:
        raised = True
    assert_true(raised, "非法对齐配置应抛错")


def test_settings_theme_and_layout_roundtrip() -> None:
    from galgame_toolkit.ui.settings import SettingsState

    state = SettingsState(
        dialogue_align="justify",
        dialogue_padding=(10, 8),
        dialogue_text_color="#fff",
        choice_layout={"columns": 2},
    )
    restored = SettingsState.from_dict(state.to_dict())
    assert_true(restored.dialogue_align == "justify", "对齐应往返")
    assert_true(restored.dialogue_padding == (10, 8), "内边距应往返")
    assert_true(restored.choice_layout["columns"] == 2, "选项布局配置应往返")

    bad = SettingsState(dialogue_align="diagonal")
    assert_true(len(bad.validate()) >= 1, "非法对齐应报错")


def test_importer_scans_assets_into_manifest() -> None:
    from galgame_toolkit.assets import build_bundle, create_minimal_png, scan_assets

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "characters" / "luna").mkdir(parents=True)
        (root / "backgrounds").mkdir()
        (root / "cg").mkdir()
        (root / "ui").mkdir()
        (root / "audio").mkdir()
        (root / "characters" / "luna" / "smile.png").write_bytes(create_minimal_png(8, 8))
        (root / "backgrounds" / "gate.png").write_bytes(create_minimal_png(8, 8))
        (root / "cg" / "bridge.png").write_bytes(create_minimal_png(8, 8))
        (root / "ui" / "btn.png").write_bytes(create_minimal_png(8, 8))
        (root / "audio" / "bgm1.mp3").write_bytes(b"fake")

        manifest = scan_assets(root)
        assert_true("luna" in manifest["characters"], "应扫描到角色目录")
        assert_true(
            manifest["characters"]["luna"]["portraits"]["smile"] == "characters/luna/smile.png",
            "角色立绘路径应相对登记",
        )
        assert_true("gate" in manifest["backgrounds"], "应扫描背景")
        assert_true("bridge" in manifest["cg"], "应扫描 CG")
        assert_true("btn" in manifest["ui"], "应扫描 UI")
        assert_true("bgm1" in manifest["audio"], "应扫描音频")

        bundle = build_bundle(root)
        assert_true(bundle.characters.has("luna") and bundle.backgrounds.has("gate"), "资源包应完成登记")


def test_importer_groups_character_diffs_by_bucket() -> None:
    from galgame_toolkit.assets import create_minimal_png, scan_assets

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        lyra = root / "characters" / "lyra"
        for bucket in ("portraits", "outfits", "expressions"):
            (lyra / bucket).mkdir(parents=True)
        (lyra / "portraits" / "smile.png").write_bytes(create_minimal_png(8, 8))
        (lyra / "outfits" / "uniform.png").write_bytes(create_minimal_png(8, 8))
        (lyra / "expressions" / "frown.png").write_bytes(create_minimal_png(8, 8))

        manifest = scan_assets(root)
        character = manifest["characters"]["lyra"]
        assert_true(
            character["portraits"]["smile"] == "characters/lyra/portraits/smile.png",
            "整图立绘差分应归入 portraits",
        )
        assert_true(
            character["outfits"]["uniform"] == "characters/lyra/outfits/uniform.png",
            "服装差分应归入 outfits",
        )
        assert_true(
            character["expressions"]["frown"] == "characters/lyra/expressions/frown.png",
            "表情差分应归入 expressions",
        )

def test_asset_geometry_fields_parse() -> None:
    from galgame_toolkit.assets.registry.background_registry import BackgroundRegistry
    from galgame_toolkit.assets.registry.cg_registry import CGRegistry
    from galgame_toolkit.assets.registry.character_registry import CharacterRegistry
    from galgame_toolkit.assets.registry.ui_registry import UIRegistry

    char = CharacterRegistry().parse("luna", {"name": "L", "position": "left", "scale": 1.2, "offset_x": 5, "opacity": 0.9})
    assert_true(char.position == "left" and char.scale == 1.2 and char.offset_x == 5 and char.opacity == 0.9, "角色几何字段应解析")

    bg = BackgroundRegistry().parse("gate", {"path": "bg.png", "fit_mode": "cover", "parallax": 0.3})
    assert_true(bg.fit_mode == "cover" and bg.parallax == 0.3, "背景填充与视差应解析")

    cg = CGRegistry().parse("bridge", {"name": "B", "path": "cg.png", "order": 2, "fade_in": 0.5})
    assert_true(cg.order == 2 and cg.fade_in == 0.5, "CG 层级与淡入应解析")

    ui = UIRegistry().parse("btn", {"name": "B", "path": "ui.png", "states": {"hover": "btn_h.png"}, "width": 120})
    assert_true(ui.width == 120 and ui.states.get("hover") == "btn_h.png", "UI 状态图与尺寸应解析")

    raised = False
    try:
        CharacterRegistry().parse("x", {"position": "middle"})
    except ValueError:
        raised = True
    assert_true(raised, "非法角色站位应抛错")


def test_probe_module_does_not_bind_rig_at_import() -> None:
    import inspect

    import galgame_toolkit.assets.probe as probe_mod

    module_head = inspect.getsource(probe_mod).split("def _check_rig", 1)[0]
    assert_true("from ..rig" not in module_head, "probe 模块级不应静态绑定 rig 仓库，应在方法内惰性加载")


def test_rig_package_lazy_exports_resolve() -> None:
    import galgame_toolkit.rig as rig

    assert_true(hasattr(rig, "_LAZY"), "rig 包应保留惰性符号映射")
    for name in rig.__all__:
        assert_true(getattr(rig, name) is not None, f"rig 导出 {name} 应可惰性解析")

    raised = False
    try:
        rig.__getattr__("does_not_exist")
    except AttributeError:
        raised = True
    assert_true(raised, "访问 rig 未知名应抛 AttributeError")


def test_rig_package_does_not_eager_import_submodules() -> None:
    import inspect

    import galgame_toolkit.rig as rig_mod

    module_head = inspect.getsource(rig_mod).split("def __getattr__", 1)[0]
    assert_true("from ." not in module_head, "rig 包级不应静态聚合各子模块，应按需惰性加载")


def test_render_modules_are_engine_independent_at_runtime() -> None:
    import inspect

    import galgame_toolkit.render.adapter as adapter
    import galgame_toolkit.render.loop as loop

    for mod in (adapter, loop):
        source = inspect.getsource(mod)
        assert_true("from ..engine import" not in source, f"{mod.__name__} 运行时不应直接导入 engine")
        assert_true("SceneSource" in source, f"{mod.__name__} 应通过 SceneSource 契约绑定状态源")


def test_render_contract_matches_engine_and_adapter() -> None:
    from galgame_toolkit.render import SceneAdapter, SceneBuilder, SceneSource

    engine = GalGameEngine(build_script())
    assert_true(isinstance(engine, SceneSource), "真实引擎实例应满足 SceneSource 协议面")
    assert_true(isinstance(SceneAdapter(), SceneBuilder), "SceneAdapter 应满足 SceneBuilder 装配协议")


def test_comfy_probe_validates_offline_and_workflow_nodes() -> None:
    offline_probe = ComfyUIProbe(base_url="http://127.0.0.1:59999", timeout=1)
    offline = offline_probe.probe()
    assert_true(not offline.reachable, "离线 ComfyUI 应标记不可达")
    assert_true(offline.warnings, "离线结果应带连接警告")

    workflow = {
        "1": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "model.onnx"}},
        "2": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["1", 0], "image": ["3", 0]}},
        "3": {"class_type": "LoadImage", "inputs": {"image": "portrait.png"}},
    }
    errors = offline_probe.validate_workflow(workflow)
    assert_true(errors == [], "合法本地背景移除工作流不应报错")

    bad_workflow = {"1": {"class_type": "LoadImage", "inputs": {"image": "portrait.png"}}}
    bad_errors = offline_probe.validate_workflow(bad_workflow)
    assert_true(len(bad_errors) >= 1, "缺少抠图节点的工作流应报错")


def test_matting_registry_supports_unattended_attended_and_fallback() -> None:
    registry = MattingBackendRegistry()
    profile_keys = {profile["key"] for profile in registry.profiles()}
    assert_true({"comfyui", "rembg", "large_model", "online_api", "manual_mask", "null"} <= profile_keys, "应登记 ComfyUI、rembg、大模型、在线、人工和空后端")

    local_profile = registry.profile("comfyui")
    large_profile = registry.profile("large_model")
    online_profile = registry.profile("online_api")
    manual_profile = registry.profile("manual_mask")
    assert_true(local_profile is not None and local_profile.participation == "unattended", "ComfyUI 应属于无人工自动途径")
    assert_true(large_profile is not None and large_profile.participation == "unattended", "大模型应属于无人工自动途径")
    assert_true(online_profile is not None and online_profile.participation == "unattended", "在线 API 应属于无人工自动途径")
    assert_true(manual_profile is not None and manual_profile.participation == "attended", "人工蒙版应属于有人工参与途径")

    offline_backend = ComfyUIBackend(base_url="http://127.0.0.1:59999", timeout=1)
    registry._backends["comfyui"] = offline_backend
    offline_rembg = RembgBackend()
    offline_rembg.ping = lambda: False
    registry._backends["rembg"] = offline_rembg
    backend, selected, notes = registry.select(preferred="comfyui", allow_online=True, allow_manual=True)
    assert_true(selected == "null", "ComfyUI 和 rembg 离线且占位途径未接入时应降级到空后端")
    assert_true(any("comfyui: 不可用" in note for note in notes), "降级说明应记录本地 ComfyUI 后端不可用")
    assert_true(any("rembg: 不可用" in note for note in notes), "降级说明应记录本地 rembg 后端不可用")
    assert_true(isinstance(backend, NullMattingBackend), "降级后端应为空后端")

    unattended_backend, unattended_selected, unattended_notes = registry.select(participation="unattended")
    assert_true(unattended_selected == "null", "只选自动途径时占位后端未接入应回退空后端")
    assert_true(any("manual_mask: 不属于 unattended" in note for note in unattended_notes), "人工途径不应进入自动途径候选")

    offline_result = registry.inspect("portrait.png", CharacterArtSpec(character_id="x", name="x"), allow_online=False, allow_manual=False)
    assert_true(offline_result.meta["selected_backend"] == "null", "关闭在线和人工后应回退空后端")
    assert_true(offline_result.needs_review, "不可用后端应提示复查")

    rembg = RembgBackend()
    rembg.ping = lambda: False
    rembg_result = rembg.segment("portrait.png", CharacterArtSpec(character_id="x", name="x"))
    assert_true(rembg_result.backend_key == "rembg", "rembg 结果应记录后端 key")
    assert_true(rembg_result.meta["pixel_processed"] is False, "rembg 未安装时不应标记已处理像素")
    assert_true(rembg_result.warnings, "rembg 后端应给出依赖或接入状态提示")


def test_comfy_backend_reports_offline_before_real_workflow() -> None:
    spec = CharacterArtSpec(character_id="luna", name="露娜", body_range="full_body", pose="standing")
    offline_backend = ComfyUIBackend(base_url="http://127.0.0.1:59999", timeout=1)
    offline_result = offline_backend.segment("examples/assets/characters/luna/smile.png", spec)
    assert_true(not offline_backend.ping(), "未启动的 ComfyUI 不应探测成功")
    assert_true(offline_result.meta["reachable"] is False, "不可达结果应记录连接状态")
    assert_true(offline_result.meta["pixel_processed"] is False, "不可达后端不应标记已处理像素")
    assert_true(offline_result.needs_review, "后端不可达时应标记复查")


def test_large_model_matting_backend_reports_endpoint_status() -> None:
    spec = CharacterArtSpec(character_id="luna", name="露娜", body_range="full_body", pose="standing")

    missing = LargeModelMattingBackend()
    missing_result = missing.segment("portrait.png", spec)
    assert_true(not missing.ping(), "未配置 endpoint 的大模型后端不应探测成功")
    assert_true(missing_result.meta["reachable"] is False, "未配置 endpoint 应记录不可达")
    assert_true(missing_result.meta["pixel_processed"] is False, "未配置 endpoint 不应标记已处理像素")
    assert_true(missing_result.needs_review, "不可达后端应提示复查")

    configured = LargeModelMattingBackend(endpoint="https://example.invalid/v1/segment", model="vision-demo")
    configured_result = configured.segment("portrait.png", spec)
    assert_true(configured.ping(), "配置 endpoint 的大模型后端应标记可达")
    assert_true(configured_result.meta["reachable"] is True, "已配置 endpoint 应记录可达")
    assert_true(configured_result.meta["pixel_processed"] is False, "真实请求未接入前不应标记已处理像素")
    assert_true(configured_result.meta["model"] == "vision-demo", "结果应记录模型名称")


def test_vision_adapters_classify_sources_and_backends() -> None:
    adapters = list_vision_adapters()
    assert_true(len(adapters) >= 5, "应登记原生视觉、ComfyUI 插件、本地模型、远程 API 和人工蒙版适配器")

    native = get_vision_adapter("native_vision_runtime")
    plugin = get_vision_adapter("comfyui_vision_plugin")
    local = get_vision_adapter("local_onnx_segment")
    remote = get_vision_adapter("remote_vision_api")
    manual = get_vision_adapter("manual_mask_review")

    assert_true(native is not None and native.matting_backend == "large_model", "原生视觉模型应映射大模型后端")
    assert_true(plugin is not None and plugin.matting_backend == "comfyui", "ComfyUI 视觉插件应映射 ComfyUI 后端")
    assert_true(local is not None and local.matting_backend == "rembg", "本地 ONNX 模型应映射 rembg 后端")
    assert_true(remote is not None and remote.matting_backend == "online_api", "远程 API 应映射在线后端")
    assert_true(manual is not None and manual.matting_backend == "manual_mask", "人工蒙版应映射人工后端")
    assert_true(native.unattended and local.unattended and remote.unattended, "自动途径适配器应标记无人参与")
    assert_true(manual.unattended is False, "人工途径适配器不应标记无人参与")
    assert_true(plugin.install_dir.endswith("custom_nodes"), "ComfyUI 插件安装目录应指向 custom_nodes")


def test_null_matting_backend_reports_body_risk() -> None:
    spec = CharacterArtSpec(character_id="luna", name="露娜", body_range="full_body", pose="standing")
    null_backend = NullMattingBackend()
    null_result = null_backend.segment("examples/assets/characters/luna/smile.png", spec)
    assert_true(null_backend.ping(), "空后端应标记可用")
    assert_true(null_result.backend_key == "null", "空后端结果应记录后端 key")
    assert_true(null_result.needs_review, "全身素材应提示复查身体风险")


def test_comfy_workflow_builder_contains_required_nodes() -> None:
    probe = ComfyUIProbe(base_url="http://127.0.0.1:59999", timeout=1)
    uploaded = {"filename": "demo.png", "subfolder": "", "type": "input"}
    workflow = probe.build_removal_workflow(uploaded, "birefnet.safetensors")
    errors = probe.validate_workflow(workflow)
    assert_true(errors == [], f"构造的本地分割工作流应通过节点校验：{errors}")
    node_classes = {node["class_type"] for node in workflow.values()}
    assert_true("LoadBackgroundRemovalModel" in node_classes, "工作流应包含模型加载节点")
    assert_true("RemoveBackground" in node_classes, "工作流应包含背景移除节点")
    assert_true("SaveImage" in node_classes, "工作流应包含输出保存节点")


def test_resource_bundle_describe_and_art_specs() -> None:
    bundle = load_manifest(Path(__file__).parent.parent / "examples" / "manifest.json")
    description = bundle.describe()
    specs = bundle.art_specs()

    assert_true("luna" in description["characters"], "资源描述应列出角色")
    assert_true("school_gate" in description["backgrounds"], "资源描述应列出背景")
    assert_true("memory_bridge" in description["cg"], "资源描述应列出 CG")
    assert_true(specs["characters"]["luna"]["model_format"] == "ruic", "角色规格应带模型格式")
    assert_true("morning_bgm" in specs["audio"], "音频规格应被导出")


def test_default_factories_build_standalone_objects() -> None:
    config = GameConfig.default("测试游戏")
    settings = SettingsState.default()
    audio = AudioManager.default()
    menu = MainMenu.default()

    assert_true(config.title == "测试游戏", "默认配置应支持标题")
    assert_true(settings.backlog_enabled is True, "默认设置应启用历史")
    assert_true(audio.current_bgm is None, "默认音频应清空轨道")
    assert_true(menu.selected_entry["id"] == "start", "默认菜单应选中首项")


def test_resource_resolver_maps_registered_assets() -> None:
    bundle = load_manifest(Path(__file__).parent.parent / "examples" / "manifest.json")
    resolver = ResourceResolver(bundle)
    background = resolver.background_path("school_gate")
    character = resolver.character_portrait("luna", "smile")
    cg = resolver.cg_path("memory_bridge")
    ui = resolver.ui_path("dialogue_box")

    assert_true(background is not None and background.exists(), "已登记背景应解析到本地路径")
    assert_true(character is not None and character.exists(), "已登记角色表情应解析到本地路径")
    assert_true(cg is not None and not cg.exists(), "示例 CG 未落盘时应返回缺失路径")
    assert_true(ui is not None and not ui.exists(), "示例 UI 未落盘时应返回缺失路径")
    assert_true(resolver.ui_path("missing_ui") is None, "未登记 UI 应返回 None")


def test_cli_validate_and_probe_commands() -> None:
    from galgame_toolkit.cli import run

    script_path = Path(__file__).parent.parent / "examples" / "scripts" / "prologue.json"
    manifest_path = Path(__file__).parent.parent / "examples" / "manifest.json"

    code = run(["validate", str(script_path)])
    assert_true(code == 0, "CLI 校验示例剧本应返回 0")
    code = run(["probe", str(manifest_path)])
    assert_true(code == 1, "CLI 探测缺失素材应返回 1")

    script_path = Path(__file__).parent.parent / "examples" / "scripts" / "prologue.json"
    code = run(["resources", str(script_path)])
    assert_true(code == 0, "CLI 资源清单入口应返回 0")


def test_cli_procedural_backend_degrades_without_engine() -> None:
    """CLI 选择 procedural 后端：未对接引擎时返回失败退出码，不落盘图片。"""

    import tempfile
    from galgame_toolkit.cli import run

    with tempfile.TemporaryDirectory() as tmp:
        code = run([
            "generate", "程序化场景",
            "--out", tmp,
            "--backend", "procedural",
            "--engine-kind", "pixelcore",
        ])
        assert_true(code == 1, "未对接引擎应返回失败退出码")
        produced = list(Path(tmp).glob("*.png"))
        assert_true(produced == [], "降级占位不应落盘 PNG")


def test_toolbox_high_level_calls_work() -> None:
    script_path = Path(__file__).parent.parent / "examples" / "scripts" / "prologue.json"
    manifest_path = Path(__file__).parent.parent / "examples" / "manifest.json"

    script = load_script(script_path)
    resources = load_resources(manifest_path)
    report = validate_script(script)
    analysis = analyze_script(script, start_node="prologue_01")
    probe = probe_resources(resources)

    assert_true(report.ok, "高层校验入口应通过示例脚本")
    assert_true(analysis.total_nodes == len(script.nodes), "高层分析入口应统计节点数量")
    assert_true("school_gate" in probe.existing_images, "已落盘背景应被高层探测识别")
    assert_true(probe.missing_audio, "示例音频缺失应被高层探测识别")

    novel_text = """
第一章 雨夜来客
林晚站在旧书店门口，少年撑着黑伞站在巷口。

第二章 书页线索
少年把泛黄的书递过来，林晚翻开书页。
"""
    result = adapt_novel(parse_novel_text(novel_text, "雨夜旧书店"))
    adapted_report = validate_script(result.script)
    assert_true(adapted_report.ok, "高层改编入口生成的脚本应通过校验")
    assert_true(len(result.script.nodes) >= 3, "高层改编入口应生成可运行节点")


def test_build_render_scene_collects_rig_poses() -> None:
    from galgame_toolkit.toolbox import build_render_scene

    script_path = Path(__file__).parent.parent / "examples" / "scripts" / "prologue.json"
    manifest_path = Path(__file__).parent.parent / "examples" / "manifest.json"
    script = load_script(script_path)
    resources = load_resources(manifest_path)
    engine = GalGameEngine(script=script, resources=resources)
    engine.start("prologue_01")

    scene = build_render_scene(engine)
    assert_true(len(scene.characters) >= 1, "场景应收集角色")
    character = scene.characters[0]
    assert_true(character.rig_format == "ruic", "应识别 Rig 格式")
    poses = character.extra.get("poses", [])
    assert_true(len(poses) >= 1, "经后端闭环应回写部件姿态")
    assert_true(poses[0].image_path is not None, "部件贴图应经资源根解析为可加载路径")


def test_asset_probe_reports_missing_local_images() -> None:
    bundle = load_manifest(Path(__file__).parent.parent / "examples" / "manifest.json")
    report = AssetProbe(bundle).scan()

    assert_true(not report.ok, "示例素材未全部落盘时探测报告应标记缺失")
    assert_true("luna" in str(report.missing_images), "应报告缺失的角色图片")
    assert_true("classroom" in str(report.missing_images), "应报告缺失的背景图片")
    assert_true("cg:memory_bridge" in str(report.missing_images), "应报告缺失的 CG 图片")
    assert_true("ui:dialogue_box" in str(report.missing_images), "应报告缺失的对话框底图")
    assert_true("ui:dialogue_border" in str(report.missing_images), "应报告缺失的对话框边框")
    assert_true("ui:name_box" in str(report.missing_images), "应报告缺失的名字框")
    assert_true("ui:choice_button" in str(report.missing_images), "应报告缺失的选项按钮")
    assert_true("school_gate" in str(report.existing_images), "已生成的背景 PNG 应被识别")
    assert_true("morning_bgm" in str(report.missing_audio), "应报告示例音频文件缺失")

    with tempfile.TemporaryDirectory() as directory:
        manifest_path = Path(directory) / "manifest.json"
        (Path(directory) / "characters").mkdir()
        (Path(directory) / "backgrounds").mkdir()
        (Path(directory) / "ui").mkdir()
        (Path(directory) / "characters" / "demo.png").write_bytes(create_minimal_png())
        (Path(directory) / "backgrounds" / "demo.png").write_bytes(create_minimal_png())
        (Path(directory) / "ui" / "dialogue.png").write_bytes(create_minimal_png())
        bundle_json = {
            "asset_root": directory,
            "characters": {
                "demo": {
                    "name": "Demo",
                    "portraits": {"neutral": "characters/demo.png"},
                    "outfits": {"default": "characters/demo.png"},
                }
            },
            "backgrounds": {"demo_bg": {"path": "backgrounds/demo.png"}},
            "ui": {"dialogue": {"path": "ui/dialogue.png", "kind": "dialogue_box"}},
            "audio": {},
        }
        manifest_path.write_text(json.dumps(bundle_json), encoding="utf-8")
        local_bundle = load_manifest(manifest_path)
        local_report = AssetProbe(local_bundle).scan()
        assert_true(local_report.ok, "本地图片存在且有效时探测报告应通过")
        assert_true(len(local_report.existing_images) == 4, "应统计到角色表情、服装、背景和 UI 图片")
        assert_true(local_report.invalid_images == [], "有效 PNG 不应被标记无效")


def test_asset_probe_import_compatibility_after_sink() -> None:
    import importlib

    assets_probe = importlib.import_module("galgame_toolkit.assets.probe")
    render_probe = importlib.import_module("galgame_toolkit.render.asset_probe")

    assert_true(
        assets_probe.AssetProbe is render_probe.AssetProbe,
        "render 重导出应别名到资源层 AssetProbe",
    )
    assert_true(
        assets_probe.AssetProbeReport is render_probe.AssetProbeReport,
        "render 重导出应别名到资源层 AssetProbeReport",
    )
    assert_true(
        assets_probe.create_minimal_png is render_probe.create_minimal_png,
        "render 重导出应别名到 create_minimal_png",
    )
    png = assets_probe.create_minimal_png(4, 4)
    assert_true(png[:8] == b"\x89PNG\r\n\x1a\n", "资源层直连生成的 PNG 头应合法")


# 测试分组关键词（按函数名子串匹配）；`--group <name>` 只跑对应大类，缺省全量。
# 分组为辅助筛选，关键词允许交叉，不要求互斥。
TEST_GROUPS: dict[str, tuple[str, ...]] = {
    "story": (
        "script", "condition", "variable", "validator", "analyzer", "overview",
        "consistency", "rollback", "history", "choice", "state", "dialogue",
        "typewriter", "engine", "menu", "settings", "input_event", "raw_event",
        "blank", "click", "keyboard", "placeholder", "novel", "adapter",
    ),
    "rig": (
        "rig", "extract", "spring", "eye", "mouth", "brow", "expression",
        "motion", "life", "blink", "iris", "lid", "reference_pipeline", "pipeline",
        "head_pose", "wink", "idle", "thinking", "drift", "bounce", "boogie",
        "play_motion", "face", "resolver",
    ),
    "art": (
        "comfy", "matting", "ipadapter", "controlnet", "lora", "hires", "upscale",
        "animatediff", "flux", "diffusers", "pixelize", "assess", "visual", "nano",
        "generator", "vision_adapter", "backend", "procedural", "art_spec",
        "asset_probe", "resource_resolver", "bundle", "probe",
    ),
    "catalog": ("toolbox", "catalog", "tool_", "tool_catalog"),
}


def main() -> None:
    tests = [
        test_variable_condition_operators_and_groups,
        test_variable_expression_supports_free_form_conditions,
        test_variable_usage_report_distinguishes_read_write,
        test_variable_report_detects_type_conflicts,
        test_condition_report_detects_constant_and_semantic_rules,
        test_null_generator_backend_does_not_fake_image,
        test_kit_standard_views_and_round_trip,
        test_kit_gait_spec_validates_range,
        test_kit_contact_shadow_fades_with_lift,
        test_kit_figure_size_check,
        test_kit_no_pop_band,
        test_kit_loop_seam_check,
        test_visual_check_results_compare_thresholds,
        test_procedural_backend_degrades_without_engine,
        test_procedural_backend_adapter_renders_and_passes_spec,
        test_toolbox_generate_artwork_wires_procedural,
        test_comfy_txt2img_workflow_contains_required_nodes,
        test_generate_request_carries_reference_images,
        test_comfy_img2img_workflow_loads_reference_and_encodes,
        test_nano_banana_payload_embeds_reference_images,
        test_toolbox_generate_artwork_passes_reference_images,
        test_generate_request_serializes_optional_nodes,
        test_comfy_txt2img_attaches_lora,
        test_comfy_workflow_attaches_controlnet,
        test_comfy_controlnet_without_image_falls_back_to_plain,
        test_comfy_img2img_inpaint_uses_mask_encoder,
        test_comfy_workflow_attaches_upscale,
        test_comfy_txt2img_attaches_ipadapter,
        test_comfy_workflow_uses_optional_vae,
        test_comfy_workflow_hires_second_sampling,
        test_comfy_img2img_attaches_ipadapter_vae_hires,
        test_comfy_txt2img_attaches_animatediff,
        test_comfy_img2img_attaches_animatediff,
        test_generate_request_validates_animatediff_frames,
        test_comfy_flux_txt2img_native_chain,
        test_comfy_flux_txt2img_gguf_chain,
        test_generate_request_validates_flux_group,
        test_comfy_flux_txt2img_lora_and_hires,
        test_comfy_flux_img2img_chain,
        test_comfy_diffusers_txt2img_chain,
        test_generate_request_validates_diffusers_group,
        test_generate_request_serializes_ipadapter_and_hires,
        test_pixelize_parameter_matrix,
        test_pixelize_missing_source_fails_plainly,
        test_pixelize_rejects_out_of_range_params,
        test_assess_image_quality_runs_offline_checks,
        test_assess_image_quality_missing_file_plain,
        test_toolbox_generate_artwork_passes_optional_nodes,
        test_toolbox_generate_artwork_null_backend,
        test_nano_banana_backend_missing_credentials_degrades,
        test_nano_banana_profile_reports_source_and_contract,
        test_toolbox_generator_backend_registry_and_catalog,
        test_script_initial_state_seeded_into_engine,
        test_engine_consumes_exit_characters_to_hide,
        test_engine_steps_through_choice_groups,
        test_rollback_restores_scene_layer,
        test_engine_inherits_character_state_across_nodes,
        test_adapter_card_leaves_unspecified_fields_empty,
        test_save_load_restores_scene_layer,
        test_snapshot_restores_scene_layer,
        test_rollback_restores_cg_layer,
        test_snapshot_restores_cg_layer,
        test_snapshot_cg_extra_is_deep_copy,
        test_rollback_restores_bgm,
        test_snapshot_restores_audio_tracks,
        test_choice_conditions_hide_unavailable_branches,
        test_node_condition_fallback_node_is_used,
        test_constant_expression_condition_detected,
        test_validator_reports_fallback_and_choice_condition,
        test_validator_reports_invalid_condition_operator,
        test_validator,
        test_empty_script_rejected_by_validator,
        test_script_rejects_unknown_and_missing_field,
        test_script_rejects_wrong_field_type,
        test_validator_detects_cycle,
        test_catalog_cli_map_has_no_conflict,
        test_analyzer,
        test_text_interpolation,
        test_engine_choice_and_render,
        test_missing_node,
        test_save_index,
        test_engine_save_load,
        test_load_rebinds_components_to_new_state,
        test_load_does_not_replay_jump_side_effects,
        test_load_continues_playing_after_restore,
        test_snapshot_rebind_and_choice_groups,
        test_load_preserves_in_node_visual_changes,
        test_snapshot_preserves_in_node_visual_changes,
        test_load_round_trips_character_extra,
        test_snapshot_round_trips_character_extra,
        test_rollback_manager,
        test_history_viewer,
        test_variable_dictionary,
        test_validator_negative_edges,
        test_face_brows_and_audio_spec_enum_edges,
        test_variable_dict_recognized_types_and_unknown,
        test_variable_dict_default_matches_declared_type,
        test_audio_manager_tracks_tracks_and_volume,
        test_event_rule_engine,
        test_manifest_load,
        test_settings_round_trip,
        test_settings_validates_volume_speed_and_font,
        test_art_spec_and_pipeline,
        test_art_spec_validates_canvas_and_border_rule,
        test_border_policy_preserves_body,
        test_game_config_validates_dialogue_defaults,
        test_layer_transparency_clamped_to_range,
        test_novel_adapter_builds_runnable_script,
        test_novel_adapter_emits_art_requests_and_quiz_structure,
        test_placeholder_story_adapter_keeps_interface,
        test_novel_gb18030_fallback_and_source_file,
        test_novel_missing_file_empty_and_decode_error,
        test_novel_variant_chapter_titles_recognized,
        test_novel_dialogue_attribution_first_speaker,
        test_novel_characters_drop_narrative_phrases,
        test_novel_plain_quote_dialogue_extracted,
        test_novel_attributed_speaker_enters_character_list,
        test_novel_import_report_has_stats,
        test_cli_novel_import_command_writes_script,
        test_cli_draft_and_build_command_roundtrip,
        test_novel_adverb_action_phrase_not_speaker,
        test_novel_main_node_speaker_is_narrator,
        test_adapter_whiteboard_character_registered,
        test_annotator_rule_injection_matches_default,
        test_annotator_factory_and_llm_placeholder,
        test_llm_annotator_with_mock_transport,
        test_llm_model_structured_lines_flow_into_draft,
        test_llm_model_invalid_lines_are_filtered,
        test_llm_reviewer_with_mock_transport,
        test_llm_client_missing_credentials_raises,
        test_annotator_kind_string_passes_through_facade,
        test_hybrid_annotator_falls_back_to_rule_without_model,
        test_hybrid_merge_prefers_model_and_fills_rule,
        test_model_name_validation_filters_dirty_names,
        test_p0_1_llm_factories_default_construct_client,
        test_p0_2_hybrid_falls_back_when_model_raises,
        test_p0_3_hybrid_merge_keeps_structured_lines,
        test_p0_4_model_output_null_and_bad_types_safe,
        test_p1_5_model_name_rejects_adhesive_phrases,
        test_p1_6_backfill_pairs_ordered_and_keeps_speaker,
        test_llm_annotator_prompt_injection_window,
        test_llm_reviewer_criteria_and_prompt_injection_window,
        test_model_name_validation_thresholds_are_parameterized,
        test_scriptline_roundtrip_and_type_validation,
        test_choice_line_roundtrip_keeps_branch,
        test_rule_fallback_emits_no_choice_lines,
        test_choice_lines_map_to_node_choices,
        test_choice_lines_fallback_to_route_choices,
        test_choice_empty_text_skipped,
        test_brief_extractor_custom_speech_verbs_compile_regex,
        test_builder_section_characters_narrowed_to_present,
        test_adapter_applies_line_targets_to_node,
        test_adapter_multi_character_cards_with_position_and_mode,
        test_adapter_registers_exit_characters,
        test_adapter_keeps_choice_groups_in_meta,
        test_character_state_carries_pose,
        test_character_layer_incremental_overlay_and_mode,
        test_scriptline_fallback_classifies_lines,
        test_node_carries_structured_script_lines,
        test_draft_serializes_and_roundtrips,
        test_draft_groups_chapters_in_order,
        test_rule_reviewer_flags_unresolved_and_empty,
        test_review_pass_applies_change_and_drops_lines,
        test_generate_from_draft_emits_dialogue_nodes,
        test_draft_validate_reports_bad_line_type,
        test_reviewer_flags_environment_and_pose_without_target,
        test_model_choice_registers_group_and_target,
        test_reviewer_flags_choice_without_group,
        test_review_drops_invalid_line_type_suggestion,
        test_render_loop_collects_scene_without_window,
        test_dialogue_box_scene_maps_settings_assets,
        test_text_layout_wraps_by_chars_and_computes_height,
        test_dialogue_box_carries_speaker_and_text,
        test_raw_event_mapper_normalizes_mouse_and_key,
        test_input_event_dispatches_choice_and_advance,
        test_render_loop_processes_event,
        test_render_loop_pumps_injected_raw_events,
        test_render_loop_stops_on_quit_event,
        test_render_loop_poll_degrades_without_framework,
        test_keyboard_navigates_choices_and_confirms,
        test_blank_click_completes_text_then_holds,
        test_rollback_on_right_click_and_escape,
        test_main_menu_dispatches_input_event,
        test_script_resource_collector_lists_references,
        test_resource_consistency_distinguishes_missing_unused_and_files,
        test_engine_inserts_cg_layer_from_resources,
        test_main_menu_navigates_entries,
        test_settings_round_trip_preserves_ui_paths,
        test_motion_clip_validate_time_order,
        test_motion_keyframe_opacity_and_scale_range,
        test_rig_motion_frame_references_existing_part,
        test_rig_project_validates_parts_and_motion,
        test_rig_pose_evaluator_interpolates_and_accumulates,
        test_motion_player_loops_stops_and_rejects_unknown,
        test_rig2d_backend_loads_applies_expression_and_unloads,
        test_resolver_resolves_rig_part_image_and_preset,
        test_rig2d_backend_applies_preset_outfit_and_transparency,
        test_rig_model_round_trip_extended_fields,
        test_spring1d_settles_without_divergence,
        test_runtime_state_clamp_lerp_and_face_roundtrip,
        test_blink_controller_closes_then_opens,
        test_blink_default_rng_runs_full_cycle,
        test_extract_primitives_key_diff_crop_bleed,
        test_extract_manifest_conversion_round_trip,
        test_rig_backend_applies_extra_state_and_linked_layers,
        test_linked_layers_blend_across_close_threshold,
        test_head_pose_derives_runtime_head_state,
        test_wink_closes_single_eye_independently,
        test_extract_diff_feature_accepts_float01_and_validates_shape,
        test_interior_mask_preserves_features_on_seamed_sheet,
        test_mouth_fallback_reports_missing_link_warning,
        test_extract_project_builds_manifest_from_sheets,
        test_backend_registry_maps_rig_and_fallback_formats,
        test_scene_choices_carry_selected_index,
        test_portrait_resolver_prefers_outfit_expression_combo,
        test_typewriter_controller_advances_and_completes,
        test_typewriter_serializes_and_restores_partial_text,
        test_backend_profiles_list_popular_and_fallback_options,
        test_engine_snapshot_restores_state_and_settings,
        test_script_overview_lists_endings_variables_and_references,
        test_resource_bundle_describe_and_art_specs,
        test_generate_request_validates_ranges_and_enum,
        test_generate_request_pairwise_dependencies,
        test_generator_backend_rejects_invalid_request,
        test_default_factories_build_standalone_objects,
        test_resource_resolver_maps_registered_assets,
        test_cli_validate_and_probe_commands,
        test_cli_procedural_backend_degrades_without_engine,
        test_toolbox_high_level_calls_work,
        test_build_render_scene_collects_rig_poses,
        test_asset_probe_reports_missing_local_images,
        test_asset_probe_import_compatibility_after_sink,
        test_tool_catalog_groups_shared_pipelines_and_cli_mapping,
        test_package_root_lazy_exports_assembly_layer,
        test_catalog_ports_are_structured,
        test_analysis_facade_does_not_bind_assembly,
        test_toolbox_package_keeps_service_lazy,
        test_catalog_dependency_levels_are_valid,
        test_backend_contracts_are_abstract,
        test_character_registry_allows_register_factory,
        test_service_reexports_analysis_pure_tools,
        test_catalog_external_tool_registration,
        test_catalog_wiring_queries,
        test_catalog_registers_new_draft_and_vision_tools,
        test_mcp_lists_eligible_pure_data_tools,
        test_mcp_dispatch_pure_data_tool,
        test_mcp_unknown_tool_raises,
        test_mcp_server_degrades_without_sdk,
        test_sfx_demo_wav_is_valid_pcm,
        test_sfx_custom_spec_renders_in_range,
        test_sfx_invalid_spec_fails_plainly,
        test_sfx_noise_seed_deterministic,
        test_catalog_registers_sfx_tools,
        test_vocal_renders_in_range,
        test_vocal_invalid_note_fails,
        test_vocal_seed_deterministic,
        test_vocal_sample_matrix_legal,
        test_vocal_tables_separated_by_lang,
        test_vocal_zh_syllable_resolves,
        test_vocal_unknown_lang_fails,
        test_vocal_demo_wav_writes_samples,
        test_music_adapter_table_legal,
        test_music_null_backend_no_output,
        test_music_midi_backend_does_not_fake_output,
        test_music_remote_backend_guard_and_secret_not_leak,
        test_music_request_validation,
        test_music_backend_factory_fallback,
        test_catalog_registers_music_tools,
        test_voice_adapter_table_legal,
        test_voice_null_backend_no_output,
        test_voice_local_backend_does_not_fake_output,
        test_voice_remote_guard_and_secret_not_leak,
        test_voice_request_validation,
        test_voice_backend_factory_fallback,
        test_catalog_registers_voice_tools,
        test_treegen_adapter_table_legal,
        test_treegen_runner_missing_source_dir_degrades_plainly,
        test_treegen_runner_missing_package_degrades_plainly,
        test_catalog_registers_treegen_tools,
        test_preset_pipelines_run_pure_data,
        test_toolkit_settings_roundtrip_and_validate,
        test_generator_backend_reads_settings_fallback,
        test_text_layout_align_padding_and_clip,
        test_choice_layout_config_grid_and_align,
        test_settings_theme_and_layout_roundtrip,
        test_importer_scans_assets_into_manifest,
        test_importer_groups_character_diffs_by_bucket,
        test_asset_geometry_fields_parse,
        test_probe_module_does_not_bind_rig_at_import,
        test_rig_package_lazy_exports_resolve,
        test_rig_package_does_not_eager_import_submodules,
        test_render_modules_are_engine_independent_at_runtime,
        test_render_contract_matches_engine_and_adapter,
        test_vision_adapters_classify_sources_and_backends,
        test_large_model_matting_backend_reports_endpoint_status,
        test_null_matting_backend_reports_body_risk,
        test_comfy_workflow_builder_contains_required_nodes,
        test_comfy_backend_reports_offline_before_real_workflow,
        test_matting_registry_supports_unattended_attended_and_fallback,
        test_comfy_probe_validates_offline_and_workflow_nodes,
        test_eye_components_split_into_four_layers,
        test_mouth_drawing_pout_and_surprised,
        test_clean_brow_ink_replaces_ink_color,
        test_expression_presets_map_to_runtime_state,
        test_motion_presets_curve_and_spring_targets,
        test_runtime_state_approach_converges_to_target,
        test_reference_pipeline_layers_and_anchors,
        test_rig_backend_pout_surp_weights_and_gaze_offset,
        test_idle_drift_breath_and_body_follow,
        test_thinking_drifts_gaze_and_ahoge,
        test_single_motion_auto_stops_after_duration,
        test_spring_excited_by_head_velocity,
        test_play_motion_starts_preset_without_clip,
        test_bounce_drives_hop_y_vertical_spring,
        test_pipeline_layers_carry_spring_meta,
        test_spring_offset_uv_scale_magnitude,
        test_lid_layer_not_faded_on_half_close,
        test_iris_seed_adapts_non_blue_eye,
        test_thin_eye_layers_warns_instead_of_silent,
        test_visual_spec_round_trip,
        test_visual_spec_rejects_out_of_range_values,
        test_visual_qa_views_registered,
        test_visual_thresholds_coherent,
        test_visual_isolated_pixel_and_palette_metric,
        test_visual_rgba_color_and_isolated_metric,
        test_visual_frame_reproducibility,
    ]

    group: str | None = None
    args = sys.argv[1:]
    if "--group" in args:
        index = args.index("--group")
        group = args[index + 1] if index + 1 < len(args) else None
    if group is not None:
        if group not in TEST_GROUPS:
            print(f"未知分组 {group!r}；可选: {', '.join(TEST_GROUPS)}")
            raise SystemExit(2)
        keywords = TEST_GROUPS[group]
        tests = [t for t in tests if any(k in t.__name__ for k in keywords)]
        print(f"分组 {group!r}：筛选出 {len(tests)} 项")

    failures: list[tuple[str, Exception]] = []
    passed = 0
    for test in tests:
        name = test.__name__
        try:
            test()
        except Exception as exc:  # 单条失败不中断其余套件，保留全局状态
            failures.append((name, exc))
            print(f"[FAIL] {name}: {exc}")
            continue
        if name in SKIPPED:
            print(f"[SKIP] {name}（可选依赖缺失）")
        else:
            passed += 1
            print(f"[PASS] {name}")
    skipped = len(SKIPPED)
    print(f"\n全部 {len(tests)} 项测试完成，通过 {passed} 项，失败 {len(failures)} 项，跳过 {skipped} 项。")
    if failures:
        for name, exc in failures:
            print(f"  失败: {name}: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
