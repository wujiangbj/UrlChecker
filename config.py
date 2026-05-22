"""
配置管理模块 - 负责 URL 列表、组管理、扫描间隔、邮箱设置的 JSON 存取
"""
import json
import os
import sys
import re
import uuid


def get_config_dir():
    """获取配置文件存储目录（exe 同目录或当前目录）"""
    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return base


CONFIG_FILE = os.path.join(get_config_dir(), "url_checker_config.json")

DEFAULT_GROUP_ID = "group_default"

DEFAULT_CONFIG = {
    "scan_mode": "daily",
    "scan_time": "08:00",
    "scan_interval_hours": 6,
    "scan_interval_days": 3,
    "email": {
        "enabled": False,
        "smtp_server": "smtp.qq.com",
        "smtp_port": 465,
        "use_ssl": True,
        "sender_email": "",
        "sender_password": "",
        "recipient_email": ""
    },
    "groups": [
        {"id": DEFAULT_GROUP_ID, "name": "新楼大屏展示系统"}
    ],
    "urls": [
        {"name": "首页", "url": "http://10.1.2.2/#/zhihui/home", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "全球城市", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E5%8C%BA%E5%9F%9F&subTitle=%E7%B2%A4%E6%B8%AF%E6%BE%B3&url=http://10.1.2.5:81/caupdBI.html", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "国家空间", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E5%9B%BD%E5%AE%B6%E7%A9%BA%E9%97%B4&subTitle=%E5%9B%BD%E5%AE%B6%E7%A9%BA%E9%97%B4&url=http://10.1.2.8/", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "人口", "url": "http://10.1.2.2/#/liveChina/population?showHeader=true&title=%E4%BA%BA%E5%B1%85%E4%B8%AD%E5%9B%BD&subTitle=%E4%BA%BA%E5%8F%A3&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "经济产业", "url": "http://10.1.2.2/#/liveChina/economy?showHeader=true&title=%E4%BA%BA%E5%B1%85%E4%B8%AD%E5%9B%BD&subTitle=%E7%BB%8F%E6%B5%8E%E4%BA%A7%E4%B8%9A&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "资源环境", "url": "http://10.1.2.2/#/liveChina/environment?showHeader=true&title=%E4%BA%BA%E5%B1%85%E4%B8%AD%E5%9B%BD&subTitle=%E7%8E%AF%E5%A2%83&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "城市体征", "url": "http://10.1.2.2/#/external?showHeader=true&title=%E4%BA%BA%E5%B1%85%E4%B8%AD%E5%9B%BD&subTitle=%E5%9F%8E%E5%B8%82%E4%BD%93%E5%BE%81&url=http://10.1.2.16:8080/home-page-second/%23/largeOneMap?isShow=true", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "城市评估", "url": "http://10.1.2.2/#/liveChina/cityPortrait?showHeader=true&title=%E4%BA%BA%E5%B1%85%E4%B8%AD%E5%9B%BD&subTitle=%E5%9F%8E%E5%B8%82%E8%AF%84%E4%BC%B0&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "京津冀", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E5%8C%BA%E5%9F%9F&subTitle=%E4%BA%AC%E6%B4%A5%E5%86%80&url=http://10.10.2.84:8080/%23/", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "长三角", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E5%8C%BA%E5%9F%9F&subTitle=%E9%95%BF%E4%B8%89%E8%A7%92&url=http://10.1.2.7:8080/%23/population", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "粤港澳", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E5%8C%BA%E5%9F%9F&subTitle=%E7%B2%A4%E6%B8%AF%E6%BE%B3&url=http://10.1.2.5:81/caupdBI.html", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "成渝", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E5%8C%BA%E5%9F%9F&subTitle=%E6%88%90%E6%B8%9D&url=http://10.1.2.17/City_Portrait/", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "城镇住房", "url": "http://10.1.2.2/#/majorDomain/housing?showHeader=true&title=%E9%87%8D%E7%82%B9%E9%A2%86%E5%9F%9F&subTitle=%E5%9F%8E%E9%95%87%E4%BD%8F%E6%88%BF&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "完整社区", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E9%A2%86%E5%9F%9F&subTitle=%E5%AE%8C%E6%95%B4%E7%A4%BE%E5%8C%BA&url=http://101.254.248.164:8071/%23/completeCommunity/oneMapSupervision", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "城市体检", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E9%A2%86%E5%9F%9F&subTitle=%E5%9F%8E%E5%B8%82%E4%BD%93%E6%A3%80&url=http://101.254.248.182", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "历史文化保护", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E9%A2%86%E5%9F%9F&subTitle=%E5%8E%86%E5%8F%B2%E6%96%87%E5%8C%96%E4%BF%9D%E6%8A%A4&url=http://10.1.2.6:8086/?showHeader=false", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "传统村落", "url": "http://10.1.2.2/#/majorDomain/traditional-village?showHeader=true&title=%E9%87%8D%E7%82%B9%E9%A2%86%E5%9F%9F&subTitle=%E4%BC%A0%E7%BB%9F%E6%9D%91%E8%90%BD&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "路网密度", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E9%A2%86%E5%9F%9F&subTitle=%E8%B7%AF%E7%BD%91%E5%AF%86%E5%BA%A6&url=http://124.193.227.78:18035/road_density_outer/%23/", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "TOD", "url": "http://10.1.2.2/#/external?showHeader=false&title=%E9%87%8D%E7%82%B9%E9%A2%86%E5%9F%9F&subTitle=TOD&url=http://10.1.2.3/quantification-app/%23/todMonitor?", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "指数发布", "url": "http://10.1.2.2/#/zhongguizhishu/publish?showHeader=true&title=%E4%B8%AD%E8%A7%84%E6%8C%87%E6%95%B0&subTitle=%E6%8C%87%E6%95%B0%E5%8F%91%E5%B8%83&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "智库报告", "url": "http://10.1.2.2/#/zhongguizhishu/report?showHeader=true&title=%E4%B8%AD%E8%A7%84%E6%8C%87%E6%95%B0&subTitle=%E6%99%BA%E5%BA%93%E6%8A%A5%E5%91%8A&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
        {"name": "智绘产品", "url": "http://10.1.2.2/#/product?showHeader=true&title=%E6%99%BA%E7%BB%98%E4%BA%A7%E5%93%81&subTitle=%E6%99%BA%E7%BB%98%E4%BA%A7%E5%93%81&url", "group_id": DEFAULT_GROUP_ID, "contact": ""},
    ],
    "scan_history": []
}


def extract_urls_from_markdown(filepath, group_id=""):
    """
    从 Markdown 文件中提取所有链接及其显示名称。
    返回 [{"name": "xxx", "url": "http://...", "group_id": "...", "contact": ""}, ...]
    """
    results = []
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        return results, str(e)

    pattern = r'\[([^\]]+)\]\(([^)]+)\)'
    matches = re.findall(pattern, content)
    seen = set()
    for name, url in matches:
        name = name.strip().lstrip('*').strip()
        url = url.strip()
        if url and name and url not in seen:
            seen.add(url)
            results.append({"name": name, "url": url, "group_id": group_id, "contact": ""})

    return results, None


def migrate_url_item(item):
    """确保旧版 URL item 有 group_id 和 contact 字段"""
    if "group_id" not in item:
        item["group_id"] = DEFAULT_GROUP_ID
    if "contact" not in item:
        item["contact"] = ""
    return item


class ConfigManager:
    """配置管理器"""

    def __init__(self, filepath=None):
        self.filepath = filepath or CONFIG_FILE
        self.data = {}
        self.load()

    def load(self):
        """从文件加载配置"""
        try:
            if os.path.exists(self.filepath):
                with open(self.filepath, 'r', encoding='utf-8') as f:
                    self.data = json.load(f)
            else:
                self.data = dict(DEFAULT_CONFIG)
                self.save()
        except Exception:
            self.data = dict(DEFAULT_CONFIG)
            self.save()

        # 迁移：确保 groups 字段存在
        if "groups" not in self.data:
            self.data["groups"] = [{"id": DEFAULT_GROUP_ID, "name": "新楼大屏展示系统"}]
            self.save()

        # 迁移：确保所有 URL 有 group_id 和 contact
        urls = self.data.get("urls", [])
        changed = False
        for i, u in enumerate(urls):
            old = dict(u)
            urls[i] = migrate_url_item(u)
            if urls[i] != old:
                changed = True
        if changed:
            self.data["urls"] = urls
            self.save()

    def save(self):
        """保存配置到文件"""
        try:
            with open(self.filepath, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            return True
        except Exception:
            return False

    # ─── 组管理 ─────────────────────────────────────────────

    def get_groups(self):
        """获取所有组列表 [{"id": "...", "name": "..."}, ...]"""
        return self.data.get("groups", [])

    def get_group_name(self, group_id):
        """根据 group_id 获取组名称"""
        for g in self.get_groups():
            if g["id"] == group_id:
                return g["name"]
        return group_id

    def add_group(self, name):
        """新增组，返回组 id"""
        groups = self.get_groups()
        gid = f"group_{uuid.uuid4().hex[:8]}"
        groups.append({"id": gid, "name": name})
        self.data["groups"] = groups
        self.save()
        return gid

    def rename_group(self, group_id, new_name):
        """重命名组"""
        groups = self.get_groups()
        for g in groups:
            if g["id"] == group_id:
                g["name"] = new_name
                break
        self.data["groups"] = groups
        self.save()

    def delete_group(self, group_id):
        """删除组，该组下的 URL 会回到未分组状态"""
        if group_id == DEFAULT_GROUP_ID:
            return False  # 默认组不可删除
        groups = self.get_groups()
        self.data["groups"] = [g for g in groups if g["id"] != group_id]
        # 将该组下 URL 的 group_id 清空
        urls = self.get_urls()
        for u in urls:
            if u.get("group_id") == group_id:
                u["group_id"] = ""
        self.data["urls"] = urls
        self.save()
        return True

    # ─── URL 管理 ───────────────────────────────────────────

    def get_urls(self):
        """获取所有 URL 列表"""
        return self.data.get("urls", [])

    def set_urls(self, urls):
        """设置 URL 列表"""
        self.data["urls"] = urls
        self.save()

    def get_urls_by_group(self, group_id):
        """获取指定组的 URL 列表"""
        all_urls = self.get_urls()
        if not group_id:
            return all_urls
        return [u for u in all_urls if u.get("group_id") == group_id]

    def add_url(self, name, url, group_id="", contact=""):
        """添加一个 URL"""
        urls = self.get_urls()
        urls.append({"name": name, "url": url, "group_id": group_id, "contact": contact})
        self.set_urls(urls)

    def update_url(self, index, name, url, group_id="", contact=""):
        """更新指定索引的 URL"""
        urls = self.get_urls()
        if 0 <= index < len(urls):
            urls[index] = {"name": name, "url": url, "group_id": group_id, "contact": contact}
            self.set_urls(urls)

    def delete_url(self, index):
        """删除指定索引的 URL"""
        urls = self.get_urls()
        if 0 <= index < len(urls):
            urls.pop(index)
            self.set_urls(urls)

    # ─── 扫描设置 ───────────────────────────────────────────

    def get_scan_mode(self):
        """获取定时模式: daily / hourly / days"""
        return self.data.get("scan_mode", "daily")

    def set_scan_mode(self, mode):
        """设置定时模式"""
        self.data["scan_mode"] = mode
        self.save()

    def get_scan_time(self):
        """获取每天/每N天的定点扫描时间 (HH:MM)"""
        return self.data.get("scan_time", "08:00")

    def set_scan_time(self, time_str):
        """设置定点扫描时间 (HH:MM)"""
        self.data["scan_time"] = time_str
        self.save()

    def get_scan_interval_hours(self):
        """获取每隔几小时（用于 hourly 模式）"""
        return self.data.get("scan_interval_hours", 6)

    def set_scan_interval_hours(self, hours):
        """设置每隔几小时"""
        self.data["scan_interval_hours"] = hours
        self.save()

    def get_scan_interval_days(self):
        """获取每隔几天（用于 days 模式）"""
        return self.data.get("scan_interval_days", 3)

    def set_scan_interval_days(self, days):
        """设置每隔几天"""
        self.data["scan_interval_days"] = days
        self.save()

    def get_scan_summary(self):
        """返回定时策略的文字描述"""
        mode = self.get_scan_mode()
        if mode == "daily":
            return f"每天 {self.get_scan_time()}"
        elif mode == "hourly":
            return f"每 {self.get_scan_interval_hours()} 小时"
        elif mode == "days":
            return f"每 {self.get_scan_interval_days()} 天 {self.get_scan_time()}"
        return "未知"

    def get_email_config(self):
        """获取邮箱配置"""
        return self.data.get("email", DEFAULT_CONFIG["email"])

    def set_email_config(self, email_cfg):
        """设置邮箱配置"""
        self.data["email"] = email_cfg
        self.save()

    def add_scan_result(self, result):
        """添加扫描结果到历史"""
        history = self.data.get("scan_history", [])
        history.append(result)
        if len(history) > 200:
            history = history[-200:]
        self.data["scan_history"] = history
        self.save()
