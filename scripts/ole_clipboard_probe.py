"""Probe the OLE clipboard: enumerate formats and inspect STGMEDIUM."""
from __future__ import annotations

import pythoncom

FORMAT_NAMES = {}


def format_name(cf: int) -> str:
    try:
        import win32clipboard

        name = win32clipboard.GetClipboardFormatName(cf)
        if name:
            return name
    except Exception:
        pass
    return f"fmt_{cf}"


def main() -> int:
    pythoncom.CoInitialize()
    try:
        obj = pythoncom.OleGetClipboard()
        print("data object:", type(obj))
        if obj is None:
            print("no OLE data object on clipboard")
            return 1
        print("methods:", [name for name in dir(obj) if not name.startswith("_")])
        enum = obj.EnumFormatEtc(1)  # DATADIR_GET
        count = 0
        while True:
            try:
                batch = enum.Next(1)
            except Exception as error:
                print("next error:", error)
                break
            if not batch:
                break
            fmt = batch[0]
            count += 1
            print("  raw format:", repr(fmt))
            if isinstance(fmt, tuple):
                cf, ptd, aspect, lindex, tymed = fmt[:5]
            else:
                cf, aspect, lindex, tymed = fmt.cfFormat, fmt.dwAspect, fmt.lindex, fmt.tymed
            name = format_name(cf)
            print(f"format {cf:>6} {name:<40} tymed={tymed} aspect={aspect} lindex={lindex}")
            try:
                medium = obj.GetData(fmt)
                print("  medium:", type(medium), repr(medium)[:300])
            except Exception as error:
                print("  getdata error:", error)
        print("formats:", count)
    finally:
        pythoncom.CoUninitialize()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())