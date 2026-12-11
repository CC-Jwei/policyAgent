"""只发现地址，不下载、不出报告。

用法：python country_policy/discover.py
      python country_policy/discover.py US 2026-12-05
"""

from __future__ import annotations

import sys

from cli import prepare
from core.local.addresses import discover_addresses
from core.remote.api import Api


USAGE = "用法：python country_policy/discover.py [国家] [截止日期]"


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    discover_addresses(Api(), country, as_of)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
