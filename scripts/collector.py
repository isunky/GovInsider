#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
政务信息采集模块。
负责搜索依赖解析、结果采集、去重、排序与时间过滤。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from urllib.parse import urlparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from regions import DOMAINS, NEIGHBOR_PROVINCES, OFFICIAL_SOURCES, PROVINCES, SECTIONS, TIME_FILTER_HOURS
from runtime import load_config

WINDOWS_SEARCH_CANDIDATES = [
    os.path.join(
        os.environ.get("APPDATA", ""),
        "OpenClaw",
        "openclaw",
        "config",
        "skills",
        "online-search",
        "scripts",
        "prosearch.cjs",
    ),
    os.path.join(
        os.environ.get("APPDATA", ""),
        "QClaw",
        "openclaw",
        "config",
        "skills",
        "online-search",
        "scripts",
        "prosearch.cjs",
    ),
]

MAC_SEARCH_CANDIDATES = [
    os.path.expanduser(
        "~/Library/Application Support/OpenClaw/openclaw/config/skills/online-search/scripts/prosearch.cjs"
    ),
    os.path.expanduser(
        "~/Library/Application Support/QClaw/openclaw/config/skills/online-search/scripts/prosearch.cjs"
    ),
]

SECTION_ORDER = ["政策要闻", "本省动态", "兄弟省份", "舆情监测", "数据速览", "会议活动"]


def resolve_search_provider(config: Optional[Dict] = None) -> Dict:
    """
    解析搜索脚本位置。
    顺序固定为：配置声明路径、Windows 已知路径、macOS 已知路径、不可用。
    """
    active_config = config or load_config()
    node_path = shutil.which("node")
    if not node_path:
        return {
            "available": False,
            "node_path": "",
            "script_path": "",
            "source": "node",
            "message": "未检测到 Node.js，无法调用 online-search 搜索脚本。",
        }

    configured_path = ""
    raw_path = active_config.get("search_script")
    if isinstance(raw_path, str) and raw_path.strip():
        configured_path = os.path.expanduser(raw_path.strip())

    candidates = []
    if configured_path:
        candidates.append(("配置声明路径", configured_path))

    for path in WINDOWS_SEARCH_CANDIDATES:
        if path:
            candidates.append(("Windows 已知路径", path))

    for path in MAC_SEARCH_CANDIDATES:
        if path:
            candidates.append(("macOS 已知路径", path))

    for source, path in candidates:
        if os.path.exists(path):
            return {
                "available": True,
                "node_path": node_path,
                "script_path": path,
                "source": source,
                "message": f"已检测到 online-search 搜索脚本：{path}",
            }

    return {
        "available": False,
        "node_path": node_path,
        "script_path": "",
        "source": "missing",
        "message": (
            "未找到 online-search 搜索脚本。"
            "如需显式指定路径，可在主配置中增加 search_script 字段。"
        ),
    }


def _parse_date(date_text: str) -> Optional[datetime]:
    if not isinstance(date_text, str) or not date_text.strip():
        return None

    normalized = date_text.strip()[:10].replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(normalized, fmt)
        except ValueError:
            continue
    return None


def _source_score(item: Dict) -> int:
    site = str(item.get("site", "")).lower()
    url = str(item.get("url", "")).lower()
    netloc = urlparse(url).netloc
    for index, source in enumerate(OFFICIAL_SOURCES):
        source_text = source.lower()
        if source_text in site or source_text in url or source_text in netloc:
            return len(OFFICIAL_SOURCES) - index
    return 0


def _normalize_item(item: Dict, query: str) -> Dict:
    title = str(item.get("title", "")).strip()
    passage = str(item.get("passage", "")).strip()
    date_text = str(item.get("date", "")).strip()
    url = str(item.get("url", "")).strip()
    site = str(item.get("site", "")).strip()
    return {
        "title": title or "无标题",
        "passage": passage,
        "date": date_text,
        "url": url,
        "site": site,
        "query": query,
    }


def _dedupe_items(items: List[Dict]) -> List[Dict]:
    seen = set()
    deduped = []
    for item in items:
        key = item.get("url") or item.get("title", "")
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _filter_recent(items: List[Dict], hours: int = TIME_FILTER_HOURS) -> List[Dict]:
    cutoff = datetime.now() - timedelta(hours=hours)
    filtered = []
    for item in items:
        parsed_date = _parse_date(item.get("date", ""))
        if parsed_date is None or parsed_date >= cutoff:
            filtered.append(item)
    return filtered


def _sort_items(items: List[Dict]) -> List[Dict]:
    return sorted(
        items,
        key=lambda item: (
            _source_score(item),
            _parse_date(item.get("date", "")) or datetime.min,
            item.get("title", ""),
        ),
        reverse=True,
    )


def search_online(keyword: str, num: int = 10, provider: Optional[Dict] = None) -> Dict:
    """
    调用 online-search 搜索脚本。
    返回结构化结果，调用方据此决定提示文案。
    """
    active_provider = provider or resolve_search_provider()
    if not active_provider.get("available"):
        return {
            "success": False,
            "items": [],
            "message": active_provider.get("message", "搜索能力不可用。"),
            "provider": active_provider,
        }

    command = [
        active_provider["node_path"],
        active_provider["script_path"],
        json.dumps({"keyword": keyword, "num": num}, ensure_ascii=False),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
        )
    except Exception as exc:  # pragma: no cover - 实际依赖外部命令
        return {
            "success": False,
            "items": [],
            "message": f"调用搜索脚本失败：{exc}",
            "provider": active_provider,
        }

    if result.returncode != 0:
        stderr = result.stderr.strip() or "搜索脚本返回非零状态。"
        return {
            "success": False,
            "items": [],
            "message": f"搜索脚本执行失败：{stderr}",
            "provider": active_provider,
        }

    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return {
            "success": False,
            "items": [],
            "message": "搜索脚本返回内容不是合法 JSON。",
            "provider": active_provider,
        }

    docs = payload.get("data", {}).get("docs", []) if isinstance(payload, dict) else []
    items = [_normalize_item(item, keyword) for item in docs if isinstance(item, dict)]
    return {
        "success": True,
        "items": items,
        "message": f"搜索完成，共返回 {len(items)} 条结果。",
        "provider": active_provider,
    }


def _selected_domains(domains: Optional[List[str]]) -> List[str]:
    if domains:
        return [domain for domain in domains if domain in DOMAINS]
    return list(DOMAINS.keys())


def _domain_terms(domains: Optional[List[str]]) -> List[str]:
    terms = []
    for domain in _selected_domains(domains):
        search_keywords = DOMAINS[domain].get("search_keywords", [])
        if search_keywords:
            terms.append(search_keywords[0])
        else:
            terms.append(domain)
    return terms


def _build_queries(section_name: str, province: str, city: Optional[str], domains: Optional[List[str]]) -> List[str]:
    region = city if city and city != "全省" else province
    section_keywords = SECTIONS[section_name].get("keywords", [])
    domain_terms = _domain_terms(domains)
    queries = []

    if section_name == "政策要闻":
        queries.append(f"{province} 政策 通知")
        for term in domain_terms[:2]:
            queries.append(f"{province} {term} 政策")
    elif section_name == "本省动态":
        queries.append(f"{region} 工作 动态")
        for term in domain_terms[:2]:
            queries.append(f"{region} {term} 动态")
    elif section_name == "兄弟省份":
        for neighbor in NEIGHBOR_PROVINCES.get(province, [])[:3]:
            if domain_terms:
                queries.append(f"{neighbor} {domain_terms[0]} 政策")
            else:
                queries.append(f"{neighbor} 重要政策")
    elif section_name == "舆情监测":
        queries.append(f"{region} 舆情 网民关注")
        for term in domain_terms[:2]:
            queries.append(f"{region} {term} 投诉 舆情")
    elif section_name == "数据速览":
        queries.append(f"{province} 统计数据 指标")
        for term in domain_terms[:2]:
            queries.append(f"{province} {term} 数据")
    elif section_name == "会议活动":
        queries.append(f"{region} 会议 调研 活动")
        for term in domain_terms[:2]:
            queries.append(f"{region} {term} 会议")

    if not queries:
        joined_terms = " ".join(section_keywords[:2]) or section_name
        queries.append(f"{region} {joined_terms}")

    deduped_queries = []
    for query in queries:
        text = query.strip()
        if text and text not in deduped_queries:
            deduped_queries.append(text)
    return deduped_queries


def collect_section(
    section_name: str,
    province: str,
    city: Optional[str] = None,
    domains: Optional[List[str]] = None,
    provider: Optional[Dict] = None,
) -> Dict:
    section_config = SECTIONS.get(section_name, {})
    max_items = int(section_config.get("max_items", 5))
    queries = _build_queries(section_name, province, city, domains)

    all_items = []
    warnings = []
    active_provider = provider or resolve_search_provider()

    for query in queries:
        search_result = search_online(query, num=max_items * 2, provider=active_provider)
        if not search_result.get("success"):
            warnings.append(search_result.get("message", f"{query} 检索失败"))
            continue
        all_items.extend(search_result.get("items", []))

    items = _sort_items(_filter_recent(_dedupe_items(all_items), TIME_FILTER_HOURS))[:max_items]
    return {
        "success": True,
        "section": section_name,
        "queries": queries,
        "items": items,
        "warnings": warnings,
    }


def collect_all(province: str, city: Optional[str] = None, domains: Optional[List[str]] = None) -> Dict:
    active_provider = resolve_search_provider()
    if not active_provider.get("available"):
        return {
            "success": False,
            "message": active_provider.get("message", "搜索能力不可用。"),
            "provider": active_provider,
            "data": {},
            "warnings": [],
        }

    data = {}
    warnings = []
    debug_queries = {}

    for section_name in SECTION_ORDER:
        section_result = collect_section(section_name, province, city, domains, provider=active_provider)
        data[section_name] = section_result.get("items", [])
        debug_queries[section_name] = section_result.get("queries", [])
        warnings.extend(section_result.get("warnings", []))

    return {
        "success": True,
        "message": f"采集完成，搜索脚本来源：{active_provider.get('source', '未知')}",
        "provider": active_provider,
        "data": data,
        "warnings": warnings,
        "queries": debug_queries,
    }


def collect_sentiment_preview(
    province: str,
    city: Optional[str] = None,
    domains: Optional[List[str]] = None,
    num: int = 5,
) -> Dict:
    active_provider = resolve_search_provider()
    if not active_provider.get("available"):
        return {
            "success": False,
            "message": active_provider.get("message", "搜索能力不可用。"),
            "items": [],
        }

    section_result = collect_section("舆情监测", province, city, domains, provider=active_provider)
    items = section_result.get("items", [])[:num]
    return {
        "success": True,
        "message": "舆情采集完成。",
        "items": items,
        "warnings": section_result.get("warnings", []),
    }


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        print(json.dumps(resolve_search_provider(), ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "collect":
        province = sys.argv[2] if len(sys.argv) > 2 else "湖南省"
        city = sys.argv[3] if len(sys.argv) > 3 else None
        print(json.dumps(collect_all(province, city), ensure_ascii=False, indent=2))
    else:
        print("用法：")
        print("  python collector.py test")
        print("  python collector.py collect [省份] [城市]")
