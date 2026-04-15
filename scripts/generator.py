#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
内参生成模块。
将采集结果整理为完整稿件与精简文本。
"""

from __future__ import annotations

import html
import os
import re
import sys
from datetime import datetime
from typing import Dict, List, Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from regions import SECTIONS
from runtime import OUTPUT_DIR


def format_date(date_str: str | None = None) -> str:
    if not date_str:
        return datetime.now().strftime("%Y-%m-%d")

    normalized = date_str.strip()[:10].replace("/", "-").replace(".", "-")
    for date_format in ("%Y-%m-%d",):
        try:
            return datetime.strptime(normalized, date_format).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return normalized


def detect_sentiment(title: str, passage: str) -> str:
    text = f"{title} {passage}".lower()
    negative_keywords = [
        "违规", "违法", "腐败", "问责", "处分", "批评", "质疑", "舆情",
        "热搜", "争议", "曝光", "投诉", "举报", "事故", "伤亡", "灾害", "洪水", "损失",
    ]
    positive_keywords = [
        "表彰", "获奖", "优秀", "先进", "成功", "突破", "创新", "增长",
        "提升", "示范", "点赞", "好评", "满意",
    ]

    for keyword in negative_keywords:
        if keyword in text:
            return "提示"

    for keyword in positive_keywords:
        if keyword in text:
            return "正向"

    return "中性"


def _clean_text(text: str) -> str:
    cleaned = html.unescape(text or "")
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = cleaned.replace("&nbsp;", " ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def extract_key_points(passage: str, max_points: int = 3) -> List[str]:
    text = _clean_text(passage)
    if not text:
        return []

    sentences = re.split(r"[。！？；\n]", text)
    points = []
    for sentence in sentences:
        content = sentence.strip()
        if len(content) < 6:
            continue
        if len(content) > 80:
            content = content[:77] + "..."
        points.append(content)
        if len(points) >= max_points:
            break
    return points


def format_item(item: Dict, section_name: str) -> str:
    title = _clean_text(item.get("title", "无标题")) or "无标题"
    passage = item.get("passage", "")
    site = _clean_text(item.get("site", ""))
    date_text = format_date(item.get("date"))
    url = str(item.get("url", "")).strip()

    lines = [f"{title}", f"时间：{date_text}"]
    if site:
        lines.append(f"来源：{site}")

    if section_name == "舆情监测":
        lines.append(f"情绪判断：{detect_sentiment(title, passage)}")

    points = extract_key_points(passage)
    if points:
        lines.append("核心要点：")
        for point in points:
            lines.append(f"- {point}")

    if url:
        lines.append(f"原文链接：{url}")
    return "\n".join(lines)


def format_section(section_name: str, items: List[Dict]) -> str:
    section_config = SECTIONS.get(section_name, {})
    priority = section_config.get("priority", "参考")
    max_items = int(section_config.get("max_items", 5))
    lines = [f"## 【{priority}】{section_name}", ""]

    selected_items = items[:max_items]
    if not selected_items:
        lines.append("暂无符合条件的信息。")
        return "\n".join(lines)

    for index, item in enumerate(selected_items, start=1):
        lines.append(f"{index}.")
        lines.append(format_item(item, section_name))
        lines.append("")
    return "\n".join(lines).rstrip()


def _week_label() -> str:
    mapping = {
        "Monday": "星期一",
        "Tuesday": "星期二",
        "Wednesday": "星期三",
        "Thursday": "星期四",
        "Friday": "星期五",
        "Saturday": "星期六",
        "Sunday": "星期日",
    }
    english = datetime.now().strftime("%A")
    return mapping.get(english, english)


def generate_insider(
    province: str,
    city: Optional[str],
    raw_data: Dict,
    user_domains: Optional[List[str]] = None,
) -> str:
    region = province if not city or city == "全省" else f"{province} {city}"
    domain_text = "、".join(user_domains or []) if user_domains else "全部领域"
    issue_number = datetime.now().strftime("%m%d")
    today = datetime.now().strftime("%Y年%m月%d日")
    lines = [
        "# 政务内参",
        "",
        f"日期：{today} {_week_label()}",
        f"区域：{region}",
        f"关注领域：{domain_text}",
        f"期号：第 {issue_number} 期",
        "",
        "说明：以下内容按来源可信度、发布时间和去重结果整理，仅供工作参考。",
        "",
    ]

    for section_name in ["政策要闻", "本省动态", "兄弟省份", "舆情监测", "数据速览", "会议活动"]:
        lines.append(format_section(section_name, raw_data.get(section_name, [])))
        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "作者：Sunky",
            "产品名：Goverment Insider（政务内参）",
            "提示：如需检查依赖状态，可输入“自检”。",
            "说明：重要事项请以正式文件和原始来源为准。",
        ]
    )
    return "\n".join(lines).strip() + "\n"


def generate_compact_version(
    province: str,
    city: Optional[str],
    raw_data: Dict,
    user_domains: Optional[List[str]] = None,
    max_items: int = 2,
) -> str:
    region = province if not city or city == "全省" else f"{province} {city}"
    domain_text = "、".join(user_domains or []) if user_domains else "全部领域"
    today = datetime.now().strftime("%Y.%m.%d")

    lines = [
        f"政务内参简版 {today}",
        f"区域：{region}",
        f"关注领域：{domain_text}",
        "",
    ]

    for section_name in ["政策要闻", "本省动态", "舆情监测"]:
        items = raw_data.get(section_name, [])[:max_items]
        if not items:
            continue
        lines.append(section_name)
        for index, item in enumerate(items, start=1):
            title = _clean_text(item.get("title", "无标题"))
            if len(title) > 36:
                title = title[:33] + "..."
            prefix = ""
            if section_name == "舆情监测":
                prefix = f"[{detect_sentiment(title, item.get('passage', ''))}] "
            lines.append(f"{index}. {prefix}{title}")
        lines.append("")

    lines.append("详细版已保存到本地，可继续使用“生成内参”查看完整内容。")
    return "\n".join(lines)


def save_insider(province: str, content: str, output_dir: Optional[str] = None) -> str:
    target_dir = output_dir or OUTPUT_DIR
    os.makedirs(target_dir, exist_ok=True)
    date_text = datetime.now().strftime("%Y-%m-%d")
    file_path = os.path.join(target_dir, f"内参_{province}_{date_text}.md")
    with open(file_path, "w", encoding="utf-8") as file:
        file.write(content)
    return file_path


if __name__ == "__main__":
    print("用法：")
    print("  由 insider.py 调用本模块生成正式稿件。")
