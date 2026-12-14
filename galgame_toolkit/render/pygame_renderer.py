"""pygame 简易预览后端。

图层绘制顺序：背景 → CG → 角色（2D 部件分层）→ 对话框底图 → 边框 → 名字框 → 选项按钮。
真实图片解码由后端 ImageCache 负责；素材缺失时绘制占位矩形。
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from .image_cache import ImageCache
from .renderer import Renderer
from .scene import RenderCharacter, RenderDialogueBox, RenderScene
from .text_layout import layout_dialogue
from ..rig import PartPose


class PygameRenderer(Renderer):
    """可切换的 pygame 预览渲染器。"""

    def __init__(self, width: int = 1280, height: int = 720, title: str = "Galgame Preview"):
        self.width = width
        self.height = height
        self.title = title
        self._pygame: Any | None = None
        self._screen: Any | None = None
        self._fonts: dict[int, Any] = {}
        self._initialized = False
        self.images = ImageCache()

    def setup(self, scene: RenderScene) -> None:
        pygame = self._import_pygame()
        self._pygame = pygame
        pygame.init()
        self._screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption(self.title)
        self._fonts = {}
        self._initialized = True

    def render(self, scene: RenderScene) -> None:
        if not self._initialized:
            self.setup(scene)

        pygame = self._pygame
        screen = self._screen
        if pygame is None or screen is None:
            return

        screen.fill((24, 27, 32))
        self._render_background(pygame, screen, scene.background)
        self._render_cg(pygame, screen, scene)
        self._render_characters(pygame, screen, scene.characters, scene)
        self._render_dialogue(pygame, screen, scene.dialogue_box, scene)
        pygame.display.flip()

    def teardown(self) -> None:
        if self._pygame is not None:
            self._pygame.quit()
        self._screen = None
        self._fonts = {}
        self._initialized = False
        self.images.clear()

    # ---------- 背景 / CG ----------

    def _render_background(self, pygame: Any, screen: Any, background: Any) -> None:
        color = self._parse_color(background.overlay_color, (58, 68, 82))
        pygame.draw.rect(screen, color, pygame.Rect(0, 0, self.width, self.height))
        if background.path:
            self._blit_image(pygame, screen, background.path, (0, 0), (self.width, self.height), "背景")

    def _render_cg(self, pygame: Any, screen: Any, scene: RenderScene) -> None:
        cg = scene.cg
        if cg is None or not cg.visible or not cg.path:
            return
        scale = cg.scale * scene.camera.zoom
        target_w = max(1, round(self.width * scale))
        target_h = max(1, round(self.height * scale))
        x = (self.width - target_w) // 2 + scene.camera.position[0]
        y = (self.height - target_h) // 2 + scene.camera.position[1]
        self._blit_image(pygame, screen, cg.path, (x, y), (target_w, target_h), cg.cg_id)

    # ---------- 角色 ----------

    def _render_characters(self, pygame: Any, screen: Any, characters: list[RenderCharacter], scene: RenderScene) -> None:
        slots = {"left": 220, "center": self.width // 2, "right": self.width - 220}
        camera = scene.camera
        for character in characters:
            if not character.visible:
                continue
            anchor_x = slots.get(character.position, self.width // 2) + camera.position[0]
            anchor_y = self.height // 2 + camera.position[1]
            poses: list[PartPose] = character.extra.get("poses", [])
            drawable = [pose for pose in poses if pose.image_path]
            if poses and drawable:
                self._render_rig_parts(pygame, screen, poses, anchor_x, anchor_y, camera)
            else:
                self._render_portrait(pygame, screen, character, anchor_x, anchor_y)

    def _render_portrait(self, pygame: Any, screen: Any, character: RenderCharacter, anchor_x: int, anchor_y: int) -> None:
        box = pygame.Rect(anchor_x - 120, anchor_y - 180, 240, 360)
        if character.portrait_path:
            self._blit_image(pygame, screen, character.portrait_path, box.topleft, box.size, character.character_id)
        else:
            pygame.draw.rect(screen, (176, 148, 196), box, border_radius=24)

    def _render_rig_parts(
        self,
        pygame: Any,
        screen: Any,
        poses: list[PartPose],
        anchor_x: int,
        anchor_y: int,
        camera: Any,
    ) -> None:
        shake = camera.shake_strength if camera.shake_strength > 0 else 0
        for pose in sorted(poses, key=lambda item: item.depth):
            if not pose.visible:
                continue
            dx = random.randint(-shake, shake) if shake else 0
            dy = random.randint(-shake, shake) if shake else 0
            x = round(anchor_x + pose.position[0] + dx)
            y = round(anchor_y + pose.position[1] + dy)
            if not pose.image_path:
                pygame.draw.rect(screen, (176, 148, 196), pygame.Rect(x - 60, y - 90, 120, 180), border_radius=16)
                continue
            self._blit_part(pygame, screen, pose, (x, y), camera.zoom, camera.rotation)

    def _blit_part(
        self,
        pygame: Any,
        screen: Any,
        pose: PartPose,
        topleft: tuple[int, int],
        camera_zoom: float,
        camera_rotation: float,
    ) -> None:
        entry = self.images.get(Path(pose.image_path))
        if not entry.exists:
            entry.missing = True
            pygame.draw.rect(screen, (90, 96, 108), pygame.Rect(topleft[0], topleft[1], 120, 180), border_radius=16)
            return

        if entry.backend_image is None:
            entry.backend_image = pygame.image.load(str(entry.path)).convert_alpha()
        image = entry.backend_image

        scale_x = pose.scale[0] * camera_zoom
        scale_y = pose.scale[1] * camera_zoom
        if abs(scale_x - 1.0) > 1e-3 or abs(scale_y - 1.0) > 1e-3:
            target_w = max(1, round(image.get_width() * scale_x))
            target_h = max(1, round(image.get_height() * scale_y))
            image = pygame.transform.smoothscale(image, (target_w, target_h))

        rotation = camera_rotation + pose.rotation
        if abs(rotation) > 1e-3:
            image = pygame.transform.rotate(image, -rotation)

        alpha = max(0, min(255, round(pose.opacity * 255 / 100)))
        image.set_alpha(alpha)
        screen.blit(image, topleft)

    # ---------- 对话框 / 选项 ----------

    def _render_dialogue(self, pygame: Any, screen: Any, box: RenderDialogueBox, scene: RenderScene) -> None:
        if not box.visible:
            return
        box_height = 180
        box_rect = pygame.Rect(24, self.height - box_height - 24, self.width - 48, box_height)
        overlay = self._parse_color(box.overlay_color, (17, 24, 39))

        pygame.draw.rect(screen, overlay, box_rect, border_radius=20)
        if box.background_path:
            self._blit_image(pygame, screen, box.background_path, box_rect.topleft, box_rect.size, "对话框底图")
        if box.border_path:
            self._blit_image(pygame, screen, box.border_path, box_rect.topleft, box_rect.size, "对话框边框")

        if box.name_box_path:
            name_rect = pygame.Rect(box_rect.x + 24, box_rect.y - 36, 220, 44)
            self._blit_image(pygame, screen, box.name_box_path, name_rect.topleft, name_rect.size, "名字框")

        self._render_speaker(pygame, screen, box, box_rect)
        self._render_dialogue_text(pygame, screen, box, box_rect)
        self._render_choices(pygame, screen, scene.choices, box_rect, box.choice_button_path)

    def _render_choices(
        self,
        pygame: Any,
        screen: Any,
        choices: list[dict[str, Any]],
        box_rect: Any,
        button_path: str | None,
    ) -> None:
        if not choices:
            return
        button_w = 320
        button_h = 44
        gap = 12
        total_height = len(choices) * button_h + (len(choices) - 1) * gap
        start_y = box_rect.y - gap - total_height

        for index, choice in enumerate(choices):
            rect = pygame.Rect(box_rect.x + 24, start_y + index * (button_h + gap), button_w, button_h)
            selected = bool(choice.get("selected", False))
            fill = (210, 180, 230) if selected else (60, 68, 82)
            pygame.draw.rect(screen, fill, rect, border_radius=14)
            pygame.draw.rect(screen, (24, 27, 32), rect, width=2, border_radius=14)
            if button_path:
                self._blit_image(pygame, screen, button_path, rect.topleft, rect.size, "选项按钮")
            self._render_choice_text(pygame, screen, str(choice.get("text") or ""), rect, selected)

    def _font_for(self, size: int) -> Any | None:
        pygame = self._pygame
        if pygame is None:
            return None
        size = max(8, int(size))
        if size not in self._fonts:
            self._fonts[size] = pygame.font.SysFont(None, size)
        return self._fonts[size]

    def _render_speaker(self, pygame: Any, screen: Any, box: RenderDialogueBox, box_rect: Any) -> None:
        if not box.speaker:
            return
        font = self._font_for(box.font_size)
        if font is None:
            return
        name_rect = pygame.Rect(box_rect.x + 24, box_rect.y - 36, 220, 44)
        label = font.render(box.speaker, True, (30, 24, 36))
        screen.blit(label, (name_rect.x + 12, name_rect.y + (name_rect.height - label.get_height()) // 2))

    def _render_dialogue_text(self, pygame: Any, screen: Any, box: RenderDialogueBox, box_rect: Any) -> None:
        font = self._font_for(box.font_size)
        if font is None:
            return
        margin = 24
        inner_w = box_rect.width - margin * 2
        max_chars = max(8, round(inner_w / (box.font_size * 0.55)))
        layout = layout_dialogue(box.text, box.font_size, box.line_height, max_chars)
        if not layout.lines:
            return
        x = box_rect.x + margin
        y = box_rect.y + 18
        color = (235, 238, 242)
        for line in layout.lines:
            label = font.render(line, True, color)
            screen.blit(label, (x, y))
            y += layout.line_height

    def _render_choice_text(self, pygame: Any, screen: Any, text: str, rect: Any, selected: bool) -> None:
        font = self._font_for(24)
        if font is None:
            return
        color = (30, 24, 36) if selected else (235, 238, 242)
        label = font.render(text, True, color)
        screen.blit(label, (rect.x + 16, rect.y + (rect.height - label.get_height()) // 2))

    # ---------- 公共工具 ----------

    def _blit_image(
        self,
        pygame: Any,
        screen: Any,
        relative_path: str,
        position: tuple[int, int],
        size: tuple[int, int],
        label: str,
    ) -> None:
        entry = self.images.get(Path(relative_path))
        if not entry.exists:
            entry.missing = True
            pygame.draw.rect(screen, (90, 96, 108), pygame.Rect(position[0], position[1], size[0], size[1]), border_radius=16)
            return

        if entry.backend_image is None:
            entry.backend_image = pygame.image.load(str(entry.path)).convert_alpha()
        image = pygame.transform.smoothscale(entry.backend_image, size)
        screen.blit(image, position)

    @staticmethod
    def _parse_color(value: str | None, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
        if not value or not value.startswith("#") or len(value) != 7:
            return fallback
        try:
            return (
                int(value[1:3], 16),
                int(value[3:5], 16),
                int(value[5:7], 16),
            )
        except ValueError:
            return fallback

    @staticmethod
    def _import_pygame() -> Any:
        try:
            import pygame  # type: ignore
        except ImportError as exc:
            raise RuntimeError("未安装 pygame；可使用 NullRenderer，或安装 pygame 后再运行预览。") from exc
        return pygame
