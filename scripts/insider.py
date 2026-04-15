#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Goverment Insider（政务内参）主入口。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import date
from typing import Dict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import collector
import generator
import init as init_module
import sender
from regions import NO_PUSH_DAYS
from runtime import (
    CONFIG_DIR,
    INIT_STATE_FILE,
    LOG_DIR,
    OUTPUT_DIR,
    REPO_CONFIG_FILE,
    ensure_directories,
    load_config,
    save_config,
)


def _is_initialized(config: Dict) -> bool:
    return bool(config.get("province"))


def _format_delivery_status(delivery_result: Dict) -> str:
    lines = ["发送结果："]
    lines.append(f"微信：{delivery_result['wechat']['message']}")
    lines.append(f"邮件：{delivery_result['email']['message']}")
    return "\n".join(lines)


def _build_region_label(config: Dict) -> str:
    city_list = config.get("cities", [])
    if city_list and city_list[0] != "全省":
        return f"{config.get('province')} {city_list[0]}"
    return config.get("province", "")


def _should_skip_auto_push(config: Dict) -> str | None:
    if not config.get("push_enabled", True):
        return "当前处于暂停推送状态，本次自动推送已跳过。"

    today = date.today()
    if today.isoweekday() in NO_PUSH_DAYS:
        return "当前为周末，按默认规则跳过自动推送。"

    if today.isoformat() in config.get("holiday_dates", []):
        return "今天命中 holiday_dates 配置，已跳过自动推送。"

    return None


def generate_and_deliver(
    *,
    send_wechat: bool,
    send_email: bool,
    is_auto: bool = False,
) -> Dict:
    config = load_config()
    if not _is_initialized(config):
        return {
            "success": False,
            "message": "尚未完成初始化，请先输入“开通内参服务”。",
        }

    skip_reason = _should_skip_auto_push(config) if is_auto else None
    if skip_reason:
        return {
            "success": True,
            "skipped": True,
            "message": skip_reason,
        }

    province = config.get("province", "")
    cities = config.get("cities", [])
    city = cities[0] if cities else "全省"
    domains = config.get("domains", [])

    collect_result = collector.collect_all(province, city, domains)
    if not collect_result.get("success"):
        return {
            "success": False,
            "message": "信息采集失败。\n" + collect_result.get("message", "请检查搜索依赖。"),
        }

    raw_data = collect_result.get("data", {})
    full_content = generator.generate_insider(province, city, raw_data, domains)
    compact_content = generator.generate_compact_version(province, city, raw_data, domains)
    output_path = generator.save_insider(province, full_content)

    delivery_result = sender.send_insider(
        province=province,
        city=city,
        content=full_content,
        compact_content=compact_content,
        enable_wechat=send_wechat,
        enable_email=send_email,
        email_config=config.get("smtp", {}),
    )

    lines = [
        "内参已生成。",
        f"区域：{_build_region_label(config)}",
        f"关注领域：{'、'.join(domains) if domains else '全部领域'}",
        f"保存位置：{output_path}",
        "",
        _format_delivery_status(delivery_result),
    ]

    warnings = collect_result.get("warnings", [])
    if warnings:
        lines.extend(["", "采集提示："])
        for warning in warnings[:3]:
            lines.append(f"- {warning}")

    return {
        "success": True,
        "message": "\n".join(lines),
        "output_path": output_path,
        "delivery": delivery_result,
        "warnings": warnings,
    }


def handle_sentiment_command() -> Dict:
    config = load_config()
    if not _is_initialized(config):
        return {
            "success": False,
            "message": "尚未完成初始化，请先输入“开通内参服务”。",
        }

    city = config.get("cities", ["全省"])[0]
    preview = collector.collect_sentiment_preview(
        config.get("province", ""),
        city,
        config.get("domains", []),
        num=5,
    )
    if not preview.get("success"):
        return {
            "success": False,
            "message": "舆情预警查询失败。\n" + preview.get("message", ""),
        }

    items = preview.get("items", [])
    if not items:
        return {
            "success": True,
            "message": "当前未检索到明显舆情信息。",
        }

    lines = [f"{config.get('province')} 舆情预警", ""]
    for index, item in enumerate(items, start=1):
        title = item.get("title", "无标题")
        if len(title) > 40:
            title = title[:37] + "..."
        mood = generator.detect_sentiment(item.get("title", ""), item.get("passage", ""))
        lines.append(f"{index}. [{mood}] {title}")

    warnings = preview.get("warnings", [])
    if warnings:
        lines.extend(["", "检索提示："])
        for warning in warnings[:2]:
            lines.append(f"- {warning}")
    return {"success": True, "message": "\n".join(lines)}


def handle_modify_email(command_text: str) -> Dict:
    parts = command_text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        return {
            "success": False,
            "message": "请输入邮箱地址，例如：修改邮箱 user@example.com",
        }

    updated = sender.update_email_address(parts[1].strip())
    return {
        "success": True,
        "message": f"邮箱已更新为：{updated.get('email')}",
    }


def handle_push_toggle(enable: bool) -> Dict:
    config = load_config()
    config["push_enabled"] = enable
    saved = save_config(config)
    if enable:
        return {
            "success": True,
            "message": f"已恢复自动推送，默认时间为工作日 {saved.get('push_time', '07:30')}。",
        }
    return {
        "success": True,
        "message": "已暂停自动推送。手动输入“生成内参”仍可继续生成。",
    }


def build_help_message() -> str:
    return "\n".join(
        [
            "Goverment Insider（政务内参）命令说明",
            "",
            "基础命令：",
            "开通内参服务",
            "生成内参",
            "发送邮件版",
            "舆情预警",
            "状态",
            "帮助",
            "",
            "设置命令：",
            "切换地域",
            "修改邮箱 user@example.com",
            "暂停推送",
            "恢复推送",
            "",
            "诊断命令：",
            "自检",
        ]
    )


def build_status_message() -> str:
    config = load_config()
    if not _is_initialized(config):
        return "当前尚未完成初始化，请先输入“开通内参服务”。"

    smtp_status = sender.inspect_smtp_config(config)
    push_state = "启用" if config.get("push_enabled", True) else "暂停"
    return "\n".join(
        [
            "当前配置",
            f"省份：{config.get('province')}",
            f"地区：{'、'.join(config.get('cities', [])) or '全省'}",
            f"领域：{'、'.join(config.get('domains', [])) or '全部领域'}",
            f"邮箱：{config.get('email') or '未配置'}",
            f"自动推送：{push_state}",
            f"推送时间：{config.get('push_time', '07:30')}",
            f"SMTP：{smtp_status.get('message')}",
        ]
    )


def run_self_check() -> Dict:
    ensure_directories()
    config = load_config()
    search_provider = collector.resolve_search_provider(config)
    smtp_status = sender.inspect_smtp_config(config)
    wechat_status = sender.inspect_wechat_adapter()
    node_path = shutil.which("node") or "未检测到"

    lines = [
        "Goverment Insider（政务内参）自检结果",
        "",
        f"主配置文件：{REPO_CONFIG_FILE}",
        f"初始化状态文件：{INIT_STATE_FILE}",
        f"输出目录：{OUTPUT_DIR}",
        f"日志目录：{LOG_DIR}",
        f"配置目录：{CONFIG_DIR}",
        f"Node.js：{node_path}",
        f"搜索脚本：{search_provider.get('message')}",
        f"微信适配器：{wechat_status.get('message')}",
        f"SMTP：{smtp_status.get('message')}",
    ]

    if _is_initialized(config):
        lines.append(f"初始化状态：已完成，当前区域为 {_build_region_label(config)}")
    else:
        lines.append("初始化状态：未完成")

    if os.path.exists(REPO_CONFIG_FILE):
        lines.append("主配置状态：已检测到仓库内配置文件。")
    else:
        lines.append("主配置状态：尚未生成仓库内配置文件。")

    if os.path.exists(INIT_STATE_FILE):
        lines.append("初始化状态文件：存在。")
    else:
        lines.append("初始化状态文件：尚未生成。")

    return {
        "success": True,
        "message": "\n".join(lines),
    }


def handle_command(command_text: str, *, is_auto: bool = False) -> Dict:
    text = command_text.strip()
    if not text and not is_auto:
        return {
            "success": False,
            "message": "请输入命令，可输入“帮助”查看说明。",
        }

    if init_module.has_pending_init() and not is_auto:
        return init_module.handle_init_input(text)

    if is_auto:
        return generate_and_deliver(send_wechat=True, send_email=True, is_auto=True)

    if text in {"开通内参服务", "开通服务"}:
        return init_module.start_init()

    if text == "切换地域":
        return init_module.start_init()

    if text == "生成内参":
        return generate_and_deliver(send_wechat=True, send_email=True, is_auto=False)

    if text == "发送邮件版":
        config = load_config()
        if not config.get("email"):
            return {
                "success": False,
                "message": "尚未配置收件邮箱，请先使用“修改邮箱 user@example.com”。",
            }
        return generate_and_deliver(send_wechat=False, send_email=True, is_auto=False)

    if text == "舆情预警":
        return handle_sentiment_command()

    if text.startswith("修改邮箱"):
        return handle_modify_email(text)

    if text == "暂停推送":
        return handle_push_toggle(False)

    if text == "恢复推送":
        return handle_push_toggle(True)

    if text == "状态":
        return {"success": True, "message": build_status_message()}

    if text == "帮助":
        return {"success": True, "message": build_help_message()}

    if text == "自检":
        return run_self_check()

    return {
        "success": False,
        "message": "未识别该命令，可输入“帮助”查看支持的命令。",
    }


def main() -> None:
    if len(sys.argv) > 1:
        if sys.argv[1] in {"--auto", "auto"}:
            result = handle_command("", is_auto=True)
        else:
            result = handle_command(" ".join(sys.argv[1:]))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    print("Goverment Insider（政务内参）")
    print("输入“帮助”查看命令，输入 Ctrl+C 退出。")
    while True:
        try:
            command_text = input("> ").strip()
            result = handle_command(command_text)
            print(result.get("message", ""))
            print()
        except KeyboardInterrupt:
            print("\n已退出。")
            break


if __name__ == "__main__":
    main()
