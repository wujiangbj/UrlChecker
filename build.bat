@echo off
chcp 65001 >nul
echo ========================================
echo   URL 监测工具 - Windows 打包脚本
echo ========================================
echo.

:: 安装依赖
echo [1/3] 安装 Python 依赖...
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo 依赖安装失败！
    pause
    exit /b 1
)

:: 安装 PyInstaller
echo [2/3] 安装 PyInstaller...
pip install pyinstaller
if %errorlevel% neq 0 (
    echo PyInstaller 安装失败！
    pause
    exit /b 1
)

:: 打包
echo [3/3] 正在打包为单文件 exe（含自定义图标）...
pyinstaller --onefile --windowed --name "UrlChecker" --icon "app_icon.ico" --clean main.py

if %errorlevel% eq 0 (
    echo.
    echo ========================================
    echo  打包成功！
    echo  输出文件: dist\UrlChecker.exe
    echo  大小：
    dir dist\UrlChecker.exe
    echo ========================================
) else (
    echo 打包失败！
)

pause
