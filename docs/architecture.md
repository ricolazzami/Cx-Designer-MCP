# Architecture

```
                 multi-plc-agent (one MCP endpoint)
                 ├── omron_*        -> Cx-Proggrammer-MCP (PLC)
                 └── omron_hmi_*    -> Cx-Designer-MCP  (this repo)
```

## Modules

| Module | Responsibility |
| --- | --- |
| `server.py` | MCP stdio server; read tools plus `commit_project` |
| `api.py` | `SafeHmiProject`: load, read, validate, commit |
| `model.py` | `HmiProject`, `Screen`, `Part`, `Tag` dataclasses and XML part parsing |
| `readers/ipw.py` | `.IPW` header, strings, placed-object geometry |
| `readers/ipp.py` | `.IPP` + project folder (screens, tags, system version) |
| `readers/nsz.py` | `.nsz` ZIP-of-XML reader |
| `readers/xnp.py` | `.xnp`/`.xnb` container detection |
| `readers/mdb.py` | `SymbolTable.mdb` tag reader (pyodbc, read-only copy) |
| `readers/csv_io.py` | CSV text/attribute tables |
| `writers/nsz.py` | controlled `.nsz` rewrite experiments |
| `writers/clipboard.py` | `nsdclip::*` clipboard publisher |
| `ui/designer.py` | pywinauto bridge (open, menus, Save As, dialogs) |
| `ui/csv_bridge.py` | validated CSV export/import and save over the GUI |
| `ui/screen_bridge.py` | GUI screen creation and screen-title editing |
| `ui/comp_bridge.py` | `nsdclip::comp` XML copy/paste bridge |
| `ui/folder_dialog.py` | `BFFM_SETSELECTIONW` helper for folder dialogs |
| `safety.py` | backup and atomic write |
| `cli.py` | human inspection CLI |

## MCP tools (child names)

`project_summary`, `list_screens`, `get_screen`, `list_parts`, `get_part`,
`list_tags`, `search_project`, `validate_project`, `describe_format`,
`export_csv`, `import_csv`, `save_project`, `add_screen`, `set_screen_title`,
`get_comp_xml`, `copy_comp_xml`, `paste_comp_xml`, `commit_project`.

The router prefixes them with `omron_hmi_`, e.g. `omron_hmi_list_screens`.

`export_csv` / `import_csv` / `save_project` / `add_screen` /
`set_screen_title` need CX-Designer running with the target project.
`import_csv`, `save_project`, `add_screen` and `set_screen_title` require
`--allow-write`; the import and screen paths save with `Ctrl+S` afterwards.
Part-level editing uses the `nsdclip::comp` bridge: `copy_comp_xml` returns the
`<elementclip>` XML for the active screen, `paste_comp_xml` pads it to 12288
bytes, publishes it, pastes it into the active screen and saves. The XML can be
modified (text, addresses, geometry) before pasting. The custom-drawn Property
List is not needed for this path.

## Safety

- Reads never modify a project.
- `SymbolTable.mdb` is copied to a temporary folder before opening, so Access
  cannot leave an `.ldb` lock next to the installed project.
- Write tools require `--allow-write`.
- `import_csv` and `save_project` run `safety.backup_project` first: a
  timestamped backup of the document and its sibling folder, with a manifest.
  Lock files (`*.ipx`, `*.ldb`, `*.laccdb`) and `000Backup_*` are skipped.
- `import_csv` supports `dry_run=true` to parse and report CSVs without GUI
  changes.
- The folder dialog is set with `BFFM_SETSELECTIONW` (remote memory) plus a
  keyboard fallback; export verifies that fresh CSVs landed in the target folder.
- No live PLC, no download/upload, no network transport, no online tools.

## Data flow

```
.ipp/.nsz/.ipw/.xnp  -> readers -> model -> api -> server -> multi-plc-agent
SymbolTable.mdb      -> readers/mdb.py
```

Write flow (P2): `api.validate` -> `safety.backup` -> writer -> `safety.write_atomic`
-> optional `ui.designer` reopen -> read-back.
