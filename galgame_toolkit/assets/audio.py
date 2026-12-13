from __future__ import annotations

from typing import Any


class AudioManager:
    """音频播放接口。

    当前版本使用日志/回调占位；正式接入时可替换为 pygame.mixer、
    Web Audio API 或其他引擎音频系统。
    """

    def __init__(self, logger: Any | None = None):
        self.logger = logger or print
        self.current_bgm: str | None = None
        self.current_se: str | None = None
        self.current_voice: str | None = None
        self.bgm_volume: float = 1.0
        self.se_volume: float = 1.0
        self.voice_volume: float = 1.0

    def play_bgm(self, path: str, loop: bool = True, volume: float = 1.0) -> None:
        self.current_bgm = path
        self.bgm_volume = volume
        self.logger(f"[BGM] play={path}, loop={loop}, volume={volume}")

    def stop_bgm(self) -> None:
        self.logger("[BGM] stop")
        self.current_bgm = None

    def play_se(self, path: str, volume: float = 1.0) -> None:
        self.current_se = path
        self.se_volume = volume
        self.logger(f"[SE] play={path}, volume={volume}")

    def play_voice(self, path: str, volume: float = 1.0) -> None:
        self.current_voice = path
        self.voice_volume = volume
        self.logger(f"[Voice] play={path}, volume={volume}")

    def set_bgm_volume(self, volume: float) -> None:
        self.bgm_volume = max(0.0, min(1.0, volume))

    def set_se_volume(self, volume: float) -> None:
        self.se_volume = max(0.0, min(1.0, volume))

    def set_voice_volume(self, volume: float) -> None:
        self.voice_volume = max(0.0, min(1.0, volume))

    def describe(self) -> dict[str, Any]:
        return {
            "current_bgm": self.current_bgm,
            "current_se": self.current_se,
            "current_voice": self.current_voice,
            "bgm_volume": self.bgm_volume,
            "se_volume": self.se_volume,
            "voice_volume": self.voice_volume,
        }

    @classmethod
    def default(cls, logger: Any | None = None) -> "AudioManager":
        return cls(logger=logger)
