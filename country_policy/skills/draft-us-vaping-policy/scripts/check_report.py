"""美国雾化产品政策报告的机器自检。

用法：python check_report.py 报告.html
同目录需要 facts.json。任一项失败则退出码为 1。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SECTIONS = [f"C{i:02d}" for i in range(1, 13)] + [f"X{i:02d}" for i in range(1, 11)]
FORBIDDEN = ("该国没有这项规定", "法律上不存在", "美国没有这项")


def fail(message: str) -> None:
    print(message)
    raise SystemExit(1)


def main(html_path: Path) -> None:
    html = html_path.read_text(encoding="utf-8", errors="ignore")
    missing = [sid for sid in SECTIONS if f'id="{sid}"' not in html]
    if missing:
        fail("缺少章节：" + "、".join(missing))
    for phrase in FORBIDDEN:
        if phrase in html:
            fail(f"出现了禁止写法：{phrase}")
    if re.search(r"50\s*州", html) and "未检索" not in html:
        fail("写了 50 州，但没有「未检索」。总指标不能写成全国已经核对完")
    facts_path = html_path.parent / "facts.json"
    if not facts_path.is_file():
        fail("同目录没有 facts.json")
    loaded = json.loads(facts_path.read_text(encoding="utf-8"))
    facts = loaded.get("Facts") if isinstance(loaded, dict) else loaded
    if not isinstance(facts, list) or not facts:
        fail("facts.json 里没有 Facts")
    for fact in facts:
        if not isinstance(fact, dict):
            fail("Facts 里有非对象条目")
        for key in ("fact_id", "source_id", "locator", "quote"):
            if not str(fact.get(key) or "").strip():
                fail(f"{fact.get('fact_id') or '某条事实'} 缺少 {key}")
        if not re.match(r"^L\s*\d+", str(fact.get("locator"))):
            fail(f"{fact.get('fact_id')} 的 locator 不是行号")
    print(f"通过：{len(facts)} 条事实，{len(SECTIONS)} 个章节")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("用法：python check_report.py 报告.html")
    main(Path(sys.argv[1]))
