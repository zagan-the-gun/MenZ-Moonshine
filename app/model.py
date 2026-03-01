"""
Moonshine音声認識モデルモジュール
"""

import logging
import os
import sys
from pathlib import Path
from typing import Any, Optional

import numpy as np


MOONSHINE_IMPORT_ERROR = None
try:
    from moonshine_voice import ModelArch, Transcriber, get_model_for_language

    MOONSHINE_AVAILABLE = True
except Exception as e:
    Transcriber = None
    ModelArch = None
    get_model_for_language = None
    MOONSHINE_AVAILABLE = False
    MOONSHINE_IMPORT_ERROR = e


class MoonshineModel:
    """Moonshine音声認識モデルのラッパークラス"""

    def __init__(self, config):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.transcriber = None
        self.model_path = None
        self.model_arch = None

        if not MOONSHINE_AVAILABLE:
            pyver = f"{sys.version_info.major}.{sys.version_info.minor}"
            detail = str(MOONSHINE_IMPORT_ERROR) if MOONSHINE_IMPORT_ERROR else "unknown error"
            raise RuntimeError(
                "moonshine-voice の読み込みに失敗しました。"
                " Python 3.10 以上を使用してください。"
                f" (現在: Python {pyver}, 詳細: {detail})"
            )

        self._load_model()

    def _load_model(self):
        self.model_path, self.model_arch = self._resolve_model_info()
        model_arch_enum = self._to_model_arch(self.model_arch)
        self.logger.info(f"Moonshineモデルをロード中: path={self.model_path}, arch={self.model_arch}")

        options = self.config.model_options
        self.transcriber = Transcriber(
            model_path=self.model_path,
            model_arch=model_arch_enum,
            update_interval=self.config.update_interval,
            options=options if options else None,
        )
        self.logger.info("Moonshineモデルのロードが完了しました")

    def _to_model_arch(self, model_arch_value):
        """intまたはModelArchをModelArchへ正規化"""
        if isinstance(model_arch_value, int):
            try:
                return ModelArch(model_arch_value)
            except ValueError as e:
                raise RuntimeError(f"不正な model_arch 値です: {model_arch_value}") from e
        return model_arch_value

    def _resolve_model_info(self) -> tuple[str, int]:
        if self.config.model_path and self.config.model_arch is not None:
            return self.config.model_path, self.config.model_arch

        env_path = os.getenv("MOONSHINE_MODEL_PATH")
        env_arch = os.getenv("MOONSHINE_MODEL_ARCH")
        if env_path and env_arch:
            return env_path, int(env_arch)

        self.logger.info("model_path/model_arch未設定のため、Moonshineモデルを自動取得します")
        return self._download_model_with_library()

    def _has_non_ascii(self, value: str) -> bool:
        try:
            value.encode("ascii")
            return False
        except UnicodeEncodeError:
            return True

    def _effective_cache_dir(self) -> Path:
        configured = Path(self.config.cache_dir).expanduser()
        if sys.platform.startswith("win"):
            configured_str = str(configured.resolve() if configured.exists() else configured)
            if self._has_non_ascii(configured_str):
                local_app_data = os.environ.get("LOCALAPPDATA")
                if local_app_data:
                    fallback = Path(local_app_data) / "MenZ-Moonshine" / "models"
                else:
                    fallback = Path("C:/MenZ-Moonshine/models")
                self.logger.warning(
                    "Windowsで非ASCIIパスのため、モデルキャッシュ先を変更します: %s",
                    fallback,
                )
                return fallback
        return configured

    def _download_model_with_library(self) -> tuple[str, int]:
        cache_dir = self._effective_cache_dir()
        cache_dir.mkdir(parents=True, exist_ok=True)
        os.environ["MOONSHINE_VOICE_CACHE"] = str(cache_dir.resolve())

        language = self.config.language
        self.logger.info(
            "モデル取得: get_model_for_language(language=%s, cache=%s)",
            language,
            cache_dir,
        )
        model_path, model_arch = get_model_for_language(wanted_language=language)
        if not model_path or model_arch is None:
            raise RuntimeError(
                "Moonshineモデル情報の取得に失敗しました。"
                "config.ini の [model] に model_path と model_arch を指定してください。"
            )
        model_path = str(Path(model_path))
        if not Path(model_path).exists():
            raise RuntimeError(f"取得したモデルパスが存在しません: {model_path}")
        return model_path, model_arch

    def _extract_text_from_result(self, result: Any) -> str:
        if result is None:
            return ""

        if isinstance(result, str):
            return result.strip()

        if isinstance(result, dict):
            for key in ("text", "transcript", "result"):
                value = result.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
            return ""

        if isinstance(result, (list, tuple)):
            texts = []
            for item in result:
                if isinstance(item, str):
                    t = item.strip()
                elif isinstance(item, dict):
                    t = str(item.get("text", "")).strip()
                else:
                    t = str(getattr(item, "text", "")).strip()
                if t:
                    texts.append(t)
            return " ".join(texts).strip()

        # Transcript構造（result.lines）を優先的に解釈
        lines = getattr(result, "lines", None)
        if lines:
            texts = []
            for line in lines:
                t = str(getattr(line, "text", "")).strip()
                if t:
                    texts.append(t)
            return " ".join(texts).strip()

        text = getattr(result, "text", None)
        if isinstance(text, str):
            return text.strip()

        return ""

    def transcribe_audio_segment(self, audio: np.ndarray, sample_rate: Optional[int] = None) -> str:
        """音声セグメントを認識"""
        if sample_rate is None:
            sample_rate = self.config.sample_rate

        if audio is None or len(audio) == 0:
            return ""

        try:
            audio_f32 = np.asarray(audio, dtype=np.float32)
            result = self.transcriber.transcribe_without_streaming(audio_f32, sample_rate)
            text = self._extract_text_from_result(result)

            if self.config.show_debug:
                self.logger.debug(f"Moonshine認識結果: {text}")
            return text
        except Exception as e:
            self.logger.error(f"音声認識エラー: {e}", exc_info=True)
            return ""

    def cleanup(self):
        self.logger.info("モデルリソースをクリーンアップ中...")
        self.transcriber = None
        self.logger.info("クリーンアップ完了")
