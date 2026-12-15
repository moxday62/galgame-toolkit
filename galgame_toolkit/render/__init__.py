"""图形渲染接口层。"""

from .adapter import SceneAdapter
from .asset_probe import AssetProbe, AssetProbeReport, create_minimal_png
from .contract import SceneBuilder, SceneSource
from .backend_profiles import BackendProfile, backend_selection_summary, get_backend_profile, list_backend_profiles
from .backend_registry import CharacterBackendRegistry
from .character_backend import CharacterBackend, Rig2DBackend, StaticSpriteBackend
from .image_cache import ImageCache, ImageEntry
from .loop import RenderLoop
from .pygame_renderer import PygameRenderer
from .renderer import NullRenderer, Renderer
from .scene import RenderBackground, RenderCG, RenderCamera, RenderCharacter, RenderDialogueBox, RenderScene
from .text_layout import (
    ALIGNMENTS,
    DialogueLayout,
    TextBox,
    layout_dialogue,
    layout_text,
    wrap_text,
)

__all__ = [
    "Renderer",
    "NullRenderer",
    "PygameRenderer",
    "RenderScene",
    "RenderCharacter",
    "RenderBackground",
    "RenderDialogueBox",
    "RenderCamera",
    "RenderCG",
    "SceneAdapter",
    "SceneSource",
    "SceneBuilder",
    "AssetProbe",
    "AssetProbeReport",
    "ImageCache",
    "ImageEntry",
    "CharacterBackend",
    "StaticSpriteBackend",
    "Rig2DBackend",
    "CharacterBackendRegistry",
    "BackendProfile",
    "list_backend_profiles",
    "get_backend_profile",
    "backend_selection_summary",
    "create_minimal_png",
    "RenderLoop",
    "DialogueLayout",
    "layout_dialogue",
    "layout_text",
    "TextBox",
    "ALIGNMENTS",
    "wrap_text",
]
