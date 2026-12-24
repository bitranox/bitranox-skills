"""Put the skill directory on sys.path so the tests import its script by package path."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
