"""三条命令的公共入口。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_env  # noqa: E402
from core.local.sources import default_period  # noqa: E402
from core.log import setup_logging  # noqa: E402


def prepare(argv: list[str]) -> tuple[str, str]:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--help" in argv or "-h" in argv:
        return "", ""
    load_env()
    setup_logging()
    country = "US"
    as_of = ""
    for arg in argv:
        if arg.startswith("-"):
            continue
        if arg[:4].isdigit() and "-" in arg:
            as_of = arg
        else:
            country = arg.upper()
    if not as_of:
        as_of = default_period(country) or ""
    if not as_of:
        raise SystemExit(f"没有 {country} 的截止日期。档案见 profiles/{country.lower()}.yaml")
    return country, as_of
