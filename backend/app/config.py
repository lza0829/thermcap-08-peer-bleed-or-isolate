from __future__ import annotations
import os
from pathlib import Path

PROJECT_NAME = "烫限匣"
_DB_RAW = os.environ.get("THERMCAP_DB")
if _DB_RAW == ":memory:":
    DB_PATH = ":memory:"
else:
    DB_PATH = Path(_DB_RAW) if _DB_RAW else (
        Path(__file__).resolve().parents[2] / "data" / "thermcap.db"
    )
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
