"""Set the folder in a Windows SHBrowseForFolder dialog.

BFFM_SETSELECTIONW needs the string in the target process, so the helper
allocates remote memory with VirtualAllocEx/WriteProcessMemory. A keyboard
fallback (Alt+F, type path, Enter) is used when that fails.
"""
from __future__ import annotations

import time
from pathlib import Path

import win32api
import win32con
import win32gui
import win32process

BFFM_SETSELECTIONW = 0x0467
BFFM_SETEXPANDED = 0x046A


def _edit_text(dialog) -> str:
    for child in dialog.children():
        if child.class_name() == "Edit":
            try:
                return child.window_text()
            except Exception:
                return ""
    return ""


def selected_matches(dialog, folder: Path) -> bool:
    text = _edit_text(dialog).strip().lower()
    if not text:
        return False
    return folder.name.lower() in text or str(folder).lower() in text


def _set_remote_selection(dialog, folder: Path) -> bool:
    pid = win32process.GetWindowThreadProcessId(dialog.handle)[1]
    access = win32con.PROCESS_VM_OPERATION | win32con.PROCESS_VM_WRITE | win32con.PROCESS_QUERY_INFORMATION
    process = win32api.OpenProcess(access, False, pid)
    data = (str(folder) + "\0").encode("utf-16le")
    remote = None
    try:
        remote = win32process.VirtualAllocEx(
            process, 0, len(data), win32con.MEM_COMMIT | win32con.MEM_RESERVE, win32con.PAGE_READWRITE
        )
        win32process.WriteProcessMemory(process, remote, data)
        win32gui.SendMessage(dialog.handle, BFFM_SETSELECTIONW, 1, remote)
        time.sleep(0.6)
        return True
    finally:
        if remote:
            win32process.VirtualFreeEx(process, remote, 0, win32con.MEM_RELEASE)
        win32api.CloseHandle(process)


def _keyboard_fallback(dialog, folder: Path) -> None:
    dialog.set_focus()
    time.sleep(0.3)
    dialog.type_keys("%f")  # &Folder:
    time.sleep(0.2)
    dialog.type_keys("^a")
    dialog.type_keys(str(folder), with_spaces=True, pause=0.01)
    time.sleep(0.2)
    dialog.type_keys("{ENTER}")
    time.sleep(0.8)


def select_folder(dialog, folder: str | Path) -> bool:
    folder = Path(folder).resolve()
    try:
        _set_remote_selection(dialog, folder)
    except Exception:
        _keyboard_fallback(dialog, folder)
    if not selected_matches(dialog, folder):
        _keyboard_fallback(dialog, folder)
    return selected_matches(dialog, folder)