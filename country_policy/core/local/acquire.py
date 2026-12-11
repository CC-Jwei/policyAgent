"""按地址清单本机下载。PDF 在本机抽成文本。同一 URL 已经抽出正文的文件跳过。"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from ..config import OUT_ROOT, RAW_ROOT
from .addresses import load_addresses
from .fetch import http_get, write_document

logger = logging.getLogger(__name__)


def _existing_hash(folder: Path, url: str) -> str | None:
    manifest = folder / "manifest.json"
    text = folder / "extracted.txt"
    if not manifest.is_file() or not text.is_file():
        return None
    try:
        meta = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if meta.get("url") != url or meta.get("read_status") != "extracted":
        return None
    return str(meta.get("sha256") or "")


def download_sources(country: str, as_of: str) -> dict:
    listing = load_addresses(country)
    root = RAW_ROOT / country / as_of
    root.mkdir(parents=True, exist_ok=True)
    saved = skipped = 0
    gaps = []
    for item in listing.get("sources") or []:
        source_id = str(item["source_id"])
        url = str(item["url"])
        folder = root / source_id
        if _existing_hash(folder, url):
            skipped += 1
            logger.info("已有且跳过 %s", source_id)
            continue
        data = http_get(url)
        if not data:
            gaps.append({"source_id": source_id, "url": url, "reason": "没有得到可用文本"})
            logger.warning("下载失败 %s", url)
            continue
        result = write_document(
            folder, doc_id=source_id, url=url,
            form=str(item.get("role") or "statute"), period=as_of, data=data,
        )
        if result["status"] != "extracted":
            gaps.append({"source_id": source_id, "url": url, "reason": "正文无法抽出"})
            continue
        saved += 1
    gap_path = OUT_ROOT / country / "_intake" / "download_gaps.json"
    gap_path.parent.mkdir(parents=True, exist_ok=True)
    gap_path.write_text(json.dumps(gaps, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("新下载 %s，跳过 %s，缺口 %s", saved, skipped, len(gaps))
    if saved == 0 and skipped == 0:
        raise SystemExit(f"没有可用原文：{root}")
    return {"saved": saved, "skipped": skipped, "gaps": gaps}
