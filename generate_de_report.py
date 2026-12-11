#!/usr/bin/env python3
"""下载一个国家的官方来源，核对摘录，再写成长报告和阅读版。

直接运行本文件只写德国。四国一起跑用 generate_report.py。
成品写到 out/<国家>/，就是这一次的已核对报告。
不调用 K0 或 A1。密钥只从本机 .env 读取。
判断只使用当次摘录里写明的话。没有摘录的专题写成无法判断。
"""
from __future__ import annotations

import html
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHECK = ROOT / "skills/mi08/mi08-expert/skills/mi08-policy-expert/scripts/check_decision_report.py"
COUNTRY = None
OUT = None
DATA = None
ORIGINALS = None
LONG_NAME = ""
READING_NAME = ""
SOURCE_URL = {}
HOSTS = set()
SOURCES = []
SOURCE_THEME = {}

THEMES = [
    "D01", "D02", "D03", "D04", "D05", "D06",
    "D07", "D08", "D09", "D10", "D11", "D12",
]
THEME_TITLE = {
    "D01": "市场准入与产品身份",
    "D02": "产品形态、容量与分类",
    "D03": "成分、风味与尼古丁",
    "D04": "安全、排放与上市后监督",
    "D05": "包装、外观与标签",
    "D06": "消费税与税标",
    "D07": "销售渠道与线上交易",
    "D08": "广告、促销与赞助",
    "D09": "未成年人与使用场所",
    "D10": "电池、回收与环保",
    "D11": "执法与处罚",
    "D12": "使用、销量与公共卫生",
}
ROLE_LIMIT = {
    "judgment": "这是个案判决，不是全国禁令。",
    "opinion": "这是风险评估意见，不是法定限值。",
    "consultation": "这是征询文本，不是已经生效的规则。",
    "guidance": "这是主管部门说明，不是法律条文本身。",
    "inspection": "这是抽检样本，不是全国合规率。",
    "survey": "这是调查口径，不能换成零售销量。",
    "statistics": "这是官方统计口径，不能换成零售额。",
    "statute": "这是已公布的法律文本。",
    "retelling": "这是新闻、转述或镜像，不是主管机关公报原文。",
}


def bind(country):
    global COUNTRY, OUT, DATA, ORIGINALS, LONG_NAME, READING_NAME, HOSTS, SOURCES, SOURCE_THEME, SOURCE_URL
    COUNTRY = country
    OUT = ROOT / "out" / country["folder"]
    DATA = ROOT / "data" / country["data"]
    ORIGINALS = DATA / "originals"
    LONG_NAME = country["long_name"]
    READING_NAME = country["reading_name"]
    HOSTS = set(country["hosts"])
    SOURCES = list(country["sources"])
    SOURCE_THEME = {item[0]: item[2] for item in SOURCES}
    SOURCE_URL = {item[0]: item[3].split("#", 1)[0] for item in SOURCES}


def load_env(path):
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def collapse(text):
    return re.sub(r"\s+", " ", text or "").strip()


def host_of(url):
    return urllib.request.urlparse(url).hostname or ""


def http_opener():
    handlers = [urllib.request.ProxyHandler({})]
    try:
        import truststore
        context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        handlers.append(urllib.request.HTTPSHandler(context=context))
    except ImportError:
        pass
    return urllib.request.build_opener(*handlers)


def browser_fetch(url):
    from playwright.sync_api import sync_playwright

    print(f"用本机 Chrome 打开 {url}", flush=True)
    pdf = url.lower().split("?", 1)[0].endswith(".pdf")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            page = browser.new_page()
            page.goto(url, wait_until="commit", timeout=60000)
            deadline = time.time() + 90
            content = ""
            while time.time() < deadline:
                try:
                    title = page.title()
                except Exception:
                    page.wait_for_timeout(1000)
                    continue
                if not title or "Just a moment" in title or "请稍候" in title:
                    page.wait_for_timeout(2000)
                    continue
                if pdf:
                    response = page.context.request.get(url, timeout=60000)
                    if response.ok and response.body()[:4] == b"%PDF":
                        return response.body(), "utf-8"
                    page.wait_for_timeout(2000)
                    continue
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                    content = page.content()
                except Exception:
                    page.wait_for_timeout(1500)
                    continue
                if "Just a moment" not in content[:800] and "请稍候" not in content[:800]:
                    break
                page.wait_for_timeout(2000)
            else:
                raise RuntimeError("浏览器没有通过人机验证")
        finally:
            browser.close()
    return content.encode("utf-8"), "utf-8"


def download(url):
    host = host_of(url)
    if host not in HOSTS:
        raise ValueError(f"地址不在官方来源名单：{url}")
    opener = http_opener()
    last_error = None
    for attempt in range(5):
        request = urllib.request.Request(url, headers={"User-Agent": "policyAgent-report/1.0"})
        try:
            with opener.open(request, timeout=25) as response:
                data = response.read()
                status = getattr(response, "status", 200)
                charset = response.headers.get_content_charset() or "utf-8"
            if status == 202 or len(data) < 24:
                last_error = RuntimeError(f"HTTP {status} 正文为空")
                time.sleep(3 * (attempt + 1))
                continue
            return data, charset
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404) and attempt == 0:
                return browser_fetch(url)
            if exc.code in (502, 503, 504) and attempt < 4:
                time.sleep(3 * (attempt + 1))
                continue
            raise
        except urllib.error.URLError as exc:
            last_error = exc
            reason = str(exc.reason)
            if attempt < 2 and ("timed out" in reason.lower() or "10060" in reason):
                time.sleep(3 * (attempt + 1))
                continue
            raise
    raise last_error or RuntimeError("下载没有得到正文")


def text_of_bytes(data, charset, suffix):
    if suffix == ".pdf":
        import fitz
        document = fitz.open(stream=data, filetype="pdf")
        try:
            return "\n".join(page.get_text() for page in document)
        finally:
            document.close()
    raw = data.decode(charset, errors="replace")
    raw = re.sub(r"(?is)<script.*?>.*?</script>|<style.*?>.*?</style>", " ", raw)
    raw = re.sub(r"(?is)<[^>]+>", " ", raw)
    return html.unescape(raw)


def quote_found(quote, source):
    needle = collapse(quote)
    if len(needle) < 24:
        return False
    return needle in collapse(source)


def numbers_in(text):
    return set(re.findall(r"\d+(?:[.,]\d+)?", text or ""))


def call_model(prompt):
    url = os.environ.get("DEEPSEEK_API_URL", "")
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    model = os.environ.get("DEEPSEEK_MODEL", "")
    if not url or not key or not model:
        raise SystemExit("缺少 DEEPSEEK_API_URL、DEEPSEEK_API_KEY 或 DEEPSEEK_MODEL")
    if host_of(url) != "www.dmxapi.cn":
        raise SystemExit("DEEPSEEK_API_URL 不在约定的直连地址上")
    body = json.dumps({
        "model": model,
        "temperature": 0,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    })
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"模型接口返回 {exc.code}：{detail}") from None
    return payload["choices"][0]["message"]["content"]


def parse_claims(content):
    match = re.search(r"\{[\s\S]*\}", content)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    claims = data.get("claims")
    return claims if isinstance(claims, list) else []


def model_excerpt(text):
    collapsed = collapse(text)
    if len(collapsed) <= 8000:
        return collapsed
    lowered = collapsed.lower()
    hits = []
    for marker in PRODUCT_MARKERS:
        start = 0
        while True:
            found = lowered.find(marker, start)
            if found < 0:
                break
            hits.append(found)
            start = found + len(marker)
    opening = [hit for hit in hits if hit < 8000]
    later = [hit for hit in hits if hit >= 8000]
    early = [hit for hit in opening if hit < 7500]
    if later and early and min(later) - max(early) < 5000:
        start = max(0, min(later) - 300)
        return collapsed[start:start + 8000]
    return collapsed[:8000]


def ask_source(source_id, kind, theme, excerpt):
    prompt = f"""你只根据下面这份下载文本做记录。不要使用摘录以外的知识。
只输出 JSON：{{"claims":[{{"theme":"{theme}","role":"{kind}","statement":"一句中文","quote":"从原文逐字复制的连续文字"}}]}}
规则：
- quote 必须是原文里能逐字找到的连续文字，至少 24 个字符。
- 如果原文里有含 e-cigarette、vaping、nicotine、tobacco、zigarette、tabac、vapotage 的句子，至少引用一条这样的句子。
- statement 里的每一个数字都必须出现在 quote 里。
- role 只能是 {kind}。判决不要写成全国禁令。风险评估不要写成法定限值。抽检不要写成全国合规率。调查和统计不要写成零售销量。新闻、转述或镜像不要写成主管机关公报原文。
- 摘录里没有的专题不要编。最多 4 条。没有可引用的句子就返回 {{"claims":[]}}。

来源 {source_id}：
{excerpt[:8000]}
"""
    return parse_claims(call_model(prompt))


def accept(claim, source_id, kind, text):
    if not isinstance(claim, dict):
        return None
    statement = collapse(claim.get("statement", ""))
    quote = claim.get("quote", "")
    theme = claim.get("theme", "")
    if theme not in THEMES or not statement or not quote_found(quote, text):
        return None
    if not numbers_in(statement) <= numbers_in(quote):
        return None
    if kind == "judgment" and "全国禁令" in statement and "不是" not in statement:
        return None
    if kind == "opinion" and "法定限值" in statement and "不是" not in statement:
        return None
    return {
        "source_id": source_id,
        "theme": theme,
        "role": kind,
        "statement": statement,
        "quote": collapse(quote),
        "limit": ROLE_LIMIT[kind],
    }


def esc(value):
    return html.escape(value, quote=True)


PRODUCT_MARKERS = (
    "zigarette", "tabak", "nikotin", "nachfüll", "kartusche",
    "vape", "vaping", "vapor", "vapour", "nicotine", "tobacco", "cigarette",
    "e-cigarette", "e-cig", "tabac", "vapot", "cartouche", "recharge",
)
READING_CSS = """
:root{color-scheme:light;--ink:#152e2b;--muted:#4d655e;--line:#d4dfd9;--green:#16624f;--paper:#f3f6f2;--card:#fff;--rust:#9a4e28;--amber:#8a5a22;--blue:#2b6182}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:16px}
body{margin:0;color:var(--ink);background:var(--paper);font:16px/1.65 "Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
a{color:#205f58;text-underline-offset:3px}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(26px,3vw,40px);line-height:1.28;letter-spacing:-.03em;font-weight:760}
h2{font-size:clamp(22px,2vw,30px);line-height:1.3;letter-spacing:-.02em}
h3{font-size:18px;line-height:1.4;margin:0 0 8px}
.mast{background:#123e36;color:#f5f7ef}
.mast-in,.layout{max-width:1180px;margin:auto;padding-left:clamp(16px,3vw,40px);padding-right:clamp(16px,3vw,40px)}
.mast-in{min-height:52px;display:flex;align-items:center;justify-content:space-between;gap:16px}
.mast strong{letter-spacing:.02em}
.mast span{font-size:13px;color:#d7e6d9}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 196px;gap:22px;padding-top:22px;padding-bottom:48px}
main{min-width:0}
section{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:clamp(18px,2vw,28px);margin-bottom:16px}
.opening{background:transparent;border:0;padding:4px 0 0}
.kicker{color:#426459;font-size:12px;font-weight:750;letter-spacing:.08em}
.meta{color:var(--muted);font-size:13px;margin:8px 0 14px}
.lead{max-width:68ch;margin:8px 0 4px}
.rail{position:sticky;top:14px;background:#fff;border:1px solid #b8cfc2;border-top:4px solid var(--green);border-radius:12px;padding:12px;max-height:calc(100vh - 28px);overflow:auto}
.rail a{display:block;text-decoration:none;color:#33534b;padding:5px 7px;border-radius:6px;font-size:13px;line-height:1.45}
.rail a:hover{background:#e7f1eb;color:#104e3d}
.rail b{display:block;padding:2px 7px 8px;font-size:13px}
.tag{font-size:12px;font-weight:720;letter-spacing:.06em;color:#486c60;margin-bottom:6px}
.signals{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:18px}
.signal{--accent:var(--green);position:relative;display:flex;flex-direction:column;gap:6px;min-width:0;padding:16px 16px 14px 18px;background:#fafcfb;border:1px solid #d3e0d9;border-radius:12px;color:inherit;text-decoration:none}
.signal::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--accent);border-radius:12px 0 0 12px}
.signal[data-tone="stop"]{--accent:var(--rust)}
.signal[data-tone="watch"]{--accent:var(--amber)}
.signal[data-tone="market"]{--accent:var(--blue)}
.signal:hover{border-color:var(--accent)}
.signal small{font-size:12px;font-weight:720;color:#34564e}
.signal strong{font-size:clamp(22px,2.2vw,30px);line-height:1.15;letter-spacing:-.03em}
.signal span{color:#3f514c;font-size:14px;line-height:1.5}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px}
.card{border:1px solid #d9e4de;border-top:3px solid var(--green);border-radius:12px;padding:14px 16px;background:#fff}
.card.stop{border-top-color:var(--rust)}
.card.watch{border-top-color:var(--amber)}
.card.go{border-top-color:var(--green)}
.card.market{border-top-color:var(--blue)}
.card p{margin-top:6px;font-size:14.5px}
.rows{display:grid;grid-template-columns:minmax(8em,15em) 1fr;gap:0;margin-top:10px;font-size:14px}
.rows dt,.rows dd{margin:0;padding:7px 0;border-top:1px solid var(--line)}
.rows dt{font-weight:720;color:#355e51}
.badge{display:inline-block;font-size:12px;font-weight:720;padding:1px 7px;border-radius:999px;background:#e7f1eb;color:#145743}
.badge.stop{background:#f8ebe4;color:#8a3e1c}
.badge.watch{background:#f8f0e2;color:#7a4e16}
.badge.market{background:#e4f0f6;color:#1d4e6a}
.when{padding:0;margin:12px 0 0}
.when li{display:grid;grid-template-columns:168px 1fr;gap:12px;padding:10px 0;border-top:1px solid var(--line);list-style:none}
.when time{font-weight:740;color:#174f40}
.when b{font-weight:720}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid #d9e2dd}
th{background:#eaf1eb;color:#2f5247;font-weight:700}
.callout{background:#eff5f0;border-left:3px solid #3c7a65;padding:10px 12px;border-radius:4px;margin-top:12px;font-size:14.5px}
.src{font-size:12px;color:var(--muted);margin-top:8px}
.foot{color:var(--muted);font-size:13px}
blockquote{margin:8px 0 0;padding:8px 12px;border-left:3px solid var(--green);background:#f7faf8;font-size:14px}
@media(max-width:900px){
 .layout{display:block}
 .rail{position:static;margin-bottom:14px}
 .signals,.grid2{grid-template-columns:1fr}
}
@media print{
 .rail{display:none}
 .layout{display:block;padding:0}
 section{break-inside:avoid;border:0;border-top:1px solid #aaa;border-radius:0}
}
"""


def keep_product(claims):
    good = set()
    for item in claims:
        blob = item["quote"].lower()
        if any(marker in blob for marker in PRODUCT_MARKERS):
            good.add(item["source_id"])
    kept = [item for item in claims if item["source_id"] in good]
    dropped = sorted({item["source_id"] for item in claims} - good)
    return kept, dropped


def gap_lines(gaps, theme):
    value = gaps.get(theme, [])
    if isinstance(value, str):
        return [value] if value else []
    return [item for item in value if item]


def sources_by_theme(source_ids):
    found = {theme: [] for theme in THEMES}
    for source_id in source_ids:
        theme = SOURCE_THEME.get(source_id)
        if theme in found:
            found[theme].append(source_id)
    return found


VAPOR_WORDS = (
    "电子烟", "雾化", "尼古丁", "烟弹", "烟油", "补充容器",
    "电子香烟", "电子水烟", "vape", "vapor", "vapour",
)
CITATION_BITS = (
    "载明为",
    "Public General Acts",
    "纳入所有已知生效变更",
    "规定生效",
    "实施情况进行审查",
    "审查结论",
    "相关期间是",
    "议会地产",
    "后续性规定",
)
EMPTY_TITLE = "这次下载的原文里，没有对得上的产品义务。"
ROLE_BADGE = {
    "judgment": "个案判决",
    "opinion": "风险评估",
    "consultation": "征询",
    "guidance": "主管部门说明",
    "inspection": "抽检",
    "survey": "调查",
    "statistics": "官方统计",
    "statute": "已公布规则",
    "retelling": "新闻或转述",
}
EFFECTIVE_ROLES = {"statute", "guidance"}
PENDING_ROLES = {"judgment", "opinion", "consultation", "retelling"}


def is_citation(statement):
    return any(bit in statement for bit in CITATION_BITS)


def is_obligation(item):
    if is_citation(item["statement"]):
        return False
    lowered = item["statement"].lower()
    return any(word.lower() in lowered for word in VAPOR_WORDS)


def is_direction(item):
    statement = item["statement"]
    if item["role"] in {"statistics", "survey", "inspection"}:
        return False
    if is_citation(statement):
        return False
    liquid_tax = "税" in statement and ("毫升" in statement or "ml" in statement.lower())
    if not is_obligation(item) and not liquid_tax:
        return False
    if any(bit in statement for bit in ("罚款", "罚金", "定额罚款", "FPN")):
        return False
    if any(bit in statement for bit in ("目录列出", "可引称为", "该文书名为", "该咨询已关闭", "该咨询由", "该文件由", "所赋予的含义", "启动单独咨询")):
        return False
    if any(bit in statement for bit in ("调查发现", "万人", "死亡")) and not any(
        bit in statement for bit in ("不得", "禁止", "必须", "不得超过")
    ):
        return False
    if re.search(r"依第\s*\d+|依照第\s*\d+|按照第\s*\d+|第\s*\d+\s*款第", statement):
        concrete = ("毫升", "毫克", "ml", "mg", "岁", "税", "禁止", "不得", "必须", "警示", "警告", "一次性", "回收", "通知", "通报")
        if not any(bit in statement.lower() for bit in concrete):
            return False
    if "指" in statement and not any(
        bit in statement for bit in ("不得", "必须", "禁止", "不得超过", "毫升", "毫克", "税", "岁", "警示", "一次性", "回收", "通知", "通报")
    ):
        return False
    return True


def source_link(source_id):
    url = SOURCE_URL.get(source_id, "")
    label = f"来源 {source_id}"
    if url.startswith("http"):
        return f'<p class="src"><a href="{esc(url)}">{esc(label)}</a></p>'
    return f'<p class="src">{esc(label)}</p>'


def obligation_score(item):
    statement = item["statement"].lower()
    score = 0
    if any(word in statement for word in ("毫升", "毫克", "ml", "mg")):
        score += 40
    if "税" in item["statement"]:
        score += 30
    if any(word in item["statement"] for word in ("年龄", "青少年", "儿童", "未成年人")):
        score += 20
    if any(word in item["statement"] for word in ("广告", "促销", "赞助")):
        score += 10
    if any(word in item["statement"] for word in ("电子烟", "补充容器", "烟弹", "烟油", "电子香烟", "电子水烟")):
        score += 25
    if item["role"] in EFFECTIVE_ROLES:
        score += 5
    return score


def best_obligation(items):
    pool = [item for item in items if is_obligation(item)]
    if not pool:
        return None
    return max(enumerate(pool), key=lambda pair: (obligation_score(pair[1]), -pair[0]))[1]


def page_title(claims):
    picked = best_obligation(claims)
    if not picked:
        return EMPTY_TITLE
    text = picked["statement"].strip()
    if not text.endswith("。"):
        text += "。"
    return text


def card_tone(item):
    if item["role"] in ("survey", "statistics", "inspection"):
        return "market"
    if item["role"] in PENDING_ROLES:
        return "watch"
    if any(word in item["statement"] for word in ("不得", "禁止", "必须", "不得超过")):
        return "stop"
    if item["role"] == "guidance":
        return "go"
    return "stop"


def theme_gap_text(theme, gaps, dropped_themes):
    parts = list(gap_lines(gaps, theme))
    if dropped_themes[theme]:
        names = "、".join(dropped_themes[theme])
        parts.append(f"{names} 的原文没有雾化产品用语")
    if not parts:
        parts.append("没有对得上的原文摘录")
    return "无法判断。缺的是：" + "；".join(parts) + "。"


def signal(tone, href, label, strong, detail):
    return (
        f'<a class="signal" data-tone="{tone}" href="#{href}">'
        f"<small>{esc(label)}</small><strong>{esc(strong)}</strong><span>{esc(detail)}</span></a>"
    )


def shell(title, mast, main, rail):
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>{READING_CSS}</style>
</head>
<body>
<header class="mast"><div class="mast-in"><strong>雾化产品政策　／　{esc(COUNTRY["name"])}</strong><span>{esc(mast)}</span></div></header>
<div class="layout">
{main}
{rail}
</div>
</body>
</html>
"""


def render_long(claims, gaps, dropped):
    by_theme = {theme: [item for item in claims if item["theme"] == theme] for theme in THEMES}
    dropped_themes = sources_by_theme(dropped)
    parts = ["<main>"]
    parts.append(
        "<section class=\"opening\"><p class=\"kicker\">长报告</p>"
        f"<h1>{esc(page_title(claims))}</h1>"
        "<p class=\"lead\">每条判断后面都是当次下载原文里逐字核对过的摘录。没有摘录的专题写成无法判断。法源著录留在对应专题，阅读版不拿它当页题。</p></section>"
    )
    for theme in THEMES:
        parts.append(f"<section id=\"{esc(theme)}\"><p class=\"tag\">{esc(theme)}</p><h2>{esc(THEME_TITLE[theme])}</h2>")
        items = by_theme[theme]
        if not items:
            missing = gap_lines(gaps, theme) or ["没有对得上的原文摘录"]
            parts.append(f"<p>无法判断。缺的是：{esc('；'.join(missing))}。</p>")
        for item in items:
            parts.append(
                f"<article class=\"card\"><p>{esc(item['statement'])} {esc(item['limit'])}</p>"
                f"<blockquote>{esc(item['quote'])}</blockquote>"
                f"<p class=\"src\">来源 {esc(item['source_id'])}</p></article>"
            )
        notes = gap_lines(gaps, theme)
        if items and notes:
            parts.append(f"<p class=\"src\">同一专题还有来源没进来：{esc('；'.join(notes))}。</p>")
        if dropped_themes[theme]:
            names = "、".join(dropped_themes[theme])
            parts.append(f"<p class=\"src\">{esc(names)} 的原文没有雾化产品用语，未写入判断。</p>")
        parts.append("</section>")
    parts.append("</main>")
    rail = "<aside class=\"rail\"><b>十二个专题</b>" + "".join(
        f'<a href="#{esc(theme)}">{esc(THEME_TITLE[theme])}</a>' for theme in THEMES
    ) + "</aside>"
    return shell(f"{COUNTRY['name']}雾化产品｜长报告", "摘录核对", "".join(parts), rail)


def render_reading(claims, long_name, gaps, dropped):
    directed = [item for item in claims if is_direction(item)]
    title = page_title(directed)
    by_theme = {theme: [item for item in directed if item["theme"] == theme] for theme in THEMES}
    present = [theme for theme in THEMES if by_theme[theme]]
    signals = []
    for theme in present:
        picked = best_obligation(by_theme[theme])
        if not picked:
            continue
        signals.append(signal(
            card_tone(picked), theme, ROLE_BADGE.get(picked["role"], "摘录"),
            THEME_TITLE[theme], picked["statement"],
        ))
    signal_html = f'<div class="signals">{"".join(signals)}</div>' if signals else ""
    if title == EMPTY_TITLE:
        lead = "这次没有可以写成页题的产品义务。缺义务的专题写在先等。"
    else:
        lead = "页题是一条产品义务。下面只写会改变产品的义务，来源链到原文。"
    parts = [
        '<main data-report="decision-v1">',
        '<section class="opening" id="now">',
        '<p class="kicker">给产品决策　／　只写会改变产品的义务</p>',
        f"<h1>{esc(title)}</h1>",
        f'<p class="lead">{esc(lead)}</p>',
        '<p class="meta">使用量、处罚数额和没有产品含义的定义不在这页。本页不对任何具体型号下结论。</p>',
        signal_html,
        "</section>",
    ]
    for theme in present:
        parts.append(f'<section id="{esc(theme)}"><p class="tag">{esc(theme)}</p><h2>{esc(THEME_TITLE[theme])}</h2>')
        for item in by_theme[theme]:
            tone = card_tone(item)
            badge = ROLE_BADGE.get(item["role"], "摘录")
            limit = "" if item["role"] == "statute" else f" {esc(item['limit'])}"
            parts.append(
                f'<article class="card {tone}"><p class="badge {tone}">{esc(badge)}</p>'
                f"<p>{esc(item['statement'])}{limit}</p>"
                f"{source_link(item['source_id'])}</article>"
            )
        failed = gap_lines(gaps, theme)
        if failed:
            parts.append(f'<p class="src">还有来源没进来：{esc("；".join(failed))}。</p>')
        parts.append("</section>")
    now_rows = []
    wait_rows = []
    for theme in THEMES:
        for item in by_theme[theme]:
            if item["role"] in EFFECTIVE_ROLES and is_obligation(item):
                now_rows.append(
                    f"<dt>{esc(THEME_TITLE[theme])}</dt><dd>{esc(item['statement'])}</dd>"
                )
            elif item["role"] in PENDING_ROLES:
                wait_rows.append(
                    f"<dt>{esc(THEME_TITLE[theme])}</dt><dd>{esc(item['statement'])} {esc(item['limit'])}</dd>"
                )
        if not by_theme[theme]:
            failed = gap_lines(gaps, theme)
            note = "未能下载：" + "；".join(failed) if failed else "没有会改变产品的义务"
            wait_rows.append(f"<dt>{esc(THEME_TITLE[theme])}</dt><dd>{esc(note)}</dd>")
    if not now_rows:
        now_rows.append(f"<dt>产品义务</dt><dd>无法判断。{esc(EMPTY_TITLE)}</dd>")
    if not wait_rows:
        wait_rows.append("<dt>先等</dt><dd>已留下的义务里，没有还没生效的征询或判决。</dd>")
    parts.append(
        '<section id="do">'
        '<p class="tag">产品动作</p>'
        "<h2>现在做已经生效的产品义务，其余先等。</h2>"
        '<div class="grid2">'
        f'<article class="card go"><h3>现在做</h3><dl class="rows">{"".join(now_rows)}</dl></article>'
        f'<article class="card watch"><h3>先等</h3><dl class="rows">{"".join(wait_rows)}</dl></article>'
        "</div></section>"
    )
    parts.append(
        '<section id="bound">'
        '<p class="tag">这页没有说的</p>'
        "<h2>使用量和处罚数额不在这页。</h2>"
        "<p class=\"lead\">这页只写会改变产品的义务，来源链到原文。没有逐件实物核验，因此不对具体型号下结论。</p>"
        "</section></main>"
    )
    rail_links = ['<a href="#now">页题</a>']
    for theme in present:
        rail_links.append(f'<a href="#{esc(theme)}">{esc(THEME_TITLE[theme])}</a>')
    rail_links.append('<a href="#do">现在做 / 先等</a>')
    rail_links.append('<a href="#bound">这页没有说的</a>')
    rail = '<aside class="rail"><b>专题</b>' + "".join(rail_links) + "</aside>"
    return shell(f"{COUNTRY['name']}雾化产品｜导向报告", "产品方向", "".join(parts), rail)


def discard_pages():
    for name in (LONG_NAME, READING_NAME):
        path = OUT / name
        if path.exists():
            path.unlink()


def write_pages(claims, gaps):
    kept, dropped = keep_product(claims)
    long_path = OUT / LONG_NAME
    reading_path = OUT / READING_NAME
    OUT.mkdir(parents=True, exist_ok=True)
    if long_path.exists():
        long_path.unlink()
    reading_path.write_text(render_reading(kept, LONG_NAME, gaps, dropped), encoding="utf-8")
    checked = subprocess.run([sys.executable, str(CHECK), str(reading_path)], cwd=ROOT)
    if checked.returncode != 0:
        discard_pages()
        print(f"导向报告未通过版式检查，网页已删除。下载原文和已核对摘录仍在 {DATA}。", flush=True)
        return 1
    print(f"已核对报告：{reading_path}")
    return 0


def gaps_from_manifest(path):
    gaps = {theme: [] for theme in THEMES}
    if not path.is_file():
        return gaps
    for record in json.loads(path.read_text(encoding="utf-8")):
        if record.get("status") == "ok":
            continue
        theme = next(item[2] for item in SOURCES if item[0] == record["id"])
        gaps[theme].append(f"{record['id']} 未能下载或读取")
    return gaps


def render_saved():
    path = DATA / "claims.json"
    if not path.is_file():
        print(f"还没有摘录：{path}。先不要加 --render-only。", flush=True)
        return 1
    claims = json.loads(path.read_text(encoding="utf-8"))
    return write_pages(claims, gaps_from_manifest(DATA / "manifest.json"))


def previous_rows():
    path = DATA / "manifest.json"
    if not path.is_file():
        return {}
    return {row["id"]: row for row in json.loads(path.read_text(encoding="utf-8"))}


def previous_claims():
    path = DATA / "claims.json"
    grouped = {}
    if not path.is_file():
        return grouped
    for item in json.loads(path.read_text(encoding="utf-8")):
        grouped.setdefault(item["source_id"], []).append(item)
    return grouped


def reusable(source_id, url, rows, grouped):
    row = rows.get(source_id)
    text_path = ORIGINALS / f"{source_id}.txt"
    if not row or row.get("status") != "ok" or row.get("url") != url or not text_path.is_file():
        return None
    if len(collapse(text_path.read_text(encoding="utf-8"))) < 24:
        return None
    return grouped.get(source_id, [])


def main():
    if "--render-only" in sys.argv:
        return render_saved()
    load_env(ROOT / ".env")
    DATA.mkdir(parents=True, exist_ok=True)
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    claims = []
    gaps = {theme: [] for theme in THEMES}
    manifest = []
    done_rows = previous_rows()
    done_claims = previous_claims()
    for source_id, kind, theme, url in SOURCES:
        record = {"id": source_id, "url": url, "kind": kind}
        kept = reusable(source_id, url, done_rows, done_claims)
        if kept is not None:
            claims.extend(kept)
            record["status"] = "ok"
            record["claims"] = len(kept)
            record["reused"] = True
            manifest.append(record)
            print(f"{source_id} ok 沿用已核对摘录", flush=True)
            continue
        try:
            data, charset = download(url.split("#", 1)[0])
            suffix = ".pdf" if ".pdf" in url.lower() else ".html"
            path = ORIGINALS / f"{source_id}{suffix}"
            path.write_bytes(data)
            text = text_of_bytes(data, charset, suffix)
            (ORIGINALS / f"{source_id}.txt").write_text(text, encoding="utf-8")
            record["bytes"] = len(data)
            record["chars"] = len(text)
            if len(collapse(text)) < 24:
                record["status"] = "empty"
                gaps[theme].append(f"{source_id} 下载内容不足以摘录")
            else:
                accepted = []
                for claim in ask_source(source_id, kind, theme, model_excerpt(text)):
                    item = accept(claim, source_id, kind, text)
                    if item:
                        accepted.append(item)
                claims.extend(accepted)
                record["status"] = "ok"
                record["claims"] = len(accepted)
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = str(exc)[:200]
            gaps[theme].append(f"{source_id} 未能下载或读取")
        manifest.append(record)
        detail = record.get("error", "")
        print(f"{source_id} {record['status']} {detail}".rstrip(), flush=True)
    (DATA / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA / "claims.json").write_text(json.dumps(claims, ensure_ascii=False, indent=2), encoding="utf-8")
    return write_pages(claims, gaps)


if __name__ == "__main__":
    from report_countries import COUNTRIES
    bind(COUNTRIES["DE"])
    sys.exit(main())
