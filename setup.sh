#!/bin/bash
# MenZ-Moonshine セットアップスクリプト（Linux/macOS）

set -e

echo "=========================================="
echo "MenZ-Moonshine セットアップを開始します"
echo "=========================================="
echo ""

choose_python() {
    if command -v python3.10 >/dev/null 2>&1; then
        echo "python3.10"
        return
    fi
    if command -v python3 >/dev/null 2>&1; then
        echo "python3"
        return
    fi
    if command -v python >/dev/null 2>&1; then
        echo "python"
        return
    fi
    echo ""
}

is_py310_or_newer() {
    "$1" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1
}

PYTHON_CMD=$(choose_python)
if [ -z "$PYTHON_CMD" ]; then
    echo "エラー: Python が見つかりません"
    exit 1
fi

# 既存venvがある場合は、まずvenv内Pythonのバージョンを優先して判定する
if [ -x "venv/bin/python" ]; then
    if is_py310_or_newer "venv/bin/python"; then
        PYTHON_CMD="venv/bin/python"
    else
        echo ""
        echo "既存のvenvがPython 3.10未満のため再作成します..."
        rm -rf venv
    fi
fi

# venvがない場合は選択したPythonで作成
if [ ! -f "venv/bin/activate" ]; then
    if ! is_py310_or_newer "$PYTHON_CMD"; then
        echo ""
        echo "エラー: MenZ-Moonshine は Python 3.10 以上が必要です。"
        echo "現在のバージョン: $($PYTHON_CMD --version)"
        echo "python3.10 をインストールするか、python3.10 が先に見つかるPATHで再実行してください。"
        exit 1
    fi
    echo "Python: $($PYTHON_CMD --version)"
    echo ""
    echo "仮想環境を作成中..."
    "$PYTHON_CMD" -m venv venv
else
    echo "Python (venv): $(venv/bin/python --version)"
fi

echo ""
echo "仮想環境を有効化..."
source venv/bin/activate

echo ""
echo "pip を更新中..."
python -m pip install --upgrade pip

echo ""
echo "依存関係をインストール中..."
pip install -r requirements.txt

echo ""
echo "=========================================="
echo "セットアップ完了"
echo "起動方法: ./run.sh"
echo "=========================================="
