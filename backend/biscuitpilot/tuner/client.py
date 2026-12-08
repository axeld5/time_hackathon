"""
Thin client of `bp worker`, run by the agent workspace's `./bp` wrapper when BP_WORKER_URL is set.

Standard library only (run with `python -I -S`): it starts in ~20 ms, sends the command line and the BP_*
request settings to the worker, prints the worker's stdout / stderr as they are and exits with its code.
Inside `bp tune` / `bp loop`, BP_WORKER_URL is a session URL and the worker uses that session's registered
settings instead of the ones sent here (the agent's shell cannot change them).
Never imports biscuitpilot (that would cost the torch / pandas start the worker exists to avoid).
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

ENV_KEYS = ("BP_SESSION_ID", "BP_AGENT", "BP_METRIC", "BP_MIN_GAIN")  # = tracing.REQUEST_ENV_KEYS
TIMEOUT_S = 290  # below the agent shell's 300 s: long commands are async jobs (`./bp job <id> --wait`)
EXIT_UNREACHABLE = 3


def main(argv: list[str]) -> int:
    url = os.environ.get("BP_WORKER_URL", "").rstrip("/")
    if not url:
        print(json.dumps({"event": "error", "error": "BP_WORKER_URL is not set"}))
        return EXIT_UNREACHABLE
    body = json.dumps({"argv": argv, "env": {k: os.environ[k] for k in ENV_KEYS if os.environ.get(k)}}).encode()
    req = urllib.request.Request(f"{url}/run", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            res = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
        print(json.dumps({"event": "error", "error": f"bp worker unreachable at {url}: {e}"}))
        return EXIT_UNREACHABLE
    sys.stdout.write(res.get("stdout", ""))
    sys.stderr.write(res.get("stderr", ""))
    return int(res.get("returncode", 1))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
