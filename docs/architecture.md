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
| `readers/mdb.py` | `SymbolTable.mdb` tag reader & atomic writer (`upsert_symbol`, `delete_symbol` for V201 & V302 schemas) |
| `readers/cx_csv.py` | UTF-16 CSV text/alarm/dialog parser, writer, and row helpers |
| `readers/csv_io.py` | CSV text/attribute tables |
| `comp_editor.py` | Pure-Python XML editor for `nsdclip::comp` (`<elementclip>`) parts |
| `plc_sync.py` | Cross-backend PLC (`.cxt`/`.cxp`) $\leftrightarrow$ HMI (`SymbolTable.mdb`) address converter, auditor, and batch synchronizer |
| `writers/ipw.py` | Offline `.IPW` screen header editor, screen cloner, and screen deleter |
| `writers/nsz.py` | controlled `.nsz` rewrite experiments |
| `writers/clipboard.py` | `nsdclip::*` clipboard publisher |
| `ui/designer.py` | pywinauto bridge (open, menus, Save As, dialogs) |
| `ui/csv_bridge.py` | validated CSV export/import and save over the GUI |
| `ui/screen_bridge.py` | GUI screen creation, title editing, and MDI screen switching |
| `ui/comp_bridge.py` | `nsdclip::comp` XML copy/paste bridge |
| `ui/folder_dialog.py` | `BFFM_SETSELECTIONW` helper for folder dialogs |
| `safety.py` | backup and atomic write |
| `cli.py` | human inspection CLI |

## MCP tools (child names)

`project_summary`, `reload_project`, `list_screens`, `get_screen`, `list_parts`,
`get_part`, `list_tags`, `upsert_tag`, `delete_tag`, `convert_plc_address`,
`audit_plc_sync`, `sync_plc_symbols`, `search_project`,
`validate_project`, `describe_format`, `export_csv`, `csv_list_captions`,
`csv_set_caption`, `csv_list_alarms`, `csv_upsert_alarm`, `csv_list_strings`,
`csv_upsert_string`, `import_csv`, `save_project`, `add_screen`,
`set_screen_title`, `update_screen`, `clone_screen`, `delete_screen`,
`switch_screen`, `get_comp_xml`, `copy_comp_xml`, `comp_new_clip`,
`comp_list_parts`, `comp_add_part`, `comp_clone_part`, `comp_set_part_text`,
`comp_set_part_address`, `comp_move_part`, `comp_resize_part`,
`comp_delete_part`, `paste_comp_xml`, `commit_project`.

The router prefixes them with `omron_hmi_`, e.g. `omron_hmi_list_screens`.

`export_csv` / `import_csv` / `save_project` / `add_screen` /
`set_screen_title` need CX-Designer running with the target project.
`import_csv`, `csv_set_caption`, `csv_upsert_alarm`, `csv_upsert_string`,
`save_project`, `add_screen`, `set_screen_title`, `paste_comp_xml`, and
`commit_project` require `--allow-write`; the GUI write paths save with `Ctrl+S`
and reload the in-memory project afterwards.
Part-level authoring and editing uses `comp_editor.py` plus the `nsdclip::comp`
bridge: `copy_comp_xml` returns the `<elementclip>` XML for the active screen
(or `comp_new_clip` creates a blank one), `comp_add_part` / `comp_clone_part` /
`comp_set_part_text` / `comp_set_part_address` / `comp_move_part` /
`comp_resize_part` / `comp_delete_part` manipulate the XML offline, and
`paste_comp_xml` pads it (auto-scaling in 4096-byte blocks above 12288 bytes),
optionally clears existing screen objects first (`replace=true`), publishes it,
pastes it into the active screen and saves. The custom-drawn Property List is
not needed for this path.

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
