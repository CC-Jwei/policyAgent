#!/usr/bin/env python3
"""一次写出一个国家或四个国家的已核对报告。

    python generate_report.py --region 英国
    python generate_report.py --region UK,FR
    python generate_report.py --all

地址来自 report_countries.py 里写死的官方来源。不调用 K0 或 A1。
"""
from __future__ import annotations

import argparse
import sys

import generate_de_report as report
from report_countries import ALIASES, COUNTRIES, ORDER


def codes_from(values):
    found = []
    for value in values:
        for part in value.split(","):
            name = part.strip()
            if not name:
                continue
            code = ALIASES.get(name)
            if not code:
                known = "、".join(ORDER)
                raise SystemExit(f"未知地区：{name}。可选：{known}，或美国、英国、德国、法国。")
            if code not in found:
                found.append(code)
    return found


def run_one(code, render_only):
    country = COUNTRIES[code]
    report.bind(country)
    previous = sys.argv
    sys.argv = [previous[0]] + (["--render-only"] if render_only else [])
    try:
        return report.main()
    except SystemExit as exc:
        return int(exc.code or 1)
    finally:
        sys.argv = previous


def main():
    parser = argparse.ArgumentParser(description="写出一个国家或四个国家的已核对报告。")
    parser.add_argument("--region", action="append", default=[], help="US、UK、DE、FR，或美国、英国、德国、法国。可重复，也可用逗号。")
    parser.add_argument("--all", action="store_true", help="按美国、英国、德国、法国的顺序各写一份。")
    parser.add_argument("--render-only", action="store_true", help="只用已经保存的摘录重写网页，不再下载。")
    args = parser.parse_args()
    selected = list(ORDER) if args.all else codes_from(args.region)
    if not selected:
        parser.error("指定 --region，或使用 --all")
    failed = []
    for code in selected:
        print(f"开始 {COUNTRIES[code]['name']}", flush=True)
        if run_one(code, args.render_only):
            failed.append(COUNTRIES[code]["name"])
    if failed:
        print("未完成：" + "、".join(failed), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
