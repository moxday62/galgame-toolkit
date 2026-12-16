from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .assets.audio import AudioManager
from .assets.background import BackgroundLayer
from .assets.character import CharacterLayer
from .assets.cg import CGLayer
from .assets.effects import EffectManager
from .assets.registry import ResourceBundle
from .common.config import GameConfig
from .common.errors import ChoiceError, EngineStateError
from .common.plugin import EnginePlugin
from .core.dialogue import DialoguePresenter
from .core.history import HistoryViewer
from .core.router import BranchRouter
from .core.rollback import RollbackManager
from .core.state import GameState
from .core.story import StoryNode, StoryScript
from .core.typewriter import TypewriterController
from .core.expression import render_text
from .events.triggers import EventTrigger
from .ui.choice_layout import ChoiceLayout
from .ui.input_event import InputEvent
from .ui.settings import SettingsState


@dataclass
class Frame:
    """引擎返回给调用方的当前剧情帧。"""

    node_id: str
    speaker: str
    text: str
    choices: list[dict[str, Any]]
    next: str | None
    ending: str | None
    background: str | None
    character: dict[str, Any] | None
    cg: str | None
    cg_state: dict[str, Any] | None
    bgm: str | None
    voice: str | None
    characters: list[dict[str, Any]] = field(default_factory=list)
    variables: dict[str, Any] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    effects: list[dict[str, Any]] = field(default_factory=list)


class GalGameEngine:
    """对外统一入口。

    AI 或上层脚本只需要调用：
        start(node_id)
        choose(index)
        next()
        save(path) / load(path)
    """

    def __init__(
        self,
        script: StoryScript,
        config: GameConfig | None = None,
        resources: ResourceBundle | None = None,
        settings: SettingsState | None = None,
        audio_logger: Any | None = None,
    ):
        self.script = script
        self.config = config or GameConfig()
        self.resources = resources or ResourceBundle(self.config.asset_root)
        self.settings = settings or SettingsState()
        self.state = GameState()
        self.router = BranchRouter(self.state)
        self.dialogue = DialoguePresenter(
            type_speed=self.settings.text_speed
        )
        self.typewriter = TypewriterController(type_speed=self.settings.text_speed)
        self.choice_layout = ChoiceLayout()
        self.characters = CharacterLayer()
        self.background = BackgroundLayer()
        self.cg = CGLayer()
        self.effects = EffectManager()
        self.audio = AudioManager(logger=audio_logger)
        self.triggers = EventTrigger(self.state)
        self.history = HistoryViewer(self.state)
        self.rollback = RollbackManager(self.state)
        self.current_node: StoryNode | None = None
        self._plugins: list[EnginePlugin] = []
        self.max_steps = 1000
        self._step_count = 0
        # 多组选项：有序选项组 + 当前组序号；单组脚本回退为 [node.choices]。
        self._choice_groups: list[list[dict[str, Any]]] = []
        self._choice_group_index = 0
        self._apply_script_initial_state()

    def _apply_script_initial_state(self) -> None:
        """写入脚本顶层声明的初始变量与初始标签。"""

        for key, value in self.script.initial_variables.items():
            self.state.set_var(key, value)
        for flag in self.script.initial_flags:
            self.state.add_flag(flag)

    def register_plugin(self, plugin: EnginePlugin) -> None:
        plugin.attach(self)
        self._plugins.append(plugin)

    def start(self, node_id: str) -> Frame:
        self.rollback.clear()
        self._step_count = 0
        return self.jump(node_id)

    def jump(self, node_id: str) -> Frame:
        for plugin in self._plugins:
            plugin.before_jump(node_id)

        self._step_count += 1
        if self._step_count > self.max_steps:
            raise EngineStateError("跳转步数超过上限，疑似存在循环剧情")

        node = self.script.get(node_id)
        self.choice_layout.selected_index = 0

        if not self.script.condition_matches(node, self.state):
            fallback = node.next_fallback
            if fallback:
                return self.jump(fallback)
            raise EngineStateError(f"节点条件不满足: {node_id}")

        self.rollback.push(node.id, scene=self._capture_scene())
        self.router.apply_effects(node.effects_before)
        self.state.current_node = node.id
        self.current_node = node
        self._sync_choice_groups(node)

        if node.background:
            self.background.set(node.background)

        self._apply_node_cg(node)

        # 退场指令：登记在 meta.exit_characters 的角色先下屏，再上本段角色卡；
        # 同一节点既退场又上场时，上场角色卡优先。
        for exit_id in node.meta.get("exit_characters", []) or []:
            self.characters.exit(exit_id)

        if node.character:
            self.characters.show(**node.character)

        for character in node.characters:
            self.characters.show(**character)

        if node.bgm:
            self.audio.play_bgm(node.bgm, volume=self.settings.bgm_volume)

        if node.se:
            self.audio.play_se(node.se, volume=self.settings.se_volume)

        if node.voice:
            self.audio.play_voice(node.voice, volume=self.settings.voice_volume)

        rendered = self.script.render_node(node, self.state)
        visible_choices = self._visible_choices(node)
        rendered["choices"] = [
            {**choice, "text": render_text(choice.get("text", ""), self.state.variables)}
            for choice in visible_choices
        ]
        self.dialogue.show_line(
            rendered["speaker"],
            rendered["text"],
            voice=node.voice,
        )
        self.typewriter.show(rendered["text"])
        self.state.append_history(
            rendered["speaker"],
            rendered["text"],
            node_id=node.id,
            voice=node.voice,
            variables=dict(self.state.variables),
            flags=sorted(self.state.flags),
        )
        self.router.apply_effects(node.effects)
        self.router.apply_effects(node.effects_after)

        frame = self._to_frame(
            node,
            rendered["choices"],
            speaker=rendered["speaker"],
            text=rendered["text"],
        )
        for plugin in self._plugins:
            plugin.after_jump(frame)
        return frame

    def choose(self, choice_index: int) -> Frame:
        if not self.current_node or not self._current_group_choices():
            raise ChoiceError("当前节点没有可选项")

        visible = self._visible_choices(self.current_node)
        if choice_index < 0 or choice_index >= len(visible):
            raise ChoiceError(f"选项编号越界: {choice_index}")

        choice = visible[choice_index]
        for plugin in self._plugins:
            plugin.on_choice(choice_index, choice)

        # 还有后续选项组：应用本组选项效果，推进到下一组，留在当前节点依次呈现。
        if self._choice_group_index + 1 < len(self._choice_groups):
            self.router.apply_effects(choice.get("effects", {}))
            self._choice_group_index += 1
            self.choice_layout.selected_index = 0
            return self._current_frame()

        next_node = self.router.choose(choice)
        return self.jump(next_node)

    def _capture_scene(self) -> dict[str, Any]:
        """采集进入节点前的演出层状态（背景 / 在场角色 / CG），供回滚恢复。"""

        return {
            "background": self.background.current.path if self.background.current else None,
            "cg": self._frame_cg_state(),
            "characters": [
                {
                    "character_id": state.character_id,
                    "position": state.position,
                    "expression": state.expression,
                    "outfit": state.outfit,
                    "pose": state.pose,
                    "portrait": state.portrait,
                    "render_mode": state.render_mode,
                    "transparency": state.transparency,
                    "visible": state.visible,
                }
                for state in self.characters.characters.values()
            ],
        }

    def _restore_scene(self, scene: dict[str, Any]) -> None:
        """按快照恢复背景与在场角色；选项组由目标节点 meta 重建。"""

        if not scene:
            return
        background = scene.get("background")
        if background is not None:
            self.background.set(background)
        else:
            self.background.clear()
        cg_state = scene.get("cg")
        if cg_state is None:
            self.cg.clear()
        else:
            self.cg.show(
                cg_id=cg_state["cg_id"],
                path=cg_state.get("path"),
                layer=cg_state.get("layer", "cg"),
                scale=cg_state.get("scale", 1.0),
                visible=cg_state.get("visible", True),
                **cg_state.get("extra", {}),
            )
        self.characters.clear()
        for state in scene.get("characters", []):
            character_id = state.get("character_id")
            if not character_id:
                continue
            self.characters.show(
                character_id,
                position=state.get("position"),
                expression=state.get("expression"),
                outfit=state.get("outfit"),
                pose=state.get("pose"),
                portrait=state.get("portrait"),
                render_mode=state.get("render_mode"),
                transparency=state.get("transparency"),
                visible=state.get("visible", True),
            )

    def _sync_choice_groups(self, node: StoryNode) -> None:
        """解析节点 meta.choice_groups 为有序选项组；无多组时回退平铺 choices。"""

        raw_groups = node.meta.get("choice_groups") or {}
        groups: list[list[dict[str, Any]]] = []
        if isinstance(raw_groups, dict):
            for options in raw_groups.values():
                if isinstance(options, list) and options:
                    groups.append(options)
        self._choice_groups = groups or [node.choices]
        self._choice_group_index = 0
        self.choice_layout.selected_index = 0

    def _current_group_choices(self) -> list[dict[str, Any]]:
        """当前组的原始选项（未做条件过滤）。"""

        if not self._choice_groups:
            return self.current_node.choices if self.current_node else []
        if self._choice_group_index >= len(self._choice_groups):
            return []
        return self._choice_groups[self._choice_group_index]

    def _visible_choices(self, node: StoryNode) -> list[dict[str, Any]]:
        """过滤掉选项级条件不满足的分支，作用于当前选项组。"""

        return [
            choice
            for choice in self._current_group_choices()
            if self.script.choice_visible(choice, self.state)
        ]

    def next(self) -> Frame:
        if not self.current_node:
            raise EngineStateError("尚未进入剧情节点")
        if not self.current_node.next:
            raise EngineStateError("当前节点没有默认后续")
        return self.jump(self.current_node.next)

    def advance_text(self, count: int = 1) -> Frame:
        """推进打字机；未显示完整时不直接进入下一节点。"""

        self.typewriter.advance(count)
        return self._current_frame()

    def complete_text(self) -> Frame:
        self.typewriter.complete()
        return self._current_frame()

    def handle_input(self, event: InputEvent) -> Frame:
        """把后端输入事件分发到导航、选项、补全文本或回退。

        交互约定：
        - 鼠标右键 / Esc：回退上一节点；
        - 鼠标左键命中选项：选择该选项；点击空白：补全文本，已完成则推进；
        - ↑/↓：在选项间移动高亮；数字键 1..n：直接选择对应选项；
        - 回车/空格：有选项时确认当前高亮，无选项时补全文本或推进。
        """

        if not self.current_node:
            raise EngineStateError("尚未进入剧情节点")

        # 回退优先：右键 / Esc
        if event.is_rollback_key:
            if self.rollback.can_rollback():
                return self.rollback_one()
            return self._current_frame()

        choices = self._visible_choices(self.current_node)
        buttons = self.choice_layout.build(choices)

        # 鼠标左键：命中按钮直接选择，否则按空白处推进
        if event.is_mouse_left:
            button = self.choice_layout.hit_test(event, buttons)
            if button is not None:
                return self.choose(button.index)
            return self._advance_or_complete()

        # 键盘选项导航
        if event.is_nav_up:
            self.choice_layout.move_up()
            return self._current_frame()
        if event.is_nav_down:
            self.choice_layout.move_down()
            return self._current_frame()

        number = event.number_index
        if number is not None and self.choice_layout.select(number):
            return self.choose(number)

        # 确认：有选项确认高亮，无选项补全/推进
        if event.is_confirm_key:
            if choices:
                button = self.choice_layout.selected_button()
                if button is not None:
                    return self.choose(button.index)
            return self._advance_or_complete()

        return self._current_frame()

    def _advance_or_complete(self) -> Frame:
        """文本未完成时补全；已完成且无选项时进入下一节点。"""

        if not self.typewriter.state.complete:
            return self.complete_text()
        if self._visible_choices(self.current_node):
            return self._current_frame()
        return self.next()

    def _current_frame(self) -> Frame:
        if self.current_node is None:
            raise EngineStateError("尚未进入剧情节点")
        rendered = self.script.render_node(self.current_node, self.state)
        visible = [
            {**choice, "text": render_text(choice.get("text", ""), self.state.variables)}
            for choice in self._visible_choices(self.current_node)
        ]
        return self._to_frame(
            self.current_node,
            visible,
            speaker=rendered["speaker"],
            text=self.typewriter.visible_text() or rendered["text"],
        )

    def rollback_one(self) -> Frame:
        entry = self.rollback.rollback()
        target_node_id = self.state.current_node or entry.node_id
        self._restore_scene(entry.scene)
        self.current_node = self.script.get(target_node_id)
        self._sync_choice_groups(self.current_node)
        rendered = self.script.render_node(self.current_node, self.state)
        visible = [
            {**choice, "text": render_text(choice.get("text", ""), self.state.variables)}
            for choice in self._visible_choices(self.current_node)
        ]
        return self._to_frame(
            self.current_node,
            visible,
            speaker=rendered["speaker"],
            text=rendered["text"],
        )

    def get_ending(self) -> str:
        if self.current_node and self.current_node.ending:
            return self.current_node.ending
        return self.router.evaluate_ending(self.config.endings)

    def save(self, path: str | Path) -> None:
        payload = {
            "state": self.state.to_dict(),
            "settings": self.settings.to_dict(),
            "typewriter": self.typewriter.to_dict(),
            "scene": self._capture_scene(),
            "saved_at": time.time(),
        }
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        for plugin in self._plugins:
            plugin.on_save(str(path))

    def load(self, path: str | Path) -> None:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        self.state = GameState.from_dict(payload.get("state", {}))
        if "settings" in payload:
            self.settings = SettingsState.from_dict(payload["settings"])
        self.typewriter = TypewriterController.from_dict(payload.get("typewriter", {}))
        # 先还原存档点演出层（背景 / 在场角色），再按当前节点重演叠加指令。
        if "scene" in payload and payload["scene"] is not None:
            self._restore_scene(payload["scene"])
        for plugin in self._plugins:
            plugin.on_load(str(path))
        if self.state.current_node:
            self.jump(self.state.current_node)

    def snapshot(self) -> dict[str, Any]:
        """导出引擎可还原快照，不含插件私有状态。"""

        return self.export_state()

    def restore(self, snapshot: dict[str, Any]) -> None:
        """从快照还原状态、设置与演出层。"""

        self.state = GameState.from_dict(snapshot.get("state", {}))
        if "settings" in snapshot:
            self.settings = SettingsState.from_dict(snapshot["settings"])
        self.dialogue = DialoguePresenter(type_speed=self.settings.text_speed)
        self.typewriter = TypewriterController.from_dict(snapshot.get("typewriter", {}))
        if snapshot.get("scene") is not None:
            self._restore_scene(snapshot["scene"])
        if self.state.current_node:
            self.current_node = self.script.get(self.state.current_node)

    def export_state(self) -> dict[str, Any]:
        return {
            "state": self.state.to_dict(),
            "settings": self.settings.to_dict(),
            "typewriter": self.typewriter.to_dict(),
            "scene": self._capture_scene(),
        }

    def _apply_node_cg(self, node: StoryNode) -> None:
        """按节点配置插入、隐藏或替换当前 CG。"""

        if not node.cg:
            self.cg.clear()
            return

        cg_meta = node.cg_state or {}
        cg_id = node.cg
        path: str | None = None
        if self.resources and self.resources.cg.has(cg_id):
            path = getattr(self.resources.cg.get(cg_id), "path", None)
        self.cg.show(
            cg_id=cg_id,
            path=path,
            layer=cg_meta.get("layer", "cg"),
            scale=cg_meta.get("scale", 1.0),
            visible=cg_meta.get("visible", True),
            **cg_meta.get("extra", {}),
        )

    def _frame_cg_state(self) -> dict[str, Any] | None:
        if self.cg.current is None:
            return None
        return {
            "cg_id": self.cg.current.cg_id,
            "path": self.cg.current.path,
            "layer": self.cg.current.layer,
            "scale": self.cg.current.scale,
            "visible": self.cg.current.visible,
            "extra": dict(self.cg.current.extra),
        }

    def _to_frame(
        self,
        node: StoryNode,
        choices: list[dict[str, Any]],
        speaker: str | None = None,
        text: str | None = None,
    ) -> Frame:
        selected_index = self.choice_layout.selected_index
        choices_out: list[dict[str, Any]] = []
        for index, choice in enumerate(choices):
            item = dict(choice)
            item["selected"] = index == selected_index
            choices_out.append(item)
        return Frame(
            node_id=node.id,
            speaker=speaker if speaker is not None else node.speaker,
            text=text if text is not None else node.text,
            choices=choices_out,
            next=node.next,
            ending=node.ending,
            background=node.background,
            character=node.character,
            cg=node.cg,
            cg_state=self._frame_cg_state(),
            characters=[character.__dict__ for character in self.characters.characters.values()],
            bgm=node.bgm,
            voice=node.voice,
            variables=dict(self.state.variables),
            flags=sorted(self.state.flags),
            effects=node.meta.get("effects", []),
        )
