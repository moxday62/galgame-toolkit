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

    def restore_state(self, state: dict[str, Any] | None) -> None:
        """从快照还原轨道指向；音量属全局设置，不在此覆盖。

        BGM 是持续轨道，恢复到进入前曲目；SE / 语音为瞬发音效，只回写记录指向，
        不在回滚 / 读档时重播。
        """

        if not state:
            return
        self.current_bgm = state.get("current_bgm")
        self.current_se = state.get("current_se")
        self.current_voice = state.get("current_voice")

    @classmethod
    def default(cls, logger: Any | None = None) -> "AudioManager":
        return cls(logger=logger)
