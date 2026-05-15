@echo off
setlocal
cd /d %~dp0

if not exist .venv\Scripts\python.exe (
  py -3.11 -m venv .venv
)

call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements-build.txt

pyinstaller ^
  --noconfirm ^
  --clean ^
  --onedir ^
  --name ClinostatController ^
  --add-data "static;static" ^
  --add-data "runs;runs" ^
  --collect-all uvicorn ^
  --collect-all websockets ^
  --collect-all starlette ^
  launcher.py

echo.
echo Build complete: dist\ClinostatController
