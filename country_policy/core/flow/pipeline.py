"""取证 → 成稿 → 容器外核对 → 有限次修正。阶段之间用文件交接。"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..config import OUT_ROOT
from ..local.locators import check_locators
from ..local.sources import coverage_from_facts, discover, save_plan, source_text, source_urls
from ..local.verify import check_reports_detail
from ..remote.api import Api
from ..remote.respond import analyze, output_text
from ..remote.transfer import download_files, upload_texts
from .prompts import draft_prompt_for, fix_prompt_for, intake_prompt_for
from .urlcheck import run_spot_check

logger = logging.getLogger(__name__)

MAX_FIX_ATTEMPTS = 3


def _count_facts(said: str) -> int:
    match = re.search(r"(\d+)\s*条", said)
    return int(match.group(1)) if match else 0


def run_intake(api: Api, container_id: str, country: str, as_of: str, plan: dict) -> list[str]:
    files: list[str] = []
    total = 0
    for index, batch in enumerate(plan["batches"], 1):
        batch["index"] = index
        uploads = [(f"b{index:02d}-{item['name']}", source_text(item)) for item in batch["items"]]
        upload_texts(api, container_id, uploads)
        logger.info("取证批 %s/%s：%s 份", index, len(plan["batches"]), len(batch["items"]))
        body = analyze(api, container_id, intake_prompt_for(country, as_of, batch, total))
        total += _count_facts(output_text(body))
        files.append(f"/mnt/data/facts.{index:02d}.json")
    return files


def _html_of(saved: list[Path]) -> Path | None:
    htmls = [path for path in saved if path.suffix.lower() == ".html"]
    return htmls[0] if htmls else None


def run_pipeline(api: Api, container_id: str, country: str, as_of: str) -> tuple[dict, list[Path], bool]:
    plan = discover(country, as_of)
    save_plan(plan)
    facts_files = run_intake(api, container_id, country, as_of, plan)

    intake_dir = OUT_ROOT / country / "_intake"
    intake_dir.mkdir(parents=True, exist_ok=True)
    download_files(api, container_id, intake_dir, only=(".json",))
    fact_jsons = sorted(intake_dir.glob("facts.*.json"))
    cover = coverage_from_facts(plan, fact_jsons)
    (intake_dir / "coverage.json").write_text(
        json.dumps(cover, ensure_ascii=False, indent=2), encoding="utf-8")

    logger.info("成稿：只读事实")
    result = analyze(api, container_id, draft_prompt_for(country, as_of, facts_files, source_urls(plan)))
    saved = download_files(api, container_id, OUT_ROOT / country, only=(".html", ".json"))

    facts_local = OUT_ROOT / country / "facts.json"
    locator_note = check_locators(plan, facts_local) if facts_local.is_file() else "缺少 facts.json"
    spot_note = run_spot_check(api, country, _html_of(saved))
    code, details = check_reports_detail(saved)
    fixes = 0
    while (code != 0 or locator_note or spot_note) and fixes < MAX_FIX_ATTEMPTS - 1:
        combined = "\n".join(part for part in (details, locator_note, spot_note) if part)
        logger.warning("第 %s 次修正回送", fixes + 1)
        result = analyze(api, container_id, fix_prompt_for(combined))
        fixes += 1
        saved = download_files(api, container_id, OUT_ROOT / country, only=(".html", ".json"))
        locator_note = check_locators(plan, facts_local) if facts_local.is_file() else "缺少 facts.json"
        code, details = check_reports_detail(saved)
        spot_note = ""

    ok = code == 0 and not locator_note
    if not ok:
        logger.error("自检或行号回查未通过，保留当前产物")
    return result, saved, ok
