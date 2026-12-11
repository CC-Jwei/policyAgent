"""用已有原文出报告。不重新发现地址，也不重新下载。

用法：python country_policy/report.py
      python country_policy/report.py US 2026-12-05
"""

from __future__ import annotations

import json
import logging
import sys

from cli import prepare
from core.config import OUT_ROOT, load_state
from core.flow.pipeline import run_pipeline
from core.remote.api import Api, ApiError
from core.remote.respond import output_text
from core.remote.skill import build_zip, create_container, publish

logger = logging.getLogger(__name__)
USAGE = "用法：python country_policy/report.py [国家] [截止日期]"


def run_report(country: str, as_of: str) -> int:
    zip_path = build_zip()
    logger.info("已打包：%s", zip_path)
    api = Api()
    if "api.openai.com" not in api.base:
        raise SystemExit(f"技能上传只接受 https://api.openai.com/v1，当前是 {api.base}")
    dest = OUT_ROOT / country
    try:
        skill_id, version = publish(api, zip_path)
        container_id = create_container(api, country, skill_id, version)
        result, _saved, passed = run_pipeline(api, container_id, country, as_of)
    except ApiError as exc:
        logger.error("%s", exc)
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    text = output_text(result)
    (dest / "summary.txt").write_text(text or "（模型没有返回文字）", encoding="utf-8")
    (dest / "run.json").write_text(json.dumps({
        "skill_id": load_state().get("skill_id"),
        "container_id": container_id,
        "response_id": result.get("id"),
        "status": result.get("status"),
        "as_of": as_of,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if result.get("status") != "completed":
        logger.error("分析状态：%s", result.get("status"))
        return 1
    return 0 if passed else 1


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    return run_report(country, as_of)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
