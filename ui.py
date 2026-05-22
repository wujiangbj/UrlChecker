"""
主 GUI 界面模块 - tkinter 实现，支持组管理、URL 管理、扫描控制、邮箱配置、系统托盘
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import webbrowser
from datetime import datetime, timedelta
import pystray
from PIL import Image, ImageDraw, ImageFont
import tempfile
import os
import math

from config import ConfigManager, extract_urls_from_markdown, DEFAULT_GROUP_ID
from scanner import UrlScanner
from mailer import send_email, build_report_html, send_test_email


# ─── 每天定时扫描时间选项 ─────────────────────────────────
SCAN_TIME_OPTIONS = [f"{h:02d}:00" for h in range(24)]  # 00:00 ~ 23:00
SCAN_TIME_OPTIONS += [f"{h:02d}:30" for h in range(24)] # 半小时粒度
SCAN_TIME_OPTIONS.sort()

# ─── 统一程序图标（窗口 + 托盘共用）───────────────────────

def _create_app_icon(size=256):
    """
    生成统一程序图标。
    设计：深蓝色圆角方块 + 白色环形雷达 + 白色✓对勾
    寓意：持续监控（环形） + 状态正常（✓）
    返回 PIL.Image 用于托盘；另存 .ico 用于窗口图标。
    """
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    dc = ImageDraw.Draw(img)

    # ── 背景：双层圆角方块，制造渐变感 ──
    r = max(size // 7, 20)        # 圆角半径
    pad = max(size // 32, 4)       # 内边距
    # 底层（稍浅）
    dc.rounded_rectangle([pad, pad, size-pad, size-pad], radius=r, fill='#2563eb')
    # 上层渐变遮罩
    dc.rounded_rectangle([pad, pad, size-pad, size//2], radius=r, fill='#3b82f6')

    # ── 环形雷达（外圈） ──
    cx, cy_base = size // 2, size // 2 - size // 16
    ring_r = size // 3
    ring_w = max(size // 20, 3)
    dc.ellipse([cx-ring_r, cy_base-ring_r, cx+ring_r, cy_base+ring_r],
               outline='white', width=ring_w)

    # 环形上的 3 个小弧线（模拟雷达扫描线效果）
    arc_r = ring_r + ring_w + max(size // 40, 2)
    for angle in [30, 90, 150]:
        rad = math.radians(angle)
        ax = cx + int(arc_r * math.cos(rad))
        ay = cy_base + int(arc_r * math.sin(rad))
        dot_size = max(size // 32, 2)
        dc.ellipse([ax-dot_size, ay-dot_size, ax+dot_size, ay+dot_size],
                   fill='#93c5fd')

    # ── 内部✓对勾 ──
    lw = max(size // 18, 3)        # 线宽
    # 三个关键点：左上 → 右下 → 右上
    p1 = (cx - ring_r // 2, cy_base + ring_r // 6)
    p2 = (cx - ring_r // 6, cy_base + ring_r // 2)
    p3 = (cx + ring_r // 2, cy_base - ring_r // 4)
    dc.line([p1, p2], fill='white', width=lw, joint='curve')
    dc.line([p2, p3], fill='white', width=lw, joint='curve')

    # ── 底部文字（大图时显示，小图自动缩小不影响） ──
    if size >= 64:
        try:
            font_size = max(size // 8, 10)
            font = ImageFont.truetype("arial.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()
        # 半透明白色小字 "URL"
        dc.text((cx, size - size // 6), "URL",
                fill=(255, 255, 255, 180), font=font, anchor='mm')

    return img


def _set_window_icon(root):
    """将统一图标设为 tkinter 窗口图标"""
    try:
        # 生成大图 → 另存 .ico（多尺寸）
        img = _create_app_icon(256)
        ico_path = os.path.join(tempfile.gettempdir(), "url_checker_icon.ico")
        img.save(ico_path, format='ICO', sizes=[(16,16), (32,32), (48,48), (64,64), (128,128), (256,256)])
        root.iconbitmap(ico_path)
    except Exception:
        pass  # 设不了也没关系

# ─── 全局字体 ──────────────────────────────────────────────
FONT_TITLE  = ("Microsoft YaHei", 18, "bold")
FONT_HEADER = ("Microsoft YaHei", 14, "bold")
FONT_NORMAL = ("Microsoft YaHei", 13)
FONT_SMALL  = ("Microsoft YaHei", 11)
FONT_MONO   = ("Consolas", 12)


# ═══════════════════════════════════════════════════════════════
# 组管理对话框
# ═══════════════════════════════════════════════════════════════
class GroupManageDialog(tk.Toplevel):
    """组管理对话框：新建、重命名、删除组"""

    def __init__(self, parent, config):
        super().__init__(parent)
        self.config = config
        self.title("组管理")
        self.geometry("500x350")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="组管理", font=FONT_HEADER).pack(anchor=tk.W)

        # 组列表
        list_frame = ttk.Frame(frame)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=(10, 5))

        self.group_listbox = tk.Listbox(list_frame, height=8, font=FONT_NORMAL)
        scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.group_listbox.yview)
        self.group_listbox.configure(yscrollcommand=scroll.set)
        self.group_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="新建组", command=self._add_group, width=12).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="重命名", command=self._rename_group, width=12).pack(side=tk.LEFT, padx=3)
        self.del_btn = ttk.Button(btn_frame, text="删除组", command=self._delete_group, width=12)
        self.del_btn.pack(side=tk.LEFT, padx=3)

        ttk.Label(frame, text="默认组不可删除", font=("Microsoft YaHei", 9), foreground="#999").pack(anchor=tk.W)

        ttk.Button(frame, text="关闭", command=self.destroy, width=12).pack(anchor=tk.E, pady=(5, 0))

        self._refresh_list()
        self.wait_window()

    def _refresh_list(self):
        self.group_listbox.delete(0, tk.END)
        self.groups = self.config.get_groups()
        for g in self.groups:
            display = f"{g['name']}"
            if g["id"] == DEFAULT_GROUP_ID:
                display += " (默认)"
            self.group_listbox.insert(tk.END, display)

    def _selected_group(self):
        sel = self.group_listbox.curselection()
        if not sel:
            return None
        idx = sel[0]
        if idx < len(self.groups):
            return self.groups[idx]
        return None

    def _add_group(self):
        dialog = _SimpleInputDialog(self, "新建组", "请输入组名称:")
        if dialog.result:
            gid = self.config.add_group(dialog.result)
            self._refresh_list()
            self.group_listbox.select_set(self.group_listbox.size() - 1)

    def _rename_group(self):
        g = self._selected_group()
        if not g:
            messagebox.showinfo("提示", "请先选择一个组", parent=self)
            return
        dialog = _SimpleInputDialog(self, "重命名组", "请输入新的组名称:", default=g["name"])
        if dialog.result and dialog.result != g["name"]:
            self.config.rename_group(g["id"], dialog.result)
            self._refresh_list()

    def _delete_group(self):
        g = self._selected_group()
        if not g:
            messagebox.showinfo("提示", "请先选择一个组", parent=self)
            return
        if g["id"] == DEFAULT_GROUP_ID:
            messagebox.showwarning("提示", "默认组不可删除", parent=self)
            return
        if messagebox.askyesno("确认删除", f"确定删除组「{g['name']}」吗？\n该组下的网址将变为「未分组」状态。", parent=self):
            self.config.delete_group(g["id"])
            self._refresh_list()


class _SimpleInputDialog(tk.Toplevel):
    """简单的输入框对话框"""

    def __init__(self, parent, title, prompt, default=""):
        super().__init__(parent)
        self.result = None
        self.title(title)
        self.geometry("400x140")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text=prompt, font=FONT_NORMAL).pack(anchor=tk.W)
        self.var = tk.StringVar(value=default)
        entry = ttk.Entry(frame, textvariable=self.var, width=40, font=FONT_NORMAL)
        entry.pack(fill=tk.X, pady=10)
        entry.focus_set()
        entry.select_range(0, tk.END)

        btn_frame = ttk.Frame(frame)
        btn_frame.pack()
        ttk.Button(btn_frame, text="确定", command=self._ok, width=10).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=self.destroy, width=10).pack(side=tk.LEFT, padx=5)

        self.bind('<Return>', lambda e: self._ok())
        self.bind('<Escape>', lambda e: self.destroy())
        self.wait_window()

    def _ok(self):
        val = self.var.get().strip()
        if val:
            self.result = val
        self.destroy()


# ═══════════════════════════════════════════════════════════════
# URL 编辑对话框
# ═══════════════════════════════════════════════════════════════
class UrlEditDialog(tk.Toplevel):
    """URL 添加/编辑对话框（含组选择、联系人）"""

    def __init__(self, parent, config, title="添加URL", name="", url="",
                 group_id="", contact=""):
        super().__init__(parent)
        self.config = config
        self.result = None
        self.title(title)
        self.geometry("560x300")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        # 名称
        ttk.Label(frame, text="名称:", font=FONT_NORMAL).grid(row=0, column=0, sticky=tk.W, pady=6)
        self.name_var = tk.StringVar(value=name)
        self.name_entry = ttk.Entry(frame, textvariable=self.name_var, width=45, font=FONT_NORMAL)
        self.name_entry.grid(row=0, column=1, sticky=tk.EW, padx=10, pady=6)

        # URL
        ttk.Label(frame, text="网址:", font=FONT_NORMAL).grid(row=1, column=0, sticky=tk.W, pady=6)
        self.url_var = tk.StringVar(value=url)
        self.url_entry = ttk.Entry(frame, textvariable=self.url_var, width=45, font=FONT_NORMAL)
        self.url_entry.grid(row=1, column=1, sticky=tk.EW, padx=10, pady=6)

        # 所属组
        ttk.Label(frame, text="所属组:", font=FONT_NORMAL).grid(row=2, column=0, sticky=tk.W, pady=6)
        self.group_var = tk.StringVar(value=group_id)
        groups = self.config.get_groups()
        group_names = {g["id"]: g["name"] for g in groups}
        # 预填充下拉选项
        self.group_combo = ttk.Combobox(
            frame, textvariable=self.group_var,
            values=[g["name"] for g in groups],
            state="readonly", width=30, font=FONT_NORMAL
        )
        self.group_combo.grid(row=2, column=1, sticky=tk.W, padx=10, pady=6)
        # 用 name -> id 映射
        self._name_to_id = {g["name"]: g["id"] for g in groups}
        self._id_to_name = {g["id"]: g["name"] for g in groups}
        # 设置初始选中
        if group_id in self._id_to_name:
            self.group_var.set(self._id_to_name[group_id])
        elif group_names:
            self.group_var.set(groups[0]["name"])

        # 联系人
        ttk.Label(frame, text="联系人:", font=FONT_NORMAL).grid(row=3, column=0, sticky=tk.W, pady=6)
        self.contact_var = tk.StringVar(value=contact)
        self.contact_entry = ttk.Entry(frame, textvariable=self.contact_var, width=45, font=FONT_NORMAL)
        self.contact_entry.grid(row=3, column=1, sticky=tk.EW, padx=10, pady=6)
        ttk.Label(frame, text="留空或填写姓名/电话", font=("Microsoft YaHei", 9), foreground="#999"
                  ).grid(row=3, column=1, sticky=tk.E, padx=10)

        frame.columnconfigure(1, weight=1)

        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=4, column=0, columnspan=2, pady=(15, 0))
        ttk.Button(btn_frame, text="确定", command=self._on_ok, width=12).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=self.destroy, width=12).pack(side=tk.LEFT, padx=5)

        self.name_entry.focus_set()
        self.bind('<Return>', lambda e: self._on_ok())
        self.bind('<Escape>', lambda e: self.destroy())
        self.wait_window()

    def _on_ok(self):
        name = self.name_var.get().strip()
        url = self.url_var.get().strip()
        if not name:
            messagebox.showwarning("提示", "请输入名称", parent=self)
            self.name_entry.focus_set()
            return
        if not url:
            messagebox.showwarning("提示", "请输入网址", parent=self)
            self.url_entry.focus_set()
            return
        if not url.startswith(('http://', 'https://')):
            messagebox.showwarning("提示", "网址必须以 http:// 或 https:// 开头", parent=self)
            self.url_entry.focus_set()
            return

        # 将组名转换为 group_id
        group_name = self.group_var.get().strip()
        group_id = self._name_to_id.get(group_name, "")
        contact = self.contact_var.get().strip()

        self.result = (name, url, group_id, contact)
        self.destroy()


# ═══════════════════════════════════════════════════════════════
# 邮箱配置对话框
# ═══════════════════════════════════════════════════════════════
class EmailConfigDialog(tk.Toplevel):
    """邮箱配置对话框"""

    def __init__(self, parent, config):
        super().__init__(parent)
        self.config = config
        self.result = None
        self.title("邮箱配置")
        self.geometry("540x400")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="SMTP 服务器配置", font=FONT_HEADER).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 10))

        row = 1
        ttk.Label(frame, text="SMTP 服务器:", font=FONT_NORMAL).grid(row=row, column=0, sticky=tk.W, pady=5)
        self.smtp_var = tk.StringVar(value=config.get("smtp_server", "smtp.qq.com"))
        ttk.Entry(frame, textvariable=self.smtp_var, width=35, font=FONT_NORMAL).grid(
            row=row, column=1, sticky=tk.EW, padx=10, pady=5)

        row += 1
        ttk.Label(frame, text="端口:", font=FONT_NORMAL).grid(row=row, column=0, sticky=tk.W, pady=5)
        port_frame = ttk.Frame(frame)
        port_frame.grid(row=row, column=1, sticky=tk.W, padx=10, pady=5)
        self.port_var = tk.StringVar(value=str(config.get("smtp_port", 465)))
        ttk.Entry(port_frame, textvariable=self.port_var, width=8, font=FONT_NORMAL).pack(side=tk.LEFT)
        ttk.Label(port_frame, text="   ", font=FONT_NORMAL).pack(side=tk.LEFT)
        self.ssl_var = tk.BooleanVar(value=config.get("use_ssl", True))
        ttk.Checkbutton(port_frame, text="SSL加密", variable=self.ssl_var).pack(side=tk.LEFT)

        row += 1
        ttk.Separator(frame, orient=tk.HORIZONTAL).grid(
            row=row, column=0, columnspan=2, sticky=tk.EW, pady=10)

        row += 1
        ttk.Label(frame, text="发件人邮箱:", font=FONT_NORMAL).grid(row=row, column=0, sticky=tk.W, pady=5)
        self.sender_var = tk.StringVar(value=config.get("sender_email", ""))
        ttk.Entry(frame, textvariable=self.sender_var, width=35, font=FONT_NORMAL).grid(
            row=row, column=1, sticky=tk.EW, padx=10, pady=5)

        row += 1
        ttk.Label(frame, text="密码/授权码:", font=FONT_NORMAL).grid(row=row, column=0, sticky=tk.W, pady=5)
        self.pwd_var = tk.StringVar(value=config.get("sender_password", ""))
        entry = ttk.Entry(frame, textvariable=self.pwd_var, width=35, show="*", font=FONT_NORMAL)
        entry.grid(row=row, column=1, sticky=tk.EW, padx=10, pady=5)
        ttk.Label(frame, text="QQ邮箱需使用授权码", font=("Microsoft YaHei", 9), foreground="#999"
                  ).grid(row=row, column=1, sticky=tk.E, padx=10)

        row += 1
        ttk.Label(frame, text="收件人邮箱:", font=FONT_NORMAL).grid(row=row, column=0, sticky=tk.W, pady=5)
        self.recipient_var = tk.StringVar(value=config.get("recipient_email", ""))
        ttk.Entry(frame, textvariable=self.recipient_var, width=35, font=FONT_NORMAL).grid(
            row=row, column=1, sticky=tk.EW, padx=10, pady=5)

        frame.columnconfigure(1, weight=1)

        row += 1
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row, column=0, columnspan=2, pady=(15, 0))
        ttk.Button(btn_frame, text="发送测试邮件", command=self._send_test, width=15).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="保存", command=self._on_save, width=10).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=self.destroy, width=10).pack(side=tk.LEFT, padx=5)

        self.bind('<Escape>', lambda e: self.destroy())
        self.wait_window()

    def _get_config(self):
        return {
            "enabled": True,
            "smtp_server": self.smtp_var.get().strip(),
            "smtp_port": int(self.port_var.get().strip() or 465),
            "use_ssl": self.ssl_var.get(),
            "sender_email": self.sender_var.get().strip(),
            "sender_password": self.pwd_var.get().strip(),
            "recipient_email": self.recipient_var.get().strip(),
        }

    def _send_test(self):
        cfg = self._get_config()
        ok, err = send_test_email(cfg)
        if ok:
            messagebox.showinfo("成功", "测试邮件发送成功！请检查收件箱。", parent=self)
        else:
            messagebox.showerror("失败", f"测试邮件发送失败:\n{err}", parent=self)

    def _on_save(self):
        cfg = self._get_config()
        if not cfg["sender_email"] or not cfg["recipient_email"]:
            messagebox.showwarning("提示", "发件人和收件人邮箱不能为空", parent=self)
            return
        self.result = cfg
        self.destroy()


# ═══════════════════════════════════════════════════════════════
# 主应用程序
# ═══════════════════════════════════════════════════════════════
class UrlCheckerApp:
    """主应用程序"""

    def __init__(self, root):
        self.root = root
        self.root.title("URL 监测工具")
        self.root.geometry("1800x960")
        self.root.minsize(1400, 800)

        # 设置全局字体风格
        style = ttk.Style()
        style.configure("TButton", font=FONT_NORMAL)
        style.configure("TLabel", font=FONT_NORMAL)
        style.configure("TCombobox", font=FONT_NORMAL)
        style.configure("Treeview", font=FONT_NORMAL, rowheight=36)
        style.configure("Treeview.Heading", font=("Microsoft YaHei", 12, "bold"))

        from config import CONFIG_FILE
        self.config_file_label = CONFIG_FILE

        self.config = ConfigManager()
        self.scanner = UrlScanner()
        self._scanning = False
        self._timer_id = None
        self._scheduler_running = False
        self._is_scheduled_scan = False  # 区分手动/定时扫描
        self._scan_start_time = None     # 扫描开始时间

        # 系统托盘
        self._tray_icon = None
        self._tray_thread = None

        self._build_ui()
        self._refresh_all()

        # 设置统一窗口图标
        _set_window_icon(self.root)

        # 拦截关闭按钮（X），弹出选项
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_request)

    # ─── UI 构建 ─────────────────────────────────────────────

    def _build_ui(self):
        """构建主界面"""
        self._build_top_bar()
        self._build_main_area()
        self._build_status_bar()

    def _build_top_bar(self):
        """顶部工具栏（两行）"""
        top = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        top.pack(fill=tk.X)

        # ── 第 1 行：标题 + 组管理 ──
        row1 = ttk.Frame(top)
        row1.pack(fill=tk.X, pady=(0, 5))

        title = ttk.Label(row1, text="URL 监测工具", font=FONT_TITLE)
        title.pack(side=tk.LEFT)

        ttk.Separator(row1, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=12)

        ttk.Label(row1, text="  当前组:", font=FONT_NORMAL).pack(side=tk.LEFT)
        self.group_var = tk.StringVar()
        self.group_combo = ttk.Combobox(row1, textvariable=self.group_var,
                                         state="readonly", width=22, font=FONT_NORMAL)
        self.group_combo.pack(side=tk.LEFT, padx=5)
        self.group_combo.bind('<<ComboboxSelected>>', self._on_group_change)
        ttk.Button(row1, text="组管理", command=self._manage_groups, width=10).pack(side=tk.LEFT, padx=2)

        # 邮箱配置放第一行右边
        self.email_btn = ttk.Button(row1, text="📧 邮箱配置", command=self._email_config)
        self.email_btn.pack(side=tk.RIGHT, padx=5)

        # ── 第 2 行：扫描控制 ──
        row2 = ttk.Frame(top)
        row2.pack(fill=tk.X)

        ttk.Label(row2, text="定时:", font=FONT_NORMAL).pack(side=tk.LEFT)

        # 模式选择
        self.scan_mode_var = tk.StringVar()
        self.scan_mode_combo = ttk.Combobox(
            row2, textvariable=self.scan_mode_var,
            values=["每天定点", "每隔几小时", "每隔几天"],
            state="readonly", width=11, font=FONT_NORMAL
        )
        self.scan_mode_combo.pack(side=tk.LEFT, padx=3)
        self.scan_mode_combo.bind('<<ComboboxSelected>>', self._on_scan_mode_change)

        # 动态调度参数容器
        self._schedule_controls_frame = ttk.Frame(row2)
        self._schedule_controls_frame.pack(side=tk.LEFT, fill=tk.X)
        self._rebuild_schedule_controls()

        self.scan_btn = ttk.Button(row2, text="立即扫描", command=self._start_scan)
        self.scan_btn.pack(side=tk.LEFT, padx=5)

        self.schedule_btn = ttk.Button(row2, text="▶ 开始定时", command=self._toggle_scheduler, width=14)
        self.schedule_btn.pack(side=tk.LEFT, padx=5)

        self.import_btn = ttk.Button(row2, text="从MD导入", command=self._import_from_md)
        self.import_btn.pack(side=tk.LEFT, padx=5)

    def _build_main_area(self):
        """主区域（左右分栏）"""
        main_panel = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_panel.pack(fill=tk.BOTH, expand=True, padx=10, pady=2)

        # ── 左侧：URL 列表 ──
        left_frame = ttk.Frame(main_panel)
        main_panel.add(left_frame, weight=3)

        ttk.Label(left_frame, text="URL 列表", font=FONT_HEADER).pack(anchor=tk.W, pady=(0, 5))

        # Treeview
        columns = ("status", "name", "url", "cert", "contact")
        self.tree = ttk.Treeview(left_frame, columns=columns, show="headings",
                                  height=26, selectmode="browse")
        self.tree.heading("status", text="状态", anchor=tk.CENTER)
        self.tree.heading("name", text="名称", anchor=tk.W)
        self.tree.heading("url", text="网址", anchor=tk.W)
        self.tree.heading("cert", text="证书", anchor=tk.CENTER)
        self.tree.heading("contact", text="联系人", anchor=tk.W)
        self.tree.column("status", width=60, anchor=tk.CENTER)
        self.tree.column("name", width=200, anchor=tk.W)
        self.tree.column("url", width=450, anchor=tk.W)
        self.tree.column("cert", width=130, anchor=tk.CENTER)
        self.tree.column("contact", width=170, anchor=tk.W)

        scrollbar = ttk.Scrollbar(left_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 双击打开网址
        self.tree.bind('<Double-1>', self._on_tree_double_click)

        # 操作按钮
        btn_frame = ttk.Frame(left_frame)
        btn_frame.pack(fill=tk.X, pady=(5, 0))

        ttk.Button(btn_frame, text="＋ 添加", command=self._add_url, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="✏ 编辑", command=self._edit_url, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="✕ 删除", command=self._delete_url, width=10).pack(side=tk.LEFT, padx=2)

        # ── 右侧：扫描日志 ──
        right_frame = ttk.Frame(main_panel)
        main_panel.add(right_frame, weight=2)

        ttk.Label(right_frame, text="扫描日志", font=FONT_HEADER).pack(anchor=tk.W, pady=(0, 5))

        log_frame = ttk.Frame(right_frame)
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(log_frame, wrap=tk.WORD, height=10,
                                 font=FONT_MONO, bg="#f8f9fa",
                                 relief=tk.FLAT, borderwidth=1, padx=5, pady=5)
        log_scroll = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.config(state=tk.DISABLED)

        btn_row = ttk.Frame(right_frame)
        btn_row.pack(fill=tk.X, pady=(5, 0))
        ttk.Button(btn_row, text="📊 今日报告", command=self._generate_today_report, width=14).pack(side=tk.RIGHT, padx=2)
        ttk.Button(btn_row, text="清空日志", command=self._clear_log, width=10).pack(side=tk.RIGHT, padx=2)

    def _build_status_bar(self):
        """底部状态栏"""
        self.status_bar = ttk.Frame(self.root, relief=tk.SUNKEN, padding=(8, 3))
        self.status_bar.pack(fill=tk.X, side=tk.BOTTOM)

        self.status_label = ttk.Label(self.status_bar, text="就绪", font=FONT_SMALL)
        self.status_label.pack(side=tk.LEFT)

        self.email_status_label = ttk.Label(self.status_bar, text="", font=FONT_SMALL)
        self.email_status_label.pack(side=tk.LEFT, padx=(15, 0))

        self.next_scan_label = ttk.Label(self.status_bar, text="", font=FONT_SMALL, foreground="#666")
        self.next_scan_label.pack(side=tk.RIGHT)

    # ─── 组管理 ───────────────────────────────────────────────

    def _refresh_group_combo(self):
        """刷新组选择下拉框"""
        groups = self.config.get_groups()
        names = [g["name"] for g in groups]
        # 加一个"全部"
        display_list = ["全部"] + names
        self.group_combo['values'] = display_list

        # 保持当前选择
        current = self.group_var.get()
        if current not in display_list:
            self.group_var.set("全部")
            if not names:
                self.group_var.set("全部")
        elif current == "全部" and "全部" not in display_list:
            self.group_var.set("全部")

    def _on_group_change(self, event=None):
        """切换组过滤"""
        self._load_urls_to_tree()

    def _get_selected_group_id(self):
        """获取当前选中的组 id，如果选"全部"则返回空字符串"""
        group_name = self.group_var.get()
        if group_name == "全部" or not group_name:
            return ""
        groups = self.config.get_groups()
        for g in groups:
            if g["name"] == group_name:
                return g["id"]
        return ""

    def _manage_groups(self):
        """打开组管理对话框"""
        GroupManageDialog(self.root, self.config)
        self._refresh_group_combo()
        self._load_urls_to_tree()

    # ─── URL 列表操作 ────────────────────────────────────────

    def _refresh_all(self):
        """刷新全部 UI"""
        self._refresh_group_combo()
        self._load_urls_to_tree()
        self._update_status_bar()

    def _load_urls_to_tree(self, results=None):
        """将 URL 列表加载到 Treeview"""
        for item in self.tree.get_children():
            self.tree.delete(item)

        group_id = self._get_selected_group_id()
        if group_id:
            urls = self.config.get_urls_by_group(group_id)
        else:
            urls = self.config.get_urls()

        result_map = {}
        if results:
            for r in results:
                result_map[r.name] = r

        for idx, item in enumerate(urls):
            name = item["name"]
            url = item["url"]
            contact = item.get("contact", "")
            r = result_map.get(name)

            if r:
                if r.is_ok and (r.embedded_url is None or r.embedded_ok):
                    status = "✓"
                elif r.is_ok and not r.embedded_ok:
                    status = "⚠"
                else:
                    status = "✗"
                cert_disp = r.cert_display if r.cert_display else "—"
            else:
                status = "—"
                # 未扫描时，根据协议显示
                cert_disp = "—" if not url.lower().startswith("https://") else "待检"

            # 存储实际索引到 iid 以便编辑删除
            self.tree.insert("", tk.END, iid=f"url_{idx}",
                             values=(status, name, url, cert_disp, contact))

        # 确保 tag 配置已注册（供实时更新使用）
        self.tree.tag_configure("ok", foreground="#27ae60", font=FONT_NORMAL)
        self.tree.tag_configure("warn", foreground="#f39c12", font=FONT_NORMAL)
        self.tree.tag_configure("error", foreground="#e74c3c", font=FONT_NORMAL)
        self.tree.tag_configure("cert_error", foreground="#e74c3c")
        self.tree.tag_configure("cert_warn", foreground="#f39c12")

        # 行颜色
        for item in self.tree.get_children():
            vals = self.tree.item(item, "values")
            tags = []
            if vals[0] == "✗":
                tags.append("error")
            elif vals[0] == "⚠":
                tags.append("warn")
            elif vals[0] == "✓":
                tags.append("ok")
            cert_val = vals[3]
            if cert_val.startswith("✗"):
                tags.append("cert_error")
            elif cert_val.startswith("⚠"):
                tags.append("cert_warn")
            if tags:
                self.tree.item(item, tags=tags)

    def _get_selected_url_index(self):
        """获取选中的 URL 在全局列表中的索引"""
        selected = self.tree.selection()
        if not selected:
            return None
        iid = selected[0]
        if iid.startswith("url_"):
            return int(iid[4:])
        return None

    def _find_global_index(self, display_index):
        """将 Treeview 中的显示索引转换为全局索引"""
        group_id = self._get_selected_group_id()
        if group_id:
            filtered = self.config.get_urls_by_group(group_id)
            if 0 <= display_index < len(filtered):
                item = filtered[display_index]
                all_urls = self.config.get_urls()
                for i, u in enumerate(all_urls):
                    if u["name"] == item["name"] and u["url"] == item["url"]:
                        return i
            return None
        else:
            return display_index if 0 <= display_index < len(self.config.get_urls()) else None

    def _add_url(self):
        """添加 URL"""
        dialog = UrlEditDialog(self.root, self.config, title="添加URL",
                                group_id=self._get_selected_group_id())
        if dialog.result:
            name, url, group_id, contact = dialog.result
            self.config.add_url(name, url, group_id, contact)
            self._load_urls_to_tree()
            self._update_status_bar()
            self._log(f"已添加: {name}")

    def _edit_url(self):
        """编辑选中的 URL"""
        gidx = self._get_selected_url_index()
        if gidx is None:
            messagebox.showinfo("提示", "请先选择一个 URL")
            return

        global_idx = self._find_global_index(gidx)
        if global_idx is None:
            return

        urls = self.config.get_urls()
        item = urls[global_idx]
        dialog = UrlEditDialog(self.root, self.config, title="编辑URL",
                                name=item["name"], url=item["url"],
                                group_id=item.get("group_id", ""),
                                contact=item.get("contact", ""))
        if dialog.result:
            name, url, group_id, contact = dialog.result
            self.config.update_url(global_idx, name, url, group_id, contact)
            self._load_urls_to_tree()
            self._log(f"已更新: {name}")

    def _delete_url(self):
        """删除选中的 URL"""
        gidx = self._get_selected_url_index()
        if gidx is None:
            messagebox.showinfo("提示", "请先选择一个 URL")
            return

        global_idx = self._find_global_index(gidx)
        if global_idx is None:
            return

        urls = self.config.get_urls()
        name = urls[global_idx]["name"]
        if messagebox.askyesno("确认删除", f"确定要删除「{name}」吗？"):
            self.config.delete_url(global_idx)
            self._load_urls_to_tree()
            self._log(f"已删除: {name}")

    def _on_tree_double_click(self, event):
        """双击打开网址"""
        selected = self.tree.selection()
        if not selected:
            return
        vals = self.tree.item(selected[0], "values")
        if len(vals) >= 3:
            url = vals[2]
            if url and url.startswith(('http://', 'https://')):
                webbrowser.open(url)
                self._log(f"已打开: {vals[1]} → {url}")

    def _import_from_md(self):
        """从 Markdown 文件导入 URL"""
        filepath = filedialog.askopenfilename(
            title="选择 Markdown 文件",
            filetypes=[("Markdown files", "*.md"), ("All files", "*.*")]
        )
        if not filepath:
            return

        # 导入到当前选中组
        group_id = self._get_selected_group_id()

        urls, error = extract_urls_from_markdown(filepath, group_id=group_id)
        if error:
            messagebox.showerror("导入失败", f"读取文件失败:\n{error}")
            return
        if not urls:
            messagebox.showinfo("提示", "文件中未找到任何链接")
            return

        existing = self.config.get_urls()
        existing_urls = {u["url"] for u in existing}

        new_count = 0
        for u in urls:
            if u["url"] not in existing_urls:
                existing.append(u)
                existing_urls.add(u["url"])
                new_count += 1

        if new_count > 0:
            self.config.set_urls(existing)
            self._load_urls_to_tree()
            self._update_status_bar()
            self._log(f"从MD文件导入成功，新增 {new_count} 个URL")
            messagebox.showinfo("导入成功", f"成功导入 {new_count} 个新的URL到当前组")
        else:
            messagebox.showinfo("导入完成", "所有URL已存在，无新增项")

    # ─── 扫描控制 ──────────────────────────────────────────────

    # ─── 调度 UI 动态控件 ────────────────────────────────────

    def _rebuild_schedule_controls(self):
        """根据当前模式重建调度参数控件"""
        for w in self._schedule_controls_frame.winfo_children():
            w.destroy()

        mode = self.config.get_scan_mode()
        mode_name = {"daily": "每天定点", "hourly": "每隔几小时", "days": "每隔几天"}
        self.scan_mode_var.set(mode_name.get(mode, "每天定点"))

        if mode == "daily":
            # 时间选择器
            ttk.Label(self._schedule_controls_frame, text=" 定点:", font=FONT_NORMAL).pack(side=tk.LEFT)
            self.scan_time_var = tk.StringVar()
            default_time = self.config.get_scan_time()
            if default_time not in SCAN_TIME_OPTIONS:
                default_time = "08:00"
            self.scan_time_var.set(default_time)
            c = ttk.Combobox(self._schedule_controls_frame, textvariable=self.scan_time_var,
                             values=SCAN_TIME_OPTIONS, state="readonly", width=7, font=FONT_NORMAL)
            c.pack(side=tk.LEFT, padx=2)
            c.bind('<<ComboboxSelected>>', self._on_scan_param_change)

        elif mode == "hourly":
            # 小时选择器
            self._hourly_value_var = tk.StringVar(value=str(self.config.get_scan_interval_hours()))
            self._hourly_value_var.trace_add("write", lambda *_: self._on_scan_param_change())
            HOUR_OPTIONS = [str(x) for x in range(1, 25)]
            c = ttk.Combobox(self._schedule_controls_frame, textvariable=self._hourly_value_var,
                             values=HOUR_OPTIONS, state="readonly", width=5, font=FONT_NORMAL)
            c.pack(side=tk.LEFT, padx=2)
            ttk.Label(self._schedule_controls_frame, text=" 小时", font=FONT_NORMAL).pack(side=tk.LEFT)

        elif mode == "days":
            # 天数 + 时间选择器
            self._days_value_var = tk.StringVar(value=str(self.config.get_scan_interval_days()))
            self._days_value_var.trace_add("write", lambda *_: self._on_scan_param_change())
            DAY_OPTIONS = [str(x) for x in [1, 2, 3, 4, 5, 6, 7, 10, 15, 20, 30]]
            c1 = ttk.Combobox(self._schedule_controls_frame, textvariable=self._days_value_var,
                              values=DAY_OPTIONS, state="readonly", width=5, font=FONT_NORMAL)
            c1.pack(side=tk.LEFT, padx=2)
            ttk.Label(self._schedule_controls_frame, text=" 天", font=FONT_NORMAL).pack(side=tk.LEFT)

            self.scan_time_var = tk.StringVar()
            default_time = self.config.get_scan_time()
            if default_time not in SCAN_TIME_OPTIONS:
                default_time = "08:00"
            self.scan_time_var.set(default_time)
            ttk.Label(self._schedule_controls_frame, text=" 定点:", font=FONT_NORMAL).pack(side=tk.LEFT)
            c2 = ttk.Combobox(self._schedule_controls_frame, textvariable=self.scan_time_var,
                              values=SCAN_TIME_OPTIONS, state="readonly", width=7, font=FONT_NORMAL)
            c2.pack(side=tk.LEFT, padx=2)
            c2.bind('<<ComboboxSelected>>', self._on_scan_param_change)

    def _on_scan_mode_change(self, event=None):
        """定时模式切换"""
        MODE_MAP = {"每天定点": "daily", "每隔几小时": "hourly", "每隔几天": "days"}
        mode = MODE_MAP.get(self.scan_mode_var.get(), "daily")
        self.config.set_scan_mode(mode)
        self._rebuild_schedule_controls()
        if self._scheduler_running:
            self._schedule_next_scan()
        else:
            self._update_next_scan_display()
        self._log(f"定时模式已切换: {self.scan_mode_var.get()}")

    def _on_scan_param_change(self, *args):
        """定时参数变更（时间/小时/天）"""
        mode = self.config.get_scan_mode()
        if mode == "daily":
            self.config.set_scan_time(self.scan_time_var.get())
        elif mode == "hourly":
            self.config.set_scan_interval_hours(int(self._hourly_value_var.get()))
        elif mode == "days":
            self.config.set_scan_interval_days(int(self._days_value_var.get()))
            self.config.set_scan_time(self.scan_time_var.get())

        if self._scheduler_running:
            self._schedule_next_scan()
        else:
            self._update_next_scan_display()
        self._log(f"定时参数已更新: {self.config.get_scan_summary()}")

    # ─── 扫描控制 ──────────────────────────────────────────────

    def _start_scan(self):
        self._is_scheduled_scan = False  # 手动扫描
        if self._scanning:
            return
        self._scanning = True
        self._scan_start_time = datetime.now()
        self.scan_btn.config(state=tk.DISABLED, text="扫描中...")
        self.import_btn.config(state=tk.DISABLED)
        self._log("=" * 50)
        self._log(f"开始扫描... ({datetime.now().strftime('%H:%M:%S')})")

        # 跟随组过滤：选"全部"扫全部，选某组只扫该组
        group_id = self._get_selected_group_id()
        if group_id:
            urls = self.config.get_urls_by_group(group_id)
            group_name = self.group_var.get()
            self._log(f"  当前组: {group_name} ({len(urls)} 个URL)")
        else:
            urls = self.config.get_urls()
            self._log(f"  全部URL ({len(urls)} 个)")

        if not urls:
            self._log("URL 列表为空，跳过扫描")
            self._scanning = False
            self.scan_btn.config(state=tk.NORMAL, text="立即扫描")
            self.import_btn.config(state=tk.NORMAL)
            return

        self.status_label.config(text=f"正在扫描 {len(urls)} 个URL...")

        def _do_scan():
            def progress(current, total, result):
                self.root.after(0, lambda: self._update_progress(current, total, result))
            results = self.scanner.scan_all(urls, progress_callback=progress)
            self.root.after(0, lambda: self._on_scan_complete(results))

        thread = threading.Thread(target=_do_scan, daemon=True)
        thread.start()

    def _update_progress(self, current, total, result):
        symbol = "✓" if result.is_ok else "✗"
        if result.is_ok and result.embedded_url is not None and not result.embedded_ok:
            symbol = "⚠"
        self._log(f"  [{current}/{total}] {symbol} {result.name}: {result.summary}")

        # 状态栏：显示已用时 + 进度
        elapsed = ""
        if self._scan_start_time:
            secs = int((datetime.now() - self._scan_start_time).total_seconds())
            if secs >= 60:
                elapsed = f" 已用{secs//60}分{secs%60}秒"
            else:
                elapsed = f" 已用{secs}秒"
        remaining = total - current
        self.status_label.config(
            text=f"扫描中 {current}/{total} {elapsed} | 当前: {result.name} (剩余{remaining}个)")


        # 实时更新树中该行的状态和证书列
        cert_disp = result.cert_display if result.cert_display else "—"
        for item in self.tree.get_children():
            vals = self.tree.item(item, "values")
            if len(vals) >= 4 and vals[2] == result.url:
                self.tree.item(item, values=(symbol, vals[1], vals[2], cert_disp, vals[4]))
                # 实时上色
                tags = []
                if symbol == "✗":
                    tags.append("error")
                elif symbol == "⚠":
                    tags.append("warn")
                elif symbol == "✓":
                    tags.append("ok")
                if cert_disp.startswith("✗"):
                    tags.append("cert_error")
                elif cert_disp.startswith("⚠"):
                    tags.append("cert_warn")
                if tags:
                    self.tree.item(item, tags=tags)
                break

    def _on_scan_complete(self, results):
        self._scanning = False
        self.scan_btn.config(state=tk.NORMAL, text="立即扫描")
        self.import_btn.config(state=tk.NORMAL)

        self._load_urls_to_tree(results)

        total = len(results)
        failed = [r for r in results if not r.is_ok or
                  (r.embedded_url is not None and not r.embedded_ok)]
        failed_count = len(failed)

        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        if failed_count == 0:
            self._log(f"✓ 扫描完成，全部 {total} 个URL正常")
            self.status_label.config(text=f"上次扫描: {timestamp} - 全部正常")
        else:
            self._log(f"⚠ 扫描完成，{failed_count}/{total} 个URL异常:")
            for r in failed:
                contact = self._get_url_contact(r.name)
                contact_str = f" [联系人: {contact}]" if contact else ""
                self._log(f"     ✗ {r.name}: {r.summary}{contact_str}")
            self.status_label.config(
                text=f"上次扫描: {timestamp} - {failed_count} 个异常")

        result_data = {
            "timestamp": timestamp, "total": total,
            "failed": failed_count,
            "details": [{"name": r.name, "status": r.summary, "url": r.url}
                        for r in results]
        }
        self.config.add_scan_result(result_data)

        if failed_count > 0 and self._is_scheduled_scan:
            email_cfg = self.config.get_email_config()
            if email_cfg.get("enabled") and email_cfg.get("sender_email"):
                self._send_notification(results)
        elif failed_count > 0 and not self._is_scheduled_scan:
            self._log("  ↳ 手动扫描不发送邮件通知（仅定时扫描触发通知）")

        if self._scheduler_running:
            self._schedule_next_scan()
        else:
            self._update_next_scan_display()

    def _get_url_contact(self, name):
        for u in self.config.get_urls():
            if u["name"] == name:
                return u.get("contact", "")
        return ""

    def _send_notification(self, results):
        email_cfg = self.config.get_email_config()
        failed_list = [r for r in results if not r.is_ok or
                       (r.embedded_url is not None and not r.embedded_ok)]
        failed_count = len(failed_list)

        enriched = []
        for r in results:
            r.contact = self._get_url_contact(r.name)
            enriched.append(r)

        html = build_report_html(enriched, failed_only=True)
        ok, err = send_email(
            smtp_server=email_cfg["smtp_server"],
            smtp_port=email_cfg["smtp_port"],
            use_ssl=email_cfg["use_ssl"],
            sender_email=email_cfg["sender_email"],
            sender_password=email_cfg["sender_password"],
            recipient_email=email_cfg["recipient_email"],
            subject=f"[告警] URL监测 {failed_count} 个URL异常",
            html_content=html
        )
        if ok:
            self._log("✓ 异常通知邮件已发送")
        else:
            self._log(f"✗ 邮件发送失败: {err}")

    # ─── 定时扫描 ──────────────────────────────────────────────

    def _calc_next_scan(self):
        """根据当前模式计算下次扫描时间，返回 datetime"""
        mode = self.config.get_scan_mode()
        now = datetime.now()

        if mode == "daily":
            h, m = map(int, self.config.get_scan_time().split(":"))
            next_scan = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if next_scan <= now:
                next_scan += timedelta(days=1)

        elif mode == "hourly":
            hours = self.config.get_scan_interval_hours()
            next_scan = now + timedelta(hours=hours)

        elif mode == "days":
            days = self.config.get_scan_interval_days()
            h, m = map(int, self.config.get_scan_time().split(":"))
            next_scan = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if next_scan <= now:
                next_scan += timedelta(days=days)
        else:
            next_scan = now + timedelta(hours=24)

        return next_scan

    def _schedule_next_scan(self):
        if self._timer_id:
            self.root.after_cancel(self._timer_id)
            self._timer_id = None

        next_scan = self._calc_next_scan()
        now = datetime.now()
        ms_until = int((next_scan - now).total_seconds() * 1000)
        self._timer_id = self.root.after(max(ms_until, 1000), self._on_timer_scan)
        self._update_status_bar()

    def _on_timer_scan(self):
        self._timer_id = None
        self._start_scheduled_scan()

    def _start_scheduled_scan(self):
        """定时扫描：始终扫描全部URL"""
        self._is_scheduled_scan = True
        if self._scanning:
            return
        self._scan_start_time = datetime.now()
        all_urls = self.config.get_urls()
        if not all_urls:
            self._log("定时扫描: URL 列表为空，跳过")
            if self._scheduler_running:
                self._schedule_next_scan()
            return

        self._scanning = True
        self.scan_btn.config(state=tk.DISABLED, text="扫描中...")
        self.import_btn.config(state=tk.DISABLED)
        self._log("=" * 50)
        self._log(f"定时扫描启动... ({datetime.now().strftime('%H:%M:%S')})")
        self._log(f"  扫描全部 {len(all_urls)} 个URL")
        self.status_label.config(text=f"定时扫描中... {len(all_urls)} 个URL")

        def _do_scan():
            def progress(current, total, result):
                self.root.after(0, lambda: self._update_progress(current, total, result))
            results = self.scanner.scan_all(all_urls, progress_callback=progress)
            self.root.after(0, lambda: self._on_scan_complete(results))

        thread = threading.Thread(target=_do_scan, daemon=True)
        thread.start()

    def _toggle_scheduler(self):
        if self._scheduler_running:
            self._scheduler_running = False
            if self._timer_id:
                self.root.after_cancel(self._timer_id)
                self._timer_id = None
            self.schedule_btn.config(text="▶ 开始定时")
            self._log("■ 定时扫描已停止")
            self._update_status_bar()
        else:
            self._scheduler_running = True
            self.schedule_btn.config(text="■ 停止定时")
            self._log(f"▶ 定时扫描已启动 ({self.config.get_scan_summary()})")
            self._schedule_next_scan()
            self._update_status_bar()

    def _update_next_scan_display(self):
        """更新下次扫描时间显示（不安排实际定时器）"""
        try:
            next_scan = self._calc_next_scan()
            summary = self.config.get_scan_summary()
            self.next_scan_label.config(
                text=f"下次扫描: {next_scan.strftime('%Y-%m-%d %H:%M')}  ({summary}) [未启动]")
        except Exception:
            self.next_scan_label.config(text="下次扫描: 未知 [未启动]")

    # ─── 其他功能 ──────────────────────────────────────────────

    def _email_config(self):
        dialog = EmailConfigDialog(self.root, self.config.get_email_config())
        if dialog.result:
            self.config.set_email_config(dialog.result)
            self._update_status_bar()
            self._log("✓ 邮箱配置已保存")

    def _generate_today_report(self):
        try:
            history = self.config.data.get("scan_history", [])
            today = datetime.now().strftime('%Y-%m-%d')
            today_records = [h for h in history if h.get("timestamp", "").startswith(today)]

            if not today_records:
                self._log("今日尚无扫描记录，请先点击「立即扫描」")
                messagebox.showinfo("提示", "今日尚无扫描记录\n请先点击「立即扫描」进行扫描")
                return

            total_scans = len(today_records)
            total_failed = sum(r.get("failed", 0) for r in today_records)

            email_cfg = self.config.get_email_config()
            if not email_cfg.get("sender_email"):
                messagebox.showinfo("提示", "请先配置邮箱")
                return

            all_details = []
            for r in today_records:
                all_details.extend(r.get("details", []))

            class FakeResult:
                def __init__(self, name, url, summary, timestamp, is_ok, contact=""):
                    self.name = name
                    self.url = url
                    self.summary = summary
                    self.timestamp = timestamp
                    self.is_ok = is_ok
                    self.embedded_url = None
                    self.embedded_ok = True
                    self.contact = contact

            all_items = []
            for d in all_details:
                is_ok = "正常" in d.get("status", "") or d.get("status", "").startswith("✓")
                all_items.append(FakeResult(
                    name=d["name"], url=d.get("url", ""),
                    summary=d.get("status", ""),
                    timestamp=d.get("timestamp", today),
                    is_ok=is_ok,
                    contact=self._get_url_contact(d["name"])
                ))

            # 只取异常项
            failed_items = [r for r in all_items if not r.is_ok]
            if not failed_items:
                self._log("今日全部正常，无需发送报告")
                messagebox.showinfo("提示", "今日全部正常，无需发送报告")
                return

            html = build_report_html(all_items, failed_only=True)
            self._log(f"正在发送今日异常报告... ({len(failed_items)}个异常URL)")
            ok, err = send_email(
                smtp_server=email_cfg["smtp_server"],
                smtp_port=email_cfg["smtp_port"],
                use_ssl=email_cfg["use_ssl"],
                sender_email=email_cfg["sender_email"],
                sender_password=email_cfg["sender_password"],
                recipient_email=email_cfg["recipient_email"],
                subject=f"[日报] URL监测 - {today} (扫描{total_scans}次)",
                html_content=html
            )
            if ok:
                self._log(f"✓ 异常报告已发送 ({len(failed_items)}个异常)")
                messagebox.showinfo("成功", f"异常报告已发送到邮箱\n共 {len(failed_items)} 个异常URL")
            else:
                self._log(f"✗ 报告发送失败: {err}")
                messagebox.showerror("发送失败", f"邮件发送失败:\n{err}")
        except Exception as e:
            import traceback
            err_msg = f"生成报告时出错: {e}"
            self._log(f"✗ {err_msg}")
            self._log(traceback.format_exc())
            messagebox.showerror("错误", f"{err_msg}\n\n详情见日志")

    def _clear_log(self):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _update_status_bar(self):
        urls = self.config.get_urls()
        self.status_label.config(text=f"共 {len(urls)} 个URL  |  配置: {self.config_file_label}")

        email_cfg = self.config.get_email_config()
        if email_cfg.get("sender_email") and email_cfg.get("recipient_email"):
            self.email_status_label.config(
                text=f"📧 已配置 ({email_cfg['sender_email']})", foreground="#27ae60")
        else:
            self.email_status_label.config(text="📧 未配置邮箱", foreground="#e74c3c")

        if self._scheduler_running:
            try:
                next_scan = self._calc_next_scan()
                summary = self.config.get_scan_summary()
                self.next_scan_label.config(
                    text=f"定时运行中 | 下次扫描: {next_scan.strftime('%Y-%m-%d %H:%M')}  ({summary})",
                    foreground="#2c3e50")
            except Exception:
                self.next_scan_label.config(text="定时运行中", foreground="#2c3e50")
        else:
            self.next_scan_label.config(
                text="定时任务已停止（点击「开始定时」启动）", foreground="#999")

    def _log(self, message):
        self.log_text.config(state=tk.NORMAL)
        ts = datetime.now().strftime('%H:%M:%S')
        self.log_text.insert(tk.END, f"[{ts}] {message}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    # ─── 系统托盘 ──────────────────────────────────────────────

    def _on_close_request(self):
        """点击关闭按钮时：询问最小化到托盘还是退出"""
        result = messagebox.askyesnocancel(
            "URL 监测工具",
            "要退出程序还是最小化到系统托盘（右下角）？\n\n"
            "「是」→ 退出程序\n"
            "「否」→ 最小化到托盘\n"
            "「取消」→ 继续运行",
            icon=messagebox.QUESTION
        )
        if result is True:      # 是 → 退出
            self._on_close()
        elif result is False:   # 否 → 最小化到托盘
            self._minimize_to_tray()

    def _create_tray_icon(self):
        """创建系统托盘图标"""
        if self._tray_icon:
            return self._tray_icon

        image = _create_app_icon(64)
        menu = pystray.Menu(
            pystray.MenuItem("显示窗口", self._show_from_tray, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出程序", self._tray_quit),
        )
        self._tray_icon = pystray.Icon("UrlChecker", image, "URL 监测工具", menu)
        return self._tray_icon

    def _minimize_to_tray(self):
        """最小化到系统托盘"""
        self.root.withdraw()

        # 启动托盘线程（仅首次）
        if self._tray_thread is None or not self._tray_thread.is_alive():
            icon = self._create_tray_icon()
            self._tray_thread = threading.Thread(target=icon.run, daemon=True)
            self._tray_thread.start()
            self._log("⇣ 已最小化到系统托盘")

    def _show_from_tray(self, icon=None, item=None):
        """从托盘恢复窗口"""
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _tray_quit(self, icon=None, item=None):
        """从托盘菜单退出"""
        if self._tray_icon:
            self._tray_icon.stop()
            self._tray_icon = None
        # 在主线程中执行关闭
        self.root.after(0, self._on_close)

    def _on_close(self):
        """完全退出程序"""
        if self._timer_id:
            self.root.after_cancel(self._timer_id)
        if self._tray_icon:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        self.scanner.close()
        self.root.destroy()
