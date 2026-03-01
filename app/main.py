#!/usr/bin/env python3
"""
MenZ-Moonshine メイン実行ファイル
- network: MCPクライアントとしてzagaroidに接続し、音声認識リクエストを処理
- microphone: マイクからの音声をリアルタイムで認識
"""

import argparse
import asyncio
import json
import logging
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import MoonshineConfig
from app.jsonrpc_handler import JSONRPCHandler
from app.mcp_client import MCPClient
from app.model import MoonshineModel
from app.realtime import RealtimeTranscriber
from app.utils import filter_text


logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

PRIORITY_MICROPHONE = 0
PRIORITY_NETWORK = 1


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="MenZ-Moonshine - Moonshine Voiceベースの音声認識システム",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--list-devices", action="store_true", help="利用可能なマイクデバイスを一覧表示")
    parser.add_argument("--verbose", "-v", action="store_true", help="詳細なログを表示")
    return parser.parse_args()


async def recognition_worker(queue, model, config, mcp_client, shutdown_event):
    logger.info("音声認識ワーカーを開始しました")
    while not shutdown_event.is_set():
        try:
            try:
                priority, timestamp, request_data = await asyncio.wait_for(queue.get(), timeout=0.5)
            except asyncio.TimeoutError:
                continue

            speaker = request_data["speaker"]
            audio_data = request_data["audio_data"]
            sample_rate = request_data.get("sample_rate", config.sample_rate)
            source = "mic" if priority == PRIORITY_MICROPHONE else "network"

            wait_time = time.time() - timestamp
            logger.info(f"音声認識開始: speaker={speaker}, source={source}, 待ち時間={wait_time:.2f}秒, キュー残={queue.qsize()}")

            try:
                start_time = time.time()
                result = model.transcribe_audio_segment(audio_data, sample_rate=sample_rate)
                elapsed = time.time() - start_time
                processed_result = ""

                if result and result.strip():
                    processed_result = result.strip()
                    if len(processed_result) > 1:
                        processed_result = processed_result[:-1].replace("。", "、") + processed_result[-1]
                    processed_result = processed_result.rstrip("。")
                    processed_result = filter_text(
                        processed_result,
                        min_length=config.min_length,
                        exclude_whitespace_only=config.exclude_whitespace_only,
                    )
                    logger.info(f"認識結果: text={processed_result!r}, speaker={speaker}, source={source}, 処理時間={elapsed:.2f}秒")
                else:
                    logger.info(f"認識結果なし（空文字列送信）: speaker={speaker}, source={source}")

                websocket = mcp_client.websocket if mcp_client else None
                if websocket:
                    notification = {
                        "jsonrpc": "2.0",
                        "method": "notifications/subtitle",
                        "params": {
                            "text": processed_result,
                            "speaker": speaker,
                            "type": "subtitle",
                            "language": config.language,
                        },
                    }
                    await websocket.send(json.dumps(notification, ensure_ascii=False))
            except Exception as e:
                logger.error(f"音声認識エラー（空文字列送信）: speaker={speaker}, error={e}", exc_info=True)
            finally:
                queue.task_done()
        except Exception as e:
            logger.error(f"ワーカーエラー: {e}", exc_info=True)

    logger.info("音声認識ワーカーを停止しました")


def list_devices():
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        print("\n利用可能なマイクデバイス:")
        print("=" * 60)
        for i, device in enumerate(devices):
            if device["max_input_channels"] > 0:
                default_mark = "（デフォルト）" if i == sd.default.device[0] else ""
                print(f"[{i}] {device['name']} {default_mark}")
                print(f"    入力チャンネル: {device['max_input_channels']}")
                print(f"    サンプリングレート: {device['default_samplerate']:.0f}Hz")
                print()
        print("=" * 60)
    except ImportError:
        logger.error("sounddeviceがインストールされていません")
        sys.exit(1)


async def run_microphone_mode_async(config, model, device_id, shutdown_event=None, recognition_queue=None):
    logger.info("マイクモード: リアルタイム音声認識を開始します")
    transcriber = RealtimeTranscriber(
        config=config,
        model=model,
        show_level=config.microphone_show_level,
        recognition_queue=recognition_queue,
    )
    await transcriber.start_async(device_id=device_id, stop_event=shutdown_event)


def _setup_signal_handlers(shutdown_event):
    import platform

    if platform.system() == "Windows":
        def windows_signal_handler(signum, frame):
            logger.info("シャットダウンシグナルを受信しました")
            shutdown_event.set()

        signal.signal(signal.SIGINT, windows_signal_handler)
        signal.signal(signal.SIGTERM, windows_signal_handler)
        return "windows"

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, shutdown_event.set)
    return "unix"


def _teardown_signal_handlers(kind):
    import platform

    if kind == "windows":
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        return

    if platform.system() != "Windows":
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.remove_signal_handler(sig)


async def main():
    args = parse_arguments()

    if args.list_devices:
        list_devices()
        return

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    config = MoonshineConfig.from_ini("config.ini")

    modes = []
    if config.enable_network:
        modes.append("ネットワーク")
    if config.enable_microphone:
        modes.append("マイク")
    if not modes:
        logger.error("有効なモードがありません。config.iniを確認してください。")
        sys.exit(1)
    logger.info(f"動作モード: {' + '.join(modes)}モード")

    logger.info("Moonshine音声認識モデルをロード中...")
    model = MoonshineModel(config)
    logger.info("モデルのロードが完了しました")

    try:
        mic_device_id = None
        if config.enable_microphone:
            device_str = config.microphone_device_id
            if device_str == "select":
                temp = RealtimeTranscriber(config, model)
                mic_device_id = temp.select_microphone()
                if mic_device_id is None:
                    logger.error("マイクデバイスが選択されませんでした。")
                    return
            else:
                mic_device_id = int(device_str)

        shutdown_event = asyncio.Event()
        signal_kind = _setup_signal_handlers(shutdown_event)

        queue_max_size = config.queue_max_size
        recognition_queue = asyncio.PriorityQueue(maxsize=queue_max_size)
        logger.info(f"音声認識キューを作成しました（最大サイズ: {queue_max_size}）")

        try:
            tasks = []
            mcp_client = None

            if config.enable_network:
                jsonrpc_handler = JSONRPCHandler(model, config)
                mcp_client = MCPClient(config, model, jsonrpc_handler, recognition_queue)
                tasks.append(asyncio.create_task(mcp_client.start_client(shutdown_event)))

            # ワーカーは常に1本だけ起動する
            tasks.append(asyncio.create_task(recognition_worker(recognition_queue, model, config, mcp_client, shutdown_event)))

            if config.enable_microphone:
                tasks.append(
                    asyncio.create_task(
                        run_microphone_mode_async(
                            config,
                            model,
                            mic_device_id,
                            shutdown_event=shutdown_event,
                            recognition_queue=recognition_queue,
                        )
                    )
                )

            await asyncio.gather(*tasks)
        finally:
            _teardown_signal_handlers(signal_kind)
    finally:
        model.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("終了しました")
