"""
JSON-RPC 2.0 ハンドラー

zagaroidからのJSON-RPC 2.0リクエストを処理します。
"""

import base64
import logging
from typing import Dict, Optional

import numpy as np


class JSONRPCHandler:
    """JSON-RPC 2.0 リクエスト/レスポンスハンドラー"""

    def __init__(self, model, config):
        self.model = model
        self.config = config
        self.logger = logging.getLogger(__name__)

    def is_jsonrpc_request(self, data: Dict) -> bool:
        return isinstance(data, dict) and data.get("jsonrpc") == "2.0" and "method" in data

    async def handle_request(self, request: Dict) -> Optional[Dict]:
        method = request.get("method")
        params = request.get("params", {})

        try:
            if method == "recognize_audio":
                return await self._handle_recognize_audio(params)
            if method == "notifications/subtitle":
                self.logger.debug(f"字幕通知を受信（無視）: {params.get('text', '')[:50]}")
                return None

            self.logger.warning(f"未対応のメソッド: {method}")
            return None
        except ValueError as e:
            self.logger.error(f"パラメータエラー: {e}")
            return None
        except Exception as e:
            self.logger.error(f"JSON-RPC処理エラー: {e}", exc_info=True)
            return None

    async def _handle_recognize_audio(self, params: Dict) -> Optional[Dict]:
        if "speaker" not in params:
            raise ValueError("Required parameter 'speaker' is missing")
        if "audio_data" not in params:
            raise ValueError("Required parameter 'audio_data' is missing")

        speaker = params["speaker"]
        audio_data_b64 = params["audio_data"]
        sample_rate = int(params.get("sample_rate", self.config.sample_rate))
        audio_format = params.get("format", "pcm16le")

        if audio_format != "pcm16le":
            raise ValueError(f"Unsupported audio format: {audio_format}")

        self.logger.info(f"音声認識リクエスト受信: speaker={speaker}, sample_rate={sample_rate}")
        processed_result = ""

        try:
            pcm_bytes = base64.b64decode(audio_data_b64)
            pcm16 = np.frombuffer(pcm_bytes, dtype=np.int16)
            audio_f32 = pcm16.astype(np.float32) / 32767.0

            duration = len(audio_f32) / sample_rate
            if duration < 0.5:
                self.logger.info(f"音声が短すぎるため空文字列として送信: speaker={speaker}, duration={duration:.2f}s")
            else:
                result = self.model.transcribe_audio_segment(audio_f32, sample_rate=sample_rate)
                if result and result.strip():
                    processed_result = result.strip()
                    if len(processed_result) > 1:
                        processed_result = processed_result[:-1].replace("。", "、") + processed_result[-1]
                    processed_result = processed_result.rstrip("。")
                    self.logger.info(f"認識成功: speaker={speaker}, text={processed_result}")
                else:
                    self.logger.info(f"認識結果なし（空文字列を返す）: speaker={speaker}")
        except Exception as e:
            self.logger.error(f"音声認識エラー（空文字列として送信）: {e}", exc_info=True)
            processed_result = ""

        notification = {
            "jsonrpc": "2.0",
            "method": "notifications/subtitle",
            "params": {
                "text": processed_result,
                "speaker": speaker,
                "type": "subtitle",
                "language": self.config.language,
            },
        }
        return notification
