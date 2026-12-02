"""Repository paths shared by the CLI, collectors and offline reports."""
from datetime import datetime, timezone
from pathlib import Path


SOURCE_DIR = Path(__file__).resolve().parent
ROOT = SOURCE_DIR.parent
ENGINE = SOURCE_DIR / "engine" / "run.ps1"


def fresh_name(command):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return Path("runs") / f"{command}-{timestamp}"
