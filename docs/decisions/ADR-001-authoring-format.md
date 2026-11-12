# ADR-001: Authoring format and read/write scope

Status: accepted (P0), revisit after the GUI `.xnp` probe.

## Context

CX-Designer stores a project as a folder of proprietary binaries (`.IPP`, `.IPW`,
`SymbolTable.mdb`, `.ini`) plus optional XML payloads. The v1 goal is to let an
agent inspect and edit HMI projects offline, without a live PLC.

Candidate authoring formats:

1. `.xnp` NSD Project Source Document / `.xnb` NSD v7 Project Document.
2. `.nsz` template ZIP of XML, injected through the `nsdclip::*` clipboard.
3. UI automation through pywinauto.
4. Direct `.IPW`/`.IPP` binary editing.

## Decision

- `.xnp`/`.xnb` were probed and are **not exposed** by the Save As/Open dialogs on
  this CX-Designer 3.7.3 installation, even after converting a copy to system
  version 8.9. Do not block v1 on them.
- Primary write path: **CSV export/import through the GUI bridge** for text and
  attributes (`Caption.csv`, `Alarm.csv`, `ConfirmDialog.csv`).
- UI automation is the supporting layer for operations CSV cannot express
  (screen creation, geometry, part placement).
- `.nsz` is a read/template format; `.IPW`/`.IPP` remain **read-only in v1**.
  Direct `.IPW` writing stays a P4 research item.

## Consequences

- Read path is implemented: `.ipp` folder projects, `.nsz`, `.ipw`,
  `SymbolTable.mdb`, CSV.
- CSV import was validated end to end: export -> edit `Caption.csv` -> import ->
  `Ctrl+S` -> new UTF-16 text is present in `PNLPG000.IPW` at `0x00049c`.
- Geometry and new screen creation still require UI automation or a future
  `.IPW` writer.
- The `.nsz` reader remains useful for templates and for a model of screens,
  parts, geometry and XML metadata.

## Open items

- Wrap the validated CSV import/export flow in `ui/csv_bridge.py` and expose it
  as MCP tools.
- Capture the `nsdclip::*` screen/template headers (sheet header is XML; screen
  and template variants still unverified).
- Verify `nsd.exe /convert` and `/set` argument syntax from `ProjMultiTransfer.exe`
  disassembly or a debugger trace.
- Decide whether UI automation for geometry is worth it for v1.
