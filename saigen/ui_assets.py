"""Locate canvas resources in a checkout or installed distribution."""
from pathlib import Path
import sysconfig

UI = Path(__file__).resolve().parent.parent / "ui"
if not (UI / "index.html").is_file():
    UI = Path(sysconfig.get_path("data")) / "share" / "saigenbio" / "ui"
