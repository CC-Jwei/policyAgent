"""容器外的数字抽查。只核 HTML 里的少量数字和日期，不读 PDF 字节。"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..remote.api import Api
from ..remote.respond import output_text, search_only
from .prompts import spot_check_prompt_for

logger = logging.getLogger(__name__)

_NUM = re.compile(r"(20\d{2}(?:-\d{2}-\d{2})?|\$?\d[\d,]*(?:\.\d+)?\s*(?:mg|%|美元)?)")


def snippets_from_html(html: str, limit: int = 12) -> list[dict]:
    found = []
    plain = re.sub(r"<[^>]+>", " ", html)
    for match in _NUM.finditer(plain):
        text = match.group(1).strip()
        if len(text) < 2 or text in {found_item["text"] for found_item in found}:
            continue
        found.append({"fact_id": f"S{len(found) + 1:02d}", "text": text})
        if len(found) >= limit:
            break
    return found


def run_spot_check(api: Api, country: str, html_path: Path | None) -> str:
    if html_path is None or not html_path.is_file():
        return ""
    snippets = snippets_from_html(html_path.read_text(encoding="utf-8", errors="ignore"))
    if not snippets:
        return ""
    logger.info("数字抽查：%s 处", len(snippets))
    body = search_only(api, spot_check_prompt_for(snippets))
    text = output_text(body)
    out = html_path.parent / "url_check.json"
    try:
        parsed = json.loads(text[text.find("{"):text.rfind("}") + 1])
    except (json.JSONDecodeError, ValueError):
        parsed = {"mismatches": [], "unread": [], "raw": text[:2000]}
    out.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
    mismatches = parsed.get("mismatches") or []
    if not mismatches:
        return ""
    lines = [f"- {item.get('fact_id')}：{item.get('note')}" for item in mismatches[:12]]
    return ("【数字抽查不一致】不要改用网上的新数字。改回事实中的原句，或删掉该句：\n"
            + "\n".join(lines))
