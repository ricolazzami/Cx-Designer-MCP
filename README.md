# Cx-Designer-MCP

MCP server for offline inspection and safe editing of Omron CX-Designer HMI
projects (NS5 / NS8 / NS12 / NSJ / NSH5).

The server is designed to be registered as a second Omron backend in
`multi-plc-agent`:

| Prefix | Domain | Backend |
| --- | --- | --- |
| `omron_` | PLC ladder | `Cx-Proggrammer-MCP` |
| `omron_hmi_` | HMI screens | this repository |

One router process, one MCP endpoint, both Omron tools.

## Status

P0 (format gate) complete. Read path implemented (`.ipp`, `.nsz`, `.ipw`,
`SymbolTable.mdb`, CSV), MCP server and CLI working.

`.xnp`/`.xnb` are not exposed by the Save As/Open dialogs on CX-Designer 3.7.3,
so v1 writes text and attributes through the validated CSV export/import bridge
and saves with `Ctrl+S`. Geometry and new screens still need UI automation.

Merged with `multi-plc-agent`: the router starts both Omron backends and exposes
`omron_*` (PLC) plus `omron_hmi_*` (HMI) from one MCP endpoint.

Screen creation, cloning, property editing (`title`, `width`, `height`,
`bg_color`), deletion, and MDI screen switching are implemented via offline
`.IPW` header + `SymbolTable.mdb` manipulation and UI automation
(`omron_hmi_add_screen`, `omron_hmi_set_screen_title`,
`omron_hmi_update_screen`, `omron_hmi_clone_screen`, `omron_hmi_delete_screen`,
`omron_hmi_switch_screen`). Object/part authoring
and editing use `comp_editor.py` and the `nsdclip::comp` XML clipboard bridge:
`omron_hmi_copy_comp_xml` returns the active screen's `<elementclip>` XML (or
`omron_hmi_comp_new_clip` creates a blank one), `omron_hmi_comp_add_part`,
`omron_hmi_comp_clone_part`, `omron_hmi_comp_set_part_text`,
`omron_hmi_comp_set_part_address`, `omron_hmi_comp_move_part`,
`omron_hmi_comp_resize_part`, and `omron_hmi_comp_delete_part` edit the XML
offline, and `omron_hmi_paste_comp_xml` pastes modified XML into the active
screen and saves. Exported CSV tables (`Caption.csv`, `Alarm.csv`) can also be
inspected and edited directly via `omron_hmi_csv_list_captions`,
`omron_hmi_csv_set_caption`, `omron_hmi_csv_list_alarms`, and
`omron_hmi_csv_upsert_alarm`. Symbol-table tags in `SymbolTable.mdb` (both
schema Version 201 `[Symbol]` and Version 302 `[Symbol3]`/`[Address]`/`[Type]`,
plus `[IOComment]`) can be read and updated offline via `omron_hmi_list_tags`,
`omron_hmi_upsert_tag`, and `omron_hmi_delete_tag`. Cross-backend PLC $\leftrightarrow$
HMI address conversion, symbol-table audit, and batch synchronization from
CX-Programmer `.cxt`/`.cxp` projects are provided via
`omron_hmi_convert_plc_address`, `omron_hmi_audit_plc_sync`, and
`omron_hmi_sync_plc_symbols`.

Read-only probes:

```powershell
.venv\Scripts\python.exe scripts\probe_formats.py
.venv\Scripts\python.exe scripts\mdb_probe.py --project "C:\Program Files (x86)\OMRON\CX-One\CX-Designer\Manual\SampleProjectData\Tutorial_A"
```

Authoring-format decision is recorded in `docs/decisions/ADR-001-authoring-format.md`.

## Validated CSV write path

```powershell
# CX-Designer must be open with the target project
.venv\Scripts\python.exe scripts\ui_export_csv.py
.venv\Scripts\python.exe scripts\ui_export_csv_finish.py --folder C:\work\csv
# edit Caption.csv / Alarm.csv / ConfirmDialog.csv
.venv\Scripts\python.exe scripts\ui_import_csv.py --folder C:\work\csv
.venv\Scripts\python.exe scripts\ui_save.py
```

The end-to-end test changed `Caption-OFF` on `Screen-0`, imported, saved, and
found `Stop Machine A (MCU)` in `PNLPG000.IPW` at `0x00049c`.

The Windows "Browse For Folder" dialog is set through `BFFM_SETSELECTIONW`
(remote memory) with a keyboard fallback, so a new target folder is selected
reliably. The bridge still refuses an export that did not produce fresh CSVs in
the requested folder.

`import_csv` and `save_project` create a timestamped backup next to the project
(`<name>.bak-YYYYMMDD-HHMMSS`, document + folder, manifest included) before they
touch anything. Lock files (`*.ipx`, `*.ldb`) and the vendor `000Backup_*`
folders are skipped. `import_csv` also accepts `dry_run=true` to parse and
report the CSVs without opening the GUI.

## Layout

```
server.py        MCP stdio server
api.py           SafeHmiProject facade
model.py         project/screen/part/tag/alarm model
readers/         .xnp / .nsz / .ipw / .mdb / CSV readers
writers/         .xnp / .nsz / clipboard writers
ui/              pywinauto bridge (open, Save As, reopen)
scripts/         P0 probes
docs/            format notes, ADR, architecture, merge notes
```

## Safety

- Write tools require `--allow-write`.
- Commit validates first, then keeps a backup and writes atomically.
- No live PLC, no download/upload, no network transport.
