#!/usr/bin/env python3
"""产品决策阅读版的结构验收。用法：python check_decision_report.py 报告.html

只检查读者会看到的页面骨架：结论先行、已生效和征询分开、有产品动作、不内嵌图表库。
它不核对法律是否正确。法律对错仍由逐法档案和专题研究负责。
"""
import re
import sys
from pathlib import Path

SECTIONS = ["now", "forms", "tax", "dates", "pending", "market", "do", "bound"]
TONES = {"stop", "go", "watch", "market"}
MAX_BYTES = 200_000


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

    found = sections(html)
    ids = [item[0] for item in found]
    check("章节顺序", ids == SECTIONS, "实际：" + " → ".join(ids or ["无"]))
    body = {key: value for key, value in found}

    opening = body.get("now", "")
    title = text_of("".join(re.findall(r"<h1[^>]*>([\s\S]*?)</h1>", opening, flags=re.I)))
    check("首页是一句判断", len(title) >= 16 and "。" in title, title[:40] or "没有标题")
    signals = re.findall(r"<a\b[^>]*class=\"signal\"[^>]*>[\s\S]*?</a>", opening, flags=re.I)
    check("首页判断卡", len(signals) >= 4, f"{len(signals)} 张，至少 4 张")
    tones = []
    signal_ok = True
    for card in signals:
        tone = re.search(r'data-tone="([^"]+)"', card)
        href = re.search(r'href="#([^"]+)"', card)
        tones.append(tone.group(1) if tone else "")
        if not tone or tone.group(1) not in TONES or not href or href.group(1) not in SECTIONS:
            signal_ok = False
        if "<strong" not in card or "<span" not in card:
            signal_ok = False
    check("判断卡可跳转且分色", bool(signals) and signal_ok, "每张卡要有 data-tone、结论句，并链到本页章节")
    check("既有停止也有未定", "stop" in tones and "watch" in tones, "颜色：" + "、".join(tones or ["无"]))

    forms = body.get("forms", "")
    check("产品结构卡", len(re.findall(r"<article\b[^>]*class=\"card", forms)) >= 3, "至少三类产品")
    check("结构有来源", 'class="src"' in forms, "forms 节要有来源行")
    check("税有表和来源", "<table" in body.get("tax", "") and 'class="src"' in body.get("tax", ""), "税节需要对照表和来源")
    dates = body.get("dates", "")
    check("日期表", 'class="when"' in dates and len(re.findall(r"<time\b", dates)) >= 4, "至少四个已写明的日期")
    pending = body.get("pending", "")
    check("征询单独成节", pending.count('class="card') >= 2 and "征询" in text_of(pending), "未成法的提案不要写进已经生效的章节")
    market = body.get("market", "")
    check("市场有图或表", ('class="bars"' in market or "<table" in market) and 'class="src"' in market, "市场节需要可比数字和来源")
    doing = text_of(body.get("do", ""))
    check("产品动作分两栏", "现在" in doing and "等" in doing, "要同时写出现在做的和等细则的")
    bound = body.get("bound", "")
    check("链回完整研究", "<a " in bound and ("原报告" in text_of(bound) or "完整" in text_of(bound)), "阅读版不代替逐法档案")

    rail = "".join(re.findall(r"<aside\b[^>]*class=\"rail\"[\s\S]*?</aside>", html, flags=re.I))
    missing = [key for key in SECTIONS if f'href="#{key}"' not in rail]
    check("目录覆盖全部章节", not missing, "缺少：" + "、".join(missing or ["无"]))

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
