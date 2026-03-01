@echo off
chcp 65001 > nul
REM MenZ-Moonshine セットアップスクリプト（Windows）

set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

cd /d "%~dp0"

echo ==========================================
echo MenZ-Moonshine セットアップを開始します
echo ==========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo エラー: Python が見つかりません
    pause
    exit /b 1
)

python --version

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
    echo.
    echo エラー: MenZ-Moonshine は Python 3.10 以上が必要です。
    echo 現在のバージョンを確認して、Python 3.10+ で再実行してください。
    pause
    exit /b 1
)

if not exist "venv\Scripts\activate.bat" (
    echo.
    echo 仮想環境を作成中...
    python -m venv venv
    if errorlevel 1 (
        echo エラー: 仮想環境の作成に失敗しました
        pause
        exit /b 1
    )
)

echo.
echo 仮想環境を有効化...
call venv\Scripts\activate.bat

echo.
echo pip を更新中...
python -m pip install --upgrade pip
if errorlevel 1 (
    echo エラー: pip 更新に失敗しました
    pause
    exit /b 1
)

echo.
echo 依存関係をインストール中...
pip install -r requirements.txt
if errorlevel 1 (
    echo エラー: 依存関係のインストールに失敗しました
    pause
    exit /b 1
)

echo.
echo ==========================================
echo セットアップ完了
echo 起動方法: run.bat
echo ==========================================
pause
