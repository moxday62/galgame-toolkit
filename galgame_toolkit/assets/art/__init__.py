"""美术素材规格、占位图、边框策略与素材管线。"""

from .border_policy import BorderPolicy, BorderReport
from .comfy_generator import ComfyUIGeneratorBackend
from .comfy_probe import ComfyUICapability, ComfyUIProbe
from .generator import GenerateRequest, GenerateResult, ImageGeneratorBackend, NullImageGeneratorBackend
from .matting import ComfyUIBackend, LargeModelMattingBackend, MattingBackend, MattingResult, NullMattingBackend, RembgBackend
from .matting_registry import ManualMaskBackend, MattingBackendProfile, MattingBackendRegistry, OnlineApiBackend
from .nano_banana_generator import (
    NanoBananaGeneratorBackend,
    NanoBananaProfile,
    get_nano_banana_profile,
)
from .procedural_generator import (
    ProceduralEngineAdapter,
    ProceduralGeneratorBackend,
)
from .pipeline import ArtPipeline, ArtPipelineReport
from .placeholders import placeholder_background_svg, placeholder_character_svg, write_placeholder
from .pixelize import PixelizeResult, hex_to_rgb, pixelize_array, pixelize_image
from .vision_adapters import (
    VisionAdapterProfile,
    get_vision_adapter,
    list_vision_adapters,
    vision_adapter_summary,
)
from .spec import (
    AudioArtSpec,
    BackgroundArtSpec,
    BorderCleaningRule,
    CharacterArtSpec,
    CropFrame,
    OutfitVariant,
    PortraitVariant,
)

__all__ = [
    "CharacterArtSpec",
    "OutfitVariant",
    "PortraitVariant",
    "BackgroundArtSpec",
    "AudioArtSpec",
    "CropFrame",
    "BorderCleaningRule",
    "ArtPipeline",
    "ArtPipelineReport",
    "BorderPolicy",
    "BorderReport",
    "MattingBackend",
    "MattingResult",
    "NullMattingBackend",
    "ComfyUIBackend",
    "RembgBackend",
    "LargeModelMattingBackend",
    "ComfyUICapability",
    "ComfyUIProbe",
    "MattingBackendProfile",
    "MattingBackendRegistry",
    "OnlineApiBackend",
    "ManualMaskBackend",
    "VisionAdapterProfile",
    "get_vision_adapter",
    "list_vision_adapters",
    "vision_adapter_summary",
    "GenerateRequest",
    "GenerateResult",
    "ImageGeneratorBackend",
    "NullImageGeneratorBackend",
    "ComfyUIGeneratorBackend",
    "NanoBananaGeneratorBackend",
    "ProceduralGeneratorBackend",
    "ProceduralEngineAdapter",
    "NanoBananaProfile",
    "get_nano_banana_profile",
    "placeholder_character_svg",
    "placeholder_background_svg",
    "write_placeholder",
    "PixelizeResult",
    "pixelize_image",
    "pixelize_array",
    "hex_to_rgb",
]
