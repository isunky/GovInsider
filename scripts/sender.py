#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
推送发送模块。
支持邮件发送，以及面向 OpenClaw 的微信适配器占位接入。
"""

from __future__ import annotations

import html
import json
import os
import smtplib
import subprocess
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from runtime import append_log, load_config, save_config

WECHAT_ADAPTER_ENV = "OPENCLAW_WECHAT_COMMAND"


def inspect_wechat_adapter() -> Dict:
    command = os.getenv(WECHAT_ADAPTER_ENV, "").strip()
    if not command:
        return {
            "available": False,
            "command": "",
            "message": (
                "未检测到 OpenClaw 微信适配器。"
                f"如需接入，请设置环境变量 {WECHAT_ADAPTER_ENV}。"
            ),
        }
    return {
        "available": True,
        "command": command,
        "message": f"已检测到微信适配器命令：{command}",
    }


def inspect_smtp_config(config: Optional[Dict] = None) -> Dict:
    active_config = config or load_config()
    smtp = active_config.get("smtp", {}) if isinstance(active_config.get("smtp"), dict) else {}
    missing = []
    for field_name in ("server", "user", "password"):
        value = smtp.get(field_name)
        if not isinstance(value, str) or not value.strip():
            missing.append(field_name)

    if missing:
        return {
            "available": False,
            "missing_fields": missing,
            "message": f"SMTP 配置缺少字段：{', '.join(missing)}。",
        }

    return {
        "available": True,
        "missing_fields": [],
        "message": "SMTP 配置完整。",
    }


def update_email_address(email: str) -> Dict:
    active_config = load_config()
    active_config["email"] = email
    return save_config(active_config)


def send_wechat_message(message: str) -> Dict:
    adapter = inspect_wechat_adapter()
    if not adapter.get("available"):
        return {"success": False, "message": adapter["message"]}

    try:
        result = subprocess.run(
            adapter["command"],
            input=message,
            text=True,
            shell=True,
            capture_output=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
        )
    except Exception as exc:  # pragma: no cover - 外部命令依赖
        return {"success": False, "message": f"微信适配器执行失败：{exc}"}

    if result.returncode != 0:
        error_text = result.stderr.strip() or "微信适配器返回非零状态。"
        return {"success": False, "message": f"微信发送失败：{error_text}"}

    append_log("send.log", "微信通道发送成功。")
    return {"success": True, "message": "微信发送成功。"}


def send_email_message(subject: str, content: str, to_email: str, smtp_config: Dict) -> Dict:
    status = inspect_smtp_config({"smtp": smtp_config})
    if not status.get("available"):
        return {"success": False, "message": status["message"]}

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = smtp_config["user"]
        msg["To"] = to_email

        text_body = content
        html_body = (
            "<html><body>"
            f"<div style='font-family: Microsoft YaHei, SimSun, sans-serif; white-space: pre-wrap;'>"
            f"{html.escape(content)}"
            "</div></body></html>"
        )

        msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        port = int(smtp_config.get("port", 465))
        server = smtplib.SMTP_SSL(smtp_config["server"], port)
        server.login(smtp_config["user"], smtp_config["password"])
        server.sendmail(smtp_config["user"], [to_email], msg.as_string())
        server.quit()
    except Exception as exc:  # pragma: no cover - 外部服务依赖
        return {"success": False, "message": f"邮件发送失败：{exc}"}

    append_log("send.log", f"邮件发送成功：{to_email}")
    return {"success": True, "message": f"邮件已发送至 {to_email}。"}


def send_insider(
    province: str,
    city: str,
    content: str,
    compact_content: str = "",
    enable_wechat: bool = True,
    enable_email: bool = True,
    email_config: Optional[Dict] = None,
) -> Dict:
    active_config = load_config()
    results = {
        "wechat": {"success": False, "message": "未执行微信发送。"},
        "email": {"success": False, "message": "未执行邮件发送。"},
    }

    if enable_wechat:
        wechat_text = compact_content or content
        results["wechat"] = send_wechat_message(wechat_text)

    if enable_email:
        email_address = active_config.get("email")
        if not email_address:
            results["email"] = {"success": False, "message": "未配置收件邮箱。"}
        else:
            smtp_config = email_config or active_config.get("smtp", {})
            region_label = province if not city or city == "全省" else f"{province} {city}"
            subject = f"政务内参 {region_label}"
            results["email"] = send_email_message(subject, content, email_address, smtp_config)

    return results


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "inspect":
        payload = {
            "wechat": inspect_wechat_adapter(),
            "smtp": inspect_smtp_config(),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("用法：")
        print("  python sender.py inspect")
