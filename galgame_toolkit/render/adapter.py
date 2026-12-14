"""引擎状态到渲染场景的适配层。"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from ..assets.character import CharacterState
from ..assets.resolver import ResourceResolver
from .scene import RenderBackground, RenderCamera, RenderCG, RenderCharacter, RenderDialogueBox, RenderScene

if TYPE_CHECKING:
    from ..engine import GalGameEngine


class SceneAdapter:
    """把引擎当前帧转换成渲染场景。"""

    def build_scene(self, engine: GalGameEngine) -> RenderScene:
        background = self._build_background(engine)
        cg = self._build_cg(engine)
        characters = self._build_characters(engine)
        dialogue_box = self._build_dialogue_box(engine)
        camera = self._build_camera(engine)
        choices = self._build_choices(engine)
        effects = list(engine.effects.queue)
        audio = {
            "bgm": engine.audio.current_bgm if hasattr(engine.audio, "current_bgm") else None,
            "se": engine.audio.current_se if hasattr(engine.audio, "current_se") else None,
            "voice": engine.audio.current_voice if hasattr(engine.audio, "current_voice") else None,
        }
        return RenderScene(
            background=background,
            cg=cg,
            characters=characters,
            dialogue_box=dialogue_box,
            camera=camera,
            effects=[effect.__dict__ for effect in effects],
            audio=audio,
            choices=choices,
        )

    @staticmethod
    def _build_background(engine: GalGameEngine) -> RenderBackground:
        current = engine.background.current
        if current is None:
            return RenderBackground()
        return RenderBackground(
            path=current.path,
            overlay_color=current.overlay_color,
            transparency=current.transparency,
            extra=current.extra,
        )

    @staticmethod
    def _build_cg(engine: GalGameEngine) -> RenderCG | None:
        state = engine.cg.current
        if state is None:
            return None
        return RenderCG(
            cg_id=state.cg_id,
            path=state.path,
            layer=state.layer,
            scale=state.scale,
            visible=state.visible,
            extra=state.extra,
        )

    @staticmethod
    def _build_characters(engine: GalGameEngine) -> list[RenderCharacter]:
        characters: list[RenderCharacter] = []
        for state in engine.characters.characters.values():
            characters.append(
                RenderCharacter(
                    character_id=state.character_id,
                    position=state.position,
                    expression=state.expression,
                    outfit=state.outfit or "default",
                    transparency=state.transparency,
                    visible=state.visible,
                    portrait_path=SceneAdapter._resolve_portrait(engine, state),
                    rig_path=SceneAdapter._resolve_rig_path(engine, state),
                    rig_format=SceneAdapter._resolve_rig_format(engine, state),
                    extra=state.extra,
                )
            )
        return characters

    @staticmethod
    def _build_dialogue_box(engine: GalGameEngine) -> RenderDialogueBox:
        settings = getattr(engine, "settings", None)
        box_path = getattr(settings, "dialogue_box_path", None) if settings else None
        border_path = getattr(settings, "dialogue_border_path", None) if settings else None
        name_box_path = getattr(settings, "name_box_path", None) if settings else None
        choice_button_path = getattr(settings, "choice_button_path", None) if settings else None
        overlay_color = getattr(settings, "dialogue_overlay_color", None) if settings else None
        position = getattr(settings, "dialogue_position", "bottom") if settings else "bottom"
        font_size = getattr(settings, "dialogue_font_size", 24) or 24
        line_height = getattr(settings, "dialogue_line_height", None)

        speaker = ""
        text = ""
        if engine.current_node is not None:
            frame = engine._current_frame()
            speaker = frame.speaker or ""
            text = frame.text or ""

        return RenderDialogueBox(
            background_path=box_path,
            border_path=border_path,
            name_box_path=name_box_path,
            choice_button_path=choice_button_path,
            overlay_color=overlay_color,
            position=position,
            visible=True,
            speaker=speaker,
            text=text,
            font_size=font_size,
            line_height=line_height,
        )

    @staticmethod
    def _build_camera(engine: GalGameEngine) -> RenderCamera:
        camera = engine.effects.camera
        return RenderCamera(
            position=camera.position,
            zoom=camera.zoom,
            rotation=camera.rotation,
            shake_strength=camera.shake_strength,
        )

    @staticmethod
    def _build_choices(engine: GalGameEngine) -> list[dict[str, Any]]:
        node = engine.current_node
        if node is None:
            return []
        visible = engine._visible_choices(node)
        selected = getattr(engine.choice_layout, "selected_index", 0)
        return [
            {
                "text": choice.get("text"),
                "next": choice.get("next"),
                "selected": index == selected,
            }
            for index, choice in enumerate(visible)
        ]

    @staticmethod
    def _resolve_portrait(engine: GalGameEngine, state: CharacterState) -> str | None:
        if not engine.resources or not engine.resources.characters.has(state.character_id):
            return None
        resolved = ResourceResolver(engine.resources).character_portrait(
            state.character_id, state.expression, state.outfit
        )
        return str(resolved) if resolved is not None else None

    @staticmethod
    def _resolve_rig_path(engine: GalGameEngine, state: CharacterState) -> str | None:
        if not engine.resources or not engine.resources.characters.has(state.character_id):
            return None
        resolved = ResourceResolver(engine.resources).rig_path(state.character_id)
        return str(resolved) if resolved is not None else None

    @staticmethod
    def _resolve_rig_format(engine: GalGameEngine, state: CharacterState) -> str:
        if not engine.resources or not engine.resources.characters.has(state.character_id):
            return "static"
        resource = engine.resources.characters.get(state.character_id)
        return getattr(resource, "model_format", "static") or "static"
