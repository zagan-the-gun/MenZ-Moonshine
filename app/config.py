"""
設定管理モジュール
config.iniファイルから設定を読み込み、モデルやクライアントに提供します。
"""

import configparser
import os
from typing import Optional


class MoonshineConfig:
    """Moonshine音声認識システムの設定を管理するクラス"""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or "config.ini"
        self.config = configparser.ConfigParser()
        self._set_defaults()

        if os.path.exists(self.config_path):
            self.config.read(self.config_path, encoding="utf-8")

    def _set_defaults(self):
        self.config["mode"] = {
            "enable_network": "true",
            "enable_microphone": "false",
        }

        self.config["microphone"] = {
            "device_id": "0",
            "speaker": "moonshine_user",
            "show_level": "true",
            "send_to_websocket": "false",
        }

        self.config["model"] = {
            "cache_dir": "./models",
            "language": "ja",
            "model_path": "",
            "model_arch": "",
            "options": "max_tokens_per_second=13.0",
        }

        self.config["audio"] = {
            "sample_rate": "16000",
            "chunk_size": "1024",
            "frame_duration_ms": "30",
        }

        self.config["silero_vad"] = {
            "threshold": "0.05",
            "min_speech_duration_ms": "10",
            "min_silence_duration_ms": "500",
        }

        self.config["recognizer"] = {
            "min_audio_level": "0.001",
            "pause_threshold": "0.8",
            "phrase_threshold": "0.3",
            "max_duration": "30.0",
            "pre_speech_padding_ms": "300",
            "post_speech_padding_ms": "150",
            "update_interval": "0.5",
        }

        self.config["websocket"] = {
            "host": "127.0.0.1",
            "port": "50001",
        }

        self.config["filtering"] = {
            "min_length": "2",
            "exclude_whitespace_only": "true",
        }

        self.config["debug"] = {
            "show_debug": "true",
            "show_transcription": "true",
        }

        self.config["queue"] = {
            "max_size": "100",
        }

    @classmethod
    def from_ini(cls, config_path: str) -> "MoonshineConfig":
        return cls(config_path)

    @property
    def enable_network(self) -> bool:
        return self.config.getboolean("mode", "enable_network")

    @property
    def enable_microphone(self) -> bool:
        return self.config.getboolean("mode", "enable_microphone")

    @property
    def microphone_device_id(self) -> str:
        return self.config.get("microphone", "device_id")

    @property
    def microphone_speaker(self) -> str:
        return self.config.get("microphone", "speaker")

    @property
    def microphone_show_level(self) -> bool:
        return self.config.getboolean("microphone", "show_level")

    @property
    def microphone_send_to_websocket(self) -> bool:
        return self.config.getboolean("microphone", "send_to_websocket")

    @property
    def cache_dir(self) -> str:
        return self.config.get("model", "cache_dir")

    @property
    def language(self) -> str:
        return self.config.get("model", "language")

    @property
    def model_path(self) -> Optional[str]:
        value = self.config.get("model", "model_path", fallback="").strip()
        return value or None

    @property
    def model_arch(self) -> Optional[int]:
        value = self.config.get("model", "model_arch", fallback="").strip()
        if not value:
            return None
        return int(value)

    @property
    def model_options(self) -> dict:
        """key=value,key2=value2 形式を辞書化"""
        raw = self.config.get("model", "options", fallback="").strip()
        options = {}
        if not raw:
            return options

        for item in raw.split(","):
            token = item.strip()
            if not token or "=" not in token:
                continue
            key, val = token.split("=", 1)
            options[key.strip()] = val.strip()
        return options

    @property
    def sample_rate(self) -> int:
        return self.config.getint("audio", "sample_rate")

    @property
    def chunk_size(self) -> int:
        return self.config.getint("audio", "chunk_size")

    @property
    def frame_duration_ms(self) -> int:
        return self.config.getint("audio", "frame_duration_ms")

    @property
    def vad_threshold(self) -> float:
        return self.config.getfloat("silero_vad", "threshold")

    @property
    def min_speech_duration_ms(self) -> int:
        return self.config.getint("silero_vad", "min_speech_duration_ms")

    @property
    def min_silence_duration_ms(self) -> int:
        return self.config.getint("silero_vad", "min_silence_duration_ms")

    @property
    def min_audio_level(self) -> float:
        return self.config.getfloat("recognizer", "min_audio_level")

    @property
    def pause_threshold(self) -> float:
        return self.config.getfloat("recognizer", "pause_threshold")

    @property
    def phrase_threshold(self) -> float:
        return self.config.getfloat("recognizer", "phrase_threshold")

    @property
    def max_duration(self) -> float:
        return self.config.getfloat("recognizer", "max_duration")

    @property
    def pre_speech_padding_ms(self) -> int:
        return self.config.getint("recognizer", "pre_speech_padding_ms")

    @property
    def post_speech_padding_ms(self) -> int:
        return self.config.getint("recognizer", "post_speech_padding_ms")

    @property
    def update_interval(self) -> float:
        return self.config.getfloat("recognizer", "update_interval")

    @property
    def websocket_host(self) -> str:
        return self.config.get("websocket", "host")

    @property
    def websocket_port(self) -> int:
        return self.config.getint("websocket", "port")

    @property
    def min_length(self) -> int:
        return self.config.getint("filtering", "min_length")

    @property
    def exclude_whitespace_only(self) -> bool:
        return self.config.getboolean("filtering", "exclude_whitespace_only")

    @property
    def show_debug(self) -> bool:
        return self.config.getboolean("debug", "show_debug")

    @property
    def show_transcription(self) -> bool:
        return self.config.getboolean("debug", "show_transcription")

    @property
    def queue_max_size(self) -> int:
        return self.config.getint("queue", "max_size")

    def save(self, config_path: Optional[str] = None):
        save_path = config_path or self.config_path
        with open(save_path, "w", encoding="utf-8") as f:
            self.config.write(f)
