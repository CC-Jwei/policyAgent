#!/usr/bin/env python3
"""产品决策阅读版的结构验收。用法：python check_decision_report.py 报告.html

检查页题、专题顺序、产品动作和来源。摘录有几条就写几条，不要求补满固定张数。
它不核对法律是否正确。
"""
import re
import sys
from pathlib import Path

THEMES = [
    "D01", "D02", "D03", "D04", "D05", "D06",
    "D07", "D08", "D09", "D10", "D11", "D12",
]
TONES = {"stop", "go", "watch", "market"}
MAX_BYTES = 200_000
PADDING = ("其他结构", "四类结构", "已下载摘录里没有更多写明的日期")


def text_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html)).strip()


def sections(html):
    found = []
    for match in re.finditer(r"<section\b([^>]*)>([\s\S]*?)</section>", html, flags=re.I):
        ident = re.search(r'id="([^"]+)"', match.group(1))
        found.append((ident.group(1) if ident else "", match.group(2)))
    return found


def main(path):
    file = Path(path)
    raw = file.read_bytes()
    html = raw.decode("utf-8")
    rows = []

    def check(name, ok, detail):
        rows.append(("通过" if ok else "未通过", name, detail))

    check("体积", len(raw) <= MAX_BYTES, f"{len(raw)} 字节，上限 {MAX_BYTES}")
    check("不内嵌图表库", "plotly" not in html.lower() and "<script" not in html.lower(), "页面只保留 HTML 与样式")
    check("阅读版标记", 'data-report="decision-v1"' in html, "main 上要有 data-report=\"decision-v1\"")
    visible = text_of(html)
    padded = [item for item in PADDING if item in visible]
    check("不补空位", not padded, "出现了：" + "、".join(padded or ["无"]))

    found = sections(html)
    ids = [item[0] for item in found]
    body = {key: value for key, value in found}
    theme_ids = [item for item in ids if item in THEMES]
    expected_themes = [item for item in THEMES if item in theme_ids]
    check("页题在最前", bool(ids) and ids[0] == "now", "实际首节：" + (ids[0] if ids else "无"))
    check("边界在最后", bool(ids) and ids[-1] == "bound", "实际末节：" + (ids[-1] if ids else "无"))
    check("产品动作在边界前", len(ids) >= 2 and ids[-2] == "do", "实际：" + " → ".join(ids or ["无"]))
    check("专题顺序", theme_ids == expected_themes and ids[1:-2] == theme_ids, "实际：" + " → ".join(ids or ["无"]))

    opening = body.get("now", "")
    title = text_of("".join(re.findall(r"<h1[^>]*>([\s\S]*?)</h1>", opening, flags=re.I)))
    check("页题是一句产品义务", len(title) >= 16 and "。" in title, title[:48] or "没有标题")
    check(
        "页题不是法源著录",
        "subsection" not in title and "Public General Acts" not in title and "产品禁令" not in title,
        title[:48] or "没有标题",
    )
    signals = re.findall(r"<a\b[^>]*class=\"signal\"[^>]*>[\s\S]*?</a>", opening, flags=re.I)
    signal_ok = True
    for card in signals:
        tone = re.search(r'data-tone="([^"]+)"', card)
        href = re.search(r'href="#([^"]+)"', card)
        if not tone or tone.group(1) not in TONES or not href or href.group(1) not in ids:
            signal_ok = False
        if "<strong" not in card or "<span" not in card or "…" in text_of(card):
            signal_ok = False
    check("判断卡可跳转且不截断", signal_ok, f"{len(signals)} 张")

    theme_ok = True
    for theme in theme_ids:
        block = body.get(theme, "")
        if 'class="card' not in block or 'class="src"' not in block:
            theme_ok = False
    check("专题有摘录和来源", theme_ok, "、".join(theme_ids or ["没有专题"]))

    doing = text_of(body.get("do", ""))
    check("产品动作分两栏", "现在做" in doing and "先等" in doing, "要同时写出现在做和先等")
    bound = body.get("bound", "")
    check("链回长报告", "<a " in bound and ("长报告" in text_of(bound) or "完整" in text_of(bound)), "阅读版不代替长报告")

    rail = "".join(re.findall(r"<aside\b[^>]*class=\"rail\"[\s\S]*?</aside>", html, flags=re.I))
    missing = [key for key in ids if f'href="#{key}"' not in rail]
    check("目录覆盖全部章节", not missing and "四类结构" not in rail, "缺少：" + "、".join(missing or ["无"]))

    failed = [row for row in rows if row[0] == "未通过"]
    for status, name, detail in rows:
        print(f"{status}\t{name}\t{detail}")
    print(f"{'未通过' if failed else '通过'} {len(rows) - len(failed)}/{len(rows)}")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法：python check_decision_report.py 报告.html")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
