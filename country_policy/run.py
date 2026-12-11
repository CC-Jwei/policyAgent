"""发现地址 → 本机下载 → 出报告。

用法：python country_policy/run.py
      python country_policy/run.py US 2026-12-05

拆开跑：
      python country_policy/discover.py
      python country_policy/download.py
      python country_policy/report.py
"""

from __future__ import annotations

import sys

from cli import prepare
from core.local.acquire import download_sources
from core.local.addresses import discover_addresses
from core.remote.api import Api
from report import run_report


USAGE = """用法：python country_policy/run.py [国家] [截止日期]

  默认 US，截止日期读 profiles/us.yaml。
  拆开：discover.py 只发现地址；download.py 只下载；report.py 用已有原文出报告。
"""


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    api = Api()
    discover_addresses(api, country, as_of)
    download_sources(country, as_of)
    return run_report(country, as_of)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
