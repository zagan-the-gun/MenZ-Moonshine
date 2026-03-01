"""
リアルタイム音声認識モジュール
マイクからの音声入力をリアルタイムで認識
"""

import asyncio
import collections
import logging
import queue
import threading
import time
from typing import List, Optional

import numpy as np


class RealtimeTranscriber:
    """リアルタイム音声認識クラス"""

    def __init__(self, config, model, show_level: bool = False, recognition_queue=None):
        self.config = config
        self.model = model
        self.show_level = show_level
        self.recognition_queue = recognition_queue
        self.logger = logging.getLogger(__name__)

        self.chunk_size = self.config.chunk_size
        self.channels = 1
        self.rate = self.config.sample_rate

        self.is_recording = False
        self.audio_queue = queue.Queue()

        try:
            import torch

            self.vad_model, _ = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                trust_repo=True,
            )
            self.vad_available = True
            self.logger.info("Silero VAD初期化完了")
        except Exception:
            self.logger.warning("Silero VADの初期化に失敗しました。VADなしで動作します。")
            self.vad_available = False

        self.frame_duration = self.config.frame_duration_ms
        self.frame_size = int(self.rate * self.frame_duration / 1000)

        self.pre_speech_samples = int(self.rate * self.config.pre_speech_padding_ms / 1000)
        self.post_speech_samples = int(self.rate * self.config.post_speech_padding_ms / 1000)
        self.pre_speech_buffer = collections.deque(maxlen=max(1, self.pre_speech_samples))

        self.audio_buffer = collections.deque(maxlen=int(self.rate * self.config.max_duration))

        self.in_speech = False
        self.silence_counter = 0
        self.silence_threshold = int(self.config.pause_threshold * self.rate / self.frame_size)

        self.sd = None
        self.stop_event = None

    def _get_sounddevice(self):
        if self.sd is None:
            import sounddevice as sd

            self.sd = sd
        return self.sd

    def list_microphones(self) -> List[dict]:
        sd = self._get_sounddevice()
        devices = sd.query_devices()
        microphones = []
        for i, device in enumerate(devices):
            if device["max_input_channels"] > 0:
                microphones.append(
                    {
                        "id": i,
                        "name": device["name"],
                        "channels": device["max_input_channels"],
                        "default_samplerate": device["default_samplerate"],
                    }
                )
        return microphones

    def select_microphone(self) -> Optional[int]:
        microphones = self.list_microphones()
        if not microphones:
            self.logger.error("利用可能なマイクデバイスが見つかりません")
            return None

        print("\n利用可能なマイクデバイス:")
        for mic in microphones:
            print(f"  [{mic['id']}] {mic['name']} ({mic['channels']}ch, {mic['default_samplerate']:.0f}Hz)")

        while True:
            try:
                device_id = input("\nマイクデバイスIDを入力してください (デフォルト: 0): ").strip()
                if not device_id:
                    return 0
                device_id = int(device_id)
                if any(mic["id"] == device_id for mic in microphones):
                    return device_id
                print("無効なデバイスIDです。もう一度入力してください。")
            except ValueError:
                print("数値を入力してください。")
            except KeyboardInterrupt:
                print("\nキャンセルしました")
                return None

    def _audio_callback(self, indata, frames, time_info, status):
        if status:
            self.logger.warning(f"オーディオステータス: {status}")
        audio_data = indata[:, 0] if indata.ndim > 1 else indata
        self.audio_queue.put(audio_data.copy())

    def _process_audio(self):
        self.logger.info("音声処理スレッドを開始しました")
        while self.is_recording:
            try:
                audio_chunk = self.audio_queue.get(timeout=0.1)

                if self.show_level:
                    level = np.abs(audio_chunk).mean()
                    bar_length = int(level * 50)
                    bar = "█" * bar_length
                    print(f"\r音声レベル: [{bar:<50}] {level:.3f}", end="", flush=True)

                self.audio_buffer.extend(audio_chunk)
                self.pre_speech_buffer.extend(audio_chunk)

                min_vad_samples = 512
                if self.vad_available and len(self.audio_buffer) >= min_vad_samples:
                    vad_window_size = max(self.frame_size, min_vad_samples)
                    buffer_array = np.array(list(self.audio_buffer)[-vad_window_size:], dtype=np.float32)

                    import torch

                    audio_tensor = torch.from_numpy(buffer_array).unsqueeze(0)
                    speech_prob = self.vad_model(audio_tensor, self.rate).item()
                    is_speech = speech_prob > self.config.vad_threshold

                    if is_speech:
                        if not self.in_speech:
                            self.in_speech = True
                            self.silence_counter = 0
                            self.logger.debug("音声検出開始")
                    elif self.in_speech:
                        self.silence_counter += 1
                        if self.silence_counter >= self.silence_threshold:
                            self._recognize_audio()
                            self.in_speech = False
                            self.silence_counter = 0
                            self.audio_buffer.clear()

            except queue.Empty:
                continue
            except Exception as e:
                self.logger.error(f"音声処理エラー: {e}", exc_info=True)

        self.logger.info("音声処理スレッドを終了しました")

    def _recognize_audio(self):
        if len(self.audio_buffer) < self.rate * self.config.phrase_threshold:
            self.logger.debug("音声が短すぎるためスキップ")
            return

        try:
            audio_data = np.array(list(self.audio_buffer), dtype=np.float32)
            audio_level = np.abs(audio_data).mean()
            if audio_level < self.config.min_audio_level:
                self.logger.debug(f"音声レベルが低すぎるためスキップ: {audio_level:.4f}")
                return

            if self.show_level:
                print()

            duration = len(audio_data) / self.rate
            self.logger.info(f"マイク音声検出 ({duration:.1f}秒)")

            if self.recognition_queue:
                priority = 0
                timestamp = time.time()
                request_data = {
                    "speaker": self.config.microphone_speaker,
                    "audio_data": audio_data,
                    "sample_rate": self.rate,
                }
                try:
                    self.recognition_queue.put_nowait((priority, timestamp, request_data))
                    self.logger.info(
                        f"キューに追加: speaker={self.config.microphone_speaker}, duration={duration:.1f}秒, "
                        f"キュー={self.recognition_queue.qsize()}"
                    )
                except asyncio.QueueFull:
                    self.logger.warning("キューが満杯です。マイク入力を破棄します")
            else:
                self.logger.warning("キューが設定されていません。認識をスキップします")

        except Exception as e:
            self.logger.error(f"キュー追加エラー: {e}", exc_info=True)

    async def start_async(self, device_id: int, stop_event: Optional[asyncio.Event] = None):
        sd = self._get_sounddevice()
        self.stop_event = stop_event or asyncio.Event()

        self.logger.info(f"マイクデバイス: {device_id}")
        device_info = sd.query_devices(device_id)
        self.logger.info(f"デバイス名: {device_info['name']}")
        self.logger.info(f"サンプリングレート: {self.rate}Hz")

        self.is_recording = True
        process_thread = threading.Thread(target=self._process_audio, daemon=True)
        process_thread.start()

        try:
            print("\n" + "=" * 60)
            print("🎤 リアルタイム音声認識を開始します")
            print("=" * 60)
            print()

            with sd.InputStream(
                device=device_id,
                channels=self.channels,
                samplerate=self.rate,
                blocksize=self.chunk_size,
                callback=self._audio_callback,
            ):
                while self.is_recording and not self.stop_event.is_set():
                    await asyncio.sleep(0.1)

        except Exception as e:
            self.logger.error(f"音声入力エラー: {e}", exc_info=True)
        finally:
            self.stop()

    def stop(self):
        self.logger.info("音声認識を停止中...")
        self.is_recording = False
        time.sleep(0.5)
        self.logger.info("音声認識を停止しました")
