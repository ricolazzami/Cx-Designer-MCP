"""Exercise MCP add_screen + paste_comp_xml end to end."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--xml", required=True)
    parser.add_argument("--number", type=int, default=9)
    parser.add_argument("--title", default="MCP Comp Test")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    xml = Path(args.xml).read_text(encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, str(root / "server.py"), "--project", args.project, "--allow-write"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", bufsize=1,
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
                raise RuntimeError("server closed stdout")
            if line.strip():
                return json.loads(line)

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "comp-test", "version": "0"},
        }})
        read()
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "add_screen", "arguments": {"number": args.number, "title": args.title, "backup": False},
        }})
        print("add_screen:", read().get("result", {}).get("content", [{}])[0].get("text", "")[:300])
        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "paste_comp_xml", "arguments": {"xml": xml, "size": 12288, "backup": False},
        }})
        print("paste:", read().get("result", {}).get("content", [{}])[0].get("text", "")[:400])
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())