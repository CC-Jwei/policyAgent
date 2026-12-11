"""发现地址：容器外，只用 API 侧 web_search。

产出地址清单，不写报告。新闻只用来找到官方 URL，不进入清单。
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..config import OUT_ROOT
from ..remote.api import Api
from ..remote.respond import output_text, search_only

logger = logging.getLogger(__name__)

ROLES = {"statute", "guidance", "regulator", "court"}
FAMILIES = {"federal", "directory", "flavor", "tax"}


def addresses_path(country: str) -> Path:
    return OUT_ROOT / country / "_intake" / "addresses.json"


def _fence(text: str) -> str:
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        return match.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        return text[start:end + 1]
    return text


def _clean(raw: dict, country: str, as_of: str) -> dict:
    sources = []
    seen: set[str] = set()
    for item in raw.get("sources") or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in seen:
            continue
        role = str(item.get("role") or "")
        family = str(item.get("family") or "")
        if role not in ROLES or family not in FAMILIES:
            continue
        seen.add(url)
        file_type = "pdf" if url.lower().split("?", 1)[0].endswith(".pdf") else str(item.get("file_type") or "html")
        if file_type not in {"html", "pdf"}:
            file_type = "html"
        sources.append({
            "source_id": str(item.get("source_id") or f"S{len(sources) + 1:03d}"),
            "url": url,
            "file_type": file_type,
            "date": item.get("date") or None,
            "role": role,
            "family": family,
            "title": str(item.get("title") or ""),
            "jurisdiction": str(item.get("jurisdiction") or country),
        })
    not_searched = []
    for item in raw.get("not_searched") or []:
        if isinstance(item, dict):
            not_searched.append({
                "jurisdiction": str(item.get("jurisdiction") or ""),
                "family": str(item.get("family") or ""),
                "reason": str(item.get("reason") or "未检索"),
            })
    return {"country": country, "as_of": as_of, "sources": sources, "not_searched": not_searched}


def prompt_for(country: str, as_of: str) -> str:
    return f"""你在做美国雾化产品（电子烟）政策的地址发现，截止日期 {as_of}。
国家代码 {country}。这一步只交地址清单，不写报告，不解释条款。

来源地图只收四类官方入口：立法机关、官方法典或公报、主管部门规则、法院。
联邦文本都要找。州一级只找三类官方法令：名录（directory）、口味（flavor）、税费（tax）。
新闻和行业评论只能帮你找到官方 URL。新闻页本身不要放进 sources。

晚于 {as_of} 发表的文件不要列入。没有发表日期的可以列入，date 写 null。
找不到官方 URL 的州或家族放进 not_searched，不要编造地址。

只输出一个 JSON 对象，不要别的文字。格式：
{{
  "sources": [
    {{"source_id":"US-FDA-PMTA","url":"https://...","file_type":"html","date":"2024-01-01","role":"regulator","family":"federal","title":"...","jurisdiction":"US"}}
  ],
  "not_searched": [
    {{"jurisdiction":"WY","family":"directory","reason":"未找到官方法令入口"}}
  ]
}}
role 只能是 statute、guidance、regulator、court。
family 只能是 federal、directory、flavor、tax。
file_type 只能是 html 或 pdf。
"""


def discover_addresses(api: Api, country: str, as_of: str) -> dict:
    logger.info("发现地址：%s %s", country, as_of)
    body = search_only(api, prompt_for(country, as_of))
    cleaned = _clean(json.loads(_fence(output_text(body))), country, as_of)
    path = addresses_path(country)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("地址 %s 条，未检索 %s 条，写入 %s",
                len(cleaned["sources"]), len(cleaned["not_searched"]), path)
    if not cleaned["sources"]:
        raise SystemExit("地址清单是空的，没有可下载的官方 URL")
    return cleaned


def load_addresses(country: str) -> dict:
    path = addresses_path(country)
    if not path.is_file():
        raise SystemExit(f"还没有地址清单：{path}。先运行 discover.py")
    return json.loads(path.read_text(encoding="utf-8"))
