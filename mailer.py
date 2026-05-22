"""
邮件通知模块 - 支持 SMTP 发送扫描异常通知
"""
import smtplib
import ssl
from email.message import EmailMessage
from datetime import datetime


def build_report_html(all_results, failed_only=True):
    """
    生成扫描报告 HTML。
    failed_only=True: 只包含异常的结果
    failed_only=False: 包含全部结果
    """
    if failed_only:
        items = [r for r in all_results if not r.is_ok or
                 (r.embedded_url is not None and not r.embedded_ok)]
    else:
        items = all_results

    if not items:
        return "<p>本次扫描全部正常，无异常。</p>"

    rows = ""
    for r in items:
        status_class = "error"
        status_text = r.summary
        contact_text = getattr(r, 'contact', '') or ''

        if r.is_ok and (r.embedded_url is None or r.embedded_ok):
            status_class = "ok"
        elif r.is_ok and not r.embedded_ok:
            status_class = "warn"

        color = "#e74c3c" if status_class == "error" else "#f39c12" if status_class == "warn" else "#27ae60"
        rows += f"""
        <tr>
            <td style="padding:8px;border:1px solid #ddd;">{r.name}</td>
            <td style="padding:8px;border:1px solid #ddd;font-size:12px;color:#666;word-break:break-all;">{r.url}</td>
            <td style="padding:8px;border:1px solid #ddd;color:{color};font-weight:bold;">{status_text}</td>
            <td style="padding:8px;border:1px solid #ddd;text-align:center;">{contact_text if contact_text else '—'}</td>
            <td style="padding:8px;border:1px solid #ddd;font-size:12px;">{r.timestamp}</td>
        </tr>"""

    total = len(all_results)
    failed_count = len([r for r in all_results if not r.is_ok or
                        (r.embedded_url is not None and not r.embedded_ok)])
    ok_count = total - failed_count

    html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family:Microsoft YaHei,Arial,sans-serif;padding:20px;">
    <h2 style="color:#2c3e50;">URL 监测报告</h2>
    <p style="color:#7f8c8d;">扫描时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
    <hr style="border:none;border-top:1px solid #eee;">
    <table style="width:100%;border-collapse:collapse;margin-top:15px;">
        <tr>
            <td style="padding:10px;text-align:center;background:#e8f5e9;border-radius:5px;">
                <div style="font-size:24px;font-weight:bold;color:#27ae60;">{ok_count}</div>
                <div style="color:#666;font-size:13px;">正常</div>
            </td>
            <td style="width:20px;"></td>
            <td style="padding:10px;text-align:center;background:#fde8e8;border-radius:5px;">
                <div style="font-size:24px;font-weight:bold;color:#e74c3c;">{failed_count}</div>
                <div style="color:#666;font-size:13px;">异常</div>
            </td>
            <td style="width:20px;"></td>
            <td style="padding:10px;text-align:center;background:#eaf2f8;border-radius:5px;">
                <div style="font-size:24px;font-weight:bold;color:#2980b9;">{total}</div>
                <div style="color:#666;font-size:13px;">总数</div>
            </td>
        </tr>
    </table>

    <h3 style="color:#2c3e50;margin-top:25px;">{'异常详情' if failed_only else '扫描详情'}</h3>
    <table style="width:100%;border-collapse:collapse;margin-top:10px;">
        <thead>
            <tr style="background:#f8f9fa;">
                <th style="padding:8px;border:1px solid #ddd;text-align:left;">名称</th>
                <th style="padding:8px;border:1px solid #ddd;text-align:left;">地址</th>
                <th style="padding:8px;border:1px solid #ddd;text-align:left;">状态</th>
                <th style="padding:8px;border:1px solid #ddd;text-align:left;">联系人</th>
                <th style="padding:8px;border:1px solid #ddd;text-align:left;">时间</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>
    <p style="color:#95a5a6;font-size:12px;margin-top:20px;">
        此邮件由 URL 监测工具自动发送，请勿回复。
    </p>
</body>
</html>"""
    return html


def send_email(smtp_server, smtp_port, use_ssl, sender_email, sender_password,
               recipient_email, subject, html_content):
    """
    发送邮件。
    返回 (True, None) 或 (False, error_message)
    """
    if not sender_email or not recipient_email:
        return False, "发件人或收件人邮箱未配置"

    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender_email
        msg["To"] = recipient_email
        msg.set_content("请使用支持 HTML 的邮件客户端查看此邮件。", charset="utf-8")
        msg.add_alternative(html_content, subtype="html", charset="utf-8")

        if use_ssl:
            # SSL 方式 (默认 465)
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(smtp_server, smtp_port, context=context, timeout=30) as server:
                server.login(sender_email, sender_password)
                server.send_message(msg)
        else:
            # STARTTLS 方式 (默认 587)
            with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
                server.starttls(context=ssl.create_default_context())
                server.login(sender_email, sender_password)
                server.send_message(msg)

        return True, None

    except smtplib.SMTPAuthenticationError:
        return False, "邮箱登录失败，请检查账号和密码（注意：QQ邮箱需使用授权码）"
    except smtplib.SMTPException as e:
        return False, f"SMTP 错误: {str(e)[:80]}"
    except Exception as e:
        return False, f"发送失败: {str(e)[:80]}"


def send_test_email(email_config):
    """
    发送测试邮件验证配置是否可用。
    email_config: 邮箱配置 dict
    """
    html = build_report_html([
        type('obj', (object,), {
            'name': '测试邮件',
            'url': '此为测试邮件',
            'summary': '✓ 邮箱配置测试通过',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'is_ok': True,
            'embedded_url': None,
            'embedded_ok': True
        })()
    ], failed_only=False)

    return send_email(
        smtp_server=email_config.get("smtp_server", ""),
        smtp_port=email_config.get("smtp_port", 465),
        use_ssl=email_config.get("use_ssl", True),
        sender_email=email_config.get("sender_email", ""),
        sender_password=email_config.get("sender_password", ""),
        recipient_email=email_config.get("recipient_email", ""),
        subject="[测试] URL 监测工具 - 邮箱配置测试",
        html_content=html
    )
