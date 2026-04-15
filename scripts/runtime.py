#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
运行时公共能力。
统一处理配置路径、兼容迁移、初始化状态和日志目录。
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from datetime import datetime
from typing import Any, Dict, List

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)

CONFIG_DIR = os.path.join(REPO_ROOT, "config")
OUTPUT_DIR = os.path.join(REPO_ROOT, "output", "insider")
LOG_DIR = os.path.join(REPO_ROOT, "logs")

REPO_CONFIG_FILE = os.path.join(CONFIG_DIR, "user_config.json")
INIT_STATE_FILE = os.path.join(CONFIG_DIR, "init_state.json")

LEGACY_CONFIG_FILE = os.path.expanduser(
    "~/.qclaw/workspace/skills/GovInsider/config/user_config.json"
)

DEFAULT_PUSH_TIME = "07:30"

DEFAULT_CONFIG = {
    "province": "",
    "cities": [],
    "domains": [],
    "email": None,
    "smtp": {},
    "push_time": DEFAULT_PUSH_TIME,
    "push_enabled": True,
    "holiday_dates": [],
    "created_at": "",
    "updated_at": "",
}

DEFAULT_INIT_STATE = {
    "active": False,
    "step": "",
    "temp_config": {},
    "updated_at": "",
}


def now_iso() -> str:
    """返回 ISO 格式时间戳。"""
    return datetime.now().replace(microsecond=0).isoformat()


def ensure_directories() -> None:
    """确保运行期目录存在。"""
    for path in (CONFIG_DIR, OUTPUT_DIR, LOG_DIR):
        os.makedirs(path, exist_ok=True)


def _read_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return deepcopy(default)

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def _write_json(path: str, payload: Any) -> None:
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)


def _normalize_string_list(value: Any) -> List[str]:
    if isinstance(value, str):
        candidates = [value]
    elif isinstance(value, list):
        candidates = value
    else:
        candidates = []

    normalized = []
    for item in candidates:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if text and text not in normalized:
            normalized.append(text)
    return normalized


def normalize_domains(value: Any) -> List[str]:
    """兼容旧领域取值并归一化到当前领域体系。"""
    from regions import DOMAINS, DOMAIN_ALIASES

    normalized = []
    for raw_value in _normalize_string_list(value):
        mapped_values = DOMAIN_ALIASES.get(raw_value, [raw_value])
        for item in mapped_values:
            if item in DOMAINS and item not in normalized:
                normalized.append(item)
    return normalized


def normalize_config(raw_config: Any) -> Dict[str, Any]:
    """将外部配置标准化为统一结构。"""
    config = deepcopy(DEFAULT_CONFIG)
    source = raw_config if isinstance(raw_config, dict) else {}
    now = now_iso()

    province = source.get("province", "")
    config["province"] = province.strip() if isinstance(province, str) else ""

    cities = _normalize_string_list(source.get("cities"))
    config["cities"] = cities

    config["domains"] = normalize_domains(source.get("domains"))

    email = source.get("email")
    config["email"] = email.strip() if isinstance(email, str) and email.strip() else None

    smtp_raw = source.get("smtp") if isinstance(source.get("smtp"), dict) else {}
    smtp_server = smtp_raw.get("server")
    smtp_user = smtp_raw.get("user")
    smtp_password = smtp_raw.get("password")
    smtp_port = smtp_raw.get("port", 465)

    smtp_config = {}
    if isinstance(smtp_server, str) and smtp_server.strip():
        smtp_config["server"] = smtp_server.strip()
    if isinstance(smtp_user, str) and smtp_user.strip():
        smtp_config["user"] = smtp_user.strip()
    if isinstance(smtp_password, str) and smtp_password:
        smtp_config["password"] = smtp_password
    if smtp_config:
        try:
            smtp_config["port"] = int(smtp_port)
        except (TypeError, ValueError):
            smtp_config["port"] = 465
    config["smtp"] = smtp_config

    push_time = source.get("push_time", DEFAULT_PUSH_TIME)
    config["push_time"] = (
        push_time.strip() if isinstance(push_time, str) and push_time.strip() else DEFAULT_PUSH_TIME
    )
    config["push_enabled"] = bool(source.get("push_enabled", True))
    config["holiday_dates"] = _normalize_string_list(source.get("holiday_dates"))

    search_script = source.get("search_script")
    if isinstance(search_script, str) and search_script.strip():
        config["search_script"] = search_script.strip()

    created_at = source.get("created_at")
    updated_at = source.get("updated_at")
    config["created_at"] = created_at if isinstance(created_at, str) and created_at.strip() else now
    config["updated_at"] = updated_at if isinstance(updated_at, str) and updated_at.strip() else now
    return config


def load_config() -> Dict[str, Any]:
    """
    加载配置。
    优先读取仓库配置，不存在时回退到旧家目录配置，并回写标准化结果。
    """
    ensure_directories()

    source_path = None
    if os.path.exists(REPO_CONFIG_FILE):
        source_path = REPO_CONFIG_FILE
    elif os.path.exists(LEGACY_CONFIG_FILE):
        source_path = LEGACY_CONFIG_FILE

    raw_config = _read_json(source_path, {}) if source_path else {}
    normalized = normalize_config(raw_config)

    if source_path != REPO_CONFIG_FILE or raw_config != normalized:
        _write_json(REPO_CONFIG_FILE, normalized)

    return normalized


def save_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """保存标准化后的主配置。"""
    ensure_directories()
    existing = load_config()
    merged = deepcopy(existing)
    merged.update(config or {})
    normalized = normalize_config(merged)
    normalized["created_at"] = existing.get("created_at") or normalized["created_at"]
    normalized["updated_at"] = now_iso()
    _write_json(REPO_CONFIG_FILE, normalized)
    return normalized


def normalize_init_state(raw_state: Any) -> Dict[str, Any]:
    """标准化初始化状态。"""
    state = deepcopy(DEFAULT_INIT_STATE)
    source = raw_state if isinstance(raw_state, dict) else {}

    state["active"] = bool(source.get("active", False))
    step = source.get("step", "")
    state["step"] = step.strip() if isinstance(step, str) else ""
    temp_config = source.get("temp_config", {})
    state["temp_config"] = normalize_config(temp_config) if isinstance(temp_config, dict) else {}
    updated_at = source.get("updated_at")
    state["updated_at"] = updated_at if isinstance(updated_at, str) and updated_at.strip() else now_iso()

    if not state["active"]:
        state["step"] = ""
        state["temp_config"] = {}
    return state


def load_init_state() -> Dict[str, Any]:
    ensure_directories()
    raw_state = _read_json(INIT_STATE_FILE, DEFAULT_INIT_STATE)
    normalized = normalize_init_state(raw_state)
    if raw_state != normalized:
        _write_json(INIT_STATE_FILE, normalized)
    return normalized


def save_init_state(state: Dict[str, Any]) -> Dict[str, Any]:
    ensure_directories()
    normalized = normalize_init_state(state)
    normalized["updated_at"] = now_iso()
    _write_json(INIT_STATE_FILE, normalized)
    return normalized


def clear_init_state() -> Dict[str, Any]:
    """清空初始化状态。"""
    cleared = deepcopy(DEFAULT_INIT_STATE)
    cleared["updated_at"] = now_iso()
    _write_json(INIT_STATE_FILE, cleared)
    return cleared


def append_log(file_name: str, message: str) -> str:
    """向日志目录写入一条日志。"""
    ensure_directories()
    log_path = os.path.join(LOG_DIR, file_name)
    with open(log_path, "a", encoding="utf-8") as file:
        file.write(f"[{now_iso()}] {message}\n")
    return log_path
