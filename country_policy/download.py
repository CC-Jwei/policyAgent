"""只按已有地址清单下载原文。

用法：python country_policy/download.py
      python country_policy/download.py US 2026-12-05
"""

from __future__ import annotations

import sys

from cli import prepare
from core.local.acquire import download_sources


USAGE = "用法：python country_policy/download.py [国家] [截止日期]"


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    download_sources(country, as_of)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
