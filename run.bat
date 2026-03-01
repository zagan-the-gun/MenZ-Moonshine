@echo off
chcp 65001 > nul
REM MenZ-Moonshine 実行スクリプト（Windows）

set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

cd /d "%~dp0"

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo エラー: 仮想環境が見つかりません
    echo 先にセットアップを実行してください
    pause
    exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
    echo エラー: MenZ-Moonshine は Python 3.10 以上が必要です。
    echo Python 3.10+ で仮想環境を作り直してください。
    pause
    exit /b 1
)

echo ==========================================
echo MenZ-Moonshine を起動します
echo ==========================================
echo.

python -m app.main %*
