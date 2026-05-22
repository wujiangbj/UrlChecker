# URL 监测工具

Windows GUI 工具，用于定时监测一组 URL 的健康状态，支持异常邮件通知和 SSL 证书到期预警。

---

## 功能特性

- **定时/手动扫描** URL 可访问性
- **组管理**：支持分组管理不同网站的 URL
- **联系人**：每个 URL 可配置联系人，便于异常时通知
- **SSL 证书检测**：HTTPS 站点自动检查证书有效期
- **证书到期预警**：证书剩余 ≤2 天时自动邮件通知
- **系统托盘运行**：最小化到右下角托盘
- **单实例限制**：同时只能运行一个程序实例
- **实时状态显示**：扫描过程中实时更新 URL 状态
- **异常邮件通知**：仅定时扫描发现异常时自动发送邮件

---

## 界面预览

### 主界面
- 左侧 URL 列表（状态、名称、网址、证书、联系人）
- 右侧扫描日志（实时显示扫描进度和耗时）
- 顶部工具栏（组选择、定时模式、扫描控制）

### 定时模式
- **每天定点**：指定时间每天扫描一次
- **每隔几小时**：如每 6 小时扫描
- **每隔几天**：如每 3 天扫描一次

---

## 下载与使用

### 方式一：直接下载 EXE
从 [Release 页面](https://github.com/wujiangbj/UrlChecker/releases) 下载 `UrlChecker.exe`，双击即可运行。

### 方式二：源码运行
```bash
git clone https://github.com/wujiangbj/UrlChecker.git
cd UrlChecker
pip install -r requirements.txt
python main.py
```

### 方式三：打包自己的 EXE
```bash
pip install -r requirements.txt
pip install pyinstaller
build.bat  # 或手动执行: pyinstaller --onefile --windowed --name "UrlChecker" --icon "app_icon.ico" main.py
```

---

## 使用说明

1. **首次启动**：
   - 从 Markdown 文件导入 URL 列表，或手动添加
   - 配置 SMTP 邮箱用于接收异常通知

2. **设置定时扫描**：
   - 选择定时模式（每天/每小时/每N天）
   - 点击「▶ 开始定时」

3. **手动扫描**：
   - 点击「立即扫描」即可手动触发一次扫描
   - 手动扫描不会触发邮件通知

4. **最小化到托盘**：
   - 点击窗口关闭按钮 → 选择「最小化到托盘」
   - 双击托盘图标恢复窗口

---

## 配置说明

配置文件 `url_checker_config.json`（首次运行后自动生成）：

```json
{
  "scan_mode": "daily",
  "scan_time": "08:00",
  "scan_interval_hours": 6,
  "scan_interval_days": 3,
  "email": {
    "smtp_server": "smtp.qq.com",
    "smtp_port": 465,
    "use_ssl": true,
    "sender_email": "",
    "sender_password": "",
    "recipient_email": ""
  },
  "groups": [...],
  "urls": [...]
}
```

---

## 依赖

- Python 3.13+
- requests - HTTP 请求
- pystray + Pillow - 系统托盘
- cryptography - SSL 证书解析

---

## 更新日志

### v1.0 (2025-05)
- 初始版本发布
- 支持定时/手动扫描
- SSL 证书检测
- 系统托盘运行
- 单实例限制

---

## License

MIT License
