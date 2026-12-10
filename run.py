#!/usr/bin/env python3
"""按地区组合 K0、A1、MI08 和阅读版验收。

整链（默认）::

    python run.py --region FR
    python run.py --all

只跑其中几步、几个地区::

    python run.py --region UK --step report
    python run.py --region DE,FR --step k0,a1
    python run.py --all --step k0

步骤固定按 k0 → a1 → mi08 → report 执行，与参数里的书写顺序无关。
一个工作区只属于一个地区。多个地区会逐个跑完。

K0 在已有同范围底稿时直接复用；没有底稿时停在候选请求，可用 --model-command
把提示交给外部模型，或稍后把 bootstrap_candidate.json 放进该工作区再跑 k0。
a1 与 mi08 准备该专家的上下文，不代替按 Skill 做的取证和成稿。
report 只验收 out/<地区>/ 里文件名含「阅读版」或「产品走向」的 HTML。
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

import group_entry as ge

ROOT = Path(__file__).resolve().parent
CHECK = ROOT / "skills/mi08/mi08-expert/skills/mi08-policy-expert/scripts/check_decision_report.py"
STEPS = ("k0", "a1", "mi08", "report")
KNOWN = {"US": "美国", "UK": "英国", "DE": "德国", "FR": "法国"}
ALIASES = {name: code for code, name in KNOWN.items()}
ALIASES.update({code.lower(): code for code in KNOWN})


def parse_list(values, allowed, label):
    items = []
    for value in values:
        items.extend(part.strip() for part in value.split(",") if part.strip())
    if allowed:
        unknown = [item for item in items if item not in allowed]
        if unknown:
            raise SystemExit(f"未知{label}：{', '.join(unknown)}。可选：{', '.join(allowed)}")
    return items


def regions_of(args):
    requested = []
    if args.all:
        requested.extend(KNOWN)
    requested.extend(parse_list(args.region, None, "地区"))
    codes = []
    for item in requested:
        code = ALIASES.get(item, ALIASES.get(item.lower(), item.upper()))
        if not code.isascii() or not code.isalnum() or len(code) > 8:
            raise SystemExit(f"地区代码无效：{item}")
        if code not in codes:
            codes.append(code)
    if not codes:
        raise SystemExit("请指定 --region FR，或用 --all 跑美、英、德、法")
    return codes


def steps_of(args):
    picked = parse_list(args.step, set(STEPS), "步骤")
    return [step for step in STEPS if step in picked] if picked else list(STEPS)


def workspace(region):
    return ROOT / "workspaces" / region.lower()


def say(region, step, status, detail):
    print(f"{region:<4} {step:<6} {status:<8} {detail}", flush=True)


def step_k0(region, as_of, industry, purpose, model_command):
    folder = workspace(region)
    scope = ge.scope(industry, region, purpose)
    preflight = folder / "preflight.json"
    if preflight.exists():
        state = ge.read(preflight)
        if ge.same(state.get("scope", {}), scope) and state.get("as_of") == as_of:
            if state.get("status") in ("reuse", "provisional_ready"):
                return "ready", state["status"]
            candidate = folder / "bootstrap_candidate.json"
            if state.get("status") == "needs_host_ai" and candidate.is_file():
                ge.commit(folder, ge.read(candidate))
                return "ready", "已提交行业认知候选"
            if state.get("status") == "needs_host_ai":
                return "blocked", f"等待候选 {folder / 'bootstrap_candidate.json'}"
    result = ge.prepare(folder, scope, as_of, model_command=model_command)
    if result.get("status") == "needs_host_ai":
        return "blocked", f"等待候选 {folder / 'bootstrap_prompt.md'}"
    return "ready", result.get("status", "ready")


def step_expert(region, expert):
    result = ge.context(workspace(region), expert)
    return "ready", f"上下文已准备，可引用 {result['available']}，缺失 {result['missing']}"


def reading_pages(region):
    folder = ROOT / "out" / region.lower()
    if not folder.is_dir():
        return []
    pages = []
    for path in sorted(folder.glob("*.html")):
        if "阅读版" in path.name or "产品走向" in path.name:
            pages.append(path)
    return pages


def step_report(region):
    pages = reading_pages(region)
    if not pages:
        return "blocked", f"还没有阅读版，研究完成后放到 out/{region.lower()}/"
    failed = []
    for page in pages:
        done = subprocess.run([sys.executable, str(CHECK), str(page)], cwd=ROOT)
        if done.returncode != 0:
            failed.append(page.name)
    if failed:
        return "failed", "验收未通过：" + "、".join(failed)
    names = "、".join(page.name for page in pages)
    return "ready", names


def run_region(region, steps, as_of, industry, purpose, model_command):
    outcomes = []
    folder = workspace(region)
    preflight = folder / "preflight.json"
    if as_of is None and preflight.exists():
        as_of = ge.read(preflight).get("as_of")
    if as_of is None:
        as_of = dt.date.today().isoformat()
    actions = {
        "k0": lambda: step_k0(region, as_of, industry, purpose, model_command),
        "a1": lambda: step_expert(region, "A1"),
        "mi08": lambda: step_expert(region, "MI08"),
        "report": lambda: step_report(region),
    }
    for step in steps:
        try:
            status, detail = actions[step]()
        except (ValueError, OSError, KeyError) as exc:
            say(region, step, "失败", str(exc))
            outcomes.append("failed")
            break
        label = {"ready": "完成", "blocked": "等待主持", "failed": "失败"}[status]
        say(region, step, label, detail)
        outcomes.append(status)
        if status != "ready":
            break
    return outcomes


def main():
    parser = argparse.ArgumentParser(
        description="按地区组合执行 K0、A1、MI08 和阅读版验收。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""示例：
  python run.py --region FR
  python run.py --all
  python run.py --region UK --step report
  python run.py --region DE,FR --step k0,a1
  python run.py --region 法国 --step k0 --as-of 2026-12-10
""",
    )
    parser.add_argument("--region", action="append", default=[], help="地区代码或中文名，可重复，也可用逗号分隔")
    parser.add_argument("--all", action="store_true", help="美、英、德、法四个已有研究地区")
    parser.add_argument("--step", action="append", default=[], help="k0、a1、mi08、report；省略则整链都跑")
    parser.add_argument("--as-of", help="研究截点，YYYY-MM-DD。省略时沿用该工作区已有截点")
    parser.add_argument("--industry-id", default="e-cigarette")
    parser.add_argument("--purpose", default="雾化产品政策研究")
    parser.add_argument("--model-command", help="仅用于 K0 冷启动：标准输入接收提示，标准输出返回候选 JSON")
    args = parser.parse_args()
    if args.as_of:
        ge.valid_date(args.as_of)
    codes = regions_of(args)
    steps = steps_of(args)
    print("地区：" + "、".join(codes) + "　步骤：" + " → ".join(steps), flush=True)
    outcomes = []
    for region in codes:
        outcomes.extend(run_region(region, steps, args.as_of, args.industry_id, args.purpose, args.model_command))
    ready = outcomes.count("ready")
    blocked = outcomes.count("blocked")
    failed = outcomes.count("failed")
    print(f"合计：完成 {ready}，等待主持 {blocked}，失败 {failed}", flush=True)
    if failed:
        return 1
    if blocked:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
