"""各阶段交给云端技能的提示。规则的正文在 skill 里，这里只限定这一步做什么。"""

from __future__ import annotations


def intake_prompt_for(country: str, as_of: str, batch: dict, prior_facts: int) -> str:
    names = "、".join(item["source_id"] for item in batch["items"])
    return f"""阅读这一批已上传的原文，只抽事实，不写 HTML。
国家 {country}，截止日期 {as_of}。本批来源：{names}。
已有事实约 {prior_facts} 条，新编号从 F{prior_facts + 1:04d} 往后。

每条事实写入 /mnt/data/facts.{batch["index"]:02d}.json，格式是：
{{"Facts":[{{"fact_id":"F0001","source_id":"...","locator":"L120","quote":"原文中的连续句子","date":"2024-01-01 或 null","kind":"现行规定","family":"federal"}}]}}

kind 只能是：现行规定、关键变化、含义、缺口、未检索、日期不明。
locator 用原文行号，例如 L120 或 L120-L128。quote 必须是原文里的连续文字。
日期不明的材料可以抽取，kind 标成日期不明，不能标成现行规定。
晚于 {as_of} 的句子不要抽。
新闻不在这批原文里。不要把模型记忆写成事实。
这一步不要写报告。
"""


def draft_prompt_for(country: str, as_of: str, facts_files: list[str], urls: dict[str, str]) -> str:
    files = "\n".join(f"- {path}" for path in facts_files)
    url_lines = "\n".join(f"- {sid}: {url}" for sid, url in sorted(urls.items()))
    return f"""按技能写美国雾化产品政策 HTML。国家 {country}，截止日期 {as_of}。
只读这些事实文件和技能里的章节骨架，不要再打开 extracted.txt 或上传的原文：
{files}

来源地址只能用下面这些，不要补链接：
{url_lines}

写出两个文件：
- /mnt/data/{country}_{as_of}.html
- /mnt/data/facts.json（把各批 Facts 合并成一个对象）

没有事实支撑的数字写成缺口，不要填具体值。
没扫到的州写成未检索，总指标不能写成 50 州都已核对。
正文中文。法条号、日期、数量、单位照抄事实里的 quote。
"""


def fix_prompt_for(failures: str) -> str:
    return f"""下面是自检、行号回查或数字抽查的失败项。只修正这些失败项。

可以改的是归类、未见和缺口的写法。
不可以改的是引文：法条号、日期、数量、单位和原句必须与事实里的 quote 一致。
对不上时，把 locator 改回原文行号，或删掉该句。
不要把联网抽查看到的新数字写进报告。

{failures}
"""


def spot_check_prompt_for(snippets: list[dict]) -> str:
    body = json_dumps(snippets)
    return f"""下面是报告里摘出的数字和日期。用检索核对它们是否和公开页面上的同一口径一致。
只输出 JSON：{{"mismatches":[{{"fact_id":"...","note":"哪里不一致"}}],"unread":[]}}
不要改报告。PDF 正文不要靠检索重读。找不到公开页面就放进 unread，不要当成错误。

{body}
"""


def json_dumps(data) -> str:
    import json
    return json.dumps(data, ensure_ascii=False, indent=2)
