"""Smoke-test the merged Omron router (PLC + HMI) over stdio JSON-RPC."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--command", default="multi-plc-agent")
    parser.add_argument("--config", required=True)
    args = parser.parse_args()

    proc = subprocess.Popen(
        [args.command, "--config", args.config],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
    )

    def send(message: dict) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()

    def read() -> dict:
        assert proc.stdout is not None
        while True:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("router closed stdout")
            line = line.strip()
            if line:
                return json.loads(line)

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "smoke", "version": "0"},
        }})
        print("initialize:", read().get("result", {}).get("serverInfo"))
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = [tool["name"] for tool in read()["result"]["tools"]]
        print("has PLC:", "omron_project_summary" in tools)
        print("has HMI:", "omron_hmi_project_summary" in tools)
        print("tool count:", len(tools))
        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": "omron_hmi_project_summary", "arguments": {}}})
        result = read()
        text = result.get("result", {}).get("content", [{}])[0].get("text", "")
        print("hmi summary:", text[:300])
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        stderr = proc.stderr.read() if proc.stderr else ""
        if stderr.strip():
            print("stderr:", stderr[-500:], file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())