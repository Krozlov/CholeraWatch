# Refresh the live weather, ENSO/IOD and river flow shown on the Outlook page: python scripts/update_live.py
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cholerawatch.live import update  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(message)s")
print(json.dumps(update(), indent=2))
