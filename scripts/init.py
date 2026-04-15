#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
初始化流程状态机。
负责地域、领域、邮箱的多轮配置。
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Dict, List

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from regions import DOMAINS, PROVINCES
from runtime import clear_init_state, load_config, load_init_state, now_iso, save_config, save_init_state

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_province_list() -> List[str]:
    return list(PROVINCES.keys())


def get_city_list(province: str) -> List[str]:
    province_info = PROVINCES.get(province, {})
    cities = province_info.get("cities", [])
    return ["全省"] + cities


def get_domain_list() -> List[str]:
    return list(DOMAINS.keys())


def _split_multi_values(user_input: str) -> List[str]:
    values = []
    for item in re.split(r"[,，、\s]+", user_input.strip()):
        text = item.strip()
        if text:
            values.append(text)
    return values


def _seed_temp_config() -> Dict:
    existing = load_config()
    return {
        "province": "",
        "cities": [],
        "domains": [],
        "email": existing.get("email"),
        "smtp": existing.get("smtp", {}),
        "push_time": existing.get("push_time", "07:30"),
        "push_enabled": existing.get("push_enabled", True),
        "holiday_dates": existing.get("holiday_dates", []),
        "created_at": existing.get("created_at") or now_iso(),
        "updated_at": now_iso(),
    }


def _format_numbered_items(items: List[str], per_line: int = 3) -> List[str]:
    lines = []
    for start in range(0, len(items), per_line):
        row = items[start:start + per_line]
        line_items = []
        for offset, item in enumerate(row, start=start + 1):
            line_items.append(f"{offset}. {item}")
        lines.append("  ".join(line_items))
    return lines


def format_province_menu() -> str:
    lines = ["请选择您关注的省份：", ""]
    lines.extend(_format_numbered_items(get_province_list(), per_line=2))
    lines.extend(
        [
            "",
            "可输入序号或省份名称。",
            "输入“取消”退出初始化。",
        ]
    )
    return "\n".join(lines)


def format_city_menu(province: str) -> str:
    lines = [f"请选择您关注的地区（当前省份：{province}）：", ""]
    lines.extend(_format_numbered_items(get_city_list(province), per_line=3))
    lines.extend(
        [
            "",
            "可多选，使用逗号分隔；输入“0”或“全省”表示全省。",
            "输入“返回”回到上一步，输入“取消”退出初始化。",
        ]
    )
    return "\n".join(lines)


def format_domain_menu() -> str:
    lines = ["请选择您关注的领域：", ""]
    lines.extend(_format_numbered_items(get_domain_list(), per_line=4))
    lines.extend(
        [
            "",
            "可多选，使用逗号分隔；输入“0”“全部”或“跳过”表示关注全部领域。",
            "输入“返回”回到上一步，输入“取消”退出初始化。",
        ]
    )
    return "\n".join(lines)


def format_email_prompt(current_email: str | None = None) -> str:
    lines = ["请输入邮件接收地址："]
    if current_email:
        lines.append(f"当前已配置邮箱：{current_email}")
    lines.extend(
        [
            "输入“跳过”将保留当前邮箱配置或暂不设置。",
            "输入“返回”回到上一步，输入“取消”退出初始化。",
        ]
    )
    return "\n".join(lines)


def format_confirmation(config: Dict) -> str:
    domain_text = "、".join(config.get("domains", [])) if config.get("domains") else "全部"
    city_text = "、".join(config.get("cities", [])) if config.get("cities") else "全省"
    email_text = config.get("email") or "未配置"
    return "\n".join(
        [
            "政务内参服务已完成配置。",
            "",
            f"省份：{config.get('province')}",
            f"地区：{city_text}",
            f"领域：{domain_text}",
            f"邮箱：{email_text}",
            f"推送时间：工作日 {config.get('push_time', '07:30')}",
            "",
            "可继续使用以下命令：",
            "生成内参",
            "发送邮件版",
            "舆情预警",
            "状态",
            "帮助",
        ]
    )


def start_init() -> Dict:
    state = {
        "active": True,
        "step": "province",
        "temp_config": _seed_temp_config(),
        "updated_at": now_iso(),
    }
    save_init_state(state)
    return {
        "success": True,
        "type": "init",
        "next_step": "province",
        "message": format_province_menu(),
    }


def has_pending_init() -> bool:
    return load_init_state().get("active", False)


def _parse_single_choice(user_input: str, options: List[str]) -> str | None:
    if user_input.isdigit():
        index = int(user_input) - 1
        if 0 <= index < len(options):
            return options[index]

    if user_input in options:
        return user_input
    return None


def _parse_multi_choice(user_input: str, options: List[str], allow_all: bool = False) -> List[str]:
    values = _split_multi_values(user_input)
    if allow_all and any(item in {"0", "全省", "全部"} for item in values):
        return [options[0]] if options and options[0] == "全省" else options[:]

    selected = []
    for value in values:
        if value.isdigit():
            index = int(value) - 1
            if 0 <= index < len(options):
                option = options[index]
                if option not in selected:
                    selected.append(option)
            continue

        if value in options and value not in selected:
            selected.append(value)
    return selected


def _save_and_finish(temp_config: Dict) -> Dict:
    saved_config = save_config(temp_config)
    clear_init_state()
    return {
        "success": True,
        "done": True,
        "message": format_confirmation(saved_config),
    }


def handle_init_input(user_input: str) -> Dict:
    state = load_init_state()
    if not state.get("active"):
        return {
            "success": False,
            "done": True,
            "message": "当前没有进行中的初始化流程。请先输入“开通内参服务”。",
        }

    text = user_input.strip()
    step = state.get("step", "")
    temp_config = state.get("temp_config", _seed_temp_config())

    if text in {"取消", "退出"}:
        clear_init_state()
        return {
            "success": False,
            "done": True,
            "message": "已取消当前初始化流程。需要时可重新输入“开通内参服务”。",
        }

    if step == "province":
        province = _parse_single_choice(text, get_province_list())
        if not province:
            return {
                "success": False,
                "done": False,
                "message": "未识别到有效省份，请重新选择。\n\n" + format_province_menu(),
            }

        temp_config["province"] = province
        temp_config["cities"] = []
        temp_config["domains"] = []
        save_init_state(
            {
                "active": True,
                "step": "city",
                "temp_config": temp_config,
                "updated_at": now_iso(),
            }
        )
        return {
            "success": True,
            "done": False,
            "next_step": "city",
            "message": format_city_menu(province),
        }

    if step == "city":
        province = temp_config.get("province", "")
        if text == "返回":
            save_init_state(
                {
                    "active": True,
                    "step": "province",
                    "temp_config": temp_config,
                    "updated_at": now_iso(),
                }
            )
            return {
                "success": True,
                "done": False,
                "next_step": "province",
                "message": format_province_menu(),
            }

        city_options = get_city_list(province)
        cities = _parse_multi_choice(text, city_options, allow_all=True)
        if not cities:
            return {
                "success": False,
                "done": False,
                "message": "地区输入无效，请重新选择。\n\n" + format_city_menu(province),
            }

        if "全省" in cities:
            cities = ["全省"]

        temp_config["cities"] = cities
        save_init_state(
            {
                "active": True,
                "step": "domain",
                "temp_config": temp_config,
                "updated_at": now_iso(),
            }
        )
        return {
            "success": True,
            "done": False,
            "next_step": "domain",
            "message": format_domain_menu(),
        }

    if step == "domain":
        if text == "返回":
            save_init_state(
                {
                    "active": True,
                    "step": "city",
                    "temp_config": temp_config,
                    "updated_at": now_iso(),
                }
            )
            return {
                "success": True,
                "done": False,
                "next_step": "city",
                "message": format_city_menu(temp_config.get("province", "")),
            }

        if text in {"0", "全部", "跳过"}:
            domains = get_domain_list()
        else:
            domains = _parse_multi_choice(text, get_domain_list())

        if not domains:
            return {
                "success": False,
                "done": False,
                "message": "领域输入无效，请重新选择。\n\n" + format_domain_menu(),
            }

        temp_config["domains"] = domains
        save_init_state(
            {
                "active": True,
                "step": "email",
                "temp_config": temp_config,
                "updated_at": now_iso(),
            }
        )
        return {
            "success": True,
            "done": False,
            "next_step": "email",
            "message": format_email_prompt(temp_config.get("email")),
        }

    if step == "email":
        if text == "返回":
            save_init_state(
                {
                    "active": True,
                    "step": "domain",
                    "temp_config": temp_config,
                    "updated_at": now_iso(),
                }
            )
            return {
                "success": True,
                "done": False,
                "next_step": "domain",
                "message": format_domain_menu(),
            }

        if text in {"跳过", "稍后"}:
            return _save_and_finish(temp_config)

        if not EMAIL_PATTERN.match(text):
            return {
                "success": False,
                "done": False,
                "message": "邮箱格式不正确，请重新输入。\n\n" + format_email_prompt(temp_config.get("email")),
            }

        temp_config["email"] = text
        return _save_and_finish(temp_config)

    clear_init_state()
    return {
        "success": False,
        "done": True,
        "message": "初始化状态异常，已自动重置。请重新输入“开通内参服务”。",
    }


def check_user_status() -> Dict:
    config = load_config()
    initialized = bool(config.get("province"))
    return {
        "initialized": initialized,
        "province": config.get("province", ""),
        "cities": config.get("cities", []),
        "domains": config.get("domains", []),
        "email": config.get("email"),
        "push_time": config.get("push_time", "07:30"),
        "push_enabled": config.get("push_enabled", True),
    }


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "start":
        print(json.dumps(start_init(), ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "status":
        print(json.dumps(check_user_status(), ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "clear":
        clear_init_state()
        print("初始化状态已清空。")
    else:
        print("用法：")
        print("  python init.py start   # 启动初始化")
        print("  python init.py status  # 查看当前配置")
        print("  python init.py clear   # 清空初始化状态")
