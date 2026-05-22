"""
URL 监测工具 - 单实例 URL 健康检查程序

功能：
- 定期自动扫描 URL 列表，检查是否可正常访问
- 支持 URL 增删改，自定义名称
- 从 Markdown 文件导入链接
- 定时模式：每天定点 / 每隔几小时 / 每隔几天
- 异常自动邮件通知（仅显示有问题的URL）
- SSL 证书有效期检测（≤2天自动预警）
- 系统托盘运行，最小化到右下角
- 单实例限制：重复打开时激活已有窗口
"""
import sys
import os

# 确保当前目录在路径中（支持 PyInstaller 打包）
if getattr(sys, 'frozen', False):
    os.chdir(os.path.dirname(sys.executable))

import ctypes
import tkinter as tk
from ui import UrlCheckerApp


def _ensure_single_instance():
    """
    使用 Windows 命名互斥体确保只运行一个实例。
    如果已有实例在运行，激活其窗口后退出。
    """
    MUTEX_NAME = "Global\\UrlCheckerSingleInstance-82a7f1e3"
    ERROR_ALREADY_EXISTS = 183

    handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    last_error = ctypes.windll.kernel32.GetLastError()

    if last_error == ERROR_ALREADY_EXISTS:
        # 已有实例运行 → 找到其窗口并激活
        ctypes.windll.kernel32.CloseHandle(handle)
        _bring_existing_to_front()
        sys.exit(0)

    return handle


def _bring_existing_to_front():
    """找到已运行实例的窗口，激活并置顶"""
    try:
        WINDOW_TITLE = "URL 监测工具"
        # FindWindowW 通过类名和标题找窗口
        hwnd = ctypes.windll.user32.FindWindowW(None, WINDOW_TITLE)
        if hwnd:
            # SW_RESTORE = 9，恢复并激活
            ctypes.windll.user32.ShowWindow(hwnd, 9)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def main():
    # 单实例检测
    mutex_handle = _ensure_single_instance()

    root = tk.Tk()
    # 设置 DPI 感知（Windows 高 DPI 适配）
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    app = UrlCheckerApp(root)

    try:
        root.mainloop()
    finally:
        # 退出时释放互斥体
        if mutex_handle:
            ctypes.windll.kernel32.ReleaseMutex(mutex_handle)
            ctypes.windll.kernel32.CloseHandle(mutex_handle)


if __name__ == "__main__":
    main()
