"""
URL 扫描引擎模块 - 负责对 URL 进行 HTTP 健康检查 + SSL 证书检测
"""
import re
import time
import ssl
import socket
import urllib.parse
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 尝试导入 cryptography（requests/urllib3 的依赖，通常已安装）
try:
    from cryptography import x509
    from cryptography.hazmat.backends import default_backend
    HAS_CRYPTOGRAPHY = True
except ImportError:
    HAS_CRYPTOGRAPHY = False


def extract_embedded_url(full_url):
    """
    从 URL 中提取 embeded url 参数（用于网关类地址）。
    例如：http://10.1.2.2/#/external?url=http://10.1.2.5:81/caupdBI.html
    -> 返回 http://10.1.2.5:81/caupdBI.html
    """
    if '#/external' in full_url or '#/liveChina' in full_url:
        try:
            parsed = urllib.parse.urlparse(full_url)
            fragment = parsed.fragment
            if fragment:
                url_match = re.search(r'[?&]url=([^&]+)', fragment)
                if url_match:
                    embedded = urllib.parse.unquote(url_match.group(1))
                    return embedded
        except Exception:
            pass

    try:
        parsed = urllib.parse.urlparse(full_url)
        params = urllib.parse.parse_qs(parsed.query)
        if 'url' in params and params['url']:
            return params['url'][0]
    except Exception:
        pass

    return None


def check_certificate_expiry(hostname, port=443, timeout=10):
    """
    检查 SSL 证书有效期（支持内网自签名证书）。
    返回 (days_remaining, error_message)
    - days_remaining: int（正数表示还有多少天，负数表示已过期多少天）
    - error_message: 出错时为描述文字
    - 正常返回 (days_remaining, None)
    """
    try:
        # ── 方式一：CERT_REQUIRED 模式（能拿到完整证书字典） ──
        # 对于有有效 CA 签名的证书，这会正常返回 dict
        # 对于自签名证书，会抛 SSLError，进入方式二
        context = ssl.create_default_context()
        context.check_hostname = False

        try:
            with socket.create_connection((hostname, port), timeout=timeout) as sock:
                with context.wrap_socket(sock, server_hostname=hostname) as ssock:
                    cert = ssock.getpeercert()
                    if cert:
                        return _parse_cert_dict(cert)
        except ssl.SSLCertVerificationError:
            # 自签名/过期证书 → 走方式二
            pass
        except ssl.SSLError:
            # 其他 SSL 问题 → 走方式二试试
            pass

        # ── 方式二：CERT_NONE + binary_form（拿原始 DER 自己解析） ──
        context2 = ssl.create_default_context()
        context2.check_hostname = False
        context2.verify_mode = ssl.CERT_NONE

        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with context2.wrap_socket(sock, server_hostname=hostname) as ssock:
                # 先试试字典形式
                cert = ssock.getpeercert()
                if cert:
                    return _parse_cert_dict(cert)

                # 字典形式拿不到，试试二进制 DER 格式
                cert_der = ssock.getpeercert(binary_form=True)
                if cert_der and HAS_CRYPTOGRAPHY:
                    return _parse_cert_der(cert_der)
                elif cert_der and not HAS_CRYPTOGRAPHY:
                    # 有二进制证书但没法解析，报个友好的提示
                    return None, "需要安装 cryptography 库才能解析证书"

                return None, "无法获取证书信息（服务器未返回证书）"

    except socket.timeout:
        return None, "证书检查连接超时"
    except socket.gaierror:
        return None, "证书检查域名解析失败"
    except ConnectionRefusedError:
        return None, "证书检查连接被拒绝"
    except ssl.SSLError as e:
        return None, f"SSL 握手失败: {str(e)[:40]}"
    except Exception as e:
        return None, f"证书检查异常: {str(e)[:40]}"


def _parse_cert_dict(cert):
    """从证书 dict（getpeercert 返回格式）中解析有效期"""
    not_after_str = cert.get('notAfter', '')
    if not not_after_str:
        return None, "证书缺少过期时间"

    try:
        # 格式: 'May 12 23:59:59 2026 GMT'
        not_after = datetime.strptime(not_after_str, '%b %d %H:%M:%S %Y %Z')
        days_remaining = (not_after - datetime.now()).days
        return _format_cert_result(days_remaining)
    except ValueError:
        return None, f"证书日期解析失败: {not_after_str}"


def _parse_cert_der(cert_der):
    """用 cryptography 解析 DER 格式的 X.509 证书"""
    try:
        cert_obj = x509.load_der_x509_certificate(cert_der, default_backend())
        not_after = cert_obj.not_valid_after_utc
        days_remaining = (not_after - datetime.now(timezone.utc)).days
        return _format_cert_result(days_remaining)
    except Exception as e:
        return None, f"证书 DER 解析失败: {str(e)[:40]}"


def _format_cert_result(days_remaining):
    """根据剩余天数格式化返回结果"""
    if days_remaining < 0:
        return days_remaining, f"证书已过期 {abs(days_remaining)} 天"
    elif days_remaining <= 2:
        return days_remaining, f"证书 {days_remaining} 天后过期，即将过期"
    elif days_remaining <= 30:
        return days_remaining, f"证书 {days_remaining} 天后过期"
    else:
        return days_remaining, None


class ScanResult:
    """单个 URL 的扫描结果"""

    def __init__(self, name, url, status_code=None, error=None, response_time=None,
                 is_ok=False, embedded_url=None, embedded_ok=False, embedded_error=None,
                 cert_days_remaining=None, cert_error=None):
        self.name = name
        self.url = url
        self.status_code = status_code
        self.error = error
        self.response_time = response_time
        self.is_ok = is_ok
        self.embedded_url = embedded_url
        self.embedded_ok = embedded_ok
        self.embedded_error = embedded_error
        self.cert_days_remaining = cert_days_remaining
        self.cert_error = cert_error
        self.timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    @property
    def has_cert_issue(self):
        """证书有问题（过期或即将过期 ≤7天）"""
        if self.cert_days_remaining is not None and self.cert_days_remaining <= 7:
            return True
        return False

    @property
    def summary(self):
        """返回简短的状态描述"""
        parts = []

        if self.is_ok:
            parts.append(f"✓ 正常 ({self.response_time}ms)")
        else:
            parts.append(f"✗ 异常: {self.error}")

        # 证书问题附加信息
        if self.cert_error:
            parts.append(f"🔒 {self.cert_error}")
        elif self.cert_days_remaining is not None and self.cert_days_remaining <= 30 and self.cert_days_remaining > 7:
            parts.append(f"🔒 证书 {self.cert_days_remaining} 天后过期")

        # 嵌入式后端问题
        if self.embedded_url is not None and not self.embedded_ok:
            parts.append(f"⚠ 后端异常: {self.embedded_error}")

        return " | ".join(parts)

    @property
    def cert_display(self):
        """供 UI 展示的证书状态文字"""
        is_https = self.url.lower().startswith("https://")
        if not is_https:
            return ""
        if self.cert_days_remaining is not None:
            if self.cert_days_remaining < 0:
                return f"✗ 过期{abs(self.cert_days_remaining)}天"
            elif self.cert_days_remaining <= 2:
                return f"⚠ 剩{self.cert_days_remaining}天"
            elif self.cert_days_remaining <= 30:
                return f"⚠ {self.cert_days_remaining}天"
            else:
                return f"✓ {self.cert_days_remaining}天"
        if self.cert_error:
            return f"✗ {self.cert_error[:8]}"
        return "?"


class UrlScanner:
    """URL 扫描器"""

    def __init__(self, timeout=30):
        self.timeout = timeout
        self.session = self._create_session()

    def _create_session(self):
        """创建带重试机制的 requests session（宽松策略）"""
        session = requests.Session()
        retry = Retry(
            total=3,        # 最多重试 3 次（默认2）
            read=3,
            connect=3,
            backoff_factor=1.0,  # 退避间隔 1s（默认0.5）
            status_forcelist=[429, 500, 502, 503, 504],  # 新增 429 限流重试
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount('http://', adapter)
        session.mount('https://', adapter)
        return session

    def check_url(self, name, url):
        """检查单个 URL 的健康状态"""
        result = ScanResult(name=name, url=url)

        # ── 第一步：HTTP 请求检查 ──
        try:
            start = time.time()
            resp = self.session.get(url, timeout=self.timeout, allow_redirects=True)
            elapsed = int((time.time() - start) * 1000)
            result.response_time = elapsed
            result.status_code = resp.status_code
            if resp.status_code < 400:
                result.is_ok = True
            else:
                result.error = f"HTTP {resp.status_code}"
        except requests.exceptions.Timeout:
            result.error = "连接超时"
        except requests.exceptions.ConnectionError:
            result.error = "连接失败（拒绝连接或无法解析）"
        except requests.exceptions.SSLError as e:
            err_msg = str(e)
            if "certificate has expired" in err_msg or "certificate expired" in err_msg:
                result.error = "证书已过期"
                result.cert_error = "证书已过期"
                result.cert_days_remaining = -1
            elif "hostname" in err_msg and "doesn't match" in err_msg:
                result.error = f"SSL 主机名不匹配"
            else:
                result.error = f"SSL 错误: {err_msg[:50]}"
        except requests.exceptions.RequestException as e:
            result.error = f"请求异常: {str(e)[:60]}"
        except Exception as e:
            result.error = f"未知错误: {str(e)[:60]}"

        # ── 第二步：SSL 证书有效期检查（仅 HTTPS） ──
        if url.lower().startswith("https://") and result.cert_error is None:
            try:
                parsed = urllib.parse.urlparse(url)
                hostname = parsed.hostname
                port = parsed.port or 443
                days, err = check_certificate_expiry(hostname, port, self.timeout)
                result.cert_days_remaining = days
                if err:
                    result.cert_error = err

                # 如果证书剩余天数 ≤2，标记为异常（触发邮件通知）
                if days is not None and days <= 2 and result.is_ok:
                    result.is_ok = False
                    if days < 0:
                        result.error = (result.error or "") + f" 证书已过期{abs(days)}天"
                    else:
                        result.error = (result.error or "") + f" 证书{days}天后过期"
            except Exception:
                pass  # 证书检查是附加的，不影响主扫描结果

        # ── 第三步：如果主 URL 正常，检查嵌入的后端 URL ──
        if result.is_ok or (result.error and "证书" in str(result.error)):
            embedded = extract_embedded_url(url)
            if embedded:
                result.embedded_url = embedded
                try:
                    start = time.time()
                    resp = self.session.get(embedded, timeout=self.timeout, allow_redirects=True)
                    elapsed = int((time.time() - start) * 1000)
                    if resp.status_code < 400:
                        result.embedded_ok = True
                    else:
                        result.embedded_ok = False
                        result.embedded_error = f"后端 HTTP {resp.status_code} ({elapsed}ms)"
                except requests.exceptions.Timeout:
                    result.embedded_ok = False
                    result.embedded_error = "后端连接超时"
                except requests.exceptions.ConnectionError:
                    result.embedded_ok = False
                    result.embedded_error = "后端连接失败"
                except requests.exceptions.RequestException as e:
                    result.embedded_ok = False
                    result.embedded_error = f"后端请求异常: {str(e)[:60]}"

        return result

    def scan_all(self, urls, progress_callback=None):
        """
        扫描所有 URL。
        urls: [{"name": "xxx", "url": "http://..."}, ...]
        progress_callback: 可选回调函数，接收 (current, total, result)
        返回: [ScanResult, ...]
        """
        results = []
        total = len(urls)

        with ThreadPoolExecutor(max_workers=5) as executor:
            future_to_item = {
                executor.submit(self.check_url, item["name"], item["url"]): item
                for item in urls
            }

            for i, future in enumerate(as_completed(future_to_item)):
                item = future_to_item[future]
                try:
                    result = future.result()
                except Exception as e:
                    result = ScanResult(
                        name=item["name"],
                        url=item["url"],
                        error=f"线程异常: {str(e)[:60]}"
                    )
                results.append(result)

                if progress_callback:
                    progress_callback(i + 1, total, result)

        order = {item["name"] + item["url"]: idx for idx, item in enumerate(urls)}
        results.sort(key=lambda r: order.get(r.name + r.url, 999))

        return results

    def close(self):
        self.session.close()
