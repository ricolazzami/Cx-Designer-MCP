---
name: reverse-engineering
description: Use when reverse-engineering binary formats or vendor executables, especially Omron CX-Designer .IPW/.IPP/.nsz, nsd.exe /convert, nsdclip clipboard OLE, PE headers, x86/x64 disassembly, checksums, or differential binary analysis. Triggers on capstone, pefile, olefile, construct, lief, frida, Procmon, hexdump, offset, and file-format mapping.
---

# Reverse engineering workflow

## Safety

- Work on copies under a temp folder. Never write into `Program Files`.
- Interoperability only. Do not redistribute vendor binaries, DLLs, manuals,
  or sample projects.
- Confirm before writing a mutation into a real CX-Designer project. Prefer a
  disposable copy plus a read-back check.

## Toolkit

Installed in `C:\Users\ricou\Cx-Designer-MCP\.venv`:

| Package | Use |
| --- | --- |
| `capstone` | x86/x64 disassembly |
| `pefile` | PE headers, sections, imports, strings |
| `lief` | PE introspection and rebuild experiments |
| `olefile` | OLE compound storage (`nsdclip::sheet` payloads) |
| `construct` | Declarative binary parsers and round-trip models |
| `frida` / `frida-tools` | Runtime hooks (`CreateProcessW`, registry, file I/O) |
| `pywin32` / `comtypes` | Clipboard, COM, `IDataObject`, Windows APIs |

Verification: `python scripts/re_tools_check.py`.

## Workflow

1. **Corpus.** Collect many samples (installed templates, samples, disposable
   saves). Hash them, group by model/system version/size, record entropy.
2. **Differential.** Make one controlled change in the app, save a copy, and
   diff bytes. One change at a time beats guessing the whole layout.
3. **Map.** Header → length-prefixed records → string pool → geometry →
   checksum/tail. Write down offsets in `docs/format-notes.md`.
4. **Model.** Re-encode the no-op case with `construct`; require byte-identical
   output before any semantic edit.
5. **Verify.** Reopen the mutated copy in the real app and read it back. A
   parser that "looks right" is not evidence.

## CX-Designer knowns

- `.IPW` header is `0x54` bytes: magic `44 09 27 08`, version `01 03`, width at
  `0x0a`, height at `0x0c`, screen type at `0x0e`, name at `0x54`.
- Placed objects carry uint16 `x, y, w, h` at `marker - 24` in the NS5 sample.
- `.IPP` is fixed 65,455 bytes, magic `43 09 27 08`, UTF-16 title and string
  table, and points at a sibling project folder.
- `.nsz` is a plain ZIP of `project.xml` and `*.screen` XML.
- `.xnp` / `.xnb` are not exposed by the 3.7.3 Save As/Open dialogs.
- Clipboard: `nsdclip::sheet_header` is XML + OLE bytes; `nsdclip::sheet` is an
  OLE storage that `GetClipboardData` cannot read directly.
- `ProjMultiTransfer.exe` builds `nsd.exe /convert ...` and `/set ...`; the exact
  argument order is still unknown. Hook `CreateProcessW` with Frida or trace
  with Procmon on a disposable project.

## Useful commands

```powershell
# PE basics
python -c "import pefile; pe=pefile.PE(r'...\nsd.exe'); print(pe.FILE_HEADER.Machine, [s.Name for s in pe.sections])"

# Disassemble a byte range
python -c "from capstone import *; md=Cs(CS_ARCH_X86, CS_MODE_32); print(list(md.disasm(bytes.fromhex('55 8b ec'), 0x1000)))"

# Hex + UTF-16 strings
python scripts/probe_formats.py --root <folder> --out docs/probe-report.json

# Search .IPW for a caption
python scripts/ipw_text_check.py --folder <project-folder> --text "Stop Machine A"

# Test /convert candidates on a temp copy
python scripts/convert_probe.py --run --timeout 25
```

## Output rules

- Append every new offset/record/checksum finding to `docs/format-notes.md`.
- Leave one runnable check behind (parser round-trip or byte assertion).
- Keep vendor sample data out of git (`docs/csv-*/`, `docs/raw/`, `docs/chm/`).