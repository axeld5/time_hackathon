"""
A fake `vibe` for the end-to-end tests of `bp tune` / `bp loop`: no LLM, same interface.

It reads the flags `tracing.vibe_command` passes (prompt file, workdir, output dir, ...), finds the target in
the prompt, replays a scripted list of shell commands in the workdir (the real `./bp` wrapper -> client ->
worker path), prints Vibe's `--output streaming` events for each one (`effect` tool events, a final assistant
`message`) and writes `export.json` (outcome, steps, token usage) like Vibe 3.2.1 does.

Scenario: FAKE_VIBE_SCRIPT = JSON list of shell commands with `{target}` placeholders (default: history,
baseline, vars, freeze of the empty set). FAKE_VIBE_LOG = a file where each call appends its argv (JSON line),
so a test can check the flags.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_SCRIPT = [
    "./bp history --target {target}",
    './bp experiment --target {target} --vars "" --note "baseline"',
    "./bp vars --target {target}",
    './bp freeze --target {target} --vars "" --why "kept: nothing; dropped: nothing helped"',
]


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--prompt-file", required=True)
    p.add_argument("--system-prompt-file")
    p.add_argument("--model")
    p.add_argument("--workdir", required=True)
    p.add_argument("--auto-approve", action="store_true")
    p.add_argument("--enabled-tools", action="append", default=[])
    p.add_argument("--max-turns", type=int)
    p.add_argument("--time-limit", type=int)
    p.add_argument("--max-price", type=float)
    p.add_argument("--output")
    p.add_argument("--output-dir", required=True)
    a = p.parse_args(argv)
    if log := os.environ.get("FAKE_VIBE_LOG"):
        with open(log, "a") as f:
            f.write(json.dumps(argv) + "\n")

    prompt = Path(a.prompt_file).read_text()
    target = re.search(r"Target: `(\w+)`", prompt).group(1)
    script = json.loads(os.environ.get("FAKE_VIBE_SCRIPT") or "null") or DEFAULT_SCRIPT
    steps = 0
    for template in script[: a.max_turns or None]:
        cmd = template.format(target=target)
        steps += 1
        print(json.dumps({"type": "reasoning", "text": f"next: {cmd}"}), flush=True)
        r = subprocess.run(cmd, shell=True, cwd=a.workdir, capture_output=True, text=True, timeout=600)
        state = {"status": "completed" if r.returncode == 0 else "failed", "outputText": r.stdout + r.stderr}
        detail = {"input": {"command": cmd}, "display": {"summary": cmd}}
        print(json.dumps({"type": "effect", "title": "bash", "detail": detail, "state": state}), flush=True)
    print(json.dumps({"type": "message", "role": "assistant", "content": f"Frozen for {target}."}), flush=True)
    out_dir = Path(a.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    export = {
        "outcome": "finished",
        "steps": steps,
        "session_id": "fake-vibe",
        "usage": {"input_tokens": 100_000, "output_tokens": 2_000, "cached_input_tokens": 80_000},
    }
    (out_dir / "export.json").write_text(json.dumps(export))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
