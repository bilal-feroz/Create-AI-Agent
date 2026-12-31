"""Write docs/openapi.json from the API code. Run with --check in CI to catch a stale file."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.main import app  # noqa: E402

target = ROOT / "docs" / "openapi.json"
text = json.dumps(app.openapi(), indent=1, ensure_ascii=False) + "\n"

if "--check" in sys.argv:
    if not target.exists() or target.read_text(encoding="utf-8") != text:
        sys.exit("docs/openapi.json is out of date. Run: python scripts/export_openapi.py")
    print("docs/openapi.json is current")
else:
    target.parent.mkdir(exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {target.relative_to(ROOT)}")
