# MenZ-Moonshine 🎤

Moonshine Voiceベースの音声認識システム（zagaroid連携専用）

`MenZ-Whisper` と同じJSON-RPC I/Fで、音声認識エンジンを Moonshine に差し替えた実装です。

## 主な特徴

- Zagaroid連携（JSON-RPC 2.0）
- `recognize_audio` 受信 → `notifications/subtitle` 通知
- ネットワークモード / マイクモード / 同時実行
- 優先度付きキュー（マイク優先）
- WebSocket自動再接続（指数バックオフ）

## セットアップ

> Python 3.10 以上が必要です（`moonshine-voice` の要件）

```bash
chmod +x setup.sh run.sh
./setup.sh
```

Windows:

```bat
setup.bat
```

## モデル設定

`config.ini` の `[model]` で以下のどちらかを使用します。

1) `model_path` と `model_arch` を明示指定  
2) 空欄のまま起動し、自動ダウンロード（`moonshine_voice.download`）

## 実行

```bash
./run.sh
```

または

```bat
run.bat
```

## Zagaroid連携I/F

リクエスト:

```json
{
  "jsonrpc": "2.0",
  "method": "recognize_audio",
  "params": {
    "speaker": "user_001",
    "audio_data": "BASE64_PCM16LE",
    "sample_rate": 16000,
    "channels": 1,
    "format": "pcm16le"
  }
}
```

通知:

```json
{
  "jsonrpc": "2.0",
  "method": "notifications/subtitle",
  "params": {
    "text": "認識テキスト",
    "speaker": "user_001",
    "type": "subtitle",
    "language": "ja"
  }
}
```
