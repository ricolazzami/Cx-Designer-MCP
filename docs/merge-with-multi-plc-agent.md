# Merge with multi-plc-agent

`multi-plc-agent` already exposes several vendor MCP servers as one endpoint.
This repository is added as a second `omron` backend; the PLC backend keeps the
`omron_` prefix and the HMI backend uses `omron_hmi_`.

## Config entry

```json
"cx-hmi": {
  "vendor": "omron",
  "prefix": "omron_hmi_",
  "software": "CX-Designer 3.7.3 (NS5/NS8/NS12/NSJ/NSH5)",
  "command": "${CX_HMI_MCP_DIR}\\.venv\\Scripts\\python.exe",
  "args": ["${CX_HMI_MCP_DIR}\\server.py", "--project", "${CX_HMI_PROJECT}", "--allow-write"],
  "cwd": "${CX_HMI_MCP_DIR}",
  "deny": ["delete_screen", "delete_part", "delete_alarm", "delete_tag"]
}
```

Environment variables to add next to the existing ones:

| Variable | Points to |
| --- | --- |
| `CX_HMI_MCP_DIR` | this checkout with its `.venv` |
| `CX_HMI_PROJECT` | the `.ipp`/`.nsz` project the HMI backend edits |

## Why a separate prefix

`multi-plc-agent` rejects two backends that share a prefix, and the router routes
tool calls by `<prefix><tool>`. `omron_` and `omron_hmi_` keep PLC and HMI tools
unambiguous in one tool list and avoid touching the router core or its tests.

## Optional single prefix

If every tool must appear as `omron_*`, the router needs a small change: allow a
shared prefix and reject only duplicate full tool names at index time, plus a test
update. This is intentionally not part of v1.

## Cross-domain workflow

1. PLC: `omron_list_symbols` -> tag name/address.
2. HMI: `omron_hmi_list_tags` -> screen-side tag table.
3. Link by writing the same address into the HMI tag (P2).

## Verified

```powershell
multi-plc-agent --config C:\Users\ricou\multi-plc-agent\config.json --check
```

Both backends report `running`:

- `cx-programmer`: `omron_`, 16 tools
- `cx-hmi`: `omron_hmi_`, 34 tools (including offline `<elementclip>` XML authoring & CSV helpers)

A stdio smoke test found both `omron_project_summary` and
`omron_hmi_project_summary`; the HMI call returned the Tutorial_A summary
(10 screens, 54 parts, 17 tags).

New screen tools: `omron_hmi_add_screen` and `omron_hmi_set_screen_title`
(validated on a disposable copy: screen 5 created and renamed in
`PNLPG005.IPW`).

## Policy

- Do not bundle or modify `Cx-Proggrammer-MCP`; it stays a third-party backend.
- Keep deletion tools denied by default at the router.
- `multi-plc-agent --config config.json --check` must report both backends running.
