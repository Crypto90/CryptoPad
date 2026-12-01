@echo off
echo ================================================================
echo Building CryptoPad for Windows
echo ================================================================

python -m pip install --upgrade pip
pip install -r requirements-dev.txt
python -m pytest -q || goto :failed
python scripts/fetch_helper.py || goto :failed
pyinstaller --noconfirm CryptoPad.spec || goto :failed

echo.
echo ================================================================
echo Build complete: dist\CryptoPad.exe
echo ================================================================
pause
exit /b 0

:failed
echo.
echo The build failed; see the messages above.
pause
exit /b 1
