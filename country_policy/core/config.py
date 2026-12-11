"""路径、环境变量和运行状态。其他模块只从这里取路径。"""

from __future__ import annotations

import json
import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent

ENV_FILE = ROOT / ".env"
REPO_ENV = ROOT.parent / ".env"
PROFILES = ROOT / "profiles"
RAW_ROOT = ROOT / "data" / "raw"

SKILL_NAME = "draft-us-vaping-policy"
SKILL_DIR = ROOT / "skills" / SKILL_NAME
CHECK_SCRIPT = SKILL_DIR / "scripts" / "check_report.py"
ZIP_PATH = ROOT / "dist" / f"{SKILL_NAME}.zip"

STATE_PATH = ROOT / "state.json"
OUT_ROOT = ROOT / "out"
LOG_DIR = ROOT / "logs"

TERMINAL = {"completed", "failed", "cancelled", "incomplete"}


def load_env(path: Path | None = None) -> None:
    """读 .env。本目录没有文件时用仓库根目录的 .env。已存在的环境变量不覆盖。"""
    chosen = path or (ENV_FILE if ENV_FILE.exists() else REPO_ENV)
    if not chosen.exists():
        raise SystemExit(f"找不到环境文件：{ENV_FILE} 或 {REPO_ENV}")
    for line in chosen.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
    os.environ.setdefault("OPENAI_BASE_URL", "https://api.openai.com/v1")


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
