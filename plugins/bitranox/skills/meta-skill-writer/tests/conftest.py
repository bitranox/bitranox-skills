"""Put the skill directory and its scripts/ on sys.path, so tests import a script by module name.

render-graphs.js is driven as a subprocess, so nothing here imports it."""
import os
import sys

_SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [_SKILL, os.path.join(_SKILL, "scripts")]
