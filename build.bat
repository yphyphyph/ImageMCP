@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo  ImageMCP build script
echo ==========================================

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist imagemcp.spec del /q imagemcp.spec

echo.
echo Building imagemcp.exe (tray app + HTTP MCP server) ...
pyinstaller --onefile --windowed --name imagemcp --icon icon.ico --collect-all mcp --collect-all fastmcp --add-data "ai_rules;ai_rules" --noconfirm ^
  --exclude-module numpy --exclude-module scipy --exclude-module PIL._avif --exclude-module watchfiles main.py
if errorlevel 1 goto fail

echo.
echo ==========================================
echo  BUILD OK. Distribute:
echo    - imagemcp.exe    (double-click: tray app + local HTTP MCP server)
echo.
echo  MCP endpoint: http://127.0.0.1:9847/mcp
echo  Config is stored next to the exe at runtime.
echo ==========================================
pause
exit /b 0

:fail
echo.
echo BUILD FAILED. Check errors above.
pause
exit /b 1
