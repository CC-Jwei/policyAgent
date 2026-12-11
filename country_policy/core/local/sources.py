"""原文发现、去重、切批，以及取证计划的落盘。

这是「A 阶段」的全部内容：把 ``data/raw/<公司>/<期间>/*/extracted.txt``
整理成可直接投喂的计划。

为什么不一次性把原文全给模型
---------------------------
PMI 这批 31 份、5.92 MB、76,403 行。单次调用读不完，模型只能挑几份最容易
摘的，结果品类专题和竞品章节没有料。切批后每批不超过 :data:`BATCH_BYTES`。

去重的必要性
------------
实测 31 份里 7 组内容完全相同（同一文件被抓两次）。不去重会让模型对同一段
文字重复抽取，白占上下文。

摘要的取舍
----------
单文件超过 :data:`DIGEST_OVER`（多为 10-K / 年报）时先做「含数字行摘要」。
摘要保留含数字的行，**并额外保留它前面一行**——表格抽取常把行标题和数据行
分开，少了行标题，模型就不知道这个数字属于哪个国家或指标。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from pathlib import Path

from ..config import OUT_ROOT, PROFILES, RAW_ROOT

logger = logging.getLogger(__name__)

BATCH_BYTES = 400 * 1024          # 每批目标上限
DIGEST_OVER = 600 * 1024          # 单文件超过此值才做摘要（10-K / 年报）
DIGEST_MARK = "［含数字行摘要，行首为全文行号］"    # 超大批次的摘要前缀


def read_manifest(doc_dir: Path) -> dict:
    """读同目录的 ``manifest.json``；缺失或损坏时返回空 dict。

    抓取层落盘时把原始 URL 与 form 记在这个文件里。容器不能联网，模型
    无从得知文档地址，报告要给出可点的原始来源只能靠这里带下去的 url。
    """
    mf = doc_dir / "manifest.json"
    if not mf.is_file():
        return {}
    try:
        return json.loads(mf.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def dedupe(files: list[Path]) -> tuple[list[tuple[Path, list[Path]]], dict]:
    """按内容 sha256 去重。

    同内容只保留一份（优先留体积大、目录名字典序靠前的）。返回
    ``[(保留文件, [被丢弃的同内容文件…]), …]`` 与给计划留痕用的统计。
    """
    groups: dict[str, list[Path]] = {}
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        groups.setdefault(digest, []).append(path)

    kept: list[tuple[Path, list[Path]]] = []
    dupes: dict[str, str] = {}
    for paths in groups.values():
        paths.sort(key=lambda p: (-p.stat().st_size, p.parent.name))
        kept.append((paths[0], paths[1:]))
        for extra in paths[1:]:
            dupes[extra.parent.name] = paths[0].parent.name
    return kept, {"files": len(files), "unique": len(kept), "duplicates": dupes}


def digest_text(text: str) -> str:
    """把大文件压成「含数字行 + 上一行上下文」，每行带全文行号前缀。

    保留上下文行是关键：年报的 Key Market Data 表里，行标题（国家名）和数值
    分处两行，只留数值行会让模型无法判断归属。

    行号前缀（``2497| …``）让模型记下的 locator 直接对应交付的
    ``extracted.txt`` 行号——摘要丢行后位置会重排，曾导致台账定位
    与原文对不上（L830 vs 实际 L2497）。
    """
    lines = text.splitlines()
    keep: list[str] = []
    last = -2                              # 上一条保留行的原始下标
    for i, line in enumerate(lines):
        if re.search(r"\d", line) and len(line.strip()) > 20:
            if i and last != i - 1:
                keep.append(f"{i}| {lines[i - 1]}")
            keep.append(f"{i + 1}| {line}")
            last = i
    return "\n".join(keep) if keep else text


def _wrap(raw: str, mode: str) -> str:
    """按 mode 包一层摘要前缀。上传与字节数计算共用这一个口径。"""
    return DIGEST_MARK + "\n" + digest_text(raw) if mode == "digest" else raw


def prepare_text(path: Path) -> tuple[str, str]:
    """读文件并判断是否需要摘要，返回 ``(要上传的文本, mode)``。

    这是「原文 → 上传内容」的唯一实现，切批算字节数和真正上传都调它，
    保证两处一致（曾分开实现过，导致计划里的字节数与实际内容对不上）。
    """
    raw = path.read_text(encoding="utf-8", errors="ignore")
    mode = "digest" if len(raw.encode("utf-8")) > DIGEST_OVER else "full"
    return _wrap(raw, mode), mode


def source_text(item: dict) -> str:
    """按计划里的 ``mode`` 读出要上传的文本。

    以计划记录的 mode 为准：阈值若在两次运行之间改动过，仍保持当时的版本。
    """
    raw = Path(item["path"]).read_text(encoding="utf-8", errors="ignore")
    return _wrap(raw, item["mode"])


def plan_batches(kept: list[tuple[Path, list[Path]]]) -> list[dict]:
    """按 :data:`BATCH_BYTES` 装箱，大文件先摘要。

    从大到小排序，让超大文件各自独占一批，小文件在最后拼满。每批的
    ``bytes`` 由 :func:`prepare_text` 的实际内容算出，与上传字节数一致。
    """
    batches: list[dict] = []
    current: list[dict] = []
    size = 0

    for path, _ in sorted(kept, key=lambda kv: -kv[0].stat().st_size):
        data, mode = prepare_text(path)
        payload = len(data.encode("utf-8"))
        meta = read_manifest(path.parent)
        item = {
            "name": f"{path.parent.name}.txt",
            "source_id": path.parent.name,   # 作为台账 source_id，上下游统一
            "path": str(path),
            "mode": mode,
            "bytes": payload,
            "url": meta.get("url"),          # 原始地址，容器内拿不到，靠它传下去
            "form": meta.get("form"),        # 文档类型（10-K / 6-K / announcement…）
        }
        if current and size + payload > BATCH_BYTES:
            batches.append({"items": current, "bytes": size})
            current, size = [], 0
        current.append(item)
        size += payload

    if current:
        batches.append({"items": current, "bytes": size})
    return batches


def source_urls(plan: dict) -> dict[str, str]:
    """从计划里抽出 ``{source_id: url}``，跳过没有 url 的项。

    成稿阶段要把它交给模型，写进 ``ledger.json`` 的 Sources 表与
    附录 E 的来源链接，这样报告里的来源能点回原始文件。
    """
    return {item["source_id"]: item["url"]
            for batch in plan.get("batches") or []
            for item in batch.get("items") or []
            if item.get("url")}


def discover(company: str, period: str | None) -> dict:
    """扫描原文、去重、切批，返回可直接执行的计划。

    不依赖任何已有文件——每次运行重新发现，避免用到过期的
    ``sources.plan.json``。计划落盘只作审计留痕（见 :func:`save_plan`）。
    """
    if not period:
        raise SystemExit(f"没有 {company} 的默认期间，无法分批取证")
    root = RAW_ROOT / company / period
    files = sorted(root.glob("*/extracted.txt"))
    if not files:
        raise SystemExit(f"找不到原文：{root}")

    kept, stats = dedupe(files)
    plan = {"company": company, "period": period, "stats": stats, "batches": plan_batches(kept)}

    logger.info("原文 %s 份，去重后 %s 份，%s 批", stats["files"], stats["unique"], len(plan["batches"]))
    for name, origin in stats["duplicates"].items():
        logger.info("重复：%s 与 %s 同内容", name, origin)
    for i, batch in enumerate(plan["batches"], 1):
        names = "、".join(item["source_id"] for item in batch["items"])
        modes = {item["mode"] for item in batch["items"]}
        logger.info("批 %s: %s 份 %3d KB%s｜%s", i, len(batch["items"]), batch["bytes"] // 1024,
                    "（含摘要）" if "digest" in modes else "", names)
    return plan


def save_plan(plan: dict) -> Path:
    """把计划写到 ``out/<公司>/_intake/sources.plan.json``，只作审计留痕。"""
    out = OUT_ROOT / plan["company"] / "_intake"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "sources.plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def coverage_from_facts(plan: dict, fact_jsons: list[Path]) -> dict:
    """统计每个来源产出了多少条事实，供 ``coverage.json`` 与配额核对。

    用途：回答「哪几份原文其实没被读」。曾出现 17/31 个来源 0 事实而报告
    完全看不出来——这份覆盖率是唯一能暴露该问题的产物。
    """
    counts: Counter[str] = Counter()
    for path in fact_jsons:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items = loaded.get("Facts") if isinstance(loaded, dict) else loaded
        for fact in items if isinstance(items, list) else []:
            counts[str(fact.get("source_id"))] += 1

    rows = []
    for batch in plan.get("batches") or []:
        for item in batch.get("items") or []:
            sid = item.get("source_id") or item["name"].removesuffix(".txt")
            rows.append({"source_id": sid, "facts": counts.get(sid, 0), "mode": item["mode"]})
    return {
        "sources": rows,
        "with_facts": sum(1 for r in rows if r["facts"]),
        "total": len(rows),
        "facts_total": sum(counts.values()),
    }


def default_period(company: str) -> str | None:
    """从 ``profiles/<公司>.yaml`` 读 ``default_period``。

    取不到返回 ``None``，由调用方决定是报错还是走单轮模式。
    """
    path = PROFILES / f"{company.lower()}.yaml"
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("default_as_of:") or line.startswith("default_period:"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return None


def local_sources(company: str, period: str | None) -> list[tuple[str, Path]]:
    """列出某公司某期间的全部原文，返回 ``[(上传用文件名, 本地路径)]``。

    单轮模式（``--single``）用它一次性上传；流水线走 :func:`discover`，因为
    要先切批。
    """
    if not period:
        raise SystemExit(f"没有 {company} 的默认期间，无法放入原文")
    root = RAW_ROOT / company / period
    files = sorted(root.glob("*/extracted.txt")) if root.is_dir() else []
    if not files:
        raise SystemExit(f"找不到原文：{root}")
    return [(f"{path.parent.name}.txt", path) for path in files]
