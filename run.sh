#!/bin/bash
# MenZ-Moonshine 実行スクリプト（Linux/macOS）

if [ -d "venv" ]; then
    source venv/bin/activate
else
    echo "エラー: 仮想環境が見つかりません"
    echo "先にセットアップを実行してください"
    exit 1
fi

PYTHON_OK=$(python -c "import sys; print(1 if sys.version_info >= (3, 10) else 0)")
if [ "$PYTHON_OK" != "1" ]; then
    echo "エラー: MenZ-Moonshine は Python 3.10 以上が必要です。"
    echo "現在のバージョン: $(python --version)"
    echo "Python 3.10+ で仮想環境を作り直してください。"
    exit 1
fi

echo "=========================================="
echo "MenZ-Moonshine を起動します"
echo "=========================================="
echo ""

python -m app.main "$@"
