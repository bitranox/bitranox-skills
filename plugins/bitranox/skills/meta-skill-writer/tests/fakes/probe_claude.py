"""A fake `claude` for test_skill_probe.py, started as `python probe_claude.py <claude args>`.

The scenario is the JSON file named by PROBE_FAKE_SCENARIO: one object per model alias, holding
`records` (the stream records to print), and optionally `rc`, `stderr`, `touch` (a file name to
write into the working directory) and `hang` (sleep, with a child of its own, until killed). Each call
appends its argv, prompt and working directory to PROBE_FAKE_LOG, one JSON object per line.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main(argv):
    model = argv[argv.index("--model") + 1]
    prompt = sys.stdin.buffer.read().decode("utf-8")
    scenario = json.loads(Path(os.environ["PROBE_FAKE_SCENARIO"]).read_text(encoding="utf-8"))[model]
    log = Path(os.environ["PROBE_FAKE_LOG"] + "." + model.replace("/", "_"))
    entry = {"argv": argv, "prompt": prompt, "cwd": os.getcwd(), "listing": os.listdir(".")}
    if scenario.get("hang"):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        entry["child"] = child.pid
    log.write_text(json.dumps(entry), encoding="utf-8")
    if scenario.get("hang"):
        time.sleep(600)
    if scenario.get("touch"):
        Path(scenario["touch"]).write_text("x", encoding="utf-8")
    for record in scenario.get("records", []):
        sys.stdout.buffer.write(json.dumps(record).encode("utf-8") + b"\n")
    sys.stderr.write(scenario.get("stderr", ""))
    return scenario.get("rc", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
