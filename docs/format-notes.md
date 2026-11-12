# CX-Designer format notes (P0)

Evidence produced by `scripts/probe_formats.py` (`docs/probe-report.json`) and
`scripts/mdb_probe.py` (`docs/mdb-report.json`). All probes are read-only.

## Project layout

A legacy project is a folder plus a sibling `.IPP`:

| Item | Meaning |
| --- | --- |
| `*.IPP` | NSD v1-v6 project document, fixed size 65,455 bytes, magic `43 09 27 08` |
| `PNLPG000.IPW` ... | one serialized screen per file, magic `44 09 27 08` |
| `SymbolTable.mdb` | Access database with the tag table |
| `cxd.xtc` | XML project/editor config |
| `System.ini`, `CLK.ini`, `ETN.ini`, ... | communication and runtime settings |
| `pnlalarm.alm` | alarm table |
| `temp.nsz` | optional template payload (ZIP of XML) |

## `.IPW` screen file

- Uncompressed. No `PK`, no zlib/gzip. Entropy 1.2-4.3 depending on content.
- Header is 0x54 bytes:
  - `0x00` magic `44 09 27 08`
  - `0x04` version `01 03`
  - `0x06` uint16 constant `0x020a` (522)
  - `0x0a` uint16 width, `0x0c` uint16 height
  - `0x0e` uint16 screen kind (7 = screen, 1 = sheet, 3 = system)
  - `0x54` UTF-16 screen name, then a second UTF-16 string
- Placed objects carry geometry as four uint16 (x, y, w, h) at `marker - 24`.
  Verified examples:
  - `$$ILC_RECT` x=120 y=8 w=648 h=232
  - `$$ILC_TABLE` x=144 y=16 w=624 h=144
- Object marker strings: `$$ILC_RECT`, `$$ILC_TABLE`, `$$ILC_FRAME`, `LABEL`, `NUM`, `LBL`, `PBW`, `PBC`.
- Repeated markers `01 81 00 00`; UTF-16 string length prefixes (`06 00` + `LABEL`).
- Tail bytes vary per file, likely an integrity marker; not yet decoded.
- NS8 sample uses a slightly different record layout than NS5 (geometry rule holds for the NS5/Tutorial sample, not yet confirmed for NS8).

Writing `.IPW` is out of scope for v1.

## `.IPP` project document

- Fixed 65,455 bytes, magic `43 09 27 08`, version `01 03`.
- uint32 at `0x06` = 65,454 (`0xFFAE`), i.e. file size - 1.
- UTF-16 project title, then `84 ff 00 00`, zeros to `0x140`, then a UTF-16 string table (`English`, `Japanese`, `Type 2`...`Type 12`).
- The project document points at the sibling folder; the screens live in the `.IPW` files.

## `.nsz` template container

- Plain ZIP.
- Entries: `project.xml` (~80 KB), one `*.screen` per screen, `AlarmTable.xml`,
  `CategoryList.xml`, `communication.xml`, `element.xml`, `StringTable.xml`,
  `TroubleShooterTable.xml`, `other.ini`.
- `project.xml` root `<project>` → `<projectproperty modelname="NS5_TQ1X_V2"
  systemversion="840">`, then `<systeminformation>`, `<communication>`,
  `<cxdconfig>`, `<saptable>`, `<symboltable>`, ..., `<screentable>`.
- `<screentable><screen id="0000" width="320" height="240" number="0" title="MENU SCREEN">` holds placed objects directly.
- `*.screen` root `<elementclip>` contains the same `<screen>` element plus
  flicker/annex tables.
- Installed templates ship two system versions: `840` (MainteCJ, Operation,
  Useful, Device) and `850` (MainteNJ).

## `SymbolTable.mdb` (Microsoft Access)

Tables: `Symbol`, `SymbolFormRelation`, `Form`, `File`, `IOComment`, `ActiveForm`, `Version`.

`Symbol` columns: `key, host, name, address, datatype, visible, modified, error`.

Sample rows: `AutoGen1 $B/00000 BOOL`, `AutoGen5 CIO/00001.00 BOOL`.

Read with the 64-bit `Microsoft Access Driver (*.mdb, *.accdb)` through pyodbc.
The driver registry entries `Microsoft.ACE.OLEDB.12.0`, `.16.0` and
`Microsoft.Jet.OLEDB.4.0` are present in the 64-bit hive on this machine.

## Project formats and Developer Mode

From `lang_en_US.dll`:

- `.xnp` = **NSD Project Source Document**
- `.xnb` = **NSD v7 Project Document**
- `.ipp` = **NSD v1-v6 Project Document**

XML table names used by the source format: `AlarmTable.xml`, `DatalogGroupTable.xml`,
`RecipeGroupTable.xml`, `element.xml`, `SymbolTable.xml`, `CategoryList.xml`,
`GraphGroupTable.xml`, `DocumentTable.xml`, `StringTable.xml`, `DeviceDataTable.xml`.

`nsd.exe` also references `%sPNLPG%03X.ipw`, `.temp.xnb`, `PACKEDDATA.IPC`, `.gz`.

UI probe (`scripts/ui_probe.py --mode saveas`): the **Save As** dialog currently
offers only `CX-Designer Project File(*.IPP)`. The strings
"CX-Designer developer only", "Developer Mode with the system version 8.5 or
higher" and "Cannot open this project in Developer Mode" indicate that
`.xnp`/`.xnb` require Developer Mode and/or a newer system version.

`Tool > Convert > Version...` offers `System Ver3.0` through `System Ver8.9`, so
a copy can be converted to 8.5+ and re-probed (GUI step, deferred).

## `ProjMultiTransfer.exe`

- Uses `Provider=Microsoft.Jet.OLEDB.4.0` and query `view_symbolvariable`.
- Builds command lines containing `nsd.exe`, `/convert `, `/set `, `ProjName`,
  `ProjPath`, `memoryMode`, `strIP`, and the model names NS5/NS7/NS8/NS10/NS12/NSJ5/NSH5.
- Also references `PACKEDDATA.IPC`, `.gz`, `FileTrans.INI`, `\TransTmp\System.ini`.

Exact `/convert` and `/set` argument syntax is still unverified; `scripts/convert_probe.py`
tests candidate forms on a temporary copy.

## GUI probe results (P0)

- `File > Save Project As...` and `File > Open Project...` on this 3.7.3 build
  offer **only** `ProjectFile(*.ipp)` / `CX-Designer Project File(*.IPP)`.
  `.xnp` and `.xnb` are not exposed in the file dialogs, even after converting a
  copy to `System Ver8.9`.
- Setting `HKCU\Software\OMRON\CX-Designer\V2\Option\Developer=1` and
  `TemplateDeveloper=1` did not change the Save As/Open filters.
- `nsd.exe /convert` tried as `/convert <ipp>`, `/convert <ipp> <out>`,
  `/convert <ipp> /out <out>` and `/set ProjName=Probe /convert <ipp>`:
  each invocation timed out without producing a file. Exact syntax still unknown.
- Palette `Import` opens a project `Open` dialog filtered to `.ipp`, not a
  template `.nsz` importer.
- `Tool > Convert > Version...` offers `System Ver3.0` ... `System Ver8.9`.
- Copying a sheet produces clipboard formats `nsdclip::sheet_header` (4096 bytes)
  and `nsdclip::sheet` (an OLE storage that `GetClipboardData` cannot read).
  The header starts with plain XML:

  ```xml
  <?xml version="1.0" encoding="UTF-8"?>
  <elementclip type="1" annexdir="...\\Tutorial_A\\" videoboardtype="1"
               systemversion="200" oldswitchcount="2">
  </elementclip>
  ```

  followed by null padding and OLE storage bytes.

## CSV export/import (validated write path)

`File > Export CSV File...` -> `Export all csv files` -> `OK` -> select folder
produces UTF-16 CSVs. The probe exported:

| File | Version line | Delimiter | Columns |
| --- | --- | --- | --- |
| `Caption.csv` | `PRJ` | comma | `Project/Screen No., Title, Parts ID, Parts Comment, Property, English, Japanese` |
| `Alarm.csv` | `CXDVER1` | comma | `Address, Priority, Display Type, Group No., Group Name, Auto Switch Screen, Screen No., Auto Deletion, Save History, Occurred Text, Released Text, Detection Type, Label(English)Alarm Message, Label(Japanese)Alarm Message` |
| `ConfirmDialog.csv` | none | comma | `No., Icon, Default Focus, Label(English)Title, Label(English)Message, Label(Japanese)Title, Label(Japanese)Message` |

Import flow:

`File > Import CSV File...` -> `Import all csv files` -> `OK` -> select folder
-> `Import Label CSV File` -> `OK` -> `Select Alarm CSV Import Method` ->
`Add to Current Alarm` -> `OK` -> `Completed.`

End-to-end test (temp copy of `Tutorial_A`):

1. Exported CSVs.
2. Changed `Caption-OFF` for `Screen-0` to `Stop Machine A (MCU)`.
3. Imported all CSVs through the GUI.
4. Saved with `Ctrl+S`.
5. `PNLPG000.IPW` now contains UTF-16 `Stop Machine A (MCU)` at `0x00049c`.

This proves the CSV + GUI bridge writes through to the binary project.
Geometry is not covered by CSV.

## Consequences for v1

- `.xnp`/`.xnb` authoring is unavailable on this installation; do not block on it.
- Read: `.ipp` folder, `.nsz`, `.ipw`, `SymbolTable.mdb`, CSV.
- Write: CSV import/export for text and attributes, plus UI automation for
  operations the CSV cannot express. Direct `.IPW` writing stays P4.

## P3 GUI results: screens and properties

- `File > New Screen...` first shows a confirmation:
  "Creating a screen/sheet/category requires CX-Designer to save the screen,
  sheet and project. Do you want to continue?" (`OK` id 1).
- The `New Screen` dialog has two fields:
  - `No.` edit id 1194 (next free number)
  - `Title` edit id 1195
  - `OK` id 1, `Cancel` id 2
- Creating screen 5 named "MCU Screen 5" produced
  `PNLPG005.IPW` (523 bytes) and the title string is stored at `0x5e`.
- The canvas context menu contains: `Screen/Sheet Property...`, `Paste`,
  `Paste(Style Only)`, `Reset Defined Default`, `Select All`, `Select Object`,
  `Edit Properties Ctrl+L`, `Register/Reuse Library`.
- `Screen/Sheet Properties` is a tabbed dialog:
  - Title tab: `Screen Title` edit id 1083, `OK` id 1, `Apply` id 12321.
  - `SysTabControl32` id 12320 reports 0 tabs to pywinauto (owner-drawn), so
    the extension tabs are not readable yet.
- `Property List` is `AfxWnd42u` id 103, hidden by default. `Alt+3` or
  `Find > View > Property List...` shows it. Its rows are custom-drawn and are
  not exposed as Win32 controls.
- The `Functional Object` / `Fixed Object` palettes are also custom-drawn;
  object buttons are not exposed as child controls.
- `Edit` menu while a screen is open: Undo, Redo, Cut, Copy, Paste,
  Paste(Style Only), Delete, Group, Order, Align/Distribution, Make Same Size,
  Nudge, Rotate/Flip, Edit Node, Select All, Repeat, Edit Properties Ctrl+L.

### Implemented

- `omron_hmi_add_screen(number, title)`: File > New Screen, confirmation,
  fill edits 1194/1195, OK, save.
- `omron_hmi_set_screen_title(title)`: right-click canvas ->
  `Screen/Sheet Property...`, set edit 1083, OK, save.

### Still blocked

- `set_part_property`: needs a selected part. The Property List cells are not
  exposed, and the palettes are custom-drawn, so placing/selecting a part via
  Win32 automation is not available yet. Options: copy/paste parts from another
  screen, use `nsdclip::propertylist_cell`, or a future `.IPW` writer.

## P4: nsdclip::comp paste bridge

- Copying selected objects (Ctrl+A, Ctrl+C) on a screen puts a custom
  `nsdclip::comp` HGLOBAL on the clipboard.
- The payload starts with UTF-8 XML and is padded with nulls to 12288 bytes:

  ```xml
  <?xml version="1.0" encoding="UTF-8"?>
  <elementclip annexdir="...\\Tutorial_A\\" videoboardtype="1"
               systemversion="200" oldswitchcount="2" tickcount="6053343">
    <symboltable>
      <symbol key="8" host="1" hostname="HOST1" hosttype="3"
              name="AutoGen8" address="CIO/00001.03" datatype="BOOL"/>
    </symboltable>
    <frame page="2" tabheight="2" withtab="true" id="FRM0000" zorder="0"/>
    <wordbutton ... id="PBW0017" zorder="1"/>
    <commandbutton ... id="PBC0018" zorder="2"/>
    <label ... id="LBL0001" zorder="3"/>
  </elementclip>
  ```

- Pasting the same format (Ctrl+V) inserts the objects into the active screen.
- Modified XML paste was validated: `Virtual Alarm` -> `MCU Alarm` in a copy,
  pasted into a new screen, saved, and found in `PNLPG008.IPW` at `0x0020e2`.
- The MCP path was validated too: `add_screen(9)` + `paste_comp_xml` produced
  `PNLPG009.IPW` (9543 bytes) with `MCU Alarm` at `0x0020e2`.
- `nsdclip::sheet_header` is XML, but `nsdclip::sheet` remains an OLE storage;
  the comp format is enough for object authoring, so the OLE path is optional.
