"""
MCPクライアントモジュール

zagaroidサーバーに接続してJSON-RPC 2.0通信を行います。
"""

import asyncio
import base64
import json
import logging
import time
from typing import Optional

import numpy as np
import websockets

from .config import MoonshineConfig
from .jsonrpc_handler import JSONRPCHandler


class MCPClient:
    """MCPクライアントクラス（双方向通信対応）"""

    def __init__(
        self,
        config: MoonshineConfig,
        model,
        jsonrpc_handler: JSONRPCHandler,
        recognition_queue=None,
    ):
        self.config = config
        self.model = model
        self.jsonrpc_handler = jsonrpc_handler
        self.recognition_queue = recognition_queue
        self.logger = logging.getLogger(__name__)

        self.websocket: Optional[websockets.WebSocketClientProtocol] = None
        self.running = False
        self.reconnect_delay = 3
        self.max_reconnect_delay = 60

        self.stats = {
            "start_time": time.time(),
            "total_requests": 0,
            "total_notifications": 0,
            "total_errors": 0,
            "reconnect_count": 0,
            "last_connected": None,
        }

    async def start_client(self, shutdown_event=None):
        try:
            self.logger.info("MenZ-Moonshine MCPクライアントを開始します...")
            uri = f"ws://{self.config.websocket_host}:{self.config.websocket_port}/"
            self.logger.info(f"接続先: {uri}")

            self.running = True
            current_delay = self.reconnect_delay

            while self.running:
                try:
                    self.logger.info(f"zagaroidサーバーに接続中: {uri}")

                    async with websockets.connect(
                        uri,
                        max_size=None,
                        ping_interval=30,
                        ping_timeout=60,
                    ) as websocket:
                        self.websocket = websocket
                        self.stats["last_connected"] = time.time()
                        current_delay = self.reconnect_delay

                        self.logger.info("zagaroidサーバーに接続しました")

                        connect_msg = {
                            "jsonrpc": "2.0",
                            "method": "notifications/subtitle",
                            "params": {
                                "text": "MenZ-Moonshine接続完了",
                                "speaker": "moonshine",
                                "type": "system",
                                "language": self.config.language,
                            },
                        }
                        await websocket.send(json.dumps(connect_msg, ensure_ascii=False))

                        if shutdown_event:
                            done, pending = await asyncio.wait(
                                [
                                    asyncio.create_task(self._message_loop(websocket)),
                                    asyncio.create_task(shutdown_event.wait()),
                                ],
                                return_when=asyncio.FIRST_COMPLETED,
                            )
                            for task in pending:
                                task.cancel()
                                try:
                                    await task
                                except asyncio.CancelledError:
                                    pass
                        else:
                            await self._message_loop(websocket)

                        if not self.running:
                            self.logger.info("クライアントを正常に停止しました")
                            break

                except websockets.exceptions.ConnectionClosed:
                    self.logger.warning("zagaroidサーバーとの接続が切断されました")
                except Exception as e:
                    self.logger.error(f"接続エラー: {e}")
                    self.stats["reconnect_count"] += 1
                finally:
                    self.websocket = None

                if self.running:
                    self.logger.info(f"{current_delay}秒後に再接続を試みます...")
                    if shutdown_event:
                        sleep_task = asyncio.create_task(asyncio.sleep(current_delay))
                        shutdown_task = asyncio.create_task(shutdown_event.wait())
                        done, pending = await asyncio.wait(
                            [sleep_task, shutdown_task],
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        for task in pending:
                            task.cancel()
                            try:
                                await task
                            except asyncio.CancelledError:
                                pass
                        if shutdown_event.is_set():
                            break
                    else:
                        await asyncio.sleep(current_delay)
                    current_delay = min(current_delay * 2, self.max_reconnect_delay)
        finally:
            self.stop_client()

    async def _message_loop(self, websocket):
        try:
            async for message in websocket:
                try:
                    await self._process_message(websocket, message)
                except Exception as e:
                    self.logger.error(f"メッセージ処理エラー: {e}", exc_info=True)
                    self.stats["total_errors"] += 1
        except websockets.exceptions.ConnectionClosed:
            self.logger.info("接続が切断されました")
            raise

    async def _process_message(self, websocket, message: str):
        try:
            data = json.loads(message)
        except json.JSONDecodeError as e:
            self.logger.error(f"無効なJSONフォーマット: {e}")
            return

        if not self.jsonrpc_handler.is_jsonrpc_request(data):
            self.logger.debug("非JSON-RPCメッセージを受信（無視）")
            return

        method = data.get("method")
        self.logger.info(f"JSON-RPCリクエスト受信: method={method}")
        self.stats["total_requests"] += 1

        if method == "recognize_audio" and self.recognition_queue:
            await self._enqueue_recognition_request(data)
            return

        notification = await self.jsonrpc_handler.handle_request(data)
        if notification:
            await websocket.send(json.dumps(notification, ensure_ascii=False))
            self.stats["total_notifications"] += 1

    async def _enqueue_recognition_request(self, request: dict):
        params = request.get("params", {})
        if "speaker" not in params or "audio_data" not in params:
            self.logger.warning("必須パラメータが不足しています")
            return

        try:
            speaker = params["speaker"]
            audio_data_b64 = params["audio_data"]
            sample_rate = int(params.get("sample_rate", self.config.sample_rate))

            pcm_bytes = base64.b64decode(audio_data_b64)
            pcm16 = np.frombuffer(pcm_bytes, dtype=np.int16)
            audio_f32 = pcm16.astype(np.float32) / 32767.0
            duration = len(audio_f32) / sample_rate

            if duration < 0.5:
                self.logger.info(f"音声が短すぎるためキュー追加をスキップ: speaker={speaker}, duration={duration:.2f}s")
                return

            if self.recognition_queue.full():
                self.logger.warning(f"キューが満杯です。リクエストを破棄します: speaker={speaker}")
                return

            priority = 1
            timestamp = time.time()
            request_data = {
                "speaker": speaker,
                "audio_data": audio_f32,
                "sample_rate": sample_rate,
            }
            await self.recognition_queue.put((priority, timestamp, request_data))
            self.logger.info(f"キューに追加: speaker={speaker}, duration={duration:.2f}s, キュー={self.recognition_queue.qsize()}")
        except Exception as e:
            self.logger.error(f"キュー追加エラー: {e}", exc_info=True)

    def stop_client(self):
        self.logger.info("クライアントを停止しています...")
        self.running = False
        if self.websocket and not self.websocket.closed:
            try:
                asyncio.create_task(self.websocket.close())
            except RuntimeError:
                pass
        self.logger.info("クライアントが停止されました")

    def get_stats(self):
        stats = self.stats.copy()
        stats["uptime_seconds"] = time.time() - stats["start_time"]
        stats["connected"] = self.websocket is not None and not self.websocket.closed
        return stats
