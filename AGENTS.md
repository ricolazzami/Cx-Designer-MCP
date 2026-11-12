# Repository policy

- This repository is an offline CX-Designer HMI backend. It must never go
  online, download to a PLC, or drive live equipment.
- The Omron CX-Programmer backend is a separate project. Do not copy its code
  into this repository and do not modify it from this repository.
- Write operations require `--allow-write`; deletion tools stay denied by
  default in `multi-plc-agent`.
- Prefer app-native formats in this order: `.xnp` source document, `.nsz`
  template XML plus clipboard, UI automation, then direct `.IPW`/`.IPP` writes.
- `.IPW`/`.IPP` direct writing is out of scope for v1.
- Every P0 claim must be backed by a probe output under `docs/` or a test.
- Run `pytest -q` before reporting a code change as done.
- Binary RE uses the global `reverse-engineering` skill. The `.venv` includes
  `capstone`, `pefile`, `olefile`, `construct`, `lief`, `frida`; verify with
  `python scripts/re_tools_check.py`. Work on copies only.
